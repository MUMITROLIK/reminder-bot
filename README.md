# 🔔 Reminder Bot — Telegram бот для напоминаний

## Описание

Telegram-бот для создания и управления напоминаниями.
Поддерживает гибкий формат времени: через N минут/часов/дней или конкретное время/дату.
Использует APScheduler для надёжного планирования задач.

## Технологии

- **Python 3.11+**
- `python-telegram-bot 20.x` — async Bot API
- `APScheduler 3.x` — планировщик задач
- `python-dotenv` — переменные окружения

## Установка

```bash
cd reminder_bot
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Настройка

```bash
cp .env.example .env
```

```env
TELEGRAM_TOKEN=123456789:ABCdef...
```

## Запуск

```bash
python bot.py
```

## Примеры использования

```
/remind 30m Позвонить маме
✅ Напоминание создано!
📝 Текст: Позвонить маме
⏰ Время: 04.04.2026 в 15:30
🆔 ID: a1b2c3d4

/remind 14:30 Встреча с командой
/remind 2h Проверить почту
/remind 25.12 12:00 С Новым годом!

/list
📋 Активные напоминания:
🆔 a1b2c3d4
⏰ 04.04.2026 15:30
📝 Позвонить маме

/cancel a1b2c3d4
✅ Напоминание отменено!
```

> **Скриншот:** `[screenshot placeholder]`
