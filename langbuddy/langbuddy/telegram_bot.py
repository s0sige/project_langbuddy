from __future__ import annotations

import os
import time
import logging
from dataclasses import dataclass, field, replace
from typing import Dict, Optional, Tuple

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

from langbuddy.config import Settings
from langbuddy.logger import setup_logging
from langbuddy.memory.session_memory import SessionMemory
from langbuddy.chains.exercise_chain import ExerciseService
from langbuddy.chains.checker_chain import CheckerService
from langbuddy.chains.tutor_chain import TutorService
from langbuddy.chains.plan_chain import PlanService
from langbuddy.tools.progress_tool import ProgressStore
from langbuddy.rag.build_index import build_or_load_retriever
from langbuddy.schemas import Exercise, CheckResult

log = logging.getLogger("langbuddy.telegram")

# Антиспам: 1 запрос раз в N секунд на чат
RATE_LIMIT_SECONDS = 6.0


@dataclass
class ChatSession:
    memory: SessionMemory = field(default_factory=SessionMemory)
    last_exercise: Optional[Exercise] = None
    last_check: Optional[CheckResult] = None
    # Персональные настройки языка (на чат)
    target_language: str = "en"
    student_native: str = "ru"


class SessionStore:
    def __init__(self) -> None:
        self._sessions: Dict[int, ChatSession] = {}

    def get(self, chat_id: int) -> ChatSession:
        if chat_id not in self._sessions:
            self._sessions[chat_id] = ChatSession()
        return self._sessions[chat_id]


# Поддерживаемые языки (можешь расширить список)
SUPPORTED_LANGS = {
    "en": "English",
    "es": "Español",
    "de": "Deutsch",
    "fr": "Français",
    "it": "Italiano",
    "tr": "Türkçe",
    "pt": "Português",
    "zh": "中文",
    "ja": "日本語",
    "ko": "한국어",
}

HELP_TEXT = """LangBuddy — ассистент по изучению языков

Быстрый старт:
1) /lang — выбери язык обучения
2) /plan <to_level> — план по темам до нужного уровня
3) /exercise <topic> [level] [type] — получи упражнение
4) /answer <ответ> — проверка
5) /explain — короткое объяснение

Как правильно задавать /exercise:
• topic — тема (можно несколько слов)
• level — уровень (A1/A2/B1/B2/C1)
• type — тип упражнения:
  - cloze: Fill in the blank (пропуски)
  - translation: Перевод
  - mcq: Multiple choice (варианты)
  - error_correction: Исправь ошибку

Примеры:
 /exercise present perfect A2 cloze
 /exercise articles A2 error_correction
 /exercise food vocabulary A2 translation
 /exercise first conditional B1 mcq

"""

def _parse_exercise_args(text: str, default_level: str, default_type: str) -> Tuple[Optional[str], str, str]:
    parts = text.strip().split()
    if len(parts) < 2:
        return None, default_level, default_type

    args = parts[1:]
    if len(args) >= 3:
        level = args[-2]
        ex_type = args[-1]
        topic = " ".join(args[:-2])
        return topic, level, ex_type

    if len(args) == 2:
        return " ".join(args), default_level, default_type

    return args[0], default_level, default_type


def _rate_limited(chat_id: int, bot_data: dict) -> float:
    now = time.monotonic()
    last_map = bot_data.setdefault("_last_request_ts", {})
    last = float(last_map.get(chat_id, 0.0))
    delta = now - last
    if delta >= RATE_LIMIT_SECONDS:
        last_map[chat_id] = now
        return 0.0
    return RATE_LIMIT_SECONDS - delta


async def _guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    chat_id = update.effective_chat.id
    wait = _rate_limited(chat_id, context.application.bot_data)
    if wait > 0:
        await update.message.reply_text(f"Слишком часто 🙂 Подожди {wait:.1f} сек.")
        return False
    return True


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Привет! Я LangBuddy 🙂\n\n" + HELP_TEXT)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT)


async def exercise_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    settings: Settings = context.application.bot_data["settings"]
    store: SessionStore = context.application.bot_data["store"]

    chat_id = update.effective_chat.id
    sess = store.get(chat_id)
    chat_settings = replace(settings, target_language=sess.target_language, student_native=sess.student_native)


    topic, level, ex_type = _parse_exercise_args(
        update.message.text,
        settings.default_level,
        settings.default_exercise_type,
    )
    if not topic:
        await update.message.reply_text(
        "Использование: /exercise <topic> [level] [type]\n\n"
        "Примеры:\n"
        "/exercise present perfect A2 cloze\n"
        "/exercise articles A2 error_correction\n"
        "/exercise food vocabulary A2 translation\n"
        "/exercise first conditional B1 mcq"
    )
        return

    exercise_svc = ExerciseService(settings=chat_settings, memory=sess.memory)

    log.info("TG /exercise chat=%s topic=%s level=%s type=%s", chat_id, topic, level, ex_type)
    try:
        ex = exercise_svc.generate(topic=topic, level=level, exercise_type=ex_type)
    except Exception as e:
        log.exception("Ошибка генерации: %s", e)
        await update.message.reply_text("Не получилось сгенерировать упражнение (ошибка API/формат). Попробуй ещё раз.")
        return

    sess.last_exercise = ex
    sess.last_check = None

    await update.message.reply_text("Упражнение:\n\n" + ex.render())
    await update.message.reply_text("Ответь так: /answer <твой ответ>")


