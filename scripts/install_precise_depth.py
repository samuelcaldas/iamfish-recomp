#!/usr/bin/env python3
"""Make depth exact in levels that lie far from the origin, on OpenGL ES (Android and Switch).

Purpose:
    Unity's shaders multiply a world position by one matrix. On OpenGL ES, a camera with a near plane of 0.01 and a
    level 330 m from the origin, the rounding of that product moves a surface by up to 0.6 mm at half a metre, and the
    fish's eyeball shows through its eyelid. Taking depth from the distance that the same product gives removes 25
    times as much error. This embeds Unity's own render pipeline core package in the project with that one change.
    Vulkan uses reversed depth, which does not have the problem, and keeps its code. Android builds run it; running it
    again changes nothing. Design: docs/specs/hdrp-urp-visual-remediation/gles3-readiness.md#depth-far-from-the-origin.

Usage:
    python3 scripts/install_precise_depth.py [--check | --apply] [--project DIR]

Arguments:
    --check     only say whether the package is in place (default)
    --apply     write Packages/com.unity.render-pipelines.core
    --project   Unity project (default generated/unity_project)

Environment:
    UNITY_EDITOR_DATA   default ~/Unity/Hub/Editor/2020.3.9f1/Editor/Data (holds the package)

Output:
    the state on stdout. Exit 0 when in place, 1 when pending, 2 when the package is missing or not as expected.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EDITOR = Path(os.environ.get("UNITY_EDITOR_DATA", Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data"))
NAME = "com.unity.render-pipelines.core"
ARCHIVE = f"Resources/PackageManager/Editor/{NAME}-10.5.0.tgz"
TARGET = "ShaderLibrary/SpaceTransforms.hlsl"
FIRST = "// Transforms position from object space to homogenous space\n"
HELPER = """// I Am Fish: depth from the distance, not from its own product with the world position (install_precise_depth.py).
float4 IamFishPreciseDepth(float4 positionCS)
{
#if !UNITY_REVERSED_Z
    float4x4 projection = GetViewToHClipMatrix();
    if (projection._m33 == 0.0)
        positionCS.z = projection._m23 - projection._m22 * positionCS.w;
#endif
    return positionCS;
}

"""
RETURNS = (
    "return mul(GetWorldToHClipMatrix(), mul(GetObjectToWorldMatrix(), float4(positionOS, 1.0)));",
    "return mul(GetWorldToHClipMatrix(), float4(positionWS, 1.0));",
)


class PackageError(Exception):
    """The package is missing or its text is not the one this change was written for."""


def precise(text: str) -> str:
    """SpaceTransforms.hlsl with exact depth. Raises PackageError when a function is not where expected."""
    for wanted in (FIRST, *RETURNS):
        if text.count(wanted) != 1:
            raise PackageError(f"{TARGET} does not have exactly one: {wanted.strip()}")
    text = text.replace(FIRST, HELPER + FIRST)
    for line in RETURNS:
        product = line.removeprefix("return ").removesuffix(";")
        text = text.replace(line, f"return IamFishPreciseDepth({product});")
    return text


def is_installed(project: Path) -> bool:
    file = project / "Packages" / NAME / TARGET
    return file.is_file() and HELPER in file.read_text(encoding="utf-8")


def install(project: Path, archive: Path = EDITOR / ARCHIVE) -> bool:
    """Embed the changed package. Returns whether anything was written."""
    if is_installed(project):
        return False
    if not archive.is_file():
        raise PackageError(f"no {archive}")
    place = project / "Packages"
    place.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=place.resolve().parent) as folder:
        with tarfile.open(archive) as packed:
            packed.extractall(folder, filter="data")
        package = Path(folder) / "package"
        file = package / TARGET
        file.write_text(precise(file.read_text(encoding="utf-8-sig")), encoding="utf-8")
        shutil.rmtree(place / NAME, ignore_errors=True)
        shutil.move(package, place / NAME)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    options = parser.parse_args(argv)
    project = options.project.resolve()
    if not options.apply:
        ready = is_installed(project)
        print(f"[install_precise_depth] {'in place' if ready else 'pending'}")
        return int(not ready)
    try:
        written = install(project)
    except (PackageError, OSError, tarfile.TarError) as error:
        print(f"[install_precise_depth] {error}", file=sys.stderr)
        return 2
    print(f"[install_precise_depth] {'package written' if written else 'already in place'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
