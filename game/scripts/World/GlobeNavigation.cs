using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Ai;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

// Positions entering here carry orthometric (MSL) metres, not ECEF height.
// The existing terrain/renderer boundary continues to take source-grid offsets.
internal sealed class GlobeNavigation(TerrainOrigin origin) : IFlightNavigation
{
    // Geodesic guidance runs at 60 Hz; all flight integration remains 240 Hz.
    internal const int FormationControlTicks = 4;
    internal const string MilanAircraft = "b17g";
    internal const double MilanCruiseMs = 105;
    internal static readonly Geodetic Milan = Geodetic.FromDegrees(45.46, 9.19, 6000);

    internal Geodetic FromGrid(Vec3 position) =>
        Unproject(origin.Easting + position.X, origin.Northing + position.Y, position.Z);

    internal Vec3 GridToEcef(Vec3 position) => ToEcef(GlobeRender.Datum.ToEllipsoidal(FromGrid(position)));

    internal Vec3 ToGrid(Geodetic point)
    {
        Utm grid = Project(point);
        return new(grid.East - origin.Easting, grid.North - origin.Northing, point.Height);
    }

    internal Geodetic ResolveHome(double altitudeMsl) =>
        FromGrid(new(Airfield.East, Airfield.North, altitudeMsl));

    internal Geodetic ResolveHome(double altitudeMsl, double east, double north) =>
        FromGrid(new(east, north, altitudeMsl));

    internal static double TrueToGrid(double azimuth, Geodetic point) =>
        GlobeGeodesic.Wrap(azimuth - Project(point).Convergence);

    internal static Vec3 Displacement(Geodetic from, Geodetic to)
    {
        var leg = GlobeGeodesic.Inverse(from, to);
        var (sin, cos) = SinCos(leg.InitialAzimuth);
        return new(leg.Metres * sin, leg.Metres * cos, to.Height - from.Height);
    }

    internal static Geodetic Offset(Geodetic from, Vec3 enu) =>
        GlobeGeodesic.Direct(from, PreciseAtan2(enu.X, enu.Y),
            System.Math.Sqrt(enu.X * enu.X + enu.Y * enu.Y)).Point
            with { Height = from.Height + enu.Z };

    internal static Vec3 Encode(Geodetic point) => new(point.Latitude, point.Longitude, point.Height);

    internal static Geodetic Decode(Vec3 position) => new(position.X, position.Y, position.Z);

    internal static Vec3 RotateHeading(Vec3 enu, double radians)
    {
        var (s, c) = SinCos(radians);
        return new(enu.X * c + enu.Y * s, enu.Y * c - enu.X * s, enu.Z);
    }

    Vec3 IFlightNavigation.Displacement(Vec3 from, Vec3 to) => Displacement(Decode(from), Decode(to));

    Vec3 IFlightNavigation.Offset(Vec3 from, Vec3 enu) => Encode(Offset(Decode(from), enu));

    Vec3 IFlightNavigation.Transport(Vec3 from, Vec3 to, Vec3 enu)
    {
        var leg = GlobeGeodesic.Inverse(Decode(from), Decode(to));
        return RotateHeading(enu, leg.FinalAzimuth - leg.InitialAzimuth);
    }
}
