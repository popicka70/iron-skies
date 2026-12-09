using System.Buffers.Binary;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Canonical raw sample decoded from a 48-byte OpenTrack UDP datagram.
/// </summary>
public readonly record struct HeadTrackingRawSample(
    double XCm,
    double YCm,
    double ZCm,
    double YawDeg,
    double PitchDeg,
    double RollDeg,
    double TimestampSeconds);

/// <summary>
/// Per-aircraft local translation envelope (metres) keeping the cockpit eye inside glazing
/// and ahead of the headrest/seatback.
/// </summary>
public readonly record struct CockpitHeadBox(
    double MaxLateralM,
    double MinVerticalM,
    double MaxVerticalM,
    double MinForeAftM,
    double MaxForeAftM)
{
    public static readonly CockpitHeadBox TightFighter = new(
        MaxLateralM: 0.11,
        MinVerticalM: -0.07,
        MaxVerticalM: 0.08,
        MinForeAftM: -0.16,
        MaxForeAftM: 0.06);

    public static readonly CockpitHeadBox BubbleCanopyFighter = new(
        MaxLateralM: 0.14,
        MinVerticalM: -0.08,
        MaxVerticalM: 0.10,
        MinForeAftM: -0.18,
        MaxForeAftM: 0.08);

    public static readonly CockpitHeadBox TwinCockpit = new(
        MaxLateralM: 0.15,
        MinVerticalM: -0.09,
        MaxVerticalM: 0.11,
        MinForeAftM: -0.20,
        MaxForeAftM: 0.08);

    /// <summary>
    /// Maps an aircraft definition identifier to its canopy head-movement envelope without
    /// heap allocations. Unknown or tight-canopy single-seaters fall back to <see cref="TightFighter"/>.
    /// </summary>
    public static CockpitHeadBox ForAircraftId(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return TightFighter;
        }

        if (EqualsId(aircraftId, "p51d-25")
            || EqualsId(aircraftId, "p47d-25")
            || EqualsId(aircraftId, "tempest-v")
            || EqualsId(aircraftId, "typhoon-1b"))
        {
            return BubbleCanopyFighter;
        }

        if (EqualsId(aircraftId, "mosquito-fb6")
            || EqualsId(aircraftId, "p38j")
            || EqualsId(aircraftId, "bf110-g4")
            || EqualsId(aircraftId, "ar234-b2")
            || EqualsId(aircraftId, "a20g")
            || EqualsId(aircraftId, "b17g")
            || EqualsId(aircraftId, "b24j")
            || EqualsId(aircraftId, "b25j")
            || EqualsId(aircraftId, "b26b")
            || EqualsId(aircraftId, "c47")
            || EqualsId(aircraftId, "halifax-b3")
            || EqualsId(aircraftId, "he111-h16")
            || EqualsId(aircraftId, "ju52-3m")
            || EqualsId(aircraftId, "ju88-a4")
            || EqualsId(aircraftId, "lancaster-b1"))
        {
            return TwinCockpit;
        }

        return TightFighter;
    }

    private static bool EqualsId(string candidate, string target) =>
        string.Equals(candidate, target, StringComparison.OrdinalIgnoreCase);
}

/// <summary>
/// Evaluated cockpit camera pose relative to the aircraft cockpit datum.
/// </summary>
public readonly record struct HeadTrackingPose(
    double YawRad,
    double PitchRad,
    double RollRad,
    double OffsetXM,
    double OffsetYM,
    double OffsetZM,
    bool IsActive);

/// <summary>
/// Zero-allocation parser for OpenTrack's 48-byte little-endian IEEE-754 UDP datagrams.
/// </summary>
public static class HeadTrackingPacketParser
{
    public const int OpenTrackPacketBytes = 48;

    public static bool TryParseOpenTrackUdp(
        ReadOnlySpan<byte> datagram,
        double timestampSeconds,
        out HeadTrackingRawSample sample)
    {
        if (datagram.Length != OpenTrackPacketBytes || !double.IsFinite(timestampSeconds))
        {
            sample = default;
            return false;
        }

        double xCm = BinaryPrimitives.ReadDoubleLittleEndian(datagram.Slice(0, 8));
        double yCm = BinaryPrimitives.ReadDoubleLittleEndian(datagram.Slice(8, 8));
        double zCm = BinaryPrimitives.ReadDoubleLittleEndian(datagram.Slice(16, 8));
        double yawDeg = BinaryPrimitives.ReadDoubleLittleEndian(datagram.Slice(24, 8));
        double pitchDeg = BinaryPrimitives.ReadDoubleLittleEndian(datagram.Slice(32, 8));
        double rollDeg = BinaryPrimitives.ReadDoubleLittleEndian(datagram.Slice(40, 8));

        if (!double.IsFinite(xCm)
            || !double.IsFinite(yCm)
            || !double.IsFinite(zCm)
            || !double.IsFinite(yawDeg)
            || !double.IsFinite(pitchDeg)
            || !double.IsFinite(rollDeg))
        {
            sample = default;
            return false;
        }

        sample = new HeadTrackingRawSample(
            xCm, yCm, zCm, yawDeg, pitchDeg, rollDeg, timestampSeconds);
        return true;
    }
}

