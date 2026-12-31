#!/usr/bin/env python3
"""Put the settings screen for Android and Switch into the Unity project.

Copies scripts/settings_screen/runtime/ into the project, connects it to the game's settings classes and adds the new texts
to the localization files. Linux keeps its options. Needs the touch controls (install_touch_controls.py). Specification:
docs/specs/settings-screen/spec.md. Safe to run again.

Usage: python3 scripts/install_device_settings.py [--check | --apply] [--project DIR]
  --check (default) changes nothing; exit 1 when something is missing. Exit 2: the project is not as expected.
Output: the project, and generated/device-settings-install.json. No environment variables.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from prepare_unity_project import ensure_cs_with_meta, ensure_folder_meta  # noqa: E402

SOURCE = REPO / "scripts/settings_screen"
CODE = "Assets/Scripts/Assembly-CSharp"
FOLDER = f"{CODE}/IamFishSettings"
TEXTS = "Assets/Resources/localization"
REPORT = REPO / "generated/device-settings-install.json"
PHRASES = ("touch", "touch.sensitivity", "tilt", "tilt.sensitivity")
BOM = b"\xef\xbb\xbf"

# File: (text of the game, text that takes its place). The new text contains the old one or replaces it completely.
PATCHES = {
    f"{CODE}/GameSettingsCategoryPanel.cs": (
        ("\t\t\tIGameSettingsOption component = base.transform.GetChild(i).GetComponent<IGameSettingsOption>();\n",
         "\t\t\tif (!IamFish.Settings.HandheldRows.Fits(base.transform.GetChild(i)))\n\t\t\t{\n"
         "\t\t\t\tbase.transform.GetChild(i).gameObject.SetActive(value: false);\n\t\t\t\tcontinue;\n\t\t\t}\n"
         "\t\t\tIGameSettingsOption component = base.transform.GetChild(i).GetComponent<IGameSettingsOption>();\n"),
        ("\tpublic virtual Selectable FocusScreen()\n\t{\n",
         "\tpublic virtual Selectable FocusScreen()\n\t{\n"
         "\t\t_options = IamFish.Settings.PanelRows.Connect(base.transform);\n"),
    ),
    f"{CODE}/IAmFish/UI/InGameSettingsScreen.cs": (
        ("\t\t\tbase.FrameAfterShown();\n",
         "\t\t\tbase.FrameAfterShown();\n\t\t\tIamFish.Settings.HandheldRows.Prepare(_categoryPanels);\n"),
        ("\t\t\tShell.Instance.GameConfiguration.SaveData();\n",
         "\t\t\tShell.Instance.GameConfiguration.SaveData();\n\t\t\tPlayerPrefs.Save();\n"),
    ),
    f"{CODE}/GameSettingsControls.cs": (
        ("GetLocalizationFor(Shell.Instance.InputService.InputSystem.FindKeyForAction(action, controllerType, inputType),"
         " controllerType)",
         "GetLocalizationFor(IamFish.Settings.StandardButtons.Name("
         "Shell.Instance.InputService.InputSystem.FindKeyForAction(action, controllerType, inputType), action),"
         " controllerType)"),
    ),
    f"{CODE}/PanelScroll.cs": (
        ("\t\tif (!Selected.gameObject.activeSelf)\n",
         "\t\tif (IamFish.Settings.TouchScroll.Moves(_scrollbar, _maxScrollHeight))\n\t\t{\n\t\t\treturn;\n\t\t}\n"
         "\t\tif (!Selected.gameObject.activeSelf)\n"),
    ),
    # On these devices a change works at once: no button to apply it, no question that takes it back.
    f"{CODE}/GameSettingsVideo.cs": (
        ("object value, bool dangerousChange = false)\n\t{\n",
         "object value, bool dangerousChange = false)\n\t{\n"
         "\t\tif (IamFish.Settings.HandheldRows.IsHandheld)\n\t\t{\n"
         "\t\t\tShell.Instance.GraphicsService.ChangeSetting(setting, value);\n\t\t\treturn;\n\t\t}\n"),
    ),
    f"{CODE}/GraphicsService.cs": (
        ("_graphicsSettings = new FallbackGraphicsSettings();",
         "_graphicsSettings = IamFish.Settings.HandheldGraphicsSettings.Create();"),
        ("\t\tif (_graphicsSettings is FallbackGraphicsSettings fallback) return",
         "\t\tif (_graphicsSettings is IamFish.Settings.HandheldGraphicsSettings handheld)"
         " return handheld.IsSettingSupported(setting);\n"
         "\t\tif (_graphicsSettings is FallbackGraphicsSettings fallback) return"),
    ),
}


class SettingsError(Exception):
    """The settings classes or texts of the project are missing or not as expected."""


def patched(name: str, text: str) -> str:
    """A class of the game connected to the new screen. Raises SettingsError."""
    for original, wanted in PATCHES[name]:
        if text.count(wanted) == 1:
            continue
        if text.count(original) != 1:
            raise SettingsError(f"{name} is not as expected near: {original.strip()[:80]}")
        text = text.replace(original, wanted)
    return text


def with_phrases(content: bytes, phrases: list[str], dialogue: str = "") -> bytes:
    """A localization file with the new texts at its end. Raises SettingsError for a character the language never uses."""
    body = content[len(BOM):] if content.startswith(BOM) else content
    lines = [line for line in body.decode("utf-8").split("\r\n") if not line.startswith('"iamfish.settings.')]
    unknown = set("".join(phrases)) - set("".join(lines) + dialogue)
    if unknown:
        raise SettingsError(f"characters that the font may not have: {sorted(unknown)}")
    while lines and not lines[-1]:
        lines.pop()
    lines += [f'"iamfish.settings.{key}"|"{text}"' for key, text in zip(PHRASES, phrases)]
    return BOM + "\r\n".join([*lines, ""]).encode("utf-8")


def text_file(project: Path, language: str, kind: str) -> Path:
    found = [path for path in (project / TEXTS).glob("*.txt") if path.name.lower() == f"{language}-{kind}.txt".lower()]
    if len(found) != 1:
        raise SettingsError(f"no {kind} texts for {language} in {project / TEXTS}")
    return found[0]


def wanted_files(project: Path) -> dict[str, bytes]:
    wanted = {f"{FOLDER}/{path.name}": path.read_bytes() for path in sorted((SOURCE / "runtime").glob("*.cs"))}
    for name in PATCHES:
        if not (project / name).is_file():
            raise SettingsError(f"no {project / name}")
        wanted[name] = patched(name, (project / name).read_bytes().decode("utf-8")).encode("utf-8")
    for language, phrases in json.loads((SOURCE / "phrases.json").read_text(encoding="utf-8")).items():
        path = text_file(project, language, "ui")
        dialogue = text_file(project, language, "dialogue").read_text(encoding="utf-8-sig")
        wanted[str(path.relative_to(project))] = with_phrases(path.read_bytes(), phrases, dialogue)
    return wanted


def install(project: Path, apply: bool) -> list[str]:
    """Bring the project up to date. Returns the files that differed."""
    wanted = wanted_files(project)
    changed = [name for name, data in wanted.items()
               if not (project / name).is_file() or (project / name).read_bytes() != data]
    if not apply:
        return changed
    ensure_folder_meta(project / FOLDER, "folder:IamFishSettings")
    for name in changed:
        if name.startswith(FOLDER):
            ensure_cs_with_meta(project / name, wanted[name].decode("utf-8"))
        else:
            (project / name).write_bytes(wanted[name])
    return changed


def install_for_build(project: Path) -> None:
    """What the Android build calls. Raises SettingsError."""
    print(f"[install_device_settings] {len(install(project, apply=True))} files written")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    options = parser.parse_args(argv)
    try:
        changed = install(options.project.resolve(), options.apply)
    except (SettingsError, OSError) as error:
        print(f"[install_device_settings] {error}", file=sys.stderr)
        return 2
    REPORT.write_text(json.dumps({"applied": options.apply, "changes": changed}, indent=1))
    state = "written" if options.apply else "pending"
    print("\n".join([*changed, f"[install_device_settings] {len(changed)} files {state} -> {REPORT}"]))
    return int(bool(changed) and not options.apply)


if __name__ == "__main__":
    sys.exit(main())
