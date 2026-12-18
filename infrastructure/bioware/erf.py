"""Чтение и упаковка бинарных архивов BioWare ERF V2.0 / V2.2 / V3.0 (Dragon Age II)."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ERF20_MAGIC = "ERF V2.0".encode("utf-16le")
ERF22_MAGIC = "ERF V2.2".encode("utf-16le")
ERF30_MAGIC = "ERF V3.0".encode("utf-16le")

_HDR20_STRUCT = struct.Struct("<3Ii")
_HDR22_STRUCT = struct.Struct("<3Ii2I16s")
_HDR30_STRUCT = struct.Struct("<4I16s")

_TOC20_STRUCT = struct.Struct("<64s2I")
_TOC22_STRUCT = struct.Struct("<64s3I")
_TOC30_STRUCT = struct.Struct("<iQIIII")


def fnv32_lower(text: str) -> int:
    """Вычисляет 32-битный FNV-1a хэш строки в нижнем регистре (для типов BioWare)."""
    h = 0x811C9DC5
    for b in text.lower().encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def fnv64_lower(text: str) -> int:
    """Вычисляет 64-битный FNV-1a хэш пути ресурса в нижнем регистре (для ERF V3.0)."""
    h = 0xCBF29CE484222325
    for b in text.lower().encode("utf-8"):
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


@dataclass(frozen=True)
class ErfEntry:
    """Запись об одном файле внутри ERF-архива."""

    name: str
    offset: int
    packed_length: int
    unpacked_length: int
    name_hash: int = 0
    type_hash: int = 0


class ErfArchive:
    """Парсер контейнеров BioWare ERF V2.0, V2.2 и V3.0."""

    def __init__(self, raw_bytes: bytes) -> None:
        self._data = raw_bytes
        if len(raw_bytes) < 32:
            raise ValueError("Файл слишком мал для заголовка ERF")

        magic = raw_bytes[:16]
        if magic == ERF20_MAGIC:
            self.version = "ERF V2.0"
        elif magic == ERF22_MAGIC:
            self.version = "ERF V2.2"
        elif magic == ERF30_MAGIC:
            self.version = "ERF V3.0"
        else:
            raise ValueError(f"Неподдерживаемый заголовок ERF: {magic!r}")

        self.encryption = 0
        self.compression = 0
        self.entries: list[ErfEntry] = []
        self._by_name: dict[str, ErfEntry] = {}
        self._by_hash: dict[int, ErfEntry] = {}

        if self.version == "ERF V2.0":
            self._parse_v20()
        elif self.version == "ERF V2.2":
            self._parse_v22()
        else:
            self._parse_v30()

    @classmethod
    def from_file(cls, path: Path | str) -> ErfArchive:
        """Загружает ERF-архив с диска."""
        return cls(Path(path).read_bytes())

    def _parse_v20(self) -> None:
        file_count, _year, _day, _unk = _HDR20_STRUCT.unpack_from(self._data, 16)
        pos = 16 + _HDR20_STRUCT.size
        for _ in range(file_count):
            raw_name, offset, length = _TOC20_STRUCT.unpack_from(self._data, pos)
            pos += _TOC20_STRUCT.size
            name = raw_name.decode("utf-16le", errors="ignore").split("\x00", 1)[0]
            self._register_entry(
                ErfEntry(
                    name=name,
                    offset=offset,
                    packed_length=length,
                    unpacked_length=length,
                    name_hash=fnv64_lower(name),
                )
            )

    def _parse_v22(self) -> None:
        file_count, _year, _day, _unk, flags, _mod_id, _pw = _HDR22_STRUCT.unpack_from(
            self._data, 16
        )
        self.encryption = (flags >> 4) & 0xF
        self.compression = (flags >> 29) & 0x7
        pos = 16 + _HDR22_STRUCT.size
        for _ in range(file_count):
            raw_name, offset, pack_len, unpack_len = _TOC22_STRUCT.unpack_from(self._data, pos)
            pos += _TOC22_STRUCT.size
            name = raw_name.decode("utf-16le", errors="ignore").split("\x00", 1)[0]
            self._register_entry(
                ErfEntry(
                    name=name,
                    offset=offset,
                    packed_length=pack_len,
                    unpacked_length=unpack_len,
                    name_hash=fnv64_lower(name),
                )
            )

    def _parse_v30(self) -> None:
        name_table_size, file_count, flags, _mod_id, _pw = _HDR30_STRUCT.unpack_from(self._data, 16)
        self.encryption = (flags >> 4) & 0xF
        self.compression = (flags >> 29) & 0x7

        names_start = 16 + _HDR30_STRUCT.size
        names_blob = self._data[names_start : names_start + name_table_size]
        names_by_offset: dict[int, str] = {}
        cur = 0
        for chunk in names_blob.split(b"\x00"):
            if cur >= name_table_size:
                break
            names_by_offset[cur] = chunk.decode("utf-8", errors="replace")
            cur += len(chunk) + 1

        pos = names_start + name_table_size
        for _ in range(file_count):
            name_idx, name_hash, type_hash, offset, pack_len, unpack_len = (
                _TOC30_STRUCT.unpack_from(self._data, pos)
            )
            pos += _TOC30_STRUCT.size
            if name_idx >= 0 and name_idx in names_by_offset:
                name = names_by_offset[name_idx]
            else:
                name = f"[{name_hash:016x}].[{type_hash:08x}]"
            self._register_entry(
                ErfEntry(
                    name=name,
                    offset=offset,
                    packed_length=pack_len,
                    unpacked_length=unpack_len,
                    name_hash=name_hash,
                    type_hash=type_hash,
                )
            )

    def _register_entry(self, entry: ErfEntry) -> None:
        self.entries.append(entry)
        self._by_name[entry.name.lower()] = entry
        if entry.name_hash:
            self._by_hash[entry.name_hash] = entry

    def list_files(self) -> list[str]:
        """Возвращает список имён файлов в архиве."""
        return [e.name for e in self.entries]

    def read_file(self, name: str) -> bytes:
        """Извлекает содержимое файла по имени или пути (без учёта регистра)."""
        if self.encryption != 0:
            raise ValueError(
                f"Зашифрованные архивы ERF (method={self.encryption}) не поддерживаются"
            )

        norm = name.lower()
        entry = self._by_name.get(norm) or self._by_hash.get(fnv64_lower(norm))
        if entry is None:
            raise KeyError(f"Ресурс не найден в ERF: {name}")

        raw_slice = self._data[entry.offset : entry.offset + entry.packed_length]
        if self.compression == 0 or entry.packed_length == entry.unpacked_length:
            return raw_slice[: entry.unpacked_length]

        if self.compression == 1:
            return (
                zlib.decompress(raw_slice[1:], -15)[: entry.unpacked_length] if raw_slice else b""
            )

        if self.compression == 7:
            return zlib.decompress(raw_slice, -15)[: entry.unpacked_length] if raw_slice else b""

        raise ValueError(f"Неподдерживаемый метод сжатия ERF: {self.compression}")

    def extract_all(self) -> dict[str, bytes]:
        """Распаковывает все файлы архива в словарь {имя: байты}."""
        return {entry.name: self.read_file(entry.name) for entry in self.entries}


def build_erf_v2(files: dict[str, bytes]) -> bytes:
    """Упаковывает файлы с именами до 31 символа в несжатый контейнер ERF V2.0."""
    items = sorted(files.items(), key=lambda kv: kv[0].lower())
    now = datetime.now()
    year = max(0, now.year - 1900)
    day_of_year = now.timetuple().tm_yday

    header = ERF20_MAGIC + _HDR20_STRUCT.pack(len(items), year, day_of_year, -1)
    toc_size = len(items) * _TOC20_STRUCT.size
    data_offset = len(header) + toc_size

    toc_chunks: list[bytes] = []
    payload_chunks: list[bytes] = []
    cur_offset = data_offset

    for name, content in items:
        clean_name = Path(name).name
        encoded_name = clean_name.encode("utf-16le")
        if len(encoded_name) > 62:
            raise ValueError(
                f"Имя файла '{clean_name}' длиннее 31 символа; используйте build_erf_v3"
            )
        padded_name = encoded_name.ljust(64, b"\x00")
        toc_chunks.append(_TOC20_STRUCT.pack(padded_name, cur_offset, len(content)))
        payload_chunks.append(content)
        cur_offset += len(content)

    return b"".join([header, *toc_chunks, *payload_chunks])


def build_erf_v3(files: dict[str, bytes], *, include_names: bool = True) -> bytes:
    """Упаковывает файлы (включая вложенные пути art\\...) в контейнер ERF V3.0."""
    items = sorted(files.items(), key=lambda kv: fnv64_lower(kv[0]))

    name_table = bytearray()
    name_offsets: list[int] = []
    if include_names:
        for name, _content in items:
            name_offsets.append(len(name_table))
            name_table.extend(name.encode("utf-8") + b"\x00")
    else:
        name_offsets = [-1] * len(items)

    while len(name_table) % 4 != 0:
        name_table.append(0)

    header = ERF30_MAGIC + _HDR30_STRUCT.pack(len(name_table), len(items), 0, 0, b"\x00" * 16)
    toc_size = len(items) * _TOC30_STRUCT.size
    cur_offset = len(header) + len(name_table) + toc_size

    toc_chunks: list[bytes] = []
    payload_chunks: list[bytes] = []

    for idx, (name, content) in enumerate(items):
        ext = Path(name).suffix.lstrip(".").lower()
        t_hash = fnv32_lower(ext) if ext else 0
        n_hash = fnv64_lower(name)
        toc_chunks.append(
            _TOC30_STRUCT.pack(
                name_offsets[idx],
                n_hash,
                t_hash,
                cur_offset,
                len(content),
                len(content),
            )
        )
        payload_chunks.append(content)
        cur_offset += len(content)

    return b"".join([header, bytes(name_table), *toc_chunks, *payload_chunks])


def build_erf(files: dict[str, bytes]) -> bytes:
    """Автоматически выбирает ERF V2.0 для плоских коротких имён
    или ERF V3.0 для путей/длинных имён."""
    needs_v3 = any(
        ("/" in name or "\\" in name or len(name.encode("utf-16le")) > 62) for name in files
    )
    return build_erf_v3(files) if needs_v3 else build_erf_v2(files)
