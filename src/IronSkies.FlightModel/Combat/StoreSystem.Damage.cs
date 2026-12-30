using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class StoreSystem
{
    /// <summary>
    /// Drops all external wing stations mounted on a detached wing panel, releasing their
    /// attached mass, drag area, and drop-tank fuel immediately without arming ordnance
    /// (Spec 0156). Zero allocations.
    /// </summary>
    public int DropStationsOnDetachedWing(
        AirframePartId detachedWingPart,
        double fuselageHalfWidthY,
        double wingOuterStartY,
        Quat orientation,
        Vec3 position,
        Vec3 velocity,
        ICombatFrame? frame = null)
    {
        if (detachedWingPart is not (AirframePartId.WingInnerL or AirframePartId.WingOuterL
            or AirframePartId.WingInnerR or AirframePartId.WingOuterR))
        {
            return 0;
        }

        int dropped = 0;
        bool prevJettison = _inJettison;
        _inJettison = true;
        try
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (s.Remaining <= 0 || s.Internal)
                {
                    continue;
                }

                double y = s.PositionBody.Y;
                bool matches = detachedWingPart switch
                {
                    AirframePartId.WingInnerL => y < -fuselageHalfWidthY,
                    AirframePartId.WingOuterL => y < -wingOuterStartY,
                    AirframePartId.WingInnerR => y > fuselageHalfWidthY,
                    AirframePartId.WingOuterR => y > wingOuterStartY,
                    _ => false,
                };
                if (!matches)
                {
                    continue;
                }

                while (s.Remaining > 0)
                {
                    SpawnDetachedUnarmed(s, orientation, position, velocity, frame);
                    s.Remaining--;
                    dropped++;
                }
                s.FuelRemainingKg = 0.0;
            }
        }
        finally
        {
            _inJettison = prevJettison;
        }

        return dropped;
    }

    private void SpawnDetachedUnarmed(
        Station station, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        FallingStore? slot = FindFreeSlot();
        if (slot is null)
        {
            station.ReleasedCount++;
            return;
        }

        Spawn(station, orientation, position, velocity, frame);
        slot.Inert = true;
        slot.IsSafeDud = true;
        slot.Armed = false;
        slot.BurnRemaining = 0.0;
        slot.EffectiveFuzeDelay = 0.0;
        slot.FuzeDelay = 0.0;
    }
}
