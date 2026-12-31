using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game.World;

/// <summary>
/// Godot 4.7 Forward+ <c>PostTransparent</c> <see cref="CompositorEffect"/> running
/// <c>res://assets/shaders/optical_finish.glsl</c> (Spec 0154, ADR-0067).
/// Applies lightweight perceptual-space contrast-adaptive sharpening (strictly halo-clamped and
/// anti-shimmer gated) plus subtle exterior-only optical vignetting (5-7% perceptual corner
/// falloff, 0% in cockpit view). Disabled cleanly on <see cref="GraphicsQualityPreset.Low"/> and
/// with <c>--no-optical-finish</c> (0 ms / 0 copies / 0 dispatches), skips &lt; 256×144
/// SubViewports (rear-view mirror), handles MSAA resolved targets without <c>CanCopyFromBit</c>
/// via a single-list compute snapshot copy, allocates 0 B/frame, and defer-retires RD RIDs by 6 frames.
/// </summary>
[GlobalClass]
public sealed partial class OpticalFinishCompositorEffect : CompositorEffect
{
    private const int UboSizeBytes = 32; // std140: 2 * vec4
    private const int RetiredTextureGraceFrames = 6;

    // Linear corner darkening (~13.5% linear ≈ ~6.3% perceptual display falloff after AgX).
    private const float ExteriorVignetteLinear = 0.135f;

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

    private static volatile int s_globalQuality = (int)GraphicsQualityPreset.High;
    private static volatile int s_globalInteriorView = 1;
    private static volatile int s_globalForceDisabled;

    private readonly byte[] _uboBytes = new byte[UboSizeBytes];
    private readonly List<(Rid Rid, int RetireFrame)> _retiredTextures = new();

    private long _dispatchedFrameCount;
    private bool _disposed;
    private bool _loggedFirstDispatch;
    private bool _loggedSkipReason;
    private bool _repeatable;
    private float _smoothedExteriorWeight;
    private bool _hasSmoothedWeight;

    private RDShaderFile? _shaderFile;
    private RenderingDevice? _rd;
    private bool _gpuInitAttempted;
    private bool _gpuReady;
    private Rid _shaderRid;
    private Rid _pipelineRid;
    private Rid _copyShaderRid;
    private Rid _copyPipelineRid;
    private Rid _samplerClampNearest;
    private Rid _uboRid;

    private Vector2I _cachedSize;
    private RenderingDevice.DataFormat _cachedFormat = RenderingDevice.DataFormat.Max;
    private Rid _cachedFormatColorLayer;
    private Vector2I _cachedFormatSize;
    private bool _cachedColorLayerValid;
    private bool _cachedCanDmaCopy;
    private bool _cachedCanComputeCopy;
    private RenderingDevice.DataFormat _cachedColorFormat = RenderingDevice.DataFormat.Max;
    private Rid _colorCopyTex;
    private Rid _cachedColorLayer;
    private Rid _cachedUniformSet;
    private Rid _cachedCopyUniformSet;
    private int _frameIndex;

    public OpticalFinishCompositorEffect()
    {
        EffectCallbackType = EffectCallbackTypeEnum.PostTransparent;
        AccessResolvedColor = true;
        AccessResolvedDepth = false;
        NeedsMotionVectors = false;
        NeedsNormalRoughness = false;
        NeedsSeparateSpecular = false;
        Enabled = true;
    }

    public long DispatchedFrameCount => Interlocked.Read(ref _dispatchedFrameCount);
    public bool IsGpuReady => _gpuReady && !_disposed;
    public string LastStatus { get; private set; } = "uninitialized";

    /// <summary>Updates the active quality preset from <see cref="GraphicsQualityApplier.Apply"/> (0 B/frame).</summary>
    public static void SetGlobalQualityPreset(GraphicsQualityPreset preset) =>
        s_globalQuality = (int)preset;

    /// <summary>
    /// Updates whether the primary camera is inside a cockpit/crew interior station (0 B/frame).
    /// Vignette fades strictly to 0% inside cockpit views so instruments stay unobstructed.
    /// </summary>
    public static void UpdateCameraInterior(bool inInteriorStation) =>
        s_globalInteriorView = inInteriorStation ? 1 : 0;

    /// <summary>Diagnostic override for <c>--no-optical-finish</c> and <c>--gpu-sweep</c> A/B timing.</summary>
    public static void SetForceDisabled(bool disabled) =>
        s_globalForceDisabled = disabled ? 1 : 0;

