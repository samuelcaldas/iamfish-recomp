"""Switch runtime fixes for the generated Unity project.

Two fixes. `switch_runtime_files` copies scripts/switch_runtime/*.cs into
Assets/Scripts/IAF.Switch/ with .meta files; a file with other content and no
marker is a conflict and is never overwritten. `switch_save_bridge` routes the
five System.IO calls in LocalPlatform through IamFishSwitchFiles. Without
IAMFISH_SWITCH_SHIM that facade uses System.IO, so the behaviour does not change.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from android_runtime.fixes import FixResult, TextPatch, apply_text_patches  # noqa: E402
from prepare_unity_project import ensure_cs_with_meta  # noqa: E402

SOURCE_DIR = SCRIPTS_DIR / "switch_runtime"
RUNTIME_REL = "Assets/Scripts/IAF.Switch"
MARKER = "[iamfish-switch-runtime]"
LOCAL_PLATFORM_REL = "Assets/Scripts/Assembly-CSharp/LocalPlatform.cs"
SAVE_CALL = "IAF.Switch.IamFishSwitchFiles"

SAVE_PATCHES = (
    TextPatch(LOCAL_PLATFORM_REL,
              "return File.Exists(GeneratePath(saveslot));",
              f"return {SAVE_CALL}.Exists(GeneratePath(saveslot));"),
    TextPatch(LOCAL_PLATFORM_REL,
              "\t\tif (File.Exists(path))\n\t\t{\n\t\t\ttry",
              f"\t\tif ({SAVE_CALL}.Exists(path))\n\t\t{{\n\t\t\ttry"),
    TextPatch(LOCAL_PLATFORM_REL,
              "string value = File.ReadAllText(path);",
              f"string value = {SAVE_CALL}.ReadAllText(path);"),
    TextPatch(LOCAL_PLATFORM_REL,
              "File.WriteAllText(path, JsonConvert.SerializeObject(_saveData[saveslot]));",
              f"{SAVE_CALL}.WriteAllText(path, JsonConvert.SerializeObject(_saveData[saveslot]));"),
    TextPatch(LOCAL_PLATFORM_REL,
              "\t\t\tif (File.Exists(path))\n\t\t\t{\n\t\t\t\tFile.Delete(path);\n\t\t\t}\n",
              f"\t\t\t{SAVE_CALL}.Delete(path);\n"),
)


def _source_files() -> list[Path]:
    return sorted(SOURCE_DIR.glob("*.cs"))


def _meta_path(target: Path) -> Path:
    return Path(f"{target}.meta")


def _file_state(target: Path, text: str) -> str:
    if not target.is_file():
        return "missing"
    current = target.read_text(encoding="utf-8")
    if current == text and _meta_path(target).is_file():
        return "current"
    if current == text or MARKER in current:
        return "stale"
    return "foreign"


def fix_runtime_files(project: Path, apply: bool) -> FixResult:
    """Check or copy the runtime .cs files and their .meta files; never overwrite foreign files."""
    targets = {}
    for source in _source_files():
        text = source.read_text(encoding="utf-8")
        targets[project / RUNTIME_REL / source.name] = text
    states = {str(path.relative_to(project)): _file_state(path, text) for path, text in targets.items()}
    foreign = sorted(name for name, state in states.items() if state == "foreign")
    if foreign:
        return FixResult("switch_runtime_files", "conflict", foreign,
                         "a file with this name exists without the marker; move it aside")
    if all(state == "current" for state in states.values()):
        return FixResult("switch_runtime_files", "installed", sorted(states))
    pending = sorted(name for name, state in states.items() if state != "current")
    if not apply:
        return FixResult("switch_runtime_files", "pending", pending)
    for path, text in targets.items():
        ensure_cs_with_meta(path, text)
    return FixResult("switch_runtime_files", "applied", pending, "written; re-run --check to confirm")


def fix_save_bridge(project: Path, apply: bool) -> FixResult:
    """Route LocalPlatform's save file calls through the Switch facade."""
    return apply_text_patches("switch_save_bridge", project, list(SAVE_PATCHES), apply)


FIXES = (fix_runtime_files, fix_save_bridge)
