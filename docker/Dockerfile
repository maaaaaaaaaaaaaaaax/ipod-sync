FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-cffi python3-dev python3-setuptools gcc pkg-config libgpod-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY gpod_build.py .
RUN python3 gpod_build.py
COPY copy_music.py .
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["python3", "/app/copy_music.py"]
