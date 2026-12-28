"""Assembly definition (`.asmdef`) lookup for the Android runtime audit.

Maps every C# file to the assembly that owns it and says whether a given player
platform compiles that assembly. Files outside any `.asmdef` belong to
`Assembly-CSharp` (or `Assembly-CSharp-Editor` under an `Editor` folder).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Asmdef:
    """Name, location and platform filters of one `.asmdef` file."""

    name: str
    directory: Path
    include_platforms: tuple[str, ...]
    exclude_platforms: tuple[str, ...]

    def compiled_on(self, platform: str) -> bool:
        """True when Unity compiles this assembly for `platform`."""
        if self.include_platforms and platform not in self.include_platforms:
            return False
        return platform not in self.exclude_platforms


def load_asmdefs(assets_dir: Path) -> list[Asmdef]:
    """Parse every `.asmdef` under `assets_dir`; malformed files raise ValueError."""
    asmdefs: list[Asmdef] = []
    for path in sorted(assets_dir.rglob("*.asmdef")):
        data = json.loads(path.read_text(encoding="utf-8"))
        asmdefs.append(Asmdef(
            name=data["name"],
            directory=path.parent,
            include_platforms=tuple(data.get("includePlatforms", [])),
            exclude_platforms=tuple(data.get("excludePlatforms", [])),
        ))
    return asmdefs


def owning_assembly(cs_path: Path, asmdefs: list[Asmdef], assets_dir: Path) -> tuple[str, Asmdef | None]:
    """Return (assembly name, asmdef or None) for a C# file.

    The nearest ancestor folder holding an `.asmdef` wins; `Editor` folders
    outside any asmdef build into `Assembly-CSharp-Editor`.
    """
    by_directory = {asmdef.directory: asmdef for asmdef in asmdefs}
    for ancestor in cs_path.parents:
        if ancestor == assets_dir.parent:
            break
        if ancestor in by_directory:
            return by_directory[ancestor].name, by_directory[ancestor]
    if "Editor" in cs_path.relative_to(assets_dir).parts:
        return "Assembly-CSharp-Editor", None
    return "Assembly-CSharp", None
