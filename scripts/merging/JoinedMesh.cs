using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Collections;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>Writes parts of several meshes into one, at their places in the level. Texture places and colours are copied bit by bit.</summary>
internal sealed class JoinedMesh
{
    /// <summary>One submesh of one object.</summary>
    internal struct Piece
    {
        public Mesh Mesh;
        public int Part;
        public Matrix4x4 Place;
    }

    private const float Largest = 32767f;

    /// <summary>The graphs move some textures by the place of the object. A joined object keeps the difference here, and the shaders
    /// of scripts/urp_opaque.py add it. Meshes without it read zero.</summary>
    private const VertexAttribute PlaceOffset = VertexAttribute.TexCoord7;
    private readonly List<byte> _bytes = new List<byte>();
    private readonly List<int> _corners = new List<int>();
    private readonly Dictionary<(Vector3, Vector3), int> _welded = new Dictionary<(Vector3, Vector3), int>();
    private readonly VertexAttributeDescriptor[] _copied;
    private readonly bool _tangents;
    private readonly bool _shadow;
    private readonly Vector3 _origin;
    private int _count;
    private Bounds _bounds;

    /// <param name="like">A mesh with the vertex layout of all pieces.</param>
    /// <param name="shadow">Keep places and directions only, and use equal ones once.</param>
    public JoinedMesh(Mesh like, Vector3 origin, bool shadow)
    {
        _origin = origin;
        _shadow = shadow;
        _tangents = !shadow && like.HasVertexAttribute(VertexAttribute.Tangent);
        _copied = shadow ? new VertexAttributeDescriptor[0] : like.GetVertexAttributes().Where(IsCopied).ToArray();
    }

    /// <summary>What two meshes must have in common to share a joined one.</summary>
    public static string Layout(Mesh mesh) => (mesh.HasVertexAttribute(VertexAttribute.Tangent) ? "tangent " : "")
        + string.Join(" ", mesh.GetVertexAttributes().Where(IsCopied).Select(part => $"{part.attribute}{part.format}{part.dimension}"));

    private static bool IsCopied(VertexAttributeDescriptor part) =>
        part.attribute == VertexAttribute.Color || part.attribute >= VertexAttribute.TexCoord0 && part.attribute < PlaceOffset;

    public void Add(Piece piece)
    {
        using (Mesh.MeshDataArray read = MeshUtility.AcquireReadOnlyMeshData(piece.Mesh))
        {
            Mesh.MeshData data = read[0];
            using (var places = new NativeArray<Vector3>(data.vertexCount, Allocator.Temp))
            using (var normals = new NativeArray<Vector3>(data.vertexCount, Allocator.Temp))
            using (var tangents = new NativeArray<Vector4>(data.vertexCount, Allocator.Temp))
            using (var indices = new NativeArray<int>(data.GetSubMesh(piece.Part).indexCount, Allocator.Temp))
            {
                data.GetVertices(places);
                if (data.HasVertexAttribute(VertexAttribute.Normal)) data.GetNormals(normals);
                if (_tangents) data.GetTangents(tangents);
                data.GetIndices(indices, piece.Part);
                Write(piece, data, places, normals, tangents, indices);
            }
        }
    }

    private void Write(Piece piece, Mesh.MeshData data, NativeArray<Vector3> places, NativeArray<Vector3> normals, NativeArray<Vector4> tangents, NativeArray<int> indices)
    {
        Matrix4x4 place = Matrix4x4.Translate(-_origin) * piece.Place;
        Matrix4x4 turn = place.inverse.transpose;
        bool mirrored = place.determinant < 0f;
        float offset = Vector3.Dot(place.GetColumn(3), Vector3.one);
        NativeArray<byte>[] streams = Enumerable.Range(0, piece.Mesh.vertexBufferCount).Select(stream => data.GetVertexData<byte>(stream)).ToArray();
        (int Stream, int Offset, int Stride, int Size)[] sources = _copied.Select(part => SourceOf(piece.Mesh.GetVertexAttributes(), part)).ToArray();
        var numbers = new Dictionary<int, int>();
        for (int corner = 0; corner < indices.Length; corner += 3)
        {
            for (int side = 0; side < 3; side++)
            {
                int vertex = indices[corner + (mirrored ? 2 - side : side)];
                if (!numbers.TryGetValue(vertex, out int number))
                {
                    Vector3 point = place.MultiplyPoint3x4(places[vertex]);
                    Vector3 normal = turn.MultiplyVector(normals[vertex]).normalized;
                    number = Vertex(point, normal, out bool isNew);
                    numbers[vertex] = number;
                    if (isNew && _tangents) AddTangent(place, tangents[vertex], mirrored);
                    for (int index = 0; isNew && index < sources.Length; index++)
                    {
                        int start = sources[index].Offset + vertex * sources[index].Stride;
                        for (int at = 0; at < sources[index].Size; at++) _bytes.Add(streams[sources[index].Stream][start + at]);
                    }
                    if (isNew && !_shadow) AddFloat(offset);
                }
                _corners.Add(number);
            }
        }
    }

