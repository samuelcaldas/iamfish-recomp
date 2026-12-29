using UnityEngine;
using UnityEngine.Rendering;

namespace IamFish.Effects
{
    /// <summary>The golden fish scale over a checkpoint: one mesh that spins.</summary>
    internal sealed class CheckpointScale : IEffectPart
    {
        public const string Effect = "VFX_checkpoint_Scale";

        // The original adds SpinRate degrees every frame, at the 60 frames per second of the PC game.
        private const float FramesPerSecond = 60f;

        private static readonly int BaseColour = Shader.PropertyToID("_BaseColour");
        private static readonly int DetailColour = Shader.PropertyToID("_DetailColour");
        private static readonly int Opacity = Shader.PropertyToID("_Opacity");

        private readonly EffectValues _values;
        private readonly Transform _holder;
        private readonly MeshRenderer _renderer;
        private readonly MaterialPropertyBlock _block = new MaterialPropertyBlock();
        private float _angle;

        public CheckpointScale(EffectValues values, Transform parent, Shader shader)
        {
            _values = values;
            var holder = new GameObject("Scale", typeof(MeshFilter), typeof(MeshRenderer)) { layer = parent.gameObject.layer };
            _holder = holder.transform;
            _holder.SetParent(parent, false);
            _holder.localScale = Vector3.one * values.Number("Size", 0f);
            holder.GetComponent<MeshFilter>().sharedMesh = values.Asset<Mesh>("Mesh");
            _renderer = holder.GetComponent<MeshRenderer>();
            _renderer.sharedMaterial = MaterialFor(values, shader);
            _renderer.shadowCastingMode = ShadowCastingMode.Off;
        }

        public int AliveCount => _renderer.enabled ? 1 : 0;

        private static Material MaterialFor(EffectValues values, Shader shader)
        {
            var material = new Material(shader) { name = "Checkpoint scale" };
            material.SetTexture("_Mask", values.Asset<Texture>("Mask"));
            material.SetTexture("_Normal", values.Asset<Texture>("Normal"));
            material.SetTexture("_Noise", values.Asset<Texture>("FishScaleTest_noise"));
            material.SetTexture("_Ramp", values.Asset<Texture>("color_ramp_orange"));
            return material;
        }

        public void Play() => _renderer.enabled = true;

        public void Stop()
        {
        }

        public void Show(bool shown) => _holder.gameObject.SetActive(shown);

        public void Tune(EffectLayer layer)
        {
        }

        public void Advance(float seconds)
        {
            _angle = Mathf.Repeat(_angle + _values.Number("SpinRate", 2f) * FramesPerSecond * seconds, 360f);
            _holder.localRotation = Quaternion.Euler(0f, _angle, 0f);
            _block.SetColor(BaseColour, _values.Color("BaseColour", new Color(1.70688f, 0.61662f, 0f)));
            _block.SetColor(DetailColour, _values.Color("DetailColour", new Color(0.33f, 0f, 0f)));
            _block.SetFloat(Opacity, Mathf.Clamp01(_values.Number("Opacity", 1f)));
            _renderer.SetPropertyBlock(_block);
        }
    }
}
