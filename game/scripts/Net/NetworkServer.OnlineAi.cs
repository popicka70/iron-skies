using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Authoritative server orchestration for ADR-0063 Phase 2 (Spec 0128 + Spec 0073):
/// hosts <see cref="OnlineTaskGenerator"/>, <see cref="OnlineAiScaler"/>,
/// <see cref="OnlineGciDirector"/>, and task-bound <see cref="TrafficWorld"/> convoys,
/// enforcing strict per-coalition zero-spy-leak packet filtering.
/// </summary>
public sealed partial class NetworkServer
{
    public const int FirstAiCombatSlotId = 65;
    public const int LastAiCombatSlotId = 127;
    public const int MaxAiCombatSlots = 32;
    public const int MaxBroadcastEntities = 127;

    private const double OnlineAiDirectorTickIntervalSeconds = 1.0;
    private const double OnlineAiCapReplenishIntervalSeconds = 4.0;
    private const double OnlineAiStatsLogIntervalSeconds = 5.0;
    private const double OnlineConvoyPollIntervalSeconds = 1.0;

    private struct ActiveConvoyBinding
    {
        public bool Active;
        public uint TaskId;
        public TrafficDomain Domain;
        public string CoalitionId;
        public int LastDestroyedCount;
        public int TotalUnits;
        public bool IsFrontlineCas;
        public string SectorId;
        public string AttackingCoalitionId;
        public string LogisticsLinkId;
        public string DestinationAirfieldId;
    }

    private OnlineTaskGenerator? _onlineTaskGenerator;
    private OnlineAiScaler? _onlineAiScaler;
    private OnlineGciDirector? _onlineGciDirector;

    private readonly OnlineTaskSpawnRequest[] _taskSpawnScratch = new OnlineTaskSpawnRequest[16];
    private readonly OnlineTaskGciAlert[] _taskGciAlertScratch = new OnlineTaskGciAlert[16];
    private readonly OnlineTaskSectorShift[] _taskSectorShiftScratch = new OnlineTaskSectorShift[16];
    private readonly AaaRadarSiteState[] _gciRadarsScratch = new AaaRadarSiteState[128];
    private readonly GciAircraftContact[] _gciContactsScratch = new GciAircraftContact[128];
    private readonly OnlineGciBroadcast[] _gciBroadcastsScratch = new OnlineGciBroadcast[16];
    private readonly ActiveConvoyBinding[] _activeConvoyBindings = new ActiveConvoyBinding[32];

    private bool _onlineTasksDirty;
    private double _onlineAiDirectorAccum;
    private double _onlineAiCapAccum;
    private double _onlineAiStatsAccum;
    private double _onlineConvoyPollAccum;
    private double _onlineAiEmaTickMs;
    private int _onlineAiLastLoggedHumans = -1;
    private int _onlineAiLastLoggedCapBudget = -1;
    private int _onlineAiLastLoggedBomberBudget = -1;
    private bool _onlineTestSeadTriggered;
    private double _onlineTestElapsedSeconds;
    private int _onlineGciSentCount;
    private int _onlineGciRadarLostCount;

    private bool IsOnlineAiActive => _onlineDirector is not null && _onlineTaskGenerator is not null;

    private int EffectiveOnlineHumanCount
    {
        get
        {
            int overrideHumans = OnlineOpsConfig?.SimulatedHumanCountOverride ?? 0;
            if (overrideHumans > 0) return overrideHumans;
            int connected = TotalConnectedPlayerCount;
            return connected > _players.Count ? connected : _players.Count;
        }
    }

    private void InitOnlineAiSystems()
    {
        ResetOnlineAiCombatState();
        Array.Clear(_activeConvoyBindings);
        _onlineTaskGenerator = null;
        _onlineAiScaler = null;
        _onlineGciDirector = null;
        _onlineTasksDirty = false;
        _onlineAiDirectorAccum = 0.0;
        _onlineAiCapAccum = 0.0;
        _onlineAiStatsAccum = 0.0;
        _onlineConvoyPollAccum = 0.0;
        _onlineAiEmaTickMs = 0.0;
        _onlineAiLastLoggedHumans = -1;
        _onlineAiLastLoggedCapBudget = -1;
        _onlineAiLastLoggedBomberBudget = -1;
        _onlineTestSeadTriggered = false;
        _onlineTestElapsedSeconds = 0.0;
        _onlineGciSentCount = 0;
        _onlineGciRadarLostCount = 0;

        if (_onlineDirector is null) return;

        OperationDefinition op = _onlineDirector.Operation;
        AirfieldCatalog? afCatalog = OnlineOpsConfig?.AirfieldCatalog ?? Airfield.RegisteredCatalog;
        bool fastTimers = OnlineOpsConfig?.FastTestTimers ?? false;

        ulong? taskSeedOverride = _onlineDirector.CampaignMode == OnlineCampaignMode.Dynamic
            ? ComputeDynamicCycleTaskSeed()
            : null;
        _onlineTaskGenerator = new OnlineTaskGenerator(
            op,
            afCatalog,
            seedOverride: taskSeedOverride,
            defaultTaskDurationSeconds: fastTimers ? 300.0 : OnlineTaskGenerator.DefaultTaskDurationSeconds,
            playModeOverride: _onlineDirector.PlayMode,
            coopPlayerCoalitionIndex: _onlineDirector.CoopPlayerCoalitionIndex);
        _onlineAiScaler = new OnlineAiScaler(op, afCatalog);
        _onlineGciDirector = new OnlineGciDirector(
            op,
            minBroadcastIntervalSeconds: fastTimers ? 2.0 : OnlineGciDirector.DefaultMinBroadcastIntervalSeconds,
            maxBroadcastIntervalSeconds: fastTimers ? 3.0 : OnlineGciDirector.DefaultMaxBroadcastIntervalSeconds);
        InitOnlineActionRadio();

        int humans = EffectiveOnlineHumanCount;
        OnlineAiBudget initialBudget = _onlineAiScaler.Tick(
            0.0, humans, 0.0,
            _onlineDirector.PlayMode, _onlineDirector.MissionProfile, op.EffectiveAiTuning);
        DrainOnlineTaskQueues(allowAirSpawns: humans > 0);
        if (humans > 0)
        {
            ReplenishOnlineAiCapFlights(in initialBudget);
        }
        else
        {
            // Keep air tasks armed without spawning 6-DOF aircraft while idle (humans == 0);
            // ground TrafficWorld convoys are already spawned above and never shed on idle.
            _onlineTaskGenerator.RequeueActiveAirTaskSpawns();
        }

        LogOnlineTaskBoardSummary("init");
        LogOnlineAiBudgetIfChanged(humans, in initialBudget);
        _onlineTasksDirty = true;
    }

