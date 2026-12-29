namespace IamFish.Audio
{
    /// <summary>One play action at work, with its fades.</summary>
    public sealed class Playing
    {
        private enum After
        {
            Nothing,
            Stop,
            Pause,
        }

        private readonly Runner _runner;
        private readonly Ramp _gain = new Ramp(1f);
        private After _after;
        private bool _paused;

        public Playing(uint id, ulong owner, uint node, Runner runner)
        {
            Id = id;
            Owner = owner;
            Node = node;
            _runner = runner;
        }

        public uint Id { get; }

        public ulong Owner { get; }

        public uint Node { get; }

        public bool Finished => _runner.Finished;

        public bool Endless => !_paused && float.IsPositiveInfinity(_runner.Remaining);

        public void Start(float fade)
        {
            if (fade > 0f)
            {
                _gain.MoveTo(0f, 0f);
                _gain.MoveTo(1f, fade);
            }
            _runner.Start(0f);
            _runner.Tick(0f, _gain.Value);
        }

        public void FadeOut(float seconds)
        {
            if (_after == After.Stop) return;
            if (_paused) _runner.Stop();
            _after = After.Stop;
            _gain.MoveTo(0f, seconds);
        }

        public void Pause(float seconds)
        {
            if (_paused || _after == After.Stop) return;
            _after = After.Pause;
            _gain.MoveTo(0f, seconds);
        }

        public void Resume(float seconds)
        {
            if (_after == After.Stop) return;
            _after = After.Nothing;
            _gain.MoveTo(1f, seconds);
            if (!_paused) return;
            _paused = false;
            _runner.Pause(false);
        }

        public void Tick(float seconds)
        {
            if (_paused) return;
            _gain.Tick(seconds);
            _runner.Tick(seconds, _gain.Value);
            if (_after == After.Nothing || !_gain.Arrived) return;
            if (_after == After.Stop) _runner.Stop();
            else Hold();
        }

        private void Hold()
        {
            _after = After.Nothing;
            _paused = true;
            _runner.Pause(true);
        }
    }
}
