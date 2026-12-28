#!/usr/bin/env python3
"""Convert the extracted Unity 2020.3 project from HDRP serialization to URP.

The migration is intentionally source-driven and idempotent. It updates the
package manifest, guards source files that only run under HDRP, removes stale
HDRP component markers, and maps compatible HDRP material fields to URP/Lit.
Scene-specific lighting and custom-pass behavior is reported for explicit
review instead of being changed with uncalibrated global values. Compatible
post-processing Volume overrides are converted in-place; sky and fog systems
remain scene-specific remediation work.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from urp_io import Changes, configure_manifest, write_changed, HDRP, VERSION
from urp_conversion import LIT, RULE_VERSION, convert_cameras, transitions, resolve_texture
from urp_conversion import LIGHTING, SHADERS, TERRAIN_LIT, shader_for, install_shaders
import urp_reference
from urp_exposure import (
    LIGHT_CLIPS, convert_exposure_volume, convert_light_clip, convert_light_scripts, emission_scale)
from urp_pickers import bind_pickers
from urp_camera_identity import source_masks
import urp_environment
from urp_vegetation import MULTI_PIVOT, migrate_packages, transmittance
from urp_tmp import migrate_dynamic_fonts
from urp_texture_bindings import (
    CUSTOM_TEXTURE_TARGETS, PREMULTIPLIED_SOURCE_SHADERS,
    SOURCE_TEXTURE_TARGETS, sampled_properties, source_shader_asset,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
DEFAULT_AUDIT = ROOT / "generated" / "urp-audit-report.json"
DEFAULT_REPORT = ROOT / "generated" / "urp-migration-report.json"

CS_HDRP_RE = re.compile(
    r"\b(UnityEngine\.Rendering\.HighDefinition|HDAdditionalCameraData|"
    r"HDAdditionalLightData|HDRenderPipelineAsset|HDRenderPipeline)\b"
)
SECTION_NAMES = ("m_TexEnvs", "m_Floats", "m_Colors")
PROPERTY_LINE = re.compile(r"^(?P<indent> *)(?:(?:- )(?P<list_key>[^:]+)|(?P<map_key>[^:]+)):(?P<rest>.*)$")
HDRP_PROPERTY_RE = re.compile(
    r"(?m)^\s*(?:-\s+)?(?:_BaseColorMap|_NormalMap|_MaskMap|_EmissiveColorMap|"
    r"_SurfaceType|_AlphaCutoffEnable|_AlphaCutoff|_DoubleSidedEnable|"
    r"_CullMode|_EmissiveColor):"
)
TREE_GRAPH_SOURCE = "Shader/Shader Graphs_Tree.shader.meta"

# Channel layouts match URP/Lit: metallic is R and smoothness is A; normal maps
# use the same tangent-space convention; the material's authored colors remain
# in linear values. Light units and exposure follow urp_exposure.py.
PROPERTY_RENAMES = {
    "m_TexEnvs": {
        "_BaseColorMap": "_BaseMap",
        "_MainTex": "_BaseMap",
        "_NormalMap": "_BumpMap",
        "_MaskMap": "_MetallicGlossMap",
        "_EmissiveColorMap": "_EmissionMap",
    },
    "m_Floats": {
        "_SurfaceType": "_Surface",
        "_AlphaCutoffEnable": "_AlphaClip",
        "_AlphaCutoff": "_Cutoff",
        "_CullMode": "_Cull",
    },
    "m_Colors": {"_EmissiveColor": "_EmissionColor"},
}
HDRP_PROPERTIES_TO_REMOVE = ("_DoubleSidedEnable",)
URP_TEXTURE_KEYS = {
    "_BaseMap", "_BumpMap", "_MetallicGlossMap", "_EmissionMap",
    "_OcclusionMap", "_DetailAlbedoMap", "_DetailNormalMap",
}
URP_PROJECT_SETTINGS_SCRIPT_GUID = "247994e1f5a72c2419c26a37e9334c01"
URP_MATERIAL_UPGRADER_VERSION = 4
VOLUME_SCRIPT_MIGRATIONS = {
    # HDRP override script GUID -> URP override script GUID.
    "157a5d9b89ed9df807ed57b64daee335": "97c23e3b12dc18c42a140437e53d3951",  # Tonemapping
    "5301cbabda7904e710d9da8236872c3b": "0b2db86121404754db890f4c8dfe81b2",  # Bloom
    "169ab9c52cd4e4fd4273dc031596ad29": "5485954d14dfb9a4c8ead8edb0ded5b1",  # LiftGammaGain
    "78acb0a8bca2d43db6711c8f8bc246b5": "70afe9e12c7a7ed47911bb608a23a8ff",  # SplitToning
    "8dc3409383074f235decde1db484983a": "558a8e2b6826cf840aae193990ba9f2e",  # ShadowsMidtonesHighlights
    "5810f201708766566ab831d9361013f1": "66f335fb1ffd8684294ad653bf1c7564",  # Exposure -> ColorAdjustments
    "86e50549de7d5febd7d16a461c25d4f0": "c01700fd266d6914ababb731e09af2eb",  # Depth of Field
    "95385f2cd1a10a1dda20cf9f3b03ec3f": "899c54efeace73346a0a16faa3afe726",  # Vignette
}
HDRP_TONEMAPPING_SCRIPT_GUID = "157a5d9b89ed9df807ed57b64daee335"
HDRP_EXPOSURE_SCRIPT_GUID = "5810f201708766566ab831d9361013f1"
URP_COLOR_ADJUSTMENTS_SCRIPT_GUID = "66f335fb1ffd8684294ad653bf1c7564"
KNOWN_NON_BASE_TEXTURE_KEYS = {
    "_ThicknessMap", "_AnimatedRefractionNormals", "_normalMap", "_Normal",
    "_occlusionMap", "_tintMask", "_utilityMap", "_curtainUtilityMap",
    "_webMap", "_normal", "_NormalMap", "_NormalMapOS",
    "Texture2D_8FEEBB68", "Texture2D_C456E22D", "Texture2D_898B780F",
    "Texture2D_e9e20093055c4e76a9b83d807dfbd15e", "Texture2D_F6BB7195",
    "Texture2D_23DD87FD", "Texture2D_fc8252af3d79458cbdafdc0f40de5cf8",
    "Texture2D_96f27ba02abf4a10b700b36e997a47da",
    "_SampleTexture2D_9ebad664de92492eb44a1e61abb37c68_Texture_1",
    "_Texture2DAsset_f7cdcb8327f548e3b1736bd42d16a682_Out_0",
}


def material_files(assets_dir: Path) -> list[Path]:
    """List material files using rg so ignored generated project files are included."""
    import subprocess

    proc = subprocess.run(
        ["rg", "--files", "--hidden", "--no-ignore", "-g", "*.mat", str(assets_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(proc.stderr.strip() or "Could not enumerate material assets")
    return [Path(line) for line in proc.stdout.splitlines() if line]


def migrate_manifest(project_dir, changes):
    path = project_dir / "Packages/manifest.json"
    data = json.loads(path.read_text())
    changes.write(path, json.dumps(configure_manifest(data), indent=2) + "\n")
    return {"removed_hdrp": data.get("dependencies", {}).get(HDRP), "added_urp": VERSION}


def seed_urp_material_upgrade_state(project_dir: Path, changes) -> dict[str, Any]:
    """Seed URP's serialized upgrader version before Unity imports materials."""
    settings_path = project_dir / "ProjectSettings" / "URPProjectSettings.asset"
    if settings_path.is_file():
        current = settings_path.read_text(encoding="utf-8", errors="ignore")
        version_match = re.search(r"(?m)^\s*m_LastMaterialVersion:\s*(-?\d+)", current)
        if version_match and int(version_match.group(1)) >= URP_MATERIAL_UPGRADER_VERSION:
            return {"path": str(settings_path), "version": int(version_match.group(1)), "created_or_updated": False}
    serialized = (
        "%YAML 1.1\n"
        "%TAG !u! tag:unity3d.com,2011:\n"
        "--- !u!114 &11400000\n"
        "MonoBehaviour:\n"
        "  m_ObjectHideFlags: 0\n"
        "  m_CorrespondingSourceObject: {fileID: 0}\n"
        "  m_PrefabInstance: {fileID: 0}\n"
        "  m_PrefabAsset: {fileID: 0}\n"
        "  m_GameObject: {fileID: 0}\n"
        "  m_Enabled: 1\n"
        "  m_EditorHideFlags: 0\n"
        f"  m_Script: {{fileID: 11500000, guid: {URP_PROJECT_SETTINGS_SCRIPT_GUID}, type: 3}}\n"
        "  m_Name: URPProjectSettings\n"
        "  m_EditorClassIdentifier: \n"
        f"  m_LastMaterialVersion: {URP_MATERIAL_UPGRADER_VERSION}\n"
    )
    changed = not settings_path.is_file() or settings_path.read_text(encoding="utf-8", errors="ignore") != serialized
    if changed:
        changes.write(settings_path, serialized)
    return {
        "path": str(settings_path),
        "version": URP_MATERIAL_UPGRADER_VERSION,
        "created_or_updated": changed,
    }


