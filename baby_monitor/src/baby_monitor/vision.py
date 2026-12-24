"""Process-local deployment limits. These never modify user settings or old frames."""

import os
from dataclasses import dataclass


def _integer(name: str, default: int, start: int, end: int) -> int:
    key = f"BABY_MONITOR_{name}"
    n = int(os.getenv(key, str(default)))
    if not start <= n <= end:
        raise ValueError(f"{key} must be between {start} and {end}")
    return n


def _dimension(name: str, default: int = 0) -> int | None:
    value = _integer(name, default, 0, 8192)
    if value == 1:
        raise ValueError(f"BABY_MONITOR_{name} must be zero or at least two")
    return value or None


@dataclass(frozen=True)
class VisionOptions:
    snapshot_width: int | None
    snapshot_height: int | None
    ai_width: int | None
    ai_height: int | None
    native_ollama: bool
    max_tokens: int
    timeout: int

    @classmethod
    def load(cls) -> "VisionOptions":
        return cls(
            snapshot_width=_dimension("SNAPSHOT_WIDTH"),
            snapshot_height=_dimension("SNAPSHOT_HEIGHT"),
            ai_width=_dimension("AI_WIDTH", 480),
            ai_height=_dimension("AI_HEIGHT", 360),
            native_ollama=bool(_integer("OLLAMA_NATIVE", 0, 0, 1)),
            max_tokens=_integer("OLLAMA_MAX_TOKENS", 64, 24, 512),
            timeout=_integer("OLLAMA_TIMEOUT", 90, 5, 300),
        )


def use_chinese(accept_language: str = "") -> bool:
    language = os.getenv("BABY_MONITOR_LANGUAGE", "").strip().lower()
    if not language or language == "auto":
        language = accept_language.split(",")[0].split(";")[0].strip().lower()
    return language == "zh" or language.startswith("zh-")
