using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Dedicated-server OIDC Pilot &amp; Squadron Logbook host, Packet <c>54</c>/<c>55</c> transport,
/// multi-theatre <see cref="OperationPlaylist"/> state, and Owner/Admin live operation rotation
/// (ADR-0063 Phase 4 / Spec 0130).
/// </summary>
public sealed partial class NetworkServer
{
    private const double TransportResupplySupplyKg = 2000.0;

    private struct SyncedPeerScoreboard
    {
        public int AirKills;
        public int GroundKills;
        public int FriendlyFireKills;
    }

    private OperationPlaylist? _onlinePlaylist;
    private OnlinePlayMode? _onlinePlayModeOverride;
    private string? _onlineCoopCoalitionOverride;
    private readonly Dictionary<string, OperationDefinition> _onlineOperationsById =
        new(StringComparer.OrdinalIgnoreCase);
    private OnlinePilotLogbook? _onlineLogbook;
    private readonly Dictionary<long, SyncedPeerScoreboard> _logbookSyncedStats = new();
    private bool _logbookDirtyPersistent;
    private bool _logbookTreeExitingWired;
    private int _logbookDisposed;
    private volatile bool _logbookSigTermRequested;
    private PosixSignalRegistration? _logbookSigTermReg;

    // Optional headless E2E playlist/logbook scenario driver (--online-test-playlist-scenario, default OFF).
    private bool _playlistTestActive;
    private int _playlistTestPhase;
    private double _playlistTestDelayRemaining;

    private OnlineMissionDirector InitOnlinePlaylistDirector(AirfieldCatalog catalog)
    {
        OnlineOpsServerConfig cfg = OnlineOpsConfig!;
        _onlinePlayModeOverride = cfg.PlayModeOverride;
        _onlineCoopCoalitionOverride = cfg.CoopCoalitionOverride;
        _onlineOperationsById.Clear();
        for (int i = 0; i < cfg.Operations.Count; i++)
        {
            OperationDefinition op = cfg.Operations[i];
            _onlineOperationsById[op.Id] = op;
        }

        _onlinePlaylist = cfg.Playlist ?? OperationPlaylist.CreateSingleOperationFallback(
            cfg.Operations[0].Id, cfg.LoopPlaylist);
        return CreateDirectorForCurrentPlaylist(catalog);
    }

    private OnlineMissionDirector CreateDirectorForCurrentPlaylist(AirfieldCatalog catalog)
    {
        OnlineOpsServerConfig cfg = OnlineOpsConfig!;
        OperationPlaylist playlist = _onlinePlaylist!;
        int count = playlist.Count;
        var ordered = new OperationDefinition[count];
        for (int i = 0; i < count; i++)
        {
            string opId = playlist.OperationIds[(playlist.CurrentIndex + i) % count];
            ordered[i] = _onlineOperationsById[opId];
        }

        return new OnlineMissionDirector(
            ordered,
            playlist.Loop,
            catalog,
            cfg.MaxCoalitionImbalance,
            cfg.SideSwitchCooldownSeconds,
            _onlinePlayModeOverride,
            _onlineCoopCoalitionOverride);
    }

