FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 ffmpeg \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY src/ipod_sync ipod_sync
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
