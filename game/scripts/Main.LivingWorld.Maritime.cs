using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double MaritimePromoteRadiusM = 65_000.0;
    private const double MaritimeDemoteRadiusM = 70_000.0;
    private const double MaritimeEvictMarginM = 5_000.0;
    private const int MaxMaritimeActors = 256;
    private const int MaritimeWarmupSteps = 90;
    private const double MaritimeWarmupDtSec = 0.5;
    private const double MaritimeBubbleSyncIntervalSec = 1.0;

    private struct MaritimeActorMeta
    {
        public ulong ActorId;
        public int DirectorIndex;
        public int LaneIndex; // -1 for docked berth
        public int BerthIndex; // -1 for cruising lane
        public MaritimeVesselSpec? Spec;
        public double LateralOffsetMeters;
        public double TargetSpeedMs;
        public bool IsDocked;
        public bool Promoted;
        public int VesselSlot; // index in _vessels, or -1
        public MaritimeRouteFollowerState Follower;
    }

    private readonly MaritimeActorMeta[] _maritimeActors = new MaritimeActorMeta[MaxMaritimeActors];
    private readonly int[] _vesselToMetaIndex = new int[MaritimeVesselRenderer.MaxActiveVessels];
    private readonly int[] _maritimeCandIndices = new int[MaxMaritimeActors];
    private readonly double[] _maritimeCandDistSq = new double[MaxMaritimeActors];
    private int _maritimeActorCount;
    private double _maritimeBubbleSyncAccumSec;
    private double _maritimeLastFocusE;
    private double _maritimeLastFocusN;
    private long _maritimeLastOriginEpoch = -1;
    private bool _maritimeBubbleInitialized;

    private bool IsStagedMaritimeShowcase() =>
        _lwShowcaseScenario == "maritime-uboat" || _lwShowcaseScenario == "destroyer-v-class";

    private Vec3 ResolveLivingWorldPlayerFocusLocal()
    {
        if (_sim is null)
        {
            return new Vec3(_spawnEast, _spawnNorth, _spawnAltitude);
        }

        if (_globe)
        {
            if (GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    _sim.State.Position, _heightmap.Meta.Origin, GlobeRender.Datum, out Vec3 localPos))
            {
                return localPos;
            }

            return new Vec3(_spawnEast, _spawnNorth, _spawnAltitude);
        }

        return _sim.State.Position;
    }

    private void ResetMaritimeTrafficState()
    {
        _maritimeActorCount = 0;
        _maritimeBubbleSyncAccumSec = 0.0;
        _maritimeLastOriginEpoch = -1;
        _maritimeBubbleInitialized = false;
        _vessels.Clear();
        Array.Fill(_vesselToMetaIndex, -1);
    }

    private void SeedMaritimeTrafficActors(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        bool isContinental)
    {
        if (_trafficDirector is null)
        {
            return;
        }

        ulong nextCruiseId = 1000UL;
        int laneCount = catalogs.MaritimeLanes.LaneCount;
        for (int i = 0; i < laneCount && _trafficDirector.ActorCount < _trafficDirector.MaxActors - 4; i++)
        {
            if (!catalogs.MaritimeLanes.IsLaneActive(i, date))
            {
                continue;
            }

            ref readonly MaritimeLane lane = ref catalogs.MaritimeLanes.GetLane(i);
            double laneLen = catalogs.MaritimeLanes.LaneLengthMeters(i);
            if (laneLen <= 1.0)
            {
                continue;
            }

            int vesselCount = catalogs.MaritimeLanes.GetLaneVesselCount(i);
            string[] laneVesselIds = catalogs.MaritimeLanes.GetLaneVesselIds(i);
            bool isLoop = catalogs.MaritimeLanes.IsLaneLooping(i);
            int chWidth = catalogs.MaritimeLanes.GetWaypoint((int)lane.WaypointStart).ChannelWidthMeters;
            double maxLat = System.Math.Clamp(chWidth * 0.18, 0.0, 450.0);

            string fallbackId = lane.Kind switch
            {
                MaritimeLaneKind.UBoatPatrol => "type-viic-uboat",
                MaritimeLaneKind.RiverBarge => "river-barge",
                MaritimeLaneKind.NavalPatrol => (lane.LaneId & 1) == 1 ? "destroyer" : "corvette",
                _ => "freighter",
            };

            for (int k = 0; k < vesselCount; k++)
            {
                if (_trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1
                    || _maritimeActorCount >= MaxMaritimeActors)
                {
                    break;
                }

                double progress = isLoop
                    ? laneLen * (k / (double)vesselCount)
                    : laneLen * ((k + 0.5) / vesselCount);
                bool reverse = !isLoop && (k & 1) == 1;
                double lateral = vesselCount > 1
                    ? ((k & 1) == 0 ? maxLat : -maxLat) * (0.5 + 0.5 * ((k / 2) % 2))
                    : 0.0;

                catalogs.MaritimeLanes.SampleLanePosition(
                    i, progress, reverse,
                    out double eastM, out double northM, out double courseRad, out double maxSpeedMs);

                if (!isContinental && !WithinRadius(eastM, northM, 0.0, 0.0, LivingWorldActiveRadiusM))
                {
                    continue;
                }

                string vesselId = laneVesselIds.Length > 0
                    ? laneVesselIds[k % laneVesselIds.Length]
                    : fallbackId;
                if (!catalogs.Vessels.TryGetById(vesselId, out MaritimeVesselSpec spec))
                {
                    continue;
                }

                ulong actorId = nextCruiseId++;
                var rec = new TrafficActorRecord
                {
                    ActorId = actorId,
                    RouteId = (uint)i,
                    ArchetypeId = 1u,
                    EastMeters = eastM,
                    NorthMeters = northM,
                    AltitudeMeters = 0,
                    ProgressMeters = progress,
                    SpeedCmS = (int)System.Math.Clamp(maxSpeedMs * 100.0, 100.0, 2000.0),
                    Domain = TrafficDomain.Sea,
                    Faction = lane.DefaultFaction,
                    AliveMask = 1,
                };
                int dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: laneLen, headingRad: courseRad);
                _trafficDirector.SetActorReverse(dirIdx, reverse);

                _maritimeActors[_maritimeActorCount++] = new MaritimeActorMeta
                {
                    ActorId = actorId,
                    DirectorIndex = dirIdx,
                    LaneIndex = i,
                    BerthIndex = -1,
                    Spec = spec,
                    LateralOffsetMeters = lateral,
                    TargetSpeedMs = maxSpeedMs,
                    IsDocked = false,
                    Promoted = false,
                    VesselSlot = -1,
                    Follower = new MaritimeRouteFollowerState
                    {
                        LaneIndex = i,
                        ProgressMeters = progress,
                        LateralOffsetMeters = lateral,
                        Reverse = reverse,
                        IsDocked = false,
                        TargetSpeedMs = maxSpeedMs,
                    },
                };
            }
        }

        // Seed all active docked/moored harbour berths (SpeedCmS = 0 holds fixed in place).
        int berthCount = catalogs.MaritimeBerths.Count;
        for (int b = 0; b < berthCount; b++)
        {
            if (_trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1
                || _maritimeActorCount >= MaxMaritimeActors)
            {
                break;
            }

            if (!catalogs.MaritimeBerths.IsBerthActive(b, date))
            {
                continue;
            }

            ref readonly MaritimeBerth berth = ref catalogs.MaritimeBerths.GetBerth(b);
            if (!isContinental && !WithinRadius(berth.EastMeters, berth.NorthMeters, 0.0, 0.0, LivingWorldActiveRadiusM))
            {
                continue;
            }

            if (!catalogs.Vessels.TryGetById(berth.VesselId, out MaritimeVesselSpec spec))
            {
                continue;
            }

            ulong actorId = 50_000UL + berth.BerthId;
            var rec = new TrafficActorRecord
            {
                ActorId = actorId,
                RouteId = uint.MaxValue,
                ArchetypeId = 2u,
                EastMeters = berth.EastMeters,
                NorthMeters = berth.NorthMeters,
                AltitudeMeters = 0,
                SpeedCmS = 0,
                Domain = TrafficDomain.Sea,
                Faction = berth.Faction,
                AliveMask = 1,
            };
            int dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: 0.0, headingRad: berth.HeadingRad);

            _maritimeActors[_maritimeActorCount++] = new MaritimeActorMeta
            {
                ActorId = actorId,
                DirectorIndex = dirIdx,
                LaneIndex = -1,
                BerthIndex = b,
                Spec = spec,
                LateralOffsetMeters = 0.0,
                TargetSpeedMs = 0.0,
                IsDocked = true,
                Promoted = false,
                VesselSlot = -1,
                Follower = new MaritimeRouteFollowerState
                {
                    LaneIndex = -1,
                    IsDocked = true,
                },
            };
        }
    }

    private void SyncLivingWorldMaritimeBubble(double focusE, double focusN, bool force)
    {
        if (_trafficDirector is null || _lwCatalogs is null || _navWaterQuery is null || IsStagedMaritimeShowcase())
        {
            return;
        }

        double jumpSq = (focusE - _maritimeLastFocusE) * (focusE - _maritimeLastFocusE)
            + (focusN - _maritimeLastFocusN) * (focusN - _maritimeLastFocusN);
        bool originChanged = _renderOrigin.Epoch != _maritimeLastOriginEpoch;
        bool focusJumped = _maritimeBubbleInitialized && jumpSq >= 5_000.0 * 5_000.0;
        if (!force && _maritimeBubbleInitialized && !originChanged && !focusJumped
            && _maritimeBubbleSyncAccumSec < MaritimeBubbleSyncIntervalSec)
        {
            return;
        }

        _maritimeBubbleSyncAccumSec = 0.0;
        _maritimeLastFocusE = focusE;
        _maritimeLastFocusN = focusN;
        _maritimeLastOriginEpoch = _renderOrigin.Epoch;
        _maritimeBubbleInitialized = true;

        if (focusJumped || originChanged)
        {
            ResetShowcaseMaritimeCameraLock();
        }

        double promoteRSq = MaritimePromoteRadiusM * MaritimePromoteRadiusM;
        double demoteRSq = MaritimeDemoteRadiusM * MaritimeDemoteRadiusM;

        // 1. Demote sunk vessels immediately or vessels outside the 70 km hysteresis radius.
        for (int s = _vessels.Count - 1; s >= 0; s--)
        {
            int metaIdx = _vesselToMetaIndex[s];
            if (metaIdx < 0)
            {
                continue;
            }

            MaritimeVesselSim v = _vessels[s];
            double dx = v.EastM - focusE;
            double dy = v.NorthM - focusN;
            double distSq = dx * dx + dy * dy;
            if (v.State == SubmarineState.Sunk || distSq > demoteRSq)
            {
                DemoteMaritimeVesselSlot(s);
            }
        }

        // 2. Collect unpromoted live sea actors inside the 65 km promotion bubble (zero alloc).
        int candCount = 0;
        for (int i = 0; i < _maritimeActorCount; i++)
        {
            ref MaritimeActorMeta meta = ref _maritimeActors[i];
            if (meta.Promoted || meta.Spec is null)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(meta.DirectorIndex);
            if (rec.IsDead)
            {
                continue;
            }

            double dx = rec.EastMeters - focusE;
            double dy = rec.NorthMeters - focusN;
            double distSq = dx * dx + dy * dy;
            if (distSq > promoteRSq)
            {
                continue;
            }

            // Skip narrow legacy river barges if the active theatre has no water at that point.
            if (!meta.IsDocked && meta.LaneIndex >= 0
                && _lwCatalogs.MaritimeLanes.GetLane(meta.LaneIndex).Kind == MaritimeLaneKind.RiverBarge)
            {
                _navWaterQuery.SampleWater(rec.EastMeters, rec.NorthMeters, out WaterSample riverSample);
                if (!riverSample.IsWater)
                {
                    continue;
                }
            }

            _maritimeCandIndices[candCount] = i;
            _maritimeCandDistSq[candCount] = distSq;
            candCount++;
        }

        // 3. Promote closest candidates up to MaxActiveVessels (64), evicting farthest only with 5 km margin.
        while (candCount > 0)
        {
            int bestPos = 0;
            double bestDistSq = _maritimeCandDistSq[0];
            for (int c = 1; c < candCount; c++)
            {
                if (_maritimeCandDistSq[c] < bestDistSq)
                {
                    bestDistSq = _maritimeCandDistSq[c];
                    bestPos = c;
                }
            }

            int bestMetaIdx = _maritimeCandIndices[bestPos];
            candCount--;
            _maritimeCandIndices[bestPos] = _maritimeCandIndices[candCount];
            _maritimeCandDistSq[bestPos] = _maritimeCandDistSq[candCount];

            if (_vessels.Count >= MaritimeVesselRenderer.MaxActiveVessels)
            {
                int farthestSlot = -1;
                double farthestDistSq = 0.0;
                for (int s = 0; s < _vessels.Count; s++)
                {
                    MaritimeVesselSim v = _vessels[s];
                    double dx = v.EastM - focusE;
                    double dy = v.NorthM - focusN;
                    double dSq = dx * dx + dy * dy;
                    if (dSq > farthestDistSq)
                    {
                        farthestDistSq = dSq;
                        farthestSlot = s;
                    }
                }

                double bestDist = DeterministicMath.Sqrt(bestDistSq);
                double farthestDist = DeterministicMath.Sqrt(farthestDistSq);
                if (farthestSlot < 0 || bestDist + MaritimeEvictMarginM >= farthestDist)
                {
                    break;
                }

                DemoteMaritimeVesselSlot(farthestSlot);
            }

            PromoteMaritimeActor(bestMetaIdx);
        }
    }

    private void PromoteMaritimeActor(int metaIdx)
    {
        if (_trafficDirector is null || _lwCatalogs is null || _navWaterQuery is null)
        {
            return;
        }

        ref MaritimeActorMeta meta = ref _maritimeActors[metaIdx];
        if (meta.Promoted || meta.Spec is null || _vessels.Count >= MaritimeVesselRenderer.MaxActiveVessels)
        {
            return;
        }

        ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(meta.DirectorIndex);
        double headingRad = _trafficDirector.GetActorHeadingRad(meta.DirectorIndex);
        bool reverse = _trafficDirector.IsActorReversing(meta.DirectorIndex);
        double startE = rec.EastMeters;
        double startN = rec.NorthMeters;

        if (!meta.IsDocked && meta.LaneIndex >= 0)
        {
            meta.Follower.ProgressMeters = rec.ProgressMeters;
            meta.Follower.Reverse = reverse;
            if (DeterministicMath.Abs(meta.LateralOffsetMeters) > 1e-3)
            {
                double latE = startE + DeterministicMath.Cos(headingRad) * meta.LateralOffsetMeters;
                double latN = startN - DeterministicMath.Sin(headingRad) * meta.LateralOffsetMeters;
                _navWaterQuery.SampleWater(latE, latN, out WaterSample latSample);
                if (latSample.IsWater && latSample.WaterDepthM >= meta.Spec.DraftM + 2.0)
                {
                    startE = latE;
                    startN = latN;
                }
            }
        }

        var vessel = new MaritimeVesselSim((uint)meta.ActorId, meta.Spec, startE, startN, headingRad);
        if (meta.IsDocked)
        {
            var hold = new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0);
            vessel.Step(in hold, _navWaterQuery, _weatherPreset, LivingWorldSubStepSec);
        }
        else
        {
            // Warm up cruising ships along their lane so frame 0 shows realistic speed and Kelvin V-wakes.
            for (int w = 0; w < MaritimeWarmupSteps; w++)
            {
                MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(
                    vessel, _lwCatalogs.MaritimeLanes, ref meta.Follower, _navWaterQuery);
                vessel.Step(in helm, _navWaterQuery, _weatherPreset, MaritimeWarmupDtSec);
            }
        }

        int slot = _vessels.Count;
        _vessels.Add(vessel);
        _vesselToMetaIndex[slot] = metaIdx;
        meta.Promoted = true;
        meta.VesselSlot = slot;
    }

    private void DemoteMaritimeVesselSlot(int slot)
    {
        if (slot < 0 || slot >= _vessels.Count)
        {
            return;
        }

        int metaIdx = _vesselToMetaIndex[slot];
        MaritimeVesselSim vessel = _vessels[slot];
        if (metaIdx >= 0 && _trafficDirector is not null)
        {
            ref MaritimeActorMeta meta = ref _maritimeActors[metaIdx];
            if (vessel.State == SubmarineState.Sunk)
            {
                _trafficDirector.MarkActorDead(meta.ActorId, (uint)_tick);
            }
            else if (vessel.Damage.TotalFlood01 > 0.01 || vessel.Damage.FireIntensity01 > 0.01)
            {
                ushort dmgSummary = (ushort)System.Math.Clamp(
                    (int)((vessel.Damage.TotalFlood01 * 0.6 + vessel.Damage.FireIntensity01 * 0.4) * 65535.0),
                    0,
                    65535);
                _trafficDirector.WriteBackActorState(meta.ActorId, 1, dmgSummary, (uint)_tick, inCombat: false);
            }

            meta.Promoted = false;
            meta.VesselSlot = -1;
        }

        int lastSlot = _vessels.Count - 1;
        if (slot != lastSlot)
        {
            _vessels[slot] = _vessels[lastSlot];
            int movedMeta = _vesselToMetaIndex[lastSlot];
            _vesselToMetaIndex[slot] = movedMeta;
            if (movedMeta >= 0)
            {
                _maritimeActors[movedMeta].VesselSlot = slot;
            }
        }

        _vessels.RemoveAt(lastSlot);
        _vesselToMetaIndex[lastSlot] = -1;
    }

    private void StepLivingWorldMaritimeVessels(double stepDt)
    {
        if (_navWaterQuery is null || _lwCatalogs is null || IsStagedMaritimeShowcase())
        {
            return;
        }

        _maritimeBubbleSyncAccumSec += stepDt;
        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: false);

        var dockedHold = new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0);
        for (int s = 0; s < _vessels.Count; s++)
        {
            MaritimeVesselSim vessel = _vessels[s];
            int metaIdx = _vesselToMetaIndex[s];
            if (metaIdx < 0)
            {
                continue;
            }

            ref MaritimeActorMeta meta = ref _maritimeActors[metaIdx];
            if (meta.IsDocked)
            {
                vessel.Step(in dockedHold, _navWaterQuery, _weatherPreset, stepDt);
            }
            else
            {
                MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(
                    vessel, _lwCatalogs.MaritimeLanes, ref meta.Follower, _navWaterQuery);
                vessel.Step(in helm, _navWaterQuery, _weatherPreset, stepDt);
            }

            if (vessel.State == SubmarineState.Sunk && _trafficDirector is not null)
            {
                _trafficDirector.MarkActorDead(meta.ActorId, (uint)_tick);
            }
        }
    }

    private int FindNearestPromotedMaritimeSlot(double focusE, double focusN, bool wantDocked)
    {
        int bestSlot = -1;
        double bestDistSq = double.PositiveInfinity;
        for (int s = 0; s < _vessels.Count; s++)
        {
            int metaIdx = _vesselToMetaIndex[s];
            if (metaIdx < 0 || _maritimeActors[metaIdx].IsDocked != wantDocked)
            {
                continue;
            }

            MaritimeVesselSim v = _vessels[s];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            double dx = v.EastM - focusE;
            double dy = v.NorthM - focusN;
            double dSq = dx * dx + dy * dy;
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestSlot = s;
            }
        }

        return bestSlot;
    }

    private int FindPromotedMaritimeSlotById(uint vesselId)
    {
        for (int s = 0; s < _vessels.Count; s++)
        {
            if (_vessels[s].Id == vesselId && _vessels[s].State != SubmarineState.Sunk)
            {
                return s;
            }
        }

        return -1;
    }
}
