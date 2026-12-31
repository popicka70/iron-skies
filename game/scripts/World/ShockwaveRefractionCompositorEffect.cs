using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

/// <summary>
/// Per-wave world/RenderOrigin parameters passed from <see cref="DetonationFxSystem"/>
/// into <see cref="ShockwaveRefractionCompositorEffect"/> (Spec 0088 Phase 1, ADR-0042).
/// </summary>
public struct ShockwaveRefractionWave
{
    public Vector3 CenterRenderPos;
    public float RadiusM;
    public float ShellThicknessM;
    public float PeakRefractPx;
    public float OpacityFade;
    public float GlintStrength;
}

/// <summary>
/// Godot 4.7 Forward+ <c>PostTransparent</c> <see cref="CompositorEffect"/> running
/// <c>res://assets/shaders/shockwave_refract.glsl</c> (Spec 0088 Phase 1 Step 4, ADR-0042).
/// Zero idle GPU/VRAM cost when inactive, skips &lt; 256×144 SubViewports (rear-view mirror),
/// MSAA 4× + reverse-Z safe (uses DMA <c>TextureCopy</c> when <c>CanCopyFromBit</c> is set or
/// single-list compute copy otherwise), never mutates <c>Texture2Drd</c> in <c>_RenderCallback</c>,
/// and defer-retires RD RIDs by 6 frames.
/// </summary>
[GlobalClass]
public sealed partial class ShockwaveRefractionCompositorEffect : CompositorEffect
{
    public const int MaxWaves = 16;
    private const int UboSizeBytes = 624; // std140: mat4(64) + 3*vec4(48) + 16*2*vec4(512)
    private const int RetiredTextureGraceFrames = 6;

    private const string ComputeCopyGlsl = """
        #version 450
        layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;
        layout(set = 0, binding = 0) uniform sampler2D src_color;
        layout(rgba16f, set = 0, binding = 1) uniform writeonly image2D dst_copy;
        void main() {
            ivec2 px = ivec2(gl_GlobalInvocationID.xy);
            ivec2 sz = imageSize(dst_copy);
            if (px.x >= sz.x || px.y >= sz.y) {
                return;
            }
            imageStore(dst_copy, px, texelFetch(src_color, px, 0));
        }
        """;

    private readonly object _stateLock = new();
    private readonly ShockwaveRefractionWave[] _pendingWaves = new ShockwaveRefractionWave[MaxWaves];
    private readonly ShockwaveRefractionWave[] _renderWaves = new ShockwaveRefractionWave[MaxWaves];
    private readonly byte[] _uboBytes = new byte[UboSizeBytes];
    private readonly List<(Rid Rid, int RetireFrame)> _retiredTextures = new();

    private int _pendingWaveCount;
    private volatile int _volatileWaveCount;
    private long _dispatchedFrameCount;
    private Vector3 _pendingSunDir = new(-0.426f, 0.669f, 0.609f);
    private Color _pendingSunColorLinear = Colors.White;
    private float _pendingSunEnergyRatio = 1.0f;
    private GraphicsQualityPreset _quality = GraphicsQualityPreset.High;
    private bool _useSpatialFallback;
    private bool _disposed;
    private bool _loggedFirstDispatch;
    private bool _loggedSkipReason;

    private RDShaderFile? _shaderFile;
    private RenderingDevice? _rd;
    private bool _gpuInitAttempted;
    private bool _gpuReady;
    private Rid _shaderRid;
    private Rid _pipelineRid;
    private Rid _copyShaderRid;
    private Rid _copyPipelineRid;
    private Rid _samplerClampLinear;
    private Rid _samplerClampNearest;
    private Rid _uboRid;

    private Vector2I _cachedSize;
    private RenderingDevice.DataFormat _cachedFormat = RenderingDevice.DataFormat.Max;
    private Rid _colorCopyTex;
    private Rid _cachedColorLayer;
    private Rid _cachedDepthLayer;
    private Rid _cachedUniformSet;
    private Rid _cachedCopyUniformSet;
    private int _frameIndex;

