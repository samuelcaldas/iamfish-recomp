using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Playables;
using UnityEngine.SceneManagement;

/// <summary>Logs how far the objects of a level could be joined, then joins them in memory. Saves nothing. Started by scripts/survey_merging.py.</summary>
public static class IamFishMergeSurvey
{
    private const string Argument = "-iamfishLevels";
    private const string Tag = "[IamFishMergeSurvey] ";
    private const int NoLightmap = 0xFFFE;
    private static readonly float[] Cells = { 5f, 10f, 20f, 40f };

    public static void Run()
    {
        string[] arguments = Environment.GetCommandLineArgs();
        foreach (string path in arguments[Array.IndexOf(arguments, Argument) + 1].Split(';'))
        {
            Scene scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
            Survey(scene, path);
            IamFishJoinStillObjects.Try(scene);
            IamFishSimplifyVistas.Try(scene);
        }
        EditorApplication.Exit(0);
    }

    private static void Survey(Scene scene, string path)
    {
        MeshRenderer[] all = scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<MeshRenderer>(false))
            .Where(part => part.enabled && MeshOf(part) != null).ToArray();
        MeshRenderer[] still = all.Where(part => Reason(part) == "still").ToArray();
        Say(path, "objects", $"{all.Length} shown, " + Group(all, Reason, 14));
        Say(path, "draws", $"{all.Sum(Slots)} in all, {still.Sum(Slots)} of still objects");
        Say(path, "materials", $"{Materials(all).Distinct().Count()} in all, {Materials(still).Distinct().Count()} of still objects");
        Say(path, "variants", $"{Materials(all).Select(Variant).Distinct().Count()} in all, {Materials(still).Select(Variant).Distinct().Count()} of still objects");
        Say(path, "shaders", Group(all, part => part.sharedMaterial == null ? "none" : part.sharedMaterial.shader.name, 12));
        Say(path, "lightmaps", $"{still.Count(part => part.lightmapIndex >= 0 && part.lightmapIndex < NoLightmap)} still objects with, "
            + $"{still.Where(part => part.lightmapIndex >= 0 && part.lightmapIndex < NoLightmap).Select(part => part.lightmapIndex).Distinct().Count()} maps");
        foreach (float cell in Cells)
        {
            string[] keys = still.SelectMany(part => part.sharedMaterials.Select(material => Key(part, material, cell))).ToArray();
            Say(path, $"joined {cell} m", $"{keys.Distinct().Count()} draws instead of {keys.Length}");
        }
        long corners = still.Sum(part => (long)MeshOf(part).vertexCount);
        long shared = still.Select(MeshOf).Distinct().Sum(mesh => (long)mesh.vertexCount);
        Say(path, "corners", $"{corners} joined, {shared} now");
        Say(path, "common materials", string.Join(", ", Materials(still).GroupBy(material => material).OrderByDescending(group => group.Count())
            .Take(30).Select(group => $"{group.Key.name} {group.Count()}")));
        Say(path, "scripts", Group(all.SelectMany(part => part.GetComponentsInParent<MonoBehaviour>(true)).Where(part => part != null),
            part => part.GetType().Name, 40));
    }

    private static void Say(string path, string about, string text) => Debug.Log($"{Tag}{path} | {about}: {text}");

    private static Mesh MeshOf(MeshRenderer part)
    {
        var filter = part.GetComponent<MeshFilter>();
        return filter == null ? null : filter.sharedMesh;
    }

    private static int Slots(MeshRenderer part) => part.sharedMaterials.Length;

    private static IEnumerable<Material> Materials(IEnumerable<MeshRenderer> parts) =>
        parts.SelectMany(part => part.sharedMaterials).Where(material => material != null);

    private static string Variant(Material material) =>
        material.shader.name + " " + string.Join(" ", material.shaderKeywords.OrderBy(word => word)) + " " + material.renderQueue;

    private static string Key(MeshRenderer part, Material material, float cell)
    {
        Vector3 place = part.bounds.center / cell;
        return $"{(material == null ? 0 : material.GetInstanceID())} {part.lightmapIndex} {part.shadowCastingMode} {part.receiveShadows} "
            + $"{part.gameObject.layer} {Mathf.Floor(place.x)} {Mathf.Floor(place.y)} {Mathf.Floor(place.z)}";
    }

    /// <summary>Why an object may move or change on its own, or "still".</summary>
    private static string Reason(MeshRenderer part)
    {
        if (part.GetComponentInParent<Rigidbody>() != null) return "rigidbody";
        if (part.GetComponentInParent<Animator>() != null || part.GetComponentInParent<Animation>() != null) return "animation";
        if (part.GetComponentInParent<PlayableDirector>() != null) return "timeline";
        if (part.GetComponentInParent<LODGroup>() != null) return "levels of detail";
        return part.GetComponentsInParent<MonoBehaviour>(true).Length > 0 ? "script" : "still";
    }

    private static string Group<T>(IEnumerable<T> parts, Func<T, string> key, int most) =>
        string.Join(", ", parts.GroupBy(key).OrderByDescending(group => group.Count()).Take(most).Select(group => $"{group.Key} {group.Count()}"));
}
