using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.VFX;

namespace IamFish.Effects
{
    /// <summary>
    /// Shows a VFX Graph effect with particle systems (ADR 0005). Sits beside the original component, which
    /// draws nothing, and follows it. Added to scenes and prefabs by install_particle_fallbacks.py.
    /// </summary>
    [DisallowMultipleComponent]
    public sealed class ParticleFallback : MonoBehaviour
    {
        [SerializeField] private string _effect = "";
        [SerializeField] private string _initialEvent = "OnPlay";
        [SerializeField] private VisualEffect _source = null;
        [SerializeField] private Shader _particleShader = null;
        [SerializeField] private Shader _scaleShader = null;
        [SerializeField] private NamedVector[] _vectors = Array.Empty<NamedVector>();
        [SerializeField] private NamedAsset[] _assets = Array.Empty<NamedAsset>();

        private readonly List<IEffectPart> _parts = new List<IEffectPart>();
        private EffectValues _values;
        private bool _shown;
        private bool _dirty;

        public string Effect => _effect;

        /// <summary>The number of particles and meshes on screen now. Read by the smoke test.</summary>
        public int AliveCount
        {
            get
            {
                int alive = 0;
                foreach (IEffectPart part in _parts)
                {
                    alive += part.AliveCount;
                }
                return alive;
            }
        }

        private void Awake()
        {
            _values = new EffectValues(_vectors, _assets);
            foreach (EffectLayer layer in Recipes.For(_effect)(_values))
            {
                _parts.Add(new ParticlePart(layer, transform, LayerMaterials.For(_effect, layer, _particleShader)));
            }
            if (_effect == CheckpointScale.Effect)
            {
                _parts.Add(new CheckpointScale(_values, transform, _scaleShader));
            }
        }

        private void OnEnable()
        {
            _shown = false;
        }

        private void LateUpdate()
        {
            bool wanted = _source == null || _source.enabled;
            if (wanted != _shown)
            {
                Show(wanted);
            }
            if (_dirty && _shown)
            {
                Refresh();
            }
            foreach (IEffectPart part in _parts)
            {
                part.Advance(Time.deltaTime);
            }
        }

        private void Show(bool wanted)
        {
            _shown = wanted;
            foreach (IEffectPart part in _parts)
            {
                part.Show(wanted);
            }
            if (wanted && _initialEvent == EffectCalls.PlayEvent)
            {
                Play();
            }
        }

        private void Refresh()
        {
            _dirty = false;
            int index = 0;
            foreach (EffectLayer layer in Recipes.For(_effect)(_values))
            {
                _parts[index++].Tune(layer);
            }
        }

        public void Play()
        {
            foreach (IEffectPart part in _parts)
            {
                part.Play();
            }
        }

        public void Stop()
        {
            foreach (IEffectPart part in _parts)
            {
                part.Stop();
            }
        }

        public void Set(int id, Vector4 value)
        {
            if (_values != null && _values.Set(id, value))
            {
                _dirty = true;
            }
        }
    }
}