    private void ResetOnlineAiSystemsForRotation()
    {
        InitOnlineAiSystems();
    }

    private void ResetOnlineAiSystemsForDynamicCycle()
    {
        InitOnlineAiSystems();
    }

    private void TickOnlineAiDirector(double delta)
    {
        if (!IsOnlineAiActive || _onlineDirector is null || _onlineTaskGenerator is null || _onlineAiScaler is null)
        {
            return;
        }

        if (_onlineDirector.InDebrief)
        {
            return;
        }

        if (_players.Count > 0)
        {
            _onlineTestElapsedSeconds += delta;
        }
        _onlineAiDirectorAccum += delta;
        _onlineAiCapAccum += delta;
        _onlineConvoyPollAccum += delta;
        _onlineAiStatsAccum += delta;

        if (_onlineAiDirectorAccum >= OnlineAiDirectorTickIntervalSeconds)
        {
            double stepDt = _onlineAiDirectorAccum;
            _onlineAiDirectorAccum = 0.0;

            int humans = EffectiveOnlineHumanCount;
            if (humans <= 0 || _players.Count == 0)
            {
                ResetIdleOnlineAiTickEma();
            }

            OnlineAiBudget budget = _onlineAiScaler.Tick(
                stepDt, humans, _onlineAiEmaTickMs,
                _onlineDirector.PlayMode, _onlineDirector.MissionProfile, _onlineDirector.Operation.EffectiveAiTuning);
            LogOnlineAiBudgetIfChanged(humans, in budget);

            if (humans <= 0)
            {
                if (_onlineAiAircraft.Count > 0)
                {
                    ShedOnlineAiOverBudget(in budget, allowEngagedAndNonCap: true);
                    _onlineTaskGenerator.RequeueActiveAirTaskSpawns();
                }
                return;
            }

            OnlineTaskTickResult tickRes = _onlineTaskGenerator.Tick(stepDt);
            if ((tickRes.Events & (OnlineTaskTickEvents.TasksUpdated | OnlineTaskTickEvents.ReconTargetRevealed)) != 0)
            {
                _onlineTasksDirty = true;
            }

            bool canSpawnAir = budget.TotalCombatCap > 0;
            DrainOnlineTaskQueues(allowAirSpawns: canSpawnAir);
            if (!canSpawnAir)
            {
                _onlineTaskGenerator.RequeueActiveAirTaskSpawns();
            }

            bool hardOverload = _onlineAiEmaTickMs > OnlineAiScaler.HardOverloadTickMs;
            bool fastTimers = OnlineOpsConfig?.FastTestTimers ?? false;
            double capInterval = fastTimers ? 1.0 : OnlineAiCapReplenishIntervalSeconds;
            if (hardOverload && _onlineAiAircraft.Count > budget.TotalCombatCap)
            {
                ShedOnlineAiOverBudget(in budget, allowEngagedAndNonCap: true);
            }
            else if (_onlineAiCapAccum >= capInterval)
            {
                _onlineAiCapAccum = 0.0;
                ReplenishOnlineAiCapFlights(in budget);
            }

            StepOnlineGci(stepDt);
            MaybeRunOnlineTestSeadStrike();
        }

        if (_onlineConvoyPollAccum >= OnlineConvoyPollIntervalSeconds)
        {
            _onlineConvoyPollAccum = 0.0;
            SyncTrafficConvoysToTaskGenerator(attackerPeerId: 0);
        }

        if (_onlineAiStatsAccum >= OnlineAiStatsLogIntervalSeconds && (TotalConnectedPlayerCount > 0 || _onlineAiAircraft.Count > 0))
        {
            _onlineAiStatsAccum = 0.0;
            OnlineAiSlotCounts counts = CountActiveOnlineAiSlots();
            OnlineAiBudget cur = _onlineAiScaler.CurrentBudget;
            GD.Print(FormattableString.Invariant(
                $"[online-ai] humans={EffectiveOnlineHumanCount} active={_onlineAiAircraft.Count}/{cur.TotalCombatCap} cap={counts.ActiveCapFighters}/{cur.MaxCapFighters} bombers={counts.ActiveBomberRaidAircraft}/{cur.MaxBomberRaidAircraft} escorts={counts.ActiveEscortFighters}/{cur.MaxEscortFighters} recon={counts.ActiveReconAircraft}/{cur.MaxReconAircraft} gciSent={_onlineGciSentCount} radarLost={_onlineGciRadarLostCount} emaTickMs={_onlineAiEmaTickMs:F2}"));
        }
    }