    public ShockwaveRefractionCompositorEffect()
    {
        EffectCallbackType = EffectCallbackTypeEnum.PostTransparent;
        AccessResolvedColor = true;
        AccessResolvedDepth = true;
        NeedsMotionVectors = false;
        NeedsNormalRoughness = false;
        NeedsSeparateSpecular = false;
        Enabled = true;
    }

    /// <summary>Benchmark fallback switch: skips compute pass so spatial fallback dome pool renders instead.</summary>
    public bool UseSpatialFallback
    {
        get => _useSpatialFallback;
        set => _useSpatialFallback = value;
    }

    public GraphicsQualityPreset Quality => _quality;
    public int ActiveWaveCount => _volatileWaveCount;
    public long DispatchedFrameCount => Interlocked.Read(ref _dispatchedFrameCount);
    public bool IsGpuReady => _gpuReady && !_disposed;
    public string LastStatus { get; private set; } = "uninitialized";

    /// <summary>Preloads <c>shockwave_refract.glsl</c> on the main thread. Safe no-op on headless/no-RD builds.</summary>
    public bool PreloadShaders()
    {
        if (DisplayServer.GetName() == "headless" || RenderingServer.GetRenderingDevice() is null)
        {
            Enabled = false;
            LastStatus = "headless";
            return false;
        }

        _shaderFile ??= GD.Load<RDShaderFile>("res://assets/shaders/shockwave_refract.glsl");
        if (_shaderFile is null)
        {
            GD.PushError("[shockwave] Failed to load res://assets/shaders/shockwave_refract.glsl.");
            Enabled = false;
            LastStatus = "shader_load_failed";
            return false;
        }
        LastStatus = "preloaded";
        return true;
    }

    public void SetQualityPreset(GraphicsQualityPreset preset)
    {
        _quality = preset;
        if (preset == GraphicsQualityPreset.Low)
        {
            ClearWaves();
        }
    }

    /// <summary>Updates active optical shockwaves from the main thread (0 B/frame).</summary>
    public void UpdateWaves(
        ReadOnlySpan<ShockwaveRefractionWave> waves,
        Vector3 sunDirWorld,
        Color sunColorSrgb,
        float sunEnergyRatio)
    {
        if (_disposed || _useSpatialFallback || _quality == GraphicsQualityPreset.Low || waves.Length <= 0)
        {
            ClearWaves();
            return;
        }

        int count = Math.Min(waves.Length, MaxWaves);
        Color sunLin = sunColorSrgb.SrgbToLinear();
        Vector3 sunN = sunDirWorld.LengthSquared() > 1e-6f
            ? sunDirWorld.Normalized()
            : new Vector3(-0.426f, 0.669f, 0.609f);
        float energyRatio = Math.Clamp(float.IsFinite(sunEnergyRatio) ? sunEnergyRatio : 1.0f, 0.04f, 2.5f);

        lock (_stateLock)
        {
            for (int i = 0; i < count; i++)
            {
                _pendingWaves[i] = waves[i];
            }
            _pendingWaveCount = count;
            _pendingSunDir = sunN;
            _pendingSunColorLinear = sunLin;
            _pendingSunEnergyRatio = energyRatio;
        }
        _volatileWaveCount = count;
    }

    public void ClearWaves()
    {
        if (_volatileWaveCount == 0) return;
        lock (_stateLock) { _pendingWaveCount = 0; }
        _volatileWaveCount = 0;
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
        if (_disposed) return;
        _disposed = true;
        _volatileWaveCount = 0;
        lock (_stateLock) { _pendingWaveCount = 0; }

        RenderingDevice? rd = _rd;
        if (rd is null) return;

        _cachedColorLayer = default;
        _cachedDepthLayer = default;
        _cachedUniformSet = default;
        _cachedCopyUniformSet = default;
        FreeRid(rd, _colorCopyTex);
        _colorCopyTex = default;
        DrainRetiredTextures(rd, forceAll: true);
        FreeRid(rd, _pipelineRid);
        FreeRid(rd, _shaderRid);
        FreeRid(rd, _copyPipelineRid);
        FreeRid(rd, _copyShaderRid);
        FreeRid(rd, _uboRid);
        FreeRid(rd, _samplerClampLinear);
        FreeRid(rd, _samplerClampNearest);
        _pipelineRid = default;
        _shaderRid = default;
        _copyPipelineRid = default;
        _copyShaderRid = default;
        _uboRid = default;
        _samplerClampLinear = default;
        _samplerClampNearest = default;
        _gpuReady = false;
    }

