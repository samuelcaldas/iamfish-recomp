using System;
using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>Creates runners and keeps the number of sounds inside the limits of their nodes.</summary>
    public sealed class RunnerFactory
    {
        private readonly List<FileRunner> _sounding = new List<FileRunner>();

        public RunnerFactory(SoundMap map, GameSyncs syncs, Mixer mixer, Picker picker, ISoundOutput output)
        {
            Map = map;
            Syncs = syncs;
            Mixer = mixer;
            Picker = picker;
            Output = output;
        }

        public SoundMap Map { get; }

        public GameSyncs Syncs { get; }

        public Mixer Mixer { get; }

        public Picker Picker { get; }

        public ISoundOutput Output { get; }

        /// <summary>Runner of a node, or null when the node cannot sound.</summary>
        public Runner Create(uint id, ulong owner)
        {
            SoundNode node = Map.Node(id);
            switch (node?.kind)
            {
                case "sound":
                case "track": return Map.Media(node.media) == null ? null : new FileRunner(node, owner, this);
                case "random": return node.continuous ? (Runner)new ChainRunner(node, owner, this) : new OneChildRunner(node, owner, this);
                case "switch": return new SwitchRunner(node, owner, this);
                case "layer": return new LayerRunner(node, owner, this);
                case "playlist": return new PlaylistRunner(node, owner, this);
                case "segment": return new TogetherRunner(node, owner, this);
                default: return null;
            }
        }

        /// <summary>Whether a new sound may start. Older ones make room when their node says so.</summary>
        public bool Admit(FileRunner sound)
        {
            _sounding.RemoveAll(other => other.Finished);
            foreach (SoundNode node in Map.Path(sound.Id))
            {
                if (node.limit > 0 && !MakeRoom(node, sound.Owner)) return false;
            }
            _sounding.Add(sound);
            return true;
        }

        /// <summary>Ids of all buses that carry a sound now.</summary>
        public void CollectBuses(ISet<uint> buses)
        {
            foreach (FileRunner sound in _sounding)
            {
                if (sound.Finished) continue;
                foreach (SoundNode node in Map.Path(sound.Id))
                {
                    if (node.kind == "bus") buses.Add(node.id);
                }
            }
        }

        private bool MakeRoom(SoundNode node, ulong owner)
        {
            List<FileRunner> rivals = _sounding.FindAll(other => !other.Finished && (node.wholeGame || other.Owner == owner) && Map.Contains(other.Id, node.id));
            if (rivals.Count < node.limit) return true;
            if (node.keepOld) return false;
            for (int index = 0; index <= rivals.Count - node.limit; index++) rivals[index].Stop();
            return true;
        }
    }
}
