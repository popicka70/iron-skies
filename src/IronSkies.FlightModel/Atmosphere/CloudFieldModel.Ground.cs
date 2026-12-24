using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Water that rain and snow have left at a place (spec 0086, step 8).</summary>
/// <param name="FilmMm">Water still on the surface; it drains and dries.</param>
/// <param name="FallenMm">Everything that fell in the last hours, for snow that stays.</param>
/// <param name="RainNowMmH">What falls at this moment.</param>
public readonly record struct GroundWater(double FilmMm, double FallenMm, double RainNowMmH)
{
    /// <summary>Snow lies this far below the freezing level of the free air, and fully 300 m higher.</summary>
    public const double SnowBelowFreezingM = 350.0;

    // Estimates: a tenth of a millimetre makes a surface dark, hollows fill from about one millimetre, and
    // three millimetres of water are three centimetres of snow, which hides grass.
    private const double DampMm = 0.12, FirstPuddlesMm = 0.15, FullPuddlesMm = 3.0, WhiteMm = 3.0;

    public double Wetness => 1.0 - DeterministicMath.Exp(-FilmMm / DampMm);

    public double PuddleFill => Smooth((FilmMm - FirstPuddlesMm) / (FullPuddlesMm - FirstPuddlesMm));

    /// <summary>Cover with snow where it is cold enough.</summary>
    public double SnowCover => Smooth(FallenMm / WhiteMm);

    /// <summary>1 where what falls stays white, 0 where it melts at once.</summary>
    public static double ColdShare(double heightM, double freezingLevelM) =>
        DeterministicMath.Clamp((heightM - freezingLevelM + SnowBelowFreezingM) / 300.0, 0.0, 1.0);

    private static double Smooth(double x)
    {
        double t = DeterministicMath.Clamp(x, 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}

/// <summary>
/// Wet and white ground. Nothing is stored: the past rain at a place follows from the shared clouds of the
/// past, so every computer finds the same ground, also one that joins late.
/// </summary>
public sealed partial class CloudFieldModel
{
    /// <summary>Water on a road or field falls to a third in this time after the rain (estimate).</summary>
    public const double DryingSec = 1_500.0;

    // Dense steps while the film lasts, so that a passing shower leaves a path and not a row of spots.
    private const double FilmStepSec = 240.0, SnowStepSec = 900.0;
    private const int FilmSteps = 16, SnowSteps = 8;

    /// <summary>Number of moments of the past that <see cref="GroundAt"/> asks for.</summary>
    public const int GroundMoments = FilmSteps + SnowSteps;

    /// <summary>Water at a place. <paramref name="groundM"/> is the height of the ground.</summary>
    public GroundWater GroundAt(double eastM, double northM, double groundM, double timeSec)
    {
        GroundWater sum = default;
        for (int moment = 0; moment < GroundMoments; moment++)
        {
            AddPast(moment, eastM, northM, groundM, timeSec, ref sum);
        }

        return sum;
    }

    /// <summary>
    /// Adds one moment of the past. A map asks for one moment at all its places before the next, which keeps
    /// the caches of the model useful.
    /// </summary>
    public void AddPast(int moment, double eastM, double northM, double groundM, double timeSec, ref GroundWater sum)
    {
        bool recent = moment < FilmSteps;
        double step = recent ? FilmStepSec : SnowStepSec;
        double age = recent
            ? moment * FilmStepSec
            : FilmSteps * FilmStepSec + (moment - FilmSteps) * SnowStepSec;
        if (!TryRain(eastM, northM, timeSec - age, out double rate, out double baseM))
        {
            return;
        }

        rate -= EvaporationPerM * DeterministicMath.Max(0.0, baseM - groundM);
        if (rate <= 0.0)
        {
            return;
        }

        double fallen = rate * step / 3_600.0 * (moment == 0 ? 0.5 : 1.0);
        sum = new GroundWater(
            sum.FilmMm + fallen * DeterministicMath.Exp(-age / DryingSec), sum.FallenMm + fallen,
            moment == 0 ? rate : sum.RainNowMmH);
    }
}
