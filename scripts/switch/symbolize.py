#!/usr/bin/env python3
"""Name the code addresses of a crash report with the symbols that ship with the Unity editor.

Args:
  --game-log FILE   iamfish.log of the run; its "bias" lines say where each library was mapped
  --crash FILE      any text with hexadecimal addresses (emulator.log)
Env: UNITY_EDITOR_DATA (default ~/Unity/Hub/Editor/2020.3.9f1/Editor/Data)
Output: one "address library+offset function (file:line)" line per address, on stdout. run_emulator.py saves it.
Example: .venv/bin/python scripts/switch/symbolize.py --game-log R/iamfish.log --crash R/emulator.log
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(os.environ.get("UNITY_EDITOR_DATA", Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data"))
ANDROID = EDITOR / "PlaybackEngines/AndroidPlayer"
SYMBOLIZER = ANDROID / "NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-symbolizer"
SYMBOL_FILES = {
    "libunity.so": ANDROID / "Variations/il2cpp/Development/Symbols/arm64-v8a/libunity.sym.so",
    "libil2cpp.so": Path.home() / "source/iamfish-runtime/switch/sd/switch/iamfish/lib/libil2cpp.so",
    "iamfish": ROOT / "build/switch/iamfish.elf",
}
BIAS = re.compile(r"\[iamfish\] (\S+): bias 0x([0-9a-f]+) size 0x([0-9a-f]+)")
HOMEBREW = re.compile(r"Loading image 0 at 0x([0-9a-f]+)", re.IGNORECASE)
ADDRESS = re.compile(r"0x([0-9a-fA-F]{8,16})\b")
HOMEBREW_BYTES = 0x1000000
CRASH_MARKS = ("Guest stack trace", "Break hit")


class Module(NamedTuple):
    name: str
    base: int
    size: int


def modules_from(game_log: str, crash: str) -> list[Module]:
    """Where each library and the .nro itself were mapped."""
    found = [Module(name, int(base, 16), int(size, 16)) for name, base, size in BIAS.findall(game_log)]
    image = HOMEBREW.search(crash)
    if image:
        found.append(Module("iamfish", int(image.group(1), 16), HOMEBREW_BYTES))
    return found


def addresses_in(crash: str, modules: list[Module]) -> list[tuple[int, Module]]:
    """Every distinct address of the text that lies in a module, in order of appearance."""
    found: dict[int, Module] = {}
    for text in ADDRESS.findall(crash):
        address = int(text, 16)
        owner = next((module for module in modules if module.base < address < module.base + module.size), None)
        if owner is not None:
            found.setdefault(address, owner)
    return list(found.items())


def name_of(module: Module, offset: int) -> str:
    symbols = SYMBOL_FILES.get(module.name)
    if symbols is None or not symbols.is_file() or not SYMBOLIZER.is_file():
        return "?"
    done = subprocess.run([str(SYMBOLIZER), f"-obj={symbols}", "-demangle"], input=f"{hex(offset)}\n",
                          capture_output=True, text=True, check=False)
    lines = [line for line in done.stdout.splitlines() if line]
    return " ".join(line.rsplit("/", 1)[-1] if ":" in line and "/" in line else line for line in lines[:6])


def symbolize(game_log: str, crash: str) -> list[str]:
    start = min((at for mark in CRASH_MARKS if (at := crash.find(mark)) >= 0), default=0)
    modules = modules_from(game_log, crash)
    return [f"0x{address:x} {module.name}+0x{address - module.base:x} {name_of(module, address - module.base)}"
            for address, module in addresses_in(crash[start:], modules)]


def name_threads(game_log: str, emulator_log: str, dump: str) -> str:
    """The output of dump_threads.py with a function name next to each address."""
    modules = modules_from(game_log, emulator_log)
    names = {address: f"{module.name}+0x{address - module.base:x} {name_of(module, address - module.base)}"
             for address, module in addresses_in(dump, modules)}
    lines = []
    for line in dump.splitlines():
        match = ADDRESS.search(line)
        lines.append(f"{line}  {names.get(int(match.group(1), 16), '')}" if match else line)
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Name crash addresses of a Switch run.")
    parser.add_argument("--game-log", type=Path, required=True)
    parser.add_argument("--crash", type=Path, required=True)
    args = parser.parse_args()
    for line in symbolize(args.game_log.read_text(errors="replace"), args.crash.read_text(errors="replace")):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
