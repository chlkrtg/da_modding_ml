# Dragon Age Modding ML Suite

Полнофункциональная веб-платформа для анализа игровых механик, проектирования веток способностей, расчёта боевых характеристик персонажей и сборки модификаций для **Dragon Age II** с гибридным ИИ-ассистентом (**4 ML-модели `scikit-learn` + RAG по кодексу Тедаса + LLM Qwen 2.5**) и нативной поддержкой бинарных форматов движка Eclipse / Lycium (`.gda`, `.tlk`, `.uti`, `.das`, `.xls`, `.zip`).

## Архитектура системы

Проект построен по 4-слойной архитектуре (**`domain` → `infrastructure` → `services` → `web` / `ml_api`**) с инверсией зависимостей (`typing.Protocol` + DI) и разделён на 3 сервиса:

1. **Flask Web App (`web/`, порт `5000`):**
   - **Чат «Архивариус Круга» (`/chat`)** — 3 режима работы (*Рефакторинг способностей в поля `.gda` и теги `.xml`*, *Кодекс и Лор с RAG-поиском по 5 200+ фрагментам Dragon Age Wiki*, *Синтез и баланс с генерацией улучшений `UPGRADE`*), история диалогов по режимам и индикатор статуса локального ML и удалённой LLM.
   - **Интерактивный редактор древа способностей (`/tree`)** — визуальные ветки Воина, Мага и Разбойника, создание пользовательских специализаций, связей (`req_1`, `req_2`), пассивок, областей действия и экспорт готового пакета мода в **`.gda` / `.xml` / `.tlk` / `.xls` / `.zip`** (с генерацией `manifest.xml`).
   - **Оружейная (`/gear`)** — каталог 2 000+ предметов и рун (работающий по схеме *общий кэш каталога + дельта пользователя в БД* без дублирования базовых записей), парсер/редактор `.uti` и `.xml` с реальными формулами скейлинга от уровня.
   - **Профиль и импорт сохранений (`/profile`)** — нативный бинарный парсер файлов сохранения **`.das` (GFF V4.0)** с автоматическим восстановлением экипировки, вставленных рун, изученных способностей и пересчётом 59 боевых характеристик героя.
   - **Безопасность и эксплуатация** — аутентификация (`Flask-Login`), CSRF-защита (`Flask-WTF`), раздельные согласия и отзыв согласия на обработку ПДн (152-ФЗ, `/privacy`), а также мгновенно переключаемый режим технических работ (`503 Service Unavailable`) с обходом по секретному токену (`MAINTENANCE_BYPASS_TOKEN`).

2. **FastAPI ML API (`ml_api/`, порт `8000`):**
   - **Гибридный конвейер (`MLService`):** классические ML-модели выполняют быстрый аудит параметров и подбирают игровые прототипы за миллисекунды, а подключаемая LLM (`Ollama / Qwen 2.5 7B`) с RAG-индексом формирует развёрнутый ответ геймдизайнера и канонический шаблон `.tlk`. При отсутствии внешней LLM сервис автоматически работает в автономном режиме.
   - **4 обученные модели (`scikit-learn`):**
     - `TfidfVectorizer + NearestNeighbors (cosine)` — поиск топ-3 игровых прототипов из 224 способностей кампании;
     - `TfidfVectorizer + LogisticRegression` — классификация класса/школы и генерация системного префикса `Label` (`WARRIOR_`, `MAGE_`, `ROGUE_`);
     - `IsolationForest` — детектор лорности (поиск нетипичных сочетаний урона, маны, отката и радиуса);
     - `HistGradientBoostingClassifier` — оценка игрового баланса (`balanced`, `overpowered`, `underpowered`).

3. **PostgreSQL (`db`, порт `5432`):**
   - Хранение учётных записей (`users`), истории запросов (`predictions`), пользовательских модулей (`mod_modules`), изменённых/созданных способностей (`user_abilities`), уникальных предметов (`equipment_items`) и профилей героев (`character_profiles`) под управлением миграций **Alembic**.

## Переменные окружения

Скопируйте `.env.example` в `.env` и при необходимости измените значения:

| Переменная | Описание | Значение по умолчанию |
|---|---|---|
| `POSTGRES_USER` | Пользователь PostgreSQL | `postgres` |
| `POSTGRES_PASSWORD` | Пароль PostgreSQL | `postgres` |
| `POSTGRES_DB` | Имя базы данных | `da_modding` |
| `DATABASE_URL` | Строка подключения SQLAlchemy | `postgresql+psycopg2://postgres:postgres@db:5432/da_modding` |
| `ML_API_URL` | URL сервиса FastAPI ML API | `http://fastapi:8000` |
| `MODELS_DIR` | Директория с артефактами `.joblib` | `/app/ml_api/models` |
| `SECRET_KEY` | Секретный ключ сессий и CSRF Flask | `change-this-secret-key-in-production` |
| `LLM_API_URL` | URL сервера Ollama (опционально) | `""` (автономный ML-режим) |
| `LLM_MODEL_NAME` | Имя модели в Ollama | `qwen2.5:7b` |
| `MAINTENANCE_MODE` | Режим техработ (`1` — вкл, `0` — выкл) | `0` |
| `MAINTENANCE_BYPASS_TOKEN` | Секретный токен доступа при техработах (`?bypass=...`) | `change-me` |

## Запуск через Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

После запуска:
- Веб-интерфейс (Flask): http://localhost:5000
- Документация ML API (Swagger UI): http://localhost:8000/docs

## Локальный запуск для разработки (без Docker)

```bash
uv sync
uv run python -m scripts.train_models
uv run alembic upgrade head
uv run uvicorn ml_api.app:app --port 8000
uv run flask --app web.app run --port 5000
```

## Тестирование и проверка качества кода

```bash
uv run pytest -v
uv run ruff check .
uv run mypy .
```
