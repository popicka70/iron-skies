using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Hands streamed geometry to the engine and gives it back without waiting for a finalizer.
/// A C# wrapper of a <see cref="RefCounted"/> (mesh, multimesh) and a <see cref="Variant"/> made from
/// an array each hold a native reference of their own. Left alone they keep vertex data in main and
/// video memory until the next Gen2 collection, which comes minutes later in flight.
/// </summary>
internal static class MeshRelease
{
    private static readonly Variant PrimitiveKey = "primitive";
    private static readonly Variant FormatKey = "format";
    private static readonly Variant VertexDataKey = "vertex_data";
    private static readonly Variant AttributeDataKey = "attribute_data";
    private static readonly Variant VertexCountKey = "vertex_count";
    private static readonly Variant AabbKey = "aabb";

    /// <summary>Stores <paramref name="data"/> in a surface array and drops the temporary native copy.</summary>
    internal static void SetArray(Godot.Collections.Array arrays, Mesh.ArrayType slot, Variant data)
    {
        using (data)
        {
            arrays[(int)slot] = data;
        }
    }

    // The engine only reads these. Left out, the C# call creates both anew and leaves them to a finalizer.
    private static readonly Godot.Collections.Array<Godot.Collections.Array> NoBlendShapes = [];
    private static readonly Godot.Collections.Dictionary NoLods = [];

    /// <summary>Adds one triangle surface from <paramref name="arrays"/>.</summary>
    internal static void AddSurface(ArrayMesh mesh, Godot.Collections.Array arrays, Mesh.ArrayFormat flags = 0) =>
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, NoBlendShapes, NoLods, flags);

    /// <summary>Adds one triangle surface from raw buffers and drops their temporary native copies.</summary>
    internal static void AddRawSurface(ArrayMesh mesh, RenderingServer.ArrayFormat format,
        Variant vertexData, Variant attributeData, int vertexCount, Aabb bounds)
    {
        using Variant vertices = vertexData;
        using Variant attributes = attributeData;
        using Variant box = bounds;
        using var surface = new Godot.Collections.Dictionary
        {
            { PrimitiveKey, (long)RenderingServer.PrimitiveType.Triangles },
            { FormatKey, (long)format },
            { VertexDataKey, vertices },
            { AttributeDataKey, attributes },
            { VertexCountKey, vertexCount },
            { AabbKey, box },
        };
        RenderingServer.MeshAddSurface(mesh.GetRid(), surface);
    }

    /// <summary>
    /// Releases the mesh or multimesh of an instance that is about to be freed. Only for geometry that
    /// belongs to this instance alone, never for a shared kit mesh. The node keeps its own reference
    /// until it is gone.
    /// </summary>
    internal static void ReleaseOwnedGeometry(GeometryInstance3D? instance)
    {
        if (!GodotObject.IsInstanceValid(instance))
        {
            return;
        }

        switch (instance)
        {
            case MeshInstance3D mesh:
                mesh.Mesh?.Dispose();
                break;
            case MultiMeshInstance3D multi:
                multi.Multimesh?.Dispose();
                break;
        }
    }
}
