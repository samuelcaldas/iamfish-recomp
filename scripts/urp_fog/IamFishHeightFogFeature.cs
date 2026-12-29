using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using System;
using System.Globalization;

namespace IamFish.Rendering
{
    public sealed class IamFishHeightFogFeature : ScriptableRendererFeature
    {
        private static readonly int SceneColorId = Shader.PropertyToID("_IamFishSceneColor");
        [SerializeField] private Shader shader;
        private Material material;
        private FogPass pass;
        private LightingPass lighting;
        private TonePass tone;
        private IamFishSky sky;
        private static GameObject defaults;
        // Stored lights already carry the reference exposure; other authored nits still need it (ADR 0004).
        internal const float ReferenceExposure = 1f / (1.2f * 2048f);
        private bool disableLighting;
        private static bool? disableEnvironmentPassForDiagnostics;
        private static bool diagnosticSwitchLogged;
        private static bool? disableHeightFogForDiagnostics;
        private static bool heightFogDiagnosticSwitchLogged;
        private static int? environmentDebugMode;
        private static bool environmentDebugModeLogged;
        public override void Create()
        {
            CoreUtils.Destroy(material);
            material = shader != null ? CoreUtils.CreateEngineMaterial(shader) : null;
            disableLighting = Debug.isDebugBuild && Array.IndexOf(
                Environment.GetCommandLineArgs(), "-iamfish-disable-lighting-pass") >= 0;
            if (disableLighting) Debug.LogWarning("[IamFishEnvironmentTrace] Diagnostic switch active: lighting pass skipped.");
            lighting = new LightingPass { renderPassEvent = RenderPassEvent.BeforeRenderingOpaques };
            tone = new TonePass { renderPassEvent = RenderPassEvent.BeforeRenderingPrepasses + 1 };
            pass = new FogPass { renderPassEvent = RenderPassEvent.BeforeRenderingTransparents };
            pass.ConfigureInput(ScriptableRenderPassInput.Depth);
            sky?.Release();
            sky = new IamFishSky();
        }

        /// <summary>
        /// Bloom and vignette of HDRP's default profile (Bloom_3 and Vignette_0), below every authored volume.
        /// The other default components are constructor values of the IamFish classes.
        /// </summary>
        private static void EnsureDefaults()
        {
            if (defaults != null || !Application.isPlaying) return;
            defaults = new GameObject("IamFish default volume") { hideFlags = HideFlags.HideAndDontSave };
            DontDestroyOnLoad(defaults);
            var volume = defaults.AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = -1000;
            volume.profile.Add<Bloom>().intensity.Override(0.155f);
            var vignette = volume.profile.Add<Vignette>();
            vignette.intensity.Override(0.366f);
            vignette.color.Override(Color.black);
        }

        /// <summary>One camera owns the sky, so that cameras with other volume masks do not rebuild it in turns.</summary>
        private void UpdateSky(ref RenderingData data)
        {
            var camera = data.cameraData.camera;
            if (material == null || data.cameraData.cameraType != CameraType.Game || camera.targetTexture != null
                || !data.cameraData.postProcessEnabled) return;
            var stack = VolumeManager.instance.stack;
            var physical = stack.GetComponent<IamFishAtmosphere>();
            var gradient = stack.GetComponent<IamFishGradient>();
            var hdri = stack.GetComponent<IamFishHdri>();
            int type = SkyType(stack);
            if (type != 1 && type != 3 && type != 4) return;
            var look = new IamFishSky.Look
            {
                type = type, sun = Vector3.up, gain = FogPass.SkyGain(type, hdri, gradient, physical),
                horizon = Tint(physical.horizonTint.value), zenith = Tint(physical.zenithTint.value),
                ground = Tint(physical.groundTint.value), aerosol = Tint(physical.aerosolTint.value),
                anisotropy = physical.aerosolAnisotropy.value
            };
            int index = data.lightData.mainLightIndex;
            if (type == 4 && index >= 0)
            {
                VisibleLight light = data.lightData.visibleLights[index];
                look.sun = -(Vector3)light.localToWorldMatrix.GetColumn(2);
                look.light = Tint(light.finalColor) * Mathf.PI;
            }
            if (type == 3)
            {
                look.horizon = Linear(gradient.middle.value);
                look.zenith = Linear(gradient.top.value);
                look.ground = Linear(gradient.bottom.value);
                look.diffusion = gradient.gradientDiffusion.value;
            }
            if (type == 1)
            {
                look.space = hdri.hdriSky.value as Cubemap;
                look.rotation = hdri.rotation.value * Mathf.Deg2Rad;
            }
            sky.Update(look, camera.gameObject.scene.handle, material);
        }

