using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// One gear of a two-speed (or multi-speed) supercharger. A gear holds its rated
/// full-throttle shaft power up to a <see cref="FullThrottleHeightM"/> and above it the
/// power decays with the density ratio, <c>P = P_rated · (σ/σ_FTH)^n</c> (the standard
/// supercharger approximation: the mass flow, and so the power, is proportional to the
/// density ratio referred to the full-throttle height). A full altitude power curve
/// (<see cref="PowerTable"/>) may replace the rated-power/decay pair.
///
/// The gear change to the next gear is automatic at the crossover where the higher gear
/// gives more power, or at an explicit <see cref="ChangeoverAltitudeM"/>.
/// </summary>
public sealed class SuperchargerGear
{
    /// <summary>Rated full-throttle shaft power at <see cref="FullThrottleHeightM"/>, watts.</summary>
    public required double RatedPowerW { get; init; }

    /// <summary>
    /// Full-throttle height: the highest altitude (m) at which the gear holds
    /// <see cref="RatedPowerW"/>. Above it the power decays as <c>(σ/σ_FTH)^n</c>.
    /// </summary>
    public required double FullThrottleHeightM { get; init; }

    /// <summary>
    /// Density-ratio decay exponent <c>n</c> above the full-throttle height
    /// (<c>P ∝ σ^n</c>). 1 is the textbook mass-flow law; a two-stage supercharger keeps
    /// its second stage boosting well above the nominal full-throttle height, so a value
    /// below 1 (a gentler decay) is used for the high gear. Default 1.
    /// </summary>
    public double DecayExponent { get; init; } = 1.0;

    /// <summary>
    /// Optional full altitude power curve (rows of <c>[altitude_m, hp]</c>). When present it
    /// replaces the rated-power/decay pair, so a measured power table can be used directly.
    /// </summary>
    public EnginePowerTable? PowerTable { get; init; }

    /// <summary>
    /// Explicit changeover altitude to the next gear (m). 0 (default) selects the computed
    /// crossover where the higher gear first gives more power.
    /// </summary>
    public double ChangeoverAltitudeM { get; init; }
}

/// <summary>
/// A multi-speed supercharger: an ordered list of <see cref="SuperchargerGear"/> with an
/// automatic gear change at each gear's crossover (or explicit changeover altitude) and a
/// short linear blend across the change so the power stays continuous. The full-throttle
/// power of each gear is evaluated from the density ratio, so the same gearbox is
/// deterministic and allocation-free at run time (the changeovers and the full-throttle
/// density ratios are precomputed once at construction).
/// </summary>
public sealed class SuperchargerGearbox
{
    private readonly SuperchargerGear[] _gears;
    private readonly double[] _sigmaAtFth;
    private readonly double[] _changeoverM;
    private readonly double _halfBlendBandM;

    /// <param name="gears">Ordered gears, lowest full-throttle height first.</param>
    /// <param name="blendBandM">Total altitude band (m) over which the power blends across a changeover.</param>
    public SuperchargerGearbox(SuperchargerGear[] gears, double blendBandM = 200.0)
    {
        ArgumentNullException.ThrowIfNull(gears);
        if (gears.Length == 0)
        {
            throw new ArgumentException("A supercharger gearbox needs at least one gear.", nameof(gears));
        }

        _gears = gears;
        _sigmaAtFth = new double[gears.Length];
        for (int i = 0; i < gears.Length; i++)
        {
            _sigmaAtFth[i] = Isa.Density(gears[i].FullThrottleHeightM) / Isa.SeaLevelDensityKgM3;
        }

        _changeoverM = new double[gears.Length];
        for (int i = 0; i < gears.Length - 1; i++)
        {
            _changeoverM[i] = gears[i].ChangeoverAltitudeM > 0.0
                ? gears[i].ChangeoverAltitudeM
                : ComputeCrossover(i);
        }

        _changeoverM[gears.Length - 1] = double.PositiveInfinity;
        _halfBlendBandM = DeterministicMath.Max(blendBandM, 0.0) * 0.5;
    }

    /// <summary>Number of gears.</summary>
    public int GearCount => _gears.Length;

    /// <summary>Altitude (m) at which the gear below index <paramref name="index"/> changes to it; +∞ for the top gear.</summary>
    public double ChangeoverAltitudeM(int index) => _changeoverM[index];

