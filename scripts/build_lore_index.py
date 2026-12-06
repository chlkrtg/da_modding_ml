"""Очистка вырезок из Dragon Age Wiki и построение TF-IDF RAG-индекса для Архивариуса."""

from __future__ import annotations

import json
import re
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT_DIR = Path(__file__).resolve().parent.parent
LORE_SRC_DIR = ROOT_DIR / "data" / "lore"
INDEX_OUT_PATH = ROOT_DIR / "ml_api" / "models" / "wiki_lore_index.joblib"

# Технические статьи, которые не нужны в лорном чате
SKIP_TITLE_KEYWORDS = (
    "системные требования",
    "коды (dragon age",
    "достижения (dragon age",
    "загружаемый контент",
    "фанатский набор",
    "signature edition",
)


def clean_fandom_text(raw_text: str, title: str = "") -> str:
    """Очищает текст статьи Wiki от шаблонов MediaWiki, спойлер-тегов и ссылок на файлы."""
    text = str(raw_text or "")
    if title and text.startswith(f"[{title}]"):
        text = text[len(title) + 2 :].strip()

    # Убираем интервики-ссылки (es:Entrada..., en:Codex...)
    text = re.sub(r"\b(?:en|es|de|fr|pl|it):[^\n]+", " ", text)
    # Убираем служебные директивы и имена картинок
    text = text.replace("__NOTOC__", " ").replace("&nbsp;", " ")
    text = re.sub(r"\b[\w\s\-А-Яа-яЁё]+\.(?:png|jpg|jpeg|gif)\|[^*\n]+", " ", text, flags=re.I)
    text = re.sub(r"\b(?:Image|Файл):[^\n]+", " ", text, flags=re.I)

    # Раскрываем шаблоны {{Спойлер (...)|текст}} и {{Цитаты|Текст цитаты = текст}}
    text = re.sub(r"\{\{Спойлер[^|}]*\|", " ", text, flags=re.I)
    text = re.sub(r"\{\{Шаблон:Спойлер[^|}]*\|", " ", text, flags=re.I)
    text = re.sub(r"\{\{(?:Шаблон:)?Цитаты\|Текст цитаты\s*=\s*", "«", text, flags=re.I)
    text = text.replace("}}", " ")

    # Убираем внешние ссылки [http://... подпись] -> подпись
    text = re.sub(r"\[https?://[^\s\]]+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"\[https?://[^\s\]]+\]", " ", text)

    # Нормализуем пробелы
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_index() -> None:
    if not LORE_SRC_DIR.exists():
        LORE_SRC_DIR.mkdir(parents=True, exist_ok=True)
        print(f"Положите JSON-файлы с вырезками Wiki в {LORE_SRC_DIR}")
        return

    json_files = sorted(LORE_SRC_DIR.glob("*.json"))
    if not json_files:
        print(f"В папке {LORE_SRC_DIR} не найдено .json файлов.")
        return

    chunks: list[dict[str, str]] = []
    seen_texts: set[str] = set()

    for jf in json_files:
        raw_items = json.loads(jf.read_text(encoding="utf-8"))
        if not isinstance(raw_items, list):
            continue
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title") or "").strip()
            lang = str(entry.get("lang") or "ru").strip().lower()
            if not title:
                continue
            if any(bad in title.lower() for bad in SKIP_TITLE_KEYWORDS):
                continue

            cleaned = clean_fandom_text(str(entry.get("text") or ""), title=title)
            if len(cleaned) < 45 or cleaned in seen_texts:
                continue
            seen_texts.add(cleaned)

            # Усиливаем вес заголовка для точного поиска по именам персонажей и локаций
            search_doc = f"{title}. {title}. {title}. {cleaned}"
            chunks.append(
                {
                    "title": title,
                    "lang": lang,
                    "text": cleaned[:1100],
                    "search_doc": search_doc,
                }
            )

    if not chunks:
        print("Не удалось извлечь ни одного валидного фрагмента из JSON.")
        return

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=45000,
        sublinear_tf=True,
    )
    matrix = vectorizer.fit_transform([c["search_doc"] for c in chunks])

    # Удаляем служебное поле search_doc перед сохранением
    stored_chunks = [{"title": c["title"], "lang": c["lang"], "text": c["text"]} for c in chunks]
    INDEX_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"vectorizer": vectorizer, "matrix": matrix, "chunks": stored_chunks},
        INDEX_OUT_PATH,
        compress=3,
    )
    print(f"Готово! Проиндексировано фрагментов: {len(stored_chunks)} -> {INDEX_OUT_PATH}")


if __name__ == "__main__":
    build_index()
