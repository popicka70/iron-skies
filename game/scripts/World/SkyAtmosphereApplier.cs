using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Godot adapter for <see cref="SkyAtmosphereModel"/>: builds the sky material (preserving
/// <see cref="ProceduralSkyMaterial"/> verbatim at midday &gt;= 24 deg so high-sun renders
/// are bit-identical and switching cleanly to <c>sky_atmosphere.gdshader</c> at low sun),
/// configures the <see cref="DirectionalLight3D"/>, and propagates the live sky/sun colours
/// to canopy glass shaders.
/// </summary>
public static class SkyAtmosphereApplier
{
    public static Color ToColor(Rgb c, float a = 1.0f) => new(c.R, c.G, c.B, a);

    public static Material CreateSkyMaterial(SkyAtmosphereState state, bool globe)
    {
        Color skyTop = ToColor(state.SkyTopColor);
        Color skyHorizon = ToColor(state.SkyHorizonColor);
        Color groundBottom = globe ? skyHorizon : ToColor(state.GroundBottomColor);
        // Match the sky horizon colour at EYEDIR.y = 0 in both flat and globe modes so the
        // curved-Earth horizon dip (-0.3..-3 deg) never exposes a grey ground-hemisphere skirt
        // or darkens FogAerialPerspective along grazing sea rays.
        Color groundHorizon = skyHorizon;

        // At midday (lowSun == 0), keep ProceduralSkyMaterial for the upper sky (EYEDIR.y >= 0
        // is bit-identical, Delta-E = 0.00) with a gentle ground curve so the curved-horizon
        // dip stays seamless while retaining natural underside IBL bounce toward nadir.
        if (state.LowSunFactor <= 0.001f)
        {
            return new ProceduralSkyMaterial
            {
                SkyTopColor = skyTop,
                SkyHorizonColor = skyHorizon,
                GroundBottomColor = groundBottom,
                GroundHorizonColor = groundHorizon,
                GroundCurve = 0.65f,
                SunAngleMax = 30.0f,
                SunCurve = 0.12f,
            };
        }

        var mat = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/sky_atmosphere.gdshader"),
        };
        mat.SetShaderParameter("sky_top_color", skyTop);
        mat.SetShaderParameter("sky_horizon_color", skyHorizon);
        mat.SetShaderParameter("sky_solar_horizon_color", ToColor(state.SkySolarHorizonColor));
        mat.SetShaderParameter("sky_antisolar_horizon_color", ToColor(state.SkyAntiSolarHorizonColor));
        mat.SetShaderParameter("sky_curve", 0.15f);
        mat.SetShaderParameter("ground_bottom_color", groundBottom);
        mat.SetShaderParameter("ground_horizon_color", groundHorizon);
        mat.SetShaderParameter("ground_curve", 0.02f);
        mat.SetShaderParameter("sun_disc_color", ToColor(state.SunDiscColor));
        mat.SetShaderParameter("sun_angle_max", Mathf.DegToRad(30.0f));
        mat.SetShaderParameter("sun_curve", 0.12f);
        mat.SetShaderParameter("low_sun_weight", state.LowSunFactor);
        mat.SetShaderParameter("night_weight", state.NightFactor);
        return mat;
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
