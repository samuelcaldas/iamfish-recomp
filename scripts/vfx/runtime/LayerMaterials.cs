using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

namespace IamFish.Effects
{
    /// <summary>Shares one material between all components that show the same layer with the same image.</summary>
    internal static class LayerMaterials
    {
        private static readonly int MainTex = Shader.PropertyToID("_MainTex");
        private static readonly int Ramp = Shader.PropertyToID("_Ramp");
        private static readonly int ColorScale = Shader.PropertyToID("_ColorScale");
        private static readonly int LitAmount = Shader.PropertyToID("_Lit");
        private static readonly int Premultiplied = Shader.PropertyToID("_Premultiplied");
        private static readonly int AlphaFromRed = Shader.PropertyToID("_AlphaFromRed");
        private static readonly int AlphaScale = Shader.PropertyToID("_AlphaScale");
        private static readonly int SrcBlend = Shader.PropertyToID("_SrcBlend");
        private static readonly int DstBlend = Shader.PropertyToID("_DstBlend");
        private static readonly Dictionary<string, Material> Shared = new Dictionary<string, Material>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void ForgetWithTheScene()
        {
            Shared.Clear();
            SceneManager.sceneUnloaded += scene => Shared.Clear();
        }

        public static Material For(string effect, EffectLayer layer, Shader shader)
        {
            string key = $"{effect}/{layer.Name}/{layer.Image.GetInstanceID()}/{layer.ColorScale}/{layer.AlphaScale}";
            if (Shared.TryGetValue(key, out Material known) && known != null)
            {
                return known;
            }
            Material material = Create(layer, shader);
            Shared[key] = material;
            return material;
        }

        private static Material Create(EffectLayer layer, Shader shader)
        {
            var material = new Material(shader) { name = layer.Name, renderQueue = (int)RenderQueue.Transparent };
            material.SetTexture(MainTex, layer.Image);
            material.SetFloat(ColorScale, layer.ColorScale);
            material.SetFloat(LitAmount, layer.Lit ? 1f : 0f);
            material.SetFloat(Premultiplied, layer.Blend == LayerBlend.Premultiplied ? 1f : 0f);
            material.SetFloat(AlphaFromRed, layer.AlphaFromRed ? 1f : 0f);
            material.SetFloat(AlphaScale, layer.AlphaScale);
            material.SetFloat(SrcBlend, (float)(layer.Blend == LayerBlend.Premultiplied ? BlendMode.One : BlendMode.SrcAlpha));
            material.SetFloat(DstBlend, (float)(layer.Blend == LayerBlend.Additive ? BlendMode.One : BlendMode.OneMinusSrcAlpha));
            if (layer.Colors != null)
            {
                material.SetTexture(Ramp, Ramps.Bake(layer.Colors));
            }
            return material;
        }
    }
}
