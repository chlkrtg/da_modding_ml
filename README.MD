# Dragon Age Modding ML Suite

Веб-сервис для проектирования, оценки и генерации способностей для игры **Dragon Age II** с использованием машинного обучения и экспортом в формат `.xls` для официальной утилиты Bioware (`ExcelProcessor.exe` -> `.gda`).

## Архитектура системы

Система разделена на 4 независимых слоя (`domain` -> `infrastructure` -> `services` -> `api/web`) с применением принципа инверсии зависимостей (`Protocol` + DI) и упакована в 3 Docker-контейнера:

1. **Flask Web App (`web/`, порт `5000`)** — пользовательский интерфейс, аутентификация (`Flask-Login`), CSRF-защита (`Flask-WTF`), конструктор способностей, чат «Диалог», интерактивное дерево координат (`tree_x`, `tree_y`) и экспорт мода в `.xls`.
2. **FastAPI ML API (`ml_api/`, порт `8000`)** — сервис машинного обучения с 4 моделями (`scikit-learn`), обученными на данных из `abi_base.xlsx`:
   - `TfidfVectorizer + NearestNeighbors` — поиск топ-3 игровых прототипов;
   - `TfidfVectorizer + LogisticRegression` — генерация системных префиксов и `Label`;
   - `IsolationForest` — детектор лорности (поиск аномальных комбинаций параметров);
   - `HistGradientBoostingClassifier` — оценка игрового баланса (`balanced`, `overpowered`, `underpowered`).
3. **PostgreSQL (`db`, порт `5432`)** — хранение пользователей (`users`) и истории предсказаний (`predictions`) под управлением миграций `Alembic`.

## Переменные окружения

Скопируйте `.env.example` в `.env` и при необходимости измените значения:

| Переменная | Описание | Значение по умолчанию |
|---|---|---|
| `POSTGRES_USER` | Пользователь PostgreSQL | `postgres` |
| `POSTGRES_PASSWORD` | Пароль PostgreSQL | `postgres` |
| `POSTGRES_DB` | Имя базы данных | `da_modding` |
| `DATABASE_URL` | Строка подключения SQLAlchemy | `postgresql+psycopg2://postgres:postgres@db:5432/da_modding` |
| `ML_API_URL` | Внутренний URL FastAPI сервиса | `http://fastapi:8000` |
| `SECRET_KEY` | Секретный ключ сессий и CSRF Flask | `change-this-secret-key-in-production` |

## Запуск через Docker Compose

```bash
docker compose up --build
```

После запуска:
- Веб-интерфейс (Flask): http://localhost:5000
- Документация ML API (Swagger): http://localhost:8000/docs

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
uv run pytest
uv run ruff check .
uv run mypy --strict .
```
