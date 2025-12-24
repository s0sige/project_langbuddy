from __future__ import annotations

from langchain_core.prompts import PromptTemplate

PLAN_TEMPLATE = """Ты — методист по изучению иностранных языков.

Твоя задача: составить краткий, практичный учебный план по уровневой шкале CEFR.

Входные данные:
- target_language: {target_language}  (язык, который изучает студент)
- student_native: {student_native}  (родной язык студента — на нём пиши темы)
- from_level: {from_level}
- to_level: {to_level}

Правила:
- Используй уровни CEFR: A1, A2, B1, B2, C1, C2.
- Верни уровни от from_level до to_level включительно, в правильном порядке.
- Для каждого уровня дай 8–10 тем (короткие названия тем).
- Пиши темы на языке student_native.
- Не добавляй никакого текста вне JSON.

Формат ответа — строго JSON:
{{
  "target_language": "<строка>",
  "from_level": "<строка>",
  "to_level": "<строка>",
  "levels": [
    {{
      "level": "A1",
      "topics": ["...", "..."]
    }}
  ]
}}
"""

plan_prompt = PromptTemplate(
    input_variables=["target_language", "student_native", "from_level", "to_level"],
    template=PLAN_TEMPLATE,
)
