using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Why <see cref="AutoFrameCapModel"/> last changed the cap.</summary>
public enum AutoFrameCapReason
{
    /// <summary>Configured (start, settings change): uncapped until measured.</summary>
    Reset = 0,
    /// <summary>Uncapped frames fit a refresh divisor with margin: capped there.</summary>
    Pick = 1,
    /// <summary>The cap was missed for two windows: stepped down (or uncapped).</summary>
    Missed = 2,
    /// <summary>GPU headroom for the next divisor up over ten windows: stepped up.</summary>
    Headroom = 3,
}

/// <summary>
/// Spec 0038 L8: the <c>auto</c> frame-rate limit. On a fixed-refresh output it caps the game at the
/// largest refresh divisor (<c>refresh / n</c>, whole fps as the other refresh-relative caps) it currently
/// holds, because a held divisor makes the on-screen cadence uniform (L4: London Ultra off-modal 28.6 % →
/// 7.9 % at 53 fps) while a cap the GPU cannot hold does nothing.
/// <para>
/// Fed once per frame with the wall-clock frame interval and the main viewport's GPU time; evaluated per
/// one-second window. Uncapped: after five windows that do not hold the refresh rate, the largest
/// divisor whose period is at least 3 % longer than the median window's mean interval (hitches over 2.5×
/// the median frame left out) is picked; nothing happens while the frame rate is within 10 % of the refresh
/// (with VSync pacing the refresh, divisor 1 means uncapped). Capped: a window misses when its mean interval is over
/// 1.01 × the period or more than 10 % of its frames are over 1.25 × the period; two missed windows step
/// down at once to the divisor the measured interval fits (uncapped below <see cref="MinCapFps"/>), and
/// block the missed divisor for 30 s (doubling to 120 s if it is missed again). Stepping up needs the GPU
/// p95 below 85 % of the next divisor's period for ten consecutive held windows and 10 s since the last
/// change; GPU time read under a cap includes the GPU's lower clocks, so this errs on staying down.
/// No change comes sooner than 3 s after the previous one; a frame over 250 ms (spawn hand-off, loading)
/// restarts the measurement uncapped. Allocation-free per frame.
/// </para>
/// </summary>
public sealed class AutoFrameCapModel
{
    public const double WindowMs = 1000.0;
    public const int MinCapFps = 45;
    public const double SelectMargin = 0.03;
    public const double HeldMeanTolerance = 0.01;
    public const double LateFactor = 1.25;
    public const double MaxLateShare = 0.10;
    public const double HitchFactor = 2.5;
    public const int SettleWindows = 5;
    public const int DownWindows = 2;
    public const int UpWindows = 10;
    public const double UpGpuMargin = 0.85;
    public const double MinChangeMs = 3000.0;
    public const double MinUpMs = 10000.0;
    public const double RefreshNearFraction = 0.90;
    public const double BlockMs = 30000.0;
    public const double MaxBlockMs = 120000.0;

    /// <summary>A frame longer than this (spawn hand-off, loading, respawn) restarts the measurement uncapped.</summary>
    public const double RestartIntervalMs = 250.0;

    private const int MaxWindowFrames = 4096;

    private readonly double[] _intervals = new double[MaxWindowFrames];
    private readonly double[] _gpu = new double[MaxWindowFrames];
    private readonly double[] _scratch = new double[MaxWindowFrames];
    private readonly double[] _recentMeans = new double[SettleWindows];

    private double _refreshHz;
    private bool _vsyncPacesRefresh;
    private bool _active;
    private bool _configured;

    private int _frames;
    private int _gpuFrames;
    private double _windowMs;
    private double _clockMs;
    private double _lastChangeMs = double.NegativeInfinity;
    private int _settleStreak;
    private int _downStreak;
    private int _upStreak;
    private int _blockedDivisor;
    private double _blockedUntilMs;
    private double _blockMs = BlockMs;

    /// <summary>Current divisor of the refresh rate; 0 = uncapped.</summary>
    public int Divisor { get; private set; }

    /// <summary>Cap for <c>Engine.MaxFps</c>; 0 = uncapped.</summary>
    public int CapFps { get; private set; }

    public AutoFrameCapReason Reason { get; private set; } = AutoFrameCapReason.Reset;

    /// <summary>Cap changes since the model was configured.</summary>
    public int Changes { get; private set; }

