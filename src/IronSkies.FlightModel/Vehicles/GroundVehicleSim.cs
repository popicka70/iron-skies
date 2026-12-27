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
    public ulong ActorId;
    public int ArchetypeIndex;
    public int LeaderIndex; // -1 if convoy leader
    public int RouteIndex;  // -1 if parked off-route
    public int EdgeIndex;
    public double ArcS;
    public double EastM;
    public double NorthM;
    public double LateralOffsetM;
    public double LaneOffsetM;
    public double TargetLateralOffsetM;
    public double TargetScatterRouteM;
    public bool ScatterTargetSet;
    public bool IsParked;
    public double DwellRemainingSec;
    public double DwellDurationSec;
    public double SteerAngleRad;
    public double YawRateRadS;
    public double SpeedMs;
    public double TargetSpeedMs;
    public double DesiredSpacingM;
    public double YawRad;
    public double PitchRad;
    public double RollRad;
    public Vec3 WorldPosition;
    public Vec3 PrevWorldPosition;
    public double PrevYawRad;
    public double PrevPitchRad;
    public double PrevRollRad;
    public int LastStepSubTick;
    public int StepPeriodSubTicks;
    public bool HasStepped;
    public VehicleAlertState AlertState;
    public double ActiveCombatTimerS;
    public VehicleDamageState Damage;
    public VehicleTumbleState Tumble;
    public ulong Seed;

    /// <summary>Height offset above local ground/road surface during a blast hop (m).</summary>
    public readonly double HeightOffsetM => Tumble.HeightOffsetM;
    /// <summary>True while the vehicle is actively hopping, skidding, or rolling from blast impulse.</summary>
    public readonly bool IsTumbling => Tumble.Active && !Tumble.Resting;
    /// <summary>True once a tank's turret has popped off from lethal blast or ammo cook-off.</summary>
    public readonly bool TurretPopped => Tumble.TurretPopped;
}

/// <summary>
/// Engine-free deterministic road vehicle and convoy simulator (Spec 0063, ADR-0033).
/// Nominal 10 Hz cadence from 240 Hz <c>simStep</c>, auto-promoted to 30 Hz during
/// active strafing/blast windows. Zero allocations per tick.
/// </summary>
public sealed partial class GroundVehicleSim
{
    public const int NominalSubTicks = 24;  // 240 Hz / 24 = 10 Hz
    public const int CombatSubTicks = 8;    // 240 Hz / 8  = 30 Hz
    public const double SimStepDt = 1.0 / 240.0;
    public const int MaxHazardEvents = 64;
    public const double GravityMs2 = 9.80665;
    public const double MaxWheelSteerRad = 0.56;       // ~32 deg front wheel lock
    public const double MaxSteerRateRadS = 1.65;       // steering wheel slew rate limit
    public const double RoadLateralGripG = 0.62;
    public const double OffRoadLateralGripG = 0.42;
    public const double RoadRollingResistance = 0.025;
    public const double OffRoadRollingResistance = 0.085;

    private readonly GroundVehicleCatalog _catalog;
    private readonly GroundVehicleInstance[] _vehicles;
    private RoadEdgeSpan[] _edges;
    private double[] _routeStartM; // distance along the owning route where each edge begins
    private int _edgeCount;
    private RoadRouteHandle[] _routes;
    private int _routeCount;
    private readonly VehicleHazardEvent[] _hazardEvents = new VehicleHazardEvent[MaxHazardEvents];
    private readonly System.Collections.Generic.Dictionary<ulong, int> _indexById;
    private int _hazardEventCount;
    private int _vehicleCount;
    private int _subTickCounter;

