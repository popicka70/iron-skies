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
                s.DropTankLeakAreaCm2 = 0.0;
                s.DropTankBurning = false;
            }
        }
        finally
        {
            _inJettison = prevJettison;
        }

        return dropped;
    }

    /// <summary>
    /// Queries the active body-axis OBB of external drop-tank station <paramref name="stationIndex"/>
    /// so <see cref="BallisticHitResolver"/> can puncture/ignite carried drop tanks (Spec 0158). Zero allocations.
    /// </summary>
    public bool TryGetActiveDropTankVolume(
        int stationIndex, out Vec3 centerBody, out Vec3 halfExtentsBody, out double fuelRemainingKg)
    {
        if ((uint)stationIndex >= (uint)_stations.Count)
        {
            centerBody = Vec3.Zero;
            halfExtentsBody = Vec3.Zero;
            fuelRemainingKg = 0.0;
            return false;
        }

        Station s = _stations[stationIndex];
        if (s.Remaining <= 0 || s.Internal || !s.Store.IsDropTank)
        {
            centerBody = Vec3.Zero;
            halfExtentsBody = Vec3.Zero;
            fuelRemainingKg = 0.0;
            return false;
        }

        double len = s.Store.EffectiveVisualLengthM > 0.2 ? s.Store.EffectiveVisualLengthM : 2.1;
        double dia = s.Store.EffectiveVisualDiameterM > 0.1 ? s.Store.EffectiveVisualDiameterM : 0.50;
        centerBody = s.PositionBody;
        halfExtentsBody = new Vec3(len * 0.5, dia * 0.5, dia * 0.5);
        fuelRemainingKg = s.FuelRemainingKg;
        return true;
    }

    /// <summary>Punctures an attached external drop tank (unprotected: never self-seals, Spec 0158).</summary>
    public bool PunctureDropTankStation(
        int stationIndex, double holeAreaCm2, bool incendiary, ref DeterministicRandom rng)
    {
        if ((uint)stationIndex >= (uint)_stations.Count || holeAreaCm2 <= 0.0)
        {
            return false;
        }

        Station s = _stations[stationIndex];
        if (s.Remaining <= 0 || s.Internal || !s.Store.IsDropTank)
        {
            return false;
        }

        s.DropTankLeakAreaCm2 = DeterministicMath.Clamp(s.DropTankLeakAreaCm2 + holeAreaCm2, 0.0, 35.0);
        if (s.FuelRemainingKg > 0.0 && (incendiary ? rng.NextDouble() < 0.45 : rng.NextDouble() < 0.08))
        {
            s.DropTankBurning = true;
        }
        return true;
    }

    /// <summary>Active puncture area (cm²) on drop-tank station <paramref name="stationIndex"/>.</summary>
    public double DropTankLeakAreaCm2At(int stationIndex) =>
        (uint)stationIndex < (uint)_stations.Count ? _stations[stationIndex].DropTankLeakAreaCm2 : 0.0;

    /// <summary>True when attached drop-tank station <paramref name="stationIndex"/> is burning.</summary>
    public bool IsDropTankBurningAt(int stationIndex) =>
        (uint)stationIndex < (uint)_stations.Count
        && _stations[stationIndex].Remaining > 0
        && _stations[stationIndex].DropTankBurning;

    private void TickDropTankLeaks(double dt)
    {
        if (dt <= 0.0)
        {
            return;
        }

        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining <= 0 || !s.Store.IsDropTank)
            {
                s.DropTankLeakAreaCm2 = 0.0;
                s.DropTankBurning = false;
                continue;
            }
            if (s.FuelRemainingKg <= 0.0)
            {
                s.DropTankBurning = false;
                continue;
            }
            if (s.DropTankLeakAreaCm2 <= 0.0 && !s.DropTankBurning)
            {
                continue;
            }

            double cap = DeterministicMath.Max(1.0, s.Store.FuelCapacityKg * s.Remaining);
            double fill = DeterministicMath.Clamp(s.FuelRemainingKg / cap, 0.05, 1.0);
            double pGrav = AirframeDamageState.DensityAvgasKgM3 * AirframeDamageState.GravityAccelMs2 * 0.40 * fill;
            double leakKgS = s.DropTankLeakAreaCm2 > 0.0
                ? AirframeDamageState.FuelOrificeCd * (s.DropTankLeakAreaCm2 * 1e-4)
                    * DeterministicMath.Sqrt(2.0 * AirframeDamageState.DensityAvgasKgM3 * pGrav)
                : 0.0;
            if (s.DropTankBurning)
            {
                leakKgS += 1.5;
            }
            s.FuelRemainingKg = DeterministicMath.Max(0.0, s.FuelRemainingKg - leakKgS * dt);
            if (s.FuelRemainingKg <= 0.0)
            {
                s.DropTankBurning = false;
            }
        }
    }

    /// <summary>
    /// Computes zero-allocation wing-store inertial bending-relief mass-moments <c>sum(m_i * (|y_i| - y_station))</c>
    /// in kg·m for external stores and drop-tank fuel mounted outboard of <paramref name="yRoot"/>
    /// and <paramref name="yOuter"/> (Spec 0157).
    /// </summary>
    public void ComputeWingStoreBendingRelief(
        double yRoot,
        double yOuter,
        out double leftRootMassArmKgM,
        out double rightRootMassArmKgM,
        out double leftOuterMassArmKgM,
        out double rightOuterMassArmKgM)
    {
        leftRootMassArmKgM = 0.0;
        rightRootMassArmKgM = 0.0;
        leftOuterMassArmKgM = 0.0;
        rightOuterMassArmKgM = 0.0;

        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining <= 0 || s.Internal)
            {
                continue;
            }

            double y = s.PositionBody.Y;
            double absY = DeterministicMath.Abs(y);
            if (absY <= yRoot)
            {
                continue;
            }

            double massKg = s.Remaining * s.Store.MassKg
                + (s.Store.IsDropTank ? s.FuelRemainingKg : 0.0);
            if (massKg <= 0.0)
            {
                continue;
            }

            double rootArm = absY - yRoot;
            double outerArm = absY > yOuter ? absY - yOuter : 0.0;
            if (y < 0.0)
            {
                leftRootMassArmKgM += massKg * rootArm;
                leftOuterMassArmKgM += massKg * outerArm;
            }
            else
            {
                rightRootMassArmKgM += massKg * rootArm;
                rightOuterMassArmKgM += massKg * outerArm;
            }
        }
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

    public const int MaxDropTankSnapshotStations = 16;

    /// <summary>Captures attached drop-tank fuel/leak/fire state for reconciliation replay (0 B alloc).</summary>
    public int CaptureDropTankSnapshot(
        Span<double> fuelKg, Span<double> leakCm2, Span<bool> burning)
    {
        int n = System.Math.Min(_stations.Count, System.Math.Min(fuelKg.Length, System.Math.Min(leakCm2.Length, burning.Length)));
        for (int i = 0; i < n; i++)
        {
            Station s = _stations[i];
            fuelKg[i] = s.FuelRemainingKg;
            leakCm2[i] = s.DropTankLeakAreaCm2;
            burning[i] = s.DropTankBurning;
        }
        return n;
    }

    /// <summary>Restores attached drop-tank fuel/leak/fire state after reconciliation replay (0 B alloc).</summary>
    public void RestoreDropTankSnapshot(
        int count, ReadOnlySpan<double> fuelKg, ReadOnlySpan<double> leakCm2, ReadOnlySpan<bool> burning)
    {
        int n = System.Math.Min(count, _stations.Count);
        for (int i = 0; i < n; i++)
        {
            Station s = _stations[i];
            s.FuelRemainingKg = fuelKg[i];
            s.DropTankLeakAreaCm2 = leakCm2[i];
            s.DropTankBurning = burning[i];
        }
    }
}
