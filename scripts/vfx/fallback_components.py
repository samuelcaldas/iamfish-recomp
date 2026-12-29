"""Write the ParticleFallback components of a scene or prefab. Used by scripts/install_particle_fallbacks.py."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import yaml

from prepare_unity_project import deterministic_guid

VISUAL_EFFECT, GAME_OBJECT, SCRIPT = "2083052967", "1", "114"
SCRIPT_GUID = deterministic_guid("ParticleFallback.cs")
PARTICLE_SHADER = deterministic_guid("IamFishEffectParticle.shader")
SCALE_SHADER = deterministic_guid("IamFishCheckpointScale.shader")
# Compiled empty in the original game too, so there is nothing to show.
EMPTY_EFFECTS = {"vfx_fallingleaves_water"}
BLOCK = re.compile(r"(?m)^--- !u!(\d+) &(-?\d+)[^\n]*\n")
RECIPE = re.compile(r'\["([^"]+)"\] = (\w+)')
FUNCTION = re.compile(r"(?m)^        (?:private|public) static [\w<>\[\]]+ (\w+)\(")
ASSET = re.compile(r'Asset<\w+>\("([^"]+)"\)')
SCALE_EFFECT = "VFX_checkpoint_Scale"


class AssetError(RuntimeError):
    """An effect has no recipe, or a recipe needs an image or mesh the project does not have."""


def load(body: str) -> dict:
    return next(iter(yaml.load(body, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)).values()))


def guid_of(meta: Path) -> str:
    return re.search(r"guid: (\w{32})", meta.read_text(errors="replace"))[1]


def needed_assets(sources: list[Path]) -> dict[str, set[str]]:
    """Effect name to the image and mesh names its recipe asks for."""
    needs: dict[str, set[str]] = {}
    table: dict[str, str] = {}
    for path in sources:
        text = path.read_text(encoding="utf-8")
        table.update(RECIPE.findall(text))
        starts = list(FUNCTION.finditer(text))
        for match, after in zip(starts, [*(m.start() for m in starts[1:]), len(text)]):
            needs.setdefault(match[1], set()).update(ASSET.findall(text[match.start():after]))
    for path in sources:
        text = path.read_text(encoding="utf-8")
        starts = list(FUNCTION.finditer(text))
        for match, after in zip(starts, [*(m.start() for m in starts[1:]), len(text)]):
            called = set(re.findall(r"\b(\w+)\(", text[match.end():after])) & needs.keys()
            needs[match[1]] = needs[match[1]].union(*(needs[name] for name in called))
    result = {effect: needs.get(function, set()) for effect, function in table.items()}
    result[SCALE_EFFECT] = result[SCALE_EFFECT] | needs["MaterialFor"] | {"Mesh"}
    return result


class EffectLibrary:
    """The effect assets of the project: names, own values and the images each recipe needs."""

    def __init__(self, assets: Path, recipe_sources: list[Path]) -> None:
        self.needs = needed_assets(recipe_sources)
        self.names: dict[str, str] = {}
        self.references: dict[str, dict[str, dict]] = {}
        files = {guid_of(meta): meta.name.split(".")[0] for folder in ("Texture2D", "Mesh")
                 for meta in (assets / folder).glob("*.meta")}
        for path in sorted((assets / "VisualEffectAsset").glob("*.asset")):
            self.names[guid_of(path.with_name(path.name + ".meta"))] = path.stem
            self.references[path.stem] = self.asset_references(path, files)

    @staticmethod
    def asset_references(path: Path, files: dict[str, str]) -> dict[str, dict]:
        """Images and meshes of one effect, under their file name and, when exposed, under that name too."""
        info = load(BLOCK.split(path.read_text(errors="replace"))[-1])["m_Infos"]
        exposed = {entry["index"]: entry["nameId"] for entry in info["m_ExposedExpressions"]}
        found = {}
        for entry in info["m_PropertySheet"]["m_NamedObject"]["m_Array"]:
            value = entry["m_Value"]
            if value.get("guid") in files:
                found[files[value["guid"]]] = value
                found[exposed.get(entry["m_ExpressionIndex"], files[value["guid"]])] = value
        return found


def overrides(component: dict) -> tuple[dict[str, tuple], dict[str, dict]]:
    """Numbers and vectors, and asset references, that this component sets itself."""
    vectors, assets = {}, {}
    for sheet, entries in component["m_PropertySheet"].items():
        for entry in entries["m_Array"]:
            value = entry["m_Value"]
            if not entry["m_Overridden"] or sheet in ("m_AnimationCurve", "m_Gradient", "m_Matrix4x4f"):
                continue
            if sheet == "m_NamedObject":
                assets[entry["m_Name"]] = value
                continue
            parts = tuple(value.values()) if isinstance(value, dict) else (float(value),)
            vectors[entry["m_Name"]] = parts + (0.0,) * (4 - len(parts))
    return vectors, assets


def named_assets(effect: str, own: dict[str, dict], library: EffectLibrary) -> dict[str, dict]:
    available = {**library.references[effect], **{name: ref for name, ref in own.items() if ref.get("fileID")}}
    missing = library.needs[effect] - available.keys()
    if missing:
        raise AssetError(f"{effect} needs {sorted(missing)}, which the project does not have")
    return {name: available[name] for name in sorted(library.needs[effect])}


def fallback_block(number: str, source: str, component: dict, effect: str, library: EffectLibrary) -> str:
    vectors, own = overrides(component)
    event = component["m_InitialEventName"] if component["m_InitialEventNameOverriden"] else "OnPlay"
    lines = [f"--- !u!114 &{number}", "MonoBehaviour:", "  m_ObjectHideFlags: 0",
             "  m_CorrespondingSourceObject: {fileID: 0}", "  m_PrefabInstance: {fileID: 0}",
             "  m_PrefabAsset: {fileID: 0}", f"  m_GameObject: {{fileID: {component['m_GameObject']['fileID']}}}",
             "  m_Enabled: 1", "  m_EditorHideFlags: 0",
             f"  m_Script: {{fileID: 11500000, guid: {SCRIPT_GUID}, type: 3}}", "  m_Name: ",
             "  m_EditorClassIdentifier: ", f"  _effect: {effect}", f"  _initialEvent: {event}",
             f"  _source: {{fileID: {source}}}",
             f"  _particleShader: {{fileID: 4800000, guid: {PARTICLE_SHADER}, type: 3}}",
             f"  _scaleShader: {{fileID: 4800000, guid: {SCALE_SHADER}, type: 3}}" if effect == SCALE_EFFECT
             else "  _scaleShader: {fileID: 0}",
             "  _vectors:" if vectors else "  _vectors: []"]
    for name, (x, y, z, w) in sorted(vectors.items()):
        lines += [f"  - Name: {name}", f"    Value: {{x: {x:.9g}, y: {y:.9g}, z: {z:.9g}, w: {w:.9g}}}"]
    assets = named_assets(effect, own, library)
    lines.append("  _assets:" if assets else "  _assets: []")
    for name, ref in assets.items():
        lines += [f"  - Name: {name}", f"    Value: {{fileID: {ref['fileID']}, guid: {ref['guid']}, type: {ref['type']}}}"]
    return "\n".join(lines) + "\n"


def without_fallbacks(text: str) -> str:
    """Remove the components an earlier run added."""
    if SCRIPT_GUID not in text:
        return text
    starts = [match.start() for match in BLOCK.finditer(text)] + [len(text)]
    kept, removed = [text[:starts[0]]], []
    for begin, end in zip(starts, starts[1:]):
        block = text[begin:end]
        if f"guid: {SCRIPT_GUID}" in block:
            removed.append(BLOCK.match(block)[2])
            continue
        kept.append(block)
    text = "".join(kept)
    for number in removed:
        text = text.replace(f"  - component: {{fileID: {number}}}\n", "")
    return text


def add_fallbacks(text: str, library: EffectLibrary, placed: Counter) -> str:
    """Return the scene or prefab with one fallback beside every effect that draws something."""
    if f"--- !u!{VISUAL_EFFECT} &" not in text:
        return text
    text = without_fallbacks(text)
    matches = list(BLOCK.finditer(text))
    numbers = {match[2] for match in matches}
    pieces, owners = [text[:matches[0].start()]], {}
    for match, end in zip(matches, [*(m.start() for m in matches[1:]), len(text)]):
        pieces.append(text[match.start():end])
        if match[1] != VISUAL_EFFECT:
            continue
        component = load(text[match.end():end])
        effect = library.names.get(component["m_Asset"].get("guid"))
        if effect is None or effect in EMPTY_EFFECTS:
            continue
        if effect not in library.needs:
            raise AssetError(f"no particle recipe for {effect}")
        number = free_number(int(match[2]), numbers)
        numbers.add(number)
        placed[effect] += 1
        owners[str(component["m_GameObject"]["fileID"])] = number
        pieces.append(fallback_block(number, match[2], component, effect, library))
    return "".join(with_component(piece, owners) for piece in pieces)


def free_number(source: int, taken: set[str]) -> str:
    """A number for the new component. The same scene always gives the same one."""
    number = 8_000_000_000_000_000_000 + source % 1_000_000_000_000_000_000
    while str(number) in taken:
        number += 1
    return str(number)


def with_component(piece: str, owners: dict[str, str]) -> str:
    match = BLOCK.match(piece)
    if not match or match[1] != GAME_OBJECT or match[2] not in owners:
        return piece
    head, last, tail = piece.rpartition("  - component: {fileID: ")
    line, newline, rest = tail.partition("\n")
    return f"{head}{last}{line}{newline}  - component: {{fileID: {owners[match[2]]}}}\n{rest}"
