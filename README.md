# ipod-sync

A Python program that writes music to my iPod. While running, it hosts a Telegram bot: send it audio files, titles or albums and they land well sorted on the iPod.

## Devices

- **iPod nano 2nd gen**: MVP scope (easier to work with)
- **iPod Classic 160 GB**: holds the music library; only read for now

## Copy music from the Classic to the nano

Plug both into the Pi, then:

```
./sync.sh --refill    # first time: empty the nano, fill it with random albums
./sync.sh             # later: keep what's there, add albums while space allows
```

| Option | Effect |
|---|---|
| `--dry-run` | show the selection, write nothing |
| `--refill` | **erase the music on the nano** and pick a new selection |
| `--albums N` | copy at most N albums |

The script asks for your sudo password to mount and unmount (possibly again after a long copy). Unplug only once it says so.

## How it works

`sync.sh` mounts both iPods and runs `copy_music.py` in Docker: no network, and the Classic is read-only (block device, mount and container). Songs and albums come from the Classic's own database and are written to the nano with `libgpod`. DRM-protected files, videos and audio above 48 kHz are skipped. It does not scan for malware; that is `scan.sh`.

## Scan the Classic for malware

```
./scan.sh
```

Updates the ClamAV definitions, then scans the Classic read-only in Docker without network. It also lists file types that don't belong on a music player. Reports go to `reports/` (not committed). A clean result doesn't prove the files are safe, and the iPod's firmware is not checked. Don't run it at the same time as `sync.sh`.

## Limits

- The nano must be FAT32 (Windows-formatted), not Mac-formatted.
- Album art is not copied.
- An interrupted copy can leave unused files on the nano; `--refill` removes them.
