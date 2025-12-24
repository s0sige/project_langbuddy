from __future__ import annotations

import logging

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import RunnableSequence

from langbuddy.config import Settings
from langbuddy.llm_factory import make_llm
from langbuddy.prompts.plan_prompt import plan_prompt
from langbuddy.schemas import LearningPlan

log = logging.getLogger("langbuddy.plan")


class PlanService:
    """Демонстрация Chain: PromptTemplate -> LLM -> OutputParser(Pydantic)."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.llm = make_llm(settings, max_tokens=settings.max_tokens_plan)
        self.parser = PydanticOutputParser(pydantic_object=LearningPlan)
        self.chain: RunnableSequence = plan_prompt | self.llm | self.parser

    def generate(self, *, target_language: str, from_level: str, to_level: str) -> LearningPlan:
        payload = {
            "target_language": target_language,
            "student_native": self.settings.student_native,
            "from_level": from_level,
            "to_level": to_level,
        }
        log.info("Запуск plan_chain... from=%s to=%s lang=%s", from_level, to_level, target_language)
        return self.chain.invoke(payload)
