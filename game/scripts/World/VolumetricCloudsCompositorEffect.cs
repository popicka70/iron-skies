using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Thread-safe per-frame state snapshot passed from the simulation/visual controller on the
/// main thread into <see cref="VolumetricCloudsCompositorEffect._RenderCallback"/>.
/// </summary>
internal struct VolumetricCloudFrameState
{
    public bool Enabled;
    public GraphicsQualityPreset Quality;
    public SkyAtmosphereState Atmosphere;
    public CloudLightingModel.NightCloudLightingParams NightLighting;
    public Vector3 SunDirection;
    public double SimTimeSec;
    public double WindSpeedMs;
    public double WindDirectionDeg;
    public double SnowBias;
    public double OuterRangeMeters;
    public float FogBeginMeters;
    public float FogEndMeters;
    public float FogDensity;
    public float FogAerialPerspective;

    public double RenderOriginEastM;
    public double RenderOriginNorthM;
    public long RenderOriginEpoch;
    public bool HasGlobeFrame;
    public GlobeGeodesy.Frame GlobeFrame;
    public double CameraAltitudeMslM;
    public double CamAbsEastM;
    public double CamAbsNorthM;

    public bool WeatherFieldDirty;
    public bool HasActiveClouds;
    public float MaxCloudCoverage;
    public double WeatherFieldCenterEastM;
    public double WeatherFieldCenterNorthM;
    public float GlobalMinBaseMslM;
    public float GlobalMaxTopMslM;
    public bool ForceHistoryReset;
}

/// <summary>
/// Per-frame GPU 2D cloud shadow map shader binding shared across terrain, sea, rivers,
/// airfields, structures, and forests (Spec 0028 Phase 3). Value type, zero allocations.
/// </summary>
public readonly record struct VolumetricCloudShadowBinding(
    bool Enabled,
    Texture2D? Texture,
    Vector2 CenterRelEn,
    float ExtentMeters,
    float Strength)
{
    private static readonly StringName ParamTex = new("cloud_shadow_tex");
    private static readonly StringName ParamEnabled = new("cloud_shadow_map_enabled");
    private static readonly StringName ParamCenter = new("cloud_shadow_map_center");
    private static readonly StringName ParamExtent = new("cloud_shadow_map_extent_m");
    private static readonly StringName ParamStrength = new("cloud_shadow_map_strength");

    public bool IsEffectivelyEqual(in VolumetricCloudShadowBinding other)
    {
        if (Enabled != other.Enabled)
        {
            return false;
        }

        if (!Enabled)
        {
            return true;
        }

        return ReferenceEquals(Texture, other.Texture)
            && MathF.Abs(CenterRelEn.X - other.CenterRelEn.X) < 0.25f
            && MathF.Abs(CenterRelEn.Y - other.CenterRelEn.Y) < 0.25f
            && MathF.Abs(ExtentMeters - other.ExtentMeters) < 1.0f
            && MathF.Abs(Strength - other.Strength) < 1e-4f;
    }

    public void ApplyTo(ShaderMaterial? material)
    {
        if (material is null)
        {
            return;
        }

        if (!Enabled || Texture is null)
        {
            material.SetShaderParameter(ParamEnabled, 0.0f);
            material.SetShaderParameter(ParamStrength, 0.0f);
            return;
        }

        material.SetShaderParameter(ParamTex, Texture);
        material.SetShaderParameter(ParamEnabled, 1.0f);
        material.SetShaderParameter(ParamCenter, CenterRelEn);
        material.SetShaderParameter(ParamExtent, ExtentMeters);
        material.SetShaderParameter(ParamStrength, Strength);
    }
}

/// <summary>
/// Godot 4.7 Forward+ <see cref="CompositorEffect"/> (<c>PreTransparent</c>) implementing
/// Spec 0028 Option C: startup GPU procedural 3D/2D noise LUT baker, sliding 400×400 km
/// regional weather field textures, concentric spherical-shell volumetric raymarching,
/// 4 km rebase-safe temporal checkerboard reprojection with 3×3 YCoCg variance clamping,
/// synchronized 512×512 R8 2D cloud shadow map projection, and MSAA-compatible depth-aware
/// bilateral upsample compositing.
/// </summary>
[GlobalClass]
public sealed partial class VolumetricCloudsCompositorEffect : CompositorEffect
{
    private const int UboSizeBytes = 496;
    private const int BaseNoiseDim = 128;
    private const int DetailNoiseDim = 64;
    private const int CurlNoiseDim = 128;
    private const int BlueNoiseDim = 64;
    private const float HighCirrusAltitudeM = 8_400.0f;

    private static readonly (int X, int Y)[] Bayer2x2 =
    {
        (0, 0),
        (1, 1),
        (1, 0),
        (0, 1),
    };

    private readonly object _stateLock = new();
    private readonly VolumetricCloudWeatherField _weatherField = new();
    private readonly byte[] _uboBytes = new byte[UboSizeBytes];
    private readonly Dictionary<(long FbFormat, RenderingDevice.TextureSamples Samples), Rid> _compositePipelines = new();
    private const int RetiredTextureGraceFrames = 6;
    private readonly List<(Rid Rid, int RetireFrame)> _retiredTextures = new();
    private Texture2Drd? _cloudBufferTexture;
    private Texture2Drd? _shadowMapTexture;
    private int _appliedCloudBufferGen;
    private int _appliedShadowGen;
    private Rid _publishedCloudRidForMain;
    private int _publishedCloudGen;
    private Rid _publishedShadowRidForMain;
    private int _publishedShadowGen;
    private Rid _lastPublishedCloudRidOnRender;
    private volatile bool _activeCloudsRendered;
    private volatile bool _shadowMapActive;
    private double _publishedShadowCenterAbsEastM;
    private double _publishedShadowCenterAbsNorthM;
    private float _publishedShadowExtentM = (float)VolumetricCloudModel.ShadowMapExtentMeters;
    private float _publishedShadowMaxCoverage;
    private double _lastShadowSimTimeSec = double.NaN;
    private double _lastShadowCenterE;
    private double _lastShadowCenterN;
    private Vector3 _lastShadowSunDir;
    private float _lastShadowMaxCov;

    internal Texture2Drd? CloudBufferTexture => _cloudBufferTexture;
    internal Texture2Drd? PublishedShadowTex => _shadowMapTexture;
    internal bool IsRenderingActiveClouds =>
        Enabled && !_disposed && _activeCloudsRendered && _cloudBufferTexture is { TextureRdRid.IsValid: true };
    internal bool ShadowMapActive => Enabled && !_disposed && _shadowMapActive;

    /// <summary>
    /// Synchronizes any newly published cloud or shadow RIDs from the render thread onto fresh
    /// main-thread <see cref="Texture2Drd"/> instances so shaders rebind Set 3 cleanly without
    /// ever freeing an RID that a live material descriptor still references.
    /// </summary>
    internal void SyncPublishedTexturesOnMainThread()
    {
        int cloudGen;
        Rid cloudRid;
        int shadowGen;
        Rid shadowRid;
        lock (_stateLock)
        {
            cloudGen = _publishedCloudGen;
            cloudRid = _publishedCloudRidForMain;
            shadowGen = _publishedShadowGen;
            shadowRid = _publishedShadowRidForMain;
        }

        if (cloudGen != _appliedCloudBufferGen)
        {
            _appliedCloudBufferGen = cloudGen;
            _cloudBufferTexture = cloudRid.IsValid
                ? new Texture2Drd { TextureRdRid = cloudRid }
                : null;
        }

        if (shadowGen != _appliedShadowGen)
        {
            _appliedShadowGen = shadowGen;
            _shadowMapTexture = shadowRid.IsValid
                ? new Texture2Drd { TextureRdRid = shadowRid }
                : null;
        }
    }

    private VolumetricCloudFrameState _pendingState;
    private bool _hasPendingState;
    private bool _disposed;

    // Preloaded RDShaderFile resources (loaded on main thread to avoid cross-thread ResourceLoader calls)
    private RDShaderFile? _bakeBaseFile;
    private RDShaderFile? _bakeDetailFile;
    private RDShaderFile? _bakeCurlBlueFile;
    private RDShaderFile? _raymarchFile;
    private RDShaderFile? _reprojectFile;
    private RDShaderFile? _compositeFile;
    private RDShaderFile? _shadowFile;

