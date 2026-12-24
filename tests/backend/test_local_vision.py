from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from baby_monitor.main import create_app
from baby_monitor.models import AIConfig, SettingsPatch
from baby_monitor.providers import NativeOllamaProvider, OpenAICompatibleProvider, ProviderError, build_provider
from baby_monitor.vision import VisionOptions
from fastapi.testclient import TestClient

from baby_monitor import services


def test_zh_login_and_fallback(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BABY_MONITOR_ADMIN_TOKEN", "testing-only-standalone-login-00000")
    with TestClient(create_app(data_dir=tmp_path, runtime="standalone", start_workers=False)) as client:
        assert "管理员令牌" in client.get("/login", headers={"accept-language": "zh-CN,zh;q=0.9"}).text
        assert "Admin token" in client.get("/login", headers={"accept-language": "en"}).text
        monkeypatch.setenv("BABY_MONITOR_LANGUAGE", "zh-CN")
        assert "登录" in client.get("/login").text
        result = client.post("/login", data={"token": "wrong"})
        assert result.status_code == 401
        assert "令牌无效" in result.text


def test_health_reports_active_vision_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("BABY_MONITOR_OLLAMA_NATIVE", "1")
    monkeypatch.setenv("BABY_MONITOR_AI_WIDTH", "360")
    with TestClient(create_app(data_dir=tmp_path, runtime="test", start_workers=False)) as client:
        assert client.get("/api/v1/health").json()["vision"] == {
            "native_ollama": True,
            "snapshot_width": None,
            "snapshot_height": None,
            "ai_width": 360,
            "ai_height": 360,
        }


def test_bounds_and_provider_opt_in(monkeypatch):
    cfg = AIConfig(provider="ollama", cloud_image_consent=True)
    assert type(build_provider(cfg, None)) is OpenAICompatibleProvider
    assert VisionOptions.load().snapshot_width is None
    monkeypatch.setenv("BABY_MONITOR_OLLAMA_NATIVE", "1")
    monkeypatch.setenv("BABY_MONITOR_AI_WIDTH", "0")
    monkeypatch.setenv("BABY_MONITOR_SNAPSHOT_WIDTH", "640")
    assert VisionOptions.load().ai_width is None
    assert VisionOptions.load().snapshot_width == 640
    assert isinstance(build_provider(cfg, None), NativeOllamaProvider)
    assert build_provider(cfg, None).model == "qwen3.5:2b"
    monkeypatch.setenv("BABY_MONITOR_OLLAMA_TIMEOUT", "-1")
    with pytest.raises(ValueError):
        VisionOptions.load()


async def test_constrained_local_vision(monkeypatch):
    import json

    monkeypatch.setenv("BABY_MONITOR_OLLAMA_NATIVE", "1")
    monkeypatch.setenv("BABY_MONITOR_LANGUAGE", "zh-CN")
    monkeypatch.setenv("BABY_MONITOR_OLLAMA_MAX_TOKENS", "72")
    model = "qwen3.5:2b"
    detection = {"state": "asleep", "baby_present": True, "confidence": 0.88}
    response = {"message": {"content": json.dumps(detection)}, "done": True, "done_reason": "stop"}

    def handle(request):
        body = json.loads(request.content)
        assert request.url.host == "ollama"
        assert body["model"] == model
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"capabilities": ["vision"]})
        assert request.url.path == "/api/chat"
        assert body["think"] is False and body["stream"] is False
        assert body["options"]["num_predict"] == 72
        assert body["messages"][0]["images"] == ["YWJj"]
        assert set(body["format"]["required"]) == {"baby_present", "state", "confidence"}
        return httpx.Response(200, json=response)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        cfg = AIConfig(provider="ollama", model=model, base_url="http://ollama:11434/v1", cloud_image_consent=True)
        provider = build_provider(cfg, None, client=client)
        await provider.probe()
        result = await provider.label(b"abc", "image/jpeg", "low")
        assert result.description == "看起来已入睡" and result.state == "asleep" and result.confidence == 0.88
        response["message"]["content"] = json.dumps(dict(detection, baby_present=False))
        assert (await provider.label(b"abc", "image/jpeg", "low")).state == "uncertain"
        for content in (
            "",
            "not JSON",
            json.dumps(dict(detection, confidence=2)),
            json.dumps(dict(detection, state="bad")),
        ):
            response["message"]["content"] = content
            with pytest.raises(ProviderError):
                await provider.label(b"abc", "image/jpeg", "low")
        response["message"]["content"] = json.dumps(detection)
        response["done_reason"] = "length"
        with pytest.raises(ProviderError):
            await provider.label(b"abc", "image/jpeg", "low")


async def test_archive_and_inference_are_independent(tmp_path, monkeypatch):
    from baby_monitor.models import VisionLabel

    app = create_app(data_dir=tmp_path, runtime="test", start_workers=False)
    app.state.settings.patch(
        SettingsPatch.model_validate(
            {
                "baby": {"timezone": "Asia/Shanghai"},
                "camera": {"enabled": True, "entity_id": "camera.test"},
                "ai": {"provider": "ollama", "cloud_image_consent": True},
            }
        )
    )

    class Camera:
        async def camera_snapshot(self, entity_id):
            return b"archive", "image/jpeg"

    async def resize(image, mime_type, *, max_width, max_height):
        if max_width is None and max_height is None:
            return image, mime_type
        assert (max_width, max_height) == (480, 360)
        assert image == b"archive"
        return b"thumbnail", mime_type

    class Local:
        model = "qwen3.5:2b"
        name = "ollama"
        inputs = iter(["failed", "uncertain", "asleep", "asleep", "awake", "awake"])

        async def label(self, image, mime_type, detail):
            assert image == b"thumbnail"
            current = next(self.inputs)
            if current == "failed":
                raise ProviderError("test unavailable")
            return VisionLabel(baby_present=True, state=current, confidence=0.91, description=current)

    times = iter(datetime(2026, 1, 1, 5, i, tzinfo=UTC) for i in range(0, 60, 5))
    monkeypatch.setattr(services, "utc_now", lambda: next(times))
    monkeypatch.setattr(services, "resize_image_for_ai", resize)
    monkeypatch.setattr(services, "build_provider", lambda *args: Local())
    service = services.FrameService(app.state.database, app.state.settings, Camera())
    first = await service.capture()
    assert first.label is None and not service.last_inference["ok"]
    assert app.state.database.get_frame_path(first.id).read_bytes() == b"archive"
    await service.capture()
    third = await service.capture()
    assert app.state.database.open_sleep_event() is None
    await service.capture()
    nap = app.state.database.open_sleep_event()
    assert nap.kind == "nap" and nap.started_at == third.captured_at
    fifth = await service.capture()
    await service.capture()
    assert app.state.database.get_sleep_event(nap.id).ended_at == fifth.captured_at
    assert service.last_inference["ok"] and service.last_inference["input_bytes"] == len(b"thumbnail")
    assert app.state.database.get_frame_path(fifth.id).read_bytes() == b"archive"
