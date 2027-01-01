using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private async void OnAuthenticationFailed(string message)
    {
        GD.Print($"[mp] {message}");
        if (_headlessClient)
        {
            return;
        }

        if (_message is not null)
        {
            _message.Visible = true;
            _message.Text = message;
        }

        await ToSignal(GetTree().CreateTimer(2.5), SceneTreeTimer.SignalName.Timeout);
        LaunchConfig.OpenOnlineSetup = true;
        LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("loading.returning_menu"));
    }

    private void OnServerNotice(string notice)
    {
        GD.Print($"[mp] notice: {notice}");
        if (!_headlessClient && _message is not null)
        {
            _message.Visible = true;
            _message.Text = notice;
        }
    }

    private NetAccessControl? LoadServerAccessControl()
    {
        var ac = new NetAccessControl();
        string? whitelistPath = ReadOption("--whitelist");
        string? banlistPath = ReadOption("--banlist");
        bool requireWhitelist = HasFlag("--require-whitelist");

        if (!string.IsNullOrWhiteSpace(whitelistPath))
        {
            string resolved = System.IO.Path.GetFullPath(whitelistPath);
            try
            {
                if (System.IO.File.Exists(resolved))
                {
                    ac.LoadWhitelist(resolved, forceEnabled: requireWhitelist ? true : null);
                }
                else
                {
                    ac.WhitelistPath = resolved;
                    ac.WhitelistEnabled = true;
                    GD.Print($"[access] Whitelist '{resolved}' does not exist yet; starting with empty whitelist.");
                }
            }
            catch (Exception error)
            {
                GD.PushError($"Failed to load whitelist '{resolved}': {error.Message}");
                return null;
            }
        }

        if (!string.IsNullOrWhiteSpace(banlistPath))
        {
            string resolved = System.IO.Path.GetFullPath(banlistPath);
            try
            {
                if (System.IO.File.Exists(resolved))
                {
                    ac.LoadBanlist(resolved);
                }
                else
                {
                    ac.BanlistPath = resolved;
                    GD.Print($"[access] Banlist '{resolved}' does not exist yet; starting with empty banlist.");
                }
            }
            catch (Exception error)
            {
                GD.PushError($"Failed to load banlist '{resolved}': {error.Message}");
                return null;
            }
        }

        if (requireWhitelist)
        {
            ac.WhitelistEnabled = true;
        }

        return ac;
    }

    private ServerRegistryConfig? LoadServerRegistryConfig(
        string serverName,
        string theatreId,
        WeatherPreset weather,
        string? password,
        NetAccessControl accessControl)
    {
        string? rawUrl = ReadOption("--registry-url");
        if (string.IsNullOrWhiteSpace(rawUrl))
        {
            return null;
        }

        if (!ServerRegistryHttpClient.TryNormalizeRegistryBaseUrl(rawUrl, out Uri? baseUri) || baseUri is null)
        {
            GD.PushWarning($"[registry] ignoring invalid --registry-url '{rawUrl}'");
            return null;
        }

        string? publicHost = ReadOption("--public-host");
        string? token = ReadOption("--registry-token");
        int interval = int.TryParse(
            ReadOption("--registry-interval-s"),
            NumberStyles.Integer,
            CultureInfo.InvariantCulture,
            out int parsedInterval)
            ? ServerRegistryModel.ClampHeartbeatIntervalSeconds(parsedInterval)
            : ServerRegistryModel.DefaultHeartbeatIntervalSeconds;

        return new ServerRegistryConfig
        {
            BaseUri = baseUri,
            ServerName = serverName,
            Port = _port,
            PublicHost = string.IsNullOrWhiteSpace(publicHost) ? null : publicHost.Trim(),
            Theatre = theatreId,
            WeatherPreset = WeatherSituations.ShortName(weather.Name),
            MaxPlayers = NetworkServer.MaxPlayers,
            HasPassword = !string.IsNullOrEmpty(password),
            InitialWhitelist = accessControl.WhitelistEnabled,
            ServerVersion = _globe ? $"{ServerRegistryModel.CurrentServerVersion}-globe" : ServerRegistryModel.CurrentServerVersion,
            BearerToken = string.IsNullOrWhiteSpace(token) ? null : token.Trim(),
            IntervalSeconds = interval,
        };
    }

    private void OnWeather(NetWeather weather)
    {
        if (_weatherMapReceived)
        {
            return;
        }

        ApplyReceivedWeather(weather.ToPreset(), weather.SessionSeed, isRegionalMap: false);
    }

    private void OnWeatherMap(NetWeatherMap weatherMap)
    {
        _weatherMapReceived = true;
        _weatherTimeOffsetSec = weatherMap.ServerTimeSec - _tick * PhysicsDt;
        ApplyReceivedWeather(weatherMap.ToPreset(), weatherMap.SessionSeed, isRegionalMap: true);
        _aircraftWeather ??= new AircraftWeather(() => _weatherSessionSeed, _map.Meta.Origin);
        _aircraftWeather.Effects = weatherMap.Effects;
        if (_netTestRemaining > 0.0)
        {
            GD.Print(CloudFields.Describe(
                weatherMap.Preset, weatherMap.SessionSeed, _map.Meta.Origin, weatherMap.ServerTimeSec));
        }
    }

    private void OnWeatherVersionMismatch(byte serverVersion)
    {
        string reason = $"Incompatible weather version (server={serverVersion}, client={WeatherNetProtocol.Version}). "
            + "Server and client need the same version of the game.";
        GD.PushError($"[mp] {reason}");
        _client?.Disconnect();
        OnAuthenticationFailed(reason);
    }

    /// <summary>
    /// Time of the weather on the server. Clouds and fronts move, so a client that joins later or loses
    /// steps in a hitch must not use its own count.
    /// </summary>
    private double WeatherTimeSec => _tick * PhysicsDt + _weatherTimeOffsetSec;

    private void CorrectWeatherTime(uint snapshotTick)
    {
        double drift = snapshotTick / NetworkServer.TicksPerSecond - WeatherTimeSec;
        if (System.Math.Abs(drift) > 0.5)
        {
            _weatherTimeOffsetSec += drift;
        }
    }

    private void OnSessionTime(NetProtocol.NetSessionTime sessionTime)
    {
        if (ReadOption("--mission-date") is null
            && MissionDate.TryFromPacked(sessionTime.MissionDatePacked, out MissionDate netMissionDate))
        {
            AirfieldCatalog filtered = Airfield.LoadCatalog()
                .FilterForTheatre(_activeTheatreId)
                .FilterForDate(netMissionDate);
            AirfieldPlacementSpec[] resolved = filtered.ResolveAllForTheatre(
                _activeTheatreId, _map.Meta.Origin.Easting, _map.Meta.Origin.Northing, _map.Meta.Crs);
            Airfield.RegisterCatalog(resolved, filtered);
            (_ground as AirfieldSurface)?.ReplaceAirfields(resolved);
            _structureObstacles?.InvalidateLoadedCells();
            RebuildGlobeAirfieldStreamerForDate(resolved);
            RebuildClientStrategicTargetsForDate(netMissionDate);
            RefreshOnlineKneeboardCatalog();
        }

        if (ReadOption("--time-of-day") is not null)
        {
            return;
        }

        if (sessionTime.HasTimeOfDay)
        {
            _timeOfDayUtcHours = sessionTime.UtcHours;
            _monthDay = sessionTime.DayOfYear;
            _weatherVisual?.SetCelestialTime(_timeOfDayUtcHours, _monthDay);
        }

        GD.Print(FormattableString.Invariant(
            $"[mp] session-time: hasTime={sessionTime.HasTimeOfDay} utc={sessionTime.UtcHours:F4} day={sessionTime.DayOfYear} date={sessionTime.MissionDatePacked}"));
    }

    private void ApplyReceivedWeather(WeatherPreset preset, ulong sessionSeed, bool isRegionalMap)
    {
        _weatherPreset = preset;
        _weatherSessionSeed = sessionSeed;
        _weatherReceived = true;
        _readyRoomPanel?.SetWeatherPreset(_weatherPreset);
        _structureDamageFx?.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _detonationFx?.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _targetDestructionAnimator?.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _detonationFx?.SurfaceClassifier.UpdateDesertFlag(_weatherPreset.Name);

        // If the predicted simulator already exists (weather arrived just after the
        // welcome), re-seed its gust stream so it matches the server's copy from here on.
        if (_localSim is not null)
        {
            _localSim.SetTurbulenceSeed(
                WeatherSeed.DeriveAircraftSeed(_weatherSessionSeed, _localId));
        }

        string visibility = _weatherPreset.VisibilityKm is double v ? $"{v:0} km" : "alt";
        string prefix = isRegionalMap ? "[mp] weather-map" : "[mp] weather";
        GD.Print($"{prefix}: {_weatherPreset.Name} "
            + $"wind={_weatherPreset.SurfaceWindSpeedMs * 3.6:F0} km/h "
            + $"from {_weatherPreset.SurfaceWindDirectionDeg:F0} deg "
            + $"turbulence={_weatherPreset.SurfaceTurbulence:F2} "
            + $"visibility={visibility}"
            + (_weatherPreset.Regions.Count > 0 ? $" regions={_weatherPreset.Regions.Count}" : ""));

        // Apply the received visibility to the far terrain / haze now (spec 0015) so the
        // client logs the same [view] line as the single-player client. The local
        // simulator may not exist yet (weather can precede the welcome); the periodic
        // tick then applies it once it does. The headless client has no world.
        if (_localSim is not null && _viewRange is not null)
        {
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, WeatherTimeSec, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
            _viewRange.UpdateViewRange(force: true);
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, WeatherTimeSec, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
        }
        if (_clouds is not null && _renderOrigin.Globe is { } weatherGlobe)
        {
            _clouds.SetWeather(
                _weatherPreset, weatherGlobe,
                _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters);
        }
    }

    private void OnWelcome(byte playerId, NetPlayerState state)
    {
        _localId = playerId;
        _hasWelcome = true;
        EnsureFullAircraftDefinitionsRoster();
        byte type = (byte)System.Math.Clamp((int)state.AircraftType, 0, _definitions.Length - 1);
        _definition = _definitions[type];
        _client?.SyncServerAssignedAircraft(_definition.Id);
        string loadoutName = _globe
            ? _client!.GlobeLoadout
            : (_client is { IsOnlineOpsSession: true } ? _client.ActiveSortieLoadout : _loadoutName);
        _loadout = StoreCatalog.Find(_definition.Id, loadoutName);
        if (_globe && loadoutName.Length > 0 && _loadout is null)
        {
            GD.PushError($"Server loadout '{loadoutName}' is not installed for {_definition.Id}.");
            GetTree().Quit(2);
            return;
        }
        _storeHud.Build(_loadout);

        AircraftState localState = CreateLocalSimulator(playerId, state);
        if (_weatherReceived && _viewRange is not null)
        {
            // Weather arrived before the welcome: apply the range now that the local
            // simulator exists (spec 0015). The headless client has no world.
            _weatherVisual?.ResetCameraVelocity();
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, WeatherTimeSec, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
            _viewRange.UpdateViewRange(force: true);
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, WeatherTimeSec, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
            if (_renderOrigin.Globe is { } welcomeGlobe)
            {
                _clouds?.UpdateGlobe(
                    welcomeGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
            }
        }
        if (!_headlessClient)
        {
            RebuildLocalVisualIfAircraftChanged(type);
            _audio.Configure(_definition, HasFlag("--legacy-engine-audio"), HasFlag("--engine-roar-off"));
            _enginePanel?.Bind(_definition);
            _telemetryGraphPanel?.Reset();
            _graphMaxFrameMs = 0.0;
            _graphLastFrameMs = 0.0;
            _graphPrevGcPause = GC.GetTotalPauseDuration();
            _playerVisual.Visible = true;
            if (_storeVisual is not null)
            {
                _storeVisual.QueueFree();
                _storeVisual = null!;
            }
            _storeVisual = new StoreVisual();
            _storeVisual.Build(_loadout, StoreCatalog.Catalogue, _definition.Id);
            AddChild(_storeVisual);
            UpdateRenderOrigin(force: true);
            _playerVisual.GlobalTransform = LocalTransform();
            if (!_globe)
                _combat.Bind(_localSim!);
            // ADR-0066 Pillar 2: non-blocking spawn warm-up — stream terrain, OSM, structures,
            // and airfields incrementally inside StreamBudget instead of stalling > 1 s on join.
            _terrain.SetFocus(SimBridge.ToGodot(localState.Position), immediatePatches: false);
            _osm.SetFocus(localState.Position.X, localState.Position.Y, immediate: false);
            _structures?.SetFocus(localState.Position.X, localState.Position.Y);
            _structureDamageFx?.SetFocus(localState.Position.X, localState.Position.Y);
            _airfields?.SetFocus(localState.Position.X, localState.Position.Y, immediate: false);
            _camera.GlobalPosition = _playerVisual.GlobalPosition
                + new Vector3(0, 12, 40);
            _snapCamera = true;
            CompactMpHeapForFlight();
        }
        if (_headlessClient && _globe)
            UpdateRenderOrigin(force: true);
        if (_globe)
            _renderOrigin.Epoch = 0;
        _initialOriginNorth = _renderOrigin.North;

        GD.Print($"[mp] welcome: player {playerId} at {state.Position}");

        _snapshotHistory.Clear();
        _lastSnapshotTick = 0;
        _hasLastSnapshotTick = false;
        _accumulator = 0.0;
        _subStepsSinceLastInputSend = 0;
        _client?.ResetSystemsInputState();
        ResetLocalPredictionState();
        ResetRenderPoseTrackToCurrent();

        if (_pendingSnapshotPacket is not null)
        {
            byte[] pending = _pendingSnapshotPacket;
            _pendingSnapshotPacket = null;
            OnSnapshotPacket(pending);
        }

        EnsureClientDamageExtEventsWired();
        EnsureClientAdminEventsWired();
        EnsureClientOnlineOpsEventsWired();
        OnOnlineOpsWelcomeEnteredFlight();
    }

    /// <summary>
    /// Builds the predicted local aircraft for a join or a respawn. A respawn needs a new simulator:
    /// a crash is final, so the old one would stay halted with zero health.
    /// </summary>
    private AircraftState CreateLocalSimulator(byte playerId, NetPlayerState state)
    {
        bool onlineOps = _client is { IsOnlineOpsSession: true };
        LocalReconciliationPolicy.ResolveInitialFuelAndMass(
            _definition, onlineOps, _client?.ActiveSortieFuelFraction ?? 1.0,
            out double initialFuelKg, out double initialMassKg);
        var localState = new AircraftState
        {
            Position = _renderOrigin.Globe?.GridAt(GlobeGeodesy.FromEcef(state.Position)) ?? state.Position,
            VelocityEnu = state.Velocity,
            Orientation = state.Orientation,
            AngularVelocityBody = state.AngularVelocity,
            MassKg = initialMassKg,
            FuelKg = initialFuelKg,
        };

        if (_globe)
        {
            _localGlobe = new GlobeFlight(
                _map.Meta.Origin, _clientGlobeGround?.AirborneSurface ?? _ground, localState, _definition, airborne: true);
            _localGlobe.SetNetworkPose(localState, state.Position, state.Velocity, state.Orientation);
        }
        _localSim = new AircraftSimulator(_definition, localState, _localGlobe ?? _ground,
            _weatherReceived
                ? WeatherSeed.DeriveAircraftSeed(_weatherSessionSeed, playerId)
                : 0xC0FFEE1234UL,
            SimBridge.ObstaclesFor(_obstacles, _localGlobe),
            loadout: _loadout, storeCatalogue: StoreCatalog.Catalogue,
            ammoCatalogue: AmmoCatalog.Catalogue)
        {
            AllowIrreversibleStructuralFailure = false,
        };
        _localSim.SetGearAndFlaps(state.Gear, 0.0);
        _localSim.SyncNetworkEngineRpm(state.Rpm, state.EngineRpm);
        if (onlineOps && _client is { ActiveSortieConvergenceMeters: > 0.0 })
            _localSim.Weapons.SetConvergence(_client.ActiveSortieConvergenceMeters);
        double spawnAgl = _localGlobe is not null
            ? _localGlobe.HeightAboveGround
            : localState.Position.Z - _ground.HeightAt(localState.Position.X, localState.Position.Y);
        bool spawnOnGround = state.Velocity.LengthSquared < 25.0 && spawnAgl < 10.0;
        _gearTarget = spawnOnGround ? 1.0 : 0.0;
        _flapTarget = 0.0;
        _brake = spawnOnGround ? 1.0 : 0.0;
        _mpEngineIgnitionEnabled = true;
        _manualCanopyOpen = false;
        _fireMask = WeaponFireMask.All;
        _fireRockets = false;
        _playerVisual?.SetCanopyOverride(SpitfireExteriorMotionModel.CanopyOverrideMode.Auto, 0.0f);
        if (spawnOnGround)
        {
            _throttle = 0.0;
            _groundThrottleLatch.Arm();
        }
        else
        {
            _throttle = onlineOps ? 0.75 : 0.6;
            _groundThrottleLatch.Disarm();
        }
        if (onlineOps) _mixture = 0.9;
        _flightAssist.Reset();
        _pilotGVisionOverlay?.Reset();
        _mpAssistedControls = null;
        if (_globe)
            _netEngineDamage = new double[_localSim.EngineCount];
        _localServerHealth = state.Health;
        _localSim.Health = state.Health;
        _localSim.Damage.SetComponents(
            state.EngineDamage / 255.0,
            state.ControlDamage / 255.0,
            state.FuelDamage / 255.0);
        _localSim.Damage.SetFire(state.Fire / 255.0);
        return localState;
    }

    private void RespawnLocal(NetPlayerState state)
    {
        CreateLocalSimulator(_localId, state);
        foreach (DamageTarget target in _remoteTargets.Values)
        {
            _localSim!.AddTarget(target);
        }
        if (!_headlessClient)
        {
            if (!_globe)
            {
                _combat.Bind(_localSim!);
            }
            _snapCamera = true;
        }
        _accumulator = 0.0;
        _subStepsSinceLastInputSend = 0;
        _client?.ResetSystemsInputState();
        ResetLocalPredictionState();
        ResetRenderPoseTrackToCurrent();
        GD.Print($"[mp] local respawn: player {_localId} at {state.Position}");
    }

    private void OnSnapshotPacket(byte[] packet)
    {
        if (!_hasWelcome || _localSim is null)
        {
            _pendingSnapshotPacket = packet;
            return;
        }

        if (packet.Length == 0)
        {
            return;
        }

        byte[] wire = packet;
        if (_globe && !GlobeNetProtocol.TryUnwrap(wire, out packet))
        {
            _droppedSnapshotCount++;
            return;
        }

        void Accept(NetSnapshot snapshot, bool delta)
        {
            if (_hasLastSnapshotTick && snapshot.Tick <= _lastSnapshotTick)
            {
                return;
            }
            if (_globe)
            {
                if (snapshot.SelfId != _localId)
                    return;
                GlobeNetProtocol.ReadEntitiesInto(wire, packet.Length, snapshot.Anchor, _netEntitiesScratch);
                bool hasRemoteRound = false;
                bool hasStore = false;
                for (int i = 0; i < _netEntitiesScratch.Count; i++)
                {
                    NetGlobeEntity e = _netEntitiesScratch[i];
                    if (e.Owner != _localId && e.Kind == NetGlobeEntityKind.Round)
                        hasRemoteRound = true;
                    if (e.Kind == NetGlobeEntityKind.Store)
                        hasStore = true;
                }
                if (!hasRemoteRound)
                {
                    NetPlayerState[] players = snapshot.Players;
                    for (int i = 0; i < players.Length; i++)
                    {
                        if (players[i].PlayerId != _localId && players[i].WeaponsFiring)
                        {
                            hasRemoteRound = true;
                            break;
                        }
                    }
                }
                if (hasRemoteRound)
                    _combatSnapshots++;
                if (hasStore)
                    _storeSnapshots++;
                _combat?.SetNetEntities(_netEntitiesScratch, _localId);
            }
            if (delta)
                _deltaSnapshotCount++;
            else
                _fullSnapshotCount++;
            ApplySnapshot(snapshot);
        }

        if (packet[0] is NetProtocol.TypeSnapshot or NetProtocol.TypeSnapshotMulti)
        {
            if (NetProtocol.TryDecodeSnapshotWithReconciliation(packet, out NetSnapshot full))
                Accept(full, delta: false);

            return;
        }

        if (packet[0] is not (NetProtocol.TypeSnapshotDelta or NetProtocol.TypeSnapshotDeltaMulti)
            || !NetProtocol.TryReadDeltaBaseline(packet, out uint baselineTick)
            || !_snapshotHistory.TryGetValue(baselineTick, out NetSnapshot? baseline))
        {
            // The acked baseline is gone; drop it and wait for the next keyframe.
            _droppedSnapshotCount++;
            return;
        }

        if (NetProtocol.TryDecodeSnapshotDeltaWithReconciliation(packet, baseline, out NetSnapshot delta))
            Accept(delta, delta: true);
        else
        {
            _droppedSnapshotCount++;
        }
    }

    private void ApplySnapshot(NetSnapshot snapshot)
    {
        _snapshotCount++;
        _lastSnapshotTick = snapshot.Tick;
        _hasLastSnapshotTick = true;
        CorrectWeatherTime(snapshot.Tick);
        _snapshotHistory[snapshot.Tick] = snapshot;
        if (_snapshotHistory.Count > 90)
        {
            _staleSnapshotTicksScratch.Clear();
            uint oldest = snapshot.Tick > 90 ? snapshot.Tick - 90 : 0;
            foreach (uint tick in _snapshotHistory.Keys)
            {
                if (tick < oldest)
                {
                    _staleSnapshotTicksScratch.Add(tick);
                }
            }

            for (int i = 0; i < _staleSnapshotTicksScratch.Count; i++)
            {
                _snapshotHistory.Remove(_staleSnapshotTicksScratch[i]);
            }
        }

        double now = RemotePoseClockSeconds();
        foreach (NetPlayerState state in snapshot.Players)
        {
            if (state.PlayerId == _localId)
            {
                ReconcileLocalWithPrediction(snapshot, state);
            }
            else if (!_headlessClient || _globe)
            {
                UpdateRemote(snapshot.Tick, now, state);
            }
        }
    }

    private readonly List<uint> _staleSnapshotTicksScratch = new(32);
    private readonly List<byte> _staleRemoteIdsScratch = new(16);

    private void UpdateRemote(uint serverTick, double now, NetPlayerState state)
    {
        if (!_remotes.TryGetValue(state.PlayerId, out RemotePlayer? remote))
        {
            // The visual comes later: ProcessWarmQueue builds the type over the next frames,
            // so the first-appearance frame is not the warm.
            AircraftDefinition remoteDef = _definitions[
                System.Math.Clamp((int)state.AircraftType, 0, _definitions.Length - 1)];
            remote = new RemotePlayer
            {
                AircraftType = state.AircraftType,
                MaxHealth = remoteDef.StructuralHealth,
                AirframeDamage = CreateRemoteAirframeDamage(remoteDef),
            };
            _remotes[state.PlayerId] = remote;
            string typeName = RemoteTypeName(state.AircraftType);
            if (DisplayServer.GetName() == "headless")
            {
                AircraftVisual.Warm(typeName); // no frames to protect, and no renderer to stream to
            }
            else
            {
                AircraftVisual.RequestAsyncPreload(typeName);
            }

            GD.Print($"[mp] remote player {state.PlayerId} appeared " +
                     $"(type {state.AircraftType})");
        }

        if (state.Health > 0.0)
        {
            if (remote.HasState && remote.Current.Health <= 0.0 && !remote.AwaitingRespawnPose)
            {
                ReleaseRemoteWreck(remote);
            }
            if (remote.AwaitingRespawnPose)
            {
                remote.Interpolator.Reset();
                remote.Motion.Reset();
                remote.AwaitingRespawnPose = false;
            }
        }

        remote.LastSeen = now;
        remote.HasState = true;
        remote.Current = state;
        NetworkClient.PushRemotePoseSample(ref remote.Interpolator, serverTick, now, state);
        remote.Motion.Push(serverTick, state.Position, state.Orientation);

        if (_localSim is not null && !_remoteTargets.ContainsKey(state.PlayerId))
        {
            var target = new DamageTarget
            {
                Position = state.Position,
                Radius = 8.0,
                MaxHealth = remote.MaxHealth,
                Health = remote.MaxHealth,
                Static = false,
            };
            _remoteTargets[state.PlayerId] = target;
            _localSim.AddTarget(target);
        }
    }

    /// <summary>
    /// Advances remote aircraft visual construction across frames inside the shared stream budget:
    /// reuses the completed <see cref="AircraftVisual"/> from <see cref="AircraftVisual.StepAsyncPreload"/>
    /// directly for the first waiting peer of that type (instead of freeing and rebuilding it), and
    /// spreads subsequent remote spawns one build stage per frame so joining formations never stall.
    /// </summary>
    private void ProcessWarmQueue()
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("remote-aircraft");
        if (AircraftVisual.StepAsyncPreload(out string type, out AircraftVisual? built))
        {
            GD.Print($"[warmup] mp warmed type={type}");
            if (built is not null)
            {
                bool adopted = false;
                foreach (RemotePlayer remote in _remotes.Values)
                {
                    if (remote.Visual is null && remote.PendingVisual is null && !remote.AwaitingRespawnPose
                        && string.Equals(RemoteTypeName(remote.AircraftType), type, StringComparison.Ordinal))
                    {
                        AttachRemoteVisual(remote, built);
                        adopted = true;
                        break;
                    }
                }

                if (!adopted && !TryAdoptPreloadedOnlineAirVisual(type, built))
                {
                    built.Free();
                }
            }
            return;
        }

        // Continue any in-progress staged build first (one stage per frame).
        foreach (RemotePlayer remote in _remotes.Values)
        {
            if (remote.PendingVisual is not { } pending)
            {
                continue;
            }

            if (remote.AwaitingRespawnPose)
            {
                pending.Free();
                remote.PendingVisual = null;
                remote.PendingBuildStage = 0;
                continue;
            }

            long start = System.Diagnostics.Stopwatch.GetTimestamp();
            int stageIndex = remote.PendingBuildStage;
            bool done = pending.StepStagedBuild(remote.PendingBuildStage++);
            double spent = System.Diagnostics.Stopwatch.GetElapsedTime(start).TotalMilliseconds;
            // Stages 5-6 (MergeLod0 / MergeLods1And2) already report their merge time into
            // StreamBudget and PerfTrace; avoid double-counting them here.
            if (stageIndex < 5)
            {
                StreamBudget.Consume(spent);
                PerfTrace.AddAircraftMerge(spent);
            }
            if (done)
            {
                remote.PendingVisual = null;
                remote.PendingBuildStage = 0;
                AttachRemoteVisual(remote, pending);
            }
            return;
        }

        // Start a staged build for the next waiting remote whose aircraft type is already warmed.
        foreach (RemotePlayer remote in _remotes.Values)
        {
            if (remote.Visual is null && remote.PendingVisual is null && !remote.AwaitingRespawnPose
                && AircraftVisual.IsWarmed(RemoteTypeName(remote.AircraftType)))
            {
                long start = System.Diagnostics.Stopwatch.GetTimestamp();
                var visual = new AircraftVisual();
                Color tint = remote.AircraftType == 1
                    ? new Color(0.42f, 0.44f, 0.42f)
                    : new Color(0.20f, 0.27f, 0.17f);
                bool needsStages = visual.BeginStagedBuild(RemoteTypeName(remote.AircraftType), tint);
                double spent = System.Diagnostics.Stopwatch.GetElapsedTime(start).TotalMilliseconds;
                StreamBudget.Consume(spent);
                PerfTrace.AddAircraftMerge(spent);
                if (needsStages)
                {
                    remote.PendingVisual = visual;
                    remote.PendingBuildStage = 0;
                }
                else
                {
                    AttachRemoteVisual(remote, visual);
                }
                return;
            }
        }
    }

    private void AttachRemoteVisual(RemotePlayer remote, AircraftVisual visual)
    {
        AddChild(visual);
        ApplyRemoteLiveryIfKnown(remote.Current.PlayerId, visual);
        var smoke = new DamageSmoke();
        visual.GetSmokeAnchor().AddChild(smoke);
        smoke.Build();
        remote.Visual = visual;
        remote.Smoke = smoke;
    }

    private string RemoteTypeName(byte aircraftType) =>
        _definitions[Math.Clamp((int)aircraftType, 0, _definitions.Length - 1)].Id;

    private void RemoveStaleRemotes()
    {
        double now = RemotePoseClockSeconds();
        _staleRemoteIdsScratch.Clear();
        foreach ((byte id, RemotePlayer remote) in _remotes)
        {
            if (now - remote.LastSeen > 5.0)
            {
                _staleRemoteIdsScratch.Add(id);
            }
        }

        for (int i = 0; i < _staleRemoteIdsScratch.Count; i++)
        {
            byte id = _staleRemoteIdsScratch[i];
            RemotePlayer remote = _remotes[id];
            if (remote.PendingVisual is { } pendingVisual)
            {
                pendingVisual.Free();
                remote.PendingVisual = null;
                remote.PendingBuildStage = 0;
            }
            if (remote.Visual is not null)
            {
                RemoveChild(remote.Visual);
                remote.Visual.QueueFree();
            }

            _remotes.Remove(id);
            if (_remoteTargets.Remove(id, out DamageTarget? target))
            {
                target.Health = 0.0;
                _localSim?.RemoveTarget(target);
            }
        }
    }

    private static readonly Dictionary<string, AirframeHitboxLayout> s_remoteHitboxLayouts =
        new(StringComparer.Ordinal);

    private static AirframeHitboxLayout GetOrCreateRemoteHitboxLayout(AircraftDefinition def)
    {
        if (!s_remoteHitboxLayouts.TryGetValue(def.Id, out AirframeHitboxLayout? layout))
        {
            layout = AirframeHitboxLayout.FromDefinition(def);
            s_remoteHitboxLayouts[def.Id] = layout;
        }
        return layout;
    }

    private static AirframeDamageState CreateRemoteAirframeDamage(AircraftDefinition def)
    {
        var damage = new AirframeDamageState(def.EngineCount);
        damage.ConfigureAircraftTopology(def, GetOrCreateRemoteHitboxLayout(def));
        return damage;
    }

    private bool _clientDamageExtEventsWired;

    private void EnsureClientDamageExtEventsWired()
    {
        if (_clientDamageExtEventsWired || _client is null)
        {
            return;
        }
        _clientDamageExtEventsWired = true;
        _client.AirframeDamageExtReceived += OnAirframeDamageExt;
    }

    private void OnAirframeDamageExt(NetAirframeDamageExt frame)
    {
        if (_localSim is not null && frame.PlayerId == _localId)
        {
            frame.ApplyTo(_localSim.AirframeDamage);
            _hudDirty = true;
            return;
        }

        if (_remotes.TryGetValue(frame.PlayerId, out RemotePlayer? remote))
        {
            AircraftDefinition def = _definitions[Math.Clamp((int)remote.AircraftType, 0, _definitions.Length - 1)];
            remote.AirframeDamage ??= CreateRemoteAirframeDamage(def);
            frame.ApplyTo(remote.AirframeDamage);
        }
    }

    private void OnAirframeDamage(NetProtocol.NetAirframeDamage frame)
    {
        if (_localSim is not null && frame.PlayerId == _localId)
        {
            frame.ApplyTo(_localSim.AirframeDamage);
            _hudDirty = true;
            return;
        }

        if (_remotes.TryGetValue(frame.PlayerId, out RemotePlayer? remote))
        {
            // Revision 0 is a factory-new airframe: the server has just respawned this player.
            if (frame.Revision == 0 && remote.HasState && remote.Current.Health <= 0.0
                && !remote.AwaitingRespawnPose)
            {
                ReleaseRemoteWreck(remote);
            }
            AircraftDefinition def = _definitions[Math.Clamp((int)remote.AircraftType, 0, _definitions.Length - 1)];
            remote.AirframeDamage ??= CreateRemoteAirframeDamage(def);
            frame.ApplyTo(remote.AirframeDamage);
            remote.LastDamageRevision = frame.Revision;
        }
    }

    private void UpdateRemotes(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("remotes");
        double now = RemotePoseClockSeconds();

        foreach (RemotePlayer remote in _remotes.Values)
        {
            // The visual is built on a later frame than the first snapshot (ProcessWarmQueue).
            AircraftVisual? visual = remote.Visual;
            DamageSmoke? smoke = remote.Smoke;
            if (!remote.HasState || !remote.Interpolator.HasSample || visual is null || smoke is null)
            {
                continue;
            }

            RemotePose pose = NetworkClient.EvaluateRemotePose(in remote.Interpolator, now);
            Vec3 position = pose.Position;
            Quat orientation = pose.Orientation;
            if (!SyncRemoteInActiveGlobe(position, visual)) continue;
            if (_globeNetTest && remote.Interpolator.IsInterpolating(now))
                _interpolatedFrames++;
            double rpm = pose.Rpm;
            double flap = pose.Flap;
            double gear = pose.Gear;

            visual.GlobalTransform = _renderOrigin.Globe?.EcefTransform(orientation, position)
                ?? SimBridge.ToGodot(orientation, position, _renderOrigin);
            visual.UpdateExternal(rpm, flap, gear, delta);
            AircraftDefinition? remoteDef = _definitions.Length > 0
                ? _definitions[Math.Clamp((int)remote.AircraftType, 0, _definitions.Length - 1)]
                : null;
            Vec3 remoteSimVel = remote.Interpolator.EstimatedVelocity.LengthSquared > 1e-4
                ? remote.Interpolator.EstimatedVelocity
                : remote.Motion.Velocity;
            Vector3 remoteVelWorld = Vector3.Zero;
            if (remoteDef is not null)
            {
                remoteVelWorld = _renderOrigin.Globe is { } velGlobe
                    ? velGlobe.EcefVector(remoteSimVel)
                    : SimBridge.ToGodot(remoteSimVel);
                _remoteCallbackDef = remoteDef;
                _remoteCallbackVelWorld = remoteVelWorld;
                visual.UpdateRemoteCombatFx(
                    remoteDef,
                    remote.Current.WeaponsFiring && remote.Current.Health > 0.0,
                    remoteVelWorld,
                    delta,
                    _remoteRoundCallback ??= OnRemoteFixedGunRoundFired);
            }
            if (remote.AirframeDamage is not null
                && (!remote.AirframeDamage.IsIntact || remote.AirframeDamage.EngineExtinguisherActiveMask != 0
                    || remote.LastDamageRevision > 0 || visual.HasFallingDebris))
            {
                visual.SetDebrisWorld(_ground, _renderOrigin);
                if (_renderOrigin.Globe is { } dmgGlobe)
                {
                    Vec3 localPos = dmgGlobe.GridAt(GlobeGeodesy.FromEcef(position));
                    Vec3 localVel = SimBridge.ToSim(dmgGlobe.EcefVector(remoteSimVel));
                    Quat localOri = EcefOrientationToEnuQuat(dmgGlobe, orientation);
                    visual.UpdateRemoteAirframeDamage(
                        remote.AirframeDamage, localPos, localOri, localVel, delta);
                }
                else
                {
                    visual.UpdateRemoteAirframeDamage(
                        remote.AirframeDamage, position, orientation, remoteSimVel, delta);
                }
            }
            if (_fleetContrails is not null && remoteDef is not null)
            {
                double speedMs = remoteSimVel.Length;
                _fleetContrails.UpdateRemoteAircraft(
                    remoteDef, position, orientation, speedMs, rpm, onGround: false, visual, _renderOrigin);
            }
            if (_aircraftVisibility is not null && remoteDef is not null)
            {
                double remLen = remoteDef.FuselageLengthM > 1.0 ? remoteDef.FuselageLengthM : remoteDef.MeanChordM * 4.5;
                _aircraftVisibility.SubmitAircraft(
                    remoteDef.Id,
                    remoteDef.WingSpanM,
                    remLen,
                    visual.GlobalTransform,
                    position,
                    _ground,
                    _renderOrigin,
                    isLocalPlayer: false,
                    cockpitView: false,
                    visual);
            }
            if (_renderOrigin.Globe is null)
            {
                visual.UpdateGroundContact(_ground, _renderOrigin, position, gear);
            }

            double healthFraction = remote.MaxHealth > 0.0
                ? remote.Current.Health / remote.MaxHealth
                : 1.0;
            double engine = remote.Current.EngineDamage / 255.0;
            double structural = 1.0 - healthFraction;
            double fire = remote.Current.Fire / 255.0;
            if (remoteDef is not null && AircraftVisual.UsesShowcaseCombatFx(remoteDef.Id))
            {
                if (remote.AirframeDamage is not null
                    && (!remote.AirframeDamage.IsIntact || remote.AirframeDamage.EngineExtinguisherActiveMask != 0
                        || remote.LastDamageRevision > 0 || engine > 0.01 || structural > 0.01
                        || fire > 0.01 || visual.HasActiveDamagePlumes))
                {
                    visual.UpdateRemoteDamagePlumes(
                        remoteDef,
                        remote.AirframeDamage,
                        remoteVelWorld,
                        remoteSimVel.Length,
                        delta,
                        GetOrCreateRemoteHitboxLayout(remoteDef),
                        engine,
                        healthFraction,
                        fire);
                }
                smoke.Update(0.0, 0.0);
            }
            else
            {
                smoke.Update(
                    System.Math.Max(System.Math.Max(engine * 1.1, structural * 0.8), fire),
                    fire);
            }
        }
    }

    private AircraftDefinition? _remoteCallbackDef;
    private Vector3 _remoteCallbackVelWorld;
    private Action<int, int, Vector3, Vector3>? _remoteRoundCallback;
    private readonly List<NetGlobeEntity> _netEntitiesScratch = new(64);

    private void OnRemoteFixedGunRoundFired(
        int slotIndex, int roundIndex, Vector3 muzzleWorld, Vector3 forwardWorld)
    {
        if (_combat is null || _remoteCallbackDef is null)
        {
            return;
        }

        WeaponDefinition[] weapons = _remoteCallbackDef.Weapons;
        if ((uint)slotIndex >= (uint)weapons.Length)
        {
            return;
        }

        WeaponDefinition w = weapons[slotIndex];
        TracerColorKind color = TracerColorKind.None;
        double caliberMm = MuzzleFlashVisualModel.InferCaliberMm(w);
        double ignitionDelay = 0.025;
        double burnSeconds = 1.4;

        if (!string.IsNullOrWhiteSpace(w.BeltId)
            && AmmoCatalog.Catalogue is { } catalogue
            && catalogue.TryGetBelt(w.BeltId, out BeltDefinition belt)
            && belt.Rounds.Length > 0)
        {
            AmmunitionDefinition round = belt.Rounds[(roundIndex + slotIndex) % belt.Rounds.Length];
            color = round.TracerColor;
            caliberMm = round.CaliberMm;
            ignitionDelay = round.TracerIgnitionDelaySeconds;
            burnSeconds = round.TracerBurnSeconds;
        }
        else if ((roundIndex % 5) == 0)
        {
            color = caliberMm >= 19.0 ? TracerColorKind.YellowWhite : TracerColorKind.Red;
        }

        if (color == TracerColorKind.None)
        {
            return;
        }

        Vector3 velWorld = _remoteCallbackVelWorld + forwardWorld * (float)w.MuzzleVelocityMs;
        _combat.SpawnRemoteCalibratedTracer(
            muzzleWorld,
            velWorld,
            caliberMm,
            color,
            ignitionDelay,
            burnSeconds,
            (roundIndex * 0.37f) % 1.0f);
    }

    private static Quat EcefOrientationToEnuQuat(GlobeRender globe, Quat ecefOri)
    {
        Vec3 fwd = SimBridge.ToSim(globe.EcefVector(ecefOri.Rotate(Vec3.UnitX))).NormalizedOrZero();
        Vec3 right = SimBridge.ToSim(globe.EcefVector(ecefOri.Rotate(Vec3.UnitY))).NormalizedOrZero();
        Vec3 down = SimBridge.ToSim(globe.EcefVector(ecefOri.Rotate(Vec3.UnitZ))).NormalizedOrZero();
        double m00 = fwd.X, m01 = right.X, m02 = down.X;
        double m10 = fwd.Y, m11 = right.Y, m12 = down.Y;
        double m20 = fwd.Z, m21 = right.Z, m22 = down.Z;
        double trace = m00 + m11 + m22;
        if (trace > 0.0)
        {
            double s = DeterministicMath.Sqrt(trace + 1.0) * 2.0;
            return new Quat((m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s).Normalized();
        }
        if (m00 > m11 && m00 > m22)
        {
            double s = DeterministicMath.Sqrt(1.0 + m00 - m11 - m22) * 2.0;
            return new Quat(0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s).Normalized();
        }
        if (m11 > m22)
        {
            double s = DeterministicMath.Sqrt(1.0 + m11 - m00 - m22) * 2.0;
            return new Quat((m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s).Normalized();
        }
        double sd = DeterministicMath.Sqrt(1.0 + m22 - m00 - m11) * 2.0;
        return new Quat((m02 + m20) / sd, (m12 + m21) / sd, 0.25 * sd, (m10 - m01) / sd).Normalized();
    }

    private void TickNetTest(double delta)
    {
        if (_headlessClient)
        {
            TickOnlineOpsClient(delta);
        }
        if (_netTestRemaining <= 0.0)
        {
            return;
        }

        _netTestRemaining -= delta;
        if (_netTestRemaining <= 0.0)
        {
            PrintNetTest();
        }
    }

    private void PrintNetTest()
    {
        bool welcome = _hasWelcome && _localSim is not null;
        GD.Print($"[net-test] connected={_client?.Connected} welcome={welcome} " +
                 $"player={_localId} snapshots={_snapshotCount} remotes={_remotes.Count} " +
                 $"full={_fullSnapshotCount} delta={_deltaSnapshotCount} " +
                 $"dropped={_droppedSnapshotCount}");
        if (welcome)
        {
            GD.Print($"[net-test] aircraft={_definition.Id} " +
                     $"health={_localSim!.Health:F0} pos={_localSim.State.Position}");
        }

        // Stream-budget proof (rework): the shared per-frame budget must be reset in
        // multiplayer too, or the terrain/OSM streamers starve after the first frames.
        // The smoke test asserts minimum counts, so a missing BeginFrame fails it.
        // Null on the --headless-client (no world), hence the ?. — the smoke test
        // clients build the world and report real counts.
        GD.Print($"[stream-count] terrainChunks={_terrain?.ResidentChunks ?? 0} " +
                 $"osmTiles={_osm?.ResidentTiles ?? 0} osmBuilt={_osm?.BuiltTiles ?? 0}");
        if (_globeNetTest)
            GD.Print($"[globe-net-test] originEpoch={_renderOrigin.Epoch} roundSnapshots={_combatSnapshots} " +
                     $"storeSnapshots={_storeSnapshots} serverDamage={_serverDamage} " +
                     $"cellShiftN={_renderOrigin.North - _initialOriginNorth:F0} interpolated={_interpolatedFrames}");
        if (_destructionNetTest && _clientDestructionSync is not null && _clientDestructionState is not null)
        {
            if (_destructionBytesThisSecond > _destructionPeakBytesPerSecond)
            {
                _destructionPeakBytesPerSecond = _destructionBytesThisSecond;
            }

            double avgBps = _destructionSessionSeconds > 0.0
                ? _clientDestructionSync.BytesReceived / _destructionSessionSeconds
                : 0.0;
            uint targetRev = _clientDestructionState.GetCellRevision(0, -3);
            int targetTracked = _clientDestructionState.GetCellTrackedCount(0, -3);
            int targetRazed = _clientDestructionState.GetRazedMask(0, -3).PopCount();
            ulong targetCellHash = _clientDestructionState.CellWireStateHash(0, -3);
            ulong wireHash = _clientDestructionState.WireStateHash();
            GD.Print(string.Create(
                CultureInfo.InvariantCulture,
                $"[destruction-net-test] compatReceived={_destructionCompatReceived} compatMatched={_destructionCompatMatched} compatWarning={_destructionCompatWarning} packets={_clientDestructionSync.PacketsReceived} bytes={_clientDestructionSync.BytesReceived} peakBps={_destructionPeakBytesPerSecond} avgBps={avgBps:F1} deltas={_clientDestructionSync.DeltasApplied} fullCells={_clientDestructionSync.FullCellsApplied} blocks={_clientDestructionSync.BlockSummariesApplied} detonations={_clientDestructionSync.DetonationsReceived} activeCells={_clientDestructionState.ActiveCellCount} targetCellRev={targetRev} targetTracked={targetTracked} targetRazed={targetRazed} targetCellHash={targetCellHash:X16} wireHash={wireHash:X16}"));
        }

        GetTree().Quit();
    }

}
