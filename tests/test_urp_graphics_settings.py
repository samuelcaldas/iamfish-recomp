import ast
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
try:
    import prepare_unity_project as prepare
    import migrate_hdrp_to_urp as migration
    import audit_urp_migration as audit
    import urp_conversion
finally:
    sys.path.remove(str(SCRIPTS_DIR))


class GraphicsSettingsPatchTests(unittest.TestCase):
    def test_empty_option_rows_are_hidden_and_navigation_is_guarded(self):
        source = (
            "class GameSettingsOptions {\n"
            "\tpublic void Setup(int value, UnityAction<int> callback, string[] options)\n"
            "\t{\n\t\t_old = true;\n\t}\n"
            "\tprivate void SetSelected(int value)\n\t{\n\t\t_old = true;\n\t}\n"
            "\tprotected override void OnEnable()\n"
            "\t{\n\t\t_prevBtn.onClick.AddListener(SelectPrevious);\n\t\t_nextBtn.onClick.AddListener(SelectNext);\n\t}\n"
            "\tprotected override void OnDisable()\n"
            "\t{\n\t\t_prevBtn.onClick.RemoveAllListeners();\n\t\t_nextBtn.onClick.RemoveAllListeners();\n\t}\n"
            "\tpublic void SetLabelManually(string text)\n\t{\n\t\t_label.text = text;\n\t}\n"
            "\tprivate void SelectPrevious()\n\t{\n\t\t_old = true;\n\t\t_label.text = _options[_selectedIndex];\n\t}\n"
            "\tprivate void SelectNext()\n\t{\n\t\t_old = true;\n\t\t_label.text = _options[_selectedIndex];\n\t}\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "GameSettingsOptions.cs"
            path.write_text(source, encoding="utf-8")
            self.assertTrue(prepare.patch_graphics_settings_options(path))
            patched = path.read_text(encoding="utf-8")
            self.assertIn("options ?? new string[0]", patched)
            self.assertIn("gameObject.SetActive(available)", patched)
            self.assertIn("_options == null || _options.Length == 0", patched)
            self.assertEqual(patched.count("_options == null || _options.Length == 0"), 3)
            self.assertIn("if (_prevBtn != null) _prevBtn.onClick.AddListener", patched)
            self.assertIn("if (_nextBtn != null) _nextBtn.onClick.RemoveAllListeners", patched)
            self.assertIn("if (_label != null) _label.text = _options[_selectedIndex];", patched)
            self.assertEqual(patched.count("if (_label != null) _label.text = _options[_selectedIndex];"), 3)
            self.assertIn("if (_label != null) _label.text = text;", patched)

            # Previously prepared projects carry the marker but can predate the
            # null checks. Re-running preparation must repair those files.
            legacy = patched.replace("\t\tif (_options == null || _options.Length == 0) return;\n", "", 2)
            legacy = legacy.replace("if (_prevBtn != null) _prevBtn.onClick.AddListener", "_prevBtn.onClick.AddListener")
            legacy = legacy.replace("if (_nextBtn != null) _nextBtn.onClick.AddListener", "_nextBtn.onClick.AddListener")
            legacy = legacy.replace("if (_prevBtn != null) _prevBtn.onClick.RemoveAllListeners", "_prevBtn.onClick.RemoveAllListeners")
            legacy = legacy.replace("if (_nextBtn != null) _nextBtn.onClick.RemoveAllListeners", "_nextBtn.onClick.RemoveAllListeners")
            legacy = legacy.replace("if (_label != null) _label.text = text;", "_label.text = text;")
            path.write_text(legacy, encoding="utf-8")
            self.assertTrue(prepare.patch_graphics_settings_options(path))
            self.assertEqual(path.read_text(encoding="utf-8"), patched)
            self.assertFalse(prepare.patch_graphics_settings_options(path))

    def test_linux_smoke_runtime_probes_supported_lists_and_navigation_shapes(self):
        source = (SCRIPTS_DIR / "prepare_unity_project.py").read_text(encoding="utf-8")
        self.assertIn("CheckGraphicsOptionNavigation", source)
        self.assertIn("GRAPHICS_OPTION_EMPTY", source)
        for setup_case in (
            "option.Setup(0, null, null)",
            "option.Setup(0, null, new string[0])",
            'option.Setup(int.MaxValue, null, new[] { "only" })',
            'option.Setup(int.MaxValue, null, new[] { "low", "medium", "high" })',
        ):
            with self.subTest(setup_case=setup_case):
                self.assertIn(setup_case, source)

    def test_urp_fallback_only_advertises_backed_settings(self):
        tree = ast.parse(
            (SCRIPTS_DIR / "prepare_unity_project.py").read_text(encoding="utf-8")
        )
        template = None
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            if any(
                isinstance(target, ast.Name) and target.id == "FALLBACK_GRAPHICS_SETTINGS_CS"
                for target in node.targets
            ):
                template = ast.literal_eval(node.value)
                break
        self.assertIsNotNone(template)
        for supported in (
            "SettingOption.resolution",
            "SettingOption.displayMode",
            "SettingOption.vSync",
            "SettingOption.targetFrameRate",
            "SettingOption.textureQuality",
            "SettingOption.qualityLevel",
            "SettingOption.shadowsCascadeCount",
        ):
            with self.subTest(supported=supported):
                self.assertIn(supported, template)
        self.assertIn("return false;", template)
        support_method = template.partition("public bool IsSettingSupported")[2].partition(
            "public void ChangeSetting"
        )[0]
        self.assertNotIn("SettingOption.ssrQuality", support_method)
        self.assertIn("default: return new string[0];", template)

    def test_dissolve_graph_uses_custom_shader_with_preserved_material_inputs(self):
        shader = urp_conversion.dissolve_shader()
        self.assertIn('Shader "IAmFish/Dissolve"', shader)
        self.assertIn('_disolveValue ("DisolveValue", Range(0,1))', shader)
        self.assertIn('TEXTURE2D(_baseColour);', shader)
        self.assertIn('TEXTURE2D(_normalMap);', shader)
        self.assertIn('TEXTURE2D(_mgoeMap);', shader)
        self.assertIn('clip(dissolveNoise - dissolveAmount', shader)
        self.assertIn('Color_a7ac5dc1aa5a4414bce65266f7897e7d.rgb', shader)
        self.assertNotIn('UsePass "Universal Render Pipeline/Lit/ShadowCaster"', shader)

        reference = {
            "guid_paths": {
                "07bd825da60671f40a67074f1531af46":
                    "Shader/Shader Graphs_pbr_standard Disolve.shader.meta"
            }
        }
        material = "  m_Shader: {fileID: 4800000, guid: 07bd825da60671f40a67074f1531af46, type: 3}"
        self.assertEqual(
            urp_conversion.shader_for("Material/DisolveFish.mat", material, reference),
            urp_conversion.SHADERS["Dissolve"],
        )

    def test_priority_scene_shader_families_bind_source_named_textures(self):
        families = (
            (
                "Shader/IamFish_water_converted_Arbitrary Water Graph Custom Forward Stencil.shader.meta",
                "BowlWater",
                "_AnimatedRefractionNormals",
            ),
            (
                "Shader/Shader Graphs_Foliage_wind.shader.meta",
                "Foliage",
                "_baseColourMaskAlpha",
            ),
            (
                "Shader/Shader Graphs_ParticleLitWaterClip.shader.meta",
                "ParticleClip",
                "Texture2D_23DD87FD",
            ),
        )
        for source_path, family, texture_property in families:
            with self.subTest(family=family):
                shader_guid = "0123456789abcdef0123456789abcdef"
                reference = {"guid_paths": {shader_guid: source_path}}
                material = f"  m_Shader: {{fileID: 4800000, guid: {shader_guid}, type: 3}}"
                self.assertEqual(
                    urp_conversion.shader_for("Material/test.mat", material, reference),
                    urp_conversion.SHADERS[family],
                )
                shader_source = (SCRIPTS_DIR / "urp_shaders" / f"{family}.shader").read_text()
                self.assertIn(texture_property, shader_source)
                self.assertIn("UniversalForward", shader_source)

    def test_custom_texture_is_supported_only_when_shader_declares_and_samples_it(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory) / "Assets"
            shader_dir = assets / "Shader"
            material_dir = assets / "Material"
            shader_dir.mkdir(parents=True)
            material_dir.mkdir()
            shader_guid = "0123456789abcdef0123456789abcdef"
            shader = shader_dir / "IamFishTest.shader"
            shader.write_text(
                'Shader "IAmFish/Test" {\n'
                'Properties {\n'
                '  [NoScaleOffset] _SourceMask ("Source mask", 2D) = "white" {}\n'
                '  [NoScaleOffset] _WindMap ("Wind map", 2D) = "bump" {}\n'
                '}\n'
                'SubShader { HLSLPROGRAM\n'
                'half4 frag() : SV_Target { return SAMPLE_TEXTURE2D(_SourceMask, sampler_SourceMask, 0); }\n'
                'half3 wind() { return SAMPLE_TEXTURE2D_LOD(_WindMap, sampler_WindMap, 0, 0).xyz; }\n'
                'ENDHLSL } }\n',
                encoding="utf-8",
            )
            shader.with_suffix(".shader.meta").write_text(f"guid: {shader_guid}\n", encoding="utf-8")
            material = material_dir / "test.mat"
            material.write_text(
                f"  m_Shader: {{fileID: 4800000, guid: {shader_guid}, type: 3}}\n"
                "    m_TexEnvs:\n"
                "    - _SourceMask:\n"
                "        m_Texture: {fileID: 8, guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa, type: 3}\n"
                "    - _WindMap:\n"
                "        m_Texture: {fileID: 8, guid: cccccccccccccccccccccccccccccccc, type: 3}\n"
                "    - _UnknownMap:\n"
                "        m_Texture: {fileID: 9, guid: bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb, type: 3}\n",
                encoding="utf-8",
            )
            findings = migration._unbound_texture_materials([material], assets)
            self.assertEqual(findings[0]["nonstandard_texture_properties"], ["_UnknownMap"])

            shader_index = {
                shader_guid: {
                    "is_placeholder": False,
                    "file": "Assets/Shader/IamFishTest.shader",
                }
            }
            texture_findings = audit.scan_texture_consumers(assets, shader_index)
            self.assertEqual(texture_findings[0]["unverified"], ["_UnknownMap"])


if __name__ == "__main__":
    unittest.main()
