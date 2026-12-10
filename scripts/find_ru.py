import io
import re
import tokenize
from pathlib import Path

CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")

IGNORE_DIRS = {
    ".venv",
    ".git",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "node_modules",
    "data",
    "alembic",
}

IGNORE_FILES = {
    Path("domain/i18n.py"),
    Path("find_ru.py"),
}


def scan_py(path: Path) -> list[tuple[int, str]]:
    """Ищет строковые литералы с кириллицей в .py (игнорируя # комментарии и докстринги)."""
    hits: list[tuple[int, str]] = []
    source = path.read_text(encoding="utf-8", errors="ignore")
    prev_type = tokenize.INDENT
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return hits

    for tok in tokens:
        if tok.type == tokenize.STRING and CYRILLIC_RE.search(tok.string):
            # Пропускаем модульные/классовые/функциональные docstring
            is_docstring = prev_type in (
                tokenize.ENCODING,
                tokenize.INDENT,
                tokenize.NEWLINE,
                tokenize.NL,
            )
            if not is_docstring:
                hits.append((tok.start[0], tok.string.strip()))
        if tok.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
            prev_type = tok.type
    return hits


def scan_html_or_js(path: Path) -> list[tuple[int, str]]:
    """Ищет кириллицу в .html и .js, отбрасывая комментарии."""
    hits: list[tuple[int, str]] = []
    text = path.read_text(encoding="utf-8", errors="ignore")

    if path.suffix == ".html":
        text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        text = re.sub(r"\{#.*?#\}", "", text, flags=re.DOTALL)
    elif path.suffix == ".js":
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
        text = re.sub(r"//.*", "", text)

    for lineno, line in enumerate(text.splitlines(), start=1):
        if CYRILLIC_RE.search(line):
            hits.append((lineno, line.strip()))
    return hits


def main() -> None:
    root = Path(".")
    total = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORE_DIRS for part in rel.parts) or rel in IGNORE_FILES:
            continue

        if path.suffix == ".py":
            matches = scan_py(path)
        elif path.suffix in {".html", ".js"}:
            matches = scan_html_or_js(path)
        else:
            continue

        if matches:
            print(f"\n=== {rel.as_posix()} ({len(matches)}) ===")
            for lineno, snippet in matches:
                print(f"  L{lineno}: {snippet}")
            total += len(matches)

    print(f"\nИтого найдено вхождений: {total}")


if __name__ == "__main__":
    main()
