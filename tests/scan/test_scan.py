import shutil
import subprocess
from pathlib import Path

from ipod_sync.scan import scan


def build_ipod(root, make_song):
    music = root / "iPod_Control" / "Music" / "F00"
    music.mkdir(parents=True)
    (root / "iPod_Control" / "iTunes").mkdir()
    (root / "iPod_Control" / "iTunes" / "iTunesDB").write_bytes(b"mhbd" + bytes(100))
    make_song(music / "clean.mp3", "-write_id3v1", "1")
    make_song(music / "clean.m4a", "-c:a", "aac")
    make_song(music / "hi.m4a", "-c:a", "alac", "-ar", "96000")
    shutil.copy(music / "clean.mp3", music / "zip.mp3")
    with (music / "zip.mp3").open("ab") as file:
        file.write(b"PK\x03\x04" + bytes(10000))
    shutil.copy(music / "clean.m4a", music / "big.m4a")
    with (music / "big.m4a").open("ab") as file:
        file.write(bytes(300 * 1024))
    (music / "program.mp3").write_bytes(b"MZ" + bytes(100))
    (music / "text.m4a").write_text("hello")
    (music / "notes.txt").write_text("hello")
    (root / "Notes").mkdir()
    (root / "Notes" / "todo.txt").write_text("milk")
    return root


def test_flags_only_bad_files(tmp_path, make_song):
    results = scan.scan(build_ipod(tmp_path / "nano", make_song))
    found = {str(Path(path).name): (category, detail) for category, path, detail in results}
    assert found["clean.mp3"] == ("audio", "")
    assert found["clean.m4a"] == ("audio", "")
    assert found["iTunesDB"][0] == "system"
    assert found["todo.txt"][0] == "other"
    assert found["hi.m4a"] == ("refused", "sample rate above 48 kHz")
    assert found["zip.mp3"] == ("suspicious", "10132 bytes are not audio")
    assert found["big.m4a"][0] == "suspicious"
    assert found["program.mp3"] == ("suspicious", "starts like a Windows program")
    assert found["text.m4a"] == ("suspicious", "not a readable media file")
    assert found["notes.txt"] == ("suspicious", "not a media file name in the music folder")


def test_report_lists_suspicious_files(tmp_path, make_song):
    results = scan.scan(build_ipod(tmp_path / "nano", make_song))
    text, overview, suspicious = scan.report("nano", results, "2026-12-16 20:00")
    assert overview.startswith("10 files: 5 suspicious, 1 refused, 1 other, 1 system, 2 audio")
    assert suspicious == 5
    assert "## Suspicious\niPod_Control/Music/F00/big.m4a" in text
    assert "clean.mp3" not in text
    assert text.endswith("RESULT: suspicious files, see above.\n")


def mp3(tmp_path, make_song):
    return make_song(tmp_path / "song.mp3", "-t", "1").read_bytes()


def test_mp3_with_two_id3_tags_and_padding_is_clean(tmp_path, make_song):
    data = mp3(tmp_path, make_song)
    second = b"ID3\x03\x00\x00\x00\x00\x00\x0a" + bytes(10)
    assert scan.mp3_extra(second + data + bytes(500)) == 0


def test_one_broken_byte_counts_only_the_broken_frame(tmp_path, make_song):
    data = bytearray(mp3(tmp_path, make_song))
    middle = len(data) // 2
    data[middle:middle] = b"X"
    assert 0 < scan.mp3_extra(bytes(data)) < scan.MP3_SLACK


def test_fake_ape_footer_hides_nothing(tmp_path, make_song):
    footer = b"APETAGEX" + bytes(4) + (0xFFFFFFF0).to_bytes(4, "little") + bytes(16)
    assert scan.mp3_extra(mp3(tmp_path, make_song) + b"hidden" * 10000 + footer) >= 60000


def test_long_low_bitrate_podcast_is_not_flagged(tmp_path):
    podcast = tmp_path / "podcast.m4a"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anoisesrc=d=1800:a=0.1"]
    command += ["-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "16k", str(podcast)]
    subprocess.run(command, check=True)
    assert scan.hidden_bytes(podcast, ".m4a") == 0


def test_macos_metadata_is_other(tmp_path):
    music = tmp_path / "iPod_Control" / "Music"
    music.mkdir(parents=True)
    (music / "._song.mp3").write_bytes(b"\x00\x05\x16\x07")
    assert scan.scan(tmp_path)[0][0] == "other"
