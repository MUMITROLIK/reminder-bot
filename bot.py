"""
Telegram бот для создания напоминаний.
Поддерживает одноразовые напоминания с гибким форматом времени.
Использует APScheduler для планирования задач.

Команды:
    /start              — приветственное сообщение
    /remind [время] [текст] — создать напоминание
    /list               — список активных напоминаний
    /cancel [id]        — отменить напоминание
"""

import os
import re
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.memory import MemoryJobStore
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# Загружаем переменные окружения
load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")

# Настраиваем логирование
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Создаём планировщик задач
scheduler = AsyncIOScheduler(
    jobstores={"default": MemoryJobStore()},
    timezone="Europe/Kiev",  # Временная зона (можно изменить в .env)
)

# Хранилище пользовательских напоминаний: {chat_id: {job_id: описание}}
user_reminders: dict[int, dict[str, str]] = {}


def parse_time(time_str: str) -> datetime | None:
    """
    Разбирает строку времени и возвращает datetime объект.

    Поддерживаемые форматы:
        - "30m" или "30мин"   — через 30 минут
        - "2h" или "2ч"       — через 2 часа
        - "1d" или "1д"       — через 1 день
        - "14:30"             — сегодня в 14:30
        - "25.12 14:30"       — 25 декабря в 14:30
    """
    now = datetime.now()

    # Формат: число + единица (30m, 2h, 1d)
    match = re.match(r"^(\d+)(m|мин|h|ч|d|д)$", time_str.lower())
    if match:
        value = int(match.group(1))
        unit = match.group(2)

        if unit in ("m", "мин"):
            return now + timedelta(minutes=value)
        elif unit in ("h", "ч"):
            return now + timedelta(hours=value)
        elif unit in ("d", "д"):
            return now + timedelta(days=value)

    # Формат: ЧЧ:ММ
    match = re.match(r"^(\d{1,2}):(\d{2})$", time_str)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        # Если время уже прошло — переносим на следующий день
        if target <= now:
            target += timedelta(days=1)
        return target

    # Формат: ДД.ММ ЧЧ:ММ
    match = re.match(r"^(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})$", time_str)
    if match:
        day, month, hour, minute = (int(x) for x in match.groups())
        target = now.replace(
            month=month, day=day, hour=hour, minute=minute, second=0, microsecond=0
        )
        # Если дата прошла — переносим на следующий год
        if target <= now:
            target = target.replace(year=now.year + 1)
        return target

    return None


