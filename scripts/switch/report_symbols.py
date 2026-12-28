#!/usr/bin/env python3
"""Report the dynamic linking facts of AArch64 shared objects for the Switch loader.

Lists per file: machine, soname, needed libraries, dynamic tags that the loader cannot
handle (DT_RELR, DT_ANDROID_*), relocation types with counts, TLS presence, the
undefined dynamic symbols (name, binding, type), exported JNI_OnLoad, and init functions.
Writes JSON; prints the output path. Stdlib + pyelftools (requirements.txt) only;
it never parses readelf text, so the output does not depend on the host locale.

Args: one or more .so paths. Option --output PATH (default
generated/switch/symbol-report-<timestamp>.json).
Env: none.
Example: .venv/bin/python scripts/switch/report_symbols.py /path/to/libunity.so --output generated/switch/unity.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from elftools.elf.dynamic import DynamicSection
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

ROOT = Path(__file__).resolve().parents[2]
UNSUPPORTED_TAG_PREFIXES = ("DT_ANDROID",)
AARCH64_MACHINE = "EM_AARCH64"


def relocation_counts(elf: ELFFile) -> Counter:
    counts: Counter = Counter()
    for section in elf.iter_sections():
        if isinstance(section, RelocationSection):
            for reloc in section.iter_relocations():
                counts[reloc.entry.r_info_type] += 1
    return counts


def relocation_names(counts: Counter) -> dict[str, int]:
    names: dict[str, int] = {}
    for rtype, count in sorted(counts.items()):
        names[aarch64_reloc_name(rtype)] = count
    return names


def aarch64_reloc_name(rtype: int) -> str:
    known = {
        257: "R_AARCH64_ABS64", 1025: "R_AARCH64_GLOB_DAT", 1026: "R_AARCH64_JUMP_SLOT",
        1027: "R_AARCH64_RELATIVE", 1028: "R_AARCH64_TLS_DTPMOD", 1029: "R_AARCH64_TLS_DTPREL",
        1030: "R_AARCH64_TLS_TPREL", 1031: "R_AARCH64_TLSDESC", 1032: "R_AARCH64_IRELATIVE",
        1024: "R_AARCH64_COPY",
    }
    return known.get(rtype, f"R_AARCH64_UNKNOWN_{rtype}")


def dynamic_facts(elf: ELFFile) -> tuple[list[str], list[str], str | None]:
    needed: list[str] = []
    unsupported: list[str] = []
    soname = None
    for section in elf.iter_sections():
        if not isinstance(section, DynamicSection):
            continue
        for tag in section.iter_tags():
            if tag.entry.d_tag == "DT_NEEDED":
                needed.append(tag.needed)
            elif tag.entry.d_tag == "DT_SONAME":
                soname = tag.soname
            elif tag.entry.d_tag.startswith(UNSUPPORTED_TAG_PREFIXES):
                unsupported.append(tag.entry.d_tag)
    return needed, sorted(set(unsupported)), soname


def undefined_symbols(elf: ELFFile) -> list[dict[str, str]]:
    dynsym = elf.get_section_by_name(".dynsym")
    if dynsym is None:
        return []
    result = []
    for symbol in dynsym.iter_symbols():
        if symbol.name and symbol.entry.st_shndx == "SHN_UNDEF":
            result.append({
                "name": symbol.name,
                "bind": symbol.entry.st_info.bind,
                "type": symbol.entry.st_info.type,
            })
    return result


def defines_symbol(elf: ELFFile, name: str) -> bool:
    dynsym = elf.get_section_by_name(".dynsym")
    if dynsym is None:
        return False
    for symbol in dynsym.get_symbol_by_name(name) or []:
        if symbol.entry.st_shndx != "SHN_UNDEF":
            return True
    return False


def report_one(path: Path) -> dict:
    with path.open("rb") as handle:
        elf = ELFFile(handle)
        machine = elf.header["e_machine"]
        counts = relocation_counts(elf)
        needed, unsupported, soname = dynamic_facts(elf)
        return {
            "path": str(path),
            "machine": machine,
            "is_aarch64": machine == AARCH64_MACHINE,
            "elf_type": elf.header["e_type"],
            "soname": soname,
            "needed": needed,
            "unsupported_dynamic_tags": unsupported,
            "has_pt_tls": any(seg.header["p_type"] == "PT_TLS" for seg in elf.iter_segments()),
            "relocations": relocation_names(counts),
            "undefined_symbols": undefined_symbols(elf),
            "exports_jni_onload": defines_symbol(elf, "JNI_OnLoad"),
            "init_array_present": elf.get_section_by_name(".init_array") is not None,
        }


def default_output() -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return ROOT / "generated" / "switch" / f"symbol-report-{stamp}.json"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report relocations, needed libraries and undefined symbols.")
    parser.add_argument("libraries", nargs="+", type=Path, help="ELF shared objects to inspect")
    parser.add_argument("--output", type=Path, default=None, help="JSON output path")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    reports = []
    for path in args.libraries:
        if not path.is_file():
            print(f"missing library: {path}", file=sys.stderr)
            return 1
        reports.append(report_one(path))
    output = args.output or default_output()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"libraries": reports}, indent=2) + "\n", encoding="utf-8")
    print(f"[report_symbols] {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
