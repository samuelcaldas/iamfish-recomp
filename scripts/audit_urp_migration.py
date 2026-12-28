#!/usr/bin/env python3
"""Audit Unity project for remaining HDRP dependencies (Gate URP/EGL).

Purpose:
    Scans generated/unity_project/ for C# HDRP references, HDRP scene/prefab
    components, HDRP shader materials, and Packages/manifest.json pipeline state.
Inputs/Args:
    --project-dir PATH   Unity project root (default: generated/unity_project)
    --report PATH        Output JSON report (default: generated/urp-audit-report.json)
    --strict             Exit non-zero if any HDRP blockers remain
Env Vars:
    IAMFISH_UNITY_PROJECT_DIR  Override default project directory
Output Location:
    generated/urp-audit-report.json
Example Invocation:
    python3 scripts/audit_urp_migration.py --report generated/urp-audit-report.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from migrate_hdrp_to_urp import (
    _unbound_texture_materials, _properties, _block_has_texture,
    VOLUME_SCRIPT_MIGRATIONS,
)
from urp_conversion import LIT, RULE_VERSION
from urp_environment import MAPPING, VOLUMES, HDRP_GUID
from urp_tmp import DYNAMIC, dynamic_binding, external_binding
from urp_camera_masks import audit_main_camera_volume_masks
from urp_reachability import HIGH_PRIORITY_SCENES, serialized_scene_reachability
from audit_urp_eye_gloss import audit as audit_eye_gloss
from audit_urp_menu_vegetation import audit as audit_menu_vegetation
import urp_reference
from urp_texture_bindings import source_shader_asset

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
DEFAULT_REPORT = ROOT / "generated" / "urp-audit-report.json"
URP_COLOR_ADJUSTMENTS_SCRIPT_GUID = "66f335fb1ffd8684294ad653bf1c7564"
TMP_FONT_ASSET_SCRIPT_GUID = "71c1514a6bd24e1e882cebbe1904ce04"

CS_HDRP_RE = re.compile(
    r"\b(UnityEngine\.Rendering\.HighDefinition|HDAdditionalLightData|HDRenderPipelineAsset|HDRenderPipeline)\b"
)
MAT_HDRP_RE = re.compile(r"(HDRP/|HighDefinition)", re.IGNORECASE)
MAT_SHADER_GUID_RE = re.compile(r"m_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})")
YAML_HDRP_RE = re.compile(r"(HDAdditionalCameraData|HDAdditionalLightData|HDRISky|VisualEnvironment|HDShadowSettings)")
HDRP_SCENE_SCRIPT_GUIDS = {
    # HDRP 10.5 HDAdditionalCameraData. The GUID is present on serialized
    # camera components even though Unity YAML stores no readable class name.
    "23c1ce4fb46143f46bc5cb5224c934f6": "HDAdditionalCameraData",
}
MAT_LEGACY_PROPERTY_RE = re.compile(
    r"(?m)^\s*(?:-\s+)?(?:_BaseColorMap|_NormalMap|_MaskMap|_EmissiveColorMap|"
    r"_EmissiveColor|_SurfaceType|_AlphaCutoffEnable|_AlphaCutoff|"
    r"_DoubleSidedEnable|_CullMode):"
)
_ENVIRONMENT_VOLUME_LABELS = {
    "IamFishEnvironment": "VisualEnvironment",
    "IamFishHdri": "HDRI Sky",
    "IamFishGradient": "Gradient Sky",
    "IamFishAtmosphere": "PhysicallyBasedSky",
    "IamFishIndirect": "IndirectLightingController",
    "IamFishShadow": "HDShadowSettings",
    "IamFishReflection": "HDRP Screen Space Reflection",
    "IamFishRefraction": "HDRP Screen Space Refraction",
}
_URP_VOLUME_LABELS = {
    "97c23e3b12dc18c42a140437e53d3951": "HDRP Tonemapping",
    "0b2db86121404754db890f4c8dfe81b2": "HDRP Bloom",
    "5485954d14dfb9a4c8ead8edb0ded5b1": "HDRP LiftGammaGain",
    "70afe9e12c7a7ed47911bb608a23a8ff": "HDRP SplitToning",
    "558a8e2b6826cf840aae193990ba9f2e": "HDRP ShadowsMidtonesHighlights",
    "66f335fb1ffd8684294ad653bf1c7564": "HDRP Exposure",
    "c01700fd266d6914ababb731e09af2eb": "HDRP Depth of Field",
    "899c54efeace73346a0a16faa3afe726": "HDRP Vignette",
}
HDRP_VOLUME_SCRIPT_GUIDS = {
    **{
        source: _ENVIRONMENT_VOLUME_LABELS[name]
        for source, (name, _target, _fields) in VOLUMES.items()
        if name in _ENVIRONMENT_VOLUME_LABELS
    },
    **{
        source: _URP_VOLUME_LABELS[target]
        for source, target in VOLUME_SCRIPT_MIGRATIONS.items()
    },
}
HDRP_VOLUME_SCRIPT_GUIDS[HDRP_GUID] = "HDRP Fog"
EXPECTED_SCENE_NAMES = {
    "Bootstrap", "MainMenuEnvironment", "MapScene", "UIPanels", "DefaultLoadingScreen",
    "Cut_scene_reunion", "GameIntro", "Gold_1_Master", "Gold_2_Master", "Gold_3_Master",
    "Flying_1_Master", "Flying_2_Master", "Flying_3_Master", "Piranha_1_Master",
    "Piranha_2_Master", "Piranha_3_Master", "Puffer_1_Master", "Puffer_2_Master",
    "Puffer_3_Master", "Aquarium_Master", "SpaceShuttle_Master",
}
POTENTIAL_CUSTOM_PASS_SCRIPTS = (
    "PreWaterTransparentFX.cs", "PostWaterTransparentFX.cs", "WaterDepthPrePass.cs",
    "WaterIntersectionMask.cs", "TranslucentShadowManager.cs", "TranslucentShadowRenderer.cs",
    "WaterMaps.cs", "WaterForcesService.cs", "VehicularWaterArbitrary.cs",
)
BUILTIN_SHADER_GUIDS = {
    "0000000000000000f000000000000000",  # Unity built-in default
}


def rg_files(root: Path, *globs: str) -> list[Path]:
    command = ["rg", "--files", "--hidden", "--no-ignore"]
    for pattern in globs:
        command.extend(["-g", pattern])
    command.append(str(root))
    proc = subprocess.run(command, capture_output=True, text=True, check=False)
    if proc.returncode not in (0, 1):
        raise RuntimeError(proc.stderr.strip() or f"Could not enumerate {root}")
    return [Path(line) for line in proc.stdout.splitlines() if line]


def scan_cs_files(assets_dir: Path) -> list[dict]:
    hits = []
    for path in rg_files(assets_dir, "*.cs"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        active_lines: list[str] = []
        active = True
        guard_stack: list[tuple[bool, bool] | None] = []
        for line in text.splitlines():
            directive = re.match(r"^\s*#(if|elif|else|endif)\b(.*)$", line)
            if directive:
                kind, expression = directive.group(1), directive.group(2).strip()
                if kind == "if":
                    if "UNITY_PIPELINE_HDRP" in expression:
                        is_hdrp_branch = not expression.startswith("!")
                        guard_stack.append((active, is_hdrp_branch))
                        active = active and not is_hdrp_branch
                    else:
                        guard_stack.append(None)
                elif kind == "elif" and guard_stack and guard_stack[-1] is not None:
                    parent, _ = guard_stack[-1]
                    is_hdrp_branch = "UNITY_PIPELINE_HDRP" in expression and not expression.startswith("!")
                    guard_stack[-1] = (parent, is_hdrp_branch)
                    active = parent and not is_hdrp_branch
                elif kind == "else" and guard_stack and guard_stack[-1] is not None:
                    parent, current_branch_is_hdrp = guard_stack[-1]
                    active = parent and current_branch_is_hdrp
                elif kind == "endif" and guard_stack:
                    frame = guard_stack.pop()
                    if frame is not None:
                        active = frame[0]
                continue
            if active:
                active_lines.append(line)
        matches = sorted(set(CS_HDRP_RE.findall("\n".join(active_lines))))
        if matches:
            hits.append({"file": str(path.relative_to(assets_dir)), "symbols": matches})
    return hits


def scan_yaml_files(assets_dir: Path) -> list[dict]:
    hits = []
    # Volume override assets are audited separately by scan_volume_profiles().
    # Scanning MonoBehaviour/*.asset here counted those same HDRP overrides a
    # second time, inflating the Gate URP/EGL blocker total.
    for root, globs in ((assets_dir, ("*.unity", "*.prefab")),):
        if not root.is_dir():
            continue
        command = ["rg", "-l", "--hidden", "--no-ignore"]
        for pattern in globs:
            command.extend(["-g", pattern])
        search_pattern = "|".join(
            [YAML_HDRP_RE.pattern, *(re.escape(guid) for guid in HDRP_SCENE_SCRIPT_GUIDS)]
        )
        command.extend(["-e", search_pattern, str(root)])
        proc = subprocess.run(command, capture_output=True, text=True, check=False)
        if proc.returncode not in (0, 1):
            raise RuntimeError(proc.stderr.strip() or f"Could not scan HDRP YAML under {root}")
        for raw_path in proc.stdout.splitlines():
            path = Path(raw_path)
            text = path.read_text(encoding="utf-8", errors="ignore")
            matches = set()
            script_guids = re.findall(
                r"m_Script:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})",
                text,
            )
            matches.update(
                HDRP_SCENE_SCRIPT_GUIDS[guid.lower()]
                for guid in script_guids
                if guid.lower() in HDRP_SCENE_SCRIPT_GUIDS
            )
            matches = sorted(matches)
            if matches:
                hits.append({"file": str(path.relative_to(assets_dir)), "components": matches})
    return hits


def collect_shader_asset_index(project_dir: Path) -> dict[str, dict[str, object]]:
    shaders: dict[str, dict[str, object]] = {}
    search_roots = [project_dir / "Assets"]
    pkg_cache = project_dir / "Library" / "PackageCache"
    if pkg_cache.is_dir():
        for pkg in pkg_cache.iterdir():
            if pkg.is_dir() and "high-definition" not in pkg.name.lower():
                search_roots.append(pkg)
    guid_re = re.compile(r"^guid:\s*([0-9a-fA-F]{32})", re.MULTILINE)
    for root in search_roots:
        for meta in rg_files(root, "*.shader.meta", "*.shadergraph.meta", "*.shadersubgraph.meta"):
            m = guid_re.search(meta.read_text(encoding="utf-8", errors="ignore"))
            if m:
                shader_path = meta.with_suffix("")
                shader_text = (
                    shader_path.read_text(encoding="utf-8", errors="ignore")
                    if shader_path.is_file()
                    else ""
                )
                shaders[m.group(1).lower()] = {
                    "file": str(shader_path.relative_to(project_dir)),
                    "is_placeholder": "DummyShaderTextExporter" in shader_text,
                }
    return shaders


def scan_materials(assets_dir: Path, valid_shader_guids: set[str]) -> list[str]:
    hits = []
    for path in rg_files(assets_dir, "*.mat"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if MAT_HDRP_RE.search(text):
            hits.append(str(path.relative_to(assets_dir)))
            continue
        m = MAT_SHADER_GUID_RE.search(text)
        if m and m.group(1).lower() not in valid_shader_guids:
            hits.append(str(path.relative_to(assets_dir)))
            continue
        if MAT_LEGACY_PROPERTY_RE.search(text):
            hits.append(str(path.relative_to(assets_dir)))
    return hits


def scan_placeholder_shader_materials(
    assets_dir: Path,
    shader_asset_index: dict[str, dict[str, object]],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Find materials that reference AssetRipper's opaque-white shader stubs."""
    placeholder_assets = [
        {"guid": guid, "file": str(info["file"])}
        for guid, info in shader_asset_index.items()
        if info.get("is_placeholder")
    ]
    placeholder_guids = {item["guid"]: item["file"] for item in placeholder_assets}
    materials: list[dict[str, str]] = []
    shader_re = re.compile(r"m_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})")
    for path in rg_files(assets_dir, "*.mat"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        match = shader_re.search(text)
        if not match:
            continue
        shader_guid = match.group(1).lower()
        shader_file = placeholder_guids.get(shader_guid)
        if shader_file:
            materials.append(
                {
                    "material": str(path.relative_to(assets_dir)),
                    "shader": shader_file,
                    "shader_guid": shader_guid,
                }
            )
    return placeholder_assets, materials


def check_manifest(project_dir: Path) -> dict:
    manifest_path = project_dir / "Packages" / "manifest.json"
    if not manifest_path.is_file():
        return {"has_hdrp": False, "has_urp": False, "error": "manifest.json missing"}
    deps = json.loads(manifest_path.read_text(encoding="utf-8")).get("dependencies", {})
    return {
        "has_hdrp": "com.unity.render-pipelines.high-definition" in deps,
        "has_urp": "com.unity.render-pipelines.universal" in deps,
    }


def asset_guid_index(root: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    for meta in rg_files(root, "*.meta"):
        text = meta.read_text(encoding="utf-8", errors="ignore")
        match = re.search(r"^guid:\s*([0-9a-fA-F]{32})\s*$", text, re.MULTILINE)
        if match:
            index[match.group(1).lower()] = meta.with_suffix("")
    return index


def scan_volume_profiles(project_dir: Path) -> dict:
    assets_dir = project_dir / "Assets"
    mono_dir = assets_dir / "MonoBehaviour"
    guid_to_asset = asset_guid_index(mono_dir) if mono_dir.is_dir() else {}
    profiles_by_guid: dict[str, dict] = {}
    missing_profiles: list[dict] = []
    for scene in rg_files(assets_dir / "Scenes", "*.unity"):
        text = scene.read_text(encoding="utf-8", errors="ignore")
        for match in re.finditer(
            r"(?:m_Profile|sharedProfile):\s*\{fileID:\s*(?!0\b)\d+,\s*guid:\s*([0-9a-fA-F]{32})",
            text,
        ):
            guid = match.group(1).lower()
            profile_path = guid_to_asset.get(guid)
            if profile_path is None or not profile_path.is_file():
                missing_profiles.append({"scene": str(scene.relative_to(assets_dir)), "guid": guid})
                continue
            record = profiles_by_guid.setdefault(
                guid,
                {"profile": str(profile_path.relative_to(assets_dir)), "scenes": set(), "components": []},
            )
            record["scenes"].add(str(scene.relative_to(assets_dir)))

    unsupported: list[dict] = []
    missing_components: list[dict] = []
    for profile_guid, record in profiles_by_guid.items():
        profile_path = assets_dir / record["profile"]
        profile_text = profile_path.read_text(encoding="utf-8", errors="ignore")
        component_guids = re.findall(
            r"\{fileID:\s*11400000,\s*guid:\s*([0-9a-fA-F]{32}),\s*type:\s*2\}",
            profile_text,
        )
        for component_guid in component_guids:
            component_path = guid_to_asset.get(component_guid.lower())
            if component_path is None or not component_path.is_file():
                missing_components.append(
                    {"profile": record["profile"], "component_guid": component_guid.lower()}
                )
                continue
            component_text = component_path.read_text(encoding="utf-8", errors="ignore")
            script_match = re.search(
                r"m_Script:\s*\{fileID:\s*-?\d+,\s*guid:\s*([0-9a-fA-F]{32})",
                component_text,
            )
            if not script_match:
                continue
            script_guid = script_match.group(1).lower()
            original_guid = next((src for src, dst in MAPPING.items() if dst == script_guid), script_guid)
            type_name = HDRP_VOLUME_SCRIPT_GUIDS.get(original_guid)
            name_match = re.search(r"^\s*m_Name:\s*(.*?)\s*$", component_text, re.MULTILINE)
            component_name = name_match.group(1) if name_match else component_path.stem
            component_record = {
                "name": component_name,
                "type": type_name or component_path.stem,
                "script_guid": script_guid,
                "mapped_unverified": original_guid != script_guid,
                "asset": str(component_path.relative_to(assets_dir)),
            }
            record["components"].append(component_record)
            if type_name:
                unsupported.append(
                    {
                        "profile": record["profile"],
                        "scenes": sorted(record["scenes"]),
                        **component_record,
                    }
                )
    profiles = [
        {**record, "scenes": sorted(record["scenes"])}
        for record in sorted(profiles_by_guid.values(), key=lambda item: item["profile"])
    ]
    return {
        "profiles_referenced": len(profiles),
        "profiles": profiles,
        "missing_profiles": missing_profiles,
        "missing_components": missing_components,
        "unsupported_hdrp_components": unsupported,
    }


def audit_exposure_migration(assets_dir: Path) -> dict:
    """Ensure migrated HDRP exposure values do not drive URP postExposure blindly."""
    mono_dir = assets_dir / "MonoBehaviour"
    migrated: list[dict] = []
    non_neutral: list[dict] = []
    if not mono_dir.is_dir():
        return {
            "migrated_hdrp_exposure_count": 0,
            "manual_calibration_required_count": 0,
            "non_neutral_exposure_count": 0,
            "non_neutral_exposure_assets": [],
        }

    for path in rg_files(mono_dir, "*.asset"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        script = re.search(
            r"m_Script:\s*\{fileID:\s*-?\d+,\s*guid:\s*([0-9a-fA-F]{32})",
            text,
        )
        if (
            not script
            or script.group(1).lower() != URP_COLOR_ADJUSTMENTS_SCRIPT_GUID
            or not re.search(r"(?m)^  fixedExposure:\s*$", text)
            or not re.search(r"(?m)^  compensation:\s*$", text)
        ):
            continue

        post = re.search(
            r"(?ms)^  postExposure:\s*\n^\s*m_OverrideState:\s*(\d+)\s*\n^\s*m_Value:\s*(-?[0-9.]+)",
            text,
        )
        active = bool(post and post.group(1) == "1")
        value = float(post.group(2)) if post else None
        record = {
            "asset": str(path.relative_to(assets_dir)),
            "post_exposure_override_active": active,
            "post_exposure_ev": value,
            "manual_calibration_required": True,
        }
        migrated.append(record)
        if active and value is not None and abs(value) > 1e-4:
            non_neutral.append(record)

    return {
        "migrated_hdrp_exposure_count": len(migrated),
        "manual_calibration_required_count": len(migrated),
        "non_neutral_exposure_count": len(non_neutral),
        "non_neutral_exposure_assets": non_neutral,
    }


def check_urp_renderer(project_dir: Path) -> dict:
    settings_dir = project_dir / "Assets" / "Settings"
    pipeline_path = settings_dir / "URP_PipelineAsset.asset"
    renderer_path = settings_dir / "URP_ForwardRenderer.asset"
    graphics_path = project_dir / "ProjectSettings" / "GraphicsSettings.asset"
    quality_path = project_dir / "ProjectSettings" / "QualitySettings.asset"
    result = {
        "pipeline_asset_exists": pipeline_path.is_file(),
        "renderer_asset_exists": renderer_path.is_file(),
        "graphics_selects_pipeline": False,
        "quality_selects_pipeline": False,
        "renderer_referenced_by_pipeline": False,
        "post_process_data_assigned": False,
        "renderer_shaders_assigned": False,
        "depth_texture_enabled": False,
        "opaque_texture_enabled": False,
    }
    if not pipeline_path.is_file() or not renderer_path.is_file():
        return result
    pipeline = pipeline_path.read_text(encoding="utf-8", errors="ignore")
    renderer = renderer_path.read_text(encoding="utf-8", errors="ignore")
    pipeline_meta = pipeline_path.with_suffix(pipeline_path.suffix + ".meta")
    renderer_meta = renderer_path.with_suffix(renderer_path.suffix + ".meta")
    pipeline_guid = re.search(r"^guid:\s*([0-9a-fA-F]{32})", pipeline_meta.read_text(errors="ignore"), re.MULTILINE) if pipeline_meta.exists() else None
    renderer_guid = re.search(r"^guid:\s*([0-9a-fA-F]{32})", renderer_meta.read_text(errors="ignore"), re.MULTILINE) if renderer_meta.exists() else None
    graphics = graphics_path.read_text(encoding="utf-8", errors="ignore") if graphics_path.is_file() else ""
    quality = quality_path.read_text(encoding="utf-8", errors="ignore") if quality_path.is_file() else ""
    result["graphics_selects_pipeline"] = bool(
        pipeline_guid and re.search(rf"m_CustomRenderPipeline:.*guid:\s*{pipeline_guid.group(1)}", graphics)
    )
    result["quality_selects_pipeline"] = bool(
        pipeline_guid and re.search(rf"customRenderPipeline:.*guid:\s*{pipeline_guid.group(1)}", quality)
    )
    result["renderer_referenced_by_pipeline"] = bool(
        renderer_guid and re.search(rf"guid:\s*{renderer_guid.group(1)}", pipeline)
    )
    result["post_process_data_assigned"] = bool(
        re.search(r"postProcessData:\s*\{fileID:\s*11400000,\s*guid:\s*(?!0{32})[0-9a-fA-F]{32}", renderer)
    )
    required_shader_fields = (
        "blitPS", "copyDepthPS", "screenSpaceShadowPS", "samplingPS",
        "stencilDeferredPS", "fallbackErrorPS", "materialErrorPS",
    )
    result["renderer_shaders_assigned"] = all(
        re.search(
            rf"^\s*{field}:\s*\{{fileID:\s*4800000,\s*guid:\s*(?!0{{32}})[0-9a-fA-F]{{32}}",
            renderer,
            re.MULTILINE,
        )
        for field in required_shader_fields
    )
    result["depth_texture_enabled"] = bool(re.search(r"m_RequireDepthTexture:\s*1\b", pipeline))
    result["opaque_texture_enabled"] = bool(re.search(r"m_RequireOpaqueTexture:\s*1\b", pipeline))
    result["passed"] = all(value for key, value in result.items() if key not in {"pipeline_asset_exists", "renderer_asset_exists"})
    return result


def scene_coverage(assets_dir: Path) -> dict:
    scenes = rg_files(assets_dir / "Scenes", "*.unity")
    names = {path.stem for path in scenes}
    return {
        "scene_count": len(scenes),
        "expected_scene_count": len(EXPECTED_SCENE_NAMES),
        "missing_scene_names": sorted(EXPECTED_SCENE_NAMES - names),
        "extra_scene_names": sorted(names - EXPECTED_SCENE_NAMES),
        "passed": EXPECTED_SCENE_NAMES.issubset(names),
    }


def build_scene_inventory(assets_dir: Path) -> list[dict]:
    inventory: list[dict] = []
    volume_script_guid = "441482e8936e35048a1dffac814e3ef8"
    profile_re = re.compile(
        r"(?m)^\s*(m_Profile|sharedProfile):\s*\{fileID:\s*(\d+),\s*guid:\s*([0-9a-fA-F]{32})"
    )
    for path in rg_files(assets_dir / "Scenes", "*.unity"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        profiles = [
            {
                "field": match.group(1),
                "file_id": int(match.group(2)),
                "guid": match.group(3).lower(),
            }
            for match in profile_re.finditer(text)
            if int(match.group(2)) != 0
        ]
        camera_blocks = re.findall(
            r"(?ms)^--- !u!20 &-?\d+\nCamera:\n(?P<body>.*?)(?=^--- !u!|\Z)", text
        )
        light_blocks = re.findall(
            r"(?ms)^--- !u!108 &-?\d+\nLight:\n(?P<body>.*?)(?=^--- !u!|\Z)", text
        )
        light_intensities: list[float] = []
        for block in light_blocks:
            match = re.search(r"^\s*m_Intensity:\s*([-+0-9.eE]+)", block, re.MULTILINE)
            if match:
                try:
                    light_intensities.append(float(match.group(1)))
                except ValueError:
                    pass
        camera_clear_modes = [
            int(value) for value in re.findall(r"^\s*m_ClearFlags:\s*(\d+)", text, re.MULTILINE)
        ]
        volume_component_count = len(
            re.findall(rf"m_Script:\s*\{{fileID:\s*11500000,\s*guid:\s*{volume_script_guid}", text)
        )
        inventory.append(
            {
                "scene": str(path.relative_to(assets_dir)),
                "camera_count": len(camera_blocks),
                "camera_clear_modes": sorted(set(camera_clear_modes)),
                "mesh_renderer_count": len(re.findall(r"(?m)^MeshRenderer:", text)),
                "skinned_mesh_renderer_count": len(re.findall(r"(?m)^SkinnedMeshRenderer:", text)),
                "light_count": len(light_blocks),
                "light_intensity_min": min(light_intensities) if light_intensities else None,
                "light_intensity_max": max(light_intensities) if light_intensities else None,
                "volume_component_count": volume_component_count,
                "shared_profile_reference_count": sum(p["field"] == "sharedProfile" for p in profiles),
                "legacy_profile_reference_count": sum(p["field"] == "m_Profile" for p in profiles),
                "volume_profiles": profiles,
                "skybox_material_assigned": bool(
                    re.search(r"m_SkyboxMaterial:\s*\{fileID:\s*(?!0\b)\d+", text)
                ),
                "built_in_fog_enabled": bool(re.search(r"^\s*m_Fog:\s*1\b", text, re.MULTILINE)),
            }
        )
    return inventory


def scan_unbound_material_textures(assets_dir: Path) -> list[dict]:
    return [{"file": str(Path(row["file"]).relative_to(assets_dir)),
             "texture_properties": row["nonstandard_texture_properties"]}
            for row in _unbound_texture_materials(sorted(rg_files(assets_dir, "*.mat")), assets_dir)]


def scan_texture_consumers(assets, shader_index, reference=None):
    """Only count bindings with known shader support and enabled variants."""
    from urp_texture_bindings import missing_slots, supported_slots

    issues = []
    for path in sorted(rg_files(assets, "*.mat")):
        text = path.read_text()
        shader = MAT_SHADER_GUID_RE.search(text)
        if not shader:
            continue
        lines = text.splitlines()
        props = _properties(lines, "m_TexEnvs")
        populated = {k: v for k, v in props.items() if _block_has_texture(lines, v) and not k.startswith("unity_")}
        if not populated:
            continue
        guid = shader[1].lower()
        supported = supported_slots(assets.parent, shader_index, guid, text)
        relative = str(path.relative_to(assets))
        missing = missing_slots(
            guid, lines, populated, supported,
            source_shader_asset(relative, reference),
        )
        if missing:
            issues.append({"file": relative, "unverified": missing})
    return issues


def pass_evidence(assets, candidates):
    renderer = assets / "Settings/URP_ForwardRenderer.asset"
    yaml = renderer.read_text() if renderer.exists() else ""
    refs = re.search(r"(?m)^  m_RendererFeatures: *\n((?:  - .*\n)+)", yaml)
    ids = re.findall(r"fileID: (-?\d+)", refs[1]) if refs else []
    rows = []
    for file in candidates:
        path = assets / "Scripts/Assembly-CSharp" / file
        source = path.read_text() if path.exists() else ""
        kind = re.search(r"class \w+ : ([^\n]+)", source)
        resources = sorted(set(re.findall(r'(?:PropertyToID|SetGlobal(?:Texture|Vector|Float))\("([^"]+)"', source)))
        produced = sorted(set(re.findall(r'SetGlobal(?:Texture|Vector|Float)\("([^"]+)"', source)))
        execution_order = bool(re.search(r'renderPassEvent|EnqueuePass', source))
        # A renderer feature (e.g. experimental fog) cannot certify any game pass.
        rows.append(dict(
            script=file,
            source_type=kind[1] if kind else "missing",
            source_guarded="#if UNITY_PIPELINE_HDRP" in source,
            required_resources=sorted(set(re.findall(r'PropertyToID\("([^"]+)"', source))),
            declared_resources=resources,
            produced_resources=produced,
            activation=False,
            execution_order=execution_order,
            consumers=[],
            unverified=["activation", "resources", "execution_order", "consumers"],
        ))
    return ids, rows


def audit_player(player_dir, log):
    managed = player_dir / "IAmFish_Data/Managed"
    hdrp = sorted(p.name for p in managed.glob("Unity.RenderPipelines.HighDefinition*.dll"))
    urp = managed / "Unity.RenderPipelines.Universal.Runtime.dll"
    pipeline = None
    if log.is_file() and urp.is_file() and log.stat().st_mtime_ns >= urp.stat().st_mtime_ns:
        match = re.search(r"(?m)^\[SmokeTest\] GRAPHICS .* rp=(\S+)", log.read_text(errors="replace"))
        if match:
            pipeline = match[1]
    return {"managed": str(managed), "hdrp_assemblies": hdrp, "urp_assembly": urp.exists(),
            "observed_pipeline": pipeline,
            "passed": not hdrp and urp.exists() and pipeline == "UniversalRenderPipelineAsset"}


def audit_environment_feature(assets, ids):
    path = assets / "Settings/URP_ForwardRenderer.asset"
    docs = path.read_text().split("\n--- !u!") if path.exists() else []
    findings = []
    for doc in docs:
        if not doc.startswith("114 &") or "guid: ac15f3179b7c4b208c2eea9cd1b90132" not in doc:
            continue
        key = doc[5:].partition("\n")[0]
        findings.append({"id": key, "registered_once": ids.count(key) == 1, "active": "  m_Active: 1" in doc,
                         "shader": "shader: {fileID: 4800000, guid: ac15f3179b7c4b208c2eea9cd1b90133" in doc})
    folder = assets / "IamFish/ExperimentalFog"
    feature = folder / "IamFishHeightFogFeature.cs"
    code = feature.read_text() if feature.exists() else ""
    resources = (folder / "IamFishHeightFog.shader").exists() and all(term in code for term in (
        "RenderPassEvent.BeforeRenderingOpaques", "RenderPassEvent.BeforeRenderingTransparents",
        "ScriptableRenderPassInput.Depth", "renderer.EnqueuePass(lighting)", "renderer.EnqueuePass(pass)"))
    return {"components": findings, "resources_and_order": resources,
            "passed": len(findings) == 1 and all(findings[0].values()) and resources}


def baseline_evidence(unbound, volumes, placeholders, passes, consumers,
                      baseline_path: Path | None = None, repo_root: Path = ROOT):
    """Evaluate stable baseline IDs and any evidence-backed resolutions.

    A live finding remains blocked while the scanner detects it, unless the
    ledger documents that exact record as not applicable. A fixed record must
    disappear from the live scan. Both resolutions require durable evidence
    stored under docs/ in the repository.
    """
    path = baseline_path or repo_root / "docs/specs/hdrp-urp-visual-remediation/baseline.json"
    ledger = json.loads(path.read_text(encoding="utf-8"))
    categories = {key: value for key, value in ledger.items() if key != "resolutions"}
    current = {"material": {row["file"] for row in unbound + consumers},
               "volume": {row["profile"] + "#" + row["asset"] for row in volumes},
               "shader": {row["material"] for row in placeholders}, "pass": set(passes)}
    known_ids = {
        category + ":" + key
        for category, keys in categories.items()
        for key in keys
        if category in current
    }


    def evidence_paths_are_valid(record_id, resolution):
        paths = resolution.get("evidence")
        if isinstance(paths, str):
            paths = [paths]
        if not isinstance(paths, list) or not paths:
            return False
        records = []
        for item in paths:
            if not isinstance(item, str) or not item.strip():
                return False
            relative = Path(item)
            if relative.is_absolute() or ".." in relative.parts:
                return False
            candidate = (repo_root / relative).resolve()
            try:
                candidate.relative_to((repo_root / "docs").resolve())
            except ValueError:
                return False
            if not candidate.is_file():
                return False
            try:
                document = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                return False
            record = document.get(record_id) if isinstance(document, dict) else None
            if isinstance(record, dict):
                records.append(record)
        if not records:
            return False

        def digest(value):
            return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-fA-F]{64}", value))

        for record in records:
            if record.get("review") != "pass" or not digest(record.get("asset_sha256")):
                continue
            if not digest(record.get("player_sha256")) or not digest(record.get("frame_sha256")):
                continue
            if not isinstance(record.get("rule_version"), int) or not record.get("scenes"):
                continue
            if resolution.get("status") == "fixed":
                return True
            if resolution.get("status") != "not_applicable":
                continue
            if not isinstance(record.get("scan_command"), str) or not digest(record.get("scan_sha256")):
                continue
            if all(record.get(name) == [] for name in ("serialized_consumers", "code_consumers", "player_consumers")):
                return True
        return False

    raw_resolutions = ledger.get("resolutions", {})
    if not isinstance(raw_resolutions, dict):
        raw_resolutions = {}
        resolution_issues = [{"id": "resolutions", "reason": "ledger must be an object"}]
    else:
        resolution_issues = []
    valid_resolutions = {}
    for record_id, resolution in raw_resolutions.items():
        if record_id not in known_ids:
            resolution_issues.append({"id": record_id, "reason": "unknown baseline ID"})
            continue
        if not isinstance(resolution, dict):
            resolution_issues.append({"id": record_id, "reason": "resolution must be an object"})
            continue
        state = resolution.get("status")
        if state not in ("fixed", "not_applicable"):
            resolution_issues.append({"id": record_id, "reason": "status must be fixed or not_applicable"})
            continue
        if not isinstance(resolution.get("reason"), str) or not resolution["reason"].strip():
            resolution_issues.append({"id": record_id, "reason": "resolution reason is required"})
            continue
        if not evidence_paths_are_valid(record_id, resolution):
            resolution_issues.append({"id": record_id, "reason": "evidence must reference existing repository docs"})
            continue
        valid_resolutions[record_id] = resolution

    rows = []
    for category, keys in categories.items():
        if category not in current or not isinstance(keys, list):
            resolution_issues.append({"id": category, "reason": "baseline category must be a known list"})
            continue
        for key in keys:
            record_id = category + ":" + key
            detected = key in current[category]
            resolution = valid_resolutions.get(record_id)
            state = resolution.get("status") if resolution else None
            if detected and state == "not_applicable":
                status, reason = "resolved", "evidenced_not_applicable"
            elif detected:
                status, reason = "blocked", "detected_after_resolution" if state == "fixed" else "detected"
            elif resolution:
                status, reason = "resolved", "verified_resolution"
            else:
                status, reason = "blocked", "requires player evidence"
            if status == "resolved":
                priority = "closed"
                priority_basis = "evidence-backed resolution"
            elif reason == "requires player evidence":
                priority = "P5"
                priority_basis = "player evidence is required to close a disappeared baseline record"
            else:
                priority = {"volume": "P2", "material": "P3", "shader": "P4", "pass": "P4"}[category]
                priority_basis = {
                    "volume": "environment conversion work order; review MainMenu and Puffer 1 first",
                    "material": "423-file texture/material queue; rank by scene use and shared consumers",
                    "shader": "placeholder material reachability triage",
                    "pass": "custom rendering pass implementation and evidence triage",
                }[category]
            row = {
                "id": record_id,
                "status": status,
                "evidence_state": status,
                "priority": priority,
                "priority_basis": priority_basis,
                "reason": reason,
            }
            if resolution:
                row["resolution"] = state
                row["evidence"] = resolution["evidence"]
            rows.append(row)

    return {
        "rows": rows,
        "valid_resolutions": valid_resolutions,
        "not_applicable_ids": {
            record_id for record_id, resolution in valid_resolutions.items()
            if resolution["status"] == "not_applicable"
        },
        "resolution_issues": resolution_issues,
    }


def enrich_baseline_rows(rows, assets_dir, scene_usage, volumes, placeholders,
                         pass_rows, unbound, consumers):
    """Attach source identity, scene use, runtime reachability, and fine priority."""
    volume_by_id = {row["profile"] + "#" + row["asset"]: row for row in volumes}
    placeholder_by_id = {row["material"]: row for row in placeholders}
    pass_by_id = {row["script"]: row for row in pass_rows}
    unbound_by_file = {row["file"]: row["texture_properties"] for row in unbound}
    consumer_by_file = {row["file"]: row["unverified"] for row in consumers}

    def source_file_id(relative):
        path = assets_dir / relative
        if not path.is_file():
            return None
        match = re.search(r"(?m)^--- !u!\d+ &(-?\d+)$", path.read_text(encoding="utf-8", errors="ignore"))
        return match.group(1) if match else None

    for record in rows:
        category, key = record["id"].split(":", 1)
        if category == "volume":
            detail = volume_by_id.get(key, {})
            scenes = sorted(detail.get("scenes", []))
            record.update({
                "source_guid": detail.get("script_guid"),
                "source_file_id": source_file_id(detail.get("asset", "")),
                "source_asset": detail.get("asset"),
                "volume_type": detail.get("type"),
                "affected_scenes": scenes,
                "shared_consumer_count": len(scenes),
                "runtime_reachability": "serialized_scene" if scenes else "unverified",
            })
            if record["status"] == "blocked" and record["reason"] != "requires player evidence":
                record["priority_detail"] = (
                    "P2.1" if set(scenes) & HIGH_PRIORITY_SCENES
                    else "P2.2" if len(scenes) > 1
                    else "P2.3"
                )
                record["priority_basis"] = (
                    "Volume record is referenced by " + ", ".join(scenes)
                    if scenes else "Volume record has no serialized scene reference"
                )
            continue

        asset_path = key
        if category == "pass":
            asset_path = "Scripts/Assembly-CSharp/" + key
        usage = scene_usage.get(asset_path, {})
        scenes = usage.get("affected_scenes", [])
        record.update({
            "source_guid": usage.get("source_guid"),
            "source_file_id": source_file_id(asset_path),
            "affected_scenes": scenes,
            "shared_consumer_count": usage.get("shared_consumer_count", 0),
            "runtime_reachability": usage.get("runtime_reachability", "unverified"),
        })

        if category == "material":
            record["texture_properties"] = unbound_by_file.get(key, [])
            record["shader_consumer_properties"] = consumer_by_file.get(key, [])
            if record["status"] == "blocked":
                record["priority_detail"] = usage.get("priority_detail", "P3.5")
                usage_basis = usage.get("priority_basis", "scene use unavailable")
                record["priority_basis"] = (
                    "player evidence remains required; " + usage_basis
                    if record["reason"] == "requires player evidence"
                    else usage_basis
                )
        elif category == "shader":
            detail = placeholder_by_id.get(key, {})
            record["shader_path"] = detail.get("shader")
            record["shader_guid"] = detail.get("shader_guid")
            if record["status"] == "blocked":
                high_priority = set(scenes) & HIGH_PRIORITY_SCENES
                record["priority_detail"] = "P4.1" if high_priority else "P4.2" if scenes else "P4.3"
                usage_basis = (
                    "placeholder material has serialized scene consumers: " + ", ".join(scenes)
                    if scenes else "placeholder material has no serialized scene consumer; verify Resources/code use"
                )
                record["priority_basis"] = (
                    "player evidence remains required; " + usage_basis
                    if record["reason"] == "requires player evidence"
                    else usage_basis
                )
        elif category == "pass":
            detail = pass_by_id.get(key, {})
            record["source_type"] = detail.get("source_type")
            record["source_guarded"] = detail.get("source_guarded")
            record["required_resources"] = detail.get("required_resources", [])
            if record["status"] == "blocked":
                high_priority = set(scenes) & HIGH_PRIORITY_SCENES
                record["priority_detail"] = "P4.1" if high_priority else "P4.2" if scenes else "P4.4"
                usage_basis = (
                    "candidate script is serialized in: " + ", ".join(scenes)
                    if scenes else "candidate pass has no serialized scene consumer; inspect code and runtime registration"
                )
                record["priority_basis"] = (
                    "player evidence remains required; " + usage_basis
                    if record["reason"] == "requires player evidence"
                    else usage_basis
                )
    return rows


PRIORITY_ORDER = {
    "P2.1": 1, "P2.2": 2, "P2.3": 3,
    "P3.1": 4, "P3.2": 5, "P3.3": 6, "P3.4": 7, "P3.5": 8,
    "P4.1": 9, "P4.2": 10, "P4.3": 11, "P4.4": 12, "P5": 13,
}


def prioritized_blocker_queue(rows):
    """Return open baseline records in execution order, breaking ties by sharing."""
    open_rows = [row for row in rows if row.get("status") == "blocked"]
    open_rows.sort(key=lambda row: (
        PRIORITY_ORDER.get(row.get("priority_detail", row.get("priority", "P5")), 99),
        -row.get("shared_consumer_count", 0),
        row["id"],
    ))
    return [
        {
            "id": row["id"],
            "priority_detail": row.get("priority_detail", row.get("priority", "P5")),
            "priority_basis": row.get("priority_basis", ""),
            "shared_consumer_count": row.get("shared_consumer_count", 0),
        }
        for row in open_rows
    ]


def scan_tmp_font_material_bindings(assets_dir: Path) -> list[dict]:
    """Ensure TMP SDF materials retain the `_MainTex` property their shaders sample."""
    issues: list[dict] = []
    material_roots = (
        assets_dir / "Resources" / "fonts & materials",
        assets_dir / "TextMesh Pro" / "Resources" / "Fonts & Materials",
    )
    material_paths = [path for root in material_roots if root.is_dir() for path in root.glob("*.mat")]
    generic_material_root = assets_dir / "Material"
    if generic_material_root.is_dir():
        material_paths.extend(
            path
            for path in generic_material_root.glob("*.mat")
            if re.search(r"sdf|font|atlas", path.stem, re.IGNORECASE)
        )
    for path in material_paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        path_key = "/".join(path.parts).casefold()
        is_tmp = "fonts & materials" in path_key or all(
            re.search(rf"(?m)^\s*{re.escape(field)}:", text)
            for field in ("_GradientScale", "_TextureWidth", "_TextureHeight")
        )
        if not is_tmp:
            continue

        tex_section = re.search(
            r"(?ms)^ {4}m_TexEnvs:\s*\n(?P<body>.*?)(?=^ {4}m_Floats:|^ {4}m_Colors:|\Z)",
            text,
        )
        main_block = None
        if tex_section:
            main_block = re.search(
                r"(?ms)^\s*(?:-\s*)?_MainTex:\s*\n(?P<body>.*?)(?=^\s*(?:-\s*)?_[A-Za-z0-9]+:\s*$|\Z)",
                tex_section.group("body"),
            )

        reference = re.search(
            r"m_Texture:\s*\{fileID:\s*(\d+)(?:,\s*guid:\s*([0-9a-fA-F]{32}))?",
            main_block.group("body") if main_block else "",
        )
        usable = bool(
            reference
            and int(reference.group(1)) != 0
            and reference.group(2)
            and reference.group(2) != "0" * 32
        )
        if not usable:
            issues.append(
                {
                    "file": str(path.relative_to(assets_dir)),
                    "reason": "missing_maintex" if main_block is None else "missing_atlas_reference",
                }
            )
    return issues


def scan_tmp_font_atlas_bindings(assets_dir: Path) -> list[dict]:
    """Reject TMP_FontAssets whose atlas points to an empty or missing texture."""
    font_asset_roots = (
        assets_dir / "Resources" / "fonts & materials",
        assets_dir / "TextMesh Pro" / "Resources" / "Fonts & Materials",
    )
    guid_index: dict[str, Path] = {}
    texture_roots = (assets_dir / "Texture2D", assets_dir / "Resources" / "fonts & materials")
    for root in texture_roots:
        if not root.is_dir():
            continue
        for meta in root.glob("*.png.meta"):
            match = re.search(r"^guid:\s*([0-9a-fA-F]{32})\s*$", meta.read_text(errors="ignore"), re.MULTILINE)
            if match:
                guid_index[match.group(1).lower()] = meta.with_suffix("")
    issues: list[dict] = []
    for root in font_asset_roots:
        if not root.is_dir():
            continue
        for path in root.glob("*.asset"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            if TMP_FONT_ASSET_SCRIPT_GUID not in text:
                continue
            atlas_section = re.search(
                r"(?ms)^  m_AtlasTextures:\n(?P<body>.*?)(?=^  m_AtlasTextureIndex:)",
                text,
            )
            refs = re.findall(
                r"\{fileID:\s*(\d+)(?:,\s*guid:\s*([0-9a-fA-F]{32}))?(?:,\s*type:\s*\d+)?\}",
                atlas_section.group("body") if atlas_section else "",
            )
            invalid_refs: list[str] = []
            if DYNAMIC.search(text):
                if dynamic_binding(text) != text and not external_binding(path, text):
                    issues.append({"file": str(path.relative_to(assets_dir)), "reason": "dynamic_atlas_unbound"})
                continue
            if not refs:
                invalid_refs.append("no_atlas_reference")
            for file_id, guid in refs:
                if int(file_id) == 0:
                    invalid_refs.append("null_file_id")
                    continue
                if guid:
                    atlas_path = guid_index.get(guid.lower())
                    if atlas_path is None or not atlas_path.is_file():
                        invalid_refs.append(f"missing_guid:{guid.lower()}")
                        continue
                    if atlas_path.suffix.lower() == ".png":
                        try:
                            with atlas_path.open("rb") as stream:
                                header = stream.read(24)
                            if (
                                len(header) < 24
                                or header[:8] != b"\x89PNG\r\n\x1a\n"
                                or int.from_bytes(header[16:20], "big") <= 0
                                or int.from_bytes(header[20:24], "big") <= 0
                            ):
                                invalid_refs.append(f"empty_png:{atlas_path.name}")
                        except OSError:
                            invalid_refs.append(f"unreadable_atlas:{atlas_path.name}")
                    continue

                local_texture = re.search(
                    rf"(?ms)^--- !u!28 &{re.escape(file_id)}\nTexture2D:\n(?P<body>.*?)(?=^--- !u!|\Z)",
                    text,
                )
                dimensions = re.search(
                    r"(?m)^\s*m_Width:\s*(\d+)\s*\n\s*m_Height:\s*(\d+)",
                    local_texture.group("body") if local_texture else "",
                )
                if not dimensions or int(dimensions.group(1)) <= 0 or int(dimensions.group(2)) <= 0:
                    invalid_refs.append(f"empty_local_texture:{file_id}")

            if invalid_refs:
                name = re.search(r"(?m)^\s*m_Name:\s*(.*?)\s*$", text)
                issues.append(
                    {
                        "file": str(path.relative_to(assets_dir)),
                        "font": name.group(1) if name else path.stem,
                        "invalid_atlas_references": invalid_refs,
                    }
                )
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Unity project for HDRP -> URP/EGL readiness.")
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR", DEFAULT_PROJECT_DIR)),
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--strict", action="store_true", help="Exit 1 if HDRP blockers remain")
    parser.add_argument("--player-dir", type=Path, default=ROOT / "generated/builds/linux")
    parser.add_argument("--player-log", type=Path, default=ROOT / "generated/logs/linux_player_smoke.log")
    parser.add_argument("--reference", type=Path, default=urp_reference.DEFAULT,
                        help="independent source reference for source-specific texture semantics")
    args = parser.parse_args()

    assets_dir = args.project_dir / "Assets"
    if not assets_dir.is_dir():
        print(f"Assets directory not found: {assets_dir}", file=sys.stderr)
        return 1

    cs_hits = scan_cs_files(assets_dir)
    yaml_hits = scan_yaml_files(assets_dir)
    shader_asset_index = collect_shader_asset_index(args.project_dir)
    valid_shader_guids = set(BUILTIN_SHADER_GUIDS) | set(shader_asset_index)
    mat_hits = scan_materials(assets_dir, valid_shader_guids)
    placeholder_shader_assets, placeholder_shader_materials = scan_placeholder_shader_materials(
        assets_dir,
        shader_asset_index,
    )
    manifest = check_manifest(args.project_dir)
    renderer = check_urp_renderer(args.project_dir)
    coverage = scene_coverage(assets_dir)
    volume_profiles = scan_volume_profiles(args.project_dir)
    exposure_audit = audit_exposure_migration(assets_dir)
    camera_volume_masks = audit_main_camera_volume_masks(assets_dir)
    scene_inventory = build_scene_inventory(assets_dir)
    unbound_materials = scan_unbound_material_textures(assets_dir)
    tmp_material_issues = scan_tmp_font_material_bindings(assets_dir)
    tmp_atlas_issues = scan_tmp_font_atlas_bindings(assets_dir)
    eye_gloss_issues = audit_eye_gloss(args.project_dir)
    menu_vegetation_issues = audit_menu_vegetation(args.project_dir)
    pending_custom_passes = list(POTENTIAL_CUSTOM_PASS_SCRIPTS)
    features, pass_rows = pass_evidence(assets_dir, pending_custom_passes)
    import iamfish_storage
    player = audit_player(args.player_dir, args.player_log)
    player["storage_manifest"] = iamfish_storage.identity(args.player_dir)
    environment = audit_environment_feature(assets_dir, features)
    renderer_feature_count = len(features)
    reference = None
    if args.reference.is_file():
        try:
            reference = urp_reference.load(args.reference)
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
            print(f"source reference unavailable; source-specific texture aliases stay open: {exc}", file=sys.stderr)
    consumers = scan_texture_consumers(assets_dir, shader_asset_index, reference)
    baseline_result = baseline_evidence(
        unbound_materials,
        volume_profiles["unsupported_hdrp_components"],
        placeholder_shader_materials,
        pending_custom_passes,
        consumers,
    )
    baseline_rows = baseline_result["rows"]
    provenance_targets = {
        row["id"].split(":", 1)[1]
        for row in baseline_rows
        if row["id"].startswith(("material:", "shader:"))
    }
    provenance_targets.update(
        "Scripts/Assembly-CSharp/" + row["id"].split(":", 1)[1]
        for row in baseline_rows
        if row["id"].startswith("pass:")
    )
    scene_usage = serialized_scene_reachability(assets_dir, provenance_targets)
    enrich_baseline_rows(
        baseline_rows,
        assets_dir,
        scene_usage,
        volume_profiles["unsupported_hdrp_components"],
        placeholder_shader_materials,
        pass_rows,
        unbound_materials,
        consumers,
    )
    prioritized_queue = prioritized_blocker_queue(baseline_rows)
    not_applicable_ids = baseline_result["not_applicable_ids"]
    unbound_files = {row["file"] for row in unbound_materials}
    consumer_files = {row["file"] for row in consumers}
    extra_textures = consumer_files - unbound_files
    unbound_blockers = sum("material:" + path not in not_applicable_ids for path in unbound_files)
    extra_texture_blockers = sum("material:" + path not in not_applicable_ids for path in extra_textures)
    unsupported_volume_blockers = sum(
        "volume:" + row["profile"] + "#" + row["asset"] not in not_applicable_ids
        for row in volume_profiles["unsupported_hdrp_components"]
    )
    placeholder_blockers = sum(
        "shader:" + row["material"] not in not_applicable_ids
        for row in placeholder_shader_materials
    )
    pass_blockers = sum("pass:" + script not in not_applicable_ids for script in pending_custom_passes)
    missing_evidence = sum(
        row["status"] == "blocked" and row["reason"] == "requires player evidence"
        for row in baseline_rows
    )
    resolution_integrity_blockers = sum(
        issue["reason"] in ("unknown baseline ID", "baseline category must be a known list")
        or issue["id"] == "resolutions"
        for issue in baseline_result["resolution_issues"]
    )
    embedded_hdrp = (args.project_dir / "Packages/com.unity.render-pipelines.high-definition/package.json").is_file()

    renderer_blockers = 0 if renderer.get("passed") else 1
    volume_blockers = (
        len(volume_profiles["missing_profiles"])
        + len(volume_profiles["missing_components"])
        + unsupported_volume_blockers
        + exposure_audit["non_neutral_exposure_count"]
    )
    coverage_blockers = len(coverage["missing_scene_names"])
    total_blockers = (
        len(cs_hits)
        + len(yaml_hits)
        + len(mat_hits)
        + placeholder_blockers
        + (1 if manifest.get("has_hdrp") or not manifest.get("has_urp") else 0)
        + renderer_blockers
        + volume_blockers
        + camera_volume_masks["mismatch_count"]
        + coverage_blockers
        + len(tmp_material_issues)
        + len(tmp_atlas_issues)
        + len(eye_gloss_issues)
        + len(menu_vegetation_issues)
        + pass_blockers
        + extra_texture_blockers + unbound_blockers + missing_evidence
        + resolution_integrity_blockers + int(embedded_hdrp)
        + int(not player["passed"]) + int(not environment["passed"])
    )
    report = {
        "project_dir": str(args.project_dir),
        "manifest": manifest,
        "urp_renderer": renderer,
        "scene_coverage": coverage,
        "scene_inventory": scene_inventory,
        "volume_profile_audit": volume_profiles,
        "exposure_migration_audit": exposure_audit,
        "main_camera_volume_mask_audit": camera_volume_masks,
        "unbound_material_textures_count": len(unbound_materials),
        "unresolved_unbound_material_textures_count": unbound_blockers,
        "unbound_material_textures": unbound_materials,
        "rule_version": RULE_VERSION,
        "baseline": baseline_rows,
        "prioritized_queue": prioritized_queue,
        "baseline_resolution_issues": baseline_result["resolution_issues"],
        "reachability_scan": {
            "serialized_scene_count": coverage["scene_count"],
            "target_count": len(provenance_targets),
            "runtime_lookup_limits": "Code-loaded, Addressables, and other string-based references remain unverified",
        },
        "unresolved_extra_texture_consumers_count": extra_texture_blockers,
        "embedded_hdrp": embedded_hdrp,
        "player": player,
        "environment_feature": environment,
        "unverified_texture_consumers": consumers,
        "tmp_font_material_binding_issues_count": len(tmp_material_issues),
        "tmp_font_material_binding_issues": tmp_material_issues,
        "tmp_font_atlas_issues_count": len(tmp_atlas_issues),
        "tmp_font_atlas_issues": tmp_atlas_issues,
        "eye_gloss_issues_count": len(eye_gloss_issues),
        "eye_gloss_issues": eye_gloss_issues,
        "menu_vegetation_issues_count": len(menu_vegetation_issues),
        "menu_vegetation_issues": menu_vegetation_issues,
        "custom_render_pass_audit": {
            "candidate_game_scripts": pending_custom_passes,
            "evidence": pass_rows,
            "renderer_feature_count": renderer_feature_count,
            "unimplemented_pass_blockers": pass_blockers,
        },
        "cs_hdrp_files_count": len(cs_hits),
        "yaml_hdrp_files_count": len(yaml_hits),
        "mat_hdrp_files_count": len(mat_hits),
        "placeholder_shader_assets_count": len(placeholder_shader_assets),
        "placeholder_shader_assets": placeholder_shader_assets,
        "placeholder_shader_materials_count": len(placeholder_shader_materials),
        "unresolved_placeholder_shader_materials_count": placeholder_blockers,
        "placeholder_shader_materials": placeholder_shader_materials[:250],
        "total_blockers": total_blockers,
        "gate_urp_egl_passed": total_blockers == 0 and manifest.get("has_urp", False),
        "cs_hdrp_files": cs_hits[:50],
        "yaml_hdrp_files": yaml_hits[:50],
        "mat_hdrp_files": mat_hits[:50],
    }

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"[audit_urp_migration] cs={len(cs_hits)} yaml={len(yaml_hits)} mat={len(mat_hits)} "
        f"volumes={len(volume_profiles['unsupported_hdrp_components'])} "
        f"non_neutral_exposure={exposure_audit['non_neutral_exposure_count']} "
        f"unbound_textures={len(unbound_materials)} renderer_ok={renderer.get('passed')} "
        f"tmp_materials={len(tmp_material_issues)} tmp_atlases={len(tmp_atlas_issues)} "
        f"eye_gloss={len(eye_gloss_issues)} "
        f"menu_vegetation={len(menu_vegetation_issues)} "
        f"camera_masks={camera_volume_masks['checked_camera_count']}/"
        f"{camera_volume_masks['expected_camera_count']} mismatches="
        f"{camera_volume_masks['mismatch_count']} "
        f"placeholder_shaders={len(placeholder_shader_assets)} "
        f"placeholder_materials={len(placeholder_shader_materials)} "
        f"scenes={coverage['scene_count']}/{coverage['expected_scene_count']} blockers={total_blockers} "
        f"has_hdrp={manifest.get('has_hdrp')} has_urp={manifest.get('has_urp')} -> {args.report}"
    )
    if args.strict and not report["gate_urp_egl_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    import iamfish_storage
    raise SystemExit(iamfish_storage.cli(main))
