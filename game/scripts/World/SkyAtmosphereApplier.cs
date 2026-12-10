using Godot;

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

    public static Color ToColor(Rgb c, float a = 1.0f) => new(c.R, c.G, c.B, a);

    public static bool UsesProceduralMiddaySky(SkyAtmosphereState state) =>
        state.LowSunFactor <= 0.001f
        && state.OvercastFactor <= 0.001f
        && state.LightningFlash <= 0.001f;

    public static Material CreateSkyMaterial(SkyAtmosphereState state, bool globe)
    {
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
        if (UsesProceduralMiddaySky(state))
        {
            if (existing is ProceduralSkyMaterial proc)
            {
                Color skyTop = ToColor(state.SkyTopColor);
                Color skyHorizon = ToColor(state.SkyHorizonColor);
                proc.SkyTopColor = skyTop;
                proc.SkyHorizonColor = skyHorizon;
                proc.GroundBottomColor = globe ? skyHorizon : ToColor(state.GroundBottomColor);
                proc.GroundHorizonColor = skyHorizon;
                return proc;
            }

            return CreateSkyMaterial(state, globe);
        }

        if (existing is ShaderMaterial shaderMat)
        {
            ApplyShaderParameters(shaderMat, state, globe);
            return shaderMat;
        }

        return CreateSkyMaterial(state, globe);
    }

    private static void ApplyShaderParameters(
        ShaderMaterial mat,
        SkyAtmosphereState state,
        bool globe)
    {
        Color skyTop = ToColor(state.SkyTopColor);
        Color skyHorizon = ToColor(state.SkyHorizonColor);
        Color groundBottom = globe ? skyHorizon : ToColor(state.GroundBottomColor);
        // Match the sky horizon colour at EYEDIR.y = 0 in both flat and globe modes so the
        // curved-Earth horizon dip (-0.3..-3 deg) never exposes a grey ground-hemisphere skirt
        // or darkens FogAerialPerspective along grazing sea rays.
        Color groundHorizon = skyHorizon;

        mat.SetShaderParameter(ParamSkyTopColor, skyTop);
        mat.SetShaderParameter(ParamSkyHorizonColor, skyHorizon);
        mat.SetShaderParameter(ParamSkySolarHorizonColor, ToColor(state.SkySolarHorizonColor));
        mat.SetShaderParameter(ParamSkyAntiSolarHorizonColor, ToColor(state.SkyAntiSolarHorizonColor));
        mat.SetShaderParameter(ParamSkyCurve, 0.15f);
        mat.SetShaderParameter(ParamGroundBottomColor, groundBottom);
        mat.SetShaderParameter(ParamGroundHorizonColor, groundHorizon);
        mat.SetShaderParameter(ParamGroundCurve, 0.02f);
        mat.SetShaderParameter(ParamSunDiscColor, ToColor(state.SunDiscColor));
        mat.SetShaderParameter(ParamSunAngleMax, Mathf.DegToRad(30.0f));
        mat.SetShaderParameter(ParamSunCurve, 0.12f);
        mat.SetShaderParameter(ParamLowSunWeight, state.LowSunFactor);
        mat.SetShaderParameter(ParamNightWeight, state.NightFactor);
        mat.SetShaderParameter(ParamOvercastWeight, state.OvercastFactor);
        mat.SetShaderParameter(ParamLightningFlash, state.LightningFlash);

        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        (float mx, float my, float mz) = SkyAtmosphereModel.CurrentMoonDirection;
        mat.SetShaderParameter(ParamSunDir, new Vector3(sx, sy, sz));
        mat.SetShaderParameter(ParamMoonDir, new Vector3(mx, my, mz));
        mat.SetShaderParameter(ParamMoonAngularRadius, 0.011f);
        mat.SetShaderParameter(ParamMoonIllumination, SkyAtmosphereModel.CurrentMoonIllumination);
        mat.SetShaderParameter(ParamMoonDiscColor, DefaultMoonDiscColor);
        mat.SetShaderParameter(ParamTimeSec, SkyAtmosphereModel.CurrentSimTimeSec);
        AuroraSkyModel.AuroraSkyParams aurora = AuroraSkyModel.Current;
        ApplyAuroraParameters(mat, in aurora, force: !ReferenceEquals(_lastAuroraMaterial, mat));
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
        bool nightMode = state.SunElevationDegrees < 0.0f;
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
