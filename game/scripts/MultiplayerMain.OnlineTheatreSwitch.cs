using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Client-side live globe theatre hot-switching (<c>europe-1944</c> &lt;-&gt; <c>solomons-1942</c>)
/// and seamless Blitz Wave Defense auto-deploy, auto-respawn waiting banner, and arrival toast
/// without dropping the active ENet or OIDC session (Spec 0185).
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private bool _blitzPausedInReadyRoom;
    private string _blitzAutoDeploySentForOp = string.Empty;
    private double _blitzAutoRespawnBannerRemainingS;
    private double _blitzArrivalToastRemainingS;
    private string _blitzArrivalToastText = string.Empty;

    private bool IsBlitzAutoDeployAllowed(OnlineBriefingPacket briefing) =>
        briefing.AutoDeployOnJoin
        && !briefing.InDebrief
        && !_blitzPausedInReadyRoom
        && !NetworkClient.HasReadyRoomShotFlag()
        && (_client is null || !_client.HasExplicitCliSortie);

    private void ResetBlitzClientStateOnOperationChange()
    {
        _blitzPausedInReadyRoom = false;
        _blitzAutoDeploySentForOp = string.Empty;
        _blitzAutoRespawnBannerRemainingS = 0.0;
        _blitzArrivalToastRemainingS = 0.0;
        _blitzArrivalToastText = string.Empty;
    }

    private void OnBlitzClientEnteredFlight()
    {
        _blitzAutoRespawnBannerRemainingS = 0.0;
        if (_client?.LatestBriefing is { MissionProfile: OnlineMissionProfile.BlitzWaveDefense })
        {
            _blitzArrivalToastText = LocalizationService.Tr(
                "online.blitz.spawn_toast",
                _definition.DisplayName.ToUpperInvariant());
            _blitzArrivalToastRemainingS = 5.0;
        }
    }

    private bool TryAutoDeployBlitzSortie(OnlineBriefingPacket briefing)
    {
        if (!IsBlitzAutoDeployAllowed(briefing) || _client is null || !_client.InReadyRoom)
        {
            return false;
        }

        if (string.Equals(_blitzAutoDeploySentForOp, briefing.OperationId, StringComparison.Ordinal))
        {
            return true;
        }

        string coalition = ResolveBlitzClientCoalition(briefing);
        if (!TryResolveBlitzClientAirfieldAndAircraft(briefing, coalition,
                out string airfieldId, out string aircraftId, out string loadout, out SpawnKind spawnKind))
        {
            return false;
        }

        _blitzAutoDeploySentForOp = briefing.OperationId;
        if (!_headlessClient)
        {
            _readyRoomPanel?.Close();
            _onlineDebriefOverlay?.HideOverlay();
            if (_inGameMenu is { IsOpen: true })
            {
                _inGameMenu.Close();
            }
            _hudDirty = true;
        }

        _client.SendSelectCoalition(coalition);
        _client.SendSortieSpawn(coalition, airfieldId, spawnKind, aircraftId, loadout, 0.75, 250.0);
        GD.Print($"[online-blitz-client] auto_deploy op={briefing.OperationId} theatre={briefing.EffectiveTheatreId} col={coalition} af={airfieldId} ac={aircraftId} kind={spawnKind}");
        return true;
    }

    private bool TryHandleBlitzAutoRespawnDebrief(OnlineSortieResultPacket result)
    {
        OnlineBriefingPacket? briefing = _client?.LatestBriefing;
        if (briefing is null || !briefing.AutoRespawn || briefing.InDebrief || _blitzPausedInReadyRoom)
        {
            return false;
        }

        // Only auto-respawn on aircraft loss (ShotDown / Crashed / Bailed), never on intentional RTB/Abort.
        if (result.OutcomeKind is SortieOutcomeKind.Rtb or SortieOutcomeKind.Aborted)
        {
            return false;
        }

        ClearLocalFlightForOperationSwitch();
        _blitzAutoRespawnBannerRemainingS = briefing.AutoRespawnDelaySeconds > 0.5
            ? briefing.AutoRespawnDelaySeconds
            : 4.5;
        if (!_headlessClient)
        {
            _readyRoomPanel?.Close();
            _onlineDebriefOverlay?.HideOverlay();
        }

        GD.Print($"[online-blitz-client] auto_respawn_wait delay={_blitzAutoRespawnBannerRemainingS:F1}s outcome={result.OutcomeKind}");
        return true;
    }

    private void TickBlitzClientBanners(double delta)
    {
        if (delta <= 0.0) return;
        if (_blitzAutoRespawnBannerRemainingS > 0.0)
        {
            _blitzAutoRespawnBannerRemainingS = Math.Max(0.0, _blitzAutoRespawnBannerRemainingS - delta);
        }
        if (_blitzArrivalToastRemainingS > 0.0)
        {
            _blitzArrivalToastRemainingS = Math.Max(0.0, _blitzArrivalToastRemainingS - delta);
        }

        if (_headlessClient || _message is null || _localSim is not null)
        {
            return;
        }

        if (_readyRoomPanel is { IsOpen: true } || _onlineDebriefOverlay is { IsOpen: true })
        {
            return;
        }

        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        if (_hudVisible && TryFormatActiveOperationDebriefBanner(out string debBanner))
        {
            float hudScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f);
            float bannerW = MathF.Min(viewport.X - 40.0f, 1080.0f);
            _message.Visible = true;
            _message.Size = new Vector2(bannerW, 44.0f);
            _message.Position = new Vector2((viewport.X - bannerW) * 0.5f, 84.0f * hudScale);
            _message.Text = debBanner;
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.Caution));
        }
        else if (_hudVisible && _blitzAutoRespawnBannerRemainingS > 0.0)
        {
            int sec = Math.Max(1, (int)Math.Ceiling(_blitzAutoRespawnBannerRemainingS));
            _message.Visible = true;
            _message.Size = new Vector2(720.0f, 44.0f);
            _message.Position = new Vector2((viewport.X - 720.0f) * 0.5f, viewport.Y * 0.46f);
            _message.Text = LocalizationService.Tr("online.blitz.respawning_banner", sec);
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.Caution));
        }
    }

    private bool TryFormatBlitzArrivalToast(out string toast)
    {
        if (_blitzArrivalToastRemainingS > 0.0 && !string.IsNullOrEmpty(_blitzArrivalToastText))
        {
            toast = _blitzArrivalToastText;
            return true;
        }

        toast = string.Empty;
        return false;
    }

    private static string ResolveBlitzClientCoalition(OnlineBriefingPacket briefing)
    {
        if (briefing.PlayMode == OnlinePlayMode.Coop && !string.IsNullOrWhiteSpace(briefing.CoopPlayerCoalition))
        {
            return briefing.CoopPlayerCoalition;
        }

        return briefing.Coalitions.Count > 0 ? briefing.Coalitions[0].Id : "allies";
    }

    private static bool TryResolveBlitzClientAirfieldAndAircraft(
        OnlineBriefingPacket briefing,
        string coalition,
        out string airfieldId,
        out string aircraftId,
        out string loadout,
        out SpawnKind spawnKind)
    {
        airfieldId = string.Empty;
        aircraftId = string.Empty;
        loadout = string.Empty;
        spawnKind = briefing.PreferredDefaultSpawn;

        int bestIdx = -1;
        for (int i = 0; i < briefing.Airfields.Count; i++)
        {
            OnlineBriefingAirfield af = briefing.Airfields[i];
            if (!string.Equals(af.Coalition, coalition, StringComparison.OrdinalIgnoreCase)
                || !af.Operational || af.Planeset.Count == 0)
            {
                continue;
            }

            if (bestIdx < 0
                || (af.HasAirSpawnGate && !briefing.Airfields[bestIdx].HasAirSpawnGate)
                || (af.HasAirSpawnGate == briefing.Airfields[bestIdx].HasAirSpawnGate && af.Tier < briefing.Airfields[bestIdx].Tier))
            {
                bestIdx = i;
            }
        }

        if (bestIdx < 0) return false;
        OnlineBriefingAirfield chosen = briefing.Airfields[bestIdx];
        OnlineBriefingPlaneStock plane = chosen.Planeset[0];
        if (!string.IsNullOrWhiteSpace(briefing.AssignedAircraftId))
        {
            for (int p = 0; p < chosen.Planeset.Count; p++)
            {
                if (string.Equals(chosen.Planeset[p].AircraftId, briefing.AssignedAircraftId, StringComparison.OrdinalIgnoreCase))
                {
                    plane = chosen.Planeset[p];
                    break;
                }
            }
        }

        airfieldId = chosen.AirfieldId;
        aircraftId = plane.AircraftId;
        if (plane.AllowedLoadouts.Count == 0)
        {
            loadout = string.Empty;
        }
        else
        {
            bool allowsClean = false;
            for (int l = 0; l < plane.AllowedLoadouts.Count; l++)
            {
                if (string.IsNullOrEmpty(plane.AllowedLoadouts[l])) { allowsClean = true; break; }
            }
            loadout = allowsClean ? string.Empty : plane.AllowedLoadouts[0];
        }

        if (spawnKind == SpawnKind.AirSpawnGate && (!chosen.HasAirSpawnGate || (chosen.SpawnModes & SpawnModeFlags.AirGate) == 0))
        {
            spawnKind = (chosen.SpawnModes & SpawnModeFlags.Runway) != 0 ? SpawnKind.RunwayThreshold : SpawnKind.ApronPad;
        }
        return true;
    }

    /// <summary>
    /// Hot-switches the multiplayer client's active globe theatre when the server's
    /// <see cref="OnlineBriefingPacket"/> targets another theatre (e.g., <c>europe-1944</c> &lt;-&gt;
    /// <c>solomons-1942</c>), rebuilding terrain, airfields, collision ground, and world visuals cleanly.
    /// Returns <c>false</c> if the target theatre pack is not installed on this client.
    /// </summary>
    private bool EnsureClientTheatreForBriefing(OnlineBriefingPacket briefing)
    {
        if (!_globe || _serverMode) return true;
        string requestedTheatre = string.IsNullOrWhiteSpace(briefing.EffectiveTheatreId)
            ? TheatreCatalog.EuropeId
            : briefing.EffectiveTheatreId.Trim();
        if (string.Equals(requestedTheatre, _activeTheatreId, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        bool installed = TheatreCatalog.IsInstalled(requestedTheatre);
        GeodeticTerrain.Catalog? catalog = installed ? GeodeticTerrain.Catalog.Load(requestedTheatre) : null;
        if (!installed || !TheatreCatalog.SupportsGlobe(requestedTheatre) || catalog is null)
        {
            GD.PushError($"[online-client] Cannot switch to theatre '{requestedTheatre}': geodetic pack not installed.");
            _client?.Disconnect();
            OnAuthenticationFailed(LocalizationService.Tr("single.disabled.globe_not_installed"));
            return false;
        }

        string targetTheatre = TheatreCatalog.Resolve(requestedTheatre);
        string prevTheatre = _activeTheatreId;
        ClearLocalFlightForOperationSwitch();
        ClearRemotesAndWrecksForTheatreSwitch();
        ResetClientLivingWorldForTheatreSwitch();

        _activeTheatreId = targetTheatre;
        _cachedBriefingCatalogDate = string.Empty;
        _cachedBriefingCatalog = null;

        _map = _geographic = TheatreCatalog.LoadGlobeTerrain(
            catalog, targetTheatre, out _geographicCollision, out _terrainDirectory, out _terrainOsmPath);
        _renderOrigin.Globe = new GlobeRender(_map.Meta.Origin, showHorizon: false);
        _patchManager = _map as MountainPatchManager;
        bool isGlobeNative = TheatreCatalog.IsGlobeNativeTheatre(targetTheatre);
        _riverData = isGlobeNative
            ? new RiverData()
            : RiverData.Load("res://assets/water/europe-rivers.json", _terrainOsmPath, _map);
        if (_riverData.Lines.Count > 0 || _riverData.Waterways is not null)
        {
            _map = new CarvedTerrain(_map, new RiverCarver(_riverData));
        }

        if (_aircraftWeather is not null)
        {
            var prevEffects = _aircraftWeather.Effects;
            _aircraftWeather = new AircraftWeather(() => _weatherSessionSeed, _map.Meta.Origin)
            {
                Effects = prevEffects,
            };
        }

        MissionDate? opDate = MissionDate.TryParse(briefing.MissionDate, out MissionDate parsedDate)
            ? parsedDate : null;
        AirfieldCatalog afCatalog = Airfield.LoadCatalog()
            .FilterForTheatre(targetTheatre)
            .FilterForDate(opDate);
        AirfieldPlacementSpec[] resolvedAirfields = afCatalog.ResolveAllForTheatre(
            targetTheatre, _map.Meta.Origin.Easting, _map.Meta.Origin.Northing, _map.Meta.Crs);
        Airfield.RegisterCatalog(resolvedAirfields, afCatalog);

        _waterMask = WaterMaskLoader.Load(_map.Meta.WaterMaskFile);
        RiverData? collisionRivers = _geographicCollision is { } collision
            ? (collision.HalfExtent == _map.HalfExtent
                ? _riverData
                : (isGlobeNative
                    ? new RiverData()
                    : RiverData.Load("res://assets/water/europe-rivers.json", _terrainOsmPath, collision)))
            : null;
        _clientGlobeGround = _geographicCollision is { } pages
            ? GlobeNetworkGround.Create(pages, collisionRivers!, _waterMask, resolvedAirfields)
            : null;
        _ground = _clientGlobeGround?.Surface
            ?? new AirfieldSurface(CarvedTerrain.GroundSurface(_map, _waterMask), resolvedAirfields);
        _obstacles = isGlobeNative
            ? NoObstacles.Instance
            : StructureObstacleBootstrap.Build(_map, !HasFlag("--no-structures"), terrainSource: _map);
        _structureObstacles = _obstacles as StructureObstacleField;
        if (_structureObstacles is not null && _clientDestructionState is not null)
        {
            _structureObstacles.DamageReader = _clientDestructionState;
        }
        ConfigureMpClientObstacleCache();

        if (!_headlessClient)
        {
            RebuildClientVisualWorldForTheatreSwitch(resolvedAirfields);
        }

        GD.Print($"[online-client] theatre_switched from={prevTheatre} to={targetTheatre} op={briefing.OperationId}");
        return true;
    }

    private void RebuildClientVisualWorldForTheatreSwitch(AirfieldPlacementSpec[] resolvedAirfields)
    {
        if (_worldRoot is null) return;

        // 1. Cleanly detach GPU bindings, handlers, and non-_worldRoot renderers before freeing old nodes.
        if (_terrain is not null && GodotObject.IsInstanceValid(_terrain))
        {
            _terrain.SetVolumetricCloudBuffer(null, false);
        }
        if (_damHydrologyRenderer is not null && GodotObject.IsInstanceValid(_damHydrologyRenderer))
        {
            _damHydrologyRenderer.SetVolumetricCloudBuffer(null, false);
        }
        if (_alpineOutcrops is not null && GodotObject.IsInstanceValid(_alpineOutcrops))
        {
            _alpineOutcrops.DisposeResources();
        }
        DetachExplosionsAndDestructionForWorldRebuild();
        DisposeOnlineTrafficRenderersForTheatreSwitch();

        // 2. Release old theatre world nodes synchronously (already detached from tree) so
        // no orphaned QueueFree zombies linger across CompactMpHeapForFlight GC sweeps.
        foreach (Node child in _worldRoot.GetChildren())
        {
            _worldRoot.RemoveChild(child);
            child.Free();
        }
        _terrain = null!;
        _structures = null;
        _detonationFx = null;
        _structureDamageFx = null;
        _damHydrologyRenderer = null;
        _osm = null!;
        _airfields = null;
        _clouds = null;
        _groundClutter = null;
        _alpineOutcrops = null;
        _combat = null!;

        bool isGlobeNative = TheatreCatalog.IsGlobeNativeTheatre(_map.Meta.Id);
        SkyAtmosphereState atmosphere = SkyAtmosphereModel.Current;

        _terrain = new TerrainWorld
        {
            Globe = _renderOrigin.Globe,
            GeographicTerrain = _geographic,
            GeographicCollision = _geographicCollision,
            EnableGroundMask = !HasFlag("--no-ground-mask"),
        };
        _terrain.Build(_map, _terrainDirectory, _patchManager, _waterMask);
        _terrain.SetRenderOrigin(_renderOrigin);
        if (_sun is not null)
        {
            _terrain.SetSkyAndSun(
                _sun.GlobalTransform.Basis.Z.Normalized(),
                SkyAtmosphereApplier.ToColor(atmosphere.SunDiscColor),
                atmosphere.DirectionalLightEnergy,
                SkyAtmosphereApplier.ToColor(atmosphere.SkyTopColor),
                SkyAtmosphereApplier.ToColor(atmosphere.SkyHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.FogLightColor),
                atmosphere.LowSunFactor * (1.0f - atmosphere.NightFactor),
                _environment.FogSkyAffect);
        }
        if (_weatherPreset is not null)
        {
            _terrain.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }
        _worldRoot.AddChild(_terrain);

        _structures = new StructureStreamer
        {
            Name = "Structures",
            Globe = _renderOrigin.Globe,
        };
        _structures.SetGroundMaskCache(_terrain.GroundMaskCache);
        if (!HasFlag("--no-structures") && !isGlobeNative)
        {
            _structures.Build(_map);
        }
        if (_clientDestructionState is not null)
        {
            _structures.SetDestructionState(_clientDestructionState);
        }
        if (_clientDestructionSync is not null)
        {
            _structures.SetDestructionSync(_clientDestructionSync);
        }
        _worldRoot.AddChild(_structures);

        _detonationFx = new DetonationFxSystem
        {
            Name = "DetonationFx",
            Globe = _renderOrigin.Globe,
            Audio = _detonationAudio,
        };
        _worldRoot.AddChild(_detonationFx);
        _detonationFx.SetRenderOrigin(_renderOrigin);
        _detonationFx.SetQualityPreset(GameSettings.GraphicsQuality);
        _detonationFx.ConfigureClassifier(_map, _waterMask, null, _ground as AirfieldSurface, _weatherPreset?.Name);
        if (_weatherPreset is not null)
        {
            _detonationFx.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }

        // Rebuilds _targetDestructionAnimator, _entityDestructionFx, AAA presentation & audio,
        // and strategic targets / plumes on the new theatre's GlobeRender.
        BuildExplosionsAndDestructionSystems();

        _structureDamageFx = new StructureDamageFx
        {
            Name = "StructureDamageFx",
            Globe = _renderOrigin.Globe,
            DetonationFx = _detonationFx,
        };
        _worldRoot.AddChild(_structureDamageFx);
        _structureDamageFx.SetMap(_map);
        _structureDamageFx.SetRenderOrigin(_renderOrigin);
        if (_clientDestructionState is not null && _clientDestructionSync is not null)
        {
            _structureDamageFx.Bind(
                _structures, _clientDestructionState, _clientDestructionSync, _map, _renderOrigin);
        }
        if (_weatherPreset is not null)
        {
            _structureDamageFx.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }

        _damHydrologyRenderer = new DamReservoirAndFloodRenderer
        {
            Name = "DamHydrology",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_damHydrologyRenderer);
        if (_clientDestructionState is not null)
        {
            _damHydrologyRenderer.Initialize(_structures.CollectLoadedDams(), _map, _clientDestructionState);
            if (_map is CarvedTerrain carvedTerrain)
            {
                carvedTerrain.DynamicWaterSampler = _damHydrologyRenderer.TryGetWaterSurface;
                carvedTerrain.DynamicWaterUpperBound = _damHydrologyRenderer.UpperBoundWaterHeightAt;
            }
        }

        _osm = new OsmDetail
        {
            SkipBuildings = _structures.IsEnabled || isGlobeNative,
            SkipRoads = _structures.HasNetwork || isGlobeNative,
            SkipWoods = _globe || isGlobeNative,
            Globe = _renderOrigin.Globe,
        };
        if (!isGlobeNative) _osm.Build(_map, _terrainOsmPath);
        _worldRoot.AddChild(_osm);

        BuildGlobeAirfieldStreamer(Airfield.LoadProfileLibrary(), resolvedAirfields);

        if (!HasFlag("--no-clouds") && _volumetricClouds is null)
        {
            _clouds = new Cloudscape();
            _clouds.Build(
                clouds: 180,
                tint: SkyAtmosphereApplier.ToColor(atmosphere.CloudTint, 0.90f),
                atmosphere: atmosphere,
                sunDirection: _sun?.GlobalTransform.Basis.Z.Normalized(),
                globe: _renderOrigin.Globe,
                weather: _weatherPreset,
                origin: _map.Meta.Origin);
            _worldRoot.AddChild(_clouds);
        }

        var rivers = new RiverNetwork { Globe = _renderOrigin.Globe };
        _worldRoot.AddChild(rivers);
        rivers.Build(_map, _riverData, _terrain.WaterMaterial);

        _groundClutter = new GroundClutterRing { Name = "GroundClutter" };
        _groundClutter.Build(
            _map, _waterMask, _riverData.Waterways,
            _map as CarvedTerrain, _structures, forests: null, _renderOrigin.Globe,
            enabled: !HasFlag("--no-clutter"),
            gradedGround: _ground);
        _groundClutter.SetWindParams(
            _weatherPreset?.SurfaceWindSpeedMs ?? 0.0, _weatherPreset?.SurfaceWindDirectionDeg ?? 0.0);
        _groundClutter.SetLighting(_sunElevationDeg);
        _worldRoot.AddChild(_groundClutter);

        _alpineOutcrops = new AlpineOutcropStreamer { Name = "AlpineOutcrops" };
        _alpineOutcrops.Build(
            _map, _waterMask, _riverData.Waterways,
            _map as CarvedTerrain, _structures, forests: null, _renderOrigin.Globe,
            GameSettings.GraphicsQuality,
            enabled: !HasFlag("--no-alpine-outcrops") && !HasFlag("--no-clutter"),
            dayOfYear: _monthDay);
        _alpineOutcrops.SetLighting(_sunElevationDeg);
        _worldRoot.AddChild(_alpineOutcrops);

        _combat = new CombatVisual { Globe = _renderOrigin.Globe, RenderOrigin = _renderOrigin };
        _combat.Build();
        _combat.SetSurfaceQueries(IsImpactOverWater, ImpactGroundHeightAt);
        _worldRoot.AddChild(_combat);
        _combat.TopLevel = true;
        _combat.GlobalTransform = Transform3D.Identity;

        _volumetricClouds?.RequestHistoryReset();

        _weatherVisual = new WeatherVisualController(
            _environment, _sun, _terrain, null, _clouds,
            _precipitation, _precipAudio, _globe, _sunElevationDeg,
            moon: _moon,
            timeOfDayUtcHours: _timeOfDayUtcHours,
            dayOfYear: _monthDay,
            volumetricClouds: _volumetricClouds,
            renderOrigin: _renderOrigin,
            outerRangeProvider: () => _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters,
            structures: _structures,
            clutter: _groundClutter)
        {
            DamHydrology = _damHydrologyRenderer,
            AircraftVisibility = _aircraftVisibility,
            DetonationFx = _detonationFx,
            WeatherReported = near => ShowHeadTrackStatus(RadioCommsService.EmitWeather(WeatherTimeSec, in near), 8.0),
        };
        _viewRange = new ViewRangeController(
            _environment, _camera, _terrain,
            () => _localSim is null
                ? double.NaN
                : _localSim.State.Position.Z - _ground.HeightAt(_localSim.State.Position.X, _localSim.State.Position.Y),
            () => _weatherPreset,
            sampleProvider: () => _weatherVisual?.LatestSample);
        ApplyGraphicsQuality();
        RefreshOnlineKneeboardCatalog();
    }

    private void ClearRemotesAndWrecksForTheatreSwitch()
    {
        foreach (RemotePlayer remote in _remotes.Values)
        {
            if (remote.PendingVisual is { } pending && GodotObject.IsInstanceValid(pending))
            {
                pending.Free();
                remote.PendingVisual = null;
            }
            if (remote.Visual is { } vis && GodotObject.IsInstanceValid(vis))
            {
                vis.GetParent()?.RemoveChild(vis);
                vis.Free();
            }
        }
        _remotes.Clear();
        foreach (DamageTarget target in _remoteTargets.Values)
        {
            target.Health = 0.0;
            _localSim?.RemoveTarget(target);
        }
        _remoteTargets.Clear();
        for (int i = _wrecks.Count - 1; i >= 0; i--)
        {
            RemoveWreckAt(i);
        }
    }

    private bool SyncRemoteInActiveGlobe(IronSkies.FlightModel.Math.Vec3 position, AircraftVisual visual)
    {
        if (_renderOrigin.Globe is { } globe && !globe.TryGridAt(GlobeGeodesy.FromEcef(position), out _))
        {
            visual.Visible = false;
            return false;
        }
        visual.Visible = true;
        return true;
    }
}