    public override void _RenderCallback(int effectCallbackType, RenderData renderData)
    {
        FrameWrappers.Begin(renderData);
        if (!Enabled
            || _disposed
            || _useSpatialFallback
            || _quality == GraphicsQualityPreset.Low
            || _volatileWaveCount <= 0
            || effectCallbackType != (int)EffectCallbackTypeEnum.PostTransparent)
        {
            return;
        }

        int waveCount;
        Vector3 sunDirWorld;
        Color sunColorLin;
        float sunEnergyRatio;
        lock (_stateLock)
        {
            waveCount = Math.Min(_pendingWaveCount, MaxWaves);
            if (waveCount <= 0) return;
            for (int i = 0; i < waveCount; i++)
            {
                _renderWaves[i] = _pendingWaves[i];
            }
            sunDirWorld = _pendingSunDir;
            sunColorLin = _pendingSunColorLinear;
            sunEnergyRatio = _pendingSunEnergyRatio;
        }

        if (renderData is not RenderDataRD rdData
            || rdData.GetRenderSceneBuffers() is not RenderSceneBuffersRD sceneBuffers
            || FrameWrappers.SceneOf(rdData) is not { } sceneData)
        {
            return;
        }

        Vector2I fullSize = sceneBuffers.GetInternalSize();
        if (fullSize.X < 256 || fullSize.Y < 144 || sceneBuffers.GetViewCount() == 0)
        {
            return;
        }

        RenderingDevice? rd = RenderingServer.GetRenderingDevice();
        if (rd is null || !EnsureGpuInitialized(rd)) return;

        _frameIndex++;
        DrainRetiredTextures(rd, forceAll: false);

        // PostTransparent compute operates on resolved single-sample HDR color + resolved reverse-Z depth.
        Rid colorLayer = sceneBuffers.GetColorLayer(0, false);
        Rid depthLayer = sceneBuffers.GetDepthLayer(0, false);
        if (!colorLayer.IsValid || !depthLayer.IsValid)
        {
            LogSkipOnce("invalid_layer_rid");
            return;
        }

        RDTextureFormat? colorFmt = rd.TextureGetFormat(colorLayer);
        if (colorFmt is null
            || colorFmt.Samples != RenderingDevice.TextureSamples.Samples1
            || (colorFmt.UsageBits & RenderingDevice.TextureUsageBits.StorageBit) == 0)
        {
            LogSkipOnce($"unsupported_color_fmt(samples={colorFmt?.Samples},usage={colorFmt?.UsageBits})");
            return;
        }

        bool canDmaCopy = (colorFmt.UsageBits & RenderingDevice.TextureUsageBits.CanCopyFromBit) != 0;
        bool canComputeCopy = !canDmaCopy
            && _copyPipelineRid.IsValid
            && (colorFmt.UsageBits & RenderingDevice.TextureUsageBits.SamplingBit) != 0;
        if (!canDmaCopy && !canComputeCopy)
        {
            LogSkipOnce($"no_copy_path(usage={colorFmt.UsageBits})");
            return;
        }

        if (!EnsureColorCopyTexture(rd, fullSize, colorFmt.Format)) return;

        Transform3D camTransform = sceneData.GetCamTransform();
        Transform3D viewXform = camTransform.AffineInverse();
        Projection invProj = AlignVulkanProjectionY(sceneData.GetViewProjection(0)).Inverse();
        Vector3 sunView = viewXform.Basis * sunDirWorld;
        sunView = sunView.LengthSquared() > 1e-6f ? sunView.Normalized() : Vector3.Up;

        PackUniformBuffer(in invProj, fullSize, sunView, sunColorLin, sunEnergyRatio, in viewXform, waveCount);
        rd.BufferUpdate(_uboRid, 0, (uint)_uboBytes.Length, _uboBytes);

        if (!_cachedUniformSet.IsValid
            || !rd.UniformSetIsValid(_cachedUniformSet)
            || colorLayer != _cachedColorLayer
            || depthLayer != _cachedDepthLayer)
        {
            _cachedColorLayer = colorLayer;
            _cachedDepthLayer = depthLayer;
            Godot.Collections.Array<RDUniform> uniforms =
            [
                MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                MakeSamplerTextureUniform(1, _samplerClampLinear, _colorCopyTex),
                MakeSamplerTextureUniform(2, _samplerClampNearest, depthLayer),
                MakeUniform(RenderingDevice.UniformType.Image, 3, colorLayer),
            ];
            _cachedUniformSet = UniformSetCacheRD.GetCache(_shaderRid, 0, uniforms);
            _cachedCopyUniformSet = default;
        }

        if (!_cachedUniformSet.IsValid) return;

        uint groupsX = (uint)((fullSize.X + 7) / 8);
        uint groupsY = (uint)((fullSize.Y + 7) / 8);

        if (canDmaCopy)
        {
            rd.TextureCopy(
                colorLayer, _colorCopyTex,
                Vector3.Zero, Vector3.Zero, new Vector3(fullSize.X, fullSize.Y, 1.0f),
                0, 0, 0, 0);
        }

        long computeList = rd.ComputeListBegin();
        if (!canDmaCopy)
        {
            if (!_cachedCopyUniformSet.IsValid || !rd.UniformSetIsValid(_cachedCopyUniformSet))
            {
                Godot.Collections.Array<RDUniform> copyUniforms =
                [
                    MakeSamplerTextureUniform(0, _samplerClampNearest, colorLayer),
                    MakeUniform(RenderingDevice.UniformType.Image, 1, _colorCopyTex),
                ];
                _cachedCopyUniformSet = UniformSetCacheRD.GetCache(_copyShaderRid, 0, copyUniforms);
            }
            rd.ComputeListBindComputePipeline(computeList, _copyPipelineRid);
            rd.ComputeListBindUniformSet(computeList, _cachedCopyUniformSet, 0);
            rd.ComputeListDispatch(computeList, groupsX, groupsY, 1);
            rd.ComputeListAddBarrier(computeList);
        }

        rd.ComputeListBindComputePipeline(computeList, _pipelineRid);
        rd.ComputeListBindUniformSet(computeList, _cachedUniformSet, 0);
        rd.ComputeListDispatch(computeList, groupsX, groupsY, 1);
        rd.ComputeListEnd();

        Interlocked.Increment(ref _dispatchedFrameCount);
        if (!_loggedFirstDispatch)
        {
            _loggedFirstDispatch = true;
            LastStatus = canDmaCopy ? "active_dma_copy" : "active_compute_copy";
            GD.Print($"[shockwave] active: {fullSize.X}x{fullSize.Y} fmt={colorFmt.Format} msaa={sceneBuffers.GetMsaa3D()} copy={(canDmaCopy ? "dma" : "compute")}");
        }
    }

