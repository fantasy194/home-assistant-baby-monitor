#!/bin/sh
set -eu
manifest="$OLLAMA_MODELS/manifests/registry.ollama.ai/library/qwen3.5/2b"
printf '%s  %s\n' "${QWEN_MANIFEST_SHA256:?missing manifest pin}" "$manifest" | sha256sum -c -
exec ollama serve