    private void RecordOnlineAiTickDuration(double tickMs)
    {
        if (!double.IsFinite(tickMs) || tickMs < 0.0) return;
        _onlineAiEmaTickMs = _onlineAiEmaTickMs <= 0.0
            ? tickMs
            : (_onlineAiEmaTickMs * 0.90 + tickMs * 0.10);
    }

    private void DrainOnlineTaskQueues(bool allowAirSpawns = true)
    {
        if (_onlineTaskGenerator is null || _onlineDirector is null) return;

        int drainedSpawns;
        while ((drainedSpawns = _onlineTaskGenerator.DrainSpawnRequests(_taskSpawnScratch)) > 0)
        {
            for (int i = 0; i < drainedSpawns; i++)
            {
                HandleOnlineTaskSpawnRequest(in _taskSpawnScratch[i], allowAirSpawns);
            }
        }

        double drainedTickets = _onlineTaskGenerator.ApplyPendingTicketDrains(_onlineDirector);
        if (drainedTickets > 0.0)
        {
            _onlineTasksDirty = true;
        }

        int drainedShifts;
        while ((drainedShifts = _onlineTaskGenerator.DrainSectorShifts(_taskSectorShiftScratch)) > 0)
        {
            for (int i = 0; i < drainedShifts; i++)
            {
                ref readonly OnlineTaskSectorShift shift = ref _taskSectorShiftScratch[i];
                ApplySectorShiftOnServer(shift.SectorId, shift.AttackingCoalitionId, shift.ProgressDelta);
            }
        }

        int drainedGci;
        while ((drainedGci = _onlineTaskGenerator.DrainGciAlerts(_taskGciAlertScratch)) > 0)
        {
            for (int i = 0; i < drainedGci; i++)
            {
                ref readonly OnlineTaskGciAlert alert = ref _taskGciAlertScratch[i];
                OnlineGciBroadcast b = OnlineGciDirector.CreateTaskAssignedBroadcast(alert.CoalitionId, alert.SectorId);
                BroadcastGciToCoalition(in b);
            }
        }
    }

    private void HandleOnlineTaskSpawnRequest(in OnlineTaskSpawnRequest req, bool allowAirSpawns = true)
    {
        switch (req.SpawnKind)
        {
            case OnlineTaskSpawnKind.BomberRaid:
                if (allowAirSpawns) SpawnOnlineAiBomberPackage(in req);
                break;

            case OnlineTaskSpawnKind.GroundAttackRaid:
                if (allowAirSpawns) SpawnOnlineAiGroundAttackPackage(in req);
                break;

            case OnlineTaskSpawnKind.ReconFlight:
                if (allowAirSpawns) SpawnOnlineAiReconFlight(in req);
                break;

            case OnlineTaskSpawnKind.LogisticsConvoy:
                SpawnOnlineTaskConvoy(in req, isFrontlineCas: false);
                break;

            case OnlineTaskSpawnKind.FrontlineGroundBattle:
                SpawnOnlineTaskConvoy(in req, isFrontlineCas: true);
                break;
        }
    }

    private void SpawnOnlineTaskConvoy(in OnlineTaskSpawnRequest req, bool isFrontlineCas)
    {
        if (_trafficWorld is null || _onlineTaskGenerator is null) return;

        int freeSlot = -1;
        for (int i = 0; i < _activeConvoyBindings.Length; i++)
        {
            if (_activeConvoyBindings[i].Active && _activeConvoyBindings[i].TaskId == req.TaskId)
            {
                return;
            }

            if (freeSlot < 0 && !_activeConvoyBindings[i].Active)
            {
                freeSlot = i;
            }
        }

        if (freeSlot < 0) return;

        TrafficDomain domain = isFrontlineCas
            ? TrafficDomain.Road
            : ((req.TaskId % 3u) switch
            {
                0u => TrafficDomain.Rail,
                _ => TrafficDomain.Road,
            });
        string convoyCoalition = isFrontlineCas ? req.TargetCoalitionId : req.CoalitionId;
        double startLat = req.OriginLat;
        double startLon = req.OriginLon;
        double destLat = req.TargetLat;
        double destLon = req.TargetLon;
        if (isFrontlineCas)
        {
            // Short active combat patrol column across the contested frontline sector.
            startLat = req.OriginLat - 0.03;
            startLon = req.OriginLon - 0.04;
            destLat = req.TargetLat + 0.03;
            destLon = req.TargetLon + 0.04;
        }

        double speedMs = domain switch
        {
            TrafficDomain.Rail => 13.5,
            TrafficDomain.Sea => 6.5,
            _ => isFrontlineCas ? 6.0 : 10.5,
        };
        int unitCount = System.Math.Clamp(req.UnitCount > 0 ? req.UnitCount : 6, 2, 12);

        try
        {
            uint[] actorIds = _trafficWorld.SpawnTaskConvoy(
                req.TaskId, domain, convoyCoalition, startLat, startLon, destLat, destLon, unitCount, speedMs);
            _onlineTaskGenerator.BindTrafficGroup(req.TaskId, req.TaskId, actorIds.Length);
            string logisticsLinkId = string.Empty;
            string destAirfieldId = string.Empty;
            if (!isFrontlineCas)
            {
                NotifyOnlineLogisticsConvoyLaunched(
                    convoyCoalition, domain, req.TargetId, startLat, startLon, destLat, destLon, speedMs,
                    out logisticsLinkId, out destAirfieldId);
            }
            _activeConvoyBindings[freeSlot] = new ActiveConvoyBinding
            {
                Active = true,
                TaskId = req.TaskId,
                Domain = domain,
                CoalitionId = convoyCoalition,
                LastDestroyedCount = 0,
                TotalUnits = actorIds.Length,
                IsFrontlineCas = isFrontlineCas,
                SectorId = req.SectorId,
                AttackingCoalitionId = isFrontlineCas ? req.CoalitionId : req.TargetCoalitionId,
                LogisticsLinkId = logisticsLinkId,
                DestinationAirfieldId = destAirfieldId,
            };
            GD.Print(FormattableString.Invariant(
                $"[online-task] convoy_spawned task={req.TaskId} kind={(isFrontlineCas ? "cas_column" : "logistics")} coalition={convoyCoalition} domain={domain} units={actorIds.Length} sector={req.SectorId}"));
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[online-task] convoy spawn skipped for task={req.TaskId}: {ex.Message}");
        }
    }

