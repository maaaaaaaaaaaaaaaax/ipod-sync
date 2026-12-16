import sys

from ipod_sync import devices


def main():
    if not (devices.PROJECT / ".env").exists():
        sys.exit("Missing .env: copy .env.example and fill in the bot token and your user ID.")
    with devices.session("bot", {"nano": "rw"}) as names:
        print(f"Writing to: {', '.join(names)}. Press Ctrl+C to stop.")
        devices.compose("bot", "up", "--abort-on-container-exit")


if __name__ == "__main__":
    main()
