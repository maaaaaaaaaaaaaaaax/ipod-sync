import importlib.util
import subprocess

import pytest

collect_ignore = [] if importlib.util.find_spec("_gpod") else ["sync", "bot/test_writer.py"]


@pytest.fixture
def fake_ipod():
    from ipod_sync import ipod

    def make(path):
        path.mkdir()
        ipod.init(path, path.name)
        return path

    return make


@pytest.fixture
def titles():
    from ipod_sync import ipod

    def read(mountpoint):
        database = ipod.parse(mountpoint)
        found = [ipod.fields_of(track)["title"] for track in ipod.tracks_of(database)]
        ipod.free(database)
        return found

    return read


@pytest.fixture
def make_song():
    def make(path, *options):
        tone = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
        tags = ["-metadata", "title=Tone", "-metadata", "artist=Band", "-metadata", "track=3/9"]
        command = ["ffmpeg", "-v", "error", "-y", *tone, *options, *tags, str(path)]
        subprocess.run(command, check=True)
        return path

    return make
