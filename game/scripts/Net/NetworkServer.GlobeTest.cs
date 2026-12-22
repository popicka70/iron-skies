using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    /// <summary>
    /// Spawns for <c>tools/net_globe_smoke_test.sh</c>: a short opposing pass across a render-cell
    /// boundary, over Normandy or, for combat, in paged DEM territory outside the Normandy inlay and
    /// legacy continental coverage.
    /// </summary>
    private (double East, double North, double Boundary) GlobeTestSpawn(byte playerId, double east, double north)
    {
        if (GlobeCombatTest)
        {
            const double degrees = GlobeGeodesy.Degrees;
            var city = GlobeGeodesy.Project(new GlobeGeodesy.Geodetic(44.43 * degrees, 26.10 * degrees, 0));
            east = city.East - GlobeOrigin!.Easting;
            north = city.North - GlobeOrigin.Northing;
        }

        double cell = RenderOrigin.CellSizeMeters;
        double boundary = (System.Math.Floor(north / cell) + 0.5) * cell;
        return (east, boundary + (playerId == 1 ? -100 : 100), boundary);
    }
}
