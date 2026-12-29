#!/usr/bin/env python3
"""Put the sound player and the converted sounds into the generated Unity project.

Purpose:
    Copies scripts/game_audio into the Wwise assembly, lets the Wwise stub call it, copies the sounds of
    scripts/wwise/convert_banks.py as assets, turns Unity audio on and removes the Windows banks.
    Linux and Android builds run it, because prepare_unity_project.py writes the stub again.
    Design: docs/specs/game-audio/spec.md.

Usage:
    python3 scripts/install_game_audio.py [--check | --apply] [--project DIR] [--sounds DIR]

Arguments:
    --check     only count what differs (default)
    --apply     write the project
    --project   Unity project (default generated/unity_project)
    --sounds    output of convert_banks.py (default generated/wwise)

Environment: none.

Output:
    generated/game-audio-install.json. Exit 0 when in place, 1 when changes are pending, 2 on a missing input.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

SOURCES = REPO / "scripts/game_audio"
WWISE = "Assets/Scripts/IAF.Wwise"
SCRIPTS = f"{WWISE}/IamFishAudio"
ASSETS = "Assets/Resources/iamfish_audio"
BANKS = "Assets/StreamingAssets/Audio/GeneratedSoundBanks/Windows"
ORIGINAL_BANKS = REPO / "original/I Am Fish/IAmFish_Data/StreamingAssets/Audio/GeneratedSoundBanks/Windows"
STREAM_SECONDS = 15.0
STREAM, IN_MEMORY = 2, 1
SETTINGS = {"m_DisableAudio": "0", "m_RealVoiceCount": "48"}

AUDIO = "IamFish.Audio.GameAudio"
# Start of a stub method name: its new body, by the number of its overloads that carry each argument.
FORWARDS = [
    (r"CSharp_PostEvent__SWIG_\d", f"return {AUDIO}.Post(jarg1, jarg2);"),
    (r"CSharp_SetRTPCValue__SWIG_[49]", f"return {AUDIO}.SetValue(jarg1, jarg2);"),
    (r"CSharp_SetRTPCValue__SWIG_[38]", f"return {AUDIO}.SetValue(jarg1, jarg2, jarg3);"),
    (r"CSharp_SetRTPCValue__SWIG_[012567]", f"return {AUDIO}.SetValue(jarg1, jarg2, jarg3, jarg4);"),
    (r"CSharp_SetState__SWIG_\d", f"return {AUDIO}.SetState(jarg1, jarg2);"),
    (r"CSharp_SetSwitch__SWIG_\d", f"return {AUDIO}.SetSwitch(jarg1, jarg2, jarg3);"),
    (r"CSharp_StopPlayingID__SWIG_[01]", f"{AUDIO}.StopPlaying(jarg1, jarg2);"),
    (r"CSharp_StopPlayingID__SWIG_2", f"{AUDIO}.StopPlaying(jarg1);"),
    (r"CSharp_StopAll__SWIG_0", f"{AUDIO}.StopAll(jarg1);"),
    (r"CSharp_StopAll__SWIG_1", f"{AUDIO}.StopAll();"),
    (r"CSharp_GetIDFromString__SWIG_0", f"return {AUDIO}.Id(jarg1);"),
]
TRACK_ANCHOR = "\tpublic static void PreGameObjectAPICall(GameObject gameObject, ulong id)\n\t{\n"
TRACK_CALL = f"\t\t{AUDIO}.Track(id, gameObject);\n"

CLIP_META = """fileFormatVersion: 2
guid: {guid}
AudioImporter:
  externalObjects: {{}}
  serializedVersion: 6
  defaultSettings:
    loadType: {load}
    sampleRateSetting: 0
    sampleRateOverride: 44100
    compressionFormat: 1
    quality: 0.5
    conversionMode: 0
  platformSettingOverrides: {{}}
  forceToMono: 0
  normalize: 0
  preloadAudioData: 1
  loadInBackground: 1
  ambisonic: 0
  3D: 1
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""
TEXT_META = """fileFormatVersion: 2
guid: {guid}
TextScriptImporter:
  externalObjects: {{}}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""


class InstallError(RuntimeError):
    """The project or the sounds are not as expected."""


class Installer:
    """Compares each target with what it should be. Writes only when apply is set."""

    def __init__(self, project: Path, sounds: Path, apply: bool) -> None:
        self.project, self.sounds, self.apply = project, sounds, apply
        self.changes: list[str] = []

    def run(self) -> list[str]:
        self.scripts()
        self.stub()
        self.tracking()
        self.assets()
        self.settings()
        self.banks()
        return self.changes

    def note(self, path: Path) -> None:
        self.changes.append(str(path.relative_to(self.project)))

    def text(self, path: Path, content: str) -> None:
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            return
        self.note(path)
        if self.apply:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def scripts(self) -> None:
        from prepare_unity_project import ensure_cs_with_meta
        wanted = {path.name: path.read_text(encoding="utf-8") for path in sorted(SOURCES.glob("*/*.cs"))}
        for name, content in wanted.items():
            self.text(self.project / SCRIPTS / name, content)
            if self.apply:
                ensure_cs_with_meta(self.project / SCRIPTS / name, content)
        for path in (self.project / SCRIPTS).glob("*.cs"):
            if path.name not in wanted:
                self.remove(path)

    def remove(self, path: Path) -> None:
        self.note(path)
        if self.apply:
            path.unlink()
            path.with_name(path.name + ".meta").unlink(missing_ok=True)

    def stub(self) -> None:
        path = self.project / WWISE / "AkSoundEnginePINVOKE.cs"
        content = path.read_text(encoding="utf-8")
        for name, body in FORWARDS:
            pattern = re.compile(rf"(public static \w+ {name}\([^)]*\)) \{{ [^\n]*\}}")
            content, count = pattern.subn(lambda match: f"{match.group(1)} {{ {body} }}", content)
            if count == 0:
                raise InstallError(f"{path.name} has no stub {name}")
        self.text(path, content)

    def tracking(self) -> None:
        path = self.project / WWISE / "AkSoundEngine.cs"
        content = path.read_text(encoding="utf-8")
        if TRACK_ANCHOR not in content:
            raise InstallError(f"{path.name} has no PreGameObjectAPICall")
        if TRACK_ANCHOR + TRACK_CALL not in content:
            self.text(path, content.replace(TRACK_ANCHOR, TRACK_ANCHOR + TRACK_CALL, 1))

    def assets(self) -> None:
        from prepare_unity_project import deterministic_guid
        description = self.sounds / "sounds.json"
        folder = self.project / ASSETS
        self.text(folder / "sounds.json", description.read_text(encoding="utf-8"))
        self.text(folder / "sounds.json.meta", TEXT_META.format(guid=deterministic_guid("iamfish_audio/sounds.json")))
        media = json.loads(description.read_text(encoding="utf-8"))["media"]
        for item in media:
            name = f"{item['id']}.ogg"
            self.copy(self.sounds / "media" / name, folder / name)
            load = STREAM if item["seconds"] > STREAM_SECONDS else IN_MEMORY
            self.text(folder / f"{name}.meta", CLIP_META.format(guid=deterministic_guid(f"iamfish_audio/{name}"), load=load))
        wanted = {str(item["id"]) for item in media}
        for path in folder.glob("*.ogg"):
            if path.stem not in wanted:
                self.remove(path)

    def copy(self, source: Path, target: Path) -> None:
        if target.is_file() and target.stat().st_size == source.stat().st_size and target.stat().st_mtime >= source.stat().st_mtime:
            return
        self.note(target)
        if self.apply:
            shutil.copyfile(source, target)

    def settings(self) -> None:
        path = self.project / "ProjectSettings/AudioManager.asset"
        content = path.read_text(encoding="utf-8")
        for name, value in SETTINGS.items():
            content, count = re.subn(rf"(?m)^(  {name}: ).*$", rf"\g<1>{value}", content)
            if count != 1:
                raise InstallError(f"AudioManager.asset has no {name}")
        self.text(path, content)

    def banks(self) -> None:
        """The player does not read the banks. Remove only copies of files that the original game still has."""
        for path in sorted((self.project / BANKS).rglob("*")):
            original = ORIGINAL_BANKS / path.relative_to(self.project / BANKS)
            if path.is_file() and path.suffix != ".meta" and original.is_file() and original.stat().st_size == path.stat().st_size:
                self.remove(path)


def missing_input(project: Path, sounds: Path) -> str | None:
    if not (project / WWISE / "AkSoundEnginePINVOKE.cs").is_file():
        return f"{project} is not a prepared project (run scripts/prepare_unity_project.py)"
    if not (sounds / "sounds.json").is_file():
        return f"no converted sounds in {sounds} (run scripts/wwise/convert_banks.py)"
    return None


def install(project: Path, sounds: Path = REPO / "generated/wwise", apply: bool = True) -> list[str]:
    """Bring the project up to date and return the changed files. Raises InstallError when it cannot."""
    reason = missing_input(project, sounds)
    if reason:
        raise InstallError(reason)
    return Installer(project, sounds, apply).run()


def install_for_build(project: Path) -> None:
    """What the player builds call. Converts the banks first when that was never done."""
    sounds = REPO / "generated/wwise"
    if not (sounds / "sounds.json").is_file():
        for script in ("fetch_tools.py", "convert_banks.py"):
            if subprocess.run([sys.executable, str(REPO / "scripts/wwise" / script)], check=False).returncode:
                raise InstallError(f"scripts/wwise/{script} failed")
    changes = install(project, sounds)
    print(f"[install_game_audio] {len(changes)} files written")


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    parser.add_argument("--sounds", type=Path, default=REPO / "generated/wwise")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    options = parse_arguments(argv)
    try:
        changes = install(options.project.resolve(), options.sounds, options.apply)
    except (InstallError, OSError) as error:
        print(f"[install_game_audio] {error}", file=sys.stderr)
        return 2
    report = REPO / "generated/game-audio-install.json"
    report.write_text(json.dumps({"applied": options.apply, "changes": changes}, indent=1), encoding="utf-8")
    print(f"[install_game_audio] {len(changes)} files {'written' if options.apply else 'pending'} -> {report}")
    return 1 if changes and not options.apply else 0


if __name__ == "__main__":
    sys.exit(main())
