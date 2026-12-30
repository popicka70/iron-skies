using System;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Ground surface that can answer high-altitude airborne queries using a fast coarse/mid
/// elevation grid while delegating low-altitude (&lt;= <see cref="DetailThresholdAglMeters"/>)
/// and explicit surface queries to the full-detail ground surface (ADR-0066 Pillar 1).
/// </summary>
public interface IAltitudeAwareGroundSurface : IGroundSurface
{
    /// <summary>AGL clearance above which coarse/mid elevation is used without touching fine caches.</summary>
    double DetailThresholdAglMeters { get; }

    /// <summary>
    /// Evaluates ground elevation at (<paramref name="eastMeters"/>, <paramref name="northMeters"/>)
    /// for an entity at <paramref name="queryAltitudeMslMeters"/>, falling back to full detail
    /// whenever the entity is within <see cref="DetailThresholdAglMeters"/> of coarse ground.
    /// </summary>
    double HeightAtForAltitude(double eastMeters, double northMeters, double queryAltitudeMslMeters);

    /// <summary>
    /// Samples the coarse/mid ground surface and returns <see langword="true"/> when
    /// <paramref name="queryAltitudeMslMeters"/> is strictly more than
    /// <see cref="DetailThresholdAglMeters"/> above <paramref name="coarseHeightMeters"/>.
    /// </summary>
    bool TryGetCoarseHeightIfAboveThreshold(
        double eastMeters,
        double northMeters,
        double queryAltitudeMslMeters,
        out double coarseHeightMeters);
}

/// <summary>
/// Engine-free neighborhood MSL elevation upper bound for round-Earth projectile ground-contact
/// early-outs (zero disk I/O, zero allocations).
/// </summary>
public interface IGeodeticHeightBounds
{
    /// <summary>
    /// Returns a conservative MSL elevation upper bound (metres) covering at least a 50 km radius
    /// around (<paramref name="latitudeRad"/>, <paramref name="longitudeRad"/>), or
    /// <see cref="double.PositiveInfinity"/> if no safe bound is known.
    /// </summary>
    double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad);

    /// <summary>
    /// Computes a conservative MSL elevation upper bound (metres) valid within
    /// <paramref name="safeRadiusMeters"/> around (<paramref name="latitudeRad"/>,
    /// <paramref name="longitudeRad"/>) using zero disk I/O.
    /// </summary>
    double ComputeLocalMslUpperBound(
        double latitudeRad, double longitudeRad, out double safeRadiusMeters)
    {
        safeRadiusMeters = 50_000.0;
        return ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad);
    }
}

/// <summary>
/// Engine-free, zero-allocation wrapper that gates fine terrain, 30 m inset, waterway carving,
/// and graded airfield lookups behind an AGL threshold for airborne simulation, weather, GCI,
/// and destruction interest queries (ADR-0066 Pillar 1).
/// </summary>
public sealed class AltitudeGatedGroundSurface
    : IAltitudeAwareGroundSurface, ISurfaceMaterialQuery, IWaterSurfaceProvider, IGroundSurfaceBounds, IGeodeticHeightBounds
{
    public const double DefaultDetailThresholdAglMeters = 400.0;

    private readonly IGroundSurface _coarseMidSurface;
    private readonly IGroundSurface _detailedSurface;
    private readonly ISurfaceMaterialQuery? _detailedMaterials;
    private readonly IWaterSurfaceProvider? _detailedWater;
    private readonly IGroundSurfaceBounds? _detailedBounds;
    private readonly IGeodeticHeightBounds? _geodeticBounds;
    private readonly double _detailThresholdAglMeters;

    public AltitudeGatedGroundSurface(
        IGroundSurface coarseMidSurface,
        IGroundSurface detailedSurface,
        double detailThresholdAglMeters = DefaultDetailThresholdAglMeters)
    {
        ArgumentNullException.ThrowIfNull(coarseMidSurface);
        ArgumentNullException.ThrowIfNull(detailedSurface);
        if (!double.IsFinite(detailThresholdAglMeters) || detailThresholdAglMeters < 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(detailThresholdAglMeters),
                "Detail threshold must be finite and non-negative.");
        }

        _coarseMidSurface = coarseMidSurface;
        _detailedSurface = detailedSurface;
        _detailedMaterials = detailedSurface as ISurfaceMaterialQuery;
        _detailedWater = detailedSurface as IWaterSurfaceProvider;
        _detailedBounds = detailedSurface as IGroundSurfaceBounds;
        _geodeticBounds = (coarseMidSurface as IGeodeticHeightBounds) ?? (detailedSurface as IGeodeticHeightBounds);
        _detailThresholdAglMeters = detailThresholdAglMeters;
    }

    public double DetailThresholdAglMeters => _detailThresholdAglMeters;

    public IGroundSurface CoarseSurface => _coarseMidSurface;

    public IGroundSurface DetailedSurface => _detailedSurface;

    /// <summary>
    /// Explicit altitude-agnostic queries (spawns, ground vehicles, store impacts, airfields)
    /// always use the full-detail surface.
    /// </summary>
    public double HeightAt(double eastMeters, double northMeters) =>
        _detailedSurface.HeightAt(eastMeters, northMeters);

    public bool TryGetCoarseHeightIfAboveThreshold(
        double eastMeters,
        double northMeters,
        double queryAltitudeMslMeters,
        out double coarseHeightMeters)
    {
        coarseHeightMeters = _coarseMidSurface.HeightAt(eastMeters, northMeters);
        return double.IsFinite(queryAltitudeMslMeters)
            && double.IsFinite(coarseHeightMeters)
            && (queryAltitudeMslMeters - coarseHeightMeters) > _detailThresholdAglMeters;
    }

    public double HeightAtForAltitude(
        double eastMeters,
        double northMeters,
        double queryAltitudeMslMeters)
    {
        if (TryGetCoarseHeightIfAboveThreshold(
                eastMeters, northMeters, queryAltitudeMslMeters, out double coarseHeight))
        {
            return coarseHeight;
        }

        return _detailedSurface.HeightAt(eastMeters, northMeters);
    }

    public SurfaceSample SurfaceAt(double eastMeters, double northMeters) =>
        _detailedMaterials?.SurfaceAt(eastMeters, northMeters)
            ?? new SurfaceSample(GroundSurfaceKind.Default);

    public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
    {
        if (_detailedWater is not null)
        {
            return _detailedWater.TryGetWaterSurface(eastMeters, northMeters, out waterSurfaceMeters);
        }

        waterSurfaceMeters = 0.0;
        return false;
    }

    public double UpperBoundHeightAt(double eastMeters, double northMeters) =>
        _detailedBounds?.UpperBoundHeightAt(eastMeters, northMeters) ?? double.PositiveInfinity;

    public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad) =>
        _geodeticBounds?.ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad) ?? double.PositiveInfinity;

    public double ComputeLocalMslUpperBound(
        double latitudeRad, double longitudeRad, out double safeRadiusMeters)
    {
        if (_geodeticBounds is not null)
        {
            return _geodeticBounds.ComputeLocalMslUpperBound(latitudeRad, longitudeRad, out safeRadiusMeters);
        }

        safeRadiusMeters = 0.0;
        return double.PositiveInfinity;
    }
}
