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
    private static readonly bool IsHeadlessDisplay = DisplayServer.GetName() == "headless";

    internal const long UhdHighPixelThreshold = 4_500_000;

    internal static bool IsUhdHighViewport(GraphicsQualityPreset preset, Viewport? viewport) =>
        preset == GraphicsQualityPreset.High && IsUhdViewport(viewport);

    /// <summary>
    /// Spec 0038 (L3): the proposed 4K budget rule for <c>Ultra</c>. Default off: it is applied only
    /// with <c>--uhd-ultra-budget</c> until the owner decides (see the spec's L3 results).
    /// </summary>
    internal static bool IsUhdUltraBudgetViewport(GraphicsQualityPreset preset, Viewport? viewport) =>
        GpuBudgetDiagnostics.UhdUltraBudget && preset == GraphicsQualityPreset.Ultra && IsUhdViewport(viewport);

    /// <summary>True when the 4K budget rule of <paramref name="preset"/> is active.</summary>
    internal static bool IsUhdBudgetViewport(GraphicsQualityPreset preset, Viewport? viewport) =>
        IsUhdHighViewport(preset, viewport) || IsUhdUltraBudgetViewport(preset, viewport);

    /// <summary>The preset's profile with the 4K budget for the current viewport applied.</summary>
    internal static GraphicsQualityProfile ResolveProfile(GraphicsQualityPreset preset, Viewport? viewport)
    {
        GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(preset);
        return IsUhdUltraBudgetViewport(profile.Preset, viewport)
            ? GraphicsQualityModel.UhdUltraBudgetProfile(in profile, GpuBudgetDiagnostics.UhdUltraBudgetMode)
            : profile;
    }

    /// <summary>The preset volumetric clouds render with (the 4K Ultra budget uses a cheaper one).</summary>
    internal static GraphicsQualityPreset CloudQuality(GraphicsQualityPreset preset, Viewport? viewport) =>
        IsUhdUltraBudgetViewport(preset, viewport)
            ? GraphicsQualityModel.CloudQualityPreset(GraphicsQualityModel.UhdUltraBudgetProfile(
                GraphicsQualityModel.ProfileFor(preset), GpuBudgetDiagnostics.UhdUltraBudgetMode))
            : preset;

    private static bool IsUhdViewport(Viewport? viewport)
    {
        if (IsHeadlessDisplay)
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
        GraphicsQualityProfile profile = ResolveProfile(preset, viewport);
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
        structures?.SetGroundPlanQuality(profile.Preset);
        OpticalFinishCompositorEffect.SetGlobalQualityPreset(profile.Preset);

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

        // World meshes/terrain use GIMode.Disabled (Spec 0031), so enabling SDFGI at runtime triggers
        // synchronous Vulkan shader compilation and 6-cascade voxelization stalls for no outdoor gain.
        environment.SdfgiEnabled = false;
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
        // Hand-picked light (gallery, --legacy-light) has no values above 2 and was tuned with a softer curve.
        bool calculated = World.PhysicalAtmosphere.Enabled;
        float white = calculated ? (float)profile.TonemapWhite : 2.0f;
        environment.TonemapWhite = white;
        environment.TonemapAgxWhite = white;
        environment.TonemapAgxContrast = calculated ? (float)profile.TonemapAgxContrast : 1.18f;

        environment.GlowEnabled = profile.GlowEnabled;
        environment.GlowIntensity = (float)profile.GlowIntensity;
        environment.GlowBloom = (float)profile.GlowBloom;
        environment.GlowHdrThreshold = (float)profile.GlowHdrThreshold;
        environment.GlowHdrScale = 1.6f;
        environment.GlowHdrLuminanceCap = 12.0f;
        environment.GlowNormalized = true;
        environment.GlowBlendMode = Godot.Environment.GlowBlendModeEnum.Screen;
        // Soft wide optical halation concentrated on genuine HDR peaks (sun breaks, tracers, flashes)
        // without blooming ordinary clouds or introducing 1-px edge sparkle.
        environment.SetGlowLevel(0, 0.00f);
        environment.SetGlowLevel(1, 0.35f);
        environment.SetGlowLevel(2, 0.80f);
        environment.SetGlowLevel(3, 0.55f);
        environment.SetGlowLevel(4, 0.30f);
        environment.SetGlowLevel(5, 0.12f);
        environment.SetGlowLevel(6, 0.00f);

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
        // The user's anti-aliasing setting (spec 0037); Auto keeps the preset and the 4K High
        // budget rule. TAA and FSR2 state is always written so switching back clears it.
        ResolvedAntiAliasing aa = GraphicsQualityModel.ResolveAntiAliasing(
            in profile, GameSettings.AntiAliasing, uhdHigh);
        viewport.Msaa3D = MapMsaa(aa.MsaaSamples);
        viewport.ScreenSpaceAA = aa.ScreenSpace switch
        {
            GraphicsScreenSpaceAa.Fxaa => Viewport.ScreenSpaceAAEnum.Fxaa,
            GraphicsScreenSpaceAa.Smaa => Viewport.ScreenSpaceAAEnum.Smaa,
            _ => Viewport.ScreenSpaceAAEnum.Disabled,
        };
        viewport.UseTaa = aa.Taa;
        viewport.Scaling3DMode = aa.Fsr2
            ? Viewport.Scaling3DModeEnum.Fsr2
            : Viewport.Scaling3DModeEnum.Bilinear;
        viewport.Scaling3DScale = 1.0f;
        viewport.MeshLodThreshold =
            (float)GraphicsQualityModel.ComputeMeshLodThreshold(profile.TerrainLodScale);
    }

    private static void ApplyDirectionalLight(
        DirectionalLight3D sun,
        in GraphicsQualityProfile profile,
        bool applyShadowDistance)
    {
        sun.ShadowBias = (float)profile.DirectionalShadowSplitBias;
        sun.DirectionalShadowBlendSplits = profile.DirectionalShadowBlendSplits;
        if (!applyShadowDistance)
        {
            return;
        }

        sun.DirectionalShadowMaxDistance = (float)profile.DirectionalShadowMaxDistance;
        double far = profile.DirectionalShadowMaxDistance;
        (double second, double third) = GraphicsQualityModel.ShadowCascades(far);
        sun.DirectionalShadowSplit1 = (float)(GraphicsQualityModel.DefaultFirstShadowCascadeM / far);
        sun.DirectionalShadowSplit2 = (float)(second / far);
        sun.DirectionalShadowSplit3 = (float)(third / far);
    }

    /// <summary>Fits the sharpest shadow cascade to the aircraft in view. Call after the camera moved.</summary>
    internal static void FitFirstShadowCascade(
        DirectionalLight3D? sun, DirectionalLight3D? moon, bool inCockpit, float cameraDistanceM, double wingSpanM)
    {
        bool trueInteriorView = inCockpit && cameraDistanceM <= (float)Math.Max(4.5, 0.65 * wingSpanM);
        OpticalFinishCompositorEffect.UpdateCameraInterior(trueInteriorView);

        double end = GraphicsQualityModel.FirstShadowCascade(inCockpit, cameraDistanceM, wingSpanM);
        if (GpuBudgetDiagnostics.ShadowSplits.Length > 0)
        {
            return;
        }

        Fit(sun, end);
        Fit(moon, end);

        static void Fit(DirectionalLight3D? light, double end)
        {
            if (light is not { Visible: true })
            {
                return;
            }

            float split = (float)(end / light.DirectionalShadowMaxDistance);
            if (MathF.Abs(light.DirectionalShadowSplit1 - split) > 1e-6f)
            {
                light.DirectionalShadowSplit1 = split;
            }
        }
    }

    private static void ApplyRenderingServerQuality(in GraphicsQualityProfile profile, bool uhdHigh)
    {
        RenderingServer.DirectionalShadowAtlasSetSize(
            Math.Min(profile.DirectionalShadowResolution, 4096),
            is16Bits: true);
        RenderingServer.DirectionalSoftShadowFilterSetQuality(
            uhdHigh
                ? RenderingServer.ShadowQuality.SoftMedium
                : MapShadowFilterQuality(profile.DirectionalShadowFilterQuality));
        RenderingServer.EnvironmentSetSsaoQuality(
            MapSsaoQuality(profile.SsaoQuality),
            halfSize: profile.SsaoHalfSize,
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

        // Skip runtime SDFGI tuning to match environment.SdfgiEnabled = false above.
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
