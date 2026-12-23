using System;
using System.Runtime.InteropServices;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Manages the sliding <c>400 × 400 km</c> (<c>256 × 256</c> RGBA16F × 2) regional
/// weather field CPU staging buffers sampled from <see cref="WeatherPreset.SampleAt"/>
/// for <see cref="VolumetricCloudsCompositorEffect"/> (Spec 0028 Phase 2).
///
/// <para>Tex0 RGBA16F: <c>(low_cov, low_base_m, low_top_m, storm_weight)</c>.</para>
/// <para>Tex1 RGBA16F: <c>(mid_cov, mid_base_m, mid_top_m, high_cov)</c>.</para>
/// <para>Tex2 RGBA8: <c>(low_type, mid_type, high_type, flow_angle_deg / 360)</c> (Spec 0058 Phase 3).</para>
/// </summary>
internal sealed class VolumetricCloudWeatherField
{
    public const int TextureSize = 256;
    public const double FieldExtentMeters = 400_000.0;
    private const int CoarseGridSize = 128;
    private const double RecenterThresholdMeters = 45_000.0;
    private const double SynchronousThresholdMeters = 120_000.0; // a jump, such as a restart elsewhere

    // Regional maps turn slowly (SynopticFieldModel.AngularDriftRadPerSec: about 0.5 km per minute
    // 500 km from a low), so one rebuild per interval stays far below one 3 km coarse cell.
    internal const double RefreshIntervalSeconds = 30.0;

    // The published buffers are read by the renderer and by SampleAt; the other set is filled by a
    // worker. All members except the worker's own back buffer are guarded by the caller's lock.
    private Buffers _front = new();
    private Buffers _back = new();
    private readonly System.Threading.WaitCallback _refreshWork;
    private BuildRequest _request;
    private int _refreshState; // RefreshIdle, RefreshRunning, RefreshReady or RefreshFailed
    private bool _lastRefreshFailed;
    private int _generation;
    private double _sampledSimTimeSec;

    private const int RefreshIdle = 0;
    private const int RefreshRunning = 1;
    private const int RefreshReady = 2;
    private const int RefreshFailed = 3;

    private readonly record struct BuildRequest(
        WeatherPreset Preset, TerrainOrigin Origin, double CenterEastM, double CenterNorthM,
        double SimTimeSec, int Generation);

    private sealed class Buffers
    {
        public readonly Half[] Tex0Half = new Half[TextureSize * TextureSize * 4];
        public readonly Half[] Tex1Half = new Half[TextureSize * TextureSize * 4];
        public readonly byte[] Tex0Bytes = new byte[TextureSize * TextureSize * 4 * 2];
        public readonly byte[] Tex1Bytes = new byte[TextureSize * TextureSize * 4 * 2];
        public readonly byte[] Tex2Bytes = new byte[TextureSize * TextureSize * 4];

        // Coarse 128x128 scratch buffers (zero steady-state allocations).
        // Coarse2 stores (lowType, midType, highType, cosFlow) and Coarse2Sin stores sinFlow
        // so bilinear upsampling interpolates wind/shear flow angle circularly with zero wrap seam.
        public readonly float[] Coarse0 = new float[CoarseGridSize * CoarseGridSize * 4];
        public readonly float[] Coarse1 = new float[CoarseGridSize * CoarseGridSize * 4];
        public readonly float[] Coarse2 = new float[CoarseGridSize * CoarseGridSize * 4];
        public readonly float[] Coarse2Sin = new float[CoarseGridSize * CoarseGridSize];
        public float MaxCoverage;
        public float GlobalMinBaseMslM = 1_000.0f;
        public float GlobalMaxTopMslM = 4_000.0f;

        public void CopyHalfsToBytes()
        {
            MemoryMarshal.AsBytes(Tex0Half.AsSpan()).CopyTo(Tex0Bytes.AsSpan());
            MemoryMarshal.AsBytes(Tex1Half.AsSpan()).CopyTo(Tex1Bytes.AsSpan());
        }
    }

    private readonly Action<string> _reportError;

