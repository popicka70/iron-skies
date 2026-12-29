using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>
/// Godot adapter for <see cref="SkyAtmosphereModel"/>: builds the sky material (preserving
/// <see cref="ProceduralSkyMaterial"/> verbatim at midday &gt;= 24 deg so high-sun renders
/// are bit-identical and switching cleanly to <c>sky_atmosphere.gdshader</c> at low sun
/// or overcast/storm weather), configures the <see cref="DirectionalLight3D"/>, and
/// propagates the live sky/sun colours to canopy glass shaders.
/// </summary>
public static class SkyAtmosphereApplier
{
    private static readonly StringName ParamSkyTopColor = new("sky_top_color");
    private static readonly StringName ParamSkyHorizonColor = new("sky_horizon_color");
    private static readonly StringName ParamSkySolarHorizonColor = new("sky_solar_horizon_color");
    private static readonly StringName ParamSkyAntiSolarHorizonColor = new("sky_antisolar_horizon_color");
    private static readonly StringName ParamSkyCurve = new("sky_curve");
    private static readonly StringName ParamGroundBottomColor = new("ground_bottom_color");
    private static readonly StringName ParamGroundHorizonColor = new("ground_horizon_color");
    private static readonly StringName ParamGroundCurve = new("ground_curve");
    private static readonly StringName ParamSunDiscColor = new("sun_disc_color");
    private static readonly StringName ParamSunAngleMax = new("sun_angle_max");
    private static readonly StringName ParamSunCurve = new("sun_curve");
    private static readonly StringName ParamLowSunWeight = new("low_sun_weight");
    private static readonly StringName ParamNightWeight = new("night_weight");
    private static readonly StringName ParamOvercastWeight = new("overcast_weight");
    private static readonly StringName ParamLightningFlash = new("lightning_flash");
    private static readonly StringName ParamSunDir = new("sun_dir");
    private static readonly StringName ParamMoonDir = new("moon_dir");
    private static readonly StringName ParamMoonAngularRadius = new("moon_angular_radius");
    private static readonly StringName ParamMoonIllumination = new("moon_illumination");
    private static readonly StringName ParamMoonDiscColor = new("moon_disc_color");
    private static readonly StringName ParamTimeSec = new("time_sec");
    private static readonly StringName ParamAuroraStrength = new("aurora_strength");
    private static readonly StringName ParamAuroraOval = new("aurora_oval");
    private static readonly StringName ParamAuroraMoonGlare = new("aurora_moon_glare");
    private static readonly StringName ParamAuroraTime = new("aurora_time");

    // Cached canopy shader parameter keys (zero allocations in ApplyToCanopyMaterial).
    private static readonly StringName ParamCanopySkyZenith = new("env_sky_zenith");
    private static readonly StringName ParamCanopySkyHorizon = new("env_sky_horizon");
    private static readonly StringName ParamCanopySolarHorizon = new("env_solar_horizon");
    private static readonly StringName ParamCanopyGroundCol = new("env_ground_col");
    private static readonly StringName ParamCanopySunDir = new("env_sun_dir");
    private static readonly StringName ParamCanopySunColor = new("env_sun_color");
    private static readonly StringName ParamCanopyLowSun = new("env_low_sun");
    private static readonly StringName ParamCanopyNight = new("env_night");
    private static readonly StringName ParamCanopyMoonDir = new("env_moon_dir");
    private static readonly StringName ParamCanopyMoonIllum = new("env_moon_illum");

    private static readonly Color DefaultMoonDiscColor = new(0.84f, 0.90f, 1.00f);

    private static Shader? _skyShader;

    // Dirty-checked aurora uniform cache (zero per-frame heap allocations).
    private static ShaderMaterial? _lastAuroraMaterial;
    private static float _lastAuroraStrength = float.NaN;
    private static float _lastAuroraOval = float.NaN;
    private static float _lastAuroraMoonGlare = float.NaN;
    private static float _lastAuroraTime = float.NaN;

    // Dirty-checked sky material cache so steady daytime frames never trigger a Sky cubemap re-bake.
    private static ProceduralSkyMaterial? _lastProceduralSky;
    private static Color _lastProcTop;
    private static Color _lastProcHorizon;
    private static Color _lastProcGroundBottom;

