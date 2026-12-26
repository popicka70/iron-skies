using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Draws the cockpit with a camera transform computed in cockpit-sized numbers (spec 0056).
///
/// The renderer multiplies float32 matrices whose translations reach 8 km (floating-origin cell)
/// plus the altitude. Camera and cockpit are half a metre apart, so the cancellation leaves 1-2 mm of
/// noise that changes every frame: the whole cockpit trembles on screen although the camera is rigid.
/// Each cockpit mesh gets its origin in the cockpit frame, the shaders get cockpit-to-view, and
/// <c>cockpit_rigid.gdshaderinc</c> replaces the noisy translation.
/// </summary>
internal sealed class CockpitRigidView
{
    /// <summary>A/B switch (<c>--no-cockpit-rigid</c>): the engine's own transform and the original materials.</summary>
    internal static bool DisabledForDiagnostics;

    // Rows, not a matrix: a Transform3D or Projection Variant allocates on every call (alloc gate).
    private static readonly StringName[] ToViewRows =
        ["cockpit_to_view_x", "cockpit_to_view_y", "cockpit_to_view_z"];
    private static readonly StringName[] ToViewPreviousRows =
        ["cockpit_to_view_prev_x", "cockpit_to_view_prev_y", "cockpit_to_view_prev_z"];
    private static readonly StringName OriginParam = "cockpit_origin";
    private static readonly StringName AlbedoParam = "albedo";
    private static readonly StringName EmissionParam = "emission";
    private static readonly StringName EmissionEnergyParam = "emission_energy";
    private static readonly Dictionary<string, Shader> s_shaders = new();

    private readonly Node3D _root;
    private readonly List<TrackedMesh> _meshes = new();
    private readonly List<MirroredMaterial> _mirrors = new();
    private readonly Dictionary<StandardMaterial3D, ShaderMaterial?> _mirroredMap = new();
    private Transform3D _previous = Transform3D.Identity;
    private bool _hasPrevious;

    /// <summary>Root interior node bound by this rigid-origin view (cockpit or crew stations).</summary>
    public Node3D Root => _root;

