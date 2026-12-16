import time

from ipod_sync import media
from ipod_sync.bot import jobs


def clean(path, target, meta):
    info = media.probe(path)
    reason = media.problem(info, meta["ext"])
    if reason:
        return reason
    if not media.remux(path, target, media.fields(info, meta)):
        return "could not be cleaned"
    info = media.probe(target)
    reason = media.problem(info, meta["ext"])
    if reason:
        return f"{reason} after cleaning"
    if meta["ext"] == ".mp3":
        reason = media.cut_mp3_tail(target, float(info["format"]["duration"]))
    if not reason and not media.decodes(target):
        reason = "audio does not decode cleanly"
    if reason:
        return reason
    meta["fields"] = media.fields(info, meta)
    return None


def handle(meta_path):
    meta = jobs.load(meta_path)
    target = jobs.CHECKED / meta_path.name
    try:
        reason = clean(jobs.audio_of(meta_path, meta), jobs.audio_of(target, meta), meta)
        if not reason:
            jobs.save(target, meta)
    except Exception as error:
        reason = f"check failed ({error})"
    if reason:
        jobs.remove(target)
        jobs.report(meta_path, meta, rejected=reason)
    jobs.remove(meta_path)


def main():
    while True:
        for meta_path in jobs.pending(jobs.INCOMING):
            try:
                handle(meta_path)
            except Exception as error:
                print(f"Dropped {meta_path.name}: {error}")
                jobs.drop(meta_path, error)
        time.sleep(1)


if __name__ == "__main__":
    main()
