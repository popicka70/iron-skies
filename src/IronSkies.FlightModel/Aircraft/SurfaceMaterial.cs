using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Ground surface classifications mapped from airfield runway decks, landcover, water masks,
/// and seasonal weather wetness (ADR-0017 §1 / Spec 0027 Phase 4).
/// </summary>
public enum GroundSurfaceKind
{
    /// <summary>Sentinel preserving legacy per-leg XML/JSON friction verbatim.</summary>
    Default = 0,
    Concrete = 1,
    Tarmac = 2,
    Grass = 3,
    SommerfeldTrack = 4,
    DesertSand = 5,
    CrushedLimestone = 6,
    CompactedEarth = 7,
    WinterSnow = 8,
    Mud = 9,
    Water = 10,
    /// <summary>Open farmland, meadow or heath outside an airfield (long grass, soft uneven soil).</summary>
    RoughField = 11,
}

/// <summary>Point surface material sample at a theatre coordinate.</summary>
public readonly record struct SurfaceSample(GroundSurfaceKind Kind, double Wetness = 0.0);

/// <summary>Resolved deterministic wheel/airframe ground reaction parameters.</summary>
public readonly record struct SurfaceMaterialProperties(
    double RollingFriction,
    double BrakingScale,
    double LateralScale,
    double SkidFriction,
    double RoughnessAmplitudeM,
    double SoftSinkFactor,
    bool IsWater);

/// <summary>
/// Optional extension on <see cref="IGroundSurface"/> providing deterministic surface material
/// and wetness at any horizontal point (zero allocations per call).
/// </summary>
public interface ISurfaceMaterialQuery
{
    SurfaceSample SurfaceAt(double eastMeters, double northMeters);
}

/// <summary>
/// JSBSim-style <c>FGSurface</c> material table plus deterministic coordinate-hashed roughness
/// (bit-identical across flat and <c>--globe</c> simulations).
/// </summary>
public static class SurfaceMaterialTable
{
    /// <remarks>
    /// Rolling coefficients are for 1940s low-tech tyres and bearings (spec 0069): hard surfaces
    /// sit inside the usual 0.03-0.05 brakes-off range, turf at the soft end (0.07-0.09), and
    /// open farmland well above it, so an unbraked aircraft off the strip stops quickly.
    /// </remarks>
    public static SurfaceMaterialProperties Get(GroundSurfaceKind kind, double wetness = 0.0)
    {
        double w = DeterministicMath.Clamp(wetness, 0.0, 1.0);
        SurfaceMaterialProperties baseProps = kind switch
        {
            GroundSurfaceKind.Concrete => new(0.040, 1.00, 1.05, 0.45, 0.002, 0.00, false),
            GroundSurfaceKind.Tarmac => new(0.042, 0.95, 1.00, 0.42, 0.003, 0.00, false),
            GroundSurfaceKind.SommerfeldTrack => new(0.045, 0.85, 0.92, 0.48, 0.008, 0.00, false),
            GroundSurfaceKind.CrushedLimestone => new(0.052, 0.82, 0.88, 0.46, 0.008, 0.02, false),
            GroundSurfaceKind.CompactedEarth => new(0.075, 0.75, 0.82, 0.40, 0.012, 0.05, false),
            GroundSurfaceKind.Grass => new(0.090, 0.70, 0.80, 0.35, 0.015, 0.08, false),
            GroundSurfaceKind.DesertSand => new(0.130, 0.58, 0.68, 0.38, 0.014, 0.22, false),
            GroundSurfaceKind.WinterSnow => new(0.110, 0.35, 0.45, 0.20, 0.010, 0.15, false),
            GroundSurfaceKind.Mud => new(0.200, 0.30, 0.38, 0.25, 0.022, 0.45, false),
            GroundSurfaceKind.RoughField => new(0.140, 0.60, 0.75, 0.42, 0.018, 0.25, false),
            GroundSurfaceKind.Water => new(0.250, 0.00, 0.15, 0.65, 0.000, 1.00, true),
            _ => new(0.030, 1.00, 1.00, 0.40, 0.000, 0.00, false),
        };

        if (kind == GroundSurfaceKind.Default || baseProps.IsWater || w <= 0.0)
        {
            return baseProps;
        }

        double rollBonus = kind is GroundSurfaceKind.Grass or GroundSurfaceKind.CompactedEarth
            or GroundSurfaceKind.Mud or GroundSurfaceKind.DesertSand or GroundSurfaceKind.RoughField
            ? w * 0.025
            : 0.0;
        double sinkBonus = kind is GroundSurfaceKind.Grass or GroundSurfaceKind.CompactedEarth
            or GroundSurfaceKind.Mud or GroundSurfaceKind.RoughField
            ? w * 0.12
            : 0.0;

        return new SurfaceMaterialProperties(
            baseProps.RollingFriction + rollBonus,
            baseProps.BrakingScale * (1.0 - 0.38 * w),
            baseProps.LateralScale * (1.0 - 0.30 * w),
            baseProps.SkidFriction * (1.0 - 0.35 * w),
            baseProps.RoughnessAmplitudeM,
            DeterministicMath.Clamp(baseProps.SoftSinkFactor + sinkBonus, 0.0, 1.0),
            false);
    }

    /// <summary>
    /// Deterministic bilinear spatial-hash height bump in metres (zero heap allocation)
    /// across 2 m cells, ensuring identical surface texture on flat and round-Earth worlds.
    /// </summary>
    public static double RoughnessOffsetMeters(double eastMeters, double northMeters, double amplitudeM)
    {
        if (amplitudeM <= 0.0)
        {
            return 0.0;
        }

        double gx = eastMeters * 0.5;
        double gy = northMeters * 0.5;
        long ix = (long)DeterministicMath.Floor(gx);
        long iy = (long)DeterministicMath.Floor(gy);
        double tx = gx - ix;
        double ty = gy - iy;
        // C1 quintic fade to avoid sharp velocity spikes across cell edges.
        double sx = tx * tx * (3.0 - 2.0 * tx);
        double sy = ty * ty * (3.0 - 2.0 * ty);

        double n00 = HashSigned(ix, iy);
        double n10 = HashSigned(ix + 1, iy);
        double n01 = HashSigned(ix, iy + 1);
        double n11 = HashSigned(ix + 1, iy + 1);

        double nx0 = n00 + (n10 - n00) * sx;
        double nx1 = n01 + (n11 - n01) * sx;
        return (nx0 + (nx1 - nx0) * sy) * amplitudeM;
    }

    private static double HashSigned(long ix, long iy)
    {
        unchecked
        {
            ulong h = ((ulong)ix * 0x9E3779B97F4A7C15UL) ^ ((ulong)iy * 0xBF58476D1CE4E5B9UL);
            h = (h ^ (h >> 30)) * 0xBF58476D1CE4E5B9UL;
            h = (h ^ (h >> 27)) * 0x94D049BB133111EBUL;
            h ^= h >> 31;
            return ((h >> 11) * (1.0 / (1UL << 53))) * 2.0 - 1.0;
        }
    }
}
