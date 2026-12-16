# ipod-sync

Python tools for my iPods, run on a Raspberry Pi 5. There are three, each started with `just` and run in Docker:

| Command | Does |
|---|---|
| `just bot` | Telegram bot: send it songs, they land sorted on the iPod |
| `just sync` | copy random albums from the Classic to the nano |
| `just scan` | check that every file on an iPod is really audio |

All three find the iPods by USB ID and mount them under `/mnt/ipods/<name>`; they ask for your sudo password to do so. The Classic is always mounted read-only. When a command ends (also on Ctrl+C), the iPods are unmounted and ejected: unplug them once it says so, and plug them in again for the next command.

## Devices

- **iPod nano 2nd gen**: written to by the bot and by sync.
- **iPod Classic 160 GB**: holds the music library; only ever read.

Both must be FAT32 (Windows-formatted), and the nano must be in disk mode.

## Telegram bot

Once: create a bot with `@BotFather`, then `cp .env.example .env` and fill in the token and your Telegram user ID (e.g. from `@userinfobot`).

Plug in the nano, then:

```
just bot
```

Send MP3 or M4A files (up to 20 MB each), one or many at once.
- **Each file:** it gets 👀 when received, then 👍 when it is on the iPod or 👎 when it is rejected.
- **The batch:** one status message counts up while it works, then turns into a summary: songs added, albums and artists, duplicates, rejections with their reason, songs and free space on the iPod.
- **The check:** each file is checked and rebuilt without network (see `docs/scan.md`, end).
- **No storage:** files only live in RAM until they are written.

Ctrl+C stops it.

## Copy music from the Classic to the nano

Plug both in, then:

```
just sync --refill    # first time: empty the nano, fill it with random albums
just sync             # later: keep what's there, add albums while space allows
```

| Option | Effect |
|---|---|
| `--dry-run` | show the selection, write nothing |
| `--refill` | **erase the music on the nano** and pick a new selection |
| `--albums N` | copy at most N albums |

Songs and albums come from the Classic's own database. DRM-protected files, videos and audio above 48 kHz are skipped.

## Scan an iPod

```
just scan                 # every plugged-in iPod
just scan --ipod classic  # only one
```

It checks every file on the iPod:
- Is it what its name says?
- Is there data hidden in or after the audio?
- Are there programs or archives?

It lists what it finds in `reports/` (not committed). It is not a virus scanner. `docs/scan.md` says exactly what it checks and what it can't.

## Development

`just check` (ruff, ty), `just test` (on the host, plus the libgpod tests in their image). How it is built: `docs/architecture.md`.

## Limits

- Album art is not copied.
- An interrupted sync can leave unused files on the nano; `just sync --refill` removes them.