    // RenderingDevice resources (owned strictly on render thread)
    private RenderingDevice? _rd;
    private bool _gpuInitAttempted;
    private bool _gpuReady;

    private Rid _raymarchShader;
    private Rid _raymarchPipeline;
    private Rid _reprojectShader;
    private Rid _reprojectPipeline;
    private Rid _compositeShader;
    private Rid _shadowShader;
    private Rid _shadowPipeline;

    private Rid _samplerRepeatLinear;
    private Rid _samplerClampLinear;
    private Rid _samplerClampNearest;

    private Rid _baseNoiseTex;
    private Rid _detailNoiseTex;
    private Rid _curlNoiseTex;
    private Rid _blueNoiseTex;
    private Rid _weatherTex0;
    private Rid _weatherTex1;
    private Rid _uboRid;

    // Resolution-dependent ping-pong render targets & persistent 2D shadow map
    private Vector2I _cachedFullSize;
    private Vector2I _cachedLowSize;
    private int _cachedShadowDim;
    private Rid _rawCloudTex;
    private Rid _rawMetaTex;
    private Rid _histCloudA;
    private Rid _histMetaA;
    private Rid _histCloudB;
    private Rid _histMetaB;
    private Rid _publishedCloudTex;
    private Rid _publishedShadowTex;
    private Rid _cachedDepthLayer;
    private Rid _cachedRaySet;
    private Rid _cachedReprojSetA;
    private Rid _cachedReprojSetB;
    private Rid _cachedCompSetA;
    private Rid _cachedCompSetB;
    private Rid _cachedShadowSet;
    private Rid _cachedColorLayer;
    private Rid _cachedFramebuffer;
    private Rid _cachedCompositePipeline;
    private int _historyWriteIndex;
    private int _frameIndex;
    private bool _loggedProjectionCheck;

    // Previous-frame rebase-safe reprojection tracking
    private bool _hasPrevFrame;
    private Projection _prevProj;
    private Transform3D _prevCamTransform;
    private double _prevOriginEastM;
    private double _prevOriginNorthM;
    private long _prevOriginEpoch;
    private bool _prevHasGlobeFrame;
    private GlobeGeodesy.Frame _prevGlobeFrame;

    public VolumetricCloudsCompositorEffect()
    {
        EffectCallbackType = EffectCallbackTypeEnum.PreTransparent;
        AccessResolvedColor = false;
        AccessResolvedDepth = true;
        NeedsMotionVectors = false;
        NeedsNormalRoughness = false;
        NeedsSeparateSpecular = false;
        Enabled = true;
    }

    /// <summary>
    /// Preloads GLSL <see cref="RDShaderFile"/> resources on the main thread before attaching
    /// to <see cref="WorldEnvironment.Compositor"/>. Safe no-op on headless/no-RD builds.
    /// </summary>
    internal bool PreloadShaders()
    {
        if (DisplayServer.GetName() == "headless" || RenderingServer.GetRenderingDevice() is null)
        {
            Enabled = false;
            return false;
        }

        _bakeBaseFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_bake_base.glsl");
        _bakeDetailFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_bake_detail.glsl");
        _bakeCurlBlueFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_bake_curl_blue.glsl");
        _raymarchFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_raymarch.glsl");
        _reprojectFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_reproject.glsl");
        _compositeFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_composite.glsl");
        _shadowFile ??= GD.Load<RDShaderFile>("res://assets/shaders/volumetric_clouds_shadow.glsl");

        bool ok = _bakeBaseFile is not null
            && _bakeDetailFile is not null
            && _bakeCurlBlueFile is not null
            && _raymarchFile is not null
            && _reprojectFile is not null
            && _compositeFile is not null
            && _shadowFile is not null;

        if (!ok)
        {
            GD.PushError("[volclouds] Failed to load one or more volumetric_clouds_*.glsl RDShaderFile resources.");
            Enabled = false;
        }

        return ok;
    }

    /// <summary>
    /// Updates the weather field and per-frame rendering parameters from the main thread.
    /// </summary>
    internal void UpdateFrameState(
        WeatherPreset? preset,
        TerrainOrigin terrainOrigin,
        RenderOrigin renderOrigin,
        in WeatherSample sample,
        in SkyAtmosphereState atmosphere,
        in CloudLightingModel.NightCloudLightingParams nightLighting,
        Vector3 sunDirection,
        double simTimeSec,
        double outerRangeMeters,
        Godot.Environment environment,
        Camera3D camera,
        GraphicsQualityPreset quality,
        bool forceReset = false)
    {
        if (!Enabled)
        {
            return;
        }

        Vector3 camRenderPos = camera.GlobalPosition;
        double camAbsEast = renderOrigin.AbsoluteEast(camRenderPos.X);
        double camAbsNorth = renderOrigin.AbsoluteNorth(camRenderPos.Z);
        double camAltMsl = ResolveCameraAltitudeMsl(camRenderPos, renderOrigin.Globe, sample.AltitudeMslM);

        lock (_stateLock)
        {
            bool fieldChanged = _weatherField.EnsureUpdated(preset, terrainOrigin, camAbsEast, camAbsNorth);
            double snowBias = sample.SnowIntensity > sample.RainIntensity
                ? DeterministicMath.Clamp(sample.SnowIntensity, 0.0, 1.0)
                : 0.0;

            _pendingState = new VolumetricCloudFrameState
            {
                Enabled = true,
                Quality = quality,
                Atmosphere = atmosphere,
                NightLighting = nightLighting,
                SunDirection = sunDirection.LengthSquared() > 1e-6f ? sunDirection.Normalized() : new Vector3(-0.426f, 0.669f, 0.609f),
                SimTimeSec = simTimeSec,
                WindSpeedMs = sample.WindSpeedMs,
                WindDirectionDeg = sample.WindDirectionDeg,
                SnowBias = snowBias,
                OuterRangeMeters = outerRangeMeters,
                FogBeginMeters = environment.FogDepthBegin,
                FogEndMeters = environment.FogDepthEnd,
                FogDensity = environment.FogDensity,
                FogAerialPerspective = environment.FogAerialPerspective,
                RenderOriginEastM = renderOrigin.East,
                RenderOriginNorthM = renderOrigin.North,
                RenderOriginEpoch = renderOrigin.Epoch,
                HasGlobeFrame = renderOrigin.Globe is not null,
                GlobeFrame = renderOrigin.Globe is { } g ? g.CurrentFrame : default,
                CameraAltitudeMslM = camAltMsl,
                CamAbsEastM = camAbsEast,
                CamAbsNorthM = camAbsNorth,
                WeatherFieldDirty = _pendingState.WeatherFieldDirty || fieldChanged || _weatherField.IsDirty,
                HasActiveClouds = _weatherField.HasActiveClouds,
                MaxCloudCoverage = _weatherField.MaxCoverage,
                WeatherFieldCenterEastM = _weatherField.CenterEastM,
                WeatherFieldCenterNorthM = _weatherField.CenterNorthM,
                GlobalMinBaseMslM = _weatherField.GlobalMinBaseMslM,
                GlobalMaxTopMslM = _weatherField.GlobalMaxTopMslM,
                ForceHistoryReset = _pendingState.ForceHistoryReset || forceReset || fieldChanged,
            };
            _hasPendingState = true;
        }
    }

    /// <summary>
    /// Returns the live GPU 2D cloud shadow map shader binding expressed in the current
    /// <paramref name="renderOrigin"/> frame (4 km rebase-invariant, zero allocations).
    /// </summary>
    internal VolumetricCloudShadowBinding GetPublishedShadowBinding(
        RenderOrigin renderOrigin,
        float sunElevationDeg,
        float overcastFactor)
    {
        if (!Enabled || _disposed || !_shadowMapActive)
        {
            return default;
        }

        double centerAbsE;
        double centerAbsN;
        float extentM;
        float maxCov;
        lock (_stateLock)
        {
            if (!_shadowMapActive)
            {
                return default;
            }

            centerAbsE = _publishedShadowCenterAbsEastM;
            centerAbsN = _publishedShadowCenterAbsNorthM;
            extentM = _publishedShadowExtentM;
            maxCov = _publishedShadowMaxCoverage;
        }

        VolumetricCloudShadowParams p = VolumetricCloudModel.ComputeShadowMapParams(
            centerAbsE,
            centerAbsN,
            renderOrigin.East,
            renderOrigin.North,
            maxCov,
            sunElevationDeg,
            GraphicsQualityPreset.High,
            overcastFactor);
        if (!p.Active || _shadowMapTexture is not { TextureRdRid.IsValid: true })
        {
            return default;
        }

        return new VolumetricCloudShadowBinding(
            Enabled: true,
            Texture: _shadowMapTexture,
            CenterRelEn: new Vector2(
                (float)(centerAbsE - renderOrigin.East),
                (float)(centerAbsN - renderOrigin.North)),
            ExtentMeters: extentM,
            Strength: (float)p.Strength);
    }

