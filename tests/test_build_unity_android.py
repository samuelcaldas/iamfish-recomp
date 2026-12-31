#!/usr/bin/env python3
"""Offline unit tests for the Android APK build wrapper and its prerequisite inventory.

Purpose:
    Covers `scripts/build_unity_android.py`, `scripts/android_prerequisites.py` and the editor class
    `scripts/unity_android/IamFishAndroidBuild.cs`. Nothing starts Unity, Gradle or Docker. The
    Roslyn test compiles the editor class with the editor's own compiler when the editor is installed,
    and skips otherwise.

Usage:
    /home/samuelcaldas/source/repos/iamfish/.venv/bin/python -m unittest tests.test_build_unity_android -v
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import android_prerequisites as prereq  # noqa: E402
import build_unity_android as android  # noqa: E402
import build_unity_linux as linux  # noqa: E402
import iamfish_storage as storage  # noqa: E402

CS_SOURCE = SCRIPTS / "unity_android" / "IamFishAndroidBuild.cs"
EDITOR = Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor"
PLAYER = EDITOR / "Data/PlaybackEngines/AndroidPlayer"
ROSLYN_DIR = EDITOR / "Data/Tools/Roslyn"
NETSTANDARD = EDITOR / "Data/NetStandard"
COMPAT_LIBS = storage.FAST / "cache/compat/focal/usr/lib/x86_64-linux-gnu"


def build_fake_editor(root: Path, ndk: str = "19.0.5232133", jdk: str = "1.8.0") -> Path:
    """A minimal editor tree with every file the inventory looks for."""
    player = root / "Data/PlaybackEngines/AndroidPlayer"
    files = {
        "Unity": "",
        "Data/il2cpp/build/keep": "",
        "Data/PlaybackEngines/AndroidPlayer/SDK/platforms/android-30/android.jar": "",
        "Data/PlaybackEngines/AndroidPlayer/SDK/build-tools/30.0.2/aapt2": "",
        "Data/PlaybackEngines/AndroidPlayer/SDK/build-tools/30.0.2/zipalign": "",
        "Data/PlaybackEngines/AndroidPlayer/SDK/build-tools/30.0.2/apksigner": "",
        "Data/PlaybackEngines/AndroidPlayer/SDK/platform-tools/adb": "",
        "Data/PlaybackEngines/AndroidPlayer/Tools/gradle/lib/gradle-base-services-5.6.4.jar": "",
        "Data/PlaybackEngines/AndroidPlayer/Variations/il2cpp/Development/Libs/arm64-v8a/libunity.so": "",
        "Data/PlaybackEngines/AndroidPlayer/NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/clang": "",
        "Data/PlaybackEngines/AndroidPlayer/OpenJDK/bin/java": "",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (player / "NDK").mkdir(parents=True, exist_ok=True)
    (player / "NDK/source.properties").write_text(f"Pkg.Desc = Android NDK\nPkg.Revision = {ndk}\n")
    (player / "OpenJDK/release").write_text(f'JAVA_VERSION="{jdk}"\n')
    return root


def build_fake_project(root: Path, scenes: int = 3, version: str = "2020.3.9f1") -> Path:
    settings = root / "ProjectSettings"
    settings.mkdir(parents=True, exist_ok=True)
    (settings / "ProjectVersion.txt").write_text(f"m_EditorVersion: {version}\n")
    body = "".join("  - enabled: 1\n    path: Assets/Scenes/S%d.unity\n" % index for index in range(scenes))
    (settings / "EditorBuildSettings.asset").write_text("m_Scenes:\n" + body)
    (root / "Assets").mkdir(exist_ok=True)
    (root / "Packages").mkdir(exist_ok=True)
    return root


def make_apk(path: Path, names: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, b"x")
    return path


GOOD_APK_ENTRIES = ["lib/arm64-v8a/libunity.so", "lib/arm64-v8a/libil2cpp.so", "lib/arm64-v8a/libmain.so",
                    "AndroidManifest.xml", "classes.dex"]


class ArgumentsTests(unittest.TestCase):
    def test_defaults_match_the_size_policy(self) -> None:
        args = android.parse_args(["--check-only"])
        self.assertEqual(args.scenes, "all")
        self.assertEqual(args.max_obb_gib, 2.0)

    def test_a_build_needs_a_choice_of_scenes(self) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            android.parse_args(["--kind", "release"])
        self.assertEqual(android.parse_args(["--scenes", "test"]).scenes, android.TEST_SCENES)
        self.assertEqual(android.parse_args(["--scenes", "all"]).scenes, "all")

    def test_rejects_non_positive_limits(self) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            android.parse_args(["--max-obb-gib", "0"])
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            android.parse_args(["--build-timeout", "-1"])

    def test_rejects_malformed_scene_spec(self) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            android.parse_args(["--scenes", "Bootstrap,Gold"])
        self.assertEqual(android.parse_args(["--scenes", "0,2,5"]).scenes, "0,2,5")


class SizingTests(unittest.TestCase):
    def test_scene_selection_ignores_out_of_range_indices(self) -> None:
        self.assertEqual(android.selected_scene_count("all", 21), 21)
        self.assertEqual(android.selected_scene_count("0,2,99", 21), 2)

    def test_obb_projection_scales_with_selected_scenes(self) -> None:
        self.assertEqual(android.projected_obb_bytes(100, 21, 21), 100)
        self.assertEqual(android.projected_obb_bytes(100, 7, 21), 33)
        self.assertEqual(android.projected_obb_bytes(100, 0, 0), 100)

    def test_needed_space_adds_library_only_on_first_import(self) -> None:
        first = prereq.estimate_needed_bytes(10 * prereq.GIB, library_present=False)
        again = prereq.estimate_needed_bytes(10 * prereq.GIB, library_present=True)
        self.assertEqual(first - again, prereq.LIBRARY_ESTIMATE_BYTES)
        self.assertEqual(again, 2 * 10 * prereq.GIB + prereq.TOOLING_SLACK_BYTES)


class PrerequisiteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def failing(self, editor: Path) -> set[str]:
        return {check.name for check in prereq.tool_checks(editor) if not check.passed}

    def test_complete_tree_passes(self) -> None:
        self.assertEqual(self.failing(build_fake_editor(self.root / "ed")), set())

    def test_ndk_must_be_r19(self) -> None:
        self.assertIn("ndk_r19", self.failing(build_fake_editor(self.root / "ed", ndk="21.4.7075529")))

    def test_jdk_must_be_8(self) -> None:
        self.assertIn("jdk_8", self.failing(build_fake_editor(self.root / "ed", jdk="11.0.2")))

    def test_missing_arm64_runtime_is_reported(self) -> None:
        editor = build_fake_editor(self.root / "ed")
        (editor / "Data/PlaybackEngines/AndroidPlayer/Variations/il2cpp/Development/Libs/arm64-v8a/libunity.so").unlink()
        self.assertIn("il2cpp_development_arm64", self.failing(editor))

    def test_missing_gradle_is_reported(self) -> None:
        editor = build_fake_editor(self.root / "ed")
        (editor / "Data/PlaybackEngines/AndroidPlayer/Tools/gradle/lib/gradle-base-services-5.6.4.jar").unlink()
        self.assertIn("gradle_bundled", self.failing(editor))

    def test_host_checks_block_on_space_licence_and_bwrap(self) -> None:
        checks = {c.name: c for c in prereq.host_checks(self.root / "no.ulf", 1, 2, None)}
        self.assertFalse(checks["bwrap"].passed)
        self.assertFalse(checks["unity_licence"].passed)
        self.assertFalse(checks["storage_free"].passed)

    def test_project_checks_read_version_and_scenes(self) -> None:
        project = build_fake_project(self.root / "proj", scenes=4)
        checks = {c.name: c for c in prereq.project_checks(project)}
        self.assertTrue(checks["project_editor_version"].passed)
        self.assertTrue(checks["project_enabled_scenes"].passed)
        self.assertIn("enabled scenes=4", checks["project_enabled_scenes"].detail)
        stale = build_fake_project(self.root / "old", version="2019.4.1f1")
        self.assertFalse({c.name: c for c in prereq.project_checks(stale)}["project_editor_version"].passed)


class ArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.output = Path(self.tmp.name)
        self.editor = Path(self.tmp.name) / "no-editor"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def verify(self, obb_bytes: int | None, names: list[str] = GOOD_APK_ENTRIES, limit: int = 2 * prereq.GIB) -> dict:
        make_apk(self.output / android.APK_NAME, names)
        if obb_bytes is not None:
            (self.output / "IAmFish.main.obb").write_bytes(b"\0" * obb_bytes)
        return android.verify_artifacts(self.output, limit, self.editor)

    def test_good_arm64_build_has_no_errors(self) -> None:
        result = self.verify(1024)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["apk"]["abis"], ["arm64-v8a"])

    def test_missing_il2cpp_is_an_error(self) -> None:
        names = [n for n in GOOD_APK_ENTRIES if "il2cpp" not in n]
        self.assertTrue(any("native libraries" in e for e in self.verify(1024, names)["errors"]))

    def test_other_abi_is_an_error(self) -> None:
        names = GOOD_APK_ENTRIES + ["lib/armeabi-v7a/libunity.so"]
        self.assertTrue(any("other ABIs" in e for e in self.verify(1024, names)["errors"]))

    def test_obb_over_limit_is_an_error(self) -> None:
        errors = self.verify(3 * prereq.GIB // 2, limit=prereq.GIB)["errors"]
        self.assertTrue(any("exceeds" in e for e in errors))

    def test_missing_obb_is_an_error(self) -> None:
        self.assertTrue(any("expected one main OBB" in e for e in self.verify(None)["errors"]))

    def test_badging_without_aapt2_reports_instead_of_raising(self) -> None:
        apk = make_apk(self.output / "a.apk", GOOD_APK_ENTRIES)
        self.assertIn("aapt2 not found", android.badging(self.editor, apk)["error"])

    def test_android_failure_lines_find_gradle_and_il2cpp(self) -> None:
        log = self.output / "build.log"
        log.write_text("ok line\nError while running Gradle: exit 1\nil2cpp.exe failed with code 1\nplain\n")
        found = android.android_failure_lines(log)
        self.assertEqual(len(found), 2)


class LogParsingTests(unittest.TestCase):
    def test_android_tag_drives_the_build_summary(self) -> None:
        log = Path(tempfile.mkdtemp()) / "build.log"
        log.write_text("[IamFishAndroidBuild] BuildSummary result=Succeeded totalErrors=0 totalWarnings=0\n")
        audit = linux.parse_unity_build_log(log, tag="IamFishAndroidBuild")
        self.assertEqual(audit["build_summary_result"], "Succeeded")
        self.assertEqual(audit["build_errors"], [])

    def test_linux_tag_is_still_the_default(self) -> None:
        log = Path(tempfile.mkdtemp()) / "build.log"
        log.write_text("[IamFishLinuxBuild] BuildSummary result=Failed totalErrors=2\n")
        audit = linux.parse_unity_build_log(log)
        self.assertEqual(audit["build_summary_result"], "Failed")
        self.assertTrue(any("BuildSummary result=Failed" in e for e in audit["build_errors"]))

    def test_android_log_is_not_read_with_linux_tag(self) -> None:
        log = Path(tempfile.mkdtemp()) / "build.log"
        log.write_text("[IamFishAndroidBuild] BuildSummary result=Succeeded totalErrors=0\n")
        self.assertIsNone(linux.parse_unity_build_log(log)["build_summary_result"])


class StorageTargetTests(unittest.TestCase):
    def test_linux_library_key_is_unchanged(self) -> None:
        project = Path(tempfile.mkdtemp())
        import hashlib
        key = hashlib.sha256(str(project.resolve()).encode()).hexdigest()[:12]
        self.assertEqual(storage.library(project), storage.FAST / "cache/unity/2020.3.9f1" / key / "Library")
        self.assertEqual(storage.library(project, storage.LINUX_TARGET), storage.library(project))

    def test_android_library_is_separate_from_linux(self) -> None:
        project = Path(tempfile.mkdtemp())
        self.assertNotEqual(storage.library(project, storage.ANDROID_TARGET), storage.library(project))

    def test_android_settings_bend_characters_on_the_processor(self) -> None:
        project, target = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()) / "settings"
        (project / "ProjectSettings").mkdir()
        source = project / "ProjectSettings/ProjectSettings.asset"
        source.write_text("PlayerSettings:\n  gpuSkinning: 1\n  other: 1\n")
        time = project / "ProjectSettings/TimeManager.asset"
        time.write_text("TimeManager:\n  Maximum Allowed Timestep: 0.33333334\n  m_TimeScale: 1\n")
        with mock.patch.object(storage, "check"):
            android.copy_project_settings(project, target)
        self.assertEqual((target / "ProjectSettings.asset").read_text(), "PlayerSettings:\n  gpuSkinning: 0\n  other: 1\n")
        self.assertIn("gpuSkinning: 1", source.read_text())
        self.assertIn("  Maximum Allowed Timestep: 0.05\n", (target / "TimeManager.asset").read_text())
        self.assertIn("0.33333334", time.read_text())

    def test_sandbox_binds_the_override_for_project_settings(self) -> None:
        project = Path(tempfile.mkdtemp())
        overlay = Path(tempfile.mkdtemp())
        settings = Path(tempfile.mkdtemp())
        (project / "ProjectSettings").mkdir()
        logs = Path(tempfile.mkdtemp())
        managed = Path(tempfile.mkdtemp())
        with mock.patch.multiple(storage, ROOT=managed, FAST=managed), \
                mock.patch.object(storage, "check", side_effect=lambda path, *a, **k: Path(path)):
            cmd = storage.local_prefix(project, overlay, logs, None, None, temp="android",
                                       overrides={"ProjectSettings": settings})
        binds = [cmd[i + 1] for i, token in enumerate(cmd) if token == "--bind"]
        self.assertIn(str(settings), binds)
        self.assertNotIn(str(project / "ProjectSettings"), binds)

    def test_builds_share_one_signing_key_folder(self) -> None:
        managed, logs = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        with mock.patch.multiple(storage, ROOT=managed, FAST=managed), \
                mock.patch.object(storage, "check", side_effect=lambda path, *a, **k: Path(path)):
            android_cmd = storage.local_prefix(managed, managed, logs, temp="android")
            linux_cmd = storage.local_prefix(managed, managed, logs)
        self.assertIn(str(Path.home() / ".android"), android_cmd)
        self.assertNotIn(str(Path.home() / ".android"), linux_cmd)


class EditorContractTests(unittest.TestCase):
    """The Python side and the editor class must agree on names, paths and the log tag."""

    def setUp(self) -> None:
        self.source = CS_SOURCE.read_text(encoding="utf-8")

    def test_output_path_and_arguments_match(self) -> None:
        self.assertIn(f'"/work/build_out/{android.APK_NAME}"', self.source)
        flags = android.unity_flags("all")
        self.assertIn("-iamfishAndroidOutput", flags)
        self.assertIn("-iamfishAndroidOutput", self.source)
        self.assertIn("-iamfishBuildScenes", flags)
        self.assertIn("IamFishAndroidBuild.BuildAndroidPlayer", flags)
        self.assertIn("public static void BuildAndroidPlayer()", self.source)

    def test_target_and_settings_are_android_scoped(self) -> None:
        self.assertIn("EditorUserBuildSettings.activeBuildTarget != BuildTarget.Android", self.source)
        self.assertIn("ScriptingImplementation.IL2CPP", self.source)
        self.assertIn("AndroidArchitecture.ARM64", self.source)
        self.assertIn("GraphicsDeviceType.OpenGLES3", self.source)
        self.assertNotIn("GraphicsDeviceType.Vulkan", self.source)
        self.assertIn("AndroidSdkVersions.AndroidApiLevel30", self.source)
        self.assertIn("MobileTextureSubtarget.ASTC", self.source)
        self.assertIn("useAPKExpansionFiles = true", self.source)
        self.assertIn("bundleVersionCode = Math.Max(1, ", self.source)

    def test_log_tag_matches_the_parser(self) -> None:
        self.assertIn('"[IamFishAndroidBuild]"', self.source)
        self.assertIn("tag=\"IamFishAndroidBuild\"", (SCRIPTS / "build_unity_android.py").read_text())

    def test_linux_build_never_targets_android(self) -> None:
        linux_source = (SCRIPTS / "prepare_unity_project.py").read_text(encoding="utf-8")
        self.assertNotIn("BuildTarget.Android", linux_source)

    def test_editor_class_avoids_android_only_namespace(self) -> None:
        self.assertIsNone(re.search(r"using\s+UnityEditor\.Android", self.source))

    @unittest.skipUnless(ROSLYN_DIR.is_dir() and COMPAT_LIBS.is_dir(), "Unity 2020.3.9f1 editor not installed")
    def test_editor_class_compiles_with_the_editor_compiler(self) -> None:
        stub = Path(tempfile.mkdtemp()) / "IamFishUrpSetup.cs"
        stub.write_text("public static class IamFishUrpSetup { public static void ConfigureUrp() {} }\n")
        refs = [f"-r:{NETSTANDARD / 'ref/2.0.0/netstandard.dll'}"]
        for folder in ("compat/2.0.0/shims/netstandard", "compat/2.0.0/shims/netfx", "Extensions/2.0.0"):
            refs += [f"-r:{path}" for path in sorted((NETSTANDARD / folder).glob("*.dll"))]
        refs += [f"-r:{EDITOR / 'Data/Managed/UnityEditor.dll'}"]
        refs += [f"-r:{path}" for path in sorted((EDITOR / "Data/Managed/UnityEngine").glob("*.dll"))]
        env = dict(os.environ, LD_LIBRARY_PATH=str(COMPAT_LIBS), DOTNET_SYSTEM_GLOBALIZATION_INVARIANT="1")
        for define in ([], ["-define:UNITY_ANDROID"]):
            out = Path(tempfile.mkdtemp()) / "check.dll"
            proc = subprocess.run(
                [str(ROSLYN_DIR / "csc"), "-nologo", "-noconfig", "-nostdlib+", "-langversion:8.0", "-target:library",
                 *define, f"-out:{out}", *refs, str(CS_SOURCE), str(stub)],
                capture_output=True, text=True, env=env, cwd=str(ROSLYN_DIR), check=False, timeout=300)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class CheckOnlyRunTests(unittest.TestCase):
    def test_check_only_writes_a_blocked_report_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "managed"
            root.mkdir()
            report = Path(tmp) / "report.json"
            project = Path(tmp) / "empty-project"
            project.mkdir()
            with mock.patch.object(storage, "ROOT", root), \
                    mock.patch.object(android, "payload_bytes", return_value=(0, "test")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                code = android.main(["--check-only", "--project-dir", str(project), "--report", str(report)])
            data = json.loads(report.read_text())
            self.assertEqual(code, 2)
            self.assertEqual(data["status"], "BLOCKED")
            self.assertIn("project_editor_version", [c["name"] for c in data["blocked"]])
            self.assertEqual(list(root.iterdir()), [], "check-only must not create storage directories")


class RuntimeFixTests(unittest.TestCase):
    def test_build_stops_when_a_runtime_fix_lost_its_anchor(self) -> None:
        report = {"ok": False, "fixes": [{"fix_id": "link_xml", "status": "applied"},
                                         {"fix_id": "rewired_android_platform", "status": "anchor_missing"}]}
        with mock.patch.object(android, "install_android_runtime", return_value=report) as install:
            with self.assertRaisesRegex(linux.PreconditionError, "rewired_android_platform: anchor_missing"):
                android.install_runtime_fixes(Path("project"))
        install.assert_called_once_with(Path("project"), apply=True)

    def test_every_fix_is_applied_before_the_build(self) -> None:
        with mock.patch.object(android, "install_android_runtime", return_value={"ok": True, "fixes": []}):
            android.install_runtime_fixes(Path("project"))


if __name__ == "__main__":
    unittest.main()
