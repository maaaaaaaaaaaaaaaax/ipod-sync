# Architecture

Python, managed with `uv`, checked with `ruff` and `ty`, run through a `justfile`, isolated in Docker on the Pi 5.

## Flow

```
Telegram -> bot -> incoming/ -> checker -> checked/ -> writer -> iPod(s)
             ^                                            |
             +----------------- results/ <----------------+
```

Three containers that only share folders. The one with internet never touches an iPod, and the one touching iPods has no internet.

| Container | Does | Network | Can access |
|---|---|---|---|
| `bot` | receives files, replies | yes | `incoming/` (write), `results/` (read), bot token |
| `checker` | format check, ClamAV | no | `incoming/`, `checked/`, `results/` |
| `writer` | adds songs to each iPod | no | `checked/`, `results/`, iPod mounts |

A rejected file is deleted and its reason goes to `results/`. Virus definitions are updated at start by a one-off container with network.

## Start and stop

`just run`:
1. Find plugged-in iPods by USB ID (`1260` nano, `1261` Classic). None: exit with an error.
2. Mount them (sudo, once). The containers never run privileged.
3. Start the containers. Ctrl+C stops them and unmounts.

## Code

```
src/ipod_sync/
  bot.py      # Telegram, allowlist
  check.py    # ffprobe + clamd
  writer.py   # one job at a time
  ipod.py     # libgpod binding (from gpod_build.py and copy_music.py)
  devices.py  # detect iPods
  jobs.py     # job and result files
tests/        # against fake iPods
```

`just` recipes: `run`, `check` (ruff + ty), `test`, `sync`, `scan`.

## Rules

- **Incoming files are untrusted:** we choose the file names, and only MP3, AAC and ALAC up to 48 kHz pass. A failed or incomplete check means rejected.
- **Sorting** comes from the file's tags. Missing tags fall back to what Telegram provides, then "Unknown Artist".
- **Duplicates** (same artist, album, title and track number) are skipped, per iPod.
- **Safe writes:** back up the iPod database before a session, save and flush after each song.
- **One iPod failing** does not stop the other; the reply says which got the song.

## Risk: writing to the Classic

So far we only read it. The Classic accepts a database only if it is signed with its device ID, which `libgpod` can do when that ID is on the iPod. Get it wrong and the Classic shows no music until the database is restored.

So: build and test on the nano first. Before the first Classic write, back up its database and verify the restore.

## Order of work

1. Project setup (`uv`, `ruff`, `ty`, `just`)
2. Writer on the nano
3. Checker
4. Bot
5. Classic writing
