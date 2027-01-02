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
    private const double LocalAccelRadiusSq = 15_000.0 * 15_000.0;
    private const double InvEarthMeanRadius = 1.0 / 6_371_008.8;

    internal Frame Axes { get; set; }
    internal double OriginEllipsoidalHeight { get; set; }
    internal double LocalMaxEllipsoidalHeight { get; set; } = double.PositiveInfinity;
    internal double LocalBoundRadiusSq { get; set; }
    internal Vec3 OriginUp { get; set; }
    internal double OriginNormalGravity { get; set; }
    internal double OriginGeopotentialAlt { get; set; }
    internal bool HasOriginAtmosphere { get; set; }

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

        // Fast first-order WGS84 gravity + geopotential altitude within 15 km of the shooter's
        // already-evaluated tangent origin (accurate to < 1e-5 m over typical 3 km bullet/bomb paths,
        // avoiding Bowring FromEcef + 2x SinCos + EGM2008 Undulation + Somigliana per bullet at 240 Hz).
        if (HasOriginAtmosphere)
        {
            Vec3 rel = world - Axes.Origin;
            double rSq = rel.LengthSquared;
            if (rSq <= LocalAccelRadiusSq)
            {
                Vec3 originUp = OriginUp;
                double dh = rel.Dot(originUp);
                double horizSq = rSq - dh * dh;
                atmosphereAltitude = OriginGeopotentialAlt + dh + 0.5 * horizSq * InvEarthMeanRadius;
                Vec3 localUp = radialGravity
                    ? world.NormalizedOrZero()
                    : (originUp + (rel - originUp * dh) * InvEarthMeanRadius).NormalizedOrZero();
                double localG = OriginNormalGravity * (1.0 - 2.0 * dh * InvEarthMeanRadius);
                Vec3 localGravity = -localUp * localG;
                return diagnostics.NoCoriolis
                    ? localGravity
                    : localGravity + GlobeDatum.Coriolis(velocity);
            }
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
        // is guaranteed <= world's true ellipsoidal height. When strictly above the local
        // terrain+geoid upper bound within LocalBoundRadiusSq, no ground contact is possible.
        double localBound = LocalMaxEllipsoidalHeight;
        double radiusSq = LocalBoundRadiusSq;
        if (double.IsFinite(localBound) && radiusSq > 0.0)
        {
            Vec3 rel = world - Axes.Origin;
            if (rel.LengthSquared <= radiusSq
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

    public bool TrySampleSurfaceMaterial(in Vec3 worldPos, out IronSkies.FlightModel.Aircraft.GroundSurfaceKind material) =>
        ground.TrySampleSurfaceMaterial(worldPos, out material);

    public bool TryWorldToLocalEnu(in Vec3 worldPos, out Vec3 enuPos) =>
        ground.TryEcefToLocalEnu(worldPos, out enuPos);

    public bool TryLocalEnuToWorld(in Vec3 enuPos, out Vec3 worldPos) =>
        ground.TryLocalEnuToEcef(enuPos, out worldPos);
}
