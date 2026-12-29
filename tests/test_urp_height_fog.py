"""Safety and serialization tests for opt-in fog installation."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from scripts.install_urp_height_fog import FOG_GUID, HDRP_GUID, install


class FogInstallerTests(unittest.TestCase):
    def test_development_trace_records_the_active_camera_and_volume_stack(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        self.assertIn('[IamFishEnvironmentTrace]', source)
        self.assertIn('cameraData.volumeLayerMask.value', source)
        self.assertIn('cameraData.volumeTrigger', source)
        self.assertIn('fog.meanFreePath.value', source)
        self.assertIn('fog.colorMode.value', source)

    def test_diagnostic_can_skip_sky_and_fog_without_skipping_lighting(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        self.assertIn('if (!Debug.isDebugBuild) return false;', source)
        self.assertIn('"-iamfish-disable-environment-pass"', source)
        self.assertLess(source.index('renderer.EnqueuePass(lighting);'),
                        source.index('if (IsEnvironmentPassDisabledForDiagnostics()) return;'))
        self.assertIn('sky/height-fog pass skipped; lighting pass remains enabled', source)

    def test_lighting_can_be_isolated_without_disabling_sky_pass(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        self.assertIn('"-iamfish-disable-lighting-pass"', source)
        self.assertIn('disableLighting = Debug.isDebugBuild &&', source)
        self.assertIn('if (!disableLighting) renderer.EnqueuePass(lighting);', source)
        self.assertIn('skyGain={17:', source)

    def test_diagnostic_can_disable_height_fog_while_retaining_sky(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        self.assertIn('"-iamfish-disable-height-fog"', source)
        self.assertIn('analytical height fog disabled; sky pass remains enabled', source)
        self.assertIn('enabled = false;\n                        if (!heightFogDiagnosticSwitchLogged)', source)
        self.assertIn('enabled ? 1f / Mathf.Max(1f, fog.meanFreePath.value) : 0f', source)

    def test_depth_and_background_diagnostics_are_development_only(self):
        root = Path(__file__).resolve().parents[1]
        feature = (root / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        shader = (root / 'scripts/urp_fog/IamFishHeightFog.shader').read_text()
        self.assertIn('if (!Debug.isDebugBuild) return 0;', feature)
        self.assertIn('"-iamfish-environment-debug=depth"', feature)
        self.assertIn('"-iamfish-environment-debug=background"', feature)
        self.assertIn('material.SetFloat("_DiagnosticMode", debugMode == 4 ? 2 : debugMode);', feature)
        self.assertIn('RenderPassEvent.AfterRenderingPostProcessing', feature)
        self.assertIn('RenderPassEvent.BeforeRenderingTransparents', feature)
        self.assertIn('bool debugFinalTarget = debugMode > 0 && debugMode < 3 && data.cameraData.resolveFinalTarget;', feature)
        self.assertIn('new RenderTargetIdentifier(BuiltinRenderTextureType.CameraTarget)', feature)
        self.assertIn('if (enabled || sky != 0 || debugMode != 0)', feature)
        self.assertIn('GetNormalizedScreenSpaceUV(input.positionCS)', shader)
        self.assertIn('"-iamfish-environment-debug=copy"', feature)
        self.assertIn('"-iamfish-environment-debug=background-pre"', feature)
        self.assertIn('debugMode == 4 ? 2 : debugMode', feature)
        self.assertIn('camera color copy at production pass event', feature)
        self.assertIn('background mask at production pass event', feature)
        self.assertIn('cmd.SetGlobalTexture(SceneColorId, target);', feature)
        self.assertIn('CoreUtils.DrawFullScreen(cmd, material, temporaryColor);', feature)
        self.assertIn('cmd.CopyTexture(temporaryColor, target);', feature)
        self.assertIn('CopyTextureSupport.Basic', feature)
        self.assertLess(shader.index('if (_DiagnosticMode > 2.5)'),
                        shader.index('SAMPLE_TEXTURE2D_X(_IamFishSceneColor, sampler_IamFishSceneColor, input.uv)'))
        self.assertLess(shader.index('if (_DiagnosticMode > 0.5)'),
                        shader.index('half4 scene = SAMPLE_TEXTURE2D_X(_IamFishSceneColor, sampler_IamFishSceneColor, input.uv)'))
        self.assertIn('material.SetFloat("_DepthReversedZ", SystemInfo.usesReversedZBuffer ? 1f : 0f);', feature)
        self.assertIn('depthReversedZ={16}', feature)
        self.assertIn('depth >= 0.999999', shader)
        self.assertIn('depth <= 0.000001', shader)
        self.assertIn('float maskSignal = background ? 64.0 : 0.0;', shader)
        self.assertIn('return half4(maskSignal, maskSignal, maskSignal, 1);', shader)
        self.assertIn('return half4(depth, depth, depth, 1);', shader)

    def test_camera_depth_is_rebound_so_transparents_stay_occluded(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        execute = source[source.index('CoreUtils.DrawFullScreen(cmd, material, temporaryColor);'):]
        copies = execute.index('cmd.CopyTexture(temporaryColor, target);')
        restore = execute.index('RestoreCameraTarget(cmd, data.cameraData.renderer.cameraDepthTarget);')
        self.assertLess(execute.index('Blit(cmd, temporaryColor, target);'), restore)
        self.assertLess(copies, restore)
        self.assertLess(restore, execute.index('cmd.ReleaseTemporaryRT(TempId);'))
        self.assertIn('CoreUtils.SetRenderTarget(cmd, target, depth, ClearFlag.None);', source)

    def test_zero_extinction_skips_fog_integral_and_background_uses_finite_ray(self):
        shader = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFog.shader').read_text()
        self.assertIn('float reconstructionDepth = background ? 0.5 : depth;', shader)
        self.assertIn('if (!(rayLength > 0.0001) || rayLength > 1e20) return scene;', shader)
        zero_extinction = shader.index('if (_Params.z <= 0.0) return scene;')
        fog_integral = shader.index('OpticalDepthHeightFog(')
        self.assertLess(zero_extinction, fog_integral)
        self.assertIn('float fogDistance = background ? max(0.0, _Params.w) : min(rayLength, _Params.w);', shader)

    def test_installed_sky_uses_one_intensity_mode_instead_of_multiplying_exposure(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / 'Assets').mkdir()
            install(project, [])
            feature = project / 'Assets/IamFish/ExperimentalFog/IamFishHeightFogFeature.cs'
            source = feature.read_text()
            for sky in ('physical', 'gradient', 'hdri'):
                self.assertIn(f'{sky}.skyIntensityMode.value', source)
                self.assertIn(f'{sky}.upperHemisphereLuxValue.value', source)
                self.assertIn(f'{sky}.desiredLuxValue.value', source)
            self.assertIn('if (mode == 2) return multiplier;', source)
            self.assertIn('if (mode == 1) return desiredLux / Mathf.Max(upperLux, 1e-5f);', source)
            self.assertIn('ColorUtils.ConvertEV100ToExposure(-exposure)', source)
            self.assertNotIn('Mathf.Pow(2f, ev) * mult', source)

    def test_explicit_conversion_preserves_other_serialized_data_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            assets = project / 'Assets'
            assets.mkdir()
            fog = assets / 'Fog.asset'
            original = ('MonoBehaviour:\n'
                        f'  m_Script: {{fileID: 11500000, guid: {HDRP_GUID}, type: 3}}\n'
                        '  meanFreePath:\n    m_OverrideState: 1\n    m_Value: 4\n'
                        '  enableVolumetricFog:\n    m_OverrideState: 1\n    m_Value: 1\n')
            fog.write_text(original)
            self.assertEqual(install(project, []), (14, 0))
            self.assertEqual(fog.read_text(), original)
            self.assertEqual(install(project, [fog]), (14, 1))
            self.assertEqual(fog.read_text(), original.replace(HDRP_GUID, FOG_GUID))
            self.assertEqual(install(project, [fog]), (14, 0))

    def test_invalid_selection_is_rejected_before_installing_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / 'Assets').mkdir()
            fog = project / 'Assets/Fog.asset'
            fog.write_text('not a fog component')
            with self.assertRaises(ValueError):
                install(project, [fog])
            self.assertFalse((project / 'Assets/IamFish/ExperimentalFog').exists())

    def test_foreign_collision_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            target = project / 'Assets/IamFish/ExperimentalFog'
            target.mkdir(parents=True)
            asset = target / 'IamFishHeightFog.cs'
            asset.write_text('user data')
            with self.assertRaises(ValueError):
                install(project, [])
            self.assertEqual(asset.read_text(), 'user data')

    def test_hdrp_colours_are_sent_as_typed(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        for field in ('fog.tint', 'fog.albedo', 'fog.color', 'physical.groundTint', 'physical.horizonTint'):
            self.assertIn(f'Tint({field}.value)', source)
            self.assertNotIn(f'Linear({field}.value)', source)
        for field in ('tint', 'albedo', 'color'):
            self.assertNotIn(f'SetColor("_{field.title()}"', source)

    def test_sky_runs_on_every_graphics_api_and_sun_is_filtered(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        self.assertLess(source.index('UpdateSky(ref data);'), source.index('!SupportsEnvironmentPass('))
        self.assertIn('IamFishSkyModel.SunTransmittance', source)
        self.assertEqual(source.count('return ReferenceExposure * Intensity('), 2)

    def test_sky_release_never_touches_render_settings(self):
        """Unity destroys RenderSettings before the pipeline on exit; reading it there aborts the process."""
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishSky.cs').read_text()
        body = source.split('public void Release()')[1].split('private void Begin')[0]
        self.assertNotIn('RenderSettings.', body)

    def test_no_pass_relies_on_blit_to_bind_an_undeclared_main_texture(self):
        """Blit skips _MainTex when the shader has no such property; every scene then turned flat grey."""
        folder = Path(__file__).resolve().parents[1] / 'scripts/urp_fog'
        shader = (folder / 'IamFishHeightFog.shader').read_text()
        self.assertNotIn('Properties', shader)
        self.assertNotIn('_MainTex', shader)
        feature = (folder / 'IamFishHeightFogFeature.cs').read_text()
        for source, target in (('TableId', 'CopyId'), ('CopyId', 'TableId')):
            self.assertRegex(feature, rf'SetGlobalTexture\(SourceId, {source}\);\s*cmd\.Blit\({source}, {target}')

    def test_tone_curve_runs_on_an_hdr_table_for_every_camera(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / 'scripts/urp_fog/IamFishHeightFogFeature.cs').read_text()
        self.assertLess(source.index('renderer.EnqueuePass(tone);'), source.index('renderType != CameraRenderType.Base'))
        self.assertIn('ColorGradingMode.HighDynamicRange', (root / 'scripts/prepare_unity_project.py').read_text())


class SkyReflectionTests(unittest.TestCase):
    def test_reflections_cancel_the_platform_decode_factor(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishSky.cs').read_text()
        self.assertIn('ReflectionProbe.defaultTextureHDRDecodeValues.x', source)
        self.assertIn('Upload(ref reflection, "IamFishSkyReflection", 1 / decodeScale)', source)
        self.assertIn('Upload(ref cube, "IamFishSky", 1)', source)


class SkyModelTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('dotnet'), 'needs the dotnet SDK')
    def test_game_model_matches_the_model_checked_against_the_original_probes(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run([sys.executable, str(root / 'scripts/urp_diagnostics/check_sky_model.py'),
                                   '--output', str(Path(tmp) / 'report.json')], capture_output=True, text=True)
        if 'ModuleNotFoundError' in done.stderr:
            self.skipTest('needs requirements.txt')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
