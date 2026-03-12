"""
J.A.R.V.I.S Personal Finance Bot
aiogram 3 + SQLite + Claude API
"""
import asyncio
import logging
import os
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    WebAppInfo, ReplyKeyboardMarkup, KeyboardButton,
    ReplyKeyboardRemove,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from dotenv import load_dotenv

import db
from parser import smart_parse
from scheduler import start_scheduler

load_dotenv()

BOT_TOKEN   = os.environ["BOT_TOKEN"]
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://your-jarvis.netlify.app")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, parse_mode=ParseMode.HTML)
dp  = Dispatcher(storage=MemoryStorage())


# ──────────────────────────────────────────────────────────
# FSM States
# ──────────────────────────────────────────────────────────
class Renaming(StatesGroup):
    waiting_name = State()

class GoalAdjust(StatesGroup):
    choosing_goal = State()
    entering_amount = State()
    goal_id = State()
    op = State()


# ──────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────
def fmt(n: int) -> str:
    """Format number with spaces: 1234567 → 1 234 567"""
    return f"{n:,}".replace(",", " ")


def progress_bar(saved: int, goal: int, width: int = 10) -> str:
    if goal <= 0:
        return "░" * width
    pct = min(saved / goal, 1.0)
    filled = round(pct * width)
    return "█" * filled + "░" * (width - filled)


def main_keyboard(mini_app_url: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Статистика"), KeyboardButton(text="🎯 Цели")],
            [KeyboardButton(text="💡 Подсказка"), KeyboardButton(text="⚙️ Настройки")],
            [KeyboardButton(
                text="🚀 Открыть JARVIS",
                web_app=WebAppInfo(url=mini_app_url)
            )],
        ],
        resize_keyboard=True,
    )


# ──────────────────────────────────────────────────────────
# /start
# ──────────────────────────────────────────────────────────
@dp.message(CommandStart())
async def cmd_start(msg: Message):
    user_id = msg.from_user.id
    first   = msg.from_user.first_name or "Дима"
    await db.ensure_user(user_id, first)
    user = await db.get_user(user_id)

    await msg.answer(
        f"⚡️ <b>J.A.R.V.I.S онлайн</b>\n\n"
        f"Привет, <b>{user['name']}</b>! Я твой личный финансовый ИИ.\n\n"
        f"Просто пиши мне в свободной форме:\n"
        f"• <i>заработал 150к с фриланса</i>\n"
        f"• <i>потратил 3500 на кафе</i>\n"
        f"• <i>отложил 50к на BMW</i>\n\n"
        f"Или открой полный интерфейс 👇",
        reply_markup=main_keyboard(MINI_APP_URL),
    )


# ──────────────────────────────────────────────────────────
# Free-text: smart parser
# ──────────────────────────────────────────────────────────
@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(msg: Message, state: FSMContext):
    # check if we're in a FSM state
    current = await state.get_state()
    if current == Renaming.waiting_name:
        await do_rename(msg, state)
        return
    if current == GoalAdjust.entering_amount:
        await do_goal_amount(msg, state)
        return

    user_id = msg.from_user.id
    await db.ensure_user(user_id, msg.from_user.first_name or "Дима")

    # Keyboard shortcuts
    text = msg.text.strip()
    if text == "📊 Статистика":
        await cmd_stats(msg)
        return
    if text == "🎯 Цели":
        await cmd_goals(msg)
        return
    if text == "⚙️ Настройки":
        await cmd_settings(msg)
        return
    if text == "💡 Подсказка":
        await cmd_help(msg)
        return

    goals = await db.get_goals(user_id)
    parsed = smart_parse(text, goals)

    if not parsed:
        await msg.answer(
            "🤔 Не понял, попробуй иначе.\n\n"
            "Примеры:\n"
            "• <i>заработал 200к</i>\n"
            "• <i>потратил 1500 на еду</i>\n"
            "• <i>отложил 30к на BMW</i>"
        )
        return

    if parsed["kind"] == "income":
        await db.add_transaction(user_id, "income", parsed["amount"], parsed.get("note", ""))
        await msg.answer(
            f"✅ <b>Доход записан</b>\n"
            f"＋{fmt(parsed['amount'])} ₽\n"
            f"<i>{parsed.get('note', '')}</i>"
        )

    elif parsed["kind"] == "expense":
        await db.add_transaction(user_id, "expense", parsed["amount"], parsed.get("note", ""))
        await msg.answer(
            f"💸 <b>Расход записан</b>\n"
            f"−{fmt(parsed['amount'])} ₽\n"
            f"<i>{parsed.get('note', '')}</i>"
        )

    elif parsed["kind"] == "goal":
        goal = parsed.get("goal")
        if not goal:
            # Ask which goal
            await state.update_data(pending_parse=parsed)
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text=f"{g['emoji']} {g['name']}",
                    callback_data=f"goal_pick_{g['id']}_{parsed['op']}_{parsed['amount']}"
                )]
                for g in goals
            ])
            await msg.answer("К какой цели относится?", reply_markup=kb)
            return

        delta = parsed["amount"] if parsed["op"] == "add" else -parsed["amount"]
        await db.update_goal_saved(user_id, goal["id"], delta)
        new_saved = goal["saved"] + delta
        pct = round(new_saved / goal["goal_amount"] * 100) if goal["goal_amount"] else 0
        bar = progress_bar(new_saved, goal["goal_amount"])

        sign = "+" if parsed["op"] == "add" else "−"
        await msg.answer(
            f"{goal['emoji']} <b>{goal['name']}</b>\n"
            f"{sign}{fmt(parsed['amount'])} ₽ {'добавлено' if parsed['op'] == 'add' else 'снято'}\n\n"
            f"{bar} {pct}%\n"
            f"{fmt(new_saved)} ₽ из {fmt(goal['goal_amount'])} ₽"
        )


