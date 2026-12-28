"""Android runtime fixes applied to the generated Unity project.

Each fix is a pure status check plus an apply step. A fix is `installed` when
its new text is present, `pending` when the old text is present, `anchor_missing`
when neither is (the upstream file changed; do not guess), and `conflict` when
its target exists with other content. Every edit is Android-scoped or
behaviour-neutral for the Linux player.

The Wwise guard and the write helpers come from `prepare_unity_project.py`
so the two scripts cannot drift apart.
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from prepare_unity_project import (  # noqa: E402
    WWISE_NATIVE_GUARD, deterministic_guid, ensure_cs_with_meta, write_text_if_changed,
)

TEMPLATES = Path(__file__).resolve().parent / "templates"
MARKER = "[iamfish-android-runtime]"
WWISE_NATIVE_SWITCH = "IAMFISH_WWISE_NATIVE"
WWISE_OPT_IN_GUARD = WWISE_NATIVE_GUARD.replace("UNITY_ANDROID", f"(UNITY_ANDROID && {WWISE_NATIVE_SWITCH})")
STATUSES = ("installed", "applied", "pending", "anchor_missing", "conflict", "not_applicable")


@dataclass
class FixResult:
    """Outcome of checking or applying one fix."""

    fix_id: str
    status: str
    files: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass(frozen=True)
class TextPatch:
    """Replace `old` with `new` in one project file; both sides must be exact."""

    relative: str
    old: str
    new: str


def _text_patch_status(project: Path, patch: TextPatch) -> str:
    path = project / patch.relative
    if not path.is_file():
        return "anchor_missing"
    text = path.read_text(encoding="utf-8")
    if patch.new in text:
        return "installed"
    if text.count(patch.old) == 1:
        return "pending"
    return "anchor_missing"


def apply_text_patches(fix_id: str, project: Path, patches: list[TextPatch], apply: bool) -> FixResult:
    """Check or apply a group of exact text patches as one fix."""
    statuses = {patch.relative: _text_patch_status(project, patch) for patch in patches}
    if all(status == "installed" for status in statuses.values()):
        return FixResult(fix_id, "installed")
    missing = sorted(name for name, status in statuses.items() if status == "anchor_missing")
    if missing:
        return FixResult(fix_id, "anchor_missing", missing, "expected text not found; upstream changed")
    pending = sorted(name for name, status in statuses.items() if status == "pending")
    if not apply:
        return FixResult(fix_id, "pending", pending)
    for patch in patches:
        if statuses[patch.relative] == "pending":
            text = (project / patch.relative).read_text(encoding="utf-8")
            write_text_if_changed(project / patch.relative, text.replace(patch.old, patch.new, 1))
    return FixResult(fix_id, "applied", pending, "written; re-run --check to confirm")


def fix_wwise_native_opt_in(project: Path, apply: bool) -> FixResult:
    """Make native Wwise on Android opt-in through IAMFISH_WWISE_NATIVE (managed stub by default).

    Rewrites every `#if` that uses the prepare guard, in every Wwise file, because
    prepare regenerates some of them on each run.
    """
    wwise = project / "Assets" / "Scripts" / "IAF.Wwise"
    if not wwise.is_dir():
        return FixResult("wwise_native_opt_in", "anchor_missing", [], "Assets/Scripts/IAF.Wwise not found")
    stale = [path for path in sorted(wwise.glob("*.cs")) if WWISE_NATIVE_GUARD in path.read_text(encoding="utf-8")]
    rel = [str(path.relative_to(project)) for path in stale]
    if not stale:
        return FixResult("wwise_native_opt_in", "installed")
    if not apply:
        return FixResult("wwise_native_opt_in", "pending", rel)
    for path in stale:
        text = path.read_text(encoding="utf-8")
        write_text_if_changed(path, text.replace(WWISE_NATIVE_GUARD, WWISE_OPT_IN_GUARD))
    return FixResult("wwise_native_opt_in", "applied", rel, f"define {WWISE_NATIVE_SWITCH} to use native Wwise")


VERSIONING_PATCH = TextPatch(
    "Assets/Scripts/IAF.Scripts.Utils/VersioningUtil.cs",
    old=("\tprivate static string GetStringFromVersionInfo(int stringKey)\n\t{\n"
         "\t\tstring text = File.ReadAllText(Path.Combine(Application.streamingAssetsPath, \"VersionInfo/commitHash.txt\"));\n"),
    new=("\tprivate static string GetStringFromVersionInfo(int stringKey)\n\t{\n"
         "\t\t// " + MARKER + " StreamingAssets is a jar:file:// URI on Android; System.IO cannot read it.\n"
         "\t\tstring commitPath = Path.Combine(Application.streamingAssetsPath, \"VersionInfo/commitHash.txt\");\n"
         "\t\tif (!File.Exists(commitPath))\n\t\t{\n\t\t\treturn \"\";\n\t\t}\n"
         "\t\tstring text = File.ReadAllText(commitPath);\n"),
)

REWIRED_PATCH = TextPatch(
    "Assets/Scripts/IAF.Plugins/Rewired/InputManager.cs",
    old="\t\t\tplatform = Platform.Windows;\n\t\t\tscriptingBackend = ScriptingBackend.Mono;\n",
    new=("#if UNITY_ANDROID\n"
         "\t\t\t// " + MARKER + " Android reads Unity input with Android mappings, not Windows ones.\n"
         "\t\t\tplatform = Platform.Android;\n\t\t\tscriptingBackend = ScriptingBackend.IL2CPP;\n"
         "\t\t\tscriptingAPILevel = ScriptingAPILevel.Net46;\n\t\t\treturn;\n"
         "#else\n"
         "\t\t\tplatform = Platform.Windows;\n\t\t\tscriptingBackend = ScriptingBackend.Mono;\n"
         "#endif\n"),
)


def fix_versioning_exists_guard(project: Path, apply: bool) -> FixResult:
    """Guard the commit-hash read so a missing StreamingAssets file falls back to ""."""
    return apply_text_patches("versioning_exists_guard", project, [VERSIONING_PATCH], apply)


def fix_rewired_android_platform(project: Path, apply: bool) -> FixResult:
    """Make Rewired report Android (IL2CPP) instead of Windows; Linux and Windows keep their branch."""
    return apply_text_patches("rewired_android_platform", project, [REWIRED_PATCH], apply)


AOT_HINTS_REL = "Assets/Scripts/Assembly-CSharp/IamFishAndroidAotHints.cs"
AOT_HINTS = """// """ + MARKER + """ AOT hints: IL2CPP only generates generic instantiations it can see.
// Newtonsoft builds these at save-load time, so they are referenced here once.
#if UNITY_ANDROID
using System.Collections.Generic;
using UnityEngine.Scripting;

