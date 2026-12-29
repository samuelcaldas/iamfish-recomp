using System;
using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Effects
{
    [Serializable]
    public struct NamedVector
    {
        public string Name;
        public Vector4 Value;
    }

    [Serializable]
    public struct NamedAsset
    {
        public string Name;
        public UnityEngine.Object Value;
    }

    /// <summary>The values one component gives its effect. Numbers are stored in the x of a vector.</summary>
    public sealed class EffectValues
    {
        private readonly Dictionary<int, Vector4> _vectors = new Dictionary<int, Vector4>();
        private readonly Dictionary<string, UnityEngine.Object> _assets = new Dictionary<string, UnityEngine.Object>();

        public EffectValues(IEnumerable<NamedVector> vectors, IEnumerable<NamedAsset> assets)
        {
            foreach (NamedVector entry in vectors)
            {
                _vectors[Shader.PropertyToID(entry.Name)] = entry.Value;
            }
            foreach (NamedAsset entry in assets)
            {
                _assets[entry.Name] = entry.Value;
            }
        }

        /// <summary>Stores a value and tells whether it differs from the last one.</summary>
        public bool Set(int id, Vector4 value)
        {
            if (_vectors.TryGetValue(id, out Vector4 old) && old == value)
            {
                return false;
            }
            _vectors[id] = value;
            return true;
        }

        public float Number(string name, float original) => Vector(name, new Vector4(original, 0f)).x;

        public Vector4 Vector(string name, Vector4 original) =>
            _vectors.TryGetValue(Shader.PropertyToID(name), out Vector4 value) ? value : original;

        public Color Color(string name, Color original) => Vector(name, original);

        /// <summary>A texture or mesh the installer stored under this name.</summary>
        public T Asset<T>(string name) where T : UnityEngine.Object
        {
            if (_assets.TryGetValue(name, out UnityEngine.Object value) && value is T asset)
            {
                return asset;
            }
            throw new KeyNotFoundException($"The effect has no {typeof(T).Name} named {name}");
        }
    }
}
