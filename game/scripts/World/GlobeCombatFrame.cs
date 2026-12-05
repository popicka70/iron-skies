using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal sealed class GlobeCombatFrame(GlobeContactSurface ground, bool radialGravity) : ICombatFrame
{
    internal Frame Axes { get; set; }

    public Vec3 ToWorldPoint(Vec3 local) => Axes.ToEcef(local);
    public Vec3 ToWorldVector(Vec3 local) => Axes.ToEcefVector(local);
    public Vec3 ToLocalPoint(Vec3 world) => Axes.ToLocal(world);
    public Vec3 ToLocalVector(Vec3 world) => Axes.ToLocalVector(world);

    public Vec3 Acceleration(Vec3 world, Vec3 velocity, out double atmosphereAltitude)
    {
        Geodetic point = FromEcef(world);
        var (s, c) = SinCos(point.Latitude);
        var (sl, cl) = SinCos(point.Longitude);
        Vec3 up = radialGravity ? world.NormalizedOrZero() : new Vec3(c * cl, c * sl, s);
        double undulation = GlobeRender.Datum.Undulation(point.Latitude, point.Longitude);
        atmosphereAltitude = GlobeDatum.GeopotentialAltitude(point.Latitude, point.Height - undulation, undulation);
        return -up * GlobeDatum.NormalGravity(point.Latitude, point.Height) + GlobeDatum.Coriolis(velocity);
    }

    public bool TryGroundContact(Vec3 world, out Vec3 contact)
    {
        GroundContact surface = ground.AtEcef(world);
        contact = surface.Point;
        return surface.DepthAt(world) >= 0;
    }
}
