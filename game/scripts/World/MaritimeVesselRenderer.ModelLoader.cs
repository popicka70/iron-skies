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
float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}
float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}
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
    vec2 p_macro = v_pos.xz * 0.065;
    vec2 p_detail = v_pos.xz * 0.24 + vec2(0.0, -TIME * 0.45);
    float n_macro = vnoise(p_macro) * 0.65 + vnoise(p_macro * 2.3 + vec2(4.7, 1.9)) * 0.35;
    float n_flicker = vnoise(p_detail) * 0.60 + vnoise(p_detail * 2.1 + vec2(TIME * 0.9, -TIME * 1.1)) * 0.40;
    float mid_mask = exp(-pow((v_pos.z + 6.0) / 36.0, 2.0));
    float soot_patch = smoothstep(0.28, 0.78, n_macro * 0.72 + mid_mask * 0.35);
    float scorch = clamp((flood * 0.45 + fire * 0.72) * mix(0.24, 0.95, soot_patch), 0.0, 0.88);
    float deck = clamp(v_nrm.y, 0.0, 1.0);
    float wl_ao = mix(0.68, 1.0, smoothstep(0.0, 1.4, v_pos.y));
    float burn_field = n_macro * 0.58 + n_flicker * 0.42;
    float burn_zone = smoothstep(0.46, 0.76, burn_field * (0.45 + 0.70 * mid_mask));
    float hot_core = smoothstep(0.68, 0.90, burn_field * (0.50 + 0.65 * mid_mask));
    float deck_mask = smoothstep(0.30, 0.85, deck) * smoothstep(-0.3, 1.2, v_pos.y);
    float fire_amt = fire * deck_mask * burn_zone;
    vec3 ember_col = mix(vec3(0.75, 0.14, 0.02), vec3(1.85, 0.58, 0.09), hot_core);
    ALBEDO = mix(v_col * wl_ao, vec3(0.045, 0.040, 0.036), scorch);
    ROUGHNESS = mix(clamp(v_rm.x, 0.08, 0.98), 0.93, scorch);
    METALLIC = mix(clamp(v_rm.y, 0.0, 0.98), 0.08, scorch);
    EMISSION = ember_col * fire_amt * (0.65 + 0.35 * n_flicker);
}
""",
        },
    };
}
