using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using IamFish.Audio;

/// <summary>Usage: GameAudioTests [sounds.json]. Exit 0 when all pass.</summary>
public static class Program
{
    private const ulong Fish = 7;
    private const ulong Car = 8;

    public static int Main(string[] arguments)
    {
        var tests = new Dictionary<string, Action>
        {
            ["hash of Wwise"] = Hash,
            ["volume adds along parents and buses"] = Volumes,
            ["volume slider"] = Slider,
            ["stop of a parent, only on its object"] = StopOnObject,
            ["pause and resume with exception"] = PauseResume,
            ["random does not repeat"] = NoRepeat,
            ["chain with a delay"] = Chain,
            ["switch follows a parameter"] = DrivenSwitch,
            ["music state change"] = MusicState,
            ["layers blend"] = Layers,
            ["playlist has no gap"] = Playlist,
            ["limit stops the oldest"] = LimitOldest,
            ["limit keeps the old"] = LimitNewest,
            ["distance"] = Distance,
            ["dead object ends its loop"] = DeadObject,
            ["unknown event is reported once"] = Unknown,
            ["delayed action and stop by number"] = Delayed,
            ["duck"] = Ducking,
        };
        if (arguments.Length > 0) tests["every event of the game"] = () => RealGame(arguments[0]);
        return tests.Count(test => !Passes(test.Key, test.Value)) == 0 ? 0 : 1;
    }

    private static bool Passes(string name, Action test)
    {
        try
        {
            test();
            Console.WriteLine($"ok    {name}");
            return true;
        }
        catch (Exception error)
        {
            Console.WriteLine($"FAIL  {name}: {error}");
            return false;
        }
    }

    private static void Check(bool condition, string what)
    {
        if (!condition) throw new InvalidOperationException(what);
    }

    private static void Near(double expected, double actual, double slack, string what) =>
        Check(Math.Abs(expected - actual) <= slack, $"{what}: expected {expected}, got {actual}");

    private static SoundNode File(uint id, uint parent = 0, Action<SoundNode> change = null)
    {
        var node = new SoundNode { id = id, kind = "sound", media = id, parent = parent };
        change?.Invoke(node);
        return node;
    }

    private static SoundAction Do(string kind, uint target, Action<SoundAction> change = null)
    {
        var action = new SoundAction { kind = kind, target = target };
        change?.Invoke(action);
        return action;
    }

    private static (SoundPlayer, FakeOutput) Make(SoundNode[] nodes, params SoundAction[][] events)
    {
        var data = new SoundData
        {
            nodes = nodes,
            events = events.Select((actions, index) => new SoundEvent { id = (uint)index + 1, actions = actions }).ToArray(),
            media = nodes.Where(node => node.media != 0).Select(node => new Media { id = node.media, seconds = 2f }).ToArray(),
        };
        return Make(data);
    }

    private static (SoundPlayer, FakeOutput) Make(SoundData data)
    {
        var output = new FakeOutput(data);
        return (new SoundPlayer(data, output, new Random(1)), output);
    }

    private static void Hash()
    {
        Check(SoundMath.Hash("Volume_Music") == SoundMath.Hash("volume_music"), "case");
        Check(SoundMath.Hash("SFX") == 393239870u, "SFX");
        Check(SoundMath.Hash("Play_FS_UI_Scroll ") != SoundMath.Hash("Play_FS_UI_Scroll"), "space counts");
    }

    private static void Volumes()
    {
        var mixer = new SoundNode { id = 20, kind = "mixer", volume = -3f, bus = 30 };
        var bus = new SoundNode { id = 30, kind = "bus", volume = -4f };
        var (player, output) = Make(new[] { File(1, 20, node => node.volume = -5f), mixer, bus }, new[] { Do("play", 1) });
        player.Post(1, Fish);
        Near(Math.Pow(10, -12 / 20.0), output.Voices[0].Gain, 1e-4, "gain");
    }

