"""
JARVIS Finance Bot — Smart Russian NLP Parser
Same logic as the JS version in index.html
"""
import re

# ──────────────────────────────────────────────────────────
# Keywords
# ──────────────────────────────────────────────────────────
INCOME_KW = [
    "заработал", "заработала", "получил", "получила", "пришло",
    "начислили", "пришли", "зарплата", "зп", "аванс", "доход",
    "продал", "продала", "фриланс", "оплатили", "перевели", "упало"
]
EXPENSE_KW = [
    "потратил", "потратила", "купил", "купила", "заплатил", "заплатила",
    "оплатил", "оплатила", "списалось", "снял", "расход", "трата",
    "ушло", "истратил", "стоило"
]
GOAL_ADD_KW = [
    "отложил", "отложила", "накопил", "накопила", "закинул", "закинула",
    "добавил", "добавила", "пополнил", "пополнила", "положил", "положила",
    "скопил", "скопила", "сохранил", "сохранила"
]
GOAL_SUB_KW = [
    "снял с", "убрал из", "потратил из", "вычел из", "снял из"
]


# ──────────────────────────────────────────────────────────
# Amount extractor
# ──────────────────────────────────────────────────────────
def parse_amount(text: str) -> int | None:
    t = text.lower()
    # млн / миллион
    m = re.search(r"(\d+[.,]?\d*)\s*(млн|миллион)", t)
    if m:
        return round(float(m.group(1).replace(",", ".")) * 1_000_000)
    # к / тыс
    m = re.search(r"(\d+[.,]?\d*)\s*(тыс|тысяч|[кk])(?=[^а-яa-z]|$)", t, re.IGNORECASE)
    if m:
        return round(float(m.group(1).replace(",", ".")) * 1_000)
    # plain number (with optional spaces)
    m = re.search(r"\b(\d[\d\s]{0,10}\d|\d{1,7})\b", t)
    if m:
        return int(m.group(1).replace(" ", ""))
    return None


# ──────────────────────────────────────────────────────────
# Goal matcher
# ──────────────────────────────────────────────────────────
def find_goal(text: str, goals: list[dict]) -> dict | None:
    t = text.lower()
    for g in goals:
        if g["name"].lower() in t:
            return g
        for alias in g.get("aliases", []):
            if alias.lower() in t:
                return g
    return None


# ──────────────────────────────────────────────────────────
# Main parser
# ──────────────────────────────────────────────────────────
def smart_parse(text: str, goals: list[dict]) -> dict | None:
    """
    Returns one of:
      {"kind": "income",   "amount": int, "note": str}
      {"kind": "expense",  "amount": int, "note": str}
      {"kind": "goal",     "amount": int, "op": "add"|"sub", "goal": dict, "note": str}
      None  — not recognised
    """
    if not text or not text.strip():
        return None

    amt = parse_amount(text)
    if not amt:
        return None

    l = text.lower()

    # Goal sub
    is_sub = any(k in l for k in GOAL_SUB_KW)
    # Goal add
    is_goal_add = any(k in l for k in GOAL_ADD_KW)

    if is_sub or is_goal_add:
        goal = find_goal(text, goals)
        return {
            "kind": "goal",
            "amount": amt,
            "op": "sub" if is_sub else "add",
            "goal": goal,
            "note": text.strip(),
        }

    is_income  = any(k in l for k in INCOME_KW)
    is_expense = any(k in l for k in EXPENSE_KW)

    if is_income:
        return {"kind": "income",  "amount": amt, "note": text.strip()}
    if is_expense:
        return {"kind": "expense", "amount": amt, "note": text.strip()}

    return None
