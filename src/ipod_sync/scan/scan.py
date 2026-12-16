import mmap
import os
import subprocess
import sys
import time
from pathlib import Path

from ipod_sync import media

IPODS = Path("/ipods")
REPORTS = Path("/reports")
SYSTEM = Path("iPod_Control")
MUSIC = SYSTEM / "Music"
CONTAINERS = {
    ".mp3": "mp3",
    ".m4a": "mp4",
    ".m4p": "mp4",
    ".m4b": "mp4",
    ".mp4": "mp4",
    ".m4v": "mp4",
    ".mov": "mp4",
    ".aac": "aac",
    ".wav": "wav",
    ".aif": "aiff",
    ".aiff": "aiff",
}
SIGNATURES = {
    b"MZ": "a Windows program",
    b"\x7fELF": "a Linux program",
    b"\xcf\xfa\xed\xfe": "a Mac program",
    b"\xce\xfa\xed\xfe": "a Mac program",
    b"\xfe\xed\xfa\xce": "a Mac program",
    b"\xfe\xed\xfa\xcf": "a Mac or Java program",
    b"\xca\xfe\xba\xbe": "a Mac or Java program",
    b"#!": "a script",
    b"PK\x03\x04": "a zip archive",
    b"Rar!": "a rar archive",
    b"7z\xbc\xaf": "a 7z archive",
    b"%PDF": "a PDF",
}
MP3_SLACK = 4096
MAX_APE = 64 * 1024
CONTAINER_SLACK = 256 * 1024
INDEX_BYTES = 16
CATEGORIES = {
    "suspicious": "Suspicious",
    "refused": "Audio the bot would refuse (not a threat)",
    "other": "Other files (not audio, outside the iPod's own folders)",
    "system": "iPod system files",
    "audio": "Audio, fine",
}


def signature(path):
    with path.open("rb") as file:
        head = file.read(8)
    return next((name for magic, name in SIGNATURES.items() if head.startswith(magic)), None)


def tags_start(data):
    end = len(data)
    if data[end - 128 : end - 125] == b"TAG":
        end -= 128
    if data[end - 32 : end - 24] == b"APETAGEX":
        size = int.from_bytes(data[end - 20 : end - 16], "little")
        header = 32 if data[end - 9] & 0x80 else 0
        if size + header <= min(end, MAX_APE):
            end -= size + header
    return end


def chained(data, offset):
    for _ in range(3):
        if offset == len(data):
            return True
        frame = media.mp3_frame(data, offset)
        if not frame:
            return False
        offset += frame[0]
    return True


def resync(data, offset, limit):
    tag = data.find(b"ID3", offset + 1, limit)
    frame = offset
    while (frame := data.find(b"\xff", frame + 1, limit)) != -1 and not chained(data, frame):
        pass
    return min((found for found in (tag, frame) if found != -1), default=limit)


def mp3_extra(data):
    limit = tags_start(data)
    offset, extra = 0, 0
    while offset < limit:
        step = media.id3_length(data, offset) or int(data[offset] == 0)
        if not step:
            step = media.mp3_frames(data, offset)[0] - offset
        if not step:
            step = resync(data, offset, limit) - offset
            extra += step
        offset += step
    return extra


def mapped_mp3_extra(path):
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return mp3_extra(data)


def packets(path):
    command = ["ffprobe", "-v", "error", "-show_entries", "packet=size", "-of", "default=nw=1:nk=1"]
    result = subprocess.run([*command, str(path)], capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError("ffprobe could not list its packets")
    sizes = [int(value) for value in result.stdout.split()]
    return sum(sizes), len(sizes)


def hidden_bytes(path, extension):
    if extension == ".mp3":
        extra = mapped_mp3_extra(path)
        return extra if extra > MP3_SLACK else 0
    total, count = packets(path)
    extra = path.stat().st_size - total
    return extra if extra > CONTAINER_SLACK + INDEX_BYTES * count else 0


def check_media(path, extension):
    info = media.probe(path)
    if not info:
        return "suspicious", "not a readable media file"
    if CONTAINERS[extension] not in info["format"].get("format_name", "").split(","):
        return "suspicious", f"content is {info['format'].get('format_name')}, not {extension}"
    hidden = hidden_bytes(path, extension)
    if hidden:
        return "suspicious", f"{hidden} bytes are not audio"
    if extension not in media.CODECS:
        return "refused", f"{extension} files are not accepted"
    reason = media.problem(info, extension)
    return ("refused", reason) if reason else ("audio", "")


def classify(path, relative):
    found = signature(path)
    if found:
        return "suspicious", f"starts like {found}"
    size = f"{path.stat().st_size} bytes"
    if path.name.startswith("._"):
        return "other", f"{size}, macOS metadata"
    if relative.is_relative_to(SYSTEM) and not relative.is_relative_to(MUSIC):
        return "system", size
    if path.suffix.lower() in CONTAINERS:
        return check_media(path, path.suffix.lower())
    if relative.is_relative_to(MUSIC):
        return "suspicious", "not a media file name in the music folder"
    return "other", size


def list_files(root, results):
    def unreadable(error):
        results.append(("suspicious", Path(error.filename).relative_to(root), f"folder: {error}"))

    files = []
    for folder, _, names in os.walk(root, onerror=unreadable):
        files += [Path(folder, name) for name in names]
    return sorted(path for path in files if path.is_file())


def scan(root):
    results = []
    files = list_files(root, results)
    for number, path in enumerate(files, 1):
        relative = path.relative_to(root)
        try:
            category, detail = classify(path, relative)
        except Exception as error:
            category, detail = "suspicious", f"could not be checked ({error})"
        results.append((category, relative, detail))
        if number % 200 == 0 or number == len(files):
            print(f"{root.name}: {number}/{len(files)} files", flush=True)
    return results


def report(name, results, stamp):
    counts = dict.fromkeys(CATEGORIES, 0)
    for category, _, _ in results:
        counts[category] += 1
    overview = f"{len(results)} files: " + ", ".join(f"{counts[c]} {c}" for c in CATEGORIES)
    verdict = "nothing suspicious" if not counts["suspicious"] else "suspicious files, see above"
    lines = [f"# Content scan of the {name}, {stamp} UTC", "", overview, ""]
    lines.append("See docs/scan.md for what this checks.")
    for category, title in CATEGORIES.items():
        listed = [f"{path}: {detail}" for kind, path, detail in results if kind == category]
        if listed and category != "audio":
            lines += ["", f"## {title}", *listed]
    lines += ["", f"RESULT: {verdict}."]
    return "\n".join(lines) + "\n", overview, counts["suspicious"]


def scan_ipod(root):
    stamp = time.gmtime()
    text, overview, suspicious = report(
        root.name, scan(root), time.strftime("%Y-%m-%d %H:%M", stamp)
    )
    path = REPORTS / f"scan-{root.name}-{time.strftime('%Y-%m-%d_%H%M%S', stamp)}.txt"
    path.write_text(text)
    print(f"{overview}\n{text.splitlines()[-1]} Report: reports/{path.name}")
    return 1 if suspicious else 0


def main():
    status = 0
    for root in sorted(IPODS.iterdir()):
        if not os.path.ismount(root):
            continue
        if not (root / SYSTEM).is_dir():
            print(f"{root.name}: no {SYSTEM} folder, not scanned.")
            status = 2
            continue
        try:
            status = max(status, scan_ipod(root))
        except Exception as error:
            print(f"{root.name}: the scan failed ({error}).")
            status = 2
    sys.exit(status)


if __name__ == "__main__":
    main()
