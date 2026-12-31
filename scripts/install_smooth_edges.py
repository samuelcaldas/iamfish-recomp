#!/usr/bin/env python3
"""Make anti-aliasing work at a reduced resolution, on Android and Switch.

Purpose:
    Unity's last pass smooths edges and enlarges the picture to the screen at once. It reads whole pixels of the small
    picture, so at 50 % each one becomes a block and edges look worse than without anti-aliasing. This embeds Unity's
    own universal render pipeline package with that read interpolated. The shader alone is not enough: OpenGL ES ignores
    the sampler that a shader names and uses the filter of the texture, so the picture before the last pass gets one.
    Android builds run it; running it again changes nothing. Design: docs/specs/settings-screen/spec.md#video-options.

Usage:
    python3 scripts/install_smooth_edges.py [--check | --apply] [--project DIR]

Arguments:
    --check     only say whether the package is in place (default)
    --apply     write Packages/com.unity.render-pipelines.universal
    --project   Unity project (default generated/unity_project)

Environment:
    UNITY_EDITOR_DATA   see scripts/embedded_package.py

Output:
    the state on stdout. Exit 0 when in place, 1 when pending, 2 when the package is missing or not as expected.
"""
from __future__ import annotations

import argparse
import sys
import tarfile
from pathlib import Path

from embedded_package import Change, FileChange, PackageError

REPO = Path(__file__).resolve().parents[1]
MARKER = "// I Am Fish: interpolated (install_smooth_edges.py).\n"
POINT = "cmd.GetTemporaryRT(m_Destination.id, desc, FilterMode.Point);"
BILINEAR = "cmd.GetTemporaryRT(m_Destination.id, desc, FilterMode.Bilinear);"
CENTRE = "half3 color = Load(positionSS, 0, 0).xyz;"
CORNER = "= Load(positionSS, {}, {});"
CORNERS = (("-1", "-1"), (" 1", "-1"), ("-1", " 1"), (" 1", " 1"))


def smooth(text: str) -> str:
    """FinalPost.shader that interpolates. Raises PackageError when a line is not where expected."""
    changes = {CENTRE: MARKER + "            half3 color = Fetch(positionNDC, 0.0).xyz;"}
    for x, y in CORNERS:
        changes[CORNER.format(x, y)] = f"= Fetch(positionNDC, float2({x}, {y}) * _SourceSize.zw);"
    for old, new in changes.items():
        if text.count(old) != 1:
            raise PackageError(f"FinalPost.shader does not have exactly one: {old}")
        text = text.replace(old, new)
    return text


def filtered(text: str) -> str:
    """PostProcessPass.cs whose result can be interpolated. Raises PackageError when the line is not there once."""
    if text.count(POINT) != 1:
        raise PackageError(f"PostProcessPass.cs does not have exactly one: {POINT}")
    return text.replace(POINT, BILINEAR)


SHADER = FileChange("Shaders/PostProcessing/FinalPost.shader", MARKER, smooth)
PICTURE = FileChange("Runtime/Passes/PostProcessPass.cs", BILINEAR, filtered)
CHANGE = Change("com.unity.render-pipelines.universal", (SHADER, PICTURE))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    options = parser.parse_args(argv)
    project = options.project.resolve()
    if not options.apply:
        ready = CHANGE.is_installed(project)
        print(f"[install_smooth_edges] {'in place' if ready else 'pending'}")
        return int(not ready)
    try:
        written = CHANGE.install(project)
    except (PackageError, OSError, tarfile.TarError) as error:
        print(f"[install_smooth_edges] {error}", file=sys.stderr)
        return 2
    print(f"[install_smooth_edges] {'package written' if written else 'already in place'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
