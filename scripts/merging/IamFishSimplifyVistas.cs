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
        var made = new Dictionary<(Mesh, float), Mesh>();
        foreach (MeshFilter vista in vistas)
        {
            Simplify(scene, vista, played, made);
        }
    }

    private static bool IsVista(MeshFilter item) => item.sharedMesh != null && item.GetComponent<MeshRenderer>() != null
        && item.name.StartsWith(Prefix, StringComparison.OrdinalIgnoreCase) && item.sharedMesh.vertexCount >= FewestVertices;

    private static void Simplify(Scene scene, MeshFilter vista, Bounds[] played, Dictionary<(Mesh, float), Mesh> made)
    {
        float distance = Nearest(vista, played);
        float pixel = distance * 2f * Mathf.Tan(Degrees / 2f * Mathf.Deg2Rad) / Lines;
        Vector3 scale = vista.transform.lossyScale;
        float cell = pixel / Mathf.Max(Mathf.Abs(scale.x), Mathf.Abs(scale.y), Mathf.Abs(scale.z));
        Mesh before = vista.sharedMesh;
        string facts = $"{before.vertexCount} vertices, {distance:F0} m away, cell {pixel:F2} m";
        if (cell <= 0f)
        {
            Say(scene, vista.name, facts + ", kept: too near");
            return;
        }
        if (!made.TryGetValue((before, cell), out Mesh after))
        {
            after = new SimplerMesh(before, cell).Finish();
            made[(before, cell)] = after;
        }
        if (after.vertexCount > before.vertexCount * (1f - LeastGain))
        {
            Say(scene, vista.name, facts + ", kept: little to gain");
            return;
        }
        vista.sharedMesh = after;
        Say(scene, vista.name, facts + $", now {after.vertexCount} vertices");
    }

    /// <summary>The smallest distance from a vertex to a place where something can move. The box around the houses of a whole
    /// island says little: it is hundreds of metres wide and mostly empty.</summary>
    private static float Nearest(MeshFilter vista, Bounds[] played)
    {
        Matrix4x4 place = vista.transform.localToWorldMatrix;
        float nearest = float.MaxValue;
        foreach (Vector3 vertex in vista.sharedMesh.vertices)
        {
            Vector3 point = place.MultiplyPoint3x4(vertex);
            foreach (Bounds around in played) nearest = Mathf.Min(nearest, around.SqrDistance(point));
        }
        return Mathf.Sqrt(nearest);
    }

    private static void Say(Scene scene, string about, string text) => Debug.Log($"{Tag}{scene.path} | {about}: {text}");
}
