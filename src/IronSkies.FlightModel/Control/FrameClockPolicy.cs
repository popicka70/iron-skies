using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Why <see cref="FrameClockPolicy"/> last changed (or kept) the smoothing state.</summary>
public enum FrameClockReason
{
    /// <summary>Policy just configured; smoothing off until a cadence is measured.</summary>
    Startup = 0,
    /// <summary>No cadence Godot's smoother could follow (VSync not <c>on</c>, no integer refresh divisor or cap).</summary>
    NoCadence = 1,
    /// <summary>The frame rate holds a whole-number cadence: smoothing on.</summary>
    Held = 2,
    /// <summary>The frame rate left the cadence (GPU-bound between divisors, variable refresh): smoothing off.</summary>
    NotHeld = 3,
    /// <summary>The refresh rate, VSync mode or frame-rate cap changed: smoothing off until re-measured.</summary>
    CadenceChanged = 4,
    /// <summary>The smoothed engine clock drifted from the wall clock: smoothing off and backed off.</summary>
    ClockDrift = 5,
}

/// <summary>
/// Spec 0038 L8: decides when Godot's frame-delta smoothing (<c>OS.DeltaSmoothing</c>) may run.
/// <para>
/// Godot's smoother estimates the frame rate as a whole number of frames per second and then advances
/// the engine clock by whole multiples of that period. That is exact while the game holds the refresh
/// rate or a capped divisor (drawn motion matches the refresh to 0.005 ms RMS), but when frames are not a
/// cadence — GPU-bound between divisors, variable refresh — every frame is advanced by the estimated
/// period while real frames are shorter, and the game clock (simulation included) runs fast: 1.0–1.3 % in
/// the owner's Ultra / 160 Hz / VSync-on case (spec 0038 L1 finding 3).
/// </para>
/// <para>
/// The policy keeps smoothing off unless the measured frame rate holds a whole-number cadence Godot can
/// estimate: the frame-rate cap, or a refresh divisor that is a whole fps (160 Hz: 160 and 80; 53.3 is
/// not). Each one-second window of raw (wall-clock) frame intervals is tested against the candidate
/// period P: held when the mean interval, hitches over 2.5 P left out, is within 3 % of P and at most 10 %
/// of the frames are late (over 1.5 P). Measured windows: held 0.994–1.007, every non-held case 1.20+ or
/// 0.94−. Smoothing turns on after two consecutive held windows and off after two consecutive windows
/// that are not held, or at once when a window is more than 10 % off, the configuration changes, or the
/// smoothed engine clock is more than max(25 ms, 3 P) from the wall clock, counted since smoothing was
/// turned on, at two consecutive window ends (then it stays off for 10 s, doubling on every further trip up to 320 s: Godot locks its estimate
/// after about 1,200 smoothed frames and never re-estimates, so a later cadence it did not lock on can
/// only be followed unsmoothed). Allocation-free per frame.
/// </para>
/// </summary>
public sealed class FrameClockPolicy
{
    public const double WindowMs = 1000.0;
    public const double HeldBand = 0.03;
    public const double FarBand = 0.10;
    public const double LateFactor = 1.5;
    public const double MaxLateShare = 0.10;
    public const double HitchFactor = 2.5;
    public const int EnableWindows = 2;
    public const int DisableWindows = 2;
    public const double DriftGuardMinMs = 25.0;
    public const double DriftGuardPeriods = 3.0;
    public const int DriftGuardWindows = 2;
    public const double BackoffMs = 10000.0;
    public const double MaxBackoffMs = 320000.0;

    /// <summary>Godot's estimator only starts at 50 fps or more.</summary>
    public const int MinSmoothingFps = 50;

    /// <summary>A refresh divisor counts as a whole-number cadence within this relative distance (160/159.98 Hz).</summary>
    public const double IntegerCadenceTolerance = 0.0005;

    /// <summary>A cap at most this far above the refresh rate still paces the game (otherwise VSync does).</summary>
    public const double CapAboveRefreshTolerance = 0.005;

    private const int MaxCandidates = 4;

    private readonly int[] _candidateFps = new int[MaxCandidates];
    private readonly double[] _periodMs = new double[MaxCandidates];
    private readonly double[] _sumTrimMs = new double[MaxCandidates];
    private readonly int[] _countTrim = new int[MaxCandidates];
    private readonly int[] _late = new int[MaxCandidates];
    private int _candidates;

    private double _refreshHz = double.NaN;
    private int _capFps = -1;
    private bool _vsyncEnabled;
    private bool _configured;