    private void LogSkipOnce(string reason)
    {
        if (_loggedSkipReason) return;
        _loggedSkipReason = true;
        LastStatus = reason;
        GD.PushWarning($"[shockwave] skipping compute refraction: {reason}");
    }

    private void PackUniformBuffer(
        in Projection invProj, Vector2I fullSize, Vector3 sunView,
        Color sunColorLin, float sunEnergyRatio, in Transform3D viewXform, int waveCount)
    {
        Span<float> f = MemoryMarshal.Cast<byte, float>(_uboBytes.AsSpan());
        int o = 0;

        WriteMat4(f, ref o, in invProj);
        f[o++] = fullSize.X;
        f[o++] = fullSize.Y;
        f[o++] = 1.0f / Math.Max(fullSize.X, 1);
        f[o++] = 1.0f / Math.Max(fullSize.Y, 1);

        f[o++] = sunView.X;
        f[o++] = sunView.Y;
        f[o++] = sunView.Z;
        f[o++] = waveCount;

        f[o++] = sunColorLin.R;
        f[o++] = sunColorLin.G;
        f[o++] = sunColorLin.B;
        f[o++] = sunEnergyRatio;

        // Scale pixel displacement proportionally with vertical resolution so 4K matches 1080p angular warp.
        float resScale = Math.Clamp(fullSize.Y / 1080.0f, 0.75f, 2.25f);
        for (int i = 0; i < MaxWaves; i++)
        {
            if (i < waveCount)
            {
                ref readonly ShockwaveRefractionWave w = ref _renderWaves[i];
                Vector3 cv = viewXform * w.CenterRenderPos;
                f[o++] = cv.X; f[o++] = cv.Y; f[o++] = cv.Z; f[o++] = w.RadiusM;
                f[o++] = w.ShellThicknessM;
                f[o++] = Math.Clamp(w.PeakRefractPx * resScale, 0.0f, 28.0f);
                f[o++] = w.OpacityFade;
                f[o++] = w.GlintStrength;
            }
            else
            {
                f[o++] = 0.0f; f[o++] = 0.0f; f[o++] = 0.0f; f[o++] = 0.0f;
                f[o++] = 0.0f; f[o++] = 0.0f; f[o++] = 0.0f; f[o++] = 0.0f;
            }
        }
    }

