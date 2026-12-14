using System;
using System.Globalization;
using Godot;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Spec 0038: what the Spitfire rear-view mirror SubViewport (192x64, sharing the world)
/// renders. A full-world re-render cost 3.2 ms of GPU on Ultra over London - more than the
/// mirror can show - because every re-render paid the main view's full-size fixed passes and
/// geometry. The mirror therefore draws:
/// <list type="bullet">
/// <item>a lite copy of the world environment (no SSAO, SSIL, volumetric fog, SDFGI or SSR) and
/// an empty compositor (the volumetric-cloud effect skips viewports this small anyway), kept
/// in sync with the world environment's look on every re-render;</item>
/// <item>an unshadowed copy of the sun instead of the shadowed sun, so the mirror camera
/// triggers no directional shadow-cascade render (the shadowed sun moves to
/// <see cref="SunLayer"/>, which every other camera still draws);</item>
/// <item>no streamed structures (<see cref="StructureStreamer.VisualLayer"/>): at 192x64 a
/// building 2 km behind is one or two pixels, yet the city's instanced cells and merged
/// blocks were 1.7 ms of the mirror's GPU time. Landmarks, terrain, forests, water, sky and
/// aircraft stay.</item>
/// </list>
/// Diagnostic flag <c>--mirror-exp a,b,...</c> (off by default) for A/B measurement:
/// <c>legacy</c> (the full-world mirror), <c>full-env</c>, <c>shadow</c>, <c>structures</c>
/// (undo one saving), <c>every</c> (re-render every visible frame), <c>gpu</c> (log the
/// mirror viewport's measured render time at exit), <c>far=&lt;m&gt;</c>, <c>lod=&lt;px&gt;</c>.
/// </summary>
internal sealed class RearViewMirrorRig
{
    /// <summary>User layer 19: the shadowed sun, drawn by every camera except the mirror's.</summary>
    internal const uint SunLayer = 1u << 18;
    /// <summary>Engine-reserved layer 21: the mirror's unshadowed sun; no default camera draws it.</summary>
    internal const uint MirrorSunLayer = 1u << 20;

    internal readonly record struct Options(
        bool LiteEnvironment, bool UnshadowedSun, bool ExcludeStructures,
        bool Every, bool GpuStats, float Far, float Lod)
    {
        internal static readonly Options Default = new(true, true, true, false, false, 0.0f, 0.0f);
    }

    internal static readonly Options Current = Parse(OS.GetCmdlineUserArgs());

    private readonly SubViewport _viewport;
    private readonly Camera3D _camera;
    private readonly Rid _viewportRid;
    private bool _resolved;
    private Godot.Environment? _sourceEnv;
    private Godot.Environment? _liteEnv;
    private DirectionalLight3D? _sun;
    private DirectionalLight3D? _mirrorSun;
    private int _renders;
    private int _timedFrames;
    private double _gpuSum;
    private double _gpuMax;
    private double _cpuSum;
    private double _cpuMax;

    internal RearViewMirrorRig(SubViewport viewport, Camera3D camera)
    {
        _viewport = viewport;
        _camera = camera;
        _viewportRid = viewport.GetViewportRid();
        Options o = Current;
        if (o.ExcludeStructures)
        {
            camera.CullMask &= ~StructureStreamer.VisualLayer;
        }
        if (o.LiteEnvironment)
        {
            // An empty compositor replaces the world's for this camera: no effect callbacks.
            camera.Compositor = new Compositor();
        }
        if (o.Far > 0.0f)
        {
            camera.Far = o.Far;
        }
        if (o.Lod > 0.0f)
        {
            viewport.MeshLodThreshold = o.Lod;
        }
        if (o.GpuStats)
        {
            RenderingServer.ViewportSetMeasureRenderTime(_viewportRid, true);
        }
    }

    /// <summary>Called right before each requested mirror render.</summary>
    internal void PrepareRender()
    {
        _renders++;
        if (!_resolved || (_sun is not null && !GodotObject.IsInstanceValid(_sun))
            || (_mirrorSun is not null && !GodotObject.IsInstanceValid(_mirrorSun))
            || (Current.LiteEnvironment && !ReferenceEquals(_camera.GetWorld3D()?.Environment, _sourceEnv)))
        {
            _resolved = true;
            Resolve();
        }
        if (_mirrorSun is not null && _sun is not null)
        {
            SyncSun(_sun, _mirrorSun);
        }
        if (_liteEnv is not null && _sourceEnv is not null)
        {
            SyncEnvironment(_sourceEnv, _liteEnv);
        }
    }

