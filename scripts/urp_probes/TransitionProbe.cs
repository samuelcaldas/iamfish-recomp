using System;
using System.IO;
using UnityEngine;

namespace IAmFish.Core.Bootstrap
{
    internal static class TransitionProbe
    {
        [Serializable]
        private sealed class Samples
        {
            public string shader;
            public int[] start, middle, end;
        }

        public static void Run(string folder)
        {
            bool enabled = Debug.isDebugBuild && Array.IndexOf(
                Environment.GetCommandLineArgs(), "-iamfish-transition-probe") >= 0;
            if (!enabled || string.IsNullOrEmpty(folder)) return;
            foreach (var name in new[] { "Dissolve", "WipeDown", "WipeLeft", "WipeRight", "WipeUp" })
                Verify(folder, name);
        }

        private static void Verify(string folder, string name)
        {
            var source = Resources.Load<Material>("Transitions/WellFired" + name);
            if (!source || !source.shader || !source.shader.isSupported || source.shader.name != "WellFired/" + name)
            {
                Debug.LogWarning("[TransitionProbe] Missing or unsupported: " + name);
                return;
            }
            var material = new Material(source);
            try { Record(folder, name, material); }
            finally { UnityEngine.Object.Destroy(material); }
        }

        private static void Record(string folder, string name, Material material)
        {
            material.SetTexture("_SecondTex", Texture2D.whiteTexture);
            var samples = new Samples { shader = material.shader.name, start = Draw(material, 0f),
                middle = Draw(material, 0.5f), end = Draw(material, 1f) };
            string result = JsonUtility.ToJson(samples);
            File.WriteAllText(Path.Combine(folder, "WellFired" + name + ".json"), result);
            Debug.Log("[TransitionProbe] " + result);
        }

        private static int[] Draw(Material material, float ratio)
        {
            var previous = RenderTexture.active;
            var target = RenderTexture.GetTemporary(4, 4, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
            try
            {
                material.SetFloat("_Alpha", ratio);
                Graphics.Blit(Texture2D.blackTexture, target, material);
                RenderTexture.active = target;
                return ReadCorners();
            }
            finally { RenderTexture.active = previous; RenderTexture.ReleaseTemporary(target); }
        }

        private static int[] ReadCorners()
        {
            var image = new Texture2D(4, 4, TextureFormat.RGBA32, false, true);
            try
            {
                image.ReadPixels(new Rect(0, 0, 4, 4), 0, 0, false);
                var pixels = image.GetPixels32();
                return new int[] { pixels[0].r, pixels[3].r, pixels[12].r, pixels[15].r };
            }
            finally { UnityEngine.Object.Destroy(image); }
        }
    }
}
