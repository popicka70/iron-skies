using System;

namespace IronSkies.Game;

/// <summary>Touchdown vertical sink-rate grade evaluated upon landing after flight.</summary>
public enum TouchdownGrade : byte
{
    None = 0,
    Smooth = 1,
    Firm = 2,
    Hard = 3,
}

/// <summary>High-level sortie disposition shown on the 1944 Operations Log badge.</summary>
public enum SortieOutcome : byte
{
    Airborne = 0,
    Landed = 1,
    MissionAccomplished = 2,
    AirframeLost = 3,
}

/// <summary>Deterministic showcase presets selected via <c>--demo-debrief &lt;mode&gt;</c>.</summary>
public enum SortieDebriefDemoMode : byte
{
    None = 0,
    Combat = 1,
    Landing = 2,
    CzechLocale = 3,
    GermanLocale = 4,
    FrenchLocale = 5,
    PolishLocale = 6,
    AirframeLost = 7,
}

/// <summary>
/// Per-frame observational input sampled from the flight simulation for the sortie
/// debrief tracker. Pure value type; zero heap allocations.
/// </summary>
public readonly record struct SortieFrameInput(
    double DeltaSeconds,
    double GroundSpeedMs,
    double IndicatedAirspeedMs,
    double AltitudeMeters,
    double LoadFactorG,
    double VerticalSpeedMs,
    bool OnGround,
    bool AirframeLost,
    bool MissionComplete,
    int EnemyFightersDowned,
    int BombersDowned,
    int StrikeTargetsDestroyed,
    int RoundsFired,
    int RoundsHit,
    int OrdnanceReleased);

/// <summary>
/// Immutable, zero-allocation summary snapshot of the current or completed sortie.
/// </summary>
public readonly record struct SortieDebriefSnapshot(
    double DurationSeconds,
    double DistanceKm,
    double PeakIasKmh,
    double PeakIasKt,
    double PeakAltitudeM,
    double PeakPositiveG,
    double PeakNegativeG,
    int EnemyFightersDowned,
    int BombersDowned,
    int StrikeTargetsDestroyed,
    int RoundsFired,
    int RoundsHit,
    double HitAccuracyPercent,
    int OrdnanceReleased,
    bool HasTouchdown,
    double TouchdownSinkRateMs,
    TouchdownGrade TouchdownGrade,
    SortieOutcome Outcome)
{
    /// <summary>Whole elapsed minutes component for <c>MM:SS</c> display.</summary>
    public int DurationMinutes
    {
        get
        {
            int totalSeconds = DurationSeconds > 0.0 && double.IsFinite(DurationSeconds)
                ? (int)DurationSeconds
                : 0;
            return totalSeconds / 60;
        }
    }

    /// <summary>Remaining seconds (<c>0..59</c>) component for <c>MM:SS</c> display.</summary>
    public int DurationRemainderSeconds
    {
        get
        {
            int totalSeconds = DurationSeconds > 0.0 && double.IsFinite(DurationSeconds)
                ? (int)DurationSeconds
                : 0;
            return totalSeconds % 60;
        }
    }

    /// <summary>Combined count of downed aircraft and destroyed strike targets.</summary>
    public int TotalKills => EnemyFightersDowned + BombersDowned + StrikeTargetsDestroyed;
}

/// <summary>
/// Engine-free, deterministic, zero-allocation WWII post-flight sortie debriefing tracker
/// and summary evaluator. Observes read-only flight and combat telemetry without mutating
/// simulation state.
/// </summary>
public sealed class SortieDebriefModel
{
    /// <summary>Upper bound (exclusive) for a <see cref="TouchdownGrade.Smooth"/> landing (m/s).</summary>
    public const double SmoothTouchdownMaxSinkMs = 1.8;

    /// <summary>Upper bound (inclusive) for a <see cref="TouchdownGrade.Firm"/> landing (m/s).</summary>
    public const double FirmTouchdownMaxSinkMs = 3.2;

    /// <summary>Conversion factor from m/s to km/h.</summary>
    public const double KmhPerMs = 3.6;

    /// <summary>Conversion factor from m/s to knots (1852 m/h).</summary>
    public const double KnotsPerMs = 1.9438444924406048;