async def send_reminder(context, chat_id: int, job_id: str, text: str) -> None:
    """
    Функция, которую вызывает планировщик при наступлении времени напоминания.
    Отправляет сообщение пользователю и удаляет задачу из списка.
    """
    await context.bot.send_message(
        chat_id=chat_id,
        text=f"🔔 *Напоминание!*\n\n{text}",
        parse_mode="Markdown",
    )

    # Удаляем выполненное напоминание из хранилища
    if chat_id in user_reminders and job_id in user_reminders[chat_id]:
        del user_reminders[chat_id][job_id]
        logger.info(f"Напоминание {job_id} выполнено для chat_id={chat_id}")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /start."""
    text = (
        "🔔 *Бот напоминаний*\n\n"
        "📋 *Команды:*\n"
        "/remind \\[время\\] \\[текст\\] — создать напоминание\n"
        "/list — список активных напоминаний\n"
        "/cancel \\[id\\] — отменить напоминание\n\n"
        "⏱ *Форматы времени:*\n"
        "`30m` — через 30 минут\n"
        "`2h` — через 2 часа\n"
        "`1d` — через 1 день\n"
        "`14:30` — сегодня в 14:30\n"
        "`25.12 14:30` — 25 декабря в 14:30\n\n"
        "📌 *Пример:*\n"
        "/remind 30m Позвонить маме\n"
        "/remind 14:30 Встреча с командой"
    )
    await update.message.reply_text(text, parse_mode="MarkdownV2")


async def cmd_remind(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обработчик /remind [время] [текст].
    Создаёт напоминание в указанное время.
    """
    chat_id = update.effective_chat.id

    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Неверный формат.\n"
            "Пример: /remind 30m Позвонить маме\n"
            "Форматы: 30m, 2h, 1d, 14:30, 25.12 14:30"
        )
        return

    time_str = context.args[0]
    reminder_text = " ".join(context.args[1:])

    # Парсим время
    remind_at = parse_time(time_str)

    if remind_at is None:
        await update.message.reply_text(
            f"❌ Не удалось распознать время: `{time_str}`\n"
            "Примеры: 30m, 2h, 1d, 14:30",
            parse_mode="Markdown",
        )
        return

    # Генерируем уникальный ID для задачи
    job_id = f"remind_{chat_id}_{remind_at.strftime('%Y%m%d%H%M%S')}"

    # Добавляем задачу в планировщик
    scheduler.add_job(
        send_reminder,
        trigger="date",
        run_date=remind_at,
        args=[context, chat_id, job_id, reminder_text],
        id=job_id,
        misfire_grace_time=60,  # допуск опоздания в 60 секунд
    )

    # Сохраняем в пользовательский словарь
    if chat_id not in user_reminders:
        user_reminders[chat_id] = {}

    user_reminders[chat_id][job_id] = {
        "text": reminder_text,
        "time": remind_at.isoformat(),
    }

    # Форматируем время для ответа
    formatted_time = remind_at.strftime("%d.%m.%Y в %H:%M")
    short_id = job_id[-8:]  # короткий ID для отображения

    await update.message.reply_text(
        f"✅ Напоминание создано!\n\n"
        f"📝 Текст: *{reminder_text}*\n"
        f"⏰ Время: *{formatted_time}*\n"
        f"🆔 ID: `{short_id}`",
        parse_mode="Markdown",
    )


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обработчик /list.
    Показывает список всех активных напоминаний пользователя.
    """
    chat_id = update.effective_chat.id
    reminders = user_reminders.get(chat_id, {})

    if not reminders:
        await update.message.reply_text("📭 У вас нет активных напоминаний.")
        return

    lines = ["📋 *Активные напоминания:*\n"]

    for job_id, info in reminders.items():
        dt = datetime.fromisoformat(info["time"])
        formatted = dt.strftime("%d.%m.%Y %H:%M")
        short_id = job_id[-8:]
        lines.append(f"🆔 `{short_id}`\n⏰ {formatted}\n📝 {info['text']}\n")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обработчик /cancel [id].
    Отменяет напоминание по короткому ID.
    """
    chat_id = update.effective_chat.id

    if not context.args:
        await update.message.reply_text(
            "❌ Укажите ID напоминания.\nПример: /cancel a1b2c3d4\n\n"
            "Список ID: /list"
        )
        return

    short_id = context.args[0]
    reminders = user_reminders.get(chat_id, {})

    # Ищем задачу по короткому ID (последние 8 символов полного ID)
    found_job_id = None
    for job_id in reminders:
        if job_id.endswith(short_id):
            found_job_id = job_id
            break

    if not found_job_id:
        await update.message.reply_text(
            f"❌ Напоминание с ID `{short_id}` не найдено.\n"
            "Проверьте список: /list",
            parse_mode="Markdown",
        )
        return

    # Удаляем из планировщика
    try:
        scheduler.remove_job(found_job_id)
    except Exception:
        pass  # Задача могла уже выполниться

    # Удаляем из словаря
    info = reminders.pop(found_job_id)

    await update.message.reply_text(
        f"✅ Напоминание отменено!\n\n"
        f"📝 Было: *{info['text']}*",
        parse_mode="Markdown",
    )


def main() -> None:
    """Точка входа — запускает бота с планировщиком."""
    if not TELEGRAM_TOKEN:
        raise ValueError("Не задан TELEGRAM_TOKEN в файле .env")

    # Создаём приложение
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    # Регистрируем обработчики
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("remind", cmd_remind))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("cancel", cmd_cancel))

    # Запускаем планировщик
    scheduler.start()
    logger.info("Планировщик запущен")

    print("🔔 Бот напоминаний запущен. Для остановки нажмите Ctrl+C")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
