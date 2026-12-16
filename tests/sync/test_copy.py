import subprocess
import sys

from ipod_sync import ipod

FIELDS = {"title": "Song", "artist": "Band", "album": "Record", "track_nr": 1, "size": 5}


def test_dry_run_and_copy(tmp_path, fake_ipod, titles):
    source = fake_ipod(tmp_path / "source")
    target = tmp_path / "target"
    target.mkdir()
    database = ipod.parse(source)
    for number in (1, 2):
        song = tmp_path / f"{number}.mp3"
        song.write_bytes(b"audio")
        ipod.add_track(database, {**FIELDS, "track_nr": number, "samplerate": 44100}, song)
    ipod.write(database)
    ipod.free(database)

    command = [sys.executable, "-m", "ipod_sync.sync.copy"]
    command += ["--source", str(source), "--target", str(target)]
    dry = subprocess.run([*command, "--dry-run"], capture_output=True, text=True, check=True)
    assert "Adding 1 albums, 2 songs" in dry.stdout
    assert not (target / "iPod_Control").exists()
    subprocess.run(command, capture_output=True, check=True)
    assert titles(target) == ["Song", "Song"]
    again = subprocess.run(command, capture_output=True, text=True, check=True)
    assert "Adding 0 albums" in again.stdout
