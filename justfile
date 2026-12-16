run:
    uv run python -m ipod_sync.devices

check:
    uv run ruff check
    uv run ruff format --check
    uv run ty check

test:
    uv run pytest
    docker build -q --target test -t ipod-writer-test -f docker/writer.Dockerfile . >/dev/null
    docker run --rm --network none --read-only --tmpfs /tmp ipod-writer-test

sync *args:
    ./sync.sh {{args}}

scan:
    ./scan.sh
