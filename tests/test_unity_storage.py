import contextlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import iamfish_storage as s


class StorageTests(unittest.TestCase):
    def test_root_device_rejected(self):
        with patch.object(s, "VOLUME", Path("/")):
            with self.assertRaises(s.StorageError):
                s.check(s.ROOT)

    def test_missing_mount_rejected(self):
        with patch.object(Path, "is_mount", return_value=False):
            with self.assertRaises(s.StorageError):
                s.check(s.ROOT)

    def test_fast_folder_keeps_space_for_the_system(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            fast = Path(tmp).resolve() / "iamfish-fast"
            with patch.object(s, "FAST", fast), patch.object(s.shutil, "disk_usage") as usage:
                usage.return_value = SimpleNamespace(free=59*s.GIB, used=50*s.GIB)
                self.assertEqual(s.check(fast / "cache"), fast / "cache")
                with self.assertRaises(s.StorageError):
                    s.check(fast / "cache", True)
                usage.return_value.free = 70*s.GIB
                self.assertEqual(s.check(fast / "cache", True), fast / "cache")
                with self.assertRaises(s.StorageError):
                    s.check(fast / "cache", True, 25*s.GIB)

    def test_fast_folder_rejects_links_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            fast = Path(tmp).resolve() / "iamfish-fast"
            fast.mkdir()
            (fast / "cache").symlink_to(tmp)
            with patch.object(s, "FAST", fast), self.assertRaises(s.StorageError):
                s.check(fast / "cache/Library")

    def test_main_project_library_has_a_fixed_name(self):
        library = s.library(s.PROJECT)
        self.assertEqual(library, s.FAST / "cache/unity/2020.3.9f1/linux/Library")
        self.assertEqual(s.library(s.PROJECT, s.ANDROID_TARGET).parent.name, "android")

    def test_symlink_escape_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            volume = Path(tmp)
            root = volume / "iamfish-runtime"
            root.mkdir()
            (root / "cache").symlink_to(volume)
            with patch.multiple(s, VOLUME=volume, ROOT=root, mounted=lambda: True):
                with self.assertRaises(s.StorageError):
                    s.check(root / "cache" / "Library")
                self.assertFalse((volume / "Library").exists())

    def test_concurrent_editors_do_not_share_a_compiler_server_directory(self):
        with tempfile.TemporaryDirectory() as root, patch.multiple(s, ROOT=Path(root), FAST=Path(root)), \
                patch.object(s, "check", side_effect=lambda path: path):
            project = Path(root) / "project"
            mounts = []
            for temp in ("local", "shader-check"):
                command = s.local_prefix(project, project, project, temp=temp)
                mounts.append(command[command.index("/tmp") - 1])
            self.assertEqual(mounts, [f"{root}/tmp/local", f"{root}/tmp/shader-check"])

    def test_space_floor_and_cold_library_budget(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            volume = Path(tmp)
            root = volume / "iamfish-runtime"
            with patch.multiple(s, VOLUME=volume, ROOT=root, mounted=lambda: True), \
                    patch.dict(os.environ, IAMFISH_MIN_FREE_GIB="1"), \
                    patch.object(s.shutil, "disk_usage") as usage:
                usage.return_value = SimpleNamespace(free=29*s.GIB, used=50*s.GIB)
                with self.assertRaises(s.StorageError):
                    s.check(root, True)
                usage.return_value.free = 40*s.GIB
                self.assertEqual(s.check(root, True), root)
                with self.assertRaises(s.StorageError):
                    s.check(root, True, 25*s.GIB)
                usage.return_value.used = 400*s.GIB
                with self.assertRaises(s.StorageError):
                    s.check(root, True)

    def test_reject_per_experiment_output(self):
        from scripts import build_unity_linux as build
        with tempfile.TemporaryDirectory() as tmp:
            experiment = Path(tmp) / "probe-123"
            with self.assertRaises(build.PreconditionError):
                build.validate_and_prepare_output_dir(experiment, False)
            self.assertFalse(experiment.exists())

    def test_modes_only_allow_smoke(self):
        from scripts import build_unity_linux as build
        for mode in build.PROBE_ARGS.keys() - {"normal"}:
            self.assertEqual(build.main(["--probe", mode, "--build-only"]), 3)

    def test_docker_image_is_never_pulled_by_preflight(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            with patch.object(s, "check"), patch.object(s, "Path") as path, \
                    patch.object(s.shutil, "disk_usage", return_value=SimpleNamespace(free=100*s.GIB)), \
                    patch.object(s.subprocess, "check_output", return_value="unix:///var/run/docker.sock"), \
                    patch.object(s.subprocess, "run", return_value=SimpleNamespace(returncode=1)) as run:
                path.return_value.stat.return_value.st_dev = -1
                with self.assertRaisesRegex(s.StorageError, "missing"):
                    s.preflight(project, s.library(project), "docker-dev", "unavailable")
                self.assertEqual(run.call_args.args[0][-3:], ["image", "inspect", "unavailable"])

    def test_lock_excludes_other_jobs(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, "ROOT", Path(tmp)), \
                patch.object(s, "check", side_effect=lambda path: path):
            with s.locked(), self.assertRaises(s.StorageError), s.locked():
                self.fail()

    @contextlib.contextmanager
    def managed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            players = root / "builds/linux"
            with patch.multiple(s, ROOT=root, PLAYERS=players, CURRENT=players / "current",
                                LINK=root / "linux"), patch.object(s, "check", side_effect=lambda p, *a: p):
                yield players

    def test_failure_keeps_published_player_and_reuses_two_slots(self):
        with self.managed() as players:
            for index, passed in enumerate([True, False, True, True]):
                slot = s.candidate()
                s.start(slot, "development")
                (slot / s.BINARY).write_text(str(index))
                s.finish(slot, passed)
                self.assertEqual((s.LINK / s.BINARY).read_text(), "0" if not passed else str(index))
            self.assertEqual({p.name for p in players.iterdir()}, {"current", "a", "b"})
            (s.LINK / s.BINARY).write_text("changed")
            with self.assertRaises(s.StorageError):
                s.identity(s.LINK)

    def test_foreign_and_pinned_slots_are_protected(self):
        with self.managed() as players:
            slot = players / "a"
            slot.mkdir(parents=True)
            with self.assertRaises(s.StorageError):
                s.candidate()
            s.save(slot, {"pinned": True, "inode": slot.stat().st_ino})
            with self.assertRaises(s.StorageError):
                s.candidate()

    def test_shared_files_cannot_be_overwritten(self):
        with self.managed() as players:
            slot = players / "a"
            s.start(slot, "development")
            (slot / s.BINARY).touch()
            os.link(slot / s.BINARY, players / "protected")
            with self.assertRaises(s.StorageError):
                s.candidate()

    def test_retention_preserves_unknown_and_pinned_files(self):
        with self.managed():
            log = s.ROOT / "diagnostic.log"
            log.write_text("log")
            with patch.object(s.time, "time", return_value=1):
                s.archive(log, [])
                s.archive(log, [])
                s.archive(log, [])
            one, two, three = (s.ROOT / "evidence").iterdir()
            (one / "unknown").touch()
            manifest = two / "manifest.json"
            manifest.write_text(manifest.read_text().replace("false", "true"))
            s.expire()
            self.assertTrue(three.exists())
            s.expire(apply=True)
            self.assertTrue(one.exists() and two.exists() and log.exists())
            self.assertFalse(three.exists())
