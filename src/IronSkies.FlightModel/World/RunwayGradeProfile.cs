using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Graded (smooth) longitudinal runway deck derived once from the terrain under a strip.
///
/// The theatre DEMs are 25–30 m grids of whole-metre <c>int16</c> samples, so a runway that
/// simply follows the bilinear DEM inherits 0 %↔4 % slope kinks every cell and up to 4 %
/// crossfall flips (Normandy reference strip: 51, 52, 52, 53, 53, 54 … m along the centreline).
/// At 40 m/s each kink is a ~1.6 m/s vertical-velocity step at the wheels, i.e. a bounce
/// every ~0.6 s (spec 0027 landing physics). Real airfields are graded: this profile samples the
/// terrain across the full paved width every <see cref="StationSpacingMeters"/>, smooths it with
/// three ±50 m moving-average passes (≈ Gaussian, σ ≈ 56 m), and interpolates with a C¹
/// Catmull–Rom spline. The deck has no crossfall and is shifted up by a constant (never a local
/// bump) when needed so it stays <see cref="MinimumDeckClearanceMeters"/> above the DEM under it.
///
/// Built on demand (allocates); <see cref="DeckAt"/> is allocation-free and deterministic.
/// Physics (<c>AirfieldSurface</c>) and the visual strip mesh (<c>Airfield</c>) use the same
/// profile so the wheels stay on the drawn runway.
/// </summary>
public sealed class RunwayGradeProfile
{
    public const double StationSpacingMeters = 12.5;
    public const double MinimumDeckClearanceMeters = 0.25;
    public const double IntersectionBlendHalfLengthMeters = 120.0;
    private const int SmoothingHalfWidth = 4;
    private const int SmoothingPasses = 3;
    private const double EndMarginMeters = 75.0;

    private readonly double _firstStation;
    private readonly double[] _deck;

    private RunwayGradeProfile(double firstStation, double[] deck)
    {
        _firstStation = firstStation;
        _deck = deck;
    }

    /// <summary>Constant upward shift applied to keep the deck above the DEM (diagnostic).</summary>
    public double ClearanceShiftMeters { get; private init; }

    /// <summary>Number of stations (diagnostic).</summary>
    public int StationCount => _deck.Length;

    /// <summary>
    /// Builds the profile for <paramref name="airfield"/>'s primary runway from
    /// <paramref name="terrain"/> (the raw ground without the airfield lift).
    /// </summary>
    public static RunwayGradeProfile Build(
        in AirfieldPlacementSpec airfield,
        IGroundSurface terrain,
        double groundOffset = AirfieldCatalog.GroundOffset,
        double shoulderMeters = AirfieldCatalog.ShoulderMeters) =>
        Build(airfield.PrimaryRunway, terrain, groundOffset, shoulderMeters);

    /// <summary>
    /// Builds the profile for an individual <paramref name="runway"/> from <paramref name="terrain"/>.
    /// </summary>
    public static RunwayGradeProfile Build(
        in AirfieldRunwayPlacement runway,
        IGroundSurface terrain,
        double groundOffset = AirfieldCatalog.GroundOffset,
        double shoulderMeters = AirfieldCatalog.ShoulderMeters)
    {
        double halfLength = runway.LengthMeters * 0.5;
        double reach = halfLength + shoulderMeters + EndMarginMeters;
        int count = (int)DeterministicMath.Floor(2.0 * reach / StationSpacingMeters) + 2;
        double first = -reach;
        var raw = new double[count];
        var rawMax = new double[count];
        double halfWidth = runway.HalfWidthMeters;
        for (int k = 0; k < count; k++)
        {
            double s = first + k * StationSpacingMeters;
            double sum = 0.0;
            double max = double.NegativeInfinity;
            for (int j = -2; j <= 2; j++)
            {
                double lateral = halfWidth * 0.5 * j;
                double east = runway.CenterEast + s * runway.FwdE + lateral * runway.RightE;
                double north = runway.CenterNorth + s * runway.FwdN + lateral * runway.RightN;
                double h = terrain.HeightAt(east, north);
                sum += h;
                max = DeterministicMath.Max(max, h);
            }
            raw[k] = sum / 5.0;
            rawMax[k] = max;
        }

        double[] smooth = raw;
        var scratch = new double[count];
        for (int pass = 0; pass < SmoothingPasses; pass++)
        {
            for (int k = 0; k < count; k++)
            {
                double sum = 0.0;
                for (int m = -SmoothingHalfWidth; m <= SmoothingHalfWidth; m++)
                {
                    int idx = System.Math.Clamp(k + m, 0, count - 1);
                    sum += smooth[idx];
                }
                scratch[k] = sum / (2 * SmoothingHalfWidth + 1);
            }
            (smooth, scratch) = (scratch, smooth);
        }

        // Keep the deck (smooth + offset) at least the clearance above the highest DEM sample under
        // the paved strip and shoulders. A constant shift preserves the smoothness.
        double shift = 0.0;
        double guard = halfLength + shoulderMeters;
        for (int k = 0; k < count; k++)
        {
            double s = first + k * StationSpacingMeters;
            if (DeterministicMath.Abs(s) > guard)
            {
                continue;
            }
            shift = DeterministicMath.Max(shift,
                rawMax[k] + MinimumDeckClearanceMeters - (smooth[k] + groundOffset));
        }

        var deck = new double[count];
        for (int k = 0; k < count; k++)
        {
            deck[k] = smooth[k] + shift;
        }

        return new RunwayGradeProfile(first, deck) { ClearanceShiftMeters = shift };
    }

