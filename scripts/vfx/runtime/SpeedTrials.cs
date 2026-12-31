using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace IamFish.Effects
{
    /// <summary>
    /// Switches parts of the picture off, to learn what each one costs. "-iamfish-try=a,b" keeps them off;
    /// "-iamfish-cycle=a,b" changes every 20 seconds between the usual picture and one part off, so that one run
    /// compares them at the same place. Names: noshadow, noocclusion, nobatcher, noopaque, nodepth, nopost, nolights,
    /// noparticles, sort (opaque objects by material, not by distance), shortshadow (half the distance), bakedshadow (objects with baked light cast no
    /// live shadow), shadow30 and shadow60 (nor do objects smaller than 30 or 60 cm), half (render scale 0.5), lod (LOD bias halved), near (far plane 60),
    /// norender (the camera sees nothing), nophysics (bodies stand still),
    /// twopass (see <see cref="LayeredPasses"/>), allparticles (see <see cref="FarParticles"/>), single (see <see cref="JoinRecord"/>).
    /// </summary>
    internal sealed class SpeedTrials
    {
        private const string Try = "-iamfish-try=";
        private const string Cycle = "-iamfish-cycle=";
        private const float PhaseSeconds = 20f;

        private readonly string[] _always = Asked(Try);
        private readonly string[] _cycle = Asked(Cycle);
        private readonly List<Action> _undo = new List<Action>();
        private int _phase = -1;

        /// <summary>What is off now, for the log.</summary>
        public string Now { get; private set; } = "usual";

        private static string[] Asked(string argument)
        {
            string asked = Environment.GetCommandLineArgs().FirstOrDefault(part => part.StartsWith(argument, StringComparison.Ordinal));
            return (asked ?? argument).Substring(argument.Length).Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
        }

        /// <summary>Call each frame. True when the picture changed, so that numbers of two phases do not mix.</summary>
        public bool Advance(Camera view)
        {
            var pipeline = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            if (pipeline == null || view == null || _always.Length + _cycle.Length == 0)
            {
                return false;
            }
            int phase = _cycle.Length == 0 ? 0 : (int)(Time.realtimeSinceStartup / PhaseSeconds) % (2 * _cycle.Length);
            if (phase == _phase)
            {
                return false;
            }
            _phase = phase;
            Undo();
            string[] off = phase % 2 == 1 ? _always.Append(_cycle[phase / 2]).ToArray() : _always;
            foreach (string name in off)
            {
                Remove(name, pipeline, view);
            }
            Now = off.Length == 0 ? "usual" : string.Join("+", off);
            return true;
        }

        private void Undo()
        {
            _undo.ForEach(restore => restore());
            _undo.Clear();
        }

        /// <summary>Sets a value and remembers the one it had.</summary>
        private void Set<T>(Func<T> read, Action<T> write, T value)
        {
            T before = read();
            _undo.Add(() => write(before));
            write(value);
        }

        private void Remove(string name, UniversalRenderPipelineAsset pipeline, Camera view)
        {
            switch (name)
            {
                case "noshadow": Set(() => pipeline.shadowDistance, value => pipeline.shadowDistance = value, 0f); break;
                case "twopass": Set(() => Shader.globalMaximumLOD, value => Shader.globalMaximumLOD = value, LayeredPasses.TwoPassLevel); break;
                case "noopaque": Set(() => pipeline.supportsCameraOpaqueTexture, value => pipeline.supportsCameraOpaqueTexture = value, false); break;
                case "nodepth": Set(() => pipeline.supportsCameraDepthTexture, value => pipeline.supportsCameraDepthTexture = value, false); break;
                case "nobatcher": Set(() => pipeline.useSRPBatcher, value => pipeline.useSRPBatcher = value, false); break;
                case "nolights": Set(() => pipeline.maxAdditionalLightsCount, value => pipeline.maxAdditionalLightsCount = value, 0); break;
                case "half": Set(() => pipeline.renderScale, value => pipeline.renderScale = value, 0.5f); break;
                case "lod": Set(() => QualitySettings.lodBias, value => QualitySettings.lodBias = value, QualitySettings.lodBias / 2f); break;
                case "near": Set(() => view.farClipPlane, value => { if (view != null) view.farClipPlane = value; }, 60f); break;
                case "noocclusion": Set(() => view.useOcclusionCulling, value => { if (view != null) view.useOcclusionCulling = value; }, false); break;
                case "nopost": Set(() => Post(view), value => SetPost(view, value), false); break;
                case "sort": Set(() => view.opaqueSortMode, value => { if (view != null) view.opaqueSortMode = value; }, OpaqueSortMode.NoDistanceSort); break;
                case "shortshadow": Set(() => pipeline.shadowDistance, value => pipeline.shadowDistance = value, pipeline.shadowDistance / 2f); break;
                case "bakedshadow": StopCasters(HasBakedLight); break;
                case "shadow30": StopCasters(part => Largest(part) < 0.3f); break;
                case "shadow60": StopCasters(part => Largest(part) < 0.6f); break;
                case "noparticles": HideParticles(); break;
                case "allparticles": Set(() => FarParticles.Allowed, value => FarParticles.Allowed = value, false); break;
                case "single": ShowSingles(true); _undo.Add(() => ShowSingles(false)); break;
                case "norender": Set(() => view.cullingMask, value => { if (view != null) view.cullingMask = value; }, 0); break;
                case "nophysics": Set(() => Physics.autoSimulation, value => Physics.autoSimulation = value, false); break;
                default: Debug.LogWarning($"[iamfish-speed] unknown part: {name}"); break;
            }
        }

        private static bool Post(Camera view) => view != null && view.GetUniversalAdditionalCameraData().renderPostProcessing;

        private static void SetPost(Camera view, bool value)
        {
            if (view != null)
            {
                view.GetUniversalAdditionalCameraData().renderPostProcessing = value;
            }
        }

        private static bool HasBakedLight(Renderer part)
        {
            const int NoLightmap = 0xFFFE;
            return part.lightmapIndex >= 0 && part.lightmapIndex < NoLightmap;
        }

        private static float Largest(Renderer part) => Mathf.Max(part.bounds.size.x, part.bounds.size.y, part.bounds.size.z);

        private void StopCasters(Func<Renderer, bool> chosen)
        {
            foreach (MeshRenderer part in UnityEngine.Object.FindObjectsOfType<MeshRenderer>())
            {
                if (chosen(part) && part.shadowCastingMode == ShadowCastingMode.On)
                {
                    part.shadowCastingMode = ShadowCastingMode.Off;
                    _undo.Add(() => { if (part != null) part.shadowCastingMode = ShadowCastingMode.On; });
                }
            }
        }

        private static void ShowSingles(bool singles)
        {
            foreach (JoinRecord record in UnityEngine.Object.FindObjectsOfType<JoinRecord>())
            {
                record.ShowSingles(singles);
            }
        }

        private void HideParticles()
        {
            foreach (ParticleSystem system in UnityEngine.Object.FindObjectsOfType<ParticleSystem>())
            {
                GameObject holder = system.gameObject;
                holder.SetActive(false);
                _undo.Add(() => { if (holder != null) holder.SetActive(true); });
            }
        }
    }
}