    private static void Slider()
    {
        var curve = new ParameterCurve { parameter = 99, property = "volume", decibel = true, x = new[] { 0f, 1f }, y = new[] { -1f, 0f }, shape = new[] { 4, 4 } };
        var bus = new SoundNode { id = 30, kind = "bus", curves = new[] { curve } };
        var (player, output) = Make(new[] { File(1, 0, node => node.bus = 30), bus }, new[] { Do("play", 1) });
        player.Syncs.SetValue(99, 0.5f, GameSyncs.Everywhere);
        player.Post(1, Fish);
        Near(0.5, output.Voices[0].Gain, 1e-3, "half");
        player.Syncs.SetValue(99, 0f, GameSyncs.Everywhere);
        output.Advance(player, 0.05);
        Near(0, output.Voices[0].Gain, 0, "mute");
    }

    private static void StopOnObject()
    {
        var (player, output) = Make(new[] { File(1, 20, node => node.loop = 0), new SoundNode { id = 20, kind = "mixer" } },
            new[] { Do("play", 1) }, new[] { Do("stop", 20, action => { action.onObject = true; action.fade = 500f; }) });
        player.Post(1, Fish);
        player.Post(1, Car);
        output.Advance(player, 1);
        player.Post(2, Fish);
        output.Advance(player, 0.25);
        Near(0.5, output.Voices[0].Gain, 0.1, "fading");
        output.Advance(player, 0.5);
        Check(output.Voices[0].Finished && !output.Voices[1].Finished, "only the fish stops");
        Check(player.PlayingCount == 1, "one left");
    }

    private static void PauseResume()
    {
        var (player, output) = Make(new[] { File(1), File(2, 0, node => node.bus = 30), new SoundNode { id = 30, kind = "bus" } },
            new[] { Do("play", 1), Do("play", 2) },
            new[] { Do("pause", 0, action => { action.everything = true; action.except = new[] { 30u }; }) },
            new[] { Do("resume", 0, action => action.everything = true) });
        player.Post(1, Fish);
        output.Advance(player, 0.5);
        player.Post(2, Fish);
        output.Advance(player, 5);
        Check(output.Voices[0].Paused && !output.Voices[0].Finished, "paused");
        Check(output.Voices[1].Finished, "music goes on");
        player.Post(3, Fish);
        output.Advance(player, 0.1);
        Check(!output.Voices[0].Paused && output.Voices[0].Gain > 0.9f, "resumed");
        output.Advance(player, 2);
        Check(player.PlayingCount == 0, "ended");
    }

    private static void NoRepeat()
    {
        var random = new SoundNode { id = 20, kind = "random", children = new uint[] { 1, 2, 3 }, weights = new[] { 50000, 50000, 50000 }, avoidRepeat = 1 };
        var (player, output) = Make(new[] { File(1, 20), File(2, 20), File(3, 20), random }, new[] { Do("play", 20) });
        for (int index = 0; index < 200; index++) player.Post(1, Fish);
        List<uint> order = output.Voices.Select(voice => voice.Media).ToList();
        Check(!order.Zip(order.Skip(1), (a, b) => a == b).Any(same => same), "repeat");
        Check(order.Distinct().Count() == 3, "all used");
    }

    private static void Chain()
    {
        var chain = new SoundNode { id = 20, kind = "random", sequence = true, continuous = true, children = new uint[] { 1, 2 }, transition = 3, transitionTime = 500f };
        var (player, output) = Make(new[] { File(1, 20), File(2, 20), chain }, new[] { Do("play", 20) });
        player.Post(1, Fish);
        output.Advance(player, 10);
        Check(output.Voices.Count == 2, $"{output.Voices.Count} voices");
        Near(2.5, output.Voices[1].StartedAt, 0.1, "second");
        Check(player.PlayingCount == 0, "ended");
    }

