#!/usr/bin/env python3
"""Make anti-aliasing work at a reduced resolution, on Android and Switch.

Purpose:
    Unity's last pass smooths edges and enlarges the picture to the screen at once. At 50 % it decides for each pixel of
    the screen, so edges get blocks or dots and look worse than without anti-aliasing. This embeds Unity's own universal
    render pipeline package with another order: smooth the small picture, then enlarge it with the pipeline's own copy
    shader. The picture before that also gets a bilinear filter, because OpenGL ES ignores the sampler that a shader
    names. Android builds run it; running it again changes nothing. Orders compared without a build:
    scripts/urp_diagnostics/simulate_edges.py. Design: docs/specs/settings-screen/spec.md#video-options.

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
MARKER = "// I Am Fish: smooth the small picture first (install_smooth_edges.py).\n"
SOURCE = """            cmd.SetGlobalTexture(ShaderPropertyId.sourceTex, m_Source.Identifier());

            var colorLoadAction ="""
SMALL = f"""            {MARKER}            var small = cameraData.cameraTargetDescriptor;
            bool enlarge = cameraData.antialiasing == AntialiasingMode.FastApproximateAntialiasing && !cameraData.xr.enabled
                && (small.width != cameraData.pixelWidth || small.height != cameraData.pixelHeight);
            int smoothed = Shader.PropertyToID("_IamFishSmoothedTexture");
            if (enlarge)
            {{
                small.depthBufferBits = 0;
                small.msaaSamples = 1;
                small.useMipMap = false;
                small.autoGenerateMips = false;
                material.DisableKeyword(ShaderKeywordStrings.LinearToSRGBConversion);
                cmd.GetTemporaryRT(smoothed, small, FilterMode.Bilinear);
                Blit(cmd, m_Source.Identifier(), smoothed, material);
                cmd.SetGlobalTexture(ShaderPropertyId.sourceTex, smoothed);
                CoreUtils.SetKeyword(cmd, ShaderKeywordStrings.LinearToSRGBConversion, RequireSRGBConversionBlitToBackBuffer(cameraData));
                material = m_BlitMaterial;
            }}

            var colorLoadAction ="""
DRAW = """                cmd.DrawMesh(RenderingUtils.fullscreenMesh, Matrix4x4.identity, material);
"""
RELEASE = """                if (enlarge)
                {
                    CoreUtils.SetKeyword(cmd, ShaderKeywordStrings.LinearToSRGBConversion, false);
                    cmd.ReleaseTemporaryRT(smoothed);
                }
"""
CHANGES = (
    ("cmd.GetTemporaryRT(m_Destination.id, desc, FilterMode.Point);",
     "cmd.GetTemporaryRT(m_Destination.id, desc, FilterMode.Bilinear);"),
    (SOURCE, SOURCE.replace("            var colorLoadAction =", SMALL)),
    (DRAW, DRAW + RELEASE),
)


def smooth_first(text: str) -> str:
    """PostProcessPass.cs with the new order. Raises PackageError when a line is not where expected."""
    for old, new in CHANGES:
        if text.count(old) != 1:
            raise PackageError(f"PostProcessPass.cs does not have exactly one: {old.strip()}")
        text = text.replace(old, new)
    return text


SCRIPT = FileChange("Runtime/Passes/PostProcessPass.cs", MARKER, smooth_first)
CHANGE = Change("com.unity.render-pipelines.universal", (SCRIPT,))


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
