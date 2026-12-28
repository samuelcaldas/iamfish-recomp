"""Checks that a shared library is a 64-bit little-endian AArch64 ELF (e_machine 183)."""
from __future__ import annotations

import struct

from switch_package.archive_guard import ArchiveRefused

ELF_MAGIC = b"\x7fELF"
ELFCLASS64 = 2
ELFDATA2LSB = 1
EM_AARCH64 = 183
HEADER_BYTES = 20


def check_aarch64_elf(header: bytes, name: str) -> None:
    """Raise ArchiveRefused unless `header` (the first 20 bytes) is an AArch64 ELF64 little-endian header."""
    if len(header) < HEADER_BYTES or header[:4] != ELF_MAGIC:
        raise ArchiveRefused(f"not an ELF file refused: {name!r}")
    if header[4] != ELFCLASS64 or header[5] != ELFDATA2LSB:
        raise ArchiveRefused(f"not a 64-bit little-endian ELF refused: {name!r}")
    machine = struct.unpack_from("<H", header, 18)[0]
    if machine != EM_AARCH64:
        raise ArchiveRefused(f"non-AArch64 ELF (e_machine {machine}) refused: {name!r}")
