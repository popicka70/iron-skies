using System;
using System.Collections.Generic;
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
    private const double SubmarineAircraftAlertRadiusM = 7_000.0;
    private const int MaxMaritimeActors = 512;
    private const int MaritimeWarmupSteps = 90;
    private const double MaritimeWarmupDtSec = 0.5;
    private const double MaritimeBubbleSyncIntervalSec = 1.0;

    private struct MaritimeActorMeta
    {
        public ulong ActorId;
        public int DirectorIndex;
        public int LaneIndex; // -1 for docked berth
        public int BerthIndex; // -1 for cruising lane
        public TrafficFaction Faction;
        public MaritimeVesselSpec? Spec;
        public double LateralOffsetMeters;
        public double TargetSpeedMs;
        public bool IsDocked;
        public bool IsConvoy;
        public bool RebasedOrigin;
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
        _lwShowcaseScenario == "maritime-uboat"
        || _lwShowcaseScenario == "destroyer-v-class"
        || _lwShowcaseScenario == "naval-torpedo-strike";

    private Vec3 ResolveLivingWorldPlayerFocusLocal()
    {
        if (_sim is null)
        {
            return new Vec3(_spawnEast, _spawnNorth, _spawnAltitude);
        }

        // GlobeFlight.Publish already stores theatre-local UTM east/north + MSL in _sim.State.Position
        // (matching Main.FrameLoop.cs:275-286); never pass ENU coordinates into TryEcefToTheatreLocal.
        return _sim.State.Position;
    }

    private void ResetMaritimeTrafficState()
    {
        _maritimeActorCount = 0;
        _maritimeSeededCruisingCount = 0;
        _maritimeSeededDockedCount = 0;
        _maritimeZoneSeeded = false;
        _maritimeBubbleSyncAccumSec = 0.0;
        _maritimeLastOriginEpoch = -1;
        _maritimeBubbleInitialized = false;
        _vessels.Clear();
        Array.Fill(_vesselToMetaIndex, -1);
    }

    private void SeedConvoyLaneActors(
        LivingWorldCatalogs catalogs,
        int laneIndex,
        in MaritimeLane lane,
        TrafficFaction resolvedFaction,
        MissionDate date,
        double laneLen,
        int vesselCount,
        string[] laneVesselIds,
        string fallbackId,
        int chWidth,
        double seedRadiusM,
        double queryCenterE,
        double queryCenterN,
        bool rebasedOrigin,
        int maxSeededCruising,
        HashSet<string> prewarmPaths)
    {
        if (_trafficDirector is null)
        {
            return;
        }

        double minWpSpeed = double.PositiveInfinity;
        for (int w = 0; w < lane.WaypointCount; w++)
        {
            double wpSpd = catalogs.MaritimeLanes.GetWaypoint((int)lane.WaypointStart + w).MaxSpeedMs;
            if (wpSpd > 0.5 && wpSpd < minWpSpeed)
            {
                minWpSpeed = wpSpd;
            }
        }
        if (!double.IsFinite(minWpSpeed))
        {
            minWpSpeed = 6.0;
        }

        var specs = new List<MaritimeVesselSpec>(vesselCount);
        double minShipSpeed = double.PositiveInfinity;
        for (int k = 0; k < vesselCount; k++)
        {
            string rawId = laneVesselIds.Length > 0 ? laneVesselIds[k % laneVesselIds.Length] : fallbackId;
            string vesselId = ResolveFactionDateVesselId(rawId, resolvedFaction, date, catalogs.Vessels);
            if (!catalogs.Vessels.TryGetById(vesselId, out MaritimeVesselSpec spec))
            {
                continue;
            }

            specs.Add(spec);
            if (!string.IsNullOrEmpty(spec.ModelPath))
            {
                prewarmPaths.Add(spec.ModelPath);
            }

            if (spec.MaxSpeedMs > 0.5 && spec.MaxSpeedMs < minShipSpeed)
            {
                minShipSpeed = spec.MaxSpeedMs;
            }
        }

        if (specs.Count == 0)
        {
            return;
        }

        double convoySpeedMs = System.Math.Clamp(
            System.Math.Min(minWpSpeed, double.IsFinite(minShipSpeed) ? minShipSpeed : minWpSpeed),
            2.8,
            8.5);

        var merchantIdx = new List<int>(specs.Count);
        var escortIdx = new List<int>(specs.Count);
        for (int k = 0; k < specs.Count; k++)
        {
            bool isEscort = specs[k].VesselClass is VesselClass.Combatant or VesselClass.PatrolEscort or VesselClass.FastAttack;
            if (isEscort)
            {
                escortIdx.Add(k);
            }
            else
            {
                merchantIdx.Add(k);
            }
        }

        if (merchantIdx.Count == 0)
        {
            merchantIdx.AddRange(escortIdx);
            escortIdx.Clear();
        }

        double maxMerchantLen = 0.0;
        double maxMerchantDraft = 6.0;
        for (int i = 0; i < merchantIdx.Count; i++)
        {
            MaritimeVesselSpec s = specs[merchantIdx[i]];
            if (s.LengthM > maxMerchantLen) maxMerchantLen = s.LengthM;
            if (s.DraftM > maxMerchantDraft) maxMerchantDraft = s.DraftM;
        }
        double maxEscortLen = 0.0;
        for (int i = 0; i < escortIdx.Count; i++)
        {
            double l = specs[escortIdx[i]].LengthM;
            if (l > maxEscortLen) maxEscortLen = l;
        }

        // First pick approximate convoy center near player spawn, then verify column count against water clearance.
        double estRowSpacing = System.Math.Max(520.0, maxMerchantLen * 3.8 + 160.0);
        int estRows = (merchantIdx.Count + 1) / 2;
        double estHalfLen = estRows * estRowSpacing * 0.5;
        double minCenter = System.Math.Min(laneLen * 0.5, estHalfLen + 900.0);
        double maxCenter = System.Math.Max(minCenter, laneLen - estHalfLen - 900.0);
        double bestCenter = laneLen * 0.40;
        double bestCenterDistSq = double.PositiveInfinity;
        for (int probe = 1; probe <= 7; probe++)
        {
            double p = System.Math.Clamp(laneLen * (probe / 8.0), minCenter, maxCenter);
            catalogs.MaritimeLanes.SampleLanePosition(laneIndex, p, reverse: false, out double pe, out double pn, out _, out _);
            double de = pe - queryCenterE;
            double dn = pn - queryCenterN;
            double dSq = de * de + dn * dn;
            if (dSq < bestCenterDistSq)
            {
                bestCenterDistSq = dSq;
                bestCenter = p;
            }
        }

        double centerProgress = System.Math.Clamp(bestCenter, minCenter, maxCenter);
        ConvoyFormationLayout layout = MaritimeConvoyFormation.ComputeConvoyLayout(
            merchantIdx.Count, maxMerchantLen, maxEscortLen, chWidth,
            catalogs.MaritimeLanes, laneIndex, centerProgress, _navWaterQuery, maxMerchantDraft);
        int cols = layout.Columns;
        int rows = layout.Rows;
        double colSpacingM = layout.ColumnSpacingM;
        double rowSpacingM = layout.RowSpacingM;
        double safeMaxLat = layout.SafeMaxLateralM;
        double halfFormationLen = rows * rowSpacingM * 0.5;
        minCenter = System.Math.Min(laneLen * 0.5, halfFormationLen + 900.0);
        maxCenter = System.Math.Max(minCenter, laneLen - halfFormationLen - 900.0);
        centerProgress = System.Math.Clamp(bestCenter, minCenter, maxCenter);
        double frontRowOff = ((rows - 1) * 0.5) * rowSpacingM;
        double rearRowOff = -frontRowOff;

        for (int m = 0; m < merchantIdx.Count; m++)
        {
            if (_maritimeSeededCruisingCount >= maxSeededCruising
                || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1
                || _maritimeActorCount >= MaxMaritimeActors)
            {
                break;
            }

            int row = m / cols;
            int col = m % cols;
            double colOffset = (col - (cols - 1) * 0.5) * colSpacingM;
            double rowOffset = frontRowOff - row * rowSpacingM;
            double progress = System.Math.Clamp(centerProgress + rowOffset, 200.0, System.Math.Max(200.0, laneLen - 200.0));
            double lateral = System.Math.Clamp(colOffset, -safeMaxLat, safeMaxLat);

            catalogs.MaritimeLanes.SampleLanePosition(
                laneIndex, progress, reverse: false,
                out double eastM, out double northM, out double courseRad, out _);
            if (!WithinRadius(eastM, northM, queryCenterE, queryCenterN, seedRadiusM))
            {
                continue;
            }

            RegisterCruisingMaritimeActor(
                laneIndex, resolvedFaction, laneLen, specs[merchantIdx[m]],
                progress, lateral, reverse: false,
                eastM + _maritimeOriginDeltaE, northM + _maritimeOriginDeltaN,
                courseRad, convoySpeedMs, isConvoy: true, externalMacro: rebasedOrigin);
            _maritimeSeededCruisingCount++;
        }

        for (int e = 0; e < escortIdx.Count; e++)
        {
            if (_maritimeSeededCruisingCount >= maxSeededCruising
                || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1
                || _maritimeActorCount >= MaxMaritimeActors)
            {
                break;
            }

            MaritimeConvoyFormation.GetEscortStationOffset(
                e, in layout, frontRowOff, rearRowOff, out double progressOffset, out double rawLat);

            double progress = System.Math.Clamp(centerProgress + progressOffset, 200.0, System.Math.Max(200.0, laneLen - 200.0));
            double lateral = System.Math.Clamp(rawLat, -safeMaxLat, safeMaxLat);
            catalogs.MaritimeLanes.SampleLanePosition(
                laneIndex, progress, reverse: false,
                out double eastM, out double northM, out double courseRad, out _);
            if (!WithinRadius(eastM, northM, queryCenterE, queryCenterN, seedRadiusM))
            {
                continue;
            }

            RegisterCruisingMaritimeActor(
                laneIndex, resolvedFaction, laneLen, specs[escortIdx[e]],
                progress, lateral, reverse: false,
                eastM + _maritimeOriginDeltaE, northM + _maritimeOriginDeltaN,
                courseRad, convoySpeedMs, isConvoy: true, externalMacro: rebasedOrigin);
            _maritimeSeededCruisingCount++;
        }
    }

    private void RegisterCruisingMaritimeActor(
        int laneIndex,
        TrafficFaction faction,
        double laneLen,
        MaritimeVesselSpec spec,
        double progress,
        double lateral,
        bool reverse,
        double eastM,
        double northM,
        double courseRad,
        double targetSpeedMs,
        bool isConvoy,
        bool externalMacro)
    {
        if (_trafficDirector is null)
        {
            return;
        }

        ulong actorId = _maritimeNextCruiseId++;
        var rec = new TrafficActorRecord
        {
            ActorId = actorId,
            RouteId = (uint)laneIndex,
            ArchetypeId = 1u,
            EastMeters = eastM,
            NorthMeters = northM,
            AltitudeMeters = 0,
            ProgressMeters = progress,
            SpeedCmS = (int)System.Math.Clamp(targetSpeedMs * 100.0, 100.0, 2000.0),
            Domain = TrafficDomain.Sea,
            Faction = faction,
            AliveMask = 1,
        };
        int dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: laneLen, headingRad: courseRad, externalMacro: externalMacro);
        _trafficDirector.SetActorReverse(dirIdx, reverse);

        _maritimeActors[_maritimeActorCount++] = new MaritimeActorMeta
        {
            ActorId = actorId,
            DirectorIndex = dirIdx,
            LaneIndex = laneIndex,
            BerthIndex = -1,
            Faction = faction,
            Spec = spec,
            LateralOffsetMeters = lateral,
            TargetSpeedMs = targetSpeedMs,
            IsDocked = false,
            IsConvoy = isConvoy,
            RebasedOrigin = externalMacro,
            Promoted = false,
            VesselSlot = -1,
            Follower = new MaritimeRouteFollowerState
            {
                LaneIndex = laneIndex,
                ProgressMeters = progress,
                LateralOffsetMeters = lateral,
                Reverse = reverse,
                IsDocked = false,
                TargetSpeedMs = targetSpeedMs,
            },
        };
    }

    private void SyncLivingWorldMaritimeBubble(double focusE, double focusN, bool force)
    {
        if (_trafficDirector is null || _lwCatalogs is null || _navWaterQuery is null || IsStagedMaritimeShowcase())
        {
            return;
        }

        if (_sim is not null)
        {
            EnsureLivingWorldMaritimeSeeded(focusE, focusN);
        }

        GetMaritimeTier0Budgets(GameSettings.TrafficDensity, out int activeCap, out int reservedCruising, out int reservedDocked);
        if (activeCap <= 0)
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

        // 3. Promote closest candidates up to density-scaled activeCap while reserving cruising vs docked quotas.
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

            if (_maritimeActors[bestMetaIdx].Promoted)
            {
                continue;
            }

            if (_maritimeActors[bestMetaIdx].IsConvoy && _maritimeActors[bestMetaIdx].LaneIndex >= 0)
            {
                if (!TryPromoteConvoyGroup(_maritimeActors[bestMetaIdx].LaneIndex, focusE, focusN, bestDistSq, activeCap, reservedDocked))
                {
                    continue;
                }
                continue;
            }

            bool isDocked = _maritimeActors[bestMetaIdx].IsDocked;
            if (_vessels.Count >= activeCap)
            {
                int victimSlot = FindMaritimeEvictionSlot(
                    focusE, focusN, bestDistSq, excludeLaneIndex: -1,
                    preferDockedVictim: isDocked, reservedCruising: reservedCruising, reservedDocked: reservedDocked);
                if (victimSlot < 0)
                {
                    continue;
                }

                DemoteMaritimeVesselSlot(victimSlot);
            }

            PromoteMaritimeActor(bestMetaIdx, activeCap);
        }
    }

    private int FindMaritimeEvictionSlot(
        double focusE,
        double focusN,
        double challengerDistSq,
        int excludeLaneIndex,
        bool preferDockedVictim,
        int reservedCruising,
        int reservedDocked)
    {
        int dockedActive = 0;
        int cruisingActive = 0;
        for (int s = 0; s < _vessels.Count; s++)
        {
            int m = _vesselToMetaIndex[s];
            if (m >= 0 && _maritimeActors[m].IsDocked) dockedActive++;
            else cruisingActive++;
        }

        int farthestSlot = -1;
        double farthestDistSq = 0.0;
        for (int s = 0; s < _vessels.Count; s++)
        {
            int mIdx = _vesselToMetaIndex[s];
            if (mIdx < 0)
            {
                continue;
            }

            if (excludeLaneIndex >= 0 && _maritimeActors[mIdx].LaneIndex == excludeLaneIndex)
            {
                continue;
            }

            bool slotDocked = _maritimeActors[mIdx].IsDocked;
            // Protect reserved cruising slots from being evicted by docked ships, and vice versa.
            if (preferDockedVictim && !slotDocked && cruisingActive <= reservedCruising)
            {
                continue;
            }
            if (!preferDockedVictim && slotDocked && dockedActive <= reservedDocked)
            {
                continue;
            }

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

        if (farthestSlot < 0)
        {
            return -1;
        }

        double bestDist = DeterministicMath.Sqrt(challengerDistSq);
        double farthestDist = DeterministicMath.Sqrt(farthestDistSq);
        return bestDist + MaritimeEvictMarginM < farthestDist ? farthestSlot : -1;
    }

    private bool TryPromoteConvoyGroup(
        int laneIndex,
        double focusE,
        double focusN,
        double leadDistSq,
        int activeCap,
        int reservedDocked)
    {
        if (_trafficDirector is null)
        {
            return false;
        }

        int needed = 0;
        for (int i = 0; i < _maritimeActorCount; i++)
        {
            ref MaritimeActorMeta meta = ref _maritimeActors[i];
            if (!meta.IsConvoy || meta.LaneIndex != laneIndex || meta.Promoted || meta.Spec is null)
            {
                continue;
            }

            if (!_trafficDirector.GetActor(meta.DirectorIndex).IsDead)
            {
                needed++;
            }
        }

        if (needed == 0)
        {
            return true;
        }

        while (_vessels.Count + needed > activeCap)
        {
            int victim = FindMaritimeEvictionSlot(
                focusE, focusN, leadDistSq, excludeLaneIndex: laneIndex,
                preferDockedVictim: false, reservedCruising: 0, reservedDocked: reservedDocked);
            if (victim < 0)
            {
                return false;
            }

            DemoteMaritimeVesselSlot(victim);
        }

        for (int i = 0; i < _maritimeActorCount && _vessels.Count < activeCap; i++)
        {
            ref MaritimeActorMeta meta = ref _maritimeActors[i];
            if (!meta.IsConvoy || meta.LaneIndex != laneIndex || meta.Promoted || meta.Spec is null)
            {
                continue;
            }

            if (_trafficDirector.GetActor(meta.DirectorIndex).IsDead)
            {
                continue;
            }

            PromoteMaritimeActor(i, activeCap);
        }

        return true;
    }

    private void PromoteMaritimeActor(int metaIdx, int activeCap)
    {
        if (_trafficDirector is null || _lwCatalogs is null || _navWaterQuery is null)
        {
            return;
        }

        ref MaritimeActorMeta meta = ref _maritimeActors[metaIdx];
        if (meta.Promoted || meta.Spec is null || _vessels.Count >= activeCap)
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

        var vessel = new MaritimeVesselSim((uint)meta.ActorId, meta.Spec, startE, startN, headingRad)
        {
            RuntimeFaction = MapTrafficFactionToVessel(meta.Faction),
        };
        if (meta.IsDocked)
        {
            var hold = new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0);
            vessel.Step(in hold, _navWaterQuery, _weatherPreset, LivingWorldSubStepSec);
        }
        else if (!meta.RebasedOrigin)
        {
            for (int w = 0; w < MaritimeWarmupSteps; w++)
            {
                MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(
                    vessel, _lwCatalogs.MaritimeLanes, ref meta.Follower, _navWaterQuery, MaritimeWarmupDtSec, hostileAircraftNearby: false);
                vessel.Step(in helm, _navWaterQuery, _weatherPreset, MaritimeWarmupDtSec);
            }
        }

        // Hand macro ownership to Tier-0 MaritimeVesselSim so WorldTrafficDirector never drifts it out of sync.
        _trafficDirector.TrySetExternalMacro(meta.DirectorIndex, true);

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
            else
            {
                // Lossless pose/route write-back into WorldTrafficDirector prevents teleport on re-promotion.
                int speedCmS = meta.IsDocked
                    ? 0
                    : (int)System.Math.Clamp(meta.TargetSpeedMs * 100.0, 100.0, 2000.0);
                uint routeId = meta.LaneIndex >= 0 ? (uint)meta.LaneIndex : uint.MaxValue;
                _trafficDirector.TrySetActorRouteState(
                    meta.DirectorIndex,
                    routeId,
                    meta.Follower.ProgressMeters,
                    meta.Follower.Reverse,
                    vessel.EastM,
                    vessel.NorthM,
                    (int)DeterministicMath.Floor(vessel.ElevationM),
                    vessel.HeadingRad,
                    speedCmS);

                bool damaged = vessel.Damage.TotalFlood01 > 0.01 || vessel.Damage.FireIntensity01 > 0.01;
                if (damaged)
                {
                    ushort dmgSummary = (ushort)System.Math.Clamp(
                        (int)((vessel.Damage.TotalFlood01 * 0.6 + vessel.Damage.FireIntensity01 * 0.4) * 65535.0),
                        0,
                        65535);
                    _trafficDirector.TrySyncActorDamage(meta.DirectorIndex, 1, dmgSummary, inCombat: false, (uint)_tick);
                }

                if (!meta.IsDocked && !meta.RebasedOrigin)
                {
                    _trafficDirector.TrySetExternalMacro(meta.DirectorIndex, false);
                }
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
                bool hostileAir = vessel.Spec.IsSubmarine
                    && IsHostileAircraftNearSubmarine(vessel.EastM, vessel.NorthM, meta.Faction, focus);
                MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(
                    vessel, _lwCatalogs.MaritimeLanes, ref meta.Follower, _navWaterQuery, stepDt, hostileAir, _vessels);
                vessel.Step(in helm, _navWaterQuery, _weatherPreset, stepDt);
            }

            if (vessel.State == SubmarineState.Sunk && _trafficDirector is not null)
            {
                _trafficDirector.MarkActorDead(meta.ActorId, (uint)_tick);
            }
        }
    }

    private bool IsHostileAircraftNearSubmarine(
        double subEastM,
        double subNorthM,
        TrafficFaction subFaction,
        in Vec3 playerFocusLocal)
    {
        const double alertRSq = SubmarineAircraftAlertRadiusM * SubmarineAircraftAlertRadiusM;
        bool subAxis = subFaction == TrafficFaction.Axis;
        bool subAllied = subFaction is TrafficFaction.Allies or TrafficFaction.Soviet;
        if (_sim is not null)
        {
            bool playerAxis = IronSkies.FlightModel.Combat.AircraftFactionResolver.IsAxisAircraft(_sim.Definition.Id);
            if ((subAxis && !playerAxis) || (subAllied && playerAxis))
            {
                double dx = playerFocusLocal.X - subEastM;
                double dy = playerFocusLocal.Y - subNorthM;
                if (dx * dx + dy * dy <= alertRSq)
                {
                    return true;
                }
            }
        }

        for (int i = 0; i < _enemies.Count; i++)
        {
            if (_enemies[i].Down) continue;
            bool eAxis = IronSkies.FlightModel.Combat.AircraftFactionResolver.IsAxisAircraft(_enemies[i].Sim.Definition.Id);
            if ((subAxis && eAxis) || (subAllied && !eAxis)) continue;
            Vec3 ep = ResolveAircraftPosLocal(_enemies[i].Sim.State.Position);
            double dx = ep.X - subEastM;
            double dy = ep.Y - subNorthM;
            if (dx * dx + dy * dy <= alertRSq)
            {
                return true;
            }
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Down) continue;
            bool bAxis = IronSkies.FlightModel.Combat.AircraftFactionResolver.IsAxisAircraft(_bombers[i].Sim.Definition.Id);
            if ((subAxis && bAxis) || (subAllied && !bAxis)) continue;
            Vec3 bp = ResolveAircraftPosLocal(_bombers[i].Sim.State.Position);
            double dx = bp.X - subEastM;
            double dy = bp.Y - subNorthM;
            if (dx * dx + dy * dy <= alertRSq)
            {
                return true;
            }
        }

        return false;
    }

    private static Vec3 ResolveAircraftPosLocal(Vec3 pos) => pos;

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