    private static ShaderMaterial? _lastSkyMaterial;
    private static SkyAtmosphereState _lastSkyState;
    private static bool _lastSkyGlobe;
    private static Vector3 _lastSunDir;
    private static Vector3 _lastMoonDir;
    private static float _lastMoonIllum = float.NaN;
    private static float _lastSkyTimeSec = float.NaN;

    public static Color ToColor(Rgb c, float a = 1.0f) => new(c.R, c.G, c.B, a);

    public static bool UsesProceduralMiddaySky(SkyAtmosphereState state) =>
        state.LowSunFactor <= 0.001f
        && state.OvercastFactor <= 0.001f
        && state.LightningFlash <= 0.001f;

    private static readonly StringName ParamSunDiscLight = new("sun_disc_light");
    private static readonly StringName ParamRefresh = new("refresh");
    private static Shader? _physicalSkyShader;
    private static ShaderMaterial? _physicalSky;
    private static LinearRgb _skyLitGround;
    private static LinearRgb _skyLitZenith;
    private static Vector4 _skyLitCeiling;
    private static float _skyLitFlash;
    private static int _skyLitCloudProbeRev = -1;
    private static float _refresh;

    /// <summary>
    /// Material of the calculated sky. The renderer builds the sky's light on the scene again whenever a
    /// parameter changes, so parameters are written only after a visible change (1.5 %).
    /// </summary>
    private static ShaderMaterial ApplyPhysicalSky(Material? existing, in SkyAtmosphereState state)
    {
        _physicalSkyShader ??= GD.Load<Shader>("res://assets/shaders/sky_physical.gdshader");
        bool created = existing is not ShaderMaterial old || old.Shader != _physicalSkyShader;
        ShaderMaterial mat = created ? new ShaderMaterial { Shader = _physicalSkyShader } : (ShaderMaterial)existing!;
        RenderingServer.GlobalShaderParameterSet(ParamAtmoTime, SkyAtmosphereModel.CurrentSimTimeSec);
        RenderingServer.GlobalShaderParameterSet(ParamAtmoIceHaze, PhysicalAtmosphere.IceHaze);

        AtmosphereFrame f = PhysicalAtmosphere.Shown;
        Vector4 ceiling = PhysicalAtmosphere.Ceiling;
        int cloudProbeRev = CloudSunlight.ProbeRevision;
        if (!created && ReferenceEquals(_physicalSky, mat)
            && Near(_skyLitGround, f.SkyLight + f.Ground) && Near(_skyLitZenith, f.Zenith)
            && Mathf.Abs(ceiling.W - _skyLitCeiling.W) < 0.01f
            && Mathf.Abs(ceiling.Y - _skyLitCeiling.Y) < 0.015f * Mathf.Max(ceiling.Y, 0.001f)
            && Mathf.Abs(state.LightningFlash - _skyLitFlash) < 0.01f
            && cloudProbeRev == _skyLitCloudProbeRev)
        {
            return mat;
        }

        _physicalSky = mat;
        _skyLitGround = f.SkyLight + f.Ground;
        _skyLitZenith = f.Zenith;
        _skyLitCeiling = ceiling;
        _skyLitFlash = state.LightningFlash;
        _skyLitCloudProbeRev = cloudProbeRev;
        (float mx, float my, float mz) = SkyAtmosphereModel.CurrentMoonDirection;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        mat.SetShaderParameter(ParamSunDir, new Vector3(sx, sy, sz));
        mat.SetShaderParameter(ParamMoonDir, new Vector3(mx, my, mz));
        mat.SetShaderParameter(ParamMoonIllumination, SkyAtmosphereModel.CurrentMoonIllumination);
        mat.SetShaderParameter(ParamNightWeight, state.NightFactor);
        mat.SetShaderParameter(ParamLightningFlash, state.LightningFlash);
        mat.SetShaderParameter(ParamSunDiscLight, new Vector3((float)f.Sun.R, (float)f.Sun.G, (float)f.Sun.B));
        _refresh = _refresh > 1000.0f ? 0.0f : _refresh + 1.0f;
        mat.SetShaderParameter(ParamRefresh, _refresh);
        if (created)
        {
            ApplyAuroraParameters(mat, AuroraSkyModel.Current, force: true);
        }

        return mat;
    }

