using IronSkies.FlightModel.Aircraft;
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

    /// <summary>
    /// Samples the ground surface material at a persistent world coordinate (ADR-0075).
    /// Enables accurate water classification under round-Earth <c>--globe</c> mode.
    /// </summary>
    bool TrySampleSurfaceMaterial(in Vec3 worldPos, out GroundSurfaceKind material)
    {
        material = default;
        return false;
    }

    /// <summary>
    /// Converts a persistent world coordinate into theatre-local ENU metres plus MSL altitude (ADR-0075).
    /// </summary>
    bool TryWorldToLocalEnu(in Vec3 worldPos, out Vec3 enuPos)
    {
        enuPos = worldPos;
        return false;
    }

    /// <summary>
    /// Converts theatre-local ENU metres plus MSL altitude back into the persistent world frame (ADR-0075).
    /// </summary>
    bool TryLocalEnuToWorld(in Vec3 enuPos, out Vec3 worldPos)
    {
        worldPos = enuPos;
        return false;
    }
}
