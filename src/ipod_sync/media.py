import json
import os
import re
import subprocess
from pathlib import Path

CODECS = {".mp3": {"mp3"}, ".m4a": {"aac", "alac"}}
FORMATS = {".mp3": "mp3", ".m4a": "mp4"}
MUXERS = {".mp3": ["-f", "mp3", "-id3v2_version", "3"], ".m4a": ["-f", "ipod"]}
FILETYPES = {"mp3": "MPEG audio file", "aac": "AAC audio file", "alac": "Apple Lossless audio file"}
MPEG1_BITRATES = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
MPEG2_BITRATES = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
MP3_BITRATES = {3: MPEG1_BITRATES, 2: MPEG2_BITRATES, 0: MPEG2_BITRATES}
EXTRADATA = {"aac": range(17), "alac": (24, 36), "mp3": (0,)}
MP3_SAMPLERATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
TAGS = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "albumartist": "album_artist",
    "composer": "composer",
    "genre": "genre",
}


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
    if int(stream.get("extradata_size", 0)) not in EXTRADATA[stream["codec_name"]]:
        return "unexpected codec data"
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


def fields(info, meta):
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
        "compilation": 1 if tags.get("compilation") == "1" else 0,
    }


def fraction(number, count):
    return f"{number}/{count}" if count else str(number)


def tag_values(song):
    tags = {name: song[key] for key, name in TAGS.items() if song.get(key)}
    if song["track_nr"]:
        tags["track"] = fraction(song["track_nr"], song["tracks"])
    if song["cd_nr"]:
        tags["disc"] = fraction(song["cd_nr"], song["cds"])
    if song["year"]:
        tags["date"] = str(song["year"])
    if song["compilation"]:
        tags["compilation"] = "1"
    return tags


def remux(source, target, song):
    tags = [
        option
        for key, value in tag_values(song).items()
        for option in ("-metadata", f"{key}={value}")
    ]
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(source)]
    command += ["-map", "0:a:0", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1"]
    command += ["-fflags", "+bitexact", *tags, *MUXERS[target.suffix], str(target)]
    return subprocess.run(command, capture_output=True, timeout=120).returncode == 0


def id3_length(data, offset=0):
    header = data[offset : offset + 10]
    if header[:3] != b"ID3" or len(header) < 10:
        return 0
    size = sum((byte & 0x7F) << (7 * (3 - index)) for index, byte in enumerate(header[6:10]))
    return 10 + size + (10 if header[5] & 0x10 else 0)


def mp3_frame(data, offset):
    header = data[offset : offset + 4]
    if len(header) < 4 or header[0] != 0xFF or header[1] & 0xE0 != 0xE0:
        return None
    version, layer = header[1] >> 3 & 3, header[1] >> 1 & 3
    bitrate, samplerate = header[2] >> 4, header[2] >> 2 & 3
    if version not in MP3_SAMPLERATES or layer != 1 or bitrate in (0, 15) or samplerate == 3:
        return None
    rate = MP3_SAMPLERATES[version][samplerate]
    samples = 1152 if version == 3 else 576
    length = samples // 8 * MP3_BITRATES[version][bitrate] * 1000 // rate + (header[2] >> 1 & 1)
    if offset + length > len(data):
        return None
    return length, samples / rate


def mp3_frames(data, offset):
    seconds = 0.0
    while frame := mp3_frame(data, offset):
        offset += frame[0]
        seconds += frame[1]
    return offset, seconds


def cut_mp3_tail(path, duration):
    data = path.read_bytes()
    end, seconds = mp3_frames(data, id3_length(data))
    if seconds < duration - 1:
        return "audio is interrupted by other data"
    os.truncate(path, end)
    return None


def decodes(path):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path), "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, timeout=300)
    return result.returncode == 0 and not result.stderr
