# What `just scan` checks

`just scan` looks at every file on the plugged-in iPods and checks whether it is really what it claims to be: audio, or one of the iPod's own files. It looks for things hidden among the music. It is not a virus scanner: no virus signatures are used. The code is in `src/ipod_sync/scan/scan.py`.

```
just scan                 # every plugged-in iPod
just scan --ipod classic  # only one
```

## How the iPod is protected while scanning

- The block device is set read-only (`blockdev --setro`), then mounted read-only under `/mnt/ipods/<name>`.
- The scan runs in Docker without network, read-only, without capabilities, as your user. It sees the iPods read-only.
- It can only write to `reports/`.
- When it ends (or on Ctrl+C), the iPods are unmounted and ejected.

## What happens to each file

Every file is put in exactly one category, by these checks in order:

1. **Signature.** The first bytes are compared with the start of programs and archives: Windows (`MZ`), Linux (ELF), Mac (Mach-O), scripts (`#!`), zip, rar, 7z, PDF. A match anywhere on the iPod is **suspicious**.
2. **macOS metadata.** Files whose name starts with `._` (written by a Mac next to each file) are listed as **other**.
3. **iPod system files.** Files under `iPod_Control/` outside `iPod_Control/Music/` (database, artwork, device info) are listed with their size and not judged.
4. **Media files**, by extension (`.mp3 .m4a .m4p .m4b .mp4 .m4v .mov .aac .wav .aif .aiff`), anywhere on the iPod:
   - `ffprobe` must read the file, or it is **suspicious** ("not a readable media file").
   - The container must match the extension, e.g. an `.mp3` must really be MP3. Otherwise it is **suspicious**.
   - **Hidden data:**
     - **MP3:** the file is walked frame by frame. Every MPEG audio frame header gives the length of its frame. These parts are expected:
       - ID3v2 tags, anywhere between frames
       - zero padding
       - chains of frames
       - a trailing ID3v1 tag, and an APE tag of at most 64 KB

       Anything else counts as not audio, from where the chain breaks to where three frames in a row line up again (or an ID3 tag starts). More than 4 KB of it in total is **suspicious**.
     - **Other media:** the bytes of all audio, video and cover-art packets (per `ffprobe`) are subtracted from the file size. What is left is the container's own bookkeeping. It is **suspicious** if it is more than 256 KB plus 16 bytes per packet (the index grows with the length of the file).
     - Both read every byte of every media file.
   - Media that passes but that the bot would not accept is listed as **refused**, with the reason. This covers videos, DRM-protected `.m4p`, other extensions, above 48 kHz, more than two channels, and so on. It is not a threat.
   - Everything else is **audio, fine** and only counted.
5. **Any other file in `iPod_Control/Music/`** is **suspicious**: only media belongs there.
6. **Any other file elsewhere** (e.g. `Notes/`, `Contacts/`) is listed as **other**, with its size, for you to look at.

A file or folder that cannot be read or checked is **suspicious**, with the error. Files are read through memory mapping, so even very large files don't need much RAM.

## The report

It goes to `reports/scan-<ipod>-<time>.txt` (not committed, times in UTC): counts per category, then the lists. Fine audio is only counted. The last line says whether anything is suspicious.

Exit code:
- 0: nothing suspicious
- 1: something suspicious
- 2: the scan could not run or not finish, e.g. a mounted iPod without `iPod_Control/`, or an error that stopped it

On the Classic over USB 2, expect one to two hours, since every byte is read. It prints progress every 200 files.

## What it cannot tell you

- **Data inside valid audio.** An MP3 frame or an AAC packet can carry arbitrary bytes and still look and play like audio. Only re-encoding would remove that.
- **Data inside tags.** ID3v2 tags may legitimately hold megabytes (cover art), and their content is not looked at. Any data could hide there, as it could in M4A metadata. APE tags are only accepted up to 64 KB.
- **Exploits.** A crafted file that attacks a player's decoder can be perfectly valid audio. The scan does not decode the audio.
- **The firmware** of the iPod is not checked.
- **The thresholds are heuristics.** A few kilobytes can hide below them. A badly damaged MP3 can show up as hidden data, though it may be harmless. Lyrics3 tags are not recognised and count as hidden data.
- Something "suspicious" is not proven harmful, and "nothing suspicious" does not prove the files are safe.

## How the bot differs

Files sent to the bot are not scanned like this: they are rebuilt (see `docs/architecture.md`).

- **Rebuild.** Only the audio stream is copied into a fresh file, with our own whitelisted tags.
- **MP3.** Anything after the chain of frames is cut off. If audio continues after other data, the file is rejected.
- **Decode.** Every file must decode without a single error.

What reaches the iPod from the bot is audio frames plus tags. The first limit above still applies: data inside valid frames survives.