    /// <summary>Upper clamp for sanitized airspeed/ground-speed samples (m/s).</summary>
    public const double MaxSafeSpeedMs = 1_000.0;

    /// <summary>Upper clamp for sanitized altitude samples (m MSL).</summary>
    public const double MaxSafeAltitudeM = 30_000.0;

    /// <summary>Lower clamp for sanitized normal load-factor samples (G).</summary>
    public const double MinSafeG = -20.0;

    /// <summary>Upper clamp for sanitized normal load-factor samples (G).</summary>
    public const double MaxSafeG = 25.0;

    /// <summary>Upper clamp for sanitized vertical sink-rate samples (m/s).</summary>
    public const double MaxSafeSinkRateMs = 200.0;

    /// <summary>Upper clamp for sanitized single-step delta time (s).</summary>
    public const double MaxSafeDeltaSeconds = 86_400.0;

    private double _durationSeconds;
    private double _distanceMeters;
    private double _peakIasMs;
    private double _peakAltitudeM;
    private double _peakPositiveG;
    private double _peakNegativeG;
    private int _enemyFightersDowned;
    private int _bombersDowned;
    private int _strikeTargetsDestroyed;
    private int _roundsFired;
    private int _roundsHit;
    private int _ordnanceReleased;
    private bool _hasSample;
    private bool _wasAirborne;
    private bool _prevOnGround;
    private bool _onGround;
    private bool _airframeLost;
    private bool _missionComplete;
    private bool _hasTouchdown;
    private double _lastAirborneSinkRateMs;
    private double _touchdownSinkRateMs;
    private TouchdownGrade _touchdownGrade;

    /// <summary>Clears all accumulated sortie telemetry back to a fresh pre-flight state.</summary>
    public void Reset()
    {
        _durationSeconds = 0.0;
        _distanceMeters = 0.0;
        _peakIasMs = 0.0;
        _peakAltitudeM = 0.0;
        _peakPositiveG = 0.0;
        _peakNegativeG = 0.0;
        _enemyFightersDowned = 0;
        _bombersDowned = 0;
        _strikeTargetsDestroyed = 0;
        _roundsFired = 0;
        _roundsHit = 0;
        _ordnanceReleased = 0;
        _hasSample = false;
        _wasAirborne = false;
        _prevOnGround = false;
        _onGround = false;
        _airframeLost = false;
        _missionComplete = false;
        _hasTouchdown = false;
        _lastAirborneSinkRateMs = 0.0;
        _touchdownSinkRateMs = 0.0;
        _touchdownGrade = TouchdownGrade.None;
    }

