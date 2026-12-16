import os
import shutil
import signal
import time
from pathlib import Path

from ipod_sync import ipod
from ipod_sync.bot import jobs

IPODS = Path(os.environ.get("IPODS_DIR", "/ipods"))
SONG = ("title", "artist", "album", "albumartist")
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
        present = [song_key(ipod.fields_of(track)) for track in ipod.tracks_of(database)]
        if song_key(fields) in present:
            return "already there", len(present)
        ipod.add_track(database, {**fields, "size": path.stat().st_size}, path)
        ipod.write(database)
    finally:
        ipod.free(database)
    os.sync()
    return "added", len(present) + 1


def free_space(mountpoint):
    return shutil.disk_usage(mountpoint).free


def count_songs(mountpoint):
    database = ipod.parse(mountpoint)
    try:
        return sum(1 for _ in ipod.tracks_of(database))
    finally:
        ipod.free(database)


def stats():
    found = {}
    for mountpoint in mounted_ipods():
        try:
            found[mountpoint.name] = {
                "songs": count_songs(mountpoint),
                "free": free_space(mountpoint),
            }
        except Exception as error:
            print(f"No stats for {mountpoint.name}: {error}")
    return found


def handle(meta_path):
    meta = jobs.load(meta_path)
    path = jobs.audio_of(meta_path, meta)
    fields = dict(meta["fields"])
    outcomes, found = {}, {}
    for mountpoint in mounted_ipods():
        try:
            status, songs = add(mountpoint, path, fields)
            outcomes[mountpoint.name] = {"status": status}
            found[mountpoint.name] = {"songs": songs, "free": free_space(mountpoint)}
        except Exception as error:
            outcomes.setdefault(mountpoint.name, {"status": "failed", "reason": str(error)})
    if outcomes:
        song = {key: fields.get(key, "") for key in SONG}
        jobs.report(meta_path, meta, song=song, ipods=outcomes, stats=found)
    else:
        jobs.report(meta_path, meta, rejected="no iPod mounted")
    jobs.remove(meta_path)


def main():
    signal.signal(signal.SIGTERM, stop)
    jobs.save(jobs.RESULTS / "ready.json", {"ready": True, "stats": stats()})
    while not stopping:
        for meta_path in jobs.pending(jobs.CHECKED):
            if stopping:
                break
            try:
                handle(meta_path)
            except Exception as error:
                print(f"Dropped {meta_path.name}: {error}")
                jobs.drop(meta_path, error)
        time.sleep(1)


if __name__ == "__main__":
    main()