    public GroundVehicleSim(GroundVehicleCatalog catalog, RoadEdgeSpan[] roadEdges, int maxVehicles = 512)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(roadEdges);
        _catalog = catalog;
        _vehicles = new GroundVehicleInstance[maxVehicles];
        _indexById = new System.Collections.Generic.Dictionary<ulong, int>(maxVehicles);
        _edges = roadEdges.Length > 0 ? new RoadEdgeSpan[roadEdges.Length] : Array.Empty<RoadEdgeSpan>();
        _routeStartM = new double[roadEdges.Length + 1];
        _routes = new RoadRouteHandle[8];
        if (roadEdges.Length > 0)
        {
            RegisterRoute(roadEdges, loopShuttle: false);
        }
    }

    public int Count => _vehicleCount;
    public int Capacity => _vehicles.Length;
    public int RouteCount => _routeCount;
    public ReadOnlySpan<GroundVehicleInstance> Vehicles => _vehicles.AsSpan(0, _vehicleCount);

    public ref GroundVehicleInstance GetVehicleRef(int index) => ref _vehicles[index];

    /// <summary>Length of route 0 (legacy single-route accessor).</summary>
    public double RouteLengthM => _routeCount > 0 ? _routes[0].TotalLengthM : 0.0;

    /// <summary>Edge and distance on that edge for a distance along route 0.</summary>
    public void LocateOnRoute(double routeM, out int edgeIndex, out double arcS) =>
        LocateOnRoute(0, routeM, out edgeIndex, out arcS);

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

        if ((uint)startEdgeIndex >= (uint)_edgeCount)
        {
            throw new ArgumentOutOfRangeException(nameof(startEdgeIndex));
        }

        int routeIdx = FindRouteForEdge(startEdgeIndex);
        VehicleArchetype arch = _catalog.GetAt(archIdx);
        RoadEdgeSpan edge = _edges[startEdgeIndex];
        double len = edge.LengthM;
        double clampedArc = DeterministicMath.Clamp(startArcS, 0.0, len);
        double t = len > 1e-6 ? clampedArc / len : 0.0;
        double dx = len > 1e-6 ? (edge.EndEastM - edge.StartEastM) / len : 1.0;
        double dy = len > 1e-6 ? (edge.EndNorthM - edge.StartNorthM) / len : 0.0;
        double clampedSpeed = DeterministicMath.Clamp(cruiseSpeedMs, 0.0, arch.MaxSpeedMs);
        int idx = _vehicleCount++;
        _vehicles[idx] = new GroundVehicleInstance
        {
            Active = true,
            EntityId = entityId,
            ActorId = entityId,
            ArchetypeIndex = archIdx,
            LeaderIndex = leaderIndex,
            RouteIndex = routeIdx,
            EdgeIndex = startEdgeIndex,
            ArcS = clampedArc,
            EastM = edge.StartEastM + (edge.EndEastM - edge.StartEastM) * t,
            NorthM = edge.StartNorthM + (edge.EndNorthM - edge.StartNorthM) * t,
            LateralOffsetM = 0.0,
            TargetLateralOffsetM = 0.0,
            TargetScatterRouteM = _routeStartM[startEdgeIndex] + clampedArc,
            ScatterTargetSet = false,
            IsParked = false,
            DwellRemainingSec = 0.0,
            DwellDurationSec = 0.0,
            SteerAngleRad = 0.0,
            YawRateRadS = 0.0,
            YawRad = DeterministicMath.Atan2(dy, dx),
            SpeedMs = clampedSpeed,
            TargetSpeedMs = clampedSpeed,
            DesiredSpacingM = desiredSpacingM,
            AlertState = VehicleAlertState.Normal,
            ActiveCombatTimerS = 0.0,
            Damage = VehicleDamageState.CreateFrom(arch),
            Seed = seed == 0 ? (ulong)(idx + 1) * 0x9E3779B97F4A7C15UL : seed,
        };

        UpdatePose(ref _vehicles[idx], FlatGround.Instance, null);
        SnapshotPreviousPose(ref _vehicles[idx]);
        _vehicles[idx].LastStepSubTick = _subTickCounter;
        _vehicles[idx].StepPeriodSubTicks = 0;
        _vehicles[idx].HasStepped = false;
        _indexById[entityId] = idx;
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
            v.ScatterTargetSet = false;
        }
        else
        {
            var rng = new DeterministicRandom(v.Seed ^ 0xA5A5A5A55A5A5A5AUL);
            double sign = rng.NextDouble() < 0.5 ? -1.0 : 1.0;
            double offset = 12.0 + rng.NextDouble() * 23.0; // +/- 12..35 m onto verges
            v.AlertState = VehicleAlertState.UnderAttackScattering;
            v.TargetLateralOffsetM = sign * offset;
            // Steer forward along a natural emergency curve off the road shoulder onto the verge.
            v.TargetScatterRouteM = ScatterRouteM(in v, offset);
            v.ScatterTargetSet = true;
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

                if (v.Damage.LastBlastImpulse > 0.0)
                {
                    bool isTank = arch.Category is VehicleCategory.LightTank
                        or VehicleCategory.MediumTank
                        or VehicleCategory.HeavyTank;
                    AnalyticTumbleSolver.ApplyBlastImpulse(
                        ref v.Tumble,
                        v.EastM,
                        v.NorthM,
                        v.YawRad,
                        blastPos.X,
                        blastPos.Y,
                        v.Damage.LastBlastImpulse,
                        arch.MassKg,
                        arch.IsArmored,
                        isTank,
                        v.Damage.IsDestroyed,
                        v.Seed ^ ((ulong)i * 0x9E37_79B9_7F4A_7C15UL));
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
        for (int i = 0; i < _vehicleCount; i++)
        {
            ref GroundVehicleInstance v = ref _vehicles[i];
            if (!v.Active) continue;

            // Every vehicle has its own turn: hundreds of them in one tick took 5 to 6 ms.
            bool runCombat = (_subTickCounter + i) % CombatSubTicks == 0;
            bool runNominal = (_subTickCounter + i) % NominalSubTicks == 0;
            bool inCombat = v.ActiveCombatTimerS > 0.0 || v.Tumble.NeedsStep;
            if (inCombat && runCombat)
            {
                SnapshotPreviousPose(ref v);
                StepVehicle(ref v, CombatSubTicks * SimStepDt, ground, water, segmentedDamage);
                FinalizeStepPose(ref v, CombatSubTicks);
            }
            else if (!inCombat && runNominal)
            {
                SnapshotPreviousPose(ref v);
                StepVehicle(ref v, NominalSubTicks * SimStepDt, ground, water, segmentedDamage);
                FinalizeStepPose(ref v, NominalSubTicks);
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
                SnapshotPreviousPose(ref _vehicles[i]);
                StepVehicle(ref _vehicles[i], dtSeconds, ground, water, segmentedDamage);
                _vehicles[i].StepPeriodSubTicks = 0;
                _vehicles[i].HasStepped = true;
            }
        }
    }

    /// <summary>
    /// Zero-allocation render pose interpolation between the previous and latest
    /// <see cref="StepFrom240Hz"/> simulation steps using the 240 Hz sub-tick counter
    /// and current frame's <paramref name="subTickFraction"/> in <c>[0, 1)</c>.
    /// </summary>
    public void GetInterpolatedPose(
        int vehicleIndex,
        double subTickFraction,
        out Vec3 worldPos,
        out double yawRad,
        out double pitchRad,
        out double rollRad)
    {
        ref readonly GroundVehicleInstance v = ref _vehicles[vehicleIndex];
        double alpha = v.StepPeriodSubTicks > 0
            ? DeterministicMath.Clamp(
                ((_subTickCounter - v.LastStepSubTick) + subTickFraction) / v.StepPeriodSubTicks,
                0.0,
                1.0)
            : 1.0;

        if (alpha >= 1.0)
        {
            worldPos = v.WorldPosition;
            yawRad = v.YawRad;
            pitchRad = v.PitchRad;
            rollRad = v.RollRad;
            return;
        }

        if (alpha <= 0.0)
        {
            worldPos = v.PrevWorldPosition;
            yawRad = v.PrevYawRad;
            pitchRad = v.PrevPitchRad;
            rollRad = v.PrevRollRad;
            return;
        }

        worldPos = new Vec3(
            v.PrevWorldPosition.X + (v.WorldPosition.X - v.PrevWorldPosition.X) * alpha,
            v.PrevWorldPosition.Y + (v.WorldPosition.Y - v.PrevWorldPosition.Y) * alpha,
            v.PrevWorldPosition.Z + (v.WorldPosition.Z - v.PrevWorldPosition.Z) * alpha);
        yawRad = LerpAngle(v.PrevYawRad, v.YawRad, alpha);
        pitchRad = LerpAngle(v.PrevPitchRad, v.PitchRad, alpha);
        rollRad = LerpAngle(v.PrevRollRad, v.RollRad, alpha);
    }

    private static void SnapshotPreviousPose(ref GroundVehicleInstance v)
    {
        v.PrevWorldPosition = v.WorldPosition;
        v.PrevYawRad = v.YawRad;
        v.PrevPitchRad = v.PitchRad;
        v.PrevRollRad = v.RollRad;
    }

    private void FinalizeStepPose(ref GroundVehicleInstance v, int periodSubTicks)
    {
        if (!v.HasStepped)
        {
            v.HasStepped = true;
            // Spawn initializes against FlatGround (Z = 0); snap initial vertical/attitude jump onto real terrain.
            if (DeterministicMath.Abs(v.WorldPosition.Z - v.PrevWorldPosition.Z) > 1.0)
            {
                v.PrevWorldPosition = new Vec3(v.PrevWorldPosition.X, v.PrevWorldPosition.Y, v.WorldPosition.Z);
                v.PrevPitchRad = v.PitchRad;
                v.PrevRollRad = v.RollRad;
            }
        }

        v.LastStepSubTick = _subTickCounter;
        v.StepPeriodSubTicks = periodSubTicks;
    }

    private static double LerpAngle(double fromRad, double toRad, double alpha) =>
        WrapAngle(fromRad + WrapAngle(toRad - fromRad) * alpha);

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

            bool isTank = arch.Category is VehicleCategory.LightTank
                or VehicleCategory.MediumTank
                or VehicleCategory.HeavyTank;
            if (isTank && hKind == VehicleHazardEventKind.AmmoCookoff && !v.Tumble.TurretPopped)
            {
                AnalyticTumbleSolver.LaunchTurret(
                    ref v.Tumble,
                    DeterministicMath.Cos(v.YawRad),
                    DeterministicMath.Sin(v.YawRad),
                    arch.Hazard.EquivalentTntKg > 0.0 ? arch.Hazard.EquivalentTntKg : 120.0,
                    v.Seed ^ 0xA5A5_5A5A_1234_5678UL);
            }

            if (arch.Hazard.EquivalentTntKg > 0.0 && hKind is VehicleHazardEventKind.FuelBleve or VehicleHazardEventKind.AmmoCookoff)
            {
                AnalyticTumbleSolver.ApplyBlastImpulse(
                    ref v.Tumble,
                    v.EastM,
                    v.NorthM,
                    v.YawRad,
                    v.EastM,
                    v.NorthM,
                    arch.Hazard.EquivalentTntKg * 0.45,
                    arch.MassKg,
                    arch.IsArmored,
                    isTank,
                    lethalOrCookoff: true,
                    v.Seed ^ 0x517C_C1B7_2722_0A95UL);
            }
        }

        if (v.Tumble.Active)
        {
            if (v.Tumble.NeedsStep)
            {
                StepVehicleTumble(ref v, dt, ground, water);
                return;
            }

            // Permanently flipped vehicles cannot drive away on their roof/side.
            if (DeterministicMath.Abs(v.Tumble.RollOffsetRad) >= 0.5 && v.Damage.Stage < VehicleDamageStage.Immobilized)
            {
                v.Damage.Stage = VehicleDamageStage.Immobilized;
            }

            if (v.IsParked || !v.Damage.CanMove || DeterministicMath.Abs(v.Tumble.RollOffsetRad) >= 0.5)
            {
                v.SpeedMs = 0.0;
                v.YawRateRadS = 0.0;
                return;
            }
        }

        if (v.IsParked || v.RouteIndex < 0 || v.RouteIndex >= _routeCount)
        {
            v.SpeedMs = 0.0;
            v.YawRateRadS = 0.0;
            return;
        }

        if (v.DwellRemainingSec > 0.0)
        {
            v.SpeedMs = 0.0;
            v.YawRateRadS = 0.0;
            v.DwellRemainingSec = DeterministicMath.Max(0.0, v.DwellRemainingSec - dt);
            if (v.DwellRemainingSec <= 0.0 && _routes[v.RouteIndex].LoopShuttle)
            {
                ResetVehicleToRouteStart(ref v, ground, water);
            }
            return;
        }

        if (!v.Damage.CanMove)
        {
            double brakeDecel = DeterministicMath.Max(6.5, arch.MaxBrakeDecelMs2);
            v.SpeedMs = DeterministicMath.Max(0.0, v.SpeedMs - brakeDecel * dt);
            v.YawRateRadS = 0.0;
            double coastFwdE = DeterministicMath.Cos(v.YawRad);
            double coastFwdN = DeterministicMath.Sin(v.YawRad);
            v.EastM += coastFwdE * v.SpeedMs * dt;
            v.NorthM += coastFwdN * v.SpeedMs * dt;
            ProjectOntoRoadAndAdvanceEdge(ref v, segmentedDamage);
            UpdatePose(ref v, ground, water);
            return;
        }

        RoadRouteHandle route = _routes[v.RouteIndex];
        int routeEnd = route.FirstSpan + route.SpanCount;
        RoadEdgeSpan curEdge = _edges[v.EdgeIndex];
        double edgeLen = curEdge.LengthM;
        double desiredSpeed = DeterministicMath.Min(v.TargetSpeedMs, curEdge.SpeedLimitMs);
        double wheelbase = DeterministicMath.Clamp(arch.LengthM * 0.60, 2.2, 5.2);
        bool isTracked = arch.Category is VehicleCategory.LightTank
            or VehicleCategory.MediumTank
            or VehicleCategory.HeavyTank
            or VehicleCategory.Spaa;
        bool offRoad = DeterministicMath.Abs(v.LateralOffsetM) > 3.5;
        double latGripG = offRoad ? OffRoadLateralGripG : RoadLateralGripG;
        double maxLatAccel = latGripG * GravityMs2;

        // Pure-pursuit target point in world ENU.
        double targetE;
        double targetN;
        if (v.AlertState == VehicleAlertState.UnderAttackHalted)
        {
            desiredSpeed = 0.0;
            targetE = v.EastM + DeterministicMath.Cos(v.YawRad) * 10.0;
            targetN = v.NorthM + DeterministicMath.Sin(v.YawRad) * 10.0;
        }
        else if (v.AlertState == VehicleAlertState.UnderAttackScattering)
        {
            if (!v.ScatterTargetSet)
            {
                v.TargetScatterRouteM = ScatterRouteM(in v, DeterministicMath.Abs(v.TargetLateralOffsetM));
                v.ScatterTargetSet = true;
            }

            ComputeRoutePoint(v.RouteIndex, v.TargetScatterRouteM, v.TargetLateralOffsetM, out targetE, out targetN);
            double remE = targetE - v.EastM;
            double remN = targetN - v.NorthM;
            double remDist = DeterministicMath.Sqrt(remE * remE + remN * remN);
            if (remDist < 2.0)
            {
                desiredSpeed = 0.0;
            }
            else
            {
                double scatterCap = offRoad ? 9.5 : 10.5;
                if (remDist < 6.0)
                {
                    scatterCap = DeterministicMath.Min(scatterCap, remDist * 1.4);
                }

                desiredSpeed = DeterministicMath.Min(DeterministicMath.Max(desiredSpeed, scatterCap), scatterCap);
            }
        }
        else
        {
            double lookAhead = DeterministicMath.Clamp(6.0 + v.SpeedMs * 0.7, 6.0, 18.0);
            double laneOff = ResolveLaneOffsetM(in v, in curEdge);
            ComputeRoutePoint(v.RouteIndex, _routeStartM[v.EdgeIndex] + v.ArcS + lookAhead, laneOff, out targetE, out targetN);
        }

        // Check ADR-0023 collapsed bridge on current or next edge.
        double distToEdgeEnd = DeterministicMath.Max(0.0, edgeLen - v.ArcS);
        int nextEdgeIdx = v.EdgeIndex + 1;
        if (segmentedDamage is not null && nextEdgeIdx < routeEnd)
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
                    v.YawRateRadS = 0.0;
                    UpdatePose(ref v, ground, water);
                    return;
                }
            }
        }

        // Deterministic convoy spacing relative to leader.
        if (v.LeaderIndex >= 0 && v.LeaderIndex < _vehicleCount)
        {
            ref readonly GroundVehicleInstance leader = ref _vehicles[v.LeaderIndex];
            double gap = _routeStartM[leader.EdgeIndex] + leader.ArcS - _routeStartM[v.EdgeIndex] - v.ArcS;
            if (gap < v.DesiredSpacingM * 0.65)
            {
                desiredSpeed = 0.0;
            }
            else if (gap < v.DesiredSpacingM)
            {
                desiredSpeed = DeterministicMath.Min(desiredSpeed, leader.SpeedMs * 0.85);
            }
        }

        // Pure-pursuit Ackermann front-wheel steering angle with rate limiting.
        double dTE = targetE - v.EastM;
        double dTN = targetN - v.NorthM;
        double lookDist = DeterministicMath.Sqrt(dTE * dTE + dTN * dTN);
        double alpha = lookDist > 0.5 ? WrapAngle(DeterministicMath.Atan2(dTN, dTE) - v.YawRad) : 0.0;
        double desiredSteer = 0.0;
        if (v.AlertState != VehicleAlertState.UnderAttackHalted && desiredSpeed > 0.05)
        {
            desiredSteer = DeterministicMath.Clamp(
                DeterministicMath.Atan2(2.0 * wheelbase * DeterministicMath.Sin(alpha), DeterministicMath.Max(lookDist, 2.5)),
                -MaxWheelSteerRad,
                MaxWheelSteerRad);
        }

        double maxSteerStep = MaxSteerRateRadS * dt;
        v.SteerAngleRad += DeterministicMath.Clamp(desiredSteer - v.SteerAngleRad, -maxSteerStep, maxSteerStep);

        // Cornering speed governance based on active front-wheel steer lock.
        double tanSteerAbs = DeterministicMath.Abs(DeterministicMath.Sin(v.SteerAngleRad) / DeterministicMath.Max(0.2, DeterministicMath.Cos(v.SteerAngleRad)));
        if (tanSteerAbs > 0.03 && !isTracked)
        {
            double turnRadius = wheelbase / tanSteerAbs;
            double maxCornerSpeed = DeterministicMath.Sqrt(maxLatAccel * turnRadius);
            if (v.AlertState == VehicleAlertState.UnderAttackScattering)
            {
                maxCornerSpeed = DeterministicMath.Max(maxCornerSpeed, 5.5);
            }

            desiredSpeed = DeterministicMath.Min(desiredSpeed, maxCornerSpeed);
        }

        // Longitudinal traction, rolling resistance, grade force, and grip-limited braking.
        double cRr = offRoad ? OffRoadRollingResistance : RoadRollingResistance;
        double gradeAccel = -GravityMs2 * DeterministicMath.Sin(v.PitchRad);
        double rollDragAccel = cRr * GravityMs2;
        if (v.SpeedMs < desiredSpeed)
        {
            double availAccel = DeterministicMath.Max(0.4, arch.MaxAccelMs2 + gradeAccel - rollDragAccel);
            v.SpeedMs = DeterministicMath.Min(desiredSpeed, v.SpeedMs + availAccel * dt);
        }
        else if (v.SpeedMs > desiredSpeed)
        {
            double maxBrake = DeterministicMath.Min(arch.MaxBrakeDecelMs2, maxLatAccel + 2.5) + rollDragAccel - gradeAccel;
            double decel = DeterministicMath.Max(2.5, maxBrake);
            v.SpeedMs = DeterministicMath.Max(desiredSpeed, v.SpeedMs - decel * dt);
        }

        if (v.SpeedMs < 0.0)
        {
            v.SpeedMs = 0.0;
        }

        // Non-holonomic heading & position integration: motion strictly follows wheel direction.
        double yawRate;
        if (v.AlertState == VehicleAlertState.UnderAttackHalted)
        {
            yawRate = 0.0;
        }
        else if (isTracked)
        {
            yawRate = v.SpeedMs > 0.05 ? DeterministicMath.Clamp(alpha * 1.4, -0.65, 0.65) : 0.0;
        }
        else
        {
            double tanSteer = DeterministicMath.Sin(v.SteerAngleRad) / DeterministicMath.Max(0.2, DeterministicMath.Cos(v.SteerAngleRad));
            double rawYawRate = (v.SpeedMs / wheelbase) * tanSteer;
            double maxYawRate = maxLatAccel / DeterministicMath.Max(v.SpeedMs, 1.5);
            yawRate = DeterministicMath.Clamp(rawYawRate, -maxYawRate, maxYawRate);
        }

        v.YawRateRadS = yawRate;
        v.YawRad = WrapAngle(v.YawRad + yawRate * dt);

        double fwdE = DeterministicMath.Cos(v.YawRad);
        double fwdN = DeterministicMath.Sin(v.YawRad);
        v.EastM += fwdE * v.SpeedMs * dt;
        v.NorthM += fwdN * v.SpeedMs * dt;

        ProjectOntoRoadAndAdvanceEdge(ref v, segmentedDamage);
        UpdatePose(ref v, ground, water);
    }

    private void ProjectOntoRoadAndAdvanceEdge(ref GroundVehicleInstance v, ISegmentedDamageReader? segmentedDamage)
    {
        RoadRouteHandle route = _routes[v.RouteIndex];
        int routeEnd = route.FirstSpan + route.SpanCount;
        RoadEdgeSpan e = _edges[v.EdgeIndex];
        double len = e.LengthM;
        double dx = len > 1e-6 ? (e.EndEastM - e.StartEastM) / len : 1.0;
        double dy = len > 1e-6 ? (e.EndNorthM - e.StartNorthM) / len : 0.0;
        double rightE = dy;
        double rightN = -dx;

        double relE = v.EastM - e.StartEastM;
        double relN = v.NorthM - e.StartNorthM;
        double arc = relE * dx + relN * dy;
        v.LateralOffsetM = relE * rightE + relN * rightN;

        while (arc > len && v.EdgeIndex + 1 < routeEnd)
        {
            int cand = v.EdgeIndex + 1;
            if (segmentedDamage is not null && _edges[cand].BridgeStructureId != 0
                && segmentedDamage.TryGetSegmentedState(_edges[cand].BridgeStructureId, out SegmentedStructureSnapshot bs)
                && bs.HasAnyCollapsedSection)
            {
                arc = len;
                v.SpeedMs = 0.0;
                break;
            }

            v.EdgeIndex = cand;
            e = _edges[v.EdgeIndex];
            len = e.LengthM;
            dx = len > 1e-6 ? (e.EndEastM - e.StartEastM) / len : 1.0;
            dy = len > 1e-6 ? (e.EndNorthM - e.StartNorthM) / len : 0.0;
            rightE = dy;
            rightN = -dx;
            relE = v.EastM - e.StartEastM;
            relN = v.NorthM - e.StartNorthM;
            arc = relE * dx + relN * dy;
            v.LateralOffsetM = relE * rightE + relN * rightN;
        }

        if (arc > len && v.EdgeIndex + 1 >= routeEnd)
        {
            arc = len;
            v.SpeedMs = 0.0;
            v.EastM = e.EndEastM + rightE * v.LateralOffsetM;
            v.NorthM = e.EndNorthM + rightN * v.LateralOffsetM;
            if (v.DwellDurationSec > 0.0)
            {
                v.DwellRemainingSec = v.DwellDurationSec;
            }
        }
        else if (arc < 0.0)
        {
            arc = 0.0;
        }

        v.ArcS = arc;
    }

    private void UpdatePose(ref GroundVehicleInstance v, IGroundSurface ground, IWaterSurfaceProvider? water)
    {
        RoadRouteHandle route = _routes[v.RouteIndex];
        int routeFirst = route.FirstSpan;
        int routeEnd = routeFirst + route.SpanCount;
        RoadEdgeSpan e = _edges[v.EdgeIndex];
        double len = e.LengthM;
        double fwdE = DeterministicMath.Cos(v.YawRad);
        double fwdN = DeterministicMath.Sin(v.YawRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double east = v.EastM;
        double north = v.NorthM;
        var terrain = new DrawnTerrain();
        double h = SurfaceHeightAt(east, north, v.EdgeIndex, routeFirst, routeEnd, len, ground, water, ref terrain);
        double hF = SurfaceHeightAt(east + fwdE * 1.5, north + fwdN * 1.5, v.EdgeIndex, routeFirst, routeEnd, len, ground, water, ref terrain);
        double hR = SurfaceHeightAt(east - fwdE * 1.5, north - fwdN * 1.5, v.EdgeIndex, routeFirst, routeEnd, len, ground, water, ref terrain);
        double hLeft = SurfaceHeightAt(east - rightE * 1.0, north - rightN * 1.0, v.EdgeIndex, routeFirst, routeEnd, len, ground, water, ref terrain);
        double hRight = SurfaceHeightAt(east + rightE * 1.0, north + rightN * 1.0, v.EdgeIndex, routeFirst, routeEnd, len, ground, water, ref terrain);

        v.PitchRad = DeterministicMath.Atan2(hF - hR, 3.0);
        double terrainRoll = DeterministicMath.Atan2(hLeft - hRight, 2.0);
        double bodyRoll = DeterministicMath.Clamp(v.SpeedMs * v.YawRateRadS * 0.016, -0.10, 0.10);
        v.RollRad = terrainRoll + bodyRoll;
        v.WorldPosition = new Vec3(east, north, h);
    }

    private double ScatterRouteM(in GroundVehicleInstance v, double offset)
    {
        double len = (uint)v.RouteIndex < (uint)_routeCount ? _routes[v.RouteIndex].TotalLengthM : 0.0;
        return DeterministicMath.Clamp(_routeStartM[v.EdgeIndex] + v.ArcS + 14.0 + offset * 0.55,
            0.0, DeterministicMath.Max(0.0, len - 4.0));
    }

    private void ComputeRoutePoint(int routeIndex, double routeM, double lateralOffsetM, out double east, out double north)
    {
        LocateOnRoute(routeIndex, routeM, out int edge, out double arc);
        ComputeRoadPoint(_edges[edge], arc, lateralOffsetM, out east, out north);
    }

    /// <summary>
    /// Height under a wheel. On a span with a surface this is the road as it is drawn, or the drawn
    /// terrain beside it (spec 0070); other spans use the plain ground.
    /// </summary>
    private double SurfaceHeightAt(double east, double north, int edgeIndex, int routeFirst, int routeEnd, double len,
        IGroundSurface ground, IWaterSurfaceProvider? water, ref DrawnTerrain terrain)
    {
        if (!_edges[edgeIndex].HasSurface)
        {
            return SampleDeckOrGround(east, north, _edges[edgeIndex], len, ground, water);
        }

        ProjectOntoEdge(edgeIndex, east, north, out double t, out double left);
        while (t > 1.0 && edgeIndex + 1 < routeEnd && _edges[edgeIndex + 1].HasSurface)
        {
            ProjectOntoEdge(++edgeIndex, east, north, out t, out left);
        }

        while (t < 0.0 && edgeIndex > routeFirst && _edges[edgeIndex - 1].HasSurface)
        {
            ProjectOntoEdge(--edgeIndex, east, north, out t, out left);
        }

        RoadEdgeSpan e = _edges[edgeIndex];
        double half = 0.5 * e.WidthM;
        if (DeterministicMath.Abs(left) > half)
        {
            return terrain.HeightAt(ground, east, north) + DrawnTerrain.MeshLiftM;
        }

        t = DeterministicMath.Clamp(t, 0.0, 1.0);
        return e.StartHeightM + (e.EndHeightM - e.StartHeightM) * t
            + (e.StartBankM + (e.EndBankM - e.StartBankM) * t) * (left / half);
    }

    /// <summary>Position on an edge as a fraction of its length, and the distance left of it.</summary>
    private void ProjectOntoEdge(int index, double east, double north, out double t, out double left)
    {
        ref readonly RoadEdgeSpan e = ref _edges[index];
        double de = e.EndEastM - e.StartEastM, dn = e.EndNorthM - e.StartNorthM;
        double lengthSq = DeterministicMath.Max(de * de + dn * dn, 1e-9);
        double re = east - e.StartEastM, rn = north - e.StartNorthM;
        t = (re * de + rn * dn) / lengthSq;
        left = (rn * de - re * dn) / DeterministicMath.Sqrt(lengthSq);
    }

    private static double ResolveLaneOffsetM(in GroundVehicleInstance v, in RoadEdgeSpan edge)
    {
        if (v.LaneOffsetM == 0.0)
        {
            return 0.0;
        }

        if (!edge.HasSurface)
        {
            return v.LaneOffsetM;
        }

        double maxLane = DeterministicMath.Max(0.0, 0.5 * edge.WidthM - 0.85);
        return DeterministicMath.Clamp(v.LaneOffsetM, -maxLane, maxLane);
    }

    private static void ComputeRoadPoint(in RoadEdgeSpan e, double arcS, double lateralOffsetM, out double east, out double north)
    {
        double len = e.LengthM;
        double clampedArc = DeterministicMath.Clamp(arcS, 0.0, len);
        double t = len > 1e-6 ? clampedArc / len : 0.0;
        double dx = len > 1e-6 ? (e.EndEastM - e.StartEastM) / len : 1.0;
        double dy = len > 1e-6 ? (e.EndNorthM - e.StartNorthM) / len : 0.0;
        double rightE = dy;
        double rightN = -dx;
        east = e.StartEastM + (e.EndEastM - e.StartEastM) * t + rightE * lateralOffsetM;
        north = e.StartNorthM + (e.EndNorthM - e.StartNorthM) * t + rightN * lateralOffsetM;
    }

    private static double WrapAngle(double rad)
    {
        double twoPi = DeterministicMath.Pi * 2.0;
        while (rad > DeterministicMath.Pi) rad -= twoPi;
        while (rad < -DeterministicMath.Pi) rad += twoPi;
        return rad;
    }

    private static double SampleDeckOrGround(
        double east,
        double north,
        in RoadEdgeSpan edge,
        double len,
        IGroundSurface ground,
        IWaterSurfaceProvider? water)
    {
        if (edge.BridgeStructureId == 0 || len <= 1e-6)
        {
            return ground.HeightAt(east, north);
        }

        const int bridgeSamples = 9;
        const double roadLiftM = 0.52;
        Span<double> sampleE = stackalloc double[bridgeSamples];
        Span<double> sampleN = stackalloc double[bridgeSamples];
        Span<double> sampleAlong = stackalloc double[bridgeSamples];
        double de = edge.EndEastM - edge.StartEastM;
        double dn = edge.EndNorthM - edge.StartNorthM;
        for (int i = 0; i < bridgeSamples; i++)
        {
            double frac = (double)i / (bridgeSamples - 1);
            sampleE[i] = edge.StartEastM + de * frac;
            sampleN[i] = edge.StartNorthM + dn * frac;
            sampleAlong[i] = len * frac;
        }

        double lenSq = DeterministicMath.Max(de * de + dn * dn, 1e-9);
        double t = DeterministicMath.Clamp(((east - edge.StartEastM) * de + (north - edge.StartNorthM) * dn) / lenSq, 0.0, 1.0);
        double thicknessM = len >= 120.0 ? 1.7 : 0.9;
        return BridgeGeometry.SampleBridgeDeckTopElevation(
            t,
            east,
            north,
            len,
            roadLiftM,
            thicknessM,
            isRail: false,
            sampleE,
            sampleN,
            sampleAlong,
            ground,
            water);
    }

    private void StepVehicleTumble(ref GroundVehicleInstance v, double dt, IGroundSurface ground, IWaterSurfaceProvider? water)
    {
        const double delta = 1.5;
        double hE = SampleTumbleSurfaceHeight(in v, v.EastM + delta, v.NorthM, ground, water);
        double hW = SampleTumbleSurfaceHeight(in v, v.EastM - delta, v.NorthM, ground, water);
        double hN = SampleTumbleSurfaceHeight(in v, v.EastM, v.NorthM + delta, ground, water);
        double hS = SampleTumbleSurfaceHeight(in v, v.EastM, v.NorthM - delta, ground, water);
        double slopeE = (hE - hW) / (2.0 * delta);
        double slopeN = (hN - hS) / (2.0 * delta);

        AnalyticTumbleSolver.Step(ref v.Tumble, dt, ref v.EastM, ref v.NorthM, ref v.YawRad, slopeE, slopeN);

        double fwdE = DeterministicMath.Cos(v.YawRad);
        double fwdN = DeterministicMath.Sin(v.YawRad);
        double rightE = fwdN;
        double rightN = -fwdE;
        double h = SampleTumbleSurfaceHeight(in v, v.EastM, v.NorthM, ground, water);
        double hF = SampleTumbleSurfaceHeight(in v, v.EastM + fwdE * 1.5, v.NorthM + fwdN * 1.5, ground, water);
        double hR = SampleTumbleSurfaceHeight(in v, v.EastM - fwdE * 1.5, v.NorthM - fwdN * 1.5, ground, water);
        double hL = SampleTumbleSurfaceHeight(in v, v.EastM - rightE * 1.0, v.NorthM - rightN * 1.0, ground, water);
        double hRt = SampleTumbleSurfaceHeight(in v, v.EastM + rightE * 1.0, v.NorthM + rightN * 1.0, ground, water);

        double terrainPitch = DeterministicMath.Atan2(hF - hR, 3.0);
        double terrainRoll = DeterministicMath.Atan2(hL - hRt, 2.0);
        v.PitchRad = terrainPitch + v.Tumble.PitchOffsetRad;
        v.RollRad = terrainRoll + v.Tumble.RollOffsetRad;
        v.WorldPosition = new Vec3(v.EastM, v.NorthM, h + v.Tumble.HeightOffsetM);
        v.SpeedMs = DeterministicMath.Sqrt(v.Tumble.VelEastMs * v.Tumble.VelEastMs + v.Tumble.VelNorthMs * v.Tumble.VelNorthMs);
        v.YawRateRadS = v.Tumble.YawRateRadS;
    }

    private double SampleTumbleSurfaceHeight(
        in GroundVehicleInstance v,
        double east,
        double north,
        IGroundSurface ground,
        IWaterSurfaceProvider? water)
    {
        var terrain = new DrawnTerrain();
        if (!v.IsParked && (uint)v.RouteIndex < (uint)_routeCount && (uint)v.EdgeIndex < (uint)_edgeCount)
        {
            RoadRouteHandle route = _routes[v.RouteIndex];
            int routeFirst = route.FirstSpan;
            int routeEnd = routeFirst + route.SpanCount;
            double len = _edges[v.EdgeIndex].LengthM;
            return SurfaceHeightAt(east, north, v.EdgeIndex, routeFirst, routeEnd, len, ground, water, ref terrain);
        }

        return terrain.HeightAt(ground, east, north) + DrawnTerrain.MeshLiftM;
    }

    public static Quat BuildOrientation(double yawRad, double pitchRad, double rollRad) =>
        Quat.FromAxisAngle(Vec3.UnitZ, yawRad)
        * Quat.FromAxisAngle(Vec3.UnitY, -pitchRad)
        * Quat.FromAxisAngle(Vec3.UnitX, rollRad);
}
