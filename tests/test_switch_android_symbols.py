"""Tests for the Switch Android symbol gate (scripts/switch/audit_symbols.py and helpers)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "switch"))

import audit_symbols  # noqa: E402
from android_imports import classify, owner_of  # noqa: E402
from export_tables import ExportEntry, index_entries, parse_source, strip_comments  # noqa: E402

LIBS_ENV = os.environ.get("IAMFISH_ANDROID_LIBS_DIR", "")


class ClassifyTest(unittest.TestCase):
    def test_bionic_versioned_symbols_are_libc(self):
        self.assertEqual(classify("strlen", "LIBC"), "libc")

    def test_libm_and_libdl_win_over_bionic_version(self):
        self.assertEqual(classify("sinf", "LIBC"), "libm")
        self.assertEqual(classify("dlopen", "LIBC"), "libdl")

    def test_liblog_android_and_graphics_groups(self):
        self.assertEqual(classify("__android_log_print", ""), "liblog")
        self.assertEqual(classify("ALooper_wake", ""), "libandroid")
        self.assertEqual(classify("eglSwapBuffers", ""), "EGL")
        self.assertEqual(classify("glDrawArrays", ""), "GLES")
        self.assertEqual(classify("slCreateEngine", ""), "OpenSLES")

    def test_cxx_and_zlib(self):
        self.assertEqual(classify("_ZNSt3__1", ""), "cxx")
        self.assertEqual(classify("inflateInit2_", ""), "zlib")

    def test_unknown_name_is_unclassified(self):
        self.assertEqual(classify("frobnicate", ""), "unclassified")

    def test_only_graphics_and_audio_are_owned_by_game(self):
        self.assertEqual(owner_of("EGL"), "game")
        self.assertEqual(owner_of("GLES"), "game")
        self.assertEqual(owner_of("OpenSLES"), "game")
        self.assertEqual(owner_of("libc"), "android")
        self.assertEqual(owner_of("zlib"), "android")


class ExportParsingTest(unittest.TestCase):
    def test_literal_entries_are_implemented(self):
        entries = parse_source('static const X t[] = { {"strlen", (const void *)strlen}, };', "a.c")
        self.assertEqual([(e.name, e.kind) for e in entries], [("strlen", "implemented")])

    def test_stub_macro_is_a_stub(self):
        entries = parse_source("ANDROID_STUB(ALooper_wake)\nANDROID_STUB(ASensor_getName)\n", "stubs.def")
        self.assertEqual([(e.name, e.kind) for e in entries],
                         [("ALooper_wake", "stub"), ("ASensor_getName", "stub")])

    def test_comments_are_not_counted(self):
        text = '/* {"fake", (const void *)x} */\n// {"also_fake", (const void *)y}\n{"real", (const void *)z}'
        names = [e.name for e in parse_source(text, "a.c")]
        self.assertEqual(names, ["real"])
        self.assertNotIn("fake", strip_comments(text))

    def test_served_java_members_are_not_exports(self):
        text = '{"getFilesDir", "()Ljava/io/File;", 0, get_files_dir},'
        self.assertEqual(parse_source(text, "served.c"), [])

    def test_stub_err_macro_is_a_stub(self):
        entries = parse_source("ANDROID_STUB_ERR(socket)\n", "stubs.def")
        self.assertEqual([(e.name, e.kind) for e in entries], [("socket", "stub")])

    def test_inc_tables_are_scanned_when_suffix_is_listed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "android_exports_libc.inc").write_text('{"strlen", (const void *)strlen},\n', encoding="utf-8")
            entries = audit_symbols.scan_tree(Path(tmp), (".inc",))
            self.assertEqual([e.name for e in entries], ["strlen"])

    def test_macro_template_entries_are_not_counted(self):
        entries = parse_source('#define ANDROID_STUB(name) {#name, stub_##name},', "a.h")
        self.assertEqual(entries, [])

    def test_duplicate_names_are_reported_and_first_wins(self):
        first = ExportEntry("x", "implemented", "a.c")
        second = ExportEntry("x", "stub", "b.def")
        index, duplicates = index_entries([first, second])
        self.assertEqual(index["x"], first)
        self.assertEqual(duplicates, ["x"])


class ResolveTest(unittest.TestCase):
    def test_missing_android_symbol_fails(self):
        status = audit_symbols.resolve("nope", "libc", {}, {})
        self.assertEqual(status.status, "missing")

    def test_egl_is_owned_by_game_while_game_table_is_empty(self):
        status = audit_symbols.resolve("eglSwapBuffers", "EGL", {}, {})
        self.assertEqual(status.status, "owned_by_game")

    def test_egl_is_missing_once_game_table_exists(self):
        game = {"eglInitialize": ExportEntry("eglInitialize", "implemented", "x.c")}
        self.assertEqual(audit_symbols.resolve("eglSwapBuffers", "EGL", {}, game).status, "missing")
        self.assertEqual(audit_symbols.resolve("eglInitialize", "EGL", {}, game).status, "implemented")

    def test_stub_status_is_reported_as_stub(self):
        android = {"ALooper_wake": ExportEntry("ALooper_wake", "stub", "android_stubs.def")}
        status = audit_symbols.resolve("ALooper_wake", "libandroid", android, {})
        self.assertEqual(status.status, "stub")

    def test_game_table_is_searched_before_android(self):
        name = "shared"
        android = {name: ExportEntry(name, "implemented", "android/a.c")}
        game = {name: ExportEntry(name, "stub", "game/b.c")}
        self.assertEqual(audit_symbols.resolve(name, "libc", android, game).source, "game/b.c")


class ReportTest(unittest.TestCase):
    def test_summary_counts_each_status(self):
        statuses = [
            audit_symbols.SymbolStatus("a", "libc", "implemented", "x"),
            audit_symbols.SymbolStatus("b", "libc", "stub", "y"),
            audit_symbols.SymbolStatus("c", "libc", "missing", ""),
        ]
        summary = audit_symbols.summarize(statuses)
        self.assertEqual(summary["imports"], 3)
        self.assertEqual(summary["by_status"], {"implemented": 1, "missing": 1, "stub": 1})
        self.assertEqual(summary["missing"], ["c"])
        self.assertEqual(summary["stubs"], ["b"])


class MainTest(unittest.TestCase):
    def test_missing_libs_dir_exits_with_usage_error(self):
        self.assertEqual(audit_symbols.main(["--libs-dir", ""]), 2)

    def test_nonexistent_libs_dir_exits_with_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(audit_symbols.main(["--libs-dir", tmp]), 2)

    @unittest.skipUnless(LIBS_ENV and Path(LIBS_ENV).is_dir(),
                     "set IAMFISH_ANDROID_LIBS_DIR to the Unity il2cpp variation root")
    def test_real_libraries_produce_a_report_with_no_unclassified_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            code = audit_symbols.main(["--libs-dir", LIBS_ENV, "--variants", "Release",
                                       "--out", str(out)])
            report = json.loads(out.read_text(encoding="utf-8"))
        self.assertIn(code, (0, 1))
        libunity = report["variants"]["Release"]["libunity.so"]
        self.assertEqual(libunity["imports"], 353)
        self.assertNotIn("unclassified", libunity["by_origin"])


if __name__ == "__main__":
    unittest.main()
