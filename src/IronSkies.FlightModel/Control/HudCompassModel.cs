using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>One visible graduation mark on the scrollable HUD heading tape.</summary>
public readonly record struct CompassTick(
    int Degree,
    double DeltaDegrees,
    bool IsMajor,
    bool IsCardinalOrIntercardinal,
    string? Label);

/// <summary>
/// Engine-free, zero-allocation, deterministic model for the top-center graphical HUD
/// compass tape. Uses pure <c>double</c> and <see cref="DeterministicMath"/> only, and
/// caches all heading and tape label strings at startup so per-frame HUD updates allocate
/// 0 bytes.
/// </summary>
public sealed class HudCompassModel
{
    public const double TickStepDegrees = 5.0;
    public const double MajorTickStepDegrees = 10.0;
    public const double DefaultHalfSpanDegrees = 45.0;
    public const int MaxVisibleTicks = 32;

    private static readonly string[] DegreeReadoutStrings = BuildDegreeReadoutStrings();
    private static readonly string?[] TapeLabels = BuildTapeLabels();
    private static readonly string[] CardinalNames =
    {
        "N", "NE", "E", "SE", "S", "SW", "W", "NW",
    };

    private readonly CompassTick[] _ticks = new CompassTick[MaxVisibleTicks];

    public double HeadingDegrees { get; private set; }
    public int DisplayHeadingDegrees { get; private set; }
    public string HeadingText { get; private set; } = DegreeReadoutStrings[0];
    public string CardinalText { get; private set; } = CardinalNames[0];

    public bool HasHomeBearing { get; private set; }
    public double HomeBearingDegrees { get; private set; }
    public double HomeBearingDeltaDegrees { get; private set; }
    public bool HomeBearingClampedLeft { get; private set; }
    public bool HomeBearingClampedRight { get; private set; }
    public string HomeBearingText { get; private set; } = string.Empty;

    public int VisibleTickCount { get; private set; }

    public ReadOnlySpan<CompassTick> VisibleTicks => _ticks.AsSpan(0, VisibleTickCount);

    public CompassTick GetTick(int index)
    {
        if ((uint)index >= (uint)VisibleTickCount)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        return _ticks[index];
    }

    /// <summary>Wraps any finite angle in degrees into <c>[0, 360)</c>.</summary>
    public static double WrapDegrees(double degrees)
    {
        if (!double.IsFinite(degrees))
        {
            return 0.0;
        }

        double wrapped = degrees % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        if (wrapped >= 360.0)
        {
            wrapped = 0.0;
        }

        return wrapped;
    }

    /// <summary>
    /// Shortest signed angular difference <c>toDegrees - fromDegrees</c> in <c>(-180, 180]</c>.
    /// Positive means clockwise / to the right of the current heading.
    /// </summary>
    public static double ShortestDeltaDegrees(double fromDegrees, double toDegrees)
    {
        if (!double.IsFinite(fromDegrees) || !double.IsFinite(toDegrees))
        {
            return 0.0;
        }

        double delta = WrapDegrees(toDegrees - fromDegrees);
        if (delta > 180.0)
        {
            delta -= 360.0;
        }

        return delta;
    }

    /// <summary>Rounds a heading in degrees to an integer in <c>[0, 359]</c> (never <c>360</c>).</summary>
    public static int RoundedHeadingDegrees(double degrees)
    {
        double wrapped = WrapDegrees(degrees);
        int rounded = (int)DeterministicMath.Floor(wrapped + 0.5);
        return rounded >= 360 ? rounded % 360 : rounded;
    }

    /// <summary>Returns a pre-allocated <c>"000°"</c>..<c>"359°"</c> string (0 B allocation).</summary>
    public static string FormatHeadingDegrees(int degree)
    {
        int wrapped = degree % 360;
        if (wrapped < 0)
        {
            wrapped += 360;
        }

        return DegreeReadoutStrings[wrapped];
    }

    /// <summary>Returns the cached 8-point compass cardinal/intercardinal label for a heading.</summary>
    public static string CardinalLabel(double headingDegrees)
    {
        double wrapped = WrapDegrees(headingDegrees);
        int sector = (int)DeterministicMath.Floor((wrapped + 22.5) / 45.0) & 7;
        return CardinalNames[sector];
    }

    /// <summary>
    /// Returns the tape label (<c>"N"</c>, <c>"NE"</c>, <c>"03"</c>, etc.) for an integer
    /// degree on a <c>5°</c> tick, or <c>null</c> if that tick is unlabeled.
    /// </summary>
    public static string? LabelForTickDegree(int degree)
    {
        int wrapped = degree % 360;
        if (wrapped < 0)
        {
            wrapped += 360;
        }

        if (wrapped % 5 != 0)
        {
            return null;
        }

        return TapeLabels[wrapped / 5];
    }

    /// <summary>
    /// Computes aircraft true heading in <c>[0, 360)</c> degrees from an ENU body orientation
    /// (body <c>+X</c> forward, ENU <c>+X</c> east, <c>+Y</c> north).
    /// </summary>
    public static double HeadingDegreesFromEnuOrientation(Quat orientation)
    {
        Vec3 forward = orientation.Rotate(Vec3.UnitX);
        if (!double.IsFinite(forward.X) || !double.IsFinite(forward.Y))
        {
            return 0.0;
        }

        double rad = DeterministicMath.Atan2(forward.X, forward.Y);
        return WrapDegrees(rad * (180.0 / DeterministicMath.Pi));
    }

