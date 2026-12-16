from collections import Counter, defaultdict

MAX_LISTED = 10
MAX_NAME = 60
MAX_TEXT = 4000


def short(text):
    text = str(text or "")
    return text if len(text) <= MAX_NAME else text[: MAX_NAME - 1] + "…"


def plural(count, word):
    return f"{count} {word}{'s' * (count != 1)}"


def size(free):
    return f"{free / 1e9:.1f} GB"


def duration(seconds):
    minutes, seconds = divmod(round(seconds), 60)
    return f"{minutes} min {seconds} s" if minutes else f"{seconds} s"


def ipod_stats(stats):
    return " · ".join(
        f"{name}: {plural(values['songs'], 'song')}, {size(values['free'])} free"
        for name, values in sorted(stats.items())
    )


def ready(stats):
    return f"🟢 Ready · {ipod_stats(stats)}" if stats else "🟢 Ready"


def progress(done, rejected, total):
    text = f"⏳ {done} of {total} done"
    return f"{text} · {rejected} rejected" if rejected else text


def outcome_lines(written):
    per_ipod = defaultdict(Counter)
    reasons = {}
    for result in written:
        for ipod, outcome in result["ipods"].items():
            per_ipod[ipod][outcome["status"]] += 1
            if outcome["status"] == "failed":
                reasons[ipod] = outcome["reason"]
    groups = defaultdict(list)
    for ipod, counts in sorted(per_ipod.items()):
        groups[(counts["added"], counts["already there"], counts["failed"])].append(ipod)
    added_lines, already_lines, failed_lines = [], [], []
    for (added, already, failed), ipods in groups.items():
        target = " and ".join(ipods)
        if added:
            added_lines.append(f"✅ {plural(added, 'song')} added to {target}")
        if already:
            already_lines.append(f"⏭ {already} already on {target}")
        if failed:
            failed_lines += [
                f"⚠️ {ipod}: {failed} failed ({short(reasons[ipod])})" for ipod in ipods
            ]
    return added_lines + already_lines + failed_lines


def music_lines(songs):
    albums = defaultdict(list)
    for song in songs:
        albums[(song.get("albumartist") or "", song.get("album") or "")].append(song)
    lines, singles = [], Counter()
    for (albumartist, album), tracks in albums.items():
        if album and len(tracks) > 1:
            artists = {song["artist"] for song in tracks}
            artist = albumartist or (artists.pop() if len(artists) == 1 else "Various Artists")
            lines.append(f"💿 {short(artist)} – {short(album)} ({len(tracks)})")
        else:
            singles.update(song["artist"] for song in tracks)
    if len(lines) > MAX_LISTED:
        lines = [*lines[:MAX_LISTED], f"   … and {len(lines) - MAX_LISTED} more albums"]
    if singles:
        artists = [
            short(artist) + (f" ({count})" if count > 1 else "")
            for artist, count in singles.most_common(MAX_LISTED)
        ]
        if len(singles) > MAX_LISTED:
            artists.append("…")
        lines.append(f"🎵 {plural(sum(singles.values()), 'single')}: {', '.join(artists)}")
    return lines


def rejected_lines(rejected):
    lines = [f"❌ {len(rejected)} rejected"]
    lines += [
        f"   • {short(result.get('name') or 'a file')}: {short(result['rejected'])}"
        for result in rejected[:MAX_LISTED]
    ]
    if len(rejected) > MAX_LISTED:
        lines.append(f"   … and {len(rejected) - MAX_LISTED} more")
    return lines


def final(results, seconds):
    written = [result for result in results if "ipods" in result]
    rejected = [result for result in results if "rejected" in result]
    added = [
        result["song"]
        for result in written
        if any(outcome["status"] == "added" for outcome in result["ipods"].values())
    ]
    lines = outcome_lines(written) + music_lines(added)
    if rejected:
        lines += rejected_lines(rejected)
    if not lines:
        lines = ["Nothing to do."]
    stats = {}
    for result in written:
        stats.update(result.get("stats", {}))
    footer = f"took {duration(seconds)}"
    if stats:
        footer = f"🎧 {ipod_stats(stats)} · {footer}"
    return "\n".join([*lines, footer])[:MAX_TEXT]
