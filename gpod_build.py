"""Build the `_gpod` cffi binding for libgpod (bookworm has no Python 3 bindings)."""
import subprocess

from cffi import FFI


def pkg_config(flag):
    return subprocess.check_output(["pkg-config", flag, "libgpod-1.0"], text=True).split()


ffi = FFI()
ffi.cdef("""
typedef struct _GList { void *data; struct _GList *next; ...; } GList;
typedef struct { char *message; ...; } GError;
typedef struct { GList *tracks; ...; } Itdb_iTunesDB;
typedef struct { ...; } Itdb_Playlist;
typedef struct {
    char *title, *artist, *album, *albumartist, *composer, *genre, *filetype;
    int32_t track_nr, tracks, cd_nr, cds, year, tracklen, bitrate;
    uint32_t size, mediatype;
    uint16_t samplerate;
    uint8_t compilation;
    ...;
} Itdb_Track;

Itdb_iTunesDB *itdb_parse(const char *mountpoint, GError **error);
int itdb_init_ipod(const char *mountpoint, const char *model, const char *name, GError **error);
int itdb_write(Itdb_iTunesDB *itdb, GError **error);
void itdb_free(Itdb_iTunesDB *itdb);
char *itdb_filename_on_ipod(Itdb_Track *track);
Itdb_Track *itdb_track_new(void);
void itdb_track_add(Itdb_iTunesDB *itdb, Itdb_Track *track, int32_t pos);
void itdb_track_remove(Itdb_Track *track);
Itdb_Playlist *itdb_playlist_mpl(Itdb_iTunesDB *itdb);
void itdb_playlist_add_track(Itdb_Playlist *pl, Itdb_Track *track, int32_t pos);
void itdb_playlist_remove_track(Itdb_Playlist *pl, Itdb_Track *track);
int itdb_cp_track_to_ipod(Itdb_Track *track, const char *filename, GError **error);
char *g_strdup(const char *str);
""")
ffi.set_source(
    "_gpod",
    "#include <gpod/itdb.h>",
    extra_compile_args=pkg_config("--cflags"),
    extra_link_args=pkg_config("--libs"),
)
ffi.compile()
