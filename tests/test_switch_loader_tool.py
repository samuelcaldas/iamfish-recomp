"""Tests of scripts/switch/report_symbols.py on synthetic shared objects (no compiler needed)."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import switch_elf_writer as writer  # noqa: E402

TOOL = ROOT / "scripts" / "switch" / "report_symbols.py"


class ReportSymbolsTests(unittest.TestCase):
    def run_tool(self, *libraries):
        with tempfile.TemporaryDirectory(prefix="iamfish-report-") as tmp:
            paths = []
            for name, data in libraries:
                path = Path(tmp) / name
                path.write_bytes(data)
                paths.append(str(path))
            output = Path(tmp) / "report.json"
            completed = subprocess.run([sys.executable, str(TOOL), *paths, "--output", str(output)],
                                       capture_output=True, text=True, timeout=120)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn(str(output), completed.stdout)
            return json.loads(output.read_text(encoding="utf-8"))["libraries"]

    def test_reports_relocations_needed_and_undefined(self):
        spec = writer.SoSpec(
            symbols=[writer.Sym("f", True, 0x1100), writer.Sym("ext", False, 0, writer.STB_GLOBAL),
                     writer.Sym("weak_ext", False, 0, writer.STB_WEAK)],
            rela=[writer.Rel(0x2100, 1027, 0, 0x1100), writer.Rel(0x2108, 1025, 2, 0)],
            jmprel=[writer.Rel(0x2110, 1026, 2, 0)],
            needed=["libc.so"],
            init_array=[0x1100],
        )
        (report,) = self.run_tool(("libsynth.so", writer.build(spec)))
        self.assertTrue(report["is_aarch64"])
        self.assertEqual(report["needed"], ["libc.so"])
        self.assertEqual(report["soname"], "libsynth.so")
        self.assertEqual(report["relocations"], {"R_AARCH64_RELATIVE": 2, "R_AARCH64_GLOB_DAT": 1,
                                                 "R_AARCH64_JUMP_SLOT": 1})
        names = sorted(s["name"] for s in report["undefined_symbols"])
        self.assertEqual(names, ["ext", "weak_ext"])
        self.assertEqual(report["unsupported_dynamic_tags"], [])
        self.assertFalse(report["has_pt_tls"])

    def test_flags_packed_relocations_and_tls(self):
        spec = writer.SoSpec(symbols=[writer.Sym("f", True, 0x1100)], tls=True,
                             extra_dyn=[(0x60000011, 0)])
        (report,) = self.run_tool(("packed.so", writer.build(spec)))
        self.assertTrue(report["has_pt_tls"])
        self.assertEqual(report["unsupported_dynamic_tags"], ["DT_ANDROID_RELA"])

    def test_missing_library_fails(self):
        completed = subprocess.run([sys.executable, str(TOOL), "/nonexistent/libx.so", "--output",
                                    str(Path(tempfile.gettempdir()) / "iamfish-never.json")],
                                   capture_output=True, text=True, timeout=60)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("missing library", completed.stderr)


if __name__ == "__main__":
    unittest.main()
