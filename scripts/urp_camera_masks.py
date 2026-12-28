"""Known-good URP camera Volume masks for the extracted I Am Fish scenes.

The values were recovered from the last Linux player built before the
IamFishUrpSetup re-entrancy regression. The entries map one tagged MainCamera
per scene to its serialized UniversalAdditionalCameraData Volume mask.
"""

from __future__ import annotations

import re
from pathlib import Path
from urp_io import write_changed


URP_CAMERA_DATA_GUID = "a79441f348de89743a2939f4d699eac1"
MAIN_CAMERA_VOLUME_MASKS = {
    "Scenes/Game/Bootstrap.unity": 1,
    "Scenes/Game/Menus/MainMenuEnvironment.unity": 17,
    "Scenes/Game/Menus/MapScene.unity": 1,
    "Scenes/Game/Cutscenes/Cut_scene_reunion.unity": 17,
    "Scenes/Game/Levels/Goldy_Journey/Gold_1_Master.unity": 17,
    "Scenes/Game/Levels/Goldy_Journey/Gold_2_Master.unity": 17,
    "Scenes/Game/Levels/Goldy_Journey/Gold_3_Master.unity": 17,
    "Scenes/Game/Levels/Flying_Journey/Flying_1_Master.unity": 17,
    "Scenes/Game/Levels/Flying_Journey/Flying_2_Master.unity": 17,
    "Scenes/Game/Levels/Flying_Journey/Flying_3_Master.unity": 17,
    "Scenes/Game/Levels/Piranha_Journey/Piranha_1_Master.unity": 17,
    "Scenes/Game/Levels/Piranha_Journey/Piranha_2_Master.unity": 17,
    "Scenes/Game/Levels/Piranha_Journey/Piranha_3_Master.unity": 21,
    "Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity": 17,
    "Scenes/Game/Levels/Puffer_Journey/Puffer_2_Master.unity": 17,
    "Scenes/Game/Levels/Puffer_Journey/Puffer_3_Master.unity": 17,
    "Scenes/Game/Levels/Special/Aquarium_Master.unity": 17,
    "Scenes/Game/Levels/Special/SpaceShuttle_Master.unity": 17,
    "Scenes/Game/Levels/Special/GameIntro.unity": 17,
}

_DOCUMENT_RE = re.compile(r"(?=^--- !u!\d+ &)", re.MULTILINE)
_GAME_OBJECT_RE = re.compile(r"^--- !u!1 &(?P<id>-?\d+)\nGameObject:\n(?P<body>.*)", re.DOTALL)
_COMPONENT_FILE_ID_RE = re.compile(r"(?m)^  - component: \{fileID: (-?\d+)\}$")
_TAG_RE = re.compile(r"(?m)^  m_TagString: (.+)$")
_MONO_BEHAVIOUR_RE = re.compile(
    r"^--- !u!114 &(?P<id>-?\d+)\nMonoBehaviour:\n(?P<body>.*)", re.DOTALL
)
_GAME_OBJECT_ID_RE = re.compile(r"(?m)^  m_GameObject: \{fileID: (-?\d+)\}$")
_CAMERA_GUID_RE = re.compile(
    rf"(?m)^  m_Script: \{{fileID: 11500000, guid: {URP_CAMERA_DATA_GUID}, type: 3\}}$"
)
_VOLUME_BITS_RE = re.compile(
    r"(?ms)(^  m_VolumeLayerMask:\n\s+serializedVersion: \d+\n\s+m_Bits: )(-?\d+)"
)


def _main_camera_component_ids(text: str) -> set[str]:
    result: set[str] = set()
    for block in _DOCUMENT_RE.split(text):
        match = _GAME_OBJECT_RE.match(block)
        if not match:
            continue
        tag = _TAG_RE.search(match.group("body"))
        if not tag or tag.group(1).strip() != "MainCamera":
            continue
        result.update(_COMPONENT_FILE_ID_RE.findall(match.group("body")))
    return result


def inspect_main_camera_volume_mask(text: str) -> list[dict[str, int | str]]:
    """Return masks for URP camera data attached to tagged MainCamera objects."""
    main_camera_components = _main_camera_component_ids(text)
    result: list[dict[str, int | str]] = []
    for block in _DOCUMENT_RE.split(text):
        match = _MONO_BEHAVIOUR_RE.match(block)
        if not match or match.group("id") not in main_camera_components:
            continue
        body = match.group("body")
        if not _CAMERA_GUID_RE.search(body):
            continue
        game_object = _GAME_OBJECT_ID_RE.search(body)
        bits = _VOLUME_BITS_RE.search(body)
        if not game_object:
            continue
        result.append(
            {
                "component_file_id": match.group("id"),
                "game_object_file_id": game_object.group(1),
                "volume_mask": int(bits.group(2)) if bits else -1,
            }
        )
    return result