    private double _windowMs;
    private int _windowFrames;
    private int _heldStreak;
    private int _heldFps;
    private int _missStreak;
    private double _clockMs;
    private double _backoffUntilMs;
    private double _backoffMs = BackoffMs;
    private int _driftTrips;
    private int _driftStrikes;
    private double _offsetMs;

    /// <summary>True when Godot's delta smoothing should be on.</summary>
    public bool Smoothing { get; private set; }

    /// <summary>The cadence smoothing follows (fps), or the last one tested; 0 when there is none.</summary>
    public int CadenceFps { get; private set; }

    public FrameClockReason Reason { get; private set; } = FrameClockReason.Startup;

    /// <summary>Engine clock minus wall clock (ms) accumulated since smoothing was last turned on.</summary>
    public double ClockOffsetMs => _offsetMs;

    /// <summary>Number of whole-number cadences the current configuration offers.</summary>
    public int CandidateCount => _candidates;

    /// <summary>
    /// Sets the presentation the policy reasons about. A change of refresh rate, cap or VSync mode turns
    /// smoothing off until the new cadence is measured. Returns true when <see cref="Smoothing"/> changed.
    /// </summary>
    /// <param name="refreshHz">Display refresh rate; 0 or NaN when unknown.</param>
    /// <param name="capFps">Frame-rate cap (<c>Engine.MaxFps</c>), 0 = uncapped.</param>
    /// <param name="vsyncEnabled">True only for FIFO VSync (<c>Enabled</c>): Godot smooths nothing else.</param>
    public bool Configure(double refreshHz, int capFps, bool vsyncEnabled)
    {
        double hz = DisplayPacingModel.IsPlausibleRefresh(refreshHz) ? refreshHz : 0.0;
        if (_configured && hz == _refreshHz && capFps == _capFps && vsyncEnabled == _vsyncEnabled)
        {
            return false;
        }

        bool first = !_configured;
        _configured = true;
        _refreshHz = hz;
        _capFps = capFps;
        _vsyncEnabled = vsyncEnabled;
        _candidates = BuildCandidates(hz, capFps, vsyncEnabled, _candidateFps);
        for (int i = 0; i < _candidates; i++)
        {
            _periodMs[i] = 1000.0 / _candidateFps[i];
        }

        ResetWindow();
        _heldStreak = 0;
        _missStreak = 0;
        _heldFps = 0;
        _driftTrips = 0;
        _backoffMs = BackoffMs;
        _backoffUntilMs = 0.0;
        CadenceFps = _candidates > 0 ? _candidateFps[0] : 0;
        bool was = Smoothing;
        Smoothing = false;
        Reason = first ? FrameClockReason.Startup
            : _candidates == 0 ? FrameClockReason.NoCadence
            : FrameClockReason.CadenceChanged;
        return was;
    }

    /// <summary>
    /// One frame: <paramref name="rawMs"/> is the wall-clock interval since the previous frame,
    /// <paramref name="engineMs"/> the frame delta the engine used. Returns true when
    /// <see cref="Smoothing"/> changed.
    /// </summary>
    public bool Push(double rawMs, double engineMs)
    {
        if (!_configured || !(rawMs > 0.0) || !double.IsFinite(rawMs))
        {
            return false;
        }

        // Godot passes intervals over one second through unsmoothed (suspend, loading); so do we.
        if (rawMs > 1000.0)
        {
            ResetWindow();
            return false;
        }

        _clockMs += rawMs;
        if (Smoothing && double.IsFinite(engineMs))
        {
            _offsetMs += engineMs - rawMs;
        }

        if (_candidates == 0)
        {
            return false;
        }

        for (int i = 0; i < _candidates; i++)
        {
            double p = _periodMs[i];
            if (rawMs > LateFactor * p)
            {
                _late[i]++;
            }

            if (rawMs <= HitchFactor * p)
            {
                _sumTrimMs[i] += rawMs;
                _countTrim[i]++;
            }
        }

        _windowMs += rawMs;
        _windowFrames++;
        if (_windowMs < WindowMs)
        {
            return false;
        }

        bool changed = CheckDriftGuard() || EvaluateWindow();
        ResetWindow();
        return changed;
    }

