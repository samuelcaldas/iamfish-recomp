using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>One visible piece of an effect: a particle layer, or the checkpoint's mesh.</summary>
    internal interface IEffectPart
    {
        int AliveCount { get; }
        void Play();
        void Stop();
        void Show(bool shown);
        void Tune(EffectLayer layer);
        void Advance(float seconds);
    }

    internal sealed class ParticlePart : IEffectPart
    {
        private readonly ParticleSystem _system;

        public ParticlePart(EffectLayer layer, Transform parent, Material material)
        {
            _system = LayerBuilder.Build(layer, parent, material);
            LayerBuilder.Tune(_system, layer);
        }

        public int AliveCount => _system.particleCount;

        public void Play() => _system.Play(false);

        public void Stop() => _system.Stop(false, ParticleSystemStopBehavior.StopEmitting);

        public void Show(bool shown) => _system.gameObject.SetActive(shown);

        public void Tune(EffectLayer layer) => LayerBuilder.Tune(_system, layer);

        public void Advance(float seconds)
        {
        }
    }
}