    /// <summary>Preloads <c>optical_finish.glsl</c> on the main thread. Safe no-op on headless/no-RD builds.</summary>
    public bool PreloadShaders()
    {
        string[] userArgs = OS.GetCmdlineUserArgs();
        bool cliDisabled = Array.IndexOf(userArgs, "--no-optical-finish") >= 0;
        _repeatable = Array.IndexOf(userArgs, "--frame-dump") >= 0;
        if (cliDisabled)
        {
            s_globalForceDisabled = 1;
        }
        else
        {
            s_globalForceDisabled = 0;
        }

        if (DisplayServer.GetName() == "headless" || RenderingServer.GetRenderingDevice() is null)
        {
            Enabled = false;
            LastStatus = "headless";
            return false;
        }

        _shaderFile ??= GD.Load<RDShaderFile>("res://assets/shaders/optical_finish.glsl");
        if (_shaderFile is null)
        {
            GD.PushError("[optical-finish] Failed to load res://assets/shaders/optical_finish.glsl.");
            Enabled = false;
            LastStatus = "shader_load_failed";
            return false;
        }

        LastStatus = cliDisabled ? "disabled_cli" : "preloaded";
        return true;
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
        RenderingDevice? rd = _rd;
        if (rd is null)
        {
            return;
        }

        _cachedColorLayer = default;
        _cachedFormatColorLayer = default;
        _cachedFormatSize = default;
        _cachedColorLayerValid = false;
        _cachedCanDmaCopy = false;
        _cachedCanComputeCopy = false;
        _cachedColorFormat = RenderingDevice.DataFormat.Max;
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
        FreeRid(rd, _samplerClampNearest);
        _pipelineRid = default;
        _shaderRid = default;
        _copyPipelineRid = default;
        _copyShaderRid = default;
        _uboRid = default;
        _samplerClampNearest = default;
        _gpuReady = false;
    }

