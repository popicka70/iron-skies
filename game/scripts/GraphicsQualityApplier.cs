using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Translates an engine-free <see cref="GraphicsQualityProfile"/> into Godot post-processing,
/// anti-aliasing, directional shadow, and visual detail settings without disturbing sky/weather
/// atmosphere or fog/horizon curves owned by <c>WeatherVisualController</c> and
/// <c>ViewRangeController</c>.
/// </summary>
internal static class GraphicsQualityApplier
{
    public static GraphicsQualityProfile Apply(
        Godot.Environment? environment,
        Viewport? viewport,
        DirectionalLight3D? sun,
        GraphicsQualityPreset preset,
        ForestStreamer? forests = null,
        Cloudscape? clouds = null,
        bool applyShadowDistance = true)
    {
        GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(preset);

        if (environment is not null)
        {
            ApplyEnvironment(environment, in profile);
        }

        if (viewport is not null)
        {
            ApplyViewport(viewport, in profile);
        }

        if (sun is not null)
        {
            ApplyDirectionalLight(sun, in profile, applyShadowDistance);
        }

        if (DisplayServer.GetName() != "headless")
        {
            ApplyRenderingServerQuality(in profile);
        }

        forests?.SetQualityDetailScale(
            profile.VegetationDetailScale,
            allowShadows: profile.Preset >= GraphicsQualityPreset.High);
        clouds?.SetQualityDetailScale(profile.CloudDetailScale);

        return profile;
    }

    private static void ApplyEnvironment(
        Godot.Environment environment,
        in GraphicsQualityProfile profile)
    {
        // Post-processing only: never modify BackgroundMode, Sky, AmbientLight*, or Fog*.
        environment.TonemapMode = MapTonemap(profile.Tonemap);
        environment.TonemapExposure = (float)profile.TonemapExposure;
        environment.TonemapWhite = (float)profile.TonemapWhite;
        environment.TonemapAgxWhite = (float)profile.TonemapWhite;
        environment.TonemapAgxContrast = (float)profile.TonemapAgxContrast;

        environment.GlowEnabled = profile.GlowEnabled;
        environment.GlowIntensity = (float)profile.GlowIntensity;
        environment.GlowBloom = (float)profile.GlowBloom;
        environment.GlowHdrThreshold = (float)profile.GlowHdrThreshold;
        environment.GlowBlendMode = Godot.Environment.GlowBlendModeEnum.Softlight;

        environment.SsaoEnabled = profile.SsaoEnabled;
        environment.SsaoIntensity = (float)profile.SsaoIntensity;
        environment.SsaoRadius = (float)profile.SsaoRadius;

        environment.SsilEnabled = profile.SsilEnabled;
        environment.SsilIntensity = (float)profile.SsilIntensity;
    }

    private static void ApplyViewport(Viewport viewport, in GraphicsQualityProfile profile)
    {
        viewport.Msaa3D = MapMsaa(profile.MsaaSamples);
        viewport.ScreenSpaceAA = profile.FxaaEnabled
            ? Viewport.ScreenSpaceAAEnum.Fxaa
            : Viewport.ScreenSpaceAAEnum.Disabled;
        viewport.MeshLodThreshold =
            (float)GraphicsQualityModel.ComputeMeshLodThreshold(profile.TerrainLodScale);
    }

    private static void ApplyDirectionalLight(
        DirectionalLight3D sun,
        in GraphicsQualityProfile profile,
        bool applyShadowDistance)
    {
        sun.ShadowBias = (float)profile.DirectionalShadowSplitBias;
        sun.DirectionalShadowBlendSplits = profile.Preset >= GraphicsQualityPreset.High;
        if (applyShadowDistance)
        {
            sun.DirectionalShadowMaxDistance = (float)profile.DirectionalShadowMaxDistance;
        }
    }

    private static void ApplyRenderingServerQuality(in GraphicsQualityProfile profile)
    {
        RenderingServer.DirectionalShadowAtlasSetSize(
            profile.DirectionalShadowResolution,
            is16Bits: true);
        RenderingServer.DirectionalSoftShadowFilterSetQuality(
            MapShadowFilterQuality(profile.DirectionalShadowFilterQuality));
        RenderingServer.EnvironmentSetSsaoQuality(
            MapSsaoQuality(profile.SsaoQuality),
            halfSize: profile.Preset < GraphicsQualityPreset.Ultra,
            adaptiveTarget: 0.5f,
            blurPasses: 2,
            fadeOutFrom: 50.0f,
            fadeOutTo: 300.0f);
        RenderingServer.EnvironmentSetSsilQuality(
            profile.Preset >= GraphicsQualityPreset.Ultra
                ? RenderingServer.EnvironmentSsilQuality.Medium
                : RenderingServer.EnvironmentSsilQuality.Low,
            halfSize: true,
            adaptiveTarget: 0.5f,
            blurPasses: 4,
            fadeOutFrom: 50.0f,
            fadeOutTo: 300.0f);
    }

    private static Godot.Environment.ToneMapper MapTonemap(GraphicsTonemapMode mode) => mode switch
    {
        GraphicsTonemapMode.Linear => Godot.Environment.ToneMapper.Linear,
        GraphicsTonemapMode.Reinhardt => Godot.Environment.ToneMapper.Reinhardt,
        GraphicsTonemapMode.Filmic => Godot.Environment.ToneMapper.Filmic,
        GraphicsTonemapMode.Agx => Godot.Environment.ToneMapper.Agx,
        _ => Godot.Environment.ToneMapper.Aces,
    };

    private static Viewport.Msaa MapMsaa(int samples) => samples switch
    {
        2 => Viewport.Msaa.Msaa2X,
        4 => Viewport.Msaa.Msaa4X,
        8 => Viewport.Msaa.Msaa8X,
        _ => Viewport.Msaa.Disabled,
    };

    private static RenderingServer.ShadowQuality MapShadowFilterQuality(int quality) => quality switch
    {
        0 => RenderingServer.ShadowQuality.Hard,
        1 => RenderingServer.ShadowQuality.SoftVeryLow,
        2 => RenderingServer.ShadowQuality.SoftLow,
        3 => RenderingServer.ShadowQuality.SoftMedium,
        4 => RenderingServer.ShadowQuality.SoftHigh,
        _ => RenderingServer.ShadowQuality.SoftUltra,
    };

    private static RenderingServer.EnvironmentSsaoQuality MapSsaoQuality(int quality) => quality switch
    {
        0 => RenderingServer.EnvironmentSsaoQuality.VeryLow,
        1 => RenderingServer.EnvironmentSsaoQuality.Low,
        2 => RenderingServer.EnvironmentSsaoQuality.Medium,
        3 => RenderingServer.EnvironmentSsaoQuality.High,
        _ => RenderingServer.EnvironmentSsaoQuality.Ultra,
    };
}
