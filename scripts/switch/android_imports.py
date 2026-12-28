#!/usr/bin/env python3
"""Read undefined dynamic symbols of Android ARM64 libraries and group them by origin.

Shared by scripts/switch/audit_symbols.py and scripts/switch/extract_android_evidence.py.
Reads ELF files only (pyelftools); never executes or loads the libraries.

Public API:
    read_library(path) -> LibraryImports
    classify(name, version) -> origin (libc, libm, libdl, liblog, libandroid,
                                       EGL, GLES, OpenSLES, zlib, cxx, unclassified)
    owner_of(origin) -> "android" or "game"
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from elftools.elf.elffile import ELFFile

LIBM_NAMES = frozenset({
    "acos", "acosf", "asin", "asinf", "atan", "atanf", "atan2", "atan2f",
    "cos", "cosf", "cbrt", "cbrtf", "ceil", "ceilf", "exp", "expf", "exp2", "exp2f",
    "fabs", "fabsf", "floor", "floorf", "fmod", "fmodf", "frexp", "frexpf",
    "ldexp", "ldexpf", "log", "logf", "log10", "log10f", "log2", "log2f",
    "modf", "modff", "nearbyint", "nearbyintf", "pow", "powf", "remainder",
    "remainderf", "round", "roundf", "sin", "sinf", "sqrt", "sqrtf", "tan", "tanf",
    "trunc", "truncf",
})
LIBDL_NAMES = frozenset({"dlopen", "dlsym", "dlclose", "dlerror", "dladdr", "dl_iterate_phdr"})
GL_NAME = re.compile(r"^gl[A-Z][A-Za-z0-9]*$")
ANDROID_PREFIXES = ("ALooper_", "ANativeWindow_", "ASensor", "AAsset", "AConfiguration_", "ATrace_")
CXX_PREFIXES = ("_Z", "__gxx_", "_Unwind_")
ZLIB_PREFIXES = ("inflate", "deflate", "zlib", "crc32", "adler32")
GAME_ORIGINS = frozenset({"EGL", "GLES", "OpenSLES"})


@dataclass(frozen=True)
class ImportSymbol:
    name: str
    version: str  # "" when the import is unversioned
    origin: str


@dataclass
class LibraryImports:
    path: str
    needed: list[str] = field(default_factory=list)
    imports: list[ImportSymbol] = field(default_factory=list)


def classify(name: str, version: str) -> str:
    """Return the origin group of an imported symbol."""
    if name.startswith("__android_log_"):
        return "liblog"
    if name in LIBDL_NAMES:
        return "libdl"
    if name in LIBM_NAMES:
        return "libm"
    if version == "LIBC":
        return "libc"
    if name.startswith("egl") or name.startswith("EGL"):
        return "EGL"
    if GL_NAME.match(name):
        return "GLES"
    if name.startswith("sl") or name.startswith("SL_"):
        return "OpenSLES"
    if name.startswith(ANDROID_PREFIXES):
        return "libandroid"
    if name.startswith(CXX_PREFIXES):
        return "cxx"
    if name.startswith(ZLIB_PREFIXES):
        return "zlib"
    return "unclassified"


def owner_of(origin: str) -> str:
    """Return which module must provide a symbol of this origin."""
    return "game" if origin in GAME_ORIGINS else "android"


def _version_names(elf: ELFFile) -> dict[int, str]:
    """Map version index to version name from .gnu.version_r."""
    section = elf.get_section_by_name(".gnu.version_r")
    if section is None:
        return {}
    dynstr = elf.get_section_by_name(".dynstr").data()
    data = section.data()
    names: dict[int, str] = {}
    offset = 0
    while offset + 16 <= len(data):
        _, count, _, aux, nxt = struct.unpack_from("<HHIII", data, offset)
        aux_offset = offset + aux
        for _ in range(count):
            _, _, other, name_off, aux_next = struct.unpack_from("<IHHII", data, aux_offset)
            names[other] = _c_string(dynstr, name_off)
            if aux_next == 0:
                break
            aux_offset += aux_next
        if nxt == 0:
            break
        offset += nxt
    return names


def _c_string(blob: bytes, offset: int) -> str:
    end = blob.index(b"\x00", offset)
    return blob[offset:end].decode("ascii", "replace")


def _symbol_versions(elf: ELFFile, count: int) -> list[str]:
    section = elf.get_section_by_name(".gnu.version")
    names = _version_names(elf)
    if section is None:
        return [""] * count
    data = section.data()
    versions = []
    for index in range(count):
        raw = struct.unpack_from("<H", data, 2 * index)[0] & 0x7FFF if 2 * index + 2 <= len(data) else 0
        versions.append(names.get(raw, "") if raw >= 2 else "")
    return versions


def _needed(elf: ELFFile) -> list[str]:
    dynamic = elf.get_section_by_name(".dynamic")
    if dynamic is None:
        return []
    return [tag.needed for tag in dynamic.iter_tags() if tag.entry.d_tag == "DT_NEEDED"]


def read_library(path: Path) -> LibraryImports:
    """Read NEEDED entries and undefined dynamic symbols of one ELF library."""
    result = LibraryImports(path=str(path))
    with open(path, "rb") as handle:
        elf = ELFFile(handle)
        result.needed = _needed(elf)
        dynsym = elf.get_section_by_name(".dynsym")
        if dynsym is None:
            return result
        versions = _symbol_versions(elf, dynsym.num_symbols())
        for index, symbol in enumerate(dynsym.iter_symbols()):
            if symbol.name and symbol["st_shndx"] == "SHN_UNDEF":
                version = versions[index]
                result.imports.append(ImportSymbol(symbol.name, version, classify(symbol.name, version)))
    return result