    /// <summary>
    /// Builds a secondary runway grade profile tied continuously in elevation to any intersecting
    /// <paramref name="primary"/> runway (<paramref name="primaryGrade"/>) using a C¹ raised-cosine
    /// taper over <see cref="IntersectionBlendHalfLengthMeters"/> so wheels cross intersections smoothly.
    /// </summary>
    public static RunwayGradeProfile BuildWithIntersectionTieIn(
        in AirfieldRunwayPlacement runway,
        in AirfieldRunwayPlacement primary,
        RunwayGradeProfile primaryGrade,
        IGroundSurface terrain,
        double groundOffset = AirfieldCatalog.GroundOffset,
        double shoulderMeters = AirfieldCatalog.ShoulderMeters)
    {
        RunwayGradeProfile baseProfile = Build(in runway, terrain, groundOffset, shoulderMeters);

        // Solve P_sec + sSec * Fwd_sec = P_pri + sPri * Fwd_pri in 2D ENU.
        double det = runway.FwdE * (-primary.FwdN) - runway.FwdN * (-primary.FwdE);
        if (DeterministicMath.Abs(det) < 1e-4)
        {
            return baseProfile;
        }

        double rhsE = primary.CenterEast - runway.CenterEast;
        double rhsN = primary.CenterNorth - runway.CenterNorth;
        double sSec = (rhsE * (-primary.FwdN) - rhsN * (-primary.FwdE)) / det;
        double sPri = (runway.FwdE * rhsN - runway.FwdN * rhsE) / det;

        double secReach = runway.LengthMeters * 0.5 + shoulderMeters;
        double priReach = primary.LengthMeters * 0.5 + shoulderMeters;
        if (DeterministicMath.Abs(sSec) > secReach || DeterministicMath.Abs(sPri) > priReach)
        {
            return baseProfile;
        }

        double delta = primaryGrade.DeckAt(sPri) - baseProfile.DeckAt(sSec);
        if (DeterministicMath.Abs(delta) < 1e-6)
        {
            return baseProfile;
        }

        var tiedDeck = (double[])baseProfile._deck.Clone();
        var tiedProfile = new RunwayGradeProfile(baseProfile._firstStation, tiedDeck)
        {
            ClearanceShiftMeters = baseProfile.ClearanceShiftMeters,
        };

        double targetHeight = primaryGrade.DeckAt(sPri);
        for (int iter = 0; iter < 3; iter++)
        {
            double residual = targetHeight - tiedProfile.DeckAt(sSec);
            if (DeterministicMath.Abs(residual) < 1e-8)
            {
                break;
            }

            for (int k = 0; k < tiedDeck.Length; k++)
            {
                double s = baseProfile._firstStation + k * StationSpacingMeters;
                double dist = DeterministicMath.Abs(s - sSec);
                if (dist < IntersectionBlendHalfLengthMeters)
                {
                    double weight = 0.5 * (1.0 + DeterministicMath.Cos(DeterministicMath.Pi * dist / IntersectionBlendHalfLengthMeters));
                    tiedDeck[k] += residual * weight;
                }
            }
        }

        return tiedProfile;
    }

    /// <summary>
    /// Graded deck height (without the ground offset) at a signed along-track distance from the
    /// runway centre (+ toward the runway heading). Clamped beyond the sampled reach.
    /// </summary>
    public double DeckAt(double alongCentered)
    {
        double u = (alongCentered - _firstStation) / StationSpacingMeters;
        int last = _deck.Length - 1;
        if (u <= 0.0)
        {
            return _deck[0];
        }
        if (u >= last)
        {
            return _deck[last];
        }

        int i = (int)u;
        double t = u - i;
        double p0 = _deck[i > 0 ? i - 1 : 0];
        double p1 = _deck[i];
        double p2 = _deck[i + 1];
        double p3 = _deck[i + 2 <= last ? i + 2 : last];
        // Uniform Catmull–Rom: C¹ continuous through the station heights.
        double t2 = t * t;
        double t3 = t2 * t;
        return 0.5 * (2.0 * p1
            + (p2 - p0) * t
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (3.0 * p1 - p0 - 3.0 * p2 + p3) * t3);
    }
}
