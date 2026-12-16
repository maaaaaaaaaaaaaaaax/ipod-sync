"""Copy random whole albums from one iPod to another. Only the target is written."""
import argparse
import os
import random
import shutil
import sys
from collections import defaultdict

from _gpod import ffi, lib

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".aif", ".aiff"}  # .m4p is DRM
MEDIATYPE_AUDIO = 0x0001
MAX_SAMPLERATE = 48000  # the nano 2nd gen can't play more
MARGIN = 50 * 1024 * 1024  # left free for the database
TEXT_FIELDS = ("title", "artist", "album", "albumartist", "composer", "genre", "filetype")
NUMBER_FIELDS = ("track_nr", "tracks", "cd_nr", "cds", "year", "tracklen",
                 "bitrate", "samplerate", "size", "compilation")


def text(pointer):
    return ffi.string(pointer).decode("utf-8", "replace") if pointer else ""


def check(ok, error, action):
    if not ok:
        reason = text(error[0].message) if error[0] else "unknown error"
        sys.exit(f"{action} failed: {reason}")


def parse(mountpoint):
    error = ffi.new("GError **")
    database = lib.itdb_parse(mountpoint.encode(), error)
    check(database, error, f"Reading the iPod database in {mountpoint}")
    return database


def tracks_of(database):
    node = database.tracks
    while node:
        yield ffi.cast("Itdb_Track *", node.data)
        node = node.next


def key(track):
    """Identifies the same song on both iPods."""
    return (text(track.artist), text(track.album), text(track.title),
            track.track_nr, track.cd_nr, track.size)


def album_key(track):
    album = text(track.album)
    if not album:
        return ("", "", key(track))  # no album tag: treat as a single
    artist = "Compilations" if track.compilation else text(track.albumartist) or text(track.artist)
    return (artist.casefold(), album.casefold(), None)


def source_path(track):
    """Path of a playable music file on the source, or None."""
    if track.mediatype not in (0, MEDIATYPE_AUDIO) or track.samplerate > MAX_SAMPLERATE:
        return None
    pointer = lib.itdb_filename_on_ipod(track)
    if not pointer:
        return None
    path = os.fsdecode(ffi.string(pointer))  # not freed: a few MB at most
    if os.path.splitext(path)[1].lower() not in AUDIO_EXTENSIONS or os.path.islink(path):
        return None
    return path


def read_albums(database, present):
    """Albums on the source, holding only the songs the target doesn't have yet."""
    albums = defaultdict(list)
    seen = set(present)
    for track in tracks_of(database):
        if key(track) in seen:
            continue
        path = source_path(track)
        if path:
            seen.add(key(track))
            albums[album_key(track)].append((track, path, os.path.getsize(path)))
    return albums


def select(albums, free, limit, rng):
    """Random albums that fit completely into `free` bytes."""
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
    return sum(os.path.getsize(os.path.join(folder, name))
               for folder, _, names in os.walk(music) for name in names)


def wipe(mountpoint):
    control = os.path.join(mountpoint, "iPod_Control")
    for folder in ("Music", "Artwork"):
        shutil.rmtree(os.path.join(control, folder), ignore_errors=True)
    for name in ("iTunesDB", "iTunesSD", "Play Counts"):
        try:
            os.remove(os.path.join(control, "iTunes", name))
        except FileNotFoundError:
            pass


def init(mountpoint, name):
    error = ffi.new("GError **")
    ok = lib.itdb_init_ipod(mountpoint.encode(), ffi.NULL, name.encode(), error)
    check(ok, error, "Creating the iPod database")


def add_track(database, source, path):
    track = lib.itdb_track_new()
    for field in TEXT_FIELDS:
        value = getattr(source, field)
        if value:
            setattr(track, field, lib.g_strdup(value))
    for field in NUMBER_FIELDS:
        setattr(track, field, getattr(source, field))
    track.mediatype = MEDIATYPE_AUDIO
    lib.itdb_track_add(database, track, -1)
    master = lib.itdb_playlist_mpl(database)
    lib.itdb_playlist_add_track(master, track, -1)
    error = ffi.new("GError **")
    check(lib.itdb_cp_track_to_ipod(track, os.fsencode(path), error), error, f"Copying {path}")


def write(database):
    error = ffi.new("GError **")
    check(lib.itdb_write(database, error), error, "Writing the iPod database")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="/source")
    parser.add_argument("--target", default="/target")
    parser.add_argument("--dry-run", action="store_true", help="show the selection, write nothing")
    parser.add_argument("--refill", action="store_true", help="empty the target first")
    parser.add_argument("--albums", type=int, metavar="N", help="copy at most N albums")
    parser.add_argument("--name", default="nano", help="name for a newly created iPod database")
    parser.add_argument("--seed", type=int, help="repeat the same random selection")
    args = parser.parse_args()

    if os.path.samefile(args.source, args.target):
        sys.exit("Source and target are the same place.")
    source = parse(args.source)  # before any change to the target

    has_database = os.path.exists(os.path.join(args.target, "iPod_Control", "iTunes", "iTunesDB"))
    if args.refill and not args.dry_run:
        wipe(args.target)
        has_database = False
    if not has_database and not args.dry_run:
        init(args.target, args.name)

    target = None
    if has_database and not (args.dry_run and args.refill):
        target = parse(args.target)
    elif not args.dry_run:
        target = parse(args.target)
    present = [key(track) for track in tracks_of(target)] if target else []

    free = shutil.disk_usage(args.target).free
    if args.dry_run and args.refill:
        free += music_size(args.target)

    albums = read_albums(source, present)
    chosen = select(albums, free - MARGIN, args.albums, random.Random(args.seed))
    count = sum(len(album) for album in chosen)
    size = sum(size for album in chosen for _, _, size in album)
    print(f"{len(present)} songs already on the target. "
          f"Adding {len(chosen)} albums, {count} songs, {size / 1e9:.2f} GB.")

    for number, album in enumerate(chosen, 1):
        first = album[0][0]
        print(f"[{number}/{len(chosen)}] {text(first.artist)} - "
              f"{text(first.album) or text(first.title)} ({len(album)} songs)")
        if args.dry_run:
            continue
        for track, path, _ in album:
            add_track(target, track, path)
        write(target)  # after every album, so an interruption loses at most one

    print("Dry run: nothing was written." if args.dry_run else "Done.")


if __name__ == "__main__":
    main()
