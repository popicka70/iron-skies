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
    public const double RingRadiusMeters = 205.0;
    public const int GridRadiusCells = 13; // 27 x 27 grid (~208 m half-span)
    public const double FadeStartAglMeters = 180.0;
    public const double MaxVisibleAglMeters = 260.0;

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
