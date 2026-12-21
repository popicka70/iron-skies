using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Live runtime state of one road vehicle inside <see cref="GroundVehicleSim"/>.</summary>
public struct GroundVehicleInstance
{
    public bool Active;
    public uint EntityId;
    public int ArchetypeIndex;
    public int LeaderIndex; // -1 if convoy leader
    public int EdgeIndex;
    public double ArcS;
    public double LateralOffsetM;
    public double TargetLateralOffsetM;
    public double SpeedMs;
    public double TargetSpeedMs;
    public double DesiredSpacingM;
    public double YawRad;
    public double PitchRad;
    public double RollRad;
    public Vec3 WorldPosition;
    public VehicleAlertState AlertState;
    public double ActiveCombatTimerS;
    public VehicleDamageState Damage;
    public ulong Seed;
}

/// <summary>
/// Engine-free deterministic road vehicle and convoy simulator (Spec 0063, ADR-0033).
/// Nominal 10 Hz cadence from 240 Hz <c>simStep</c>, auto-promoted to 30 Hz during
/// active strafing/blast windows. Zero allocations per tick.
/// </summary>
public sealed class GroundVehicleSim
{
    public const int NominalSubTicks = 24;  // 240 Hz / 24 = 10 Hz
    public const int CombatSubTicks = 8;    // 240 Hz / 8  = 30 Hz
    public const double SimStepDt = 1.0 / 240.0;
    public const int MaxHazardEvents = 64;

    private readonly GroundVehicleCatalog _catalog;
    private readonly GroundVehicleInstance[] _vehicles;
    private readonly RoadEdgeSpan[] _edges;
    private readonly VehicleHazardEvent[] _hazardEvents = new VehicleHazardEvent[MaxHazardEvents];
    private int _hazardEventCount;
    private int _vehicleCount;
    private int _subTickCounter;