def audit_main_camera_volume_masks(assets_dir: Path) -> dict[str, object]:
    """Compare tagged main camera masks against the last known-good player."""
    rows: list[dict[str, object]] = []
    mismatches: list[dict[str, object]] = []
    for scene, expected_mask in MAIN_CAMERA_VOLUME_MASKS.items():
        path = assets_dir / scene
        cameras = inspect_main_camera_volume_mask(
            path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        )
        actual_masks = [camera["volume_mask"] for camera in cameras]
        row: dict[str, object] = {
            "scene": scene,
            "expected_mask": expected_mask,
            "camera_count": len(cameras),
            "actual_masks": actual_masks,
        }
        if not path.is_file() or actual_masks != [expected_mask]:
            mismatches.append(row)
        rows.append(row)
    return {
        "expected_camera_count": len(MAIN_CAMERA_VOLUME_MASKS),
        "checked_camera_count": sum(int(row["camera_count"]) for row in rows),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "scenes": rows,
        "passed": not mismatches,
    }


def restore_main_camera_volume_masks(assets_dir: Path) -> dict[str, object]:
    """Restore tagged MainCamera masks without touching other camera components."""
    files_modified = 0
    components_restored = 0
    pending_scenes: list[str] = []
    unresolved: list[str] = []
    for scene, expected_mask in MAIN_CAMERA_VOLUME_MASKS.items():
        path = assets_dir / scene
        if not path.is_file():
            unresolved.append(f"{scene}: scene asset missing")
            continue

        text = path.read_text(encoding="utf-8", errors="replace")
        main_camera_components = _main_camera_component_ids(text)
        output: list[str] = []
        changed_components = 0
        found_components = 0
        for block in _DOCUMENT_RE.split(text):
            match = _MONO_BEHAVIOUR_RE.match(block)
            if (
                not match
                or match.group("id") not in main_camera_components
                or not _CAMERA_GUID_RE.search(match.group("body"))
            ):
                output.append(block)
                continue

            found_components += 1
            updated, replacements = _VOLUME_BITS_RE.subn(
                lambda mask_match: mask_match.group(1) + str(expected_mask),
                block,
                count=1,
            )
            if replacements:
                if updated != block:
                    changed_components += 1
                output.append(updated)
            else:
                output.append(block)

        if found_components == 0:
            pending_scenes.append(scene)
            continue
        if found_components != 1:
            unresolved.append(f"{scene}: expected one tagged URP camera, found {found_components}")
            continue
        updated_text = "".join(output)
        if updated_text != text:
            write_changed(path, updated_text)
            files_modified += 1
        components_restored += changed_components

    audit = audit_main_camera_volume_masks(assets_dir)
    return {
        "files_modified": files_modified,
        "components_restored": components_restored,
        "pending_scenes": pending_scenes,
        "unresolved": unresolved,
        "audit": audit,
    }


TRANSPARENT_FX = 1 << 1
_CULLING_BITS_RE = re.compile(r"(?m)(^  m_CullingMask:\n\s+serializedVersion: \d+\n\s+m_Bits: )(\d+)")


def draw_transparent_layer(text: str) -> str:
    """Let every tagged MainCamera draw TransparentFX.

    HDRP cameras left it out because two custom passes drew it around the water. URP has neither pass,
    so bowls, their water, bottles, bubbles and splashes were never drawn.
    """
    components = _main_camera_component_ids(text)
    blocks = _DOCUMENT_RE.split(text)
    for index, block in enumerate(blocks):
        header = re.match(r"--- !u!20 &(-?\d+)", block)
        if header and header[1] in components:
            blocks[index] = _CULLING_BITS_RE.sub(lambda m: m[1] + str(int(m[2]) | TRANSPARENT_FX), block, count=1)
    return "".join(blocks)


def show_transparent_layer(assets_dir: Path, changes) -> None:
    """Apply draw_transparent_layer to every scene."""
    for path in sorted((assets_dir / "Scenes").rglob("*.unity")):
        changes.write(path, draw_transparent_layer(path.read_text(encoding="utf-8")))
