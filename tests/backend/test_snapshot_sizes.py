from __future__ import annotations

import asyncio
import os
import shutil
import struct
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from baby_monitor import media


def _png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = (b"\0" + b"\x80\x40\x20" * width) * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _jpeg_size(data: bytes) -> tuple[int, int]:
    pos = 2
    while pos < len(data):
        assert data[pos] == 0xFF
        marker = data[pos + 1]
        size = int.from_bytes(data[pos + 2 : pos + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[pos + 7 : pos + 9], "big"), int.from_bytes(data[pos + 5 : pos + 7], "big")
        pos += 2 + size
    raise AssertionError("JPEG dimensions not found")


@pytest.mark.parametrize(
    ("dimensions", "bounds", "expected"),
    [
        ((960, 720), (480, 360), (480, 360)),
        ((1920, 1080), (480, 360), (480, 270)),
        ((200, 100), (480, 360), (200, 100)),
        ((720, 960), (480, 360), (270, 360)),
        ((960, 720), (300, None), (300, 225)),
        ((960, 720), (None, 180), (240, 180)),
    ],
)
@pytest.mark.skipif(not (os.environ.get("FFMPEG") or shutil.which("ffmpeg")), reason="ffmpeg required")
async def test_resize_actual_image(dimensions, bounds, expected):
    image, mime = await media.resize_image_for_ai(
        _png(*dimensions), "image/png", max_width=bounds[0], max_height=bounds[1]
    )
    assert mime == "image/jpeg"
    assert _jpeg_size(image) == expected


@pytest.mark.skipif(not (os.environ.get("FFMPEG") or shutil.which("ffmpeg")), reason="ffmpeg required")
async def test_stream_snapshot_original_and_bounded_sizes():
    image = _png(960, 720)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(image)))
            self.end_headers()
            self.wfile.write(image)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/frame.png"
        original, _ = await media.snapshot_from_stream(url)
        resized, _ = await media.snapshot_from_stream(url, max_width=480, max_height=360)
        assert _jpeg_size(original) == (960, 720)
        assert _jpeg_size(resized) == (480, 360)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


async def test_disabled_resize_preserves_bytes_and_mime(monkeypatch):
    async def fail(*args, **kwargs):
        raise AssertionError("ffmpeg should not run")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fail)
    result = await media.resize_image_for_ai(b"original", "image/png", max_width=None, max_height=None)
    assert result == (b"original", "image/png")


@pytest.mark.parametrize("bad", [0, -1, 1.5, True])
def test_invalid_dimensions_rejected(bad):
    with pytest.raises(ValueError):
        media._scale_args(bad, None)


async def test_stream_snapshot_default_and_explicit_bounds(monkeypatch):
    commands = []

    class Process:
        returncode = 0

        async def communicate(self, input):
            assert b"rtsp://user:pass@example.test/live" in input
            return b"jpeg", b""

    async def create(*args, **kwargs):
        commands.append(args)
        assert kwargs["env"] == media._subprocess_env()
        return Process()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    url = "rtsp://user:pass@example.test/live"
    assert await media.snapshot_from_stream(url) == (b"jpeg", "image/jpeg")
    assert "-vf" not in commands[0]
    assert url not in " ".join(commands[0])
    await media.snapshot_from_stream(url, max_width=480, max_height=360)
    assert "scale=w=min(iw\\,480):h=min(ih\\,360):force_original_aspect_ratio=decrease" in commands[1]


async def test_resize_timeout_stops_process(monkeypatch):
    class Process:
        returncode = None
        killed = False

        async def communicate(self, input):
            await asyncio.Event().wait()

        def kill(self):
            self.killed = True

        async def wait(self):
            self.returncode = -1

    process = Process()

    async def create(*args, **kwargs):
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    with pytest.raises(media.MediaError, match="timed out"):
        await media.resize_image_for_ai(b"image", "image/jpeg", deadline_seconds=0.001)
    assert process.killed and process.returncode == -1
