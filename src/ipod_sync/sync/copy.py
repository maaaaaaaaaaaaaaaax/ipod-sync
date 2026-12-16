import argparse
import os
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from ipod_sync import ipod

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".aif", ".aiff"}
MAX_SAMPLERATE = 48000
MARGIN = 50 * 1024 * 1024


def key(track):
    return (
        ipod.text(track.artist),
        ipod.text(track.album),
        ipod.text(track.title),
        track.track_nr,
        track.cd_nr,
        track.size,
    )


def album_key(track):
    album = ipod.text(track.album)
    if not album:
        return ("", "", key(track))
    artist = ipod.text(track.albumartist) or ipod.text(track.artist)
    if track.compilation:
        artist = "Compilations"
    return (artist.casefold(), album.casefold(), None)


def source_path(track):
    if track.mediatype not in (0, ipod.MEDIATYPE_AUDIO) or track.samplerate > MAX_SAMPLERATE:
        return None
    path = ipod.filename_on_ipod(track)
    if not path or os.path.islink(path):
        return None
    if os.path.splitext(path)[1].lower() not in AUDIO_EXTENSIONS:
        return None
    return path


def read_albums(database, present):
    albums = defaultdict(list)
    seen = set(present)
    for track in ipod.tracks_of(database):
        if key(track) in seen:
            continue
        path = source_path(track)
        if path:
            seen.add(key(track))
            albums[album_key(track)].append((track, path, os.path.getsize(path)))
    return albums


def select(albums, free, limit, rng):
    names = list(albums)
    rng.shuffle(names)
    chosen = []
    for name in names:
        if limit is not None and len(chosen) >= limit:
            break
        size = sum(size for _, _, size in albums[name])
        if size <= free:
            chosen.append(sorted(albums[name], key=lambda t: (t[0].cd_nr, t[0].track_nr)))
            free -= size
    return chosen


def music_size(mountpoint):
    music = os.path.join(mountpoint, "iPod_Control", "Music")
    return sum(
        os.path.getsize(os.path.join(folder, name))
        for folder, _, names in os.walk(music)
        for name in names
    )


def wipe(mountpoint):
    control = os.path.join(mountpoint, "iPod_Control")
    for folder in ("Music", "Artwork"):
        shutil.rmtree(os.path.join(control, folder), ignore_errors=True)
    for name in ("iTunesDB", "iTunesSD", "Play Counts"):
        Path(control, "iTunes", name).unlink(missing_ok=True)


def run(args):
    if os.path.samefile(args.source, args.target):
        sys.exit("Source and target are the same place.")
    source = ipod.parse(args.source)

    has_database = os.path.exists(os.path.join(args.target, "iPod_Control", "iTunes", "iTunesDB"))
    if args.refill and not args.dry_run:
        wipe(args.target)
        has_database = False
    if not has_database and not args.dry_run:
        ipod.init(args.target, args.name)

    target = None
    if not args.dry_run or (has_database and not args.refill):
        target = ipod.parse(args.target)
    present = [key(track) for track in ipod.tracks_of(target)] if target else []

    free = shutil.disk_usage(args.target).free
    if args.dry_run and args.refill:
        free += music_size(args.target)

    albums = read_albums(source, present)
    chosen = select(albums, free - MARGIN, args.albums, random.Random(args.seed))
    count = sum(len(album) for album in chosen)
    size = sum(size for album in chosen for _, _, size in album)
    print(
        f"{len(present)} songs already on the target. "
        f"Adding {len(chosen)} albums, {count} songs, {size / 1e9:.2f} GB."
    )

    for number, album in enumerate(chosen, 1):
        first = album[0][0]
        print(
            f"[{number}/{len(chosen)}] {ipod.text(first.artist)} - "
            f"{ipod.text(first.album) or ipod.text(first.title)} ({len(album)} songs)"
        )
        if args.dry_run:
            continue
        for track, path, _ in album:
            ipod.add_track(target, ipod.fields_of(track), path)
        ipod.write(target)

    print("Dry run: nothing was written." if args.dry_run else "Done.")


def main():
    parser = argparse.ArgumentParser(description="Copy random whole albums between iPods.")
    parser.add_argument("--source", default="/ipods/classic")
    parser.add_argument("--target", default="/ipods/nano")
    parser.add_argument("--dry-run", action="store_true", help="show the selection, write nothing")
    parser.add_argument("--refill", action="store_true", help="empty the target first")
    parser.add_argument("--albums", type=int, metavar="N", help="copy at most N albums")
    parser.add_argument("--name", default="nano", help="name for a newly created iPod database")
    parser.add_argument("--seed", type=int, help="repeat the same random selection")
    try:
        run(parser.parse_args())
    except RuntimeError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