    /// <summary>Samples the mirror viewport's measured render time (<c>--mirror-exp gpu</c> only).</summary>
    internal void SampleTiming()
    {
        if (!Current.GpuStats)
        {
            return;
        }
        double gpu = RenderingServer.ViewportGetMeasuredRenderTimeGpu(_viewportRid);
        double cpu = RenderingServer.ViewportGetMeasuredRenderTimeCpu(_viewportRid);
        if (gpu > 0.0 || cpu > 0.0)
        {
            _timedFrames++;
            _gpuSum += gpu;
            _cpuSum += cpu;
            _gpuMax = Math.Max(_gpuMax, gpu);
            _cpuMax = Math.Max(_cpuMax, cpu);
        }
    }

    internal void Report()
    {
        if (Current == Options.Default)
        {
            return;
        }
        double n = Math.Max(1, _timedFrames);
        GD.Print(string.Format(CultureInfo.InvariantCulture,
            "[mirror-exp] {0} renders={1} timed-frames={2} gpu mean/max={3:F3}/{4:F3} ms cpu mean/max={5:F3}/{6:F3} ms",
            Current, _renders, _timedFrames, _gpuSum / n, _gpuMax, _cpuSum / n, _cpuMax));
    }

    private void Resolve()
    {
        Options o = Current;
        _sourceEnv = null;
        _liteEnv = null;
        if (o.LiteEnvironment && _camera.GetWorld3D()?.Environment is Godot.Environment source)
        {
            _sourceEnv = source;
            _liteEnv = (Godot.Environment)source.Duplicate();
            _liteEnv.SsaoEnabled = false;
            _liteEnv.SsilEnabled = false;
            _liteEnv.VolumetricFogEnabled = false;
            _liteEnv.SdfgiEnabled = false;
            _liteEnv.SsrEnabled = false;
            _camera.Environment = _liteEnv;
        }
        else
        {
            _camera.Environment = null;
        }

        if (_mirrorSun is not null && GodotObject.IsInstanceValid(_mirrorSun))
        {
            _mirrorSun.QueueFree();
        }
        _sun = null;
        _mirrorSun = null;
        if (o.UnshadowedSun && FindShadowedSun(_viewport) is DirectionalLight3D sun && sun.GetParent() is Node parent)
        {
            _sun = sun;
            sun.Layers = SunLayer;
            _mirrorSun = new DirectionalLight3D
            {
                Name = "RearViewMirrorSun",
                ShadowEnabled = false,
                Layers = MirrorSunLayer,
            };
            parent.AddChild(_mirrorSun);
            _camera.CullMask = (_camera.CullMask & ~SunLayer) | MirrorSunLayer;
        }
    }

    /// <summary>The scene's shadow-casting directional light (Main and MultiplayerMain add the sun at the scene root).</summary>
    private static DirectionalLight3D? FindShadowedSun(Node from)
    {
        if (from.GetTree()?.CurrentScene is not Node scene)
        {
            return null;
        }
        int count = scene.GetChildCount();
        for (int i = 0; i < count; i++)
        {
            if (scene.GetChild(i) is DirectionalLight3D light && light.ShadowEnabled)
            {
                return light;
            }
        }
        return null;
    }

    /// <summary>
    /// Copies everything the mirror's lighting and sky read from the sun. The values must equal
    /// the sun's exactly: the sky shader reads LIGHT0, and Godot re-bakes the sky radiance
    /// whenever the directional-light data differs between two renders.
    /// </summary>
    private static void SyncSun(DirectionalLight3D sun, DirectionalLight3D copy)
    {
        copy.Visible = sun.Visible;
        copy.GlobalTransform = sun.GlobalTransform;
        copy.LightColor = sun.LightColor;
        copy.LightEnergy = sun.LightEnergy;
        copy.LightIndirectEnergy = sun.LightIndirectEnergy;
        copy.LightVolumetricFogEnergy = sun.LightVolumetricFogEnergy;
        copy.LightSpecular = sun.LightSpecular;
        copy.LightAngularDistance = sun.LightAngularDistance;
        copy.LightTemperature = sun.LightTemperature;
        copy.SkyMode = sun.SkyMode;
        copy.LightCullMask = sun.LightCullMask;
    }

