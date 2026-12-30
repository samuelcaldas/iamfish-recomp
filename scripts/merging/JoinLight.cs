using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Finds objects that the light probes light alike. An object takes its light from one place, so a joined object gets
/// that of the object it was compared with (<see cref="Leader"/>), and nothing changes by more than the tolerance.
/// </summary>
internal sealed class JoinLight
{
    private const float Tolerance = 0.2f;
    private const float Darkest = 0.02f;
    private static readonly Vector3[] Sides = { Vector3.up, Vector3.down, Vector3.left, Vector3.right, Vector3.forward, Vector3.back };

    private readonly bool _hasProbes;
    private readonly Dictionary<MeshRenderer, MeshRenderer> _leaders = new Dictionary<MeshRenderer, MeshRenderer>();
    private readonly Dictionary<Vector3Int, List<(MeshRenderer Leader, Color[] Light)>> _cells = new Dictionary<Vector3Int, List<(MeshRenderer, Color[])>>();

    public JoinLight(bool hasProbes) => _hasProbes = hasProbes;

    /// <summary>The object whose light stands for this one, in the same cell. Null when light probes play no part.</summary>
    public MeshRenderer Leader(MeshRenderer part)
    {
        if (!_hasProbes || part.lightProbeUsage == LightProbeUsage.Off)
        {
            return null;
        }
        if (!_leaders.TryGetValue(part, out MeshRenderer leader))
        {
            leader = Find(part);
            _leaders[part] = leader;
        }
        return leader;
    }

    private MeshRenderer Find(MeshRenderer part)
    {
        Vector3Int cell = JoinRules.CellOf(part);
        if (!_cells.TryGetValue(cell, out var known))
        {
            known = new List<(MeshRenderer, Color[])>();
            _cells[cell] = known;
        }
        Color[] light = LightAt(part);
        foreach (var entry in known.Where(entry => IsLike(entry.Light, light)))
        {
            return entry.Leader;
        }
        known.Add((part, light));
        return part;
    }

    private static Color[] LightAt(MeshRenderer part)
    {
        Vector3 place = part.probeAnchor != null ? part.probeAnchor.position : part.bounds.center;
        LightProbes.GetInterpolatedProbe(place, part, out SphericalHarmonicsL2 probe);
        var light = new Color[Sides.Length];
        probe.Evaluate(Sides, light);
        return light;
    }

    private static bool IsLike(Color[] one, Color[] other)
    {
        float brightest = Mathf.Max(Darkest, one.Concat(other).Max(colour => colour.maxColorComponent));
        return !one.Where((colour, side) => Difference(colour, other[side]) > Tolerance * brightest).Any();
    }

    private static float Difference(Color one, Color other) =>
        Mathf.Max(Mathf.Abs(one.r - other.r), Mathf.Abs(one.g - other.g), Mathf.Abs(one.b - other.b));
}
