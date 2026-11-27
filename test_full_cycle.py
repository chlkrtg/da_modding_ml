"""Тест полного цикла: .xls → парсинг → генерация → ExcelProcessor."""

import subprocess
import sys
import tempfile
from pathlib import Path

from infrastructure.gda_parser import parse_xls
from infrastructure.xls_generator import generate_xlsx

# Путь к утилите
EXCEL_PROCESSOR = Path("ExcelProcessor.exe")

# Файл для теста (любой твой .xls)
SOURCE_FILE = Path("data/abi_usurper.xlsx")  # или .xls


def test_cycle() -> None:
    """Полный цикл без ошибок."""
    print("=" * 60)
    print("ТЕСТ ПОЛНОГО ЦИКЛА")
    print("=" * 60)

    # Шаг 1: Парсим исходный файл
    print(f"\n1. Парсинг {SOURCE_FILE}...")
    abilities = parse_xls(SOURCE_FILE)
    print(f"   Распарсено: {len(abilities)} способностей")

    if not abilities:
        print("   ❌ Пусто! Проверь файл.")
        return

    # Шаг 2: Генерируем новый .xlsx
    print("\n2. Генерация нового .xlsx...")
    tmp_xlsx = Path(tempfile.mktemp(suffix=".xlsx"))
    generate_xlsx(abilities, tmp_xlsx)
    print(f"   Создан: {tmp_xlsx}")

    # Шаг 3: Парсим сгенерированный (круговой тест)
    print("\n3. Обратный парсинг (roundtrip)...")
    roundtrip = parse_xls(tmp_xlsx)
    assert len(roundtrip) == len(abilities), (
        f"Количество не совпадает: {len(roundtrip)} != {len(abilities)}"
    )
    print(f"   ✅ {len(roundtrip)} способностей — совпадает")

    # Шаг 4: Сравниваем ключевые поля
    print("\n4. Сравнение полей...")
    errors = 0
    for orig, rt in zip(abilities, roundtrip, strict=False):
        if orig.id != rt.id:
            print(f"   ❌ ID: {orig.id} != {rt.id}")
            errors += 1
        if orig.label != rt.label:
            print(f"   ❌ Label: {orig.label} != {rt.label}")
            errors += 1
        if orig.cost != rt.cost:
            print(f"   ❌ Cost: {orig.cost} != {rt.cost}")
            errors += 1
        if orig.damage_mult != rt.damage_mult:
            print(f"   ❌ Damage: {orig.damage_mult} != {rt.damage_mult}")
            errors += 1
        if orig.tree_x != rt.tree_x or orig.tree_y != rt.tree_y:
            print(f"   ❌ XY: ({orig.tree_x},{orig.tree_y}) != ({rt.tree_x},{rt.tree_y})")
            errors += 1

    if errors == 0:
        print("   ✅ Все поля совпадают!")
    else:
        print(f"   ⚠️ Ошибок: {errors}")

    # Шаг 5: Пробуем скормить ExcelProcessor (если есть)
    if EXCEL_PROCESSOR.exists():
        print(f"\n5. Запуск {EXCEL_PROCESSOR}...")
        outdir = Path(tempfile.mkdtemp())
        cmd = [
            str(EXCEL_PROCESSOR),
            str(tmp_xlsx),
            f"-outdir={outdir}",
            "-noinput",
            "-debug",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        print(f"   Вывод:\n{result.stdout[-500:]}")  # последние 500 символов
        if result.returncode == 0:
            # Проверяем, создались ли .gda файлы
            gda_files = list(outdir.glob("*.gda"))
            if gda_files:
                print(f"   ✅ Созданы .gda: {[f.name for f in gda_files]}")
            else:
                print("   ⚠️ .gda не найдены — проверь вывод выше")
        else:
            print(f"   ⚠️ ExcelProcessor завершился с кодом {result.returncode}")
            if result.stderr:
                print(f"   Ошибки:\n{result.stderr[:500]}")
    else:
        print(f"\n5. {EXCEL_PROCESSOR} не найден — пропускаем")
        print("   (положи ExcelProcessor.exe в корень проекта)")

    # Очистка
    tmp_xlsx.unlink(missing_ok=True)
    print("\n✅ Тест завершён!")


if __name__ == "__main__":
    # Проверяем, что передали файл
    if len(sys.argv) > 1:
        SOURCE_FILE = Path(sys.argv[1])
    test_cycle()
