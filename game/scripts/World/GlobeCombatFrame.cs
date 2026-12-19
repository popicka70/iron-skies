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
    internal Frame Axes { get; set; }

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
        GroundContact surface = flatContact?.Invoke(world) ?? ground.AtEcef(world);
        contact = surface.Point;
        return surface.DepthAt(world) >= 0;
    }

    public bool TryWorldToHorizontal(Vec3 world, out double eastM, out double northM)
    {
        ground.EcefToGridHorizontal(world, out eastM, out northM);
        return true;
    }
}