    public VolumetricCloudWeatherField(Action<string> reportError)
    {
        _reportError = reportError;
        _refreshWork = RunRefresh;
    }

    private WeatherPreset? _preset;
    private double _originEasting;
    private double _originNorthing;
    private double _centerEastM;
    private double _centerNorthM;
    private bool _hasSampled;
    private bool _isUniform;
    private bool _dirty;
    private CloudLayerSpec _uniformLow;
    private CloudLayerSpec _uniformMid;
    private CloudLayerSpec _uniformHigh;
    private double _uniformStormWeight;

    public double CenterEastM => _centerEastM;
    public double CenterNorthM => _centerNorthM;
    public float MaxCoverage => _front.MaxCoverage;
    public float GlobalMinBaseMslM => _front.GlobalMinBaseMslM;
    public float GlobalMaxTopMslM => _front.GlobalMaxTopMslM;
    public bool HasActiveClouds => MaxCoverage > (float)VolumetricCloudModel.MinActiveCoverage;
    public bool IsDirty => _dirty;

    public byte[] Tex0Bytes => _front.Tex0Bytes;
    public byte[] Tex1Bytes => _front.Tex1Bytes;
    public byte[] Tex2Bytes => _front.Tex2Bytes;

    public void ClearDirty() => _dirty = false;

    /// <summary>
    /// Zero-allocation CPU query of the cached regional/uniform weather field at absolute ENU
    /// metres <paramref name="absEastM"/>, <paramref name="absNorthM"/> (matching the GPU
    /// <c>tex_weather0</c> / <c>tex_weather1</c> textures). Used by
    /// <see cref="WeatherVisualController"/> to evaluate sun-projected overhead cloud optical
    /// depth at the aircraft position without GPU readback stalls.
    /// </summary>
    public bool SampleAt(
        double absEastM,
        double absNorthM,
        out CloudLayerSpec lowCloud,
        out CloudLayerSpec midCloud,
        out CloudLayerSpec highCloud,
        out double stormWeight)
    {
        if (!_hasSampled || !HasActiveClouds)
        {
            lowCloud = default;
            midCloud = default;
            highCloud = default;
            stormWeight = 0.0;
            return false;
        }

        if (_isUniform)
        {
            lowCloud = _uniformLow;
            midCloud = _uniformMid;
            highCloud = _uniformHigh;
            stormWeight = _uniformStormWeight;
            return true;
        }

        double u = ((absEastM - _centerEastM) / FieldExtentMeters + 0.5) * (CoarseGridSize - 1);
        double v = ((absNorthM - _centerNorthM) / FieldExtentMeters + 0.5) * (CoarseGridSize - 1);
        double cu = DeterministicMath.Clamp(u, 0.0, CoarseGridSize - 1.0);
        double cv = DeterministicMath.Clamp(v, 0.0, CoarseGridSize - 1.0);

        int x0 = Math.Clamp((int)cu, 0, CoarseGridSize - 1);
        int y0 = Math.Clamp((int)cv, 0, CoarseGridSize - 1);
        int x1 = Math.Min(x0 + 1, CoarseGridSize - 1);
        int y1 = Math.Min(y0 + 1, CoarseGridSize - 1);
        float tx = (float)(cu - x0);
        float ty = (float)(cv - y0);

        int i00 = (y0 * CoarseGridSize + x0) * 4;
        int i10 = (y0 * CoarseGridSize + x1) * 4;
        int i01 = (y1 * CoarseGridSize + x0) * 4;
        int i11 = (y1 * CoarseGridSize + x1) * 4;

        float lowCov = Bilerp(_front.Coarse0, i00, i10, i01, i11, 0, tx, ty);
        float lowBase = Bilerp(_front.Coarse0, i00, i10, i01, i11, 1, tx, ty);
        float lowTop = Bilerp(_front.Coarse0, i00, i10, i01, i11, 2, tx, ty);
        float stormW = Bilerp(_front.Coarse0, i00, i10, i01, i11, 3, tx, ty);

        float midCov = Bilerp(_front.Coarse1, i00, i10, i01, i11, 0, tx, ty);
        float midBase = Bilerp(_front.Coarse1, i00, i10, i01, i11, 1, tx, ty);
        float midTop = Bilerp(_front.Coarse1, i00, i10, i01, i11, 2, tx, ty);
        float highCov = Bilerp(_front.Coarse1, i00, i10, i01, i11, 3, tx, ty);

        bool isStorm = stormW >= 0.45f;
        lowCloud = lowCov > VolumetricCloudModel.MinActiveCoverage
            ? new CloudLayerSpec(lowBase, Math.Max(lowBase + 100.0, lowTop), lowCov, isStorm)
            : default;
        midCloud = midCov > VolumetricCloudModel.MinActiveCoverage
            ? new CloudLayerSpec(midBase, Math.Max(midBase + 100.0, midTop), midCov, isStorm)
            : default;
        highCloud = highCov > VolumetricCloudModel.MinActiveCoverage
            ? new CloudLayerSpec(7_800.0, 9_200.0, highCov, isStormCell: false)
            : default;
        stormWeight = Math.Clamp(stormW, 0.0f, 1.0f);
        return true;
    }

