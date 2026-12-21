using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

public sealed partial class MaritimeVesselRenderer
{
    private sealed class ModelBatch
    {
        public required MultiMeshInstance3D Node;
        public required MultiMesh MeshBatch;
        public int Count;
    }

    private readonly Dictionary<string, ModelBatch?> _modelBatches = new(StringComparer.Ordinal);
    private readonly List<ModelBatch> _activeModelBatches = new(8);
    private ShaderMaterial? _modelMaterial;
    private Aabb _sharedBounds;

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
        if (!ResourceLoader.Exists(modelPath))
        {
            GD.PrintErr($"[maritime] authored vessel model not found: {modelPath}");
            return null;
        }

        PackedScene? packed = ResourceLoader.Load<PackedScene>(modelPath);
        if (packed is null)
        {
            GD.PrintErr($"[maritime] failed to load vessel PackedScene: {modelPath}");
            return null;
        }

        Node instance = packed.Instantiate();
        ArrayMesh? flattened = FlattenSceneToVertexColorMesh(instance);
        instance.QueueFree();
        if (flattened is null)
        {
            GD.PrintErr($"[maritime] vessel model contains no renderable mesh: {modelPath}");
            return null;
        }

        _modelMaterial ??= CreateModelVesselMaterial();
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = flattened,
            InstanceCount = MaxActiveVessels,
            VisibleInstanceCount = 0,
        };
        var node = new MultiMeshInstance3D
        {
            Name = $"MaritimeModel_{System.IO.Path.GetFileNameWithoutExtension(modelPath)}",
            Multimesh = mm,
            MaterialOverride = _modelMaterial,
            CustomAabb = _sharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
        };
        AddChild(node);
        return new ModelBatch { Node = node, MeshBatch = mm };
    }

    private static ArrayMesh? FlattenSceneToVertexColorMesh(Node root)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        int emittedVerts = 0;

        AppendNodeMeshes(root, Transform3D.Identity, st, ref emittedVerts);
        if (emittedVerts == 0)
        {
            return null;
        }

        return st.Commit();
    }

    private static void AppendNodeMeshes(Node node, Transform3D parentTransform, SurfaceTool st, ref int emittedVerts)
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
                Color albedo = new(0.36f, 0.39f, 0.42f, 1.0f);
                float roughness = 0.72f;
                float metallic = 0.25f;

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
                int[]? indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                int count = indices is { Length: > 0 } ? indices.Length : verts.Length;

                for (int i = 0; i < count; i++)
                {
                    int idx = indices is { Length: > 0 } ? indices[i] : i;
                    Vector3 v = local * verts[idx];
                    Vector3 n = norms is not null && idx < norms.Length
                        ? (normalBasis * norms[idx]).Normalized()
                        : Vector3.Up;
                    st.SetColor(albedo);
                    st.SetNormal(n);
                    st.SetUV2(new Vector2(roughness, metallic));
                    st.AddVertex(v);
                    emittedVerts++;
                }
            }
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            AppendNodeMeshes(node.GetChild(i), local, st, ref emittedVerts);
        }
    }

    private static ShaderMaterial CreateModelVesselMaterial() => new()
    {
        Shader = new Shader
        {
            Code = """
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque;
varying vec4 v_data;
varying vec3 v_col;
varying vec2 v_rm;
varying vec3 v_nrm;
varying vec3 v_pos;
void vertex() {
    v_data = INSTANCE_CUSTOM;
    v_col = COLOR.rgb;
    v_rm = UV2;
    v_nrm = NORMAL;
    v_pos = VERTEX;
}
void fragment() {
    float flood = v_data.g;
    float fire = v_data.b;
    float scorch = clamp(flood * 0.65 + fire * 0.85, 0.0, 1.0);
    float deck = clamp(v_nrm.y, 0.0, 1.0);
    float wl_ao = mix(0.65, 1.0, smoothstep(0.0, 1.4, v_pos.y));
    float deck_fire = fire * smoothstep(0.35, 0.9, deck) * (0.5 + 0.5 * sin(v_pos.z * 0.45 + v_pos.x * 0.95));
    ALBEDO = mix(v_col * wl_ao, vec3(0.04, 0.035, 0.03), scorch);
    ROUGHNESS = mix(clamp(v_rm.x, 0.08, 0.98), 0.92, scorch);
    METALLIC = mix(clamp(v_rm.y, 0.0, 0.98), 0.10, scorch);
    EMISSION = vec3(1.5, 0.40, 0.06) * deck_fire * 0.60;
}
""",
        },
    };
}
