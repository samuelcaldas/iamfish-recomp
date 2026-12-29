using System;
using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>Random or sequence container that plays one child for each event.</summary>
    public sealed class OneChildRunner : ContainerRunner
    {
        public OneChildRunner(SoundNode node, ulong owner, RunnerFactory factory) : base(node, owner, factory)
        {
        }

        public override void Start(float delay)
        {
            int index = Factory.Picker.Next(Node);
            if (index >= 0) Begin(Node.children[index], delay);
        }
    }

    /// <summary>Random or sequence container that plays its children one after the other.</summary>
    public sealed class ChainRunner : ContainerRunner
    {
        private const int CrossfadeAmplitude = 1;
        private const int CrossfadePower = 2;
        private const int Delay = 3;

        private readonly Dictionary<Runner, Ramp> _fades = new Dictionary<Runner, Ramp>();
        private int _left;
        private float _wait;
        private bool _waiting;
        private Runner _current;

        public ChainRunner(SoundNode node, ulong owner, RunnerFactory factory) : base(node, owner, factory)
        {
            _left = node.loop == 0 ? int.MaxValue : node.loop * node.children.Length;
        }

        public override bool Finished => _left <= 0 && base.Finished;

        public override float Remaining => _left > 0 ? float.PositiveInfinity : base.Remaining;

        private float Overlap => Node.transition == CrossfadeAmplitude || Node.transition == CrossfadePower ? Node.transitionTime / 1000f : 0f;

        public override void Start(float delay) => Advance(delay, 0f);

        public override void Tick(float seconds, float gain)
        {
            foreach (Runner runner in Active)
            {
                _fades[runner].Tick(seconds);
                runner.Tick(seconds, gain * _fades[runner].Value);
            }
            Active.RemoveAll(runner => runner.Finished && _fades.Remove(runner));
            if (_left > 0) Follow(seconds);
        }

        public override void Stop()
        {
            base.Stop();
            _fades.Clear();
            _left = 0;
        }

        private void Follow(float seconds)
        {
            if (_waiting)
            {
                _wait -= seconds;
                if (_wait <= 0f) Advance(0f, 0f);
                return;
            }
            if (_current != null && _current.Remaining > Overlap) return;
            if (Node.transition == Delay)
            {
                _waiting = true;
                _wait = Node.transitionTime / 1000f;
                return;
            }
            Advance(0f, Overlap);
        }

        private void Advance(float delay, float fade)
        {
            _waiting = false;
            _left = _left == int.MaxValue ? _left : _left - 1;
            if (_current != null && fade > 0f && _fades.TryGetValue(_current, out Ramp old)) old.MoveTo(0f, fade);
            int index = Factory.Picker.Next(Node);
            _current = index < 0 ? null : Begin(Node.children[index], delay);
            if (_current == null || _current.Finished)
            {
                Active.Remove(_current);
                _left = 0;
                return;
            }
            var ramp = new Ramp(fade > 0f ? 0f : 1f);
            ramp.MoveTo(1f, fade);
            _fades[_current] = ramp;
        }
    }

    /// <summary>Plays the children of the current switch or state, and follows changes when asked to.</summary>
    public sealed class SwitchRunner : ContainerRunner
    {
        private uint _case;

        public SwitchRunner(SoundNode node, ulong owner, RunnerFactory factory) : base(node, owner, factory)
        {
        }

        /// <summary>Music waits for the next state, a sound effect ends with its children.</summary>
        public override bool Finished => base.Finished && !(Node.usesState && Node.follows && !Stopped);

        private bool Stopped { get; set; }

        public override void Start(float delay)
        {
            _case = Current();
            for (int index = 0; index < Node.cases.Length; index++)
            {
                if (Node.cases[index] == _case) Begin(Node.children[index], delay);
            }
        }

        public override void Tick(float seconds, float gain)
        {
            if (Node.follows && Current() != _case)
            {
                base.Stop();
                Start(0f);
            }
            base.Tick(seconds, gain);
        }

        public override void Stop()
        {
            base.Stop();
            Stopped = true;
        }

        private uint Current()
        {
            uint value = Node.usesState ? Factory.Syncs.State(Node.group) : Factory.Syncs.Switch(Node.group, Owner);
            return value == 0u ? Node.defaultCase : value;
        }
    }

    /// <summary>Plays all children together. Parameters fade between them.</summary>
    public sealed class LayerRunner : ContainerRunner
    {
        private readonly Dictionary<Runner, uint> _children = new Dictionary<Runner, uint>();

        public LayerRunner(SoundNode node, ulong owner, RunnerFactory factory) : base(node, owner, factory)
        {
        }

        public override void Start(float delay)
        {
            foreach (uint child in Node.children)
            {
                Runner runner = Begin(child, delay);
                if (runner != null) _children[runner] = child;
            }
        }

        public override void Tick(float seconds, float gain)
        {
            foreach (Runner runner in Active) runner.Tick(seconds, gain * Blend(_children[runner]));
            Active.RemoveAll(runner => runner.Finished);
        }

        private float Blend(uint child)
        {
            float gain = 1f;
            foreach (BlendCurve curve in Node.blends)
            {
                if (curve.child != child || !SoundMath.HasPoints(curve)) continue;
                float value = SoundMath.Evaluate(curve, Factory.Syncs.Value(curve.parameter, Owner));
                gain *= curve.decibel ? SoundMath.ToGain(value) : Math.Max(0f, value);
            }
            return gain;
        }
    }

    /// <summary>The tracks of a piece of music, or any node that only holds others.</summary>
    public sealed class TogetherRunner : ContainerRunner
    {
        public TogetherRunner(SoundNode node, ulong owner, RunnerFactory factory) : base(node, owner, factory)
        {
        }

        public override void Start(float delay)
        {
            foreach (uint child in Node.children) Begin(child, delay);
        }
    }
}
