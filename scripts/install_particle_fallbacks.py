#!/usr/bin/env python3
"""Put the particle fallbacks of the VFX Graph effects into the generated Unity project (ADR 0005).

Purpose:
    Copies scripts/vfx/runtime and scripts/vfx/shaders, adds a ParticleFallback beside every VisualEffect whose
    effect has a recipe, and sends the game's play, stop, event and value calls to it.
    Linux and Android builds run it. Running it again changes nothing. Design: docs/specs/effects-fallback/spec.md.

Usage:
    python3 scripts/install_particle_fallbacks.py [--check | --apply] [--project DIR]

Arguments:
    --check     only count what differs (default)
    --apply     write the project
    --project   Unity project (default generated/unity_project)

Environment: none.

Output:
    generated/particle-fallback-install.json (changed files, components per effect, effects without a recipe).
    Exit 0 when in place, 1 when changes are pending, 2 when an effect or an image is missing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "scripts/vfx")]

from fallback_components import AssetError, EffectLibrary, add_fallbacks  # noqa: E402
from prepare_unity_project import deterministic_guid, ensure_cs_with_meta  # noqa: E402

RUNTIME = REPO / "scripts/vfx/runtime"
SHADERS = REPO / "scripts/vfx/shaders"
SCRIPTS = "Assets/Scripts/Assembly-CSharp/IamFishEffects"
REPORT = REPO / "generated/particle-fallback-install.json"
CALLS = "IamFish.Effects.EffectCalls"
# Game script: the effect variables it calls.
CALLERS = {
    "Checkpoint.cs": r"_checkpointVisuals|_dustVisuals",
    "PlayVisualEffect.cs": r"_visualEffect",
    "EmitOnRigidbodyMove.cs": r"visualEffect",
    "GameEffectEnableAutoDisable.cs": r"_effectsToEnable\[j\]",
}
SHADER_META = """fileFormatVersion: 2
guid: {guid}
ShaderImporter:
  externalObjects: {{}}
  defaultTextures: []
  nonModifiableTextures: []
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""


class Installer:
    """Compares each target with what it should be. Writes only when apply is set."""

    def __init__(self, project: Path, apply: bool) -> None:
        self.project, self.apply = project, apply
        self.changes: list[str] = []
        self.placed: Counter[str] = Counter()

    def run(self) -> None:
        self.scripts()
        self.shaders()
        self.callers()
        self.components()

    def text(self, path: Path, content: str) -> None:
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            return
        self.changes.append(str(path.relative_to(self.project)))
        if self.apply:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def scripts(self) -> None:
        for source in sorted(RUNTIME.glob("*.cs")):
            content = source.read_text(encoding="utf-8")
            target = self.project / SCRIPTS / source.name
            self.text(target, content)
            if self.apply:
                ensure_cs_with_meta(target, content)

    def shaders(self) -> None:
        for source in sorted(SHADERS.glob("*.shader")):
            target = self.project / "Assets/Shader" / f"IamFish{source.name}"
            self.text(target, source.read_text(encoding="utf-8"))
            self.text(target.with_name(target.name + ".meta"), SHADER_META.format(guid=deterministic_guid(target.name)))

    def callers(self) -> None:
        for name, variables in CALLERS.items():
            paths = list((self.project / "Assets/Scripts/Assembly-CSharp").rglob(name))
            if len(paths) != 1:
                raise AssetError(f"expected one {name}, found {len(paths)}")
            pattern = re.compile(rf"(?<![\w.])({variables})\.(Play|Stop|SendEvent|SetFloat|SetVector4)\((?=(\)?))")
            content = paths[0].read_text(encoding="utf-8")
            changed = pattern.sub(lambda m: f"{CALLS}.{m[2]}({m[1]}" + ("" if m[3] else ", "), content)
            if CALLS not in changed:
                raise AssetError(f"{name} no longer calls an effect")
            self.text(paths[0], changed)

    def components(self) -> None:
        library = EffectLibrary(self.project / "Assets", sorted(RUNTIME.glob("Recipes*.cs")) + [RUNTIME / "CheckpointScale.cs"])
        for pattern in ("*.unity", "*.prefab"):
            for path in sorted((self.project / "Assets").rglob(pattern)):
                content = path.read_text(encoding="utf-8")
                self.text(path, add_fallbacks(content, library, self.placed))


def install(project: Path, apply: bool) -> Installer:
    installer = Installer(project, apply)
    installer.run()
    return installer


def install_for_build(project: Path) -> None:
    """What the player builds call. Raises AssetError when an effect cannot be shown."""
    done = install(project, apply=True)
    print(f"[install_particle_fallbacks] {len(done.changes)} files written, {sum(done.placed.values())} fallbacks")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    options = parser.parse_args(argv)
    try:
        done = install(options.project.resolve(), options.apply)
    except (AssetError, OSError) as error:
        print(f"[install_particle_fallbacks] {error}", file=sys.stderr)
        return 2
    REPORT.write_text(json.dumps({"applied": options.apply, "changes": done.changes, "placed": done.placed}, indent=1))
    print(f"[install_particle_fallbacks] {len(done.changes)} files {'written' if options.apply else 'pending'}, "
          f"{sum(done.placed.values())} fallbacks -> {REPORT}")
    return int(bool(done.changes) and not options.apply)


if __name__ == "__main__":
    sys.exit(main())
