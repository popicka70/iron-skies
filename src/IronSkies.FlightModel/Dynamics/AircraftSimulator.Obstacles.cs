using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    /// <summary>
    /// Turns the structure collision test off. For trimming a new aircraft on a worker thread, where the
    /// shared obstacle field must not be queried. Never set while the aircraft is flown.
    /// </summary>
    public bool ObstacleCheckSuspended { get; set; }

    /// <summary>Radius around the present position that holds the airframe now and at the previous step.</summary>
    private double SweptRadius(ReadOnlySpan<Vec3> airframe, Vec3 previousPosition)
    {
        double squared = 0.0;
        foreach (Vec3 point in airframe)
        {
            squared = DeterministicMath.Max(squared, point.LengthSquared);
        }

        return DeterministicMath.Sqrt(squared) + (State.Position - previousPosition).Length;
    }

    /// <summary>
    /// Sweeps the airframe's extremities (nose, tail, wingtips and gear contact
    /// points) from the previous to the current pose. The swept test cannot tunnel
    /// through a thin spire at 150 m/s; a hit stops the aircraft at the impact.
    /// </summary>
    private void CheckObstacles(Vec3 previousPosition, Quat previousOrientation,
        Quat orientation)
    {
        if (Crashed || ObstacleCheckSuspended)
        {
            return;
        }

        int points = 4 + Definition.GearLegs.Length;
        Span<Vec3> airframe = stackalloc Vec3[points];
        double length = Definition.FuselageLengthM > 0.0
            ? Definition.FuselageLengthM
            : Definition.MeanChordM * 4.5;
        airframe[0] = new Vec3(length * 0.38, 0.0, -0.1);     // nose
        airframe[1] = new Vec3(-length * 0.62, 0.0, 0.1);     // tail
        airframe[2] = new Vec3(0.0, Definition.WingSpanM * 0.5, 0.0);
        airframe[3] = new Vec3(0.0, -Definition.WingSpanM * 0.5, 0.0);
        for (int i = 0; i < Definition.GearLegs.Length; i++)
        {
            airframe[4 + i] = Definition.GearLegs[i].ContactBody;
        }

        if (!_obstacles.MayHitWithin(State.Position, SweptRadius(airframe, previousPosition)))
        {
            return;
        }

        for (int i = 0; i < airframe.Length; i++)
        {
            Vec3 local = airframe[i];
            Vec3 from = previousPosition + previousOrientation.Rotate(local);
            Vec3 to = State.Position + orientation.Rotate(local);
            if (!_obstacles.SegmentHits(from, to, out double t))
            {
                continue;
            }

            MarkCrashed(from + (to - from) * t, CrashCause.Structure);
            return;
        }
    }
}
