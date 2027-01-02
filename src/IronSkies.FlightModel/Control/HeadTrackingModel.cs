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
            || EqualsId(aircraftId, "he177")
            || EqualsId(aircraftId, "g4m1")
            || EqualsId(aircraftId, "ju52-3m")
            || EqualsId(aircraftId, "sm79")
            || EqualsId(aircraftId, "ju88-a4")
            || EqualsId(aircraftId, "lancaster-b1")
            || EqualsId(aircraftId, "wellington-bx")
            || EqualsId(aircraftId, "pe2")
            || EqualsId(aircraftId, "il4")
            || EqualsId(aircraftId, "tu2"))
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
/// How <see cref="HeadTrackingModel"/> turns the packet stream into a pose for a frame.
/// </summary>
public enum HeadTrackingSampling
{
    /// <summary>The newest packet at the frame it is seen (the pre-0038 behaviour): the view moves
    /// on the frames a packet arrived between and repeats the previous pose on the others.</summary>
    Latest = 0,

    /// <summary>Spec 0038 L7: the packet timeline is sampled at render time, linearly interpolated
    /// between the two packets that bracket <c>now</c> minus one packet interval (see
    /// <see cref="HeadTrackingModel.RenderDelaySeconds"/>).</summary>
    Interpolate = 1,
}

/// <summary>
/// Engine-free, zero-allocation, deterministic 6-DOF head-tracking evaluator built on
/// <see cref="CockpitLookModel"/> bounds and <see cref="CockpitHeadBox"/> envelopes.
/// </summary>
/// <remarks>
/// Tracker packets arrive at their own rate (30-60 Hz webcam trackers, 100-250 Hz IR/IMU),
/// unrelated to the display. <see cref="HeadTrackingSampling.Interpolate"/> keeps the last
/// <see cref="TimelineCapacity"/> packets on a regularised timeline and evaluates the pose at
/// <c>now - RenderDelaySeconds</c>, so every drawn frame moves by the head motion of its own
/// duration. The timeline is a small phase-locked loop on the packet arrival times: the packet
/// interval is a running mean, each packet is placed one interval after the previous one and
/// pulled toward its arrival time (gain <see cref="PhaseGain"/>), so arrival jitter does not
/// become view jitter; one or two missing packets are detected by a gap longer than the interval
/// plus the jitter allowance and keep their place; a gap longer than <see cref="PauseGapSeconds"/>
/// (tracker paused, process suspended) snaps to the new packet instead of gliding across it. The
/// render delay is one interval plus twice the mean arrival-jitter, the least that nearly always
/// has a packet on both sides of the render time; if a packet is later than that (or lost) the last
/// segment's motion carries on for at most one more interval, then the pose holds.
/// Everything is in the receiver's monotonic seconds. No <c>System.Math</c>, no allocation after
/// construction.
/// </remarks>
public sealed class HeadTrackingModel
{
    public const double DefaultTimeoutSeconds = 1.5;
    public const double MaxRollRadians = 25.0 * DeterministicMath.Pi / 180.0;
    public const double DefaultRollScale = 0.5;

    /// <summary>Packets kept for interpolation (about 64 ms at 250 Hz, 0.5 s at 30 Hz).</summary>
    public const int TimelineCapacity = 16;

    /// <summary>A gap this long between two packets is a pause, not a lost packet: the timeline restarts.</summary>
    public const double PauseGapSeconds = 0.25;

    /// <summary>A first interval longer than this (below 10 Hz) is not a tracker stream.</summary>
    public const double MaxStartIntervalSeconds = 0.1;

    /// <summary>Phase-locked-loop gain: the share of the arrival error each packet pulls its place by.</summary>
    public const double PhaseGain = 1.0 / 16.0;

    /// <summary>Gain of the running packet-interval and arrival-jitter averages in steady state.</summary>
    public const double AverageGain = 1.0 / 32.0;

    /// <summary>Intervals averaged with a plain running mean before the steady-state gains apply.</summary>
    public const int WarmupIntervals = 8;

    /// <summary>The render delay adds this many mean arrival errors to one packet interval.</summary>
    public const double JitterMargin = 2.0;

    /// <summary>The longest run of lost packets bridged on the timeline; more re-locks to the arrival time.</summary>
    public const int MaxLostRun = 3;

    /// <summary>
    /// This many packets in a row arriving late by whole intervals is a slower tracker, not loss: the
    /// interval is learned again from the next packets (the timeline restarts at the packet).
    /// </summary>
    public const int RelearnAfterLostPackets = 4;

    private readonly HeadTrackingRawSample[] _timeline = new HeadTrackingRawSample[TimelineCapacity];
    private int _timelineCount;
    private int _timelineNewest;
    private double _intervalSeconds;
    private double _jitterSeconds;
    private int _warmupIntervals;
    private int _lostStreak;

