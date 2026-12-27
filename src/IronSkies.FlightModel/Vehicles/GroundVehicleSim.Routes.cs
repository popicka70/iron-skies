using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Span slice metadata for one registered road route inside <see cref="GroundVehicleSim"/>.</summary>
public readonly record struct RoadRouteHandle(
    int Index,
    int FirstSpan,
    int SpanCount,
    double TotalLengthM,
    bool LoopShuttle);

public sealed partial class GroundVehicleSim
{
    public ref readonly RoadRouteHandle GetRoute(int routeIndex) => ref _routes[routeIndex];

    /// <summary>
    /// Appends an independent contiguous road route to the simulator's span table (Spec 0072).
    /// Returns the new route index. Call during setup/promotion, never inside 240 Hz stepping.
    /// </summary>
    public int RegisterRoute(ReadOnlySpan<RoadEdgeSpan> spans, bool loopShuttle = false)
    {
        if (spans.Length == 0)
        {
            throw new ArgumentException("Road route must contain at least one span.", nameof(spans));
        }

        int firstSpan = _edgeCount;
        int neededEdges = firstSpan + spans.Length;
        if (_edges.Length < neededEdges)
        {
            int nextCap = _edges.Length == 0 ? 256 : _edges.Length * 2;
            while (nextCap < neededEdges)
            {
                nextCap *= 2;
            }

            Array.Resize(ref _edges, nextCap);
            Array.Resize(ref _routeStartM, nextCap + 1);
        }

        if (_routeCount >= _routes.Length)
        {
            Array.Resize(ref _routes, _routes.Length == 0 ? 8 : _routes.Length * 2);
        }

        double cum = 0.0;
        for (int i = 0; i < spans.Length; i++)
        {
            int dst = firstSpan + i;
            _edges[dst] = spans[i];
            _routeStartM[dst] = cum;
            cum += spans[i].LengthM;
        }

        _edgeCount = neededEdges;
        _routeStartM[_edgeCount] = cum;

        int routeIdx = _routeCount++;
        _routes[routeIdx] = new RoadRouteHandle(routeIdx, firstSpan, spans.Length, cum, loopShuttle);
        return routeIdx;
    }

    /// <summary>Removes all vehicles and registered routes for zone reset.</summary>
    public void ClearRoutes()
    {
        Clear();
        _edgeCount = 0;
        _routeCount = 0;
    }

    /// <summary>Removes all live vehicles while keeping registered routes intact.</summary>
    public void Clear()
    {
        for (int i = 0; i < _vehicleCount; i++)
        {
            _vehicles[i] = default;
        }

        _indexById.Clear();
        _vehicleCount = 0;
        _hazardEventCount = 0;
        _subTickCounter = 0;
    }

    /// <summary>Zero-allocation O(1) lookup by 64-bit <see cref="GroundVehicleInstance.ActorId"/> or <see cref="GroundVehicleInstance.EntityId"/>.</summary>
    public int FindVehicleIndex(ulong actorOrEntityId)
    {
        if (_indexById.TryGetValue(actorOrEntityId, out int cached)
            && (uint)cached < (uint)_vehicleCount
            && _vehicles[cached].Active
            && (_vehicles[cached].ActorId == actorOrEntityId || _vehicles[cached].EntityId == actorOrEntityId))
        {
            return cached;
        }

        for (int i = 0; i < _vehicleCount; i++)
        {
            if (_vehicles[i].Active && (_vehicles[i].ActorId == actorOrEntityId || _vehicles[i].EntityId == actorOrEntityId))
            {
                _indexById[actorOrEntityId] = i;
                return i;
            }
        }

        return -1;
    }

    /// <summary>Updates a vehicle's 64-bit actor ID and refreshes the O(1) lookup index.</summary>
    public void SetVehicleActorId(int index, ulong actorId)
    {
        if ((uint)index >= (uint)_vehicleCount)
        {
            return;
        }

        ulong oldActor = _vehicles[index].ActorId;
        if (oldActor != actorId && oldActor != _vehicles[index].EntityId)
        {
            _indexById.Remove(oldActor);
        }

        _vehicles[index].ActorId = actorId;
        _indexById[actorId] = index;
    }

    /// <summary>Removes a vehicle by <paramref name="entityId"/> and remaps convoy leader links.</summary>
    public bool RemoveVehicle(ulong entityId)
    {
        int idx = FindVehicleIndex(entityId);
        if (idx < 0)
        {
            return false;
        }

        _indexById.Remove(_vehicles[idx].ActorId);
        _indexById.Remove(_vehicles[idx].EntityId);

        int last = --_vehicleCount;
        for (int i = idx; i < last; i++)
        {
            _vehicles[i] = _vehicles[i + 1];
            _indexById[_vehicles[i].ActorId] = i;
            _indexById[_vehicles[i].EntityId] = i;
        }

        _vehicles[last] = default;

        for (int i = 0; i < _vehicleCount; i++)
        {
            int leader = _vehicles[i].LeaderIndex;
            if (leader == idx)
            {
                _vehicles[i].LeaderIndex = -1;
            }
            else if (leader > idx)
            {
                _vehicles[i].LeaderIndex = leader - 1;
            }
        }

        return true;
    }

