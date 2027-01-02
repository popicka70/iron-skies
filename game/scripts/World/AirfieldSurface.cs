using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using GroundMaterial = IronSkies.FlightModel.Aircraft.GroundSurfaceKind;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Ground surface wrapper that puts every registered airfield runway on a graded deck
/// (<see cref="RunwayGradeProfile"/>: smooth longitudinal profile, no crossfall, lifted by
/// <see cref="Airfield.GroundOffset"/>) so aircraft roll on the visible strip rather than on the
/// whole-metre-quantised DEM underneath it. The shoulders blend linearly back to the terrain;
/// outside active airfield strips it delegates to the terrain heightmap. Zero heap allocations
/// per query so 240 Hz <c>AircraftSimulator.Step</c> stays pure.
/// </summary>
public sealed class AirfieldSurface : IGroundSurface, ISurfaceMaterialQuery, IGroundSurfaceBounds, IGeodeticHeightBounds
{
    private static readonly AirfieldPlacementSpec[] DefaultOnly =
    {
        AirfieldCatalog.DefaultNormandyPlacement,
    };

    private readonly IGroundSurface _terrain;
    private volatile GradedAirfieldGround _graded;

    public AirfieldSurface(IGroundSurface terrain, AirfieldPlacementSpec[]? airfields = null, bool allowEmpty = false)
    {
        _terrain = terrain;
        _graded = BuildGraded(terrain, airfields, allowEmpty);
    }

    /// <summary>
    /// Atomically swaps the active date-filtered airfield catalog (e.g. on online operation rotation
    /// or session mission-date sync) so every system holding this <see cref="AirfieldSurface"/> sees
    /// the newly active graded runways without stale startup captures.
    /// </summary>
    public void ReplaceAirfields(AirfieldPlacementSpec[]? airfields, bool allowEmpty = false) =>
        _graded = BuildGraded(_terrain, airfields, allowEmpty);

    private static GradedAirfieldGround BuildGraded(IGroundSurface terrain, AirfieldPlacementSpec[]? airfields, bool allowEmpty) =>
        new(
            terrain,
            airfields is { Length: > 0 } ? airfields : (allowEmpty ? System.Array.Empty<AirfieldPlacementSpec>() : DefaultOnly),
            Airfield.GroundOffset,
            AirfieldCatalog.ShoulderMeters,
            enableSurfaceMaterials: true,
            terrainSurface: new OpenCountrySurface(terrain as IWaterSurfaceProvider));

    /// <summary>Runway deck, mown landing ground or open farmland under a wheel (spec 0069).</summary>
    public SurfaceSample SurfaceAt(double eastMeters, double northMeters) =>
        _graded.SurfaceAt(eastMeters, northMeters);

    /// <summary>
    /// Everything outside the airfields is rough farmland. Water keeps the neutral legacy
    /// material: enabling the ditching model is a separate decision.
    /// </summary>
    private sealed class OpenCountrySurface(IWaterSurfaceProvider? water) : ISurfaceMaterialQuery
    {
        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) =>
            water?.TryGetWaterSurface(eastMeters, northMeters, out _) == true
                ? new SurfaceSample(GroundMaterial.Default)
                : new SurfaceSample(GroundMaterial.RoughField);
    }

    public IReadOnlyList<AirfieldPlacementSpec> Airfields => _graded.Airfields;

    public AirfieldSpatialIndex SpatialIndex => _graded.SpatialIndex;

    public void WarmAirfield(int airfieldIndex) => _graded.WarmAirfield(airfieldIndex);

    public RunwayGradeProfile GradeFor(int airfieldIndex, int runwayIndex = 0) =>
        _graded.GradeFor(airfieldIndex, runwayIndex);

    public double HeightAt(double eastMeters, double northMeters) => _graded.HeightAt(eastMeters, northMeters);

    public double UpperBoundHeightAt(double eastMeters, double northMeters)
    {
        if (_terrain is IGroundSurfaceBounds bounds)
        {
            double upper = bounds.UpperBoundHeightAt(eastMeters, northMeters);
            // Runway grading + Airfield.GroundOffset stays well within +25 m of local terrain.
            return double.IsFinite(upper) ? upper + 25.0 : double.PositiveInfinity;
        }

        return double.PositiveInfinity;
    }

    public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad)
    {
        if (_terrain is IGeodeticHeightBounds bounds)
        {
            double upper = bounds.ComputeNeighborhoodMslUpperBound(latitudeRad, longitudeRad);
            return double.IsFinite(upper) ? upper + 25.0 : upper;
        }

        return double.PositiveInfinity;
    }

    public double ComputeLocalMslUpperBound(
        double latitudeRad, double longitudeRad, out double safeRadiusMeters)
    {
        if (_terrain is IGeodeticHeightBounds bounds)
        {
            double upper = bounds.ComputeLocalMslUpperBound(latitudeRad, longitudeRad, out safeRadiusMeters);
            return double.IsFinite(upper) ? upper + 25.0 : upper;
        }

        safeRadiusMeters = 0.0;
        return double.PositiveInfinity;
    }
}
