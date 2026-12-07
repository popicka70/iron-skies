using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Ground surface wrapper that raises every registered airfield runway by a small
/// platform height so aircraft roll on the visible strip rather than the raw DEM
/// underneath it. Outside active airfield strips it delegates to the terrain heightmap.
/// Zero heap allocations per query so 240 Hz <c>AircraftSimulator.Step</c> stays pure.
/// </summary>
public sealed class AirfieldSurface : IGroundSurface
{
    private static readonly AirfieldPlacementSpec[] DefaultOnly =
    {
        AirfieldCatalog.DefaultNormandyPlacement,
    };

    private readonly IGroundSurface _terrain;
    private readonly AirfieldPlacementSpec[] _airfields;

    public AirfieldSurface(IGroundSurface terrain, AirfieldPlacementSpec[]? airfields = null)
    {
        _terrain = terrain;
        _airfields = airfields is { Length: > 0 } ? airfields : DefaultOnly;
    }

    public IReadOnlyList<AirfieldPlacementSpec> Airfields => _airfields;

    public double HeightAt(double eastMeters, double northMeters)
    {
        double height = _terrain.HeightAt(eastMeters, northMeters);
        return height + AirfieldCatalog.SurfaceLiftAt(
            _airfields, eastMeters, northMeters, Airfield.GroundOffset, ShoulderMeters);
    }

    private const double ShoulderMeters = AirfieldCatalog.ShoulderMeters;
}
