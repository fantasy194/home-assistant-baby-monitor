# The installed upstream release supplies the pinned Python, FFmpeg, and entrypoint.
# Its dependency lock must stay identical when using this overlay image.
FROM ghcr.io/victoriano/home-assistant-baby-monitor@sha256:2fd1a14a8c3c33fa6edd2c15874d3c946ccbe7f5632961493bc867bd0f1bf8e3
ARG BUILD_REVISION
LABEL org.opencontainers.image.source="https://github.com/fantasy194/home-assistant-baby-monitor" \
      org.opencontainers.image.revision="${BUILD_REVISION}" \
      org.opencontainers.image.version="0.3.0-local-vision" \
      org.opencontainers.image.documentation="https://github.com/fantasy194/home-assistant-baby-monitor/blob/local-vision-zh/LOCAL_VISION.md"
COPY baby_monitor/src/ /app/baby_monitor/src/
# Clear the upstream JS so that stale content-hashed bundles cannot be served.
RUN rm -rf /app/frontend-dist
COPY frontend/dist/ /app/frontend-dist/
