from __future__ import annotations

import logging
from typing import Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableSequence
from langchain_core.retrievers import BaseRetriever

from langbuddy.config import Settings
from langbuddy.memory.session_memory import SessionMemory
from langbuddy.llm_factory import make_llm
from langbuddy.prompts.tutor_prompt import tutor_prompt
from langbuddy.schemas import Exercise, CheckResult

log = logging.getLogger("langbuddy.tutor")


class TutorService:
    """
    Тут есть:
    - Memory: используем состояние сессии
    - (Опц.) Retrieval: достаём контекст из docs/ через retriever
    - Chain: PromptTemplate -> LLM -> StrOutputParser
    """
    def __init__(self, settings: Settings, memory: SessionMemory, retriever: Optional[BaseRetriever] = None):
        self.settings = settings
        self.memory = memory
        self.retriever = retriever
        self.llm = make_llm(settings, max_tokens=settings.max_tokens_tutor)
        self.chain: RunnableSequence = tutor_prompt | self.llm | StrOutputParser()

    def set_retriever(self, retriever: Optional[BaseRetriever]) -> None:
        self.retriever = retriever

    def explain(self, exercise: Exercise, last_check: Optional[CheckResult]) -> str:
        context = ""
        if self.retriever is not None:
            try:
                query = f"{exercise.topic} {exercise.level} {exercise.exercise_type}"
                docs = self.retriever.invoke(query)
                # docs: list[Document]
                context = "\n\n".join([d.page_content for d in docs[:3]])
                log.info("Retrieval: найдено документов=%d", len(docs))
            except Exception as e:
                log.exception("Ошибка retrieval: %s", e)
                context = ""

        check_summary = last_check.summary() if last_check is not None else "нет"
        payload = {
            "student_native": self.settings.student_native,
            "context": context if context else "(пусто)",
            "prompt": exercise.prompt,
            "expected_answer": exercise.expected_answer,
            "check_summary": check_summary,
        }
        log.info("Запуск tutor_chain...")
        return self.chain.invoke(payload)
