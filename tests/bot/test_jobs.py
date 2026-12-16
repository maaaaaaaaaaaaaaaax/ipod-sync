import pytest

from ipod_sync.bot import jobs


def test_save_pending_and_remove(tmp_path):
    meta_path = tmp_path / "job.json"
    meta_path.with_suffix(".mp3").write_bytes(b"audio")
    jobs.save(meta_path, {"ext": ".mp3"})
    assert jobs.pending(tmp_path) == [meta_path]
    jobs.remove(meta_path)
    assert list(tmp_path.iterdir()) == []


def test_rejects_unknown_extension(tmp_path):
    with pytest.raises(ValueError):
        jobs.audio_of(tmp_path / "job.json", {"ext": "/../../etc"})


def test_dropped_job_still_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "RESULTS", tmp_path)
    meta_path = tmp_path / "incoming" / "job.json"
    meta_path.parent.mkdir()
    jobs.save(meta_path, {"message_id": 3, "name": "a.mp3", "ext": ".mp3"})
    jobs.drop(meta_path, RuntimeError("boom"))
    assert not meta_path.exists()
    assert jobs.load(tmp_path / "job.json") == {
        "message_id": 3,
        "name": "a.mp3",
        "rejected": "internal error (boom)",
    }
