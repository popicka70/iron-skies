using System;
using System.Collections.Generic;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Dedicated-server Theatre Operations configuration supplied by CLI before
/// <see cref="NetworkServer.Start"/> (ADR-0063 / Spec 0127).
/// </summary>
public sealed record OnlineOpsServerConfig
{
    public required IReadOnlyList<OperationDefinition> Operations { get; init; }
    public OperationPlaylist? Playlist { get; init; }
    public bool LoopPlaylist { get; init; } = true;
    public int MaxCoalitionImbalance { get; init; } = CoalitionPlaneset.DefaultMaxImbalance;
    public double SideSwitchCooldownSeconds { get; init; } = CoalitionPlaneset.DefaultSideSwitchCooldownSeconds;
    public OnlinePlayMode? PlayModeOverride { get; init; }
    public string? CoopCoalitionOverride { get; init; }
    public AirfieldCatalog? AirfieldCatalog { get; init; }
    public int SimulatedHumanCountOverride { get; init; }
    public bool FastTestTimers { get; init; }
    public int TestSeadSiteId { get; init; }
    public OnlineCampaignMode CampaignMode { get; init; } = OnlineCampaignMode.Rotating;
    public string? CampaignDbPath { get; init; }
    public string? LogbookDbPath { get; init; }
    public bool TestCampaignScenario { get; init; }
    public bool TestPlaylistScenario { get; init; }
    public MissionDate? RestoredMissionDate { get; init; }
    public ulong? RestoredWeatherSeed { get; init; }

    public OperationDefinition InitialOperation =>
        Operations[Playlist is { CurrentIndex: >= 0 } p && p.CurrentIndex < Operations.Count ? p.CurrentIndex : 0];
}

public sealed partial class NetworkServer
{
    private const double RtbAirfieldMaxDistanceMeters = 2500.0;
    private const double RtbMaxSpeedMs = 15.0;
    private const double RtbMaxAglMeters = 15.0;
    private const double DestroyedDebriefDelaySeconds = 2.0;
    private const double BriefingRefreshIntervalSeconds = 5.0;
    private const double DebriefRefreshIntervalSeconds = 1.0;

    private sealed class OnlineLobbyPeer
    {
        public required long PeerId { get; init; }
        public string Callsign = string.Empty;
        public string RemoteIp = string.Empty;
        public string ActiveAirfieldId = string.Empty;
        public string ActiveAircraftId = string.Empty;
        public string ActiveLoadoutName = string.Empty;
        public int LastReleasedParatroops;
        public bool ParatroopStickAccepted;
        public ParatroopDropRejectReason LastParatroopRejectReason;
        public bool AirborneSpawn;
    }

    internal OnlineOpsServerConfig? OnlineOpsConfig { get; set; }

    private OnlineMissionDirector? _onlineDirector;
    private readonly Dictionary<long, OnlineLobbyPeer> _onlineLobbyPeers = new();
    private readonly List<(long PeerId, SortieOutcomeKind Outcome, long KillerPeerId)> _onlineLostScratch = new(8);
    private readonly List<long> _onlineRotatePeersScratch = new(MaxPlayers);
    private double _onlineBriefingRefreshAccum;
    private uint _onlineLastPosUpdateTick;

    private bool IsOnlineOpsActive => _onlineDirector is not null;

    private int TotalConnectedPlayerCount =>
        IsOnlineOpsActive ? _onlineLobbyPeers.Count : _players.Count;

    /// <summary>
    /// Resolves an operation's weather configuration (static or evolving semi-dynamic preset)
    /// into a canonical <see cref="WeatherPreset"/> and deterministic cloud seed.
    /// </summary>
    internal static WeatherPreset ResolveOperationWeather(
        OperationDefinition op, out ulong weatherSeed, ulong? seedOverride = null)
    {
        ArgumentNullException.ThrowIfNull(op);
        WeatherLibrary library;
        try { library = WeatherPresetDiscovery.Load().Library; }
        catch (Exception error)
        {
            GD.PushError($"[online-ops] Could not load weather presets: {error.Message}; using calm");
            weatherSeed = WeatherSeed.DefaultSessionSeed;
            return WeatherPresetLoader.CreateFallbackCalmPreset();
        }

        if (!library.TryResolve(op.Weather.Preset, out WeatherPreset basePreset))
        {
            GD.PushWarning($"[online-ops] Unknown weather preset '{op.Weather.Preset}'; using {library.Default.Name}.");
            basePreset = library.Default;
        }

        ulong effectiveSeed = seedOverride ?? op.Weather.SemiDynamicSeed;
        if (effectiveSeed != 0UL || op.Weather.Evolving)
        {
            ulong seed = effectiveSeed != 0UL ? effectiveSeed : 1UL;
            var code = new PresetWeatherCode(basePreset.Name, seed, Constant: !op.Weather.Evolving);
            WeatherPreset generated = PresetWeatherGenerator.Generate(
                basePreset, code, op.UtcStartHour, op.AoBounds.CenterLat, op.AoBounds.CenterLon);
            weatherSeed = PresetWeatherGenerator.CloudSeed(code);
            return generated;
        }

        weatherSeed = WeatherSeed.DefaultSessionSeed;
        return basePreset;
    }

