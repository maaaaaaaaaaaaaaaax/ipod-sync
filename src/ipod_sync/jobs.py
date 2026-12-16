import json
import os
import shutil
from pathlib import Path

ROOT = Path(os.environ.get("JOBS_DIR", "/jobs"))
INCOMING = ROOT / "incoming"
CHECKED = ROOT / "checked"
RESULTS = ROOT / "results"
EXTENSIONS = (".mp3", ".m4a")


def save(path, data):
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(data))
    temporary.replace(path)


def load(path):
    return json.loads(path.read_text())


def pending(folder):
    return sorted(folder.glob("*.json"), key=lambda path: path.stat().st_mtime)


def audio_of(meta_path, meta):
    if meta.get("ext") not in EXTENSIONS:
        raise ValueError(f"unexpected extension {meta.get('ext')!r}")
    return meta_path.with_suffix(meta["ext"])


def move(meta_path, meta, folder):
    target = folder / meta_path.name
    try:
        shutil.copyfile(audio_of(meta_path, meta), audio_of(target, meta))
        save(target, meta)
    except Exception:
        remove(target)
        raise
    remove(meta_path)


def remove(meta_path):
    for extension in EXTENSIONS:
        meta_path.with_suffix(extension).unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)


def report(meta_path, meta, text):
    save(RESULTS / meta_path.name, {"message_id": meta.get("message_id"), "text": text})
