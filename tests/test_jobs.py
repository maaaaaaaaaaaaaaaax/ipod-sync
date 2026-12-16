import pytest

from ipod_sync import jobs


def test_move_and_remove(tmp_path):
    incoming, checked = tmp_path / "incoming", tmp_path / "checked"
    incoming.mkdir()
    checked.mkdir()
    meta_path = incoming / "job.json"
    meta_path.with_suffix(".mp3").write_bytes(b"audio")
    jobs.save(meta_path, {"ext": ".mp3"})
    assert jobs.pending(incoming) == [meta_path]
    jobs.move(meta_path, jobs.load(meta_path), checked)
    assert list(incoming.iterdir()) == []
    assert sorted(path.name for path in checked.iterdir()) == ["job.json", "job.mp3"]
    jobs.remove(checked / "job.json")
    assert list(checked.iterdir()) == []


def test_rejects_unknown_extension(tmp_path):
    with pytest.raises(ValueError):
        jobs.audio_of(tmp_path / "job.json", {"ext": "/../../etc"})
