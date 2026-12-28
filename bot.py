import asyncio
import logging
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import F, Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from stats import calculate_period_durations, get_period_bounds

TOKEN = os.environ["BOT_TOKEN"]
HOST = os.environ["HOST"]
DB_PATH = Path(__file__).with_name("subscribers.db")
KYIV = ZoneInfo("Europe/Kyiv")

bot = Bot(TOKEN)
dp = Dispatcher()

# База підписників. state: що людині вже повідомили (1: світло є, 0: немає)
db = sqlite3.connect(DB_PATH, isolation_level=None)
db.execute(
    "CREATE TABLE IF NOT EXISTS subscribers (chat_id INTEGER PRIMARY KEY, state INTEGER)"
)
# Історія змін: ts — Unix-час зміни, state — новий стан (1: з'явилось, 0: зникло)
db.execute(
    "CREATE TABLE IF NOT EXISTS events (ts INTEGER NOT NULL, state INTEGER NOT NULL)"
)

power = None  # True: світло є, False: немає, None: ще не перевіряли після запуску

# Останній записаний стан і коли він почався. Беремо з бази, щоб після
# перезапуску бота не губити час і не записувати зайву зміну.
_row = db.execute("SELECT ts, state FROM events ORDER BY rowid DESC LIMIT 1").fetchone()
last_state = bool(_row[1]) if _row else None
changed_at = _row[0] if _row else None
last_duration = None  # скільки тривав попередній стан (секунди)

STATUS_BUTTON = "Статус"
STATISTICS_BUTTON = "Статистика"
STATISTICS_PERIODS = {
    "7d": "за останні 7 днів",
    "3d": "за останні 3 дні",
    "yesterday": "за вчора",
    "today": "за сьогодні",
}
keyboard = ReplyKeyboardMarkup(
    keyboard=[[
        KeyboardButton(text=STATUS_BUTTON),
        KeyboardButton(text=STATISTICS_BUTTON),
    ]],
    resize_keyboard=True,
    input_field_placeholder="Оберіть дію кнопкою 👇"
)
statistics_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(text="За 7 днів", callback_data="stats:7d"),
            InlineKeyboardButton(text="За 3 дні", callback_data="stats:3d"),
        ],
        [
            InlineKeyboardButton(text="Вчора", callback_data="stats:yesterday"),
            InlineKeyboardButton(text="Сьогодні", callback_data="stats:today"),
        ],
    ]
)


def fmt_time(ts):
    moment = datetime.fromtimestamp(ts, KYIV)
    if moment.date() == datetime.now(KYIV).date():
        return moment.strftime("%H:%M")
    return moment.strftime("%d.%m %H:%M")


def fmt_duration(seconds):
    minutes = int(seconds) // 60
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = []
    if days:
        parts.append(f"{days} д")
    if hours:
        parts.append(f"{hours} год")
    if minutes:
        parts.append(f"{minutes} хв")
    return " ".join(parts) or "менше хвилини"


def status_text():
    if power is None:
        return "⏳ Ще перевіряю, спробуй за хвилину"
    head = "💡 Світло є" if power else "🔌 Світла немає"
    since = fmt_duration(time.time() - changed_at)
    return f"{head}\nз {fmt_time(changed_at)}, вже {since}"


def statistics_text(period):
    start_ts, end_ts = get_period_bounds(period, datetime.now(KYIV))
    previous = db.execute(
        "SELECT ts, state FROM events WHERE ts <= ? "
        "ORDER BY ts DESC, rowid DESC LIMIT 1",
        (start_ts,),
    ).fetchone()
    recent = db.execute(
        "SELECT ts, state FROM events WHERE ts > ? AND ts <= ? "
        "ORDER BY ts, rowid",
        (start_ts, end_ts),
    ).fetchall()
    history = ([previous] if previous is not None else []) + recent
    on_seconds, off_seconds, tracked_seconds = calculate_period_durations(
        start_ts, end_ts, history
    )

    if tracked_seconds == 0:
        return (
            f"📊 Статистика {STATISTICS_PERIODS[period]}\n"
            "Поки що немає записаної історії стану світла."
        )

    text = (
        f"📊 Статистика {STATISTICS_PERIODS[period]}:\n"
        f"💡 Світло було: {fmt_duration(on_seconds)}\n"
        f"🔌 Світла не було: {fmt_duration(off_seconds)}"
    )
    if tracked_seconds < end_ts - start_ts:
        text += (
            f"\nℹ️ Історія доступна за {fmt_duration(tracked_seconds)}; "
            "раніше даних немає."
        )
    return text