    private static float Bilerp(float[] buf, int i00, int i10, int i01, int i11, int c, float tx, float ty)
    {
        float a = buf[i00 + c] + (buf[i10 + c] - buf[i00 + c]) * tx;
        float b = buf[i01 + c] + (buf[i11 + c] - buf[i01 + c]) * tx;
        return a + (b - a) * ty;
    }

    /// <summary>
    /// Ensures the sliding weather field covers the current camera position and active
    /// <paramref name="preset"/>. Uniform presets fill once; regional continental presets
    /// re-center on a worker whenever the camera moves more than 45 km from the window center.
    /// </summary>
    public bool EnsureUpdated(
        WeatherPreset? preset,
        TerrainOrigin origin,
        double camAbsEastM,
        double camAbsNorthM,
        double simTimeSec)
    {
        if (preset is null)
        {
            if (_preset is not null || !_hasSampled)
            {
                _preset = null;
                _hasSampled = true;
                FillClear();
                return true;
            }

            return false;
        }

        bool presetChanged = !ReferenceEquals(preset, _preset)
            || Math.Abs(origin.Easting - _originEasting) > 1.0
            || Math.Abs(origin.Northing - _originNorthing) > 1.0;

        bool movedFar = false;
        bool leftWindow = false;
        if (_hasSampled && preset.HasRegions)
        {
            double de = camAbsEastM - _centerEastM;
            double dn = camAbsNorthM - _centerNorthM;
            double distanceSq = de * de + dn * dn;
            movedFar = distanceSq >= RecenterThresholdMeters * RecenterThresholdMeters;
            leftWindow = distanceSq >= SynchronousThresholdMeters * SynchronousThresholdMeters;
        }

        if (_hasSampled && !presetChanged && !leftWindow)
        {
            return RefreshInBackground(preset, origin, camAbsEastM, camAbsNorthM, movedFar, simTimeSec);
        }

        _generation++; // drop a refresh that is still running for the old map or window
        _sampledSimTimeSec = simTimeSec;
        _preset = preset;
        _originEasting = origin.Easting;
        _originNorthing = origin.Northing;
        _centerEastM = SnapCenter(camAbsEastM);
        _centerNorthM = SnapCenter(camAbsNorthM);
        _hasSampled = true;

        if (!preset.HasRegions)
        {
            FillUniform(preset);
        }
        else
        {
            _isUniform = false;
            FillRegional(_front, new BuildRequest(
                preset, origin, _centerEastM, _centerNorthM, simTimeSec, _generation));
            _dirty = true;
        }

        return true;
    }