    private static readonly StringName ParamAtmoTime = new("atmo_time");
    private static readonly StringName ParamAtmoIceHaze = new("atmo_ice_haze");

    private static bool Near(LinearRgb a, LinearRgb b) =>
        System.Math.Abs(a.Luminance - b.Luminance) <= 0.015 * System.Math.Max(b.Luminance, 1.0e-6);

    public static Material CreateSkyMaterial(SkyAtmosphereState state, bool globe)
    {
        if (state.Physical)
        {
            return ApplyPhysicalSky(null, in state);
        }

        if (UsesProceduralMiddaySky(state))
        {
            Color skyTop = ToColor(state.SkyTopColor);
            Color skyHorizon = ToColor(state.SkyHorizonColor);
            Color groundBottom = globe ? skyHorizon : ToColor(state.GroundBottomColor);
            return new ProceduralSkyMaterial
            {
                SkyTopColor = skyTop,
                SkyHorizonColor = skyHorizon,
                GroundBottomColor = groundBottom,
                GroundHorizonColor = skyHorizon,
                GroundCurve = 0.65f,
                SunAngleMax = 30.0f,
                SunCurve = 0.12f,
            };
        }

        _skyShader ??= GD.Load<Shader>("res://assets/shaders/sky_atmosphere.gdshader");
        var mat = new ShaderMaterial
        {
            Shader = _skyShader,
        };
        ApplyShaderParameters(mat, state, globe);
        return mat;
    }

    /// <summary>
    /// Updates an existing sky material in-place (zero allocations during steady-state
    /// weather transitions) or swaps between <see cref="ProceduralSkyMaterial"/> and
    /// <see cref="ShaderMaterial"/> only when crossing the clear-midday boundary.
    /// </summary>
    public static Material EnsureAndApplySkyMaterial(
        Material? existing,
        SkyAtmosphereState state,
        bool globe)
    {
        if (state.Physical)
        {
            return ApplyPhysicalSky(existing, in state);
        }

        if (UsesProceduralMiddaySky(state))
        {
            if (existing is ProceduralSkyMaterial proc)
            {
                Color skyTop = ToColor(state.SkyTopColor);
                Color skyHorizon = ToColor(state.SkyHorizonColor);
                Color groundBottom = globe ? skyHorizon : ToColor(state.GroundBottomColor);
                if (!ReferenceEquals(_lastProceduralSky, proc)
                    || !RgbApprox(_lastProcTop, skyTop)
                    || !RgbApprox(_lastProcHorizon, skyHorizon)
                    || !RgbApprox(_lastProcGroundBottom, groundBottom))
                {
                    proc.SkyTopColor = skyTop;
                    proc.SkyHorizonColor = skyHorizon;
                    proc.GroundBottomColor = groundBottom;
                    proc.GroundHorizonColor = skyHorizon;
                    _lastProceduralSky = proc;
                    _lastProcTop = skyTop;
                    _lastProcHorizon = skyHorizon;
                    _lastProcGroundBottom = groundBottom;
                }
                return proc;
            }

            Material created = CreateSkyMaterial(state, globe);
            if (created is ProceduralSkyMaterial createdProc)
            {
                _lastProceduralSky = createdProc;
                _lastProcTop = createdProc.SkyTopColor;
                _lastProcHorizon = createdProc.SkyHorizonColor;
                _lastProcGroundBottom = createdProc.GroundBottomColor;
            }
            return created;
        }

        if (existing is ShaderMaterial shaderMat)
        {
            ApplyShaderParameters(shaderMat, state, globe);
            return shaderMat;
        }

        return CreateSkyMaterial(state, globe);
    }

    private static bool RgbApprox(Rgb a, Rgb b) =>
        System.Math.Abs(a.R - b.R) < 1e-4f
        && System.Math.Abs(a.G - b.G) < 1e-4f
        && System.Math.Abs(a.B - b.B) < 1e-4f;

    private static bool RgbApprox(Color a, Color b) =>
        System.Math.Abs(a.R - b.R) < 1e-4f
        && System.Math.Abs(a.G - b.G) < 1e-4f
        && System.Math.Abs(a.B - b.B) < 1e-4f;

