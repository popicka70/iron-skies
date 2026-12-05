using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Optional navigation for pilots whose positions are not Cartesian metres.
/// Velocities, offsets and displacements are local east/north/up metres.
/// Position Z retains MSL altitude. Transport carries a vector between local
/// frames without changing its angle to the connecting route.
/// </summary>
public interface IFlightNavigation
{
    Vec3 Displacement(Vec3 from, Vec3 to);
    Vec3 Offset(Vec3 from, Vec3 enu);
    Vec3 Transport(Vec3 from, Vec3 to, Vec3 enu);
}
