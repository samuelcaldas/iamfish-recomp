"""Reads the few values the Switch layer needs from the binary AndroidManifest.xml of an APK."""
from __future__ import annotations

import struct
from typing import NamedTuple

from switch_package.archive_guard import ArchiveRefused

STRING_POOL = 0x0001
START_ELEMENT = 0x0102
UTF8_FLAG = 0x100
TYPE_STRING = 0x03
NO_STRING = 0xFFFFFFFF
BUILD_ID_KEY = "unity.build-id"


class PackageIdentity(NamedTuple):
    """What Unity checks before it accepts an expansion file."""

    name: str
    version_code: int
    version_name: str
    build_id: str

    def as_text(self) -> str:
        return (f"name={self.name}\nversion_code={self.version_code}\n"
                f"version_name={self.version_name}\nbuild_id={self.build_id}\n")

    def expansion_name(self) -> str:
        return f"main.{self.version_code}.{self.name}.obb"


def _utf8_string(data: bytes, at: int) -> str:
    at += 2 if data[at] & 0x80 else 1
    length = data[at]
    if length & 0x80:
        length = (length & 0x7F) << 8 | data[at + 1]
        at += 1
    return data[at + 1:at + 1 + length].decode("utf-8")


def _utf16_string(data: bytes, at: int) -> str:
    length = struct.unpack_from("<H", data, at)[0]
    return data[at + 2:at + 2 + length * 2].decode("utf-16-le")


def _strings(data: bytes, start: int) -> list[str]:
    count, _, flags, strings_start = struct.unpack_from("<4I", data, start + 8)
    offsets = struct.unpack_from(f"<{count}I", data, start + 28)
    read = _utf8_string if flags & UTF8_FLAG else _utf16_string
    return [read(data, start + strings_start + offset) for offset in offsets]


def _attributes(data: bytes, start: int, strings: list[str]) -> tuple[str, dict[str, str]]:
    name, attribute_start, attribute_size, count = struct.unpack_from("<I3H", data, start + 20)
    values: dict[str, str] = {}
    for index in range(count):
        at = start + 16 + attribute_start + index * attribute_size
        key, raw, _, _, kind, value = struct.unpack_from("<IIHBBI", data, at + 4)
        text = strings[value] if kind == TYPE_STRING else str(value)
        values[strings[key]] = strings[raw] if raw != NO_STRING else text
    return strings[name], values


def _elements(data: bytes) -> list[tuple[str, dict[str, str]]]:
    strings: list[str] = []
    found = []
    at = 8
    while at + 8 <= len(data):
        kind, _, size = struct.unpack_from("<HHI", data, at)
        if size < 8:
            raise ArchiveRefused("AndroidManifest.xml has an invalid chunk")
        if kind == STRING_POOL:
            strings = _strings(data, at)
        if kind == START_ELEMENT:
            found.append(_attributes(data, at, strings))
        at += size
    return found


def read_identity(data: bytes) -> PackageIdentity:
    """Package name, version and Unity build id. Raises ArchiveRefused when one is missing."""
    try:
        elements = _elements(data)
        root = next(values for name, values in elements if name == "manifest")
        build_id = next(values["value"] for name, values in elements
                        if name == "meta-data" and values.get("name") == BUILD_ID_KEY)
        return PackageIdentity(root["package"], int(root["versionCode"]), root.get("versionName", ""), build_id)
    except (StopIteration, KeyError, IndexError, ValueError, struct.error) as error:
        raise ArchiveRefused(f"AndroidManifest.xml lacks the package identity: {error!r}") from error
