from __future__ import annotations

import os

from langchain_core.language_models.chat_models import BaseChatModel

from langbuddy.config import Settings



def _sanitize_openai_env() -> None:
    """
    HTTP заголовки должны быть ASCII. Иногда в окружении (IDE/Windows) оказываются
    OPENAI_PROJECT / OPENAI_ORGANIZATION и т.п. с не-ASCII символами — тогда OpenAI SDK
    падает ещё ДО запроса. В этом учебном проекте project/org не нужны, поэтому чистим их.
    Также убираем пробелы у ключа.
    """
    for k in ("OPENAI_PROJECT", "OPENAI_ORGANIZATION", "OPENAI_ORG_ID"):
        os.environ.pop(k, None)

    k = os.getenv("OPENAI_API_KEY")
    if k is not None:
        os.environ["OPENAI_API_KEY"] = k.strip()


def make_llm(settings: Settings, *, max_tokens: int) -> BaseChatModel:
    """
    Возвращает LLM через LangChain.
    По умолчанию OpenAI. Gemini поддерживается при наличии ключа и пакета.
    """
    if settings.model_provider == "openai":
        _sanitize_openai_env()
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.model_name,
            temperature=settings.temperature,
            max_tokens=max_tokens,
            timeout=settings.request_timeout,
            max_retries=settings.max_retries,
        )

    if settings.model_provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.model_name,
            temperature=settings.temperature,
            max_output_tokens=max_tokens,
        )

    raise ValueError("Unsupported provider")