    private static void DrivenSwitch()
    {
        var node = new SoundNode { id = 20, kind = "switch", group = 5, cases = new uint[] { 50, 51 }, children = new uint[] { 1, 2 }, follows = true };
        var data = new SoundData
        {
            nodes = new[] { File(1, 20, file => file.loop = 0), File(2, 20, file => file.loop = 0), node },
            events = new[] { new SoundEvent { id = 1, actions = new[] { Do("play", 20) } } },
            media = new[] { new Media { id = 1, seconds = 1f }, new Media { id = 2, seconds = 1f } },
            drivenSwitches = new[] { new DrivenSwitch { group = 5, parameter = 6, x = new[] { 0f, 3f }, cases = new uint[] { 50, 51 } } },
        };
        var (player, output) = Make(data);
        player.Post(1, Fish);
        player.Syncs.SetValue(6, 4f, Fish);
        output.Advance(player, 0.1);
        Check(output.Sounding.Single().Media == 2, "second case");
    }

    private static void MusicState()
    {
        var node = new SoundNode { id = 20, kind = "switch", group = 5, usesState = true, follows = true, cases = new uint[] { 50 }, children = new uint[] { 1 } };
        var (player, output) = Make(new[] { File(1, 20, file => file.loop = 0), node }, new[] { Do("play", 20) }, new[] { Do("state", 50, action => action.group = 5) });
        player.Post(1, Fish);
        output.Advance(player, 1);
        Check(!output.Sounding.Any() && player.PlayingCount == 1, "waits");
        player.Post(2, Fish);
        output.Advance(player, 0.1);
        Check(output.Sounding.Single().Media == 1, "plays");
        player.StopAll(GameSyncs.Everywhere);
        output.Advance(player, 0.2);
        Check(player.PlayingCount == 0, "stops");
    }

    private static void Layers()
    {
        BlendCurve Blend(uint child, float low, float high) =>
            new BlendCurve { child = child, parameter = 6, x = new[] { 0f, 1f }, y = new[] { low, high }, shape = new[] { 4, 4 } };
        var node = new SoundNode { id = 20, kind = "layer", children = new uint[] { 1, 2 }, blends = new[] { Blend(1, 1f, 0f), Blend(2, 0f, 1f) } };
        var (player, output) = Make(new[] { File(1, 20), File(2, 20), node }, new[] { Do("play", 20) });
        player.Syncs.SetValue(6, 0.25f, Fish);
        player.Post(1, Fish);
        Near(0.75, output.Voices[0].Gain, 1e-3, "first");
        Near(0.25, output.Voices[1].Gain, 1e-3, "second");
    }

    private static void Playlist()
    {
        SoundNode Track(uint id, uint parent) => File(id, parent, node => node.kind = "track");
        var intro = new SoundNode { id = 11, kind = "segment", parent = 20, children = new uint[] { 1 }, duration = 1500f };
        var body = new SoundNode { id = 12, kind = "segment", parent = 20, children = new uint[] { 2 }, entry = 500f, duration = 1000f };
        var list = new SoundNode { id = 20, kind = "playlist", children = new uint[] { 11, 12 }, loops = new[] { 1, 0 } };
        var (player, output) = Make(new[] { Track(1, 11), Track(2, 12), intro, body, list }, new[] { Do("play", 20) });
        player.Post(1, Fish);
        output.Advance(player, 5.1);
        double[] starts = output.Voices.Select(voice => voice.StartedAt).ToArray();
        Check(starts.Length == 6, $"{starts.Length} starts");
        for (int index = 1; index < starts.Length; index++) Near(index, starts[index], 0.02, $"start {index}");
        player.StopAll(Fish);
        output.Advance(player, 0.2);
        Check(player.PlayingCount == 0, "stops");
    }

    private static void LimitOldest()
    {
        var (player, output) = Make(new[] { File(1, 0, node => { node.limit = 2; node.wholeGame = true; }) }, new[] { Do("play", 1) });
        for (int index = 0; index < 5; index++) player.Post(1, (ulong)index);
        Check(output.Voices.Select(voice => voice.Finished).SequenceEqual(new[] { true, true, true, false, false }), "two newest");
    }

    private static void LimitNewest()
    {
        var (player, output) = Make(new[] { File(1, 0, node => { node.limit = 1; node.keepOld = true; }) }, new[] { Do("play", 1) });
        player.Post(1, Fish);
        player.Post(1, Fish);
        player.Post(1, Car);
        Check(output.Voices.Count == 2, "one for each object");
    }

