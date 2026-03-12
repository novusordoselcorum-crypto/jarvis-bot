"""
JARVIS Finance Bot — Database Layer
SQLite via aiosqlite, per-user isolated data
"""
import aiosqlite
import json
import os
from datetime import datetime, date

DB_PATH = os.getenv("DB_PATH", "jarvis.db")

INITIAL_GOALS = [
    {"id": 1, "name": "BMW M4",       "goal": 8_000_000, "saved": 240_000, "emoji": "🚗", "type": "мечта",
     "aliases": ["бмв", "bmw", "машин", "тачк"]},
    {"id": 2, "name": "Переезд в США", "goal": 3_000_000, "saved":  85_000, "emoji": "🗽", "type": "мечта",
     "aliases": ["сша", "usa", "америк", "переезд", "штат"]},
    {"id": 3, "name": "Закрыть долг", "goal":   500_000, "saved": 120_000, "emoji": "💸", "type": "цель",
     "aliases": ["долг", "кредит", "займ", "debt"]},
]


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id     INTEGER PRIMARY KEY,
                name        TEXT    DEFAULT 'Дима',
                created_at  TEXT    DEFAULT (datetime('now'))
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                kind        TEXT    NOT NULL,   -- 'income' | 'expense'
                amount      INTEGER NOT NULL,
                note        TEXT    DEFAULT '',
                created_at  TEXT    DEFAULT (datetime('now'))
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS goals (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                name        TEXT    NOT NULL,
                goal_amount INTEGER NOT NULL,
                saved       INTEGER DEFAULT 0,
                emoji       TEXT    DEFAULT '🎯',
                type        TEXT    DEFAULT 'цель',
                aliases     TEXT    DEFAULT '[]'
            )
        """)
        await db.commit()


async def ensure_user(user_id: int, name: str = "Дима"):
    """Create user + default goals if not exists."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            await db.execute("INSERT INTO users(user_id, name) VALUES(?,?)", (user_id, name))
            for g in INITIAL_GOALS:
                await db.execute(
                    "INSERT INTO goals(user_id,name,goal_amount,saved,emoji,type,aliases) VALUES(?,?,?,?,?,?,?)",
                    (user_id, g["name"], g["goal"], g["saved"], g["emoji"], g["type"], json.dumps(g["aliases"]))
                )
            await db.commit()


async def get_user(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def set_user_name(user_id: int, name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET name=? WHERE user_id=?", (name, user_id))
        await db.commit()


async def add_transaction(user_id: int, kind: str, amount: int, note: str = "") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO transactions(user_id,kind,amount,note) VALUES(?,?,?,?)",
            (user_id, kind, amount, note)
        )
        await db.commit()
        return cur.lastrowid


async def get_transactions(user_id: int, year: int = None, month: int = None) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if year and month:
            async with db.execute(
                "SELECT * FROM transactions WHERE user_id=? AND strftime('%Y-%m', created_at)=? ORDER BY created_at DESC",
                (user_id, f"{year:04d}-{month:02d}")
            ) as cur:
                rows = await cur.fetchall()
        else:
            async with db.execute(
                "SELECT * FROM transactions WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
                (user_id,)
            ) as cur:
                rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def get_month_stats(user_id: int) -> dict:
    now = datetime.now()
    txs = await get_transactions(user_id, now.year, now.month)
    income  = sum(t["amount"] for t in txs if t["kind"] == "income")
    expense = sum(t["amount"] for t in txs if t["kind"] == "expense")
    return {"income": income, "expense": expense, "balance": income - expense, "txs": txs}


async def get_goals(user_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM goals WHERE user_id=? ORDER BY id", (user_id,)) as cur:
            rows = await cur.fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["aliases"] = json.loads(d["aliases"])
        result.append(d)
    return result


async def update_goal_saved(user_id: int, goal_id: int, delta: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE goals SET saved = MAX(0, saved + ?) WHERE id=? AND user_id=?",
            (delta, goal_id, user_id)
        )
        await db.commit()


async def reset_history(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM transactions WHERE user_id=?", (user_id,))
        await db.commit()


async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cur:
            rows = await cur.fetchall()
    return [r[0] for r in rows]