async def answer_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    settings: Settings = context.application.bot_data["settings"]
    store: SessionStore = context.application.bot_data["store"]
    progress: ProgressStore = context.application.bot_data["progress"]

    chat_id = update.effective_chat.id
    sess = store.get(chat_id)
    chat_settings = replace(settings, target_language=sess.target_language, student_native=sess.student_native)


    if sess.last_exercise is None:
        await update.message.reply_text("Сначала создай упражнение: /exercise <topic>")
        return

    answer = update.message.text[len("/answer"):].strip()
    if not answer:
        await update.message.reply_text("Пустой ответ. Пример: /answer I have seen it.")
        return

    checker_svc = CheckerService(settings=chat_settings, memory=sess.memory)

    log.info("TG /answer chat=%s", chat_id)
    try:
        res = checker_svc.check(exercise=sess.last_exercise, student_answer=answer)
    except Exception as e:
        log.exception("Ошибка проверки: %s", e)
        await update.message.reply_text("Не получилось проверить ответ (ошибка API/формат). Попробуй ещё раз.")
        return

    sess.last_check = res

    try:
        progress.add_attempt(
            topic=sess.last_exercise.topic,
            level=sess.last_exercise.level,
            exercise_type=sess.last_exercise.exercise_type,
            prompt=sess.last_exercise.prompt,
            expected=sess.last_exercise.expected_answer,
            student_answer=answer,
            score=res.score,
            is_correct=res.is_correct,
            feedback=res.feedback_short,
        )
    except Exception as e:
        log.exception("Не удалось сохранить прогресс: %s", e)

    await update.message.reply_text("Результат:\n\n" + res.render())
    await update.message.reply_text("Если хочешь объяснение: /explain")


async def explain_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    settings: Settings = context.application.bot_data["settings"]
    store: SessionStore = context.application.bot_data["store"]

    chat_id = update.effective_chat.id
    sess = store.get(chat_id)
    chat_settings = replace(settings, target_language=sess.target_language, student_native=sess.student_native)


    if sess.last_exercise is None:
        await update.message.reply_text("Сначала создай упражнение: /exercise <topic>")
        return

    tutor_svc = TutorService(
        settings=chat_settings,
        memory=sess.memory,
        retriever=context.application.bot_data.get("retriever"),
    )

    log.info("TG /explain chat=%s", chat_id)
    try:
        text = tutor_svc.explain(exercise=sess.last_exercise, last_check=sess.last_check)
    except Exception as e:
        log.exception("Ошибка explain: %s", e)
        await update.message.reply_text("Не получилось дать объяснение. Попробуй ещё раз.")
        return

    await update.message.reply_text("Объяснение:\n\n" + text)


async def progress_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    progress: ProgressStore = context.application.bot_data["progress"]
    try:
        stats = progress.get_stats()
    except Exception as e:
        log.exception("Ошибка прогресса: %s", e)
        await update.message.reply_text("Не получилось прочитать прогресс.")
        return

    await update.message.reply_text("Прогресс:\n" + str(stats))


async def index_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    settings: Settings = context.application.bot_data["settings"]
    if not settings.enable_retrieval:
        await update.message.reply_text("Retrieval выключен. Включи ENABLE_RETRIEVAL=1 в .env и перезапусти.")
        return

    try:
        retriever = build_or_load_retriever(settings, force_rebuild=True)
        context.application.bot_data["retriever"] = retriever
    except Exception as e:
        log.exception("Ошибка индекса: %s", e)
        await update.message.reply_text("Не удалось построить индекс.")
        return

    await update.message.reply_text("Индекс построен. Теперь /explain будет опираться на docs/.")




CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]


def _is_level(x: str) -> bool:
    return x.upper() in CEFR_ORDER


def _normalize_level(x: str) -> str:
    return x.upper().strip()


def _levels_range(from_level: str, to_level: str) -> list[str]:
    a = CEFR_ORDER.index(from_level)
    b = CEFR_ORDER.index(to_level)
    if a > b:
        a, b = b, a
    return CEFR_ORDER[a : b + 1]


