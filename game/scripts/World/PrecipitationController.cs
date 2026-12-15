using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>
/// Camera-local single-draw-call precipitation volume (<c>precipitation.gdshader</c>)
/// rendering slanted wind-driven rain streaks, swirling snowflakes, and lightning
/// illumination around the camera/cockpit. Stays hidden (<c>Visible = false</c>,
/// zero GPU cost) whenever <see cref="WeatherVisualParams.PrecipitationIntensity"/> is
/// zero (including <c>calm</c> baseline).
/// </summary>
public sealed partial class PrecipitationController : Node3D
{
    /// <summary>
    /// Zero-allocation snapshot of the active precipitation state published for cockpit
    /// canopy weather FX. Cleared cleanly whenever precipitation is inactive or on scene exit.
    /// </summary>
    public readonly record struct PrecipitationSnapshot(
        float RainIntensity,
        float SnowIntensity,
        float LightningFlash,
        double ElapsedTimeSec,
        bool Active,
        float CloudMistIntensity = 0.0f);

    public static PrecipitationSnapshot Current { get; private set; }

    private const int ParticleCount = 2_000;
    private static readonly Vector3 BoxSize = new(40.0f, 25.0f, 40.0f);

    private static readonly StringName ParamBoxSize = new("box_size");
    private static readonly StringName ParamPrecipScroll = new("precip_scroll");
    private static readonly StringName ParamApparentVel = new("apparent_vel");
    private static readonly StringName ParamRainIntensity = new("rain_intensity");
    private static readonly StringName ParamSnowIntensity = new("snow_intensity");
    private static readonly StringName ParamTimeSec = new("time_sec");
    private static readonly StringName ParamNearFadeStart = new("near_fade_start");
    private static readonly StringName ParamNearFadeEnd = new("near_fade_end");
    private static readonly StringName ParamRainColor = new("rain_color");
    private static readonly StringName ParamSnowColor = new("snow_color");
    private static readonly StringName ParamLightningFlash = new("lightning_flash");

    private MultiMeshInstance3D? _meshInstance;
    private ShaderMaterial? _material;
    private Vector3 _scroll;
    private double _elapsedTime;
    private bool _built;

    public void Build()
    {
        if (_built)
        {
            return;
        }

        _built = true;
        Visible = false;
        Current = default;
        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        var quad = new QuadMesh
        {
            Size = new Vector2(1.0f, 1.0f),
        };

        var multiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = quad,
            InstanceCount = ParticleCount,
        };

        ulong seed = 0x51A7BEEF19440606UL;
        for (int i = 0; i < ParticleCount; i++)
        {
            float rx = (float)NextUnit(ref seed);
            float ry = (float)NextUnit(ref seed);
            float rz = (float)NextUnit(ref seed);
            float unitT = (i + 0.5f) / ParticleCount;
            multiMesh.SetInstanceTransform(i, Transform3D.Identity);
            multiMesh.SetInstanceCustomData(i, new Color(rx, ry, rz, unitT));
        }

