#!/usr/bin/env python3
"""
LangBuddy — CLI ассистент для изучения языков.
Команды:
  /exercise <topic> [level] [type]  - сгенерировать упражнение
  /answer <ваш ответ>               - проверить ответ на последнее упражнение
  /explain                          - объяснить правило/ошибку (с retrieval, если включён)
  /plan <to_level> [from_level]      - план развития по темам до нужного уровня
  /progress                         - показать прогресс
  /index                            - (опц.) построить векторный индекс по docs/
  /help                             - помощь
  /quit                             - выход
"""
from __future__ import annotations

import os
import sys
import json
import logging
from typing import Optional

from dotenv import load_dotenv

from langbuddy.config import Settings
from langbuddy.logger import setup_logging
from langbuddy.memory.session_memory import SessionMemory
from langbuddy.chains.exercise_chain import ExerciseService
from langbuddy.chains.checker_chain import CheckerService
from langbuddy.chains.tutor_chain import TutorService
from langbuddy.chains.plan_chain import PlanService
from langbuddy.tools.progress_tool import ProgressStore
from langbuddy.rag.build_index import build_or_load_retriever


def _print_banner() -> None:
    print("LangBuddy (LangChain Final Project) — ассистент по изучению языков")
    print("Введите /help для списка команд.\n")


def _pretty_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def _parse_exercise_args(raw: str, default_level: str, default_type: str):
    """
    Разбор команды:
      /exercise <topic> [level] [type]
    Поддерживает topic из нескольких слов.

    Правило:
    - если после /exercise 3+ токена: последние 2 = level и type, остальное topic
    - если 1 токен: topic
    - если 2 токена: считаем, что это topic из 2 слов (а level/type берём дефолт)
    """
    parts = raw.strip().split()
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