    private static void Distance()
    {
        var data = new SoundData
        {
            nodes = new[] { File(1, 0, node => { node.attenuated = true; node.attenuation = 9; }) },
            events = new[] { new SoundEvent { id = 1, actions = new[] { Do("play", 1) } } },
            media = new[] { new Media { id = 1, seconds = 1f } },
            attenuations = new[] { new Attenuation { id = 9, volume = new CurveData { decibel = true, x = new[] { 0f, 10f }, y = new[] { 0f, -1f }, shape = new[] { 4, 4 } } } },
        };
        var (player, output) = Make(data);
        output.Distances[Fish] = 5f;
        output.Distances[Car] = 50f;
        player.Post(1, Fish);
        player.Post(1, Car);
        Near(0.5, output.Voices[0].Gain, 1e-3, "near");
        Near(0, output.Voices[1].Gain, 0, "far");
    }

    private static void DeadObject()
    {
        var (player, output) = Make(new[] { File(1, 0, node => node.loop = 0) }, new[] { Do("play", 1) });
        player.Post(1, Fish);
        output.Dead.Add(Fish);
        output.Advance(player, 1);
        Check(player.PlayingCount == 0, "loop ended");
    }

    private static void Unknown()
    {
        var (player, output) = Make(new SoundNode[0]);
        Check(player.Post(77, Fish, "Nothing") == 0u && player.Post(77, Fish, "Nothing") == 0u, "zero");
        Check(output.Reports.Count == 1, "one report");
    }

    private static void Delayed()
    {
        var (player, output) = Make(new[] { File(1) }, new[] { Do("play", 1, action => action.delay = 500f) });
        uint first = player.Post(1, Fish);
        uint second = player.Post(1, Fish);
        player.Stop(first, 0f);
        output.Advance(player, 0.4);
        Check(output.Voices.Count == 0, "early");
        output.Advance(player, 0.2);
        Check(output.Voices.Count == 1, "one");
        player.Stop(second, 0f);
        output.Advance(player, 0.1);
        Check(player.PlayingCount == 0, "stopped");
    }

    private static void Ducking()
    {
        var voice = new SoundNode { id = 30, kind = "bus", ducks = new[] { new Duck { bus = 31, volume = -6f, fadeOut = 100f, fadeIn = 100f } } };
        var music = new SoundNode { id = 31, kind = "bus" };
        var (player, output) = Make(new[] { File(1, 0, node => node.bus = 30), File(2, 0, node => { node.bus = 31; node.loop = 0; }), voice, music },
            new[] { Do("play", 1) }, new[] { Do("play", 2) });
        player.Post(2, Fish);
        player.Post(1, Fish);
        output.Advance(player, 0.5);
        Near(0.5, output.Voices[0].Gain, 0.01, "quiet");
        output.Advance(player, 3);
        Near(1, output.Voices[0].Gain, 0.01, "back");
    }

    private static void RealGame(string path)
    {
        var data = JsonSerializer.Deserialize<SoundData>(System.IO.File.ReadAllText(path), new JsonSerializerOptions { IncludeFields = true });
        var silent = new List<string>();
        foreach (SoundEvent item in data.events)
        {
            var (player, output) = Make(data);
            foreach (SoundAction action in item.actions) action.probability = 100f;
            player.Post(item.id, Fish);
            output.Advance(player, 4, 1.0 / 20);
            player.StopAll(GameSyncs.Everywhere);
            output.Advance(player, 0.3);
            Check(player.PlayingCount == 0 && !output.Sounding.Any(), $"{item.name} does not stop");
            if (item.actions.Any(action => action.kind == "play") && output.Voices.Count == 0) silent.Add(item.name);
        }
        Console.WriteLine($"      {data.events.Length} events, silent: {string.Join(", ", silent)}");
        Check(silent.Count <= MostSilent, "too many silent events");
    }

    /// <summary>Events that need a state or a switch first, or whose data the game never had.</summary>
    private const int MostSilent = 8;
}
