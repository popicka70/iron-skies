using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal sealed class GlobeCombatFrame(
    GlobeContactSurface ground,
    bool radialGravity,
    GlobeFlightDiagnostics diagnostics,
    Vec3 flatUpEcef,
    Func<Vec3, GroundContact>? flatContact = null) : ICombatFrame
{
    // 3x3 1-degree neighborhood covers >= 70 km in every direction; bound fast early-out to 50 km
    // horizontal/3D distance from Axes.Origin so the local height ceiling is strictly valid.
    private const double LocalBoundRadiusSq = 50_000.0 * 50_000.0;

    internal Frame Axes { get; set; }
    internal double OriginEllipsoidalHeight { get; set; }
    internal double LocalMaxEllipsoidalHeight { get; set; } = double.PositiveInfinity;

    public Vec3 ToWorldPoint(Vec3 local) => Axes.ToEcef(local);
    public Vec3 ToWorldVector(Vec3 local) => Axes.ToEcefVector(local);
    public Vec3 ToLocalPoint(Vec3 world) => Axes.ToLocal(world);
    public Vec3 ToLocalVector(Vec3 world) => Axes.ToLocalVector(world);

    public Vec3 Acceleration(Vec3 world, Vec3 velocity, out double atmosphereAltitude)
    {
        if (diagnostics.FlatGravity)
        {
            atmosphereAltitude = 0.0;
            Vec3 flatGravity = -flatUpEcef * Isa.Gravity;
            return diagnostics.NoCoriolis
                ? flatGravity
                : flatGravity + GlobeDatum.Coriolis(velocity);
        }

        Geodetic point = FromEcef(world);
        var (s, c) = SinCos(point.Latitude);
        var (sl, cl) = SinCos(point.Longitude);
        Vec3 up = radialGravity ? world.NormalizedOrZero() : new Vec3(c * cl, c * sl, s);
        double undulation = GlobeRender.Datum.Undulation(point.Latitude, point.Longitude);
        atmosphereAltitude = GlobeDatum.GeopotentialAltitude(point.Latitude, point.Height - undulation, undulation);
        Vec3 gravity = -up * GlobeDatum.NormalGravity(point.Latitude, point.Height);
        return diagnostics.NoCoriolis
            ? gravity
            : gravity + GlobeDatum.Coriolis(velocity);
    }

    public bool TryGroundContact(Vec3 world, out Vec3 contact)
    {
        if (flatContact is not null)
        {
            GroundContact surface = flatContact.Invoke(world);
            contact = surface.Point;
            return surface.DepthAt(world) >= 0;
        }

        // WGS84 ellipsoid is strictly convex, so for any point world, its signed distance above
        // the supporting tangent plane at the ellipsoid foot below Axes.Origin:
        //   minEllipsoidalH = OriginEllipsoidalHeight + (world - Axes.Origin).Dot(Axes.Up)
        // is guaranteed <= world's true ellipsoidal height. When strictly above the neighborhood's
        // terrain+geoid upper bound, no ground contact is possible (1 dot product vs full Bowring+UTM).
        double localBound = LocalMaxEllipsoidalHeight;
        if (double.IsFinite(localBound))
        {
            Vec3 rel = world - Axes.Origin;
            if (rel.LengthSquared <= LocalBoundRadiusSq
                && OriginEllipsoidalHeight + rel.Dot(Axes.Up) > localBound)
            {
                contact = default;
                return false;
            }
        }

        return ground.TryGroundContact(world, out contact);
    }

    public bool TryWorldToHorizontal(Vec3 world, out double eastM, out double northM)
    {
        ground.EcefToGridHorizontal(world, out eastM, out northM);
        return true;
    }
}
