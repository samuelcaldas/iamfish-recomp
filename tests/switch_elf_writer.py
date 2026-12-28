"""Writes small synthetic AArch64 ELF64 shared objects for the Switch loader tests.

The layout is fixed: segment 1 (R+X, or R+W+X with rwx=True) holds the headers, the dynamic
symbol table, string, hash, relocation and RELR tables, and a text page of RET instructions at
0x1000. Segment 2 (RW) at 0x2000 holds the dynamic section and a data area from 0x2100 on.
Symbol indexes in the spec are the caller's; the writer reorders them for the hash table and
returns the map from spec index to dynsym position.

Used by tests/test_switch_loader_*.py. Not a general ELF writer.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

PAGE = 0x1000
TEXT_OFFSET = 0x1000
DATA_SEGMENT = 0x2000
DATA_AREA = 0x2100
RET_INSN = 0xD65F03C0

PT_LOAD, PT_DYNAMIC, PT_TLS = 1, 2, 7
DT_NULL, DT_NEEDED, DT_PLTRELSZ, DT_HASH, DT_STRTAB, DT_SYMTAB, DT_RELA, DT_RELASZ = 0, 1, 2, 4, 5, 6, 7, 8
DT_RELAENT, DT_STRSZ, DT_SYMENT, DT_INIT, DT_SONAME, DT_JMPREL = 9, 10, 11, 12, 14, 23
DT_INIT_ARRAY, DT_INIT_ARRAYSZ, DT_RELR, DT_RELRSZ, DT_RELRENT, DT_GNU_HASH = 25, 27, 36, 35, 37, 0x6FFFFEF5
STB_GLOBAL, STB_WEAK, STT_NOTYPE, STT_OBJECT, STT_FUNC = 1, 2, 0, 1, 2


@dataclass
class Sym:
    name: str
    defined: bool = False
    value: int = 0
    bind: int = STB_GLOBAL
    type: int = STT_FUNC


@dataclass
class Rel:
    offset: int
    type: int
    sym: int = 0  # index into SoSpec.symbols + 1; 0 means no symbol
    addend: int = 0


@dataclass
class SoSpec:
    symbols: list = field(default_factory=list)
    rela: list = field(default_factory=list)
    jmprel: list = field(default_factory=list)
    relr: list = field(default_factory=list)
    init_array: list = field(default_factory=list)  # function addresses, stored as RELATIVE slots
    init: int | None = None
    hash_style: str = "sysv"
    machine: int = 183
    etype: int = 3
    extra_dyn: list = field(default_factory=list)
    needed: list = field(default_factory=list)
    tls: bool = False
    rwx: bool = False
    data_size: int = 0x400
    soname: str = "libsynth.so"


def ret_text(functions: list) -> bytes:
    text = bytearray(PAGE)
    for address in functions:
        struct.pack_into("<I", text, address - TEXT_OFFSET, RET_INSN)
    return bytes(text)


def elf_hash(name: bytes) -> int:
    h = 0
    for c in name:
        h = ((h << 4) + c) & 0xFFFFFFFF
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h


def gnu_hash(name: bytes) -> int:
    h = 5381
    for c in name:
        h = (h * 33 + c) & 0xFFFFFFFF
    return h


class StringTable:
    def __init__(self) -> None:
        self.data = bytearray(b"\0")
        self.offsets: dict = {}

    def add(self, text: str) -> int:
        if text not in self.offsets:
            self.offsets[text] = len(self.data)
            self.data += text.encode() + b"\0"
        return self.offsets[text]


def order_symbols(symbols: list, hash_style: str):
    """Undefined first, then defined ones; GNU hash needs defined symbols grouped by bucket."""
    undefined = [(i, s) for i, s in enumerate(symbols, start=1) if not s.defined]
    defined = [(i, s) for i, s in enumerate(symbols, start=1) if s.defined]
    if hash_style == "gnu":
        nbuckets = 2
        defined.sort(key=lambda item: gnu_hash(item[1].name.encode()) % nbuckets)
    ordered = undefined + defined
    position = {spec_index: pos for pos, (spec_index, _) in enumerate(ordered, start=1)}
    return [s for _, s in ordered], position, len(undefined) + 1


def build_hash(names: list, hash_style: str, symoffset: int):
    """names[i] is the name of dynsym index i (index 0 is the null symbol)."""
    if hash_style == "gnu":
        return build_gnu_hash(names, symoffset)
    nbucket = max(1, len(names) // 2)
    buckets = [0] * nbucket
    chains = [0] * len(names)
    for index in range(1, len(names)):
        if names[index] is None:
            continue
        bucket = elf_hash(names[index].encode()) % nbucket
        chains[index] = buckets[bucket]
        buckets[bucket] = index
    return struct.pack(f"<II{nbucket}I{len(chains)}I", nbucket, len(chains), *buckets, *chains)


def build_gnu_hash(names: list, symoffset: int) -> bytes:
    defined = [(i, names[i]) for i in range(symoffset, len(names))]
    nbuckets, bloom_words, shift = 2, 1, 6
    buckets = [0] * nbuckets
    chains = [0] * len(defined)
    bloom = 0
    for position, (index, name) in enumerate(defined):
        h = gnu_hash(name.encode())
        bloom |= (1 << (h % 64)) | (1 << ((h >> shift) % 64))
        bucket = h % nbuckets
        if buckets[bucket] == 0:
            buckets[bucket] = index
        chains[position] = h & ~1
    for bucket in range(nbuckets):
        members = [p for p, (i, n) in enumerate(defined) if gnu_hash(n.encode()) % nbuckets == bucket]
        for k, p in enumerate(members):
            chains[p] = (gnu_hash(defined[p][1].encode()) & ~1) | (1 if k == len(members) - 1 else 0)
    header = struct.pack("<IIII", nbuckets, symoffset, bloom_words, shift)
    return header + struct.pack("<Q", bloom) + struct.pack(f"<{nbuckets}I", *buckets) + struct.pack(
        f"<{len(chains)}I", *chains)


def pack_sym(name_off: int, bind: int, typ: int, shndx: int, value: int) -> bytes:
    return struct.pack("<IBBHQQ", name_off, (bind << 4) | typ, 0, shndx, value, 0)


def pack_rela(rel: Rel, position: int) -> bytes:
    info = (position << 32) | rel.type
    return struct.pack("<QQq", rel.offset, info, rel.addend)


def phdr(ptype: int, flags: int, offset: int, vaddr: int, filesz: int, memsz: int, align: int) -> bytes:
    return struct.pack("<IIQQQQQQ", ptype, flags, offset, vaddr, vaddr, filesz, memsz, align)


def build(spec: SoSpec) -> bytes:
    """Returns the bytes of the shared object described by spec."""
    dynsym, position, symoffset = order_symbols(spec.symbols, spec.hash_style)
    names = [None] + [s.name for s in dynsym]
    strtab = StringTable()
    name_offsets = [0] + [strtab.add(s.name) for s in dynsym]
    needed_offsets = [strtab.add(n) for n in spec.needed]
    soname_offset = strtab.add(spec.soname)
    symtab = bytes(24) + b"".join(
        pack_sym(name_offsets[i], s.bind, s.type, 1 if s.defined else 0, s.value if s.defined else 0)
        for i, s in enumerate(dynsym, start=1)
    )
    hash_table = build_hash(names, spec.hash_style, symoffset)
    init_slots = [DATA_AREA + 0x100 + 8 * i for i in range(len(spec.init_array))]
    init_relocs = [Rel(offset=slot, type=1027, addend=fn) for slot, fn in zip(init_slots, spec.init_array)]
    rela_bytes = b"".join(pack_rela(r, position.get(r.sym, 0) if r.sym else 0) for r in spec.rela + init_relocs)
    jmprel_bytes = b"".join(pack_rela(r, position.get(r.sym, 0) if r.sym else 0) for r in spec.jmprel)
    relr_bytes = b"".join(struct.pack("<Q", e) for e in spec.relr)
    tables = [hash_table, symtab, bytes(strtab.data), rela_bytes, jmprel_bytes, relr_bytes]
    layout, cursor = [], 64 + 56 * 4
    for blob in tables:
        cursor = (cursor + 7) & ~7
        layout.append(cursor)
        cursor += len(blob)
    if cursor > TEXT_OFFSET:
        raise ValueError("synthetic tables overflow the first page")
    hash_at, sym_at, str_at, rela_at, jmprel_at, relr_at = layout
    dyn_at = DATA_SEGMENT
    dyn_entries = [
        (DT_HASH if spec.hash_style == "sysv" else DT_GNU_HASH, hash_at),
        (DT_STRTAB, str_at), (DT_SYMTAB, sym_at), (DT_STRSZ, len(strtab.data)), (DT_SYMENT, 24),
        (DT_RELA, rela_at), (DT_RELASZ, len(rela_bytes)), (DT_RELAENT, 24),
        (DT_JMPREL, jmprel_at), (DT_PLTRELSZ, len(jmprel_bytes)),
        (DT_RELR, relr_at), (DT_RELRSZ, len(relr_bytes)), (DT_RELRENT, 8),
        (DT_SONAME, soname_offset),
    ]
    dyn_entries += [(DT_NEEDED, off) for off in needed_offsets]
    if spec.init is not None:
        dyn_entries.append((DT_INIT, spec.init))
    if spec.init_array:
        dyn_entries += [(DT_INIT_ARRAY, DATA_AREA + 0x100), (DT_INIT_ARRAYSZ, 8 * len(spec.init_array))]
    dyn_entries += spec.extra_dyn
    dyn_entries.append((DT_NULL, 0))
    dyn_blob = b"".join(struct.pack("<qQ", t, v) for t, v in dyn_entries)
    file_bytes = bytearray(DATA_SEGMENT + max(spec.data_size, DATA_AREA - DATA_SEGMENT + 0x200))
    for blob, at in zip(tables, layout):
        file_bytes[at:at + len(blob)] = blob
    file_bytes[TEXT_OFFSET:TEXT_OFFSET + PAGE] = ret_text([s.value for s in spec.symbols if s.defined])
    file_bytes[dyn_at:dyn_at + len(dyn_blob)] = dyn_blob
    phdrs = [
        phdr(PT_LOAD, 7 if spec.rwx else 5, 0, 0, TEXT_OFFSET + PAGE, TEXT_OFFSET + PAGE, PAGE),
        phdr(PT_LOAD, 6, DATA_SEGMENT, DATA_SEGMENT, len(file_bytes) - DATA_SEGMENT,
             len(file_bytes) - DATA_SEGMENT, PAGE),
        phdr(PT_DYNAMIC, 6, dyn_at, dyn_at, len(dyn_blob), len(dyn_blob), 8),
    ]
    if spec.tls:
        phdrs.append(phdr(PT_TLS, 4, DATA_AREA, DATA_AREA, 8, 8, 8))
    sections_at, sections_blob, section_count, shstrndx = section_table(
        len(file_bytes), spec.hash_style, layout, [len(b) for b in tables], symoffset,
        len(rela_bytes), len(jmprel_bytes), len(dyn_blob), len(strtab.data), dyn_at)
    header = struct.pack(
        "<4sBBBBB7sHHIQQQIHHHHHH", b"\x7fELF", 2, 1, 1, 0, 0, bytes(7),
        spec.etype, spec.machine, 1, 0, 64, sections_at, 0, 64, 56, len(phdrs), 64, section_count, shstrndx,
    )
    phdr_blob = b"".join(phdrs)
    file_bytes[0:len(header)] = header
    file_bytes[64:64 + len(phdr_blob)] = phdr_blob
    return bytes(file_bytes) + sections_blob


def section_table(end, hash_style, layout, sizes, symoffset, rela_size, jmprel_size, dyn_size, strsize, dyn_at):
    """Section headers so pyelftools (and the report tool) see the symbol, relocation and dynamic sections."""
    hash_at, sym_at, str_at, rela_at, jmprel_at, _relr_at = layout
    names = ["", ".hash" if hash_style == "sysv" else ".gnu.hash", ".dynsym", ".dynstr", ".rela.dyn",
             ".rela.plt", ".dynamic", ".shstrtab"]
    shstr = StringTable()
    name_at = [shstr.add(n) if n else 0 for n in names]
    shstr_at = (end + 7) & ~7
    shstr_blob = bytes(shstr.data)
    sh_type = {0: 0, 1: 5 if hash_style == "sysv" else 0x6FFFFFF6, 2: 11, 3: 3, 4: 4, 5: 4, 6: 6, 7: 3}
    entries = [
        (0, 0, 0, 0, 0, 0, 0, 0),
        (name_at[1], sh_type[1], hash_at, hash_at, sizes[0], 2, 0, 8),
        (name_at[2], sh_type[2], sym_at, sym_at, sizes[1], 3, symoffset, 8),
        (name_at[3], sh_type[3], str_at, str_at, strsize, 0, 0, 1),
        (name_at[4], sh_type[4], rela_at, rela_at, rela_size, 2, 0, 8),
        (name_at[5], sh_type[5], jmprel_at, jmprel_at, jmprel_size, 2, 0, 8),
        (name_at[6], sh_type[6], dyn_at, dyn_at, dyn_size, 3, 0, 8),
        (name_at[7], sh_type[7], shstr_at, shstr_at, len(shstr_blob), 0, 0, 1),
    ]
    blob = bytearray()
    for name, typ, addr, offset, size, link, info, align in entries:
        flags = 2 if typ in (5, 0x6FFFFFF6, 11, 3, 4, 6) else 0
        entsize = 24 if typ in (11, 4) else 0
        blob += struct.pack("<IIQQQQIIQQ", name, typ, flags, addr, offset, size, link, info, align, entsize)
    sections_at = shstr_at + len(shstr_blob)
    sections_at = (sections_at + 7) & ~7
    padding = bytes(sections_at - (shstr_at + len(shstr_blob)))
    tail = bytes(bytearray(shstr_at - end)) + shstr_blob + padding + bytes(blob)
    return end + len(tail) - len(blob), tail, len(entries), 7
