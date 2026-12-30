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
    private void CreateBombers(double playerEast, double playerNorth, double playerAltitude, bool playerAirborne = true)
    {
        foreach (Bomber existing in _bombers)
        {
            existing.Visual.QueueFree();
        }

        _bombers.Clear();
        _bomberFormation = null;
        if (!_bomberStart || _bomberDefinition is null)
        {
            return;
        }

        if (_formationId is not null)
        {
            CreateFormationBombers(playerEast, playerNorth, playerAltitude);
            return;
        }

        Vec3 waypoint = _sim.State.Position;
        int bomberCount = _scriptedMission is { BomberCount: > 0 }
            ? _scriptedMission.BomberCount
            : 3;
        bool useScenarioHeading = _scriptedMission is not null || _hasScenarioOverride;
        double fwdE = useScenarioHeading ? Math.Sin(_resolvedStartHeadingRad) : 0.0;
        double fwdN = useScenarioHeading ? Math.Cos(_resolvedStartHeadingRad) : 1.0;
        double rightE = fwdN;
        double rightN = -fwdE;
        double bomberHeading = useScenarioHeading
            ? _resolvedStartHeadingRad + System.Math.PI
            : System.Math.PI;
        bool bomberScenario = _hasScenarioOverride && _scenario.Id == SingleMissionScenarioId.BomberIntercept;
        double standOff = _scriptedMission is not null ? 3200.0
            : bomberScenario ? 2200.0
            : 4200.0;
        double lateralSpacing = bomberScenario ? 180.0 : 280.0;

        for (int i = 0; i < bomberCount; i++)
        {
            double lateral = (i - (bomberCount - 1) * 0.5) * lateralSpacing;
            double ahead = standOff + (i == 1 ? 220.0 : 0.0);
            double east = playerEast + fwdE * ahead + rightE * lateral;
            double north = playerNorth + fwdN * ahead + rightN * lateral;
            double localGround = _heightmap.HeightAt(east, north);
            double bomberAlt = playerAirborne
                ? System.Math.Max(playerAltitude + 120.0, localGround + 250.0)
                : System.Math.Max(playerAltitude + 600.0, localGround + 600.0);
            double bomberSpeed = _bomberDefinition.VneIasMs > 0.0 && _bomberDefinition.VneIasMs * 0.80 < 95.0
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _bomberDefinition, bomberAlt)
                : SinglePlayerMissionSettingsModel.ScaleAiSpeedForAltitude(95.0, bomberAlt);
            AircraftState state = AircraftState.CreateAirborne(
                _bomberDefinition, bomberAlt, bomberSpeed,
                bomberHeading, east, north);
            GlobeFlight? flight = CreateCombatFlight(state, _bomberDefinition);
            var sim = new AircraftSimulator(
                _bomberDefinition, state, flight ?? _ground,
                0xB0B0C0DE12345678UL + (ulong)i * 0x9E3779B9UL, SimBridge.ObstaclesFor(_obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            sim.SetGearAndFlaps(0.0, 0.0);
            var target = new DamageTarget
            {
                Position = state.Position,
                Orientation = state.Orientation,
                Radius = 10.0,
                MaxHealth = _bomberDefinition.StructuralHealth,
                Health = _bomberDefinition.StructuralHealth,
                Static = false,
                AirframeDamage = sim.AirframeDamage,
                HitboxLayout = sim.HitboxLayout,
                Stores = sim.Stores,
            };
            target.ConfigureEngines(_bomberDefinition.EngineUnits);
            if (flight is null)
                sim.AddTarget(target);
            _sim.AddTarget(target);

            var visual = new AircraftVisual();
            visual.Build(_bomberDefinition.Id, new Color(0.32f, 0.34f, 0.31f));
            visual.SetHumidityOverride(_humidityOverride);
            visual.SetContrailsEnabled(!_noContrails);
            AddChild(visual);
            var smoke = new DamageSmoke();
            visual.GetSmokeAnchor().AddChild(smoke);
            smoke.Build();
            visual.GlobalTransform = SimBridge.ToGodot(
                state.Orientation, state.Position, _renderOrigin);
            visual.UpdateFrom(sim, 0.0);

            _bombers.Add(new Bomber
            {
                Sim = sim,
                Target = target,
                Visual = visual,
                Smoke = smoke,
                Pilot = new BomberPilot(),
                Waypoint = _globeNavigation is { } navigation
                    ? GlobeNavigation.Encode(navigation.FromGrid(waypoint)) : waypoint,
                Globe = flight,
            });
            ArmBomber(_bombers[_bombers.Count - 1], 0xB0B0C0DE12345678UL + (ulong)i * 0x9E3779B9UL);
        }
    }

    private void CreateFormationBombers(
        double playerEast,
        double playerNorth,
        double playerAltitude)
    {
        try
        {
            const double speed = 85.0;
            string json = FileAccess.GetFileAsString("res://assets/ai/formations.json");
            FormationCatalog catalog = FormationCatalog.Parse(json);
            FormationGeometry geometry;
            if (_perfBox)
            {
                // The combat-box template caps at 21 slots; the perf scene needs up to 54.
                // Lay the box out as a roughly square grid (spacing ~1.5 wingspans) so every
                // aircraft stays in front of the fixed camera. Draw calls depend on the
                // aircraft count and LOD, not the slot shape, so this is a faithful measure.
                double wingSpan = _bomberDefinition!.WingSpanM;
                int cols = (int)System.Math.Ceiling(System.Math.Sqrt(_formationSize));
                double step = wingSpan * 1.5;
                var slots = new FormationSlot[_formationSize];
                for (int i = 0; i < _formationSize; i++)
                {
                    int col = i % cols;
                    int row = i / cols;
                    slots[i] = new FormationSlot(col * step, row * step, 0.0);
                }
                geometry = new FormationGeometry(
                    "perf-box", 30.0, wingSpan, 1, slots);
            }
            else
            {
                geometry = catalog.CreateGeometry(
                    _formationId!,
                    _formationSize,
                    _bomberDefinition!.WingSpanM,
                    0xA11CE51UL);
            }
            FormationTypeProfile typeProfile = catalog.TypeProfileFor(_formationTypeId);
            _formationSize = geometry.Slots.Length;

            double altitude = _milanRoute ? GlobeNavigation.Milan.Height : playerAltitude + 500.0;
            double cruiseSpeed = _milanRoute ? GlobeNavigation.MilanCruiseMs : speed;
            GlobeNavigation? navigation = _gunnerGlobeFlatPhysics ? null : _globeNavigation;
            double heading = Math.PI;
            var geodeticLeader = navigation?.FromGrid(new(playerEast, playerNorth + 4200.0, altitude));
            if (_milanRoute && geodeticLeader is { } routeStart)
                heading = GlobeNavigation.TrueToGrid(
                    GlobeGeodesic.Inverse(routeStart, GlobeNavigation.Milan).InitialAzimuth, routeStart);
            var leader = AircraftState.CreateAirborne(
                _bomberDefinition,
                altitude,
                cruiseSpeed,
                heading,
                playerEast,
                playerNorth + 4200.0);
            Vec3 forward = leader.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = leader.Orientation.Rotate(Vec3.UnitY);
            Vec3 down = leader.Orientation.Rotate(Vec3.UnitZ);
            var route = new[]
            {
                new FormationRouteWaypoint(
                    leader.Position + forward * 9000.0, 85.0, 4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 10_500.0 + right * 402.0,
                    85.0,
                    4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 12_098.0 + right * 1500.0,
                    85.0,
                    4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 12_000.0 + right * 3000.0,
                    85.0,
                    4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 12_000.0 + right * 9000.0,
                    85.0,
                    4.0),
            };
            if (navigation is not null)
            {
                if (_milanRoute)
                {
                    route = [new FormationRouteWaypoint(GlobeNavigation.Encode(GlobeNavigation.Milan), cruiseSpeed, 4)];
                }
                else
                {
                    for (int i = 0; i < route.Length; i++)
                        route[i] = route[i] with { Position = GlobeNavigation.Encode(navigation.FromGrid(route[i].Position)) };
                }
            }

            for (int i = 0; i < geometry.Slots.Length; i++)
            {
                FormationSlot slot = geometry.Slots[i];
                Vec3 position = leader.Position
                    + right * slot.RightMeters
                    - forward * slot.BackMeters
                    + down * slot.DownMeters;
                double memberHeading = heading;
                if (navigation is not null && geodeticLeader is { } start)
                {
                    double convergence = GlobeGeodesy.Project(start).Convergence;
                    var offset = GlobeNavigation.RotateHeading(
                        right * slot.RightMeters - forward * slot.BackMeters + down * slot.DownMeters,
                        convergence);
                    var member = GlobeNavigation.Offset(start, offset);
                    var leg = GlobeGeodesic.Inverse(start, member);
                    memberHeading = GlobeNavigation.TrueToGrid(heading + convergence
                        + leg.FinalAzimuth - leg.InitialAzimuth, member);
                    position = navigation.ToGrid(member);
                }
                AircraftState state = AircraftState.CreateAirborne(
                    _bomberDefinition,
                    position.Z,
                    cruiseSpeed,
                    memberHeading,
                    position.X,
                    position.Y);
                GlobeFlight? flight = CreateCombatFlight(state, _bomberDefinition);
                var sim = new AircraftSimulator(
                    _bomberDefinition,
                    state,
                    flight ?? _ground,
                    0xF02A7A110001UL + (ulong)i * 0x9E3779B9UL,
                    SimBridge.ObstaclesFor(_obstacles, flight),
                    forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                    ammoCatalogue: AmmoCatalog.Catalogue);
                sim.SetGearAndFlaps(0.0, 0.0);
                var target = new DamageTarget
                {
                    Position = state.Position,
                    Orientation = state.Orientation,
                    Radius = 10.0,
                    MaxHealth = _bomberDefinition.StructuralHealth,
                    Health = _bomberDefinition.StructuralHealth,
                    Static = false,
                    AirframeDamage = sim.AirframeDamage,
                    HitboxLayout = sim.HitboxLayout,
                    Stores = sim.Stores,
                };
                target.ConfigureEngines(_bomberDefinition.EngineUnits);
                if (flight is null)
                    sim.AddTarget(target);
                if (!_milanRoute)
                    _sim.AddTarget(target);

                var visual = new AircraftVisual();
                visual.Build(_formationTypeId, new Color(0.32f, 0.34f, 0.31f));
                visual.SetHumidityOverride(_humidityOverride);
                visual.SetContrailsEnabled(!_noContrails);
                AddChild(visual);
                var smoke = new DamageSmoke();
                visual.GetSmokeAnchor().AddChild(smoke);
                smoke.Build();
                visual.GlobalTransform = SimBridge.ToGodot(
                    state.Orientation, state.Position, _renderOrigin);
                visual.UpdateFrom(sim, 0.0);

                _bombers.Add(new Bomber
                {
                    Sim = sim,
                    Target = target,
                    Visual = visual,
                    Smoke = smoke,
                    Pilot = new BomberPilot(),
                    Globe = flight,
                    Waypoint = route[0].Position,
                });
                if (!_milanRoute && (!_globe || !_formationTest))
                    ArmBomber(_bombers[_bombers.Count - 1], 0xF02A7A110001UL + (ulong)i * 0x9E3779B9UL);
            }

            _bomberFormation = new Formation(
                geometry,
                route,
                waypointPassRadiusMeters: _milanRoute ? 300.0 : 3000.0,
                turnLookAheadScale: 0.20,
                leaderBankLimitRad: typeProfile.LeaderBankLimitDeg
                    * DeterministicMath.DegToRad,
                slotAileronGain: typeProfile.SlotAileronGain,
                stationRecoveryGain: typeProfile.StationRecoveryGain,
                recoveryClearanceMeters: typeProfile.RecoveryClearanceMeters,
                navigation: navigation,
                controlFlightPathAngle: _milanRoute);
            _bomberStates = new AircraftState[_bombers.Count];
            _bomberDestroyed = new bool[_bombers.Count];
            _bomberControls = new Controls[_bombers.Count];
            for (int i = 0; i < _bombers.Count; i++)
            {
                _bomberStates[i] = navigation is null ? _bombers[i].Sim.State : new AircraftState();
            }

            int errorCapacity = _bombers.Count * 300;
            _formationLevelErrors = new double[errorCapacity];
            _formationTurnErrors = new double[errorCapacity];
            _formationLevelErrorCount = 0;
            _formationTurnErrorCount = 0;
            _formationMinimumSeparation = double.MaxValue;
            _formationMinimumSeparationSeconds = 0.0;
            _formationMinimumSeparationFirst = -1;
            _formationMinimumSeparationSecond = -1;
            _formationInitialLeader = _bomberFormation.LeaderIndex;
            _formationSuccessionSeconds = -1.0;
            _formationReformedSeconds = -1.0;
            _formationReformedMeanError = -1.0;
            _formationReformedStableSamples = 0;
            _formationSafe = true;
            _formationTestFinished = false;
            _formationFrameMsTotal = 0.0;
            _formationFrameCount = 0;
            _formationMinimumAgl = double.MaxValue;
            _formationMaximumAlphaDeg = 0.0;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not create {_formationId} formation: {error.Message}");
            _bomberFormation = null;
            _bombers.Clear();
            _quitAfterInit = true;
            GetTree().Quit(1);
        }
    }

    private int BombersDown()
    {
        int down = 0;
        foreach (Bomber bomber in _bombers)
        {
            if (bomber.Down)
            {
                down++;
            }
        }

        return down;
    }

    /// <summary>
    /// Loads an aircraft's defensive mounts (<c>gunners.json</c>) and builds a deterministic
    /// <see cref="GunnerSystem"/> (spec 0011 S2b). A missing/empty file returns null (no
    /// gunner, byte-identical). The skill is the <see cref="_gunnerSkill"/> default.
    /// </summary>
    private GunnerFriend[] _bomberFriends = Array.Empty<GunnerFriend>();
    private GunnerFriend[] _wingmanFriends = Array.Empty<GunnerFriend>();
    private readonly GunnerFriend _playerFriend = new() { ClearanceRadius = 6.0 };

    private GunnerSystem? CreateGunner(AircraftDefinition definition, ulong seed)
    {
        string path = $"res://assets/aircraft/{definition.Id}/gunners.json";
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        try
        {
            GunMountDefinition[] mounts =
                GunnerLoader.Parse(FileAccess.GetFileAsString(path));
            if (mounts.Length == 0)
            {
                return null;
            }

            return new GunnerSystem(mounts, seed, AmmoCatalog.Catalogue) { Skill = _gunnerSkill };
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load {definition.Id} gunners: {error.Message}");
            return null;
        }
    }

    /// <summary>
    /// Gives a freshly created bomber its defensive gunner (spec 0011 S2b) and adds the
    /// current hostile targets (the player, unless the player is a friendly escort in the
    /// formation test, and every bandit). A type with no gunners.json stays null.
    /// </summary>
    private void ArmBomber(Bomber bomber, ulong seed)
    {
        GunnerSystem? gunner = CreateGunner(_bomberDefinition!, seed);
        if (gunner is null)
        {
            return;
        }

        if (!_formationTest)
        {
            gunner.AddTarget(_playerTarget);
        }

        for (int e = 0; e < _enemies.Count; e++)
        {
            gunner.AddTarget(_enemies[e].Target);
        }

        bomber.Gunner = gunner;
    }

    /// <summary>
    /// Builds the player's own gunner (when the player flies a bomber) and binds every
    /// gunner to the visuals (spec 0011 S2b): the tracer list in <see cref="CombatVisual"/>
    /// and the muzzle-flash list in <see cref="GunnerVisual"/>. The player gunner engages
    /// the bandits; the player is never a target of its own gunner.
    /// </summary>
    private void BindGunners()
    {
        _bomberFriends = new GunnerFriend[_bombers.Count];
        for (int i = 0; i < _bombers.Count; i++)
        {
            _bomberFriends[i] = new GunnerFriend { Position = _bombers[i].Target.Position, ClearanceRadius = 12.0 };
        }
        _wingmanFriends = new GunnerFriend[_wingmen.Count];
        for (int i = 0; i < _wingmen.Count; i++)
        {
            _wingmanFriends[i] = new GunnerFriend { Position = _wingmen[i].Target.Position, ClearanceRadius = 6.0 };
        }
        _playerFriend.Position = _playerTarget.Position;
        _playerFriend.ClearanceRadius = _sim.Destroyed ? 0.0 : 6.0;

        _playerGunner = CreateGunner(_definition, 0x5EED00000000000UL);
        if (_playerGunner is not null)
        {
            for (int e = 0; e < _enemies.Count; e++)
            {
                _playerGunner.AddTarget(_enemies[e].Target);
            }
            for (int w = 0; w < _wingmen.Count; w++)
            {
                _playerGunner.AddFriend(_wingmanFriends[w]);
                _playerGunner.AddFriendlyHitTarget(_wingmen[w].Target);
            }
            if (_formationTest)
            {
                for (int b = 0; b < _bombers.Count; b++)
                {
                    _playerGunner.AddFriend(_bomberFriends[b]);
                    _playerGunner.AddFriendlyHitTarget(_bombers[b].Target);
                }
            }
        }
        BuildCrewManifestForCurrentAircraft();
        ApplyInitialPlayerGunnerCliState();

        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Gunner is not { } bomberGunner)
            {
                continue;
            }

            for (int j = 0; j < _bombers.Count; j++)
            {
                if (i != j)
                {
                    bomberGunner.AddFriend(_bomberFriends[j]);
                    bomberGunner.AddFriendlyHitTarget(_bombers[j].Target);
                }
            }

            if (_formationTest)
            {
                bomberGunner.AddFriend(_playerFriend);
                bomberGunner.AddFriendlyHitTarget(_playerTarget);
                for (int w = 0; w < _wingmen.Count; w++)
                {
                    bomberGunner.AddFriend(_wingmanFriends[w]);
                    bomberGunner.AddFriendlyHitTarget(_wingmen[w].Target);
                }
            }
            else
            {
                for (int w = 0; w < _wingmen.Count; w++)
                {
                    bomberGunner.AddTarget(_wingmen[w].Target);
                }
            }
        }

        var gunners = new List<GunnerSystem>(_bombers.Count + 1);
        var shooters = new List<(GunnerSystem Gunner, Node3D Shooter)>(_bombers.Count + 1);
        if (_playerGunner is not null)
        {
            gunners.Add(_playerGunner);
            shooters.Add((_playerGunner, _aircraft));
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Gunner is { } gunner)
            {
                gunners.Add(gunner);
                shooters.Add((gunner, _bombers[i].Visual));
            }
        }

        // Rework goal 1: --gunner-no-visuals keeps the sim (the gunners are still stepped)
        // but binds no tracers/flashes, so the visuals' frame cost is measurable.
        if (_gunnerNoVisuals)
        {
            return;
        }

        _combat.BindGunners(gunners);
        _gunnerVisual.Bind(shooters);
    }

    /// <summary>
    /// Places the player 6 o'clock high on the B-17G box for the scripted gunner test
    /// (spec 0011 S2b goal 5): 2,000 m astern and 500 m above the lead, heading at it at
    /// the 150 m/s attack speed. The state is set directly (the mounts fire as the player
    /// closes); the per-step controls are the pure <see cref="RunGunnerTest"/> law.
    /// </summary>
    private void SetupGunnerTest()
    {
        _gunnerShots.Clear();
        _gunnerTotalHits = 0;
        _gunnerFirstHitTick = -1;
        _gunnerReported = false;
        _gunnerReportTick = -1;
        _gunnerBoxShotScheduled = false;
        _gunnerTailShotScheduled = false;
        _camPosOverride = null;
        _camTargetOverride = null;
        _camFovOverride = null;
        _gunnerReportTick = 55 * 240;
        _gunnerMountHits = new int[_bombers.Count > 0 && _bombers[0].Gunner is { } g0
            ? g0.MountCount : 0];
        if (_bombers.Count == 0)
        {
            return;
        }

        Vec3 lead = _bombers[0].Sim.State.Position;
        Vec3 start = lead + new Vec3(_gunnerStartPerturbEast, -2000.0, 500.0);
        Vec3 toLead = lead - start;
        double heading = DeterministicMath.Atan2(toLead.X, toLead.Y);
        _sim.State.Position = start;
        _sim.State.VelocityEnu = new Vec3(
            DeterministicMath.Sin(heading), DeterministicMath.Cos(heading), 0.0) * 150.0;
        _sim.State.Orientation = Quat.FromHeading(heading);
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _globeFlight?.ResetPoseFromGrid(_sim.State);
        PublishCombatTarget(_playerTarget, _sim.State, _globeFlight);
        _gunnerPlayerHealthStart = _playerTarget.Health;
        GD.Print($"[gunner-test] start east={start.X:F0} north={start.Y:F0} alt={start.Z:F0} "
            + $"lead=({lead.X:F0},{lead.Y:F0},{lead.Z:F0}) skill={_gunnerSkill}");
        if (_gunnerFineTrace)
            TraceGunnerFine(0);
    }

    /// <summary>
    /// Steps every defensive gunner once (spec 0011 S2b). The AI bombers engage the player
    /// and the bandits; the player's own gunner (if the player flies a bomber) engages the
    /// bandits. The rounds write the targets' health, so the health is synced back to the
    /// sims afterwards. A hit on the player lights the hit flash and is counted for the
    /// gunner test. No allocation, deterministic (only the gunner's own state is read).
    /// </summary>
    private void StepGunners(double dt)
    {
        _playerFriend.Position = _playerTarget.Position;
        _playerFriend.ClearanceRadius = _sim.Destroyed ? 0.0 : 6.0;
        for (int i = 0; i < _bomberFriends.Length && i < _bombers.Count; i++)
        {
            _bomberFriends[i].Position = _bombers[i].Target.Position;
            _bomberFriends[i].ClearanceRadius = (_bombers[i].Down || _bombers[i].Sim.Destroyed) ? 0.0 : 12.0;
        }
        for (int i = 0; i < _wingmanFriends.Length && i < _wingmen.Count; i++)
        {
            _wingmanFriends[i].Position = _wingmen[i].Target.Position;
            _wingmanFriends[i].ClearanceRadius = (_wingmen[i].Down || _wingmen[i].Sim.Destroyed) ? 0.0 : 6.0;
        }

        WeatherCloudLineOfSight cloudSight = AiCloudSight();
        int hitsOnPlayer = 0;
        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber bomber = _bombers[i];
            if (bomber.Gunner is not { } gunner || bomber.Sim.Destroyed)
            {
                continue;
            }

            gunner.SetCloudSight(cloudSight, bomber.Sim.State.Position);
            gunner.GearPosition = bomber.Sim.GearPosition;
            if (bomber.Globe is { } flight)
                flight.StepGunner(gunner, bomber.Sim.State, dt);
            else
                gunner.Step(bomber.Sim.State.Orientation, bomber.Sim.State.Position,
                    bomber.Sim.State.VelocityEnu, _ground, dt);
            for (int h = 0; h < gunner.HitCount; h++)
            {
                int mount = gunner.HitMount(h);
                if (mount >= 0 && mount < _gunnerMountHits.Length)
                {
                    _gunnerMountHits[mount]++;
                }
            }

            hitsOnPlayer += gunner.HitCount;
        }

        if (_playerGunner is { } playerGunner && !_sim.Destroyed)
        {
            playerGunner.SetCloudSight(cloudSight, _sim.State.Position);
            playerGunner.GearPosition = _sim.GearPosition;
            if (_globeFlight is { } flight)
                flight.StepGunner(playerGunner, _sim.State, dt);
            else
                playerGunner.Step(_sim.State.Orientation, _sim.State.Position,
                    _sim.State.VelocityEnu, _ground, dt);
        }

        // The rounds changed the targets' health; push it back to the sims.
        _sim.Health = _playerTarget.Health;
        for (int i = 0; i < _enemies.Count; i++)
        {
            _enemies[i].Sim.Health = _enemies[i].Target.Health;
        }
        for (int i = 0; i < _bombers.Count; i++)
        {
            _bombers[i].Sim.Health = _bombers[i].Target.Health;
        }
        for (int i = 0; i < _wingmen.Count; i++)
        {
            _wingmen[i].Sim.Health = _wingmen[i].Target.Health;
        }

        if (hitsOnPlayer > 0)
        {
            _gunnerTotalHits += hitsOnPlayer;
            _playerHitFlashTimer = 0.05;
            if (_gunnerFirstHitTick < 0)
            {
                _gunnerFirstHitTick = _tick;
                // The hit shot is the chase camera 2 ticks after the first round lands, so
                // the small additive spark is still lit and the damage reads (goal 4).
                if (_gunnerShotsDir is not null)
                {
                    ScheduleGunnerShot(GunnerShotKind.Hit, _tick + 2);
                }
            }
        }
    }

}
