using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Playables;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>Decides which objects of a level may be joined (docs/specs/switch-performance/spec.md).</summary>
internal sealed class JoinRules
{
    public const string Yes = "joined";
    /// <summary>The picture depends on the object (its lightmap), its shadow does not.</summary>
    public const string OnlyShadow = "joined for the shadow";
    public const float Cell = 20f;
    private const float LargestObject = Cell;
    private const int NoLightmap = 0xFFFE;
    private static readonly string[] Shaders = { "IAmFish/Layered", "IAmFish/Standard", "Universal Render Pipeline/Lit" };

    /// <summary>The game's own component that hides an area while the camera is elsewhere, and its list of objects.</summary>
    private const string AreaType = "VisualsAreaTrigger";
    private const string AreaList = "_objectsToEffect";

    private readonly Dictionary<Transform, string> _named = new Dictionary<Transform, string>();
    private readonly List<(Component Area, HashSet<Transform> Items)> _areas = new List<(Component, HashSet<Transform>)>();
    private readonly Dictionary<Material, string> _materials = new Dictionary<Material, string>();
    private readonly ReflectionProbe[] _probes;

    public JoinRules(Scene scene)
    {
        GameObject[] roots = scene.GetRootGameObjects();
        LightProbes places = LightmapSettings.lightProbes;
        LightProbeCount = places == null ? 0 : places.count;
        _probes = roots.SelectMany(root => root.GetComponentsInChildren<ReflectionProbe>(false)).ToArray();
        foreach (MonoBehaviour script in roots.SelectMany(root => root.GetComponentsInChildren<MonoBehaviour>(true)).Where(script => script != null))
        {
            Remember(script);
        }
        foreach (PlayableDirector timeline in roots.SelectMany(root => root.GetComponentsInChildren<PlayableDirector>(true)))
        {
            Remember(timeline);
        }
    }

    /// <summary>Without any, every object gets the same ambient light, whatever its setting says.</summary>
    public int LightProbeCount { get; }

    /// <summary>Notes every object that a component refers to: it may be moved or hidden later.</summary>
    private void Remember(Component owner)
    {
        var area = new HashSet<Transform>();
        if (owner.GetType().Name == AreaType)
        {
            _areas.Add((owner, area));
        }
        SerializedProperty part = new SerializedObject(owner).GetIterator();
        bool inside = true;
        while (part.Next(inside))
        {
            inside = part.propertyType == SerializedPropertyType.Generic && !(part.isArray && IsPlain(part.arrayElementType));
            if (part.propertyType != SerializedPropertyType.ObjectReference)
            {
                continue;
            }
            string list = part.propertyPath.Split('.')[0];
            if (owner.GetType().Name == AreaType && list == AreaList)
            {
                if (part.objectReferenceValue is GameObject shown) area.Add(shown.transform);
            }
            else if (part.objectReferenceValue is GameObject item && item.scene.IsValid() && item != owner.gameObject)
            {
                _named[item.transform] = $"{owner.GetType().Name}.{list}";
            }
            else if (part.objectReferenceValue is Component other && other.gameObject.scene.IsValid() && other.gameObject != owner.gameObject)
            {
                _named[other.transform] = $"{owner.GetType().Name}.{list}";
            }
        }
    }

    private static bool IsPlain(string type) =>
        type == "int" || type == "float" || type == "bool" || type == "char" || type == "string" || type.StartsWith("Vector", StringComparison.Ordinal);

    /// <summary><see cref="Yes"/>, <see cref="OnlyShadow"/>, or why the object stays single.</summary>
    public string Verdict(MeshRenderer part)
    {
        var filter = part.GetComponent<MeshFilter>();
        Mesh mesh = filter == null ? null : filter.sharedMesh;
        if (!part.enabled || mesh == null || part.shadowCastingMode == ShadowCastingMode.ShadowsOnly) return "not drawn";
        if (part.GetComponentInParent<Rigidbody>() != null) return "body";
        if (part.GetComponentInParent<Animator>() != null || part.GetComponentInParent<Animation>() != null) return "animation";
        if (part.GetComponentInParent<LODGroup>() != null) return "levels of detail";
        if (part.GetComponentsInParent<MonoBehaviour>(true).Length > 0 || part.GetComponentInParent<PlayableDirector>() != null) return "script";
        string owner = NamedBy(part.transform);
        if (owner != null) return "named by " + owner;
        Vector3 size = part.bounds.size;
        if (Mathf.Max(size.x, size.y, size.z) > LargestObject) return "large";
        if (Enumerable.Range(0, mesh.subMeshCount).Any(index => mesh.GetTopology(index) != MeshTopology.Triangles)) return "not of triangles";
        if (part.sharedMaterials.Length > mesh.subMeshCount) return "more materials than parts";
        return part.sharedMaterials.Select(VerdictOf).FirstOrDefault(why => why != Yes) ?? (HasLightmap(part) ? OnlyShadow : Yes);
    }

    private static bool HasLightmap(Renderer part) => part.lightmapIndex >= 0 && part.lightmapIndex < NoLightmap;

    private string NamedBy(Transform item)
    {
        for (Transform above = item; above != null; above = above.parent)
        {
            if (_named.TryGetValue(above, out string owner)) return owner;
        }
        return null;
    }

    /// <summary>Numbers of the areas that hide an object. Only objects of the same areas may be joined.</summary>
    public string AreasOf(MeshRenderer part) => string.Join(",", Enumerable.Range(0, _areas.Count)
        .Where(index => part.GetComponentsInParent<Transform>(true).Any(_areas[index].Items.Contains)));

    /// <summary>Makes the same areas hide a joined object.</summary>
    public void Enlist(GameObject joined, string areas)
    {
        foreach (string number in areas.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
        {
            var area = new SerializedObject(_areas[int.Parse(number)].Area);
            SerializedProperty list = area.FindProperty(AreaList);
            list.arraySize++;
            list.GetArrayElementAtIndex(list.arraySize - 1).objectReferenceValue = joined;
            area.ApplyModifiedPropertiesWithoutUndo();
        }
    }

    private string VerdictOf(Material material)
    {
        if (material == null) return "no material";
        if (!_materials.TryGetValue(material, out string verdict))
        {
            verdict = Judge(material);
            _materials[material] = verdict;
        }
        return verdict;
    }

    private static string Judge(Material material)
    {
        if (!Shaders.Contains(material.shader.name)) return "shader " + material.shader.name;
        if (material.renderQueue > (int)RenderQueue.GeometryLast) return "see-through";
        return Yes;
    }

    public static bool HasHoles(Material material) =>
        material.IsKeywordEnabled("_ALPHATEST_ON") || material.HasProperty("_AlphaClip") && material.GetFloat("_AlphaClip") != 0f;

    public static Vector3Int CellOf(MeshRenderer part) => Vector3Int.FloorToInt(part.bounds.center / Cell);

    /// <summary>The probe that lights an object, as the engine chooses it: the most important one around it, then the smallest.</summary>
    public int ProbeOf(MeshRenderer part)
    {
        Vector3 place = part.probeAnchor != null ? part.probeAnchor.position : part.bounds.center;
        ReflectionProbe best = _probes.Where(probe => probe.bounds.Contains(place)).OrderByDescending(probe => probe.importance)
            .ThenBy(probe => probe.bounds.size.x * probe.bounds.size.y * probe.bounds.size.z).FirstOrDefault();
        return best == null ? -1 : Array.IndexOf(_probes, best);
    }
}
