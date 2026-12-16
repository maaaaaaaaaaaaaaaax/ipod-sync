import asyncio
import logging
import os
import secrets
import time
from datetime import timedelta
from pathlib import PurePath

from telegram import ReactionTypeEmoji, Update
from telegram.error import BadRequest, InvalidToken, RetryAfter, TelegramError
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from ipod_sync.bot import jobs, summary

USER_ID = int(os.environ["TELEGRAM_USER_ID"])
MAX_SIZE = 20 * 1024 * 1024
MIME_TYPES = {"audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/m4a": ".m4a"}
QUIET = 5
EDIT_EVERY = 3


def extension_of(media):
    extension = PurePath(media.file_name or "").suffix.lower()
    return extension or MIME_TYPES.get(media.mime_type or "", "")


def current_batch(data):
    if data.get("batch") is None:
        now = time.monotonic()
        data["batch"] = {
            "status": None,
            "text": "",
            "pending": set(),
            "receiving": 0,
            "results": [],
            "started": now,
            "active": now,
            "edited": 0.0,
        }
    return data["batch"]


async def show(bot, batch, text):
    try:
        if batch["status"] is None:
            batch["status"] = (await bot.send_message(USER_ID, text)).message_id
        else:
            await bot.edit_message_text(text, USER_ID, batch["status"])
    except RetryAfter as error:
        wait = error.retry_after
        seconds = wait.total_seconds() if isinstance(wait, timedelta) else wait
        batch["edited"] = time.monotonic() + seconds
        return False
    except BadRequest as error:
        if "not found" in str(error).lower():
            batch["status"] = None
            return False
        if "not modified" not in str(error).lower():
            logging.warning("Could not show the status: %s", error)
    except TelegramError as error:
        logging.warning("Could not show the status: %s", error)
        return False
    batch["text"], batch["edited"] = text, time.monotonic()
    return True


async def say(bot, text):
    try:
        await bot.send_message(USER_ID, text)
    except TelegramError as error:
        logging.warning("Could not send a message: %s", error)


async def react(bot, message_id, emoji):
    if not message_id:
        return
    try:
        await bot.set_message_reaction(USER_ID, message_id, [ReactionTypeEmoji(emoji)])
    except TelegramError as error:
        logging.warning("Could not react: %s", error)


async def download(media, message, name, extension):
    if extension not in jobs.EXTENSIONS:
        return None, "only MP3 and M4A files"
    if (media.file_size or 0) > MAX_SIZE:
        return None, "larger than 20 MB"
    meta_path = jobs.INCOMING / f"{secrets.token_hex(8)}.json"
    meta = {"message_id": message.message_id, "name": name, "ext": extension}
    if message.audio:
        meta.update(title=message.audio.title, performer=message.audio.performer)
    try:
        file = await media.get_file()
        await file.download_to_drive(jobs.audio_of(meta_path, meta))
        jobs.save(meta_path, meta)
    except Exception as error:
        jobs.remove(meta_path)
        logging.warning("Download failed: %s", type(error).__name__)
        return None, "download failed, send it again"
    return meta_path.stem, None


async def receive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if user.id != USER_ID:
        logging.warning("Ignored a message from user %s", user.id)
        return
    media = message.audio or message.document
    if media is None:
        await message.reply_text("Send me MP3 or M4A files.")
        return
    batch = current_batch(context.bot_data)
    extension = extension_of(media)
    name = media.file_name or f"song{extension}"
    batch["receiving"] += 1
    try:
        job, reason = await download(media, message, name, extension)
    finally:
        batch["receiving"] -= 1
        batch["active"] = time.monotonic()
    if job:
        batch["pending"].add(job)
        await react(context.bot, message.message_id, "👀")
    else:
        batch["results"].append(
            {"message_id": message.message_id, "name": name, "rejected": reason}
        )
        await react(context.bot, message.message_id, "👎")


async def take(bot, batch, job, result):
    batch["pending"].discard(job)
    batch["results"].append(result)
    batch["active"] = time.monotonic()
    failed = "rejected" in result or all(
        outcome["status"] == "failed" for outcome in result["ipods"].values()
    )
    await react(bot, result.get("message_id"), "👎" if failed else "👍")


def progress(batch):
    done = len(batch["results"])
    rejected = sum(1 for result in batch["results"] if "rejected" in result)
    return summary.progress(done, rejected, done + len(batch["pending"]) + batch["receiving"])


async def update_status(bot, data):
    batch = data.get("batch")
    now = time.monotonic()
    if batch is None or now < batch["edited"]:
        return
    if not batch["pending"] and not batch["receiving"] and now - batch["active"] >= QUIET:
        text = summary.final(batch["results"], batch["active"] - batch["started"])
        if await show(bot, batch, text):
            data["batch"] = None
    elif now - batch["edited"] >= EDIT_EVERY and progress(batch) != batch["text"]:
        await show(bot, batch, progress(batch))


async def deliver(application):
    bot, data = application.bot, application.bot_data
    for path in jobs.pending(jobs.RESULTS):
        try:
            result = jobs.load(path)
        finally:
            path.unlink(missing_ok=True)
        if result.get("ready"):
            await say(bot, summary.ready(result["stats"]))
        else:
            await take(bot, current_batch(data), path.stem, result)
    await update_status(bot, data)


async def send_results(application: Application):
    while True:
        try:
            await deliver(application)
        except Exception:
            logging.exception("Handling results failed")
        await asyncio.sleep(1)


async def start_sending(application: Application):
    application.create_task(send_results(application))


def without_traceback(record):
    record.exc_info = None
    return True


def main():
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram.ext").addFilter(without_traceback)
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    application = Application.builder().token(token).post_init(start_sending).build()
    application.add_handler(MessageHandler(filters.ALL, receive))
    try:
        application.run_polling(allowed_updates=[Update.MESSAGE])
    except InvalidToken:
        raise SystemExit("Telegram rejected the bot token, check .env.") from None


if __name__ == "__main__":
    main()
