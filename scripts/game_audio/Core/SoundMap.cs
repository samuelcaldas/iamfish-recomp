using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>The sound tree with quick access: parents, buses and position of each node.</summary>
    public sealed class SoundMap
    {
        private static readonly SoundNode[] None = new SoundNode[0];

        private readonly Dictionary<uint, SoundNode> _nodes = new Dictionary<uint, SoundNode>();
        private readonly Dictionary<uint, SoundEvent> _events = new Dictionary<uint, SoundEvent>();
        private readonly Dictionary<uint, Attenuation> _attenuations = new Dictionary<uint, Attenuation>();
        private readonly Dictionary<uint, Media> _media = new Dictionary<uint, Media>();
        private readonly Dictionary<uint, SoundNode[]> _paths = new Dictionary<uint, SoundNode[]>();
        private readonly List<SoundNode> _duckers = new List<SoundNode>();

        public SoundMap(SoundData data)
        {
            foreach (SoundNode node in data.nodes) _nodes[node.id] = node;
            foreach (SoundEvent item in data.events) _events[item.id] = item;
            foreach (Attenuation item in data.attenuations) _attenuations[item.id] = item;
            foreach (Media item in data.media) _media[item.id] = item;
            foreach (SoundNode node in data.nodes)
            {
                if (node.ducks.Length > 0) _duckers.Add(node);
            }
        }

        /// <summary>Buses that quieten others while they sound.</summary>
        public IReadOnlyList<SoundNode> Duckers => _duckers;

        public SoundEvent Event(uint id) => _events.TryGetValue(id, out SoundEvent found) ? found : null;

        public SoundNode Node(uint id) => _nodes.TryGetValue(id, out SoundNode found) ? found : null;

        public Media Media(uint id) => _media.TryGetValue(id, out Media found) ? found : null;

        /// <summary>The node, its parents, then its buses up to the master bus.</summary>
        public SoundNode[] Path(uint id)
        {
            if (_paths.TryGetValue(id, out SoundNode[] known)) return known;
            SoundNode[] path = Walk(Node(id));
            _paths[id] = path;
            return path;
        }

        public bool Contains(uint id, uint ancestor)
        {
            foreach (SoundNode node in Path(id))
            {
                if (node.id == ancestor) return true;
            }
            return false;
        }

        /// <summary>The node whose position settings count: the nearest that has its own, or the topmost.</summary>
        public SoundNode Placement(uint id)
        {
            SoundNode chosen = Node(id);
            foreach (SoundNode node in Path(id))
            {
                if (node.kind == "bus") break;
                chosen = node;
                if (node.ownPosition) break;
            }
            return chosen;
        }

        public Attenuation Loss(SoundNode placement)
        {
            if (!placement.attenuated) return null;
            return _attenuations.TryGetValue(placement.attenuation, out Attenuation found) ? found : null;
        }

        private SoundNode[] Walk(SoundNode start)
        {
            if (start == null) return None;
            var path = new List<SoundNode>();
            uint bus = 0;
            for (SoundNode node = start; node != null; node = Node(node.parent))
            {
                path.Add(node);
                if (bus == 0) bus = node.bus;
            }
            for (SoundNode node = Node(bus); node != null && !path.Contains(node); node = Node(node.bus)) path.Add(node);
            return path.ToArray();
        }
    }
}
