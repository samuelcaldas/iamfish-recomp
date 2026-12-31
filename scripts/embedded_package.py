"""Embed one of Unity's own packages in a project, with some files changed.

Purpose: shared by install_precise_depth.py and install_smooth_edges.py; not a program.
Environment: UNITY_EDITOR_DATA, default ~/Unity/Hub/Editor/2020.3.9f1/Editor/Data (holds the packages).
"""
from __future__ import annotations

import os
import shutil
import tarfile
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

EDITOR = Path(os.environ.get("UNITY_EDITOR_DATA", Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data"))


class PackageError(Exception):
    """The package is missing or its text is not the one the change was written for."""


@dataclass(frozen=True)
class FileChange:
    """One changed file. `marker` is text that only the changed file has."""

    target: str
    marker: str
    rewrite: Callable[[str], str]

    def is_made(self, package: Path) -> bool:
        file = package / self.target
        return file.is_file() and self.marker in file.read_text(encoding="utf-8")

    def make(self, package: Path) -> None:
        file = package / self.target
        file.write_text(self.rewrite(file.read_text(encoding="utf-8-sig")), encoding="utf-8")


@dataclass(frozen=True)
class Change:
    """A package and all its changed files."""

    name: str
    files: tuple[FileChange, ...]

    @property
    def archive(self) -> Path:
        return EDITOR / f"Resources/PackageManager/Editor/{self.name}-10.5.0.tgz"

    def is_installed(self, project: Path) -> bool:
        return all(file.is_made(project / "Packages" / self.name) for file in self.files)

    def install(self, project: Path) -> bool:
        """Embed the changed package. Returns whether anything was written."""
        if self.is_installed(project):
            return False
        if not self.archive.is_file():
            raise PackageError(f"no {self.archive}")
        place = project / "Packages"
        place.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=place.resolve().parent) as folder:
            with tarfile.open(self.archive) as packed:
                packed.extractall(folder, filter="data")
            package = Path(folder) / "package"
            for file in self.files:
                file.make(package)
            shutil.rmtree(place / self.name, ignore_errors=True)
            shutil.move(package, place / self.name)
        return True