    private static void ApplyShaderParameters(
        ShaderMaterial mat,
        SkyAtmosphereState state,
        bool globe)
    {
        bool fullInit = !ReferenceEquals(_lastSkyMaterial, mat) || _lastSkyGlobe != globe;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        (float mx, float my, float mz) = SkyAtmosphereModel.CurrentMoonDirection;
        Vector3 sunDir = new(sx, sy, sz);
        Vector3 moonDir = new(mx, my, mz);
        float moonIllum = SkyAtmosphereModel.CurrentMoonIllumination;
        AuroraSkyModel.AuroraSkyParams aurora = AuroraSkyModel.Current;

        if (fullInit)
        {
            mat.SetShaderParameter(ParamSkyCurve, 0.15f);
            mat.SetShaderParameter(ParamGroundCurve, 0.02f);
            mat.SetShaderParameter(ParamSunAngleMax, Mathf.DegToRad(30.0f));
            mat.SetShaderParameter(ParamSunCurve, 0.12f);
            mat.SetShaderParameter(ParamMoonAngularRadius, 0.011f);
            mat.SetShaderParameter(ParamMoonDiscColor, DefaultMoonDiscColor);
        }

        if (fullInit || !RgbApprox(_lastSkyState.SkyTopColor, state.SkyTopColor))
            mat.SetShaderParameter(ParamSkyTopColor, ToColor(state.SkyTopColor));

        if (fullInit || !RgbApprox(_lastSkyState.SkyHorizonColor, state.SkyHorizonColor))
        {
            Color skyHorizon = ToColor(state.SkyHorizonColor);
            mat.SetShaderParameter(ParamSkyHorizonColor, skyHorizon);
            mat.SetShaderParameter(ParamGroundHorizonColor, skyHorizon);
            if (globe)
                mat.SetShaderParameter(ParamGroundBottomColor, skyHorizon);
        }

        if (fullInit || !RgbApprox(_lastSkyState.SkySolarHorizonColor, state.SkySolarHorizonColor))
            mat.SetShaderParameter(ParamSkySolarHorizonColor, ToColor(state.SkySolarHorizonColor));

        if (fullInit || !RgbApprox(_lastSkyState.SkyAntiSolarHorizonColor, state.SkyAntiSolarHorizonColor))
            mat.SetShaderParameter(ParamSkyAntiSolarHorizonColor, ToColor(state.SkyAntiSolarHorizonColor));

        if (!globe && (fullInit || !RgbApprox(_lastSkyState.GroundBottomColor, state.GroundBottomColor)))
            mat.SetShaderParameter(ParamGroundBottomColor, ToColor(state.GroundBottomColor));

        if (fullInit || !RgbApprox(_lastSkyState.SunDiscColor, state.SunDiscColor))
            mat.SetShaderParameter(ParamSunDiscColor, ToColor(state.SunDiscColor));

        if (fullInit || System.Math.Abs(_lastSkyState.LowSunFactor - state.LowSunFactor) > 1e-4f)
            mat.SetShaderParameter(ParamLowSunWeight, state.LowSunFactor);

        if (fullInit || System.Math.Abs(_lastSkyState.NightFactor - state.NightFactor) > 1e-4f)
            mat.SetShaderParameter(ParamNightWeight, state.NightFactor);

        if (fullInit || System.Math.Abs(_lastSkyState.OvercastFactor - state.OvercastFactor) > 1e-4f)
            mat.SetShaderParameter(ParamOvercastWeight, state.OvercastFactor);

        if (fullInit || System.Math.Abs(_lastSkyState.LightningFlash - state.LightningFlash) > 1e-4f)
            mat.SetShaderParameter(ParamLightningFlash, state.LightningFlash);

        if (fullInit || (_lastSunDir - sunDir).LengthSquared() > 1e-7f)
            mat.SetShaderParameter(ParamSunDir, sunDir);

        if (fullInit || (_lastMoonDir - moonDir).LengthSquared() > 1e-7f)
            mat.SetShaderParameter(ParamMoonDir, moonDir);

        if (fullInit || System.Math.Abs(_lastMoonIllum - moonIllum) > 1e-4f)
            mat.SetShaderParameter(ParamMoonIllumination, moonIllum);

        // Star twinkle is the only consumer of time_sec in sky_atmosphere.gdshader; during
        // daytime, skipping ParamTimeSec prevents per-frame Forward+ sky cubemap re-bakes.
        if (state.NightFactor > 0.005f || aurora.Active)
        {
            float simTime = SkyAtmosphereModel.CurrentSimTimeSec;
            if (fullInit || float.IsNaN(_lastSkyTimeSec) || System.Math.Abs(simTime - _lastSkyTimeSec) >= 0.05f)
            {
                mat.SetShaderParameter(ParamTimeSec, simTime);
                _lastSkyTimeSec = simTime;
            }
        }
        else if (fullInit)
        {
            mat.SetShaderParameter(ParamTimeSec, 0.0f);
            _lastSkyTimeSec = 0.0f;
        }

        ApplyAuroraParameters(mat, in aurora, force: fullInit || !ReferenceEquals(_lastAuroraMaterial, mat));

        _lastSkyMaterial = mat;
        _lastSkyState = state;
        _lastSkyGlobe = globe;
        _lastSunDir = sunDir;
        _lastMoonDir = moonDir;
        _lastMoonIllum = moonIllum;
    }