    public override void _RenderCallback(int effectCallbackType, RenderData renderData)
    {
        FrameWrappers.Begin(renderData);
        if (!Enabled
            || _disposed
            || s_globalForceDisabled != 0
            || effectCallbackType != (int)EffectCallbackTypeEnum.PostTransparent)
        {
            return;
        }

        var quality = (GraphicsQualityPreset)s_globalQuality;
        float casStrength = CasStrengthForPreset(quality);
        if (casStrength <= 0.0f)
        {
            return;
        }

        if (renderData is not RenderDataRD rdData
            || rdData.GetRenderSceneBuffers() is not RenderSceneBuffersRD sceneBuffers)
        {
            return;
        }

        // Skip rear-view mirror and tiny auxiliary SubViewports.
        Vector2I fullSize = sceneBuffers.GetInternalSize();
        if (fullSize.X < 256 || fullSize.Y < 144 || sceneBuffers.GetViewCount() == 0)
        {
            return;
        }

        RenderingDevice? rd = RenderingServer.GetRenderingDevice();
        if (rd is null || !EnsureGpuInitialized(rd))
        {
            return;
        }

        _frameIndex++;
        DrainRetiredTextures(rd, forceAll: false);

        Rid colorLayer = sceneBuffers.GetColorLayer(0, false);
        if (!colorLayer.IsValid)
        {
            LogSkipOnce("invalid_color_layer_rid");
            return;
        }

        if (colorLayer != _cachedFormatColorLayer || fullSize != _cachedFormatSize)
        {
            _cachedFormatColorLayer = colorLayer;
            _cachedFormatSize = fullSize;
            _cachedColorLayerValid = false;
            _cachedCanDmaCopy = false;
            _cachedCanComputeCopy = false;
            _cachedColorFormat = RenderingDevice.DataFormat.Max;

            using RDTextureFormat? colorFmt = rd.TextureGetFormat(colorLayer);
            if (colorFmt is null
                || colorFmt.Samples != RenderingDevice.TextureSamples.Samples1
                || (colorFmt.UsageBits & RenderingDevice.TextureUsageBits.StorageBit) == 0)
            {
                LogSkipOnce($"unsupported_color_fmt(samples={colorFmt?.Samples},usage={colorFmt?.UsageBits})");
                return;
            }

            bool dma = (colorFmt.UsageBits & RenderingDevice.TextureUsageBits.CanCopyFromBit) != 0;
            bool compute = !dma
                && _copyPipelineRid.IsValid
                && (colorFmt.UsageBits & RenderingDevice.TextureUsageBits.SamplingBit) != 0;
            if (!dma && !compute)
            {
                LogSkipOnce($"no_copy_path(usage={colorFmt.UsageBits})");
                return;
            }

            _cachedColorFormat = colorFmt.Format;
            _cachedCanDmaCopy = dma;
            _cachedCanComputeCopy = compute;
            _cachedColorLayerValid = true;
        }

        if (!_cachedColorLayerValid || (!_cachedCanDmaCopy && !_cachedCanComputeCopy))
        {
            return;
        }

        bool canDmaCopy = _cachedCanDmaCopy;
        if (!EnsureColorCopyTexture(rd, fullSize, _cachedColorFormat))
        {
            return;
        }

        float targetExterior = s_globalInteriorView == 0 ? 1.0f : 0.0f;
        if (_repeatable || !_hasSmoothedWeight)
        {
            _smoothedExteriorWeight = targetExterior;
            _hasSmoothedWeight = true;
        }
        else
        {
            _smoothedExteriorWeight += (targetExterior - _smoothedExteriorWeight) * 0.18f;
            if (MathF.Abs(targetExterior - _smoothedExteriorWeight) < 0.002f)
            {
                _smoothedExteriorWeight = targetExterior;
            }
        }

        float vigStrength = ExteriorVignetteLinear * _smoothedExteriorWeight;
        float aspect = (float)fullSize.X / Math.Max(fullSize.Y, 1);
        float aspectXScale = Math.Clamp(aspect / 1.7777778f, 0.85f, 1.15f);

        Span<float> f = MemoryMarshal.Cast<byte, float>(_uboBytes.AsSpan());
        f[0] = fullSize.X;
        f[1] = fullSize.Y;
        f[2] = 1.0f / Math.Max(fullSize.X, 1);
        f[3] = 1.0f / Math.Max(fullSize.Y, 1);
        f[4] = casStrength;
        f[5] = vigStrength;
        f[6] = aspectXScale;
        f[7] = 0.0f;
        rd.BufferUpdate(_uboRid, 0, (uint)_uboBytes.Length, _uboBytes);

        if (!_cachedUniformSet.IsValid
            || !rd.UniformSetIsValid(_cachedUniformSet)
            || colorLayer != _cachedColorLayer)
        {
            _cachedColorLayer = colorLayer;
            Godot.Collections.Array<RDUniform> uniforms =
            [
                MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                MakeSamplerTextureUniform(1, _samplerClampNearest, _colorCopyTex),
                MakeUniform(RenderingDevice.UniformType.Image, 2, colorLayer),
            ];
            _cachedUniformSet = UniformSetCacheRD.GetCache(_shaderRid, 0, uniforms);
            _cachedCopyUniformSet = default;
        }

        if (!_cachedUniformSet.IsValid)
        {
            return;
        }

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
            GD.Print($"[optical-finish] active: {fullSize.X}x{fullSize.Y} fmt={_cachedColorFormat} msaa={sceneBuffers.GetMsaa3D()} copy={(canDmaCopy ? "dma" : "compute")}");
        }
    }

    private static float CasStrengthForPreset(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => 0.0f,
        GraphicsQualityPreset.Medium => 0.26f,
        GraphicsQualityPreset.High => 0.34f,
        GraphicsQualityPreset.Ultra => 0.38f,
        _ => 0.34f,
    };

    private void LogSkipOnce(string reason)
    {
        if (_loggedSkipReason)
        {
            return;
        }

        _loggedSkipReason = true;
        LastStatus = reason;
        GD.PushWarning($"[optical-finish] skipping optical finish pass: {reason}");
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

        if (_shaderFile is null)
        {
            GD.PushError("[optical-finish] PreloadShaders() was not called before GPU init.");
            return false;
        }

        RDShaderSpirV? spirv = _shaderFile.GetSpirV();
        if (spirv is null || !string.IsNullOrEmpty(spirv.CompileErrorCompute))
        {
            GD.PushError($"[optical-finish] Compute SPIR-V error: {spirv?.CompileErrorCompute ?? _shaderFile.BaseError}");
            return false;
        }

        _shaderRid = rd.ShaderCreateFromSpirV(spirv);
        if (!_shaderRid.IsValid)
        {
            return false;
        }

        _pipelineRid = rd.ComputePipelineCreate(_shaderRid);
        if (!_pipelineRid.IsValid)
        {
            FreeRid(rd, _shaderRid);
            _shaderRid = default;
            return false;
        }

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

        _samplerClampNearest = rd.SamplerCreate(new RDSamplerState
        {
            MinFilter = RenderingDevice.SamplerFilter.Nearest,
            MagFilter = RenderingDevice.SamplerFilter.Nearest,
            MipFilter = RenderingDevice.SamplerFilter.Nearest,
            RepeatU = RenderingDevice.SamplerRepeatMode.ClampToEdge,
            RepeatV = RenderingDevice.SamplerRepeatMode.ClampToEdge,
            RepeatW = RenderingDevice.SamplerRepeatMode.ClampToEdge,
        });
        _uboRid = rd.UniformBufferCreate((uint)UboSizeBytes, _uboBytes);
        _gpuReady = _pipelineRid.IsValid && _uboRid.IsValid && _samplerClampNearest.IsValid;
        return _gpuReady;
    }

    private bool EnsureColorCopyTexture(RenderingDevice rd, Vector2I fullSize, RenderingDevice.DataFormat format)
    {
        if (_colorCopyTex.IsValid && _cachedSize == fullSize && _cachedFormat == format)
        {
            return true;
        }

        if (_colorCopyTex.IsValid)
        {
            _retiredTextures.Add((_colorCopyTex, _frameIndex + RetiredTextureGraceFrames));
            _colorCopyTex = default;
        }

        _cachedUniformSet = default;
        _cachedCopyUniformSet = default;
        _cachedColorLayer = default;
        _cachedSize = fullSize;
        _cachedFormat = format;

        using var fmt = new RDTextureFormat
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
        using var view = new RDTextureView();
        _colorCopyTex = rd.TextureCreate(fmt, view);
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
        if (rid.IsValid)
        {
            rd.FreeRid(rid);
        }
    }
}