    /// <summary>Where an attribute stands: the attributes of a stream follow one another in the order of the list.</summary>
    private static (int, int, int, int) SourceOf(VertexAttributeDescriptor[] all, VertexAttributeDescriptor wanted)
    {
        VertexAttributeDescriptor found = all.First(part => part.attribute == wanted.attribute);
        VertexAttributeDescriptor[] beside = all.Where(part => part.stream == found.stream).ToArray();
        int offset = beside.TakeWhile(part => part.attribute != wanted.attribute).Sum(SizeOf);
        return (found.stream, offset, beside.Sum(SizeOf), SizeOf(found));
    }

    private int Vertex(Vector3 point, Vector3 normal, out bool isNew)
    {
        isNew = !_shadow || !_welded.TryGetValue((point, normal), out int known);
        if (!isNew) return _welded[(point, normal)];
        if (_shadow) _welded[(point, normal)] = _count;
        if (_count == 0) _bounds = new Bounds(point, Vector3.zero);
        _bounds.Encapsulate(point);
        AddFloat(point.x);
        AddFloat(point.y);
        AddFloat(point.z);
        AddDirection(new Vector4(normal.x, normal.y, normal.z, 0f));
        return _count++;
    }

    private void AddTangent(Matrix4x4 place, Vector4 tangent, bool mirrored)
    {
        Vector3 turned = place.MultiplyVector(tangent).normalized;
        AddDirection(new Vector4(turned.x, turned.y, turned.z, mirrored ? -tangent.w : tangent.w));
    }

    private void AddFloat(float value) => _bytes.AddRange(BitConverter.GetBytes(value));

    private void AddDirection(Vector4 value)
    {
        for (int index = 0; index < 4; index++)
        {
            _bytes.AddRange(BitConverter.GetBytes((short)Mathf.RoundToInt(Mathf.Clamp(value[index], -1f, 1f) * Largest)));
        }
    }

    internal static int SizeOf(VertexAttributeDescriptor part)
    {
        switch (part.format)
        {
            case VertexAttributeFormat.Float32: case VertexAttributeFormat.UInt32: case VertexAttributeFormat.SInt32: return 4 * part.dimension;
            case VertexAttributeFormat.UNorm8: case VertexAttributeFormat.SNorm8: case VertexAttributeFormat.UInt8: case VertexAttributeFormat.SInt8: return part.dimension;
            default: return 2 * part.dimension;
        }
    }

    public Mesh Finish(string name)
    {
        var layout = new List<VertexAttributeDescriptor>
        {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3),
            new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.SNorm16, 4)
        };
        if (_tangents) layout.Add(new VertexAttributeDescriptor(VertexAttribute.Tangent, VertexAttributeFormat.SNorm16, 4));
        layout.AddRange(_copied.Select(part => new VertexAttributeDescriptor(part.attribute, part.format, part.dimension)));
        if (!_shadow) layout.Add(new VertexAttributeDescriptor(PlaceOffset, VertexAttributeFormat.Float32, 1));
        const MeshUpdateFlags quiet = MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontValidateIndices;
        var mesh = new Mesh { name = name, indexFormat = _count > ushort.MaxValue ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        mesh.SetVertexBufferParams(_count, layout.ToArray());
        mesh.SetVertexBufferData(_bytes.ToArray(), 0, 0, _bytes.Count, 0, quiet);
        mesh.SetIndices(_corners, MeshTopology.Triangles, 0, false);
        mesh.bounds = _bounds;
        MeshUtility.Optimize(mesh);
        mesh.UploadMeshData(false);
        KeepOneCopy(mesh);
        return mesh;
    }

    /// <summary>
    /// A new mesh may be read by scripts, and then the player holds it twice: once for the graphics chip and once for the
    /// scripts. No script reads these. UploadMeshData(true) is no way here: it empties the mesh before the scene is saved.
    /// </summary>
    internal static void KeepOneCopy(Mesh mesh)
    {
        var stored = new SerializedObject(mesh);
        stored.FindProperty("m_IsReadable").boolValue = false;
        stored.ApplyModifiedPropertiesWithoutUndo();
    }
}
