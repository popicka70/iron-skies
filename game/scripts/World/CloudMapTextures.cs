using System;
using System.Runtime.InteropServices;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Cloud maps on the graphics card (spec 0082 step 10). Each map has three layers in a ring; one strip
/// per frame is copied into the layer that is not shown. A small compute pass mixes the two shown time
/// steps into the textures that the cloud shaders read. Render thread only. About 37 MB.
/// </summary>
internal sealed class CloudMapTextures
{
    private const int LayersPerMap = 3;
    private const int Maps = 2; // near, far
    private const int RegionalLayers = 2; // types, matter
    private const float BlendStep = 1.0f / 64.0f;
    private const RenderingDevice.DataFormat Format = RenderingDevice.DataFormat.R16G16B16A16Sfloat;

    [StructLayout(LayoutKind.Sequential)]
    private struct MixParams
    {
        public Vector2 ShiftFrom;
        public float Blend;
        public int Size;
        public int LayerFrom;
        public int LayerTo;
        public int LayerShown;
        public int Pad;
    }

    private readonly RenderingDevice _rd;
    private readonly Rid _shader, _pipeline, _sampler;
    private readonly Rid _strip, _regionalStrip, _rainStrip;
    private readonly Rid _steps0, _steps1, _stepsRegional, _stepsRain;
    private readonly Rid _set0, _set1, _setRegional, _setRain;
    private readonly float[] _shownBlend = [-1.0f, -1.0f];
    private int _generation;

    public CloudMapTextures(RenderingDevice rd, Rid shader)
    {
        _rd = rd;
        _shader = shader;
        _pipeline = rd.ComputePipelineCreate(shader);
        _sampler = rd.SamplerCreate(new RDSamplerState
        {
            MinFilter = RenderingDevice.SamplerFilter.Linear,
            MagFilter = RenderingDevice.SamplerFilter.Linear,
        });
        const RenderingDevice.TextureUsageBits Strip =
            RenderingDevice.TextureUsageBits.CanUpdateBit | RenderingDevice.TextureUsageBits.CanCopyFromBit;
        const RenderingDevice.TextureUsageBits Steps =
            RenderingDevice.TextureUsageBits.SamplingBit | RenderingDevice.TextureUsageBits.CanCopyToBit;
        const RenderingDevice.TextureUsageBits Shown =
            RenderingDevice.TextureUsageBits.SamplingBit | RenderingDevice.TextureUsageBits.StorageBit;
        _strip = Create(CloudMap.Size, CloudMap.StripRows, 1, Strip);
        _regionalStrip = Create(CloudMap.RegionalSize, CloudMap.RegionalSize, 1, Strip);
        _rainStrip = Create(CloudMap.RainSize, CloudMap.RainSize, 1, Strip);
        _steps0 = Create(CloudMap.Size, CloudMap.Size, Maps * LayersPerMap, Steps);
        _steps1 = Create(CloudMap.Size, CloudMap.Size, Maps * LayersPerMap, Steps);
        _stepsRegional = Create(CloudMap.RegionalSize, CloudMap.RegionalSize, RegionalLayers * LayersPerMap, Steps);
        _stepsRain = Create(CloudMap.RainSize, CloudMap.RainSize, Maps * LayersPerMap, Steps);
        Shown0 = Create(CloudMap.Size, CloudMap.Size, Maps, Shown);
        Shown1 = Create(CloudMap.Size, CloudMap.Size, Maps, Shown);
        ShownRegional = Create(CloudMap.RegionalSize, CloudMap.RegionalSize, RegionalLayers, Shown);
        ShownRain = Create(CloudMap.RainSize, CloudMap.RainSize, Maps, Shown);
        _set0 = CreateSet(_steps0, Shown0);
        _set1 = CreateSet(_steps1, Shown1);
        _setRegional = CreateSet(_stepsRegional, ShownRegional);
        _setRain = CreateSet(_stepsRain, ShownRain);
    }

    /// <summary>Rim distance, base and top of the low deck, storm weight. Layer 0 is the near map, layer 1 the far one.</summary>
    public Rid Shown0 { get; }

    /// <summary>Rim distance, base and top of the middle deck, rim distance of the high deck.</summary>
    public Rid Shown1 { get; }

    /// <summary>Over the window of the far map: types and wind direction, then extinction and cell size.</summary>
    public Rid ShownRegional { get; }

    /// <summary>Rain in mm per hour and the height of its cloud base, near and far map.</summary>
    public Rid ShownRain { get; }

    /// <summary>
    /// Loads the next strip, moves on in time and mixes again when that is visible. The caller holds the
    /// gate of the cache. True when the shown maps changed.
    /// </summary>
    public bool Refresh(CloudMapCache cache, double timeSec)
    {
        if (cache.Near is not { } near || cache.Far is not { } far)
        {
            return false;
        }

        if (_generation != cache.Generation)
        {
            _generation = cache.Generation;
            _shownBlend.AsSpan().Fill(-1.0f);
            while (UploadStrip(near, 0) | UploadStrip(far, 1))
            {
            }
        }

        // One strip per frame: half a megabyte.
        _ = UploadStrip(near, 0) || UploadStrip(far, 1);
        return Mix(near, 0, timeSec) | Mix(far, 1, timeSec);
    }