    /// <summary>
    /// Integrates one frame of flight &amp; combat telemetry. Strictly zero allocations,
    /// deterministic, and immune to <see cref="double.NaN"/> / infinity inputs.
    /// </summary>
    public void Step(in SortieFrameInput input)
    {
        double dt = SanitizeNonNegative(input.DeltaSeconds, MaxSafeDeltaSeconds);
        double groundSpeedMs = SanitizeNonNegative(input.GroundSpeedMs, MaxSafeSpeedMs);
        double iasMs = SanitizeNonNegative(input.IndicatedAirspeedMs, MaxSafeSpeedMs);
        double altitudeM = SanitizeNonNegative(input.AltitudeMeters, MaxSafeAltitudeM);

        bool wasLost = _airframeLost;
        if (input.AirframeLost)
        {
            _airframeLost = true;
        }

        if (input.MissionComplete && !_airframeLost)
        {
            _missionComplete = true;
        }

        // Accumulate sortie clock and ground track while the airframe is still active.
        if (!wasLost)
        {
            _durationSeconds += dt;
            _distanceMeters += groundSpeedMs * dt;

            if (iasMs > _peakIasMs)
            {
                _peakIasMs = iasMs;
            }

            if (altitudeM > _peakAltitudeM)
            {
                _peakAltitudeM = altitudeM;
            }

            if (double.IsFinite(input.LoadFactorG))
            {
                double safeG = Clamp(input.LoadFactorG, MinSafeG, MaxSafeG);
                if (safeG > _peakPositiveG)
                {
                    _peakPositiveG = safeG;
                }

                if (safeG < _peakNegativeG)
                {
                    _peakNegativeG = safeG;
                }
            }
        }

        // Monotonic non-negative combat counters.
        if (input.EnemyFightersDowned > _enemyFightersDowned)
        {
            _enemyFightersDowned = input.EnemyFightersDowned;
        }

        if (input.BombersDowned > _bombersDowned)
        {
            _bombersDowned = input.BombersDowned;
        }

        if (input.StrikeTargetsDestroyed > _strikeTargetsDestroyed)
        {
            _strikeTargetsDestroyed = input.StrikeTargetsDestroyed;
        }

        if (input.RoundsFired > _roundsFired)
        {
            _roundsFired = input.RoundsFired;
        }

        if (input.RoundsHit > _roundsHit)
        {
            _roundsHit = input.RoundsHit;
        }

        if (input.OrdnanceReleased > _ordnanceReleased)
        {
            _ordnanceReleased = input.OrdnanceReleased;
        }

        double currentSinkMs = double.IsFinite(input.VerticalSpeedMs) && input.VerticalSpeedMs < 0.0
            ? Clamp(-input.VerticalSpeedMs, 0.0, MaxSafeSinkRateMs)
            : 0.0;

        if (!input.OnGround)
        {
            _wasAirborne = true;
            _lastAirborneSinkRateMs = currentSinkMs;
        }
        else if (_hasSample && !_prevOnGround && _wasAirborne && !_airframeLost)
        {
            // Transition from airborne to ground contact: capture the impact sink rate
            // using the greater of the contact-frame vertical speed and the immediately
            // preceding airborne frame (in case gear spring reaction damped Z in-tick).
            double touchdownSink = currentSinkMs >= _lastAirborneSinkRateMs
                ? currentSinkMs
                : _lastAirborneSinkRateMs;
            _hasTouchdown = true;
            _touchdownSinkRateMs = touchdownSink;
            _touchdownGrade = GradeTouchdown(touchdownSink);
        }

        _onGround = input.OnGround;
        _prevOnGround = input.OnGround;
        _hasSample = true;
    }

    /// <summary>Evaluates an immutable snapshot of the sortie state with zero allocations.</summary>
    public SortieDebriefSnapshot Evaluate()
    {
        SortieOutcome outcome;
        if (_airframeLost)
        {
            outcome = SortieOutcome.AirframeLost;
        }
        else if (_missionComplete)
        {
            outcome = SortieOutcome.MissionAccomplished;
        }
        else if (_onGround && _hasTouchdown)
        {
            outcome = SortieOutcome.Landed;
        }
        else
        {
            outcome = SortieOutcome.Airborne;
        }

        return new SortieDebriefSnapshot(
            DurationSeconds: _durationSeconds,
            DistanceKm: _distanceMeters * 0.001,
            PeakIasKmh: _peakIasMs * KmhPerMs,
            PeakIasKt: _peakIasMs * KnotsPerMs,
            PeakAltitudeM: _peakAltitudeM,
            PeakPositiveG: _peakPositiveG,
            PeakNegativeG: _peakNegativeG,
            EnemyFightersDowned: _enemyFightersDowned,
            BombersDowned: _bombersDowned,
            StrikeTargetsDestroyed: _strikeTargetsDestroyed,
            RoundsFired: _roundsFired,
            RoundsHit: _roundsHit,
            HitAccuracyPercent: ComputeHitAccuracyPercent(_roundsFired, _roundsHit),
            OrdnanceReleased: _ordnanceReleased,
            HasTouchdown: _hasTouchdown,
            TouchdownSinkRateMs: _touchdownSinkRateMs,
            TouchdownGrade: _touchdownGrade,
            Outcome: outcome);
    }

