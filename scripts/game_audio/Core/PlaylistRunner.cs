using System;

namespace IamFish.Audio
{
    /// <summary>Plays pieces of music in order. Each one starts on the exit mark of the one before, without a gap.</summary>
    public sealed class PlaylistRunner : ContainerRunner
    {
        /// <summary>Pieces are handed to the engine this early, which then starts them on the exact sample.</summary>
        private const float Ahead = 0.3f;

        private int _item = -1;
        private int _repeats;
        private int _rounds;
        private bool _over;
        private float _untilNext;

        public PlaylistRunner(SoundNode node, ulong owner, RunnerFactory factory) : base(node, owner, factory)
        {
        }

        public override bool Finished => _over && base.Finished;

        public override void Start(float delay)
        {
            SoundNode first = MoveOn();
            if (first != null) Play(first, delay);
        }

        public override void Tick(float seconds, float gain)
        {
            base.Tick(seconds, gain);
            if (_over) return;
            float rate = Math.Max(0.01f, Factory.Mixer.Compute(Node.id, Owner).Rate);
            _untilNext -= seconds * rate;
            if (_untilNext > Ahead) return;
            float wait = Math.Max(0f, _untilNext) / rate;
            SoundNode next = MoveOn();
            if (next != null) Play(next, wait);
        }

        public override void Stop()
        {
            base.Stop();
            _over = true;
        }

        private void Play(SoundNode segment, float delay)
        {
            Begin(segment.id, delay);
            SoundNode following = Peek() ?? segment;
            _untilNext = delay + (segment.entry + segment.duration - following.entry) / 1000f;
            Prepare(following);
            if (segment.duration <= 0f) _over = true;
        }

        /// <summary>The piece after the current one, with repeats of the piece and of the whole list.</summary>
        private SoundNode MoveOn()
        {
            if (_item < 0 || !Repeats(Loops(_item), ref _repeats))
            {
                _item++;
                _repeats = 0;
            }
            if (_item >= Node.children.Length)
            {
                _item = 0;
                if (!Repeats(Node.loop, ref _rounds)) _over = true;
            }
            SoundNode segment = _over || Node.children.Length == 0 ? null : Factory.Map.Node(Node.children[_item]);
            _over = segment == null;
            return segment;
        }

        private SoundNode Peek()
        {
            int item = Loops(_item) == 0 || _repeats + 1 < Loops(_item) ? _item : (_item + 1) % Node.children.Length;
            return Factory.Map.Node(Node.children[item]);
        }

        /// <summary>True while another repeat is due. Zero means for ever.</summary>
        private static bool Repeats(int count, ref int done)
        {
            if (count == 0) return true;
            done++;
            return done < count;
        }

        private int Loops(int item) => item < Node.loops.Length ? Node.loops[item] : 1;

        private void Prepare(SoundNode segment)
        {
            foreach (uint track in segment.children)
            {
                SoundNode node = Factory.Map.Node(track);
                if (node != null) Factory.Output.Prepare(node.media);
            }
        }
    }
}
