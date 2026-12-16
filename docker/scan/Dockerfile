FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    clamav clamav-freshclam ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY freshclam.conf scan-inside.sh /app/
USER clamav