def main() -> int:
    load_dotenv()
    setup_logging()
    log = logging.getLogger("langbuddy")

    try:
        settings = Settings.from_env()
    except Exception as e:
        print(f"[config error] {e}")
        print("Проверь .env (см. .env.example).")
        return 2

    memory = SessionMemory()
    progress = ProgressStore(storage_path=settings.progress_path)

    # Optional retrieval
    retriever = None
    if settings.enable_retrieval:
        try:
            retriever = build_or_load_retriever(settings)
            log.info("Retrieval включён: retriever готов.")
        except Exception as e:
            log.exception("Не удалось инициализировать retriever: %s", e)
            print("[warn] Retrieval включить не удалось — продолжу без него.")
            retriever = None

    exercise_svc = ExerciseService(settings=settings, memory=memory)
    checker_svc = CheckerService(settings=settings, memory=memory)
    tutor_svc = TutorService(settings=settings, memory=memory, retriever=retriever)
    plan_svc = PlanService(settings=settings)

    _print_banner()

    last_exercise = None
    last_check = None

    while True:
        try:
            raw = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye!")
            return 0

        if not raw:
            print("bot> Пустой запрос. Попробуй /help.")
            continue

        if raw in ("/quit", "/exit"):
            print("bot> bye!")
            return 0

        if raw == "/help":
            print(__doc__)
            continue

        if raw.startswith("/plan"):
            # /plan <to_level> [from_level]
            parts = raw.split()
            args = parts[1:]

            from_level = settings.default_level
            to_level = None

            if len(args) == 0:
                print("bot> Использование: /plan <to_level> [from_level]\n"
                      "Примеры:\n"
                      "  /plan B2\n"
                      "  /plan A2 B2")
                continue

            if len(args) == 1:
                to_level = args[0]
            else:
                from_level, to_level = args[0], args[1]

            to_level = to_level.upper()
            from_level = from_level.upper()
            allowed = {"A1","A2","B1","B2","C1","C2"}
            if to_level not in allowed or from_level not in allowed:
                print("bot> Уровни должны быть A1/A2/B1/B2/C1/C2.")
                continue

            try:
                plan = plan_svc.generate(
                    target_language=settings.target_language,
                    from_level=from_level,
                    to_level=to_level,
                )
            except Exception as e:
                log.exception("Ошибка генерации плана: %s", e)
                print("bot> Не получилось составить план (ошибка API или формат). Попробуй ещё раз.")
                continue

            print("bot>")
            print(plan.render())
            continue


        if raw.startswith("/exercise"):
            # /exercise <topic> [level] [type]
            topic, level, ex_type = _parse_exercise_args(raw, settings.default_level, settings.default_exercise_type)
            if not topic:
                print("bot> Использование: /exercise <topic> [level] [type]")
                continue

            log.info("Команда exercise: topic=%s level=%s type=%s", topic, level, ex_type)
            try:
                ex = exercise_svc.generate(topic=topic, level=level, exercise_type=ex_type)
                last_exercise = ex
                last_check = None
            except Exception as e:
                log.exception("Ошибка генерации упражнения: %s", e)
                print("bot> Не получилось сгенерировать упражнение (ошибка API или формат). Попробуй ещё раз.")
                continue

            print("bot> Упражнение:")
            print(ex.render())
            print("\nbot> Ответь командой: /answer <твой ответ>\n")
            continue

        if raw.startswith("/answer"):
            if last_exercise is None:
                print("bot> Сначала создай упражнение: /exercise <topic>")
                continue

            answer = raw[len("/answer"):].strip()
            if not answer:
                print("bot> Пустой ответ. Пример: /answer I have gone to school.")
                continue

            log.info("Команда answer: проверка ответа.")
            try:
                res = checker_svc.check(exercise=last_exercise, student_answer=answer)
                last_check = res
            except Exception as e:
                log.exception("Ошибка проверки ответа: %s", e)
                print("bot> Не получилось проверить ответ (ошибка API или формат). Попробуй ещё раз.")
                continue

            # Save to progress (tool-like function)
            try:
                progress.add_attempt(
                    topic=last_exercise.topic,
                    level=last_exercise.level,
                    exercise_type=last_exercise.exercise_type,
                    prompt=last_exercise.prompt,
                    expected=last_exercise.expected_answer,
                    student_answer=answer,
                    score=res.score,
                    is_correct=res.is_correct,
                    feedback=res.feedback_short,
                )
            except Exception as e:
                log.exception("Не удалось сохранить прогресс: %s", e)
                print("bot> [warn] Не удалось сохранить прогресс, но ответ показан.")

            print("bot> Результат проверки:")
            print(res.render())
            print("\nbot> Если хочешь объяснение: /explain\n")
            continue

        if raw == "/explain":
            if last_exercise is None:
                print("bot> Сначала создай упражнение: /exercise <topic>")
                continue
            log.info("Команда explain.")
            try:
                explanation = tutor_svc.explain(exercise=last_exercise, last_check=last_check)
            except Exception as e:
                log.exception("Ошибка explain: %s", e)
                print("bot> Не получилось дать объяснение. Попробуй ещё раз.")
                continue
            print("bot> Объяснение:")
            print(explanation)
            continue

        if raw == "/progress":
            try:
                stats = progress.get_stats()
            except Exception as e:
                log.exception("Ошибка чтения прогресса: %s", e)
                print("bot> Не получилось прочитать прогресс.")
                continue
            print("bot> Прогресс:")
            print(_pretty_json(stats))
            continue

        if raw == "/index":
            if not settings.enable_retrieval:
                print("bot> Retrieval выключен. Включи ENABLE_RETRIEVAL=1 в .env и перезапусти.")
                continue
            try:
                retriever = build_or_load_retriever(settings, force_rebuild=True)
                tutor_svc.set_retriever(retriever)
                print("bot> Индекс построен. Теперь /explain будет опираться на docs/.")
            except Exception as e:
                log.exception("Ошибка построения индекса: %s", e)
                print("bot> Не удалось построить индекс.")
            continue

        # Unknown
        print("bot> Неизвестная команда. Введи /help.")
        continue


if __name__ == "__main__":
    raise SystemExit(main())