        private static int SkyType(VolumeStack stack)
        {
            int type = stack.GetComponent<IamFishEnvironment>().skyType.value;
            return type == 1 && !(stack.GetComponent<IamFishHdri>().hdriSky.value is Cubemap) ? 0 : type;
        }

        // HDRP sent sky and fog colours to the GPU as typed; only its gradient sky went through a gamma conversion.
        private static Vector3 Tint(Color color) { return new Vector3(color.r, color.g, color.b); }
        private static Vector3 Linear(Color color) { return Tint(color.linear); }

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData data)
        {
            EnsureDefaults();
            // URP builds one grading table per camera, overlays included.
            if (material != null && data.cameraData.postProcessEnabled &&
                SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf))
            {
                tone.material = material;
                renderer.EnqueuePass(tone);
            }
            if (data.cameraData.renderType != CameraRenderType.Base) return;
            // Shaders read these globals even where the full-screen pass below cannot run.
            UpdateSky(ref data);
            if (!disableLighting) renderer.EnqueuePass(lighting);
            if (material == null || data.cameraData.camera.orthographic ||
                !SupportsEnvironmentPass(SystemInfo.graphicsDeviceType) || data.cameraData.camera.stereoEnabled)
                return;
            if (IsEnvironmentPassDisabledForDiagnostics()) return;
            int debugMode = GetEnvironmentDebugMode();
            bool debugFinalTarget = debugMode > 0 && debugMode < 3 && data.cameraData.resolveFinalTarget;
            pass.renderPassEvent = debugFinalTarget
                ? RenderPassEvent.AfterRenderingPostProcessing
                : RenderPassEvent.BeforeRenderingTransparents;
            pass.target = debugFinalTarget
                ? new RenderTargetIdentifier(BuiltinRenderTextureType.CameraTarget)
                : renderer.cameraColorTarget;
            pass.copyBackWithBlit = debugFinalTarget ||
                (SystemInfo.copyTextureSupport & CopyTextureSupport.Basic) == 0;
            pass.material = material;
            pass.sky = sky;
            renderer.EnqueuePass(pass);
        }

        private static bool SupportsEnvironmentPass(GraphicsDeviceType device)
        {
            return device == GraphicsDeviceType.Vulkan || device == GraphicsDeviceType.OpenGLES3;
        }

        private bool IsEnvironmentPassDisabledForDiagnostics()
        {
            if (!Debug.isDebugBuild) return false;
            if (!disableEnvironmentPassForDiagnostics.HasValue)
            {
                disableEnvironmentPassForDiagnostics = Array.IndexOf(
                    Environment.GetCommandLineArgs(), "-iamfish-disable-environment-pass") >= 0;
            }

            if (disableEnvironmentPassForDiagnostics.Value && !diagnosticSwitchLogged)
            {
                Debug.LogWarning(disableLighting
                    ? "[IamFishEnvironmentTrace] Diagnostic switches active: sky/height-fog and lighting passes skipped."
                    : "[IamFishEnvironmentTrace] Diagnostic switch active: sky/height-fog pass skipped; lighting pass remains enabled.");
                diagnosticSwitchLogged = true;
            }
            return disableEnvironmentPassForDiagnostics.Value;
        }

        private static int GetEnvironmentDebugMode()
        {
            if (!Debug.isDebugBuild) return 0;
            if (!environmentDebugMode.HasValue)
            {
                var arguments = Environment.GetCommandLineArgs();
                environmentDebugMode = Array.IndexOf(arguments, "-iamfish-environment-debug=depth") >= 0 ? 1 :
                    Array.IndexOf(arguments, "-iamfish-environment-debug=background") >= 0 ? 2 :
                    Array.IndexOf(arguments, "-iamfish-environment-debug=copy") >= 0 ? 3 :
                    Array.IndexOf(arguments, "-iamfish-environment-debug=background-pre") >= 0 ? 4 : 0;
            }

            if (environmentDebugMode.Value != 0 && !environmentDebugModeLogged)
            {
                string mode = environmentDebugMode.Value == 1 ? "device-depth grayscale" :
                    environmentDebugMode.Value == 2 ? "background mask on final target (white=background)" :
                    environmentDebugMode.Value == 3 ? "camera color copy at production pass event" :
                    "background mask at production pass event (white=background)";
                Debug.LogWarning(string.Format(CultureInfo.InvariantCulture,
                    "[IamFishEnvironmentTrace] Diagnostic mode active: {0} output.", mode));
                environmentDebugModeLogged = true;
            }
            return environmentDebugMode.Value;
        }

        protected override void Dispose(bool disposing)
        {
            sky?.Release();
            CoreUtils.Destroy(material);
        }

        private sealed class LightingPass : ScriptableRenderPass
        {
            public override void Execute(ScriptableRenderContext context, ref RenderingData data)
            {
                var stack = VolumeManager.instance.stack;
                var indirect = stack.GetComponent<IamFishIndirect>();
                var shadow = stack.GetComponent<IamFishShadow>();
                var reflection = stack.GetComponent<IamFishReflection>();
                var refraction = stack.GetComponent<IamFishRefraction>();
                var grading = stack.GetComponent<ColorAdjustments>();
                bool exposed = data.cameraData.postProcessEnabled && grading.active;
                var cmd = CommandBufferPool.Get("IAmFish lighting");
                try
                {
                    // Unlit HDRP colours ignored exposure, so their shaders undo it (ADR 0004).
                    cmd.SetGlobalFloat("_IamFishUnlitScale", exposed ? Mathf.Pow(2f, -grading.postExposure.value) : 1f);
                    cmd.SetGlobalVector("_IamFishIndirect", new Vector4(indirect.indirectDiffuseLightingMultiplier.value,
                        indirect.reflectionLightingMultiplier.value * indirect.reflectionProbeIntensityMultiplier.value,
                        shadow.maxShadowDistance.value, 1));
                    cmd.SetGlobalVector("_IamFishScreen", new Vector4(reflection.enabled.value ? 1f : 0f,
                        reflection.screenFadeDistance.value, reflection.depthBufferThickness.value, refraction.screenFadeDistance.value));
                    FilterSunlight(cmd, stack, ref data);
                    context.ExecuteCommandBuffer(cmd);
                }
                finally { CommandBufferPool.Release(cmd); }
            }

            /// <summary>HDRP dimmed the sun on every surface by the air it crosses. URP has no such step.</summary>
            private static void FilterSunlight(CommandBuffer cmd, VolumeStack stack, ref RenderingData data)
            {
                int index = data.lightData.mainLightIndex;
                if (index < 0 || SkyType(stack) != 4) return;
                VisibleLight light = data.lightData.visibleLights[index];
                var physical = stack.GetComponent<IamFishAtmosphere>();
                Vector3 lost = Vector3.one - IamFishSkyModel.SunTransmittance(-light.localToWorldMatrix.GetColumn(2).y);
                Vector3 mean = Vector3.one * ((lost.x + lost.y + lost.z) / 3);
                lost = Vector3.LerpUnclamped(mean, lost, physical.alphaSaturation.value) * physical.alphaMultiplier.value;
                Color color = light.finalColor;
                cmd.SetGlobalVector("_MainLightColor", new Vector4(color.r * (1 - lost.x), color.g * (1 - lost.y), color.b * (1 - lost.z), color.a));
            }
        }

        /// <summary>
        /// Applies HDRP's tone curve to URP's grading table. URP only knows ACES and Neutral, and nearly every
        /// authored profile uses the custom curve. URP's own tonemapping stays off, so its table holds graded HDR.
        /// </summary>
        private sealed class TonePass : ScriptableRenderPass
        {
            private static readonly int TableId = Shader.PropertyToID("_InternalGradingLut");
            private static readonly int CopyId = Shader.PropertyToID("_IamFishToneTable");
            // Bound by hand: Blit only fills _MainTex when the shader declares it as a property, and reads grey otherwise.
            private static readonly int SourceId = Shader.PropertyToID("_IamFishToneSource");
            private readonly HableCurve curve = new HableCurve();
            private readonly Vector4[] segments = new Vector4[6];
            public Material material;
            public override void Execute(ScriptableRenderContext context, ref RenderingData data)
            {
                var settings = VolumeManager.instance.stack.GetComponent<IamFishTone>();
                int mode = settings.mode.value;
                if (mode < 1 || mode > 3 || data.postProcessingData.gradingMode != ColorGradingMode.HighDynamicRange) return;
                curve.Init(settings.toeStrength.value, settings.toeLength.value, settings.shoulderStrength.value,
                    settings.shoulderLength.value, settings.shoulderAngle.value, settings.gamma.value);
                segments[0] = curve.uniforms.toeSegmentA;
                segments[1] = curve.uniforms.toeSegmentB;
                segments[2] = curve.uniforms.midSegmentA;
                segments[3] = curve.uniforms.midSegmentB;
                segments[4] = curve.uniforms.shoSegmentA;
                segments[5] = curve.uniforms.shoSegmentB;
                int size = data.postProcessingData.lutSize;
                var cmd = CommandBufferPool.Get("IAmFish tone curve");
                try
                {
                    cmd.GetTemporaryRT(CopyId, size * size, size, 0, FilterMode.Point, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear);
                    cmd.SetGlobalVector("_ToneCurve", curve.uniforms.curve);
                    cmd.SetGlobalVectorArray("_ToneSegments", segments);
                    cmd.SetGlobalFloat("_ToneMode", mode);
                    cmd.SetGlobalTexture(SourceId, TableId);
                    cmd.Blit(TableId, CopyId, material, 2);
                    cmd.SetGlobalFloat("_ToneMode", 0);
                    cmd.SetGlobalTexture(SourceId, CopyId);
                    cmd.Blit(CopyId, TableId, material, 2);
                    cmd.ReleaseTemporaryRT(CopyId);
                    context.ExecuteCommandBuffer(cmd);
                }
                finally { CommandBufferPool.Release(cmd); }
            }
        }

        private sealed class FogPass : ScriptableRenderPass
        {
            private static readonly int TempId = Shader.PropertyToID("_IamFishHeightFogTemp");
            private static string lastTraceKey;
            private static float lastTraceTime = -1000f;
            public RenderTargetIdentifier target;
            public Material material;
            public IamFishSky sky;
            public bool copyBackWithBlit;
            public override void Execute(ScriptableRenderContext context, ref RenderingData data)
            {
                var stack = VolumeManager.instance.stack;
                var env = stack.GetComponent<IamFishEnvironment>();
                var fog = stack.GetComponent<IamFishHeightFog>();
                var physical = stack.GetComponent<IamFishAtmosphere>();
                var gradient = stack.GetComponent<IamFishGradient>();
                var hdri = stack.GetComponent<IamFishHdri>();
                var cmd = CommandBufferPool.Get("IAmFish sky and height fog");
                try
                {
                    int sky = this.sky.Ready ? SkyType(stack) : 0;
                    int debugMode = GetEnvironmentDebugMode();
                    bool enabled = fog.active && fog.enabled.value;
                    if (IsHeightFogDisabledForDiagnostics())
                    {
                        enabled = false;
                        if (!heightFogDiagnosticSwitchLogged)
                        {
                            Debug.LogWarning("[IamFishEnvironmentTrace] Diagnostic switch active: analytical height fog disabled; sky pass remains enabled.");
                            heightFogDiagnosticSwitchLogged = true;
                        }
                    }
                    float skyGain = sky == 0 ? 1f : SkyGain(sky, hdri, gradient, physical);
                    TraceEnvironment(data.cameraData, env, fog, sky, enabled, skyGain, SunState(data.lightData, this.sky.Ambient));
                    if (enabled || sky != 0 || debugMode != 0)
                    {
                        var desc = data.cameraData.cameraTargetDescriptor;
                        desc.depthBufferBits = 0;
                        desc.msaaSamples = 1;
                        cmd.GetTemporaryRT(TempId, desc, FilterMode.Bilinear);
                        float h = Mathf.Max(0.01f, fog.maximumHeight.value - fog.baseHeight.value) * 0.144765f;
                        material.SetVector("_Params", new Vector4(fog.baseHeight.value, h,
                            enabled ? 1f / Mathf.Max(1f, fog.meanFreePath.value) : 0f, fog.maxFogDistance.value));
                        material.SetVector("_FogColor", Tint(fog.color.value) * ReferenceExposure);
                        material.SetVector("_Tint", Tint(fog.tint.value));
                        material.SetVector("_Albedo", Tint(fog.albedo.value));
                        material.SetVector("_FogRange", new Vector4(fog.depthExtent.value, fog.mipFogMaxMip.value,
                            fog.mipFogNear.value, Mathf.Max(fog.mipFogFar.value, fog.mipFogNear.value + 0.01f)));
                        material.SetVector("_Ambient", this.sky.Ambient * fog.globalLightProbeDimmer.value);
                        material.SetVector("_Mode", new Vector4(sky, (int)fog.colorMode.value,
                            fog.enableVolumetricFog.value ? 1 : 0, Mathf.Clamp(fog.anisotropy.value, -0.95f, 0.95f)));
                        if (sky != 0) material.SetTexture("_SkyCube", this.sky.Cube);
                        if (sky == 1) material.SetTexture("_SpaceCube", hdri.hdriSky.value);
                        material.SetFloat("_Rotation", hdri.rotation.value * Mathf.Deg2Rad);
                        material.SetFloat("_SkyGain", skyGain);
                        material.SetFloat("_DepthReversedZ", SystemInfo.usesReversedZBuffer ? 1f : 0f);
                        material.SetFloat("_DiagnosticMode", debugMode == 4 ? 2 : debugMode);
                        cmd.SetGlobalTexture(SceneColorId, target);
                        var temporaryColor = new RenderTargetIdentifier(TempId);
                        CoreUtils.DrawFullScreen(cmd, material, temporaryColor);
                        if (copyBackWithBlit)
                        {
                            Blit(cmd, temporaryColor, target);
                        }
                        else
                        {
                            cmd.CopyTexture(temporaryColor, target);
                        }
                        RestoreCameraTarget(cmd, data.cameraData.renderer.cameraDepthTarget);
                        cmd.ReleaseTemporaryRT(TempId);
                    }
                    context.ExecuteCommandBuffer(cmd);
                }
                finally { CommandBufferPool.Release(cmd); }
            }

            // URP does not see targets changed inside Execute and keeps assuming color+depth are bound.
            // Binding color alone would draw every later transparent without a depth test.
            private void RestoreCameraTarget(CommandBuffer cmd, RenderTargetIdentifier depth)
            {
                if (depth == BuiltinRenderTextureType.CameraTarget)
                {
                    CoreUtils.SetRenderTarget(cmd, target, ClearFlag.None);
                    return;
                }
                CoreUtils.SetRenderTarget(cmd, target, depth, ClearFlag.None);
            }

            internal static float SkyGain(int sky, IamFishHdri hdri, IamFishGradient gradient, IamFishAtmosphere physical)
            {
                if (sky == 1)
                    return ReferenceExposure * Intensity(hdri.skyIntensityMode.value, hdri.exposure.value, hdri.multiplier.value,
                        hdri.desiredLuxValue.value, hdri.upperHemisphereLuxValue.value);
                if (sky == 3)
                    return ReferenceExposure * Intensity(gradient.skyIntensityMode.value, gradient.exposure.value, gradient.multiplier.value,
                        gradient.desiredLuxValue.value, gradient.upperHemisphereLuxValue.value);
                return Intensity(physical.skyIntensityMode.value, physical.exposure.value, physical.multiplier.value,
                    physical.desiredLuxValue.value, physical.upperHemisphereLuxValue.value);
            }

            private static float Intensity(int mode, float exposure, float multiplier, float desiredLux, float upperLux)
            {
                // HDRP's SkyIntensityMode selects one of three mutually exclusive authoring units.
                if (mode == 2) return multiplier;
                if (mode == 1) return desiredLux / Mathf.Max(upperLux, 1e-5f);
                if (mode == 0) return ColorUtils.ConvertEV100ToExposure(-exposure);
                return 1f;
            }

            private static bool IsHeightFogDisabledForDiagnostics()
            {
                if (!Debug.isDebugBuild) return false;
                if (!disableHeightFogForDiagnostics.HasValue)
                {
                    disableHeightFogForDiagnostics = Array.IndexOf(
                        Environment.GetCommandLineArgs(), "-iamfish-disable-height-fog") >= 0;
                }
                return disableHeightFogForDiagnostics.Value;
            }

            /// <summary>The light that the sky follows and the mean sky it gave: zero in both explains a black sky.</summary>
            private static string SunState(LightData lights, Vector4 ambient)
            {
                if (!Debug.isDebugBuild) return "";
                string mean = "skyMean=" + ((Vector3)ambient).ToString("F3");
                if (lights.mainLightIndex < 0) return "sun=none " + mean;
                VisibleLight light = lights.visibleLights[lights.mainLightIndex];
                string name = light.light != null ? light.light.name : "?";
                return string.Format(CultureInfo.InvariantCulture, "sun={0} height={1:0.00} strength={2:0.00} {3}",
                    name, -light.localToWorldMatrix.GetColumn(2).y, light.finalColor.maxColorComponent, mean);
            }

            private static void TraceEnvironment(CameraData cameraData, IamFishEnvironment env,
                IamFishHeightFog fog, int sky, bool fogEnabled, float skyGain, string sun)
            {
                if (!Debug.isDebugBuild) return;

                var camera = cameraData.camera;
                var trigger = cameraData.volumeTrigger;
                string scene = camera.gameObject.scene.name;
                string values = string.Format(CultureInfo.InvariantCulture,
                    "scene={0} camera={1} skyType={2} envActive={3} fogActive={4} fogEnabled={5} " +
                    "colorMode={6} meanFreePath={7:0.0} baseHeight={8:0.0} maximumHeight={9:0.0} " +
                    "maxFogDistance={10:0.0} volumetric={11} tint={12} color={13} albedo={14} " +
                    "anisotropy={15:0.00} depthReversedZ={16} skyGain={17:0.000} {18}",
                    scene, camera.name, sky, env.active, fog.active, fogEnabled, fog.colorMode.value,
                    fog.meanFreePath.value, fog.baseHeight.value, fog.maximumHeight.value,
                    fog.maxFogDistance.value, fog.enableVolumetricFog.value,
                    fog.tint.value.ToString("F2"), fog.color.value.ToString("F2"),
                    fog.albedo.value.ToString("F2"), fog.anisotropy.value, SystemInfo.usesReversedZBuffer, skyGain, sun);
                if (values == lastTraceKey && Time.unscaledTime - lastTraceTime < 5f) return;

                string position = camera.transform.position.ToString("F1");
                string triggerPosition = trigger != null ? trigger.position.ToString("F1") : "none";
                Debug.Log(string.Format(CultureInfo.InvariantCulture,
                    "[IamFishEnvironmentTrace] {0} cameraPosition={1} volumeMask={2} volumeTrigger={3}@{4}",
                    values, position, cameraData.volumeLayerMask.value,
                    trigger != null ? trigger.name : "none", triggerPosition));
                lastTraceKey = values;
                lastTraceTime = Time.unscaledTime;
            }
        }
    }
}
