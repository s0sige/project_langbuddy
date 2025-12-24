from __future__ import annotations

import logging

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import RunnableSequence

from langbuddy.config import Settings
from langbuddy.memory.session_memory import SessionMemory
from langbuddy.llm_factory import make_llm
from langbuddy.prompts.exercise_prompt import exercise_prompt
from langbuddy.schemas import Exercise

log = logging.getLogger("langbuddy.exercise")


class ExerciseService:
    """
    Демонстрация Chain: PromptTemplate -> LLM -> OutputParser(Pydantic)
    """
    def __init__(self, settings: Settings, memory: SessionMemory):
        self.settings = settings
        self.memory = memory
        self.llm = make_llm(settings, max_tokens=settings.max_tokens_exercise)
        self.parser = PydanticOutputParser(pydantic_object=Exercise)

        # RunnableSequence — современная форма Chain
        self.chain: RunnableSequence = exercise_prompt | self.llm | self.parser

    def generate(self, topic: str, level: str, exercise_type: str) -> Exercise:
        payload = {
            "student_native": self.settings.student_native,
            "target_language": self.settings.target_language,
            "level": level,
            "topic": topic,
            "exercise_type": exercise_type,
        }
        log.info("Запуск exercise_chain...")
        ex: Exercise = self.chain.invoke(payload)
        self.memory.set("last_exercise", ex.model_dump())
        self.memory.history.add_user_message(f"Generate exercise: {topic} {level} {exercise_type}")
        self.memory.history.add_ai_message(ex.prompt)
        return ex