    private void SyncTrafficConvoysToTaskGenerator(long attackerPeerId)
    {
        if (_trafficWorld is null || _onlineTaskGenerator is null || _onlineDirector is null) return;

        for (int i = 0; i < _activeConvoyBindings.Length; i++)
        {
            ref ActiveConvoyBinding binding = ref _activeConvoyBindings[i];
            if (!binding.Active) continue;

            TaskConvoyStatus status = _trafficWorld.GetTaskConvoyStatus(binding.TaskId);
            if (status.Total <= 0)
            {
                binding = default;
                continue;
            }

            int destroyed = System.Math.Max(0, status.Total - status.Alive);
            if (destroyed > binding.LastDestroyedCount)
            {
                int deltaDestroyed = destroyed - binding.LastDestroyedCount;
                binding.LastDestroyedCount = destroyed;

                if (attackerPeerId != 0)
                {
                    for (int k = 0; k < deltaDestroyed; k++)
                    {
                        _onlineDirector.RecordGroundKill(attackerPeerId, binding.CoalitionId);
                    }
                }

                if (binding.IsFrontlineCas)
                {
                    _onlineTaskGenerator.RecordFrontlineCasKill(
                        binding.AttackingCoalitionId, binding.SectorId, deltaDestroyed, _onlineDirector);
                    OnOnlineLogisticsFrontlineCasKills(binding.SectorId, deltaDestroyed);
                }
                else
                {
                    _onlineTaskGenerator.ReportConvoyDamage(binding.TaskId, destroyed, status.Total);
                }

                _onlineTasksDirty = true;
            }

            if (status.ArrivedAtDestination && !binding.IsFrontlineCas)
            {
                _onlineTaskGenerator.ReportConvoyArrived(binding.TaskId);
                OnOnlineLogisticsConvoyArrived(binding.CoalitionId, binding.DestinationAirfieldId, status.Alive, status.Total);
                binding = default;
                _onlineTasksDirty = true;
            }
            else if (!_onlineTaskGenerator.TryGetTaskMetadata(binding.TaskId, out OnlineTaskMetadata meta)
                || meta.Status != OnlineTaskStatus.Active)
            {
                binding = default;
            }
        }
    }

    private void UpdateOnlineTaskTelemetryForPeer(
        long peerId, ServerPlayer player, double latDeg, double lonDeg)
    {
        if (_onlineTaskGenerator is null || _onlineDirector is null) return;
        string peerCoalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
        if (string.IsNullOrEmpty(peerCoalition)) return;

        double aglM = player.Globe is { } flight
            ? flight.HeightAboveGround
            : player.Sim.State.Position.Z - (player.GlobeGround?.Surface ?? _map).HeightAt(
                player.Sim.State.Position.X, player.Sim.State.Position.Y);

        if (_onlineTaskGenerator.UpdatePeerTelemetry(peerId, peerCoalition, latDeg, lonDeg, aglM))
        {
            _onlineTasksDirty = true;
            GD.Print(FormattableString.Invariant(
                $"[online-task] recon_film_captured peer={peerId} coalition={peerCoalition} agl={aglM:F0}m"));
        }
    }

    private void NotifyOnlineTaskPeerSortieEnded(
        long peerId, SortieOutcomeKind outcome, bool verifiedFriendlyLanding)
    {
        if (_onlineTaskGenerator is null || _onlineDirector is null) return;
        string peerCoalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
        if (_onlineTaskGenerator.NotifyPeerSortieEnded(peerId, peerCoalition, outcome, verifiedFriendlyLanding))
        {
            _onlineTasksDirty = true;
            GD.Print(FormattableString.Invariant(
                $"[online-task] recon_revealed peer={peerId} coalition={peerCoalition}"));
        }
    }

    private OnlineObjectivePacket BuildCoalitionObjectivePacketForPeer(long peerId, out string peerCoalition)
    {
        peerCoalition = _onlineDirector?.Planeset.GetPeerCoalitionId(peerId) ?? string.Empty;
        if (_onlineDirector is null)
        {
            return new OnlineObjectivePacket(
                Array.Empty<OnlineCoalitionTickets>(),
                Array.Empty<OnlineStaticTargetStatus>(),
                Array.Empty<OnlineDynamicTaskSlot>());
        }

        return _onlineTaskGenerator is not null
            ? _onlineTaskGenerator.BuildCoalitionObjectivePacket(_onlineDirector, peerCoalition)
            : _onlineDirector.BuildObjectivePacket();
    }

