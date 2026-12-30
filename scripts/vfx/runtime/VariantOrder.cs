using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

namespace IamFish.Effects
{
    /// <summary>
    /// Draws the opaque objects that use the same shader in the same way one after another. The pipeline joins them
    /// only then, and its own order, by distance, mixes them. Each combination of shader and keywords gets its own place
    /// in the drawing queue, just after the place that the game gave it, so objects of different places keep their order.
    /// Inside a place the nearest object still comes first. "-iamfish-no-order" leaves the queue as it is.
    /// </summary>
    internal static class VariantOrder
    {
        private const string Off = "-iamfish-no-order";

        // The places that the game uses for opaque objects, and where the last one ends.
        private static readonly int[] Places = { (int)RenderQueue.Geometry, 2225, (int)RenderQueue.AlphaTest, 2475, (int)RenderQueue.GeometryLast };
        private static readonly Dictionary<(int, string), int> Given = new Dictionary<(int, string), int>();
        private static readonly int[] Used = new int[Places.Length];

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        private static void Follow()
        {
            if (!Environment.GetCommandLineArgs().Contains(Off))
            {
                SceneManager.sceneLoaded += (scene, mode) => Apply();
            }
        }

        /// <summary>Moves every loaded material that still stands at one of the game's places.</summary>
        private static void Apply()
        {
            int moved = 0;
            foreach (Material material in Resources.FindObjectsOfTypeAll<Material>())
            {
                int place = Array.IndexOf(Places, material.renderQueue, 0, Places.Length - 1);
                if (place >= 0)
                {
                    int queue = QueueOf(place, Variant(material));
                    moved += queue != material.renderQueue ? 1 : 0;
                    material.renderQueue = queue;
                }
            }
            Debug.Log($"[iamfish-order] {moved} materials moved, {Given.Count} combinations of shader and keywords");
        }

        private static int QueueOf(int place, string variant)
        {
            if (!Given.TryGetValue((place, variant), out int queue))
            {
                // Without a free number left, the last ones share it: slower, but still right.
                queue = Math.Min(Places[place] + Used[place]++, Places[place + 1] - 1);
                Given[(place, variant)] = queue;
            }
            return queue;
        }

        private static string Variant(Material material) =>
            material.shader.name + " " + string.Join(" ", material.shaderKeywords.OrderBy(word => word, StringComparer.Ordinal));
    }
}
