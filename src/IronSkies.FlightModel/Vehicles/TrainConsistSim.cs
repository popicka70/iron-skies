using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Live runtime state of one coupled or derailed railcar in a consist.</summary>
public struct RailCarInstance
{
    public int ArchetypeIndex;
    public double CenterOffsetBehindLeadM;
    public double FrontBogieEastM;
    public double FrontBogieNorthM;
    public double RearBogieEastM;
    public double RearBogieNorthM;
    public Vec3 WorldPosition;
    public double YawRad;
    public double PitchRad;
    public double RollRad;
    public Vec3 PrevWorldPosition;
    public double PrevYawRad;
    public double PrevPitchRad;
    public double PrevRollRad;
    public bool InTunnel;
    public bool Detached;
    public bool Derailed;
    public VehicleDamageState Damage;
    public DerailedCarState DerailState;
}

/// <summary>One articulated railway consist (<c>1..24</c> cars) riding <see cref="RailNetworkGraph"/>.</summary>
public sealed class TrainConsist
{
    public const int MaxCars = 24;

    public uint ConsistId;
    public ulong ActorId;
    public int CarCount;
    public int[] RouteEdgeIndices = Array.Empty<int>();
    public bool[] RouteEdgeForward = Array.Empty<bool>();
    public double TotalRouteLengthM;
    public double LeadDistanceAlongRouteM;
    public double SpeedMs;
    public double TargetSpeedMs;
    public double Throttle;           // [0, 1]
    public double AirBrakeApplication; // [0, 1]
    public double BoilerPressureRatio = 1.0;
    public double ChuffPhaseRad;
    public double ActiveCombatTimerS;
    public double DwellRemainingSec;
    public double DwellDurationSec;
    public bool EmergencyBraking;
    public bool HasDerailed;
    public bool IsParked;
    public bool LoopShuttle;
    public int SplitCarIndex = -1;
    public ulong Seed;
    public int LastStepSubTick;
    public int StepPeriodSubTicks;
    public readonly RailCarInstance[] Cars = new RailCarInstance[MaxCars];

    internal IGroundSurface? PosesGroundRef;
    internal double PosesLeadDistanceM = double.NaN;
    public double BoundsMinX;
    public double BoundsMaxX;
    public double BoundsMinY;
    public double BoundsMaxY;
    public double BoundsMaxZ;
    public bool BoundsValid;

    public bool IsIdlingAtStation => IsParked || DwellRemainingSec > 0.0;

    public ushort ComputeAliveCarMask()
    {
        ushort mask = 0;
        int limit = CarCount < 16 ? CarCount : 16;
        for (int i = 0; i < limit; i++)
        {
            if (Cars[i].Damage.Stage != VehicleDamageStage.Wrecked && !Cars[i].Derailed)
            {
                mask |= (ushort)(1 << i);
            }
        }

        return mask;
    }

    public ushort ComputeDamageSummary()
    {
        int damaged = 0;
        int burning = 0;
        int wrecked = 0;
        for (int i = 0; i < CarCount; i++)
        {
            VehicleDamageStage st = Cars[i].Damage.Stage;
            if (st == VehicleDamageStage.Wrecked || Cars[i].Derailed) wrecked++;
            else if (st == VehicleDamageStage.Burning) burning++;
            else if (st == VehicleDamageStage.Immobilized) damaged++;
        }

        return (ushort)(((wrecked & 0x1F) << 10) | ((burning & 0x1F) << 5) | (damaged & 0x1F));
    }

    public int PackCarDamageMask2Bit(Span<byte> maskOut)
    {
        int bytesNeeded = (CarCount + 3) / 4;
        maskOut[..bytesNeeded].Clear();
        for (int i = 0; i < CarCount; i++)
        {
            int byteIdx = i >> 2;
            int shift = (i & 3) * 2;
            maskOut[byteIdx] |= (byte)(((byte)Cars[i].Damage.Stage & 0b11) << shift);
        }

        return bytesNeeded;
    }
}

/// <summary>
/// Engine-free deterministic articulated train simulator with dual-bogie curve seating,
/// tractive effort / grade / air-brake longitudinal physics (400–900 m stopping distance),
/// boiler rupture steam jets, sympathetic cargo cook-offs, coupler splits, and analytic
/// derailments (Spec 0063, ADR-0033). Zero allocations per tick.
/// </summary>
public sealed class TrainConsistSim
{
    public const double EmergencyAlertDistanceM = 600.0;
    public const double GravityMs2 = 9.80665;
    public const int MaxEvents = 64;
    public const int NominalSubTicks = 24;
    public const int CombatSubTicks = 8;
    public const double SimStepDt = 1.0 / 240.0;

    private readonly GroundVehicleCatalog _catalog;
    private readonly RailNetworkGraph _graph;
    private readonly TrainConsist[] _consists;
    private readonly System.Collections.Generic.Dictionary<ulong, int> _indexById;
    private readonly VehicleHazardEvent[] _hazardEvents = new VehicleHazardEvent[MaxEvents];
    private readonly BoilerRuptureEvent[] _boilerEvents = new BoilerRuptureEvent[MaxEvents];
    private int _consistCount;
    private int _hazardEventCount;
    private int _boilerEventCount;
    private int _subTickCounter;