    public void Free()
    {
        foreach (Rid rid in (ReadOnlySpan<Rid>)[
            _set0, _set1, _setRegional, _setRain, _pipeline, _shader, _sampler, _strip, _regionalStrip, _rainStrip,
            _steps0, _steps1, _stepsRegional, _stepsRain, Shown0, Shown1, ShownRegional, ShownRain])
        {
            if (rid.IsValid)
            {
                _rd.FreeRid(rid);
            }
        }
    }

    private bool UploadStrip(CloudMap map, int index)
    {
        if (map.UploadLayer < 0)
        {
            return false;
        }

        uint layer = (uint)(index * LayersPerMap + map.UploadLayer);
        const int Bytes = CloudMap.Size * CloudMap.StripRows * CloudMap.BytesPerTexel;
        int offset = map.UploadRow * CloudMap.Size * CloudMap.BytesPerTexel;
        var to = new Vector3(0.0f, map.UploadRow, 0.0f);
        var size = new Vector3(CloudMap.Size, CloudMap.StripRows, 1.0f);
        _rd.TextureUpdate(_strip, 0, map.Texels0.AsSpan(offset, Bytes));
        _rd.TextureCopy(_strip, _steps0, Vector3.Zero, to, size, 0, 0, 0, layer);
        _rd.TextureUpdate(_strip, 0, map.Texels1.AsSpan(offset, Bytes));
        _rd.TextureCopy(_strip, _steps1, Vector3.Zero, to, size, 0, 0, 0, layer);
        if (map.UploadRow == 0)
        {
            _rd.TextureUpdate(_rainStrip, 0, map.Rain);
            _rd.TextureCopy(
                _rainStrip, _stepsRain, Vector3.Zero, Vector3.Zero,
                new Vector3(CloudMap.RainSize, CloudMap.RainSize, 1.0f), 0, 0, 0, layer);
        }

        if (index == 1 && map.UploadRow == 0)
        {
            for (int i = 0; i < RegionalLayers; i++)
            {
                _rd.TextureUpdate(_regionalStrip, 0, i == 0 ? map.Regional : map.RegionalMatter);
                _rd.TextureCopy(
                    _regionalStrip, _stepsRegional, Vector3.Zero, Vector3.Zero,
                    new Vector3(CloudMap.RegionalSize, CloudMap.RegionalSize, 1.0f), 0, 0, 0,
                    (uint)(i * LayersPerMap + map.UploadLayer));
            }
        }

        map.StripUploaded();
        return true;
    }

    private bool Mix(CloudMap map, int index, double timeSec)
    {
        if (map.Rotate(timeSec))
        {
            _shownBlend[index] = -1.0f;
        }

        float blend = map.Blend(timeSec);
        float shown = _shownBlend[index];
        if (shown == blend || (shown >= 0.0f && blend < 1.0f && Math.Abs(blend - shown) < BlendStep))
        {
            return false;
        }

        _shownBlend[index] = blend;
        var p = new MixParams
        {
            ShiftFrom = new Vector2(
                (float)((map.To.CenterEastM - map.From.CenterEastM) / map.ExtentM),
                (float)((map.To.CenterNorthM - map.From.CenterNorthM) / map.ExtentM)),
            Blend = blend,
            Size = CloudMap.Size,
            LayerFrom = index * LayersPerMap + map.From.Layer,
            LayerTo = index * LayersPerMap + map.To.Layer,
            LayerShown = index,
        };
        long list = _rd.ComputeListBegin();
        _rd.ComputeListBindComputePipeline(list, _pipeline);
        Dispatch(list, _set0, in p);
        Dispatch(list, _set1, in p);
        p.Size = CloudMap.RainSize;
        Dispatch(list, _setRain, in p);
        if (index == 1)
        {
            for (int i = 0; i < RegionalLayers; i++)
            {
                (p.Size, p.LayerFrom, p.LayerTo, p.LayerShown) =
                    (CloudMap.RegionalSize, i * LayersPerMap + map.From.Layer, i * LayersPerMap + map.To.Layer, i);
                Dispatch(list, _setRegional, in p);
            }
        }

        _rd.ComputeListEnd();
        return true;
    }

    private void Dispatch(long list, Rid set, in MixParams p)
    {
        ReadOnlySpan<byte> bytes = MemoryMarshal.AsBytes(new ReadOnlySpan<MixParams>(in p));
        _rd.ComputeListBindUniformSet(list, set, 0);
        _rd.ComputeListSetPushConstant(list, bytes, (uint)bytes.Length);
        uint groups = (uint)((p.Size + 7) / 8);
        _rd.ComputeListDispatch(list, groups, groups, 1);
    }

    private Rid Create(int width, int height, int layers, RenderingDevice.TextureUsageBits usage) =>
        _rd.TextureCreate(
            new RDTextureFormat
            {
                TextureType = usage.HasFlag(RenderingDevice.TextureUsageBits.CanUpdateBit)
                    ? RenderingDevice.TextureType.Type2D
                    : RenderingDevice.TextureType.Type2DArray,
                Width = (uint)width,
                Height = (uint)height,
                Depth = 1,
                ArrayLayers = (uint)layers,
                Mipmaps = 1,
                Format = Format,
                UsageBits = usage,
            },
            new RDTextureView());

    private Rid CreateSet(Rid steps, Rid shown)
    {
        var source = new RDUniform { UniformType = RenderingDevice.UniformType.SamplerWithTexture, Binding = 0 };
        source.AddId(_sampler);
        source.AddId(steps);
        var target = new RDUniform { UniformType = RenderingDevice.UniformType.Image, Binding = 1 };
        target.AddId(shown);
        return _rd.UniformSetCreate([source, target], _shader, 0);
    }
}