    private void StepOnlineGci(double dt)
    {
        if (_onlineGciDirector is null || _onlineDirector is null) return;

        int radarCount = ExtractLiveEwrRadars(_gciRadarsScratch);
        int contactCount = CollectAirborneGciContacts(_gciContactsScratch);
        int emitted = _onlineGciDirector.Step(
            dt,
            _gciRadarsScratch.AsSpan(0, radarCount),
            _gciContactsScratch.AsSpan(0, contactCount),
            _gciBroadcastsScratch);

        for (int i = 0; i < emitted; i++)
        {
            BroadcastGciToCoalition(in _gciBroadcastsScratch[i]);
        }

        StepOnlineActionRadio(dt, contactCount);
    }

    private int ExtractLiveEwrRadars(Span<AaaRadarSiteState> dest)
    {
        if (_lwCatalogs is null || _lwAaa is null || _lwAaaSites.Length == 0 || _onlineDirector is null)
        {
            return 0;
        }

        return OnlineGciDirector.ExtractRadarStatesFromBattery(
            _lwCatalogs.Aaa,
            _lwAaa,
            _lwAaaSites,
            _lwAaaSiteElevations,
            _onlineDirector.Operation,
            dest);
    }

    private int CollectAirborneGciContacts(Span<GciAircraftContact> dest)
    {
        if (_onlineDirector is null || dest.IsEmpty) return 0;

        int count = 0;
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            if (count >= dest.Length || player.Sim.Destroyed || player.Sim.Health <= 0.0) continue;
            string coalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
            if (string.IsNullOrEmpty(coalition)) continue;

            GetPlayerGeodetic(player, out double lat, out double lon);
            double altMsl = player.Globe is { } gf ? gf.PositionMsl.Height : player.Sim.State.Position.Z;
            double aglM = ComputeServerAglMeters(
                player.Sim.State.Position, player.GlobeGround?.AirborneSurface ?? _map, player.Globe);
            double headingDeg = ComputeAircraftTrueHeadingDeg(player.Sim.State, player.Globe);
            double speedMs = player.Sim.State.VelocityEnu.Length;
            OnlineAiAircraftClass cls = OnlineAiScaler.ClassifyAircraft(player.Definition.Id);
            bool isBomber = cls is OnlineAiAircraftClass.HeavyBomber or OnlineAiAircraftClass.MediumBomber;

            dest[count++] = new GciAircraftContact(
                peerId, coalition, lat, lon, altMsl, aglM, headingDeg, speedMs, isBomber);
        }

        for (int i = 0; i < _onlineAiAircraft.Count && count < dest.Length; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Sim.Destroyed || ai.Sim.Health <= 0.0) continue;

            GetAiGeodetic(ai, out double lat, out double lon);
            double altMsl = ai.Globe is { } gf ? gf.PositionMsl.Height : ai.Sim.State.Position.Z;
            double aglM = ComputeServerAglMeters(
                ai.Sim.State.Position, _aiSharedGlobeGround?.AirborneSurface ?? _map, ai.Globe);
            double headingDeg = ComputeAircraftTrueHeadingDeg(ai.Sim.State, ai.Globe);
            double speedMs = ai.Sim.State.VelocityEnu.Length;
            bool isBomber = ai.Role == OnlineAiRole.BomberRaid;