    private bool EnsureGpuInitialized(RenderingDevice rd)
    {
        if (_gpuReady) return true;
        if (_gpuInitAttempted) return false;
        _gpuInitAttempted = true;
        _rd = rd;

        if (_shaderFile is null)
        {
            GD.PushError("[shockwave] PreloadShaders() was not called before GPU init.");
            return false;
        }

        RDShaderSpirV? spirv = _shaderFile.GetSpirV();
        if (spirv is null || !string.IsNullOrEmpty(spirv.CompileErrorCompute))
        {
            GD.PushError($"[shockwave] Compute SPIR-V error: {spirv?.CompileErrorCompute ?? _shaderFile.BaseError}");
            return false;
        }

        _shaderRid = rd.ShaderCreateFromSpirV(spirv);
        if (!_shaderRid.IsValid) return false;
        _pipelineRid = rd.ComputePipelineCreate(_shaderRid);
        if (!_pipelineRid.IsValid)
        {
            FreeRid(rd, _shaderRid);
            _shaderRid = default;
            return false;
        }

        // Compile tiny compute-copy fallback for resolved MSAA color targets lacking CanCopyFromBit.
        using var copySrc = new RDShaderSource
        {
            Language = RenderingDevice.ShaderLanguage.Glsl,
            SourceCompute = ComputeCopyGlsl,
        };
        using RDShaderSpirV? copySpirv = rd.ShaderCompileSpirVFromSource(copySrc);
        if (copySpirv is not null && string.IsNullOrEmpty(copySpirv.CompileErrorCompute))
        {
            _copyShaderRid = rd.ShaderCreateFromSpirV(copySpirv);
            if (_copyShaderRid.IsValid)
            {
                _copyPipelineRid = rd.ComputePipelineCreate(_copyShaderRid);
            }
        }

        _samplerClampLinear = CreateSampler(rd, RenderingDevice.SamplerFilter.Linear);
        _samplerClampNearest = CreateSampler(rd, RenderingDevice.SamplerFilter.Nearest);
        _uboRid = rd.UniformBufferCreate((uint)UboSizeBytes, _uboBytes);
        _gpuReady = _pipelineRid.IsValid && _uboRid.IsValid
            && _samplerClampLinear.IsValid && _samplerClampNearest.IsValid;
        return _gpuReady;
    }

