"""Tests for scripts/install_switch_runtime.py on synthetic Unity projects in temp folders.

Never runs against generated/unity_project. The LocalPlatform.cs fixture holds only the lines
that the save anchors need, written here for the test.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "scripts"))
from android_runtime.installer import exit_code as android_exit_code  # noqa: E402
from android_runtime.installer import install_android_runtime  # noqa: E402
from android_runtime_fixture import make_project, write  # noqa: E402
from switch_install.fixes import LOCAL_PLATFORM_REL, RUNTIME_REL  # noqa: E402
from switch_install.installer import exit_code, install_switch_runtime  # noqa: E402

LOCAL_PLATFORM = """using System;
using System.IO;
using Newtonsoft.Json;
using UnityEngine;

public class LocalPlatform
{
\tprivate string GeneratePath(int saveslot)
\t{
\t\treturn Path.Combine(Application.persistentDataPath, "SaveData", $"_SaveData_{saveslot}.sav");
\t}

\tprivate bool LoadFromFile(int saveslot)
\t{
\t\tstring path = GeneratePath(saveslot);
\t\tif (File.Exists(path))
\t\t{
\t\t\ttry
\t\t\t{
\t\t\t\tstring value = File.ReadAllText(path);
\t\t\t\treturn true;
\t\t\t}
\t\t\tcatch (Exception ex)
\t\t\t{
\t\t\t\tDebug.LogError($"Failed to load from {path}: {ex}");
\t\t\t}
\t\t}
\t\treturn false;
\t}

\tprivate bool WriteToFile(int saveslot)
\t{
\t\tstring path = GeneratePath(saveslot);
\t\tFile.WriteAllText(path, JsonConvert.SerializeObject(_saveData[saveslot]));
\t\treturn true;
\t}

\tpublic bool SaveDataExistsForSlot(int saveslot)
\t{
\t\treturn File.Exists(GeneratePath(saveslot));
\t}

\tpublic void ClearSaveData(int saveslot)
\t{
\t\tstring path = GeneratePath(saveslot);
\t\ttry
\t\t{
\t\t\tif (File.Exists(path))
\t\t\t{
\t\t\t\tFile.Delete(path);
\t\t\t}
\t\t}
\t\tcatch (Exception ex)
\t\t{
\t\t\tDebug.LogError($"Failed to delete {path}: {ex}");
\t\t}
\t}
}
"""


class SwitchInstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="iamfish-switch-install-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _project(self, name: str, local_platform: str = LOCAL_PLATFORM) -> Path:
        root = self.tmp / name
        make_project(root)
        write(root / LOCAL_PLATFORM_REL, local_platform)
        return root

    def _digest(self, root: Path) -> str:
        digest = hashlib.sha256()
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def test_check_reports_pending_and_writes_nothing(self) -> None:
        project = self._project("check")
        before = self._digest(project)
        report = install_switch_runtime(project, apply=False)
        self.assertEqual(exit_code(report), 1)
        self.assertEqual(self._digest(project), before)
        statuses = {fix["fix_id"]: fix["status"] for fix in report["fixes"]}
        self.assertEqual(statuses, {"switch_runtime_files": "pending", "switch_save_bridge": "pending"})

    def test_apply_installs_files_meta_and_patches(self) -> None:
        project = self._project("apply")
        report = install_switch_runtime(project, apply=True)
        self.assertEqual(exit_code(report), 0)
        runtime = project / RUNTIME_REL
        self.assertTrue((runtime / "IamFishSwitchFiles.cs").is_file())
        self.assertTrue((runtime / "IamFishSwitchFiles.cs.meta").is_file())
        patched = (project / LOCAL_PLATFORM_REL).read_text(encoding="utf-8")
        self.assertIn("IAF.Switch.IamFishSwitchFiles.Delete(path);", patched)
        self.assertNotIn("File.Delete(path);", patched)
        self.assertIn("string value = IAF.Switch.IamFishSwitchFiles.ReadAllText(path);", patched)

    def test_apply_is_idempotent(self) -> None:
        project = self._project("idempotent")
        install_switch_runtime(project, apply=True)
        after_first = self._digest(project)
        report = install_switch_runtime(project, apply=True)
        self.assertEqual(exit_code(report), 0)
        self.assertEqual(self._digest(project), after_first)
        self.assertEqual({fix["status"] for fix in report["fixes"]}, {"installed"})

    def test_missing_save_anchor_blocks_and_writes_nothing_to_local_platform(self) -> None:
        broken = LOCAL_PLATFORM.replace("\t\t\t\tFile.Delete(path);\n", "\t\t\t\tRemoved();\n")
        project = self._project("anchor", broken)
        report = install_switch_runtime(project, apply=True)
        self.assertEqual(exit_code(report), 2)
        bridge = next(fix for fix in report["fixes"] if fix["fix_id"] == "switch_save_bridge")
        self.assertEqual(bridge["status"], "anchor_missing")
        self.assertEqual((project / LOCAL_PLATFORM_REL).read_text(encoding="utf-8"), broken)

    def test_foreign_file_with_runtime_name_is_a_conflict(self) -> None:
        project = self._project("conflict")
        write(project / RUNTIME_REL / "IamFishSwitchFiles.cs", "// someone else's file\n")
        report = install_switch_runtime(project, apply=True)
        self.assertEqual(exit_code(report), 2)
        runtime = next(fix for fix in report["fixes"] if fix["fix_id"] == "switch_runtime_files")
        self.assertEqual(runtime["status"], "conflict")
        self.assertEqual((project / RUNTIME_REL / "IamFishSwitchFiles.cs").read_text(), "// someone else's file\n")

    def test_invalid_project_is_rejected_before_anything_is_written(self) -> None:
        empty = self.tmp / "empty"
        empty.mkdir()
        with self.assertRaises(ValueError):
            install_switch_runtime(empty, apply=True)
        self.assertEqual(list(empty.iterdir()), [])

    def test_switch_and_android_installers_coexist_in_either_order(self) -> None:
        results = {}
        for order in ("android-first", "switch-first"):
            project = self._project(order)
            for step in (("android", "switch") if order == "android-first" else ("switch", "android")):
                if step == "android":
                    report = install_android_runtime(project, apply=True)
                    self.assertEqual(android_exit_code(report), 0, step)
                else:
                    report = install_switch_runtime(project, apply=True)
                    self.assertEqual(exit_code(report), 0, step)
            self.assertEqual(android_exit_code(install_android_runtime(project, apply=False)), 0)
            self.assertEqual(exit_code(install_switch_runtime(project, apply=False)), 0)
            results[order] = self._digest(project)
        self.assertEqual(results["android-first"], results["switch-first"])


if __name__ == "__main__":
    unittest.main()