        _material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/precipitation.gdshader"),
        };
        _material.SetShaderParameter(ParamBoxSize, BoxSize);

        _meshInstance = new MultiMeshInstance3D
        {
            Name = "PrecipitationVolume",
            Multimesh = multiMesh,
            MaterialOverride = _material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = new Aabb(new Vector3(-60.0f, -60.0f, -60.0f), new Vector3(120.0f, 120.0f, 120.0f)),
            ExtraCullMargin = 16_384.0f,
        };
        AddChild(_meshInstance);
    }

    public override void _ExitTree()
    {
        Current = default;
        base._ExitTree();
    }

    public void UpdateFrom(
        in WeatherVisualParams visual,
        in SkyAtmosphereState atmosphere,
        Vector3 cameraWorldPos,
        Vector3 cameraVelocityWorld,
        double delta,
        bool cockpitView,
        float cloudImmersion = 0.0f)
    {
        if (!_built || _material is null)
        {
            Current = default;
            return;
        }

        float safeCloudMist = float.IsFinite(cloudImmersion)
            ? Math.Clamp(cloudImmersion, 0.0f, 1.0f)
            : 0.0f;

        if (visual.PrecipitationIntensity <= 0.001)
        {
            if (Visible)
            {
                Visible = false;
            }

            if (safeCloudMist > CanopyWeatherFxModel.CloudMistActiveThreshold)
            {
                _elapsedTime += Math.Clamp(delta, 0.0, 0.1);
                Current = new PrecipitationSnapshot(
                    RainIntensity: 0.0f,
                    SnowIntensity: 0.0f,
                    LightningFlash: (float)Math.Clamp(visual.LightningFlash, 0.0, 1.0),
                    ElapsedTimeSec: _elapsedTime,
                    Active: true,
                    CloudMistIntensity: safeCloudMist);
            }
            else
            {
                Current = default;
            }

            return;
        }

        bool showVolume = !GpuBudgetDiagnostics.NoPrecipitation;
        if (Visible != showVolume)
        {
            Visible = showVolume;
        }

        GlobalPosition = cameraWorldPos;
        double dt = Math.Clamp(delta, 0.0, 0.1);
        _elapsedTime += dt;

        // Wind velocity in Godot world space (X east, Y up, -Z north) + rain fall speed (-14 m/s Y).
        Vector3 windGodot = SimBridge.ToGodot(visual.WindVelocityEnu);
        Vector3 precipWorldVel = new(windGodot.X, -14.0f, windGodot.Z);
        Vector3 snowWorldVel = new(windGodot.X, -2.3f, windGodot.Z);

        float total = (float)Math.Clamp(visual.RainIntensity + visual.SnowIntensity, 1e-4, 1.0);
        float snowFrac = (float)(visual.SnowIntensity / total);
        Vector3 effectivePrecipVel = precipWorldVel.Lerp(snowWorldVel, snowFrac);
        Vector3 rawApparent = effectivePrecipVel - cameraVelocityWorld;
        Vector3 apparentVel = rawApparent.Lerp(effectivePrecipVel, 0.42f);

        _scroll.X = WrapMod(_scroll.X + precipWorldVel.X * (float)dt, BoxSize.X);
        _scroll.Y = WrapMod(_scroll.Y + precipWorldVel.Y * (float)dt, BoxSize.Y);
        _scroll.Z = WrapMod(_scroll.Z + precipWorldVel.Z * (float)dt, BoxSize.Z);

        float skyGain = Math.Clamp(atmosphere.DirectionalLightEnergy / 1.40f, 0.28f, 1.0f);
        Color rainCol = new(
            (0.46f + 0.18f * atmosphere.SkyHorizonColor.R) * (0.48f + 0.52f * skyGain),
            (0.50f + 0.18f * atmosphere.SkyHorizonColor.G) * (0.48f + 0.52f * skyGain),
            (0.56f + 0.16f * atmosphere.SkyHorizonColor.B) * (0.48f + 0.52f * skyGain));
        Color snowCol = new(
            (0.92f + 0.08f * atmosphere.SkyHorizonColor.R) * (0.72f + 0.28f * skyGain),
            (0.95f + 0.05f * atmosphere.SkyHorizonColor.G) * (0.72f + 0.28f * skyGain),
            (0.98f + 0.02f * atmosphere.SkyHorizonColor.B) * (0.72f + 0.28f * skyGain));

        _material.SetShaderParameter(ParamPrecipScroll, _scroll);
        _material.SetShaderParameter(ParamApparentVel, apparentVel);
        _material.SetShaderParameter(ParamRainIntensity, (float)visual.RainIntensity);
        _material.SetShaderParameter(ParamSnowIntensity, (float)visual.SnowIntensity);
        _material.SetShaderParameter(ParamTimeSec, (float)_elapsedTime);
        _material.SetShaderParameter(ParamNearFadeStart, cockpitView ? 1.65f : 1.05f);
        _material.SetShaderParameter(ParamNearFadeEnd, cockpitView ? 2.85f : 2.25f);
        _material.SetShaderParameter(ParamRainColor, rainCol);
        _material.SetShaderParameter(ParamSnowColor, snowCol);
        _material.SetShaderParameter(ParamLightningFlash, (float)visual.LightningFlash);

        Current = new PrecipitationSnapshot(
            RainIntensity: (float)Math.Clamp(visual.RainIntensity, 0.0, 1.0),
            SnowIntensity: (float)Math.Clamp(visual.SnowIntensity, 0.0, 1.0),
            LightningFlash: (float)Math.Clamp(visual.LightningFlash, 0.0, 1.0),
            ElapsedTimeSec: _elapsedTime,
            Active: true,
            CloudMistIntensity: safeCloudMist);
    }

    /// <summary>Spec 0038 L3 sweep: re-applies <c>--no-precipitation</c> while the scene is paused.</summary>
    internal void ApplyDiagnosticVisibility()
    {
        bool active = Current.RainIntensity + Current.SnowIntensity > 0.001f;
        bool show = active && !GpuBudgetDiagnostics.NoPrecipitation;
        if (_built && Visible != show)
        {
            Visible = show;
        }
    }

    private static float WrapMod(float value, float period)
    {
        float m = value % period;
        return m < 0.0f ? m + period : m;
    }

    private static double NextUnit(ref ulong state)
    {
        state += 0x9E3779B97F4A7C15UL;
        ulong z = (state ^ (state >> 30)) * 0xBF58476D1CE4E5B9UL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
        z ^= z >> 31;
        return (z >> 11) * (1.0 / (1UL << 53));
    }
}