    /// <summary>
    /// Publishes and applies high-latitude northern Aurora Borealis shader uniforms to
    /// <paramref name="material"/> with dirty-checking and zero per-frame managed heap
    /// allocations. No-ops cleanly on non-shader sky materials (e.g. midday
    /// <see cref="ProceduralSkyMaterial"/>) and skips redundant writes when inactive.
    /// </summary>
    public static void ApplyAuroraParameters(
        Material? material,
        in AuroraSkyModel.AuroraSkyParams aurora,
        bool force = false)
    {
        AuroraSkyModel.Current = aurora;

        if (material is not ShaderMaterial mat)
        {
            _lastAuroraMaterial = null;
            _lastAuroraStrength = float.NaN;
            _lastAuroraOval = float.NaN;
            _lastAuroraMoonGlare = float.NaN;
            _lastAuroraTime = float.NaN;
            return;
        }

        bool materialChanged = force || !ReferenceEquals(_lastAuroraMaterial, mat);
        if (!aurora.Active)
        {
            if (materialChanged || _lastAuroraStrength != 0.0f)
            {
                mat.SetShaderParameter(ParamAuroraStrength, 0.0f);
                mat.SetShaderParameter(ParamAuroraOval, 0.0f);
                mat.SetShaderParameter(ParamAuroraMoonGlare, 0.0f);
                mat.SetShaderParameter(ParamAuroraTime, 0.0f);
                _lastAuroraMaterial = mat;
                _lastAuroraStrength = 0.0f;
                _lastAuroraOval = 0.0f;
                _lastAuroraMoonGlare = 0.0f;
                _lastAuroraTime = 0.0f;
            }

            return;
        }

        if (materialChanged || System.Math.Abs(aurora.Strength - _lastAuroraStrength) > 1e-4f)
        {
            mat.SetShaderParameter(ParamAuroraStrength, aurora.Strength);
            _lastAuroraStrength = aurora.Strength;
        }

        if (materialChanged || System.Math.Abs(aurora.OvalFactor - _lastAuroraOval) > 1e-4f)
        {
            mat.SetShaderParameter(ParamAuroraOval, aurora.OvalFactor);
            _lastAuroraOval = aurora.OvalFactor;
        }

        if (materialChanged || System.Math.Abs(aurora.MoonGlare - _lastAuroraMoonGlare) > 1e-4f)
        {
            mat.SetShaderParameter(ParamAuroraMoonGlare, aurora.MoonGlare);
            _lastAuroraMoonGlare = aurora.MoonGlare;
        }

        if (materialChanged || System.Math.Abs(aurora.TimeSec - _lastAuroraTime) > 1e-3f)
        {
            mat.SetShaderParameter(ParamAuroraTime, aurora.TimeSec);
            _lastAuroraTime = aurora.TimeSec;
        }

        _lastAuroraMaterial = mat;
    }