    public GroundVehicleSim(GroundVehicleCatalog catalog, RoadEdgeSpan[] roadEdges, int maxVehicles = 512)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(roadEdges);
        _catalog = catalog;
        _edges = roadEdges;
        _vehicles = new GroundVehicleInstance[maxVehicles];
    }

    public int Count => _vehicleCount;
    public int Capacity => _vehicles.Length;
    public ReadOnlySpan<GroundVehicleInstance> Vehicles => _vehicles.AsSpan(0, _vehicleCount);

    public ref GroundVehicleInstance GetVehicleRef(int index) => ref _vehicles[index];

    public int Spawn(
        uint entityId,
        string archetypeId,
        int startEdgeIndex,
        double startArcS,
        double cruiseSpeedMs,
        int leaderIndex = -1,
        double desiredSpacingM = 28.0,
        ulong seed = 1)
    {
        if (_vehicleCount >= _vehicles.Length)
        {
            throw new InvalidOperationException("GroundVehicleSim capacity exhausted.");
        }

        if (!_catalog.TryGetIndex(archetypeId, out int archIdx))
        {
            throw new ArgumentException($"Unknown vehicle archetype '{archetypeId}'.", nameof(archetypeId));
        }

        if ((uint)startEdgeIndex >= (uint)_edges.Length)
        {
            throw new ArgumentOutOfRangeException(nameof(startEdgeIndex));
        }

        VehicleArchetype arch = _catalog.GetAt(archIdx);
        double clampedSpeed = DeterministicMath.Clamp(cruiseSpeedMs, 0.0, arch.MaxSpeedMs);
        int idx = _vehicleCount++;
        _vehicles[idx] = new GroundVehicleInstance
        {
            Active = true,
            EntityId = entityId,
            ArchetypeIndex = archIdx,
            LeaderIndex = leaderIndex,
            EdgeIndex = startEdgeIndex,
            ArcS = startArcS,
            LateralOffsetM = 0.0,
            TargetLateralOffsetM = 0.0,
            SpeedMs = clampedSpeed,
            TargetSpeedMs = clampedSpeed,
            DesiredSpacingM = desiredSpacingM,
            AlertState = VehicleAlertState.Normal,
            ActiveCombatTimerS = 0.0,
            Damage = VehicleDamageState.CreateFrom(arch),
            Seed = seed == 0 ? (ulong)(idx + 1) * 0x9E3779B97F4A7C15UL : seed,
        };

        UpdatePose(ref _vehicles[idx], FlatGround.Instance, null);
        return idx;
    }

    public void AlertAirAttack(int index, double combatWindowS = 18.0)
    {
        if ((uint)index >= (uint)_vehicleCount)
        {
            return;
        }

        ref GroundVehicleInstance v = ref _vehicles[index];
        if (!v.Active || v.Damage.IsDestroyed)
        {
            return;
        }

        VehicleArchetype arch = _catalog.GetAt(v.ArchetypeIndex);
        v.ActiveCombatTimerS = DeterministicMath.Max(v.ActiveCombatTimerS, combatWindowS);

        if (arch.IsArmored || arch.CargoHazard == CargoHazardClass.FlakMount)
        {
            v.AlertState = VehicleAlertState.UnderAttackHalted;
            v.TargetLateralOffsetM = 0.0;
        }
        else
        {
            var rng = new DeterministicRandom(v.Seed ^ 0xA5A5A5A55A5A5A5AUL);
            double sign = rng.NextDouble() < 0.5 ? -1.0 : 1.0;
            double offset = 12.0 + rng.NextDouble() * 23.0; // +/- 12..35 m onto verges
            v.AlertState = VehicleAlertState.UnderAttackScattering;
            v.TargetLateralOffsetM = sign * offset;
        }
    }

    public bool ApplyProjectileHit(
        int index,
        Vec3 worldSegStart,
        Vec3 worldSegEnd,
        double caliberMm,
        double penetrationMmRha,
        AmmunitionKind ammoKind,
        double kineticDamage,
        double explosiveMassKg,
        bool incendiary,
        out GroundVehicleDamage.BallisticHitResult result)
    {
        if ((uint)index >= (uint)_vehicleCount || !_vehicles[index].Active)
        {
            result = default;
            return false;
        }

        ref GroundVehicleInstance v = ref _vehicles[index];
        VehicleArchetype arch = _catalog.GetAt(v.ArchetypeIndex);
        Quat q = BuildOrientation(v.YawRad, v.PitchRad, v.RollRad);
        var rng = new DeterministicRandom(v.Seed ^ (ulong)(v.Damage.StructuralHp * 100.0 + 17.0));
        result = GroundVehicleDamage.ApplyProjectileHit(
            arch,
            ref v.Damage,
            v.WorldPosition,
            q,
            worldSegStart,
            worldSegEnd,
            caliberMm,
            penetrationMmRha,
            ammoKind,
            kineticDamage,
            explosiveMassKg,
            incendiary,
            ref rng);
        v.Seed = rng.NextUInt64();
        if (result.Hit)
        {
            AlertAirAttack(index);
        }

        return result.Hit;
    }

    public int ApplyBlast(Vec3 blastPos, double blastRadiusM, double equivalentTntKg)
    {
        int hits = 0;
        for (int i = 0; i < _vehicleCount; i++)
        {
            ref GroundVehicleInstance v = ref _vehicles[i];
            if (!v.Active) continue;
            VehicleArchetype arch = _catalog.GetAt(v.ArchetypeIndex);
            var rng = new DeterministicRandom(v.Seed ^ (ulong)i);
            if (GroundVehicleDamage.ApplyBlastDamage(arch, ref v.Damage, v.WorldPosition, blastPos, blastRadiusM, equivalentTntKg, ref rng))
            {
                hits++;
                v.ActiveCombatTimerS = DeterministicMath.Max(v.ActiveCombatTimerS, 20.0);
                if (v.Damage.Stage >= VehicleDamageStage.Immobilized)
                {
                    v.SpeedMs = 0.0;
                }
            }

            v.Seed = rng.NextUInt64();
        }

        return hits;
    }

    /// <summary>Advances from the 240 Hz simulation tick with adaptive 10 Hz / 30 Hz cadence.</summary>
    public void StepFrom240Hz(IGroundSurface ground, IWaterSurfaceProvider? water = null, ISegmentedDamageReader? segmentedDamage = null)
    {
        _subTickCounter++;
        bool runCombat = (_subTickCounter % CombatSubTicks) == 0;
        bool runNominal = (_subTickCounter % NominalSubTicks) == 0;
        if (!runCombat && !runNominal)
        {
            return;
        }

        for (int i = 0; i < _vehicleCount; i++)
        {
            ref GroundVehicleInstance v = ref _vehicles[i];
            if (!v.Active) continue;
            bool inCombat = v.ActiveCombatTimerS > 0.0;
            if (inCombat && runCombat)
            {
                StepVehicle(ref v, CombatSubTicks * SimStepDt, ground, water, segmentedDamage);
            }
            else if (!inCombat && runNominal)
            {
                StepVehicle(ref v, NominalSubTicks * SimStepDt, ground, water, segmentedDamage);
            }
        }
    }

    /// <summary>Direct fixed-step helper for unit tests and scenario harnesses.</summary>
    public void StepFixed(double dtSeconds, IGroundSurface ground, IWaterSurfaceProvider? water = null, ISegmentedDamageReader? segmentedDamage = null)
    {
        for (int i = 0; i < _vehicleCount; i++)
        {
            if (_vehicles[i].Active)
            {
                StepVehicle(ref _vehicles[i], dtSeconds, ground, water, segmentedDamage);
            }
        }
    }

    public void DrainHazardEvents(Span<VehicleHazardEvent> destination, out int count)
    {
        int n = _hazardEventCount < destination.Length ? _hazardEventCount : destination.Length;
        for (int i = 0; i < n; i++)
        {
            destination[i] = _hazardEvents[i];
        }

        count = n;
        _hazardEventCount = 0;
    }

    private void StepVehicle(
        ref GroundVehicleInstance v,
        double dt,
        IGroundSurface ground,
        IWaterSurfaceProvider? water,
        ISegmentedDamageReader? segmentedDamage)
    {
        VehicleArchetype arch = _catalog.GetAt(v.ArchetypeIndex);
        if (v.ActiveCombatTimerS > 0.0)
        {
            v.ActiveCombatTimerS = DeterministicMath.Max(0.0, v.ActiveCombatTimerS - dt);
        }

        if (GroundVehicleDamage.StepDamageTimers(arch, ref v.Damage, dt, out VehicleHazardEventKind hKind))
        {
            if (_hazardEventCount < _hazardEvents.Length)
            {
                _hazardEvents[_hazardEventCount++] = new VehicleHazardEvent(
                    v.EntityId,
                    0,
                    hKind,
                    v.WorldPosition,
                    arch.Hazard.EquivalentTntKg,
                    arch.Hazard.CookoffRadiusM,
                    v.Seed);
            }
        }

        if (!v.Damage.CanMove)
        {
            double brakeDecel = DeterministicMath.Max(4.0, arch.MaxBrakeDecelMs2);
            v.SpeedMs = DeterministicMath.Max(0.0, v.SpeedMs - brakeDecel * dt);
            v.ArcS += v.SpeedMs * dt;
            UpdatePose(ref v, ground, water);
            return;
        }

        double edgeLen = _edges[v.EdgeIndex].LengthM;
        double desiredSpeed = DeterministicMath.Min(v.TargetSpeedMs, _edges[v.EdgeIndex].SpeedLimitMs);

        // Tactical air-attack reaction: soft vehicles brake + scatter laterally; armoured halt.
        if (v.AlertState == VehicleAlertState.UnderAttackHalted)
        {
            desiredSpeed = 0.0;
        }
        else if (v.AlertState == VehicleAlertState.UnderAttackScattering)
        {
            double latErr = v.TargetLateralOffsetM - v.LateralOffsetM;
            double latStep = DeterministicMath.Clamp(latErr, -4.5 * dt, 4.5 * dt);
            v.LateralOffsetM += latStep;
            desiredSpeed = DeterministicMath.Abs(latErr) < 0.8 ? 0.0 : DeterministicMath.Min(desiredSpeed, 5.5);
        }

        // Check ADR-0023 collapsed bridge on current or next edge.
        double distToEdgeEnd = DeterministicMath.Max(0.0, edgeLen - v.ArcS);
        int nextEdgeIdx = v.EdgeIndex + 1;
        if (segmentedDamage is not null && nextEdgeIdx < _edges.Length)
        {
            ulong nextBridge = _edges[nextEdgeIdx].BridgeStructureId;
            if (nextBridge != 0
                && segmentedDamage.TryGetSegmentedState(nextBridge, out SegmentedStructureSnapshot nextSnap)
                && nextSnap.HasAnyCollapsedSection)
            {
                double stopDist = (v.SpeedMs * v.SpeedMs) / DeterministicMath.Max(2.0, 2.0 * arch.MaxBrakeDecelMs2);
                if (distToEdgeEnd >= stopDist * 0.75)
                {
                    desiredSpeed = 0.0;
                    v.AlertState = VehicleAlertState.EmergencyBraking;
                }
                else if (distToEdgeEnd < 1.5)
                {
                    // Plunges into collapsed gap.
                    v.Damage.Stage = VehicleDamageStage.Wrecked;
                    v.Damage.StructuralHp = 0.0;
                    v.SpeedMs = 0.0;
                }
            }
        }

        // Deterministic convoy spacing relative to leader.
        if (v.LeaderIndex >= 0 && v.LeaderIndex < _vehicleCount)
        {
            ref readonly GroundVehicleInstance leader = ref _vehicles[v.LeaderIndex];
            if (leader.EdgeIndex == v.EdgeIndex)
            {
                double gap = leader.ArcS - v.ArcS;
                if (gap < v.DesiredSpacingM * 0.65)
                {
                    desiredSpeed = 0.0;
                }
                else if (gap < v.DesiredSpacingM)
                {
                    desiredSpeed = DeterministicMath.Min(desiredSpeed, leader.SpeedMs * 0.85);
                }
            }
        }

        if (v.SpeedMs < desiredSpeed)
        {
            v.SpeedMs = DeterministicMath.Min(desiredSpeed, v.SpeedMs + arch.MaxAccelMs2 * dt);
        }
        else if (v.SpeedMs > desiredSpeed)
        {
            v.SpeedMs = DeterministicMath.Max(desiredSpeed, v.SpeedMs - arch.MaxBrakeDecelMs2 * dt);
        }

        v.ArcS += v.SpeedMs * dt;
        while (v.ArcS > _edges[v.EdgeIndex].LengthM)
        {
            v.ArcS -= _edges[v.EdgeIndex].LengthM;
            if (v.EdgeIndex + 1 < _edges.Length)
            {
                int cand = v.EdgeIndex + 1;
                if (segmentedDamage is not null && _edges[cand].BridgeStructureId != 0
                    && segmentedDamage.TryGetSegmentedState(_edges[cand].BridgeStructureId, out SegmentedStructureSnapshot bs)
                    && bs.HasAnyCollapsedSection)
                {
                    v.ArcS = _edges[v.EdgeIndex].LengthM;
                    v.SpeedMs = 0.0;
                    break;
                }

                v.EdgeIndex = cand;
            }
            else
            {
                v.ArcS = _edges[v.EdgeIndex].LengthM;
                v.SpeedMs = 0.0;
                break;
            }
        }

        UpdatePose(ref v, ground, water);
    }

    private void UpdatePose(ref GroundVehicleInstance v, IGroundSurface ground, IWaterSurfaceProvider? water)
    {
        RoadEdgeSpan e = _edges[v.EdgeIndex];
        double len = e.LengthM;
        double t = len > 1e-6 ? DeterministicMath.Clamp(v.ArcS / len, 0.0, 1.0) : 0.0;
        double dx = len > 1e-6 ? (e.EndEastM - e.StartEastM) / len : 1.0;
        double dy = len > 1e-6 ? (e.EndNorthM - e.StartNorthM) / len : 0.0;
        double rightE = dy;
        double rightN = -dx;

        double east = e.StartEastM + (e.EndEastM - e.StartEastM) * t + rightE * v.LateralOffsetM;
        double north = e.StartNorthM + (e.EndNorthM - e.StartNorthM) * t + rightN * v.LateralOffsetM;

        double h = SampleDeckOrGround(east, north, e, len, ground, water);
        double hF = SampleDeckOrGround(east + dx * 1.5, north + dy * 1.5, e, len, ground, water);
        double hR = SampleDeckOrGround(east - dx * 1.5, north - dy * 1.5, e, len, ground, water);
        double hLeft = SampleDeckOrGround(east - rightE * 1.0, north - rightN * 1.0, e, len, ground, water);
        double hRight = SampleDeckOrGround(east + rightE * 1.0, north + rightN * 1.0, e, len, ground, water);

        v.YawRad = DeterministicMath.Atan2(dy, dx);
        v.PitchRad = DeterministicMath.Atan2(hF - hR, 3.0);
        v.RollRad = DeterministicMath.Atan2(hLeft - hRight, 2.0);
        v.WorldPosition = new Vec3(east, north, h);
    }

    private static double SampleDeckOrGround(
        double east,
        double north,
        in RoadEdgeSpan edge,
        double len,
        IGroundSurface ground,
        IWaterSurfaceProvider? water)
    {
        double h = ground.HeightAt(east, north);
        if (edge.BridgeStructureId != 0 && water is not null && water.TryGetWaterSurface(east, north, out double waterY))
        {
            double deck = waterY + BridgeGeometry.MinWaterClearanceMeters(len);
            if (deck > h) h = deck;
        }

        return h;
    }

    public static Quat BuildOrientation(double yawRad, double pitchRad, double rollRad) =>
        Quat.FromAxisAngle(Vec3.UnitZ, yawRad)
        * Quat.FromAxisAngle(Vec3.UnitY, -pitchRad)
        * Quat.FromAxisAngle(Vec3.UnitX, rollRad);
}
