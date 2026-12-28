using System;
using System.Collections;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object = UnityEngine.Object;

namespace IAmFish.Core.Bootstrap
{
    internal static class SceneProbe
    {
        [Serializable]
        private sealed class View
        {
            public string scene, cameraScene, cameraName;
            public Vector3 position, angles;
            public int frame, volumeMask;
            public bool stable, menuVisible, postProcessing;
            public string[] cameras, lights, profiles, visibleCandidates;
        }

        public static IEnumerator Capture(string scene)
        {
            string folder = Environment.GetEnvironmentVariable("IAMFISH_CAPTURE_DIR");
            if (string.IsNullOrEmpty(folder)) yield break;
            bool hidePersistentMenu = !string.Equals(scene, "MainMenuEnvironment", StringComparison.OrdinalIgnoreCase);
            if (hidePersistentMenu && Shell.Instance != null && Shell.Instance.UIService != null
                && Shell.Instance.UIService.IsInitialised)
            {
                Shell.Instance.UIService.PanelManager?.HideAllPanels();
                float hideDeadline = Time.realtimeSinceStartup + 3f;
                while ((GameObject.Find("MainMenus") != null || GameObject.Find("SelectGame") != null)
                    && Time.realtimeSinceStartup < hideDeadline)
                {
                    yield return null;
                }
            }
            var initial = UnityEngine.Camera.main;
            yield return null;
            yield return new WaitForEndOfFrame();
            var camera = UnityEngine.Camera.main;
            var view = Describe(scene, camera);
            view.stable = camera && camera == initial && camera.isActiveAndEnabled;
            File.WriteAllText(Path.Combine(folder, scene + ".json"), JsonUtility.ToJson(view));
            ScreenCapture.CaptureScreenshot(Path.Combine(folder, scene + ".png"));
            Debug.Log($"[SmokeTest] CAPTURE scene={scene} frame={view.frame} cameraScene={view.cameraScene} stable={view.stable} menu={view.menuVisible} hiddenPersistentMenu={hidePersistentMenu}");
            yield return null;
        }

        private static View Describe(string scene, UnityEngine.Camera camera)
        {
            var view = new View { scene = scene, frame = Time.frameCount,
                menuVisible = GameObject.Find("MainMenus") || GameObject.Find("SelectGame"),
                cameras = UnityEngine.Camera.allCameras.Select(c => c.gameObject.scene.name + "/" + c.name).ToArray() };
            if (!camera) return view;
            view.cameraScene = camera.gameObject.scene.name;
            view.cameraName = camera.name;
            view.position = camera.transform.position;
            view.angles = camera.transform.eulerAngles;
            DescribeEnvironment(view, camera);
            return view;
        }

        private static void DescribeEnvironment(View view, UnityEngine.Camera camera)
        {
            var data = camera.GetComponent<UniversalAdditionalCameraData>();
            view.volumeMask = data ? data.volumeLayerMask.value : 1;
            view.postProcessing = data && data.renderPostProcessing;
            view.profiles = VolumeManager.instance.GetVolumes(view.volumeMask)
                .Where(v => v && v.isActiveAndEnabled && v.sharedProfile && v.weight > 0)
                .Select(v => $"{v.sharedProfile.name}:{v.priority}:{v.weight}:{v.isGlobal}").ToArray();
            view.lights = Object.FindObjectsOfType<Light>().Where(l => l.isActiveAndEnabled)
                .Select(l => $"{l.name}:{l.type}:{l.intensity}").ToArray();
            view.visibleCandidates = Object.FindObjectsOfType<Renderer>().Where(r => r.enabled && r.isVisible)
                .SelectMany(r => r.sharedMaterials.Where(m => m && m.shader)
                .Select(m => $"{r.name}:{m.name}:{m.shader.name}")).Distinct().OrderBy(s => s).ToArray();
        }
    }
}