    private bool InitOnlineOps()
    {
        _onlineDirector = null;
        _onlineLobbyPeers.Clear();
        _onlineLostScratch.Clear();
        _onlineBriefingRefreshAccum = 0.0;
        _onlineLastPosUpdateTick = 0;

        if (IsUniversalGlobeServer)
        {
            InitUniversalGlobeServer();
        }

        if (OnlineOpsConfig is null) return true;

        try
        {
            AirfieldCatalog catalog = OnlineOpsConfig.AirfieldCatalog ?? Airfield.LoadCatalog();
            _onlineDirector = InitOnlinePlaylistDirector(catalog);
            InitOnlineLogbook();
            return true;
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-ops] Failed to initialize OnlineMissionDirector: {ex.Message}");
            GetTree()?.Quit(2);
            return false;
        }
    }

    private void StartOnlineOpsSession()
    {
        if (_onlineDirector is null) return;
        InitOnlineLogistics();
        StartOnlineLogbookSession();
        LogOnlineOpsActive(_onlineDirector);
        WarmSharedGlobeAoMidPages(_onlineDirector.Operation);
        InitOnlineAiSystems();
        _onlineDirector.ClearBroadcastDirtyFlags();
        ClearOnlineLogisticsDirty();
    }

    private static void LogOnlineOpsActive(OnlineMissionDirector director)
    {
        OperationDefinition op = director.Operation;
        int c0 = (int)System.Math.Round(director.GetCoalitionTickets(0));
        int c1 = (int)System.Math.Round(director.GetCoalitionTickets(1));
        string modeStr = OnlineMissionModeHelpers.FormatPlayMode(director.PlayMode);
        string profileStr = OnlineMissionModeHelpers.FormatMissionProfile(director.MissionProfile);
        string paceStr = OnlineMissionModeHelpers.FormatMissionPace(director.MissionPace);
        string coopSuffix = director.PlayMode == OnlinePlayMode.Coop
            ? $" coopSide={director.CoopPlayerCoalition}"
            : string.Empty;
        string aaaStr = OnlineMissionModeHelpers.FormatAaaIntensity(op.EffectiveAiTuning.AaaIntensity);
        GD.Print(FormattableString.Invariant(
            $"[online-ops] active op={op.Id} date={director.CurrentMissionDate.ToIsoString()} airfields={op.Airfields.Length} targets={op.StaticTargets.Length} tickets={c0}/{c1} mode={modeStr} profile={profileStr} pace={paceStr}{coopSuffix} theatre={op.Theatre} aaa={aaaStr}"));
    }

    private bool ShouldAdvanceOnlineOperationClock()
    {
        if (_onlineDirector is null) return false;
        // Finish an already-triggered debrief countdown even after the last player leaves
        // so the next joining pilot enters a fresh cycle/operation instead of a frozen debrief.
        if (_onlineDirector.InDebrief) return true;
        if (TotalConnectedPlayerCount > 0) return true;
        if ((OnlineOpsConfig?.SimulatedHumanCountOverride ?? 0) > 0) return true;
        if (OnlineOpsConfig?.FastTestTimers ?? false) return true;
        if (_onlineTestCampaignActive || (OnlineOpsConfig?.TestPlaylistScenario ?? false)) return true;
        return false;
    }

    private void TickOnlineOps(double delta)
    {
        if (IsUniversalGlobeServer)
        {
            TickUniversalGlobeServer(delta);
        }

        if (_onlineDirector is null) return;

        if (ShouldAdvanceOnlineOperationClock())
        {
            _onlineDirector.Tick(delta);
        }
        if (_onlineDirector.RotationPending)
        {
            if (_onlineDirector.CampaignMode == OnlineCampaignMode.Dynamic)
                AdvanceOnlineDynamicCampaignCycle();
            else
                RotateOnlineOperation();
            return;
        }

        TickOnlineAiDirector(delta);
        TickOnlineLogistics(delta);
        TickOnlineBlitzAutoRespawns(delta);
        if (TickOnlineLogbook(delta)) return;
        _onlineBriefingRefreshAccum += delta;
        double interval = _onlineDirector.InDebrief ? DebriefRefreshIntervalSeconds : BriefingRefreshIntervalSeconds;
        bool forceBriefing = _onlineLobbyPeers.Count > 0 && _onlineBriefingRefreshAccum >= interval;
        if (forceBriefing) _onlineBriefingRefreshAccum = 0.0;
        FlushOnlineOpsBroadcasts(forceBriefing);
    }

    private bool TryEnterOnlineOpsReadyRoom(long peerId, PendingPeer pending)
    {
        if (IsUniversalGlobeServer && _onlineDirector is null)
        {
            return TryAddUniversalGlobePlayer(peerId, pending);
        }

        if (_onlineDirector is null) return false;

        SetPeerSilenceLimit(peerId, JoinSilenceLimitMs);
        string callsign = !string.IsNullOrWhiteSpace(pending.Callsign) ? pending.Callsign.Trim() : $"Pilot-{peerId}";
        string? identityKey = _oidcSessions.TryGetValue(peerId, out OidcPeerSession? oidcSession)
            ? oidcSession.CanonicalId
            : null;

        _onlineLobbyPeers[peerId] = new OnlineLobbyPeer
        {
            PeerId = peerId,
            Callsign = callsign,
            RemoteIp = pending.RemoteIp,
        };
        _onlineDirector.RegisterPeer(peerId, callsign, identityKey);
        OnOnlineLogbookPeerJoined(peerId, callsign);

        SendSessionWeatherAndTime(peerId);
        SendDestructionCompatToPeer(peerId);
        SendOnlineOpsSnapshotToPeer(peerId);
        OnOidcPlayerJoined(peerId);

        _registryReporter?.UpdateState(TotalConnectedPlayerCount, EffectiveWhitelistEnabled);
        PromotePeerSecurityStage(peerId, IngressPeerStage.Lobby);
        LogServerEvent("ready_room_enter", LogField.Int("peer", peerId), LogField.Str("callsign", callsign), LogField.Int("online", TotalConnectedPlayerCount));
        GD.Print($"[online-ops] peer={peerId} ready_room callsign={callsign}");

        // Push updated roster/briefing to other already-connected peers.
        FlushOnlineOpsBroadcasts(forceBriefing: false, excludePeerId: peerId);
        return true;
    }

    private bool TryHandleOnlineOpsPacket(long peerId, byte[] packet)
    {
        if (_onlineDirector is null || packet.Length == 0)
            return false;
        if (OnlineLogbookNetProtocol.IsLogbookPacket(packet[0]))
            return TryHandleOnlineLogbookPacket(peerId, packet);
        if (!OnlineNetProtocol.IsOnlineOpsPacket(packet[0]))
            return false;
        if (packet[0] != OnlineNetProtocol.TypeSortieRequest || !_onlineLobbyPeers.ContainsKey(peerId))
            return true;
        if (!CheckCommandRateSecurity(peerId, IngressCommandKind.SortieRequest))
            return true;
        if (!OnlineNetProtocol.TryDecodeSortieRequest(packet, out OnlineSortieRequestPacket? request) || request is null)
        {
            GD.PushWarning($"[online-ops] ignoring malformed sortie request from peer {peerId}");
            return true;
        }

        switch (request.Action)
        {
            case SortieRequestAction.SelectCoalition:
                HandleOnlineSelectCoalition(peerId, request);
                break;
            case SortieRequestAction.Spawn:
                HandleOnlineSpawnRequest(peerId, request);
                break;
            case SortieRequestAction.FinishSortie:
                HandleOnlineFinishSortie(peerId, request);
                break;
            case SortieRequestAction.ReturnToReadyRoom:
                HandleOnlineReturnToReadyRoom(peerId, request);
                break;
            case SortieRequestAction.RequestVector:
                HandleOnlineRequestVector(peerId);
                break;
            default:
                SendOnlineSortieResult(peerId, new OnlineSortieResultPacket(
                    SortieResultKind.SpawnRejected, SortieRejectReason.InvalidRequest));
                break;
        }

        return true;
    }

    private bool IsOnlineOpsLobbyPeer(long peerId) =>
        _onlineDirector is not null && _onlineLobbyPeers.ContainsKey(peerId);

    private void HandleOnlineOpsLobbyAuxPacket(long peerId, byte[] packet)
    {
        if (packet.Length == 0) return;

        if (packet[0] == DestructionNetProtocol.TypeStructCompat)
        {
            if (!DestructionNetProtocol.TryDecodeCompat(packet, out NetStructureCompat compat)) return;
            if (!compat.IsVersionCompatible)
            {
                OnOnlineOpsPeerDisconnected(peerId);
                GD.PushError($"[destruction] rejecting ready-room peer {peerId}: incompatible destruction protocol version " +
                             $"(client={compat.ProtocolVersion}, server={DestructionNetProtocol.ProtocolVersion})");
                _multiplayer.SendBytes(
                    NetProtocol.EncodeAuthFailed(DestructionNetProtocol.IncompatibleVersionReason),
                    (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
                _disconnectAt[peerId] = Time.GetTicksMsec() / 1000.0 + 0.3;
                return;
            }

            if (compat.SourcePinFingerprint != _sourcePinFingerprint)
            {
                GD.PushWarning($"[destruction] peer {peerId} source pin fingerprint mismatch " +
                               $"(client=0x{compat.SourcePinFingerprint:X16} server=0x{_sourcePinFingerprint:X16}); " +
                               "continuing with canonical IDs (unknown IDs ignored)");
            }

            return;
        }

        TryHandleOidcAdminPacket(peerId, packet);
    }

    private void HandleOnlineSelectCoalition(long peerId, OnlineSortieRequestPacket request)
    {
        if (!_onlineDirector!.RequestSortie(peerId, request, out OnlineSortieResultPacket result, out _))
        {
            GD.Print($"[online-ops] peer={peerId} spawn_rejected reason={result.RejectReason}");
            SendOnlineSortieResult(peerId, result);
            return;
        }

        // Coalition selection keeps the peer in Ready Room; broadcast fresh briefing + roster + coalition tasks.
        _onlineTasksDirty = true;
        FlushOnlineOpsBroadcasts(forceBriefing: false);
    }

    private void HandleOnlineSpawnRequest(long peerId, OnlineSortieRequestPacket request)
    {
        OnlineMissionDirector director = _onlineDirector!;
        CancelBlitzAutoRespawn(peerId);
        request = NormalizeOnlineSortieRequestForBlitz(peerId, request);
        if (TryCheckLogisticsSpawnPadClosure(peerId, request, out SortieRejectReason padReject))
        {
            GD.Print($"[online-ops] peer={peerId} spawn_rejected reason={padReject}");
            SendOnlineSortieResult(peerId, new OnlineSortieResultPacket(SortieResultKind.SpawnRejected, padReject));
            return;
        }

        if (!director.RequestSortie(peerId, request, out OnlineSortieResultPacket result, out SpawnSlotAssignment assignment))
        {
            GD.Print($"[online-ops] peer={peerId} spawn_rejected reason={result.RejectReason}");
            SendOnlineSortieResult(peerId, result);
            return;
        }

        if (!TryFindAircraftType(request.AircraftId, out byte aircraftType))
        {
            RollbackRejectedSpawn(peerId, assignment.AirfieldId, request.AircraftId, SortieRejectReason.AircraftNotInPlaneset);
            return;
        }

        byte playerId = AllocatePlayerSlotId();
        if (playerId == 0)
        {
            RollbackRejectedSpawn(peerId, assignment.AirfieldId, request.AircraftId, SortieRejectReason.NoSpawnSlotAvailable);
            return;
        }

        AircraftDefinition definition = _definitions[aircraftType];
        string requestedLoadout = (request.LoadoutName ?? string.Empty).Trim();
        LoadoutDefinition? loadout = requestedLoadout.Length > 0
            ? StoreCatalog.Find(definition.Id, requestedLoadout)
            : null;
        if (requestedLoadout.Length > 0 && loadout is null)
        {
            RollbackRejectedSpawn(peerId, assignment.AirfieldId, definition.Id, SortieRejectReason.LoadoutNotAllowed);
            return;
        }

        OnlineLobbyPeer lobby = _onlineLobbyPeers[peerId];
        lobby.ActiveAirfieldId = assignment.AirfieldId;
        lobby.ActiveAircraftId = definition.Id;
        lobby.ActiveLoadoutName = requestedLoadout;
        lobby.LastReleasedParatroops = 0;
        lobby.ParatroopStickAccepted = false;
        lobby.LastParatroopRejectReason = ParatroopDropRejectReason.None;
        lobby.AirborneSpawn = assignment.Kind == SpawnKind.AirSpawnGate;

        GlobeNetworkGround? globeGround = GetOrCreateSharedGlobeGround();
        IGroundSurface ground = globeGround?.Surface ?? _map;
        double fuelFraction = DeterministicMath.Clamp(
            request.FuelFraction, OnlineMissionDirector.MinFuelFraction, OnlineMissionDirector.MaxFuelFraction);

        bool airborne = assignment.Kind == SpawnKind.AirSpawnGate;
        AircraftState spawn = BuildOnlineOpsSpawnState(definition, in assignment, ground, fuelFraction, airborne);
        GlobeFlight? flight = globeGround is null
            ? null
            : new GlobeFlight(GlobeOrigin!, globeGround.AirborneSurface, spawn, definition, airborne: airborne);

        ulong aircraftSeed = WeatherSeed.DeriveAircraftSeed(_weatherSeed, playerId);
        var sim = new AircraftSimulator(
            definition, spawn, flight ?? _map, aircraftSeed, SimBridge.ObstaclesFor(_obstacles, flight),
            loadout: loadout, storeCatalogue: StoreCatalog.Catalogue, ammoCatalogue: AmmoCatalog.Catalogue);
        sim.Stores.StructureImpactHandler = _impactHandler;
        ConfigureServerPlayerBombing(playerId, sim, definition);
        sim.SetGearAndFlaps(airborne ? 0.0 : 1.0, 0.0);
        if (request.ConvergenceMeters > 0.0) sim.Weapons.SetConvergence(request.ConvergenceMeters);

        var player = new ServerPlayer
        {
            Id = playerId,
            AircraftType = aircraftType,
            Definition = definition,
            Sim = sim,
            Callsign = lobby.Callsign,
            RemoteIp = lobby.RemoteIp,
            Globe = flight,
            GlobeGround = globeGround,
            Controls = airborne
                ? new Controls(GearDown: 0.0, Throttle: 0.75, Mixture: 0.9)
                : new Controls(GearDown: 1.0, Throttle: 0.0, Brake: 1.0, Mixture: 0.9),
            Gunner = CreateGunner(definition, WeatherSeed.DeriveAircraftSeed(_weatherSeed, playerId)),
            PrevHealth = sim.Health,
            PrevFallingCount = sim.Stores.FallingCount,
        };

        _relevanceScheduler.ResetPeer(playerId);
        foreach ((long otherPeerId, ServerPlayer other) in _players)
        {
            AttachTarget(player, other);
            AttachTarget(other, player);
            if (!IsSameOnlineCoalition(peerId, otherPeerId))
            {
                player.Gunner?.AddTarget(player.Targets[other.Id]);
                other.Gunner?.AddTarget(other.Targets[player.Id]);
            }
        }

        _players[peerId] = player;
        _playersById[playerId] = player;
        _destructionScheduler.AddPeer(peerId);
        PromotePeerSecurityStage(peerId, IngressPeerStage.InFlight);
        SetPeerSilenceLimit(peerId, JoinSilenceLimitMs);

        // Send SpawnAccepted before TypeWelcome so the client closes Ready Room before spawning.
        SendOnlineSortieResult(peerId, result);
        NetPlayerState state = PlayerState(player);
        byte[] welcome = IsGlobe
            ? GlobeNetProtocol.EncodeWelcome(playerId, state, loadout?.Name ?? "")
            : NetProtocol.EncodeWelcome(playerId, state);
        _multiplayer.SendBytes(welcome, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);

        SendJoinAirframeDamageCatchUp(peerId, player);

        if (_persistence is not null)
        {
            ulong sortieId = _nextSortieId++;
            _playerSorties[peerId] = sortieId;
            _persistence.RecordSortie(new SortieRecord
            {
                SortieId = sortieId,
                PlayerId = playerId,
                Callsign = lobby.Callsign,
                AircraftId = definition.Id,
                AirfieldId = assignment.AirfieldId,
                StartTick = (uint)_simStep,
                EndTick = (uint)_simStep,
                Status = SortieStatus.Active,
            }, (uint)_simStep);
        }

        GD.Print(FormattableString.Invariant(
            $"[online-ops] peer={peerId} spawn_accepted af={assignment.AirfieldId} kind={assignment.Kind} slot={assignment.SlotId} ac={definition.Id}"));
        _onlineTasksDirty = true;
        FlushOnlineOpsBroadcasts(forceBriefing: false);
        Broadcast();
    }

    private void RollbackRejectedSpawn(long peerId, string airfieldId, string aircraftId, SortieRejectReason reason)
    {
        _onlineDirector!.FinishSortie(peerId, SortieOutcomeKind.Aborted, landingAirfieldId: null, out _);
        bool refunded = _onlineDirector.Planeset.CreditRtbAirframe(airfieldId, aircraftId);
        var reject = new OnlineSortieResultPacket(SortieResultKind.SpawnRejected, reason);
        GD.Print($"[online-ops] peer={peerId} spawn_rejected reason={reason}");
        SendOnlineSortieResult(peerId, reject);
        FlushOnlineOpsBroadcasts(forceBriefing: refunded);
    }

    private void HandleOnlineFinishSortie(long peerId, OnlineSortieRequestPacket request)
    {
        OnlineMissionDirector director = _onlineDirector!;
        if (!_players.TryGetValue(peerId, out ServerPlayer? player)) return;

        bool intact = !player.Sim.Destroyed && !player.Sim.Crashed
            && player.Sim.Health > 0.0 && player.Sim.State.IsFinite;
        double speedMs = System.Math.Max(player.Sim.Telemetry.SpeedMs, player.Sim.State.VelocityEnu.Length);
        double aglM = player.Globe is { } flight
            ? flight.HeightAboveGround
            : player.Sim.State.Position.Z - (player.GlobeGround?.Surface ?? _map).HeightAt(
                player.Sim.State.Position.X, player.Sim.State.Position.Y);

        GetPlayerGeodetic(player, out double latDeg, out double lonDeg);
        string landingAfId = string.Empty;
        bool verifiedFriendlyRtb = intact
            && speedMs < RtbMaxSpeedMs
            && aglM < RtbMaxAglMeters
            && director.TryFindNearbyFriendlyAirfield(
                peerId, latDeg, lonDeg, RtbAirfieldMaxDistanceMeters, out landingAfId);

        TryCompleteOnlineAirfieldResupply(peerId, player, landingAfId, verifiedFriendlyRtb);

        string activeAircraftId = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? finishLobby)
            ? finishLobby.ActiveAircraftId
            : player.Definition.Id;
        director.RequestSortie(
            peerId, request, out OnlineSortieResultPacket debrief, out _,
            verifiedFriendlyRtb: verifiedFriendlyRtb,
            verifiedLandingAirfieldId: verifiedFriendlyRtb ? landingAfId : null);
        RecordOnlineLogbookSortie(
            peerId, activeAircraftId, debrief.OutcomeKind == SortieOutcomeKind.Rtb, debrief.DurationSeconds);
        NotifyOnlineTaskPeerSortieEnded(
            peerId, verifiedFriendlyRtb ? SortieOutcomeKind.Rtb : SortieOutcomeKind.Aborted, verifiedFriendlyRtb);

        CompleteFlightToReadyRoom(peerId, debrief);
    }

    private void HandleOnlineReturnToReadyRoom(long peerId, OnlineSortieRequestPacket request)
    {
        CancelBlitzAutoRespawn(peerId);
        if (!_players.ContainsKey(peerId)) return;
        string activeAircraftId = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? retLobby)
            ? retLobby.ActiveAircraftId
            : string.Empty;
        _onlineDirector!.RequestSortie(peerId, request, out OnlineSortieResultPacket debrief, out _);
        RecordOnlineLogbookSortie(peerId, activeAircraftId, rtb: false, debrief.DurationSeconds);
        NotifyOnlineTaskPeerSortieEnded(peerId, SortieOutcomeKind.Aborted, verifiedFriendlyLanding: false);
        CompleteFlightToReadyRoom(peerId, debrief);
    }

    private void CompleteFlightToReadyRoom(long peerId, OnlineSortieResultPacket debrief)
    {
        RemoveFlightPlayerKeepSession(peerId, out _);
        SendOnlineSortieResult(peerId, debrief);
        GD.Print(FormattableString.Invariant(
            $"[online-ops] peer={peerId} debrief outcome={debrief.OutcomeKind} rtb_refund={debrief.RtbAirframeReturned} score={debrief.ScoreDelta}"));
        FlushOnlineOpsBroadcasts(forceBriefing: false);
        BroadcastOnlineLogbookSnapshots();
    }

    private bool RemoveFlightPlayerKeepSession(long peerId, out ServerPlayer? removed)
    {
        if (!RemovePeer(peerId, out removed, preserveOidcSession: true) || removed is null) return false;
        _bombingStates.Remove(removed.Id);
        CleanupHumanFromOnlineAiTargets(removed.Id);
        NotifyActionRadioPeerRemoved(peerId);
        OnPeerDisconnectedLivingWorld(peerId);
        SetPeerSilenceLimit(peerId, JoinSilenceLimitMs);
        PromotePeerSecurityStage(peerId, IngressPeerStage.Lobby);
        if (_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby))
        {
            lobby.ActiveAirfieldId = string.Empty;
            lobby.ActiveAircraftId = string.Empty;
            lobby.ActiveLoadoutName = string.Empty;
            lobby.LastReleasedParatroops = 0;
            lobby.ParatroopStickAccepted = false;
            lobby.LastParatroopRejectReason = ParatroopDropRejectReason.None;
            lobby.AirborneSpawn = false;
        }
        if (_players.Count > 0) Broadcast();
        return true;
    }

    private bool TryKickOnlineOpsLobbyPeer(long peerId, string cleanReason)
    {
        if (_onlineDirector is null || !_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby))
            return false;

        bool isBan = _accessControl.Evaluate(lobby.Callsign, lobby.RemoteIp).Kind == AccessDecisionKind.Banned
            || IsOidcPeerBanned(peerId, lobby.RemoteIp);
        byte failCode = isBan ? NetProtocol.AuthFailBanned : NetProtocol.AuthFailKicked;
        string verb = isBan ? "Banned" : "Kicked";
        string callsignLabel = string.IsNullOrEmpty(lobby.Callsign) ? "-" : lobby.Callsign;
        string ipLabel = string.IsNullOrEmpty(lobby.RemoteIp) ? "-" : lobby.RemoteIp;
        GD.Print($"[admin] {verb} ready-room peer {peerId} (callsign='{callsignLabel}', ip={ipLabel}): {cleanReason}");
        SendRejectNoticeAndScheduleDisconnect(peerId, failCode, $"{verb}: {cleanReason}");
        OnOnlineOpsPeerDisconnected(peerId);
        return true;
    }

    private void OnOnlineOpsPeerDisconnected(long peerId)
    {
        CancelBlitzAutoRespawn(peerId);
        if (IsUniversalGlobeServer)
        {
            OnUniversalGlobePeerDisconnected(peerId);
        }
        if (_players.TryGetValue(peerId, out ServerPlayer? activePlayer))
            CleanupHumanFromOnlineAiTargets(activePlayer.Id);
        NotifyActionRadioPeerRemoved(peerId);
        if (_onlineDirector is null || !_onlineLobbyPeers.Remove(peerId, out OnlineLobbyPeer? removedLobby)) return;

        if (_onlineDirector.Scoreboard.IsPeerInFlight(peerId))
        {
            _onlineDirector.FinishSortie(peerId, SortieOutcomeKind.Aborted, landingAirfieldId: null, out OnlineSortieResultPacket dcDebrief);
            RecordOnlineLogbookSortie(peerId, removedLobby.ActiveAircraftId, rtb: false, dcDebrief.DurationSeconds);
        }
        OnOnlineLogbookPeerDisconnected(peerId);
        NotifyOnlineTaskPeerSortieEnded(peerId, SortieOutcomeKind.Aborted, verifiedFriendlyLanding: false);

        _onlineDirector.UnregisterPeer(peerId);
        if (!_players.ContainsKey(peerId)) OnOidcPeerRemoved(peerId);
        _registryReporter?.UpdateState(TotalConnectedPlayerCount, EffectiveWhitelistEnabled);
        FlushOnlineOpsBroadcasts(forceBriefing: false);
    }

    private void QueueOnlineOpsPlayerLost(ServerPlayer victim, SortieOutcomeKind outcome)
    {
        long victimPeerId = FindPeerIdForPlayer(victim.Id);
        if (victimPeerId == 0) return;

        for (int i = 0; i < _onlineLostScratch.Count; i++)
            if (_onlineLostScratch[i].PeerId == victimPeerId) return;

        long killerPeerId = ResolveAirKillerPeerId(victim, victimPeerId);
        if ((killerPeerId != 0 || HasOnlineAiDamagedHuman(victim.Id)) && outcome == SortieOutcomeKind.Crashed)
            outcome = SortieOutcomeKind.ShotDown;
        _onlineLostScratch.Add((victimPeerId, outcome, killerPeerId));
    }

    private void OnOnlineOpsPlayerDestroyedTick(ServerPlayer victim)
    {
        if (victim.DeadSeconds >= DestroyedDebriefDelaySeconds)
            QueueOnlineOpsPlayerLost(victim, SortieOutcomeKind.Crashed);
    }

    private void FlushOnlineOpsLostPlayers()
    {
        if (_onlineDirector is null || _onlineLostScratch.Count == 0) return;

        for (int i = 0; i < _onlineLostScratch.Count; i++)
        {
            var (peerId, outcome, killerPeerId) = _onlineLostScratch[i];
            if (killerPeerId != 0)
            {
                int killerCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(killerPeerId);
                int victimCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerId);
                bool friendlyFire = killerPeerId == peerId || (killerCol >= 0 && killerCol == victimCol);
                _onlineDirector.RecordAirKill(killerPeerId, peerId);
                RecordOnlineLogbookKill(killerPeerId, PilotKillKind.Air, friendlyFire);
            }
            string activeAc = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lostLobby)
                ? lostLobby.ActiveAircraftId
                : string.Empty;
            _onlineDirector.FinishSortie(peerId, outcome, landingAirfieldId: null, out OnlineSortieResultPacket debrief);
            RecordOnlineLogbookSortie(peerId, activeAc, rtb: false, debrief.DurationSeconds);
            NotifyOnlineTaskPeerSortieEnded(peerId, outcome, verifiedFriendlyLanding: false);
            if (!TryScheduleBlitzAutoRespawn(peerId, debrief))
            {
                CompleteFlightToReadyRoom(peerId, debrief);
            }
        }

        _onlineLostScratch.Clear();
    }

    private void TickOnlineOpsFlightPositions()
    {
        if (_onlineDirector is null || _players.Count == 0 || _tick - _onlineLastPosUpdateTick < 15) return;
        _onlineLastPosUpdateTick = _tick;
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            GetPlayerGeodetic(player, out double latDeg, out double lonDeg);
            _onlineDirector.UpdatePeerPosition(peerId, latDeg, lonDeg);
            UpdateOnlineTaskTelemetryForPeer(peerId, player, latDeg, lonDeg);
        }
    }

    private void RotateOnlineOperation() => RotateOnlineOperationFromPlaylist();

    private AirfieldCatalog RefreshAirfieldsForMissionDate(MissionDate date, bool warmCurrentAo = true)
    {
        TerrainOrigin origin = GlobeOrigin ?? DefaultWeatherOrigin;
        string theatreId = ActiveTheatreId;
        AirfieldCatalog dateFilteredCatalog = Airfield.LoadCatalog()
            .FilterForTheatre(theatreId)
            .FilterForDate(date);
        AirfieldPlacementSpec[] resolvedAirfields = dateFilteredCatalog.ResolveAllForTheatre(
            theatreId, origin.Easting, origin.Northing, ActiveTheatreCrs);
        Airfield.RegisterCatalog(resolvedAirfields, dateFilteredCatalog);
        (_map as AirfieldSurface)?.ReplaceAirfields(resolvedAirfields);
        RefreshSharedGlobeAirfields(resolvedAirfields);
        if (warmCurrentAo && _onlineDirector is not null)
        {
            WarmSharedGlobeAoMidPages(_onlineDirector.Operation);
        }
        _structureObstacles?.InvalidateLoadedCells();
        if (OnlineOpsConfig is not null)
        {
            OnlineOpsConfig = OnlineOpsConfig with { AirfieldCatalog = dateFilteredCatalog };
        }

        return dateFilteredCatalog;
    }

    private bool IsSameOnlineCoalition(long peerA, long peerB)
    {
        if (_onlineDirector is null) return false;
        int colA = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerA);
        int colB = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerB);
        return colA >= 0 && colA == colB;
    }

    private AaaFaction GetOnlineOpsAaaFaction(long peerId, string? aircraftId = null)
    {
        if (_onlineDirector is null)
        {
            return AircraftFactionResolver.ResolveAaaFaction(aircraftId);
        }
        return string.Equals(_onlineDirector.Planeset.GetPeerCoalitionId(peerId), "axis", StringComparison.OrdinalIgnoreCase)
            ? AaaFaction.Axis
            : AaaFaction.Allied;
    }

    private void OnLivingWorldFacilityHealthChanged(
        int facilityId, double health01, long attackerPeerId, ulong componentMask = 0UL)
    {
        if (_onlineDirector is null) return;
        bool wasDestroyed = false;
        int ownerCol = -1;
        if (attackerPeerId != 0 && facilityId > 0)
        {
            ReadOnlySpan<StaticTargetState> before = _onlineDirector.StaticTargets;
            for (int i = 0; i < before.Length; i++)
                if (before[i].FacilityId == facilityId) { wasDestroyed = before[i].Destroyed; ownerCol = before[i].OwnerCoalitionIndex; break; }
        }
        bool dirChanged = _onlineDirector.ApplyFacilityHealth(facilityId, health01, attackerPeerId);
        if (dirChanged && attackerPeerId != 0 && facilityId > 0)
        {
            bool nowDestroyed = false;
            ReadOnlySpan<StaticTargetState> after = _onlineDirector.StaticTargets;
            for (int i = 0; i < after.Length; i++)
                if (after[i].FacilityId == facilityId) { nowDestroyed = after[i].Destroyed; break; }
            int atkCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(attackerPeerId);
            RecordOnlineLogbookStrategicHit(attackerPeerId, !wasDestroyed && nowDestroyed, atkCol >= 0 && atkCol == ownerCol);
        }
        bool logChanged = OnOnlineLogisticsFacilityHealthChanged(facilityId, health01, componentMask);
        if (dirChanged || logChanged) FlushOnlineOpsBroadcasts(forceBriefing: false);
    }

    private void OnLivingWorldAaaSiteHealthChanged(int aaaSiteId, double health01, long attackerPeerId)
    {
        if (_onlineDirector is null) return;
        bool wasDestroyed = false;
        int ownerCol = -1;
        if (attackerPeerId != 0 && aaaSiteId > 0)
        {
            ReadOnlySpan<StaticTargetState> before = _onlineDirector.StaticTargets;
            for (int i = 0; i < before.Length; i++)
                if (before[i].Kind == StaticTargetKind.AaaRadar && before[i].AaaSiteId == aaaSiteId)
                { wasDestroyed = before[i].Destroyed; ownerCol = before[i].OwnerCoalitionIndex; break; }
        }
        if (_onlineDirector.ApplyAaaSiteHealth(aaaSiteId, health01, attackerPeerId))
        {
            if (attackerPeerId != 0 && aaaSiteId > 0)
            {
                bool nowDestroyed = false;
                ReadOnlySpan<StaticTargetState> after = _onlineDirector.StaticTargets;
                for (int i = 0; i < after.Length; i++)
                    if (after[i].Kind == StaticTargetKind.AaaRadar && after[i].AaaSiteId == aaaSiteId)
                    { nowDestroyed = after[i].Destroyed; break; }
                int atkCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(attackerPeerId);
                RecordOnlineLogbookStrategicHit(attackerPeerId, !wasDestroyed && nowDestroyed, atkCol >= 0 && atkCol == ownerCol);
            }
            SyncOnlineLogisticsFromDirectorImmediate();
            FlushOnlineOpsBroadcasts(forceBriefing: false);
        }
    }

    private void OnOnlineOpsDetonation(long attackerPeerId, in DetonationEvent det, double localE, double localN)
    {
        if (_onlineDirector is null || det.ExplosiveKg < 1.0) return;

        double latDeg;
        double lonDeg;
        if (IsGlobe)
        {
            GlobeGeodesy.Geodetic geo = GlobeGeodesy.FromEcef(det.Position);
            latDeg = geo.Latitude / GlobeGeodesy.Degrees;
            lonDeg = geo.Longitude / GlobeGeodesy.Degrees;
        }
        else
        {
            WeatherPresetDiscovery.LocalToGeodetic(GlobeOrigin ?? DefaultWeatherOrigin, localE, localN, out latDeg, out lonDeg);
        }

        // Only apply area detonation damage when the nearest target within radius is not
        // already driven authoritatively by StrategicHazardResolver or AaaBatteryModel.
        ReadOnlySpan<StaticTargetState> targets = _onlineDirector.StaticTargets;
        int nearestIdx = -1;
        double nearestDist = double.MaxValue;
        for (int i = 0; i < targets.Length; i++)
        {
            ref readonly StaticTargetState t = ref targets[i];
            if (t.Destroyed) continue;
            double dist = SpawnSlotManager.HorizontalDistanceMeters(t.Lat, t.Lon, latDeg, lonDeg);
            if (dist <= t.RadiusMeters && dist < nearestDist)
            {
                nearestDist = dist;
                nearestIdx = i;
            }
        }

        bool areaApplied = false;
        string? hitTargetId = null;
        StaticTargetKind? hitTargetKind = null;
        if (nearestIdx >= 0)
        {
            ref readonly StaticTargetState hit = ref targets[nearestIdx];
            hitTargetId = hit.Id;
            hitTargetKind = hit.Kind;
            if (hit.FacilityId <= 0 && hit.Kind != StaticTargetKind.AaaRadar)
            {
                bool wasDestroyed = hit.Destroyed;
                int ownerCol = hit.OwnerCoalitionIndex;
                double damageDelta01 = DeterministicMath.Clamp(det.ExplosiveKg / 400.0, 0.02, 1.0);
                areaApplied = _onlineDirector.ApplyAreaTargetDamage(latDeg, lonDeg, damageDelta01, attackerPeerId);
                if (areaApplied && attackerPeerId != 0)
                {
                    bool nowDestroyed = _onlineDirector.StaticTargets[nearestIdx].Destroyed;
                    int atkCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(attackerPeerId);
                    RecordOnlineLogbookStrategicHit(attackerPeerId, !wasDestroyed && nowDestroyed, atkCol >= 0 && atkCol == ownerCol);
                }
            }
        }

        bool logChanged = OnOnlineLogisticsDetonation(latDeg, lonDeg, in det, hitTargetId, hitTargetKind, areaApplied);
        if (areaApplied || logChanged) FlushOnlineOpsBroadcasts(forceBriefing: false);
    }

    private void AppendOnlineOpsLobbyConnectedPeers(List<ConnectedPeerInfo> list)
    {
        if (_onlineDirector is null) return;
        foreach ((long peerId, OnlineLobbyPeer lobby) in _onlineLobbyPeers)
            if (!_players.ContainsKey(peerId))
                list.Add(new ConnectedPeerInfo(peerId, 0, lobby.Callsign, lobby.RemoteIp, "ready-room"));
    }

    private void SendNoticeToOnlineOpsLobbyOnlyPeers(byte[] packet)
    {
        if (_onlineDirector is null) return;
        foreach (long peerId in _onlineLobbyPeers.Keys)
            if (!_players.ContainsKey(peerId))
                _multiplayer.SendBytes(packet, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    private void SendSessionWeatherAndTime(long peerId)
    {
        if (Encoding.UTF8.GetByteCount(_weather.Name) <= 255)
            _multiplayer.SendBytes(NetProtocol.EncodeWeather(_weather, _weatherSeed),
                (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);

        byte[] weatherMap = WeatherNetProtocol.Encode(_weather, _weatherSeed, _simStep / 240.0, WeatherEffects);
        _multiplayer.SendBytes(weatherMap, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);

        double utc = _onlineDirector is not null ? _onlineDirector.CurrentUtcHour : (_timeOfDayUtcHours ?? 12.0);
        int day = _onlineDirector is not null ? _onlineDirector.CurrentMissionDate.DayOfYear : _dayOfYear;
        int packed = _onlineDirector is not null ? _onlineDirector.CurrentMissionDate.Packed : _missionDatePacked;
        byte[] timePacket = NetProtocol.EncodeSessionTime(new NetProtocol.NetSessionTime(true, utc, day, packed));
        _multiplayer.SendBytes(timePacket, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    private void SendDestructionCompatToPeer(long peerId)
    {
        byte[] compat = DestructionNetProtocol.EncodeCompat(new NetStructureCompat
        {
            ProtocolVersion = DestructionCompatVersionOverride ?? DestructionNetProtocol.ProtocolVersion,
            SourcePinFingerprint = _sourcePinFingerprint,
            RegionCount = _structureRegionCount,
            MaxTrackedPerCell = (ushort)_destructionState.MaxTrackedPerCell,
        });
        _multiplayer.SendBytes(compat, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    private void SendOnlineOpsSnapshotToPeer(long peerId)
    {
        if (_onlineDirector is null) return;
        _multiplayer.SendBytes(OnlineNetProtocol.EncodeBriefing(_onlineDirector.BuildBriefingPacket()),
            (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        _multiplayer.SendBytes(OnlineNetProtocol.EncodeFrontline(_onlineDirector.BuildFrontlinePacket()),
            (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        SendCoalitionObjectivesToPeer(peerId);
        _multiplayer.SendBytes(OnlineNetProtocol.EncodeRoster(_onlineDirector.BuildRosterPacket()),
            (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        SendOnlineLogisticsToPeer(peerId);
        SendOnlineLogbookSnapshotToPeer(peerId);
    }

    private void SendCoalitionObjectivesToPeer(long peerId)
    {
        if (_onlineDirector is null) return;
        OnlineObjectivePacket pkt = BuildCoalitionObjectivePacketForPeer(peerId, out string peerCoalition);
        byte[] encoded = OnlineNetProtocol.EncodeObjectives(pkt);
        _multiplayer.SendBytes(encoded, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        _bytesThisSecond += encoded.Length;
        LogCoalitionObjectivesSent(peerId, peerCoalition, pkt);
    }

    private static void LogCoalitionObjectivesSent(long peerId, string peerCoalition, OnlineObjectivePacket pkt)
    {
        int foreign = 0;
        for (int i = 0; i < pkt.DynamicTasks.Count; i++)
        {
            if (!string.Equals(pkt.DynamicTasks[i].Coalition, peerCoalition, StringComparison.OrdinalIgnoreCase))
            {
                foreign++;
            }
        }

        GD.Print(FormattableString.Invariant(
            $"[online-ops] objectives_sent peer={peerId} coalition={(string.IsNullOrEmpty(peerCoalition) ? "none" : peerCoalition)} tasks={pkt.DynamicTasks.Count} foreign={foreign}"));
    }

    private void SendOnlineSortieResult(long peerId, OnlineSortieResultPacket result) =>
        _multiplayer.SendBytes(OnlineNetProtocol.EncodeSortieResult(result),
            (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);

    private void FlushOnlineOpsBroadcasts(bool forceBriefing, long excludePeerId = 0)
    {
        if (_onlineDirector is null) return;

        bool sendBriefing = forceBriefing || _onlineDirector.BriefingDirty || _onlineLogisticsForceBriefing;
        bool sendFrontline = _onlineDirector.FrontlineDirty;
        bool sendObjectives = _onlineDirector.ObjectivesDirty || _onlineTasksDirty;
        bool sendRoster = _onlineDirector.RosterDirty;
        bool sendLogistics = forceBriefing || IsOnlineLogisticsDirty;
        if (!sendBriefing && !sendFrontline && !sendObjectives && !sendRoster && !sendLogistics) return;

        _onlineDirector.ClearBroadcastDirtyFlags();
        _onlineTasksDirty = false;
        _onlineLogisticsForceBriefing = false;
        ClearOnlineLogisticsDirty();
        if (_onlineLobbyPeers.Count == 0) return;

        byte[]? briefingBytes = sendBriefing ? OnlineNetProtocol.EncodeBriefing(_onlineDirector.BuildBriefingPacket()) : null;
        byte[]? frontlineBytes = sendFrontline ? OnlineNetProtocol.EncodeFrontline(_onlineDirector.BuildFrontlinePacket()) : null;
        byte[]? rosterBytes = sendRoster ? OnlineNetProtocol.EncodeRoster(_onlineDirector.BuildRosterPacket()) : null;
        byte[]? logisticsBytes = sendLogistics ? EncodeOnlineLogisticsPacket(out _) : null;

        // Strictly filter TypeObjectiveUpdate (48) per recipient coalition to prevent any spy/recon leaks.
        Dictionary<string, (OnlineObjectivePacket Packet, byte[] Bytes)>? coalitionObjectives = sendObjectives
            ? new Dictionary<string, (OnlineObjectivePacket, byte[])>(StringComparer.OrdinalIgnoreCase)
            : null;

        foreach (long peerId in _onlineLobbyPeers.Keys)
        {
            if (peerId == excludePeerId) continue;
            if (briefingBytes is not null)
                _multiplayer.SendBytes(briefingBytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            if (frontlineBytes is not null)
                _multiplayer.SendBytes(frontlineBytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            if (coalitionObjectives is not null)
            {
                string peerCoalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
                if (!coalitionObjectives.TryGetValue(peerCoalition, out var entry))
                {
                    OnlineObjectivePacket pkt = BuildCoalitionObjectivePacketForPeer(peerId, out _);
                    entry = (pkt, OnlineNetProtocol.EncodeObjectives(pkt));
                    coalitionObjectives[peerCoalition] = entry;
                }

                _multiplayer.SendBytes(entry.Bytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
                _bytesThisSecond += entry.Bytes.Length;
                LogCoalitionObjectivesSent(peerId, peerCoalition, entry.Packet);
            }
            if (rosterBytes is not null)
                _multiplayer.SendBytes(rosterBytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            if (logisticsBytes is not null)
            {
                _multiplayer.SendBytes(logisticsBytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
                _bytesThisSecond += logisticsBytes.Length;
            }
        }
    }

    private AircraftState BuildOnlineOpsSpawnState(
        AircraftDefinition definition,
        in SpawnSlotAssignment assignment,
        IGroundSurface ground,
        double fuelFraction,
        bool airborne)
    {
        TerrainOrigin origin = GlobeOrigin ?? DefaultWeatherOrigin;
        if (airborne)
        {
            GlobeGeodesy.Utm utm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(assignment.Lat, assignment.Lon));
            double east = utm.East - origin.Easting;
            double north = utm.North - origin.Northing;
            double gridHeadingRad = assignment.HeadingDeg * DeterministicMath.DegToRad - utm.Convergence;
            double altM = DeterministicMath.Max(assignment.AltitudeM, ground.HeightAt(east, north) + 300.0);
            double speedMs = OnlineMissionModeHelpers.ResolveSafeAirborneSpeedMs(definition, assignment.AirspeedMs, altM);
            AircraftState airSpawn = AircraftState.CreateAirborne(definition, altM, speedMs, gridHeadingRad, east, north);
            airSpawn.FuelKg = definition.FuelMassKg * fuelFraction;
            airSpawn.MassKg = definition.ZeroFuelMassKg + airSpawn.FuelKg;
            return airSpawn;
        }

        double spawnEast;
        double spawnNorth;
        double spawnGridHeadingRad;
        AirfieldSurface? airfieldSurface = ground as AirfieldSurface;
        IReadOnlyList<AirfieldPlacementSpec> placements = airfieldSurface?.Airfields ?? Airfield.RegisteredAirfields;
        int matchedIndex = FindAirfieldPlacementIndex(placements, assignment.AirfieldId);
        if (matchedIndex >= 0)
        {
            airfieldSurface?.WarmAirfield(matchedIndex);
            AirfieldRunwayPlacement rwy = placements[matchedIndex].PrimaryRunway;
            double alongFromCenter = assignment.LocalAlongMeters - rwy.LengthMeters * 0.5;
            spawnEast = rwy.CenterEast + rwy.FwdE * alongFromCenter + rwy.RightE * assignment.LocalLateralMeters;
            spawnNorth = rwy.CenterNorth + rwy.FwdN * alongFromCenter + rwy.RightN * assignment.LocalLateralMeters;
            spawnGridHeadingRad = rwy.GridHeadingRad;
        }
        else
        {
            GlobeGeodesy.Utm utm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(assignment.Lat, assignment.Lon));
            spawnEast = utm.East - origin.Easting;
            spawnNorth = utm.North - origin.Northing;
            spawnGridHeadingRad = assignment.HeadingDeg * DeterministicMath.DegToRad - utm.Convergence;
        }

        AircraftState groundSpawn = AircraftState.CreateOnGround(
            definition, ground.HeightAt(spawnEast, spawnNorth), spawnGridHeadingRad, spawnEast, spawnNorth, speedMs: 0.0);
        groundSpawn.FuelKg = definition.FuelMassKg * fuelFraction;
        groundSpawn.MassKg = definition.ZeroFuelMassKg + groundSpawn.FuelKg;
        return groundSpawn;
    }

    private static int FindAirfieldPlacementIndex(IReadOnlyList<AirfieldPlacementSpec> placements, string airfieldId)
    {
        for (int i = 0; i < placements.Count; i++)
            if (string.Equals(placements[i].Id, airfieldId, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    private bool TryFindAircraftType(string aircraftId, out byte aircraftType)
    {
        if (!string.IsNullOrWhiteSpace(aircraftId))
        {
            string trimmed = aircraftId.Trim();
            for (int i = 0; i < _definitions.Length && i <= byte.MaxValue; i++)
            {
                if (string.Equals(_definitions[i].Id, trimmed, StringComparison.OrdinalIgnoreCase))
                {
                    aircraftType = (byte)i;
                    return true;
                }
            }
        }

        aircraftType = 0;
        return false;
    }

    private byte AllocatePlayerSlotId()
    {
        for (byte candidate = 1; candidate <= MaxPlayers; candidate++)
            if (!_playersById.ContainsKey(candidate)) return candidate;
        return 0;
    }

    private long FindPeerIdForPlayer(byte playerId)
    {
        foreach ((long peerId, ServerPlayer p) in _players)
            if (p.Id == playerId) return peerId;
        return 0;
    }

    private long ResolveAirKillerPeerId(ServerPlayer victim, long victimPeerId)
    {
        long bestKiller = 0;
        double bestDamage = 1.0;
        foreach ((long attackerPeerId, ServerPlayer attacker) in _players)
        {
            if (attackerPeerId == victimPeerId || attacker.Id == victim.Id) continue;
            if (attacker.Targets.TryGetValue(victim.Id, out DamageTarget? target))
            {
                double dealt = target.MaxHealth - target.Health;
                if (dealt > bestDamage)
                {
                    bestDamage = dealt;
                    bestKiller = attackerPeerId;
                }
            }
        }

        return bestKiller;
    }

    private void GetPlayerGeodetic(ServerPlayer player, out double latDeg, out double lonDeg)
    {
        if (player.Globe is { } flight)
        {
            latDeg = flight.GeodeticPosition.Latitude / GlobeGeodesy.Degrees;
            lonDeg = flight.GeodeticPosition.Longitude / GlobeGeodesy.Degrees;
            return;
        }

        WeatherPresetDiscovery.LocalToGeodetic(
            GlobeOrigin ?? DefaultWeatherOrigin,
            player.Sim.State.Position.X, player.Sim.State.Position.Y,
            out latDeg, out lonDeg);
    }
}
