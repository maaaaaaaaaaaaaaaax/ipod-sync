import asyncio
import os

import pytest
from telegram.error import BadRequest, RetryAfter

os.environ.setdefault("TELEGRAM_USER_ID", "1")

from ipod_sync.bot import chat  # noqa: E402

ADDED = {
    "message_id": 5,
    "name": "a.mp3",
    "song": {"title": "A", "artist": "X"},
    "ipods": {"nano": {"status": "added"}},
    "stats": {"nano": {"songs": 1, "free": 10**9}},
}


class FakeBot:
    def __init__(self, fail=None):
        self.sent, self.edits, self.reactions, self.fail = [], [], [], fail

    async def send_message(self, chat_id, text):
        self.sent.append(text)
        return type("Message", (), {"message_id": 100 + len(self.sent)})

    async def edit_message_text(self, text, chat_id, message_id):
        if self.fail:
            error, self.fail = self.fail, None
            raise error
        self.edits.append(text)

    async def set_message_reaction(self, chat_id, message_id, reaction):
        self.reactions.append((message_id, reaction[0].emoji))


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(chat.time, "monotonic", lambda: now[0])
    return now


def test_batch_ends_in_one_summary(clock):
    bot, data = FakeBot(), {}
    batch = chat.current_batch(data)
    batch["pending"].update({"a", "b"})

    async def run():
        await chat.update_status(bot, data)
        await chat.take(bot, batch, "a", ADDED)
        await chat.take(bot, batch, "b", {"message_id": 6, "name": "b.mp3", "rejected": "bad"})
        clock[0] += 1
        await chat.update_status(bot, data)
        assert data["batch"] is batch
        clock[0] += chat.QUIET
        await chat.update_status(bot, data)

    asyncio.run(run())
    assert bot.sent == ["⏳ 0 of 2 done"]
    assert bot.edits[-1].startswith("✅ 1 song added to nano")
    assert bot.reactions == [(5, "👍"), (6, "👎")]
    assert data["batch"] is None


def test_batch_stays_open_while_a_file_downloads(clock):
    bot, data = FakeBot(), {}
    batch = chat.current_batch(data)
    batch["receiving"] = 1
    clock[0] += 60
    asyncio.run(chat.update_status(bot, data))
    assert data["batch"] is batch
    assert bot.sent == ["⏳ 0 of 1 done"]


def test_retry_after_waits_and_keeps_the_message(clock):
    bot, data = FakeBot(fail=RetryAfter(30)), {}
    batch = chat.current_batch(data)
    batch["pending"].add("a")

    async def run():
        await chat.update_status(bot, data)
        await chat.take(bot, batch, "a", ADDED)
        clock[0] += chat.QUIET
        await chat.update_status(bot, data)
        clock[0] += 10
        await chat.update_status(bot, data)
        clock[0] += 30
        await chat.update_status(bot, data)

    asyncio.run(run())
    assert len(bot.sent) == 1
    assert bot.edits[-1].startswith("✅")
    assert data["batch"] is None


@pytest.mark.parametrize(
    "error, sent",
    [("Message to edit not found", 2), ("Message is too long", 1), ("Message is not modified", 1)],
)
def test_bad_requests_never_leave_the_batch_open(clock, error, sent):
    bot, data = FakeBot(fail=BadRequest(error)), {}
    batch = chat.current_batch(data)
    batch["pending"].add("a")

    async def run():
        await chat.update_status(bot, data)
        await chat.take(bot, batch, "a", ADDED)
        clock[0] += chat.QUIET
        await chat.update_status(bot, data)
        clock[0] += 1
        await chat.update_status(bot, data)

    asyncio.run(run())
    assert len(bot.sent) == sent
    assert data["batch"] is None
