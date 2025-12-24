# LangBuddy — финальный проект на LangChain (ассистент по изучению языков)

LangBuddy — CLI-бот, который:
- генерирует упражнения по теме/уровню,
- проверяет ответы студента,
- даёт объяснения,
- сохраняет прогресс.

Проект специально собран так, чтобы закрыть требования финального проекта на **LangChain**.

---

## 1) Функциональность

### Команды
- `/exercise <topic> [level] [type]` — сгенерировать упражнение  
  Примеры:
  - `/exercise present perfect A2 cloze`
  - `/exercise travel B1 translation`
- `/answer <ваш ответ>` — проверить ответ на последнее упражнение
- `/explain` — объяснить правило/ошибку (опционально использует retrieval)
- `/progress` — показать статистику попыток
- `/index` — построить векторный индекс по `langbuddy/docs` (если включён retrieval)
- `/help`, `/quit`

---

## 2) Требования LangChain — что использовано

### 3.1 LLM через LangChain
- `ChatOpenAI` (по умолчанию) или `ChatGoogleGenerativeAI` (опционально через `MODEL_PROVIDER=gemini`).

### 3.2 PromptTemplate
Промпты вынесены в `langbuddy/prompts/`:
- `exercise_prompt.py` — генерация упражнения
- `checker_prompt.py` — проверка ответа
- `tutor_prompt.py` — объяснение

### 3.3 Chains
Используются цепочки вида:
`PromptTemplate -> LLM -> OutputParser`
- `ExerciseService` (`chains/exercise_chain.py`)
- `CheckerService` (`chains/checker_chain.py`)
- `TutorService` (`chains/tutor_chain.py`)

### 3.4 Memory / Tools / Retrieval
- **Memory**: `SessionMemory` хранит состояние и историю диалога (`memory/session_memory.py`)
- **Tools (функции)**: `ProgressStore` сохраняет и читает прогресс (`tools/progress_tool.py`)
- **Retrieval (опционально)**: `Chroma` + embeddings, поиск по `docs/*.md` (`rag/build_index.py`)

---

## 3) Архитектура (структура проекта)

```
langbuddy/
  app.py
  config.py
  llm_factory.py
  logger.py
  schemas.py
  prompts/
  chains/
  tools/
  memory/
  rag/
  docs/
  storage/
requirements.txt
.env.example
```

---

## 4) Flow обработки запроса (схема)

1) Пользователь: `/exercise topic level type`  
2) `exercise_chain`: PromptTemplate → LLM → PydanticOutputParser → JSON → показ упражнения  
3) Пользователь: `/answer ...`  
4) `checker_chain`: PromptTemplate → LLM → PydanticOutputParser → оценка/ошибки  
5) `ProgressStore.add_attempt()` сохраняет попытку  
6) Пользователь: `/explain`  
7) (если включён retrieval) поиск по `docs/` → контекст  
8) `tutor_chain` формирует объяснение и примеры

---

## 5) Установка и запуск

### Требования
- Python 3.10+

### Установка
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

### Настройка ключей
Открой `.env` и вставь ключ:

- для OpenAI: `OPENAI_API_KEY=...`

### Запуск
```bash
python -m langbuddy.app
```

---

## 6) Примеры использования (минимум 5)

1) Генерация упражнения:
```
/exercise present perfect A2 cloze
```

2) Проверка корректного ответа:
```
/answer I have been to London.
```

3) Проверка некорректного ответа:
```
/answer I was been to London.
```

4) Объяснение ошибки:
```
/explain
```

5) Некорректный ввод:
- пустой ввод → бот просит ввести команду
- неизвестная команда → бот предлагает `/help`
- `/answer` без упражнения → бот просит сначала `/exercise`

6) (Опционально Retrieval) построить индекс и объяснять по docs:
```
# В .env: ENABLE_RETRIEVAL=1
/index
/explain
```

---

## 7) Логи и обработка ошибок

- Логи через `logging` (см. `logger.py`)
- Обработка ошибок API/парсинга через try/except в `app.py`
- При сбоях retrieval бот продолжает работать без него

---

## 8) Как быстро подготовиться к демо

На защите удобно показать:
1) `/exercise ...` (генерация)
2) `/answer ...` (проверка + сохранение прогресса)
3) `/progress` (статистика)
4) `/explain` (объяснение)
5) (опционально) `/index` + `/explain` (демонстрация retrieval по docs)


---

## Дешёвый режим (для маленького бюджета)

Проект уже настроен на экономию:
- короткие ответы (лимиты токенов для exercise/checker/tutor),
- низкая температура,
- минимум ретраев.

Настройки в `.env`:
- `MODEL_NAME=gpt-4o-mini`
- `MAX_TOKENS_EXERCISE`, `MAX_TOKENS_CHECKER`, `MAX_TOKENS_TUTOR`

Если хочешь ещё дешевле — уменьшай лимиты, например до 120/160/220.


---

## Если возникает UnicodeEncodeError (Windows)

Иногда OpenAI SDK падает на сборке HTTP-заголовков из-за не-ASCII символов в переменных окружения.
Проект автоматически очищает `OPENAI_PROJECT/OPENAI_ORGANIZATION/OPENAI_ORG_ID`.
Если ошибка остаётся — проверь, что ключ в `.env` одной строкой без лишних символов.


---

## Telegram-бот

1) Создай бота через @BotFather и добавь токен в `.env`:

```env
TELEGRAM_BOT_TOKEN=...
```

2) Запуск:

```bash
python -m langbuddy.telegram_bot
```

### Антиспам
Включён лимит: **1 запрос на чат раз в 6 секунд** (защищает бюджет).


### Выбор языка в Telegram

Команда `/lang` открывает кнопки выбора языка обучения. Выбор хранится отдельно для каждого чата.


---

## Подсказка по /exercise (в Telegram)

Команда: `/exercise <topic> [level] [type]`.

Примеры:
- `/exercise present perfect A2 cloze`
- `/exercise articles A2 error_correction`
- `/exercise food vocabulary A2 translation`
- `/exercise first conditional B1 mcq`


---

## План развития по уровням

Команда Telegram: `/plan <to_level> [from_level]`.

Примеры:
- `/plan B1` (от дефолтного уровня из .env до B1)
- `/plan A2 B2`
- `/plan de B2` (выберет язык Deutsch и построит план)
- `/plan es A2 B1`

Бот вернёт список тем для каждого уровня (A1/A2/B1/...).
