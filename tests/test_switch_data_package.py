"""Tests for scripts/switch/package_data.py using synthetic APK and OBB zips.

Every archive is built in a temporary directory. Nothing touches the real game files.
"""
from __future__ import annotations

import hashlib
import importlib.util
import contextlib
import io
import json
import shutil
import stat
import struct
import sys
import tempfile
import unittest
import warnings
import zipfile
from collections import namedtuple
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

from switch_package import layout  # noqa: E402
from switch_package.archive_guard import ArchiveRefused, check_name  # noqa: E402
from switch_package.layout import plan_entries  # noqa: E402
from switch_package.writer import write_package  # noqa: E402

_spec = importlib.util.spec_from_file_location("package_data", SCRIPTS / "switch" / "package_data.py")
package_data = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(package_data)


def fake_elf(machine: int = 183, size: int = 64) -> bytes:
    """A 64-bit little-endian ELF header with the given e_machine, padded to `size` bytes."""
    header = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8
    header += struct.pack("<HHI", 3, machine, 1)
    return header.ljust(size, b"\x00")


def write_zip(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def good_apk_entries() -> dict[str, bytes]:
    return {
        "lib/arm64-v8a/libunity.so": fake_elf() + b"unity",
        "lib/arm64-v8a/libil2cpp.so": fake_elf() + b"il2cpp",
        "lib/arm64-v8a/libmain.so": fake_elf() + b"launcher",
        "lib/armeabi/libold.so": fake_elf(40),
        "assets/bin/Data/level0.bin": b"level-zero",
        "classes.dex": b"dex",
    }


class PackageDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="iamfish-switch-package-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = self.tmp / "out" / "iamfish"
        (self.tmp / "out").mkdir()

    def _apk(self, entries: dict[str, bytes], name: str = "app.apk") -> Path:
        return write_zip(self.tmp / name, entries)

    def _run(self, apk: Path, obb: Path | None = None, dry_run: bool = False) -> dict:
        return package_data.run_package(apk, obb, self.out, dry_run, "2026-01-01_000000")

    def _refused(self, apk: Path, obb: Path | None = None) -> None:
        with self.assertRaises(ArchiveRefused):
            self._run(apk, obb)
        self.assertFalse(self.out.exists(), "a refused run must not publish the output")

    def test_builds_tree_with_libraries_assets_and_manifest(self) -> None:
        obb = write_zip(self.tmp / "main.obb", {"movies/intro.bin": b"movie"})
        report = self._run(self._apk(good_apk_entries()), obb)
        self.assertEqual(report["status"], "written")
        self.assertTrue((self.out / "lib" / "libunity.so").is_file())
        self.assertTrue((self.out / "lib" / "libil2cpp.so").is_file())
        self.assertFalse((self.out / "lib" / "libmain.so").exists())
        self.assertFalse((self.out / "lib" / "libold.so").exists())
        self.assertEqual((self.out / "assets" / "bin" / "Data" / "level0.bin").read_bytes(), b"level-zero")
        self.assertEqual((self.out / "movies" / "intro.bin").read_bytes(), b"movie")
        self.assertFalse((self.out / "classes.dex").exists())

    def test_manifest_lists_sizes_and_sha256(self) -> None:
        self._run(self._apk(good_apk_entries()))
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        by_path = {entry["path"]: entry for entry in manifest["files"]}
        payload = (self.out / "assets" / "bin" / "Data" / "level0.bin").read_bytes()
        entry = by_path["assets/bin/Data/level0.bin"]
        self.assertEqual(entry["size"], len(payload))
        self.assertEqual(entry["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(entry["pieces"][0]["path"], "assets/bin/Data/level0.bin")
        self.assertEqual(manifest["file_count"], len(manifest["files"]))

    def test_dry_run_writes_nothing_but_plans(self) -> None:
        report = self._run(self._apk(good_apk_entries()), dry_run=True)
        self.assertEqual(report["status"], "dry-run")
        self.assertFalse(self.out.exists())
        self.assertIn("lib/libunity.so", [item["target"] for item in report["planned"]])

    def test_refuses_existing_output(self) -> None:
        self.out.mkdir(parents=True)
        with self.assertRaises(ArchiveRefused):
            self._run(self._apk(good_apk_entries()))

    def test_refuses_path_traversal_and_absolute_names(self) -> None:
        for bad in ("assets/../../evil.bin", "/etc/evil", "assets\\evil.bin", "C:evil.bin", "assets//x"):
            with self.subTest(name=bad), self.assertRaises(ArchiveRefused):
                check_name(bad)
        entries = good_apk_entries()
        entries["assets/../../evil.bin"] = b"x"
        self._refused(self._apk(entries))

    def test_refuses_fat_invalid_characters(self) -> None:
        entries = good_apk_entries()
        entries["assets/a:b.bin"] = b"x"
        self._refused(self._apk(entries))

    def test_refuses_symlink_entry(self) -> None:
        entries_path = self.tmp / "link.apk"
        with zipfile.ZipFile(entries_path, "w") as archive:
            for name, data in good_apk_entries().items():
                archive.writestr(name, data)
            info = zipfile.ZipInfo("assets/link.bin")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, b"lib/arm64-v8a/libunity.so")
        self._refused(entries_path)

    def test_refuses_duplicate_entries(self) -> None:
        duplicate = self.tmp / "dup.apk"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(duplicate, "w") as archive:
                for name, data in good_apk_entries().items():
                    archive.writestr(name, data)
                archive.writestr("assets/bin/Data/level0.bin", b"again")
        self._refused(duplicate)

    def test_refuses_case_colliding_entries(self) -> None:
        entries = good_apk_entries()
        entries["assets/bin/Data/LEVEL0.BIN"] = b"other"
        self._refused(self._apk(entries))

    def test_refuses_zip64_entry_under_4gib(self) -> None:
        zip64_apk = self.tmp / "zip64.apk"
        with zipfile.ZipFile(zip64_apk, "w") as archive:
            for name, data in good_apk_entries().items():
                archive.writestr(name, data)
            info = zipfile.ZipInfo("assets/zip64.bin")
            info.extra = struct.pack("<HH", 1, 16) + b"\x00" * 16
            archive.writestr(info, b"small")
        self._refused(zip64_apk)

    def test_refuses_non_aarch64_library(self) -> None:
        entries = good_apk_entries()
        entries["lib/arm64-v8a/libunity.so"] = fake_elf(machine=62) + b"x86-64"
        self._refused(self._apk(entries))

    def test_refuses_missing_required_library(self) -> None:
        entries = good_apk_entries()
        del entries["lib/arm64-v8a/libil2cpp.so"]
        self._refused(self._apk(entries))

    def test_refuses_obb_entry_colliding_with_apk_library(self) -> None:
        obb = write_zip(self.tmp / "clash.obb", {"lib/libunity.so": b"other"})
        self._refused(self._apk(good_apk_entries()), obb)

    def test_refuses_declared_size_mismatch(self) -> None:
        apk = self._apk(good_apk_entries())
        with zipfile.ZipFile(apk) as archive:
            planned = plan_entries(archive.infolist(), [])
            target = next(item for item in planned if item.target == "assets/bin/Data/level0.bin")
            target.info.file_size -= 3
            with self.assertRaises(ArchiveRefused):
                write_package({"apk": archive}, planned, self.out, "2026-01-01_000001")
        self.assertFalse(self.out.exists())

    def test_splits_large_files_into_parts_that_reassemble(self) -> None:
        payload = bytes(range(256)) * 1  # 256 bytes
        entries = good_apk_entries()
        entries["assets/big.bin"] = payload
        with mock.patch.object(layout, "SPLIT_LIMIT", 100):
            self._run(self._apk(entries))
        parts = sorted(self.out.glob("assets/big.bin.part*"))
        self.assertEqual([p.name for p in parts], ["big.bin.part000", "big.bin.part001", "big.bin.part002"])
        self.assertEqual(b"".join(p.read_bytes() for p in parts), payload)
        self.assertEqual([len(p.read_bytes()) for p in parts], [100, 100, 56])
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        entry = next(e for e in manifest["files"] if e["path"] == "assets/big.bin")
        self.assertEqual(entry["size"], 256)
        self.assertEqual(entry["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(len(entry["pieces"]), 3)

    def test_refuses_when_disk_is_too_small(self) -> None:
        Usage = namedtuple("Usage", "total used free")
        with mock.patch("switch_package.writer.shutil.disk_usage", return_value=Usage(10, 10, 0)):
            self._refused(self._apk(good_apk_entries()))

    def test_cli_writes_report_for_refusal(self) -> None:
        entries = good_apk_entries()
        entries["assets/../../evil.bin"] = b"x"
        apk = self._apk(entries)
        report_path = self.tmp / "report.json"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = package_data.main(["--apk", str(apk), "--out", str(self.out), "--report", str(report_path)])
        self.assertEqual(code, 2)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "refused")
        self.assertIn("unsafe", report["refusal"])


if __name__ == "__main__":
    unittest.main()
