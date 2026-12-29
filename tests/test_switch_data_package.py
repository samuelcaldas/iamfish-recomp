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
from switch_package.layout import plan_files  # noqa: E402
from switch_package.manifest_axml import read_identity  # noqa: E402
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


def fake_manifest(build_id: str = "0123-abcd") -> bytes:
    """A binary AndroidManifest.xml with a package, a version and the Unity build id."""
    texts = ["manifest", "package", "versionCode", "versionName", "meta-data", "name", "value",
             "com.example.fish", "1.2", "unity.build-id", build_id]
    encoded = [struct.pack("<H", len(text)) + text.encode("utf-16-le") + b"\0\0" for text in texts]
    offsets = [sum(map(len, encoded[:index])) for index in range(len(texts))]
    body = b"".join(encoded).ljust((sum(map(len, encoded)) + 3) & ~3, b"\0")
    start = 28 + 4 * len(texts)
    pool = struct.pack("<HHI5I", 1, 28, start + len(body), len(texts), 0, 0, start, 0)
    pool += struct.pack(f"<{len(texts)}I", *offsets) + body

    def element(name: int, attributes: list[tuple[int, int, int]]) -> bytes:
        data = struct.pack("<2I", 0xFFFFFFFF, name) + struct.pack("<6H", 20, 20, len(attributes), 0, 0, 0)
        for key, kind, value in attributes:
            data += struct.pack("<3IHBBI", 0xFFFFFFFF, key, 0xFFFFFFFF, 8, 0, kind, value)
        return struct.pack("<HHI2I", 0x0102, 16, 16 + len(data), 1, 0xFFFFFFFF) + data

    chunks = pool + element(0, [(1, 3, 7), (2, 16, 5), (3, 3, 8)]) + element(4, [(5, 3, 9), (6, 3, 10)])
    return struct.pack("<HHI", 3, 8, 8 + len(chunks)) + chunks


def good_apk_entries() -> dict[str, bytes]:
    return {
        "lib/arm64-v8a/libunity.so": fake_elf() + b"unity",
        "lib/arm64-v8a/libil2cpp.so": fake_elf() + b"il2cpp",
        "lib/arm64-v8a/libmain.so": fake_elf() + b"launcher",
        "lib/armeabi/libold.so": fake_elf(40),
        "assets/bin/Data/level0.bin": b"level-zero",
        "classes.dex": b"dex",
        "AndroidManifest.xml": fake_manifest(),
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

    def test_builds_tree_with_libraries_and_whole_archives(self) -> None:
        obb = write_zip(self.tmp / "main.obb", {"assets/intro.bin": b"movie"})
        apk = self._apk(good_apk_entries())
        self.assertEqual(self._run(apk, obb)["status"], "written")
        self.assertEqual(sorted(path.name for path in (self.out / "lib").iterdir()), ["libil2cpp.so", "libunity.so"])
        self.assertEqual((self.out / "base.apk").read_bytes(), apk.read_bytes())
        self.assertEqual((self.out / "obb" / "main.5.com.example.fish.obb").read_bytes(), obb.read_bytes())
        self.assertEqual((self.out / "package.txt").read_text(encoding="utf-8"),
                         "name=com.example.fish\nversion_code=5\nversion_name=1.2\nbuild_id=0123-abcd\n")

    def test_manifest_lists_sizes_and_sha256(self) -> None:
        apk = self._apk(good_apk_entries())
        self._run(apk)
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["path"] == "base.apk")
        self.assertEqual(entry["size"], apk.stat().st_size)
        self.assertEqual(entry["sha256"], hashlib.sha256(apk.read_bytes()).hexdigest())
        self.assertEqual(entry["pieces"][0]["path"], "base.apk")
        self.assertEqual(manifest["file_count"], len(manifest["files"]))

    def test_refuses_apk_without_identity(self) -> None:
        entries = good_apk_entries()
        del entries["AndroidManifest.xml"]
        self._refused(self._apk(entries))
        with self.assertRaises(ArchiveRefused):
            read_identity(b"\x03\x00\x08\x00\x08\x00\x00\x00")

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

    def test_refuses_declared_size_mismatch(self) -> None:
        apk = self._apk(good_apk_entries())
        with zipfile.ZipFile(apk) as archive:
            planned = plan_files(apk, archive.infolist(), None, "")
            next(item for item in planned if item.target == "lib/libunity.so").info.file_size -= 3
            with self.assertRaises(ArchiveRefused):
                write_package(archive, planned, "", self.out, "2026-01-01_000001")
        self.assertFalse(self.out.exists())

    def test_splits_large_files_into_parts_that_reassemble(self) -> None:
        apk = self._apk(good_apk_entries())
        whole = apk.read_bytes()
        with mock.patch.object(layout, "SPLIT_LIMIT", 100):
            self._run(apk)
        parts = sorted(self.out.glob("base.apk.part*"))
        self.assertEqual(b"".join(part.read_bytes() for part in parts), whole)
        self.assertEqual({len(part.read_bytes()) for part in parts[:-1]}, {100})
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["path"] == "base.apk")
        self.assertEqual(entry["sha256"], hashlib.sha256(whole).hexdigest())
        self.assertEqual(len(entry["pieces"]), len(parts))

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