    public TrainConsistSim(GroundVehicleCatalog catalog, RailNetworkGraph graph, int maxConsists = 32)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(graph);
        _catalog = catalog;
        _graph = graph;
        _consists = new TrainConsist[maxConsists];
        _indexById = new System.Collections.Generic.Dictionary<ulong, int>(maxConsists * 2);
    }

    public int Count => _consistCount;
    public TrainConsist GetConsist(int index) => _consists[index];

    public void SetConsistParked(int index, bool parked)
    {
        if ((uint)index >= (uint)_consistCount)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        TrainConsist consist = _consists[index];
        consist.IsParked = parked;
        if (parked && !consist.HasDerailed)
        {
            consist.SpeedMs = 0.0;
            consist.Throttle = 0.0;
            consist.AirBrakeApplication = 1.0;
        }
        else if (!parked && !consist.HasDerailed && !consist.EmergencyBraking)
        {
            consist.AirBrakeApplication = 0.0;
            consist.Throttle = consist.TargetSpeedMs > 0.1 ? 0.65 : 0.0;
        }
    }

    public void SetConsistLoopShuttle(int index, bool loopShuttle)
    {
        if ((uint)index >= (uint)_consistCount)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        _consists[index].LoopShuttle = loopShuttle;
    }

    public void SetConsistDwell(int index, double dwellDurationSec, double dwellRemainingSec = 0.0)
    {
        if ((uint)index >= (uint)_consistCount) throw new ArgumentOutOfRangeException(nameof(index));
        TrainConsist c = _consists[index];
        c.DwellDurationSec = DeterministicMath.Max(0.0, dwellDurationSec);
        c.DwellRemainingSec = DeterministicMath.Max(0.0, dwellRemainingSec);
        if (c.DwellRemainingSec > 0.0 && !c.HasDerailed)
        {
            c.SpeedMs = 0.0;
            c.Throttle = 0.0;
            c.AirBrakeApplication = 1.0;
        }
    }

    public int FindConsistIndex(ulong entityId)
    {
        if (_indexById.TryGetValue(entityId, out int cached)
            && (uint)cached < (uint)_consistCount
            && (_consists[cached].ActorId == entityId || _consists[cached].ConsistId == entityId))
        {
            return cached;
        }

        for (int i = 0; i < _consistCount; i++)
        {
            if (_consists[i].ActorId == entityId || _consists[i].ConsistId == entityId)
            {
                _indexById[entityId] = i;
                return i;
            }
        }
        return -1;
    }

    public void SetConsistActorId(int index, ulong actorId)
    {
        if ((uint)index >= (uint)_consistCount)
        {
            return;
        }

        ulong oldActor = _consists[index].ActorId;
        if (oldActor != actorId && oldActor != _consists[index].ConsistId)
        {
            _indexById.Remove(oldActor);
        }

        _consists[index].ActorId = actorId;
        _indexById[actorId] = index;
    }

    public bool RemoveConsist(ulong entityId)
    {
        int idx = FindConsistIndex(entityId);
        if (idx < 0) return false;
        RemoveConsist(idx);
        return true;
    }

    /// <summary>Restores surviving car mask when re-promoting a previously damaged consist.</summary>
    public void ApplyAliveCarMask(int consistIndex, ushort aliveMask)
    {
        if ((uint)consistIndex >= (uint)_consistCount || aliveMask == 0xFFFF) return;
        TrainConsist consist = _consists[consistIndex];
        int limit = consist.CarCount < 16 ? consist.CarCount : 16;
        for (int i = 0; i < limit; i++)
        {
            if ((aliveMask & (1 << i)) == 0)
            {
                consist.Cars[i].Damage.Stage = VehicleDamageStage.Wrecked;
                consist.Cars[i].Damage.StructuralHp = 0.0;
                consist.Cars[i].Damage.EngineHp = 0.0;
            }
        }
    }

    public void RemoveConsist(int index)
    {
        if ((uint)index >= (uint)_consistCount)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        _indexById.Remove(_consists[index].ActorId);
        _indexById.Remove(_consists[index].ConsistId);

        int last = --_consistCount;
        for (int i = index; i < last; i++)
        {
            _consists[i] = _consists[i + 1];
            _indexById[_consists[i].ActorId] = i;
            _indexById[_consists[i].ConsistId] = i;
        }

        _consists[last] = null!;
    }

    public void Clear()
    {
        for (int i = 0; i < _consistCount; i++)
        {
            _consists[i] = null!;
        }

        _indexById.Clear();
        _consistCount = 0;
        _hazardEventCount = 0;
        _boilerEventCount = 0;
        _subTickCounter = 0;
    }

    public int SpawnConsist(
        uint consistId,
        ReadOnlySpan<int> routeEdgeIndices,
        ReadOnlySpan<string> carArchetypeIds,
        double leadDistanceAlongRouteM,
        double initialSpeedMs,
        IGroundSurface ground,
        IWaterSurfaceProvider? water = null,
        ulong seed = 1)
    {
        if (_consistCount >= _consists.Length)
        {
            throw new InvalidOperationException("TrainConsistSim capacity exhausted.");
        }

        if (carArchetypeIds.Length is < 1 or > TrainConsist.MaxCars)
        {
            throw new ArgumentOutOfRangeException(nameof(carArchetypeIds), "Consist must have 1..24 cars.");
        }

        if (routeEdgeIndices.Length < 1)
        {
            throw new ArgumentException("Route must contain at least one edge.", nameof(routeEdgeIndices));
        }

        var edgeArr = routeEdgeIndices.ToArray();
        var fwdArr = new bool[edgeArr.Length];
        double totalLen = 0.0;
        int prevEndNode = -1;
        for (int i = 0; i < edgeArr.Length; i++)
        {
            ref readonly RailEdge edge = ref _graph.GetEdge(edgeArr[i]);
            if (i == 0)
            {
                if (edgeArr.Length > 1)
                {
                    ref readonly RailEdge next = ref _graph.GetEdge(edgeArr[1]);
                    bool endShares = edge.EndNodeIndex == next.StartNodeIndex || edge.EndNodeIndex == next.EndNodeIndex;
                    fwdArr[0] = endShares;
                }
                else
                {
                    fwdArr[0] = true;
                }
            }
            else
            {
                fwdArr[i] = (int)edge.StartNodeIndex == prevEndNode;
            }

            prevEndNode = fwdArr[i] ? (int)edge.EndNodeIndex : (int)edge.StartNodeIndex;
            totalLen += edge.LengthM;
        }

        var consist = new TrainConsist
        {
            ConsistId = consistId,
            ActorId = consistId,
            CarCount = carArchetypeIds.Length,
            RouteEdgeIndices = edgeArr,
            RouteEdgeForward = fwdArr,
            TotalRouteLengthM = totalLen,
            LeadDistanceAlongRouteM = DeterministicMath.Clamp(leadDistanceAlongRouteM, 0.0, totalLen),
            SpeedMs = initialSpeedMs,
            TargetSpeedMs = initialSpeedMs,
            Throttle = initialSpeedMs > 0.1 ? 0.65 : 0.0,
            Seed = seed == 0 ? (ulong)(consistId + 1) * 0x9E3779B97F4A7C15UL : seed,
        };

        double offset = 0.0;
        for (int i = 0; i < carArchetypeIds.Length; i++)
        {
            if (!_catalog.TryGetIndex(carArchetypeIds[i], out int archIdx))
            {
                throw new ArgumentException($"Unknown rail archetype '{carArchetypeIds[i]}'.");
            }

            VehicleArchetype arch = _catalog.GetAt(archIdx);
            if (i > 0)
            {
                VehicleArchetype prevArch = _catalog.GetAt(consist.Cars[i - 1].ArchetypeIndex);
                offset += (prevArch.LengthM * 0.5) + prevArch.CouplerGapM + (arch.LengthM * 0.5);
            }

            consist.Cars[i] = new RailCarInstance
            {
                ArchetypeIndex = archIdx,
                CenterOffsetBehindLeadM = offset,
                Damage = VehicleDamageState.CreateFrom(arch),
            };
        }

        UpdateAllCarPoses(consist, ground, water);
        SnapshotCarPoses(consist);
        consist.LastStepSubTick = _subTickCounter;
        consist.StepPeriodSubTicks = 0;
        int idx = _consistCount++;
        _consists[idx] = consist;
        _indexById[consist.ConsistId] = idx;
        _indexById[consist.ActorId] = idx;
        return idx;
    }

    public bool ApplyProjectileHit(
        int consistIndex,
        int carIndex,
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
        TrainConsist consist = _consists[consistIndex];
        ref RailCarInstance car = ref consist.Cars[carIndex];
        VehicleArchetype arch = _catalog.GetAt(car.ArchetypeIndex);
        Quat q = GroundVehicleSim.BuildOrientation(car.YawRad, car.PitchRad, car.RollRad);
        var rng = new DeterministicRandom(consist.Seed ^ (ulong)(carIndex * 31 + 11));
        result = GroundVehicleDamage.ApplyProjectileHit(
            arch,
            ref car.Damage,
            car.WorldPosition,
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
        consist.Seed = rng.NextUInt64();
        if (result.Hit)
        {
            consist.ActiveCombatTimerS = DeterministicMath.Max(consist.ActiveCombatTimerS, 24.0);
        }

        if (result.BoilerRuptured)
        {
            consist.Throttle = 0.0;
            consist.BoilerPressureRatio = 0.15;
            if (_boilerEventCount < _boilerEvents.Length)
            {
                Vec3 fwd = new(DeterministicMath.Cos(car.YawRad), DeterministicMath.Sin(car.YawRad), 0.0);
                _boilerEvents[_boilerEventCount++] = new BoilerRuptureEvent(consist.ConsistId, carIndex, car.WorldPosition, fwd, 1.0);
            }
        }

        return result.Hit;
    }

    public int ApplyBlast(Vec3 blastPos, double blastRadiusM, double equivalentTntKg, IGroundSurface ground)
    {
        int hits = 0;
        for (int c = 0; c < _consistCount; c++)
        {
            TrainConsist consist = _consists[c];
            var rng = new DeterministicRandom(consist.Seed ^ 0x517CC1B727220A95UL);
            for (int i = 0; i < consist.CarCount; i++)
            {
                ref RailCarInstance car = ref consist.Cars[i];
                VehicleArchetype arch = _catalog.GetAt(car.ArchetypeIndex);
                if (GroundVehicleDamage.ApplyBlastDamage(arch, ref car.Damage, car.WorldPosition, blastPos, blastRadiusM, equivalentTntKg, ref rng))
                {
                    hits++;
                    consist.ActiveCombatTimerS = DeterministicMath.Max(consist.ActiveCombatTimerS, 30.0);
                    if (car.Damage.BoilerRuptured && _boilerEventCount < _boilerEvents.Length)
                    {
                        consist.Throttle = 0.0;
                        Vec3 fwd = new(DeterministicMath.Cos(car.YawRad), DeterministicMath.Sin(car.YawRad), 0.0);
                        _boilerEvents[_boilerEventCount++] = new BoilerRuptureEvent(consist.ConsistId, i, car.WorldPosition, fwd, 1.0);
                    }

                    if (car.Damage.DerailImpulsePending && !car.Derailed)
                    {
                        car.Damage.DerailImpulsePending = false;
                        TriggerSplitAndDerail(
                            consist,
                            i,
                            bridgeCollapse: false,
                            car.Damage.LastBlastImpulse,
                            hasBlastOrigin: true,
                            blastEastM: blastPos.X,
                            blastNorthM: blastPos.Y,
                            ref rng);
                    }
                }
            }

            consist.Seed = rng.NextUInt64();
        }

        return hits;
    }

    public void StepFrom240Hz(
        IGroundSurface ground,
        IWaterSurfaceProvider? water = null,
        RailNetworkState? railState = null,
        ISegmentedDamageReader? segmentedDamage = null)
    {
        _subTickCounter++;
        for (int i = 0; i < _consistCount; i++)
        {
            TrainConsist consist = _consists[i];
            bool inCombat = consist.ActiveCombatTimerS > 0.0 || consist.HasDerailed;
            // Stagger consists across sub-ticks (like GroundVehicleSim) so all trains never spike one tick.
            // Consist 0 stays aligned to _subTickCounter % NominalSubTicks == 0.
            if (inCombat)
            {
                if ((_subTickCounter + i) % CombatSubTicks != 0)
                {
                    continue;
                }

                StepConsist(consist, CombatSubTicks * SimStepDt, ground, water, railState, segmentedDamage);
                consist.LastStepSubTick = _subTickCounter;
                consist.StepPeriodSubTicks = CombatSubTicks;
            }
            else
            {
                if ((_subTickCounter + i) % NominalSubTicks != 0)
                {
                    continue;
                }

                StepConsist(consist, NominalSubTicks * SimStepDt, ground, water, railState, segmentedDamage);
                consist.LastStepSubTick = _subTickCounter;
                consist.StepPeriodSubTicks = NominalSubTicks;
            }
        }
    }

    public void StepFixed(
        double dtSeconds,
        IGroundSurface ground,
        IWaterSurfaceProvider? water = null,
        RailNetworkState? railState = null,
        ISegmentedDamageReader? segmentedDamage = null)
    {
        for (int i = 0; i < _consistCount; i++)
        {
            TrainConsist consist = _consists[i];
            StepConsist(consist, dtSeconds, ground, water, railState, segmentedDamage);
            consist.LastStepSubTick = _subTickCounter;
            consist.StepPeriodSubTicks = 0;
        }
    }

    public void GetInterpolatedCarPose(
        int consistIndex,
        int carIndex,
        double subTickFraction,
        out Vec3 worldPos,
        out double yawRad,
        out double pitchRad,
        out double rollRad)
    {
        TrainConsist consist = _consists[consistIndex];
        ref readonly RailCarInstance car = ref consist.Cars[carIndex];
        double alpha = consist.StepPeriodSubTicks > 0
            ? DeterministicMath.Clamp(
                ((_subTickCounter - consist.LastStepSubTick) + subTickFraction) / consist.StepPeriodSubTicks,
                0.0,
                1.0)
            : 1.0;

        worldPos = new Vec3(
            car.PrevWorldPosition.X + (car.WorldPosition.X - car.PrevWorldPosition.X) * alpha,
            car.PrevWorldPosition.Y + (car.WorldPosition.Y - car.PrevWorldPosition.Y) * alpha,
            car.PrevWorldPosition.Z + (car.WorldPosition.Z - car.PrevWorldPosition.Z) * alpha);
        yawRad = LerpAngleRad(car.PrevYawRad, car.YawRad, alpha);
        pitchRad = LerpAngleRad(car.PrevPitchRad, car.PitchRad, alpha);
        rollRad = LerpAngleRad(car.PrevRollRad, car.RollRad, alpha);
    }

    private static void SnapshotCarPoses(TrainConsist consist)
    {
        for (int i = 0; i < consist.CarCount; i++)
        {
            ref RailCarInstance car = ref consist.Cars[i];
            car.PrevWorldPosition = car.WorldPosition;
            car.PrevYawRad = car.YawRad;
            car.PrevPitchRad = car.PitchRad;
            car.PrevRollRad = car.RollRad;
        }
    }

    private static double LerpAngleRad(double fromRad, double toRad, double alpha)
    {
        double diff = toRad - fromRad;
        while (diff > DeterministicMath.Pi) diff -= DeterministicMath.TwoPi;
        while (diff < -DeterministicMath.Pi) diff += DeterministicMath.TwoPi;
        return fromRad + diff * alpha;
    }

    public void DrainHazardEvents(Span<VehicleHazardEvent> destination, out int count)
    {
        int n = _hazardEventCount < destination.Length ? _hazardEventCount : destination.Length;
        for (int i = 0; i < n; i++) destination[i] = _hazardEvents[i];
        count = n;
        _hazardEventCount = 0;
    }

    public void DrainBoilerRuptureEvents(Span<BoilerRuptureEvent> destination, out int count)
    {
        int n = _boilerEventCount < destination.Length ? _boilerEventCount : destination.Length;
        for (int i = 0; i < n; i++) destination[i] = _boilerEvents[i];
        count = n;
        _boilerEventCount = 0;
    }

    private void StepConsist(
        TrainConsist consist,
        double dt,
        IGroundSurface ground,
        IWaterSurfaceProvider? water,
        RailNetworkState? railState,
        ISegmentedDamageReader? segmentedDamage)
    {
        SnapshotCarPoses(consist);

        if (consist.ActiveCombatTimerS > 0.0)
        {
            consist.ActiveCombatTimerS = DeterministicMath.Max(0.0, consist.ActiveCombatTimerS - dt);
        }

        // Advance damage timers and sympathetic cargo cook-offs across adjacent cars.
        var rng = new DeterministicRandom(consist.Seed ^ 0x9E3779B97F4A7C15UL);
        for (int i = 0; i < consist.CarCount; i++)
        {
            ref RailCarInstance car = ref consist.Cars[i];
            VehicleArchetype arch = _catalog.GetAt(car.ArchetypeIndex);
            if (GroundVehicleDamage.StepDamageTimers(arch, ref car.Damage, dt, out VehicleHazardEventKind hKind))
            {
                if (_hazardEventCount < _hazardEvents.Length)
                {
                    _hazardEvents[_hazardEventCount++] = new VehicleHazardEvent(
                        consist.ConsistId,
                        i,
                        hKind,
                        car.WorldPosition,
                        arch.Hazard.EquivalentTntKg,
                        arch.Hazard.CookoffRadiusM,
                        consist.Seed);
                }

                PropagateSympatheticHazard(consist, i, arch.Hazard.CookoffRadiusM, arch.Hazard.EquivalentTntKg, ref rng);
                if ((DeterministicMath.Abs(consist.SpeedMs) > 6.0 || arch.Hazard.EquivalentTntKg >= 100.0) && !car.Derailed)
                {
                    TriggerSplitAndDerail(
                        consist,
                        i,
                        bridgeCollapse: false,
                        arch.Hazard.EquivalentTntKg * 0.2,
                        hasBlastOrigin: true,
                        blastEastM: car.WorldPosition.X,
                        blastNorthM: car.WorldPosition.Y,
                        ref rng);
                }
            }
        }

        if (consist.IsParked && !consist.HasDerailed)
        {
            consist.SpeedMs = 0.0;
            consist.Throttle = 0.0;
            consist.AirBrakeApplication = 1.0;
            if (!ReferenceEquals(consist.PosesGroundRef, ground)
                || consist.PosesLeadDistanceM != consist.LeadDistanceAlongRouteM)
            {
                UpdateAllCarPoses(consist, ground, water);
            }
            consist.Seed = rng.NextUInt64();
            return;
        }

        if (consist.DwellRemainingSec > 0.0 && !consist.HasDerailed)
        {
            consist.SpeedMs = 0.0;
            consist.Throttle = 0.0;
            consist.AirBrakeApplication = 1.0;
            consist.DwellRemainingSec = DeterministicMath.Max(0.0, consist.DwellRemainingSec - dt);
            if (consist.DwellRemainingSec <= 0.0 && !consist.EmergencyBraking)
            {
                if (consist.LoopShuttle && consist.LeadDistanceAlongRouteM >= consist.TotalRouteLengthM - 200.0)
                {
                    double tailLen = ComputeTailLengthM(consist);
                    double resetLead = DeterministicMath.Min(consist.TotalRouteLengthM - 10.0, tailLen + 20.0);
                    ReverseRouteInPlace(consist);
                    consist.LeadDistanceAlongRouteM = resetLead;
                    UpdateAllCarPoses(consist, ground, water);
                    SnapshotCarPoses(consist);
                }

                consist.AirBrakeApplication = 0.0;
                consist.Throttle = consist.TargetSpeedMs > 0.1 ? 0.65 : 0.0;
            }
            else if (!ReferenceEquals(consist.PosesGroundRef, ground)
                || consist.PosesLeadDistanceM != consist.LeadDistanceAlongRouteM)
            {
                UpdateAllCarPoses(consist, ground, water);
            }

            consist.Seed = rng.NextUInt64();
            return;
        }

        // Compute aggregate mass, tractive effort, rolling resistance, grade resistance, air-brake decel.
        double totalMass = 0.0;
        double maxTractive = 0.0;
        double totalPowerW = 0.0;
        double brakeDecelSum = 0.0;
        int intactCoupledCount = 0;
        double gradeSinSum = 0.0;

        for (int i = 0; i < consist.CarCount; i++)
        {
            ref RailCarInstance car = ref consist.Cars[i];
            if (car.Derailed || car.Detached) continue;
            VehicleArchetype arch = _catalog.GetAt(car.ArchetypeIndex);
            totalMass += arch.MassKg;
            brakeDecelSum += arch.AirBrakeDecelMs2 > 0.0 ? arch.AirBrakeDecelMs2 : 0.45;
            gradeSinSum += DeterministicMath.Sin(car.PitchRad);
            intactCoupledCount++;

            if (arch.IsLocomotive && car.Damage.CanMove && !car.Damage.BoilerRuptured)
            {
                maxTractive += arch.TractiveEffortN;
                totalPowerW += arch.PowerKw * 1000.0;
            }
        }

        // Check rail cuts and collapsed ADR-0023 bridges ahead along route.
        bool blockedAhead = false;
        double blockageDist = double.PositiveInfinity;
        bool isBridgeCollapse = false;
        if (railState is not null && intactCoupledCount > 0)
        {
            blockedAhead = FindNextBlockageAlongRoute(
                consist, railState, segmentedDamage, out blockageDist, out isBridgeCollapse);
        }

        double avgBrakeDecel = intactCoupledCount > 0 ? brakeDecelSum / intactCoupledCount : 0.45;
        double stoppingDist = (consist.SpeedMs * consist.SpeedMs) / DeterministicMath.Max(0.2, 2.0 * avgBrakeDecel);

        if (blockedAhead)
        {
            if (blockageDist >= EmergencyAlertDistanceM || blockageDist >= stoppingDist)
            {
                consist.EmergencyBraking = true;
                consist.Throttle = 0.0;
                consist.AirBrakeApplication = 1.0;
            }
            else if (blockageDist <= DeterministicMath.Max(6.0, consist.SpeedMs * dt + 2.0) && !consist.HasDerailed)
            {
                TriggerSplitAndDerail(consist, 0, isBridgeCollapse, consist.SpeedMs * 1.5, hasBlastOrigin: false, 0.0, 0.0, ref rng);
            }
            else
            {
                // Cut occurred inside stopping distance: apply emergency air brake, still likely derails at impact.
                consist.EmergencyBraking = true;
                consist.Throttle = 0.0;
                consist.AirBrakeApplication = 1.0;
            }
        }

        bool wrappedRoute = false;
        if (intactCoupledCount > 0 && totalMass > 1.0)
        {
            double v = consist.SpeedMs;
            double fTractive = 0.0;
            if (maxTractive > 0.0 && consist.Throttle > 0.0 && !consist.EmergencyBraking)
            {
                double vCut = DeterministicMath.Max(1.0, v);
                double fByPower = totalPowerW / vCut;
                fTractive = DeterministicMath.Min(maxTractive, fByPower) * consist.Throttle;
            }

            // Davis-style rolling + aerodynamic resistance.
            double massTonnes = totalMass * 0.001;
            double fRoll = (1.6 + 0.03 * v + 0.0018 * v * v) * massTonnes * 9.81;
            double avgSinGrade = gradeSinSum / intactCoupledCount;
            double fGrade = totalMass * GravityMs2 * avgSinGrade;
            double fBrake = consist.AirBrakeApplication * avgBrakeDecel * totalMass;

            double fNet = fTractive - fGrade - (v > 0.0 ? fRoll + fBrake : 0.0);
            double accel = fNet / totalMass;
            double nextV = v + accel * dt;
            if (nextV < 0.0) nextV = 0.0;
            consist.SpeedMs = nextV;

            consist.LeadDistanceAlongRouteM = DeterministicMath.Clamp(
                consist.LeadDistanceAlongRouteM + nextV * dt, 0.0, consist.TotalRouteLengthM);

            if (consist.LoopShuttle && !consist.IsParked && !consist.HasDerailed && !consist.EmergencyBraking && nextV > 0.0)
            {
                double consistTailLengthM = ComputeTailLengthM(consist);
                double resetLeadM = DeterministicMath.Min(consist.TotalRouteLengthM - 10.0, consistTailLengthM + 20.0);
                double reverseTriggerM = consist.TotalRouteLengthM - 150.0;
                if (reverseTriggerM > resetLeadM + 50.0 && consist.LeadDistanceAlongRouteM >= reverseTriggerM)
                {
                    if (consist.DwellDurationSec > 0.0)
                    {
                        consist.DwellRemainingSec = consist.DwellDurationSec;
                        consist.SpeedMs = 0.0;
                        consist.Throttle = 0.0;
                        consist.AirBrakeApplication = 1.0;
                    }
                    else
                    {
                        ReverseRouteInPlace(consist);
                        consist.LeadDistanceAlongRouteM = resetLeadM;
                        wrappedRoute = true;
                    }
                }
            }

            // Chuff cadence proportional to wheel travel + boiler pressure decay on rupture.
            consist.ChuffPhaseRad += nextV * dt * 1.25;
            if (consist.BoilerPressureRatio < 1.0)
            {
                consist.BoilerPressureRatio = DeterministicMath.Max(0.0, consist.BoilerPressureRatio - 0.06 * dt);
            }
        }
        else
        {
            consist.SpeedMs = 0.0;
        }

        // Update poses for coupled cars and step analytic derailment solver for derailed cars.
        UpdateAllCarPoses(consist, ground, water);
        if (wrappedRoute)
        {
            SnapshotCarPoses(consist);
        }
        for (int i = 0; i < consist.CarCount; i++)
        {
            ref RailCarInstance car = ref consist.Cars[i];
            if (!car.Derailed) continue;
            DerailmentSolver.Step(ref car.DerailState, dt, ground);
            car.WorldPosition = new Vec3(car.DerailState.WorldEastM, car.DerailState.WorldNorthM, car.DerailState.WorldElevM);
            car.YawRad = car.DerailState.YawRad;
            car.PitchRad = car.DerailState.PitchRad;
            car.RollRad = car.DerailState.RollRad;
            ExpandConsistBounds(consist, car.WorldPosition);
        }

        consist.Seed = rng.NextUInt64();
    }

    private double ComputeTailLengthM(TrainConsist consist)
    {
        int lastCarIdx = consist.CarCount - 1;
        if (lastCarIdx < 0)
        {
            return 0.0;
        }

        ref readonly RailCarInstance lastCar = ref consist.Cars[lastCarIdx];
        VehicleArchetype lastArch = _catalog.GetAt(lastCar.ArchetypeIndex);
        return lastCar.CenterOffsetBehindLeadM + lastArch.LengthM * 0.5;
    }

    private static void ReverseRouteInPlace(TrainConsist consist)
    {
        int[] edges = consist.RouteEdgeIndices;
        bool[] fwd = consist.RouteEdgeForward;
        int lo = 0;
        int hi = edges.Length - 1;
        while (lo < hi)
        {
            (edges[lo], edges[hi]) = (edges[hi], edges[lo]);
            bool tmpFwd = !fwd[lo];
            fwd[lo] = !fwd[hi];
            fwd[hi] = tmpFwd;
            lo++;
            hi--;
        }

        if (lo == hi)
        {
            fwd[lo] = !fwd[lo];
        }
    }

    private void TriggerSplitAndDerail(
        TrainConsist consist,
        int splitIndex,
        bool bridgeCollapse,
        double blastImpulse,
        bool hasBlastOrigin,
        double blastEastM,
        double blastNorthM,
        ref DeterministicRandom rng)
    {
        consist.HasDerailed = true;
        consist.SplitCarIndex = splitIndex;
        consist.EmergencyBraking = true;
        consist.Throttle = 0.0;
        consist.AirBrakeApplication = 1.0;
        consist.ActiveCombatTimerS = DeterministicMath.Max(consist.ActiveCombatTimerS, 30.0);

        int derailEnd = DeterministicMath.Max(splitIndex, consist.CarCount - 1) > splitIndex + 4
            ? splitIndex + 4
            : consist.CarCount - 1;
        // Cars at and immediately behind the severed coupler derail; trailing cars detach & brake.
        for (int i = splitIndex; i < consist.CarCount; i++)
        {
            ref RailCarInstance car = ref consist.Cars[i];
            if (i <= derailEnd && !car.Derailed)
            {
                car.Derailed = true;
                car.Detached = true;
                DerailmentSolver.BeginDerailment(
                    ref car.DerailState,
                    car.WorldPosition.X,
                    car.WorldPosition.Y,
                    car.WorldPosition.Z,
                    car.YawRad,
                    car.PitchRad,
                    consist.SpeedMs,
                    i - splitIndex,
                    bridgeCollapse,
                    blastImpulse,
                    hasBlastOrigin,
                    blastEastM,
                    blastNorthM,
                    ref rng);
            }
            else if (i > derailEnd)
            {
                car.Detached = true;
            }
        }
    }

    private void PropagateSympatheticHazard(
        TrainConsist consist,
        int sourceCarIndex,
        double cookoffRadiusM,
        double equivTntKg,
        ref DeterministicRandom rng)
    {
        Vec3 srcPos = consist.Cars[sourceCarIndex].WorldPosition;
        for (int j = 0; j < consist.CarCount; j++)
        {
            if (j == sourceCarIndex) continue;
            ref RailCarInstance other = ref consist.Cars[j];
            VehicleArchetype arch = _catalog.GetAt(other.ArchetypeIndex);
            GroundVehicleDamage.ApplyBlastDamage(arch, ref other.Damage, other.WorldPosition, srcPos, cookoffRadiusM, equivTntKg * 0.5, ref rng);
        }
    }

    private bool FindNextBlockageAlongRoute(
        TrainConsist consist,
        RailNetworkState railState,
        ISegmentedDamageReader? segmentedDamage,
        out double blockageDistM,
        out bool isBridgeCollapse)
    {
        double routeCursor = 0.0;
        double leadS = consist.LeadDistanceAlongRouteM;
        for (int i = 0; i < consist.RouteEdgeIndices.Length; i++)
        {
            int edgeIdx = consist.RouteEdgeIndices[i];
            bool fwd = consist.RouteEdgeForward[i];
            double edgeLen = _graph.GetEdge(edgeIdx).LengthM;
            double edgeEnd = routeCursor + edgeLen;
            if (edgeEnd < leadS)
            {
                routeCursor = edgeEnd;
                continue;
            }

            double localFrom = leadS > routeCursor ? leadS - routeCursor : 0.0;
            double queryS = fwd ? localFrom : (edgeLen - localFrom);
            if (railState.TryGetNearestBlockageOnEdge(_graph, edgeIdx, queryS, fwd, segmentedDamage, out double localAhead, out bool bridge))
            {
                double baseOffset = routeCursor > leadS ? routeCursor - leadS : 0.0;
                blockageDistM = baseOffset + localAhead;
                isBridgeCollapse = bridge;
                return true;
            }

            routeCursor = edgeEnd;
        }

        blockageDistM = double.PositiveInfinity;
        isBridgeCollapse = false;
        return false;
    }

    private static void ExpandConsistBounds(TrainConsist consist, Vec3 p)
    {
        if (!consist.BoundsValid)
        {
            consist.BoundsMinX = consist.BoundsMaxX = p.X;
            consist.BoundsMinY = consist.BoundsMaxY = p.Y;
            consist.BoundsMaxZ = p.Z;
            consist.BoundsValid = true;
            return;
        }

        if (p.X < consist.BoundsMinX) consist.BoundsMinX = p.X;
        if (p.X > consist.BoundsMaxX) consist.BoundsMaxX = p.X;
        if (p.Y < consist.BoundsMinY) consist.BoundsMinY = p.Y;
        if (p.Y > consist.BoundsMaxY) consist.BoundsMaxY = p.Y;
        if (p.Z > consist.BoundsMaxZ) consist.BoundsMaxZ = p.Z;
    }

    private void UpdateAllCarPoses(TrainConsist consist, IGroundSurface ground, IWaterSurfaceProvider? water)
    {
        consist.BoundsValid = false;
        for (int i = 0; i < consist.CarCount; i++)
        {
            ref RailCarInstance car = ref consist.Cars[i];
            if (car.Derailed)
            {
                ExpandConsistBounds(consist, car.WorldPosition);
                continue;
            }
            VehicleArchetype arch = _catalog.GetAt(car.ArchetypeIndex);
            double centerS = DeterministicMath.Clamp(
                consist.LeadDistanceAlongRouteM - car.CenterOffsetBehindLeadM, 0.0, consist.TotalRouteLengthM);
            double bogieHalf = arch.BogieHalfWheelbaseM > 0.2 ? arch.BogieHalfWheelbaseM : arch.LengthM * 0.35;

            SampleRoute(consist, DeterministicMath.Clamp(centerS + bogieHalf, 0.0, consist.TotalRouteLengthM),
                ground, water, out double fE, out double fN, out double fZ, out bool fTunnel);
            SampleRoute(consist, DeterministicMath.Clamp(centerS - bogieHalf, 0.0, consist.TotalRouteLengthM),
                ground, water, out double rE, out double rN, out double rZ, out bool rTunnel);

            car.FrontBogieEastM = fE;
            car.FrontBogieNorthM = fN;
            car.RearBogieEastM = rE;
            car.RearBogieNorthM = rN;
            car.WorldPosition = new Vec3((fE + rE) * 0.5, (fN + rN) * 0.5, (fZ + rZ) * 0.5);

            double dE = fE - rE;
            double dN = fN - rN;
            double horiz = DeterministicMath.Sqrt(dE * dE + dN * dN);
            car.YawRad = horiz > 1e-6 ? DeterministicMath.Atan2(dN, dE) : car.YawRad;
            car.PitchRad = horiz > 1e-6 ? DeterministicMath.Atan2(fZ - rZ, horiz) : 0.0;
            car.RollRad = 0.0;
            car.InTunnel = fTunnel && rTunnel;
            ExpandConsistBounds(consist, car.WorldPosition);
        }

        consist.PosesGroundRef = ground;
        consist.PosesLeadDistanceM = consist.LeadDistanceAlongRouteM;
    }

    private void SampleRoute(
        TrainConsist consist,
        double routeS,
        IGroundSurface ground,
        IWaterSurfaceProvider? water,
        out double eastM,
        out double northM,
        out double elevM,
        out bool inTunnel)
    {
        double cursor = 0.0;
        for (int i = 0; i < consist.RouteEdgeIndices.Length; i++)
        {
            int edgeIdx = consist.RouteEdgeIndices[i];
            double edgeLen = _graph.GetEdge(edgeIdx).LengthM;
            bool isLast = i == consist.RouteEdgeIndices.Length - 1;
            if (routeS <= cursor + edgeLen || isLast)
            {
                double local = DeterministicMath.Clamp(routeS - cursor, 0.0, edgeLen);
                double edgeS = consist.RouteEdgeForward[i] ? local : (edgeLen - local);
                _graph.SampleEdge(edgeIdx, edgeS, out RailEdgeSample s);
                eastM = s.EastM;
                northM = s.NorthM;
                elevM = _graph.SampleSmoothedElevation(edgeIdx, edgeS, ground, water);
                inTunnel = (s.Flags & RailEdgeFlags.Tunnel) != 0;
                return;
            }

            cursor += edgeLen;
        }

        eastM = 0.0;
        northM = 0.0;
        elevM = 0.0;
        inTunnel = false;
    }
}