    /// <summary>
    /// Computes bearing in <c>[0, 360)</c> degrees from <paramref name="aircraftPositionEnu"/>
    /// toward a flat-ENU home coordinate, or <c>null</c> when within 1 metre.
    /// </summary>
    public static double? HomeBearingDegreesFromEnu(
        Vec3 aircraftPositionEnu,
        double homeEast,
        double homeNorth)
    {
        double dx = homeEast - aircraftPositionEnu.X;
        double dy = homeNorth - aircraftPositionEnu.Y;
        if (!double.IsFinite(dx) || !double.IsFinite(dy))
        {
            return null;
        }

        if (dx * dx + dy * dy < 1.0)
        {
            return null;
        }

        double rad = DeterministicMath.Atan2(dx, dy);
        return WrapDegrees(rad * (180.0 / DeterministicMath.Pi));
    }

    /// <summary>
    /// Recomputes compass state, visible <c>5°</c>/<c>10°</c> ticks, cached digital heading
    /// text, and home-airfield bearing bug delta with zero allocations.
    /// </summary>
    public void Update(
        double headingDegrees,
        double? homeBearingDegrees = null,
        double halfSpanDegrees = DefaultHalfSpanDegrees)
    {
        double wrappedHeading = WrapDegrees(headingDegrees);
        double clampedSpan = double.IsFinite(halfSpanDegrees)
            ? DeterministicMath.Clamp(halfSpanDegrees, 15.0, 75.0)
            : DefaultHalfSpanDegrees;

        HeadingDegrees = wrappedHeading;
        DisplayHeadingDegrees = RoundedHeadingDegrees(wrappedHeading);
        HeadingText = DegreeReadoutStrings[DisplayHeadingDegrees];
        CardinalText = CardinalLabel(wrappedHeading);

        if (homeBearingDegrees is double hb && double.IsFinite(hb))
        {
            double wrappedHome = WrapDegrees(hb);
            double delta = ShortestDeltaDegrees(wrappedHeading, wrappedHome);
            HasHomeBearing = true;
            HomeBearingDegrees = wrappedHome;
            HomeBearingDeltaDegrees = delta;
            HomeBearingClampedLeft = delta < -clampedSpan;
            HomeBearingClampedRight = delta > clampedSpan;
            HomeBearingText = DegreeReadoutStrings[RoundedHeadingDegrees(wrappedHome)];
        }
        else
        {
            HasHomeBearing = false;
            HomeBearingDegrees = 0.0;
            HomeBearingDeltaDegrees = 0.0;
            HomeBearingClampedLeft = false;
            HomeBearingClampedRight = false;
            HomeBearingText = string.Empty;
        }

        int firstStep = (int)DeterministicMath.Floor((wrappedHeading - clampedSpan) / TickStepDegrees);
        int lastStep = (int)DeterministicMath.Floor((wrappedHeading + clampedSpan) / TickStepDegrees) + 1;
        int count = 0;
        for (int step = firstStep; step <= lastStep && count < MaxVisibleTicks; step++)
        {
            double rawDeg = step * TickStepDegrees;
            double delta = rawDeg - wrappedHeading;
            if (delta < -clampedSpan - 0.001 || delta > clampedSpan + 0.001)
            {
                continue;
            }

            int wrappedTickDeg = step * 5 % 360;
            if (wrappedTickDeg < 0)
            {
                wrappedTickDeg += 360;
            }

            bool isMajor = wrappedTickDeg % 10 == 0;
            bool isCardinalOrInter = wrappedTickDeg % 45 == 0;
            string? label = TapeLabels[wrappedTickDeg / 5];
            _ticks[count++] = new CompassTick(
                wrappedTickDeg,
                delta,
                isMajor,
                isCardinalOrInter,
                label);
        }

        VisibleTickCount = count;
    }

    private static string[] BuildDegreeReadoutStrings()
    {
        var table = new string[360];
        for (int i = 0; i < 360; i++)
        {
            table[i] = string.Create(4, i, static (span, deg) =>
            {
                span[0] = (char)('0' + deg / 100);
                span[1] = (char)('0' + (deg / 10) % 10);
                span[2] = (char)('0' + deg % 10);
                span[3] = '°';
            });
        }

        return table;
    }

    private static string?[] BuildTapeLabels()
    {
        var labels = new string?[72];
        for (int idx = 0; idx < 72; idx++)
        {
            int deg = idx * 5;
            labels[idx] = deg switch
            {
                0 => "N",
                30 => "03",
                45 => "NE",
                60 => "06",
                90 => "E",
                120 => "12",
                135 => "SE",
                150 => "15",
                180 => "S",
                210 => "21",
                225 => "SW",
                240 => "24",
                270 => "W",
                300 => "30",
                315 => "NW",
                330 => "33",
                _ => null,
            };
        }

        return labels;
    }
}