    /// <summary>Last evaluated window: trimmed mean interval and GPU p95 (ms), for the log line.</summary>
    public double LastMeanMs { get; private set; } = double.NaN;
    public double LastGpuP95Ms { get; private set; } = double.NaN;

    /// <summary>
    /// Sets the output. <paramref name="active"/> false (variable refresh likely, refresh unknown, or the
    /// setting is not <c>auto</c>) leaves the game uncapped. <paramref name="vsyncPacesRefresh"/>: FIFO VSync
    /// already holds the game at the refresh rate, so divisor 1 is "uncapped". Any change resets the model.
    /// Returns true when <see cref="CapFps"/> changed.
    /// </summary>
    public bool Configure(double refreshHz, bool vsyncPacesRefresh, bool active)
    {
        double hz = DisplayPacingModel.IsPlausibleRefresh(refreshHz) ? refreshHz : 0.0;
        bool on = active && hz > 0.0;
        if (_configured && hz == _refreshHz && vsyncPacesRefresh == _vsyncPacesRefresh && on == _active)
        {
            return false;
        }

        _configured = true;
        _refreshHz = hz;
        _vsyncPacesRefresh = vsyncPacesRefresh;
        _active = on;
        int previous = CapFps;
        Divisor = 0;
        CapFps = 0;
        Reason = AutoFrameCapReason.Reset;
        Changes = 0;
        _lastChangeMs = double.NegativeInfinity;
        _settleStreak = 0;
        _downStreak = 0;
        _upStreak = 0;
        _blockedDivisor = 0;
        _blockMs = BlockMs;
        ResetWindow();
        return previous != 0;
    }

    /// <summary>Cap in fps for divisor <paramref name="divisor"/> of <paramref name="refreshHz"/> (nearest whole fps).</summary>
    public static int CapForDivisor(double refreshHz, int divisor) =>
        divisor <= 0 || !DisplayPacingModel.IsPlausibleRefresh(refreshHz) ? 0 : (int)(refreshHz / divisor + 0.5);

    /// <summary>
    /// One frame: wall-clock interval since the previous frame and the GPU time of the main viewport
    /// (NaN when unknown). Returns true when <see cref="CapFps"/> changed.
    /// </summary>
    public bool Push(double intervalMs, double gpuMs)
    {
        if (!_active || !(intervalMs > 0.0) || !double.IsFinite(intervalMs))
        {
            return false;
        }

        _clockMs += intervalMs;
        if (intervalMs > RestartIntervalMs)
        {
            // Loading, spawn hand-off, respawn or a stalled window: what was measured before no longer
            // applies. Start over uncapped (and unblocked) and settle again.
            ResetWindow();
            _settleStreak = 0;
            _downStreak = 0;
            _upStreak = 0;
            _blockedDivisor = 0;
            _blockMs = BlockMs;
            return Divisor != 0 && SetDivisor(0, AutoFrameCapReason.Reset);
        }

        if (_frames < MaxWindowFrames)
        {
            _intervals[_frames++] = intervalMs;
            if (double.IsFinite(gpuMs) && gpuMs > 0.0)
            {
                _gpu[_gpuFrames++] = gpuMs;
            }
        }

        _windowMs += intervalMs;
        if (_windowMs < WindowMs)
        {
            return false;
        }

        bool changed = EvaluateWindow();
        ResetWindow();
        return changed;
    }

