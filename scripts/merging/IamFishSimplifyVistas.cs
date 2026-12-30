using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Gives the scenery that is always far away simpler meshes while an Android package is built. The scene files stay as they
/// are. Rules and limits: docs/specs/switch-performance/spec.md, "Distant scenery".
/// </summary>
public sealed class IamFishSimplifyVistas : IProcessSceneWithReport
{
    private const string Off = "-iamfishNoSimplify";
    private const string Tag = "[IamFishJoin] ";
    private const string Prefix = "vista_";
    private const int FewestVertices = 5000;
    private const float Reach = 20f;
    private const float Degrees = 60f;
    private const float Lines = 720f;
    /// <summary>A mesh that loses less than this share of its vertices stays as it is.</summary>
    private const float LeastGain = 0.2f;
    /// <summary>Metres. Small enough to change nothing that is seen, for the parts that can be reached.</summary>
    private const float SmallestCell = 0.001f;
    private const float CellStep = 1.25f;

    public int callbackOrder => 1;

    public void OnProcessScene(Scene scene, BuildReport report)
    {
        bool android = EditorUserBuildSettings.activeBuildTarget == BuildTarget.Android;
        if (report != null && android && !Environment.GetCommandLineArgs().Contains(Off))
        {
            Try(scene);
        }
    }

    /// <summary>Simplifies in memory, logs the result and saves nothing. Started by scripts/survey_merging.py.</summary>
    public static void Try(Scene scene)
    {
        GameObject[] roots = scene.GetRootGameObjects();
        MeshFilter[] vistas = roots.SelectMany(root => root.GetComponentsInChildren<MeshFilter>(false)).Where(IsVista).ToArray();
        Bounds[] played = roots.SelectMany(root => root.GetComponentsInChildren<Rigidbody>(true)).Select(body => Vector3Int.RoundToInt(body.position / Reach)).Distinct()
            .Select(place => new Bounds((Vector3)place * Reach, Vector3.one * (3f * Reach))).ToArray();
        if (vistas.Length == 0 || played.Length == 0) return;
        var made = new Dictionary<(Mesh, Matrix4x4), Mesh>();
        foreach (MeshFilter vista in vistas)
        {
            Simplify(scene, vista, played, made);
        }
    }

    private static bool IsVista(MeshFilter item) => item.sharedMesh != null && item.GetComponent<MeshRenderer>() != null
        && item.name.StartsWith(Prefix, StringComparison.OrdinalIgnoreCase) && item.sharedMesh.vertexCount >= FewestVertices;

    private static void Simplify(Scene scene, MeshFilter vista, Bounds[] played, Dictionary<(Mesh, Matrix4x4), Mesh> made)
    {
        Mesh before = vista.sharedMesh;
        Matrix4x4 place = vista.transform.localToWorldMatrix;
        Vector3 scale = vista.transform.lossyScale;
        float largest = Mathf.Max(Mathf.Abs(scale.x), Mathf.Abs(scale.y), Mathf.Abs(scale.z));
        if (largest <= 0f) return;
        float[] distances = Distances(before, place, played);
        string facts = $"{before.vertexCount} vertices, {distances.Min():F0} to {distances.Max():F0} m away";
        if (!made.TryGetValue((before, place), out Mesh after))
        {
            after = new SimplerMesh(before, vertex => CellAt(distances[vertex]) / largest).Finish();
            made[(before, place)] = after;
        }
        if (after.vertexCount > before.vertexCount * (1f - LeastGain))
        {
            Say(scene, vista.name, facts + ", kept: little to gain");
            return;
        }
        vista.sharedMesh = after;
        Say(scene, vista.name, facts + $", now {after.vertexCount} vertices");
    }

    /// <summary>The width of one picture line at this distance, rounded down to a step, so that neighbours share a cell size.</summary>
    private static float CellAt(float distance)
    {
        float line = distance * 2f * Mathf.Tan(Degrees / 2f * Mathf.Deg2Rad) / Lines;
        if (line <= SmallestCell) return SmallestCell;
        return SmallestCell * Mathf.Pow(CellStep, Mathf.Floor(Mathf.Log(line / SmallestCell, CellStep)));
    }

    /// <summary>For each vertex the distance to the nearest place where something can move. One distance for the whole mesh
    /// says little: the houses of an island are hundreds of metres apart.</summary>
    private static float[] Distances(Mesh mesh, Matrix4x4 place, Bounds[] played)
    {
        return mesh.vertices.Select(vertex => place.MultiplyPoint3x4(vertex))
            .Select(point => Mathf.Sqrt(played.Min(around => around.SqrDistance(point)))).ToArray();
    }

    private static void Say(Scene scene, string about, string text) => Debug.Log($"{Tag}{scene.path} | {about}: {text}");
}
