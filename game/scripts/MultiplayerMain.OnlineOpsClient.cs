using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.Map;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private AirfieldStreamer? _airfields;
    private ReadyRoomPanel? _readyRoomPanel;
    private OnlineDebriefOverlay? _onlineDebriefOverlay;
    private NavigationChartPanel? _mpKneeboardPanel;
    private bool _mpKneeboardOpen;
    private bool _prevMpKneeboardKey;
    private bool _prevMpKneeboardZoomOutKey;
    private bool _prevMpKneeboardZoomInKey;

    private bool _clientOnlineOpsEventsWired;
    private bool _fullRosterExpanded;
    private string _activeOnlineOperationId = string.Empty;
    private string _cachedBriefingCatalogDate = string.Empty;
    private AirfieldCatalog? _cachedBriefingCatalog;
    private string _playerVisualAircraftId = string.Empty;
    private string? _readyRoomShotPath;
    private bool _readyRoomShotInitialized;
    private int _readyRoomShotWaitFrames;
    private const double LogbookLogThrottleSeconds = 5.0;
    private string _lastLogbookLogSig = string.Empty;
    private double _logbookLogCooldownS;
    private double _clientBriefingReceivedTimeS;

    private bool IsOnlineOpsUiOpen() =>
        (_readyRoomPanel is { IsOpen: true }) || (_onlineDebriefOverlay is { IsOpen: true });

    private void InitOnlineOpsVisuals(CanvasLayer hudLayer)
    {
        _playerVisualAircraftId = _definition.Id;

        _mpKneeboardPanel = new NavigationChartPanel();
        hudLayer.AddChild(_mpKneeboardPanel);
        _mpKneeboardPanel.PointerInteractionStarted += OnMpNavMapPointerInteractionStarted;
        _mpKneeboardPanel.LargeModeChanged += OnMpNavMapLargeModeChanged;
        RefreshOnlineKneeboardCatalog();

        _readyRoomPanel = new ReadyRoomPanel();
        AddChild(_readyRoomPanel);
        _readyRoomPanel.Build();
        _readyRoomPanel.CoalitionSelected += OnReadyRoomCoalitionSelected;
        _readyRoomPanel.SortieRequested += OnReadyRoomSortieRequested;
        _readyRoomPanel.LogbookRefreshRequested += OnReadyRoomLogbookRefreshRequested;
        _readyRoomPanel.SquadronTagChangeRequested += OnReadyRoomSquadronTagChangeRequested;
        _readyRoomPanel.ServerAdminRequested += OnReadyRoomServerAdminRequested;
        _readyRoomPanel.LeaveServerRequested += LeaveServer;
        _readyRoomPanel.SettingsChanged += OnInGameSettingsChanged;

        if (_inGameMenu is not null)
        {
            _inGameMenu.AdminNextOperationRequested += OnInGameAdminNextOperationRequested;
            _inGameMenu.AdminSwitchOperationRequested += OnInGameAdminSwitchOperationRequested;
            _inGameMenu.AdminSetPlayModeRequested += OnInGameAdminSetPlayModeRequested;
        }

        _onlineDebriefOverlay = new OnlineDebriefOverlay();
        AddChild(_onlineDebriefOverlay);
        _onlineDebriefOverlay.Build();
        _onlineDebriefOverlay.ReturnToReadyRoomRequested += OnDebriefReturnToReadyRoom;
    }

    private void BuildGlobeAirfieldStreamer(
        AirfieldProfileLibrary profileLibrary,
        AirfieldPlacementSpec[] resolvedAirfields)
    {
        if (_airfields is not null)
        {
            _airfields.QueueFree();
            _airfields = null;
        }

        _airfields = new AirfieldStreamer(
            _geographicCollision ?? _map,
            _map.Meta.Origin,
            resolvedAirfields,
            profileLibrary,
            _map.Meta.Id,
            ReadOption("--airfield-profile"),
            ReadOption("--airfield-surface"),
            _terrain.GetAirfieldOrtho(),
            () => _weatherPreset,
            _renderOrigin.Globe,
            enableProps: !HasFlag("--no-airfield-props"),
            airfieldSurface: _ground as AirfieldSurface);
        _worldRoot.AddChild(_airfields);
    }

    private void RebuildGlobeAirfieldStreamerForDate(AirfieldPlacementSpec[] resolvedAirfields)
    {
        if (_headlessClient || !_globe || _worldRoot is null || _terrain is null)
        {
            return;
        }

        BuildGlobeAirfieldStreamer(Airfield.LoadProfileLibrary(), resolvedAirfields);
        if (_localSim is not null)
        {
            _airfields?.SetFocus(_localSim.State.Position.X, _localSim.State.Position.Y, immediate: false);
        }
    }

    private void EnsureFullAircraftDefinitionsRoster()
    {
        if (_fullRosterExpanded)
        {
            return;
        }

        _fullRosterExpanded = true;
        if (_definitions.Length >= AircraftRegistry.All.Count)
        {
            return;
        }

        var list = new List<AircraftDefinition>(AircraftRegistry.All.Count);
        var seen = new HashSet<string>(StringComparer.Ordinal);
        string[] legacyPrefix = ["spitfire-mk9", "bf109-g6", "spitfire-mk14", "b17g"];
        for (int i = 0; i < legacyPrefix.Length; i++)
        {
            if (i < _definitions.Length && string.Equals(_definitions[i].Id, legacyPrefix[i], StringComparison.Ordinal))
            {
                list.Add(_definitions[i]);
                seen.Add(_definitions[i].Id);
            }
            else if (seen.Add(legacyPrefix[i]))
            {
                list.Add(LoadAircraft(legacyPrefix[i]));
            }
        }

        var extraIds = new List<string>(AircraftRegistry.All.Count);
        for (int i = 0; i < AircraftRegistry.All.Count; i++)
        {
            string id = AircraftRegistry.All[i].Id;
            if (!seen.Contains(id))
            {
                extraIds.Add(id);
            }
        }

        extraIds.Sort(StringComparer.Ordinal);
        for (int i = 0; i < extraIds.Count; i++)
        {
            list.Add(LoadAircraft(extraIds[i]));
        }

        _definitions = list.ToArray();
    }

    private void RebuildLocalVisualIfAircraftChanged(byte aircraftType)
    {
        if (_headlessClient || string.Equals(_playerVisualAircraftId, _definition.Id, StringComparison.Ordinal))
        {
            return;
        }

        if (_playerVisual is not null)
        {
            RemoveChild(_playerVisual);
            _playerVisual.QueueFree();
        }

        _playerVisual = new AircraftVisual();
        _playerVisual.Build(
            _definition.Id,
            aircraftType == 1
                ? new Color(0.42f, 0.44f, 0.42f)
                : new Color(0.20f, 0.27f, 0.17f));
        AircraftLiverySelection sortieLivery = GameSettings.GetEffectiveLivery(_definition.Id);
        _playerVisual.ApplyLivery(sortieLivery);
        _client?.SendLocalLivery(sortieLivery);
        _playerVisual.SetContrailsEnabled(!_noContrails);
        _playerVisual.Visible = false;
        if (DisplayServer.GetName() != "headless" && !HasFlag("--no-warmup"))
        {
            _playerVisual.PrewarmCockpit(true);
        }

        AddChild(_playerVisual);
        _playerSmoke = new DamageSmoke();
        _playerVisual.GetSmokeAnchor().AddChild(_playerSmoke);
        _playerSmoke.Build();
        _playerVisualAircraftId = _definition.Id;

        // Force crew manifest, bombing spec, and bombardier nose frame to rebuild for the new airframe.
        _mpCrewConfiguredSim = null;
        _mpBombingConfiguredSim = null;
        _mpBombardierNoseFrame = null;
        _cameraMode = CameraMode.Cockpit;
    }

    private void EnsureClientOnlineOpsEventsWired()
    {
        if (_client is null || _clientOnlineOpsEventsWired)
        {
            return;
        }

        _clientOnlineOpsEventsWired = true;
        _client.MissionBriefingReceived += OnClientMissionBriefing;
        _client.FrontlineStateReceived += OnClientFrontlineState;
        _client.ObjectiveUpdateReceived += OnClientObjectiveUpdate;
        _client.SortieResultReceived += OnClientSortieResult;
        _client.GciVectorReceived += OnClientGciVector;
        _client.RosterUpdateReceived += OnClientRosterUpdate;
        _client.LogisticsStateReceived += OnClientLogisticsState;
        _client.LogbookSnapshotReceived += OnClientLogbookSnapshot;
        EnsureClientAdminEventsWired();

        if (_client.LatestBriefing is { } br) OnClientMissionBriefing(br);
        if (_client.LatestFrontline is { } fl) OnClientFrontlineState(fl);
        if (_client.LatestObjectives is { } ob) OnClientObjectiveUpdate(ob);
        if (_client.LatestRoster is { } ro) OnClientRosterUpdate(ro);
        if (_client.LatestGciVector is { } gci) OnClientGciVector(gci);
        if (_client.LatestLogistics is { } lg) OnClientLogisticsState(lg);
        if (_client.LatestLogbook is { } lb) OnClientLogbookSnapshot(lb);
    }

    private void TickOnlineOpsClient(double delta)
    {
        EnsureClientOnlineOpsEventsWired();
        if (delta > 0.0 && _logbookLogCooldownS > 0.0)
        {
            _logbookLogCooldownS = Math.Max(0.0, _logbookLogCooldownS - delta);
        }

        _client?.TickOnlineOps(delta);
        TickOnlineTrafficClient(delta);
        TickOnlineGciClient(delta);
        TickOnlineLogisticsClient(delta);
        TickBlitzClientBanners(delta);

        if (!_headlessClient)
        {
            TickReadyRoomShotCapture();
            _readyRoomPanel?.TickClock(delta);
            if (_localSim is not null)
            {
                _airfields?.SetFocus(_localSim.State.Position.X, _localSim.State.Position.Y);
                SyncMpKneeboardPanel();
            }
            else if (_mpKneeboardPanel is not null)
            {
                _mpKneeboardPanel.Visible = false;
            }
        }
    }

    private void OnClientMissionBriefing(OnlineBriefingPacket briefing)
    {
        EnsureFullAircraftDefinitionsRoster();
        _clientBriefingReceivedTimeS = Time.GetTicksMsec() * 0.001;
        bool opChanged = !string.IsNullOrEmpty(_activeOnlineOperationId)
            && !string.Equals(_activeOnlineOperationId, briefing.OperationId, StringComparison.Ordinal);
        if (opChanged)
        {
            ResetOnlineTrafficState();
            ClearOnlineGciAlerts();
            ResetOnlineLogisticsState();
            ClearLocalFlightForOperationSwitch();
            ResetBlitzClientStateOnOperationChange();
        }

        if (!EnsureClientTheatreForBriefing(briefing))
        {
            return;
        }
        _activeOnlineOperationId = briefing.OperationId;
        _inGameMenu?.UpdateAdminPlaylist(
            _client?.LatestLogbook?.PlaylistOperationIds,
            _client?.LatestLogbook?.ActiveOperationIndex ?? -1,
            briefing.OperationId,
            briefing.Title);
        _inGameMenu?.UpdateAdminPlayMode(briefing.PlayMode, briefing.CoopPlayerCoalition, briefing.Coalitions);

        bool autoDeployingBlitz = TryAutoDeployBlitzSortie(briefing);
        if (_headlessClient || _readyRoomPanel is null)
        {
            return;
        }

        AirfieldCatalog catalog = ResolveCatalogForDate(briefing.MissionDate);
        _readyRoomPanel.UpdateBriefing(briefing, catalog);
        _mpKneeboardPanel?.SetOnlineBriefing(briefing, _client?.ActiveSortieCoalition);
        _mpKneeboardPanel?.SetOnlineLogisticsOverlay(_client?.LatestLogistics);
        if (_weatherPreset is not null)
        {
            _readyRoomPanel.SetWeatherPreset(_weatherPreset);
        }

        bool suppressReadyRoomForBlitz = autoDeployingBlitz
            || (_blitzAutoRespawnBannerRemainingS > 0.0 && briefing.AutoRespawn && !briefing.InDebrief && !_blitzPausedInReadyRoom);
        if (!suppressReadyRoomForBlitz
            && _client is { InReadyRoom: true }
            && (_onlineDebriefOverlay is null || !_onlineDebriefOverlay.IsOpen))
        {
            HideFlightHudForReadyRoom();
            _readyRoomPanel.Open();
            Input.MouseMode = Input.MouseModeEnum.Visible;
        }
    }

    private bool TryFormatActiveOperationDebriefBanner(out string banner)
    {
        banner = string.Empty;
        if (_client?.LatestBriefing is not { InDebrief: true } briefing)
        {
            return false;
        }

        double elapsed = Math.Max(0.0, Time.GetTicksMsec() * 0.001 - _clientBriefingReceivedTimeS);
        int debRem = Math.Max(0, (int)Math.Ceiling(briefing.DebriefRemainingSeconds - elapsed));
        string winner;
        if (string.IsNullOrWhiteSpace(briefing.WinnerCoalition))
        {
            winner = LocalizationService.Tr("online.ready.draw");
        }
        else
        {
            string fallback = briefing.WinnerCoalition;
            for (int i = 0; i < briefing.Coalitions.Count; i++)
            {
                if (string.Equals(briefing.Coalitions[i].Id, briefing.WinnerCoalition, StringComparison.OrdinalIgnoreCase))
                {
                    fallback = briefing.Coalitions[i].DisplayName;
                    break;
                }
            }
            winner = ReadyRoomPanel.LocalizeCoalitionName(briefing.WinnerCoalition, fallback);
        }

        string bannerKey = briefing.MissionProfile == OnlineMissionProfile.BlitzWaveDefense
            ? "online.blitz.round_ending_banner"
            : "online.ready.mission_debrief_banner";
        banner = LocalizationService.Tr(bannerKey, winner, debRem);
        return true;
    }

    private void OnClientFrontlineState(OnlineFrontlinePacket frontline)
    {
        _readyRoomPanel?.UpdateFrontline(frontline);
        _mpKneeboardPanel?.SetOnlineOperationOverlay(
            frontline, _client?.LatestObjectives, _client?.ActiveSortieCoalition, _onlineGciAlerts);
        OnClientFrontlineStateForLogistics(frontline);
    }

    private void OnClientObjectiveUpdate(OnlineObjectivePacket objectives)
    {
        _readyRoomPanel?.UpdateObjectives(objectives);
        _mpKneeboardPanel?.SetOnlineOperationOverlay(
            _client?.LatestFrontline, objectives, _client?.ActiveSortieCoalition, _onlineGciAlerts);
    }

    private void OnClientRosterUpdate(OnlineRosterPacket roster)
    {
        _readyRoomPanel?.UpdateRoster(roster, _client?.LocalPeerId ?? 0L);
    }

    private void OnClientLogbookSnapshot(OnlineLogbookSnapshotPacket snapshot)
    {
        if (snapshot is null) return;
        if (!_headlessClient)
        {
            _readyRoomPanel?.UpdateLogbook(snapshot);
            _inGameMenu?.UpdateAdminPlaylist(
                snapshot.PlaylistOperationIds,
                snapshot.ActiveOperationIndex,
                _client?.LatestBriefing?.OperationId ?? _activeOnlineOperationId,
                _client?.LatestBriefing?.Title);
        }

        string activeOp = snapshot.ActiveOperationIndex >= 0 && snapshot.ActiveOperationIndex < snapshot.PlaylistOperationIds.Count
            ? snapshot.PlaylistOperationIds[snapshot.ActiveOperationIndex]
            : (!string.IsNullOrEmpty(_activeOnlineOperationId) ? _activeOnlineOperationId : "none");
        string sig = $"callsign={snapshot.DisplayCallsign} tag={snapshot.SquadronTag} sorties={snapshot.Sorties} " +
                     $"score={snapshot.Score} leaderboard={snapshot.LeaderboardRows.Count} " +
                     $"playlistOps={snapshot.PlaylistOperationIds.Count} activeOp={activeOp}";
        if (!string.Equals(sig, _lastLogbookLogSig, StringComparison.Ordinal) || _logbookLogCooldownS <= 0.0)
        {
            _lastLogbookLogSig = sig;
            _logbookLogCooldownS = LogbookLogThrottleSeconds;
            GD.Print($"[online-logbook-client] {sig}");
        }
    }

    private void ClearLocalFlightForOperationSwitch()
    {
        if (_localSim is null) return;
        _localSim = null;
        _localGlobe = null;
        _hasWelcome = false;
        _snapshotHistory.Clear();
        _lastSnapshotTick = 0;
        _hasLastSnapshotTick = false;
        _pendingSnapshotPacket = null;
        _accumulator = 0.0;
        _subStepsSinceLastInputSend = 0;
        ResetLocalPredictionState();
        _mpCrewConfiguredSim = null;
        _mpBombingConfiguredSim = null;
        _mpKneeboardOpen = false;
        _mpKneeboardPanel?.SetDisplayMode(NavMapDisplayMode.Hidden);
        if (_headlessClient) return;
        if (_playerVisual is not null) _playerVisual.Visible = false;
        if (_audio is not null) _audio.StreamPaused = true;
        _inGameMenu?.SetFinishSortieVisible(false);
        _onlineDebriefOverlay?.HideOverlay();
    }

    private void OnClientSortieResult(OnlineSortieResultPacket result)
    {
        switch (result.ResultKind)
        {
            case SortieResultKind.SpawnAccepted:
                if (result.AssignedSlotId > 0)
                {
                    _readyRoomPanel?.ClearStatusMessage();
                    _readyRoomPanel?.Close();
                    _onlineDebriefOverlay?.HideOverlay();
                }
                break;

            case SortieResultKind.SpawnRejected:
                _blitzAutoDeploySentForOp = string.Empty;
                _readyRoomPanel?.ShowRejectReason(result.RejectReason);
                break;

            case SortieResultKind.SortieDebrief:
                EnterOnlineOpsDebrief(result);
                break;
        }
    }

    private void OnOnlineOpsWelcomeEnteredFlight()
    {
        OnBlitzClientEnteredFlight();
        if (!_headlessClient)
        {
            _readyRoomPanel?.Close();
            _onlineDebriefOverlay?.HideOverlay();
            if (_inGameMenu is { IsOpen: true } && _client?.LatestBriefing is { AutoDeployOnJoin: true })
            {
                _inGameMenu.Close();
            }
            _hudDirty = true;
            _audio.StreamPaused = false;
            if (_inGameMenu is { IsOpen: false })
            {
                SyncMpMouseModeForCrewStation();
            }

            _inGameMenu?.SetFinishSortieVisible(_client is { IsOnlineOpsSession: true });
            RefreshOnlineKneeboardCatalog();
            _mpKneeboardPanel?.SetOnlineBriefing(_client?.LatestBriefing, _client?.ActiveSortieCoalition);
            _mpKneeboardPanel?.SetOnlineOperationOverlay(
                _client?.LatestFrontline, _client?.LatestObjectives, _client?.ActiveSortieCoalition, _onlineGciAlerts);
            _mpKneeboardPanel?.SetOnlineLogisticsOverlay(_client?.LatestLogistics);
        }
    }

    private void EnterOnlineOpsDebrief(OnlineSortieResultPacket result)
    {
        if (TryHandleBlitzAutoRespawnDebrief(result))
        {
            return;
        }

        // Cleanly clear local flight sim state WITHOUT disconnecting ENet.
        _localSim = null;
        _localGlobe = null;
        _hasWelcome = false;
        _snapshotHistory.Clear();
        _lastSnapshotTick = 0;
        _hasLastSnapshotTick = false;
        _pendingSnapshotPacket = null;
        _accumulator = 0.0;
        _subStepsSinceLastInputSend = 0;
        ResetLocalPredictionState();
        _mpCrewConfiguredSim = null;
        _mpBombingConfiguredSim = null;
        _mpKneeboardOpen = false;
        _mpKneeboardPanel?.SetDisplayMode(NavMapDisplayMode.Hidden);

        if (_headlessClient)
        {
            return;
        }

        if (_playerVisual is not null)
        {
            _playerVisual.Visible = false;
        }

        if (_audio is not null)
        {
            _audio.StreamPaused = true;
        }

        if (_storeVisual is not null)
        {
            _storeVisual.QueueFree();
            _storeVisual = null!;
        }

        _inGameMenu?.SetFinishSortieVisible(false);
        if (_inGameMenu is { IsOpen: true })
        {
            _inGameMenu.Close();
        }

        HideFlightHudForReadyRoom();
        Input.MouseMode = Input.MouseModeEnum.Visible;

        string opTitle = _client?.LatestBriefing?.Title ?? _map.Meta.Name;
        string acName = !string.IsNullOrWhiteSpace(_client?.ActiveSortieAircraftId)
            ? AircraftRegistry.DisplayNameFor(_client.ActiveSortieAircraftId)
            : _definition.DisplayName;
        _onlineDebriefOverlay?.ShowDebrief(result, opTitle, acName);
    }

    private void OnDebriefReturnToReadyRoom()
    {
        if (_readyRoomPanel is not null)
        {
            _readyRoomPanel.ClearStatusMessage();
            _readyRoomPanel.Open();
            Input.MouseMode = Input.MouseModeEnum.Visible;
        }
    }

    private void OnReadyRoomCoalitionSelected(string coalitionId)
    {
        _client?.SendSelectCoalition(coalitionId);
    }

    private void OnReadyRoomSortieRequested(OnlineSortieRequestPacket req)
    {
        _blitzPausedInReadyRoom = false;
        _client?.SendSortieSpawn(
            req.Coalition,
            req.AirfieldId,
            req.SpawnKind,
            req.AircraftId,
            req.LoadoutName,
            req.FuelFraction,
            req.ConvergenceMeters);
    }

    private void OnReadyRoomLogbookRefreshRequested(string operationFilter) =>
        _client?.SendLogbookRequest(operationFilter);

    private void OnReadyRoomSquadronTagChangeRequested(string tag) =>
        _client?.SendSetSquadronTag(tag);

    private void OnReadyRoomServerAdminRequested()
    {
        EnsureClientAdminEventsWired();
        _inGameMenu?.OpenAdminDirectly();
    }

    private void OnInGameAdminNextOperationRequested()
    {
        _blitzPausedInReadyRoom = false;
        _client?.SendAdminNextOperation();
    }

    private void OnInGameAdminSwitchOperationRequested(string operationId)
    {
        _blitzPausedInReadyRoom = false;
        _client?.SendAdminSwitchOperation(operationId);
    }

    private void OnInGameAdminSetPlayModeRequested(OnlinePlayMode mode, string coopCoalition) =>
        _client?.SendAdminSetPlayMode(mode, coopCoalition);

    private void OnInGameFinishSortieRequested()
    {
        if (_client is { IsOnlineOpsSession: true })
        {
            _blitzPausedInReadyRoom = true;
            _client.SendFinishSortie();
        }
    }

    private void HideFlightHudForReadyRoom()
    {
        if (_hud is not null) _hud.Visible = false;
        if (_keyLegend is not null) _keyLegend.Visible = false;
        if (_crosshair is not null) _crosshair.Visible = false;
        if (_message is not null) _message.Visible = false;
        if (_compassPanel is not null) _compassPanel.Visible = false;
        if (_enginePanel is not null) _enginePanel.Visible = false;
        if (_telemetryGraphPanel is not null) _telemetryGraphPanel.Visible = false;
        if (_visualCaptionsPanel is not null) _visualCaptionsPanel.Visible = false;
        if (_radioFeedPanel is not null) _radioFeedPanel.Visible = false;
        if (_mpKneeboardPanel is not null) _mpKneeboardPanel.Visible = false;
    }

    private void OnMpNavMapPointerInteractionStarted()
    {
        _mpCrewControl.OnUiOverlayPointerPressed();
    }

    private void OnMpNavMapLargeModeChanged(bool largeOpen)
    {
        _mpKneeboardOpen = _mpKneeboardPanel?.IsAnyOpen ?? false;
        if (!largeOpen)
        {
            _mpCrewControl.OnUiOverlayClosed(Input.IsMouseButtonPressed(MouseButton.Left));
        }

        SyncMpMouseModeForCrewStation();
    }

    private void ReadMpKneeboardControls()
    {
        bool mapKey = Input.IsPhysicalKeyPressed(Key.M);
        if (mapKey && !_prevMpKneeboardKey && _mpKneeboardPanel is not null)
        {
            if (Input.IsKeyPressed(Key.Shift))
            {
                _mpKneeboardPanel.ToggleLarge();
            }
            else
            {
                _mpKneeboardPanel.ToggleCompact();
            }
            _mpKneeboardOpen = _mpKneeboardPanel.IsAnyOpen;
        }

        _prevMpKneeboardKey = mapKey;

        if (_mpKneeboardPanel is { IsAnyOpen: true } && _hudVisible)
        {
            bool zoomOutKey = Input.IsPhysicalKeyPressed(Key.Minus) || Input.IsPhysicalKeyPressed(Key.KpSubtract);
            if (zoomOutKey && !_prevMpKneeboardZoomOutKey) _mpKneeboardPanel.ZoomOut();
            _prevMpKneeboardZoomOutKey = zoomOutKey;

            bool zoomInKey = Input.IsPhysicalKeyPressed(Key.Equal) || Input.IsPhysicalKeyPressed(Key.KpAdd);
            if (zoomInKey && !_prevMpKneeboardZoomInKey) _mpKneeboardPanel.ZoomIn();
            _prevMpKneeboardZoomInKey = zoomInKey;
        }
    }

    private void RefreshOnlineKneeboardCatalog()
    {
        if (_mpKneeboardPanel is null || _map is null)
        {
            return;
        }

        TerrainOrigin origin = _map.Meta.Origin;
        AirfieldCatalog airfieldCatalog = Airfield.RegisteredCatalog;
        AirfieldPlacementSpec[] specs = Airfield.RegisteredAirfields;
        var airfields = new KneeboardAirfieldEntry[specs.Length];
        for (int i = 0; i < specs.Length; i++)
        {
            AirfieldPlacementSpec resolved = specs[i];
            AirfieldSpec? afSpec = airfieldCatalog.FindById(resolved.Id);
            airfields[i] = new KneeboardAirfieldEntry(
                KneeboardMapModel.ShortenAirfieldName(afSpec?.Name ?? resolved.Id),
                resolved.CenterEast,
                resolved.CenterNorth,
                resolved.Latitude,
                resolved.Longitude,
                resolved.TrueHeadingDeg,
                resolved.LengthMeters,
                resolved.IsDefault,
                afSpec?.Tier ?? 1);
        }

        _mpKneeboardPanel.Configure(_definition.DisplayName, airfields, origin, _riverData);
        _mpKneeboardPanel.SetTerrainSource(_map, _waterMask, _terrainDirectory, origin, structures: _structures);
        _mpKneeboardPanel.SetZoomScale(KneeboardZoomScale.Sector);
    }

    private void SyncMpKneeboardPanel()
    {
        if (_mpKneeboardPanel is null || _localSim is null)
        {
            return;
        }

        _mpKneeboardOpen = _mpKneeboardPanel.IsAnyOpen;
        bool show = _hudVisible && _mpKneeboardOpen && !(_inGameMenu is { IsOpen: true }) && !IsOnlineOpsUiOpen();
        _mpKneeboardPanel.Visible = show;
        if (!show)
        {
            return;
        }

        double eastM = _localSim.State.Position.X;
        double northM = _localSim.State.Position.Y;
        bool useGlobe = _localGlobe is not null;
        double latDeg = 0.0, lonDeg = 0.0;
        double headingDeg;
        if (_localGlobe is { } gf)
        {
            latDeg = gf.PositionMsl.Latitude / GlobeGeodesy.Degrees;
            lonDeg = gf.PositionMsl.Longitude / GlobeGeodesy.Degrees;
            headingDeg = HudCompassModel.WrapDegrees(gf.TrueHeading / GlobeGeodesy.Degrees);
        }
        else
        {
            headingDeg = HudCompassModel.HeadingDegreesFromEnuOrientation(_localSim.State.Orientation);
        }

        double agl = _localGlobe?.HeightAboveGround
            ?? (_localSim.State.AltitudeMeters - _ground.HeightAt(eastM, northM));
        double windDir = _weatherVisual?.LatestSample?.WindDirectionDeg ?? _weatherPreset?.SurfaceWindDirectionDeg ?? 0.0;
        double windSpd = _weatherVisual?.LatestSample?.WindSpeedMs ?? _weatherPreset?.SurfaceWindSpeedMs ?? 0.0;

        _mpKneeboardPanel.BeginEntities();
        float bottomReserve = _enginePanel is { Visible: true }
            ? _enginePanel.Size.Y * Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f) + 30.0f
            : 0.0f;

        var snapshot = new KneeboardPlayerSnapshot(
            eastM, northM, latDeg, lonDeg, useGlobe, headingDeg,
            _localSim.Telemetry.SpeedMs, _localSim.State.AltitudeMeters, agl,
            windDir, windSpd, _sunElevationDeg);
        bool gunnerCaptured = _cameraMode == CameraMode.Gunner
            && _mpCrewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner)
            && Input.MouseMode == Input.MouseModeEnum.Captured;
        _mpKneeboardPanel.SyncFrom(in snapshot, GameSettings.HudScale, GetViewport().GetVisibleRect().Size, bottomReserve, gunnerCaptured);
    }

    private AirfieldCatalog ResolveCatalogForDate(string missionDateIso)
    {
        if (!string.IsNullOrEmpty(missionDateIso)
            && string.Equals(_cachedBriefingCatalogDate, missionDateIso, StringComparison.Ordinal)
            && _cachedBriefingCatalog is not null)
        {
            return _cachedBriefingCatalog;
        }

        AirfieldCatalog resolved = MissionDate.TryParse(missionDateIso, out MissionDate parsed)
            ? Airfield.LoadCatalog().FilterForTheatre(_activeTheatreId).FilterForDate(parsed)
            : Airfield.RegisteredCatalog;
        _cachedBriefingCatalogDate = missionDateIso;
        _cachedBriefingCatalog = resolved;
        return resolved;
    }

    private void TickReadyRoomShotCapture()
    {
        if (!_readyRoomShotInitialized)
        {
            _readyRoomShotInitialized = true;
            _readyRoomShotPath = ReadOption("--ready-room-shot");
            if (string.IsNullOrWhiteSpace(_readyRoomShotPath) || _readyRoomPanel is null)
            {
                return;
            }

            PopulateStandaloneReadyRoomForScreenshot();
            _readyRoomShotWaitFrames = 4;
            return;
        }

        if (string.IsNullOrWhiteSpace(_readyRoomShotPath) || _screenshotStarted)
        {
            return;
        }

        if (_readyRoomShotWaitFrames > 0)
        {
            _readyRoomShotWaitFrames--;
            return;
        }

        _screenshotStarted = true;
        CaptureScreenshot(_readyRoomShotPath);
    }

    private void PopulateStandaloneReadyRoomForScreenshot()
    {
        if (_readyRoomPanel is null)
        {
            return;
        }

        string opSlug = ReadOption("--ready-room-op")?.Trim() ?? "normandy-breakout-1944";
        string opPath = $"res://assets/online_operations/{opSlug}.json";
        if (!FileAccess.FileExists(opPath))
        {
            GD.PushError($"[ready-room-shot] missing operation file: {opPath}");
            GetTree().Quit(2);
            return;
        }

        OperationDefinition op = OperationDefinition.Parse(FileAccess.GetFileAsString(opPath));
        AirfieldCatalog catalog = Airfield.LoadCatalog()
            .FilterForTheatre(op.Theatre)
            .FilterForDate(op.MissionDate);
        var director = new OnlineMissionDirector(op, catalog);

        // Populate realistic active theatre state (sample pilots, stock, partial strike damage; zero emails).
        director.RegisterPeer(101, "Sqn Ldr. Caldwell", "demo:101");
        director.RegisterPeer(102, "F/Lt. Davies", "demo:102");
        director.RegisterPeer(103, "Capt. Miller", "demo:103");
        director.RegisterPeer(201, "Oblt. Hartmann", "demo:201");
        director.RegisterPeer(202, "Uffz. Becker", "demo:202");
        if (director.PlayMode == OnlinePlayMode.Coop)
        {
            string coopSide = director.CoopPlayerCoalition;
            director.SelectCoalition(101, coopSide, out _, out _);
            director.SelectCoalition(102, coopSide, out _, out _);
            director.SelectCoalition(103, coopSide, out _, out _);
        }
        else
        {
            director.SelectCoalition(101, "allies", out _, out _);
            director.SelectCoalition(102, "allies", out _, out _);
            director.SelectCoalition(103, "allies", out _, out _);
            director.SelectCoalition(201, "axis", out _, out _);
            director.SelectCoalition(202, "axis", out _, out _);
        }

        if (string.Equals(op.Id, "normandy-breakout-1944", StringComparison.OrdinalIgnoreCase))
        {
            director.RequestSortie(102, new OnlineSortieRequestPacket(
                SortieRequestAction.Spawn, "allies", "gb-raf-odiham", SpawnKind.AirSpawnGate, "b17g", "12x500lb", 0.85, 250.0),
                out _, out _);
            director.RequestSortie(201, new OnlineSortieRequestPacket(
                SortieRequestAction.Spawn, "axis", "caen-carpiquet", SpawnKind.RunwayThreshold, "bf109-g6", "1x300l-tank", 0.80, 250.0),
                out _, out _);
            director.ApplyStaticTargetHealth("caen-pol", 0.62, attackerPeerId: 102);
            director.ApplyStaticTargetHealth("caen-orne-bridge", 0.78, attackerPeerId: 102);
            director.ApplyStaticTargetHealth("omaha-gold-aaa", 0.85, attackerPeerId: 201);
        }

        director.Tick(System.Math.Min(1140.0, op.DurationSeconds * 0.25)); // 19 min into theatre ops, 25% into short Blitz rounds

        WeatherLibrary weatherLib = WeatherPresetDiscovery.Load(logDiagnostics: false).Library;
        WeatherPreset preset = weatherLib.TryResolve(op.Weather.Preset, out WeatherPreset resolved)
            ? resolved
            : weatherLib.Default;

        HideFlightHudForReadyRoom();
        _readyRoomPanel.UpdateBriefing(director.BuildBriefingPacket(), catalog);
        _readyRoomPanel.UpdateFrontline(director.BuildFrontlinePacket());
        _readyRoomPanel.UpdateObjectives(director.BuildObjectivePacket());
        _readyRoomPanel.UpdateRoster(director.BuildRosterPacket(), localPeerId: 101);
        _readyRoomPanel.UpdateLogbook(ReadyRoomPanel.BuildSampleLogbookSnapshot(op.Id));
        PopulateStandaloneLogisticsForScreenshot(op, director);
        _readyRoomPanel.SetWeatherPreset(preset);
        _readyRoomPanel.SelectTabByName(ReadOption("--ready-room-tab"));

        if (HasFlag("--ready-room-admin") || HasFlag("--ready-room-admin-open"))
        {
            var sampleAdminState = new OidcAdminStatePacket(
                CallerRole: OidcRole.Owner,
                WhitelistEnabled: false,
                StatusMessage: string.Empty,
                Peers: new[]
                {
                    new OidcAdminPeerEntry(101, "Sqn Ldr. Caldwell", "https://accounts.google.com|owner-101", OidcRole.Owner),
                    new OidcAdminPeerEntry(102, "F/Lt. Davies", "https://accounts.google.com|admin-102", OidcRole.Admin),
                    new OidcAdminPeerEntry(201, "Oblt. Hartmann", "https://accounts.google.com|pilot-201", OidcRole.Player),
                },
                Allowlist: new[] { "https://accounts.google.com|pilot-201" },
                Bans: Array.Empty<OidcAdminBanEntry>(),
                Admins: new[]
                {
                    "https://accounts.google.com|admin-102",
                    "squadron-officer@example.test",
                    "config:ops-lead@example.test",
                });
            string[] samplePlaylist =
            {
                "battle-of-britain-1940",
                "el-alamein-1942",
                "kursk-belgorod-1943",
                "normandy-breakout-1944",
                "ardennes-winter-1944",
                "defense-of-the-reich-1945",
                "channel-fighter-sweep-1944",
                "kursk-air-supremacy-1943",
                "big-week-strategic-raids-1944",
                "blitz-london-swarm-defense-1940",
                "ruhr-bomber-swarm-defense-1945",
            };
            int activeSampleIdx = Array.FindIndex(samplePlaylist, id => string.Equals(id, op.Id, StringComparison.OrdinalIgnoreCase));
            OnlineBriefingPacket sampleBriefing = director.BuildBriefingPacket();
            _inGameMenu?.UpdateAdminPlaylist(
                samplePlaylist,
                activeOperationIndex: activeSampleIdx >= 0 ? activeSampleIdx : 3,
                activeOperationId: op.Id,
                activeOperationTitle: op.Title);
            _inGameMenu?.UpdateAdminPlayMode(sampleBriefing.PlayMode, sampleBriefing.CoopPlayerCoalition, sampleBriefing.Coalitions);
            _inGameMenu?.UpdateAdminState(sampleAdminState);
            _readyRoomPanel.SetServerAdminVisible(true);
        }

        _readyRoomPanel.Open();
        if (HasFlag("--ready-room-admin-open"))
        {
            _inGameMenu?.OpenAdminDirectly();
        }

        Input.MouseMode = Input.MouseModeEnum.Visible;
    }
}