    /// <summary>
    /// At a window end: a smoothed engine clock more than max(25 ms, 3 P) away from the wall clock at two
    /// consecutive window ends turns smoothing off. Checked once per window and only when sustained, so a
    /// single long frame that the two clocks attribute to neighbouring frames cannot trip it.
    /// </summary>
    private bool CheckDriftGuard()
    {
        if (!Smoothing)
        {
            _driftStrikes = 0;
            return false;
        }

        double limit = DeterministicMath.Max(DriftGuardMinMs, DriftGuardPeriods * 1000.0 / CadenceFps);
        if (DeterministicMath.Abs(_offsetMs) <= limit)
        {
            _driftStrikes = 0;
            return false;
        }

        if (++_driftStrikes < DriftGuardWindows)
        {
            return false;
        }

        Smoothing = false;
        Reason = FrameClockReason.ClockDrift;
        // Repeated trips on the same cadence (Godot's estimate locked on another rate) back off
        // exponentially, so the clock error they leave stays far below 0.1 %.
        _backoffMs = _driftTrips > 0 ? DeterministicMath.Min(MaxBackoffMs, _backoffMs * 2.0) : BackoffMs;
        _driftTrips++;
        _backoffUntilMs = _clockMs + _backoffMs;
        _driftStrikes = 0;
        _heldStreak = 0;
        _missStreak = 0;
        return true;
    }

    private bool EvaluateWindow()
    {
        // The candidate whose period the window's trimmed mean is closest to.
        int best = -1;
        double bestDev = double.PositiveInfinity;
        for (int i = 0; i < _candidates; i++)
        {
            if (_countTrim[i] == 0)
            {
                continue;
            }

            double dev = DeterministicMath.Abs(_sumTrimMs[i] / _countTrim[i] / _periodMs[i] - 1.0);
            if (dev < bestDev)
            {
                bestDev = dev;
                best = i;
            }
        }

        bool held = best >= 0 && bestDev <= HeldBand && _late[best] <= MaxLateShare * _windowFrames;
        int fps = best >= 0 ? _candidateFps[best] : 0;
        if (Smoothing)
        {
            bool sameCadence = fps == CadenceFps;
            if (held && sameCadence)
            {
                _missStreak = 0;
                return false;
            }

            _missStreak++;
            bool far = !sameCadence || bestDev > FarBand;
            if (far || _missStreak >= DisableWindows)
            {
                Smoothing = false;
                Reason = FrameClockReason.NotHeld;
                _missStreak = 0;
                _heldStreak = 0;
                return true;
            }

            return false;
        }

        if (!held)
        {
            _heldStreak = 0;
            return false;
        }

        _heldStreak = fps == _heldFps ? _heldStreak + 1 : 1;
        _heldFps = fps;
        if (_heldStreak < EnableWindows || _clockMs < _backoffUntilMs)
        {
            return false;
        }

        Smoothing = true;
        CadenceFps = fps;
        Reason = FrameClockReason.Held;
        _offsetMs = 0.0;
        _missStreak = 0;
        return true;
    }

    private void ResetWindow()
    {
        _windowMs = 0.0;
        _windowFrames = 0;
        Array.Clear(_sumTrimMs);
        Array.Clear(_countTrim);
        Array.Clear(_late);
    }

    /// <summary>
    /// Whole-number cadences Godot's smoother can follow for this presentation, highest first: the cap
    /// when it paces the game, else the refresh divisors that are a whole fps within
    /// <see cref="IntegerCadenceTolerance"/>; only with FIFO VSync and at or above
    /// <see cref="MinSmoothingFps"/>. Returns the count written to <paramref name="fps"/>.
    /// </summary>
    public static int BuildCandidates(double refreshHz, int capFps, bool vsyncEnabled, Span<int> fps)
    {
        if (!vsyncEnabled || fps.Length == 0)
        {
            return 0;
        }

        bool refreshKnown = DisplayPacingModel.IsPlausibleRefresh(refreshHz);
        if (capFps > 0 && (!refreshKnown || capFps <= refreshHz * (1.0 + CapAboveRefreshTolerance)))
        {
            if (capFps < MinSmoothingFps)
            {
                return 0;
            }

            fps[0] = capFps;
            return 1;
        }

        if (!refreshKnown)
        {
            return 0;
        }

        int count = 0;
        for (int divisor = 1; count < fps.Length; divisor++)
        {
            double rate = refreshHz / divisor;
            if (rate < MinSmoothingFps)
            {
                break;
            }

            int whole = (int)(rate + 0.5);
            if (DeterministicMath.Abs(rate - whole) <= IntegerCadenceTolerance * rate)
            {
                fps[count++] = whole;
            }
        }

        return count;
    }

    public static string ToLogString(FrameClockReason reason) => reason switch
    {
        FrameClockReason.NoCadence => "no-cadence",
        FrameClockReason.Held => "held",
        FrameClockReason.NotHeld => "not-held",
        FrameClockReason.CadenceChanged => "cadence-changed",
        FrameClockReason.ClockDrift => "clock-drift",
        _ => "startup",
    };
}
