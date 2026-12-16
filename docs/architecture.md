# Architecture

Python, managed with `uv`, checked with `ruff` and `ty`, run through a `justfile`, isolated in Docker on the Pi 5.

## Three capabilities, one pattern

`just sync`, `just scan` and `just bot` all run a small launcher on the host, `src/ipod_sync/<capability>/__main__.py`. Each launcher does the same thing through `devices.session()`:

1. **Find iPods** by USB ID (`1260` nano, `1261` Classic, FAT32 only). The capability says which it can use and which it requires (sync: both; `scan --ipod X`: that one). Finding none is an error, and iPods it doesn't use are left alone.
2. **Build the containers** of `docker/<capability>/compose.yaml`.
3. **Mount the iPods** under `/mnt/ipods/<name>` (sudo). Read-only mounts also set the block device read-only, and the Classic is always read-only (`devices.py` refuses anything else).
4. **Run the containers.** The containers never run privileged.
5. **Clean up** on exit or Ctrl+C: `compose down` (RAM volumes discarded), unmount, eject.

| Capability | iPods | Containers (image) | Network |
|---|---|---|---|
| `sync` | Classic ro, nano rw (ro with `--dry-run`) | `copy` (gpod) | none |
| `scan` | every iPod, ro | `scan` (media) | none |
| `bot` | nano rw | `bot` (bot), `checker` (media), `writer` (gpod) | only `bot` |

There are three images in `docker/images/`:
- `gpod`: libgpod plus our cffi binding, built by `gpod_build.py`
- `media`: python3 and ffmpeg
- `bot`: python-telegram-bot

Every container runs read-only, as your user, with no capabilities and `no-new-privileges` (`docker/locked.yaml`).

## Bot flow

```
Telegram -> bot -> incoming/ -> checker -> checked/ -> writer -> nano
             ^          |                                  |
             +--------- results/ <-------------------------+
```

The three containers only share folders. Each folder is a RAM-only volume (tmpfs), discarded on stop. The one with internet never touches an iPod, and the one touching iPods has no internet. A job is an audio file plus a `.json` sidecar written last. Results are `.json` too.

| Container | Does | Can access |
|---|---|---|
| `bot` | receives files, sends reactions, status and summary | `incoming/`, `results/`, bot token |
| `checker` | checks with `ffprobe`, rebuilds the file, reads tags | `incoming/`, `checked/`, `results/` |
| `writer` | adds songs to each mounted iPod, reports stats | `checked/`, `results/`, the nano |

**The checker** (`bot/check.py`, rules in `media.py`) cleans each file like this:
1. `ffprobe` must find exactly one audio stream (cover art is allowed, then dropped): MP3, AAC or 16-bit ALAC, at most 48 kHz, one or two channels, normal codec data, and a container that matches the name.
2. **Rebuild:** `ffmpeg` copies only that audio stream, without re-encoding, into a fresh file. MP3 gets an ID3v2.3 tag, M4A uses the `ipod` muxer. All tags, cover art, chapters and other streams are dropped. Only title, artist, album, album artist, composer, genre, track, disc, year and compilation are written back.
3. `ffprobe` checks the new file again.
4. **MP3 frame walk:** the MP3 is walked frame by frame. Anything after the last frame is cut off. If audio continues after other data, the file is rejected.
5. **Decode:** the file must decode without a single error.
6. The original is deleted, and only the clean file goes to `checked/`.

**Results.** A rejected file is deleted and its reason goes to `results/`. The writer reports per iPod: added, already there, or failed with the reason. It also reports the song count and free space, and posts a `ready.json` with the same stats at start.

**What the bot sends.** It tracks one batch in memory. A batch stays open while files are downloading or waiting for a result. A job a worker drops still gets a result ("internal error"), so batches always close.
- **Reactions:** 👀 when a file is received, then 👍 or 👎 once its result is in.
- **One status message**, drawn only by the results loop and edited at most every 3 s. When every file has a result and nothing new came for 5 s, it is edited into the summary (`bot/summary.py`, plain text, capped below Telegram's length limit).

## Code

```
src/ipod_sync/
  devices.py      # host: find, mount, compose, unmount, eject (all launchers)
  ipod.py         # libgpod binding helpers (sync, writer)
  media.py        # ffprobe rules, tags, remux, MP3 frame walk (checker, scan)
  sync/           # __main__ (host), copy.py (container)
  scan/           # __main__ (host), scan.py (container), see docs/scan.md
  bot/            # __main__ (host), chat.py, check.py, writer.py, jobs.py, summary.py
docker/
  images/         # gpod, media, bot Dockerfiles, gpod_build.py
  locked.yaml     # shared container lockdown
  sync/ scan/ bot/  # one compose.yaml each
tests/            # host: media, scan, bot; gpod image: sync, writer
```

## Rules

- **Incoming files are untrusted:** we choose the file names, and only what the checker rebuilt reaches the iPod. A failed or incomplete check means rejected.
- **Sorting** comes from the file's tags. Missing tags fall back to what Telegram provides, then "Unknown Artist".
- **Duplicates** (same artist, album, title and track number) are skipped, per iPod.
- **Safe writes:** the database is read fresh for every song, saved and flushed after it. No backups: if something breaks, the music is added again by hand.
- **RAM only:** the job volumes are tmpfs of at most 300 MB each, so an album of up to about 300 MB can be sent at once. The Pi has a 512 MB swap file on the SD card; with 8 GB RAM, music reaching it is unlikely.
- **One iPod failing** does not stop another; the summary says which got the song.
- **No virus scanner.** ClamAV was dropped (issue 3): its signatures catch little in audio, while rebuilding files and isolating the containers is the real protection.

## Risk: writing to the Classic

So far we only read it. The Classic accepts a database only if it is signed with its device ID, which `libgpod` can do when that ID is on the iPod. Get it wrong and the Classic shows no music until the database is restored.

So: build and test on the nano first. No backup is kept (decided: music would be added back by hand). If `iPod_Control/Device/SysInfo` lacks the ID, it is written from the USB serial number. Enabling it means allowing `"classic": "rw"` in `devices.py` and in the bot launcher.
