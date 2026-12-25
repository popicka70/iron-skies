using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

public sealed partial class AaaSiteRenderer
{
    internal const string HeavyFlakModelPath = "res://assets/combat/models/flak-88-18.glb";

    private static ArrayMesh? _cachedHeavyFlakMesh;
    private static bool _heavyFlakLoadAttempted;
    private bool _hasAuthoredHeavyGunMesh;

    private ArrayMesh BuildHeavyGunMesh(Material mat)
    {
        ArrayMesh? authored = LoadSharedHeavyFlakMesh(mat);
        if (authored is not null)
        {
            _hasAuthoredHeavyGunMesh = true;
            return authored;
        }

        _hasAuthoredHeavyGunMesh = false;
        return BuildGunMesh(mat, heavy: true);
    }

    private static Color ResolveAuthoredHeavyGunTint(AaaUnitState state) => state switch
    {
        AaaUnitState.Suppressed => new Color(0.84f, 0.81f, 0.76f, 1.0f),
        AaaUnitState.Damaged => new Color(0.68f, 0.62f, 0.56f, 1.0f),
        _ => Colors.White,
    };

    private static ArrayMesh? LoadSharedHeavyFlakMesh(Material mat)
    {
        if (_heavyFlakLoadAttempted)
        {
            if (_cachedHeavyFlakMesh is not null && GodotObject.IsInstanceValid(_cachedHeavyFlakMesh))
            {
                _cachedHeavyFlakMesh.SurfaceSetMaterial(0, mat);
                return _cachedHeavyFlakMesh;
            }

            return null;
        }

        _heavyFlakLoadAttempted = true;
        ArrayMesh? built = TryFlattenGlbForPropShader(HeavyFlakModelPath, mat);
        _cachedHeavyFlakMesh = built;
        return built;
    }

    /// <summary>
    /// Flattens a multi-material colour-only GLB into a single-surface <see cref="ArrayMesh"/>
    /// carrying linear vertex colours (RGBA with AO=1), UV=(roughness, metallic), and
    /// UV2=(mode=0, detail=0.65) compatible with <c>airfield_prop.gdshader</c> MultiMesh batches.
    /// Called once at resource init; zero hot-path allocations.
    /// </summary>
    internal static ArrayMesh? TryFlattenGlbForPropShader(string resPath, Material? material)
    {
        if (string.IsNullOrEmpty(resPath) || !ResourceLoader.Exists(resPath, "PackedScene"))
        {
            return null;
        }

        PackedScene? scene = ResourceLoader.Load<PackedScene>(resPath);
        if (scene is null)
        {
            return null;
        }

        Node root = scene.Instantiate();
        var parts = new List<FlattenedPart>(8);
        CollectGlbParts(root, Transform3D.Identity, parts);
        root.Free();

        if (parts.Count == 0)
        {
            return null;
        }

        int totalVerts = 0;
        for (int i = 0; i < parts.Count; i++)
        {
            MeshSurfaceData s = parts[i].Surface;
            totalVerts += s.Indices.Length > 0 ? s.Indices.Length : s.Vertices.Length;
        }

        if (totalVerts <= 0)
        {
            return null;
        }

        var vertices = new Vector3[totalVerts];
        var normals = new Vector3[totalVerts];
        var colors = new Color[totalVerts];
        var uvs = new Vector2[totalVerts];
        var uv2s = new Vector2[totalVerts];

        int next = 0;
        for (int p = 0; p < parts.Count; p++)
        {
            FlattenedPart part = parts[p];
            MeshSurfaceData surface = part.Surface;
            Basis normalBasis = MathF.Abs(part.Local.Basis.Determinant()) > 1e-6f
                ? part.Local.Basis.Inverse().Transposed()
                : Basis.Identity;
            int emitted = surface.Indices.Length > 0 ? surface.Indices.Length : surface.Vertices.Length;
            Vector2 roughMetal = new(Math.Clamp(part.Roughness, 0.18f, 0.98f), Math.Clamp(part.Metallic, 0.0f, 0.90f));
            Vector2 modeDetail = new(0.0f, 0.65f);

            for (int i = 0; i < emitted; i++, next++)
            {
                int srcIdx = surface.Indices.Length > 0 ? surface.Indices[i] : i;
                vertices[next] = part.Local * surface.Vertices[srcIdx];
                normals[next] = srcIdx < surface.Normals.Length
                    ? (normalBasis * surface.Normals[srcIdx]).Normalized()
                    : Vector3.Up;
                colors[next] = part.LinearAlbedo;
                uvs[next] = roughMetal;
                uv2s[next] = modeDetail;
            }
        }

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, vertices);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, normals);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, colors);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV, uvs);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, uv2s);

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        if (material is not null)
        {
            mesh.SurfaceSetMaterial(0, material);
        }

        return mesh;
    }

    private readonly record struct FlattenedPart(
        MeshSurfaceData Surface,
        Transform3D Local,
        Color LinearAlbedo,
        float Roughness,
        float Metallic);

    private static void CollectGlbParts(Node node, Transform3D parent, List<FlattenedPart> parts)
    {
        Transform3D local = node is Node3D spatial ? parent * spatial.Transform : parent;
        if (node is MeshInstance3D { Mesh: { } mesh } instance)
        {
            int surfaceCount = mesh.GetSurfaceCount();
            for (int s = 0; s < surfaceCount; s++)
            {
                MeshSurfaceData surface = MeshReadback.Read(mesh, s);
                if (surface.Vertices.Length == 0)
                {
                    continue;
                }

                Material? activeMat = instance.GetActiveMaterial(s) ?? mesh.SurfaceGetMaterial(s);
                if (activeMat is BaseMaterial3D std)
                {
                    Color lin = std.AlbedoColor.SrgbToLinear();
                    parts.Add(new FlattenedPart(
                        surface,
                        local,
                        new Color(lin.R, lin.G, lin.B, 1.0f),
                        std.Roughness,
                        std.Metallic));
                }
                else
                {
                    Color fallback = new Color(0.32f, 0.30f, 0.22f).SrgbToLinear();
                    parts.Add(new FlattenedPart(
                        surface,
                        local,
                        new Color(fallback.R, fallback.G, fallback.B, 1.0f),
                        0.76f,
                        0.18f));
                }
            }
        }

        int children = node.GetChildCount();
        for (int i = 0; i < children; i++)
        {
            CollectGlbParts(node.GetChild(i), local, parts);
        }
    }
}
