import asyncio
import logging
import os
import secrets
from pathlib import PurePath

from telegram import ReplyParameters, Update
from telegram.error import InvalidToken, NetworkError, RetryAfter, TelegramError
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from ipod_sync import jobs

USER_ID = int(os.environ["TELEGRAM_USER_ID"])
MAX_SIZE = 20 * 1024 * 1024
MIME_TYPES = {"audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/m4a": ".m4a"}


def extension_of(media):
    extension = PurePath(media.file_name or "").suffix.lower()
    return extension or MIME_TYPES.get(media.mime_type or "", "")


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
        await message.reply_text("Send me an MP3 or M4A file.")
        return
    extension = extension_of(media)
    name = media.file_name or f"song{extension}"
    if extension not in jobs.EXTENSIONS:
        await message.reply_text(f"{name}\nrejected: only MP3 and M4A files")
        return
    if (media.file_size or 0) > MAX_SIZE:
        await message.reply_text(f"{name}\nrejected: larger than 20 MB")
        return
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
        await message.reply_text(f"{name}\ndownload failed, send it again")
        return
    await message.reply_text(f"{name}\nreceived, checking")


async def send_results(application: Application):
    while True:
        for path in jobs.pending(jobs.RESULTS):
            try:
                result = jobs.load(path)
            except ValueError:
                path.unlink()
                continue
            reply = None
            if result.get("message_id"):
                reply = ReplyParameters(result["message_id"], allow_sending_without_reply=True)
            try:
                await application.bot.send_message(USER_ID, result["text"], reply_parameters=reply)
            except (NetworkError, RetryAfter):
                break
            except TelegramError as error:
                logging.warning("Could not send a result: %s", error)
            path.unlink()
        await asyncio.sleep(2)


async def start_sending(application: Application):
    application.bot_data["sender"] = asyncio.create_task(send_results(application))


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
