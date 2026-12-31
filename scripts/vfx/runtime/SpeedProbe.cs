using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Unity.Profiling;
using Unity.Profiling.LowLevel;
using Unity.Profiling.LowLevel.Unsafe;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace IamFish.Effects
{
    /// <summary>
    /// Logs every few seconds what a frame costs: Unity's own timers and counters, and what the camera sees.
    /// Starts only with its argument. <see cref="SpeedTrials"/> switches parts off to learn what each one costs.
    /// </summary>
    internal sealed class SpeedProbe : MonoBehaviour
    {
        private const string Argument = "-iamfish-speed-probe";
        private const float Interval = 5f;
        private const double Milliseconds = 1e-6;
        private static readonly string[] Timers =
        {
            "PlayerLoop", "BehaviourUpdate", "LateBehaviourUpdate", "FixedBehaviourUpdate", "Physics.Processing",
            "Physics.Simulate", "Animators.Update", "DirectorUpdateAnimationBegin", "ParticleSystem.Update",
            "MeshSkinning.Update", "Inl_UniversalRenderPipeline.RenderSingleCamera", "CullScriptable", "CullSendEvents",
            "SRPBatcher.Flush", "SRPBRender.ApplyShader", "StdRender.ApplyShader", "RenderLoop.Draw", "Shadows.Draw", "Gfx.WaitForPresentOnGfxThread",
            "Gfx.WaitForRenderThread", "UGUI.Rendering.UpdateBatches", "GC.Collect", "CoroutinesDelayedCalls"
        };
        private static readonly string[] Counters =
        {
            "Batches Count", "SetPass Calls Count", "Triangles Count", "Vertices Count", "Shadow Casters Count"
        };

        private readonly List<(string Name, ProfilerRecorder Recorder)> _timers = new List<(string, ProfilerRecorder)>();
        private readonly List<(string Name, ProfilerRecorder Recorder)> _counters = new List<(string, ProfilerRecorder)>();
        private readonly SpeedTrials _trials = new SpeedTrials();
        private readonly FrameClock _clock = new FrameClock();
        private const int MarkerReports = 4;
        private const int MarkerFrames = 8;

        private int _frames;
        private int _reports;
        private float _since;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartWhenAsked()
        {
            if (Environment.GetCommandLineArgs().Contains(Argument))
            {
                DontDestroyOnLoad(new GameObject("Speed probe", typeof(SpeedProbe)));
            }
        }

        private void Awake()
        {
            const ProfilerRecorderOptions options = ProfilerRecorderOptions.Default | ProfilerRecorderOptions.SumAllSamplesInFrame;
            foreach (string name in Timers)
            {
                _timers.Add((name, new ProfilerRecorder(name, 64, options)));
            }
            foreach (string name in Counters)
            {
                _counters.Add((name, ProfilerRecorder.StartNew(ProfilerCategory.Render, name, 8)));
            }
            _timers.ForEach(timer => timer.Recorder.Start());
            _clock.Install();
        }

        private void OnDestroy()
        {
            _timers.ForEach(timer => timer.Recorder.Dispose());
            _counters.ForEach(counter => counter.Recorder.Dispose());
        }

        private void Update()
        {
            _frames++;
            if (_trials.Advance(View()))
            {
                Restart();
            }
        }

        private void Restart()
        {
            _frames = 0;
            _since = Time.realtimeSinceStartup;
            _clock.Clear();
        }

        /// <summary>The camera that draws last to the screen: cutscene cameras do not carry the main camera's tag.</summary>
        private static Camera View() =>
            Camera.allCameras.Where(view => view.targetTexture == null).OrderByDescending(view => view.pixelWidth * view.farClipPlane)
                .FirstOrDefault();

        private IEnumerator Start()
        {
            var pause = new WaitForSecondsRealtime(Interval);
            while (true)
            {
                yield return pause;
                string times = string.Join(", ", _timers.Where(timer => timer.Recorder.Valid && timer.Recorder.Count > 0)
                    .Select(timer => $"{timer.Name} {Number(Mean(timer.Recorder) * Milliseconds)}"));
                string counts = string.Join(", ", _counters.Select(counter => $"{counter.Name} {counter.Recorder.LastValue}"));
                double rate = _frames / Math.Max(0.001, Time.realtimeSinceStartup - _since);
                Debug.Log($"[iamfish-speed] {Number(rate)} frames/s ({_trials.Now}) at {Screen.width}x{Screen.height}, {SystemInfo.renderingThreadingMode}, time x{Number(Time.timeScale)}; ms: {times}; {counts}");
                Debug.Log($"[iamfish-clock] ({_trials.Now}) {_clock.Report(_frames)}");
                if (++_reports % MarkerReports == 0)
                {
                    Debug.Log($"[iamfish-seen] {Seen()}");
                    Debug.Log($"[iamfish-alive] {Alive()}");
                    yield return Costliest();
                }
                Restart();
            }
        }

        /// <summary>Times every marker of the engine for some frames and logs the most expensive ones, all threads summed.</summary>
        private static IEnumerator Costliest()
        {
            var handles = new List<ProfilerRecorderHandle>();
            ProfilerRecorderHandle.GetAvailable(handles);
            var recorders = new List<(string Name, ProfilerRecorder Recorder)>();
            foreach (ProfilerRecorderHandle handle in handles)
            {
                ProfilerRecorderDescription about = ProfilerRecorderHandle.GetDescription(handle);
                if (about.UnitType == ProfilerMarkerDataUnit.TimeNanoseconds)
                {
                    recorders.Add((about.Name, new ProfilerRecorder(handle, MarkerFrames, ProfilerRecorderOptions.SumAllSamplesInFrame)));
                }
            }
            recorders.ForEach(part => part.Recorder.Start());
            for (int frame = 0; frame < MarkerFrames; frame++)
            {
                yield return null;
            }
            var top = recorders.Where(part => part.Recorder.Count > 0).Select(part => (part.Name, Time: Mean(part.Recorder) * Milliseconds))
                .OrderByDescending(part => part.Time).Take(60).ToArray();
            recorders.ForEach(part => part.Recorder.Dispose());
            Debug.Log("[iamfish-markers] " + string.Join(", ", top.Select(part => $"{part.Name} {Number(part.Time)}")));
        }

        private static double Mean(ProfilerRecorder recorder)
        {
            // Other threads add samples meanwhile, and the count can then pass the capacity for a moment.
            int count = Math.Min(recorder.Count, recorder.Capacity);
            double sum = 0;
            for (int index = 0; index < count; index++)
            {
                sum += recorder.GetSample(index).Value;
            }
            return count == 0 ? 0 : sum / count;
        }

        private static string Number(double value) => value.ToString("F1", CultureInfo.InvariantCulture);

        /// <summary>Visible renderers by distance, and the shaders and scene parts that most of them belong to.</summary>
        private static string Seen()
        {
            Camera view = View();
            if (view == null)
            {
                return "no camera";
            }
            Vector3 eye = view.transform.position;
            Renderer[] all = FindObjectsOfType<Renderer>();
            Renderer[] seen = all.Where(part => part.isVisible).ToArray();
            string distances = Group(seen, part => Band(Mathf.Sqrt(part.bounds.SqrDistance(eye))), 9);
            string shaders = Group(seen, part => part.sharedMaterial == null ? "none" : part.sharedMaterial.shader.name, 8);
            string places = Group(seen, Place, 14);
            string far = Group(seen.Where(part => part.bounds.SqrDistance(eye) > 1600f), Place, 6);
            string meshes = Group(seen, part => MeshOf(part) == null ? "none" : MeshOf(part).name, 25);
            string moving = Group(seen, Kind, 8);
            return $"by kind {moving}; camera {view.name} far {view.farClipPlane}; {seen.Length} of {all.Length}; thousand triangles by metres {distances}; "
                + $"by shader {shaders}; by place {places}; beyond 40 m {far}; by mesh {meshes}";
        }

        /// <summary>What the simulation has to move: bodies that do not rest, particles, and scripts by the engine event they use.</summary>
        private static string Alive()
        {
            Rigidbody[] bodies = FindObjectsOfType<Rigidbody>();
            Rigidbody[] awake = bodies.Where(body => !body.IsSleeping() && !body.isKinematic).ToArray();
            ParticleSystem[] systems = FindObjectsOfType<ParticleSystem>();
            ParticleSystem[] playing = systems.Where(system => system.isPlaying).ToArray();
            MonoBehaviour[] scripts = FindObjectsOfType<MonoBehaviour>();
            return $"{awake.Length} of {bodies.Length} bodies awake: {Common(awake, body => body.name)}; "
                + $"{playing.Length} of {systems.Length} particle systems play, {playing.Sum(system => system.particleCount)} particles, "
                + $"{playing.Count(system => system.collision.enabled)} collide, {playing.Count(system => system.subEmitters.enabled)} with others inside: {Common(playing, system => system.name)}; "
                + string.Join("; ", new[] { "FixedUpdate", "Update", "LateUpdate" }.Select(name => $"{name}: {Common(scripts.Where(script => Has(script, name)), script => script.GetType().Name)}"));
        }

        private static bool Has(MonoBehaviour script, string method)
        {
            const System.Reflection.BindingFlags all = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.Public
                | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.DeclaredOnly;
            for (Type type = script.GetType(); type != null && type != typeof(MonoBehaviour); type = type.BaseType)
            {
                if (type.GetMethod(method, all, null, Type.EmptyTypes, null) != null) return true;
            }
            return false;
        }

        private static string Common<T>(IEnumerable<T> parts, Func<T, string> key) => string.Join(", ", parts.GroupBy(key)
            .OrderByDescending(group => group.Count()).Take(20).Select(group => $"{group.Key} {group.Count()}"));

        private static string Band(float distance)
        {
            int[] ends = { 5, 10, 20, 40, 80, 160, 320, 640 };
            int end = ends.FirstOrDefault(limit => distance < limit);
            return end == 0 ? "far" : "<" + end;
        }

        /// <summary>Whether an object could be joined with others: only one that neither moves nor changes.</summary>
        private static string Kind(Renderer part)
        {
            if (!(part is MeshRenderer)) return part.GetType().Name;
            if (part.GetComponentInParent<Rigidbody>() != null) return "rigidbody";
            if (part.GetComponentInParent<Animator>() != null || part.GetComponentInParent<Animation>() != null) return "animation";
            string levels = part.GetComponentInParent<LODGroup>() != null ? " with levels of detail" : "";
            return (part.GetComponentsInParent<MonoBehaviour>(true).Length > 0 ? "script" : "still") + levels;
        }

        private static string Place(Renderer part)
        {
            Transform top = part.transform;
            Transform second = top;
            while (top.parent != null)
            {
                second = top;
                top = top.parent;
            }
            return top.name + "/" + second.name;
        }

        private static string Group(IEnumerable<Renderer> parts, Func<Renderer, string> key, int most) =>
            string.Join(", ", parts.GroupBy(key).Select(group => (group.Key, Count: group.Count(), Cost: group.Sum(Thousands)))
                .OrderByDescending(group => group.Cost).Take(most).Select(group => $"{group.Key}: {group.Cost:F0} in {group.Count}"));

        private static Mesh MeshOf(Renderer part)
        {
            if (part is SkinnedMeshRenderer skinned)
            {
                return skinned.sharedMesh;
            }
            var filter = part.GetComponent<MeshFilter>();
            return filter == null ? null : filter.sharedMesh;
        }

        private static float Thousands(Renderer part)
        {
            Mesh mesh = MeshOf(part);
            float sum = 0f;
            for (int index = 0; mesh != null && index < mesh.subMeshCount; index++)
            {
                sum += mesh.GetIndexCount(index) / 3000f;
            }
            return sum;
        }
    }
}
