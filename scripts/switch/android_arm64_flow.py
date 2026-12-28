#!/usr/bin/env python3
"""Find call sites and their constant arguments in AArch64 code, without running it.

A small intra-procedural walk: each basic block starts with empty register knowledge,
ADRP/ADD/MOV/ORR constants are tracked, and every call records x0..x3 when known.
Good enough for `FindClass("...")` and `sysconf(_SC_...)`-style evidence; it is not a
full data-flow analysis, so unknown values are reported as None.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

from android_elf_image import ElfImage

BLOCK_END = frozenset({"b", "br", "ret", "cbz", "cbnz", "tbz", "tbnz"})
NO_DEST = frozenset({"str", "stp", "stur", "sturb", "sturh", "strb", "strh", "cmp", "cmn", "tst",
                     "ccmp", "fcmp", "nop", "dmb", "dsb", "isb", "bl", "blr", "ret", "br"})
PAIR_LOADS = frozenset({"ldp", "ldpsw"})
CALLER_SAVED = tuple(f"x{i}" for i in range(18))
REGISTER = re.compile(r"^([xw])(\d+)$")
OPERAND_SPLIT = re.compile(r",\s*(?![^\[]*\])")


@dataclass(frozen=True)
class CallSite:
    caller: int
    address: int
    kind: str  # "plt", "direct" or "indirect"
    target: int | None  # direct target address
    name: str | None  # import name for plt calls
    args: tuple  # values of x0..x3 at the call (int, memory tuple or None)
    slot: int | None  # for indirect calls through a table: index (byte offset / 8)


def _norm(register: str) -> str | None:
    match = REGISTER.match(register.strip())
    if not match:
        return None
    return "x" + match.group(2)


def _imm(text: str) -> int | None:
    text = text.strip()
    if not text.startswith("#"):
        return None
    return int(text[1:], 0)


class RegisterState:
    """Constant knowledge for x0..x30 inside one basic block."""

    def __init__(self) -> None:
        self.values: dict[str, object] = {}

    def get(self, register: str | None):
        return self.values.get(register) if register else None

    def clear_caller_saved(self) -> None:
        for register in CALLER_SAVED:
            self.values.pop(register, None)

    def apply(self, mnemonic: str, operands: list[str]) -> None:
        if not operands or mnemonic in NO_DEST:
            return
        if mnemonic in PAIR_LOADS:
            for operand in operands[:2]:
                _invalidate(self, _norm(operand), operands)
            return
        handler = _HANDLERS.get(mnemonic, _invalidate)
        handler(self, _norm(operands[0]), operands)


def _invalidate(state: RegisterState, dest: str | None, operands: list[str]) -> None:
    if dest:
        state.values.pop(dest, None)


def _adrp(state: RegisterState, dest: str, operands: list[str]) -> None:
    value = _imm(operands[1])
    if value is None:
        return _invalidate(state, dest, operands)
    state.values[dest] = value


def _mov(state: RegisterState, dest: str, operands: list[str]) -> None:
    immediate = _imm(operands[1])
    if immediate is not None:
        state.values[dest] = immediate
        return
    source = _norm(operands[1])
    if source is None:
        return _invalidate(state, dest, operands)
    _copy_or_drop(state, dest, state.get(source))


def _copy_or_drop(state: RegisterState, dest: str, value) -> None:
    if value is None:
        state.values.pop(dest, None)
    else:
        state.values[dest] = value


def _orr(state: RegisterState, dest: str, operands: list[str]) -> None:
    if len(operands) == 3 and _norm(operands[1]) is None and operands[1].strip() in ("wzr", "xzr"):
        immediate = _imm(operands[2])
        if immediate is not None:
            state.values[dest] = immediate
            return
    _invalidate(state, dest, operands)


def _add(state: RegisterState, dest: str, operands: list[str]) -> None:
    base = state.get(_norm(operands[1]))
    immediate = _imm(operands[2]) if len(operands) == 3 else None
    if isinstance(base, int) and immediate is not None:
        state.values[dest] = base + immediate
        return
    _invalidate(state, dest, operands)


def _ldr(state: RegisterState, dest: str, operands: list[str]) -> None:
    match = re.match(r"^\[(\w+)(?:,\s*#(-?0x[0-9a-f]+|-?\d+))?\]$", operands[1].strip())
    if not match or "!" in operands[1]:
        return _invalidate(state, dest, operands)
    offset = int(match.group(2), 0) if match.group(2) else 0
    state.values[dest] = ("mem", _norm(match.group(1)), offset)


_HANDLERS = {
    "adrp": _adrp,
    "mov": _mov,
    "orr": _orr,
    "add": _add,
    "ldr": _ldr,
}


def _split(op_str: str) -> list[str]:
    return [part.strip() for part in OPERAND_SPLIT.split(op_str) if part.strip()]


class FlowWalker:
    """Walk the blocks reachable from an entry point and collect call sites."""

    def __init__(self, image: ElfImage, instruction_limit: int = 20000) -> None:
        self.image = image
        self.md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        self.limit = instruction_limit
        self.text_start, text_size = image.text
        self.text_end = self.text_start + text_size

    def _decode(self, address: int):
        raw = self.image.read(address, 4)
        if len(raw) < 4:
            return None
        return next(iter(self.md.disasm(raw, address)), None)

    def _in_text(self, address: int) -> bool:
        return self.text_start <= address < self.text_end

    def walk(self, entry: int) -> tuple[list[CallSite], set[int]]:
        """Return the call sites of the function at entry and the direct callees."""
        sites: list[CallSite] = []
        callees: set[int] = set()
        seen: set[int] = set()
        pending = [entry]
        while pending and len(seen) < self.limit:
            block = pending.pop()
            self._walk_block(entry, block, seen, pending, sites, callees)
        return sites, callees

    def _walk_block(self, entry, start, seen, pending, sites, callees) -> None:
        state = RegisterState()
        address = start
        while address not in seen and len(seen) < self.limit:
            seen.add(address)
            insn = self._decode(address)
            if insn is None:
                return
            ops = _split(insn.op_str)
            if insn.mnemonic in ("bl", "blr"):
                sites.append(self._call_site(entry, insn, ops, state))
                if insn.mnemonic == "bl" and self._in_text(_imm(ops[0]) or 0):
                    callees.add(_imm(ops[0]))
                state.clear_caller_saved()
                state.values.pop("x30", None)
            elif self._branches(insn, ops, pending):
                return
            else:
                state.apply(insn.mnemonic, ops)
            address += 4

    def _branches(self, insn, ops: list[str], pending: list[int]) -> bool:
        """Return True when the block ends (no fall-through); queue any branch target."""
        mnemonic = insn.mnemonic
        if mnemonic == "ret" or mnemonic == "br":
            return True
        if mnemonic in BLOCK_END or mnemonic.startswith("b."):
            target = _imm(ops[-1]) if ops else None
            if target is not None and self._in_text(target):
                pending.append(target)
            return mnemonic in ("b",) or mnemonic == "br"
        return False

    def _call_site(self, entry: int, insn, ops: list[str], state: RegisterState) -> CallSite:
        args = tuple(state.get(f"x{i}") for i in range(4))
        if insn.mnemonic == "blr":
            target = state.get(_norm(ops[0]))
            slot = target[2] // 8 if isinstance(target, tuple) and target[2] % 8 == 0 else None
            return CallSite(entry, insn.address, "indirect", None, None, args, slot)
        target = _imm(ops[0])
        name = self.image.plt_names.get(target)
        kind = "plt" if name else "direct"
        return CallSite(entry, insn.address, kind, target, name, args, None)

    def sweep(self) -> list[CallSite]:
        """Linear pass over all of .text: every call with the constants known before it."""
        start, size = self.image.text
        code = self.image.read(start, size)
        sites: list[CallSite] = []
        state = RegisterState()
        for insn in self.md.disasm(code, start):
            ops = _split(insn.op_str)
            if insn.mnemonic in ("bl", "blr"):
                sites.append(self._call_site(0, insn, ops, state))
                state.clear_caller_saved()
                state.values.pop("x30", None)
            elif insn.mnemonic in BLOCK_END or insn.mnemonic.startswith("b."):
                state = RegisterState()
            else:
                state.apply(insn.mnemonic, ops)
        return sites
