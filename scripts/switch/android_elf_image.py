#!/usr/bin/env python3
"""Read an ARM64 ELF library by virtual address: bytes, C strings, pointers, PLT names.

Read-only helper for scripts/switch/extract_android_evidence.py. The file is
memory-mapped; nothing is executed.
"""

from __future__ import annotations

import mmap
import struct
from dataclasses import dataclass, field
from pathlib import Path

from elftools.elf.elffile import ELFFile

R_AARCH64_RELATIVE = 1027
R_AARCH64_JUMP_SLOT = 1026
R_AARCH64_GLOB_DAT = 1025


@dataclass
class ElfImage:
    path: Path
    data: mmap.mmap
    segments: list[tuple[int, int, int]] = field(default_factory=list)  # (vaddr, offset, filesz)
    relative: dict[int, int] = field(default_factory=dict)  # slot address -> pointer value
    plt_names: dict[int, str] = field(default_factory=dict)  # PLT stub address -> import name
    text: tuple[int, int] = (0, 0)  # (vaddr, size) of .text
    exports: dict[str, int] = field(default_factory=dict)  # defined dynamic symbols

    def file_offset(self, vaddr: int) -> int | None:
        for base, offset, size in self.segments:
            if base <= vaddr < base + size:
                return vaddr - base + offset
        return None

    def read(self, vaddr: int, length: int) -> bytes:
        offset = self.file_offset(vaddr)
        if offset is None:
            return b""
        return bytes(self.data[offset:offset + length])

    def cstring(self, vaddr: int, limit: int = 512) -> str | None:
        raw = self.read(vaddr, limit)
        if not raw or b"\x00" not in raw:
            return None
        text = raw[:raw.index(b"\x00")]
        return text.decode("utf-8", "replace")

    def pointer(self, vaddr: int) -> int:
        if vaddr in self.relative:
            return self.relative[vaddr]
        raw = self.read(vaddr, 8)
        return struct.unpack("<Q", raw)[0] if len(raw) == 8 else 0


def open_image(path: Path) -> ElfImage:
    handle = open(path, "rb")
    data = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
    image = ElfImage(path=path, data=data)
    elf = ELFFile(handle)
    _load_segments(elf, image)
    _load_relative(elf, image)
    _load_plt(elf, image)
    _load_text(elf, image)
    _load_exports(elf, image)
    return image


def _load_segments(elf: ELFFile, image: ElfImage) -> None:
    for segment in elf.iter_segments():
        if segment["p_type"] == "PT_LOAD":
            image.segments.append((segment["p_vaddr"], segment["p_offset"], segment["p_filesz"]))


def _rela_entries(elf: ELFFile, name: str):
    section = elf.get_section_by_name(name)
    if section is None:
        return []
    return list(section.iter_relocations())


def _load_relative(elf: ELFFile, image: ElfImage) -> None:
    for rel in _rela_entries(elf, ".rela.dyn"):
        if rel["r_info_type"] == R_AARCH64_RELATIVE:
            image.relative[rel["r_offset"]] = rel["r_addend"]


def _dynamic_names(elf: ELFFile) -> list[str]:
    dynsym = elf.get_section_by_name(".dynsym")
    return [symbol.name for symbol in dynsym.iter_symbols()] if dynsym else []


def _load_plt(elf: ELFFile, image: ElfImage) -> None:
    names = _dynamic_names(elf)
    got_names: dict[int, str] = {}
    for rel in _rela_entries(elf, ".rela.plt"):
        index = rel["r_info_sym"]
        if index < len(names):
            got_names[rel["r_offset"]] = names[index]
    plt = elf.get_section_by_name(".plt")
    if plt is None:
        return
    for stub in range(plt["sh_addr"], plt["sh_addr"] + plt["sh_size"], 16):
        target = _plt_got_slot(image, stub)
        if target in got_names:
            image.plt_names[stub] = got_names[target]


def _plt_got_slot(image: ElfImage, stub: int) -> int | None:
    """Return the GOT slot loaded by an `adrp x16; ldr x17, [x16, #off]` stub."""
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    page = 0
    for insn in md.disasm(image.read(stub, 8), stub):
        if insn.mnemonic == "adrp":
            page = int(insn.op_str.split("#")[1], 16)
        elif insn.mnemonic == "ldr" and "x16" in insn.op_str and "x17" in insn.op_str:
            displacement = insn.op_str.split("#")[1].rstrip("]") if "#" in insn.op_str else "0"
            return page + int(displacement, 16)
    return None


def _load_text(elf: ELFFile, image: ElfImage) -> None:
    section = elf.get_section_by_name(".text")
    if section is not None:
        image.text = (section["sh_addr"], section["sh_size"])


def _load_exports(elf: ELFFile, image: ElfImage) -> None:
    dynsym = elf.get_section_by_name(".dynsym")
    if dynsym is None:
        return
    for symbol in dynsym.iter_symbols():
        if symbol.name and symbol["st_shndx"] != "SHN_UNDEF" and symbol["st_value"]:
            image.exports[symbol.name] = symbol["st_value"]