    /// <summary>
    /// Grades touchdown sink rate in m/s:
    /// <see cref="TouchdownGrade.Smooth"/> (&lt; 1.8 m/s),
    /// <see cref="TouchdownGrade.Firm"/> (1.8–3.2 m/s inclusive),
    /// <see cref="TouchdownGrade.Hard"/> (&gt; 3.2 m/s).
    /// Non-finite values return <see cref="TouchdownGrade.None"/>.
    /// </summary>
    public static TouchdownGrade GradeTouchdown(double sinkRateMs)
    {
        if (!double.IsFinite(sinkRateMs))
        {
            return TouchdownGrade.None;
        }

        double sink = sinkRateMs < 0.0 ? 0.0 : sinkRateMs;
        if (sink < SmoothTouchdownMaxSinkMs)
        {
            return TouchdownGrade.Smooth;
        }

        if (sink <= FirmTouchdownMaxSinkMs)
        {
            return TouchdownGrade.Firm;
        }

        return TouchdownGrade.Hard;
    }

    /// <summary>
    /// Computes safe gunnery hit accuracy in <c>[0, 100]</c> percent (returns <c>0.0</c>
    /// when <paramref name="roundsFired"/> &lt;= 0).
    /// </summary>
    public static double ComputeHitAccuracyPercent(int roundsFired, int roundsHit)
    {
        if (roundsFired <= 0 || roundsHit <= 0)
        {
            return 0.0;
        }

        double pct = (double)roundsHit / roundsFired * 100.0;
        return Clamp(pct, 0.0, 100.0);
    }

    /// <summary>
    /// Formats sortie duration as <c>MM:SS</c> directly into <paramref name="destination"/>
    /// with zero managed allocations. Returns the number of characters written.
    /// </summary>
    public static int FormatDuration(double durationSeconds, Span<char> destination)
    {
        int totalSeconds = durationSeconds > 0.0 && double.IsFinite(durationSeconds)
            ? (int)durationSeconds
            : 0;
        int minutes = totalSeconds / 60;
        int seconds = totalSeconds % 60;

        int pos = 0;
        if (minutes >= 100)
        {
            if (destination.Length < 6)
            {
                return 0;
            }

            // Support sorties >= 100 minutes (up to 999:59).
            if (minutes > 999)
            {
                minutes = 999;
            }

            destination[pos++] = (char)('0' + (minutes / 100));
            destination[pos++] = (char)('0' + ((minutes / 10) % 10));
            destination[pos++] = (char)('0' + (minutes % 10));
        }
        else
        {
            if (destination.Length < 5)
            {
                return 0;
            }

            destination[pos++] = (char)('0' + (minutes / 10));
            destination[pos++] = (char)('0' + (minutes % 10));
        }

        destination[pos++] = ':';
        destination[pos++] = (char)('0' + (seconds / 10));
        destination[pos++] = (char)('0' + (seconds % 10));
        return pos;
    }