# ──────────────────────────────────────────────────────────
# Goal pick callback (when goal not detected from text)
# ──────────────────────────────────────────────────────────
@dp.callback_query(F.data.startswith("goal_pick_"))
async def cb_goal_pick(cq: CallbackQuery):
    _, _, goal_id_str, op, amt_str = cq.data.split("_", 4)
    goal_id = int(goal_id_str)
    amount  = int(amt_str)
    user_id = cq.from_user.id

    goals = await db.get_goals(user_id)
    goal  = next((g for g in goals if g["id"] == goal_id), None)
    if not goal:
        await cq.answer("Цель не найдена", show_alert=True)
        return

    delta = amount if op == "add" else -amount
    await db.update_goal_saved(user_id, goal_id, delta)
    new_saved = goal["saved"] + delta
    pct = round(new_saved / goal["goal_amount"] * 100) if goal["goal_amount"] else 0
    bar = progress_bar(new_saved, goal["goal_amount"])

    sign = "+" if op == "add" else "−"
    await cq.message.edit_text(
        f"{goal['emoji']} <b>{goal['name']}</b>\n"
        f"{sign}{fmt(amount)} ₽ {'добавлено' if op == 'add' else 'снято'}\n\n"
        f"{bar} {pct}%\n"
        f"{fmt(new_saved)} ₽ из {fmt(goal['goal_amount'])} ₽"
    )
    await cq.answer()


# ──────────────────────────────────────────────────────────
# /stats  (or 📊 button)
# ──────────────────────────────────────────────────────────
@dp.message(Command("stats"))
async def cmd_stats(msg: Message):
    user_id = msg.from_user.id
    await db.ensure_user(user_id, msg.from_user.first_name or "Дима")
    stats = await db.get_month_stats(user_id)
    now   = datetime.now()

    month_names = ["Январь","Февраль","Март","Апрель","Май","Июнь",
                   "Июль","Август","Сентябрь","Октябрь","Ноябрь","Декабрь"]
    month_name = month_names[now.month - 1]

    lines = [
        f"📊 <b>{month_name} {now.year}</b>\n",
        f"💚 Доходы:   <b>+{fmt(stats['income'])} ₽</b>",
        f"❤️ Расходы:  <b>−{fmt(stats['expense'])} ₽</b>",
        f"━━━━━━━━━━━━━━━",
        f"💼 Баланс:   <b>{fmt(stats['balance'])} ₽</b>",
    ]

    recent = stats["txs"][:5]
    if recent:
        lines.append("\n<b>Последние операции:</b>")
        for t in recent:
            sign  = "+" if t["kind"] == "income" else "−"
            emoji = "💚" if t["kind"] == "income" else "❤️"
            note  = t["note"][:25] + "…" if len(t.get("note", "")) > 25 else t.get("note", "")
            lines.append(f"{emoji} {sign}{fmt(t['amount'])} ₽  <i>{note}</i>")

    await msg.answer("\n".join(lines))


# ──────────────────────────────────────────────────────────
# /goals  (or 🎯 button)
# ──────────────────────────────────────────────────────────
@dp.message(Command("goals"))
async def cmd_goals(msg: Message):
    user_id = msg.from_user.id
    await db.ensure_user(user_id, msg.from_user.first_name or "Дима")
    goals = await db.get_goals(user_id)

    lines = ["🎯 <b>Твои цели</b>\n"]
    for g in goals:
        pct = round(g["saved"] / g["goal_amount"] * 100) if g["goal_amount"] else 0
        bar = progress_bar(g["saved"], g["goal_amount"])
        remaining = g["goal_amount"] - g["saved"]
        lines.append(
            f"{g['emoji']} <b>{g['name']}</b>  <i>({g['type']})</i>\n"
            f"{bar} {pct}%\n"
            f"{fmt(g['saved'])} ₽ / {fmt(g['goal_amount'])} ₽\n"
            f"осталось: {fmt(max(0, remaining))} ₽\n"
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"{g['emoji']} +", callback_data=f"gadj_{g['id']}_add"),
            InlineKeyboardButton(text=f"{g['emoji']} −", callback_data=f"gadj_{g['id']}_sub"),
        ]
        for g in goals
    ] + [[InlineKeyboardButton(text="＋ Добавить цель", callback_data="goal_add_new")]])

    await msg.answer("\n".join(lines), reply_markup=kb)


