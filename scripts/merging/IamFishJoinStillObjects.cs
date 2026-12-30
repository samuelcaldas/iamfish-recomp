using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>
/// Joins the still objects of a level while an Android package is built, so that a slow processor draws fewer of them.
/// The scene files stay as they are. Rules and limits: docs/specs/switch-performance/spec.md.
/// </summary>
public sealed class IamFishJoinStillObjects : IProcessSceneWithReport
{
    private const string Off = "-iamfishNoJoin";
    private const string Compare = "-iamfishCompareJoined";
    private const string Tag = "[IamFishJoin] ";
    private const string ShadowShader = "Universal Render Pipeline/Lit";
    private const double MiB = 1024.0 * 1024.0;

    public int callbackOrder => 0;

    public void OnProcessScene(Scene scene, BuildReport report)
    {
        bool android = EditorUserBuildSettings.activeBuildTarget == BuildTarget.Android;
        if (report != null && android && !Environment.GetCommandLineArgs().Contains(Off))
        {
            new Level(scene).Join();
        }
    }

    /// <summary>Joins the levels in memory, logs the result and saves nothing. Started by scripts/survey_merging.py.</summary>
    public static void Try(Scene scene) => new Level(scene).Join();

    private sealed class Level
    {
        private readonly Scene _scene;
        private readonly JoinRules _rules;
        private readonly Dictionary<CullMode, Material> _shadows = new Dictionary<CullMode, Material>();
        private readonly bool _compare = Environment.GetCommandLineArgs().Contains(Compare);
        private readonly Dictionary<MeshRenderer, ShadowCastingMode> _throwing = new Dictionary<MeshRenderer, ShadowCastingMode>();
        private readonly Dictionary<MeshRenderer, MeshRenderer> _replaced = new Dictionary<MeshRenderer, MeshRenderer>();
        private readonly List<MeshRenderer> _shown = new List<MeshRenderer>();
        private Transform _root;
        private long _bytes;
        private int _joined;
        private int _shadowMeshes;

        public Level(Scene scene)
        {
            _scene = scene;
            _rules = new JoinRules(scene);
        }

        public void Join()
        {
            MeshRenderer[] all = _scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<MeshRenderer>(false)).ToArray();
            ILookup<string, MeshRenderer> verdicts = all.ToLookup(_rules.Verdict);
            MeshRenderer[] chosen = verdicts[JoinRules.Yes].ToArray();
            Say("objects", string.Join(", ", verdicts.OrderByDescending(group => group.Count()).Select(group => $"{group.Key} {group.Count()}")));
            Say("light probes", _rules.LightProbeCount.ToString());
            if (chosen.Length == 0)
            {
                return;
            }
            var holder = new GameObject("IamFish joined objects");
            SceneManager.MoveGameObjectToScene(holder, _scene);
            _root = holder.transform;
            JoinShadows(chosen);
            int before = chosen.Sum(part => part.sharedMaterials.Length);
            int single = JoinPictures(chosen);
            Say("result", $"{before} draws became {_joined + single}, shadows of {chosen.Length} objects became {_shadowMeshes}, {_bytes / MiB:F1} MiB of new meshes");
        }

        private void Say(string about, string text) => Debug.Log($"{Tag}{_scene.path} | {about}: {text}");

        private static Mesh MeshOf(MeshRenderer part) => part.GetComponent<MeshFilter>().sharedMesh;

        private static IEnumerable<JoinedMesh.Piece> Pieces(MeshRenderer part) => part.sharedMaterials.Select((material, index) =>
            new JoinedMesh.Piece { Mesh = MeshOf(part), Part = index, Place = part.localToWorldMatrix });

        private void JoinShadows(IEnumerable<MeshRenderer> chosen)
        {
            MeshRenderer[] throwing = chosen.Where(part => part.shadowCastingMode != ShadowCastingMode.Off && !part.sharedMaterials.Any(JoinRules.HasHoles)).ToArray();
            foreach (var group in throwing.GroupBy(part => (Cell: JoinRules.CellOf(part), part.gameObject.layer, part.renderingLayerMask, Side: SideOf(part), Areas: _rules.AreasOf(part))))
            {
                Vector3 origin = (Vector3)group.Key.Cell * JoinRules.Cell;
                var mesh = new JoinedMesh(MeshOf(group.First()), origin, true);
                foreach (JoinedMesh.Piece piece in group.SelectMany(Pieces)) mesh.Add(piece);
                MeshRenderer shadow = Show(mesh, $"shadow {group.Key.Cell}", origin, group.First(), ShadowMaterial(group.Key.Side), group.Key.Areas);
                shadow.shadowCastingMode = ShadowCastingMode.ShadowsOnly;
                _shadowMeshes++;
            }
            foreach (MeshRenderer part in throwing)
            {
                _throwing[part] = part.shadowCastingMode;
                part.shadowCastingMode = ShadowCastingMode.Off;
            }
        }

