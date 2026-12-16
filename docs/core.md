# Core

## Idea

Send music to a Telegram bot, and it lands well sorted on my iPod.

## MVP

- I plug in the nano, the Classic or both, then start the service by hand.
- I send audio files (MP3 or M4A, up to 20 MB) to the bot.
- Each file is checked and rebuilt so only the audio and its tags remain, then written to the nano (the Classic only once writing to it is safe).
- The bot reacts to each file and keeps one status message per batch, ending in a summary: what was added, duplicates, rejections and why, space left.
- No iPod plugged in: the service refuses to start.
- Only my Telegram account can use it.
- I stop the service, then unplug.

**Done when:** a song sent from my phone plays on each iPod under the right artist and album, and nothing already on it is lost.

## Beyond MVP

- Request titles and albums by name
- Files over 20 MB (local Bot API server)
- Convert FLAC and others to iPod formats
- Album art
- Start automatically when an iPod is plugged in
