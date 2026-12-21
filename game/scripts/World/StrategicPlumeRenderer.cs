using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Pooled towering strategic smoke beacon renderer (&lt;= 32 simultaneous plumes, visible to
/// 40 km, wind-bent by active weather vector, &lt;= 0.45 ms GPU budget target; Spec 0066 / ADR-0037).
/// Reuses <c>smoke_plume.gdshader</c> in a single bulk <see cref="MultiMesh"/> draw call with
/// zero per-frame managed heap allocations.
/// </summary>
public sealed partial class StrategicPlumeRenderer : Node3D
{
    public const int MaxPlumes = StrategicHazardResolver.MaxActivePlumes;
    public const int PuffsPerPlume = 16;
    public const int MaxTotalPuffs = MaxPlumes * PuffsPerPlume;
    public const float MaxVisibilityRangeM = 40_000.0f;

    private const int FloatsPerInstance = 20; // 3x4 row-major transform + RGBA color + RGBA custom

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly StringName SteadyPlumeParam = "steady_plume";
    private static readonly StringName UsePaletteTintParam = "use_palette_tint";
    private static readonly StringName FireUnderglowParam = "fire_underglow";

    private readonly float[] _buffer = new float[MaxTotalPuffs * FloatsPerInstance];
    private ShaderMaterial? _material;
    private MultiMesh? _mm;
    private MultiMeshInstance3D? _node;
    private RenderOrigin? _origin;
    private float _windEastMs = 5.0f;
    private float _windNorthMs = 1.5f;

    internal GlobeRender? Globe { get; set; }

    public int VisiblePlumeCount { get; private set; }
    public int VisiblePuffCount { get; private set; }

    public override void _Ready()
    {
        SetProcess(false);
        EnsureResources();
    }

    public void SetRenderOrigin(RenderOrigin? origin)
    {
        _origin = origin;
        if (origin is not null && IsInsideTree())
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }
    }

    public void SetWind(double windEastMs, double windNorthMs)
    {
        if (double.IsFinite(windEastMs) && double.IsFinite(windNorthMs))
        {
            _windEastMs = (float)Math.Clamp(windEastMs, -40.0, 40.0);
            _windNorthMs = (float)Math.Clamp(windNorthMs, -40.0, 40.0);
        }
    }

    public void HideAll()
    {
        VisiblePlumeCount = 0;
        VisiblePuffCount = 0;
        if (_node is not null && _mm is not null)
        {
            _mm.VisibleInstanceCount = 0;
            _node.Visible = false;
        }
    }

    /// <summary>Updates all active wind-bent strategic plumes in one bulk MultiMesh upload.</summary>
    public void UpdatePlumes(ReadOnlySpan<StrategicPlumeAnchor> plumes, double simTimeSec)
    {
        if (plumes.IsEmpty)
        {
            HideAll();
            return;
        }

        EnsureResources();
        if (_node is null || _mm is null || _material is null)
        {
            return;
        }

        SkyAtmosphereState sky = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        _material.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _material.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(sky.DirectionalLightColor));
        _material.SetShaderParameter(SunEnergyParam, sky.DirectionalLightEnergy);
        _material.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(sky.SkyHorizonColor));
        _material.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(sky.SkyTopColor));

        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;

        int plumeCount = Math.Min(plumes.Length, MaxPlumes);
        int puffIdx = 0;
        int renderedPlumes = 0;

        for (int p = 0; p < plumeCount; p++)
        {
            ref readonly StrategicPlumeAnchor anchor = ref plumes[p];
            double de = anchor.Position.X - originE;
            double dn = anchor.Position.Y - originN;
            if (de * de + dn * dn > (double)MaxVisibilityRangeM * MaxVisibilityRangeM)
            {
                continue;
            }

            ComputeLocalFrame(
                anchor.Position.X, anchor.Position.Y, anchor.Position.Z,
                originE, originN, globeAnchor,
                out Vector3 basePos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            Color rgb = GetPlumeColor(anchor.Kind);
            float height = (float)Math.Clamp(anchor.TargetHeightM, 120.0, 3200.0);
            float intensity = (float)Math.Clamp(anchor.Intensity01, 0.0, 1.0);
            float seedBase = (anchor.Seed & 0xFFFFu) * (1.0f / 65536.0f);
            float phase = (float)((simTimeSec * 0.14 + seedBase) % 1.0);

            for (int k = 0; k < PuffsPerPlume; k++)
            {
                float age = (k / (float)PuffsPerPlume + phase / PuffsPerPlume) % 1.0f;
                float rise = age * height;
                float driftSec = age * 75.0f;
                float bend = age * age * 0.65f + age * 0.35f;
                float windOffE = _windEastMs * driftSec * bend;
                float windOffN = _windNorthMs * driftSec * bend;

                Vector3 worldPos = basePos
                    + upAxis * rise
                    + eastAxis * windOffE
                    + northAxis * windOffN;

                float radius = (28.0f + (165.0f - 28.0f) * MathF.Pow(age, 0.68f)) * (0.75f + 0.35f * intensity);
                float puffSeed = (seedBase + k * 0.1732f) % 1.0f;
                float underglow = (anchor.Kind == HazardPlumeKind.OilyBlack && age < 0.22f)
                    ? (1.0f - age / 0.22f) * intensity
                    : 0.0f;
                float opacity = intensity * MathF.Sin(Math.Clamp(age, 0.01f, 0.99f) * MathF.PI) * 0.92f;

                WritePuff(puffIdx++, worldPos, radius * 2.0f, rgb, underglow, age, puffSeed, opacity);
            }

            renderedPlumes++;
        }

        VisiblePlumeCount = renderedPlumes;
        VisiblePuffCount = puffIdx;
        if (puffIdx == 0)
        {
            _mm.VisibleInstanceCount = 0;
            _node.Visible = false;
            return;
        }

        _mm.Buffer = _buffer;
        _mm.VisibleInstanceCount = puffIdx;
        _node.Visible = true;
    }

    private void WritePuff(
        int idx,
        in Vector3 pos,
        float scale,
        in Color rgb,
        float underglow,
        float age,
        float seed,
        float opacity)
    {
        int o = idx * FloatsPerInstance;
        _buffer[o + 0] = scale; _buffer[o + 1] = 0.0f;  _buffer[o + 2] = 0.0f;  _buffer[o + 3] = pos.X;
        _buffer[o + 4] = 0.0f;  _buffer[o + 5] = scale; _buffer[o + 6] = 0.0f;  _buffer[o + 7] = pos.Y;
        _buffer[o + 8] = 0.0f;  _buffer[o + 9] = 0.0f;  _buffer[o + 10] = scale; _buffer[o + 11] = pos.Z;
        _buffer[o + 12] = rgb.R; _buffer[o + 13] = rgb.G; _buffer[o + 14] = rgb.B; _buffer[o + 15] = underglow;
        _buffer[o + 16] = age; _buffer[o + 17] = 0.0f; _buffer[o + 18] = seed; _buffer[o + 19] = opacity;
    }

    private void EnsureResources()
    {
        if (_node is not null)
        {
            return;
        }

        _material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
            RenderPriority = 2,
        };
        _material.SetShaderParameter(SteadyPlumeParam, true);
        _material.SetShaderParameter(UsePaletteTintParam, true);
        _material.SetShaderParameter(FireUnderglowParam, 1.15f);

        var quad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _material,
        };
        var bounds = new Aabb(new Vector3(-45_000f, -2_000f, -45_000f), new Vector3(90_000f, 12_000f, 90_000f));
        _mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxTotalPuffs,
            VisibleInstanceCount = 0,
            Mesh = quad,
            CustomAabb = bounds,
        };
        _node = new MultiMeshInstance3D
        {
            Name = "StrategicPlumes",
            Multimesh = _mm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_node);
    }

    private void ComputeLocalFrame(
        double eastM, double northM, double altM,
        double originE, double originN, GlobeGeodesy.Frame? globeAnchor,
        out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis)
    {
        if (Globe is { } globe && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            pos = SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altM));
            eastAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.East));
            northAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.North));
            upAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.Up));
            return;
        }

        pos = new Vector3((float)(eastM - originE), (float)altM, (float)-(northM - originN));
        eastAxis = Vector3.Right;
        northAxis = Vector3.Forward;
        upAxis = Vector3.Up;
    }

    private static Color GetPlumeColor(HazardPlumeKind kind) => kind switch
    {
        HazardPlumeKind.OilyBlack => new Color(0.06f, 0.06f, 0.07f, 1.0f),
        HazardPlumeKind.WhiteSteam => new Color(0.86f, 0.88f, 0.91f, 1.0f),
        HazardPlumeKind.ChemicalAmber => new Color(0.56f, 0.48f, 0.24f, 1.0f),
        _ => new Color(0.42f, 0.41f, 0.39f, 1.0f),
    };
}