    /// <summary>
    /// Publishes a finished background rebuild and starts the next one when the camera has left the
    /// middle of the window or the drawn clouds are older than <see cref="RefreshIntervalSeconds"/>, so
    /// clouds keep up with the wind, rain and fronts that are sampled at simulation time. Returns true
    /// when the window moved; a refresh in place keeps the image history valid.
    /// </summary>
    private bool RefreshInBackground(
        WeatherPreset preset, TerrainOrigin origin, double camAbsEastM, double camAbsNorthM,
        bool movedFar, double simTimeSec)
    {
        int state = System.Threading.Volatile.Read(ref _refreshState);
        if (state == RefreshRunning)
        {
            return false;
        }

        if (state != RefreshIdle)
        {
            _refreshState = RefreshIdle;
            if (state == RefreshReady && _request.Generation == _generation)
            {
                bool moved = _request.CenterEastM != _centerEastM || _request.CenterNorthM != _centerNorthM;
                (_front, _back) = (_back, _front);
                _centerEastM = _request.CenterEastM;
                _centerNorthM = _request.CenterNorthM;
                _dirty = true;
                return moved;
            }
        }

        _lastRefreshFailed |= state == RefreshFailed;
        bool intervalPassed = Math.Abs(simTimeSec - _sampledSimTimeSec) >= RefreshIntervalSeconds;
        bool due = movedFar || preset.SynopticSystems.Count > 0;
        bool mayStartNow = intervalPassed || (movedFar && !_lastRefreshFailed); // no retry in every frame
        if (!due || !mayStartNow)
        {
            return false;
        }

        _lastRefreshFailed = false;
        _sampledSimTimeSec = simTimeSec;
        _request = new BuildRequest(
            preset, origin,
            movedFar ? SnapCenter(camAbsEastM) : _centerEastM,
            movedFar ? SnapCenter(camAbsNorthM) : _centerNorthM,
            simTimeSec, _generation);
        _refreshState = RefreshRunning;
        System.Threading.ThreadPool.UnsafeQueueUserWorkItem(_refreshWork, null);
        return false;
    }

    private static double SnapCenter(double absM) => Math.Round(absM / 4_000.0) * 4_000.0;

    private void RunRefresh(object? _)
    {
        int result = RefreshFailed;
        try
        {
            FillRegional(_back, in _request);
            result = RefreshReady;
        }
        catch (Exception ex)
        {
            // An unhandled exception on a pool thread would end the game; keep the last clouds.
            _reportError($"[weather] cloud field refresh failed: {ex.Message}");
        }
        finally
        {
            System.Threading.Volatile.Write(ref _refreshState, result);
        }
    }

    private void FillClear()
    {
        Array.Clear(_front.Tex0Half);
        Array.Clear(_front.Tex1Half);
        Array.Clear(_front.Tex2Bytes);
        _isUniform = true;
        _uniformLow = default;
        _uniformMid = default;
        _uniformHigh = default;
        _uniformStormWeight = 0.0;
        _front.MaxCoverage = 0.0f;
        _front.GlobalMinBaseMslM = 1_000.0f;
        _front.GlobalMaxTopMslM = 3_000.0f;
        _front.CopyHalfsToBytes();
        _dirty = true;
    }

