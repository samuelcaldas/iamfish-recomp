# Eye gloss blend migration

## Evidence and scope

`MainMenuEnvironment.unity` associates `pufferfish_left_eye`, `pufferfish_right_eye`, and `flyingfish_eyes` with `Assets/Material/eye_gloss.mat`; its `Eyeslenses` renderer uses `Assets/Material/ege_gloss.mat`. Both materials currently use URP/Lit, transparent surface, `_BaseColor.a=0`, HDRP `_BlendMode=0`, `_SrcBlend=1`, and `_DstBlend=10`. URP 10.5's `BaseShaderGUI.SetupMaterialBlendMode` sets `SrcAlpha` (5) and `OneMinusSrcAlpha` (10) for ordinary alpha blending; the migrated source factor of One instead adds the white RGB even when alpha is zero. This is a concrete explanation for white eye lens overlays in the Linux menu capture, subject to runtime comparison.

## Change and acceptance

For these two identified materials only, when their transparent and normal-alpha properties match, change URP `_SrcBlend` from 1 to 5, retaining `_DstBlend=10`, the default `_Blend=0`, `_ZWrite=0`, and authored color and texture data. The original HDRP effect preserves specular light at zero alpha; ordinary URP alpha blending cannot reproduce that reflection at zero alpha, so this is an interim approximation. Recovering eye highlights requires a compatible URP eye material and visual calibration. Unknown or changed blend modes must be reported without mutation.

The migration must be reproducible and idempotent. A strict audit must check both identified assets and fail if the shader, transparent surface, blend factors, or depth write do not match. Rebuild and compare menu and gameplay eye close-ups before treating this issue as visually fixed.

## Correction 2026-12-28

The "glass spheres" had a second and dominant cause: the fog pass rebound color without depth, so the lenses were drawn through the fish. Captures with the pass disabled hide them correctly with the same materials. Commit `ddfbdee` restores depth, with a regression test in `tests/test_urp_height_fog.py`. See R3 in [root causes](root-causes.md).

Confirmed in the Development Build of 2026-12-28 (left: before, right: after). The white background and cyan plants are other causes.

![Before and after](evidence/depth-rebind-before-after-2026-12-28.png)
