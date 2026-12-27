using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

/// <summary>Managed copy of one mesh surface.</summary>
internal sealed class MeshSurfaceData
{
    public Vector3[] Vertices { get; init; } = Array.Empty<Vector3>();
    public Vector3[] Normals { get; init; } = Array.Empty<Vector3>();

    /// <summary>Four floats a vertex (direction, side), as Godot packs them. Read as <c>Vector4</c> they come out as zeros.</summary>
    public float[] Tangents { get; init; } = Array.Empty<float>();

    public Color[] Colors { get; init; } = Array.Empty<Color>();
    public Vector2[] Uv { get; init; } = Array.Empty<Vector2>();
    public Vector2[] Uv2 { get; init; } = Array.Empty<Vector2>();
    public int[] Indices { get; init; } = Array.Empty<int>();

    /// <summary>Copies the arrays. Touches no node or server, so a worker may call it.</summary>
    public static MeshSurfaceData From(Godot.Collections.Array arrays) =>
        arrays.Count < (int)Mesh.ArrayType.Max
            ? new MeshSurfaceData()
            : new MeshSurfaceData
            {
                Vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array(),
                Normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array(),
                Tangents = arrays[(int)Mesh.ArrayType.Tangent].AsFloat32Array(),
                Colors = arrays[(int)Mesh.ArrayType.Color].AsColorArray(),
                Uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array(),
                Uv2 = arrays[(int)Mesh.ArrayType.TexUV2].AsVector2Array(),
                Indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array(),
            };
}

/// <summary>
/// Reads mesh surfaces back from the GPU. <c>SurfaceGetArrays</c> flushes and waits for the GPU (about
/// 0.3 ms a surface, and an aircraft has up to 170 reads), and it must run on the main thread. So a
/// preload reads every surface once and keeps the copies until the aircraft is built. Main thread only.
/// </summary>
internal static class MeshReadback
{
    private static readonly Dictionary<(ulong Mesh, int Surface), MeshSurfaceData> s_kept = new();
    private static int s_keepScopes;

    /// <summary>While a scope is open, every surface that is read is kept for the next reader.</summary>
    public static void BeginKeep() => s_keepScopes++;

    public static void EndKeep()
    {
        if (--s_keepScopes == 0)
        {
            s_kept.Clear();
        }
    }

    public static void Keep(Mesh mesh, int surface, MeshSurfaceData data) =>
        s_kept[(mesh.GetInstanceId(), surface)] = data;

    public static MeshSurfaceData Read(Mesh mesh, int surface)
    {
        (ulong, int) key = (mesh.GetInstanceId(), surface);
        if (s_kept.TryGetValue(key, out MeshSurfaceData? kept))
        {
            return kept;
        }

        using Godot.Collections.Array arrays = mesh.SurfaceGetArrays(surface);
        MeshSurfaceData data = MeshSurfaceData.From(arrays);
        if (s_keepScopes > 0)
        {
            s_kept[key] = data;
        }

        return data;
    }

    public static Vector3[] ReadVertices(Mesh mesh, int surface)
    {
        if (s_keepScopes > 0)
        {
            return Read(mesh, surface).Vertices;
        }

        using Godot.Collections.Array arrays = mesh.SurfaceGetArrays(surface);
        return arrays.Count <= (int)Mesh.ArrayType.Vertex
            ? Array.Empty<Vector3>()
            : arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
    }
}