    private bool EvaluateWindow()
    {
        int n = _frames;
        if (n == 0)
        {
            return false;
        }

        double fps = n * 1000.0 / _windowMs;
        double reference = Divisor > 0 ? 1000.0 / CapFps : Median(_intervals, n);
        double sum = 0.0;
        int kept = 0;
        int late = 0;
        for (int i = 0; i < n; i++)
        {
            double d = _intervals[i];
            if (d <= HitchFactor * reference)
            {
                sum += d;
                kept++;
            }

            if (Divisor > 0 && d > LateFactor * reference)
            {
                late++;
            }
        }

        double mean = kept > 0 ? sum / kept : _windowMs / n;
        LastMeanMs = mean;
        LastGpuP95Ms = _gpuFrames > 0 ? Percentile(_gpu, _gpuFrames, 0.95) : double.NaN;
        double sinceChange = _clockMs - _lastChangeMs;

        if (Divisor == 0)
        {
            // Near the refresh rate most frames already show for one refresh: a divisor would halve the
            // frame rate for no cadence gain (L4: 80 fps still leaves ~10 % off-modal).
            if (_vsyncPacesRefresh && fps >= _refreshHz * RefreshNearFraction)
            {
                _settleStreak = 0;
                return false;
            }

            _recentMeans[_settleStreak % SettleWindows] = mean;
            _settleStreak++;
            if (_settleStreak < SettleWindows || sinceChange < MinChangeMs)
            {
                return false;
            }

            // Median window: the first seconds after a spawn or a restart stream heavily, and a pick that
            // turns out too high is corrected by the miss rule two windows later.
            double typical = Median(_recentMeans, SettleWindows);
            int pick = FitDivisor(typical, _vsyncPacesRefresh ? 2 : 1);
            return pick > 0 && SetDivisor(pick, AutoFrameCapReason.Pick);
        }

        bool held = mean <= (1000.0 / CapFps) * (1.0 + HeldMeanTolerance) && late <= MaxLateShare * n;
        if (!held)
        {
            _upStreak = 0;
            _downStreak++;
            if (_downStreak < DownWindows || sinceChange < MinChangeMs)
            {
                return false;
            }

            // Missing the cap, the limiter does not sleep: the window's mean is what the game can do.
            int missed = Divisor;
            _blockMs = _blockedDivisor == missed && _clockMs < _blockedUntilMs + _blockMs
                ? DeterministicMath.Min(MaxBlockMs, _blockMs * 2.0)
                : BlockMs;
            _blockedDivisor = missed;
            _blockedUntilMs = _clockMs + _blockMs;
            int lower = FitDivisor(mean, missed + 1);
            return SetDivisor(lower, AutoFrameCapReason.Missed);
        }

        _downStreak = 0;
        int up = Divisor - 1;
        bool headroom = up >= 1 && !IsBlocked(up) && _gpuFrames > 0
            && LastGpuP95Ms <= 1000.0 / CapForDivisor(_refreshHz, up) * UpGpuMargin;
        _upStreak = headroom ? _upStreak + 1 : 0;
        if (_upStreak < UpWindows || sinceChange < MinUpMs)
        {
            return false;
        }

        return SetDivisor(up == 1 && _vsyncPacesRefresh ? 0 : up, AutoFrameCapReason.Headroom);
    }

    /// <summary>Smallest divisor ≥ <paramref name="from"/> whose period covers <paramref name="meanMs"/> with margin; 0 if none.</summary>
    private int FitDivisor(double meanMs, int from)
    {
        for (int d = from < 1 ? 1 : from; ; d++)
        {
            int cap = CapForDivisor(_refreshHz, d);
            if (cap < MinCapFps)
            {
                return 0;
            }

            if (!IsBlocked(d) && meanMs <= 1000.0 / cap * (1.0 - SelectMargin))
            {
                return d;
            }
        }
    }

    private bool IsBlocked(int divisor) =>
        _blockedDivisor > 0 && divisor <= _blockedDivisor && _clockMs < _blockedUntilMs;

    private bool SetDivisor(int divisor, AutoFrameCapReason reason)
    {
        int cap = CapForDivisor(_refreshHz, divisor);
        _settleStreak = 0;
        _downStreak = 0;
        _upStreak = 0;
        if (cap == CapFps)
        {
            Divisor = divisor;
            return false;
        }

        Divisor = divisor;
        CapFps = cap;
        Reason = reason;
        Changes++;
        _lastChangeMs = _clockMs;
        return true;
    }

    private void ResetWindow()
    {
        _frames = 0;
        _gpuFrames = 0;
        _windowMs = 0.0;
    }

    private double Median(double[] values, int count) => Percentile(values, count, 0.5);

    /// <summary>Nearest-rank percentile of the first <paramref name="count"/> values (sorted copy, no allocation).</summary>
    private double Percentile(double[] values, int count, double p)
    {
        Array.Copy(values, _scratch, count);
        Array.Sort(_scratch, 0, count);
        double rank = count * p;
        int index = (int)rank;
        if (index < rank)
        {
            index++;
        }

        index--;
        index = index < 0 ? 0 : index > count - 1 ? count - 1 : index;
        return _scratch[index];
    }

    public static string ToLogString(AutoFrameCapReason reason) => reason switch
    {
        AutoFrameCapReason.Pick => "pick",
        AutoFrameCapReason.Missed => "missed",
        AutoFrameCapReason.Headroom => "headroom",
        _ => "reset",
    };
}
