using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Server-authoritative orchestration for Spec 0147 occasional per-player action radio guidance
/// (<see cref="OnlineActionRadioDirector"/>), on-demand pilot <c>RequestVector</c> responses,
/// player-relative radar GCI bearing/range delivery, and hot-sector AI CAP focus.
/// </summary>
public sealed partial class NetworkServer
{
    private OnlineActionRadioDirector? _onlineActionRadioDirector;
    private readonly ActionRadioPilotState[] _actionPilotsScratch = new ActionRadioPilotState[MaxPlayers];
    private readonly ActionRadioObjectiveCandidate[] _actionObjectivesScratch = new ActionRadioObjectiveCandidate[96];
    private readonly ActionRadioPeerVector[] _actionVectorsScratch = new ActionRadioPeerVector[MaxPlayers];
    private readonly OnlineDynamicTaskSlot[] _actionTasksScratch = new OnlineDynamicTaskSlot[OnlineNetProtocol.MaxDynamicTasks];
    private int _onlineActionRadioSentCount;

    private void InitOnlineActionRadio()
    {
        _onlineActionRadioDirector = null;
        _onlineActionRadioSentCount = 0;
        if (_onlineDirector is null) return;

        bool fastTimers = OnlineOpsConfig?.FastTestTimers ?? false;
        _onlineActionRadioDirector = new OnlineActionRadioDirector(
            _onlineDirector.Operation,
            welcomeDelayOverrideSeconds: fastTimers ? 2.0 : null,
            periodicIntervalOverrideSeconds: fastTimers ? 4.0 : null,
            manualCooldownOverrideSeconds: fastTimers ? 1.0 : null);
    }

    private void StepOnlineActionRadio(double dt, int contactCount)
    {
        if (_onlineActionRadioDirector is null || _onlineDirector is null || _players.Count == 0)
            return;

        int pilotCount = CollectActionRadioPilots(_actionPilotsScratch);
        if (pilotCount == 0) return;

        int objectiveCount = CollectActionRadioObjectives(_actionObjectivesScratch);
        int emitted = _onlineActionRadioDirector.Step(
            dt,
            _actionPilotsScratch.AsSpan(0, pilotCount),
            _gciContactsScratch.AsSpan(0, contactCount),
            _actionObjectivesScratch.AsSpan(0, objectiveCount),
            _onlineGciDirector,
            _actionVectorsScratch);

        for (int i = 0; i < emitted; i++)
        {
            SendActionRadioVectorToPeer(in _actionVectorsScratch[i]);
        }
    }

    private void HandleOnlineRequestVector(long peerId)
    {
        if (_onlineActionRadioDirector is null || _onlineDirector is null)
            return;
        if (!_players.TryGetValue(peerId, out ServerPlayer? player) || player.Sim.Destroyed || player.Sim.Health <= 0.0)
            return;
        if (!TryBuildActionRadioPilotState(peerId, player, out ActionRadioPilotState pilot))
            return;

        int contactCount = CollectAirborneGciContacts(_gciContactsScratch);
        int objectiveCount = CollectActionRadioObjectives(_actionObjectivesScratch);
        if (_onlineActionRadioDirector.TryRequestImmediateVector(
                in pilot,
                _gciContactsScratch.AsSpan(0, contactCount),
                _actionObjectivesScratch.AsSpan(0, objectiveCount),
                _onlineGciDirector,
                out ActionRadioPeerVector result,
                out double cooldownRemainingS))
        {
            SendActionRadioVectorToPeer(in result);
        }
        else if (cooldownRemainingS > 0.0)
        {
            GD.Print(FormattableString.Invariant(
                $"[online-radio-guide] request_throttled peer={peerId} cooldown={cooldownRemainingS:F1}s"));
        }
    }

    private void NotifyActionRadioPeerRemoved(long peerId)
    {
        _onlineActionRadioDirector?.RemovePeer(peerId);
    }

    private void NotifyActionRadioCoalitionGciSent(string coalitionId)
    {
        _onlineActionRadioDirector?.NotifyCoalitionRadioDelivered(coalitionId);
    }

    private bool IsPeerAirborneForRelativeGci(long peerId, out double latDeg, out double lonDeg)
    {
        latDeg = 0.0;
        lonDeg = 0.0;
        if (!_players.TryGetValue(peerId, out ServerPlayer? player) || player.Sim.Destroyed || player.Sim.Health <= 0.0)
            return false;

        bool airGateSpawn = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby) && lobby.AirborneSpawn;
        double aglM = ComputePlayerAglMeters(player);
        double speedMs = player.Sim.State.VelocityEnu.Length;
        if (!airGateSpawn && aglM < OnlineActionRadioDirector.MinAirborneAglMeters && speedMs < OnlineActionRadioDirector.MinAirborneSpeedMs)
            return false;

