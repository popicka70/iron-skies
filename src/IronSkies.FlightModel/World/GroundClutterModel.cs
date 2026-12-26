namespace IronSkies.FlightModel.World;

/// <summary>Procedural near-ground clutter category (<c>&lt; 260 m AGL</c>).</summary>
public enum ClutterCategory : byte
{
    MeadowGrass = 0,
    TallGrass = 1,
    ShrubBush = 2,
    DryScrub = 3,
    Rock = 4,
}

/// <summary>
/// Pure, engine-free, deterministic low-altitude 3D ground clutter grid, fade envelope,
/// and biome scatter rules matching <see cref="ClutterCategory"/>.
/// </summary>
public static class GroundClutterModel
{
    public const double GridSizeMeters = 16.0;
    public const double RingRadiusMeters = 240.0;
    public const int GridRadiusCells = 15; // 31 x 31 grid (~240 m half-span)
    public const double FadeStartAglMeters = 190.0;
    public const double MaxVisibleAglMeters = 270.0;

    public static double ComputeAglFade(double aglMeters)
    {
        if (!double.IsFinite(aglMeters) || aglMeters < 0.0)
        {
            return 1.0;
        }

        if (aglMeters >= MaxVisibleAglMeters)
        {
            return 0.0;
        }

        if (aglMeters <= FadeStartAglMeters)
        {
            return 1.0;
        }

        double t = (aglMeters - FadeStartAglMeters) / (MaxVisibleAglMeters - FadeStartAglMeters);
        t = t < 0.0 ? 0.0 : (t > 1.0 ? 1.0 : t);
        return 1.0 - t * t * (3.0 - 2.0 * t);
    }

    public static int CellIndex(double coordMeters) =>
        coordMeters >= 0.0
            ? (int)(coordMeters / GridSizeMeters)
            : (int)((coordMeters - GridSizeMeters + 1e-9) / GridSizeMeters);

    public static uint HashCell(int gx, int gy, uint salt)
    {
        uint h = 2166136261u;
        h = (h ^ (uint)gx) * 16777619u;
        h ^= h >> 13;
        h = (h ^ (uint)gy) * 16777619u;
        h ^= h >> 13;
        h = (h ^ salt) * 16777619u;
        h ^= h >> 15;
        h *= 0x85EBCA6Bu;
        h ^= h >> 13;
        return h;
    }

    public static double HashRange01(int gx, int gy, uint salt) =>
        (HashCell(gx, gy, salt) & 0xFFFFFFu) / 16777216.0;

    /// <summary>
    /// Distance-tiered tuft density per 16x16 m cell (Spec 0135): rich carpet near the aircraft
    /// (&lt; 72 m) tapering smoothly into the mid/outer ring so total instances stay inside budget.
    /// </summary>
    public static int ItemsPerCellForDistance(double distSq, bool inForest, bool onAirfieldVerge)
    {
        int baseItems;
        if (distSq <= 68.0 * 68.0)
        {
            baseItems = onAirfieldVerge ? 24 : 22;
        }
        else if (distSq <= 140.0 * 140.0)
        {
            baseItems = onAirfieldVerge ? 12 : 10;
        }
        else
        {
            baseItems = 5;
        }

        return inForest ? System.Math.Max(2, baseItems / 2) : baseItems;
    }

    /// <summary>
    /// Zero-allocation check whether (<paramref name="east"/>, <paramref name="north"/>) lies on
    /// an airfield's paved/graded runway deck, shoulder, west dispersal/hangar apron bay, or
    /// perimeter track (keeping paved decks 100% clear while allowing short mown verge grass on
    /// surrounding airfield lawns).
    /// </summary>
    public static bool IsOnAirfieldHardSurface(
        in AirfieldPlacementSpec af,
        double east,
        double north,
        double runwayShoulderMarginM = 13.0)
    {
        // Primary runway + shoulders + west apron bays + west perimeter dispersal track.
        double de = east - af.CenterEast;
        double dn = north - af.CenterNorth;
        double alongCentered = de * af.FwdE + dn * af.FwdN;
        double across = de * af.RightE + dn * af.RightN;
        double halfL = af.LengthMeters * 0.5;
        double halfW = af.HalfWidthMeters;

        if (System.Math.Abs(alongCentered) <= halfL + 18.0
            && System.Math.Abs(across) <= halfW + runwayShoulderMarginM)
        {
            return true;
        }

        double along = alongCentered + halfL;
        // West run-up dispersal pad (Bay 0: along 60..170, across -74..-22).
        if (along >= 48.0 && along <= 182.0 && across >= -84.0 && across <= -halfW + 4.0)
        {
            return true;
        }

        // Main west hangar hardstanding apron (Bay 1: up to Class-A -146 m, along 460..600).
        if (along >= 448.0 && along <= 614.0 && across >= -156.0 && across <= -halfW + 4.0)
        {
            return true;
        }

        // West perimeter dispersal track (x = -54 +/- 10 m, plus margin to blast pens).
        if (along >= 50.0 && along <= 995.0 && across >= -72.0 && across <= -36.0)
        {
            return true;
        }

        // Secondary runways + shoulders.
        if (af.SecondaryRunways is { Length: > 0 } secondaries)
        {
            for (int i = 0; i < secondaries.Length; i++)
            {
                AirfieldRunwayPlacement sec = secondaries[i];
                double sde = east - sec.CenterEast;
                double sdn = north - sec.CenterNorth;
                double sAlong = sde * sec.FwdE + sdn * sec.FwdN;
                double sAcross = sde * sec.RightE + sdn * sec.RightN;
                if (System.Math.Abs(sAlong) <= sec.LengthMeters * 0.5 + 16.0
                    && System.Math.Abs(sAcross) <= sec.HalfWidthMeters + runwayShoulderMarginM)
                {
                    return true;
                }
            }
        }

        return false;
    }

    public static ClutterCategory Classify(double elevMeters, double slopeSin, uint hash)
    {
        double safeSlope = double.IsFinite(slopeSin) ? (slopeSin < 0.0 ? 0.0 : slopeSin) : 0.0;
        double safeElev = double.IsFinite(elevMeters) ? elevMeters : 0.0;
        uint roll = hash % 100u;

        // Exposed steep rock faces, rocky coastal benches, and alpine scree.
        if (safeSlope > 0.62 || (safeElev > 1050.0 && safeSlope > 0.36) || (safeElev < 4.5 && safeSlope > 0.34))
        {
            return roll < 74u ? ClutterCategory.Rock : ClutterCategory.DryScrub;
        }

        // High altitude meadow / sub-alpine rock + heather.
        if (safeElev > 720.0)
        {
            if (roll < 16u) return ClutterCategory.Rock;
            if (roll < 52u) return ClutterCategory.DryScrub;
            if (roll < 76u) return ClutterCategory.ShrubBush;
            return ClutterCategory.TallGrass;
        }

        // Temperate lowland pasture, field margins, and gentle hillsides.
        if (safeElev > 280.0 && roll < 4u)
        {
            return ClutterCategory.Rock;
        }

        if (roll < 52u) return ClutterCategory.MeadowGrass;
        if (roll < 78u) return ClutterCategory.TallGrass;
        if (roll < 92u) return ClutterCategory.ShrubBush;
        return ClutterCategory.DryScrub;
    }
}