async def plan_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    store: SessionStore = context.application.bot_data["store"]
    settings: Settings = context.application.bot_data["settings"]

    chat_id = update.effective_chat.id
    sess = store.get(chat_id)

    # /plan B2
    # /plan A2 B2
    # /plan de B2
    # /plan de A2 B2
    parts = (update.message.text or "").strip().split()
    args = parts[1:]

    lang_code = sess.target_language
    from_level = settings.default_level
    to_level = None

    if len(args) == 0:
        await update.message.reply_text(
            "Использование: /plan <to_level> [from_level]\n"
            "или: /plan <lang_code> <to_level> [from_level]\n\n"
            "Примеры:\n"
            "/plan B1\n"
            "/plan A2 B2\n"
            "/plan de B2\n"
            "/plan es A2 B1"
        )
        return

    # если первый аргумент — язык
    if args[0].lower() in SUPPORTED_LANGS:
        lang_code = args[0].lower()
        args = args[1:]

    if len(args) == 1:
        to_level = args[0]
    elif len(args) >= 2:
        # допускаем /plan A2 B2 (from, to)
        from_level = args[0]
        to_level = args[1]

    if to_level is None or not _is_level(to_level):
        await update.message.reply_text("Укажи корректный уровень: A1/A2/B1/B2/C1/C2. Например: /plan B2")
        return

    if not _is_level(from_level):
        await update.message.reply_text("Начальный уровень должен быть A1/A2/B1/B2/C1/C2. Например: /plan A2 B2")
        return

    from_level = _normalize_level(from_level)
    to_level = _normalize_level(to_level)

    # сохраняем выбранный язык в сессию (если указали через /plan)
    sess.target_language = lang_code

    # красивое имя языка
    target_lang_name = SUPPORTED_LANGS.get(lang_code, lang_code)

    # План — отдельная цепочка (LangChain)
    plan_svc = PlanService(settings=replace(settings, target_language=lang_code, student_native=sess.student_native))

    try:
        plan = plan_svc.generate(target_language=target_lang_name, from_level=from_level, to_level=to_level)
    except Exception as e:
        log.exception("Ошибка генерации плана: %s", e)
        await update.message.reply_text("Не получилось составить план (ошибка API/формат). Попробуй ещё раз.")
        return

    await update.message.reply_text(plan.render())


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store: SessionStore = context.application.bot_data["store"]
    settings: Settings = context.application.bot_data["settings"]

    chat_id = update.effective_chat.id
    sess = store.get(chat_id)

    # Инициализация дефолтов из .env при первом использовании
    if sess.target_language == "en" and getattr(settings, "target_language", "en") != "en":
        sess.target_language = settings.target_language
    if sess.student_native == "ru" and getattr(settings, "student_native", "ru") != "ru":
        sess.student_native = settings.student_native

    buttons = []
    row = []
    for code, title in SUPPORTED_LANGS.items():
        row.append(InlineKeyboardButton(title, callback_data=f"lang:{code}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    current = SUPPORTED_LANGS.get(sess.target_language, sess.target_language)
    await update.message.reply_text(
        f"Выбери язык обучения. Сейчас: {current}",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def lang_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    store: SessionStore = context.application.bot_data["store"]
    chat_id = query.message.chat.id
    sess = store.get(chat_id)

    data = query.data or ""
    if not data.startswith("lang:"):
        return

    code = data.split(":", 1)[1].strip()
    if code not in SUPPORTED_LANGS:
        await query.edit_message_text("Неизвестный язык.")
        return

    sess.target_language = code
    await query.edit_message_text(f"Ок! Теперь язык обучения: {SUPPORTED_LANGS[code]}")


async def fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Напиши /help — покажу команды и примеры.")



async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Глобальный обработчик ошибок, чтобы бот не молчал
    log.exception("Unhandled exception in Telegram handler", exc_info=context.error)
    try:
        if isinstance(update, Update) and update.effective_message:
            await update.effective_message.reply_text("Упс, произошла ошибка. Попробуй ещё раз или /help.")
    except Exception:
        pass

def run() -> None:
    load_dotenv()
    setup_logging()

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("ENV TELEGRAM_BOT_TOKEN is required")

    settings = Settings.from_env()

    progress = ProgressStore(storage_path=settings.progress_path)
    store = SessionStore()

    retriever = None
    if settings.enable_retrieval:
        try:
            retriever = build_or_load_retriever(settings)
        except Exception as e:
            log.exception("Retrieval не поднялся: %s", e)
            retriever = None

    app = Application.builder().token(token).build()
    app.bot_data["settings"] = settings
    app.bot_data["progress"] = progress
    app.bot_data["store"] = store
    app.bot_data["retriever"] = retriever

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("exercise", exercise_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("plan", plan_cmd))
    app.add_handler(CallbackQueryHandler(lang_callback, pattern=r"^lang:"))
    app.add_handler(CommandHandler("answer", answer_cmd))
    app.add_handler(CommandHandler("explain", explain_cmd))
    app.add_handler(CommandHandler("progress", progress_cmd))
    app.add_handler(CommandHandler("index", index_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, fallback))

    app.add_error_handler(on_error)

    log.info("Telegram bot started.")
    app.run_polling()


if __name__ == "__main__":
    run()