namespace IamFishAndroid
{
	internal static class IamFishAndroidAotHints
	{
		[Preserve]
		private static void Instantiate()
		{
			_ = new List<int>();
			_ = new List<bool>();
			_ = new List<float>();
			_ = new List<string>();
			_ = new List<LevelProgressionData>();
			_ = new Dictionary<string, int>();
			_ = new Dictionary<string, bool>();
			_ = new Dictionary<string, float>();
			_ = new Dictionary<string, string>();
			_ = new Dictionary<string, LevelProgressionData>();
		}
	}
}
#endif
"""


def fix_aot_hints(project: Path, apply: bool) -> FixResult:
    """Add the Newtonsoft AOT hints file (Android only; compiled out elsewhere)."""
    path = project / AOT_HINTS_REL
    if path.is_file() and path.read_text(encoding="utf-8") == AOT_HINTS:
        return FixResult("aot_hints", "installed", [AOT_HINTS_REL])
    if path.is_file() and MARKER not in path.read_text(encoding="utf-8"):
        return FixResult("aot_hints", "conflict", [AOT_HINTS_REL], "file exists without the marker")
    if not apply:
        return FixResult("aot_hints", "pending", [AOT_HINTS_REL])
    ensure_cs_with_meta(path, AOT_HINTS)
    return FixResult("aot_hints", "applied", [AOT_HINTS_REL])


def fix_link_xml(project: Path, apply: bool) -> FixResult:
    """Install Assets/link.xml so reflection-built types survive IL2CPP stripping."""
    path = project / "Assets" / "link.xml"
    content = (TEMPLATES / "link.xml").read_text(encoding="utf-8")
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return FixResult("link_xml", "installed", ["Assets/link.xml"])
    if path.is_file() and MARKER not in path.read_text(encoding="utf-8"):
        return FixResult("link_xml", "conflict", ["Assets/link.xml"], "link.xml exists without the marker")
    if not apply:
        return FixResult("link_xml", "pending", ["Assets/link.xml"])
    write_text_if_changed(path, content)
    return FixResult("link_xml", "applied", ["Assets/link.xml"])


def fix_android_plugin_meta(project: Path, apply: bool) -> FixResult:
    """Give native libraries under Assets/Plugins/Android an Android ARM64 `.meta` when missing."""
    plugins = project / "Assets" / "Plugins" / "Android"
    binaries = sorted(p for p in plugins.rglob("*") if p.suffix in {".so", ".aar", ".jar"}) if plugins.is_dir() else []
    missing = [p for p in binaries if not p.with_name(p.name + ".meta").is_file()]
    if not binaries:
        return FixResult("android_plugin_meta", "not_applicable", [], "no native plugins under Assets/Plugins/Android")
    if not missing:
        return FixResult("android_plugin_meta", "installed", [str(p.relative_to(project)) for p in binaries])
    rel = [str(p.relative_to(project)) for p in missing]
    if not apply:
        return FixResult("android_plugin_meta", "pending", rel)
    template = (TEMPLATES / "plugin_android.meta").read_text(encoding="utf-8")
    for binary in missing:
        guid = deterministic_guid(str(binary.relative_to(project)))
        write_text_if_changed(binary.with_name(binary.name + ".meta"), template.replace("{guid}", guid))
    return FixResult("android_plugin_meta", "applied", rel)


FIXES: tuple[Callable[[Path, bool], FixResult], ...] = (
    fix_link_xml,
    fix_wwise_native_opt_in,
    fix_versioning_exists_guard,
    fix_rewired_android_platform,
    fix_aot_hints,
    fix_android_plugin_meta,
)
