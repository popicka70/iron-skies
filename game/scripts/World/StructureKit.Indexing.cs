using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

public static partial class StructureKit
{
    /// <summary>
    /// Builds the mesh with shared vertices. Two triangles of one flat face then need four vertices
    /// instead of six, which matters because every building is transformed again in each pass.
    /// </summary>
    private static ArrayMesh CommitIndexed(
        List<Vector3> vertices, List<Vector3> normals, List<Vector2>? uv, List<Vector2> uv2)
    {
        var known = new Dictionary<(Vector3, Vector3, Vector2, Vector2), int>(vertices.Count);
        var v = new List<Vector3>();
        var n = new List<Vector3>();
        var t = new List<Vector2>();
        var t2 = new List<Vector2>();
        var indices = new int[vertices.Count];
        for (int i = 0; i < vertices.Count; i++)
        {
            Vector2 first = uv is null ? Vector2.Zero : uv[i];
            var key = (vertices[i], normals[i], first, uv2[i]);
            if (!known.TryGetValue(key, out int index))
            {
                index = v.Count;
                known.Add(key, index);
                v.Add(vertices[i]);
                n.Add(normals[i]);
                t.Add(first);
                t2.Add(uv2[i]);
            }

            indices[i] = index;
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = v.ToArray();
        arrays[(int)Mesh.ArrayType.Normal] = n.ToArray();
        if (uv is not null)
        {
            arrays[(int)Mesh.ArrayType.TexUV] = t.ToArray();
        }

        arrays[(int)Mesh.ArrayType.TexUV2] = t2.ToArray();
        arrays[(int)Mesh.ArrayType.Index] = indices;
        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }

    /// <summary>Triangles of the first surface.</summary>
    internal static int TriangleCount(ArrayMesh mesh) =>
        (mesh.SurfaceGetArrayIndexLen(0) > 0 ? mesh.SurfaceGetArrayIndexLen(0) : mesh.SurfaceGetArrayLen(0)) / 3;
}