/// <summary>
/// Engine-free, zero-allocation, deterministic 6-DOF head-tracking evaluator built on
/// <see cref="CockpitLookModel"/> bounds and <see cref="CockpitHeadBox"/> envelopes.
/// </summary>
public sealed class HeadTrackingModel
{
    public const double DefaultTimeoutSeconds = 1.5;
    public const double MaxRollRadians = 25.0 * DeterministicMath.Pi / 180.0;
    public const double DefaultRollScale = 0.5;

    private HeadTrackingRawSample _lastSample;
    private HeadTrackingRawSample _zero;
    private bool _hasSample;
    private bool _isPaused;

    public bool IsPaused => _isPaused;
    public bool HasSample => _hasSample;

    public void UpdateSample(in HeadTrackingRawSample sample)
    {
        if (!IsSampleFinite(in sample))
        {
            return;
        }

        if (_hasSample && sample.TimestampSeconds < _lastSample.TimestampSeconds)
        {
            Reset();
        }

        _lastSample = sample;
        _hasSample = true;
    }

    public void Recenter()
    {
        if (_hasSample)
        {
            _zero = _lastSample;
        }
    }

    public void SetPaused(bool paused)
    {
        _isPaused = paused;
    }

    public bool TogglePaused()
    {
        _isPaused = !_isPaused;
        return _isPaused;
    }

    public void Reset()
    {
        _lastSample = default;
        _zero = default;
        _hasSample = false;
        _isPaused = false;
    }

    public HeadTrackingPose Evaluate(
        double nowSeconds,
        in CockpitHeadBox headBox,
        bool translationEnabled,
        bool rollEnabled)
    {
        if (!_hasSample
            || _isPaused
            || !double.IsFinite(nowSeconds)
            || (nowSeconds - _lastSample.TimestampSeconds) > DefaultTimeoutSeconds)
        {
            return default;
        }

        double dxM = (_lastSample.XCm - _zero.XCm) * 0.01;
        double dyM = (_lastSample.YCm - _zero.YCm) * 0.01;
        double dzM = (_lastSample.ZCm - _zero.ZCm) * 0.01;

        double deltaYawDeg = _lastSample.YawDeg - _zero.YawDeg;
        double deltaPitchDeg = _lastSample.PitchDeg - _zero.PitchDeg;
        double deltaRollDeg = _lastSample.RollDeg - _zero.RollDeg;

        double yawRad = CockpitLookModel.ClampYaw(-deltaYawDeg * DeterministicMath.DegToRad);
        double pitchRad = CockpitLookModel.ClampPitch(deltaPitchDeg * DeterministicMath.DegToRad);
        double rollRad = rollEnabled
            ? DeterministicMath.Clamp(
                -deltaRollDeg * DeterministicMath.DegToRad * DefaultRollScale,
                -MaxRollRadians,
                MaxRollRadians)
            : 0.0;

        double ox = translationEnabled
            ? DeterministicMath.Clamp(dxM, -headBox.MaxLateralM, headBox.MaxLateralM)
            : 0.0;
        double oy = translationEnabled
            ? DeterministicMath.Clamp(dyM, headBox.MinVerticalM, headBox.MaxVerticalM)
            : 0.0;
        double oz = translationEnabled
            ? DeterministicMath.Clamp(dzM, headBox.MinForeAftM, headBox.MaxForeAftM)
            : 0.0;

        return new HeadTrackingPose(yawRad, pitchRad, rollRad, ox, oy, oz, IsActive: true);
    }

    private static bool IsSampleFinite(in HeadTrackingRawSample sample) =>
        double.IsFinite(sample.XCm)
        && double.IsFinite(sample.YCm)
        && double.IsFinite(sample.ZCm)
        && double.IsFinite(sample.YawDeg)
        && double.IsFinite(sample.PitchDeg)
        && double.IsFinite(sample.RollDeg)
        && double.IsFinite(sample.TimestampSeconds);
}