    public static void PublishCurrent(SkyAtmosphereState state, Vector3 sunDirection)
    {
        Vector3 dir = sunDirection.Normalized();
        SkyAtmosphereModel.Current = state;
        SkyAtmosphereModel.CurrentSunDirection = (dir.X, dir.Y, dir.Z);
    }

    public static void PublishCurrent(
        SkyAtmosphereState state,
        Vector3 sunDirection,
        Vector3 moonDirection,
        float moonIllumination,
        float simTimeSec)
    {
        Vector3 sDir = sunDirection.Normalized();
        Vector3 mDir = moonDirection.Normalized();
        SkyAtmosphereModel.Current = state;
        SkyAtmosphereModel.CurrentSunDirection = (sDir.X, sDir.Y, sDir.Z);
        SkyAtmosphereModel.CurrentMoonDirection = (mDir.X, mDir.Y, mDir.Z);
        SkyAtmosphereModel.CurrentMoonIllumination = System.Math.Clamp(moonIllumination, 0.0f, 1.0f);
        SkyAtmosphereModel.CurrentSimTimeSec = simTimeSec;
    }

    public static void ResetToMidday()
    {
        SkyAtmosphereModel.Current = SkyAtmosphereModel.Evaluate(SkyAtmosphereModel.DefaultMiddayElevationDeg);
        SkyAtmosphereModel.CurrentSunDirection = (-0.426f, 0.669f, 0.609f);
        SkyAtmosphereModel.CurrentMoonDirection = (0.350f, 0.410f, -0.842f);
        SkyAtmosphereModel.CurrentMoonIllumination = 0.85f;
        SkyAtmosphereModel.CurrentSimTimeSec = 0.0f;
        AuroraSkyModel.Current = default;
        _lastAuroraMaterial = null;
        _lastAuroraStrength = float.NaN;
        _lastAuroraOval = float.NaN;
        _lastAuroraMoonGlare = float.NaN;
        _lastAuroraTime = float.NaN;
        _lastProceduralSky = null;
        _lastSkyMaterial = null;
        _lastMoonIllum = float.NaN;
        _lastSkyTimeSec = float.NaN;
        _skyLitCloudProbeRev = -1;
    }

    /// <summary>
    /// Computes an orthonormal Godot <see cref="Basis"/> whose <c>+Z</c> axis points toward
    /// <paramref name="dirToLight"/> (the Godot <see cref="DirectionalLight3D"/> convention).
    /// </summary>
    public static Basis BasisToward(Vector3 dirToLight)
    {
        Vector3 zAxis = dirToLight.LengthSquared() > 1e-8f
            ? dirToLight.Normalized()
            : new Vector3(-0.426f, 0.669f, 0.609f);
        Vector3 upRef = System.Math.Abs(zAxis.Y) < 0.99f ? Vector3.Up : Vector3.Right;
        Vector3 xAxis = upRef.Cross(zAxis).Normalized();
        Vector3 yAxis = zAxis.Cross(xAxis);
        return new Basis(xAxis, yAxis, zAxis);
    }

    /// <summary><paramref name="direction"/>, or without one the compass angle of a scene with only a sun height.</summary>
    public static Vector3 SunDirectionOr(Vector3 direction, float elevationDeg) =>
        direction.LengthSquared() > 1e-8f
            ? direction
            : Basis.FromEuler(new Vector3(Mathf.DegToRad(-elevationDeg), Mathf.DegToRad(-35.0f), 0.0f)).Z;

    /// <summary>
    /// True while the sun lights the scene. High up it does so after it has set on the ground.
    /// </summary>
    public static bool SunIsMainLight(in SkyAtmosphereState state) =>
        state.Physical ? PhysicalAtmosphere.SunIsMainLight : state.SunElevationDegrees >= 0.0f;