            dest[count++] = new GciAircraftContact(
                -(long)ai.Id, ai.CoalitionId, lat, lon, altMsl, aglM, headingDeg, speedMs, isBomber);
        }

        return count;
    }

    private void BroadcastGciToCoalition(in OnlineGciBroadcast broadcast)
    {
        if (_onlineDirector is null || string.IsNullOrWhiteSpace(broadcast.RecipientCoalition))
        {
            return;
        }

        bool personalizeAirborne = broadcast.HasCentroid
            && broadcast.CalloutKind is OnlineGciCalloutKind.BanditVector or OnlineGciCalloutKind.BomberRaid;
        byte[]? sharedEncoded = null;
        int recipients = 0;
        int foreignSkipped = 0;
        int personalizedLogged = 0;
        foreach (long peerId in _onlineLobbyPeers.Keys)
        {
            string peerCoalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
            if (!string.Equals(peerCoalition, broadcast.RecipientCoalition, StringComparison.OrdinalIgnoreCase))
            {
                if (peerCoalition.Length > 0) foreignSkipped++;
                continue;
            }

            if (personalizeAirborne && IsPeerSpawnedForRelativeGci(peerId, out double pLat, out double pLon))
            {
                OnlineGciBroadcast personal = broadcast.ForPlayerPosition(pLat, pLon, bearingStepDeg: 5, rangeStepKm: 1);
                byte[] personalBytes = OnlineNetProtocol.EncodeGciVector(personal.ToPacket());
                _multiplayer.SendBytes(personalBytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
                _bytesThisSecond += personalBytes.Length;
                recipients++;
                personalizedLogged++;
                GD.Print(FormattableString.Invariant(
                    $"[online-gci] coalition={personal.RecipientCoalition} kind={personal.CalloutKind} sector={personal.SectorId} bearing={personal.BearingDeg} rangeKm={personal.RangeKm} angels={personal.AltitudeAngels} size={personal.ContactSize} site={personal.RadarSiteId} recipients=1 foreignSkipped={CountForeignOnlinePeers(personal.RecipientCoalition)}"));
                continue;
            }

            sharedEncoded ??= OnlineNetProtocol.EncodeGciVector(broadcast.ToPacket());
            _multiplayer.SendBytes(sharedEncoded, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            _bytesThisSecond += sharedEncoded.Length;
            recipients++;
        }

        _onlineGciSentCount++;
        if (broadcast.CalloutKind is OnlineGciCalloutKind.BanditVector or OnlineGciCalloutKind.BomberRaid && recipients > 0)
        {
            NotifyActionRadioCoalitionGciSent(broadcast.RecipientCoalition);
        }

        if (broadcast.CalloutKind == OnlineGciCalloutKind.RadarLost)
        {
            _onlineGciRadarLostCount++;
            GD.Print(FormattableString.Invariant(
                $"[online-gci] radar-lost coalition={broadcast.RecipientCoalition} site={broadcast.RadarSiteId} sector={broadcast.SectorId} recipients={recipients} foreignSkipped={foreignSkipped}"));
        }
        else if (personalizedLogged == 0 || recipients > personalizedLogged)
        {
            int sharedRecipients = recipients - personalizedLogged;
            GD.Print(FormattableString.Invariant(
                $"[online-gci] coalition={broadcast.RecipientCoalition} kind={broadcast.CalloutKind} sector={broadcast.SectorId} bearing={broadcast.BearingDeg} rangeKm={broadcast.RangeKm} angels={broadcast.AltitudeAngels} size={broadcast.ContactSize} site={broadcast.RadarSiteId} recipients={sharedRecipients} foreignSkipped={foreignSkipped}"));
        }
    }

    private void MaybeRunOnlineTestSeadStrike()
    {
        int targetSiteId = OnlineOpsConfig?.TestSeadSiteId ?? 0;
        if (_onlineTestSeadTriggered || targetSiteId <= 0 || _players.Count == 0 || _onlineTestElapsedSeconds < 5.0 || _lwAaa is null)
        {
            return;
        }

        int siteIdx = -1;
        for (int i = 0; i < _lwAaaSites.Length; i++)
        {
            if (_lwAaaSites[i].Id == targetSiteId)
            {
                siteIdx = i;
                break;
            }
        }

        if (siteIdx < 0) return;

        _onlineTestSeadTriggered = true;
        AaaSiteSpec spec = _lwAaaSites[siteIdx];
        Vec3 siteOrigin = _lwAaaOrigins[siteIdx];
        int ewrHits = 0;
        for (int u = 0; u < spec.Units.Length; u++)
        {
            if (!OnlineGciDirector.IsEwrEquipmentId(spec.Units[u].EquipmentId)) continue;
            Vec3 unitLocal = new(
                siteOrigin.X + spec.Units[u].OffsetEastM,
                siteOrigin.Y + spec.Units[u].OffsetNorthM,
                siteOrigin.Z);
            Vec3 detPos = IsGlobe && GlobeOrigin is not null
                ? new GlobeNavigation(GlobeOrigin).GridToEcef(unitLocal)
                : unitLocal;
            var det = new DetonationEvent(
                detPos, 80.0, 500.0, WarheadClass.GeneralPurpose,
                ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass);
            ForwardLivingWorldDetonation(in det, attackerPeerId: 0);
            ewrHits++;
        }

        GD.Print(FormattableString.Invariant(
            $"[online-gci] test-sead-strike site={targetSiteId} ewrUnitsHit={ewrHits}"));
        // Step GCI immediately so RadarLost fires and blind-zone status is updated.
        StepOnlineGci(0.1);
    }

    private void ApplySectorShiftOnServer(string sectorId, string attackingCoalitionId, double progressDelta)
    {
        if (_onlineDirector is null || string.IsNullOrWhiteSpace(sectorId)) return;
        ReadOnlySpan<SectorControlState> sectors = _onlineDirector.Sectors;
        for (int i = 0; i < sectors.Length; i++)
        {
            if (!string.Equals(sectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase)) continue;
            ref readonly SectorControlState s = ref sectors[i];
            if (string.Equals(s.OwnerCoalitionId, attackingCoalitionId, StringComparison.OrdinalIgnoreCase))
            {
                double next = DeterministicMath.Clamp(s.CaptureProgress + progressDelta, 0.0, 100.0);
                _onlineDirector.SetSectorState(s.Id, s.OwnerCoalitionId, next, contested: next < 100.0);
            }
            else
            {
                double rem = s.CaptureProgress - progressDelta;
                if (rem <= 0.0)
                {
                    _onlineDirector.CaptureSector(
                        s.Id, attackingCoalitionId, out _,
                        captureProgress: DeterministicMath.Clamp(-rem + 25.0, 25.0, 100.0), contested: true);
                    OnOnlineLogisticsSectorFlipped();
                    SyncOnlineAaaSiteFactions();
                }
                else
                {
                    _onlineDirector.SetSectorState(s.Id, s.OwnerCoalitionId, rem, contested: true);
                }
            }

            return;
        }
    }

    private void LogOnlineTaskBoardSummary(string phase)
    {
        if (_onlineTaskGenerator is null || _onlineDirector is null) return;
        OperationDefinition op = _onlineDirector.Operation;
        int c0 = op.Coalitions.Length > 0 ? _onlineTaskGenerator.GetActiveTaskCount(op.Coalitions[0].Id) : 0;
        int c1 = op.Coalitions.Length > 1 ? _onlineTaskGenerator.GetActiveTaskCount(op.Coalitions[1].Id) : 0;
        string id0 = op.Coalitions.Length > 0 ? op.Coalitions[0].Id : "c0";
        string id1 = op.Coalitions.Length > 1 ? op.Coalitions[1].Id : "c1";
        GD.Print(FormattableString.Invariant(
            $"[online-tasks] phase={phase} {id0}={c0} {id1}={c1} convoys={_trafficWorld?.TaskConvoyCount ?? 0}"));
    }

    private void LogOnlineAiBudgetIfChanged(int humans, in OnlineAiBudget budget)
    {
        if (humans == _onlineAiLastLoggedHumans
            && budget.MaxCapFighters == _onlineAiLastLoggedCapBudget
            && budget.MaxBomberRaidAircraft == _onlineAiLastLoggedBomberBudget)
        {
            return;
        }

        _onlineAiLastLoggedHumans = humans;
        _onlineAiLastLoggedCapBudget = budget.MaxCapFighters;
        _onlineAiLastLoggedBomberBudget = budget.MaxBomberRaidAircraft;
        GD.Print(FormattableString.Invariant(
            $"[online-ai] budget humans={humans} cap={budget.MaxCapFighters} bombers={budget.MaxBomberRaidAircraft} escorts={budget.MaxEscortFighters} recon={budget.MaxReconAircraft} total={budget.TotalCombatCap}"));
    }

    private static double ComputeAircraftTrueHeadingDeg(in AircraftState state, GlobeFlight? globe)
    {
        if (globe is not null)
        {
            return NormalizeHeadingDegrees(globe.TrueHeading / GlobeGeodesy.Degrees);
        }

        Vec3 fwd = state.Orientation.Rotate(Vec3.UnitX);
        double rad = DeterministicMath.Atan2(fwd.X, fwd.Y);
        return NormalizeHeadingDegrees(rad / DeterministicMath.DegToRad);
    }

    private static double NormalizeHeadingDegrees(double deg)
    {
        if (!double.IsFinite(deg)) return 0.0;
        double n = deg % 360.0;
        return n < 0.0 ? n + 360.0 : n;
    }

    private void SpawnOnlineAiBomberPackage(in OnlineTaskSpawnRequest req)
    {
        if (_onlineAiScaler is null || _onlineDirector is null) return;
        OnlineAiBudget budget = _onlineAiScaler.CurrentBudget;
        OnlineAiSlotCounts counts = CountActiveOnlineAiSlots();
        OnlineAiRoleDeficits deficits = OnlineAiScaler.ComputeDeficits(in budget, in counts);

        int bomberCount = System.Math.Min(req.UnitCount > 0 ? req.UnitCount : 4, deficits.BomberDeficit);
        if (bomberCount > 0)
        {
            SpawnOnlineAiFlight(
                OnlineAiRole.BomberRaid, req.CoalitionId, req.TargetLat, req.TargetLon,
                bomberCount, req.TaskId, req.PairedTaskId);
        }

        int desiredEscorts = _onlineDirector.MissionProfile switch
        {
            OnlineMissionProfile.BomberSwarmDefense => 3,
            OnlineMissionProfile.BlitzWaveDefense => 1,
            _ => 2,
        };
        int escortCount = System.Math.Min(desiredEscorts, deficits.EscortDeficit);
        if (escortCount > 0)
        {
            SpawnOnlineAiFlight(
                OnlineAiRole.EscortFighter, req.CoalitionId, req.TargetLat, req.TargetLon,
                escortCount, req.TaskId, req.PairedTaskId);
        }
    }

    private void SpawnOnlineAiReconFlight(in OnlineTaskSpawnRequest req)
    {
        if (_onlineAiScaler is null || _onlineDirector is null) return;
        OnlineAiBudget budget = _onlineAiScaler.CurrentBudget;
        OnlineAiSlotCounts counts = CountActiveOnlineAiSlots();
        OnlineAiRoleDeficits deficits = OnlineAiScaler.ComputeDeficits(in budget, in counts);
        if (deficits.ReconDeficit <= 0) return;

        SpawnOnlineAiFlight(OnlineAiRole.Recon, req.CoalitionId, req.TargetLat, req.TargetLon, 1, req.TaskId, 0u);
    }

    private void ReplenishOnlineAiCapFlights(in OnlineAiBudget budget)
    {
        if (_onlineAiScaler is null || _onlineDirector is null) return;
        OnlineAiSlotCounts counts = CountActiveOnlineAiSlots();
        if (counts.ActiveCapFighters > budget.MaxCapFighters)
        {
            DespawnIdleCapOverBudget(budget.MaxCapFighters);
            counts = CountActiveOnlineAiSlots();
        }
        if (counts.ActiveCapFighters >= budget.MaxCapFighters) return;

        OperationDefinition op = _onlineDirector.Operation;
        int colCount = op.Coalitions.Length;
        int totalHumans = EffectiveOnlineHumanCount;
        for (int c = 0; c < colCount; c++)
        {
            string colId = op.Coalitions[c].Id;
            int colHumans = _onlineDirector.Planeset.GetCoalitionPlayerCount(c);
            int quota = OnlineAiScaler.GetCoalitionCapQuota(
                in budget, c, colCount, colHumans, totalHumans,
                _onlineDirector.PlayMode, _onlineDirector.CoopPlayerCoalitionIndex);
            int needed = quota - CountActiveCoalitionRole(colId, OnlineAiRole.CapFighter);
            if (needed <= 0) continue;

            int batch = needed >= 2 ? 2 : 1;
            PickCapPatrolTarget(op, c, out double targetLat, out double targetLon);
            SpawnOnlineAiFlight(OnlineAiRole.CapFighter, colId, targetLat, targetLon, batch, taskId: 0u, pairedTaskId: 0u);
        }
    }

    private void PickCapPatrolTarget(OperationDefinition op, int coalitionIndex, out double lat, out double lon)
    {
        lat = op.AoBounds.CenterLat;
        lon = op.AoBounds.CenterLon;
        bool focusHotSector = ((_nextAiFlightId + (uint)coalitionIndex) & 1u) == 0u;
        if (!focusHotSector || !TryPickHotSectorNearEnemyHumans(op, coalitionIndex, out lat, out lon))
        {
            int contestedCount = 0;
            for (int i = 0; i < op.Sectors.Length; i++) if (op.Sectors[i].Contested) contestedCount++;
            if (contestedCount > 0)
            {
                int pick = (int)((_nextAiFlightId + (uint)coalitionIndex) % (uint)contestedCount);
                int seen = 0;
                for (int i = 0; i < op.Sectors.Length; i++)
                {
                    if (!op.Sectors[i].Contested) continue;
                    if (seen++ == pick) { lat = op.Sectors[i].Lat; lon = op.Sectors[i].Lon; break; }
                }
            }
        }

        if (_onlineDirector is not null)
        {
            OnlineSpawnProtection.AdjustCapPatrolPointAwayFromEnemyAirfields(
                op, _onlineDirector.Planeset, OnlineOpsConfig?.AirfieldCatalog, coalitionIndex,
                lat, lon, out lat, out lon);
        }
    }

    private bool IsHumanProtectedOnFriendlyAirfield(ServerPlayer human, int humanCoalitionIndex)
    {
        if (_onlineDirector is null || humanCoalitionIndex < 0) return false;
        GetPlayerGeodetic(human, out double latDeg, out double lonDeg);
        double agl = ComputePlayerAglMeters(human);
        double speedMs = human.Sim.State.VelocityEnu.Length;
        return OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            _onlineDirector.Operation, _onlineDirector.Planeset, OnlineOpsConfig?.AirfieldCatalog,
            humanCoalitionIndex, latDeg, lonDeg, agl, speedMs);
    }

    private double ComputePlayerAglMeters(ServerPlayer human)
    {
        if (human.Globe is { } globe) return globe.HeightAboveGround;
        IGroundSurface ground = human.GlobeGround?.Surface ?? _map;
        return human.Sim.State.Position.Z - ground.HeightAt(human.Sim.State.Position.X, human.Sim.State.Position.Y);
    }

    private PolicyNetwork? GetOrLoadFighterPolicy()
    {
        if (_fighterPolicyLoadAttempted) return _cachedFighterPolicy;
        _fighterPolicyLoadAttempted = true;
        try
        {
            string globalPath = ProjectSettings.GlobalizePath(DefaultFighterPolicyPath);
            if (System.IO.File.Exists(globalPath)) _cachedFighterPolicy = PolicyNetwork.Load(globalPath);
            else if (FileAccess.FileExists(DefaultFighterPolicyPath))
            {
                byte[] bytes = FileAccess.GetFileAsBytes(DefaultFighterPolicyPath);
                if (bytes.Length > 0) _cachedFighterPolicy = PolicyNetwork.FromBytes(bytes);
            }
            if (_cachedFighterPolicy is not null && !_aiCombatResourcesLogged)
            {
                _aiCombatResourcesLogged = true;
                GD.Print($"[online-ai] loaded LearnedPilot policy ({_cachedFighterPolicy.ObsDim}->{_cachedFighterPolicy.ActDim}) from {DefaultFighterPolicyPath}");
            }
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[online-ai] Could not load {DefaultFighterPolicyPath}: {ex.Message}; using PursuitPilot fallback");
        }
        return _cachedFighterPolicy;
    }

    private FormationCatalog? GetOrLoadFormationCatalog()
    {
        if (_formationCatalogLoadAttempted) return _cachedFormationCatalog;
        _formationCatalogLoadAttempted = true;
        try
        {
            if (FileAccess.FileExists(FormationsCatalogPath))
                _cachedFormationCatalog = FormationCatalog.Parse(FileAccess.GetFileAsString(FormationsCatalogPath));
        }
        catch (Exception ex) { GD.PushWarning($"[online-ai] Could not load {FormationsCatalogPath}: {ex.Message}"); }
        return _cachedFormationCatalog;
    }

    private static FormationGeometry? BuildFormationGeometryForRole(
        FormationCatalog? catalog, OnlineAiRole role, string coalitionId, int size, double wingSpanM, ulong seed)
    {
        if (catalog is null || size <= 1) return null;
        string templateId = role switch
        {
            OnlineAiRole.BomberRaid => "combat-box",
            _ when size == 2 => "rotte",
            _ when size == 3 => "vic",
            _ => string.Equals(coalitionId, "axis", StringComparison.OrdinalIgnoreCase) ? "schwarm" : "finger-four",
        };
        try { return catalog.CreateGeometry(templateId, size, wingSpanM, seed); }
        catch { return null; }
    }

    private FormationRouteWaypoint[] BuildFormationRoute(TerrainOrigin origin, ReadOnlySpan<OnlineAiWaypoint> wps)
    {
        var route = new FormationRouteWaypoint[wps.Length];
        for (int i = 0; i < wps.Length; i++)
        {
            Vec3 pos;
            if (IsGlobe)
            {
                pos = GlobeNavigation.Encode(GlobeGeodesy.Geodetic.FromDegrees(wps[i].Lat, wps[i].Lon, wps[i].AltitudeM));
            }
            else
            {
                GlobeGeodesy.Utm utm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(wps[i].Lat, wps[i].Lon));
                pos = new Vec3(utm.East - origin.Easting, utm.North - origin.Northing, wps[i].AltitudeM);
            }
            route[i] = new FormationRouteWaypoint(pos, DeterministicMath.Clamp(wps[i].AirspeedMs, 75.0, 220.0), ClimbRateMs: 6.0);
        }
        return route;
    }
}
