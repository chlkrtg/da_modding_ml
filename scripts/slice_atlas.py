"""Универсальная нарезка текстурных атласов Dragon Age II по XML-картам (<AtlasData>)."""

from __future__ import annotations

import argparse
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def slice_xml_atlas(xml_path: Path, atlas_dir: Path, out_dir: Path) -> int:
    """Читает <AtlasData> из одного XML и вырезает все SourceTexture в PNG."""
    if not xml_path.exists():
        logger.error("XML-файл не найден: %s", xml_path)
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    tree = ET.parse(xml_path)
    root = tree.getroot()

    count = 0
    for atlas_el in root.findall("AtlasTexture"):
        dds_name = atlas_el.attrib.get("Name", "")
        png_name = Path(dds_name).with_suffix(".png").name
        atlas_path = atlas_dir / png_name

        if not atlas_path.exists():
            logger.warning("Атлас не найден, пропуск: %s", atlas_path)
            continue

        with Image.open(atlas_path) as img:
            w, h = img.size
            for src_el in atlas_el.findall("SourceTexture"):
                src_dds = src_el.attrib.get("Name", "")
                if not src_dds:
                    continue
                out_name = Path(src_dds).with_suffix(".png").name
                raw_coords = src_el.attrib.get("OffsetAndScale", "").split()
                if len(raw_coords) != 4:
                    logger.warning("Некорректные координаты для %s", src_dds)
                    continue

                u, v, su, sv = map(float, raw_coords)
                left = round(u * w)
                top = round(v * h)
                right = round((u + su) * w)
                bottom = round((v + sv) * h)

                cropped = img.crop((left, top, right, bottom))
                cropped.save(out_dir / out_name, format="PNG")
                count += 1
                logger.info("Сохранено: %s (%dx%d)", out_name, cropped.width, cropped.height)

    return count


def main() -> None:
    """Точка входа CLI для нарезки одного или нескольких XML-атласов."""
    parser = argparse.ArgumentParser(
        description="Нарезка текстурных атласов Dragon Age II по XML-разметке.",
    )
    parser.add_argument(
        "xml_target",
        type=Path,
        help="Путь к .xml файлу или к директории с .xml файлами",
    )
    parser.add_argument(
        "--atlas-dir",
        type=Path,
        default=None,
        help="Папка с конвертированными .png атласами (по умолчанию — рядом с XML)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("web/static/img"),
        help="Папка для сохранения нарезанных PNG (по умолчанию web/static/img)",
    )
    args = parser.parse_args()

    target: Path = args.xml_target
    xml_files = sorted(target.glob("*.xml")) if target.is_dir() else [target]

    if not xml_files:
        logger.error("Не найдено ни одного XML-файла по пути: %s", target)
        return

    total = 0
    for xml_file in xml_files:
        atlas_dir = args.atlas_dir if args.atlas_dir is not None else xml_file.parent
        logger.info("Обработка %s (атласы из %s)...", xml_file.name, atlas_dir)
        total += slice_xml_atlas(xml_file, atlas_dir=atlas_dir, out_dir=args.out_dir)

    logger.info("Готово! Всего извлечено текстур: %d -> %s", total, args.out_dir)


if __name__ == "__main__":
    main()