    /// <summary>
    /// Updates the primary solar <see cref="DirectionalLight3D"/> and companion lunar
    /// <see cref="DirectionalLight3D"/> so daytime scenes strictly keep one directional
    /// shadow caster while twilight/night scenes hand off cleanly to moonlight.
    /// </summary>
    public static void ApplyCelestialLights(
        DirectionalLight3D? sun,
        DirectionalLight3D? moon,
        SkyAtmosphereState state,
        Vector3 sunDir,
        Vector3 moonDir,
        bool useExactSunDirection,
        bool useExactMoonDirection)
    {
        bool nightMode = !SunIsMainLight(in state);
        if (!nightMode)
        {
            if (sun is not null)
            {
                if (useExactSunDirection)
                {
                    sun.Basis = BasisToward(sunDir);
                }

                sun.Visible = true;
                sun.ShadowEnabled = true;
                sun.LightColor = ToColor(state.DirectionalLightColor);
                sun.LightEnergy = state.DirectionalLightEnergy;
            }

            if (moon is not null)
            {
                moon.Visible = false;
                moon.ShadowEnabled = false;
                moon.LightEnergy = 0.0f;
            }

            return;
        }

        if (sun is not null)
        {
            if (useExactSunDirection)
            {
                sun.Basis = BasisToward(sunDir);
            }

            sun.Visible = false;
            sun.ShadowEnabled = false;
            sun.LightEnergy = 0.0f;
        }

        if (moon is not null)
        {
            if (useExactMoonDirection)
            {
                if (state.MoonElevationDegrees > 0.5f)
                {
                    moon.Basis = BasisToward(moonDir);
                    float horizonFade = System.Math.Clamp((state.MoonElevationDegrees - 0.5f) / 6.0f, 0.0f, 1.0f);
                    float phaseScale = 0.22f + 0.78f * System.Math.Clamp(state.MoonIllumination, 0.0f, 1.0f);
                    if (state.Physical)
                    {
                        horizonFade = phaseScale = 1.0f; // already in the calculated moonlight
                    }

                    moon.Visible = true;
                    moon.ShadowEnabled = state.MoonElevationDegrees >= 3.0f;
                    moon.LightColor = ToColor(state.DirectionalLightColor);
                    moon.LightEnergy = state.DirectionalLightEnergy * phaseScale * horizonFade;
                }
                else
                {
                    moon.Visible = false;
                    moon.ShadowEnabled = false;
                    moon.LightEnergy = 0.0f;
                }
            }
            else
            {
                float moonPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(state.SunElevationDegrees);
                moon.RotationDegrees = new Vector3(-moonPitch, -35.0f, 0.0f);
                moon.Visible = true;
                moon.ShadowEnabled = true;
                moon.LightColor = ToColor(state.DirectionalLightColor);
                moon.LightEnergy = state.DirectionalLightEnergy;
            }
        }
    }

    /// <summary>
    /// Binds the current scene atmosphere uniforms to a <c>spitfire_canopy_glass.gdshader</c>
    /// material so curved Perspex reflections pick up golden/dawn horizons, dim cleanly into
    /// dark moonlit Perspex at night, and remain bit-identical at midday. Zero allocations.
    /// </summary>
    public static void ApplyToCanopyMaterial(ShaderMaterial material)
    {
        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        (float mx, float my, float mz) = SkyAtmosphereModel.CurrentMoonDirection;
        float nightFactor = FleetCanopyGlassModel.ComputeCanopyNightFactor(
            state.SunElevationDegrees,
            state.NightFactor);
        float moonIllum = nightFactor > 0.0f
            ? System.Math.Clamp(SkyAtmosphereModel.CurrentMoonIllumination, 0.0f, 1.0f)
            : 0.0f;
        material.SetShaderParameter(ParamCanopySkyZenith, ToColor(state.SkyTopColor));
        material.SetShaderParameter(ParamCanopySkyHorizon, ToColor(state.SkyHorizonColor));
        material.SetShaderParameter(ParamCanopySolarHorizon, ToColor(state.SkySolarHorizonColor));
        material.SetShaderParameter(ParamCanopyGroundCol, ToColor(state.GroundBottomColor));
        material.SetShaderParameter(ParamCanopySunDir, new Vector3(sx, sy, sz));
        material.SetShaderParameter(ParamCanopySunColor, ToColor(state.SunDiscColor));
        material.SetShaderParameter(ParamCanopyLowSun, state.LowSunFactor);
        material.SetShaderParameter(ParamCanopyNight, nightFactor);
        material.SetShaderParameter(ParamCanopyMoonDir, new Vector3(mx, my, mz));
        material.SetShaderParameter(ParamCanopyMoonIllum, moonIllum);
    }
}