        GetPlayerGeodetic(player, out latDeg, out lonDeg);
        return true;
    }

    private void SendActionRadioVectorToPeer(in ActionRadioPeerVector vector)
    {
        if (!_players.ContainsKey(vector.PeerId) || !_onlineLobbyPeers.ContainsKey(vector.PeerId))
            return;

        byte[] encoded = OnlineNetProtocol.EncodeGciVector(vector.Broadcast.ToPacket());
        _multiplayer.SendBytes(encoded, (int)vector.PeerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        _bytesThisSecond += encoded.Length;
        _onlineActionRadioSentCount++;

        OnlineGciBroadcast b = vector.Broadcast;
        int foreignCount = CountForeignOnlinePeers(vector.RecipientCoalition);
        GD.Print(FormattableString.Invariant(
            $"[online-radio-guide] peer={vector.PeerId} coalition={vector.RecipientCoalition} kind={b.CalloutKind} sector={b.SectorId} bearing={b.BearingDeg} rangeKm={b.RangeKm} angels={b.AltitudeAngels} size={b.ContactSize} site={b.RadarSiteId} manual={vector.IsManualResponse} foreignSkipped={foreignCount}"));

        if (b.CalloutKind is OnlineGciCalloutKind.BanditVector or OnlineGciCalloutKind.BomberRaid)
        {
            GD.Print(FormattableString.Invariant(
                $"[online-gci] coalition={vector.RecipientCoalition} kind={b.CalloutKind} sector={b.SectorId} bearing={b.BearingDeg} rangeKm={b.RangeKm} angels={b.AltitudeAngels} size={b.ContactSize} site={b.RadarSiteId} recipients=1 foreignSkipped={foreignCount}"));
        }
    }

    private int CountForeignOnlinePeers(string coalitionId)
    {
        if (_onlineDirector is null) return 0;
        int foreign = 0;
        foreach (long peerId in _onlineLobbyPeers.Keys)
        {
            string pc = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
            if (pc.Length > 0 && !string.Equals(pc, coalitionId, StringComparison.OrdinalIgnoreCase))
                foreign++;
        }
        return foreign;
    }

    private int CollectActionRadioPilots(Span<ActionRadioPilotState> dest)
    {
        int count = 0;
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            if (count >= dest.Length || player.Sim.Destroyed || player.Sim.Health <= 0.0) continue;
            if (TryBuildActionRadioPilotState(peerId, player, out ActionRadioPilotState pilot))
                dest[count++] = pilot;
        }
        return count;
    }

    private bool TryBuildActionRadioPilotState(long peerId, ServerPlayer player, out ActionRadioPilotState state)
    {
        state = default;
        if (_onlineDirector is null) return false;
        string coalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
        if (string.IsNullOrEmpty(coalition)) return false;

        GetPlayerGeodetic(player, out double lat, out double lon);
        double altMsl = player.Globe is { } gf ? gf.PositionMsl.Height : player.Sim.State.Position.Z;
        double aglM = ComputePlayerAglMeters(player);
        double speedMs = player.Sim.State.VelocityEnu.Length;
        OnlineAiAircraftClass cls = OnlineAiScaler.ClassifyAircraft(player.Definition.Id);
        bool airSpawn = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby) && lobby.AirborneSpawn;

        state = new ActionRadioPilotState(peerId, coalition, lat, lon, altMsl, aglM, speedMs, cls, airSpawn);
        return true;
    }

    private int CollectActionRadioObjectives(Span<ActionRadioObjectiveCandidate> dest)
    {
        if (_onlineDirector is null || dest.IsEmpty) return 0;

        OperationDefinition op = _onlineDirector.Operation;
        int written = 0;

        // 1. Active coalition dynamic tasks (strictly scoped to each task's own coalition).
        if (_onlineTaskGenerator is not null)
        {
            for (int c = 0; c < op.Coalitions.Length && written < dest.Length; c++)
            {
                string cid = op.Coalitions[c].Id;
                int tCount = _onlineTaskGenerator.CopyCoalitionDynamicTasks(cid, _actionTasksScratch);
                for (int t = 0; t < tCount && written < dest.Length; t++)
                {
                    ref readonly OnlineDynamicTaskSlot slot = ref _actionTasksScratch[t];
                    if ((OnlineTaskStatus)slot.Status != OnlineTaskStatus.Active) continue;
                    OnlineTaskKind kind = (OnlineTaskKind)slot.Kind;
                    (OnlineGciCalloutKind callout, int prio) = kind switch
                    {
                        OnlineTaskKind.BomberStreamIntercept => (OnlineGciCalloutKind.PatrolVector, 5),
                        OnlineTaskKind.BomberStreamEscort => (OnlineGciCalloutKind.PatrolVector, 4),
                        OnlineTaskKind.AirSuperiorityCap => (OnlineGciCalloutKind.PatrolVector, 3),
                        OnlineTaskKind.FrontlineCas => (OnlineGciCalloutKind.StrikeVector, 5),
                        OnlineTaskKind.LogisticsInterdiction => (OnlineGciCalloutKind.StrikeVector, 4),
                        OnlineTaskKind.AerialRecon => (OnlineGciCalloutKind.StrikeVector, 3),
                        _ => (OnlineGciCalloutKind.PatrolVector, 2),
                    };

                    string secId = string.Empty;
                    if (_onlineTaskGenerator.TryGetTaskMetadata(slot.TaskId, out OnlineTaskMetadata meta))
                        secId = meta.SectorId;

                    dest[written++] = new ActionRadioObjectiveCandidate(cid, callout, secId, slot.Lat, slot.Lon, prio);
                }
            }
        }

        // 2. Intact enemy static strategic/bridge/depot targets for strike/bomber guidance.
        ReadOnlySpan<StaticTargetState> staticTargets = _onlineDirector.StaticTargets;
        for (int i = 0; i < staticTargets.Length && written < dest.Length; i++)
        {
            ref readonly StaticTargetState t = ref staticTargets[i];
            if (t.Destroyed) continue;
            for (int c = 0; c < op.Coalitions.Length && written < dest.Length; c++)
            {
                string cid = op.Coalitions[c].Id;
                if (string.Equals(cid, t.OwnerCoalitionId, StringComparison.OrdinalIgnoreCase)) continue;
                dest[written++] = new ActionRadioObjectiveCandidate(
                    cid, OnlineGciCalloutKind.StrikeVector, t.SectorId, t.Lat, t.Lon, Priority: 2);
            }
        }

        // 3. Friendly airfields needing resupply & softened paratroop drop zones for transport sorties.
        for (int a = 0; a < op.Airfields.Length && written < dest.Length; a++)
        {
            int readiness = _onlineDirector.Planeset.GetAirfieldReadinessPercent(a);
            if (readiness >= 90) continue;
            string col = _onlineDirector.Planeset.GetAirfieldCoalitionId(a);
            var (afLat, afLon, _) = _onlineDirector.SpawnSlots.GetAirfieldCenter(a);
            dest[written++] = new ActionRadioObjectiveCandidate(
                col, OnlineGciCalloutKind.SupplyVector, op.Airfields[a].AirfieldId, afLat, afLon,
                Priority: readiness < 50 ? 5 : 3);
        }

        ReadOnlySpan<SectorControlState> sectors = _onlineDirector.Sectors;
        for (int s = 0; s < sectors.Length && written < dest.Length; s++)
        {
            ref readonly SectorControlState sec = ref sectors[s];
            if (sec.GarrisonStrengthPercent > OnlineTransportModel.MaxParatroopSectorGarrisonPercent) continue;
            for (int c = 0; c < op.Coalitions.Length && written < dest.Length; c++)
            {
                string cid = op.Coalitions[c].Id;
                if (string.Equals(cid, sec.OwnerCoalitionId, StringComparison.OrdinalIgnoreCase) && !sec.Contested)
                    continue;
                dest[written++] = new ActionRadioObjectiveCandidate(
                    cid, OnlineGciCalloutKind.SupplyVector, sec.Id, sec.Lat, sec.Lon, Priority: 4);
            }
        }

        return written;
    }

    /// <summary>
    /// Resolves the pace-calibrated AI fighter engagement range (18 km Fast / 15 km Medium / 12 km LongTerm).
    /// </summary>
    private double ActiveAiEngageRadiusMeters =>
        _onlineDirector is not null
            ? OnlineMissionModeHelpers.GetActionRadioCadence(_onlineDirector.MissionPace).AiEngageRadiusMeters
            : AiEngageRadiusMeters;

    /// <summary>
    /// Attempts to pick the contested frontline sector nearest to an active opposing airborne human pilot
    /// so AI CAP fights stay reachable instead of orbiting empty distant map corners (still strictly clamped
    /// clear of enemy airfields by <see cref="OnlineSpawnProtection"/>).
    /// </summary>
    private bool TryPickHotSectorNearEnemyHumans(
        OperationDefinition op,
        int aiCoalitionIndex,
        out double lat,
        out double lon)
    {
        lat = 0.0;
        lon = 0.0;
        if (_onlineDirector is null || _players.Count == 0 || op.Sectors.Length == 0)
            return false;

        double sumLat = 0.0, sumLon = 0.0;
        int enemyHumans = 0;
        foreach ((long peerId, ServerPlayer human) in _players)
        {
            if (human.Sim.Destroyed || human.Sim.Health <= 0.0) continue;
            int humanCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerId);
            if (humanCol < 0 || humanCol == aiCoalitionIndex) continue;
            if (IsHumanProtectedOnFriendlyAirfield(human, humanCol)) continue;
            GetPlayerGeodetic(human, out double hLat, out double hLon);
            sumLat += hLat;
            sumLon += hLon;
            enemyHumans++;
        }

        if (enemyHumans == 0) return false;
        double meanLat = sumLat / enemyHumans;
        double meanLon = sumLon / enemyHumans;

        int bestIdx = -1;
        double bestDistM = double.MaxValue;
        for (int i = 0; i < op.Sectors.Length; i++)
        {
            if (!op.Sectors[i].Contested) continue;
            double d = SpawnSlotManager.HorizontalDistanceMeters(meanLat, meanLon, op.Sectors[i].Lat, op.Sectors[i].Lon);
            if (d < bestDistM) { bestDistM = d; bestIdx = i; }
        }

        if (bestIdx < 0) return false;
        lat = op.Sectors[bestIdx].Lat;
        lon = op.Sectors[bestIdx].Lon;
        return true;
    }
}
