#!/usr/bin/env python3
"""Derive the devkitA64 libnx linker script with PT_TLS and PT_GNU_EH_FRAME for ld.lld.

Inputs: /opt/devkitpro/libnx/switch.ld (read). Output: /opt/devkitpro/libnx/switch_lld.ld (written).
Run only inside the iamfish-switch image (see docker/Dockerfile.switch); it fails if the
upstream script no longer contains the expected anchors, so a devkitPro update is caught at build time.
"""

from __future__ import annotations

import sys
from pathlib import Path

SOURCE = Path("/opt/devkitpro/libnx/switch.ld")
TARGET = Path("/opt/devkitpro/libnx/switch_lld.ld")

REPLACEMENTS = [
    ("dyn    PT_DYNAMIC;", "dyn    PT_DYNAMIC;\n\ttls    PT_TLS;\n\teh_frame_hdr PT_GNU_EH_FRAME;"),
    (
        ".eh_frame_hdr      : { *(.eh_frame_hdr) *(.eh_frame_entry .eh_frame_entry.*) } :rodata",
        ".eh_frame_hdr      : { *(.eh_frame_hdr) *(.eh_frame_entry .eh_frame_entry.*) } :rodata :eh_frame_hdr",
    ),
    (
        ".tdata :\n\t{\n\t\t*(.tdata .tdata.* .gnu.linkonce.td.*)\n\t\t. = ALIGN(8);\n\t} :data",
        ".tdata :\n\t{\n\t\t*(.tdata .tdata.* .gnu.linkonce.td.*)\n\t\t. = ALIGN(8);\n\t} :data :tls",
    ),
    (
        ".tbss :\n\t{\n\t\t*(.tbss .tbss.* .gnu.linkonce.tb.*)\n\t\t*(.tcommon)\n\t\t. = ALIGN(8);\n\t} :data",
        ".tbss :\n\t{\n\t\t*(.tbss .tbss.* .gnu.linkonce.tb.*)\n\t\t*(.tcommon)\n\t\t. = ALIGN(8);\n\t} :data :tls",
    ),
]


def main() -> int:
    text = SOURCE.read_text()
    for anchor, replacement in REPLACEMENTS:
        if anchor not in text:
            print(f"patch anchor missing in {SOURCE}: {anchor.splitlines()[0]!r}", file=sys.stderr)
            return 1
        text = text.replace(anchor, replacement)
    TARGET.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
