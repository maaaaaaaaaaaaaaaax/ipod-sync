FROM debian:bookworm-slim AS writer
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-cffi python3-dev python3-setuptools gcc pkg-config libgpod-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY docker/gpod_build.py .
RUN python3 gpod_build.py && rm -f gpod_build.py _gpod.c _gpod.o
COPY src/ipod_sync ipod_sync
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
CMD ["python3", "-m", "ipod_sync.writer"]

FROM writer AS test
RUN apt-get update && apt-get install -y --no-install-recommends python3-pytest \
    && rm -rf /var/lib/apt/lists/*
COPY tests tests
CMD ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_writer.py"]
