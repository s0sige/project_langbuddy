from __future__ import annotations

import logging

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import RunnableSequence

from langbuddy.config import Settings
from langbuddy.memory.session_memory import SessionMemory
from langbuddy.llm_factory import make_llm
from langbuddy.prompts.checker_prompt import checker_prompt
from langbuddy.schemas import Exercise, CheckResult

log = logging.getLogger("langbuddy.checker")


class CheckerService:
    """
    Демонстрация Chain: PromptTemplate -> LLM -> OutputParser(Pydantic)
    """
    def __init__(self, settings: Settings, memory: SessionMemory):
        self.settings = settings
        self.memory = memory
        self.llm = make_llm(settings, max_tokens=settings.max_tokens_checker)
        self.parser = PydanticOutputParser(pydantic_object=CheckResult)
        self.chain: RunnableSequence = checker_prompt | self.llm | self.parser

    def check(self, exercise: Exercise, student_answer: str) -> CheckResult:
        payload = {
            "topic": exercise.topic,
            "level": exercise.level,
            "exercise_type": exercise.exercise_type,
            "prompt": exercise.prompt,
            "expected_answer": exercise.expected_answer,
            "choices": exercise.choices,
            "student_answer": student_answer,
        }
        log.info("Запуск checker_chain...")
        res: CheckResult = self.chain.invoke(payload)
        self.memory.set("last_check", res.model_dump())
        self.memory.history.add_user_message(f"Student answer: {student_answer}")
        self.memory.history.add_ai_message(res.feedback_short)
        return res
