import subprocess

import pytest

from ipod_sync import media
from ipod_sync.bot import check, jobs

FAKE_FRAME = bytes([0xFF, 0xFB, 0x90, 0x64]) + b"FAKEDATA" * 51


@pytest.fixture
def folders(tmp_path, monkeypatch):
    for name in ("incoming", "checked", "results"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(jobs, name.upper(), tmp_path / name)
    return tmp_path


def submit(folders, write, extension=".mp3"):
    meta_path = folders / "incoming" / "job1.json"
    write(meta_path.with_suffix(extension))
    jobs.save(meta_path, {"message_id": 7, "name": f"song{extension}", "ext": extension})
    check.handle(meta_path)
    assert list((folders / "incoming").iterdir()) == []


def rejection(folders):
    assert list((folders / "checked").iterdir()) == []
    result = jobs.load(folders / "results" / "job1.json")
    assert result["name"] == "song.mp3"
    return result["rejected"]


def appended(make_song, data, *options):
    def write(path):
        make_song(path, *options)
        with path.open("ab") as file:
            file.write(data)

    return write


@pytest.mark.parametrize("extension, codec", [(".mp3", "libmp3lame"), (".m4a", "aac")])
def test_appended_data_is_removed(folders, make_song, extension, codec):
    junk = b"PK\x03\x04" + b"hidden" * 10000
    submit(folders, appended(make_song, junk, "-c:a", codec), extension)
    checked = folders / "checked"
    assert sorted(path.name for path in checked.iterdir()) == ["job1.json", f"job1{extension}"]
    assert b"hidden" not in (checked / f"job1{extension}").read_bytes()
    fields = jobs.load(checked / "job1.json")["fields"]
    assert fields["title"] == "Tone"
    assert 900 < fields["tracklen"] < 1200
    assert list((folders / "results").iterdir()) == []


def test_data_inside_the_audio_is_rejected(folders):
    def write(path):
        command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=6", str(path)]
        subprocess.run(command, check=True)
        data = path.read_bytes()
        path.write_bytes(data[: len(data) // 2] + b"hidden" * 5000 + data[len(data) // 2 :])

    submit(folders, write)
    assert rejection(folders) == "audio is interrupted by other data"


def test_fake_frames_are_rejected(folders, make_song):
    submit(folders, appended(make_song, FAKE_FRAME * 50))
    assert rejection(folders) == "audio does not decode cleanly"


def test_bad_file_is_rejected(folders):
    submit(folders, lambda path: path.write_text("hello"))
    assert rejection(folders) == "not a readable audio file"


def test_failed_cleaning_leaves_nothing(folders, make_song, monkeypatch):
    def broken(source, target, song):
        target.write_bytes(b"partial")
        return False

    monkeypatch.setattr(media, "remux", broken)
    submit(folders, make_song)
    assert rejection(folders) == "could not be cleaned"
