"""Regression checks for scene and prefab based material prioritization."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from urp_reachability import serialized_scene_reachability


def write_asset(path: Path, guid: str, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")
    Path(str(path) + ".meta").write_text(f"fileFormatVersion: 2\nguid: {guid}\n", encoding="utf-8")


class TestSerializedSceneReachability(unittest.TestCase):
    def test_follows_scene_to_prefab_to_material_and_marks_resource_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            assets = Path(folder) / "Assets"
            material_guid = "a" * 32
            prefab_guid = "b" * 32
            scene = assets / "Scenes/Game/Menus/MainMenuEnvironment.unity"
            prefab = assets / "Prefabs/MenuPanel.prefab"
            material = assets / "Material/MenuPanel.mat"
            dynamic = assets / "Resources/DynamicOnly.mat"
            write_asset(material, material_guid, "--- !u!21 &2100000\nMaterial:\n")
            write_asset(dynamic, "c" * 32, "--- !u!21 &2100000\nMaterial:\n")
            write_asset(prefab, prefab_guid, (
                f"--- !u!1 &1\nGameObject:\n"
                f"  m_Material: {{fileID: 2100000, guid: {material_guid}}}\n"
                f"  m_SecondMaterial: {{fileID: 2100000, guid: {material_guid}}}\n"
            ))
            write_asset(scene, "d" * 32, f"--- !u!1 &1\nGameObject:\n  m_Prefab: {{fileID: 100100000, guid: {prefab_guid}}}\n")

            result = serialized_scene_reachability(
                assets,
                {"Material/MenuPanel.mat", "Resources/DynamicOnly.mat"},
            )

        menu = result["Material/MenuPanel.mat"]
        self.assertEqual(menu["source_guid"], material_guid)
        self.assertEqual(menu["affected_scenes"], ["Scenes/Game/Menus/MainMenuEnvironment.unity"])
        self.assertEqual(menu["shared_consumer_count"], 1)
        self.assertEqual(menu["serialized_reference_count"], 2)
        self.assertEqual(menu["runtime_reachability"], "serialized_scene")
        self.assertEqual(menu["priority_detail"], "P3.1")
        self.assertEqual(result["Resources/DynamicOnly.mat"]["runtime_reachability"], "resources_candidate")
        self.assertEqual(result["Resources/DynamicOnly.mat"]["priority_detail"], "P3.4")

    def test_shared_cyclic_dependency_graph_preserves_each_scene_and_reference_count(self):
        with tempfile.TemporaryDirectory() as folder:
            assets = Path(folder) / "Assets"
            material_guid = "a" * 32
            prefab_guid = "b" * 32
            menu_guid = "c" * 32
            puffer_guid = "d" * 32
            menu = assets / "Scenes/Game/Menus/MainMenuEnvironment.unity"
            puffer = assets / "Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity"
            prefab = assets / "Prefabs/SharedFish.prefab"
            material = assets / "Material/SharedFish.mat"
            write_asset(material, material_guid, "--- !u!21 &2100000\nMaterial:\n")
            write_asset(prefab, prefab_guid, (
                f"--- !u!1 &1\nGameObject:\n"
                f"  m_MaterialA: {{fileID: 2100000, guid: {material_guid}}}\n"
                f"  m_MaterialB: {{fileID: 2100000, guid: {material_guid}}}\n"
                f"  m_Origin: {{fileID: 1, guid: {menu_guid}}}\n"
            ))
            write_asset(menu, menu_guid, (
                f"--- !u!1 &1\nGameObject:\n  m_Prefab: {{fileID: 100100000, guid: {prefab_guid}}}\n"
            ))
            write_asset(puffer, puffer_guid, (
                f"--- !u!1 &1\nGameObject:\n  m_Prefab: {{fileID: 100100000, guid: {prefab_guid}}}\n"
            ))

            result = serialized_scene_reachability(assets, {"Material/SharedFish.mat"})

        fish = result["Material/SharedFish.mat"]
        self.assertEqual(fish["affected_scenes"], [
            "Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity",
            "Scenes/Game/Menus/MainMenuEnvironment.unity",
        ])
        self.assertEqual(fish["shared_consumer_count"], 1)
        self.assertEqual(fish["serialized_reference_count"], 4)
        self.assertEqual(fish["priority_detail"], "P3.1")


if __name__ == "__main__":
    unittest.main()