    private HeadTrackingRawSample _lastSample;
    private HeadTrackingRawSample _zero;
    private bool _hasSample;
    private bool _isPaused;

    public bool IsPaused => _isPaused;
    public bool HasSample => _hasSample;

    /// <summary>How the pose of a frame is taken from the packet stream; default
    /// <see cref="HeadTrackingSampling.Latest"/> (the game selects interpolation).</summary>
    public HeadTrackingSampling Sampling { get; set; } = HeadTrackingSampling.Latest;

    /// <summary>Estimated tracker packet interval in seconds (0 until two packets arrived).</summary>
    public double PacketIntervalSeconds => _intervalSeconds;

    /// <summary>Mean arrival error (seconds) of a packet against its place on the timeline.</summary>
    public double ArrivalJitterSeconds => _jitterSeconds;

    /// <summary>
    /// How far behind <c>now</c> the interpolated pose is: one packet interval plus twice the mean
    /// arrival jitter (at most one more interval). This is the latency interpolation adds on top
    /// of the tracker's own, minus the half interval the newest packet is already late by on average.
    /// </summary>
    public double RenderDelaySeconds =>
        _intervalSeconds <= 0.0
            ? 0.0
            : _intervalSeconds + DeterministicMath.Min(JitterMargin * _jitterSeconds, _intervalSeconds);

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

        bool continuing = _hasSample;
        double arrivalDelta = continuing ? sample.TimestampSeconds - _lastSample.TimestampSeconds : 0.0;
        _lastSample = sample;
        _hasSample = true;
        AppendToTimeline(in sample, continuing, arrivalDelta);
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
        _timelineCount = 0;
        _timelineNewest = 0;
        _intervalSeconds = 0.0;
        _jitterSeconds = 0.0;
        _warmupIntervals = 0;
        _lostStreak = 0;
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

        HeadTrackingRawSample current = Sampling == HeadTrackingSampling.Interpolate
            ? SampleTimeline(nowSeconds - RenderDelaySeconds)
            : _lastSample;

        double dxM = (current.XCm - _zero.XCm) * 0.01;
        double dyM = (current.YCm - _zero.YCm) * 0.01;
        double dzM = (current.ZCm - _zero.ZCm) * 0.01;

        double deltaYawDeg = current.YawDeg - _zero.YawDeg;
        double deltaPitchDeg = current.PitchDeg - _zero.PitchDeg;
        double deltaRollDeg = current.RollDeg - _zero.RollDeg;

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

    /// <summary>
    /// Places a packet on the regularised timeline (<see cref="HeadTrackingRawSample.TimestampSeconds"/>
    /// of the stored copy is the timeline time, not the arrival time).
    /// </summary>
    private void AppendToTimeline(in HeadTrackingRawSample sample, bool continuing, double arrivalDelta)
    {
        double arrival = sample.TimestampSeconds;
        if (!continuing || arrivalDelta > PauseGapSeconds)
        {
            // First packet, or the stream paused and resumed: start over at the arrival time. The
            // interval and jitter estimates stay (the tracker did not change), the old packets go,
            // so the view snaps to the new pose instead of gliding across the gap.
            _timelineCount = 0;
            PushTimeline(in sample, arrival);
            return;
        }

        if (arrivalDelta <= 0.0)
        {
            // Same clock tick: the newest slot takes the newer values and keeps its place.
            _timeline[_timelineNewest] = sample with { TimestampSeconds = _timeline[_timelineNewest].TimestampSeconds };
            return;
        }

        double previous = _timeline[_timelineNewest].TimestampSeconds;
        if (_intervalSeconds <= 0.0)
        {
            if (arrivalDelta > MaxStartIntervalSeconds)
            {
                _timelineCount = 0;
                PushTimeline(in sample, arrival);
                return;
            }

            _intervalSeconds = arrivalDelta;
            _warmupIntervals = 1;
            PushTimeline(in sample, previous + arrivalDelta);
            return;
        }

        bool warm = _warmupIntervals < WarmupIntervals;
        int lost = 0;
        if (!warm)
        {
            // A gap past one interval plus the jitter allowance (and past 1.5 intervals) means
            // packets went missing; the jitter allowance keeps a tracker whose arrival jitter
            // is as large as its interval from counting jitter as loss.
            double allowance = DeterministicMath.Max(
                0.5 * _intervalSeconds, 2.0 * JitterMargin * _jitterSeconds);
            if (arrivalDelta > _intervalSeconds + allowance)
            {
                int packets = (int)DeterministicMath.Floor(arrivalDelta / _intervalSeconds + 0.5);
                lost = packets < 2 ? 1 : packets - 1;
            }
        }

        _lostStreak = lost > 0 ? _lostStreak + 1 : 0;
        if (_lostStreak >= RelearnAfterLostPackets)
        {
            _intervalSeconds = 0.0;
            _jitterSeconds = 0.0;
            _warmupIntervals = 0;
            _lostStreak = 0;
            _timelineCount = 0;
            PushTimeline(in sample, arrival);
            return;
        }

        double time;
        if (lost > MaxLostRun)
        {
            time = arrival;
        }
        else
        {
            int steps = lost + 1;
            double predicted = previous + steps * _intervalSeconds;
            double error = arrival - predicted;
            double gain = warm
                ? DeterministicMath.Max(PhaseGain, 1.0 / (_warmupIntervals + 1))
                : PhaseGain;
            time = predicted + gain * error;
            if (lost == 0)
            {
                double averaging = warm
                    ? DeterministicMath.Max(AverageGain, 1.0 / (_warmupIntervals + 1))
                    : AverageGain;
                _intervalSeconds += (arrivalDelta - _intervalSeconds) * averaging;
                _jitterSeconds += (DeterministicMath.Abs(error) - _jitterSeconds) * averaging;
                if (warm)
                {
                    _warmupIntervals++;
                }
            }
        }

        // The timeline never runs backwards (a late packet followed by an early one).
        double floor = previous + 0.05 * _intervalSeconds;
        PushTimeline(in sample, time < floor ? floor : time);
    }