    private void FillUniform(WeatherPreset preset)
    {
        _isUniform = true;
        WeatherSample sample = preset.SampleAt(49.27, -0.36, 1_500.0, 0.0, 0.0);
        CloudLayerSpec low = sample.LowCloud;
        CloudLayerSpec mid = sample.MidCloud;
        CloudLayerSpec high = sample.HighCloud;
        bool storm = sample.HasStormCell;

        if (low.Coverage <= VolumetricCloudModel.MinActiveCoverage
            && mid.Coverage <= VolumetricCloudModel.MinActiveCoverage
            && high.Coverage <= VolumetricCloudModel.MinActiveCoverage
            && VolumetricCloudModel.TryGetFallbackUniformClouds(
                preset.Name, out CloudLayerSpec fbLow, out CloudLayerSpec fbMid, out CloudLayerSpec fbHigh))
        {
            low = fbLow;
            mid = fbMid;
            high = fbHigh;
            storm = fbLow.IsStormCell || fbMid.IsStormCell;
        }

        float lowCov = (float)low.Coverage;
        float lowBase = low.Coverage > 0.01 ? (float)low.BaseMslM : 0.0f;
        float lowTop = low.Coverage > 0.01 ? (float)low.TopMslM : 0.0f;
        float stormW = ComputeStormWeight(in sample, in low, in mid, storm);

        float midCov = (float)mid.Coverage;
        float midBase = mid.Coverage > 0.01 ? (float)mid.BaseMslM : 0.0f;
        float midTop = mid.Coverage > 0.01 ? (float)mid.TopMslM : 0.0f;
        float highCov = (float)high.Coverage;

        _uniformLow = low;
        _uniformMid = mid;
        _uniformHigh = high;
        _uniformStormWeight = stormW;

        _front.MaxCoverage = MathF.Max(lowCov, MathF.Max(midCov, highCov));
        ComputeBounds(lowCov, lowBase, lowTop, midCov, midBase, midTop, out float minB, out float maxT);
        _front.GlobalMinBaseMslM = minB;
        _front.GlobalMaxTopMslM = maxT;

        Half h0r = (Half)lowCov;
        Half h0g = (Half)lowBase;
        Half h0b = (Half)lowTop;
        Half h0a = (Half)stormW;
        Half h1r = (Half)midCov;
        Half h1g = (Half)midBase;
        Half h1b = (Half)midTop;
        Half h1a = (Half)highCov;

        CloudMorphologyParams morph = VolumetricCloudModel.ClassifyMorphology(
            in sample, in low, in mid, in high, stormW);
        byte m0 = ToByte01((float)morph.LowType);
        byte m1 = ToByte01((float)morph.MidType);
        byte m2 = ToByte01((float)morph.HighType);
        byte m3 = ToByte01((float)(morph.FlowAngleDeg / 360.0));

        for (int i = 0; i < TextureSize * TextureSize; i++)
        {
            int idx = i * 4;
            _front.Tex0Half[idx] = h0r;
            _front.Tex0Half[idx + 1] = h0g;
            _front.Tex0Half[idx + 2] = h0b;
            _front.Tex0Half[idx + 3] = h0a;
            _front.Tex1Half[idx] = h1r;
            _front.Tex1Half[idx + 1] = h1g;
            _front.Tex1Half[idx + 2] = h1b;
            _front.Tex1Half[idx + 3] = h1a;
            _front.Tex2Bytes[idx] = m0;
            _front.Tex2Bytes[idx + 1] = m1;
            _front.Tex2Bytes[idx + 2] = m2;
            _front.Tex2Bytes[idx + 3] = m3;
        }

        _front.CopyHalfsToBytes();
        _dirty = true;
    }

