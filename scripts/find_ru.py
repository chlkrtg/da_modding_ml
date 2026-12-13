"""Поиск захардкоженных русских строк в HTML, JS и Python-файлах веб-слоя."""

from __future__ import annotations

import re
from pathlib import Path

CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]{2,}")
FALLBACK_OR_RE = re.compile(r'\|\|\s*["\'][^"\']*[а-яА-ЯёЁ][^"\']*["\']')
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/|<!--.*?-->", re.DOTALL)


def scan_web_files(root: Path) -> None:
    target_exts = {".html", ".js", ".py"}
    found_total = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in target_exts:
            continue
        raw = path.read_text(encoding="utf-8")
        cleaned_blocks = BLOCK_COMMENT_RE.sub(
            lambda m: "\n" * m.group(0).count("\n"),
            raw,
        )
        for line_no, line in enumerate(cleaned_blocks.splitlines(), start=1):
            code_part = re.split(r"(?<!:)//|#", line, maxsplit=1)[0]
            code_part = FALLBACK_OR_RE.sub("", code_part)
            if CYRILLIC_RE.search(code_part):
                print(f"{path}:{line_no}: {line.strip()}")
                found_total += 1

    print(f"\nНайдено строк с возможным хардкодом: {found_total}")


if __name__ == "__main__":
    scan_web_files(Path("web"))
