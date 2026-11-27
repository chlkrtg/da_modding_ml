"""Одноразовый сборщик лора Dragon Age II через официальный MediaWiki API Fandom."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

OUTPUT_WIKI_PATH = Path("data/da2_wiki_lore.json")
USER_AGENT = "DragonAgeModdingMLSuite/1.0 (Educational Local RAG Builder)"


import httpx

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def _api_get(api_url: str, params: dict[str, str]) -> dict[str, Any]:
    with httpx.Client(headers=BROWSER_HEADERS, follow_redirects=True, timeout=20.0) as client:
        resp = client.get(api_url, params={**params, "format": "json"})
        resp.raise_for_status()
        return dict(resp.json())


def _collect_category_titles(
    api_url: str,
    root_category: str,
    max_pages: int = 800,
    include_subcats: bool = True,
) -> list[str]:
    """Собирает названия всех статей из категории и подкатегорий 1-го уровня."""
    titles: list[str] = []
    seen_titles: set[str] = set()
    subcats: list[str] = []

    def _fetch_cat(cat_name: str, cmtype: str) -> None:
        cmcontinue = ""
        while len(titles) < max_pages:
            params: dict[str, str] = {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": cat_name,
                "cmtype": cmtype,
                "cmlimit": "200",
            }
            if cmcontinue:
                params["cmcontinue"] = cmcontinue
            data = _api_get(api_url, params)
            members = data.get("query", {}).get("categorymembers", [])
            for item in members:
                title = str(item.get("title", "")).strip()
                if not title:
                    continue
                if cmtype == "subcat":
                    subcats.append(title)
                elif title not in seen_titles:
                    seen_titles.add(title)
                    titles.append(title)
            cmcontinue = str(data.get("continue", {}).get("cmcontinue", ""))
            if not cmcontinue:
                break

    _fetch_cat(root_category, "page")
    if include_subcats:
        _fetch_cat(root_category, "subcat")
        for sub in subcats[:40]:
            if len(titles) >= max_pages:
                break
            _fetch_cat(sub, "page")

    return titles[:max_pages]


def _clean_wikitext(raw: str) -> str:
    """Очищает вики-разметку Fandom в чистый читаемый текст."""
    text = re.sub(r"\{\{[^{}]*\}\}", " ", raw)
    text = re.sub(r"\{\{[^{}]*\}\}", " ", text)
    text = re.sub(r"\[\[(?:File|Файл|Image|Изображение):[^\]]+\]\]", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", " ", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"'{2,}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _fetch_extracts_batch(api_url: str, titles: list[str]) -> dict[str, str]:
    """Скачивает вики-текст статей батчами по 25 штук и очищает от разметки."""
    result: dict[str, str] = {}
    for start in range(0, len(titles), 25):
        batch = titles[start : start + 25]
        params = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(batch),
        }
        try:
            data = _api_get(api_url, params)
            pages = data.get("query", {}).get("pages", {})
            for page_obj in pages.values():
                title = str(page_obj.get("title", "")).strip()
                revs = page_obj.get("revisions") or []
                if not title or not isinstance(revs, list) or len(revs) == 0:
                    continue
                first_rev = revs[0] if isinstance(revs[0], dict) else {}
                slots = first_rev.get("slots", {})
                raw_wiki = str(slots.get("main", {}).get("*", "")).strip()
                if raw_wiki and not raw_wiki.upper().startswith("#REDIRECT"):
                    cleaned_lines = [
                        _clean_wikitext(line)
                        for line in raw_wiki.splitlines()
                        if not line.strip().startswith(
                            ("==", "|", "!", "{|", "|}", "[[Категория:", "[[Category:")
                        )
                    ]
                    full_clean = "\n".join(line for line in cleaned_lines if len(line) >= 50)
                    if full_clean:
                        result[title] = full_clean
        except Exception as exc:
            logger.warning("Ошибка батча %d (%s): %s", start, api_url, exc)
        time.sleep(0.2)
    return result


def _split_into_chunks(title: str, text: str, lang: str) -> list[dict[str, str]]:
    """Разбивает статью на чистые смысловые фрагменты (120..850 символов) для RAG."""
    chunks: list[dict[str, str]] = []
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in text.split("\n") if p.strip()]
    buffer = ""
    for para in paragraphs:
        if len(para) < 40:
            continue
        if len(buffer) + len(para) + 1 <= 750:
            buffer = f"{buffer} {para}".strip()
        else:
            if len(buffer) >= 100:
                chunks.append({"title": title, "lang": lang, "text": f"[{title}] {buffer}"})
            buffer = para[:750]
    if len(buffer) >= 100:
        chunks.append({"title": title, "lang": lang, "text": f"[{title}] {buffer}"})
    return chunks


def build_wiki_lore(output_path: Path = OUTPUT_WIKI_PATH) -> int:
    """Скачивает категории Dragon Age II из русской и английской Dragon Age Wiki."""
    host = "dragonage." + "fandom.com"
    sources = [
        ("ru", f"https://{host}/ru/api.php", "Категория:Dragon_Age_II", 600),
        ("ru", f"https://{host}/ru/api.php", "Категория:Персонажи_(Dragon_Age_II)", 400),
        ("en", f"https://{host}/api.php", "Category:Dragon_Age_II", 600),
        ("en", f"https://{host}/api.php", "Category:Dragon_Age_II_characters", 400),
    ]

    all_chunks: list[dict[str, str]] = []
    for lang, api_url, category, limit in sources:
        logger.info("Сбор списка страниц из %s (%s)...", api_url, category)
        titles = _collect_category_titles(api_url, category, max_pages=limit)
        logger.info("Найдено %d страниц (%s). Загрузка текстов...", len(titles), lang)
        extracts = _fetch_extracts_batch(api_url, titles)
        for title, body in extracts.items():
            all_chunks.extend(_split_into_chunks(title, body, lang))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)

    logger.info("Сохранено %d лор-фрагментов в %s", len(all_chunks), output_path)
    return len(all_chunks)


if __name__ == "__main__":
    build_wiki_lore()
