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

    private readonly Half[] _tex0Half = new Half[TextureSize * TextureSize * 4];
    private readonly Half[] _tex1Half = new Half[TextureSize * TextureSize * 4];
    private readonly byte[] _tex0Bytes = new byte[TextureSize * TextureSize * 4 * 2];
    private readonly byte[] _tex1Bytes = new byte[TextureSize * TextureSize * 4 * 2];
    private readonly byte[] _tex2Bytes = new byte[TextureSize * TextureSize * 4];

    // Coarse 128x128 scratch buffers (zero steady-state allocations).
    // _coarse2 stores (lowType, midType, highType, cosFlow) and _coarse2Sin stores sinFlow
    // so bilinear upsampling interpolates wind/shear flow angle circularly with zero wrap seam.
    private readonly float[] _coarse0 = new float[CoarseGridSize * CoarseGridSize * 4];
    private readonly float[] _coarse1 = new float[CoarseGridSize * CoarseGridSize * 4];
    private readonly float[] _coarse2 = new float[CoarseGridSize * CoarseGridSize * 4];
    private readonly float[] _coarse2Sin = new float[CoarseGridSize * CoarseGridSize];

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
    public float MaxCoverage { get; private set; }
    public float GlobalMinBaseMslM { get; private set; } = 1_000.0f;
    public float GlobalMaxTopMslM { get; private set; } = 4_000.0f;
    public bool HasActiveClouds => MaxCoverage > (float)VolumetricCloudModel.MinActiveCoverage;
    public bool IsDirty => _dirty;

    public byte[] Tex0Bytes => _tex0Bytes;
    public byte[] Tex1Bytes => _tex1Bytes;
    public byte[] Tex2Bytes => _tex2Bytes;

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

        float lowCov = Bilerp(_coarse0, i00, i10, i01, i11, 0, tx, ty);
        float lowBase = Bilerp(_coarse0, i00, i10, i01, i11, 1, tx, ty);
        float lowTop = Bilerp(_coarse0, i00, i10, i01, i11, 2, tx, ty);
        float stormW = Bilerp(_coarse0, i00, i10, i01, i11, 3, tx, ty);

        float midCov = Bilerp(_coarse1, i00, i10, i01, i11, 0, tx, ty);
        float midBase = Bilerp(_coarse1, i00, i10, i01, i11, 1, tx, ty);
        float midTop = Bilerp(_coarse1, i00, i10, i01, i11, 2, tx, ty);
        float highCov = Bilerp(_coarse1, i00, i10, i01, i11, 3, tx, ty);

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
    /// re-center automatically whenever the camera moves more than 45 km from the window center.
    /// </summary>
    public bool EnsureUpdated(
        WeatherPreset? preset,
        TerrainOrigin origin,
        double camAbsEastM,
        double camAbsNorthM)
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
        if (_hasSampled && preset.HasRegions)
        {
            double de = camAbsEastM - _centerEastM;
            double dn = camAbsNorthM - _centerNorthM;
            movedFar = (de * de + dn * dn) >= RecenterThresholdMeters * RecenterThresholdMeters;
        }

        if (_hasSampled && !presetChanged && !movedFar)
        {
            return false;
        }

        _preset = preset;
        _originEasting = origin.Easting;
        _originNorthing = origin.Northing;
        _centerEastM = Math.Round(camAbsEastM / 4_000.0) * 4_000.0;
        _centerNorthM = Math.Round(camAbsNorthM / 4_000.0) * 4_000.0;
        _hasSampled = true;

        if (!preset.HasRegions)
        {
            FillUniform(preset);
        }
        else
        {
            FillRegional(preset, origin);
        }

        return true;
    }

    private void FillClear()
    {
        Array.Clear(_tex0Half);
        Array.Clear(_tex1Half);
        Array.Clear(_tex2Bytes);
        _isUniform = true;
        _uniformLow = default;
        _uniformMid = default;
        _uniformHigh = default;
        _uniformStormWeight = 0.0;
        MaxCoverage = 0.0f;
        GlobalMinBaseMslM = 1_000.0f;
        GlobalMaxTopMslM = 3_000.0f;
        CopyHalfsToBytes();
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

        MaxCoverage = MathF.Max(lowCov, MathF.Max(midCov, highCov));
        ComputeBounds(lowCov, lowBase, lowTop, midCov, midBase, midTop, out float minB, out float maxT);
        GlobalMinBaseMslM = minB;
        GlobalMaxTopMslM = maxT;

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
            _tex0Half[idx] = h0r;
            _tex0Half[idx + 1] = h0g;
            _tex0Half[idx + 2] = h0b;
            _tex0Half[idx + 3] = h0a;
            _tex1Half[idx] = h1r;
            _tex1Half[idx + 1] = h1g;
            _tex1Half[idx + 2] = h1b;
            _tex1Half[idx + 3] = h1a;
            _tex2Bytes[idx] = m0;
            _tex2Bytes[idx + 1] = m1;
            _tex2Bytes[idx + 2] = m2;
            _tex2Bytes[idx + 3] = m3;
        }

        CopyHalfsToBytes();
        _dirty = true;
    }

    private void FillRegional(WeatherPreset preset, TerrainOrigin origin)
    {
        _isUniform = false;
        float maxCov = 0.0f;
        float minBase = float.PositiveInfinity;
        float maxTop = 0.0f;

        double halfExtent = FieldExtentMeters * 0.5;
        double step = FieldExtentMeters / (CoarseGridSize - 1);

        for (int y = 0; y < CoarseGridSize; y++)
        {
            double relNorth = -halfExtent + y * step;
            double absNorth = origin.Northing + _centerNorthM + relNorth;

            for (int x = 0; x < CoarseGridSize; x++)
            {
                double relEast = -halfExtent + x * step;
                double absEast = origin.Easting + _centerEastM + relEast;

                GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(absEast, absNorth);
                double latDeg = geo.Latitude / GlobeGeodesy.Degrees;
                double lonDeg = geo.Longitude / GlobeGeodesy.Degrees;

                WeatherSample sample = preset.SampleAt(latDeg, lonDeg, 1_500.0, 0.0, 0.0);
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
                _coarse0[cIdx] = lowCov;
                _coarse0[cIdx + 1] = lowBase;
                _coarse0[cIdx + 2] = lowTop;
                _coarse0[cIdx + 3] = stormW;

                _coarse1[cIdx] = midCov;
                _coarse1[cIdx + 1] = midBase;
                _coarse1[cIdx + 2] = midTop;
                _coarse1[cIdx + 3] = highCov;

                CloudMorphologyParams morph = VolumetricCloudModel.ClassifyMorphology(
                    in sample, in low, in mid, in high, stormW);
                double flowRad = morph.FlowAngleDeg * DeterministicMath.DegToRad;
                _coarse2[cIdx] = (float)morph.LowType;
                _coarse2[cIdx + 1] = (float)morph.MidType;
                _coarse2[cIdx + 2] = (float)morph.HighType;
                _coarse2[cIdx + 3] = (float)DeterministicMath.Cos(flowRad);
                _coarse2Sin[y * CoarseGridSize + x] = (float)DeterministicMath.Sin(flowRad);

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

        MaxCoverage = maxCov;
        GlobalMinBaseMslM = Math.Clamp(minBase, 200.0f, 8_000.0f);
        GlobalMaxTopMslM = Math.Clamp(maxTop, GlobalMinBaseMslM + 400.0f, 12_000.0f);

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
                    float a0 = _coarse0[i00 + c] + (_coarse0[i10 + c] - _coarse0[i00 + c]) * tx;
                    float b0 = _coarse0[i01 + c] + (_coarse0[i11 + c] - _coarse0[i01 + c]) * tx;
                    _tex0Half[dst + c] = (Half)(a0 + (b0 - a0) * ty);

                    float a1 = _coarse1[i00 + c] + (_coarse1[i10 + c] - _coarse1[i00 + c]) * tx;
                    float b1 = _coarse1[i01 + c] + (_coarse1[i11 + c] - _coarse1[i01 + c]) * tx;
                    _tex1Half[dst + c] = (Half)(a1 + (b1 - a1) * ty);
                }

                for (int c = 0; c < 3; c++)
                {
                    float a2 = _coarse2[i00 + c] + (_coarse2[i10 + c] - _coarse2[i00 + c]) * tx;
                    float b2 = _coarse2[i01 + c] + (_coarse2[i11 + c] - _coarse2[i01 + c]) * tx;
                    _tex2Bytes[dst + c] = ToByte01(a2 + (b2 - a2) * ty);
                }

                float ca0 = _coarse2[i00 + 3] + (_coarse2[i10 + 3] - _coarse2[i00 + 3]) * tx;
                float cb0 = _coarse2[i01 + 3] + (_coarse2[i11 + 3] - _coarse2[i01 + 3]) * tx;
                float cosFlow = ca0 + (cb0 - ca0) * ty;

                int s00 = y0 * CoarseGridSize + x0;
                int s10 = y0 * CoarseGridSize + x1;
                int s01 = y1 * CoarseGridSize + x0;
                int s11 = y1 * CoarseGridSize + x1;
                float sa0 = _coarse2Sin[s00] + (_coarse2Sin[s10] - _coarse2Sin[s00]) * tx;
                float sb0 = _coarse2Sin[s01] + (_coarse2Sin[s11] - _coarse2Sin[s01]) * tx;
                float sinFlow = sa0 + (sb0 - sa0) * ty;
                float angleDeg = (MathF.Atan2(sinFlow, cosFlow) * (180.0f / MathF.PI) + 360.0f) % 360.0f;
                _tex2Bytes[dst + 3] = ToByte01(angleDeg / 360.0f);
            }
        }

        CopyHalfsToBytes();
        _dirty = true;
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

    private void CopyHalfsToBytes()
    {
        MemoryMarshal.AsBytes(_tex0Half.AsSpan()).CopyTo(_tex0Bytes.AsSpan());
        MemoryMarshal.AsBytes(_tex1Half.AsSpan()).CopyTo(_tex1Bytes.AsSpan());
    }
}
