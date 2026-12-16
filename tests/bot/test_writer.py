import pytest

from ipod_sync.bot import jobs, writer

FIELDS = {"title": "Song", "artist": "Band", "album": "Record", "track_nr": 1, "size": 5}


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


def test_adds_song(folders, fake_ipod, titles):
    nano = fake_ipod(folders / "ipods" / "nano")
    result = submit(folders)
    assert result["ipods"] == {"nano": {"status": "added"}}
    assert result["song"] == {
        "title": "Song",
        "artist": "Band",
        "album": "Record",
        "albumartist": "",
    }
    assert result["stats"]["nano"]["songs"] == 1
    assert result["stats"]["nano"]["free"] > 0
    assert titles(nano) == ["Song"]


def test_skips_duplicate(folders, fake_ipod, titles):
    nano = fake_ipod(folders / "ipods" / "nano")
    submit(folders)
    result = submit(folders, {**FIELDS, "title": "SONG"})
    assert result["ipods"] == {"nano": {"status": "already there"}}
    assert titles(nano) == ["Song"]


def test_writes_to_every_ipod(folders, fake_ipod, titles):
    classic = fake_ipod(folders / "ipods" / "classic")
    nano = fake_ipod(folders / "ipods" / "nano")
    result = submit(folders)
    assert result["ipods"] == {"classic": {"status": "added"}, "nano": {"status": "added"}}
    assert titles(classic) == titles(nano) == ["Song"]


def test_one_failing_ipod_does_not_stop_the_other(folders, fake_ipod, titles):
    broken = fake_ipod(folders / "ipods" / "broken")
    (broken / "iPod_Control" / "iTunes" / "iTunesDB").write_bytes(b"garbage")
    nano = fake_ipod(folders / "ipods" / "nano")
    result = submit(folders)
    assert result["ipods"]["broken"]["status"] == "failed"
    assert result["ipods"]["nano"] == {"status": "added"}
    assert list(result["stats"]) == ["nano"]
    assert titles(nano) == ["Song"]


def test_failed_copy_leaves_database_alone(folders, fake_ipod, titles):
    nano = fake_ipod(folders / "ipods" / "nano")
    meta_path = folders / "checked" / "job1.json"
    jobs.save(meta_path, {"message_id": 7, "name": "gone.mp3", "ext": ".mp3", "fields": FIELDS})
    writer.handle(meta_path)
    assert jobs.load(folders / "results" / "job1.json")["ipods"]["nano"]["status"] == "failed"
    assert titles(nano) == []
    assert list((folders / "checked").iterdir()) == []


def test_no_ipod(folders):
    (folders / "ipods" / "empty").mkdir()
    assert submit(folders)["rejected"] == "no iPod mounted"