    /// <summary>Locates the edge index and local arc distance along a registered route.</summary>
    public void LocateOnRoute(int routeIndex, double routeM, out int edgeIndex, out double arcS)
    {
        RoadRouteHandle r = _routes[routeIndex];
        double clamped = DeterministicMath.Clamp(routeM, 0.0, r.TotalLengthM);
        int low = r.FirstSpan;
        int high = r.FirstSpan + r.SpanCount - 1;
        while (low < high)
        {
            int mid = (low + high + 1) >> 1;
            if (_routeStartM[mid] <= clamped)
            {
                low = mid;
            }
            else
            {
                high = mid - 1;
            }
        }

        edgeIndex = low;
        arcS = clamped - _routeStartM[low];
    }

    /// <summary>Current distance along the vehicle's owning route in metres.</summary>
    public double GetVehicleRouteProgressM(int vehicleIndex)
    {
        ref readonly GroundVehicleInstance v = ref _vehicles[vehicleIndex];
        if (v.IsParked || v.RouteIndex < 0 || v.EdgeIndex < 0 || v.EdgeIndex >= _edgeCount)
        {
            return 0.0;
        }

        return _routeStartM[v.EdgeIndex] + v.ArcS;
    }

    /// <summary>
    /// Spawns a moving vehicle on a specific registered multi-route entry.
    /// </summary>
    public int SpawnOnRoute(
        ulong actorId,
        string archetypeId,
        int routeIndex,
        double routeDistanceM,
        double cruiseSpeedMs,
        int leaderIndex = -1,
        double desiredSpacingM = 28.0,
        double dwellDurationSec = 0.0,
        ulong seed = 1,
        IGroundSurface? ground = null,
        IWaterSurfaceProvider? water = null,
        double laneOffsetM = 0.0)
    {
        if ((uint)routeIndex >= (uint)_routeCount)
        {
            throw new ArgumentOutOfRangeException(nameof(routeIndex));
        }

        LocateOnRoute(routeIndex, routeDistanceM, out int startEdge, out double startArc);
        int idx = Spawn(
            unchecked((uint)actorId),
            archetypeId,
            startEdge,
            startArc,
            cruiseSpeedMs,
            leaderIndex,
            desiredSpacingM,
            seed);
        _vehicles[idx].ActorId = actorId;
        _vehicles[idx].RouteIndex = routeIndex;
        _vehicles[idx].DwellDurationSec = DeterministicMath.Max(0.0, dwellDurationSec);
        _vehicles[idx].LaneOffsetM = laneOffsetM;
        if (laneOffsetM != 0.0)
        {
            double laneOff = ResolveLaneOffsetM(in _vehicles[idx], in _edges[startEdge]);
            ComputeRoadPoint(_edges[startEdge], startArc, laneOff, out double le, out double ln);
            _vehicles[idx].EastM = le;
            _vehicles[idx].NorthM = ln;
            _vehicles[idx].LateralOffsetM = laneOff;
        }
        if (ground is not null)
        {
            UpdatePose(ref _vehicles[idx], ground, water);
            SnapshotPreviousPose(ref _vehicles[idx]);
        }

        return idx;
    }