    /// <summary>
    /// Zero-allocation CPU sample of the cached regional/uniform weather field for
    /// aircraft/cockpit sun-projected lighting and in-cloud optical immersion.
    /// </summary>
    internal bool SampleWeatherFieldAt(
        double absEastM,
        double absNorthM,
        out CloudLayerSpec lowCloud,
        out CloudLayerSpec midCloud,
        out CloudLayerSpec highCloud,
        out double stormWeight)
    {
        lock (_stateLock)
        {
            return _weatherField.SampleAt(
                absEastM, absNorthM,
                out lowCloud, out midCloud, out highCloud, out stormWeight);
        }
    }

    internal void RequestHistoryReset()
    {
        lock (_stateLock)
        {
            _pendingState.ForceHistoryReset = true;
        }
    }

    public override void _Notification(int what)
    {
        if (what == NotificationPredelete)
        {
            DisposeGpuResources();
        }
    }

    public void DisposeGpuResources()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        _activeCloudsRendered = false;
        _shadowMapActive = false;
        if (_cloudBufferTexture is not null)
        {
            _cloudBufferTexture.TextureRdRid = default;
            _cloudBufferTexture = null;
        }
        if (_shadowMapTexture is not null)
        {
            _shadowMapTexture.TextureRdRid = default;
            _shadowMapTexture = null;
        }
        lock (_stateLock)
        {
            _publishedCloudRidForMain = default;
            _publishedCloudGen++;
            _publishedShadowRidForMain = default;
            _publishedShadowGen++;
        }
        RenderingDevice? rd = _rd;
        if (rd is null)
        {
            return;
        }

        FreeResolutionBuffers(rd, deferPublished: false);
        FreeRid(rd, _publishedShadowTex);
        _publishedShadowTex = default;
        DrainRetiredTextures(rd, forceAll: true);
        _cachedShadowSet = default;
        _cachedShadowDim = 0;
        foreach (Rid pipe in _compositePipelines.Values)
        {
            FreeRid(rd, pipe);
        }