    /// <summary>
    /// Returns the active gear index (0-based) at <paramref name="altitudeMeters"/> under automatic changeover.
    /// </summary>
    public int ActiveGearIndexAt(double altitudeMeters)
    {
        int g = 0;
        while (g < _gears.Length - 1 && altitudeMeters >= _changeoverM[g])
        {
            g++;
        }

        return g;
    }

    /// <summary>
    /// Full-throttle shaft power (W) for a specific gear <paramref name="index"/>
    /// (clamped to valid range), without automatic changeover blending.
    /// </summary>
    public double PowerWattsForGear(int index, double altitudeMeters, double densityRatio)
    {
        int clamped = index < 0 ? 0 : index >= _gears.Length ? _gears.Length - 1 : index;
        return GearPower(clamped, altitudeMeters, densityRatio);
    }

    /// <summary>
    /// Full-throttle shaft power (W) at the altitude for the given density ratio
    /// (<c>σ = ρ/ρ₀</c>). The active gear is the highest gear whose changeover is at or
    /// below the altitude; within half a blend band of a changeover the power is a linear
    /// blend of the two gears, so the power is continuous through the change.
    /// </summary>
    public double PowerWattsAt(double altitudeMeters, double densityRatio)
    {
        int g = ActiveGearIndexAt(altitudeMeters);

        if (_halfBlendBandM > 0.0)
        {
            // Blend across the lower changeover (between gear g-1 and g).
            if (g > 0)
            {
                double lower = _changeoverM[g - 1];
                if (altitudeMeters < lower + _halfBlendBandM)
                {
                    double t = (altitudeMeters - lower + _halfBlendBandM) / (2.0 * _halfBlendBandM);
                    double pLow = GearPower(g - 1, altitudeMeters, densityRatio);
                    double pHigh = GearPower(g, altitudeMeters, densityRatio);
                    return pLow + (pHigh - pLow) * t;
                }
            }

            // Blend across the upper changeover (between gear g and g+1).
            if (g < _gears.Length - 1)
            {
                double upper = _changeoverM[g];
                if (altitudeMeters > upper - _halfBlendBandM)
                {
                    double t = (altitudeMeters - upper + _halfBlendBandM) / (2.0 * _halfBlendBandM);
                    double pLow = GearPower(g, altitudeMeters, densityRatio);
                    double pHigh = GearPower(g + 1, altitudeMeters, densityRatio);
                    return pLow + (pHigh - pLow) * t;
                }
            }
        }

        return GearPower(g, altitudeMeters, densityRatio);
    }

    private double GearPower(int index, double altitudeMeters, double densityRatio)
    {
        SuperchargerGear gear = _gears[index];
        if (gear.PowerTable is { } table)
        {
            return table.PowerWattsAt(altitudeMeters);
        }

        if (altitudeMeters <= gear.FullThrottleHeightM)
        {
            return gear.RatedPowerW;
        }

        double sigmaFth = _sigmaAtFth[index];
        double ratio = sigmaFth > 0.0 ? densityRatio / sigmaFth : 1.0;
        return gear.RatedPowerW * DeterministicMath.Pow(ratio, gear.DecayExponent);
    }

    /// <summary>
    /// The altitude where the higher gear first gives more power than the lower gear, found
    /// by a coarse scan (100 m) followed by a 40-step bisection. Falls back to the lower
    /// gear's full-throttle height when the curves do not cross in 0…20 000 m.
    /// </summary>
    private double ComputeCrossover(int lowerIndex)
    {
        const double step = 100.0;
        double prevH = 0.0;
        double prevDiff = GearDifference(lowerIndex, 0.0);
        for (double h = step; h <= Isa.MaxAltitudeMeters; h += step)
        {
            double diff = GearDifference(lowerIndex, h);
            if (prevDiff >= 0.0 && diff < 0.0)
            {
                double lo = prevH;
                double hi = h;
                for (int i = 0; i < 40; i++)
                {
                    double mid = 0.5 * (lo + hi);
                    if (GearDifference(lowerIndex, mid) >= 0.0)
                    {
                        lo = mid;
                    }
                    else
                    {
                        hi = mid;
                    }
                }

                return 0.5 * (lo + hi);
            }

            prevH = h;
            prevDiff = diff;
        }

        return _gears[lowerIndex].FullThrottleHeightM;
    }

    private double GearDifference(int lowerIndex, double altitudeMeters)
    {
        double sigma = Isa.Density(altitudeMeters) / Isa.SeaLevelDensityKgM3;
        return GearPower(lowerIndex, altitudeMeters, sigma)
            - GearPower(lowerIndex + 1, altitudeMeters, sigma);
    }
}