    public CockpitRigidView(Node3D root)
    {
        _root = root;
        foreach (Node node in root.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is MeshInstance3D mesh)
            {
                RegisterMesh(mesh);
            }
        }
    }

    /// <summary>
    /// Registers an additional interior mesh (e.g. a dynamically attached crew-station or
    /// bombardier mesh) for rigid-origin tracking and PBR shader mirroring.
    /// </summary>
    public void RegisterMesh(MeshInstance3D mesh)
    {
        if (mesh.Mesh is null
            || mesh.CastShadow == GeometryInstance3D.ShadowCastingSetting.ShadowsOnly)
        {
            return;
        }

        for (int i = 0; i < _meshes.Count; i++)
        {
            if (ReferenceEquals(_meshes[i].Mesh, mesh))
            {
                return;
            }
        }

        if (mesh.MaterialOverride is StandardMaterial3D whole)
        {
            if (Mirror(whole, _mirroredMap) is { } replacement)
            {
                mesh.MaterialOverride = replacement;
            }
        }
        else if (mesh.MaterialOverride is null)
        {
            for (int i = 0; i < mesh.Mesh.GetSurfaceCount(); i++)
            {
                if (mesh.GetActiveMaterial(i) is StandardMaterial3D surface
                    && Mirror(surface, _mirroredMap) is { } replacement)
                {
                    mesh.SetSurfaceOverrideMaterial(i, replacement);
                }
            }
        }
        _meshes.Add(new TrackedMesh(mesh));
    }

    /// <summary>
    /// Resets the previous-frame transform history so switching between interior camera modes
    /// (Cockpit / Gunner / Bombardier / Observer) starts cleanly without a motion-vector jump.
    /// </summary>
    public void ResetHistory() => _hasPrevious = false;

    /// <summary>
    /// Publishes this frame's transform. <paramref name="seat"/> is the camera position relative to
    /// the aircraft origin in render axes: it must never have been added to the aircraft position.
    /// Safe across all first-person interior modes (Cockpit, Gunner, Bombardier, Observer).
    /// </summary>
    public void Update(Basis look, Basis airframe, Vector3 seat)
    {
        Basis toView = look.Inverse();
        var aircraftToView = new Transform3D(toView * airframe, -(toView * seat));
        Transform3D current = aircraftToView * _root.Transform;
        Transform3D previous = _hasPrevious ? _previous : current;
        PublishRows(ToViewRows, current);
        PublishRows(ToViewPreviousRows, previous);
        _previous = current;
        _hasPrevious = true;

        // Needles turn about their own origin; levers, pedals, turrets, and recoil slides also move it.
        // Skip meshes in currently hidden crew stations so multi-station bundles pay zero idle cost.
        for (int i = 0; i < _meshes.Count; i++)
        {
            TrackedMesh tracked = _meshes[i];
            if (!tracked.Mesh.IsVisibleInTree())
            {
                continue;
            }

            tracked.Publish(AircraftVisual.TransformBelow(tracked.Mesh, _root).Origin);
        }
        // The cockpit/station code keeps driving its StandardMaterial3D lamps and lume; follow them.
        for (int i = 0; i < _mirrors.Count; i++)
        {
            _mirrors[i].Sync();
        }
    }

    private static void PublishRows(StringName[] names, in Transform3D t)
    {
        Basis b = t.Basis;
        RenderingServer.GlobalShaderParameterSet(names[0], new Vector4(b.Row0.X, b.Row0.Y, b.Row0.Z, t.Origin.X));
        RenderingServer.GlobalShaderParameterSet(names[1], new Vector4(b.Row1.X, b.Row1.Y, b.Row1.Z, t.Origin.Y));
        RenderingServer.GlobalShaderParameterSet(names[2], new Vector4(b.Row2.X, b.Row2.Y, b.Row2.Z, t.Origin.Z));
    }

    /// <summary>Gives a mesh outside the cockpit scene (the hull liner) the same treatment.</summary>
    public void PublishAircraftMesh(MeshInstance3D mesh, Vector3 aircraftOrigin) =>
        mesh.SetInstanceShaderParameter(OriginParam, _root.Transform.AffineInverse() * aircraftOrigin);

    private ShaderMaterial? Mirror(StandardMaterial3D source, Dictionary<StandardMaterial3D, ShaderMaterial?> known)
    {
        if (known.TryGetValue(source, out ShaderMaterial? existing))
        {
            return existing;
        }

        ShaderMaterial? mirror = null;
        if (IsPlainPbr(source))
        {
            mirror = CreateMirror(source);
            _mirrors.Add(new MirroredMaterial(source, mirror));
        }
        else
        {
            GD.PushWarning($"[cockpit] material '{source.ResourceName}' uses features the rigid cockpit shader lacks; it may tremble");
        }
        known[source] = mirror;
        return mirror;
    }

    private static bool IsPlainPbr(StandardMaterial3D m) =>
        m.Transparency is BaseMaterial3D.TransparencyEnum.Disabled or BaseMaterial3D.TransparencyEnum.Alpha
            or BaseMaterial3D.TransparencyEnum.AlphaDepthPrePass or BaseMaterial3D.TransparencyEnum.AlphaScissor
        && m.ShadingMode == BaseMaterial3D.ShadingModeEnum.PerPixel
        && m.BlendMode == BaseMaterial3D.BlendModeEnum.Mix
        && m.CullMode != BaseMaterial3D.CullModeEnum.Front
        && m.NextPass is null
        && !m.ClearcoatEnabled && !m.RimEnabled && !m.AnisotropyEnabled
        && !m.HeightmapEnabled && !m.DetailEnabled && !m.SubsurfScatterEnabled && !m.BacklightEnabled
        && !m.RefractionEnabled && !m.Uv1Triplanar
        && m.BillboardMode == BaseMaterial3D.BillboardModeEnum.Disabled;

    private static bool IsDialOrDecal(StandardMaterial3D m)
    {
        if (m.Transparency != BaseMaterial3D.TransparencyEnum.Disabled || m.EmissionEnabled)
        {
            return true;
        }
        string name = m.ResourceName ?? string.Empty;
        if (string.IsNullOrEmpty(name))
        {
            return false;
        }
        return name.Contains("Dial", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Atlas", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Placard", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Decal", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Label", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Card", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("MapSheet", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Needle", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("SlipBall", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Lamp", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Mirror", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Optic", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Fluid", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Glass", System.StringComparison.OrdinalIgnoreCase)
            || name.Contains("Edge", System.StringComparison.OrdinalIgnoreCase);
    }

    private static ShaderMaterial CreateMirror(StandardMaterial3D source)
    {
        bool normalMapped = source.NormalEnabled && source.NormalTexture is not null;
        bool hasAoTex = source.AOEnabled && source.AOTexture is not null;
        bool hasOrmAo = !hasAoTex
            && source.RoughnessTexture is not null
            && source.RoughnessTextureChannel == BaseMaterial3D.TextureChannel.Green;
        bool cockpitSurface = !IsDialOrDecal(source);
        var material = new ShaderMaterial
        {
            Shader = ShaderFor(
                source.CullMode == BaseMaterial3D.CullModeEnum.Disabled,
                normalMapped,
                source.VertexColorUseAsAlbedo,
                source.Transparency,
                hasAoTex,
                hasOrmAo,
                cockpitSurface),
            RenderPriority = source.RenderPriority,
            ResourceName = source.ResourceName,
        };
        void SetTexture(string name, Texture2D? texture)
        {
            if (texture is not null)
            {
                material.SetShaderParameter(name, texture);
            }
        }
        SetTexture("texture_albedo", source.AlbedoTexture);
        material.SetShaderParameter("metallic", source.Metallic);
        SetTexture("texture_metallic", source.MetallicTexture);
        material.SetShaderParameter("metallic_channel", ChannelMask(source.MetallicTextureChannel));
        material.SetShaderParameter("roughness", source.Roughness);
        SetTexture("texture_roughness", source.RoughnessTexture);
        material.SetShaderParameter("roughness_channel", ChannelMask(source.RoughnessTextureChannel));
        material.SetShaderParameter("specular", source.MetallicSpecular);
        material.SetShaderParameter("emission_multiply",
            source.EmissionOperator == BaseMaterial3D.EmissionOperatorEnum.Multiply);
        SetTexture("texture_emission", source.EmissionTexture);
        material.SetShaderParameter("uv1_scale", source.Uv1Scale);
        material.SetShaderParameter("uv1_offset", source.Uv1Offset);
        if (source.Transparency == BaseMaterial3D.TransparencyEnum.AlphaScissor)
        {
            material.SetShaderParameter("alpha_scissor_threshold", source.AlphaScissorThreshold);
        }
        if (normalMapped)
        {
            SetTexture("texture_normal", source.NormalTexture);
            material.SetShaderParameter("normal_scale", source.NormalScale);
        }
        if (hasAoTex)
        {
            SetTexture("texture_ao", source.AOTexture);
            material.SetShaderParameter("ao_channel", ChannelMask(source.AOTextureChannel));
            material.SetShaderParameter("ao_light_affect", source.AOLightAffect);
        }
        return material;
    }

    private static Shader ShaderFor(bool doubleSided, bool normalMapped, bool vertexTint,
        BaseMaterial3D.TransparencyEnum transparency, bool hasAoTex, bool hasOrmAo, bool cockpitSurface)
    {
        // GLB blend materials import as AlphaDepthPrePass; scissor cutouts use ALPHA_SCISSOR.
        string prepass = transparency == BaseMaterial3D.TransparencyEnum.AlphaDepthPrePass ? "depth_prepass_alpha, " : string.Empty;
        string code = "shader_type spatial;\n"
            + $"render_mode blend_mix, depth_draw_opaque, {prepass}{(doubleSided ? "cull_disabled" : "cull_back")}, diffuse_burley, specular_schlick_ggx;\n"
            + (normalMapped ? "#define NORMAL_MAPPED\n" : string.Empty)
            + (vertexTint ? "#define VERTEX_TINT\n" : string.Empty)
            + (transparency != BaseMaterial3D.TransparencyEnum.Disabled ? "#define TRANSPARENT\n" : string.Empty)
            + (transparency == BaseMaterial3D.TransparencyEnum.AlphaScissor ? "#define ALPHA_SCISSOR\n" : string.Empty)
            + (hasAoTex ? "#define HAS_AO_TEX\n" : string.Empty)
            + (hasOrmAo ? "#define HAS_ORM_AO\n" : string.Empty)
            + (cockpitSurface ? "#define COCKPIT_SURFACE\n" : string.Empty)
            + "#include \"res://assets/shaders/cockpit_rigid_pbr.gdshaderinc\"\n";
        if (!s_shaders.TryGetValue(code, out Shader? shader))
        {
            shader = new Shader { Code = code };
            s_shaders[code] = shader;
        }
        return shader;
    }

    private static Vector4 ChannelMask(BaseMaterial3D.TextureChannel channel) => channel switch
    {
        BaseMaterial3D.TextureChannel.Red => new Vector4(1.0f, 0.0f, 0.0f, 0.0f),
        BaseMaterial3D.TextureChannel.Green => new Vector4(0.0f, 1.0f, 0.0f, 0.0f),
        BaseMaterial3D.TextureChannel.Blue => new Vector4(0.0f, 0.0f, 1.0f, 0.0f),
        BaseMaterial3D.TextureChannel.Alpha => new Vector4(0.0f, 0.0f, 0.0f, 1.0f),
        _ => new Vector4(0.333333f, 0.333333f, 0.333333f, 0.0f),
    };

    private sealed class TrackedMesh(MeshInstance3D mesh)
    {
        private Vector3 _published = new(float.NaN, 0.0f, 0.0f);

        public MeshInstance3D Mesh { get; } = mesh;

        public void Publish(Vector3 origin)
        {
            if (origin != _published)
            {
                _published = origin;
                Mesh.SetInstanceShaderParameter(OriginParam, origin);
            }
        }
    }

    private sealed class MirroredMaterial
    {
        private readonly StandardMaterial3D _source;
        private readonly ShaderMaterial _mirror;
        private Color _albedo;
        private Color _emission;
        private float _energy = -1.0f;

        public MirroredMaterial(StandardMaterial3D source, ShaderMaterial mirror)
        {
            _source = source;
            _mirror = mirror;
            _mirror.SetShaderParameter(AlbedoParam, _albedo = source.AlbedoColor);
            _mirror.SetShaderParameter(EmissionParam, _emission = source.Emission);
            Sync();
        }

        public void Sync()
        {
            float energy = _source.EmissionEnabled ? _source.EmissionEnergyMultiplier : 0.0f;
            if (energy != _energy)
            {
                _mirror.SetShaderParameter(EmissionEnergyParam, _energy = energy);
            }
            Color albedo = _source.AlbedoColor;
            if (albedo != _albedo)
            {
                _mirror.SetShaderParameter(AlbedoParam, _albedo = albedo);
            }
            Color emission = _source.Emission;
            if (emission != _emission)
            {
                _mirror.SetShaderParameter(EmissionParam, _emission = emission);
            }
        }
    }
}