        _compositePipelines.Clear();
        FreeRid(rd, _raymarchPipeline);
        FreeRid(rd, _reprojectPipeline);
        FreeRid(rd, _shadowPipeline);
        FreeRid(rd, _raymarchShader);
        FreeRid(rd, _reprojectShader);
        FreeRid(rd, _compositeShader);
        FreeRid(rd, _shadowShader);
        FreeRid(rd, _baseNoiseTex);
        FreeRid(rd, _detailNoiseTex);
        FreeRid(rd, _curlNoiseTex);
        FreeRid(rd, _blueNoiseTex);
        FreeRid(rd, _weatherTex0);
        FreeRid(rd, _weatherTex1);
        FreeRid(rd, _uboRid);
        FreeRid(rd, _samplerRepeatLinear);
        FreeRid(rd, _samplerClampLinear);
        FreeRid(rd, _samplerClampNearest);
        _gpuReady = false;
    }

    public override void _RenderCallback(int effectCallbackType, RenderData renderData)
    {
        if (!Enabled || _disposed || effectCallbackType != (int)EffectCallbackTypeEnum.PreTransparent)
        {
            return;
        }

        VolumetricCloudFrameState state;
        bool uploadWeather = false;
        lock (_stateLock)
        {
            if (!_hasPendingState || !_pendingState.Enabled)
            {
                return;
            }

            // Clear-sky (calm) zero-cost early-out: <= 0.01 max cloud coverage -> 0 dispatches!
            if (!_pendingState.HasActiveClouds)
            {
                _hasPrevFrame = false;
                _activeCloudsRendered = false;
                _shadowMapActive = false;
                return;
            }

            state = _pendingState;
            uploadWeather = _pendingState.WeatherFieldDirty;
            _pendingState.WeatherFieldDirty = false;
            _pendingState.ForceHistoryReset = false;
        }

        if (renderData is not RenderDataRD rdData)
        {
            return;
        }

        if (rdData.GetRenderSceneBuffers() is not RenderSceneBuffersRD sceneBuffers)
        {
            return;
        }

        if (rdData.GetRenderSceneData() is not RenderSceneDataRD sceneData)
        {
            return;
        }

        RenderingDevice? rd = RenderingServer.GetRenderingDevice();
        if (rd is null)
        {
            return;
        }

        if (!EnsureGpuInitialized(rd))
        {
            return;
        }

        DrainRetiredTextures(rd, forceAll: false);

        if (uploadWeather)
        {
            lock (_stateLock)
            {
                rd.TextureUpdate(_weatherTex0, 0, _weatherField.Tex0Bytes);
                rd.TextureUpdate(_weatherTex1, 0, _weatherField.Tex1Bytes);
                _weatherField.ClearDirty();
            }
        }

        Vector2I fullSize = sceneBuffers.GetInternalSize();
        // Skip tiny auxiliary SubViewports (e.g. 192x64 cockpit rear-view mirror) so they
        // never reallocate or reset the primary viewport's temporal history buffers.
        if (fullSize.X < 256 || fullSize.Y < 144)
        {
            return;
        }

        VolumetricCloudQualityConfig qualityCfg = VolumetricCloudModel.QualityFor(state.Quality);
        (int lowW, int lowH) = VolumetricCloudModel.ComputeLowResolution(
            fullSize.X, fullSize.Y, state.Quality);
        if (GpuBudgetDiagnostics.AnyCloudOverride)
        {
            // Spec 0038 L3 diagnostic (--cloud-steps/-light-steps/-checker/-scale/-max-extent).
            qualityCfg = GpuBudgetDiagnostics.Override(in qualityCfg);
            (lowW, lowH) = VolumetricCloudModel.ComputeLowResolution(
                fullSize.X, fullSize.Y, in qualityCfg, GpuBudgetDiagnostics.CloudMaxExtent);
        }
        Vector2I lowSize = new(lowW, lowH);

        bool resized = EnsureResolutionBuffers(rd, fullSize, lowSize);
        bool resetHistory = resized || state.ForceHistoryReset || !_hasPrevFrame;

        uint viewCount = sceneBuffers.GetViewCount();
        if (viewCount == 0)
        {
            return;
        }

        bool useMsaa = sceneBuffers.GetMsaa3D() != RenderingServer.ViewportMsaa.Disabled;
        Rid colorLayer = sceneBuffers.GetColorLayer(0, useMsaa);
        Rid resolvedDepthLayer = sceneBuffers.GetDepthLayer(0, false);
        if (!colorLayer.IsValid || !resolvedDepthLayer.IsValid)
        {
            return;
        }

        if (resized || resolvedDepthLayer != _cachedDepthLayer)
        {
            _cachedDepthLayer = resolvedDepthLayer;
            _cachedRaySet = default;
            _cachedReprojSetA = default;
            _cachedReprojSetB = default;
            _cachedCompSetA = default;
            _cachedCompSetB = default;
        }

        Transform3D camTransform = sceneData.GetCamTransform();
        Projection rawProj = sceneData.GetViewProjection(0);
        // Align Projection Y so Vulkan UV (0, 0) = top-left maps to +Y up in camera space.
        Projection proj = AlignVulkanProjectionY(rawProj);
        Projection invProj = proj.Inverse();

        if (!_loggedProjectionCheck)
        {
            _loggedProjectionCheck = true;
            Vector4 topRay = invProj * new Vector4(0.0f, -1.0f, 0.0f, 1.0f);
            float w = MathF.Abs(topRay.W) > 1e-6f ? topRay.W : 1.0f;
            Vector3 topDir = new Vector3(topRay.X / w, topRay.Y / w, topRay.Z / w).Normalized();
            if (topDir.Z > 0.0f)
            {
                topDir = -topDir;
            }

            GD.Print($"[volclouds] init ok: full={fullSize.X}x{fullSize.Y} low={lowSize.X}x{lowSize.Y} "
                + $"msaa={sceneBuffers.GetMsaa3D()} rawProjYY={rawProj.Y.Y:0.000} "
                + $"topRay=({topDir.X:0.00},{topDir.Y:0.00},{topDir.Z:0.00}) quality={state.Quality}");
        }

        // Compute rebase-safe prev_vp_in_cur_space
        Projection prevVpInCurSpace;
        if (!resetHistory)
        {
            Transform3D curToPrev = ComputeCurrentToPreviousTransform(in state);
            Vector3 prevCamInCur = curToPrev.AffineInverse() * _prevCamTransform.Origin;
            float camJumpSq = (camTransform.Origin - prevCamInCur).LengthSquared();
            if (camJumpSq > 1_500.0f * 1_500.0f)
            {
                resetHistory = true;
                prevVpInCurSpace = proj * new Projection(camTransform.AffineInverse());
            }
            else
            {
                Transform3D worldToPrevView = _prevCamTransform.AffineInverse() * curToPrev;
                prevVpInCurSpace = _prevProj * new Projection(worldToPrevView);
            }
        }
        else
        {
            prevVpInCurSpace = proj * new Projection(camTransform.AffineInverse());
        }

        // Compute sliding 2D cloud shadow map window (512x512 Med/High/Ultra, 256x256 every 2 frames on Low)
        VolumetricCloudShadowParams shadowParams = VolumetricCloudModel.ComputeShadowMapParams(
            state.CamAbsEastM,
            state.CamAbsNorthM,
            state.RenderOriginEastM,
            state.RenderOriginNorthM,
            state.MaxCloudCoverage,
            state.Atmosphere.SunElevationDegrees,
            state.Quality,
            state.Atmosphere.OvercastFactor);

        // Update UBO (std140, 496 bytes)
        int cbSize = qualityCfg.CheckerboardSize;
        (int bayerX, int bayerY) = cbSize > 1 ? Bayer2x2[_frameIndex & 3] : (0, 0);
        PackUniformBuffer(
            in state,
            in qualityCfg,
            in shadowParams,
            in invProj,
            in camTransform,
            in prevVpInCurSpace,
            fullSize,
            lowSize,
            resetHistory,
            bayerX,
            bayerY);
        rd.BufferUpdate(_uboRid, 0, (uint)_uboBytes.Length, _uboBytes);

        // Ping-pong history selection
        Rid prevHistCloud = _historyWriteIndex == 0 ? _histCloudB : _histCloudA;
        Rid prevHistMeta = _historyWriteIndex == 0 ? _histMetaB : _histMetaA;
        Rid curHistCloud = _historyWriteIndex == 0 ? _histCloudA : _histCloudB;
        Rid curHistMeta = _historyWriteIndex == 0 ? _histMetaA : _histMetaB;

        // Pass 1: Spherical-shell volumetric raymarch (1/4 checkerboard on Low/Med/High, full half-res on Ultra)
        if (!_cachedRaySet.IsValid || !rd.UniformSetIsValid(_cachedRaySet))
        {
            Godot.Collections.Array<RDUniform> rayUniforms =
            [
                MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                MakeSamplerTextureUniform(1, _samplerRepeatLinear, _baseNoiseTex),
                MakeSamplerTextureUniform(2, _samplerRepeatLinear, _detailNoiseTex),
                MakeSamplerTextureUniform(3, _samplerRepeatLinear, _curlNoiseTex),
                MakeSamplerTextureUniform(4, _samplerRepeatLinear, _blueNoiseTex),
                MakeSamplerTextureUniform(5, _samplerClampLinear, _weatherTex0),
                MakeSamplerTextureUniform(6, _samplerClampLinear, _weatherTex1),
                MakeSamplerTextureUniform(7, _samplerClampNearest, resolvedDepthLayer),
                MakeUniform(RenderingDevice.UniformType.Image, 8, _rawCloudTex),
                MakeUniform(RenderingDevice.UniformType.Image, 9, _rawMetaTex),
            ];
            _cachedRaySet = UniformSetCacheRD.GetCache(_raymarchShader, 0, rayUniforms);
        }
        Rid raySet = _cachedRaySet;

        int dispatchW = cbSize > 1 ? (lowSize.X + cbSize - 1) / cbSize : lowSize.X;
        int dispatchH = cbSize > 1 ? (lowSize.Y + cbSize - 1) / cbSize : lowSize.Y;
        uint rayGroupsX = (uint)((dispatchW + 7) / 8);
        uint rayGroupsY = (uint)((dispatchH + 7) / 8);

        bool runShadowPass = false;
        if (shadowParams.Active && _shadowPipeline.IsValid)
        {
            bool shadowResized = EnsureShadowBuffer(rd, shadowParams.Resolution);
            runShadowPass = shadowResized
                || resetHistory
                || !_shadowMapActive
                || uploadWeather
                || double.IsNaN(_lastShadowSimTimeSec)
                || Math.Abs(shadowParams.CenterAbsEastM - _lastShadowCenterE) > 1.0
                || Math.Abs(shadowParams.CenterAbsNorthM - _lastShadowCenterN) > 1.0
                || (state.SunDirection - _lastShadowSunDir).LengthSquared() > 1e-5f
                || Math.Abs(state.MaxCloudCoverage - _lastShadowMaxCov) > 0.01f
                || Math.Abs(state.SimTimeSec - _lastShadowSimTimeSec) >= 0.12;
        }
        else
        {
            _shadowMapActive = false;
        }

        long computeList = rd.ComputeListBegin();
        rd.ComputeListBindComputePipeline(computeList, _raymarchPipeline);
        rd.ComputeListBindUniformSet(computeList, raySet, 0);
        rd.ComputeListDispatch(computeList, rayGroupsX, rayGroupsY, 1);

        rd.ComputeListAddBarrier(computeList);

        // Pass 2: Temporal checkerboard reprojection + 3x3 YCoCg variance clamp
        ref Rid cachedReprojSet = ref (_historyWriteIndex == 0 ? ref _cachedReprojSetA : ref _cachedReprojSetB);
        if (!cachedReprojSet.IsValid || !rd.UniformSetIsValid(cachedReprojSet))
        {
            Godot.Collections.Array<RDUniform> reprojUniforms =
            [
                MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                MakeSamplerTextureUniform(1, _samplerClampNearest, _rawCloudTex),
                MakeSamplerTextureUniform(2, _samplerClampNearest, _rawMetaTex),
                MakeSamplerTextureUniform(3, _samplerClampLinear, prevHistCloud),
                MakeSamplerTextureUniform(4, _samplerClampLinear, prevHistMeta),
                MakeSamplerTextureUniform(5, _samplerClampNearest, resolvedDepthLayer),
                MakeUniform(RenderingDevice.UniformType.Image, 6, curHistCloud),
                MakeUniform(RenderingDevice.UniformType.Image, 7, curHistMeta),
            ];
            cachedReprojSet = UniformSetCacheRD.GetCache(_reprojectShader, 0, reprojUniforms);
        }
        Rid reprojSet = cachedReprojSet;

        uint repGroupsX = (uint)((lowSize.X + 7) / 8);
        uint repGroupsY = (uint)((lowSize.Y + 7) / 8);
        rd.ComputeListBindComputePipeline(computeList, _reprojectPipeline);
        rd.ComputeListBindUniformSet(computeList, reprojSet, 0);
        rd.ComputeListDispatch(computeList, repGroupsX, repGroupsY, 1);

        // Pass 2b: Synchronized 2D GPU CloudShadowMap (512x512 R8 on Med/High/Ultra, 256x256 every 2 frames on Low)
        if (runShadowPass && _publishedShadowTex.IsValid)
        {
            if (!_cachedShadowSet.IsValid || !rd.UniformSetIsValid(_cachedShadowSet))
            {
                Godot.Collections.Array<RDUniform> shadowUniforms =
                [
                    MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                    MakeSamplerTextureUniform(1, _samplerRepeatLinear, _baseNoiseTex),
                    MakeSamplerTextureUniform(2, _samplerRepeatLinear, _detailNoiseTex),
                    MakeSamplerTextureUniform(3, _samplerRepeatLinear, _curlNoiseTex),
                    MakeSamplerTextureUniform(4, _samplerClampLinear, _weatherTex0),
                    MakeSamplerTextureUniform(5, _samplerClampLinear, _weatherTex1),
                    MakeUniform(RenderingDevice.UniformType.Image, 6, _publishedShadowTex),
                ];
                _cachedShadowSet = UniformSetCacheRD.GetCache(_shadowShader, 0, shadowUniforms);
            }
            uint shadowGroups = (uint)((shadowParams.Resolution + 7) / 8);
            rd.ComputeListBindComputePipeline(computeList, _shadowPipeline);
            rd.ComputeListBindUniformSet(computeList, _cachedShadowSet, 0);
            rd.ComputeListDispatch(computeList, shadowGroups, shadowGroups, 1);

            lock (_stateLock)
            {
                _publishedShadowCenterAbsEastM = shadowParams.CenterAbsEastM;
                _publishedShadowCenterAbsNorthM = shadowParams.CenterAbsNorthM;
                _publishedShadowExtentM = (float)shadowParams.ExtentMeters;
                _publishedShadowMaxCoverage = state.MaxCloudCoverage;
                _shadowMapActive = true;
            }

            _lastShadowSimTimeSec = state.SimTimeSec;
            _lastShadowCenterE = shadowParams.CenterAbsEastM;
            _lastShadowCenterN = shadowParams.CenterAbsNorthM;
            _lastShadowSunDir = state.SunDirection;
            _lastShadowMaxCov = state.MaxCloudCoverage;
        }

        rd.ComputeListEnd();

        // Copy freshly reprojected cloud history into the stable single-RID texture;
        // the main thread publishes a fresh Texture2Drd wrapper next frame while the
        // previous RID stays alive through its deferred retirement grace period.
        if (_publishedCloudTex.IsValid)
        {
            rd.TextureCopy(
                curHistCloud,
                _publishedCloudTex,
                Vector3.Zero,
                Vector3.Zero,
                new Vector3(lowSize.X, lowSize.Y, 1.0f),
                0,
                0,
                0,
                0);
            if (_publishedCloudTex != _lastPublishedCloudRidOnRender)
            {
                _lastPublishedCloudRidOnRender = _publishedCloudTex;
                lock (_stateLock)
                {
                    _publishedCloudRidForMain = _publishedCloudTex;
                    _publishedCloudGen++;
                }
            }
            _activeCloudsRendered = true;
        }

        // Pass 3: Depth-aware bilateral upsample & Beer-Lambert blend directly onto active HDR color layer
        // (supports MSAA Disabled, 2x, 4x, 8x with zero post-transparent MSAA overwrite!)
        if (colorLayer != _cachedColorLayer
            || !_cachedFramebuffer.IsValid
            || !rd.FramebufferIsValid(_cachedFramebuffer)
            || !_cachedCompositePipeline.IsValid)
        {
            _cachedColorLayer = colorLayer;
            Godot.Collections.Array<Rid> fbAttachments = [colorLayer];
            var pass = new RDFramebufferPass
            {
                ColorAttachments = [0],
                DepthAttachment = (int)RDFramebufferPass.AttachmentUnused,
            };
            Godot.Collections.Array<RDFramebufferPass> fbPasses = [pass];
            _cachedFramebuffer = FramebufferCacheRD.GetCacheMultipass(fbAttachments, fbPasses, 1);
            if (_cachedFramebuffer.IsValid)
            {
                long fbFormat = rd.FramebufferGetFormat(_cachedFramebuffer);
                RenderingDevice.TextureSamples samples = rd.TextureGetFormat(colorLayer).Samples;
                _cachedCompositePipeline = GetOrCreateCompositePipeline(rd, fbFormat, samples);
            }
            else
            {
                _cachedCompositePipeline = default;
            }
        }

        if (_cachedFramebuffer.IsValid && _cachedCompositePipeline.IsValid)
        {
            ref Rid cachedCompSet = ref (_historyWriteIndex == 0 ? ref _cachedCompSetA : ref _cachedCompSetB);
            if (!cachedCompSet.IsValid || !rd.UniformSetIsValid(cachedCompSet))
            {
                Godot.Collections.Array<RDUniform> compUniforms =
                [
                    MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                    MakeSamplerTextureUniform(1, _samplerClampNearest, curHistCloud),
                    MakeSamplerTextureUniform(2, _samplerClampNearest, curHistMeta),
                    MakeSamplerTextureUniform(3, _samplerClampNearest, resolvedDepthLayer),
                ];
                cachedCompSet = UniformSetCacheRD.GetCache(_compositeShader, 0, compUniforms);
            }

            long drawList = rd.DrawListBegin(_cachedFramebuffer, RenderingDevice.DrawFlags.DefaultAll);
            rd.DrawListBindRenderPipeline(drawList, _cachedCompositePipeline);
            rd.DrawListBindUniformSet(drawList, cachedCompSet, 0);
            rd.DrawListDraw(drawList, useIndices: false, instances: 1, proceduralVertexCount: 3);
            rd.DrawListEnd();
        }

        // Advance temporal history state
        _historyWriteIndex = 1 - _historyWriteIndex;
        _frameIndex++;
        _prevProj = proj;
        _prevCamTransform = camTransform;
        _prevOriginEastM = state.RenderOriginEastM;
        _prevOriginNorthM = state.RenderOriginNorthM;
        _prevOriginEpoch = state.RenderOriginEpoch;
        _prevHasGlobeFrame = state.HasGlobeFrame;
        _prevGlobeFrame = state.GlobeFrame;
        _hasPrevFrame = true;
    }

    private bool EnsureGpuInitialized(RenderingDevice rd)
    {
        if (_gpuReady)
        {
            return true;
        }

        if (_gpuInitAttempted)
        {
            return false;
        }

        _gpuInitAttempted = true;
        _rd = rd;

        if (_raymarchFile is null || _reprojectFile is null || _compositeFile is null
            || _shadowFile is null
            || _bakeBaseFile is null || _bakeDetailFile is null || _bakeCurlBlueFile is null)
        {
            GD.PushError("[volclouds] Shaders were not preloaded before GPU init.");
            return false;
        }

        _raymarchShader = CompileShader(rd, _raymarchFile, "raymarch");
        _reprojectShader = CompileShader(rd, _reprojectFile, "reproject");
        _compositeShader = CompileShader(rd, _compositeFile, "composite");
        _shadowShader = CompileShader(rd, _shadowFile, "shadow");
        Rid bakeBaseShader = CompileShader(rd, _bakeBaseFile, "bake_base");
        Rid bakeDetailShader = CompileShader(rd, _bakeDetailFile, "bake_detail");
        Rid bakeCurlBlueShader = CompileShader(rd, _bakeCurlBlueFile, "bake_curl_blue");

        if (!_raymarchShader.IsValid || !_reprojectShader.IsValid || !_compositeShader.IsValid
            || !_shadowShader.IsValid
            || !bakeBaseShader.IsValid || !bakeDetailShader.IsValid || !bakeCurlBlueShader.IsValid)
        {
            FreeRid(rd, bakeBaseShader);
            FreeRid(rd, bakeDetailShader);
            FreeRid(rd, bakeCurlBlueShader);
            return false;
        }

        _raymarchPipeline = rd.ComputePipelineCreate(_raymarchShader);
        _reprojectPipeline = rd.ComputePipelineCreate(_reprojectShader);
        _shadowPipeline = rd.ComputePipelineCreate(_shadowShader);

        _samplerRepeatLinear = CreateSampler(rd, RenderingDevice.SamplerFilter.Linear, RenderingDevice.SamplerRepeatMode.Repeat);
        _samplerClampLinear = CreateSampler(rd, RenderingDevice.SamplerFilter.Linear, RenderingDevice.SamplerRepeatMode.ClampToEdge);
        _samplerClampNearest = CreateSampler(rd, RenderingDevice.SamplerFilter.Nearest, RenderingDevice.SamplerRepeatMode.ClampToEdge);

        // Allocate startup procedural 3D/2D noise LUTs (~9.1 MiB total VRAM)
        _baseNoiseTex = Create3DTexture(rd, BaseNoiseDim, RenderingDevice.DataFormat.R8G8B8A8Unorm);
        _detailNoiseTex = Create3DTexture(rd, DetailNoiseDim, RenderingDevice.DataFormat.R8G8B8A8Unorm);
        _curlNoiseTex = Create2DTexture(rd, CurlNoiseDim, CurlNoiseDim, RenderingDevice.DataFormat.R8G8Unorm,
            RenderingDevice.TextureUsageBits.SamplingBit | RenderingDevice.TextureUsageBits.StorageBit);
        _blueNoiseTex = Create2DTexture(rd, BlueNoiseDim, BlueNoiseDim, RenderingDevice.DataFormat.R8Unorm,
            RenderingDevice.TextureUsageBits.SamplingBit | RenderingDevice.TextureUsageBits.StorageBit);

        // Sliding 400x400 km weather field textures (256x256 RGBA16F x 2 = 1.0 MiB)
        RenderingDevice.TextureUsageBits wfUsage =
            RenderingDevice.TextureUsageBits.SamplingBit
            | RenderingDevice.TextureUsageBits.CanUpdateBit;
        _weatherTex0 = Create2DTexture(rd, VolumetricCloudWeatherField.TextureSize, VolumetricCloudWeatherField.TextureSize,
            RenderingDevice.DataFormat.R16G16B16A16Sfloat, wfUsage);
        _weatherTex1 = Create2DTexture(rd, VolumetricCloudWeatherField.TextureSize, VolumetricCloudWeatherField.TextureSize,
            RenderingDevice.DataFormat.R16G16B16A16Sfloat, wfUsage);

        _uboRid = rd.UniformBufferCreate((uint)UboSizeBytes, _uboBytes);

        // Bake procedural 3D/2D noise LUTs once on the GPU
        BakeProceduralNoiseLuts(rd, bakeBaseShader, bakeDetailShader, bakeCurlBlueShader);

        FreeRid(rd, bakeBaseShader);
        FreeRid(rd, bakeDetailShader);
        FreeRid(rd, bakeCurlBlueShader);

        _gpuReady = true;
        return true;
    }

    private void BakeProceduralNoiseLuts(
        RenderingDevice rd,
        Rid bakeBaseShader,
        Rid bakeDetailShader,
        Rid bakeCurlBlueShader)
    {
        Rid basePipe = rd.ComputePipelineCreate(bakeBaseShader);
        Rid detailPipe = rd.ComputePipelineCreate(bakeDetailShader);
        Rid curlPipe = rd.ComputePipelineCreate(bakeCurlBlueShader);

        Rid baseSet = rd.UniformSetCreate(
            [MakeUniform(RenderingDevice.UniformType.Image, 0, _baseNoiseTex)],
            bakeBaseShader, 0);
        Rid detailSet = rd.UniformSetCreate(
            [MakeUniform(RenderingDevice.UniformType.Image, 0, _detailNoiseTex)],
            bakeDetailShader, 0);
        Rid curlSet = rd.UniformSetCreate(
            [
                MakeUniform(RenderingDevice.UniformType.Image, 0, _curlNoiseTex),
                MakeUniform(RenderingDevice.UniformType.Image, 1, _blueNoiseTex),
            ],
            bakeCurlBlueShader, 0);

        long cl = rd.ComputeListBegin();

        rd.ComputeListBindComputePipeline(cl, basePipe);
        rd.ComputeListBindUniformSet(cl, baseSet, 0);
        rd.ComputeListDispatch(cl, (uint)(BaseNoiseDim / 8), (uint)(BaseNoiseDim / 8), (uint)(BaseNoiseDim / 4));

        rd.ComputeListBindComputePipeline(cl, detailPipe);
        rd.ComputeListBindUniformSet(cl, detailSet, 0);
        rd.ComputeListDispatch(cl, (uint)(DetailNoiseDim / 8), (uint)(DetailNoiseDim / 8), (uint)(DetailNoiseDim / 4));

        rd.ComputeListBindComputePipeline(cl, curlPipe);
        rd.ComputeListBindUniformSet(cl, curlSet, 0);
        rd.ComputeListDispatch(cl, (uint)(CurlNoiseDim / 8), (uint)(CurlNoiseDim / 8), 1);

        rd.ComputeListEnd();

        FreeRid(rd, baseSet);
        FreeRid(rd, detailSet);
        FreeRid(rd, curlSet);
        FreeRid(rd, basePipe);
        FreeRid(rd, detailPipe);
        FreeRid(rd, curlPipe);
    }

    private bool EnsureShadowBuffer(RenderingDevice rd, int dim)
    {
        if (_publishedShadowTex.IsValid && _cachedShadowDim == dim)
        {
            return false;
        }

        _shadowMapActive = false;
        if (_publishedShadowTex.IsValid)
        {
            _retiredTextures.Add((_publishedShadowTex, _frameIndex + RetiredTextureGraceFrames));
        }
        _publishedShadowTex = default;
        _cachedShadowDim = dim;

        RenderingDevice.TextureUsageBits shadowUsage =
            RenderingDevice.TextureUsageBits.SamplingBit
            | RenderingDevice.TextureUsageBits.StorageBit
            | RenderingDevice.TextureUsageBits.CanUpdateBit;
        _publishedShadowTex = Create2DTexture(
            rd, dim, dim, RenderingDevice.DataFormat.R8Unorm, shadowUsage);

        // Initialize to 1.0 (fully sunlit clear) so shaders never sample uninitialized VRAM.
        byte[] clearBytes = new byte[dim * dim];
        Array.Fill(clearBytes, (byte)255);
        rd.TextureUpdate(_publishedShadowTex, 0, clearBytes);

        lock (_stateLock)
        {
            _publishedShadowRidForMain = _publishedShadowTex;
            _publishedShadowGen++;
        }
        return true;
    }

    private bool EnsureResolutionBuffers(RenderingDevice rd, Vector2I fullSize, Vector2I lowSize)
    {
        if (_rawCloudTex.IsValid && _cachedFullSize == fullSize && _cachedLowSize == lowSize)
        {
            return false;
        }

        FreeResolutionBuffers(rd, deferPublished: true);
        _cachedFullSize = fullSize;
        _cachedLowSize = lowSize;

        RenderingDevice.TextureUsageBits rwUsage =
            RenderingDevice.TextureUsageBits.SamplingBit
            | RenderingDevice.TextureUsageBits.StorageBit
            | RenderingDevice.TextureUsageBits.CanCopyFromBit;
        RenderingDevice.TextureUsageBits pubUsage =
            RenderingDevice.TextureUsageBits.SamplingBit
            | RenderingDevice.TextureUsageBits.CanCopyToBit;

        _rawCloudTex = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R16G16B16A16Sfloat, rwUsage);
        _rawMetaTex = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R32G32Sfloat, rwUsage);
        _histCloudA = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R16G16B16A16Sfloat, rwUsage);
        _histMetaA = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R32G32Sfloat, rwUsage);
        _histCloudB = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R16G16B16A16Sfloat, rwUsage);
        _histMetaB = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R32G32Sfloat, rwUsage);
        _publishedCloudTex = Create2DTexture(rd, lowSize.X, lowSize.Y, RenderingDevice.DataFormat.R16G16B16A16Sfloat, pubUsage);
        _historyWriteIndex = 0;
        return true;
    }

    private void FreeResolutionBuffers(RenderingDevice rd, bool deferPublished)
    {
        _activeCloudsRendered = false;
        _cachedDepthLayer = default;
        _cachedRaySet = default;
        _cachedReprojSetA = default;
        _cachedReprojSetB = default;
        _cachedCompSetA = default;
        _cachedCompSetB = default;
        _cachedColorLayer = default;
        _cachedFramebuffer = default;
        _cachedCompositePipeline = default;
        FreeRid(rd, _rawCloudTex);
        FreeRid(rd, _rawMetaTex);
        FreeRid(rd, _histCloudA);
        FreeRid(rd, _histMetaA);
        FreeRid(rd, _histCloudB);
        FreeRid(rd, _histMetaB);
        if (deferPublished && _publishedCloudTex.IsValid)
        {
            _retiredTextures.Add((_publishedCloudTex, _frameIndex + RetiredTextureGraceFrames));
        }
        else
        {
            FreeRid(rd, _publishedCloudTex);
        }
        _rawCloudTex = default;
        _rawMetaTex = default;
        _histCloudA = default;
        _histMetaA = default;
        _histCloudB = default;
        _histMetaB = default;
        _publishedCloudTex = default;
        _lastPublishedCloudRidOnRender = default;
    }

    private void DrainRetiredTextures(RenderingDevice rd, bool forceAll)
    {
        for (int i = _retiredTextures.Count - 1; i >= 0; i--)
        {
            (Rid rid, int retireFrame) = _retiredTextures[i];
            if (forceAll || _frameIndex >= retireFrame)
            {
                FreeRid(rd, rid);
                _retiredTextures.RemoveAt(i);
            }
        }
    }

    private Rid GetOrCreateCompositePipeline(
        RenderingDevice rd,
        long fbFormat,
        RenderingDevice.TextureSamples samples)
    {
        var key = (fbFormat, samples);
        if (_compositePipelines.TryGetValue(key, out Rid existing) && existing.IsValid)
        {
            return existing;
        }

        var raster = new RDPipelineRasterizationState
        {
            CullMode = RenderingDevice.PolygonCullMode.Disabled,
        };
        var multisample = new RDPipelineMultisampleState
        {
            SampleCount = samples,
        };
        var depthStencil = new RDPipelineDepthStencilState
        {
            EnableDepthTest = false,
            EnableDepthWrite = false,
        };
        var attachment = new RDPipelineColorBlendStateAttachment
        {
            EnableBlend = true,
            SrcColorBlendFactor = RenderingDevice.BlendFactor.One,
            DstColorBlendFactor = RenderingDevice.BlendFactor.SrcAlpha,
            ColorBlendOp = RenderingDevice.BlendOperation.Add,
            SrcAlphaBlendFactor = RenderingDevice.BlendFactor.Zero,
            DstAlphaBlendFactor = RenderingDevice.BlendFactor.One,
            AlphaBlendOp = RenderingDevice.BlendOperation.Add,
            WriteR = true,
            WriteG = true,
            WriteB = true,
            WriteA = false,
        };
        var blend = new RDPipelineColorBlendState();
        blend.Attachments.Add(attachment);

        Rid pipe = rd.RenderPipelineCreate(
            _compositeShader,
            fbFormat,
            RenderingDevice.InvalidFormatId,
            RenderingDevice.RenderPrimitive.Triangles,
            raster,
            multisample,
            depthStencil,
            blend);

        if (pipe.IsValid)
        {
            _compositePipelines[key] = pipe;
        }

        return pipe;
    }

    private Transform3D ComputeCurrentToPreviousTransform(in VolumetricCloudFrameState state)
    {
        if (state.RenderOriginEpoch == _prevOriginEpoch)
        {
            return Transform3D.Identity;
        }

        if (state.HasGlobeFrame && _prevHasGlobeFrame)
        {
            GlobeGeodesy.Frame cur = state.GlobeFrame;
            GlobeGeodesy.Frame prev = _prevGlobeFrame;
            // Transform a point P_cur in current render space -> ECEF -> previous render space
            Basis basis = new(
                SimBridge.ToGodot(prev.ToLocalVector(cur.East)),
                SimBridge.ToGodot(prev.ToLocalVector(cur.Up)),
                SimBridge.ToGodot(prev.ToLocalVector(-cur.North)));
            Vector3 origin = SimBridge.ToGodot(prev.ToLocal(cur.Origin));
            return new Transform3D(basis, origin);
        }

        // Flat floating-origin shift: renderX = absE - originE, renderZ = -(absN - originN)
        float dX = (float)(state.RenderOriginEastM - _prevOriginEastM);
        float dZ = (float)-(state.RenderOriginNorthM - _prevOriginNorthM);
        return new Transform3D(Basis.Identity, new Vector3(dX, 0.0f, dZ));
    }

    private void PackUniformBuffer(
        in VolumetricCloudFrameState state,
        in VolumetricCloudQualityConfig qualityCfg,
        in VolumetricCloudShadowParams shadowParams,
        in Projection invProj,
        in Transform3D camTransform,
        in Projection prevVpInCurSpace,
        Vector2I fullSize,
        Vector2I lowSize,
        bool resetHistory,
        int bayerX,
        int bayerY)
    {
        Span<float> f = MemoryMarshal.Cast<byte, float>(_uboBytes.AsSpan());
        Span<int> iv = MemoryMarshal.Cast<byte, int>(_uboBytes.AsSpan());
        int o = 0;

        WriteMat4(f, ref o, in invProj);
        WriteMat4(f, ref o, new Projection(camTransform));
        WriteMat4(f, ref o, in prevVpInCurSpace);

        // cam_pos_and_alt
        f[o++] = camTransform.Origin.X;
        f[o++] = camTransform.Origin.Y;
        f[o++] = camTransform.Origin.Z;
        f[o++] = (float)state.CameraAltitudeMslM;

        // sun_dir_and_energy: pass UN-DIMMED solar energy above the cloud tops!
        // The sun shining onto cloud crowns is never attenuated by the clouds themselves;
        // internal cloud self-shadowing (tau_sun) dims the undersides physically.
        SkyAtmosphereState clearSolar = SkyAtmosphereModel.Evaluate(state.Atmosphere.SunElevationDegrees);
        f[o++] = state.SunDirection.X;
        f[o++] = state.SunDirection.Y;
        f[o++] = state.SunDirection.Z;
        f[o++] = clearSolar.DirectionalLightEnergy;

        // Convert sRGB atmosphere palette to Linear HDR to match Forward+ render target!
        Color sunLin = ToLinear(clearSolar.DirectionalLightColor);
        Color skyTopLin = ToLinear(state.Atmosphere.SkyTopColor);
        Color skyHorLin = ToLinear(state.Atmosphere.SkyHorizonColor);
        Color skySolLin = ToLinear(state.Atmosphere.SkySolarHorizonColor);
        Color skyAntiLin = ToLinear(state.Atmosphere.SkyAntiSolarHorizonColor);
        Color fogLin = ToLinear(state.Atmosphere.FogLightColor);
        Color groundLin = ToLinear(state.Atmosphere.GroundHorizonColor);

        // sun_color_and_elev
        f[o++] = sunLin.R;
        f[o++] = sunLin.G;
        f[o++] = sunLin.B;
        f[o++] = state.Atmosphere.SunElevationDegrees;

        // sky_top_and_lowsun
        f[o++] = skyTopLin.R;
        f[o++] = skyTopLin.G;
        f[o++] = skyTopLin.B;
        f[o++] = state.Atmosphere.LowSunFactor;

        // sky_horizon_and_night
        f[o++] = skyHorLin.R;
        f[o++] = skyHorLin.G;
        f[o++] = skyHorLin.B;
        f[o++] = state.Atmosphere.NightFactor;

        // sky_solar_and_overcast
        f[o++] = skySolLin.R;
        f[o++] = skySolLin.G;
        f[o++] = skySolLin.B;
        f[o++] = state.Atmosphere.OvercastFactor;

        // sky_antisolar_and_flash
        f[o++] = skyAntiLin.R;
        f[o++] = skyAntiLin.G;
        f[o++] = skyAntiLin.B;
        f[o++] = state.Atmosphere.LightningFlash;

        // fog_color_and_outer
        f[o++] = fogLin.R;
        f[o++] = fogLin.G;
        f[o++] = fogLin.B;
        f[o++] = (float)state.OuterRangeMeters;

        // ground_color_and_snow
        f[o++] = groundLin.R;
        f[o++] = groundLin.G;
        f[o++] = groundLin.B;
        f[o++] = (float)state.SnowBias;

        // moon_dir_and_silver
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonDirX : 0.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonDirY : 1.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonDirZ : 0.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonSilverStrength : 0.0f;

        // aurora_and_lightning
        f[o++] = state.NightLighting.Active ? state.NightLighting.AuroraCloudGlow : 0.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.LightningCoreGlow : 0.0f;
        f[o++] = (float)(state.SimTimeSec % 86_400.0);
        f[o++] = state.GlobalMaxTopMslM;

        // Wrapped double-precision origin-relative advection offsets (rebase-invariant!)
        CloudAdvectionOffsets adv = VolumetricCloudModel.ComputeAdvection(
            state.WindSpeedMs,
            state.WindDirectionDeg,
            state.SimTimeSec,
            state.RenderOriginEastM,
            state.RenderOriginNorthM);

        // adv_low_mid
        f[o++] = (float)adv.LowOriginRelativeEastM;
        f[o++] = (float)adv.LowOriginRelativeNorthM;
        f[o++] = (float)adv.MidOriginRelativeEastM;
        f[o++] = (float)adv.MidOriginRelativeNorthM;

        // adv_high_and_wf_center
        f[o++] = (float)adv.HighOriginRelativeEastM;
        f[o++] = (float)adv.HighOriginRelativeNorthM;
        f[o++] = (float)(state.WeatherFieldCenterEastM - state.RenderOriginEastM);
        f[o++] = (float)(state.WeatherFieldCenterNorthM - state.RenderOriginNorthM);

        // shell_bounds
        f[o++] = state.GlobalMinBaseMslM;
        f[o++] = state.GlobalMaxTopMslM;
        f[o++] = (float)VolumetricCloudWeatherField.FieldExtentMeters;
        f[o++] = HighCirrusAltitudeM;

        // screen_and_fog
        f[o++] = fullSize.X;
        f[o++] = fullSize.Y;
        f[o++] = lowSize.X;
        f[o++] = lowSize.Y;

        // fog_params
        f[o++] = state.FogBeginMeters;
        f[o++] = state.FogEndMeters;
        f[o++] = state.FogDensity;
        f[o++] = state.FogAerialPerspective;

        // frame_and_quality (ivec4)
        iv[o++] = _frameIndex;
        iv[o++] = qualityCfg.CheckerboardSize;
        iv[o++] = qualityCfg.PrimarySteps;
        iv[o++] = qualityCfg.LightSteps;

        // flags_and_bayer (ivec4)
        iv[o++] = resetHistory ? 1 : 0;
        iv[o++] = bayerX;
        iv[o++] = bayerY;
        iv[o++] = 0;

        // shadow_params (vec4: center_rel_east, center_rel_north, extent_m, dim)
        f[o++] = (float)shadowParams.CenterRelEastM;
        f[o++] = (float)shadowParams.CenterRelNorthM;
        f[o++] = (float)(shadowParams.ExtentMeters > 0.0
            ? shadowParams.ExtentMeters
            : VolumetricCloudModel.ShadowMapExtentMeters);
        f[o++] = shadowParams.Resolution > 0
            ? shadowParams.Resolution
            : VolumetricCloudModel.ShadowMapHighResolution;
    }

    private static double ResolveCameraAltitudeMsl(
        Vector3 camRenderPos,
        GlobeRender? globe,
        double fallbackAltMsl)
    {
        if (globe is not null)
        {
            Vec3 grid = globe.GridPosition(camRenderPos);
            if (double.IsFinite(grid.Z))
            {
                return grid.Z;
            }
        }

        return double.IsFinite(camRenderPos.Y) ? camRenderPos.Y : fallbackAltMsl;
    }

    private static Projection AlignVulkanProjectionY(Projection proj)
    {
        // Godot's Projection uses OpenGL-style +Y up in NDC (Y.Y > 0), whereas Vulkan
        // RenderSceneBuffersRD texture row 0 is screen TOP (uv.y = 0 -> ndc.y = -1).
        // Flipping row 1 aligns clip/NDC directly with RenderSceneBuffersRD texture UVs.
        if (proj.Y.Y > 0.0f)
        {
            proj.X = new Vector4(proj.X.X, -proj.X.Y, proj.X.Z, proj.X.W);
            proj.Y = new Vector4(proj.Y.X, -proj.Y.Y, proj.Y.Z, proj.Y.W);
            proj.Z = new Vector4(proj.Z.X, -proj.Z.Y, proj.Z.Z, proj.Z.W);
            proj.W = new Vector4(proj.W.X, -proj.W.Y, proj.W.Z, proj.W.W);
        }

        return proj;
    }

    private static void WriteMat4(Span<float> dst, ref int offset, in Projection m)
    {
        dst[offset++] = m.X.X; dst[offset++] = m.X.Y; dst[offset++] = m.X.Z; dst[offset++] = m.X.W;
        dst[offset++] = m.Y.X; dst[offset++] = m.Y.Y; dst[offset++] = m.Y.Z; dst[offset++] = m.Y.W;
        dst[offset++] = m.Z.X; dst[offset++] = m.Z.Y; dst[offset++] = m.Z.Z; dst[offset++] = m.Z.W;
        dst[offset++] = m.W.X; dst[offset++] = m.W.Y; dst[offset++] = m.W.Z; dst[offset++] = m.W.W;
    }

    private static Color ToLinear(Rgb rgb) =>
        new Color(rgb.R, rgb.G, rgb.B, 1.0f).SrgbToLinear();

    private static Rid CompileShader(RenderingDevice rd, RDShaderFile file, string label)
    {
        RDShaderSpirV? spirv = file.GetSpirV();
        if (spirv is null)
        {
            GD.PushError($"[volclouds] Null SPIR-V for shader '{label}': {file.BaseError}");
            return default;
        }

        if (!string.IsNullOrEmpty(spirv.CompileErrorCompute))
        {
            GD.PushError($"[volclouds] Compute compile error in '{label}': {spirv.CompileErrorCompute}");
            return default;
        }

        if (!string.IsNullOrEmpty(spirv.CompileErrorVertex))
        {
            GD.PushError($"[volclouds] Vertex compile error in '{label}': {spirv.CompileErrorVertex}");
            return default;
        }

        if (!string.IsNullOrEmpty(spirv.CompileErrorFragment))
        {
            GD.PushError($"[volclouds] Fragment compile error in '{label}': {spirv.CompileErrorFragment}");
            return default;
        }

        return rd.ShaderCreateFromSpirV(spirv);
    }

    private static Rid CreateSampler(
        RenderingDevice rd,
        RenderingDevice.SamplerFilter filter,
        RenderingDevice.SamplerRepeatMode repeat)
    {
        var state = new RDSamplerState
        {
            MinFilter = filter,
            MagFilter = filter,
            MipFilter = filter,
            RepeatU = repeat,
            RepeatV = repeat,
            RepeatW = repeat,
        };
        return rd.SamplerCreate(state);
    }

    private static Rid Create2DTexture(
        RenderingDevice rd,
        int width,
        int height,
        RenderingDevice.DataFormat format,
        RenderingDevice.TextureUsageBits usage)
    {
        var fmt = new RDTextureFormat
        {
            TextureType = RenderingDevice.TextureType.Type2D,
            Width = (uint)width,
            Height = (uint)height,
            Depth = 1,
            ArrayLayers = 1,
            Mipmaps = 1,
            Format = format,
            UsageBits = usage,
        };
        return rd.TextureCreate(fmt, new RDTextureView());
    }

    private static Rid Create3DTexture(
        RenderingDevice rd,
        int dim,
        RenderingDevice.DataFormat format)
    {
        var fmt = new RDTextureFormat
        {
            TextureType = RenderingDevice.TextureType.Type3D,
            Width = (uint)dim,
            Height = (uint)dim,
            Depth = (uint)dim,
            ArrayLayers = 1,
            Mipmaps = 1,
            Format = format,
            UsageBits = RenderingDevice.TextureUsageBits.SamplingBit
                | RenderingDevice.TextureUsageBits.StorageBit,
        };
        return rd.TextureCreate(fmt, new RDTextureView());
    }

    private static RDUniform MakeUniform(RenderingDevice.UniformType type, int binding, Rid rid)
    {
        var u = new RDUniform
        {
            UniformType = type,
            Binding = binding,
        };
        u.AddId(rid);
        return u;
    }

    private static RDUniform MakeSamplerTextureUniform(int binding, Rid sampler, Rid texture)
    {
        var u = new RDUniform
        {
            UniformType = RenderingDevice.UniformType.SamplerWithTexture,
            Binding = binding,
        };
        u.AddId(sampler);
        u.AddId(texture);
        return u;
    }

    private static void FreeRid(RenderingDevice rd, Rid rid)
    {
        if (rid.IsValid)
        {
            rd.FreeRid(rid);
        }
    }
}