def change_text():
    if power:
        text = f"💡 Світло з'явилось о {fmt_time(changed_at)}"
    else:
        text = f"🔌 Світло зникло о {fmt_time(changed_at)}"
    if last_duration is not None:
        before = "Світла не було" if power else "Світло було"
        text += f"\n{before} {fmt_duration(last_duration)}"
    return text


def set_power(new_state, ts):
    """Оновлює стан; якщо він змінився — записує подію з часом ts."""
    global power, last_state, changed_at, last_duration
    power = new_state
    if new_state == last_state:
        return
    last_duration = ts - changed_at if changed_at is not None else None
    db.execute("INSERT INTO events (ts, state) VALUES (?, ?)", (ts, int(new_state)))
    last_state = new_state
    changed_at = ts


async def is_online():
    if os.name == "nt":
        command = ("ping", "-n", "1", "-w", "3000", HOST)
    else:
        command = ("ping", "-c", "1", "-W", "3", HOST)
    process = await asyncio.create_subprocess_exec(
        *command,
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
    await message.answer("Привіт! Це бот для перевірки та моніторингу світла в гуртожитку.")
    await message.answer(f"Зараз: {status_text()}", reply_markup=keyboard)


@dp.message(Command("stop"))
async def stop(message: Message):
    db.execute("DELETE FROM subscribers WHERE chat_id = ?", (message.chat.id,))
    await message.answer("Ти відписався. Повернутися: /start")


@dp.message(Command("status"))
@dp.message(F.text == STATUS_BUTTON)
async def status(message: Message):
    await message.answer(f"Зараз: {status_text()}", reply_markup=keyboard)


@dp.message(Command("stats"))
@dp.message(F.text == STATISTICS_BUTTON)
async def show_statistics_menu(message: Message):
    await message.answer(
        "Оберіть період статистики:",
        reply_markup=statistics_keyboard,
    )


@dp.message(Command("week"))
async def weekly_stats(message: Message):
    await message.answer(
        statistics_text("7d"),
        reply_markup=statistics_keyboard,
    )


@dp.callback_query(F.data.startswith("stats:"))
async def select_statistics_period(callback: CallbackQuery):
    period = callback.data.removeprefix("stats:")
    try:
        text = statistics_text(period)
    except (KeyError, ValueError):
        await callback.answer("Невідомий період статистики.", show_alert=True)
        return

    await callback.answer()
    await callback.message.edit_text(
        text,
        reply_markup=statistics_keyboard,
    )


async def notify():
    # Беремо лише тих, хто ще не знає про поточний стан
    rows = db.execute(
        "SELECT chat_id, state FROM subscribers WHERE state IS NOT ?", (power,)
    ).fetchall()
    for chat_id, known in rows:
        # Хто ще нічого не отримував (підписався до першої перевірки),
        # тому показуємо просто поточний стан, а не «світло з'явилось»
        text = f"Зараз: {status_text()}" if known is None else change_text()
        try:
            await bot.send_message(chat_id, text)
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
    fails = 0
    first_fail = None
    while True:
        now = int(time.time())
        if await is_online():
            fails = 0
            set_power(True, now)
        else:
            if fails == 0:
                first_fail = now  # світло зникло, ймовірно, саме тоді
            fails += 1
            if fails >= 3:
                set_power(False, first_fail)

        if power is not None:
            await notify()

        await asyncio.sleep(30)


async def main():
    logging.basicConfig(level=logging.INFO)
    task = asyncio.create_task(monitor())
    await dp.start_polling(bot)


asyncio.run(main())
