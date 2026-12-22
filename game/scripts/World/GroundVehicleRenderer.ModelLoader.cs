using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

public sealed partial class GroundVehicleRenderer
{
    public const int MaxModelVehiclesPerPool = 128;

    private sealed class ModelBatch
    {
        public required MultiMeshInstance3D Node;
        public required MultiMesh MeshBatch;
        public int Count;
    }

    private readonly Dictionary<string, ModelBatch?> _modelBatches = new(StringComparer.Ordinal);
    private readonly List<ModelBatch> _activeModelBatches = new(16);

    private ModelBatch? GetOrCreateModelBatch(string modelPath)
    {
        if (_modelBatches.TryGetValue(modelPath, out ModelBatch? existing))
        {
            return existing;
        }

        ModelBatch? created = TryLoadModelBatch(modelPath);
        _modelBatches[modelPath] = created;
        if (created is not null)
        {
            _activeModelBatches.Add(created);
        }

        return created;
    }

    private ModelBatch? TryLoadModelBatch(string modelPath)
    {
        if (!Godot.FileAccess.FileExists(modelPath) && !ResourceLoader.Exists(modelPath))
        {
            GD.PrintErr($"[ground-vehicles] authored vehicle model not found: {modelPath}");
            return null;
        }

        PackedScene? packed = ResourceLoader.Load<PackedScene>(modelPath);
        if (packed is null)
        {
            GD.PrintErr($"[ground-vehicles] failed to load vehicle PackedScene: {modelPath}");
            return null;
        }

        Node instance = packed.Instantiate();
        ArrayMesh? flattened = FlattenSceneToVertexColorMesh(instance, out float avgRoughness, out float avgMetallic);
        instance.QueueFree();
        if (flattened is null)
        {
            GD.PrintErr($"[ground-vehicles] vehicle model contains no renderable mesh: {modelPath}");
            return null;
        }

        var mat = new StandardMaterial3D
        {
            AlbedoColor = Colors.White,
            VertexColorUseAsAlbedo = true,
            Roughness = Math.Clamp(avgRoughness, 0.25f, 0.96f),
            Metallic = Math.Clamp(avgMetallic, 0.0f, 0.90f),
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = flattened,
            InstanceCount = MaxModelVehiclesPerPool,
            VisibleInstanceCount = 0,
        };
        var node = new MultiMeshInstance3D
        {
            Name = $"GroundVehicleModel_{System.IO.Path.GetFileNameWithoutExtension(modelPath)}",
            Multimesh = mm,
            MaterialOverride = mat,
            CustomAabb = SharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
        };
        AddChild(node);
        return new ModelBatch { Node = node, MeshBatch = mm };
    }

    private static ArrayMesh? FlattenSceneToVertexColorMesh(Node root, out float avgRoughness, out float avgMetallic)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        int emittedVerts = 0;
        double roughSum = 0.0;
        double metalSum = 0.0;
        bool missingNormals = false;

        AppendNodeMeshes(root, Transform3D.Identity, st, ref emittedVerts, ref roughSum, ref metalSum, ref missingNormals);
        if (emittedVerts == 0)
        {
            avgRoughness = 0.78f;
            avgMetallic = 0.20f;
            return null;
        }

        avgRoughness = (float)(roughSum / emittedVerts);
        avgMetallic = (float)(metalSum / emittedVerts);
        if (missingNormals)
        {
            st.GenerateNormals();
        }

        return st.Commit();
    }

    private static void AppendNodeMeshes(
        Node node,
        Transform3D parentTransform,
        SurfaceTool st,
        ref int emittedVerts,
        ref double roughSum,
        ref double metalSum,
        ref bool missingNormals)
    {
        Transform3D local = node is Node3D n3 ? parentTransform * n3.Transform : parentTransform;
        if (node is MeshInstance3D mi && mi.Mesh is not null)
        {
            Mesh mesh = mi.Mesh;
            Basis normalBasis = MathF.Abs(local.Basis.Determinant()) > 1e-6f
                ? local.Basis.Inverse().Transposed()
                : Basis.Identity;
            int surfCount = mesh.GetSurfaceCount();
            for (int s = 0; s < surfCount; s++)
            {
                Color albedo = new Color(0.32f, 0.30f, 0.22f, 1.0f).SrgbToLinear();
                float roughness = 0.78f;
                float metallic = 0.20f;

                Material? mat = mi.GetActiveMaterial(s) ?? mesh.SurfaceGetMaterial(s);
                if (mat is BaseMaterial3D bm)
                {
                    albedo = bm.AlbedoColor.SrgbToLinear();
                    roughness = bm.Roughness;
                    metallic = bm.Metallic;
                }

                Godot.Collections.Array arrays = mesh.SurfaceGetArrays(s);
                Vector3[]? verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                if (verts is null || verts.Length == 0)
                {
                    continue;
                }

                Vector3[]? norms = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
                Color[]? vcols = arrays[(int)Mesh.ArrayType.Color].AsColorArray();
                int[]? indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                int count = indices is { Length: > 0 } ? indices.Length : verts.Length;
                bool hasNormals = norms is { Length: > 0 };
                bool hasColors = vcols is { Length: > 0 };
                if (!hasNormals)
                {
                    missingNormals = true;
                }

                for (int i = 0; i < count; i++)
                {
                    int idx = indices is { Length: > 0 } ? indices[i] : i;
                    Vector3 v = local * verts[idx];
                    Color col = hasColors && idx < vcols!.Length
                        ? new Color(albedo.R * vcols[idx].R, albedo.G * vcols[idx].G, albedo.B * vcols[idx].B, 1.0f)
                        : albedo;
                    st.SetColor(col);
                    if (hasNormals && idx < norms!.Length)
                    {
                        st.SetNormal((normalBasis * norms[idx]).Normalized());
                    }
                    st.AddVertex(v);
                    emittedVerts++;
                    roughSum += roughness;
                    metalSum += metallic;
                }
            }
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            AppendNodeMeshes(node.GetChild(i), local, st, ref emittedVerts, ref roughSum, ref metalSum, ref missingNormals);
        }
    }
}
