from __future__ import annotations

from langchain_core.prompts import PromptTemplate


EXERCISE_TEMPLATE = """Ты — преподаватель языка. Твоя задача: создать одно упражнение для ученика.

Параметры:
- Родной язык ученика: {student_native}
- Изучаемый язык: {target_language}
- Уровень: {level}
- Тема/грамматика: {topic}
- Тип упражнения: {exercise_type} (варианты: cloze, translation, mcq, error_correction)

Сгенерируй упражнение и верни СТРОГО JSON без пояснений, по схеме:

{{
  "topic": "...",
  "level": "...",
  "exercise_type": "...",
  "prompt": "Текст задания для ученика",
  "expected_answer": "эталонный ответ (коротко)",
  "choices": ["..."]  // только для mcq, иначе []
}}

Требования:
- Старайся быть экономным: prompt 1-2 предложения, expected_answer максимально короткий.
- Не добавляй лишний текст вне JSON.

- prompt должен быть понятным и однозначным.
- expected_answer не должен быть пустым.
- Если exercise_type=mcq — сделай 4 варианта, один правильный.
"""

exercise_prompt = PromptTemplate(
    input_variables=["student_native", "target_language", "level", "topic", "exercise_type"],
    template=EXERCISE_TEMPLATE,
)
