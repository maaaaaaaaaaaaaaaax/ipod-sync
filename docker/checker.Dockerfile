FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 ffmpeg clamav-daemon clamdscan \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY docker/clamd.conf .
COPY src/ipod_sync ipod_sync
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
CMD ["sh", "-c", "clamd --config-file=/app/clamd.conf && exec python3 -m ipod_sync.check"]
