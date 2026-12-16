import json
import re
import subprocess
import time
from pathlib import Path

from ipod_sync import jobs

CLAMD_CONFIG = "/app/clamd.conf"
CODECS = {".mp3": {"mp3"}, ".m4a": {"aac", "alac"}}
FORMATS = {".mp3": "mp3", ".m4a": "mp4"}
FILETYPES = {"mp3": "MPEG audio file", "aac": "AAC audio file", "alac": "Apple Lossless audio file"}


def probe(path):
    command = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format"]
    result = subprocess.run([*command, str(path)], capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        return None
    return json.loads(result.stdout)


def problem(info, extension):
    if not info:
        return "not a readable audio file"
    streams = info.get("streams", [])
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    covers = [stream for stream in streams if stream.get("disposition", {}).get("attached_pic")]
    if len(audio) != 1 or len(audio) + len(covers) != len(streams):
        return "must contain exactly one audio stream"
    stream = audio[0]
    if FORMATS[extension] not in info.get("format", {}).get("format_name", "").split(","):
        return "file type does not match its name"
    if stream.get("codec_name") not in CODECS[extension]:
        return f"unsupported codec {stream.get('codec_name')}"
    if int(stream.get("sample_rate", 0)) > 48000:
        return "sample rate above 48 kHz"
    if stream.get("channels") not in (1, 2):
        return "more than two channels"
    if stream["codec_name"] == "alac" and stream.get("bits_per_raw_sample") != "16":
        return "Apple Lossless must be 16-bit"
    if not 0 < float(info["format"].get("duration", 0)) < 86400:
        return "no playable audio or longer than a day"
    return None


def number(value):
    match = re.match(r"\s*(\d{1,4})(?!\d)", str(value or ""))
    return int(match.group(1)) if match else 0


def total(value):
    match = re.match(r"\s*\d+\s*/\s*(\d{1,4})(?!\d)", str(value or ""))
    return int(match.group(1)) if match else 0


def fields(info, meta, size):
    tags = {key.lower(): str(value)[:255] for key, value in info["format"].get("tags", {}).items()}
    stream = next(stream for stream in info["streams"] if stream.get("codec_type") == "audio")
    bitrate = int(stream.get("bit_rate") or info["format"].get("bit_rate") or 0)
    return {
        "title": tags.get("title") or meta.get("title") or Path(meta["name"]).stem,
        "artist": tags.get("artist") or meta.get("performer") or "Unknown Artist",
        "album": tags.get("album", ""),
        "albumartist": tags.get("album_artist", ""),
        "composer": tags.get("composer", ""),
        "genre": tags.get("genre", ""),
        "filetype": FILETYPES[stream["codec_name"]],
        "track_nr": number(tags.get("track")),
        "tracks": total(tags.get("track")),
        "cd_nr": number(tags.get("disc")),
        "cds": total(tags.get("disc")),
        "year": number(tags.get("date")),
        "tracklen": int(float(info["format"]["duration"]) * 1000),
        "bitrate": min(bitrate // 1000, 100000),
        "samplerate": int(stream["sample_rate"]),
        "size": size,
        "compilation": 1 if tags.get("compilation") == "1" else 0,
    }


def virus(path):
    command = ["clamdscan", f"--config-file={CLAMD_CONFIG}", "--no-summary", "--infected"]
    result = subprocess.run([*command, str(path)], capture_output=True, text=True, timeout=300)
    if result.returncode == 0:
        return None
    if result.returncode == 1:
        return f"virus scanner flagged it: {result.stdout.strip()}"
    return "virus scan failed"


def handle(meta_path):
    meta = jobs.load(meta_path)
    try:
        path = jobs.audio_of(meta_path, meta)
        reason = virus(path)
        if not reason:
            info = probe(path)
            reason = problem(info, meta["ext"])
        if not reason:
            meta["fields"] = fields(info, meta, path.stat().st_size)
            jobs.move(meta_path, meta, jobs.CHECKED)
            return
    except Exception as error:
        reason = f"check failed ({error})"
    jobs.report(meta_path, meta, f"{meta.get('name')}\nrejected: {reason}")
    jobs.remove(meta_path)


def main():
    while True:
        for meta_path in jobs.pending(jobs.INCOMING):
            try:
                handle(meta_path)
            except Exception as error:
                print(f"Dropped {meta_path.name}: {error}")
                jobs.remove(meta_path)
        time.sleep(1)


if __name__ == "__main__":
    main()