def guard_cs_files(assets_dir: Path, changes) -> list[str]:
    import subprocess

    updated: list[str] = []
    proc = subprocess.run(
        ["rg", "--files", "--hidden", "--no-ignore", "-g", "*.cs", str(assets_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(proc.stderr.strip() or "Could not enumerate C# files")
    for path in map(Path, proc.stdout.splitlines()):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "// [iamfish-urp-editor-helper]" in text:
            continue
        if not CS_HDRP_RE.search(text) or "UNITY_PIPELINE_HDRP" in text:
            continue
        changes.write(path, "#if UNITY_PIPELINE_HDRP\n" + text.rstrip() + "\n#endif\n")
        updated.append(str(path.relative_to(assets_dir)))
    return updated


def migrate_cameras(assets, reference, changes):
    results = {}
    for path in sorted(assets.rglob("*.unity")) + sorted(assets.rglob("*.prefab")):
        relative = str(path.relative_to(assets))
        scene = reference.get("scenes", {}).get(relative, {})
        text = path.read_text()
        if not scene and "23c1ce4fb46143f46bc5cb5224c934f6" not in text:
            continue
        expected, unresolved, identities = source_masks(scene, text)
        changes.pending.extend(f"{relative}: ambiguous source camera {key}" for key in unresolved)
        updated, issues, count = convert_cameras(text, expected, scene.get("lights"), LIGHTING.get(relative) if scene else None)
        updated, script_issues = convert_light_scripts(updated, scene.get("light_scripts", {}))
        changes.pending.extend(f"{relative}: {issue}" for issue in issues + script_issues)
        results[relative] = dict(source=scene.get("components", []), target_count=count,
                                 issues=issues, camera_identities=identities)
        if not issues:
            changes.write(path, updated)
    return results


def migrate_light_clips(assets, changes):
    """Restore animated light intensity, which targeted a component removed with HDRP."""
    for relative, ratio in LIGHT_CLIPS.items():
        path = assets / relative
        if not path.is_file():
            changes.pending.append(f"{relative}: light clip missing")
            continue
        changes.write(path, convert_light_clip(path.read_text(), ratio))


def _section_ranges(lines: list[str]) -> dict[str, tuple[int, int, int]]:
    """Return saved-property section ranges as (start, end, indent)."""
    ranges: dict[str, tuple[int, int, int]] = {}
    for index, line in enumerate(lines):
        if "m_" not in line:
            continue
        match = re.match(r"^( *)(m_TexEnvs|m_Floats|m_Colors):\s*$", line)
        if not match:
            continue
        indent = len(match.group(1))
        end = len(lines)
        for cursor in range(index + 1, len(lines)):
            candidate = lines[cursor]
            if not candidate.strip():
                continue
            current_indent = len(candidate) - len(candidate.lstrip(" "))
            if current_indent <= indent and not candidate.lstrip().startswith("-"):
                end = cursor
                break
        ranges[match.group(2)] = (index + 1, end, indent)
    return ranges


def _properties(lines: list[str], section: str) -> dict[str, tuple[int, int, str]]:
    ranges = _section_ranges(lines)
    if section not in ranges:
        return {}
    start, end, base_indent = ranges[section]
    starts: list[tuple[int, str, str]] = []
    for index in range(start, end):
        line = lines[index]
        match = PROPERTY_LINE.match(line)
        if not match:
            continue
        indent = len(match.group("indent"))
        list_key = match.group("list_key")
        map_key = match.group("map_key")
        key = (list_key or map_key or "").strip()
        if list_key is not None and indent == base_indent:
            starts.append((index, key, "list"))
        elif map_key is not None and indent == base_indent + 2:
            starts.append((index, key, "map"))
    result: dict[str, tuple[int, int, str]] = {}
    for position, (line_index, key, style) in enumerate(starts):
        block_end = starts[position + 1][0] if position + 1 < len(starts) else end
        result[key] = (line_index, block_end, style)
    return result


def _block_has_texture(lines: list[str], block: tuple[int, int, str]) -> bool:
    start, end, _ = block
    return any(
        re.search(r"m_Texture:\s*\{fileID:\s*(?!0\b)\d+", lines[index])
        for index in range(start, end)
    )


def _texture_reference(lines: list[str], block: tuple[int, int, str]) -> str | None:
    start, end, _ = block
    match = re.search(r"m_Texture:\s*(\{[^}]+\})", "\n".join(lines[start:end]))
    return match.group(1) if match else None


def _texture_signature(text: str) -> tuple[str | None, ...]:
    return tuple(
        match[1] if (match := re.search(rf"(?m)^\s*{name}:\s*(\{{[^}}]+\}})", text)) else None
        for name in ("m_Texture", "m_Scale", "m_Offset")
    )


def _set_color_rgb(lines: list[str], name: str, source_value: str) -> bool:
    source = re.search(r"\{\s*r:\s*([^,]+),\s*g:\s*([^,]+),\s*b:\s*([^,]+),\s*a:\s*([^}]+)\}", source_value)
    if not source:
        return False
    props = _properties(lines, "m_Colors")
    target = props.get(name)
    alpha = "1"
    if target:
        start, end, _ = target
        current = re.search(r"\{\s*r:\s*([^,]+),\s*g:\s*([^,]+),\s*b:\s*([^,]+),\s*a:\s*([^}]+)\}",
                            "\n".join(lines[start:end]))
        if not current:
            return False
        alpha = current[4].strip()
    serialized = f"{{r: {source[1].strip()}, g: {source[2].strip()}, b: {source[3].strip()}, a: {alpha}}}"
    if target:
        start = target[0]
        updated = re.sub(r"\{[^}]+\}", serialized, lines[start], count=1)
        if updated == lines[start]:
            return False
        lines[start] = updated
        return True

    ranges = _section_ranges(lines)
    if "m_Colors" not in ranges:
        return False
    _, end, indent = ranges["m_Colors"]
    style = next((block[2] for block in props.values()), "map")
    prefix = " " * (indent if style == "list" else indent + 2)
    lines.insert(end, prefix + ("- " if style == "list" else "") + f"{name}: {serialized}")
    return True


def _copy_tree_graph_color(lines: list[str], source: str, source_shader_path: str | None,
                           reference: dict, assets: Path) -> bool:
    """Bind the Tree graph's Color input only when its texture is the migrated BaseMap."""
    if source_shader_path != TREE_GRAPH_SOURCE:
        return False
    source_lines = source.splitlines()
    source_texture = _properties(source_lines, "m_TexEnvs").get("Texture2D_8ED1370B")
    target_texture = _properties(lines, "m_TexEnvs").get("_BaseMap")
    source_colors = _properties(source_lines, "m_Colors")
    color = source_colors.get("Color_12311D30")
    if (not source_texture or not target_texture
            or not _block_has_texture(source_lines, source_texture)
            or not _block_has_texture(lines, target_texture)
            or not color):
        return False
    source_start, source_end, _ = source_texture
    target_start, target_end, _ = target_texture
    resolved_source_texture = resolve_texture("\n".join(source_lines[source_start:source_end]), reference, assets)
    if (not resolved_source_texture
            or _texture_signature(resolved_source_texture)
            != _texture_signature("\n".join(lines[target_start:target_end]))):
        return False
    source_color = source_lines[color[0]].partition(":")[2].strip()
    return _set_color_rgb(lines, "_BaseColor", source_color)


def _rename_property(lines: list[str], section: str, source: str, target: str) -> bool:
    props = _properties(lines, section)
    if source not in props:
        return False
    source_start, source_end, _ = props[source]
    source_block = lines[source_start:source_end]
    if section == "m_TexEnvs" and not _block_has_texture(lines, props[source]):
        source_valid = False
    else:
        source_valid = True
    target_block = props.get(target)
    if target_block is not None:
        target_is_valid = (
            _block_has_texture(lines, target_block) if section == "m_TexEnvs" else True
        )
        if target_is_valid and not source_valid:
            del lines[source_start:source_end]
            return True
        target_start, target_end, _ = target_block
        insert_at = min(source_start, target_start)
        for block_start, block_end in sorted(
            ((source_start, source_end), (target_start, target_end)), reverse=True
        ):
            del lines[block_start:block_end]
        source_start = source_end = insert_at
    renamed: list[str] = []
    for offset, line in enumerate(source_block):
        if offset == 0:
            renamed.append(re.sub(rf"(?<![A-Za-z0-9_]){re.escape(source)}(?=:)", target, line, count=1))
        else:
            renamed.append(line)
    lines[source_start:source_end] = renamed
    return True


def _remove_property(lines: list[str], section: str, name: str) -> bool:
    block = _properties(lines, section).get(name)
    if block is None:
        return False
    del lines[block[0]:block[1]]
    return True


def _property_scalar(lines: list[str], section: str, name: str) -> str | None:
    block = _properties(lines, section).get(name)
    if block is None:
        return None
    start, end, _ = block
    for line in lines[start:end]:
        match = re.match(r"^\s*(?:-\s+)?[^:]+:\s*(.*?)\s*$", line)
        if match and match.group(1) and not match.group(1).startswith("{"):
            return match.group(1)
    return None


def _clone_texture(lines: list[str], source: str, target: str = "_BaseMap") -> bool:
    props = _properties(lines, "m_TexEnvs")
    if target in props and _block_has_texture(lines, props[target]):
        return False
    if target not in props:
        target_is_empty = True
    else:
        target_is_empty = not _block_has_texture(lines, props[target])
    if not target_is_empty or source not in props or not _block_has_texture(lines, props[source]):
        return False
    src_start, src_end, _ = props[source]
    block = lines[src_start:src_end]
    block[0] = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(source)}(?=:)", target, block[0], count=1)
    if target in props:
        tgt_start, tgt_end, _ = props[target]
        del lines[tgt_start:tgt_end]
        if tgt_start < src_start:
            src_start -= tgt_end - tgt_start
            src_end -= tgt_end - tgt_start
    lines[src_end:src_end] = block
    return True


def _copy_custom_texture(lines: list[str], source: str, target: str) -> bool:
    if target == "_BaseMap":
        return _clone_texture(lines, source, target)
    props = _properties(lines, "m_TexEnvs")
    if source not in props or target in props and _block_has_texture(lines, props[target]):
        return False
    src_start, src_end, _ = props[source]
    block = lines[src_start:src_end]
    block[0] = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(source)}(?=:)", target, block[0], count=1)
    if target in props:
        tgt_start, tgt_end, _ = props[target]
        del lines[tgt_start:tgt_end]
        if tgt_start < src_start:
            src_start -= tgt_end - tgt_start
            src_end -= tgt_end - tgt_start
    lines[src_end:src_end] = block
    return True


def _is_tmp_font_material(path: Path, text: str) -> bool:
    """Recognize TMP SDF materials whose shader samples `_MainTex` directly."""
    normalized_path = "/".join(path.parts).casefold()
    has_tmp_sdf_fields = all(
        re.search(rf"(?m)^\s*{re.escape(field)}:", text)
        for field in ("_GradientScale", "_TextureWidth", "_TextureHeight")
    )
    return "fonts & materials" in normalized_path or has_tmp_sdf_fields


def _ensure_keyword(lines: list[str], keyword: str, enabled: bool) -> None:
    for index, line in enumerate(lines):
        if line.startswith("  m_ShaderKeywords:"):
            end = index + 1
            while end < len(lines) and lines[end].startswith("    "):
                end += 1
            words = " ".join(lines[index:end]).split(":", 1)[1].split()
            if (keyword in words) == enabled and len(words) == len(set(words)):
                return
            del lines[index+1:end]
            words = [word for word in words if word != keyword]
            if enabled:
                words.append(keyword)
            lines[index] = "  m_ShaderKeywords: " + " ".join(dict.fromkeys(words))
            return


def restore_properties(source, lines, reference, assets, changes, relative, texture_mappings=True):
    """Apply source-owned values while retaining target order and unrelated blocks."""
    original = source.splitlines()
    mappings = {
        "m_TexEnvs": {
            "_BaseMap": ("_BaseColorMap", "_baseColour", "Texture2D_8ED1370B", "_MainTex"),
            "_BumpMap": ("_NormalMap", "_normalMap", "_Normal"),
            "_MetallicGlossMap": ("_MaskMap",),
            "_OcclusionMap": ("_occlusionMap", "_MaskMap"),
            "_EmissionMap": ("_EmissiveColorMap",),
        },
        "m_Floats": {
            "_Surface": ("_SurfaceType",), "_AlphaClip": ("_AlphaCutoffEnable",),
            "_Cutoff": ("_AlphaCutoff",), "_Cull": ("_CullMode",),
            "_BumpScale": ("_NormalScale",), "_Smoothness": ("_Smoothness",),
            "_Metallic": ("_Metallic",), "_ZWrite": ("_ZWrite",),
            "_SrcBlend": ("_SrcBlend",), "_DstBlend": ("_DstBlend",),
        },
        "m_Colors": {"_BaseColor": ("_BaseColor",), "_EmissionColor": ("_EmissiveColor",)},
    }
    for section, mapping in mappings.items():
        if section == "m_TexEnvs" and not texture_mappings:
            continue
        src = _properties(original, section)
        dst = _properties(lines, section)
        if not src or not dst:
            continue
        replacements = []
        style = next(iter(dst.values()))[2]
        prefix = "    - " if style == "list" else "      "
        for target, keys in mapping.items():
            available = [key for key in keys if key in src]
            if not available:
                continue
            key = available[0]
            if section == "m_TexEnvs":
                populated = [k for k in available if _block_has_texture(original, src[k])]
                if not populated:
                    continue
                key = populated[0]
            start, end, _ = src[key]
            block = original[start:end]
            block[0] = prefix + target + ":" + block[0].partition(":")[2]
            if section == "m_TexEnvs":
                resolved = resolve_texture("\n".join(block), reference, assets)
                if resolved is None:
                    changes.pending.append(f"{relative}: unresolved texture {key}")
                    continue
                block = resolved.splitlines()
            if target == "_Cull" and _property_scalar(original, section, "_DoubleSidedEnable") in ("1", "1.0"):
                block[0] = prefix + "_Cull: 0"
            if target in dst:
                first, last, _ = dst[target]
                if section == "m_TexEnvs" and _texture_reference(lines, dst[target]) == _texture_reference(block, (0, len(block), style)):
                    if [v.strip() for v in lines[first+1:last]] == [v.strip() for v in block[1:]]:
                        continue
            else:
                first = last = _section_ranges(lines)[section][1]
            replacements.append((first, last, block))
        for first, last, block in sorted(replacements, reverse=True):
            lines[first:last] = block


COLOR_CHANNELS = re.compile(r"\b([rgb]): ([-+0-9.eE]+)")


def convert_emission(source, lines):
    """Write the exposed HDRP emissive color and enable emission only where it is visible."""
    original = source.splitlines()
    colors = _properties(original, "m_Colors")
    target = _properties(lines, "m_Colors").get("_EmissionColor")
    if "_EmissiveColor" not in colors or not target:
        return
    weight = _property_scalar(original, "m_Floats", "_EmissiveExposureWeight")
    scale = emission_scale(float(weight) if weight is not None else 1.0)
    value = original[colors["_EmissiveColor"][0]].partition(":")[2]
    scaled = COLOR_CHANNELS.sub(lambda match: f"{match[1]}: {float(match[2]) * scale:.6g}", value)
    lines[target[0]] = lines[target[0]].partition(":")[0] + ":" + scaled
    _ensure_keyword(lines, "_EMISSION", any(float(match[1]) > 0 for match in COLOR_CHANNELS.findall(scaled)))


def migrate_material(path, assets, reference, changes):
    original = path.read_text()
    relative = str(path.relative_to(assets))
    clean_material = reference.get("materials", {}).get(re.sub(r"_case\d+(?=\.mat$)", "", relative))
    source_shader_path = source_shader_asset(relative, reference)
    shader = re.search(r"(?m)^  m_Shader: .*guid: ([a-f0-9]{32})", original)
    lit = shader and shader[1] in (LIT, TERRAIN_LIT, *SHADERS.values())
    if not lit and not _is_tmp_font_material(path, original):
        if relative.startswith("Resources/transitions/WellFired"):
            lines = original.splitlines()
            if _rename_property(lines, "m_TexEnvs", "_BaseMap", "_MainTex"):
                changes.write(path, "\n".join(lines) + "\n")
        return None
    if clean_material and lit:
        name = re.search(r"(?m)^  m_Name: (.+)$", clean_material)
        if not name or (name[0] not in original.splitlines() and f"  m_Name: {path.stem}" not in original.splitlines()):
            changes.pending.append(f"{relative}: source name mismatch")
            return None
    elif lit:
        changes.pending.append(f"{relative}: missing source material")
    lines = original.splitlines()
    target_shader_guid = None
    if clean_material and lit:
        target_shader_guid = shader_for(relative, clean_material, reference)
        index = original.count("\n", 0, shader.start())
        lines[index] = lines[index].replace(shader[1], target_shader_guid)
    custom_target = target_shader_guid in SHADERS.values()
    renamed_counts: dict[str, int] = {}
    tmp_font_material = _is_tmp_font_material(path, original)

    # A previous migration pass applied the Lit `_MainTex` -> `_BaseMap` alias
    # to TMP materials. TMP SDF shaders still sample `_MainTex`; restore the
    # original property before applying generic HDRP-to-URP renames.
    if tmp_font_material:
        tex_props = _properties(lines, "m_TexEnvs")
        if "_MainTex" not in tex_props and "_BaseMap" in tex_props:
            if _rename_property(lines, "m_TexEnvs", "_BaseMap", "_MainTex"):
                renamed_counts["_BaseMap->_MainTex"] = 1

    for section, mappings in PROPERTY_RENAMES.items():
        for source, target in mappings.items():
            if tmp_font_material and section == "m_TexEnvs" and source == "_MainTex":
                continue
            if _rename_property(lines, section, source, target):
                renamed_counts[f"{source}->{target}"] = renamed_counts.get(f"{source}->{target}", 0) + 1

    # URP uses _Cull (0=off, 1=front, 2=back). HDRP's double-sided switch
    # must override its cull mode to Off when enabled.
    double_sided = _property_scalar(lines, "m_Floats", "_DoubleSidedEnable")
    if double_sided is not None:
        cull = "0" if double_sided in ("1", "1.0") else None
        if cull is not None:
            _set_float(lines, "_Cull", cull)
        _remove_property(lines, "m_Floats", "_DoubleSidedEnable")
        renamed_counts["_DoubleSidedEnable->_Cull"] = 1

    explicit_texture_bindings: dict[str, str] = {}
    if not custom_target:
        for source, target in CUSTOM_TEXTURE_TARGETS.items():
            if _copy_custom_texture(lines, source, target):
                explicit_texture_bindings[source] = target
    else:
        # Remove only aliases produced by earlier URP/Lit migration passes.
        # The custom shader samples the original graph property directly.
        supported_textures = _custom_shader_texture_bindings(assets).get(target_shader_guid, set())
        for source, target in CUSTOM_TEXTURE_TARGETS.items():
            tex_props = _properties(lines, "m_TexEnvs")
            if source not in supported_textures or source not in tex_props or target not in tex_props:
                continue
            if (_block_has_texture(lines, tex_props[source]) and _block_has_texture(lines, tex_props[target])
                    and _texture_reference(lines, tex_props[source]) == _texture_reference(lines, tex_props[target])):
                _remove_property(lines, "m_TexEnvs", target)

    if not custom_target:
        for source, target in SOURCE_TEXTURE_TARGETS.get(source_shader_path, {}).items():
            if _copy_custom_texture(lines, source, target):
                explicit_texture_bindings[source] = target

    # A previous migration pass used a too-broad one-texture heuristic. Remove
    # those generated copies when the source field names a normal, occlusion,
    # thickness, refraction, or utility texture.
    tex_props = _properties(lines, "m_TexEnvs")
    if "_BaseMap" in tex_props:
        base_ref = _texture_reference(lines, tex_props["_BaseMap"])
        stale_copy = any(
            key in KNOWN_NON_BASE_TEXTURE_KEYS
            and _texture_reference(lines, block) == base_ref
            for key, block in tex_props.items()
            if key != "_BaseMap"
        )
        if stale_copy:
            _remove_property(lines, "m_TexEnvs", "_BaseMap")

    heuristic_base_binding: str | None = None
    tex_props = _properties(lines, "m_TexEnvs")
    if not custom_target and ("_BaseMap" not in tex_props or not _block_has_texture(lines, tex_props["_BaseMap"])):
        candidates = [
            key for key, block in tex_props.items()
            if (
                key not in URP_TEXTURE_KEYS
                and key not in KNOWN_NON_BASE_TEXTURE_KEYS
                and key not in CUSTOM_TEXTURE_TARGETS
                and (key == "Texture2D_8ED1370B" or re.search(r"base.?colou?r|albedo|diffuse", key, re.IGNORECASE))
                and not key.startswith("unity_")
            )
            and _block_has_texture(lines, block)
        ]
        if len(candidates) == 1 and _clone_texture(lines, candidates[0]):
            heuristic_base_binding = candidates[0]

    if clean_material and lit:
        restore_properties(
            clean_material, lines, reference, assets, changes, relative,
            texture_mappings=not custom_target,
        )
    if (clean_material and target_shader_guid == LIT
            and _copy_tree_graph_color(lines, clean_material, source_shader_path, reference, assets)):
        renamed_counts["tree_graph_color_to_base_color"] = 1
    if target_shader_guid == SHADERS.get('TextureLerp'):
        _copy_custom_texture(lines, '_MetallicGlossMap', '_OcclusionMap')
    surface = _property_scalar(lines, "m_Floats", "_Surface")
    alpha_clip = _property_scalar(lines, "m_Floats", "_AlphaClip")
    # These three menu materials override the Tree graph's alpha-clip toggle
    # off despite using the grayscale atlas with transparent cutouts. Keep this
    # narrow correction separate from the graph's authored Color binding.
    if (source_shader_path == TREE_GRAPH_SOURCE
            and path.parent.name.casefold() == "material"
            and path.name.casefold() in {"leafyboiz.mat", "leafyboiz_orange.mat", "leafyboiz 1.mat"}
            and surface in ("0", "0.0")
            and alpha_clip in (None, "0", "0.0", "1", "1.0")):
        tex = _properties(lines, "m_TexEnvs").get("Texture2D_8ED1370B")
        atlas = _texture_reference(lines, tex) if tex else None
        if atlas and "faffeffc9d2f2f34faf8387901d20495" in atlas:
            _set_float(lines, "_AlphaClip", "1")
            alpha_clip = "1"
            renamed_counts["tree_graph_alpha_clip"] = 1
    # HDRP preserves specular on these fully transparent eye lenses by using
    # One/OneMinusSrcAlpha. URP/Lit interprets that as premultiplied alpha and
    # adds their white base color even at alpha zero. Use URP's ordinary alpha
    # blend as an interim fix; HDRP's transparent highlights need a URP port.
    if (path.parent.name.casefold() == "material"
            and path.name.casefold() in {"eye_gloss.mat", "ege_gloss.mat"}
            and surface in ("1", "1.0")
            and _property_scalar(lines, "m_Floats", "_BlendMode") in ("0", "0.0")
            and _property_scalar(lines, "m_Floats", "_Blend") in (None, "0", "0.0")
            and "_ALPHAPREMULTIPLY_ON" not in original
            and _property_scalar(lines, "m_Floats", "_SrcBlend") in ("1", "1.0")
            and _property_scalar(lines, "m_Floats", "_DstBlend") in ("10", "10.0")):
        _set_float(lines, "_SrcBlend", "5")
        renamed_counts["eye_gloss_src_blend_hdrp_to_urp"] = 1
    textures = _properties(lines, "m_TexEnvs")
    bump_map = textures.get("_BumpMap")
    if lit:
        for prop, keyword in (("_MetallicGlossMap", "_METALLICSPECGLOSSMAP"),
                              ("_OcclusionMap", "_OCCLUSIONMAP")):
            _ensure_keyword(lines, keyword, prop in textures and _block_has_texture(lines, textures[prop]))
        if "_EmissionMap" in textures and _block_has_texture(lines, textures["_EmissionMap"]):
            _ensure_keyword(lines, "_EMISSION", True)
    if clean_material and lit:
        convert_emission(clean_material, lines)
    if clean_material and target_shader_guid == SHADERS["Vegetation"]:
        convert_vegetation(clean_material, lines, source_shader_path)
    _ensure_keyword(lines, "_SURFACE_TYPE_TRANSPARENT", surface in ("1", "1.0"))
    _ensure_keyword(lines, "_ALPHATEST_ON", alpha_clip in ("1", "1.0"))
    _ensure_keyword(lines, "_NORMALMAP", bool(bump_map and _block_has_texture(lines, bump_map)))
    if source_shader_path in PREMULTIPLIED_SOURCE_SHADERS:
        _ensure_keyword(lines, "_ALPHAPREMULTIPLY_ON", surface in ("1", "1.0"))
    _ensure_keyword(lines, "_DISABLE_SSR_TRANSPARENT", False)

    # Remove only HDRP fields whose URP equivalents have been handled above.
    removed_legacy = 0
    for prop in HDRP_PROPERTIES_TO_REMOVE:
        if _remove_property(lines, "m_Floats", prop):
            removed_legacy += 1

    new_text = "\n".join(lines) + ("\n" if original.endswith("\n") else "")
    if not changes.write(path, new_text):
        return None
    return {
        "file": str(path),
        "renamed_properties": renamed_counts,
        "explicit_texture_bindings": explicit_texture_bindings,
        "heuristic_base_map_source": heuristic_base_binding,
        "legacy_properties_removed": removed_legacy,
    }


def _set_float(lines: list[str], name: str, value: str) -> None:
    props = _properties(lines, "m_Floats")
    if name in props:
        start, end, _ = props[name]
        first = lines[start]
        lines[start] = re.sub(r"(:\s*).*$", rf"\g<1>{value}", first)
        # A float is a one-line block in Unity material serialization.
        if end > start + 1:
            del lines[start + 1:end]
        return
    ranges = _section_ranges(lines)
    if "m_Floats" not in ranges:
        return
    start, end, indent = ranges["m_Floats"]
    props = _properties(lines, "m_Floats")
    style = next((block[2] for block in props.values()), "list")
    prefix = " " * (indent if style == "list" else indent + 2)
    lines.insert(start, f"{prefix}{'- ' if style == 'list' else ''}{name}: {value}")


def _set_color(lines: list[str], name: str, rgb: tuple[float, float, float]) -> None:
    value = "{r: %.6g, g: %.6g, b: %.6g, a: 0}" % rgb
    props = _properties(lines, "m_Colors")
    if name in props:
        start = props[name][0]
        lines[start] = lines[start].partition(":")[0] + ": " + value
        return
    start, _, indent = _section_ranges(lines)["m_Colors"]
    style = next((block[2] for block in props.values()), "list")
    prefix = " " * indent + "- " if style == "list" else " " * (indent + 2)
    lines.insert(start, f"{prefix}{name}: {value}")


def convert_vegetation(source: str, lines: list[str], source_shader_path: str | None) -> None:
    original = source.splitlines()
    scalar = lambda name: float(_property_scalar(original, "m_Floats", name) or 0)
    _set_color(lines, "_Transmittance", transmittance(scalar("_DiffusionProfileHash"), scalar("_Thickness")))
    _set_float(lines, "_MultiPivot", "1" if MULTI_PIVOT in (source_shader_path or "") else "0")


def _remaining_material_issues(paths: list[Path]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        props = sorted(set(HDRP_PROPERTY_RE.findall(text)))
        if props:
            issues.append({"file": str(path), "legacy_properties": props})
    return issues


def migrate_volume_overrides(assets_dir: Path, changes) -> dict[str, Any]:
    """Convert compatible HDRP post-processing profile assets to URP overrides."""
    mono_dir = assets_dir / "MonoBehaviour"
    migrated: list[dict[str, Any]] = []
    exposure_review: list[dict[str, Any]] = []
    if not mono_dir.is_dir():
        return {
            "converted_volume_overrides": migrated,
            "exposure_review": exposure_review,
        }

    for path in sorted(mono_dir.glob("*.asset")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        script_match = re.search(
            r"(?m)^(\s*m_Script:\s*\{fileID:\s*11500000,\s*guid:\s*)([0-9a-fA-F]{32})(,\s*type:\s*\d+\s*\})$",
            text,
        )
        if not script_match:
            continue
        source_guid = script_match.group(2).lower()
        target_guid = VOLUME_SCRIPT_MIGRATIONS.get(source_guid)
        previously_migrated_exposure = (
            source_guid == URP_COLOR_ADJUSTMENTS_SCRIPT_GUID
            and re.search(r"(?m)^  fixedExposure:\s*$", text) is not None
            and re.search(r"(?m)^  compensation:\s*$", text) is not None
        )
        if previously_migrated_exposure:
            target_guid = URP_COLOR_ADJUSTMENTS_SCRIPT_GUID
        if not target_guid:
            continue

        name_match = re.search(r"(?m)^\s*m_Name:\s*(.*?)\s*$", text)
        component_name = name_match.group(1) if name_match else path.stem
        new_text = text
        details: dict[str, Any] = {"asset": str(path.relative_to(assets_dir)), "name": component_name}

        if source_guid == HDRP_EXPOSURE_SCRIPT_GUID or previously_migrated_exposure:
            new_text, value, issue = convert_exposure_volume(new_text)
            details["urp_post_exposure_ev"] = value
            details["exposure_mapping"] = "adr_0004_reference_exposure"
            if issue:
                exposure_review.append({"asset": details["asset"], "name": component_name, "reason": issue})

        elif source_guid == HDRP_TONEMAPPING_SCRIPT_GUID:
            mode_match = re.search(r"(?ms)^  mode:\s*\n^\s*m_OverrideState:\s*(\d+)\s*\n^\s*m_Value:\s*(-?\d+)", text)
            if mode_match:
                source_mode = int(mode_match.group(2))
                target_mode = min(max(source_mode, 0), 2)
                details["source_mode"] = source_mode
                details["urp_mode"] = target_mode
                new_text = re.sub(
                    r"(?ms)(^  mode:\s*\n^\s*m_OverrideState:\s*\d+\s*\n^\s*m_Value:)\s*-?\d+",
                    rf"\g<1> {target_mode}",
                    new_text,
                    count=1,
                )

        new_text = new_text[:script_match.start(2)] + target_guid + new_text[script_match.end(2):]
        if new_text != text:
            changes.write(path, new_text)
            migrated.append({**details, "source_script_guid": source_guid, "urp_script_guid": target_guid})

    return {
        "converted_volume_overrides": migrated,
        "exposure_review": exposure_review,
    }


@lru_cache(maxsize=4)
def _custom_shader_texture_bindings(assets_dir: Path) -> dict[str, set[str]]:
    """Texture inputs declared and sampled by non-placeholder project shaders."""
    bindings: dict[str, set[str]] = {}
    for meta in assets_dir.rglob("*.shader.meta"):
        shader_path = meta.with_suffix("")
        if not shader_path.is_file():
            continue
        guid_match = urp_reference.GUID.search(meta.read_text(encoding="utf-8", errors="replace"))
        if not guid_match:
            continue
        source = shader_path.read_text(encoding="utf-8", errors="replace")
        if not re.search(r'(?m)^Shader\s+"(?:IAmFish|TextMeshPro)/', source):
            continue
        supported = sampled_properties(source)
        if supported:
            bindings[guid_match[1]] = supported
    return bindings


def _unbound_texture_materials(
    paths: list[Path], assets_dir: Path | None = None
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    custom_bindings = _custom_shader_texture_bindings(assets_dir) if assets_dir else {}
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        lines = text.splitlines()
        props = _properties(lines, "m_TexEnvs")
        shader = re.search(r"(?m)^  m_Shader: .*guid: ([a-f0-9]{32})", text)
        custom_texture_properties = custom_bindings.get(shader[1], set()) if shader else set()
        if "_MainTex" in props and _is_tmp_font_material(path, text):
            atlas = _texture_reference(lines, props["_MainTex"]) or ""
            if not re.search(r"guid:\s*(?!0{32})[0-9a-fA-F]{32}\b", atlas):
                custom_texture_properties = custom_texture_properties - {"_MainTex"}
        bound = set(URP_TEXTURE_KEYS)
        bound.update(CUSTOM_TEXTURE_TARGETS)
        unbound = [
            key for key, block in props.items()
            if key not in bound and not key.startswith("unity_")
            and key not in custom_texture_properties
            and _block_has_texture(lines, block)
        ]
        base_map = props.get("_BaseMap")
        if unbound and (base_map is None or not _block_has_texture(lines, base_map)):
            issues.append({"file": str(path), "nonstandard_texture_properties": sorted(unbound)})
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate Unity project from HDRP to URP.")
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR", DEFAULT_PROJECT_DIR)),
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--reference", type=Path, default=urp_reference.DEFAULT)
    parser.add_argument("--audit-report", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    if not (args.project_dir / "Packages" / "manifest.json").is_file():
        print(f"Unity project manifest not found in {args.project_dir}", file=sys.stderr)
        return 1
    assets_dir = args.project_dir / "Assets"
    if not assets_dir.is_dir():
        print(f"Assets directory not found: {assets_dir}", file=sys.stderr)
        return 1

    if args.report.resolve().is_relative_to(args.project_dir.resolve()):
        parser.error("Store reports outside the Unity project")
    changes = Changes(args.project_dir, args.check)
    reference = urp_reference.load(args.reference) if args.reference.is_file() else {}
    if not reference:
        changes.pending.append("Missing independent HDRP reference")
    manifest_res = migrate_manifest(args.project_dir, changes)
    upgrader_state = seed_urp_material_upgrade_state(args.project_dir, changes)
    guarded = guard_cs_files(assets_dir, changes)
    cameras = migrate_cameras(assets_dir, reference, changes)
    migrate_light_clips(assets_dir, changes)
    migrate_packages(assets_dir, changes)
    transitions(assets_dir, changes)
    bind_pickers(assets_dir, changes)
    migrate_dynamic_fonts(assets_dir, changes)
    install_shaders(assets_dir, changes)
    environment_files = urp_environment.install(assets_dir, changes, reference=reference)
    volume_migration = migrate_volume_overrides(assets_dir, changes)
    materials = sorted(material_files(assets_dir))
    changed_materials = [result for path in materials if (result := migrate_material(path, assets_dir, reference, changes)) is not None]
    remaining_material_issues = _remaining_material_issues(materials)
    unbound_texture_materials = _unbound_texture_materials(materials, assets_dir)
    report = {
        "project_dir": str(args.project_dir),
        "manifest": manifest_res,
        "urp_material_upgrader_state": upgrader_state,
        "volume_overrides": volume_migration,
        "cs_files_guarded": guarded,
        "rule_version": RULE_VERSION,
        "check": args.check,
        "camera_conversion": cameras,
        "environment_files": environment_files,
        "conversion_details": changes.details,
        "changed": sorted(changes.changed),
        "preserved": sorted(changes.preserved),
        "pending": sorted(set(changes.pending)),
        "materials": {
            "scanned": len(materials),
            "modified": len(changed_materials),
            "heuristic_base_map_bindings": [
                entry for entry in changed_materials if entry["heuristic_base_map_source"]
            ],
            "modified_files": changed_materials,
            "remaining_legacy_properties": remaining_material_issues,
            "unbound_nonstandard_textures": unbound_texture_materials,
        },
        "visual_conversion_status": {
            "material_property_conversion": "implemented for compatible serialized URP/Lit material properties",
            "urp_renderer_resources": "configured by Assets/Editor/IamFishUrpSetup.cs during Unity build",
            "scene_lighting": "requires scene-specific calibration and remains under remediation",
            "volume_overrides": "compatible post-processing overrides converted; HDRP sky, fog, and environment systems remain under remediation",
            "hdrp_custom_passes": "requires explicit URP renderer-feature replacements and remains under remediation",
        },
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    write_changed(args.report, json.dumps(report, indent=2) + "\n")
    print(
        f"[migrate_hdrp_to_urp] cs={len(guarded)} changes={len(changes.changed)} pending={len(changes.pending)} "
        f"materials={len(changed_materials)}/{len(materials)} "
        f"legacy_materials={len(remaining_material_issues)} -> {args.report}"
    )
    if args.check and changes.changed:
        return 2
    return 0 if not remaining_material_issues else 2


if __name__ == "__main__":
    raise SystemExit(main())
