import subprocess
import sys

import pytest

from ipod_sync import ipod, jobs, writer

FIELDS = {"title": "Song", "artist": "Band", "album": "Record", "track_nr": 1, "size": 5}


def fake_ipod(path):
    path.mkdir()
    ipod.init(path, path.name)
    return path


def titles(mountpoint):
    database = ipod.parse(mountpoint)
    found = [ipod.fields_of(track)["title"] for track in ipod.tracks_of(database)]
    ipod.free(database)
    return found


@pytest.fixture
def folders(tmp_path, monkeypatch):
    for name in ("checked", "results", "ipods"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(jobs, "CHECKED", tmp_path / "checked")
    monkeypatch.setattr(jobs, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(writer, "IPODS", tmp_path / "ipods")
    return tmp_path


def submit(folders, fields=FIELDS, name="song.mp3"):
    meta_path = folders / "checked" / "job1.json"
    meta_path.with_suffix(".mp3").write_bytes(b"audio")
    jobs.save(meta_path, {"message_id": 7, "name": name, "ext": ".mp3", "fields": fields})
    writer.handle(meta_path)
    result = jobs.load(folders / "results" / "job1.json")
    (folders / "results" / "job1.json").unlink()
    assert list((folders / "checked").iterdir()) == []
    return result


def test_adds_song(folders):
    nano = fake_ipod(folders / "ipods" / "nano")
    result = submit(folders)
    assert result == {"message_id": 7, "text": "song.mp3\nnano: added"}
    assert titles(nano) == ["Song"]


def test_skips_duplicate(folders):
    nano = fake_ipod(folders / "ipods" / "nano")
    submit(folders)
    result = submit(folders, {**FIELDS, "title": "SONG"})
    assert result["text"] == "song.mp3\nnano: already there"
    assert titles(nano) == ["Song"]


def test_writes_to_every_ipod(folders):
    classic = fake_ipod(folders / "ipods" / "classic")
    nano = fake_ipod(folders / "ipods" / "nano")
    result = submit(folders)
    assert result["text"] == "song.mp3\nclassic: added\nnano: added"
    assert titles(classic) == titles(nano) == ["Song"]


def test_one_failing_ipod_does_not_stop_the_other(folders):
    broken = fake_ipod(folders / "ipods" / "broken")
    (broken / "iPod_Control" / "iTunes" / "iTunesDB").write_bytes(b"garbage")
    nano = fake_ipod(folders / "ipods" / "nano")
    lines = submit(folders)["text"].splitlines()
    assert lines[1].startswith("broken: failed")
    assert lines[2] == "nano: added"
    assert titles(nano) == ["Song"]


def test_failed_copy_leaves_database_alone(folders):
    nano = fake_ipod(folders / "ipods" / "nano")
    meta_path = folders / "checked" / "job1.json"
    jobs.save(meta_path, {"message_id": 7, "name": "gone.mp3", "ext": ".mp3", "fields": FIELDS})
    writer.handle(meta_path)
    assert "nano: failed" in jobs.load(folders / "results" / "job1.json")["text"]
    assert titles(nano) == []
    assert list((folders / "checked").iterdir()) == []


def test_no_ipod(folders):
    (folders / "ipods" / "empty").mkdir()
    assert submit(folders)["text"] == "song.mp3\nno iPod mounted"


def test_copy_music_dry_run_and_copy(tmp_path):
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

    command = [sys.executable, "-m", "ipod_sync.copy_music"]
    command += ["--source", str(source), "--target", str(target)]
    dry = subprocess.run([*command, "--dry-run"], capture_output=True, text=True, check=True)
    assert "Adding 1 albums, 2 songs" in dry.stdout
    assert not (target / "iPod_Control").exists()
    subprocess.run(command, capture_output=True, check=True)
    assert titles(target) == ["Song", "Song"]
    again = subprocess.run(command, capture_output=True, text=True, check=True)
    assert "Adding 0 albums" in again.stdout