        /// <summary>Which sides of the surface stop the light.</summary>
        private static CullMode SideOf(MeshRenderer part)
        {
            if (part.shadowCastingMode == ShadowCastingMode.TwoSided) return CullMode.Off;
            Material material = part.sharedMaterials[0];
            return material.HasProperty("_Cull") ? (CullMode)(int)material.GetFloat("_Cull") : CullMode.Back;
        }

        private Material ShadowMaterial(CullMode side)
        {
            if (!_shadows.TryGetValue(side, out Material material))
            {
                material = new Material(Shader.Find(ShadowShader)) { name = $"IamFish shadow {side}" };
                material.SetFloat("_Cull", (float)side);
                _shadows[side] = material;
            }
            return material;
        }

        /// <summary>Returns how many draws stay single because nothing like them is near.</summary>
        private int JoinPictures(MeshRenderer[] chosen)
        {
            var groups = chosen.SelectMany(part => Pieces(part).Select((piece, index) => (Part: part, Piece: piece, Key: KeyOf(part, index))))
                .GroupBy(entry => entry.Key).ToArray();
            var shared = new HashSet<MeshRenderer>(groups.Where(group => group.Count() > 1).SelectMany(group => group.Select(entry => entry.Part)));
            foreach (var group in groups)
            {
                var entries = group.Where(entry => shared.Contains(entry.Part)).ToArray();
                if (entries.Length == 0) continue;
                MeshRenderer first = entries[0].Part;
                Vector3 origin = (Vector3)JoinRules.CellOf(first) * JoinRules.Cell;
                var mesh = new JoinedMesh(entries[0].Piece.Mesh, origin, false);
                foreach (var entry in entries) mesh.Add(entry.Piece);
                Material material = first.sharedMaterials[entries[0].Piece.Part];
                MeshRenderer shown = Show(mesh, material.name, origin, first, material, _rules.AreasOf(first));
                foreach (var entry in entries) _replaced[entry.Part] = shown;
                _joined++;
            }
            int single = chosen.Where(part => !shared.Contains(part)).Sum(part => part.sharedMaterials.Length);
            if (_compare)
            {
                Record(chosen);
                return single;
            }
            foreach (MeshRenderer part in shared) Remove(part);
            return single;
        }

        private string KeyOf(MeshRenderer part, int index) => $"{part.sharedMaterials[index].GetInstanceID()} {JoinRules.CellOf(part)} {part.gameObject.layer} "
            + $"{part.renderingLayerMask} {part.shadowCastingMode} {part.receiveShadows} {part.reflectionProbeUsage} {_rules.ProbeOf(part)} {part.lightProbeUsage} [{_rules.AreasOf(part)}] {JoinedMesh.Layout(MeshOf(part))}";

        private MeshRenderer Show(JoinedMesh joined, string name, Vector3 origin, MeshRenderer like, Material material, string areas)
        {
            var item = new GameObject(name) { layer = like.gameObject.layer };
            item.transform.SetParent(_root, false);
            item.transform.position = origin;
            item.AddComponent<MeshFilter>().sharedMesh = joined.Finish(name);
            var part = item.AddComponent<MeshRenderer>();
            part.sharedMaterial = material;
            part.shadowCastingMode = like.shadowCastingMode;
            part.receiveShadows = like.receiveShadows;
            part.renderingLayerMask = like.renderingLayerMask;
            part.lightProbeUsage = like.lightProbeUsage;
            part.reflectionProbeUsage = like.reflectionProbeUsage;
            part.motionVectorGenerationMode = like.motionVectorGenerationMode;
            part.probeAnchor = Anchor(item.transform, like);
            _shown.Add(part);
            _rules.Enlist(item, areas);
            _bytes += joined.Bytes;
            return part;
        }

        /// <summary>The engine chooses the reflection at this place, so the joined object gets that of its parts.</summary>
        private static Transform Anchor(Transform owner, MeshRenderer like)
        {
            var anchor = new GameObject("reflection").transform;
            anchor.SetParent(owner, false);
            anchor.position = like.probeAnchor != null ? like.probeAnchor.position : like.bounds.center;
            return anchor;
        }

        /// <summary>Keeps the single objects hidden, for a package that can show either.</summary>
        private void Record(MeshRenderer[] chosen)
        {
            var record = _root.gameObject.AddComponent<IamFish.Effects.JoinRecord>();
            record.Singles = chosen;
            record.SingleShadows = chosen.Select(part => _throwing.TryGetValue(part, out ShadowCastingMode mode) ? mode : part.shadowCastingMode).ToArray();
            record.Replacements = chosen.Select(part => _replaced.TryGetValue(part, out MeshRenderer shown) ? shown : null).ToArray();
            record.Joined = _shown.ToArray();
            foreach (MeshRenderer part in _replaced.Keys) part.enabled = false;
        }

        private static void Remove(MeshRenderer part)
        {
            GameObject item = part.gameObject;
            var filter = part.GetComponent<MeshFilter>();
            UnityEngine.Object.DestroyImmediate(part);
            UnityEngine.Object.DestroyImmediate(filter);
            if (item.transform.childCount == 0 && item.GetComponents<Component>().Length == 1)
            {
                UnityEngine.Object.DestroyImmediate(item);
            }
        }
    }
}
