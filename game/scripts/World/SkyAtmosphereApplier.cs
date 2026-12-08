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

    private static Shader? _skyShader;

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
    }

    public static void PublishCurrent(SkyAtmosphereState state, Vector3 sunDirection)
    {
        Vector3 dir = sunDirection.Normalized();
        SkyAtmosphereModel.Current = state;
        SkyAtmosphereModel.CurrentSunDirection = (dir.X, dir.Y, dir.Z);
    }

    public static void ResetToMidday()
    {
        SkyAtmosphereModel.Current = SkyAtmosphereModel.Evaluate(SkyAtmosphereModel.DefaultMiddayElevationDeg);
        SkyAtmosphereModel.CurrentSunDirection = (-0.426f, 0.669f, 0.609f);
    }

    /// <summary>
    /// Binds the current scene atmosphere uniforms to a <c>spitfire_canopy_glass.gdshader</c>
    /// material so curved Perspex reflections pick up the low-sun golden/dawn horizon and
    /// solar glint while remaining bit-identical at midday.
    /// </summary>
    public static void ApplyToCanopyMaterial(ShaderMaterial material)
    {
        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        material.SetShaderParameter("env_sky_zenith", ToColor(state.SkyTopColor));
        material.SetShaderParameter("env_sky_horizon", ToColor(state.SkyHorizonColor));
        material.SetShaderParameter("env_solar_horizon", ToColor(state.SkySolarHorizonColor));
        material.SetShaderParameter("env_ground_col", ToColor(state.GroundBottomColor));
        material.SetShaderParameter("env_sun_dir", new Vector3(sx, sy, sz));
        material.SetShaderParameter("env_sun_color", ToColor(state.SunDiscColor));
        material.SetShaderParameter("env_low_sun", state.LowSunFactor);
    }
}
