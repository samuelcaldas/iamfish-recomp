"""Compile and run the Switch C# runtime harness with csc (C# 8) and the .NET runtime.

Skips cleanly when `dotnet` or the Roslyn csc.dll or the reference pack is missing.
Runs entirely in a temporary directory; nothing is written into the repository.
"""
from __future__ import annotations

import glob
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUNTIME_DIR = REPO / "scripts" / "switch_runtime"
HARNESS = RUNTIME_DIR / "tests" / "SwitchRuntimeHarness.cs"
DOTNET_ROOT = Path("/usr/lib/dotnet")


def _find_csc() -> Path | None:
    matches = sorted(glob.glob(str(DOTNET_ROOT / "sdk" / "*" / "Roslyn" / "bincore" / "csc.dll")))
    return Path(matches[-1]) if matches else None


def _find_reference_dir() -> tuple[Path, str] | None:
    packs = sorted(glob.glob(str(DOTNET_ROOT / "packs" / "Microsoft.NETCore.App.Ref" / "*" / "ref" / "net*")))
    if not packs:
        return None
    ref_dir = Path(packs[-1])
    return ref_dir, ref_dir.parent.parent.name


class SwitchCSharpRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dotnet = shutil.which("dotnet")
        self.csc = _find_csc()
        self.refs = _find_reference_dir()
        if self.dotnet is None or self.csc is None or self.refs is None:
            self.skipTest("dotnet, csc.dll or the .NET reference pack is not installed")

    def test_runtime_harness_passes(self) -> None:
        ref_dir, framework_version = self.refs
        with tempfile.TemporaryDirectory(prefix="iamfish-switch-csharp-") as work:
            out = Path(work)
            sources = sorted(str(p) for p in RUNTIME_DIR.glob("*.cs")) + [str(HARNESS)]
            refs = [f"-r:{p}" for p in sorted(ref_dir.glob("*.dll"))]
            compile_cmd = [
                self.dotnet, str(self.csc), "-nologo", "-noconfig", "-nostdlib", "-nullable-",
                "-langversion:8.0", "-warnaserror+", "-target:exe", f"-out:{out / 'harness.dll'}",
                *refs, *sources,
            ]
            compiled = subprocess.run(compile_cmd, capture_output=True, text=True, timeout=300, check=False)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            config = {"runtimeOptions": {
                "tfm": "net" + framework_version.rsplit(".", 1)[0],
                "framework": {"name": "Microsoft.NETCore.App", "version": framework_version},
                "rollForward": "LatestPatch",
            }}
            (out / "harness.runtimeconfig.json").write_text(json.dumps(config), encoding="utf-8")
            ran = subprocess.run([self.dotnet, str(out / "harness.dll"), str(out / "data")],
                                 capture_output=True, text=True, timeout=120, check=False)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertIn("failures: 0", ran.stdout)


if __name__ == "__main__":
    unittest.main()