    private bool EnsureColorCopyTexture(RenderingDevice rd, Vector2I fullSize, RenderingDevice.DataFormat format)
    {
        if (_colorCopyTex.IsValid && _cachedSize == fullSize && _cachedFormat == format) return true;

        if (_colorCopyTex.IsValid)
        {
            _retiredTextures.Add((_colorCopyTex, _frameIndex + RetiredTextureGraceFrames));
            _colorCopyTex = default;
        }

        _cachedUniformSet = default;
        _cachedCopyUniformSet = default;
        _cachedColorLayer = default;
        _cachedDepthLayer = default;
        _cachedSize = fullSize;
        _cachedFormat = format;

        var fmt = new RDTextureFormat
        {
            TextureType = RenderingDevice.TextureType.Type2D,
            Width = (uint)fullSize.X,
            Height = (uint)fullSize.Y,
            Depth = 1,
            ArrayLayers = 1,
            Mipmaps = 1,
            Format = format,
            Samples = RenderingDevice.TextureSamples.Samples1,
            UsageBits = RenderingDevice.TextureUsageBits.SamplingBit
                | RenderingDevice.TextureUsageBits.StorageBit
                | RenderingDevice.TextureUsageBits.CanCopyToBit,
        };
        _colorCopyTex = rd.TextureCreate(fmt, new RDTextureView());
        return _colorCopyTex.IsValid;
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

    private static Projection AlignVulkanProjectionY(Projection proj)
    {
        if (proj.Y.Y > 0.0f)
        {
            proj.X = new Vector4(proj.X.X, -proj.X.Y, proj.X.Z, proj.X.W);
            proj.Y = new Vector4(proj.Y.X, -proj.Y.Y, proj.Y.Z, proj.Y.W);
            proj.Z = new Vector4(proj.Z.X, -proj.Z.Y, proj.Z.Z, proj.Z.W);
            proj.W = new Vector4(proj.W.X, -proj.W.Y, proj.W.Z, proj.W.W);
        }
        return proj;
    }

    private static void WriteMat4(Span<float> dst, ref int o, in Projection m)
    {
        dst[o++] = m.X.X; dst[o++] = m.X.Y; dst[o++] = m.X.Z; dst[o++] = m.X.W;
        dst[o++] = m.Y.X; dst[o++] = m.Y.Y; dst[o++] = m.Y.Z; dst[o++] = m.Y.W;
        dst[o++] = m.Z.X; dst[o++] = m.Z.Y; dst[o++] = m.Z.Z; dst[o++] = m.Z.W;
        dst[o++] = m.W.X; dst[o++] = m.W.Y; dst[o++] = m.W.Z; dst[o++] = m.W.W;
    }

    private static Rid CreateSampler(RenderingDevice rd, RenderingDevice.SamplerFilter filter) =>
        rd.SamplerCreate(new RDSamplerState
        {
            MinFilter = filter, MagFilter = filter, MipFilter = filter,
            RepeatU = RenderingDevice.SamplerRepeatMode.ClampToEdge,
            RepeatV = RenderingDevice.SamplerRepeatMode.ClampToEdge,
            RepeatW = RenderingDevice.SamplerRepeatMode.ClampToEdge,
        });

    private static RDUniform MakeUniform(RenderingDevice.UniformType type, int binding, Rid rid)
    {
        var u = new RDUniform { UniformType = type, Binding = binding };
        u.AddId(rid);
        return u;
    }

    private static RDUniform MakeSamplerTextureUniform(int binding, Rid sampler, Rid texture)
    {
        var u = new RDUniform { UniformType = RenderingDevice.UniformType.SamplerWithTexture, Binding = binding };
        u.AddId(sampler);
        u.AddId(texture);
        return u;
    }

    private static void FreeRid(RenderingDevice rd, Rid rid)
    {
        if (rid.IsValid) rd.FreeRid(rid);
    }
}
