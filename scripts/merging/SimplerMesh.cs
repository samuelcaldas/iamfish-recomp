using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Collections;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// A mesh with one place for each small cell of space. The size of the cell can differ from vertex to vertex; vertices at the
/// same place must have the same size, or the surface would open there. Vertices of a cell that face the same way and show the same part of the
/// texture become one, and triangles without an area are left out. The other vertex data is copied from the first vertex.
/// </summary>
internal sealed class SimplerMesh
{
    private const float FacingSteps = 2f;
    private const float TextureSteps = 16f;
    private const int PlaceBytes = 12;

    private readonly Mesh _before;
    private readonly Func<int, float> _cellOf;
    private readonly Dictionary<(Vector3Int, float), Vector3> _places = new Dictionary<(Vector3Int, float), Vector3>();
    private readonly Dictionary<((Vector3Int, float), Vector3Int, Vector2Int), int> _numbers = new Dictionary<((Vector3Int, float), Vector3Int, Vector2Int), int>();
    private readonly List<int> _chosen = new List<int>();
    private readonly List<(Vector3Int, float)> _spots = new List<(Vector3Int, float)>();

    public SimplerMesh(Mesh before, float cell) : this(before, vertex => cell)
    {
    }

    public SimplerMesh(Mesh before, Func<int, float> cellOf)
    {
        _before = before;
        _cellOf = cellOf;
    }

    public Mesh Finish()
    {
        using (Mesh.MeshDataArray read = MeshUtility.AcquireReadOnlyMeshData(_before))
        {
            Mesh.MeshData data = read[0];
            int[] renamed = Rename(data);
            List<int>[] parts = Enumerable.Range(0, data.subMeshCount).Select(part => Corners(data, part, renamed)).ToArray();
            return Build(data, parts);
        }
    }

    /// <summary>The new number of each old vertex.</summary>
    private int[] Rename(Mesh.MeshData data)
    {
        int count = data.vertexCount;
        using (var places = new NativeArray<Vector3>(count, Allocator.Temp))
        using (var normals = new NativeArray<Vector3>(count, Allocator.Temp))
        using (var textures = new NativeArray<Vector2>(count, Allocator.Temp))
        {
            data.GetVertices(places);
            if (data.HasVertexAttribute(VertexAttribute.Normal)) data.GetNormals(normals);
            if (data.HasVertexAttribute(VertexAttribute.TexCoord0)) data.GetUVs(0, textures);
            var renamed = new int[count];
            for (int vertex = 0; vertex < count; vertex++)
            {
                renamed[vertex] = NumberOf(vertex, places[vertex], normals[vertex], textures[vertex]);
            }
            return renamed;
        }
    }

    private int NumberOf(int vertex, Vector3 place, Vector3 normal, Vector2 texture)
    {
        float cell = _cellOf(vertex);
        (Vector3Int, float) spot = (Vector3Int.FloorToInt(place / cell), cell);
        var key = (spot, Vector3Int.RoundToInt(normal * FacingSteps), Vector2Int.FloorToInt(texture * TextureSteps));
        if (_numbers.TryGetValue(key, out int number)) return number;
        if (!_places.ContainsKey(spot)) _places[spot] = place;
        number = _chosen.Count;
        _numbers[key] = number;
        _chosen.Add(vertex);
        _spots.Add(spot);
        return number;
    }

    private List<int> Corners(Mesh.MeshData data, int part, int[] renamed)
    {
        var corners = new List<int>();
        var known = new HashSet<(int, int, int)>();
        using (var indices = new NativeArray<int>(data.GetSubMesh(part).indexCount, Allocator.Temp))
        {
            data.GetIndices(indices, part);
            for (int at = 0; at + 2 < indices.Length; at += 3)
            {
                (int a, int b, int c) = (renamed[indices[at]], renamed[indices[at + 1]], renamed[indices[at + 2]]);
                bool flat = _spots[a].Equals(_spots[b]) || _spots[b].Equals(_spots[c]) || _spots[a].Equals(_spots[c]);
                if (flat || !known.Add(Turned(a, b, c))) continue;
                corners.AddRange(new[] { a, b, c });
            }
        }
        return corners;
    }

    /// <summary>The same triangle always starts at its smallest number, without changing the side it faces.</summary>
    private static (int, int, int) Turned(int a, int b, int c)
    {
        if (a < b && a < c) return (a, b, c);
        return b < c ? (b, c, a) : (c, a, b);
    }

    private Mesh Build(Mesh.MeshData data, List<int>[] parts)
    {
        int[] used = parts.SelectMany(corners => corners).Distinct().OrderBy(number => number).ToArray();
        var final = new int[_chosen.Count];
        for (int index = 0; index < used.Length; index++) final[used[index]] = index;
        var mesh = new Mesh { name = _before.name, indexFormat = used.Length > ushort.MaxValue ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        mesh.SetVertexBufferParams(used.Length, _before.GetVertexAttributes());
        const MeshUpdateFlags quiet = MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontValidateIndices;
        for (int stream = 0; stream < _before.vertexBufferCount; stream++)
        {
            byte[] bytes = Copy(data, stream, used);
            mesh.SetVertexBufferData(bytes, 0, 0, bytes.Length, stream, quiet);
        }
        mesh.subMeshCount = parts.Length;
        for (int part = 0; part < parts.Length; part++)
        {
            mesh.SetIndices(parts[part].Select(number => final[number]).ToArray(), MeshTopology.Triangles, part, false);
        }
        mesh.bounds = _before.bounds;
        MeshUtility.Optimize(mesh);
        mesh.UploadMeshData(false);
        JoinedMesh.KeepOneCopy(mesh);
        return mesh;
    }

    /// <summary>One vertex stream of the kept vertices. The place stands first in stream 0 and becomes that of the cell.</summary>
    private byte[] Copy(Mesh.MeshData data, int stream, int[] used)
    {
        NativeArray<byte> source = data.GetVertexData<byte>(stream);
        int stride = _before.GetVertexAttributes().Where(part => part.stream == stream).Sum(JoinedMesh.SizeOf);
        var bytes = new byte[used.Length * stride];
        for (int index = 0; index < used.Length; index++)
        {
            NativeArray<byte>.Copy(source, _chosen[used[index]] * stride, bytes, index * stride, stride);
            if (stream == 0) Put(_places[_spots[used[index]]], bytes, index * stride);
        }
        return bytes;
    }

    private static void Put(Vector3 place, byte[] bytes, int start)
    {
        Buffer.BlockCopy(new[] { place.x, place.y, place.z }, 0, bytes, start, PlaceBytes);
    }
}
