import sys
import tempfile
import unittest
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1] / "scripts")
sys.path.insert(0, _SCRIPTS_DIR)
try:
    from prepare_unity_project import (
        patch_player_input_selection,
        patch_cutscene_model_destroyed_reference_guards,
        patch_cutscene_pause_keyboard_selection,
        patch_ui_hud_manager_root_liveness,
        patch_ui_service_reload_after_preloader,
        restore_map_scene_input_mappings,
    )
finally:
    sys.path.remove(_SCRIPTS_DIR)


class PlayerInputSelectionPatchTests(unittest.TestCase):
    def test_mouse_keyboard_keeps_selection_and_restores_missing_defaults(self):
        source = (
            "\t\t\t\tif (EventSystem.current != null)\n"
            "\t\t\t\t{\n"
            "\t\t\t\t\tEventSystem.current.SetSelectedGameObject(null);\n"
            "\t\t\t\t}\n"
            "\t\t\tif (CurrentControllerType != ControllerGeneralization.MouseKeyboard && EventSystem.current != null)\n"
            "\t\t\t{\n"
            "\t\t\t\tEventSystem.current.SetSelectedGameObject(selectable);\n"
            "\t\t\t}\n"
            "\t\t\tif (CurrentControllerType != ControllerGeneralization.MouseKeyboard && EventSystem.current != null)\n"
            "\t\t\t{\n"
            "\t\t\t\tEventSystem.current.SetSelectedGameObject(selectable);\n"
            "\t\t\t}\n"
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "PlayerInputService.cs"
            path.write_text(source, encoding="utf-8")

            self.assertTrue(patch_player_input_selection(path))
            patched = path.read_text(encoding="utf-8")
            self.assertNotIn("EventSystem.current.SetSelectedGameObject(null)", patched)
            self.assertIn("ResetSelectedGameobject();", patched)
            self.assertEqual(patched.count("EventSystem.current.currentSelectedGameObject == null"), 3)
            self.assertIn("!EventSystem.current.currentSelectedGameObject.activeInHierarchy", patched)
            self.assertFalse(patch_player_input_selection(path))

    def test_dialog_takes_the_selection_from_the_panel_behind_it(self):
        older_patch = (
            "\t\tpublic void SetDefaultSelectableGameobjectForScene(GameObject selectable)\n"
            "\t\t\t\t !EventSystem.current.currentSelectedGameObject.activeInHierarchy))\n"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "PlayerInputService.cs"
            path.write_text(older_patch, encoding="utf-8")
            self.assertTrue(patch_player_input_selection(path))
            patched = path.read_text(encoding="utf-8")
            self.assertEqual(patched.count("private static bool IsBehindPanelOf"), 1)
            self.assertIn("activeInHierarchy ||\n\t\t\t\t IsBehindPanelOf(selectable)))", patched)
            self.assertFalse(patch_player_input_selection(path))

    def test_cutscene_pause_selects_skip_button_on_show_and_after_transition(self):
        source = (
            "using IAmFish.Core.Bootstrap;\n"
            "using UnityEngine;\n"
            "using UnityEngine.UI;\n\n"
            "namespace IAmFish.UI\n"
            "{\n"
            "\tpublic class PauseCutSceneScreen : PauseGameScreen\n"
            "\t{\n"
            "\t\t[SerializeField]\n"
            "\t\tprivate Button _skipButton;\n\n"
            "\t\tpublic override Constants.SceneType AllowedScenes => Constants.SceneType.Level | Constants.SceneType.Cutscene;\n\n"
            "\t\tprotected new void Start()\n"
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "PauseCutSceneScreen.cs"
            path.write_text(source, encoding="utf-8")

            self.assertTrue(patch_cutscene_pause_keyboard_selection(path))
            patched = path.read_text(encoding="utf-8")
            self.assertIn("using UnityEngine.EventSystems;", patched)
            self.assertIn("public override void Show(int panelInstanceID)", patched)
            self.assertIn("protected override void FrameAfterShown()", patched)
            self.assertIn("SetDefaultSelectableGameobjectForPanel(TypeAsString, _skipButton.gameObject)", patched)
            self.assertIn("EventSystem.current.SetSelectedGameObject(_skipButton.gameObject)", patched)
            self.assertIn("[CutScenePauseSelectionTrace]", patched)
            self.assertIn("[UIPanelCaptureTrace] panel={Type}", patched)
            self.assertFalse(patch_cutscene_pause_keyboard_selection(path))

    def test_cutscene_cleanup_skips_destroyed_gameplay_and_constraint_objects(self):
        source = (
            "using System.Collections.Generic;\n"
            "using UnityEngine;\n"
            "using UnityEngine.Animations;\n"
            "namespace IAmFish.Core.Services\n"
            "{\n"
            "\tclass CutSceneModel\n"
            "\t{\n"
            "\t\tprivate void PlayCoroutine()\n"
            "\t\t{\n"
            "\t\t\tforeach (GameObject item in _gameplayObjectsToHide)\n"
            "\t\t\t{\n"
            "\t\t\t\titem.SetActive(value: false);\n"
            "\t\t\t}\n"
            "\t\t}\n"
            "\t\tprivate void HideCoroutine()\n"
            "\t\t{\n"
            "\t\t\tforeach (GameObject item in _gameplayObjectsToHide)\n"
            "\t\t\t{\n"
            "\t\t\t\titem.SetActive(value: true);\n"
            "\t\t\t}\n"
            "\t\t\tforeach (KeyValuePair<ParentConstraint, Transform> constrainedObjectsOriginalTransform in _constrainedObjectsOriginalTransforms)\n"
            "\t\t\t{\n"
            "\t\t\t\tTransform obj = constrainedObjectsOriginalTransform.Key.transform;\n"
            "\t\t\t\tTransform transform = constrainedObjectsOriginalTransform.Value.transform;\n"
            "\t\t\t\tobj.position = transform.position;\n"
            "\t\t\t\tobj.rotation = transform.rotation;\n"
            "\t\t\t\tobj.localScale = transform.localScale;\n"
            "\t\t\t}\n"
            "\t\t}\n"
            "\t}\n"
            "}\n"
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "CutSceneModel.cs"
            path.write_text(source, encoding="utf-8")

            self.assertTrue(patch_cutscene_model_destroyed_reference_guards(path))
            patched = path.read_text(encoding="utf-8")
            self.assertEqual(patched.count("if (item != null)"), 2)
            self.assertIn("constrainedObjectsOriginalTransform.Key == null", patched)
            self.assertIn("constrainedObjectsOriginalTransform.Value == null", patched)
            self.assertFalse(patch_cutscene_model_destroyed_reference_guards(path))

    def test_ui_service_reloads_panels_after_single_mode_preloader_idempotently(self):
        source = (
            '\t\tprivate const string UI_PANEL_GAMEOBJECT = "UI_Panels";\n'
            '\t\tprivate const string UI_HUD_GAMEOBJECT = "UI_Hud";\n'
            "\t\tprivate Watermark _watermark;\n\n"
            "\t\tpublic void Update()\n"
            "\t\t{\n"
            "\t\t\tif (!_uiSceneLoaded)\n"
            "\t\t\t{\n"
            "\t\t\t\tif (_loadUIPanelOperation != null && _loadUIPanelOperation.isDone)\n"
            "\t\t\t\t{\n"
            "\t\t\t\t\t_uiSceneLoaded = true;\n"
            "\t\t\t\t\t_loadUIPanelOperation = null;\n"
            "\t\t\t\t}\n"
            "\t\t\t}\n"
            "\t\t\telse if (!_serviceReady)\n"
            "\t\t\t{\n"
            "\t\t\t\tif (!ConfigureUI())\n"
            "\t\t\t\t{\n"
            "\t\t\t\t\t_uiSceneLoaded = false;\n"
            "\t\t\t\t}\n"
            "\t\t\t}\n"
            "\t\t\telse\n"
            "\t\t\t{\n"
            "\t\t\t\t_panelManager?.Update();\n"
            "\t\t\t}\n"
            "\t\t}\n\n"
            "\t\tprivate bool ConfigureUI()\n"
            "\t\t{\n"
            "\t\t\t_watermark = Object.FindObjectOfType<Watermark>();\n"
            "\t\t}\n"
            "\t\tprivate bool FindPanels()\n"
            "\t\tpublic void SceneChange(IAFSceneManager.SceneLoadState state, Constants.SceneType sceneType)\n"
            "\t\t{\n"
            "\t\t\tswitch (state)\n"
            "\t\t\t{\n"
            "\t\t\tcase IAFSceneManager.SceneLoadState.LoadingTargetScene:\n"
            "\t\t\t\t_panelManager?.HideAllPanels();\n"
            "\t\t\t\t_hudManager?.HideAll();\n"
            "\t\t\t\tbreak;\n"
            "\t\t\tcase IAFSceneManager.SceneLoadState.Finished:\n"
            "\t\t\t\t_hudManager.AutoShowOnSceneChange(sceneType);\n"
            "\t\t\t\tbreak;\n"
            "\t\t\t}\n"
            "\t\t}\n"
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "UIService.cs"
            path.write_text(source, encoding="utf-8")

            self.assertTrue(patch_ui_service_reload_after_preloader(path))
            patched = path.read_text(encoding="utf-8")
            self.assertIn('private const string UI_SCENE_NAME = "UIPanels";', patched)
            self.assertIn('private const string EVENT_SYSTEM_GAMEOBJECT = "EventSystem";', patched)
            self.assertIn('private const string WATERMARK_ROOT_GAMEOBJECT = "WatermarkCanvas";', patched)
            self.assertIn("PreserveGlobalUIRoots();", patched)
            self.assertIn("Object.DontDestroyOnLoad(root);", patched)
            self.assertIn("case IAFSceneManager.SceneLoadState.LoadingPreloader:", patched)
            self.assertIn("_hudManager.IsRootAlive", patched)
            self.assertIn("_loadUIPanelOperation = SceneManager.LoadSceneAsync(UI_SCENE_NAME, LoadSceneMode.Additive);", patched)
            self.assertIn("_hudManager.AutoShowOnSceneChange(_sceneTypeToShow);", patched)
            self.assertIn("if (_serviceReady)", patched)
            self.assertEqual(patched.count("_hudManager.AutoShowOnSceneChange(sceneType);"), 1)
            self.assertFalse(patch_ui_service_reload_after_preloader(path))

    def test_ui_hud_manager_exposes_root_liveness_idempotently(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "UiHudManager.cs"
            path.write_text("\tprivate GameObject _hudParent;\n", encoding="utf-8")

            self.assertTrue(patch_ui_hud_manager_root_liveness(path))
            patched = path.read_text(encoding="utf-8")
            self.assertIn("public bool IsRootAlive => _hudParent != null;", patched)
            self.assertFalse(patch_ui_hud_manager_root_liveness(path))

    def test_map_scene_restores_canonical_keyboard_and_mouse_maps_idempotently(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            assets_dir = Path(temp_dir)
            scenes = assets_dir / "Scenes" / "Game"
            (scenes / "Menus").mkdir(parents=True)
            bootstrap = scenes / "Bootstrap.unity"
            map_scene = scenes / "Menus" / "MapScene.unity"
            bootstrap.write_text(
                "m_Name: Rewired Input Manager\n"
                "  userData:\n"
                "    keyboardMaps:\n"
                "    - id: 3\n"
                "      actionElementMaps:\n"
                "      - _actionId: 5\n"
                "        _keyboardKeyCode: 32\n"
                "    mouseMaps:\n"
                "    - id: 0\n"
                "      actionElementMaps:\n"
                "      - _actionId: 5\n"
                "        _elementIdentifierId: 0\n"
                "    customControllerMaps: []\n",
                encoding="utf-8",
            )
            map_scene.write_text(
                "m_Name: Rewired Input Manager\n"
                "  userData:\n"
                "    keyboardMaps: []\n"
                "    mouseMaps: []\n"
                "    customControllerMaps: []\n"
                "    preserveThisField: 42\n",
                encoding="utf-8",
            )

            first = restore_map_scene_input_mappings(assets_dir)
            patched = map_scene.read_text(encoding="utf-8")
            self.assertEqual(first["sections_restored"], ["keyboardMaps", "mouseMaps"])
            self.assertEqual(first["files_modified"], 1)
            self.assertIn("_keyboardKeyCode: 32", patched)
            self.assertIn("_elementIdentifierId: 0", patched)
            self.assertIn("preserveThisField: 42", patched)

            second = restore_map_scene_input_mappings(assets_dir)
            self.assertEqual(second["sections_restored"], [])
            self.assertEqual(second["files_modified"], 0)


if __name__ == "__main__":
    unittest.main()
