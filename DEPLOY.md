# JARVIS Bot — Deploy Guide

## Что нужно сделать (10 минут)

---

### 1. Создай Telegram бота (2 мин)
1. Открой @BotFather в Telegram
2. `/newbot` → введи имя: `J.A.R.V.I.S Finance`
3. Введи username: `jarvis_finance_bot` (или любой свободный)
4. **Скопируй токен** — вида `1234567890:ABCdef...`
5. `/setdomain` → введи свой Netlify URL (для Mini App)
6. `/newapp` → добавь Mini App кнопку, укажи свой Netlify URL

---

### 2. Задеплой Mini App на Netlify (2 мин)
1. Зайди на netlify.com → Log in with GitHub
2. "Add new site" → "Deploy manually"
3. Перетащи файл `index.html` в окно
4. Netlify даст URL вида `https://amazing-fox-123.netlify.app`
5. **Скопируй URL** — он понадобится для бота

---

### 3. Залей бота на Railway (5 мин)
1. Зайди на railway.app → Login with GitHub
2. "New Project" → "Deploy from GitHub repo"
3. Залей папку `jarvis-bot` в новый GitHub репозиторий
4. Railway автоматически задеплоит

**Или через CLI (быстрее):**
```bash
# Установи Railway CLI
npm install -g @railway/cli
# В папке jarvis-bot:
railway login
railway init
railway up
```

---

### 4. Добавь переменные окружения в Railway
В дашборде Railway → Variables → Add:

| Переменная | Значение |
|-----------|---------|
| `BOT_TOKEN` | твой токен от BotFather |
| `ANTHROPIC_API_KEY` | `sk-ant-...` из console.anthropic.com |
| `MINI_APP_URL` | твой Netlify URL |
| `TZ` | `Europe/Moscow` |
| `DB_PATH` | `/app/data/jarvis.db` |

---

### 5. Проверь
1. Найди бота в Telegram
2. `/start` — должно ответить
3. Напиши `заработал 100к с проекта` — должно записать
4. Нажми "🚀 Открыть JARVIS" — должен открыться Mini App

---

## Структура файлов
```
jarvis-bot/
├── bot.py          # Основной бот
├── db.py           # База данных SQLite
├── parser.py       # Smart NLP парсер
├── scheduler.py    # Уведомления 3x/день + Claude
├── requirements.txt
├── Procfile
├── railway.toml
└── .env.example    # Шаблон переменных
```

## Уведомления
Бот отправляет 3 уведомления в день (по московскому времени):
- **09:00** — доброе утро + мотивация
- **14:00** — дневной апдейт
- **21:00** — вечерний итог

Если нет `ANTHROPIC_API_KEY` — будет простой текст без AI.

## Бесплатные лимиты
- **Netlify**: 100GB трафика/мес — хватит на всё
- **Railway**: $5 кредитов/мес (~500 часов) — хватит на личного бота
