"""Проверка парсера с защитой от зависания."""

import sys
from pathlib import Path

from domain.ability import Ability
from infrastructure.gda_parser import parse_xls


def check_file(filepath: str) -> list[Ability]:
    """Парсит файл с таймаутом и показывает прогресс."""
    import time
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as FutureTimeout

    print(f"\n{'=' * 60}")
    print(f"Файл: {Path(filepath).name}")
    print(f"{'=' * 60}")

    start = time.time()

    try:
        # Запускаем парсинг в отдельном потоке с таймаутом 30 сек
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(parse_xls, filepath)
            abilities = future.result(timeout=30)
    except FutureTimeout:
        print("❌ Парсинг завис (>30 сек). Скорее всего max_row слишком большой.")
        return []
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return []

    elapsed = time.time() - start
    print(f"   Время: {elapsed:.1f} сек")
    print(f"   Всего способностей: {len(abilities)}")

    if not abilities:
        print("   ⚠️ Пустой результат")
        # Диагностика: покажем первые 5 строк файла
        _diagnose_xlsx(filepath)
        return []

    # Статистика
    cat_names = {1: "Воин", 2: "Маг", 3: "Разбойник", 6: "Пассивка", 10: "Базовая атака"}
    cats: dict[str, int] = {}
    for a in abilities:
        name = cat_names.get(a.type_category, f"Тип{a.type_category}")
        cats[name] = cats.get(name, 0) + 1
    print("   Категории:")
    for name, count in sorted(cats.items()):
        print(f"     {name}: {count}")

    dm = [a.damage_mult for a in abilities if a.damage_mult != 0]
    if dm:
        print(f"   damage_mult: min={min(dm):.3f} max={max(dm):.3f} avg={sum(dm) / len(dm):.3f}")

    costs = [a.cost for a in abilities if a.cost != 0]
    cds = [a.cooldown for a in abilities if a.cooldown != 0]
    if costs:
        print(f"   cost: min={min(costs):.1f} max={max(costs):.1f}")
    if cds:
        print(f"   cooldown: min={min(cds):.1f} max={max(cds):.1f}")

    with_xy = len([a for a in abilities if a.tree_x or a.tree_y])
    with_up = len([a for a in abilities if a.get_upgrade_ids()])
    print(f"   С координатами: {with_xy}, с улучшениями: {with_up}")

    uses: dict[int, int] = {}
    for a in abilities:
        uses[a.type_use] = uses.get(a.type_use, 0) + 1
    use_names = {0: "Пассив", 1: "Актив", 2: "Перекл", 3: "Мод"}
    print(
        "   Активация:",
        ", ".join(f"{use_names.get(k, str(k))}={v}" for k, v in sorted(uses.items())),
    )

    # 3 примера
    print("\n   Примеры:")
    for a in abilities[:3]:
        eff = [e for e in a.get_effects() if e != 0]
        print(f"     {a.label}")
        print(
            f"       cost={a.cost} cd={a.cooldown} dmg={a.damage_mult} "
            f"elem={a.element_type} xy=({a.tree_x},{a.tree_y})"
        )
        if eff:
            print(f"       effects={eff[:5]}")

    print("✅ OK")
    return abilities


def _diagnose_xlsx(filepath: str) -> None:
    """Показывает первые строки и размеры файла."""
    import openpyxl

    print("\n   Диагностика:")
    try:
        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
        ws = wb.active
        print(f"   max_row={ws.max_row}, max_column={ws.max_column}")

        # Покажем первые 3 строки
        for i, row in enumerate(ws.iter_rows(min_row=1, max_row=3, values_only=True), start=1):
            vals = [str(v)[:30] if v is not None else "" for v in row[:8]]
            print(f"   row{i}: {vals}")
            if i >= 3:
                break
        wb.close()
    except Exception as e:
        print(f"   Ошибка openpyxl: {e}")


if __name__ == "__main__":
    args = sys.argv[1:] if len(sys.argv) > 1 else []
    if not args:
        data_dir = Path("data")
        if data_dir.exists():
            args = [
                str(p) for p in data_dir.glob("*.xls*") if p.suffix.lower() in (".xls", ".xlsx")
            ]
    if not args:
        print("Укажи файл: uv run python check_parser.py data/abi_base.xls")
    else:
        for f in args:
            check_file(f)
