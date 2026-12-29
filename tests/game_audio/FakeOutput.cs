using System;
using System.Collections.Generic;
using System.Linq;
using IamFish.Audio;

/// <summary>Voices with a simulated clock instead of sound.</summary>
public sealed class FakeOutput : ISoundOutput
{
    public readonly List<FakeVoice> Voices = new List<FakeVoice>();
    public readonly List<string> Reports = new List<string>();
    public readonly HashSet<ulong> Dead = new HashSet<ulong>();
    public readonly Dictionary<ulong, float> Distances = new Dictionary<ulong, float>();
    private readonly Dictionary<uint, float> _seconds;

    public FakeOutput(SoundData data)
    {
        _seconds = data.media.ToDictionary(item => item.id, item => item.seconds);
    }

    public double Now { get; private set; }

    public IEnumerable<FakeVoice> Sounding => Voices.Where(voice => !voice.Finished);

    public ISoundVoice Open(uint media, ulong owner, bool loop, bool panned)
    {
        var voice = new FakeVoice(this, media, loop ? double.PositiveInfinity : _seconds[media]) { Panned = panned };
        Voices.Add(voice);
        return voice;
    }

    public void Prepare(uint media)
    {
    }

    public float Distance(ulong owner) => Distances.TryGetValue(owner, out float found) ? found : 0f;

    public bool Alive(ulong owner) => !Dead.Contains(owner);

    public void Report(string message) => Reports.Add(message);

    public void Advance(SoundPlayer player, double seconds, double step = 1.0 / 60)
    {
        for (double end = Now + seconds; Now < end; Now += step)
        {
            player.Tick((float)step);
            foreach (FakeVoice voice in Voices) voice.Advance(step);
        }
    }
}

public sealed class FakeVoice : ISoundVoice
{
    private readonly FakeOutput _output;
    private readonly double _length;
    private double _position;
    private bool _paused;
    private bool _stopped;

    public FakeVoice(FakeOutput output, uint media, double length)
    {
        _output = output;
        Media = media;
        _length = length;
    }

    public uint Media { get; }
    public bool Panned { get; set; }
    public double StartedAt { get; private set; } = -1;
    public float Gain { get; private set; }
    public Levels Levels { get; private set; }
    public bool Paused => _paused;
    public bool Finished => _stopped || _position >= _length;

    public void Start(float delay) => StartedAt = _output.Now + delay;

    public void Apply(float gain, Levels levels)
    {
        if (float.IsNaN(gain) || float.IsNaN(levels.Rate) || levels.Rate <= 0f) throw new InvalidOperationException($"bad levels for {Media}");
        Gain = gain;
        Levels = levels;
    }

    public void Pause(bool paused) => _paused = paused;

    public void Stop() => _stopped = true;

    public void Advance(double seconds)
    {
        if (!_paused && StartedAt >= 0 && _output.Now >= StartedAt) _position += seconds * Levels.Rate;
    }
}
