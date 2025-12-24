from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # Provider: "openai" (по умолчанию) или "gemini" 
    model_provider: str
    model_name: str
    temperature: float

    # Лимиты для экономии бюджета (макс. токены ответа)
    max_tokens_exercise: int
    max_tokens_checker: int
    max_tokens_tutor: int
    max_tokens_plan: int
    max_retries: int
    request_timeout: float

    # Языковые настройки
    student_native: str
    target_language: str
    default_level: str
    default_exercise_type: str

    # Storage
    progress_path: str

    # Retrieval (опционально)
    enable_retrieval: bool
    docs_path: str
    chroma_dir: str

    @staticmethod
    def _ensure_ascii(name: str, value: str) -> None:
        try:
            value.encode('ascii')
        except UnicodeEncodeError as e:
            raise ValueError(
                f"ENV {name} содержит не-ASCII символы (часто это скрытые пробелы/кавычки). "
                f"Перевставь значение ОДНОЙ вставкой без переносов."
            ) from e

    @staticmethod
    def _get_env(name: str, default: str | None = None) -> str:
        val = os.getenv(name, default)
        if val is None or val == "":
            raise ValueError(f"ENV {name} is required")
        return val

    @classmethod
    def from_env(cls) -> "Settings":
        provider = os.getenv("MODEL_PROVIDER", "openai").lower()
        model_name = os.getenv("MODEL_NAME", "gpt-4o-mini")
        temperature = float(os.getenv("TEMPERATURE", "0.3"))

        # Дешёвые лимиты по умолчанию: короткие ответы = меньше токенов = дешевле
        max_tokens_exercise = int(os.getenv("MAX_TOKENS_EXERCISE", "220"))
        max_tokens_checker = int(os.getenv("MAX_TOKENS_CHECKER", "220"))
        max_tokens_tutor = int(os.getenv("MAX_TOKENS_TUTOR", "320"))
        max_tokens_plan = int(os.getenv("MAX_TOKENS_PLAN", "420"))
        max_retries = int(os.getenv("MAX_RETRIES", "2"))
        request_timeout = float(os.getenv("REQUEST_TIMEOUT", "30"))

        student_native = os.getenv("STUDENT_NATIVE", "ru")
        target_language = os.getenv("TARGET_LANGUAGE", "en")
        default_level = os.getenv("DEFAULT_LEVEL", "A2")
        default_exercise_type = os.getenv("DEFAULT_EXERCISE_TYPE", "cloze")

        progress_path = os.getenv("PROGRESS_PATH", "langbuddy/storage/progress.json")

        enable_retrieval = os.getenv("ENABLE_RETRIEVAL", "0") in ("1", "true", "True", "yes", "Y")
        docs_path = os.getenv("DOCS_PATH", "langbuddy/docs")
        chroma_dir = os.getenv("CHROMA_DIR", "langbuddy/storage/chroma")

        # Minimal key checks (без хардкода)
        if provider == "openai":
            key = cls._get_env("OPENAI_API_KEY")
            cls._ensure_ascii("OPENAI_API_KEY", key)
        elif provider == "gemini":
            key = cls._get_env("GOOGLE_API_KEY")
            cls._ensure_ascii("GOOGLE_API_KEY", key)
        else:
            raise ValueError("MODEL_PROVIDER must be 'openai' or 'gemini'")

        return cls(
            model_provider=provider,
            model_name=model_name,
            temperature=temperature,
            max_tokens_exercise=max_tokens_exercise,
            max_tokens_checker=max_tokens_checker,
            max_tokens_tutor=max_tokens_tutor,
            max_tokens_plan=max_tokens_plan,
            max_retries=max_retries,
            request_timeout=request_timeout,
            student_native=student_native,
            target_language=target_language,
            default_level=default_level,
            default_exercise_type=default_exercise_type,
            progress_path=progress_path,
            enable_retrieval=enable_retrieval,
            docs_path=docs_path,
            chroma_dir=chroma_dir,
        )
