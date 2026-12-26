import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

TOKEN = os.environ["BOT_TOKEN"]
HOST = os.environ["HOST"]
DB_PATH = Path(__file__).with_name("subscribers.db")

bot = Bot(TOKEN)
dp = Dispatcher()

# База підписників. state: що людині вже повідомили (1: світло є, 0: немає)
db = sqlite3.connect(DB_PATH, isolation_level=None)
db.execute(
    "CREATE TABLE IF NOT EXISTS subscribers (chat_id INTEGER PRIMARY KEY, state INTEGER)"
)

power = None  # True: світло є, False: немає, None: ще не знаємо


def power_text():
    if power is None:
        return "⏳ Ще перевіряю, спробуй за хвилину"
    return "💡 Світло є" if power else "🔌 Світла немає"


async def is_online():
    process = await asyncio.create_subprocess_exec(
        "ping", "-c", "1", "-W", "3", HOST,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    return await process.wait() == 0


@dp.message(CommandStart())
async def start(message: Message):
    db.execute(
        "INSERT OR IGNORE INTO subscribers (chat_id, state) VALUES (?, ?)",
        (message.chat.id, power),
    )
    await message.answer(
        f"Ти підписаний на сповіщення про світло.\nЗараз: {power_text()}\n\n"
        "/status - перевірити стан\n/stop - відписатися"
    )


@dp.message(Command("stop"))
async def stop(message: Message):
    db.execute("DELETE FROM subscribers WHERE chat_id = ?", (message.chat.id,))
    await message.answer("Ти відписався. Повернутися: /start")


@dp.message(Command("status"))
async def status(message: Message):
    await message.answer(power_text())


async def notify():
    # Беремо лише тих, хто ще не знає про поточний стан
    rows = db.execute(
        "SELECT chat_id FROM subscribers WHERE state IS NOT ?", (power,)
    ).fetchall()
    for (chat_id,) in rows:
        try:
            await bot.send_message(chat_id, power_text())
            db.execute(
                "UPDATE subscribers SET state = ? WHERE chat_id = ?", (power, chat_id)
            )
        except TelegramForbiddenError:
            # Людина заблокувала бота
            db.execute("DELETE FROM subscribers WHERE chat_id = ?", (chat_id,))
        except TelegramAPIError as error:
            logging.error("Не вдалося надіслати %s: %s", chat_id, error)
        await asyncio.sleep(0.05)  # не перевищуємо ліміт Telegram


async def monitor():
    global power
    fails = 0
    while True:
        if await is_online():
            fails = 0
            power = True
        else:
            fails += 1
            if fails >= 3:
                power = False

        if power is not None:
            await notify()

        await asyncio.sleep(30)


async def main():
    logging.basicConfig(level=logging.INFO)
    task = asyncio.create_task(monitor())
    await dp.start_polling(bot)


asyncio.run(main())