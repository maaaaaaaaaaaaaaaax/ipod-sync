# Architecture

Python, managed with `uv`, checked with `ruff` and `ty`, run through a `justfile`, isolated in Docker on the Pi 5.

## Flow

```
Telegram -> bot -> incoming/ -> checker -> checked/ -> writer -> iPod(s)
             ^                                            |
             +----------------- results/ <----------------+
```

Three containers that only share folders, each folder a RAM-only volume (tmpfs) that is discarded on stop. The one with internet never touches an iPod, and the one touching iPods has no internet. A job is an audio file plus a `.json` sidecar written last; results are `.json` too.

| Container | Does | Network | Can access |
|---|---|---|---|
| `bot` | receives files, replies | yes | `incoming/` (write), `results/` (read), bot token |
| `checker` | ClamAV (`clamd`), then `ffprobe`, reads tags | no | `incoming/`, `checked/`, `results/`, virus definitions (read-only) |
| `writer` | adds songs to each iPod | no | `checked/`, `results/`, iPod mounts |

A rejected file is deleted and its reason goes to `results/`. Virus definitions (Docker volume `ipod-scan-definitions`, shared with `scan.sh`) are updated at start by a one-off container with network. All containers run as your user, read-only, with no capabilities.

## Start and stop

`just run`:
1. Find plugged-in iPods by USB ID (`1260` nano, `1261` Classic). None: exit with an error.
2. Mount them under `/mnt/ipods/<name>` (sudo). The containers never run privileged.
3. Update virus definitions, build and start the containers (`compose.yaml`).
4. Ctrl+C stops them (the writer finishes its song first), discards the RAM volumes, unmounts and ejects.

## Code

```
src/ipod_sync/
  bot.py      # Telegram, allowlist
  check.py    # ffprobe + clamd
  writer.py   # one job at a time
  ipod.py     # libgpod binding helpers (binding built by docker/gpod_build.py)
  copy_music.py # Classic to nano copy, used by sync.sh
  devices.py  # detect and mount iPods, run compose (just run)
  jobs.py     # job and result files
docker/       # one Dockerfile per container, clamd.conf
tests/        # host: checker, jobs; writer image: fake iPods
```

`just` recipes: `run`, `check` (ruff + ty), `test`, `sync`, `scan`.

## Rules

- **Incoming files are untrusted:** we choose the file names, and only MP3, AAC and ALAC up to 48 kHz pass. A failed or incomplete check means rejected.
- **Sorting** comes from the file's tags. Missing tags fall back to what Telegram provides, then "Unknown Artist".
- **Duplicates** (same artist, album, title and track number) are skipped, per iPod.
- **Safe writes:** the database is read fresh for every song, saved and flushed after it. No backups: if something breaks, the music is added again by hand.
- **RAM only:** the job volumes are tmpfs. The Pi has a 512 MB swap file on the SD card; with 8 GB RAM and at most 300 MB of jobs, music reaching it is unlikely.
- **One iPod failing** does not stop the other; the reply says which got the song.

## Risk: writing to the Classic

So far we only read it. The Classic accepts a database only if it is signed with its device ID, which `libgpod` can do when that ID is on the iPod. Get it wrong and the Classic shows no music until the database is restored.

So: build and test on the nano first. No backup is kept (decided: music would be added back by hand). If `iPod_Control/Device/SysInfo` lacks the ID, it is written from the USB serial number.

## Order of work

1. Project setup (`uv`, `ruff`, `ty`, `just`)
2. Writer on the nano
3. Checker
4. Bot
5. Classic writing
