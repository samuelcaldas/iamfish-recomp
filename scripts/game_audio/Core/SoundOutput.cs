namespace IamFish.Audio
{
    /// <summary>Loudness, speed and filters of one voice at one moment.</summary>
    public struct Levels
    {
        /// <summary>Decibels.</summary>
        public float Volume;

        /// <summary>Hundredths of a semitone.</summary>
        public float Pitch;

        /// <summary>0 lets everything pass, 100 is the strongest.</summary>
        public float Lowpass;

        /// <summary>0 lets everything pass, 100 is the strongest.</summary>
        public float Highpass;

        /// <summary>Factor on the speed.</summary>
        public float Speed;

        public float Rate => (float)System.Math.Pow(2.0, Pitch / 1200.0) * Speed;
    }

    /// <summary>One sound file that plays.</summary>
    public interface ISoundVoice
    {
        bool Finished { get; }

        void Start(float delay);

        void Apply(float gain, Levels levels);

        void Pause(bool paused);

        void Stop();
    }

    /// <summary>What the player needs from the engine.</summary>
    public interface ISoundOutput
    {
        ISoundVoice Open(uint media, ulong owner, bool loop, bool panned);

        /// <summary>Load a sound that will play soon.</summary>
        void Prepare(uint media);

        float Distance(ulong owner);

        bool Alive(ulong owner);

        void Report(string message);
    }
}