    /// <summary>Copies the world environment's look (the properties the game changes at run time).</summary>
    private static void SyncEnvironment(Godot.Environment s, Godot.Environment d)
    {
        if (d.BackgroundMode != s.BackgroundMode) d.BackgroundMode = s.BackgroundMode;
        if (d.BackgroundColor != s.BackgroundColor) d.BackgroundColor = s.BackgroundColor;
        if (d.BackgroundEnergyMultiplier != s.BackgroundEnergyMultiplier) d.BackgroundEnergyMultiplier = s.BackgroundEnergyMultiplier;
        if (!ReferenceEquals(d.Sky, s.Sky)) d.Sky = s.Sky;
        if (d.SkyRotation != s.SkyRotation) d.SkyRotation = s.SkyRotation;
        if (d.AmbientLightSource != s.AmbientLightSource) d.AmbientLightSource = s.AmbientLightSource;
        if (d.AmbientLightColor != s.AmbientLightColor) d.AmbientLightColor = s.AmbientLightColor;
        if (d.AmbientLightSkyContribution != s.AmbientLightSkyContribution) d.AmbientLightSkyContribution = s.AmbientLightSkyContribution;
        if (d.AmbientLightEnergy != s.AmbientLightEnergy) d.AmbientLightEnergy = s.AmbientLightEnergy;
        if (d.ReflectedLightSource != s.ReflectedLightSource) d.ReflectedLightSource = s.ReflectedLightSource;
        if (d.TonemapMode != s.TonemapMode) d.TonemapMode = s.TonemapMode;
        if (d.TonemapExposure != s.TonemapExposure) d.TonemapExposure = s.TonemapExposure;
        if (d.TonemapWhite != s.TonemapWhite) d.TonemapWhite = s.TonemapWhite;
        if (d.TonemapAgxWhite != s.TonemapAgxWhite) d.TonemapAgxWhite = s.TonemapAgxWhite;
        if (d.TonemapAgxContrast != s.TonemapAgxContrast) d.TonemapAgxContrast = s.TonemapAgxContrast;
        if (d.FogEnabled != s.FogEnabled) d.FogEnabled = s.FogEnabled;
        if (d.FogMode != s.FogMode) d.FogMode = s.FogMode;
        if (d.FogLightColor != s.FogLightColor) d.FogLightColor = s.FogLightColor;
        if (d.FogLightEnergy != s.FogLightEnergy) d.FogLightEnergy = s.FogLightEnergy;
        if (d.FogSunScatter != s.FogSunScatter) d.FogSunScatter = s.FogSunScatter;
        if (d.FogDensity != s.FogDensity) d.FogDensity = s.FogDensity;
        if (d.FogAerialPerspective != s.FogAerialPerspective) d.FogAerialPerspective = s.FogAerialPerspective;
        if (d.FogSkyAffect != s.FogSkyAffect) d.FogSkyAffect = s.FogSkyAffect;
        if (d.FogHeight != s.FogHeight) d.FogHeight = s.FogHeight;
        if (d.FogHeightDensity != s.FogHeightDensity) d.FogHeightDensity = s.FogHeightDensity;
        if (d.FogDepthCurve != s.FogDepthCurve) d.FogDepthCurve = s.FogDepthCurve;
        if (d.FogDepthBegin != s.FogDepthBegin) d.FogDepthBegin = s.FogDepthBegin;
        if (d.FogDepthEnd != s.FogDepthEnd) d.FogDepthEnd = s.FogDepthEnd;
        if (d.GlowEnabled != s.GlowEnabled) d.GlowEnabled = s.GlowEnabled;
        if (d.GlowIntensity != s.GlowIntensity) d.GlowIntensity = s.GlowIntensity;
        if (d.GlowBloom != s.GlowBloom) d.GlowBloom = s.GlowBloom;
        if (d.GlowHdrThreshold != s.GlowHdrThreshold) d.GlowHdrThreshold = s.GlowHdrThreshold;
        if (d.GlowBlendMode != s.GlowBlendMode) d.GlowBlendMode = s.GlowBlendMode;
        if (d.AdjustmentEnabled != s.AdjustmentEnabled) d.AdjustmentEnabled = s.AdjustmentEnabled;
        if (d.AdjustmentBrightness != s.AdjustmentBrightness) d.AdjustmentBrightness = s.AdjustmentBrightness;
        if (d.AdjustmentContrast != s.AdjustmentContrast) d.AdjustmentContrast = s.AdjustmentContrast;
        if (d.AdjustmentSaturation != s.AdjustmentSaturation) d.AdjustmentSaturation = s.AdjustmentSaturation;
    }

    private static Options Parse(string[] args)
    {
        int i = Array.IndexOf(args, "--mirror-exp");
        if (i < 0 || i + 1 >= args.Length)
        {
            return Options.Default;
        }
        Options o = Options.Default;
        foreach (string raw in args[i + 1].Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            if (raw == "legacy") o = o with { LiteEnvironment = false, UnshadowedSun = false, ExcludeStructures = false };
            else if (raw == "full-env") o = o with { LiteEnvironment = false };
            else if (raw == "shadow") o = o with { UnshadowedSun = false };
            else if (raw == "structures") o = o with { ExcludeStructures = false };
            else if (raw == "every") o = o with { Every = true };
            else if (raw == "gpu") o = o with { GpuStats = true };
            else if (raw.StartsWith("far=", StringComparison.Ordinal)
                && float.TryParse(raw.AsSpan(4), NumberStyles.Float, CultureInfo.InvariantCulture, out float f)) o = o with { Far = f };
            else if (raw.StartsWith("lod=", StringComparison.Ordinal)
                && float.TryParse(raw.AsSpan(4), NumberStyles.Float, CultureInfo.InvariantCulture, out float l)) o = o with { Lod = l };
            else GD.PushWarning($"--mirror-exp: unknown option '{raw}'");
        }
        return o;
    }
}
