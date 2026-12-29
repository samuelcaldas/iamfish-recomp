using System;
using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>Chooses the next child of a random or sequence container and remembers what played.</summary>
    public sealed class Picker
    {
        private readonly Random _random;
        private readonly Dictionary<uint, List<int>> _recent = new Dictionary<uint, List<int>>();
        private readonly Dictionary<uint, int> _steps = new Dictionary<uint, int>();

        public Picker(Random random)
        {
            _random = random;
        }

        /// <summary>A number from low to high.</summary>
        public float Between(float low, float high) => low + (float)_random.NextDouble() * (high - low);

        /// <summary>Index of the child to play, or -1 without children.</summary>
        public int Next(SoundNode node)
        {
            if (node.children.Length == 0) return -1;
            return node.sequence ? Step(node) : Draw(node);
        }

        private int Step(SoundNode node)
        {
            _steps.TryGetValue(node.id, out int step);
            _steps[node.id] = (step + 1) % node.children.Length;
            return step;
        }

        private int Draw(SoundNode node)
        {
            if (!_recent.TryGetValue(node.id, out List<int> recent)) _recent[node.id] = recent = new List<int>();
            int keep = Math.Min(node.avoidRepeat, node.children.Length - 1);
            while (recent.Count > keep) recent.RemoveAt(0);
            int chosen = Weighted(node, recent);
            recent.Add(chosen);
            return chosen;
        }

        private int Weighted(SoundNode node, List<int> recent)
        {
            double total = 0;
            for (int index = 0; index < node.children.Length; index++) total += Weight(node, index, recent);
            double mark = _random.NextDouble() * total;
            for (int index = 0; index < node.children.Length; index++)
            {
                mark -= Weight(node, index, recent);
                if (mark < 0) return index;
            }
            return 0;
        }

        private static double Weight(SoundNode node, int index, List<int> recent)
        {
            if (recent.Contains(index)) return 0;
            return index < node.weights.Length ? node.weights[index] : 1;
        }
    }
}