    private void InitOnlineLogbook()
    {
        FlushAndDisposeOnlineLogbook(captureFinalSnapshot: false);
        _logbookSyncedStats.Clear();
        _logbookDirtyPersistent = false;
        _playlistTestActive = false;
        _playlistTestPhase = 0;
        _playlistTestDelayRemaining = 0.0;

        if (_onlineDirector is null) return;

        string logbookPath = ResolveLogbookDbPath();
        try
        {
            Volatile.Write(ref _logbookDisposed, 0);
            _logbookSigTermRequested = false;
            _onlineLogbook = OnlinePilotLogbook.LoadOrCreate(
                logbookPath, out OnlinePilotLogbookLoadReport report, startBackgroundWriter: true);
            WireLogbookShutdownHooks();

            string plId = _onlinePlaylist?.Id ?? "single";
            int plCount = _onlinePlaylist?.Count ?? 1;
            string activeOp = _onlinePlaylist?.GetCurrentOperationId() ?? _onlineDirector.Operation.Id;
            GD.Print(FormattableString.Invariant(
                $"[online-logbook] ready db={logbookPath} loaded={report.LoadedSnapshot} pilots={report.PilotsLoaded} walFrames={report.WalFramesApplied} recoveredCorrupt={report.RecoveredFromCorruptWal} playlist={plId} ops={plCount} activeOp={activeOp}"));
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-logbook] Failed to open logbook store '{logbookPath}': {ex.Message}; using in-memory session logbook.");
            _onlineLogbook = new OnlinePilotLogbook(storePath: null, startBackgroundWriter: false);
        }
    }

    private void StartOnlineLogbookSession()
    {
        if (_onlineDirector is null) return;
        if (OnlineOpsConfig?.TestPlaylistScenario == true)
        {
            _playlistTestActive = true;
            _playlistTestPhase = 0;
            _playlistTestDelayRemaining = 0.0;
        }
    }

    private string ResolveLogbookDbPath()
    {
        if (!string.IsNullOrWhiteSpace(OnlineOpsConfig?.LogbookDbPath))
            return Path.GetFullPath(OnlineOpsConfig.LogbookDbPath.Trim());

        if (!string.IsNullOrWhiteSpace(OnlineOpsConfig?.CampaignDbPath))
            return OnlinePilotLogbook.DeriveDefaultPath(OnlineOpsConfig.CampaignDbPath);

        string defaultCampaignDb = Path.GetFullPath(ProjectSettings.GlobalizePath("user://campaign.db"));
        return OnlinePilotLogbook.DeriveDefaultPath(defaultCampaignDb);
    }

    private void WireLogbookShutdownHooks()
    {
        if (!_logbookTreeExitingWired)
        {
            _logbookTreeExitingWired = true;
            TreeExiting += OnOnlineLogbookTreeExiting;
        }

        AppDomain.CurrentDomain.ProcessExit -= OnOnlineLogbookProcessExit;
        AppDomain.CurrentDomain.ProcessExit += OnOnlineLogbookProcessExit;

        if (!OperatingSystem.IsWindows() && _logbookSigTermReg is null)
        {
            try { _logbookSigTermReg = PosixSignalRegistration.Create(PosixSignal.SIGTERM, OnOnlineLogbookSigTerm); }
            catch { /* Sandbox/platform may disallow POSIX signal hooks; TreeExiting + ProcessExit still flush. */ }
        }
    }

    private void OnOnlineLogbookTreeExiting() => FlushAndDisposeOnlineLogbook(captureFinalSnapshot: true);
    private void OnOnlineLogbookProcessExit(object? sender, EventArgs e) =>
        FlushAndDisposeOnlineLogbook(captureFinalSnapshot: false);

    private void OnOnlineLogbookSigTerm(PosixSignalContext ctx)
    {
        // When dynamic campaign store is active, let OnOnlineCampaignSigTerm coordinate the shared shutdown.
        if (_onlineCampaignStore is not null && Volatile.Read(ref _campaignStoreDisposed) == 0)
            return;

        if (!_logbookSigTermRequested
            && _onlineLogbook is not null
            && Volatile.Read(ref _logbookDisposed) == 0)
        {
            ctx.Cancel = true;
            _logbookSigTermRequested = true;
        }
    }

    private void FlushAndDisposeOnlineLogbook(bool captureFinalSnapshot)
    {
        if (Interlocked.Exchange(ref _logbookDisposed, 1) != 0) return;

        AppDomain.CurrentDomain.ProcessExit -= OnOnlineLogbookProcessExit;
        try { _logbookSigTermReg?.Dispose(); } catch { /* ignore during shutdown */ }
        _logbookSigTermReg = null;

        OnlinePilotLogbook? logbook = _onlineLogbook;
        _onlineLogbook = null;
        if (logbook is null) return;

        try
        {
            int persistentPilots = logbook.PersistentPilotCount;
            if (captureFinalSnapshot && _logbookDirtyPersistent && logbook.HasDiskStore)
                logbook.EnqueueCheckpoint();

            logbook.FlushAndDispose();
            if (captureFinalSnapshot && logbook.HasDiskStore)
            {
                GD.Print(FormattableString.Invariant(
                    $"[online-logbook] flushed db={logbook.DbPath} persistentPilots={persistentPilots}"));
            }
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-logbook] Failed to flush logbook '{logbook.DbPath}': {ex.Message}");
        }
    }

    private bool TickOnlineLogbook(double delta)
    {
        if (_logbookSigTermRequested)
        {
            _logbookSigTermRequested = false;
            FlushAndDisposeOnlineCampaignStore(captureFinalSnapshot: true);
            FlushAndDisposeOnlineLogbook(captureFinalSnapshot: true);
            GetTree()?.Quit(0);
            return true;
        }

        if (_onlineDirector is null || _onlineLogbook is null) return false;

        if (_onlineDirector.RosterDirty && _onlineLobbyPeers.Count > 0)
            SyncAllOnlineScoreboardDeltasToLogbook();

        if (_playlistTestActive)
            StepOnlineTestPlaylistScenario(delta);

        return false;
    }

    private string ResolveOnlineLogbookKey(long peerId)
    {
        if (IsOidcMode
            && _oidcSessions.TryGetValue(peerId, out OidcPeerSession? session)
            && OnlinePilotLogbook.IsPersistentIdentity(session.CanonicalId))
        {
            return session.CanonicalId;
        }

        return OnlinePilotLogbook.MakeAnonymousSessionKey(peerId);
    }

    private string ResolveOnlineLogbookCallsign(long peerId)
    {
        if (_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby)
            && !string.IsNullOrWhiteSpace(lobby.Callsign))
            return lobby.Callsign;

        if (_players.TryGetValue(peerId, out ServerPlayer? player)
            && !string.IsNullOrWhiteSpace(player.Callsign))
            return player.Callsign;

        if (_oidcSessions.TryGetValue(peerId, out OidcPeerSession? session)
            && !string.IsNullOrWhiteSpace(session.Callsign))
            return session.Callsign;

        return $"Pilot-{peerId}";
    }

    private string ResolveOnlineLogbookAircraftId(long peerId)
    {
        if (_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby)
            && !string.IsNullOrWhiteSpace(lobby.ActiveAircraftId))
            return lobby.ActiveAircraftId;

        if (_players.TryGetValue(peerId, out ServerPlayer? player))
            return player.Definition.Id;

        return string.Empty;
    }

    private void EnqueueOnlineLogbookCheckpointIfPersistent(string accountKey)
    {
        if (_onlineLogbook is null || !_onlineLogbook.HasDiskStore) return;
        if (!OnlinePilotLogbook.IsPersistentIdentity(accountKey)) return;
        if (Volatile.Read(ref _logbookDisposed) != 0) return;

        _logbookDirtyPersistent = true;
        try { _onlineLogbook.EnqueueCheckpoint(); }
        catch (Exception ex) { GD.PushWarning($"[online-logbook] checkpoint skipped: {ex.Message}"); }
    }

    private void OnOnlineLogbookPeerJoined(long peerId, string callsign)
    {
        if (_onlineLogbook is null) return;
        string key = ResolveOnlineLogbookKey(peerId);
        _onlineLogbook.EnsurePilot(key, callsign);
        _logbookSyncedStats[peerId] = default;
    }

    private void OnOnlineLogbookPeerDisconnected(long peerId)
    {
        if (_onlineLogbook is null) return;
        SyncPeerScoreboardDeltasToLogbook(peerId);
        _logbookSyncedStats.Remove(peerId);

        string key = ResolveOnlineLogbookKey(peerId);
        if (!OnlinePilotLogbook.IsPersistentIdentity(key))
            _onlineLogbook.RemoveSessionPilot(key);
        else if (_logbookDirtyPersistent)
            EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    private void RecordOnlineLogbookSortie(long peerId, string aircraftId, bool rtb, double flightSeconds)
    {
        if (_onlineLogbook is null || _onlineDirector is null) return;
        SyncPeerScoreboardDeltasToLogbook(peerId);
        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        string opId = _onlineDirector.Operation.Id;
        string acId = string.IsNullOrWhiteSpace(aircraftId) ? ResolveOnlineLogbookAircraftId(peerId) : aircraftId;

        if (_onlineLogbook.RecordSortie(key, callsign, opId, acId, rtb, flightSeconds))
            EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    private void RecordOnlineLogbookKill(long peerId, PilotKillKind kind, bool isFriendlyFire)
    {
        if (_onlineLogbook is null || _onlineDirector is null || peerId == 0) return;
        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        string opId = _onlineDirector.Operation.Id;
        string acId = ResolveOnlineLogbookAircraftId(peerId);

        _onlineLogbook.RecordKill(key, callsign, opId, acId, kind, isFriendlyFire);
        AdvanceSyncedScoreboardCounter(peerId, kind, isFriendlyFire);
        EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    private void RecordOnlineLogbookStrategicHit(long peerId, bool destroyed, bool isFriendlyFire)
    {
        if (_onlineLogbook is null || _onlineDirector is null || peerId == 0) return;
        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        string opId = _onlineDirector.Operation.Id;

        _onlineLogbook.RecordStrategicHit(key, callsign, opId, destroyed, isFriendlyFire);
        if (isFriendlyFire)
            AdvanceSyncedScoreboardCounter(peerId, killKind: null, isFriendlyFire: true);
        EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    private void RecordOnlineLogbookSupplyDelivery(long peerId, string aircraftId, double supplyKg)
    {
        if (_onlineLogbook is null || _onlineDirector is null || peerId == 0) return;
        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        string opId = _onlineDirector.Operation.Id;
        string acId = string.IsNullOrWhiteSpace(aircraftId) ? ResolveOnlineLogbookAircraftId(peerId) : aircraftId;

        if (_onlineLogbook.RecordSupplyDelivery(key, callsign, opId, acId, supplyKg) > 0)
            EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    private void RecordOnlineLogbookSectorCapture(long peerId)
    {
        if (_onlineLogbook is null || _onlineDirector is null || peerId == 0) return;
        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        string opId = _onlineDirector.Operation.Id;

        if (_onlineLogbook.RecordSectorCapture(key, callsign, opId) > 0)
            EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    /// <summary>
    /// Advances only the single scoreboard baseline counter corresponding to a kill already
    /// recorded directly in <see cref="_onlineLogbook"/>, clamped to the current scoreboard total,
    /// so same-tick pending deltas in sibling (or same) categories are never clobbered.
    /// </summary>
    private void AdvanceSyncedScoreboardCounter(long peerId, PilotKillKind? killKind, bool isFriendlyFire)
    {
        if (_onlineDirector is null) return;
        if (!_onlineDirector.Scoreboard.TryGetPeerStats(peerId, out OnlinePeerStats stats)) return;

        _logbookSyncedStats.TryGetValue(peerId, out SyncedPeerScoreboard prev);
        if (isFriendlyFire)
        {
            prev.FriendlyFireKills = Math.Min(prev.FriendlyFireKills + 1, stats.FriendlyFireKills);
        }
        else if (killKind == PilotKillKind.Air)
        {
            prev.AirKills = Math.Min(prev.AirKills + 1, stats.AirKills);
        }
        else if (killKind == PilotKillKind.Ground)
        {
            prev.GroundKills = Math.Min(prev.GroundKills + 1, stats.GroundKills);
        }
        else
        {
            return;
        }

        _logbookSyncedStats[peerId] = prev;
    }

    private void SyncAllOnlineScoreboardDeltasToLogbook()
    {
        foreach (long peerId in _onlineLobbyPeers.Keys)
            SyncPeerScoreboardDeltasToLogbook(peerId);
    }

    private void SyncPeerScoreboardDeltasToLogbook(long peerId)
    {
        if (_onlineDirector is null || _onlineLogbook is null) return;
        if (!_onlineDirector.Scoreboard.TryGetPeerStats(peerId, out OnlinePeerStats stats)) return;

        _logbookSyncedStats.TryGetValue(peerId, out SyncedPeerScoreboard prev);
        int deltaAir = stats.AirKills - prev.AirKills;
        int deltaGround = stats.GroundKills - prev.GroundKills;
        int deltaFf = stats.FriendlyFireKills - prev.FriendlyFireKills;
        if (deltaAir <= 0 && deltaGround <= 0 && deltaFf <= 0) return;

        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        string opId = _onlineDirector.Operation.Id;
        string acId = ResolveOnlineLogbookAircraftId(peerId);

        for (int i = 0; i < deltaAir; i++)
            _onlineLogbook.RecordKill(key, callsign, opId, acId, PilotKillKind.Air, isFriendlyFire: false);
        for (int i = 0; i < deltaGround; i++)
            _onlineLogbook.RecordKill(key, callsign, opId, acId, PilotKillKind.Ground, isFriendlyFire: false);
        for (int i = 0; i < deltaFf; i++)
            _onlineLogbook.RecordKill(key, callsign, opId, acId, PilotKillKind.Air, isFriendlyFire: true);

        _logbookSyncedStats[peerId] = new SyncedPeerScoreboard
        {
            AirKills = stats.AirKills,
            GroundKills = stats.GroundKills,
            FriendlyFireKills = stats.FriendlyFireKills,
        };
        EnqueueOnlineLogbookCheckpointIfPersistent(key);
    }

    private bool TryHandleOnlineLogbookPacket(long peerId, byte[] packet)
    {
        if (_onlineDirector is null || _onlineLogbook is null || packet.Length == 0
            || !OnlineLogbookNetProtocol.IsLogbookPacket(packet[0]))
            return false;

        if (packet[0] != OnlineLogbookNetProtocol.TypeLogbookAction || !_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby))
            return true;
        if (!CheckCommandRateSecurity(peerId, IngressCommandKind.LogbookAction))
            return true;

        if (!OnlineLogbookNetProtocol.TryDecodeLogbookAction(packet, out OnlineLogbookActionPacket? action)
            || action is null)
        {
            GD.PushWarning($"[online-logbook] ignoring malformed logbook action from peer {peerId}");
            SendOnlineLogbookSnapshotToPeer(peerId);
            return true;
        }

        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = lobby.Callsign;
        _onlineLogbook.EnsurePilot(key, callsign);

        switch (action.Action)
        {
            case LogbookActionKind.RequestSnapshot:
                SendOnlineLogbookSnapshotToPeer(peerId, action.OperationFilter);
                break;

            case LogbookActionKind.SetSquadronTag:
                if (_onlineLogbook.SetSquadronTag(key, action.SquadronTag, out string appliedTag, out string err))
                {
                    bool persistent = OnlinePilotLogbook.IsPersistentIdentity(key);
                    EnqueueOnlineLogbookCheckpointIfPersistent(key);
                    GD.Print(FormattableString.Invariant(
                        $"[online-logbook] tag_updated peer={peerId} callsign={callsign} tag={appliedTag} persistent={persistent}"));
                    SendOnlineLogbookSnapshotToPeer(peerId, action.OperationFilter);
                    BroadcastOnlineLogbookSnapshots(excludePeerId: peerId);
                }
                else
                {
                    GD.Print(FormattableString.Invariant(
                        $"[online-logbook] tag_rejected peer={peerId} reason={err}"));
                    SendOnlineLogbookSnapshotToPeer(peerId, action.OperationFilter);
                }
                break;
        }

        return true;
    }

    private byte[]? BuildEncodedLogbookSnapshotForPeer(
        long peerId, string operationFilter, out OnlineLogbookSnapshotPacket? packet)
    {
        packet = null;
        if (_onlineLogbook is null) return null;

        string key = ResolveOnlineLogbookKey(peerId);
        string callsign = ResolveOnlineLogbookCallsign(peerId);
        _onlineLogbook.EnsurePilot(key, callsign);

        PilotLogbookView view = _onlineLogbook.BuildPilotView(key, operationFilter);
        PilotLeaderboardEntry[] leaderboard = _onlineLogbook.BuildLeaderboard(
            OnlineLogbookNetProtocol.MaxLeaderboardRows,
            operationFilter,
            includeSessionPilots: true);

        IReadOnlyList<string>? playlistOps = _onlinePlaylist?.OperationIds;
        int activeIdx = _onlinePlaylist?.CurrentIndex ?? -1;
        packet = OnlineLogbookNetProtocol.BuildSnapshotPacket(view, leaderboard, playlistOps, activeIdx);
        return OnlineLogbookNetProtocol.EncodeLogbookSnapshot(packet);
    }

    private void SendOnlineLogbookSnapshotToPeer(long peerId, string operationFilter = "")
    {
        if (_multiplayer is null || _onlineLogbook is null || !_onlineLobbyPeers.ContainsKey(peerId)) return;

        byte[]? encoded = BuildEncodedLogbookSnapshotForPeer(
            peerId, operationFilter, out OnlineLogbookSnapshotPacket? pkt);
        if (encoded is null || pkt is null) return;

        _multiplayer.SendBytes(encoded, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        _bytesThisSecond += encoded.Length;
        GD.Print(FormattableString.Invariant(
            $"[online-logbook] snapshot_sent peer={peerId} callsign={pkt.DisplayCallsign} tag={(string.IsNullOrEmpty(pkt.SquadronTag) ? "-" : pkt.SquadronTag)} persistent={pkt.IsPersistent} sorties={pkt.Sorties} rtb={pkt.RtbCount} airKills={pkt.AirKills} ffKills={pkt.FriendlyFireKills} score={pkt.Score} leaderboard={pkt.LeaderboardRows.Count} playlistOps={pkt.PlaylistOperationIds.Count} activeIdx={pkt.ActiveOperationIndex} bytes={encoded.Length}"));
    }

    private void BroadcastOnlineLogbookSnapshots(long excludePeerId = 0)
    {
        if (_onlineLogbook is null || _onlineLobbyPeers.Count == 0) return;
        foreach (long peerId in _onlineLobbyPeers.Keys)
        {
            if (peerId == excludePeerId) continue;
            SendOnlineLogbookSnapshotToPeer(peerId);
        }
    }

    private OidcMutationResult HandleAdminOperationRotation(
        long peerId, OidcPeerSession actor, OidcRole actorRole, OidcAdminCommandPacket cmd)
    {
        _ = peerId;
        if (actorRole < OidcRole.Admin)
            return new OidcMutationResult(false, "AccessDenied: admin role required.");

        if (_onlineDirector is null || _onlinePlaylist is null)
            return new OidcMutationResult(false, "Online operations are not enabled on this server.");

        string targetOpId;
        if (cmd.Op == OidcAdminOp.NextOperation)
        {
            targetOpId = _onlinePlaylist.AdvanceNext();
        }
        else if (cmd.Op == OidcAdminOp.SwitchOperation)
        {
            string requested = (cmd.TargetOperationId ?? string.Empty).Trim();
            if (string.IsNullOrEmpty(requested) || !_onlinePlaylist.TrySelectOperation(requested, out _))
                return new OidcMutationResult(false, $"Unknown operation '{requested}' in active playlist.");

            targetOpId = _onlinePlaylist.GetCurrentOperationId();
        }
        else
        {
            return new OidcMutationResult(false, "Unsupported operation rotation command.");
        }

        if (!SwitchOnlineOperationCore(targetOpId, triggeredByAdmin: actor.Callsign, out string error))
            return new OidcMutationResult(false, error);

        return new OidcMutationResult(true, $"Switched operation to {targetOpId}.", Modified: false);
    }

    private OidcMutationResult HandleAdminSetPlayMode(
        long peerId, OidcPeerSession actor, OidcRole actorRole, OidcAdminCommandPacket cmd)
    {
        _ = peerId;
        if (actorRole < OidcRole.Admin)
            return new OidcMutationResult(false, "AccessDenied: admin role required.");

        if (_onlineDirector is null)
            return new OidcMutationResult(false, "Online operations are not enabled on this server.");

        if (!OidcAdminCommandPacket.TryParsePlayModeTarget(cmd.Target, out OnlinePlayMode mode, out string coopSide))
            return new OidcMutationResult(false, $"Invalid play mode target '{cmd.Target}' (expected 'pvp' or 'coop[:coalition]').");

        if (mode == OnlinePlayMode.Coop && !string.IsNullOrEmpty(coopSide)
            && _onlineDirector.Operation.FindCoalitionIndex(coopSide) < 0)
            return new OidcMutationResult(false, $"Unknown Co-op coalition '{coopSide}' for operation '{_onlineDirector.Operation.Id}'.");

        if (!SwitchOnlinePlayModeCore(mode, coopSide, actor.Callsign, out string error))
            return new OidcMutationResult(false, error);

        string summary = mode == OnlinePlayMode.Coop
            ? $"Co-op ({_onlineDirector.CoopPlayerCoalition} vs AI)"
            : "Competitive (PvP)";
        return new OidcMutationResult(true, $"Play mode switched to {summary}.", Modified: false);
    }

    private bool SwitchOnlinePlayModeCore(
        OnlinePlayMode mode, string coopSide, string? triggeredByAdmin, out string error)
    {
        error = string.Empty;
        if (_onlineDirector is null)
        {
            error = "Online operations are not active.";
            return false;
        }

        string effectiveCoop = mode == OnlinePlayMode.Coop
            ? _onlineDirector.Operation.ResolveEffectiveCoopCoalition(coopSide)
            : string.Empty;
        int newCoopIdx = mode == OnlinePlayMode.Coop
            ? _onlineDirector.Operation.FindCoalitionIndex(effectiveCoop)
            : -1;

        SyncAllOnlineScoreboardDeltasToLogbook();

        // Return any airborne pilots on coalitions becoming AI-only cleanly to Ready Room without dropping sessions.
        if (mode == OnlinePlayMode.Coop && newCoopIdx >= 0)
        {
            _onlineRotatePeersScratch.Clear();
            foreach (long pid in _players.Keys)
            {
                int col = _onlineDirector.Planeset.GetPeerCoalitionIndex(pid);
                if (col >= 0 && col != newCoopIdx) _onlineRotatePeersScratch.Add(pid);
            }

            for (int i = 0; i < _onlineRotatePeersScratch.Count; i++)
            {
                long pid = _onlineRotatePeersScratch[i];
                string activeAc = _onlineLobbyPeers.TryGetValue(pid, out OnlineLobbyPeer? lp)
                    ? lp.ActiveAircraftId
                    : string.Empty;
                _onlineDirector.FinishSortie(
                    pid, SortieOutcomeKind.Aborted, landingAirfieldId: null, out OnlineSortieResultPacket debrief);
                RecordOnlineLogbookSortie(pid, activeAc, rtb: false, debrief.DurationSeconds);
                RemoveFlightPlayerKeepSession(pid, out _);
                SendOnlineSortieResult(pid, debrief);
            }
        }

        if (!_onlineDirector.SetPlayMode(mode, effectiveCoop, persistOverride: true))
        {
            error = $"Failed to set play mode '{OnlineMissionModeHelpers.FormatPlayMode(mode)}'.";
            return false;
        }

        _onlinePlayModeOverride = mode;
        _onlineCoopCoalitionOverride = mode == OnlinePlayMode.Coop && !string.IsNullOrEmpty(coopSide)
            ? _onlineDirector.CoopPlayerCoalition
            : null;

        InitOnlineAiSystems();

        string adminLabel = string.IsNullOrWhiteSpace(triggeredByAdmin) ? "auto" : triggeredByAdmin.Trim();
        string modeStr = OnlineMissionModeHelpers.FormatPlayMode(_onlineDirector.PlayMode);
        string sideStr = _onlineDirector.PlayMode == OnlinePlayMode.Coop ? _onlineDirector.CoopPlayerCoalition : "all";
        GD.Print(FormattableString.Invariant(
            $"[online-ops] play_mode_switched op={_onlineDirector.Operation.Id} mode={modeStr} coopSide={sideStr} byAdmin={adminLabel}"));
        LogServerEvent("play_mode_switched", LogField.Str("operation", _onlineDirector.Operation.Id), LogField.Str("mode", modeStr), LogField.Str("coop_side", sideStr), LogField.Str("actor", adminLabel));

        FlushOnlineOpsBroadcasts(forceBriefing: true);
        BroadcastOnlineLogbookSnapshots();
        return true;
    }

    private void RotateOnlineOperationFromPlaylist()
    {
        if (_onlineDirector is null || _onlinePlaylist is null) return;
        string nextOpId = _onlinePlaylist.AdvanceNext();
        if (!SwitchOnlineOperationCore(nextOpId, triggeredByAdmin: null, out string err))
            GD.PushError($"[online-playlist] automatic rotation failed: {err}");
    }

    private bool SwitchOnlineOperationCore(string targetOpId, string? triggeredByAdmin, out string error)
    {
        error = string.Empty;
        if (_onlineDirector is null || _onlinePlaylist is null || OnlineOpsConfig is null)
        {
            error = "Online operations are not active.";
            return false;
        }

        if (!_onlineOperationsById.TryGetValue(targetOpId, out OperationDefinition? nextOp))
        {
            error = $"Operation '{targetOpId}' is not loaded.";
            return false;
        }

        if (_onlineCampaignStore is not null)
        {
            RequestCampaignCheckpoint("pre-operation-switch");
            _onlineCampaignStore.WaitForIdle(2000);
        }

        SyncAllOnlineScoreboardDeltasToLogbook();
        ClearAllBlitzAutoRespawns();

        // Return any airborne pilots cleanly to Ready Room without dropping ENet or OIDC sessions.
        _onlineRotatePeersScratch.Clear();
        foreach (long peerId in _players.Keys) _onlineRotatePeersScratch.Add(peerId);
        for (int i = 0; i < _onlineRotatePeersScratch.Count; i++)
        {
            long peerId = _onlineRotatePeersScratch[i];
            string activeAc = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lp)
                ? lp.ActiveAircraftId
                : string.Empty;
            bool intactInFlight = _players.TryGetValue(peerId, out ServerPlayer? activePlayer)
                && !activePlayer.Sim.Destroyed && !activePlayer.Sim.Crashed
                && activePlayer.Sim.Health > 0.0 && activePlayer.Sim.State.IsFinite;
            SortieOutcomeKind endOutcome = intactInFlight ? SortieOutcomeKind.Rtb : SortieOutcomeKind.Aborted;
            string? refundAirfield = intactInFlight && lp is not null && lp.ActiveAirfieldId.Length > 0
                ? lp.ActiveAirfieldId
                : null;
            _onlineDirector.FinishSortie(
                peerId, endOutcome, landingAirfieldId: refundAirfield, out OnlineSortieResultPacket debrief);
            RecordOnlineLogbookSortie(peerId, activeAc, rtb: intactInFlight, debrief.DurationSeconds);
            RemoveFlightPlayerKeepSession(peerId, out _);
            SendOnlineSortieResult(peerId, debrief);
            GD.Print(FormattableString.Invariant(
                $"[online-ops] peer={peerId} debrief outcome={debrief.OutcomeKind} rtb_refund={debrief.RtbAirframeReturned} score={debrief.ScoreDelta}"));
        }

        // Hot-switch the active globe theatre if the next operation targets another theatre (e.g. Europe <-> Solomons).
        if (!EnsureServerTheatreForOperation(nextOp, out error))
        {
            return false;
        }

        // Rebuild date-filtered airfield catalog, graded surfaces, obstacle cache, and swap director for the newly selected operation.
        AirfieldCatalog dateFilteredCatalog = RefreshAirfieldsForMissionDate(nextOp.MissionDate, warmCurrentAo: false);

        OnlineMissionDirector newDirector = CreateDirectorForCurrentPlaylist(dateFilteredCatalog);
        newDirector.CampaignMode = OnlineOpsConfig.CampaignMode;
        foreach ((long peerId, OnlineLobbyPeer lobby) in _onlineLobbyPeers)
        {
            string? identityKey = _oidcSessions.TryGetValue(peerId, out OidcPeerSession? sess)
                ? sess.CanonicalId
                : null;
            newDirector.RegisterPeer(peerId, lobby.Callsign, identityKey);
        }

        _onlineDirector = newDirector;
        _logbookSyncedStats.Clear();
        WarmSharedGlobeAoMidPages(nextOp);

        _weather = ResolveOperationWeather(nextOp, out _weatherSeed);
        _timeOfDayUtcHours = nextOp.UtcStartHour;
        _dayOfYear = nextOp.MissionDate.DayOfYear;
        _missionDatePacked = nextOp.MissionDate.Packed;
        _onlineBriefingRefreshAccum = 0.0;

        ResetLivingWorldForOperationRotation();
        ResetOnlineLogisticsForRotation();
        ResetOnlineAiSystemsForRotation();

        foreach (long peerId in _onlineLobbyPeers.Keys) SendSessionWeatherAndTime(peerId);

        string adminLabel = string.IsNullOrWhiteSpace(triggeredByAdmin) ? "auto" : triggeredByAdmin.Trim();
        GD.Print(FormattableString.Invariant(
            $"[online-playlist] switched op={nextOp.Id} index={_onlinePlaylist.CurrentIndex + 1}/{_onlinePlaylist.Count} date={nextOp.MissionDate.ToIsoString()} weather={nextOp.Weather.Preset} byAdmin={adminLabel}"));
        LogServerEvent("operation_switched", LogField.Str("operation", nextOp.Id), LogField.Str("date", nextOp.MissionDate.ToIsoString()), LogField.Str("actor", adminLabel));
        GD.Print($"[online-ops] rotated op={nextOp.Id}");
        LogOnlineOpsActive(_onlineDirector);

        FlushOnlineOpsBroadcasts(forceBriefing: true);
        BroadcastOnlineLogbookSnapshots();
        return true;
    }

    private void StepOnlineTestPlaylistScenario(double delta)
    {
        if (_onlineDirector is null || _onlineLogbook is null || _onlinePlaylist is null) return;

        long ownerPeerId = 0;
        long playerPeerId = 0;
        foreach ((long peerId, OidcPeerSession session) in _oidcSessions)
        {
            if (!_onlineLobbyPeers.ContainsKey(peerId)) continue;
            OidcRole role = _oidcAccessStore?.GetRole(session.CanonicalId) ?? session.Role;
            if (role == OidcRole.Owner && ownerPeerId == 0) ownerPeerId = peerId;
            else if (role == OidcRole.Player && playerPeerId == 0) playerPeerId = peerId;
        }

        if (_playlistTestPhase == 0)
        {
            if (ownerPeerId == 0 || playerPeerId == 0 || _players.ContainsKey(ownerPeerId)) return;

            string ownerKey = ResolveOnlineLogbookKey(ownerPeerId);
            PilotLogbookView ownerBefore = _onlineLogbook.BuildPilotView(ownerKey);
            if (ownerBefore.Sorties < 1) return;

            _playlistTestPhase = 1;

            // 1. Set squadron tag RAF303 via wire TypeLogbookAction (55) + verify invalid tag rejected without clobbering.
            byte[] setTagPacket = OnlineLogbookNetProtocol.EncodeLogbookAction(
                new OnlineLogbookActionPacket(LogbookActionKind.SetSquadronTag, SquadronTag: "RAF303"));
            TryHandleOnlineOpsPacket(ownerPeerId, setTagPacket);
            bool invalidTagRejected = !_onlineLogbook.SetSquadronTag(ownerKey, "<BAD!>", out _, out _);

            // 2. Verify ADR-0038 friendly-fire anti-padding never inflates kills (penalizes score instead).
            RecordOnlineLogbookKill(playerPeerId, PilotKillKind.Air, isFriendlyFire: true);

            // 3. Exercise RequestSnapshot via wire TypeLogbookAction (55).
            byte[] reqSnapPacket = OnlineLogbookNetProtocol.EncodeLogbookAction(
                new OnlineLogbookActionPacket(LogbookActionKind.RequestSnapshot));
            TryHandleOnlineOpsPacket(ownerPeerId, reqSnapPacket);

            // 4. Regular Player NextOperation -> REJECTED (AccessDenied).
            byte[] nextOpWire = OidcNetProtocol.EncodeAdminCommand(OidcAdminCommandPacket.CreateNextOperation());
            TryHandleOidcAdminPacket(playerPeerId, nextOpWire);

            // 5. Unknown operation SwitchOperation from Owner -> REJECTED (Ok=False).
            byte[] badSwitchWire = OidcNetProtocol.EncodeAdminCommand(
                OidcAdminCommandPacket.CreateSwitchOperation("nonexistent-op"));
            TryHandleOidcAdminPacket(ownerPeerId, badSwitchWire);

            // 6. Owner NextOperation -> rotates battle-of-britain-1940 -> el-alamein-1942.
            TryHandleOidcAdminPacket(ownerPeerId, nextOpWire);
            _playlistTestDelayRemaining = 2.0;

            GD.Print(FormattableString.Invariant(
                $"[online-playlist-test] phase=rotated-next invalidTagRejected={invalidTagRejected} op={_onlineDirector.Operation.Id}"));
            return;
        }

        if (_playlistTestPhase == 1)
        {
            _playlistTestDelayRemaining -= delta;
            if (_playlistTestDelayRemaining > 0.0 || ownerPeerId == 0) return;

            _playlistTestPhase = 2;
            _playlistTestActive = false;

            // 7. Owner SwitchOperation("defense-of-the-reich-1945") -> switches immediately.
            byte[] switchWire = OidcNetProtocol.EncodeAdminCommand(
                OidcAdminCommandPacket.CreateSwitchOperation("defense-of-the-reich-1945"));
            TryHandleOidcAdminPacket(ownerPeerId, switchWire);

            // 8. Verify wire TypeLogbookSnapshot (54) round-trip + zero email/sub/issuer leakage on the wire.
            byte[]? rawWire = BuildEncodedLogbookSnapshotForPeer(
                ownerPeerId, string.Empty, out OnlineLogbookSnapshotPacket? built);
            bool decodedOk = rawWire is not null
                && OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(rawWire, out OnlineLogbookSnapshotPacket? decoded)
                && decoded is not null;
            string wireLatin = rawWire is null ? string.Empty : Encoding.Latin1.GetString(rawWire);
            bool wireClean = decodedOk
                && !wireLatin.Contains("@example.test", StringComparison.OrdinalIgnoreCase)
                && !wireLatin.Contains("owner-sub", StringComparison.OrdinalIgnoreCase)
                && !wireLatin.Contains("player1-sub", StringComparison.OrdinalIgnoreCase)
                && !wireLatin.Contains("issuer.test", StringComparison.OrdinalIgnoreCase);

            PilotLogbookView ownerAfter = _onlineLogbook.BuildPilotView(ResolveOnlineLogbookKey(ownerPeerId));
            PilotLogbookView playerAfter = playerPeerId != 0
                ? _onlineLogbook.BuildPilotView(ResolveOnlineLogbookKey(playerPeerId))
                : new PilotLogbookView(false, false, "", "", "", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                    Array.Empty<PilotAircraftStats>(), Array.Empty<PilotOperationStats>());

            GD.Print(FormattableString.Invariant(
                $"[online-playlist-test] phase=complete ownerTag={ownerAfter.SquadronTag} ownerSorties={ownerAfter.Sorties} ownerRtb={ownerAfter.RtbCount} ownerScore={ownerAfter.Score} playerAirKills={playerAfter.AirKills} playerFfKills={playerAfter.FriendlyFireKills} playerScore={playerAfter.Score} wireClean={wireClean} playlistOps={built?.PlaylistOperationIds.Count ?? 0} activeIdx={built?.ActiveOperationIndex ?? -1}"));
        }
    }
}