    private static void FillRegional(Buffers target, in BuildRequest request)
    {
        WeatherPreset preset = request.Preset;
        TerrainOrigin origin = request.Origin;
        float maxCov = 0.0f;
        float minBase = float.PositiveInfinity;
        float maxTop = 0.0f;

        double halfExtent = FieldExtentMeters * 0.5;
        double step = FieldExtentMeters / (CoarseGridSize - 1);

        for (int y = 0; y < CoarseGridSize; y++)
        {
            double relNorth = -halfExtent + y * step;
            double absNorth = origin.Northing + request.CenterNorthM + relNorth;

            for (int x = 0; x < CoarseGridSize; x++)
            {
                double relEast = -halfExtent + x * step;
                double absEast = origin.Easting + request.CenterEastM + relEast;

                GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(absEast, absNorth);
                double latDeg = geo.Latitude / GlobeGeodesy.Degrees;
                double lonDeg = geo.Longitude / GlobeGeodesy.Degrees;

                WeatherSample sample = preset.SampleAt(latDeg, lonDeg, 1_500.0, request.SimTimeSec, 0.0);
                CloudLayerSpec low = sample.LowCloud;
                CloudLayerSpec mid = sample.MidCloud;
                CloudLayerSpec high = sample.HighCloud;

                float lowCov = (float)low.Coverage;
                float lowBase = low.Coverage > 0.005 ? (float)low.BaseMslM : 1_200.0f;
                float lowTop = low.Coverage > 0.005 ? (float)low.TopMslM : 2_600.0f;
                float stormW = ComputeStormWeight(in sample, in low, in mid, sample.HasStormCell);

                float midCov = (float)mid.Coverage;
                float midBase = mid.Coverage > 0.005 ? (float)mid.BaseMslM : 3_400.0f;
                float midTop = mid.Coverage > 0.005 ? (float)mid.TopMslM : 5_000.0f;
                float highCov = (float)high.Coverage;

                int cIdx = (y * CoarseGridSize + x) * 4;
                target.Coarse0[cIdx] = lowCov;
                target.Coarse0[cIdx + 1] = lowBase;
                target.Coarse0[cIdx + 2] = lowTop;
                target.Coarse0[cIdx + 3] = stormW;

                target.Coarse1[cIdx] = midCov;
                target.Coarse1[cIdx + 1] = midBase;
                target.Coarse1[cIdx + 2] = midTop;
                target.Coarse1[cIdx + 3] = highCov;

                CloudMorphologyParams morph = VolumetricCloudModel.ClassifyMorphology(
                    in sample, in low, in mid, in high, stormW);
                double flowRad = morph.FlowAngleDeg * DeterministicMath.DegToRad;
                target.Coarse2[cIdx] = (float)morph.LowType;
                target.Coarse2[cIdx + 1] = (float)morph.MidType;
                target.Coarse2[cIdx + 2] = (float)morph.HighType;
                target.Coarse2[cIdx + 3] = (float)DeterministicMath.Cos(flowRad);
                target.Coarse2Sin[y * CoarseGridSize + x] = (float)DeterministicMath.Sin(flowRad);

                float cellMax = MathF.Max(lowCov, MathF.Max(midCov, highCov));
                if (cellMax > maxCov)
                {
                    maxCov = cellMax;
                }

                if (lowCov > 0.01f)
                {
                    if (lowBase < minBase) minBase = lowBase;
                    if (lowTop > maxTop) maxTop = lowTop;
                }

                if (midCov > 0.01f)
                {
                    if (midBase < minBase) minBase = midBase;
                    if (midTop > maxTop) maxTop = midTop;
                }
            }
        }

        if (!float.IsFinite(minBase) || maxTop <= minBase)
        {
            minBase = 1_000.0f;
            maxTop = 3_500.0f;
        }

        target.MaxCoverage = maxCov;
        target.GlobalMinBaseMslM = Math.Clamp(minBase, 200.0f, 8_000.0f);
        target.GlobalMaxTopMslM = Math.Clamp(maxTop, target.GlobalMinBaseMslM + 400.0f, 12_000.0f);

        // Bilinearly upsample 64x64 synoptic grid into 256x256 RGBA16F textures
        float scale = (float)(CoarseGridSize - 1) / (TextureSize - 1);
        for (int y = 0; y < TextureSize; y++)
        {
            float fy = y * scale;
            int y0 = Math.Clamp((int)fy, 0, CoarseGridSize - 1);
            int y1 = Math.Min(y0 + 1, CoarseGridSize - 1);
            float ty = fy - y0;

            for (int x = 0; x < TextureSize; x++)
            {
                float fx = x * scale;
                int x0 = Math.Clamp((int)fx, 0, CoarseGridSize - 1);
                int x1 = Math.Min(x0 + 1, CoarseGridSize - 1);
                float tx = fx - x0;

                int i00 = (y0 * CoarseGridSize + x0) * 4;
                int i10 = (y0 * CoarseGridSize + x1) * 4;
                int i01 = (y1 * CoarseGridSize + x0) * 4;
                int i11 = (y1 * CoarseGridSize + x1) * 4;

                int dst = (y * TextureSize + x) * 4;
                for (int c = 0; c < 4; c++)
                {
                    float a0 = target.Coarse0[i00 + c] + (target.Coarse0[i10 + c] - target.Coarse0[i00 + c]) * tx;
                    float b0 = target.Coarse0[i01 + c] + (target.Coarse0[i11 + c] - target.Coarse0[i01 + c]) * tx;
                    target.Tex0Half[dst + c] = (Half)(a0 + (b0 - a0) * ty);

                    float a1 = target.Coarse1[i00 + c] + (target.Coarse1[i10 + c] - target.Coarse1[i00 + c]) * tx;
                    float b1 = target.Coarse1[i01 + c] + (target.Coarse1[i11 + c] - target.Coarse1[i01 + c]) * tx;
                    target.Tex1Half[dst + c] = (Half)(a1 + (b1 - a1) * ty);
                }

                for (int c = 0; c < 3; c++)
                {
                    float a2 = target.Coarse2[i00 + c] + (target.Coarse2[i10 + c] - target.Coarse2[i00 + c]) * tx;
                    float b2 = target.Coarse2[i01 + c] + (target.Coarse2[i11 + c] - target.Coarse2[i01 + c]) * tx;
                    target.Tex2Bytes[dst + c] = ToByte01(a2 + (b2 - a2) * ty);
                }

                float ca0 = target.Coarse2[i00 + 3] + (target.Coarse2[i10 + 3] - target.Coarse2[i00 + 3]) * tx;
                float cb0 = target.Coarse2[i01 + 3] + (target.Coarse2[i11 + 3] - target.Coarse2[i01 + 3]) * tx;
                float cosFlow = ca0 + (cb0 - ca0) * ty;

                int s00 = y0 * CoarseGridSize + x0;
                int s10 = y0 * CoarseGridSize + x1;
                int s01 = y1 * CoarseGridSize + x0;
                int s11 = y1 * CoarseGridSize + x1;
                float sa0 = target.Coarse2Sin[s00] + (target.Coarse2Sin[s10] - target.Coarse2Sin[s00]) * tx;
                float sb0 = target.Coarse2Sin[s01] + (target.Coarse2Sin[s11] - target.Coarse2Sin[s01]) * tx;
                float sinFlow = sa0 + (sb0 - sa0) * ty;
                float angleDeg = (MathF.Atan2(sinFlow, cosFlow) * (180.0f / MathF.PI) + 360.0f) % 360.0f;
                target.Tex2Bytes[dst + 3] = ToByte01(angleDeg / 360.0f);
            }
        }

        target.CopyHalfsToBytes();
    }

