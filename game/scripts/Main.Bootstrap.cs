using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private struct StartupContext
    {
        public bool GlobeTerrainCheck;
        public bool StartLocationEligible;
        public StartLocationEntry? ResolvedStart;
    }

    private bool ResolveMissionAndScenarioOptions()
    {
        string? cliScenario = SingleMissionScenarioModel.ParseCliScenario(OS.GetCmdlineUserArgs());
        string? requestedScenario = cliScenario
            ?? (string.IsNullOrWhiteSpace(LaunchConfig.Scenario) ? null : LaunchConfig.Scenario);
        if (requestedScenario is not null)
        {
            if (SingleMissionScenarioModel.TryParse(requestedScenario, out SingleMissionScenarioSpec parsedScenario))
            {
                _scenario = parsedScenario;
                _hasScenarioOverride = parsedScenario.Id != SingleMissionScenarioId.FreeFlight;
                LaunchConfig.Scenario = parsedScenario.Key;
            }
            else
            {
                GD.PushWarning(
                    $"[scenario] unknown scenario '{requestedScenario}'; using '{SingleMissionScenarioModel.DefaultKey}'");
                _scenario = SingleMissionScenarioModel.Default;
                _hasScenarioOverride = false;
            }
        }

        if (HasUserFlag("--strike") || LaunchConfig.Mission == "strike")
        {
            _missionKind = MissionKind.Strike;
        }
        else if (HasUserFlag("--hunt") || LaunchConfig.Mission == "hunt")
        {
            _missionKind = MissionKind.Hunt;
        }
        else if (HasUserFlag("--bombers") || HasUserFlag("--bomber-test")
            || _formationId is not null
            || LaunchConfig.Mission == "bombers")
        {
            _missionKind = MissionKind.Bomber;
        }
        else if (_hasScenarioOverride && !HasUserFlag("--duel"))
        {
            _missionKind = _scenario.LaunchMission switch
            {
                "strike" => MissionKind.Strike,
                "hunt" => MissionKind.Hunt,
                "bombers" => MissionKind.Bomber,
                _ => MissionKind.None,
            };
        }

        if (HasUserFlag("--hunt-test"))
        {
            _missionKind = MissionKind.Hunt;
        }
        else if (HasUserFlag("--mission-test"))
        {
            _missionKind = MissionKind.Strike;
        }
        else if (HasUserFlag("--bomber-test"))
        {
            _missionKind = MissionKind.Bomber;
        }

        _strikeStart = _missionKind == MissionKind.Strike;
        _huntStart = _missionKind == MissionKind.Hunt;
        _bomberStart = _missionKind == MissionKind.Bomber;
        _missionTest = _missionTest || HasUserFlag("--bomber-test");

        _traversalTest = HasUserFlag("--traversal-test");
        if (double.TryParse(
                ReadUserOption("--traversal-km"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double traversalKm)
            && double.IsFinite(traversalKm) && traversalKm > 0.0)
        {
            _traversalKm = System.Math.Clamp(traversalKm, 1.0, 1000.0);
        }

        if (double.TryParse(
                ReadUserOption("--traversal-speed"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double traversalSpeed)
            && double.IsFinite(traversalSpeed) && traversalSpeed > 0.0)
        {
            _traversalSpeed = System.Math.Clamp(traversalSpeed, 50.0, 400.0);
        }

        if (double.TryParse(
                ReadUserOption("--traversal-agl"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double traversalAgl)
            && double.IsFinite(traversalAgl) && traversalAgl > 0.0)
        {
            _traversalAgl = System.Math.Clamp(traversalAgl, 30.0, 8000.0);
        }

        if (_traversalTest)
        {
            if (DisplayServer.GetName() != "headless")
            {
                DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            }

            Engine.MaxFps = 0;
        }

        string? requestedMissionId = ReadUserOption("--mission-id")
            ?? (string.IsNullOrWhiteSpace(LaunchConfig.MissionId) ? null : LaunchConfig.MissionId);
        bool allowScriptedMission = requestedMissionId is not null
            && !_takeoffTest && !_missionTest && !_strikeTest && !_gunnerTest && !_flightAssistTest
            && !_formationTest && !_warmupTest && !_benchmarkMode && !_perfBox
            && !_replaying && !_structuresTest && !_forestsTest && !_traversalTest
            && !_destructionTest && !_bridgeDamTest && !_bridgeDamVisualProof;
        if (allowScriptedMission)
        {
            ScriptedMissionEntry? scriptedEntry = MissionCatalogLoader.FindById(requestedMissionId);
            if (scriptedEntry is null)
            {
                GD.PushError($"Unknown or invalid scripted mission '{requestedMissionId}'.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return false;
            }

            _scriptedMission = scriptedEntry.Definition;
            LaunchConfig.MissionId = _scriptedMission.Id;
            _scenario = SingleMissionScenarioModel.Default;
            _hasScenarioOverride = false;
            _strikeStart = _scriptedMission.StrikeTargets > 0;
            _bomberStart = _scriptedMission.BomberCount > 0;
            _huntStart = !_strikeStart && !_bomberStart && _scriptedMission.Bandits > 0;
            _missionKind = _strikeStart ? MissionKind.Strike
                : _bomberStart ? MissionKind.Bomber
                : _huntStart ? MissionKind.Hunt
                : MissionKind.None;
            if (!_spawnSet && _geodeticSpawn is null)
            {
                _geodeticSpawn = GlobeGeodesy.Geodetic.FromDegrees(
                    _scriptedMission.SpawnLat, _scriptedMission.SpawnLon);
            }

            if (!_spawnHeadingSet)
            {
                _spawnHeadingRad = Mathf.DegToRad(_scriptedMission.HeadingDeg);
                _spawnHeadingSet = true;
            }
        }

        if (_bomberStart)
        {
            string bomberType = _formationId is not null
                ? _formationTypeId
                : (_scriptedMission is not null && IsAxisAircraft(_scriptedMission.Aircraft)
                    ? "b17g"
                    : _hasScenarioOverride
                        && _scenario.Id == SingleMissionScenarioId.BomberIntercept
                        && IsAxisAircraft(ReadUserOption("--aircraft") ?? LaunchConfig.CurrentAircraft)
                        ? "b17g"
                        : "ju88-a4");
            _bomberDefinition = LoadAircraft(bomberType);
        }

        // The strike test is a clean, scripted pass: strike mission, no bandits or
        // wingmen to interfere with the release (spec 0011 S5b goal 5).
        if (_strikeTest)
        {
            _missionKind = MissionKind.Strike;
            _strikeStart = true;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
        }

        // The gunner test (spec 0011 S2b goal 5) is a clean, scripted fighter attack on a
        // B-17G box: bomber mission, no bandits or wingmen, the player in a Bf 109 G-6.
        if (_gunnerTest)
        {
            _missionKind = MissionKind.Bomber;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = true;
            _missionTest = false;
            _formationId ??= "combat-box";
            _formationTypeId = "b17g";
            _formationSize = 6;
            _bomberDefinition = LoadAircraft("b17g");
            _airStart = true;
        }

        // --perf-box measurement scene (spec 0011 W2-09 follow-up): a combat box of
        // _perfSize bombers of _perfType plus kinematic escorts, flown straight so the
        // box stays in front of the fixed camera. No verdict, no mission test.
        if (_perfBox)
        {
            _missionKind = MissionKind.Bomber;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = true;
            _missionTest = false;
            _formationId = "combat-box";
            _formationTypeId = _perfType;
            _formationSize = _perfSize;
            _bomberDefinition = LoadAircraft(_perfType);
            _airStart = true;
        }

        if (_replaying)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _banditCount = 0;
            _wingmanCount = 0;
        }

        // --warmup-test: a clean straight flight (no enemies/bombers/wingmen) so the only
        // aircraft builds are the five scripted probes; the load-time warm-up (or its
        // absence with --no-warmup) is the only difference between the before/after runs.
        if (_warmupTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _airStart = true;
        }

        if (_benchmarkMode)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _duel = false;
            _airStart = true;
            _autopilot = true;
        }

        if (_strikeTest || _gunnerTest || _perfBox || _replaying || _warmupTest
            || _benchmarkMode || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof || _takeoffTest || _formationTest
            || _missionTest || _milanRoute || _damageTest)
        {
            _scenario = SingleMissionScenarioModel.Default;
            _hasScenarioOverride = false;
        }

        bool forceZeroForces = _replaying || _strikeTest || _gunnerTest || _warmupTest
            || _benchmarkMode || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof;
        int? cliBandits = int.TryParse(ReadUserOption("--bandits"), out int parsedBandits)
            ? parsedBandits
            : null;
        _banditCount = SinglePlayerMissionSettingsModel.ResolveBanditCount(
            forceZeroForCleanTest: forceZeroForces,
            cliBandits: cliBandits,
            scriptedMissionBandits: _scriptedMission?.Bandits,
            scriptedMaxBandits: ScriptedMissionCatalog.MaxBandits,
            launchBandits: LaunchConfig.Bandits,
            hasScenarioOverride: _hasScenarioOverride,
            scenario: _scenario,
            strikeOrHuntStart: _strikeStart || _huntStart,
            huntRequiresAtLeastOne: _huntStart && _scriptedMission is null);

        _autoFire = HasUserFlag("--autofire");
        _duel = HasUserFlag("--duel") || LaunchConfig.Mission == "duel"
            || (_hasScenarioOverride && _scenario.Id == SingleMissionScenarioId.Duel);
        string? cliAlliesRaw = ReadUserOption("--wingmen") ?? ReadUserOption("--allies");
        int? cliAllies = int.TryParse(cliAlliesRaw, out int parsedAllies)
            ? parsedAllies
            : null;
        _wingmanCount = SinglePlayerMissionSettingsModel.ResolveAllyCount(
            forceZeroForCleanTest: forceZeroForces,
            cliAllies: cliAllies,
            scriptedMissionEscorts: _scriptedMission?.Escorts,
            scriptedMaxEscorts: ScriptedMissionCatalog.MaxEscorts,
            launchAllies: LaunchConfig.Allies,
            isDuel: _duel,
            hasScenarioOverride: _hasScenarioOverride,
            scenario: _scenario);
        _explicitAlliesRequested = cliAllies.HasValue
            || LaunchConfig.Allies.HasValue
            || _scriptedMission is { Escorts: > 0 };

        if (_destructionTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _airStart = true;
            _duel = false;
        }

        if (_takeoffTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _airStart = false;
            _duel = false;
            _banditCount = 0;
            _wingmanCount = 0;
        }

        if (_formationTest)
        {
            _missionTest = false;
            _banditCount = 0;
            _wingmanCount = 0;
            _airStart = true;
        }

        return true;
    }

    private bool ResolveStructuresTestAndWeather()
    {

        _forestsTest = HasUserFlag("--forests-test");
        _structuresTestPath = ReadUserOption("--structures-test")
            ?? (_forestsTest ? ReadUserOption("--forests-test") : null);
        if (_structuresTestPath is not null)
        {
            if (!TryLoadStructuresPaths(_structuresTestPath, out string error))
            {
                GD.PushError($"[structures-test] {error}");
                _quitAfterInit = true;
                GetTree().Quit();
                return false;
            }

            _structuresTest = true;
            if (_forestsTest)
            {
                GD.Print("[forests-test] fixed-altitude forest flight");
            }

            // A scripted performance run is meaningless without telemetry.
            _telemetryEnabled = true;
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _duel = false;
            _airStart = true;
            _banditCount = 0;
            _wingmanCount = 0;
        }
        else if (_traversalTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _duel = false;
            _airStart = true;
            _banditCount = 0;
            _wingmanCount = 0;
        }

        if (_structuresTest || _forestsTest || _traversalTest)
        {
            _scenario = SingleMissionScenarioModel.Default;
            _hasScenarioOverride = false;
        }

        if (_scriptedMission is not null && ReadUserOption("--weather") is null
            && ReadUserOption("--weather-situation") is null)
        {
            LaunchConfig.Weather = _scriptedMission.Weather;
        }

        if (ReadUserOption("--session-db") is { } sessionDbDir && !string.IsNullOrWhiteSpace(sessionDbDir))
        {
            string sessionId = ReadUserOption("--session-id") ?? "default";
            string theatreHint = TheatreCatalog.Resolve(
                ReadUserOption("--theatre") ?? _scriptedMission?.Theatre ?? LaunchConfig.CurrentTheatre);
            _backupSessionDest = ReadUserOption("--backup-session");
            _sessionPersistence = SessionPersistenceHost.Open(
                sessionDbDir,
                sessionId,
                theatreHint,
                restoreFromDir: ReadUserOption("--restore-session"));
        }

        LoadWeather();
        return true;
    }

    private bool ResolveSpawnTheatreAndGlobe(ref StartupContext ctx)
    {

        // Spawn location and theatre, resolved once so BuildTerrain and ResetFlight
        // agree: --spawn-* > --start-location > launcher selection > saved default.
        // A capital/mountain start (a location with a layer id) carries coordinates
        // in the Europe theatre frame, so it raises the default theatre to Europe —
        // the launcher's single-player flow does the same — unless --theatre is
        // explicit, in which case the explicit theatre wins and the start is
        // dropped with a note instead of silently spawning at the airfield.
        _startLocationId = StartLocationResolver.SelectStartId(
            ReadUserOption("--start-location"),
            LaunchConfig.StartLocation,
            GameSettings.StartLocation,
            "airfield").Id;
        StartLocationEntry? resolvedStart = TheatreCatalog.FindStartLocation(_startLocationId);
        if (resolvedStart is null)
        {
            GD.PushWarning(
                $"[start] unknown start location '{_startLocationId}'; "
                + "spawning at the airfield");
        }
        ctx.ResolvedStart = resolvedStart;

        bool startLocationEligible = !_spawnSet && _geodeticSpawn is null
            && (_missionKind == MissionKind.None || _hasScenarioOverride)
            && !_takeoffTest && !_missionTest && !_damageTest
            && !_structuresTest && !_forestsTest && !_traversalTest
            && !_formationTest && !_gunnerTest && !_warmupTest && !_benchmarkMode
            && ((!_strikeStart && !_huntStart && !_bomberStart && !_duel) || _hasScenarioOverride)
            && !_milanRoute && !_destructionTest && _replayData is null;
        ctx.StartLocationEligible = startLocationEligible;

        string requiredTheatre = resolvedStart is { RequiredTheatre.Length: > 0 }
            ? resolvedStart.RequiredTheatre
            : TheatreCatalog.EuropeId;
        string? requestedTheatre = ReadUserOption("--theatre") ?? _scriptedMission?.Theatre;
        if (_universalGlobe
            || string.Equals(requestedTheatre, UniversalGlobeTheatreId, StringComparison.OrdinalIgnoreCase)
            || (requestedTheatre is null && startLocationEligible
                && (TheatreCatalog.IsUniversalGlobe(LaunchConfig.CurrentTheatre)
                    || TheatreCatalog.IsUniversalGlobe(requiredTheatre))))
        {
            _universalGlobe = true;
            _globe = true;
            _theatreRequest = UniversalGlobeTheatreId;
            return true;
        }
        string fallbackTheatre = LaunchConfig.CurrentTheatre;
        if (_globe || (startLocationEligible && LaunchConfig.Globe))
        {
            fallbackTheatre = TheatreCatalog.SupportsGlobe(fallbackTheatre)
                ? fallbackTheatre
                : TheatreCatalog.EuropeId;
        }
        StartLocationResolver.TheatreSelection theatreSelection =
            StartLocationResolver.SelectTheatre(
                requestedTheatre,
                fallbackTheatre,
                startLocationEligible && resolvedStart is { RequiresEurope: true },
                requiredTheatre);
        _theatreRequest = theatreSelection.Theatre;

        StartLocationResolver.GlobeSelection globeSelection =
            StartLocationResolver.SelectGlobeMode(
                HasUserFlag("--globe") || TheatreCatalog.IsGlobeNativeTheatre(_theatreRequest),
                startLocationEligible && LaunchConfig.Globe,
                _replayData?.Globe is not null,
                startLocationEligible && resolvedStart is { GlobeOnly: true },
                theatreSelection.StartDropped);
        if (globeSelection.Globe && !_globe)
        {
            _globe = true;
        }
        if (globeSelection.Note is { } globeNote)
        {
            GD.Print($"[start] {_startLocationId}: {globeNote}");
        }
        if (_globe && (_legacyFar || !TheatreCatalog.SupportsGlobe(_theatreRequest)
            || !TheatreCatalog.IsInstalled(_theatreRequest)))
        {
            GD.PushError($"--globe requires an installed round-Earth theatre (Europe or Solomon Islands) without legacy terrain (got '{_theatreRequest}').");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return false;
        }
        if (_globe && (_milanRoute || (_missionKind == MissionKind.None && !_duel)))
        {
            if (_milanRoute || (ReadUserOption("--bandits") is null && !LaunchConfig.Bandits.HasValue))
                _banditCount = 0;
            if (_milanRoute || (ReadUserOption("--wingmen") is null && ReadUserOption("--allies") is null && !LaunchConfig.Allies.HasValue))
                _wingmanCount = 0;
        }
        if (_globe && _recordPath is not null && (_missionKind != MissionKind.None || _duel
            || _banditCount > 0 || _wingmanCount > 0))
        {
            GD.PushError("Globe recording supports a solo aircraft without AI, wingmen or a mission.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return false;
        }
        if (theatreSelection.Note is { } theatreNote)
        {
            GD.Print($"[start] {_startLocationId}: {theatreNote}");
        }
        if (_globe && ReadUserOption("--globe-probe-spawn") is { } probeCoordinates)
        {
            if (probeCoordinates.Split(',') is not [var lat, var lon] ||
                !double.TryParse(lat, NumberStyles.Float, CultureInfo.InvariantCulture, out double latitude) ||
                !double.TryParse(lon, NumberStyles.Float, CultureInfo.InvariantCulture, out double longitude) ||
                latitude is < -80 or > 84 || longitude is < -180 or > 180 ||
                !double.IsFinite(latitude) || !double.IsFinite(longitude))
            {
                GD.PushError("--globe-probe-spawn requires a finite WGS84 latitude,longitude pair.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return false;
            }
            var probeMeta = Heightmap.ReadMeta(TheatreCatalog.Directory(_theatreRequest));
            var p = GlobeGeodesy.Project(
                GlobeGeodesy.Geodetic.FromDegrees(latitude, longitude),
                GlobeGeodesy.ProjectionForCrs(probeMeta.Crs));
            _spawnSet = true;
            _spawnEast = p.East - probeMeta.Origin.Easting;
            _spawnNorth = p.North - probeMeta.Origin.Northing;
        }

        return true;
    }

    private bool BuildWorldAndDestruction(in StartupContext ctx)
    {

        BuildEnvironment();
        BuildTerrain();
        if (_traversalTest && _structuresTestPath is null)
        {
            ConfigureTraversalPath();
        }
        if (_structures.IsEnabled || _obstacles is StructureObstacleField || _sessionPersistence is not null || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof)
        {
            DestructionConfig destructionConfig = StructureObstacleBootstrap.LoadDestructionConfig();
            _sessionDestructionState = new WorldDestructionState(destructionConfig);
            _sessionDestructionState.Prewarm(32, entriesPerCell: 128, landmarkCount: 16);
            _destructionEmptyHash = _sessionDestructionState.StateHash();

            if (_sessionPersistence is not null)
            {
                _sessionPersistence.World.Metadata.TheatreId = _theatreRequest;
                _sessionPersistence.AttachDestructionState(_sessionDestructionState, () => (uint)_tick);
                if (HasUserFlag("--session-smoke-mutate"))
                {
                    _sessionPersistence.ApplySmokeMutations(_sessionDestructionState, tick: 1u);
                }
            }

            if (_obstacles is StructureObstacleField field)
            {
                field.DamageReader = _sessionDestructionState;
                if (_globe)
                {
                    var globeEcefObstacles = new FrameProjectedObstacleField(
                        field,
                        new GlobeEcefObstacleMapper(
                            _heightmap.Meta.Origin.Easting,
                            _heightmap.Meta.Origin.Northing,
                            GlobeRender.Datum));
                    _sessionDamageResolver = new StructureDamageResolver(
                        globeEcefObstacles, _sessionDestructionState);
                }
                else
                {
                    _sessionDamageResolver = new StructureDamageResolver(
                        field, _sessionDestructionState);
                }
            }

            _structures.SetDestructionState(_sessionDestructionState);
            _structureDamageFx?.Bind(
                _structures, _sessionDestructionState, sync: null, _heightmap, _renderOrigin);
            _structureDamageFx?.SetWind(
                _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
            if (_damHydrologyRenderer is not null)
            {
                _damHydrologyRenderer.Initialize(
                    _structures.CollectLoadedDams(), _heightmap, _sessionDestructionState);
                if (_heightmap is CarvedTerrain carvedTerrain)
                {
                    carvedTerrain.DynamicWaterSampler = _damHydrologyRenderer.TryGetWaterSurface;
                    carvedTerrain.DynamicWaterUpperBound = _damHydrologyRenderer.UpperBoundWaterHeightAt;
                }

                if (_sessionDamageResolver is not null)
                {
                    _sessionDamageResolver.WaterLevelSampler = (east, north) =>
                        _heightmap is IWaterSurfaceProvider wp && wp.TryGetWaterSurface(east, north, out double wz)
                            ? wz
                            : null;
                }
            }
        }
        ApplyGraphicsQuality();
        BuildLivingWorld();
        if (GetViewport() is { } mainViewport && !_viewportSizeHooked)
        {
            _lastUhdHighActive = GraphicsQualityApplier.IsUhdBudgetViewport(
                GameSettings.GraphicsQuality, mainViewport);
            mainViewport.SizeChanged += OnViewportSizeChanged;
            _viewportSizeHooked = true;
        }
        if (_replayData?.Globe is { } recordedFrame && recordedFrame.TerrainIdentity != _replayTerrainIdentity)
        {
            GD.PushError("The installed terrain catalogs do not match this globe replay.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return false;
        }
        if (_globe && !_universalGlobe)
        {
            var navigation = new GlobeNavigation(_heightmap.Meta.Origin);
            _globeNavigation = navigation;
            Vec3 homePos = new(Airfield.East, Airfield.North, 0.0);
            if (ctx.StartLocationEligible && ctx.ResolvedStart is { Kind: StartLocationKind.Airfield, RequiresEurope: true } homeStart)
            {
                homePos = navigation.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(
                    homeStart.Latitude, homeStart.Longitude));
            }
            _globeHome = navigation.ResolveHome(
                _ground.HeightAt(homePos.X, homePos.Y), homePos.X, homePos.Y);
            if (_geodeticSpawn is { } geodetic)
            {
                try
                {
                    Vec3 source = navigation.ToGrid(geodetic);
                    if ((_heightmap.Meta.Crs != "EPSG:32630" && _heightmap.Meta.Crs != "EPSG:32757")
                        || Math.Abs(source.X) > _heightmap.HalfExtent || Math.Abs(source.Y) > _heightmap.HalfExtent)
                        throw new ArgumentOutOfRangeException(nameof(geodetic), $"Outside the selected {_heightmap.Meta.Crs} theatre.");
                    _spawnSet = true;
                    _spawnEast = source.X;
                    _spawnNorth = source.Y;
                    _spawnHeadingRad = GlobeNavigation.TrueToGrid(_spawnHeadingRad, geodetic);
                }
                catch (ArgumentOutOfRangeException error)
                {
                    GD.PushError($"Invalid geodetic spawn: {error.Message}");
                    _quitAfterInit = true;
                    GetTree().Quit(2);
                    return false;
                }
            }
        }
        else if (_universalGlobe)
        {
            (double anchorLatDeg, double anchorLonDeg) = ResolveUniversalAnchorDegrees();
            _globeHome = GlobeGeodesy.Geodetic.FromDegrees(anchorLatDeg, anchorLonDeg);
        }

        return true;
    }

    private bool BuildAircraftVisualsAndUi()
    {
        string playerAircraft = _replayData?.AircraftId
            ?? ReadUserOption("--aircraft")
            ?? _scriptedMission?.Aircraft
            ?? LaunchConfig.CurrentAircraft;
        if (playerAircraft == "bf109")
        {
            playerAircraft = "bf109-g6";
        }

        // The strike test is a scripted P-47 fighter-bomber pass: force the airframe
        // and the 2x500lb+108gal fit so the release is deterministic (spec 0011 S5b).
        if (_strikeTest)
        {
            playerAircraft = "p47d-25";
        }

        // The gunner test is a scripted Bf 109 G-6 fighter attack on the B-17G box, so
        // the player is the target the bombers' gunners engage (spec 0011 S2b goal 5).
        if (_gunnerTest)
        {
            playerAircraft = "bf109-g6";
        }

        // --warmup-test flies a type that is NOT one of the five probed types, so every
        // probe is a first build of its type (the player's own type is already cached by
        // BuildAircraft and would otherwise make one probe a free cache hit).
        if (_warmupTest)
        {
            playerAircraft = "bf109-g6";
        }

        if (_destructionTest)
        {
            playerAircraft = "typhoon-1b";
        }

        // Any data bundle under game/assets/aircraft/<id>/ is loadable; the
        // mission only needs to know which id to spawn.
        LoadingScreen.Step(LocalizationService.Tr("loading.step.arming"));
        _definition = LoadAircraft(playerAircraft);
        _loadoutName = _replayData?.Globe?.Loadout ?? _replayData?.Start?.Loadout ?? (_strikeTest
            ? "2x500lb+108gal"
            : _destructionTest ? "2x1000lb"
            : ReadUserOption("--loadout") ?? LaunchConfig.CurrentLoadout);
        if (_scriptedMission is { StrikeTargets: > 0 }
            && string.IsNullOrWhiteSpace(_loadoutName)
            && ReadUserOption("--loadout") is null)
        {
            LoadoutDefinition[] availableLoadouts = StoreCatalog.LoadFor(playerAircraft);
            if (availableLoadouts.Length > 0)
            {
                _loadoutName = availableLoadouts[0].Name;
            }
        }
        LaunchConfig.Aircraft = playerAircraft;
        LaunchConfig.Loadout = _loadoutName;
        _loadout = StoreCatalog.Find(playerAircraft, _loadoutName);
        if (_replayData?.Globe is { Loadout.Length: > 0 } && _loadout is null)
        {
            GD.PushError($"Replay loadout '{_loadoutName}' is not installed for {playerAircraft}.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return false;
        }
        if (_loadout is not null)
        {
            GD.Print($"Loadout: {_loadout.Name} ({_loadout.Stations.Length} stations)");
        }
        string enemyAircraft = EnemyAircraftFor(playerAircraft);
        _aiDefinition = LoadAircraft(enemyAircraft);
        BuildAircraft();
        InitializeBombingVisuals();
        _combat = new CombatVisual { RenderOrigin = _renderOrigin };
        _combat.Build();
        _combat.SetSurfaceQueries(IsImpactOverWater, ImpactGroundHeightAt);
        _worldRoot.AddChild(_combat);
        _gunnerVisual = new GunnerVisual();
        _gunnerVisual.Build();
        AddChild(_gunnerVisual);
        BuildPlayerHitFlash();
        BuildCamera();
        _precipitation = new PrecipitationController { Name = "Precipitation" };
        AddChild(_precipitation);
        _precipitation.Build();
        _precipAudio = new PrecipitationAudio { Name = "PrecipitationAudio" };
        AddChild(_precipAudio);
        _precipAudio.Build();
        _weatherVisual = new WeatherVisualController(
            _environment, _sun, _terrain, _forests, _clouds,
            _precipitation, _precipAudio, _globe, _sunElevationDeg,
            moon: _moon,
            timeOfDayUtcHours: _timeOfDayUtcHours,
            dayOfYear: _monthDay,
            latitudeDeg: _ephemerisLatitudeDeg,
            longitudeDeg: _ephemerisLongitudeDeg,
            volumetricClouds: _volumetricClouds,
            renderOrigin: _renderOrigin,
            outerRangeProvider: () => _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters,
            structures: _structures,
            airfields: _airfields,
            clutter: _groundClutter)
        {
            ForceDisableVolumetricFog = _diagNoVolFog,
            DamHydrology = _damHydrologyRenderer,
            DetonationFx = _detonationFx,
            WeatherReported = near =>
            {
                if (!_sim.AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Radio))
                {
                    ShowHeadTrackStatus(RadioCommsService.EmitWeather(_tick * PhysicsDt, in near), 8.0);
                }
            },
        };
        _viewRange = new ViewRangeController(
            _environment, _camera, _terrain,
            () => _sim is null
                ? double.NaN
                : _sim.State.Position.Z
                    - _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y),
            () => _weatherPreset,
            _legacyFar,
            () => _weatherVisual?.LatestSample);
        BuildHud();
        _hud.Scale = new Vector2(GameSettings.HudScale, GameSettings.HudScale);
        _hud.Visible = HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible);
        ApplyHudAccessibilityStyle();
        if (!ShouldSuppressPilotGVision())
        {
            _pilotGVisionOverlay = new PilotGVisionOverlay();
            AddChild(_pilotGVisionOverlay);
            _pilotGVisionOverlay.Build();
        }
        if (!ShouldSuppressSortieDebrief())
        {
            _sortieDebriefPanel = new SortieDebriefPanel();
            AddChild(_sortieDebriefPanel);
            _sortieDebriefPanel.Build(_definition.DisplayName);
            _sortieDebriefPanel.Closed += OnSortieDebriefClosed;
            if (_demoDebriefMode != SortieDebriefDemoMode.None)
            {
                _sortieDebriefPanel.SetDemoSnapshot(
                    SortieDebriefModel.CreateDemoSnapshot(_demoDebriefMode));
                _sortieDebriefPanel.Open();
            }
        }
        BuildInGameMenu();
        SyncHeadTrackingConfig();
        _cockpitImpulseSuppressed = _lockCockpitLook
            || DisplayServer.GetName() == "headless"
            || _takeoffTest || _missionTest || _strikeTest || _formationTest
            || _gunnerTest || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof || _visibilityTest || _damageTest
            || _structuresTest || _forestsTest || _traversalTest
            || _warmupTest || _benchmarkMode || _perfBox
            || _mapEditorSmoke
            || _globeProfileFrames is not null
            || HasUserFlag("--trim-test")
            || ReadUserOption("--terrain-lod-capture") is not null
            || ReadUserOption("--ortho-capture") is not null
            || ReadUserOption("--menu-shot") is not null;
        _headlessFastForward = DisplayServer.GetName() == "headless"
            && !HasUserFlag("--telemetry")
            && !HasUserFlag("--no-fast-forward")
            && (_takeoffTest || _formationTest
                || (_strikeTest && _strikeShotsDir is null)
                || _flightAssistTest
                || (_gunnerTest && _gunnerShotsDir is null)
                || _missionTest || _destructionTest || _bridgeDamTest || _visibilityTest);
        if (_headlessFastForward)
        {
            Engine.MaxFps = 0;
        }

        return true;
    }

    private void FinalizeStartupAndDiagnostics(in StartupContext ctx)
    {
        // Pre-build the types this sortie can show (opponents, bomber/formation, perf-box
        // escort) and warm core flight/AI/combat JIT before ResetFlight() compacts the heap.
        // --no-warmup skips it.
        WarmAircraftVisuals();
        if (!_noWarmup)
        {
            WarmUp(_definition);
        }
        ResetFlight();
        RunMarshalProbeIfRequested();
        if (_quitAfterInit)
        {
            return;
        }
        if (ctx.GlobeTerrainCheck)
        {
            bool pass = _terrain.ReportGlobeChunkPlacement();
            _quitAfterInit = true;
            GetTree().Quit(pass ? 0 : 1);
            return;
        }
        ResetTelemetryCounters();
        InitializeMapEditor();
        if (_mapEditorSmoke)
        {
            _quitAfterInit = true;
            bool ok = _mapEditor!.RunSmokeVerification(_editorDeltasPath, ReadUserOption("--session-db"));
            _sessionPersistence?.FlushAndClose(_tick * PhysicsDt, (uint)_tick, _backupSessionDest);
            GetTree().Quit(ok ? 0 : 1);
            return;
        }

        GD.Print($"Iron Skies — {_definition.DisplayName} over {_heightmap.Meta.Name}");
        GD.Print("WASD throttle/rudder, arrows pitch/roll, R to reset.");
        if (HasUserFlag("--trim-test"))
        {
            RunTrimProbe();
            return;
        }

        if (ReadUserOption("--menu-shot") is { } menuShot)
        {
            CaptureInGameMenu(menuShot, HasUserFlag("--menu-confirm"));
        }

        if (_bridgeDamVisualProof && !_bridgeDamProofStarted)
        {
            _bridgeDamProofStarted = true;
            _ = RunBridgeDamVisualProofAsync();
        }

        if (ReadUserOption("--terrain-lod-capture") is { } terrainLodPlan)
        {
            SetPhysicsProcess(false);
            SetProcess(false);
            _aircraft.Visible = false;
            _hud.Visible = false;
            _keyLegend.Visible = false;
            _message.Visible = false;
            _crosshair.Visible = false;
            _cockpitPanel.Visible = false;
            _compassPanel.Visible = false;
            _enginePanel.Visible = false;
            _telemetryGraphPanel.Visible = false;
            _visualCaptionsPanel.Visible = false;
            if (_kneeboardPanel is not null)
            {
                _kneeboardPanel.Visible = false;
            }
            HideBombingOverlays();
            TerrainLodCapture.Run(
                this, terrainLodPlan, _terrain, _heightmap, _renderOrigin, _worldRoot, _camera,
                (east, north) =>
                {
                    if (_renderOrigin.Update(east, north))
                    {
                        if (_worldRoot is not null)
                            _worldRoot.Position = _renderOrigin.WorldNodePosition;
                        _renderOrigin.Globe?.Rebase(_renderOrigin.East, _renderOrigin.North);
                        _terrain.SetRenderOrigin(_renderOrigin);
                    }
                });
        }

        if (ReadUserOption("--ortho-capture") is { } orthoPlan)
        {
            SetPhysicsProcess(false);
            SetProcess(false);
            _aircraft.Visible = false;
            _hud.Visible = false;
            _keyLegend.Visible = false;
            _message.Visible = false;
            _crosshair.Visible = false;
            _cockpitPanel.Visible = false;
            _compassPanel.Visible = false;
            _enginePanel.Visible = false;
            _telemetryGraphPanel.Visible = false;
            _visualCaptionsPanel.Visible = false;
            if (_kneeboardPanel is not null)
                _kneeboardPanel.Visible = false;
            if (_clouds is not null)
                _clouds.Visible = false;
            HideBombingOverlays();
            OrthoCapture.Run(
                this, orthoPlan, _renderOrigin, _camera, _environment, _sun,
                (east, north) =>
                {
                    if (_renderOrigin.Update(east, north))
                    {
                        if (_worldRoot is not null)
                            _worldRoot.Position = _renderOrigin.WorldNodePosition;
                        _renderOrigin.Globe?.Rebase(_renderOrigin.East, _renderOrigin.North);
                        _terrain.SetRenderOrigin(_renderOrigin);
                    }
                },
                (east, north, alt) =>
                {
                    _terrain.SetFocus(SimBridge.ToGodot(new IronSkies.FlightModel.Math.Vec3(east, north, alt)));
                    _osm.SetFocus(east, north);
                    _forests.SetFocus(east, north, alt);
                    _structures.SetFocus(east, north);
                    _airfields.SetFocus(east, north);
                });
        }
    }

    private void RunTrimProbe()
    {
        static AircraftSimulator Run(
            AircraftDefinition definition, Controls controls)
        {
            var sim = new AircraftSimulator(
                definition,
                AircraftState.CreateAirborne(definition, 2000.0, 120.0));
            for (int step = 0; step < 480; step++)
            {
                sim.Step(controls, 1.0 / 240.0);
            }

            return sim;
        }

        AircraftSimulator neutral = Run(
            _definition, new Controls(Throttle: 0.7, GearDown: 0.0));
        AircraftSimulator roll = Run(
            _definition,
            new Controls(Throttle: 0.7, GearDown: 0.0, TrimAileron: 1.0));
        AircraftSimulator yaw = Run(
            _definition,
            new Controls(Throttle: 0.7, GearDown: 0.0, TrimRudder: 1.0));
        double rollDelta =
            roll.State.AngularVelocityBody.X
            - neutral.State.AngularVelocityBody.X;
        double yawDelta =
            yaw.State.AngularVelocityBody.Z
            - neutral.State.AngularVelocityBody.Z;
        bool pass =
            System.Math.Abs(rollDelta) > 0.001
            && System.Math.Abs(yawDelta) > 0.001;
        GD.Print(
            $"TRIM_PROBE aircraft={_definition.Id} " +
            $"roll_neutral={neutral.State.AngularVelocityBody.X:F9} " +
            $"roll_trim={roll.State.AngularVelocityBody.X:F9} " +
            $"roll_delta={rollDelta:F9} " +
            $"yaw_neutral={neutral.State.AngularVelocityBody.Z:F9} " +
            $"yaw_trim={yaw.State.AngularVelocityBody.Z:F9} " +
            $"yaw_delta={yawDelta:F9} {(pass ? "PASS" : "FAIL")}");
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

}