    private void PushTimeline(in HeadTrackingRawSample sample, double timelineSeconds)
    {
        int slot = _timelineCount == 0 ? 0 : (_timelineNewest + 1) % TimelineCapacity;
        _timeline[slot] = sample with { TimestampSeconds = timelineSeconds };
        _timelineNewest = slot;
        if (_timelineCount < TimelineCapacity)
        {
            _timelineCount++;
        }
    }

    /// <summary>
    /// Pose inputs at <paramref name="timeSeconds"/> on the timeline: linear between the two
    /// bracketing packets; past the newest packet (a late or lost packet) the last segment's motion
    /// carries on for at most one packet interval, then holds; before the history, the oldest packet.
    /// Angles interpolate along the short way round, so a head crossing +/-180 degrees does not
    /// sweep through zero.
    /// </summary>
    private HeadTrackingRawSample SampleTimeline(double timeSeconds)
    {
        HeadTrackingRawSample newest = _timeline[_timelineNewest];
        if (_timelineCount < 2)
        {
            return newest;
        }

        HeadTrackingRawSample later = newest;
        if (timeSeconds >= newest.TimestampSeconds)
        {
            HeadTrackingRawSample before = _timeline[(_timelineNewest - 1 + TimelineCapacity) % TimelineCapacity];
            double lead = DeterministicMath.Min(timeSeconds - newest.TimestampSeconds, _intervalSeconds);
            return Blend(before, newest, 1.0 + lead / (newest.TimestampSeconds - before.TimestampSeconds), timeSeconds);
        }

        for (int back = 1; back < _timelineCount; back++)
        {
            int index = (_timelineNewest - back + TimelineCapacity) % TimelineCapacity;
            HeadTrackingRawSample earlier = _timeline[index];
            if (earlier.TimestampSeconds <= timeSeconds)
            {
                double span = later.TimestampSeconds - earlier.TimestampSeconds;
                double t = span > 0.0 ? (timeSeconds - earlier.TimestampSeconds) / span : 1.0;
                return Blend(earlier, later, t, timeSeconds);
            }

            later = earlier;
        }

        return later;
    }

    /// <summary>Linear blend (extrapolation for <paramref name="t"/> above one) of two packets.</summary>
    private static HeadTrackingRawSample Blend(
        in HeadTrackingRawSample a, in HeadTrackingRawSample b, double t, double timeSeconds) =>
        new(
            a.XCm + (b.XCm - a.XCm) * t,
            a.YCm + (b.YCm - a.YCm) * t,
            a.ZCm + (b.ZCm - a.ZCm) * t,
            a.YawDeg + WrapDeltaDegrees(b.YawDeg - a.YawDeg) * t,
            a.PitchDeg + WrapDeltaDegrees(b.PitchDeg - a.PitchDeg) * t,
            a.RollDeg + WrapDeltaDegrees(b.RollDeg - a.RollDeg) * t,
            timeSeconds);

    private static double WrapDeltaDegrees(double delta) =>
        delta - 360.0 * DeterministicMath.Floor(delta / 360.0 + 0.5);

    private static bool IsSampleFinite(in HeadTrackingRawSample sample) =>
        double.IsFinite(sample.XCm)
        && double.IsFinite(sample.YCm)
        && double.IsFinite(sample.ZCm)
        && double.IsFinite(sample.YawDeg)
        && double.IsFinite(sample.PitchDeg)
        && double.IsFinite(sample.RollDeg)
        && double.IsFinite(sample.TimestampSeconds);
}