    private static byte ToByte01(float value)
    {
        float clamped = Math.Clamp(value, 0.0f, 1.0f);
        return (byte)MathF.Round(clamped * 255.0f);
    }

    private static float ComputeStormWeight(
        in WeatherSample sample,
        in CloudLayerSpec low,
        in CloudLayerSpec mid,
        bool hasStormCell)
    {
        double w = 0.0;
        if (hasStormCell || low.IsStormCell || mid.IsStormCell)
        {
            w += 0.55;
        }

        w += 0.35 * sample.ThunderstormActivity + 0.30 * sample.PrecipitationIntensity;
        double lowThicknessKm = low.Coverage > 0.01 ? (low.TopMslM - low.BaseMslM) * 0.001 : 0.0;
        if (lowThicknessKm > 2.2)
        {
            w += DeterministicMath.Clamp((lowThicknessKm - 2.2) * 0.16, 0.0, 0.35);
        }

        return (float)DeterministicMath.Clamp(w, 0.0, 1.0);
    }

    private static void ComputeBounds(
        float lowCov,
        float lowBase,
        float lowTop,
        float midCov,
        float midBase,
        float midTop,
        out float minBase,
        out float maxTop)
    {
        minBase = float.PositiveInfinity;
        maxTop = 0.0f;
        if (lowCov > 0.01f && lowTop > lowBase)
        {
            minBase = MathF.Min(minBase, lowBase);
            maxTop = MathF.Max(maxTop, lowTop);
        }

        if (midCov > 0.01f && midTop > midBase)
        {
            minBase = MathF.Min(minBase, midBase);
            maxTop = MathF.Max(maxTop, midTop);
        }

        if (!float.IsFinite(minBase) || maxTop <= minBase)
        {
            minBase = 1_000.0f;
            maxTop = 3_500.0f;
        }
    }
}
