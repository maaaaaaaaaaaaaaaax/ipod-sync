import subprocess

import pytest

from ipod_sync import media


def verdict(path):
    return media.problem(media.probe(path), path.suffix)


def test_accepts_mp3_and_reads_tags(tmp_path, make_song):
    info = media.probe(make_song(tmp_path / "a.mp3", "-ar", "44100"))
    assert media.problem(info, ".mp3") is None
    fields = media.fields(info, {"name": "a.mp3"})
    assert (fields["title"], fields["artist"]) == ("Tone", "Band")
    assert (fields["track_nr"], fields["tracks"]) == (3, 9)
    assert fields["filetype"] == "MPEG audio file"


def test_accepts_m4a(tmp_path, make_song):
    assert verdict(make_song(tmp_path / "a.m4a", "-c:a", "aac")) is None


def test_falls_back_to_telegram_names(tmp_path):
    song = tmp_path / "b.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(song)], check=True
    )
    fields = media.fields(media.probe(song), {"name": "b.mp3", "performer": "Them"})
    assert (fields["title"], fields["artist"]) == ("b", "Them")


@pytest.mark.parametrize(
    "name, options, reason",
    [
        ("high.m4a", ["-c:a", "alac", "-ar", "96000"], "sample rate above 48 kHz"),
        ("wrong.mp3", ["-f", "mp4", "-c:a", "aac"], "file type does not match its name"),
        ("mp3inside.m4a", ["-f", "mp4", "-c:a", "libmp3lame"], "unsupported codec mp3"),
    ],
)
def test_rejects(tmp_path, make_song, name, options, reason):
    assert verdict(make_song(tmp_path / name, *options)) == reason


def test_rejects_text_renamed_to_mp3(tmp_path):
    fake = tmp_path / "fake.mp3"
    fake.write_text("hello")
    assert verdict(fake) == "not a readable audio file"


def test_numbers_are_bounded():
    assert media.number("123456789") == 0
    assert media.number("2001-05-01") == 2001
    assert media.number("x") == 0
    assert media.total("1/2") == 2


@pytest.mark.parametrize(
    "extension, codec", [(".mp3", "libmp3lame"), (".m4a", "aac"), (".m4a", "alac")]
)
def test_remux_keeps_known_tags_only(tmp_path, make_song, extension, codec):
    song = make_song(tmp_path / f"in{extension}", "-c:a", codec, "-metadata", "comment=evil")
    fields = media.fields(media.probe(song), {"name": song.name})
    clean = tmp_path / f"out{extension}"
    assert media.remux(song, clean, fields)
    info = media.probe(clean)
    assert media.problem(info, extension) is None
    assert media.tag_values(media.fields(info, {"name": song.name})) == media.tag_values(fields)
    assert "comment" not in info["format"].get("tags", {})


def test_remux_drops_cover_art(tmp_path, make_song):
    cover = tmp_path / "cover.png"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=8x8", "-frames:v", "1"]
    subprocess.run([*command, str(cover)], check=True)
    song = make_song(tmp_path / "plain.mp3")
    with_cover = tmp_path / "cover.mp3"
    command = ["ffmpeg", "-v", "error", "-i", str(song), "-i", str(cover), "-map", "0", "-map", "1"]
    command += ["-c", "copy", "-disposition:v", "attached_pic", str(with_cover)]
    subprocess.run(command, check=True)
    clean = tmp_path / "out.mp3"
    assert media.remux(with_cover, clean, media.fields(media.probe(with_cover), {"name": "x.mp3"}))
    assert len(media.probe(clean)["streams"]) == 1


@pytest.mark.parametrize(
    "options",
    [["-ar", "44100"], ["-ar", "16000", "-ac", "1", "-b:a", "8k"], ["-ar", "8000", "-q:a", "9"]],
)
def test_mp3_frames_cover_the_whole_file(tmp_path, make_song, options):
    song = make_song(tmp_path / "in.mp3", "-c:a", "libmp3lame", *options)
    clean = tmp_path / "out.mp3"
    assert media.remux(song, clean, media.fields(media.probe(song), {"name": "in.mp3"}))
    data = clean.read_bytes()
    end, seconds = media.mp3_frames(data, media.id3_length(data))
    assert end == len(data)
    assert seconds >= float(media.probe(clean)["format"]["duration"])
