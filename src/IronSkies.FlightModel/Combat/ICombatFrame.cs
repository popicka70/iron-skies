using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Maps the shooter's local frame to a persistent Cartesian combat world.
/// Targets, in-flight objects and impact events use the persistent coordinates.</summary>
public interface ICombatFrame
{
    Vec3 ToWorldPoint(Vec3 local);
    Vec3 ToWorldVector(Vec3 local);
    Vec3 ToLocalPoint(Vec3 world);
    Vec3 ToLocalVector(Vec3 world);
    Vec3 Acceleration(Vec3 world, Vec3 velocity, out double atmosphereAltitude);
    bool TryGroundContact(Vec3 world, out Vec3 contact);

    /// <summary>
    /// Converts a persistent world point into horizontal theatre metres (east, north)
    /// for surface-material and forest-canopy lookups (spec 0057).
    /// </summary>
    bool TryWorldToHorizontal(Vec3 world, out double eastM, out double northM)
    {
        eastM = world.X;
        northM = world.Y;
        return false;
    }
}
