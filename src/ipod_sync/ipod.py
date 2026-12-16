import os

from _gpod import ffi, lib

MEDIATYPE_AUDIO = 0x0001
TEXT_FIELDS = ("title", "artist", "album", "albumartist", "composer", "genre", "filetype")
NUMBER_FIELDS = (
    "track_nr",
    "tracks",
    "cd_nr",
    "cds",
    "year",
    "tracklen",
    "bitrate",
    "samplerate",
    "size",
    "compilation",
)


def text(pointer):
    return ffi.string(pointer).decode("utf-8", "replace") if pointer else ""


def check(ok, error, action):
    if ok:
        return
    reason = text(error[0].message) if error[0] else "unknown error"
    if error[0]:
        lib.g_error_free(error[0])
    raise RuntimeError(f"{action} failed: {reason}")


def parse(mountpoint):
    error = ffi.new("GError **")
    database = lib.itdb_parse(os.fsencode(mountpoint), error)
    check(database, error, f"Reading the iPod database in {mountpoint}")
    return database


def init(mountpoint, name):
    error = ffi.new("GError **")
    ok = lib.itdb_init_ipod(os.fsencode(mountpoint), ffi.NULL, name.encode(), error)
    check(ok, error, "Creating the iPod database")


def write(database):
    error = ffi.new("GError **")
    check(lib.itdb_write(database, error), error, "Writing the iPod database")


def free(database):
    lib.itdb_free(database)


def tracks_of(database):
    node = database.tracks
    while node:
        yield ffi.cast("Itdb_Track *", node.data)
        node = node.next


def filename_on_ipod(track):
    pointer = lib.itdb_filename_on_ipod(track)
    return os.fsdecode(ffi.string(pointer)) if pointer else None


def fields_of(track):
    fields = {field: text(getattr(track, field)) for field in TEXT_FIELDS}
    fields.update({field: getattr(track, field) for field in NUMBER_FIELDS})
    return fields


def add_track(database, fields, path):
    track = lib.itdb_track_new()
    for field in TEXT_FIELDS:
        if fields.get(field):
            setattr(track, field, lib.g_strdup(fields[field].encode()))
    for field in NUMBER_FIELDS:
        setattr(track, field, fields.get(field) or 0)
    track.mediatype = MEDIATYPE_AUDIO
    lib.itdb_track_add(database, track, -1)
    lib.itdb_playlist_add_track(lib.itdb_playlist_mpl(database), track, -1)
    error = ffi.new("GError **")
    ok = lib.itdb_cp_track_to_ipod(track, os.fsencode(path), error)
    check(ok, error, f"Copying {path}")
