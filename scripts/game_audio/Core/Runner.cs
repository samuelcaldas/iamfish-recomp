using System;
using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>A part of the sound tree at work: one file, or a container that starts others.</summary>
    public abstract class Runner
    {
        public abstract bool Finished { get; }

        /// <summary>Seconds until the end, or infinity.</summary>
        public virtual float Remaining => float.PositiveInfinity;

        public abstract void Start(float delay);

        /// <summary>Advance. gain comes from the containers above.</summary>
        public abstract void Tick(float seconds, float gain);

        public abstract void Pause(bool paused);

        public abstract void Stop();
    }

    /// <summary>Common part of the containers: the runners they started.</summary>
    public abstract class ContainerRunner : Runner
    {
        protected ContainerRunner(SoundNode node, ulong owner, RunnerFactory factory)
        {
            Node = node;
            Owner = owner;
            Factory = factory;
        }

        protected SoundNode Node { get; }

        protected ulong Owner { get; }

        protected RunnerFactory Factory { get; }

        protected List<Runner> Active { get; } = new List<Runner>();

        public override bool Finished => Active.Count == 0;

        public override float Remaining
        {
            get
            {
                float longest = 0f;
                foreach (Runner runner in Active) longest = Math.Max(longest, runner.Remaining);
                return longest;
            }
        }

        public override void Tick(float seconds, float gain)
        {
            foreach (Runner runner in Active) runner.Tick(seconds, gain);
            Active.RemoveAll(runner => runner.Finished);
        }

        public override void Pause(bool paused)
        {
            foreach (Runner runner in Active) runner.Pause(paused);
        }

        public override void Stop()
        {
            foreach (Runner runner in Active) runner.Stop();
            Active.Clear();
        }

        protected Runner Begin(uint child, float delay)
        {
            Runner runner = Factory.Create(child, Owner);
            if (runner == null) return null;
            runner.Start(delay);
            Active.Add(runner);
            return runner;
        }
    }
}
