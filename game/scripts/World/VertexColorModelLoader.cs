using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Loads authored vehicle, train and vessel models and flattens each into one vertex-coloured mesh, so that
/// a <see cref="MultiMesh"/> can draw it. The files load in parallel and the vertices are computed on
/// workers. The meshes are read back from the GPU, which stalls a frame: load before the flight starts.
/// </summary>
internal static class VertexColorModelLoader
{
    /// <param name="Albedo">Linear colour of a surface without a standard material.</param>
    /// <param name="UseVertexColors">Multiplies the material colour by the vertex colours of the model.</param>
    /// <param name="SurfaceInUv2">Stores roughness and metallic of every vertex in UV2.</param>
    internal readonly record struct Style(
        string LogTag, Color Albedo, float Roughness, float Metallic, bool UseVertexColors, bool SurfaceInUv2);

    internal readonly record struct Model(ArrayMesh Mesh, float AverageRoughness, float AverageMetallic);

    private readonly record struct Part(
        MeshSurfaceData Surface, Transform3D Local, Color Albedo, float Roughness, float Metallic);

    private sealed class Flattened
    {
        public Vector3[] Vertices = Array.Empty<Vector3>();
        public Vector3[] Normals = Array.Empty<Vector3>();
        public Color[] Colors = Array.Empty<Color>();
        public Vector2[]? Uv2;
        public float Roughness;
        public float Metallic;
    }

    /// <summary>
    /// Loads every path and reports each one, in order, with null when it cannot be used. Main thread only.
    /// </summary>
    internal static void Load(IReadOnlyList<string> paths, Style style, Action<string, Model?> onLoaded)
    {
        // Godot 4.7.2's headless Dummy MeshStorage RID_Owner is not thread-safe under concurrent
        // LoadThreadedRequest + main-thread PackedScene.Instantiate; load synchronously when headless.
        bool threaded = DisplayServer.GetName() != "headless";
        var requested = new bool[paths.Count];
        for (int i = 0; i < paths.Count; i++)
        {
            requested[i] = ResourceLoader.Exists(paths[i])
                && (!threaded || ResourceLoader.LoadThreadedRequest(paths[i]) == Error.Ok);
        }

        var work = new Task<Flattened>?[paths.Count];
        for (int i = 0; i < paths.Count; i++)
        {
            PackedScene? scene = requested[i]
                ? (threaded ? WaitForScene(paths[i]) : ResourceLoader.Load<PackedScene>(paths[i]))
                : null;
            if (scene is not null)
            {
                work[i] = StartFlatten(CollectParts(scene, style), style);
            }
        }

        for (int i = 0; i < paths.Count; i++)
        {
            Model? model = work[i] is { } task ? Commit(task.GetAwaiter().GetResult()) : null;
            if (model is null)
            {
                GD.PrintErr($"[{style.LogTag}] authored model is missing or has no mesh: {paths[i]}");
            }

            onLoaded(paths[i], model);
        }
    }

    private static PackedScene? WaitForScene(string path)
    {
        // Poll: LoadThreadedGet would run the deferred calls of the whole game while it waits.
        while (ResourceLoader.LoadThreadedGetStatus(path) == ResourceLoader.ThreadLoadStatus.InProgress)
        {
            System.Threading.Thread.Sleep(1);
        }

        return ResourceLoader.LoadThreadedGet(path) as PackedScene;
    }

    private static List<Part> CollectParts(PackedScene scene, Style style)
    {
        var parts = new List<Part>();
        Node root = scene.Instantiate();
        CollectParts(root, Transform3D.Identity, style, parts);
        root.Free();
        return parts;
    }

    private static void CollectParts(Node node, Transform3D parent, Style style, List<Part> parts)
    {
        Transform3D local = node is Node3D spatial ? parent * spatial.Transform : parent;
        if (node is MeshInstance3D { Mesh: { } mesh } instance)
        {
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                MeshSurfaceData surface = MeshReadback.Read(mesh, s);
                if (surface.Vertices.Length == 0)
                {
                    continue;
                }

                parts.Add((instance.GetActiveMaterial(s) ?? mesh.SurfaceGetMaterial(s)) is BaseMaterial3D material
                    ? new Part(surface, local, material.AlbedoColor.SrgbToLinear(), material.Roughness, material.Metallic)
                    : new Part(surface, local, style.Albedo, style.Roughness, style.Metallic));
            }
        }

        int children = node.GetChildCount();
        for (int i = 0; i < children; i++)
        {
            CollectParts(node.GetChild(i), local, style, parts);
        }
    }

    private static Task<Flattened> StartFlatten(List<Part> parts, Style style) =>
        Task.Run(() => Flatten(parts, style));

    private static Flattened Flatten(List<Part> parts, Style style)
    {
        int count = 0;
        foreach (Part part in parts)
        {
            count += VertexCount(part.Surface);
        }

        var result = new Flattened
        {
            Vertices = new Vector3[count],
            Normals = new Vector3[count],
            Colors = new Color[count],
            Uv2 = style.SurfaceInUv2 ? new Vector2[count] : null,
        };
        double roughness = 0.0;
        double metallic = 0.0;
        int next = 0;
        foreach (Part part in parts)
        {
            MeshSurfaceData surface = part.Surface;
            Basis normalBasis = MathF.Abs(part.Local.Basis.Determinant()) > 1e-6f
                ? part.Local.Basis.Inverse().Transposed()
                : Basis.Identity;
            int emitted = VertexCount(surface);
            for (int i = 0; i < emitted; i++, next++)
            {
                int source = surface.Indices.Length > 0 ? surface.Indices[i] : i;
                result.Vertices[next] = part.Local * surface.Vertices[source];
                result.Normals[next] = source < surface.Normals.Length
                    ? (normalBasis * surface.Normals[source]).Normalized()
                    : Vector3.Up;
                result.Colors[next] = style.UseVertexColors && source < surface.Colors.Length
                    ? Tint(part.Albedo, surface.Colors[source])
                    : part.Albedo;
                if (result.Uv2 is { } uv2)
                {
                    uv2[next] = new Vector2(part.Roughness, part.Metallic);
                }
            }

            roughness += (double)part.Roughness * emitted;
            metallic += (double)part.Metallic * emitted;
        }

        if (count > 0)
        {
            result.Roughness = (float)(roughness / count);
            result.Metallic = (float)(metallic / count);
        }

        return result;
    }

    private static int VertexCount(MeshSurfaceData surface) =>
        surface.Indices.Length > 0 ? surface.Indices.Length : surface.Vertices.Length;

    private static Color Tint(Color albedo, Color vertex) =>
        new(albedo.R * vertex.R, albedo.G * vertex.G, albedo.B * vertex.B, 1.0f);

    private static Model? Commit(Flattened data)
    {
        if (data.Vertices.Length == 0)
        {
            return null;
        }

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, data.Vertices);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, data.Normals);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, data.Colors);
        if (data.Uv2 is { } uv2)
        {
            MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, uv2);
        }

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return new Model(mesh, data.Roughness, data.Metallic);
    }
}
