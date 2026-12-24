# syntax=docker/dockerfile:1
# Linux amd64. Keep the GPU stack in the container, not in a host driver bind.
FROM ubuntu:26.04@sha256:59ece4bf6b7ecc5850550e13c2703fd252715fa4b0108bddb402651f68274c4c AS extract
RUN apt-get update && apt-get install --no-install-recommends -y zstd
ADD --checksum=sha256:48dae470e2cf4a5d42d36dcf8a9364facef4bd277bf2a7a5e7518a9991d4ef99 https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-linux-amd64.tar.zst /tmp/ollama.tar.zst
RUN mkdir /out && tar --zstd -xf /tmp/ollama.tar.zst -C /out --exclude='*cuda*' --exclude='*rocm*' \
    && test -s /out/lib/ollama/vulkan/libggml-vulkan.so

FROM ubuntu:26.04@sha256:59ece4bf6b7ecc5850550e13c2703fd252715fa4b0108bddb402651f68274c4c
RUN apt-get update && apt-get install --no-install-recommends -y ca-certificates libgomp1 libvulkan1 mesa-vulkan-drivers \
    && rm -rf /var/lib/apt/lists/* && test -s /usr/share/vulkan/icd.d/intel_icd.json
COPY --from=extract /out/ /usr/local/
COPY serve.sh /usr/local/bin/serve-pinned
RUN chmod 0755 /usr/local/bin/serve-pinned && /usr/local/bin/ollama --version
ENV HOME=/tmp OLLAMA_MODELS=/models OLLAMA_HOST=0.0.0.0:11434 OLLAMA_NO_CLOUD=1 OLLAMA_NOPRUNE=1 \
    OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1 VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json \
    OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_KEEP_ALIVE=15m
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/serve-pinned"]
