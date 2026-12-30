using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Playables;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>Computes occlusion data for levels without saving them. Installed and started by scripts/bake_occlusion.py.</summary>
public static class IamFishOcclusionBake
{
    private const string Argument = "-iamfishOcclusionScenes";
    private const string Tag = "[IamFishOcclusionBake] ";
    private const float SmallestOccluder = 1f;
    // Larger objects are scenery around the level. They would make the computation take days.
    private const float LargestPart = 150f;
    private const float Margin = 10f;
    private const float Edge = 0.05f;
    private const float SmallestHole = 0.25f;
    private const int FirstSeeThroughQueue = 2450;
    private const int NoLightmap = 0xFFFE;

    public static void Bake()
    {
        string[] arguments = Environment.GetCommandLineArgs();
        string[] scenes = arguments[Array.IndexOf(arguments, Argument) + 1].Split(';');
        bool passed = scenes.All(BakeScene);
        EditorApplication.Exit(passed ? 0 : 1);
    }

    private static bool BakeScene(string path)
    {
        Scene scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
        MeshRenderer[] renderers = scene.GetRootGameObjects()
            .SelectMany(root => root.GetComponentsInChildren<MeshRenderer>(true)).ToArray();
        Bounds level = Level(renderers);
        MeshRenderer[] inside = renderers.Where(renderer => Stays(renderer) && level.Contains(renderer.bounds.center)
            && Largest(renderer.bounds.size) <= LargestPart).ToArray();
        MeshRenderer[] hiding = inside.Where(Hides).ToArray();
        foreach (MeshRenderer renderer in inside)
        {
            GameObjectUtility.SetStaticEditorFlags(renderer.gameObject, StaticEditorFlags.OccludeeStatic);
        }
        foreach (MeshRenderer renderer in hiding)
        {
            GameObjectUtility.SetStaticEditorFlags(renderer.gameObject,
                StaticEditorFlags.OccluderStatic | StaticEditorFlags.OccludeeStatic);
        }
        Survey(renderers, "all");
        Survey(hiding, "hiding");
        Debug.Log($"{Tag}survey level: {level}");
        if (Environment.GetCommandLineArgs().Contains("-iamfishOcclusionSurvey"))
        {
            return true;
        }
        StaticOcclusionCulling.smallestOccluder = SmallestOccluder;
        StaticOcclusionCulling.smallestHole = SmallestHole;
        var area = new GameObject("Level").AddComponent<OcclusionArea>();
        area.center = level.center;
        area.size = level.size;
        DateTime started = DateTime.Now;
        bool computed = StaticOcclusionCulling.Compute();
        string data = Path.Combine(Path.GetDirectoryName(path), Path.GetFileNameWithoutExtension(path), "OcclusionCullingData.asset");
        Debug.Log($"{Tag}{path} renderers={renderers.Length} lightmapped={renderers.Count(IsLightmapped)} "
            + $"hiding={hiding.Length} computed={computed} bytes={StaticOcclusionCulling.umbraDataSize} "
            + $"seconds={(DateTime.Now - started).TotalSeconds:F0} data={File.Exists(data)}");
        return computed && File.Exists(data);
    }

    // Where the camera can be: most objects are there. Outside of it Unity draws everything, as without the data.
    private static Bounds Level(MeshRenderer[] renderers)
    {
        var level = new Bounds();
        Vector3 least = Vector3.zero;
        Vector3 most = Vector3.zero;
        for (int axis = 0; axis < 3; axis++)
        {
            float[] places = renderers.Select(renderer => renderer.bounds.center[axis]).OrderBy(place => place).ToArray();
            int edge = (int)(Edge * places.Length);
            least[axis] = places.Length == 0 ? 0f : places[edge] - Margin;
            most[axis] = places.Length == 0 ? 0f : places[places.Length - 1 - edge] + Margin;
        }
        level.SetMinMax(least, most);
        return level;
    }

    private static void Survey(System.Collections.Generic.IEnumerable<MeshRenderer> renderers, string name)
    {
        foreach (int axis in new[] { 0, 1, 2 })
        {
            float[] places = renderers.Select(renderer => renderer.bounds.center[axis]).OrderBy(place => place).ToArray();
            if (places.Length > 0)
            {
                Debug.Log($"{Tag}survey {name} axis {axis}: " + string.Join(" ", new[] { 0f, 0.01f, 0.05f, 0.25f, 0.5f, 0.75f, 0.95f, 0.99f, 1f }
                    .Select(part => places[(int)(part * (places.Length - 1))].ToString("F0"))) + " of " + places.Length);
            }
        }
        Debug.Log($"{Tag}survey {name} largest: " + string.Join(" ", renderers.Select(renderer => Largest(renderer.bounds.size))
            .OrderByDescending(size => size).Take(25).Select(size => size.ToString("F0"))));
    }

    private static bool Hides(MeshRenderer renderer) =>
        renderer.enabled
        && renderer.gameObject.activeInHierarchy
        && renderer.shadowCastingMode != ShadowCastingMode.ShadowsOnly
        && Largest(renderer.bounds.size) >= SmallestOccluder
        && renderer.sharedMaterials.All(material => material != null && material.renderQueue < FirstSeeThroughQueue)
        && IsNearest(renderer);

    private static float Largest(Vector3 size) => Mathf.Max(size.x, Mathf.Max(size.y, size.z));

    private static bool IsLightmapped(MeshRenderer renderer) =>
        renderer.lightmapIndex >= 0 && renderer.lightmapIndex < NoLightmap;

    // The original game baked light only on objects that never move.
    private static bool Stays(MeshRenderer renderer) => IsLightmapped(renderer) || !HasMovingParent(renderer.transform);

    private static bool HasMovingParent(Transform part) =>
        part.GetComponentInParent<Rigidbody>() != null
        || part.GetComponentInParent<Animator>() != null
        || part.GetComponentInParent<Animation>() != null
        || part.GetComponentInParent<PlayableDirector>() != null
        || part.GetComponentsInParent<MonoBehaviour>(true).Length > 0;

    // The simpler versions of an object may be larger than what the player sees.
    private static bool IsNearest(MeshRenderer renderer)
    {
        var group = renderer.GetComponentInParent<LODGroup>();
        return group == null || group.GetLODs()[0].renderers.Contains(renderer);
    }
}
