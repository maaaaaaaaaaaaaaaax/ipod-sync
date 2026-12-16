from ipod_sync.bot import summary

GB = 10**9


def written(title, artist, album="", ipods=None, albumartist=""):
    song = {"title": title, "artist": artist, "album": album, "albumartist": albumartist}
    ipods = ipods or {"nano": {"status": "added"}}
    return {
        "name": f"{title}.mp3",
        "song": song,
        "ipods": ipods,
        "stats": {"nano": {"songs": 847, "free": 1.1 * GB}},
    }


def test_album_singles_duplicates_and_rejections():
    results = [written(f"Track {n}", "Radiohead", "OK Computer") for n in range(12)]
    results += [
        written("Joga", "Björk"),
        written("Sour", "Portishead"),
        written("Roads", "Portishead"),
    ]
    results += [written("Old", "Air", ipods={"nano": {"status": "already there"}})]
    results += [{"name": "weird.mp3", "rejected": "sample rate above 48 kHz"}]
    assert summary.final(results, 100) == "\n".join(
        [
            "✅ 15 songs added to nano",
            "⏭ 1 already on nano",
            "💿 Radiohead – OK Computer (12)",
            "🎵 3 singles: Portishead (2), Björk",
            "❌ 1 rejected",
            "   • weird.mp3: sample rate above 48 kHz",
            "🎧 nano: 847 songs, 1.1 GB free · took 1 min 40 s",
        ]
    )


def test_two_ipods_with_different_outcomes():
    ipods = {"classic": {"status": "failed", "reason": "disk full"}, "nano": {"status": "added"}}
    text = summary.final([written("Song", "Band", ipods=ipods)], 3)
    assert text.splitlines()[:2] == ["✅ 1 song added to nano", "⚠️ classic: 1 failed (disk full)"]


def test_same_outcome_on_two_ipods_is_one_line():
    ipods = {"classic": {"status": "added"}, "nano": {"status": "added"}}
    assert summary.final([written("Song", "Band", ipods=ipods)], 3).startswith(
        "✅ 1 song added to classic and nano\n🎵 1 single: Band\n"
    )


def test_long_names_and_lists_are_capped():
    results = [{"name": "x" * 300 + str(n), "rejected": "bad"} for n in range(12)]
    text = summary.final(results, 5)
    assert "   • " + "x" * 59 + "…: bad" in text
    assert "   … and 2 more" in text
    assert text.endswith("took 5 s")


def test_compilation_without_album_artist_is_one_album():
    results = [written(f"T{n}", f"Artist {n}", "Hits 2001") for n in range(3)]
    assert "💿 Various Artists – Hits 2001 (3)" in summary.final(results, 1)


def test_many_albums_keep_the_singles_line():
    results = [written(f"T{n}{m}", "Band", f"Album {n}") for n in range(12) for m in range(2)]
    results.append(written("Solo", "Other"))
    lines = summary.final(results, 1).splitlines()
    assert "   … and 2 more albums" in lines
    assert "🎵 1 single: Other" in lines


def test_ready_and_progress():
    assert summary.ready({"nano": {"songs": 830, "free": 1.3 * GB}}) == (
        "🟢 Ready · nano: 830 songs, 1.3 GB free"
    )
    assert (
        summary.ready({"nano": {"songs": 1, "free": 0}}) == "🟢 Ready · nano: 1 song, 0.0 GB free"
    )
    assert summary.progress(9, 1, 17) == "⏳ 9 of 17 done · 1 rejected"
    assert summary.progress(2, 0, 3) == "⏳ 2 of 3 done"
