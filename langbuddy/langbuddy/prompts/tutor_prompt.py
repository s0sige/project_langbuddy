from __future__ import annotations

from langchain_core.prompts import PromptTemplate


TUTOR_TEMPLATE = """Ты — тьютор по языку. Объясни правило/ошибку простыми словами.
Пиши на языке ученика: {student_native}. Коротко, но по делу.

Контекст (может быть пустым, если ничего не найдено):
{context}

Упражнение:
{prompt}

Эталонный ответ:
{expected_answer}

Результат проверки (если есть):
{check_summary}

Ограничение: не больше 6-7 предложений суммарно (экономим токены).

Сделай:
1) объяснение "почему так"
2) 2-3 микро-примера
3) 1 мини-совет, как избежать ошибки
"""

tutor_prompt = PromptTemplate(
    input_variables=["student_native", "context", "prompt", "expected_answer", "check_summary"],
    template=TUTOR_TEMPLATE,
)
