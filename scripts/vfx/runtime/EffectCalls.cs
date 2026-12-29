using UnityEngine;
using UnityEngine.VFX;

namespace IamFish.Effects
{
    /// <summary>The calls the game makes on an effect. Each goes to the original component and to its fallback.</summary>
    public static class EffectCalls
    {
        public const string PlayEvent = "OnPlay";
        public const string StopEvent = "OnStop";

        public static void Play(VisualEffect effect)
        {
            effect.Play();
            if (effect.TryGetComponent(out ParticleFallback fallback))
            {
                fallback.Play();
            }
        }

        public static void Stop(VisualEffect effect)
        {
            effect.Stop();
            if (effect.TryGetComponent(out ParticleFallback fallback))
            {
                fallback.Stop();
            }
        }

        public static void SendEvent(VisualEffect effect, string name)
        {
            effect.SendEvent(name);
            if (!effect.TryGetComponent(out ParticleFallback fallback))
            {
                return;
            }
            if (name == StopEvent)
            {
                fallback.Stop();
                return;
            }
            fallback.Play();
        }

        public static void SetFloat(VisualEffect effect, int id, float value) =>
            Set(effect, id, new Vector4(value, 0f));

        public static void SetVector4(VisualEffect effect, int id, Vector4 value) => Set(effect, id, value);

        private static void Set(VisualEffect effect, int id, Vector4 value)
        {
            if (effect.TryGetComponent(out ParticleFallback fallback))
            {
                fallback.Set(id, value);
            }
        }
    }
}
