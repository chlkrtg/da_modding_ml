"""Проверка: генерация .xls → ExcelProcessor."""

import subprocess
import tempfile
from pathlib import Path

from infrastructure.gda_parser import parse_xls
from infrastructure.xls_generator import generate_xls

SOURCE = Path("data/abi_usurper.xlsx")
EXE = Path("ExcelProcessor.exe")

print("1. Парсим исходник...")
abilities = parse_xls(SOURCE)
print(f"   {len(abilities)} способностей")

print("2. Генерируем .xls (старый формат)...")
tmp = Path(tempfile.mktemp(suffix=".xls"))
generate_xls(abilities, tmp)

outdir = Path("temp_gda")
outdir.mkdir(exist_ok=True)

print("3. Запуск ExcelProcessor...")
result = subprocess.run(
    [str(EXE), str(tmp), f"-outdir={outdir}", "-noinput", "-debug"],
    capture_output=True,
    text=True,
)

print(result.stdout[-800:] if result.stdout else "(нет вывода)")
if result.stderr:
    print("STDERR:", result.stderr[-500:])

gda_files = list(outdir.glob("*.gda"))
if gda_files:
    print(f"\n✅ Созданы .gda файлы: {[f.name for f in gda_files]}")
else:
    print("\n❌ .gda не созданы")

tmp.unlink(missing_ok=True)