    /// <summary>Parses a <c>--demo-debrief</c> CLI option value into a deterministic mode.</summary>
    public static SortieDebriefDemoMode ParseDemoMode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return SortieDebriefDemoMode.None;
        }

        string normalized = raw.Trim().ToLowerInvariant();
        return normalized switch
        {
            "combat" => SortieDebriefDemoMode.Combat,
            "landing" or "smooth-landing" => SortieDebriefDemoMode.Landing,
            "cs" or "cs-locale" or "czech" => SortieDebriefDemoMode.CzechLocale,
            "de" or "de-locale" or "german" => SortieDebriefDemoMode.GermanLocale,
            "fr" or "fr-locale" or "french" => SortieDebriefDemoMode.FrenchLocale,
            "pl" or "pl-locale" or "polish" => SortieDebriefDemoMode.PolishLocale,
            "lost" or "airframe-lost" => SortieDebriefDemoMode.AirframeLost,
            _ => SortieDebriefDemoMode.None,
        };
    }

    /// <summary>
    /// Returns the transient locale code requested by a locale-specific demo mode (or
    /// <see langword="null"/> when the active language should be preserved).
    /// </summary>
    public static string? DemoLocaleOverride(SortieDebriefDemoMode mode) => mode switch
    {
        SortieDebriefDemoMode.CzechLocale => "cs",
        SortieDebriefDemoMode.GermanLocale => "de",
        SortieDebriefDemoMode.FrenchLocale => "fr",
        SortieDebriefDemoMode.PolishLocale => "pl",
        _ => null,
    };

    /// <summary>
    /// Produces a deterministic, authentic 1944 showcase snapshot for <c>--demo-debrief</c>.
    /// Never used during normal gameplay when the flag is absent.
    /// </summary>
    public static SortieDebriefSnapshot CreateDemoSnapshot(SortieDebriefDemoMode mode) => mode switch
    {
        SortieDebriefDemoMode.Landing => new SortieDebriefSnapshot(
            DurationSeconds: 12 * 60 + 18,
            DistanceKm: 84.6,
            PeakIasKmh: 492.0,
            PeakIasKt: 492.0 / KmhPerMs * KnotsPerMs,
            PeakAltitudeM: 2460.0,
            PeakPositiveG: 3.1,
            PeakNegativeG: -0.4,
            EnemyFightersDowned: 0,
            BombersDowned: 0,
            StrikeTargetsDestroyed: 0,
            RoundsFired: 0,
            RoundsHit: 0,
            HitAccuracyPercent: 0.0,
            OrdnanceReleased: 0,
            HasTouchdown: true,
            TouchdownSinkRateMs: 1.1,
            TouchdownGrade: TouchdownGrade.Smooth,
            Outcome: SortieOutcome.Landed),

        SortieDebriefDemoMode.AirframeLost => new SortieDebriefSnapshot(
            DurationSeconds: 9 * 60 + 04,
            DistanceKm: 63.2,
            PeakIasKmh: 638.0,
            PeakIasKt: 638.0 / KmhPerMs * KnotsPerMs,
            PeakAltitudeM: 3910.0,
            PeakPositiveG: 6.4,
            PeakNegativeG: -1.9,
            EnemyFightersDowned: 1,
            BombersDowned: 0,
            StrikeTargetsDestroyed: 0,
            RoundsFired: 260,
            RoundsHit: 54,
            HitAccuracyPercent: ComputeHitAccuracyPercent(260, 54),
            OrdnanceReleased: 0,
            HasTouchdown: false,
            TouchdownSinkRateMs: 0.0,
            TouchdownGrade: TouchdownGrade.None,
            Outcome: SortieOutcome.AirframeLost),

        _ => new SortieDebriefSnapshot(
            DurationSeconds: 18 * 60 + 42,
            DistanceKm: 146.8,
            PeakIasKmh: 612.0,
            PeakIasKt: 612.0 / KmhPerMs * KnotsPerMs,
            PeakAltitudeM: 4820.0,
            PeakPositiveG: 5.6,
            PeakNegativeG: -1.4,
            EnemyFightersDowned: 3,
            BombersDowned: 1,
            StrikeTargetsDestroyed: 2,
            RoundsFired: 420,
            RoundsHit: 118,
            HitAccuracyPercent: ComputeHitAccuracyPercent(420, 118),
            OrdnanceReleased: 2,
            HasTouchdown: true,
            TouchdownSinkRateMs: 1.4,
            TouchdownGrade: TouchdownGrade.Smooth,
            Outcome: SortieOutcome.MissionAccomplished),
    };

    /// <summary>Returns the localization key for <paramref name="outcome"/>.</summary>
    public static string OutcomeLocaleKey(SortieOutcome outcome) => outcome switch
    {
        SortieOutcome.Landed => "debrief.outcome.landed",
        SortieOutcome.MissionAccomplished => "debrief.outcome.mission_accomplished",
        SortieOutcome.AirframeLost => "debrief.outcome.airframe_lost",
        _ => "debrief.outcome.airborne",
    };

    /// <summary>Returns the localization key for <paramref name="grade"/>.</summary>
    public static string TouchdownGradeLocaleKey(TouchdownGrade grade) => grade switch
    {
        TouchdownGrade.Smooth => "debrief.touchdown.smooth",
        TouchdownGrade.Firm => "debrief.touchdown.firm",
        TouchdownGrade.Hard => "debrief.touchdown.hard",
        _ => "debrief.touchdown.none",
    };

    private static double SanitizeNonNegative(double value, double max)
    {
        if (!double.IsFinite(value) || value <= 0.0)
        {
            return 0.0;
        }

        return value > max ? max : value;
    }

    private static double Clamp(double value, double min, double max)
    {
        if (value < min)
        {
            return min;
        }

        return value > max ? max : value;
    }
}