    /// <summary>
    /// Spawns a stationary parked ground vehicle seated on real terrain (Spec 0072).
    /// Zero steering/kinematics cost and zero drift, while retaining full ballistic/blast
    /// destructibility, burning smoke, and cargo cook-offs.
    /// </summary>
    public int SpawnParked(
        ulong entityId,
        string archetypeId,
        double eastM,
        double northM,
        double yawRad,
        IGroundSurface ground,
        IWaterSurfaceProvider? water = null,
        ulong seed = 1)
    {
        ArgumentNullException.ThrowIfNull(ground);
        if (_vehicleCount >= _vehicles.Length)
        {
            throw new InvalidOperationException("GroundVehicleSim capacity exhausted.");
        }

        if (!_catalog.TryGetIndex(archetypeId, out int archIdx))
        {
            throw new ArgumentException($"Unknown vehicle archetype '{archetypeId}'.", nameof(archetypeId));
        }

        VehicleArchetype arch = _catalog.GetAt(archIdx);
        double fwdE = DeterministicMath.Cos(yawRad);
        double fwdN = DeterministicMath.Sin(yawRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        var terrain = new DrawnTerrain();
        double h = SampleParkedHeight(eastM, northM, ground, ref terrain);
        double hF = SampleParkedHeight(eastM + fwdE * 1.5, northM + fwdN * 1.5, ground, ref terrain);
        double hR = SampleParkedHeight(eastM - fwdE * 1.5, northM - fwdN * 1.5, ground, ref terrain);
        double hL = SampleParkedHeight(eastM - rightE * 1.0, northM - rightN * 1.0, ground, ref terrain);
        double hRt = SampleParkedHeight(eastM + rightE * 1.0, northM + rightN * 1.0, ground, ref terrain);
        double pitch = DeterministicMath.Atan2(hF - hR, 3.0);
        double roll = DeterministicMath.Atan2(hL - hRt, 2.0);
        var pos = new Vec3(eastM, northM, h);

        int idx = _vehicleCount++;
        _vehicles[idx] = new GroundVehicleInstance
        {
            Active = true,
            EntityId = unchecked((uint)entityId),
            ActorId = entityId,
            ArchetypeIndex = archIdx,
            LeaderIndex = -1,
            RouteIndex = -1,
            EdgeIndex = -1,
            ArcS = 0.0,
            EastM = eastM,
            NorthM = northM,
            IsParked = true,
            YawRad = yawRad,
            PitchRad = pitch,
            RollRad = roll,
            WorldPosition = pos,
            PrevWorldPosition = pos,
            PrevYawRad = yawRad,
            PrevPitchRad = pitch,
            PrevRollRad = roll,
            SpeedMs = 0.0,
            TargetSpeedMs = 0.0,
            AlertState = VehicleAlertState.Normal,
            Damage = VehicleDamageState.CreateFrom(arch),
            Seed = seed == 0 ? (ulong)(idx + 1) * 0x9E3779B97F4A7C15UL : seed,
            LastStepSubTick = _subTickCounter,
            StepPeriodSubTicks = 0,
            HasStepped = true,
        };

        _indexById[entityId] = idx;
        _indexById[unchecked((uint)entityId)] = idx;
        _ = water;
        return idx;
    }

    /// <summary>Restores persisted Tier-2 damage state when re-promoting a surviving vehicle.</summary>
    public void ApplyDamageSummary(int vehicleIndex, VehicleDamageStage stage, double hpFraction)
    {
        if ((uint)vehicleIndex >= (uint)_vehicleCount)
        {
            return;
        }

        ref GroundVehicleInstance v = ref _vehicles[vehicleIndex];
        VehicleArchetype arch = _catalog.GetAt(v.ArchetypeIndex);
        double frac = DeterministicMath.Clamp(hpFraction, 0.0, 1.0);
        v.Damage.Stage = stage;
        v.Damage.StructuralHp = arch.StructuralHp * frac;
        if (stage >= VehicleDamageStage.Immobilized)
        {
            v.SpeedMs = 0.0;
        }
    }

    private int FindRouteForEdge(int edgeIndex)
    {
        for (int i = 0; i < _routeCount; i++)
        {
            RoadRouteHandle r = _routes[i];
            if (edgeIndex >= r.FirstSpan && edgeIndex < r.FirstSpan + r.SpanCount)
            {
                return i;
            }
        }

        return 0;
    }

    private void ResetVehicleToRouteStart(ref GroundVehicleInstance v, IGroundSurface ground, IWaterSurfaceProvider? water)
    {
        RoadRouteHandle r = _routes[v.RouteIndex];
        RoadEdgeSpan first = _edges[r.FirstSpan];
        double len = first.LengthM;
        double dx = len > 1e-6 ? (first.EndEastM - first.StartEastM) / len : 1.0;
        double dy = len > 1e-6 ? (first.EndNorthM - first.StartNorthM) / len : 0.0;
        double laneOff = ResolveLaneOffsetM(in v, in first);
        ComputeRoadPoint(in first, 0.0, laneOff, out double se, out double sn);
        v.EdgeIndex = r.FirstSpan;
        v.ArcS = 0.0;
        v.EastM = se;
        v.NorthM = sn;
        v.LateralOffsetM = laneOff;
        v.YawRad = DeterministicMath.Atan2(dy, dx);
        v.SpeedMs = DeterministicMath.Min(v.TargetSpeedMs, first.SpeedLimitMs) * 0.5;
        UpdatePose(ref v, ground, water);
        SnapshotPreviousPose(ref v);
    }

    private static double SampleParkedHeight(double eastM, double northM, IGroundSurface ground, ref DrawnTerrain terrain) =>
        terrain.HeightAt(ground, eastM, northM) + DrawnTerrain.MeshLiftM;
}
