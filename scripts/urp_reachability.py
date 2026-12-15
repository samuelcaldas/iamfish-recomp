"""Serialized scene reachability for URP material triage."""

from __future__ import annotations

import re
import subprocess
from collections import Counter, deque
from pathlib import Path

GUID_RE = re.compile(r"\bguid:\s*([0-9a-fA-F]{32})\b")
META_GUID_RE = re.compile(r"(?m)^guid:\s*([0-9a-fA-F]{32})\s*$")
YAML_ASSET_SUFFIXES = {
    ".unity", ".prefab", ".mat", ".asset", ".controller", ".overridecontroller",
    ".anim", ".mask", ".playable", ".spriteatlas", ".terrainlayer", ".rendertexture",
    ".shadergraph", ".shadersubgraph",
}
HIGH_PRIORITY_SCENES = {
    "Scenes/Game/Menus/MainMenuEnvironment.unity",
    "Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity",
}


def _files(root: Path, pattern: str) -> list[Path]:
    proc = subprocess.run(
        ["rg", "--files", "--hidden", "--no-ignore", "-g", pattern, str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(proc.stderr.strip() or f"Could not enumerate {root}")
    return [Path(line) for line in proc.stdout.splitlines() if line]


def asset_guid_index(assets: Path) -> tuple[dict[str, Path], dict[str, str]]:
    """Return asset GUID and path indexes for Unity YAML dependencies."""
    by_guid: dict[str, Path] = {}
    by_path: dict[str, str] = {}
    for meta in _files(assets, "*.meta"):
        match = META_GUID_RE.search(meta.read_text(encoding="utf-8", errors="ignore"))
        if not match:
            continue
        path = meta.with_suffix("").resolve()
        guid = match.group(1).lower()
        by_guid[guid] = path
        by_path[path.relative_to(assets.resolve()).as_posix()] = guid
    return by_guid, by_path


def _guid_references(path: Path) -> Counter[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return Counter()
    return Counter(match.lower() for match in GUID_RE.findall(text))


def serialized_scene_reachability(assets: Path, targets: set[str]) -> dict[str, dict]:
    """Map target Assets-relative paths to serialized scenes and reference counts.

    Traversal follows GUID references through Unity scene, prefab, material and
    ScriptableObject YAML. Assets loaded by code or addressable name remain
    unverified unless a serialized scene dependency also reaches them.
    """
    assets = assets.resolve()
    guid_to_path, path_to_guid = asset_guid_index(assets)
    target_paths = {path: (assets / path).resolve() for path in targets}
    existing_targets = {path: absolute for path, absolute in target_paths.items() if absolute.is_file()}
    target_by_path = {absolute: target for target, absolute in existing_targets.items()}
    scenes = sorted(
        (scene.resolve() for scene in _files(assets / "Scenes", "*.unity")),
        key=lambda scene: scene.relative_to(assets).as_posix(),
    )

    # Build the reachable dependency graph once. The previous per-scene walk
    # reread no files, but still repeated the full graph traversal for every
    # scene. Unity projects have many shared prefabs, materials, and profiles,
    # so that work grew roughly with scene_count * reachable_assets. Propagate
    # scene membership through this graph instead; each serialized asset is
    # parsed once and every scene's reachability is retained exactly.
    graph: dict[Path, set[Path]] = {}
    target_references: dict[Path, Counter[str]] = {}
    pending = deque(scenes)
    queued = set(scenes)
    while pending:
        source = pending.popleft()
        refs = _guid_references(source)
        outgoing: set[Path] = set()
        direct_targets: Counter[str] = Counter()
        for guid, count in refs.items():
            dependency = guid_to_path.get(guid)
            if dependency is None:
                continue
            target = target_by_path.get(dependency)
            if target is not None:
                direct_targets[target] += count
            if dependency.suffix.lower() in YAML_ASSET_SUFFIXES and dependency.is_file():
                outgoing.add(dependency)
                if dependency not in queued:
                    queued.add(dependency)
                    pending.append(dependency)
        graph[source] = outgoing
        if direct_targets:
            target_references[source] = direct_targets

    scene_keys = [scene.relative_to(assets).as_posix() for scene in scenes]
    scene_bits: dict[Path, int] = {scene: 1 << index for index, scene in enumerate(scenes)}
    pending_sources = deque(scenes)
    while pending_sources:
        source = pending_sources.popleft()
        source_bits = scene_bits[source]
        for dependency in graph.get(source, ()):
            combined = scene_bits.get(dependency, 0) | source_bits
            if combined != scene_bits.get(dependency, 0):
                scene_bits[dependency] = combined
                pending_sources.append(dependency)

    scene_usage: dict[str, set[str]] = {path: set() for path in targets}
    reference_counts: Counter[str] = Counter()
    consumer_sources: dict[str, set[Path]] = {path: set() for path in targets}
    for source, direct_targets in target_references.items():
        reached_scenes = scene_bits.get(source, 0)
        if not reached_scenes:
            continue
        for target, count in direct_targets.items():
            scene_usage[target].update(
                scene_keys[index]
                for index in range(len(scene_keys))
                if reached_scenes & (1 << index)
            )
            reference_counts[target] += count * reached_scenes.bit_count()
            consumer_sources[target].add(source)

    result: dict[str, dict] = {}
    for target in sorted(targets):
        scenes = sorted(scene_usage[target])
        resources_asset = "/resources/" in ("/" + target.lower())
        runtime_reachability = (
            "serialized_scene" if scenes else "resources_candidate" if resources_asset else "unverified"
        )
        high_priority = sorted(set(scenes) & HIGH_PRIORITY_SCENES)
        if high_priority:
            priority_detail = "P3.1"
            priority_basis = "serialized consumer in MainMenuEnvironment or Puffer_1_Master"
        elif len(scenes) > 1 or len(consumer_sources[target]) > 1:
            priority_detail = "P3.2"
            priority_basis = "shared across multiple serialized scene or asset consumers"
        elif scenes:
            priority_detail = "P3.3"
            priority_basis = "one serialized scene consumer"
        elif resources_asset:
            priority_detail = "P3.4"
            priority_basis = "Resources path may be loaded at runtime; inspect code consumers"
        else:
            priority_detail = "P3.5"
            priority_basis = "no serialized scene path found; runtime use remains unverified"
        result[target] = {
            "source_guid": path_to_guid.get(target),
            "affected_scenes": scenes,
            "shared_consumer_count": len(consumer_sources[target]),
            "serialized_reference_count": reference_counts[target],
            "runtime_reachability": runtime_reachability,
            "priority_detail": priority_detail,
            "priority_basis": priority_basis,
        }
    return result
