import subprocess

import pytest

from ipod_sync import check


def make(path, *options):
    tone = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    tags = ["-metadata", "title=Tone", "-metadata", "artist=Band", "-metadata", "track=3/9"]
    command = ["ffmpeg", "-v", "error", "-y", *tone, *options, *tags, str(path)]
    subprocess.run(command, check=True)
    return path


def verdict(path):
    return check.problem(check.probe(path), path.suffix)


def test_accepts_mp3_and_reads_tags(tmp_path):
    song = make(tmp_path / "a.mp3", "-ar", "44100")
    info = check.probe(song)
    assert check.problem(info, ".mp3") is None
    fields = check.fields(info, {"name": "a.mp3"}, 100)
    assert fields["title"] == "Tone"
    assert fields["artist"] == "Band"
    assert (fields["track_nr"], fields["tracks"]) == (3, 9)
    assert fields["filetype"] == "MPEG audio file"


def test_accepts_m4a(tmp_path):
    assert verdict(make(tmp_path / "a.m4a", "-c:a", "aac")) is None


def test_falls_back_to_telegram_names(tmp_path):
    song = tmp_path / "b.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(song)], check=True
    )
    fields = check.fields(check.probe(song), {"name": "b.mp3", "performer": "Them"}, 1)
    assert (fields["title"], fields["artist"]) == ("b", "Them")


@pytest.mark.parametrize(
    "name, options, reason",
    [
        ("high.m4a", ["-c:a", "alac", "-ar", "96000"], "sample rate above 48 kHz"),
        ("wrong.mp3", ["-f", "mp4", "-c:a", "aac"], "file type does not match its name"),
        ("mp3inside.m4a", ["-f", "mp4", "-c:a", "libmp3lame"], "unsupported codec mp3"),
    ],
)
def test_rejects(tmp_path, name, options, reason):
    assert verdict(make(tmp_path / name, *options)) == reason


def test_rejects_text_renamed_to_mp3(tmp_path):
    fake = tmp_path / "fake.mp3"
    fake.write_text("hello")
    assert verdict(fake) == "not a readable audio file"


def test_numbers_are_bounded():
    assert check.number("123456789") == 0
    assert check.number("2001-05-01") == 2001
    assert check.number("x") == 0
    assert check.total("1/2") == 2
