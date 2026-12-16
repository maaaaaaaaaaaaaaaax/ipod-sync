import os
import signal
import time
from pathlib import Path

from ipod_sync import ipod, jobs

IPODS = Path(os.environ.get("IPODS_DIR", "/ipods"))
stopping = False


def stop(*_):
    global stopping
    stopping = True


def mounted_ipods():
    return sorted(path for path in IPODS.iterdir() if (path / "iPod_Control").is_dir())


def song_key(fields):
    return tuple(
        str(fields.get(field) or "").casefold()
        for field in ("artist", "album", "title", "track_nr")
    )


def add(mountpoint, path, fields):
    database = ipod.parse(mountpoint)
    try:
        present = {song_key(ipod.fields_of(track)) for track in ipod.tracks_of(database)}
        if song_key(fields) in present:
            return "already there"
        ipod.add_track(database, fields, path)
        ipod.write(database)
    finally:
        ipod.free(database)
    os.sync()
    return "added"


def handle(meta_path):
    meta = jobs.load(meta_path)
    path = jobs.audio_of(meta_path, meta)
    name, fields = str(meta["name"]), dict(meta["fields"])
    lines = []
    for mountpoint in mounted_ipods():
        try:
            status = add(mountpoint, path, fields)
        except Exception as error:
            status = f"failed ({error})"
        lines.append(f"{mountpoint.name}: {status}")
    if not lines:
        lines.append("no iPod mounted")
    jobs.report(meta_path, meta, f"{name}\n" + "\n".join(lines))
    jobs.remove(meta_path)


def main():
    signal.signal(signal.SIGTERM, stop)
    while not stopping:
        for meta_path in jobs.pending(jobs.CHECKED):
            if stopping:
                break
            try:
                handle(meta_path)
            except Exception as error:
                print(f"Dropped {meta_path.name}: {error}")
                jobs.remove(meta_path)
        time.sleep(1)


if __name__ == "__main__":
    main()
