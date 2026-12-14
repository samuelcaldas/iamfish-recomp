using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace IamFish.Rendering
{
    public sealed class IamFishHeightFogFeature : ScriptableRendererFeature
    {
        [SerializeField] private Shader shader;
        private Material material;
        private FogPass pass;
        private LightingPass lighting;
        public override void Create()
        {
            CoreUtils.Destroy(material);
            material = shader != null ? CoreUtils.CreateEngineMaterial(shader) : null;
            lighting = new LightingPass { renderPassEvent = RenderPassEvent.BeforeRenderingOpaques };
            pass = new FogPass { renderPassEvent = RenderPassEvent.BeforeRenderingTransparents };
            pass.ConfigureInput(ScriptableRenderPassInput.Depth);
        }

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData data)
        {
            if (material == null || data.cameraData.camera.orthographic ||
                SystemInfo.graphicsDeviceType != GraphicsDeviceType.Vulkan ||
                data.cameraData.camera.stereoEnabled || data.cameraData.renderType != CameraRenderType.Base)
                return;
            renderer.EnqueuePass(lighting);
            pass.target = renderer.cameraColorTarget;
            pass.material = material;
            renderer.EnqueuePass(pass);
        }

        protected override void Dispose(bool disposing) { CoreUtils.Destroy(material); }

        private sealed class LightingPass : ScriptableRenderPass
        {
            public override void Execute(ScriptableRenderContext context, ref RenderingData data)
            {
                var stack = VolumeManager.instance.stack;
                var indirect = stack.GetComponent<IamFishIndirect>();
                var shadow = stack.GetComponent<IamFishShadow>();
                var reflection = stack.GetComponent<IamFishReflection>();
                var refraction = stack.GetComponent<IamFishRefraction>();
                var cmd = CommandBufferPool.Get("IAmFish lighting");
                try
                {
                    cmd.SetGlobalVector("_IamFishIndirect", new Vector4(indirect.indirectDiffuseLightingMultiplier.value,
                        indirect.reflectionLightingMultiplier.value * indirect.reflectionProbeIntensityMultiplier.value,
                        shadow.maxShadowDistance.value, 1));
                    cmd.SetGlobalVector("_IamFishScreen", new Vector4(reflection.enabled.value ? 1f : 0f,
                        reflection.screenFadeDistance.value, reflection.depthBufferThickness.value, refraction.screenFadeDistance.value));
                    context.ExecuteCommandBuffer(cmd);
                }
                finally { CommandBufferPool.Release(cmd); }
            }
        }

        private sealed class FogPass : ScriptableRenderPass
        {
            private static readonly int TempId = Shader.PropertyToID("_IamFishHeightFogTemp");
            public RenderTargetIdentifier target;
            public Material material;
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
                    int sky = env.skyType.value;
                    if (sky == 1 && hdri.hdriSky.value == null) sky = 0;
                    bool enabled = fog.active && fog.enabled.value;
                    if (enabled || sky != 0)
                    {
                        var desc = data.cameraData.cameraTargetDescriptor;
                        desc.depthBufferBits = 0;
                        desc.msaaSamples = 1;
                        cmd.GetTemporaryRT(TempId, desc, FilterMode.Bilinear);
                        float h = Mathf.Max(0.01f, fog.maximumHeight.value - fog.baseHeight.value) * 0.144765f;
                        material.SetVector("_Params", new Vector4(fog.baseHeight.value, h,
                            enabled ? 1f / Mathf.Max(1f, fog.meanFreePath.value) : 0f, fog.maxFogDistance.value));
                        material.SetColor("_FogColor", fog.color.value);
                        material.SetColor("_Tint", fog.tint.value);
                        material.SetColor("_Albedo", fog.albedo.value);
                        material.SetVector("_Mode", new Vector4(sky, (int)fog.colorMode.value,
                            fog.enableVolumetricFog.value ? 1 : 0, Mathf.Clamp(fog.anisotropy.value, -0.95f, 0.95f)));
                        if (sky == 1) material.SetTexture("_SkyCube", hdri.hdriSky.value);
                        material.SetFloat("_Rotation", hdri.rotation.value * Mathf.Deg2Rad);
                        material.SetColor("_Zenith", sky == 3 ? gradient.top.value :
                            physical.zenithTint.value * physical.airTint.value * new Color(0.25f,0.49f,0.91f));
                        material.SetColor("_Horizon", sky == 3 ? gradient.middle.value : physical.horizonTint.value);
                        material.SetColor("_Ground", sky == 3 ? gradient.bottom.value : physical.groundTint.value);
                        float ev = sky == 1 ? hdri.exposure.value : sky == 3 ? gradient.exposure.value : physical.exposure.value;
                        float mult = sky == 1 ? hdri.multiplier.value : sky == 3 ? gradient.multiplier.value : physical.multiplier.value;
                        material.SetFloat("_SkyGain", Mathf.Pow(2f, ev) * mult);
                        material.SetFloat("_Diffusion", sky == 3 ? gradient.gradientDiffusion.value : 1f);
                        Blit(cmd, target, TempId, material, 0);
                        Blit(cmd, TempId, target);
                        cmd.ReleaseTemporaryRT(TempId);
                    }
                    context.ExecuteCommandBuffer(cmd);
                }
                finally { CommandBufferPool.Release(cmd); }
            }
        }
    }
}
