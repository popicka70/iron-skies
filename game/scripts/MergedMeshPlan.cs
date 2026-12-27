using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// One merged mesh in the making: one surface per material, with each child's local transform baked into the
/// vertices and the original material kept. Creating the plan (it reads the meshes) and
/// <see cref="Commit"/> belong to the main thread; <see cref="Compute"/> may run on a worker. Materials are
/// ordered by instance id, so that the result does not depend on dictionary order.
/// </summary>
internal sealed class MergedMeshPlan
{
    private readonly record struct Part(MeshSurfaceData Data, Transform3D Transform);

    private sealed class Surface
    {
        public required Material Material { get; init; }
        public required Part[] Parts { get; init; }
        public Vector3[] Vertices = Array.Empty<Vector3>();
        public Vector3[] Normals = Array.Empty<Vector3>();
        public float[] Tangents = Array.Empty<float>();
        public Color[] Colors = Array.Empty<Color>();
        public Vector2[] Uv = Array.Empty<Vector2>();
        public Vector2[] Uv2 = Array.Empty<Vector2>();
        public int[] Indices = Array.Empty<int>();
    }

    private readonly Surface[] _surfaces;

    public MergedMeshPlan(Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>> groups)
    {
        var materials = new List<Material>(groups.Keys);
        materials.Sort((a, b) => a.GetInstanceId().CompareTo(b.GetInstanceId()));
        _surfaces = new Surface[materials.Count];
        for (int m = 0; m < materials.Count; m++)
        {
            List<(MeshInstance3D Mesh, int Surface)> group = groups[materials[m]];
            var parts = new Part[group.Count];
            for (int i = 0; i < parts.Length; i++)
            {
                (MeshInstance3D instance, int surface) = group[i];
                parts[i] = new Part(MeshReadback.Read(instance.Mesh!, surface), instance.Transform);
            }

            _surfaces[m] = new Surface { Material = materials[m], Parts = parts };
        }
    }

    /// <summary>The vertex work. Pure managed arithmetic.</summary>
    public void Compute()
    {
        foreach (Surface surface in _surfaces)
        {
            Compute(surface);
        }
    }

    private static void Compute(Surface surface)
    {
        int vertexCount = 0, indexCount = 0;
        foreach (Part part in surface.Parts)
        {
            vertexCount += part.Data.Vertices.Length;
            indexCount += part.Data.Indices.Length;
        }

        surface.Vertices = new Vector3[vertexCount];
        surface.Normals = new Vector3[vertexCount];
        surface.Tangents = new float[vertexCount * 4]; // the tangent slot is packed, 4 floats a vertex
        surface.Colors = new Color[vertexCount];
        surface.Uv = new Vector2[vertexCount];
        surface.Uv2 = new Vector2[vertexCount];
        surface.Indices = new int[indexCount];

        int v = 0, k = 0;
        foreach (Part part in surface.Parts)
        {
            MeshSurfaceData data = part.Data;
            Transform3D xform = part.Transform;
            Basis basis = xform.Basis;
            int baseIndex = v;
            for (int i = 0; i < data.Vertices.Length; i++, v++)
            {
                surface.Vertices[v] = xform * data.Vertices[i];
                surface.Normals[v] = (basis * data.Normals[i]).Normalized();
                ReadOnlySpan<float> tangent = data.Tangents.AsSpan(i * 4, 4);
                Vector3 direction = (basis * new Vector3(tangent[0], tangent[1], tangent[2])).Normalized();
                surface.Tangents[v * 4] = direction.X;
                surface.Tangents[v * 4 + 1] = direction.Y;
                surface.Tangents[v * 4 + 2] = direction.Z;
                surface.Tangents[v * 4 + 3] = tangent[3];
                surface.Colors[v] = i < data.Colors.Length ? data.Colors[i] : Colors.White;
                surface.Uv[v] = i < data.Uv.Length ? data.Uv[i] : Vector2.Zero;
                surface.Uv2[v] = i < data.Uv2.Length ? data.Uv2[i] : Vector2.Zero;
            }

            foreach (int index in data.Indices)
            {
                surface.Indices[k++] = index + baseIndex;
            }
        }
    }

    public ArrayMesh Commit()
    {
        var merged = new ArrayMesh();
        for (int m = 0; m < _surfaces.Length; m++)
        {
            Surface surface = _surfaces[m];
            using var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = surface.Vertices;
            arrays[(int)Mesh.ArrayType.Normal] = surface.Normals;
            arrays[(int)Mesh.ArrayType.Tangent] = surface.Tangents;
            arrays[(int)Mesh.ArrayType.Color] = surface.Colors;
            arrays[(int)Mesh.ArrayType.TexUV] = surface.Uv;
            arrays[(int)Mesh.ArrayType.TexUV2] = surface.Uv2;
            arrays[(int)Mesh.ArrayType.Index] = surface.Indices;
            merged.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            merged.SurfaceSetMaterial(m, surface.Material);
        }

        return merged;
    }
}
