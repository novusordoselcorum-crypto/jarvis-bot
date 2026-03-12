"""
JARVIS Finance Bot — Scheduled Notifications
3x/day via APScheduler + Claude API for motivational text
"""
import logging
import os
from datetime import datetime

import anthropic
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from aiogram import Bot

import db

log = logging.getLogger(__name__)

ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL  = "claude-sonnet-4-20250514"

# ──────────────────────────────────────────────────────────
# Claude text generator
# ──────────────────────────────────────────────────────────
async def generate_notification(user: dict, goals: list[dict], stats: dict, time_of_day: str) -> str:
    """
    Ask Claude to generate a short motivational message for Дима.
    Falls back to a simple template if API key missing.
    """
    if not ANTHROPIC_KEY:
        return _fallback_text(user, goals, stats, time_of_day)

    goals_text = "\n".join(
        f"  • {g['emoji']} {g['name']} ({g['type']}): накоплено {g['saved']:,} ₽ из {g['goal_amount']:,} ₽ "
        f"({round(g['saved']/g['goal_amount']*100) if g['goal_amount'] else 0}%)"
        for g in goals
    )
    balance_text = (
        f"Доходы за месяц: {stats['income']:,} ₽, "
        f"расходы: {stats['expense']:,} ₽, "
        f"баланс: {stats['balance']:,} ₽"
    )
    time_ctx = {
        "morning":   "доброе утро",
        "afternoon": "середина дня",
        "evening":   "вечер",
    }.get(time_of_day, "")

    prompt = (
        f"Ты JARVIS — личный финансовый ИИ-помощник {user['name']}а. "
        f"Сейчас {time_ctx}. "
        f"Напиши короткое мотивационное уведомление (2-3 предложения) на русском языке. "
        f"Упомяни конкретную мечту или цель человека. Будь живым, дерзким, как JARVIS из Iron Man. "
        f"Используй данные:\n"
        f"{balance_text}\n"
        f"Цели:\n{goals_text}\n\n"
        f"Не используй HTML. Только текст. Без приветствия в начале."
    )

    try:
        client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_KEY)
        msg    = await client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip()
    except Exception as e:
        log.warning(f"Claude API error: {e}")
        return _fallback_text(user, goals, stats, time_of_day)


def _fallback_text(user: dict, goals: list[dict], stats: dict, time_of_day: str) -> str:
    greet = {"morning": "☀️ Доброе утро", "afternoon": "⚡️ Середина дня", "evening": "🌙 Вечер"}.get(time_of_day, "⚡️")
    name = user.get("name", "Дима")

    # pick the goal furthest from completion as motivation
    if goals:
        target = max(goals, key=lambda g: (g["goal_amount"] - g["saved"]))
        remaining = max(0, target["goal_amount"] - target["saved"])
        pct = round(target["saved"] / target["goal_amount"] * 100) if target["goal_amount"] else 0
        goal_line = f"{target['emoji']} До {target['name']} осталось {remaining:,} ₽ ({pct}% готово)."
    else:
        goal_line = "Твои мечты ждут."

    if stats["balance"] >= 0:
        balance_line = f"За этот месяц ты в плюсе на {stats['balance']:,} ₽."
    else:
        balance_line = f"Расходы превысили доходы на {abs(stats['balance']):,} ₽ — есть над чем поработать."

    return f"{greet}, {name}!\n{balance_line} {goal_line}"


# ──────────────────────────────────────────────────────────
# Send to all users
# ──────────────────────────────────────────────────────────
async def send_notification(bot: Bot, time_of_day: str):
    user_ids = await db.get_all_user_ids()
    log.info(f"Sending {time_of_day} notifications to {len(user_ids)} users")

    for uid in user_ids:
        try:
            user  = await db.get_user(uid)
            goals = await db.get_goals(uid)
            stats = await db.get_month_stats(uid)
            text  = await generate_notification(user, goals, stats, time_of_day)
            await bot.send_message(uid, f"⚡️ <b>JARVIS</b>\n\n{text}", parse_mode="HTML")
        except Exception as e:
            log.warning(f"Failed to notify user {uid}: {e}")


# ──────────────────────────────────────────────────────────
# Scheduler setup
# ──────────────────────────────────────────────────────────
async def start_scheduler(bot: Bot):
    tz = os.getenv("TZ", "Europe/Moscow")
    scheduler = AsyncIOScheduler(timezone=tz)

    # 9:00  — morning
    scheduler.add_job(
        send_notification, CronTrigger(hour=9, minute=0, timezone=tz),
        args=[bot, "morning"], id="morning", replace_existing=True,
    )
    # 14:00 — afternoon
    scheduler.add_job(
        send_notification, CronTrigger(hour=14, minute=0, timezone=tz),
        args=[bot, "afternoon"], id="afternoon", replace_existing=True,
    )
    # 21:00 — evening
    scheduler.add_job(
        send_notification, CronTrigger(hour=21, minute=0, timezone=tz),
        args=[bot, "evening"], id="evening", replace_existing=True,
    )

    scheduler.start()
    log.info(f"Scheduler started (tz={tz}): 09:00, 14:00, 21:00")
    return scheduler
