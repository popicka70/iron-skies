using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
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
public sealed class AirfieldSurface : IGroundSurface
{
    private static readonly AirfieldPlacementSpec[] DefaultOnly =
    {
        AirfieldCatalog.DefaultNormandyPlacement,
    };

    private readonly GradedAirfieldGround _graded;

    public AirfieldSurface(IGroundSurface terrain, AirfieldPlacementSpec[]? airfields = null)
    {
        _graded = new GradedAirfieldGround(
            terrain,
            airfields is { Length: > 0 } ? airfields : DefaultOnly,
            Airfield.GroundOffset,
            AirfieldCatalog.ShoulderMeters);
    }

    public IReadOnlyList<AirfieldPlacementSpec> Airfields => _graded.Airfields;

    public AirfieldSpatialIndex SpatialIndex => _graded.SpatialIndex;

    public void WarmAirfield(int airfieldIndex) => _graded.WarmAirfield(airfieldIndex);

    public RunwayGradeProfile GradeFor(int airfieldIndex, int runwayIndex = 0) =>
        _graded.GradeFor(airfieldIndex, runwayIndex);

    public double HeightAt(double eastMeters, double northMeters) => _graded.HeightAt(eastMeters, northMeters);
}
