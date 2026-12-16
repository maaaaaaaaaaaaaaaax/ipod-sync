sync *args:
    uv run python -m ipod_sync.sync {{args}}

scan *args:
    uv run python -m ipod_sync.scan {{args}}

bot:
    uv run python -m ipod_sync.bot

check:
    uv run ruff check
    uv run ruff format --check
    uv run ty check

test:
    uv run pytest
    docker build -q --target test -t ipod-gpod-test -f docker/images/gpod.Dockerfile . >/dev/null
    docker run --rm --network none --read-only --tmpfs /tmp ipod-gpod-test