# ──────────────────────────────────────────────────────────
# Goal adjust callbacks (inline ± buttons)
# ──────────────────────────────────────────────────────────
@dp.callback_query(F.data.startswith("gadj_"))
async def cb_goal_adj(cq: CallbackQuery, state: FSMContext):
    parts   = cq.data.split("_")
    goal_id = int(parts[1])
    op      = parts[2]  # add | sub
    await state.set_state(GoalAdjust.entering_amount)
    await state.update_data(goal_id=goal_id, op=op)
    label = "добавить" if op == "add" else "снять"
    await cq.message.answer(
        f"Введи сумму чтобы {label} с цели (например <b>50000</b> или <b>50к</b>):",
        reply_markup=ReplyKeyboardRemove()
    )
    await cq.answer()


async def do_goal_amount(msg: Message, state: FSMContext):
    from parser import parse_amount
    data    = await state.get_data()
    goal_id = data.get("goal_id")
    op      = data.get("op", "add")
    amount  = parse_amount(msg.text)

    if not amount:
        await msg.answer("Не понял сумму, попробуй ещё раз (например 50000 или 50к):")
        return

    user_id = msg.from_user.id
    goals   = await db.get_goals(user_id)
    goal    = next((g for g in goals if g["id"] == goal_id), None)

    delta = amount if op == "add" else -amount
    await db.update_goal_saved(user_id, goal_id, delta)
    await state.clear()

    new_saved = (goal["saved"] if goal else 0) + delta
    pct = round(new_saved / goal["goal_amount"] * 100) if goal and goal["goal_amount"] else 0
    bar = progress_bar(new_saved, goal["goal_amount"] if goal else 1)
    sign = "+" if op == "add" else "−"
    name = goal["name"] if goal else "Цель"

    await msg.answer(
        f"✅ <b>{name}</b>\n"
        f"{sign}{fmt(amount)} ₽\n\n"
        f"{bar} {pct}%\n"
        f"{fmt(new_saved)} ₽",
        reply_markup=main_keyboard(MINI_APP_URL),
    )


# ──────────────────────────────────────────────────────────
# /settings  (or ⚙️ button)
# ──────────────────────────────────────────────────────────
@dp.message(Command("settings"))
async def cmd_settings(msg: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить имя", callback_data="settings_rename")],
        [InlineKeyboardButton(text="🗑 Сбросить историю", callback_data="settings_reset")],
    ])
    await msg.answer("⚙️ <b>Настройки JARVIS</b>", reply_markup=kb)


@dp.callback_query(F.data == "settings_rename")
async def cb_rename(cq: CallbackQuery, state: FSMContext):
    await state.set_state(Renaming.waiting_name)
    await cq.message.answer("Введи новое имя:", reply_markup=ReplyKeyboardRemove())
    await cq.answer()


async def do_rename(msg: Message, state: FSMContext):
    name = msg.text.strip()[:32]
    await db.set_user_name(msg.from_user.id, name)
    await state.clear()
    await msg.answer(f"✅ Имя изменено на <b>{name}</b>", reply_markup=main_keyboard(MINI_APP_URL))


@dp.callback_query(F.data == "settings_reset")
async def cb_reset_confirm(cq: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, сбросить", callback_data="settings_reset_yes"),
            InlineKeyboardButton(text="❌ Отмена",        callback_data="settings_reset_no"),
        ]
    ])
    await cq.message.edit_text("⚠️ Сбросить всю историю транзакций? Цели не тронем.", reply_markup=kb)
    await cq.answer()


@dp.callback_query(F.data == "settings_reset_yes")
async def cb_reset_yes(cq: CallbackQuery):
    await db.reset_history(cq.from_user.id)
    await cq.message.edit_text("✅ История транзакций сброшена.")
    await cq.answer()


@dp.callback_query(F.data == "settings_reset_no")
async def cb_reset_no(cq: CallbackQuery):
    await cq.message.edit_text("Отменено.")
    await cq.answer()


# ──────────────────────────────────────────────────────────
# /help
# ──────────────────────────────────────────────────────────
@dp.message(Command("help"))
async def cmd_help(msg: Message):
    await msg.answer(
        "💡 <b>Как использовать JARVIS</b>\n\n"
        "<b>Доходы:</b>\n"
        "• <i>заработал 150к с фриланса</i>\n"
        "• <i>получил зп 200000</i>\n"
        "• <i>пришло 50к от Данила</i>\n\n"
        "<b>Расходы:</b>\n"
        "• <i>потратил 3500 на еду</i>\n"
        "• <i>купил кроссы за 12к</i>\n"
        "• <i>заплатил 45000 за аренду</i>\n\n"
        "<b>Цели:</b>\n"
        "• <i>отложил 50к на BMW</i>\n"
        "• <i>закинул 20к на переезд</i>\n"
        "• <i>накопил 10к на долг</i>\n\n"
        "<b>Команды:</b>\n"
        "/stats — статистика месяца\n"
        "/goals — прогресс по целям\n"
        "/settings — настройки\n"
    )


# ──────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────
async def main():
    await db.init_db()
    await start_scheduler(bot)
    log.info("⚡️ JARVIS bot starting...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
