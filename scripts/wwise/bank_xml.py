"""Bank objects as Python, from the XML that wwiser writes. Imported by scripts/wwise/convert_banks.py."""
from __future__ import annotations

import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Iterator

# Property and parameter numbers of bank version 135.
VOLUME, PITCH, LOWPASS, HIGHPASS, BUS_VOLUME, MAKEUP, INITIAL_DELAY = 0, 2, 3, 4, 5, 6, 59
SUPPORTED_VERSION = 135


def dump(wwiser: Path, banks: list[Path], out: Path) -> str:
    """XML text of all banks, parsed together so that references between them resolve."""
    command = [sys.executable, str(wwiser / "wwiser.py"), "-d", "xml", "-dn", str(out), *map(str, banks)]
    subprocess.run(command, check=True, capture_output=True, cwd=out.parent)
    return out.with_suffix(".xml").read_text(encoding="utf-8")


def parse(text: str) -> ElementTree.Element:
    """wwiser writes one document per bank in the same file."""
    return ElementTree.fromstring("<all>" + re.sub(r"<\?xml[^>]*>", "", text) + "</all>")


def field(node: ElementTree.Element, name: str, default: str | None = None) -> str | None:
    found = next((item for item in node.iter("field") if item.get("name") == name), None)
    return default if found is None else found.get("value")


def number(node: ElementTree.Element, name: str, default: float = 0.0) -> float:
    return float(field(node, name, str(default)))


def integer(node: ElementTree.Element, name: str, default: int = 0) -> int:
    return int(field(node, name, str(default)))


def values(node: ElementTree.Element, name: str) -> list[int]:
    return [int(item.get("value")) for item in node.iter("field") if item.get("name") == name]


def child(node: ElementTree.Element, *names: str) -> ElementTree.Element | None:
    """First object or list below node with one of the names."""
    return next((item for item in node.iter() if item.tag != "field" and item.get("name") in names), None)


def objects(root: ElementTree.Element) -> Iterator[tuple[str, ElementTree.Element]]:
    """(bank name, object) for every hierarchy object."""
    for bank in root:
        for items in bank.iter("list"):
            if items.get("name") == "listLoadedItem":
                for item in items:
                    yield Path(bank.get("filename", "")).stem, item


def properties(node: ElementTree.Element) -> dict[int, float]:
    """Fixed values of the first property bundle: property number to value."""
    bundle = child(node, "pProps")
    if bundle is None or child(bundle, "AkPropBundle") is None:
        return {}
    return {integer(item, "pID"): number(item, "pValue") for item in bundle}


def ranges(node: ElementTree.Element) -> dict[int, tuple[float, float]]:
    """Random offsets: property number to (lowest, highest)."""
    for bundle in node.iter("object"):
        if "RANGED_MODIFIERS" in (bundle.get("name") or ""):
            items = child(bundle, "pProps")
            return {integer(item, "pID"): (number(item, "min"), number(item, "max")) for item in items or []}
    return {}


def names(root: ElementTree.Element) -> dict[int, str]:
    """Readable names of ids, where wwiser knows them from the text files beside the banks."""
    found = {}
    for item in root.iter("field"):
        if item.get("hashname") and item.get("value"):
            found[int(item.get("value"))] = item.get("hashname")
    return found
