using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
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
    internal const long UhdHighPixelThreshold = 4_500_000;

    internal static bool IsUhdHighViewport(GraphicsQualityPreset preset, Viewport? viewport)
    {
        if (preset != GraphicsQualityPreset.High || DisplayServer.GetName() == "headless")
        {
            return false;
        }

        long pixels = 0;
        if (viewport is not null)
        {
            Vector2 size = viewport.GetVisibleRect().Size;
            long vpPixels = (long)Math.Round(size.X) * (long)Math.Round(size.Y);
            if (vpPixels > pixels)
            {
                pixels = vpPixels;
            }
        }

        Vector2I winSize = DisplayServer.WindowGetSize();
        long winPixels = (long)winSize.X * (long)winSize.Y;
        if (winPixels > pixels)
        {
            pixels = winPixels;
        }

        return pixels >= UhdHighPixelThreshold;
    }

    public static GraphicsQualityProfile Apply(
        Godot.Environment? environment,
        Viewport? viewport,
        DirectionalLight3D? sun,
        GraphicsQualityPreset preset,
        ForestStreamer? forests = null,
        Cloudscape? clouds = null,
        bool applyShadowDistance = true,
        bool applyVolumetricAndSdfgi = true,
        DirectionalLight3D? moon = null,
        VolumetricAtmosphereState? volumetric = null,
        StructureStreamer? structures = null)
    {
        GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(preset);
        bool uhdHigh = IsUhdHighViewport(profile.Preset, viewport);

        if (environment is not null)
        {
            ApplyEnvironment(environment, in profile, applyVolumetricAndSdfgi, volumetric, uhdHigh);
        }

        if (viewport is not null)
        {
            ApplyViewport(viewport, in profile, uhdHigh);
        }

        if (sun is not null)
        {
            ApplyDirectionalLight(sun, in profile, applyShadowDistance);
        }

        if (moon is not null)
        {
            ApplyDirectionalLight(moon, in profile, applyShadowDistance);
        }

        if (DisplayServer.GetName() != "headless")
        {
            ApplyRenderingServerQuality(in profile, uhdHigh);
        }

        forests?.SetQualityDetailScale(
            profile.VegetationDetailScale,
            allowShadows: profile.Preset >= GraphicsQualityPreset.High);
        clouds?.SetQualityDetailScale(profile.CloudDetailScale);
        structures?.SetQualityDetailScale(
            profile.StructureDetailScale,
            allowShadows: profile.Preset >= GraphicsQualityPreset.Medium);

        return profile;
    }

    public static void ApplyVolumetricAndSdfgi(
        Godot.Environment environment,
        in GraphicsQualityProfile profile,
        in VolumetricAtmosphereState volumetric)
    {
        bool fogOn = profile.VolumetricFogEnabled && volumetric.VolumetricFogEnabled;
        environment.VolumetricFogEnabled = fogOn;
        if (fogOn)
        {
            environment.VolumetricFogDensity = (float)volumetric.VolumetricFogDensity;
            environment.VolumetricFogAlbedo = new Color(
                (float)volumetric.VolumetricFogAlbedoR,
                (float)volumetric.VolumetricFogAlbedoG,
                (float)volumetric.VolumetricFogAlbedoB);
            environment.VolumetricFogAnisotropy = (float)volumetric.VolumetricFogAnisotropy;
            environment.VolumetricFogLength =
                (float)(volumetric.VolumetricFogLengthMeters * profile.VolumetricFogLengthScale);
            environment.VolumetricFogSkyAffect = (float)volumetric.VolumetricFogSkyAffect;
            environment.VolumetricFogEmission = new Color(
                (float)volumetric.VolumetricFogEmissionR,
                (float)volumetric.VolumetricFogEmissionG,
                (float)volumetric.VolumetricFogEmissionB);
            environment.VolumetricFogEmissionEnergy = (float)volumetric.VolumetricFogEmissionEnergy;
            environment.VolumetricFogGIInject = (float)volumetric.VolumetricFogGiInject;
            environment.VolumetricFogAmbientInject = (float)volumetric.VolumetricFogAmbientInject;
            environment.VolumetricFogDetailSpread = (float)volumetric.VolumetricFogDetailSpread;
            environment.VolumetricFogTemporalReprojectionEnabled = true;
            environment.VolumetricFogTemporalReprojectionAmount = 0.85f;
        }

        bool sdfgiOn = profile.SdfgiEnabled && volumetric.SdfgiEnabled;
        environment.SdfgiEnabled = sdfgiOn;
        if (sdfgiOn)
        {
            float minCell = (float)profile.SdfgiMinCellSize;
            float cascade0 = minCell * 64.0f;
            float maxDist = cascade0 * Mathf.Pow(2.0f, Math.Max(0, profile.SdfgiCascades - 1));
            environment.SdfgiCascades = profile.SdfgiCascades;
            environment.SdfgiMinCellSize = minCell;
            environment.SdfgiCascade0Distance = cascade0;
            environment.SdfgiMaxDistance = maxDist;
            environment.SdfgiBounceFeedback = (float)(volumetric.SdfgiBounceFeedback > 0.0
                ? volumetric.SdfgiBounceFeedback
                : profile.SdfgiBounceFeedback);
            environment.SdfgiEnergy = (float)(volumetric.SdfgiEnergy > 0.0
                ? volumetric.SdfgiEnergy
                : profile.SdfgiEnergy);
            environment.SdfgiUseOcclusion = true;
            environment.SdfgiReadSkyLight = true;
            environment.SdfgiYScale = Godot.Environment.SdfgiyScale.Scale100Percent;
        }
    }

    private static void ApplyEnvironment(
        Godot.Environment environment,
        in GraphicsQualityProfile profile,
        bool applyVolumetricAndSdfgi,
        VolumetricAtmosphereState? volumetric,
        bool uhdHigh)
    {
        // Post-processing only: never modify BackgroundMode, Sky, AmbientLight*, or depth Fog*.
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

        environment.SsaoEnabled = profile.SsaoEnabled && !uhdHigh;
        environment.SsaoIntensity = (float)profile.SsaoIntensity;
        environment.SsaoRadius = (float)profile.SsaoRadius;

        environment.SsilEnabled = profile.SsilEnabled;
        environment.SsilIntensity = (float)profile.SsilIntensity;

        if (applyVolumetricAndSdfgi)
        {
            VolumetricAtmosphereState state = volumetric ?? VolumetricAtmosphereModel.Compute(
                SkyAtmosphereModel.Current.SunElevationDegrees,
                RegionalWeatherMap.DefaultClearVisibilityKm,
                2500.0,
                SkyAtmosphereModel.Current.OvercastFactor,
                0.0,
                profile.VolumetricFogEnabled,
                profile.SdfgiEnabled);
            ApplyVolumetricAndSdfgi(environment, in profile, in state);
        }
        else
        {
            environment.VolumetricFogEnabled = false;
            environment.SdfgiEnabled = false;
        }
    }

    private static void ApplyViewport(Viewport viewport, in GraphicsQualityProfile profile, bool uhdHigh)
    {
        if (uhdHigh)
        {
            viewport.Msaa3D = Viewport.Msaa.Disabled;
            viewport.ScreenSpaceAA = Viewport.ScreenSpaceAAEnum.Fxaa;
        }
        else
        {
            viewport.Msaa3D = MapMsaa(profile.MsaaSamples);
            viewport.ScreenSpaceAA = profile.FxaaEnabled
                ? Viewport.ScreenSpaceAAEnum.Fxaa
                : Viewport.ScreenSpaceAAEnum.Disabled;
        }
        viewport.MeshLodThreshold =
            (float)GraphicsQualityModel.ComputeMeshLodThreshold(profile.TerrainLodScale);
    }

    private static void ApplyDirectionalLight(
        DirectionalLight3D sun,
        in GraphicsQualityProfile profile,
        bool applyShadowDistance)
    {
        sun.ShadowBias = (float)profile.DirectionalShadowSplitBias;
        sun.DirectionalShadowBlendSplits = profile.Preset >= GraphicsQualityPreset.Ultra;
        if (applyShadowDistance)
        {
            sun.DirectionalShadowMaxDistance = (float)profile.DirectionalShadowMaxDistance;
        }
    }

    private static void ApplyRenderingServerQuality(in GraphicsQualityProfile profile, bool uhdHigh)
    {
        RenderingServer.DirectionalShadowAtlasSetSize(
            profile.DirectionalShadowResolution,
            is16Bits: true);
        RenderingServer.DirectionalSoftShadowFilterSetQuality(
            uhdHigh
                ? RenderingServer.ShadowQuality.SoftMedium
                : MapShadowFilterQuality(profile.DirectionalShadowFilterQuality));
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

        if (profile.VolumetricFogEnabled)
        {
            int size = profile.VolumetricFogDetail >= 2 ? 96 : 64;
            int depth = profile.VolumetricFogDetail >= 2 ? 96 : 64;
            RenderingServer.EnvironmentSetVolumetricFogVolumeSize(size, depth);
            RenderingServer.EnvironmentSetVolumetricFogFilterActive(true);
        }

        if (profile.SdfgiEnabled)
        {
            RenderingServer.EnvironmentSetSdfgiRayCount(
                profile.SdfgiCascades >= 6
                    ? RenderingServer.EnvironmentSdfgiRayCount.Count16
                    : RenderingServer.EnvironmentSdfgiRayCount.Count8);
            RenderingServer.EnvironmentSetSdfgiFramesToConverge(
                RenderingServer.EnvironmentSdfgiFramesToConverge.In10Frames);
            RenderingServer.EnvironmentSetSdfgiFramesToUpdateLight(
                RenderingServer.EnvironmentSdfgiFramesToUpdateLight.In4Frames);
        }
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
