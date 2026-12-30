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
    private static MissionState CreateStrikeMission() => new()
    {
        Name = "Supply Dump Strike",
        Brief = "Destroy the three supply trucks east of the airfield, then land safely.",
        Objectives = new[]
        {
            new MissionObjective { Label = "Destroy the supply dump", Required = 3 },
            new MissionObjective { Label = "Land safely" },
        },
    };

    private MissionState CreateHuntMission() => new()
    {
        Name = "Free Hunt",
        Brief = "Shoot down the enemy fighters, then land at the airfield.",
        Objectives = new[]
        {
            new MissionObjective
            {
                Label = "Destroy the bandits",
                Required = System.Math.Max(1, _banditCount),
            },
            new MissionObjective { Label = "Land safely" },
        },
    };

    private static MissionState CreateBomberMission(int bomberCount) => new()
    {
        Name = "Bomber Intercept",
        Brief = "Shoot down the bomber formation, then land at the airfield.",
        Objectives = new[]
        {
            new MissionObjective { Label = "Destroy the bombers", Required = bomberCount },
            new MissionObjective { Label = "Land safely" },
        },
    };

    private void UpdateMission(double delta)
    {
        if (_mission is null || (_globe && !_mission.Active))
        {
            return;
        }

        if (_scriptedSession is not null && _scriptedMission is not null)
        {
            SyncScriptedStrategicMissionTargetStatus();
            int targetsDestroyed = 0;
            for (int i = 0; i < _missionTargets.Count; i++)
            {
                if (!_missionTargets[i].Alive)
                {
                    targetsDestroyed++;
                }
            }

            int bombersDown = BombersDown();
            int banditsDown = EnemiesDown();
            double startEastDelta = _sim.State.Position.X - _resolvedStartEast;
            double startNorthDelta = _sim.State.Position.Y - _resolvedStartNorth;
            double carpiquetEastDelta = _sim.State.Position.X - Airfield.East;
            double carpiquetNorthDelta = _sim.State.Position.Y - Airfield.North;
            bool nearSafeBase =
                Airfield.IsInClearZone(_sim.State.Position.X, _sim.State.Position.Y, 2_000.0)
                || startEastDelta * startEastDelta + startNorthDelta * startNorthDelta < 3_000.0 * 3_000.0
                || carpiquetEastDelta * carpiquetEastDelta + carpiquetNorthDelta * carpiquetNorthDelta < 2_000.0 * 2_000.0;
            bool returnedToBase = !_sim.Destroyed
                && _sim.Telemetry.OnGround
                && _sim.Telemetry.SpeedMs < 8.0
                && nearSafeBase;

            _scriptedSession.Update(
                delta,
                banditsDown,
                bombersDown,
                targetsDestroyed,
                returnedToBase,
                _sim.Destroyed);

            _mission.Tick(delta);
            int objCount = System.Math.Min(_mission.Objectives.Count, _scriptedSession.ObjectivesCount);
            for (int i = 0; i < objCount; i++)
            {
                _mission.Objectives[i].SetProgress(_scriptedSession.GetObjective(i).Progress);
            }

            if (_scriptedSession.Complete)
            {
                _mission.Evaluate();
            }
            else if (_scriptedSession.Failed)
            {
                _mission.Fail();
            }

            if (!_scriptedSession.Active && !_scriptedResultRecorded)
            {
                _scriptedResultRecorded = true;
                double healthFraction = _definition.StructuralHealth > 0.0
                    ? _sim.Health / _definition.StructuralHealth
                    : 0.0;
                CampaignAttemptOutcome outcome = MissionCatalogLoader.RecordCampaignResult(
                    _scriptedMission,
                    _scriptedSession.Complete,
                    _scriptedSession.ElapsedSeconds,
                    healthFraction,
                    banditsDown,
                    bombersDown,
                    targetsDestroyed);
                GD.Print($"[mission-id] {_scriptedMission.Id} completed={outcome.Completed} "
                    + $"grade={outcome.Grade} score={outcome.Score} time={outcome.ElapsedSeconds:F1}s");
            }

            return;
        }

        _mission.Tick(delta);
        if (_milanRoute)
        {
            _mission.Objectives[0].SetProgress(_bomberFormation?.RouteComplete == true ? 1 : 0);
            _mission.Evaluate();
            if (_bomberFormation?.LeaderIndex == -1)
                _mission.Fail();
            return;
        }

        if (_mission.Objectives.Count != 2)
        {
            return;
        }

        int progress;
        if (_missionKind == MissionKind.Strike)
        {
            progress = 0;
            foreach (DamageTarget target in _missionTargets)
            {
                if (!target.Alive)
                {
                    progress++;
                }
            }
        }
        else if (_missionKind == MissionKind.Bomber)
        {
            progress = BombersDown();
        }
        else
        {
            progress = EnemiesDown();
        }

        _mission.Objectives[0].SetProgress(progress);
        double airfieldEast = _sim.State.Position.X - Airfield.East;
        double airfieldNorth = _sim.State.Position.Y - Airfield.North;
        bool nearAirfield = airfieldEast * airfieldEast + airfieldNorth * airfieldNorth
            < 2_000.0 * 2_000.0;
        bool landed = _mission.Objectives[0].Complete
            && !_sim.Destroyed
            && _sim.Telemetry.OnGround
            && _sim.Telemetry.SpeedMs < 8.0
            && nearAirfield;
        _mission.Objectives[1].SetProgress(landed ? 1 : 0);
        _mission.Evaluate();

        if (_sim.Destroyed)
        {
            _mission.Fail();
        }
    }

    /// <summary>
    /// Runs the simulation and the transform conversion once at load so the first
    /// minute of flight does not pay JIT compilation costs.
    /// </summary>
    private void CreateWingmen()
    {
        foreach (Wingman existing in _wingmen)
        {
            existing.Visual.QueueFree();
        }

        _wingmen.Clear();
        if (!SinglePlayerMissionSettingsModel.ShouldSpawnWingmen(
                _wingmanCount,
                _explicitAlliesRequested,
                _wingmenTrail,
                _damageShowcaseDir is not null,
                _enemies.Count,
                _bombers.Count))
        {
            WireAllAircraftTargets();
            return;
        }

        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        double heading = System.Math.Atan2(forward.X, forward.Y);
        bool lowVneWingman = _definition.VneIasMs > 0.0 && _definition.VneIasMs * 0.80 < 120.0;
        double baseSpeed = lowVneWingman
            ? _sim.State.VelocityEnu.Length
            : System.Math.Max(120.0, _sim.State.VelocityEnu.Length);

        for (int i = 0; i < _wingmanCount; i++)
        {
            int side = i % 2 == 0 ? -1 : 1;
            double lateral = _wingmenTrail ? (5.8 + (i / 2) * 8.0) : (120.0 + (i / 2) * 90.0);
            double ahead = _wingmenTrail ? (-26.0 - (i / 2) * 14.0) : (80.0 + (i / 2) * 50.0);
            double altOffset = _wingmenTrail ? 2.4 : 40.0;
            Vec3 position = _sim.State.Position + forward * ahead + right * (side * lateral);
            double localGround = _ground.HeightAt(position.X, position.Y);
            double wingAltitude = _wingmenTrail
                ? position.Z + altOffset
                : System.Math.Max(position.Z + altOffset, localGround + 250.0);
            double wingSpeed = lowVneWingman
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _definition, wingAltitude)
                : _wingmenTrail
                    ? baseSpeed
                    : System.Math.Max(
                        baseSpeed,
                        SinglePlayerMissionSettingsModel.ScaleAiSpeedForAltitude(120.0, wingAltitude));
            AircraftState state = AircraftState.CreateAirborne(
                _definition,
                wingAltitude,
                wingSpeed,
                heading,
                position.X, position.Y);

            GlobeFlight? flight = CreateCombatFlight(state, _definition);
            var sim = new AircraftSimulator(
                _definition, state, flight ?? _ground,
                0x7E11C0DE12345678UL + (ulong)i * 0x9E3779B9UL, SimBridge.ObstaclesFor(_obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            sim.SetGearAndFlaps(0.0, 0.0);
            var target = new DamageTarget
            {
                Position = state.Position,
                Orientation = state.Orientation,
                Radius = 6.0,
                MaxHealth = _definition.StructuralHealth,
                Health = _definition.StructuralHealth,
                Static = false,
                AirframeDamage = sim.AirframeDamage,
                HitboxLayout = sim.HitboxLayout,
                Stores = sim.Stores,
            };
            if (_definition.EngineCount > 1)
            {
                target.ConfigureEngines(_definition.EngineUnits);
            }

            var visual = new AircraftVisual();
            visual.Build(_definition.Id, _definition.Id is "bf109-f2" or "bf109-g6" or "bf109-k4"
                ? new Color(0.42f, 0.44f, 0.42f)
                : new Color(0.20f, 0.27f, 0.17f));
            visual.SetHumidityOverride(_humidityOverride);
            visual.SetContrailsEnabled(!_noContrails);
            AddChild(visual);
            var smoke = new DamageSmoke();
            visual.GetSmokeAnchor().AddChild(smoke);
            smoke.Build();
            visual.GlobalTransform = SimBridge.ToGodot(
                state.Orientation, state.Position, _renderOrigin);
            visual.UpdateFrom(sim, 0.0);

            _wingmen.Add(new Wingman
            {
                Sim = sim,
                Target = target,
                Visual = visual,
                Smoke = smoke,
                Globe = flight,
                SlotIndex = i,
                Side = side,
            });
        }

        WireAllAircraftTargets();
    }

    private static bool ContainsTarget(AircraftSimulator sim, DamageTarget target)
    {
        IReadOnlyList<DamageTarget> targets = sim.Weapons.Targets;
        for (int i = 0; i < targets.Count; i++)
        {
            if (ReferenceEquals(targets[i], target))
            {
                return true;
            }
        }

        return false;
    }

    private static void EnsureTarget(AircraftSimulator sim, DamageTarget target)
    {
        if (!ContainsTarget(sim, target))
        {
            sim.AddTarget(target);
        }
    }

    /// <summary>
    /// Registers every other aircraft's <see cref="DamageTarget"/> on every aircraft's
    /// <see cref="WeaponSystem"/> so bullets, cannon shells, and bomb blast never discriminate
    /// between friend and foe (spec 0071). Skips self and avoids duplicate registrations.
    /// </summary>
    private void WireAllAircraftTargets()
    {
        bool linkBombersToPlayer = !_milanRoute;
        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy e = _enemies[i];
            EnsureTarget(_sim, e.Target);
            EnsureTarget(e.Sim, _playerTarget);
            for (int j = 0; j < _enemies.Count; j++)
            {
                if (i != j)
                {
                    EnsureTarget(e.Sim, _enemies[j].Target);
                }
            }
            for (int b = 0; b < _bombers.Count; b++)
            {
                EnsureTarget(e.Sim, _bombers[b].Target);
            }
            for (int w = 0; w < _wingmen.Count; w++)
            {
                EnsureTarget(e.Sim, _wingmen[w].Target);
            }
        }

        for (int b = 0; b < _bombers.Count; b++)
        {
            Bomber bomber = _bombers[b];
            if (linkBombersToPlayer)
            {
                EnsureTarget(_sim, bomber.Target);
                EnsureTarget(bomber.Sim, _playerTarget);
            }
            for (int j = 0; j < _bombers.Count; j++)
            {
                if (b != j)
                {
                    EnsureTarget(bomber.Sim, _bombers[j].Target);
                }
            }
            for (int e = 0; e < _enemies.Count; e++)
            {
                EnsureTarget(bomber.Sim, _enemies[e].Target);
            }
            for (int w = 0; w < _wingmen.Count; w++)
            {
                EnsureTarget(bomber.Sim, _wingmen[w].Target);
            }
        }

        for (int w = 0; w < _wingmen.Count; w++)
        {
            Wingman wingman = _wingmen[w];
            EnsureTarget(_sim, wingman.Target);
            EnsureTarget(wingman.Sim, _playerTarget);
            for (int j = 0; j < _wingmen.Count; j++)
            {
                if (w != j)
                {
                    EnsureTarget(wingman.Sim, _wingmen[j].Target);
                }
            }
            for (int e = 0; e < _enemies.Count; e++)
            {
                EnsureTarget(wingman.Sim, _enemies[e].Target);
            }
            for (int b = 0; b < _bombers.Count; b++)
            {
                EnsureTarget(wingman.Sim, _bombers[b].Target);
            }
        }
        WireLivingWorldAirDamageTargets();
    }

    private void PublishAllWingmanTargets()
    {
        for (int i = 0; i < _wingmen.Count; i++)
        {
            Wingman wingman = _wingmen[i];
            PublishCombatTarget(wingman.Target, wingman.Sim.State, wingman.Globe);
        }
    }

    private static void SyncWingmanDamageInputs(Wingman wingman)
    {
        wingman.Sim.Damage.SetComponents(
            wingman.Target.EngineDamage,
            wingman.Target.ControlDamage,
            wingman.Target.FuelDamage);
        wingman.Sim.Damage.SetEngineComponents(wingman.Target.EngineDamageByEngine);
    }

    private static void FinishWingmanStep(Wingman wingman, double healthBeforeStep)
    {
        SyncTargetHealthAfterStep(wingman.Sim, wingman.Target, healthBeforeStep);
        PublishCombatTarget(wingman.Target, wingman.Sim.State, wingman.Globe);
        if (wingman.Sim.Destroyed)
        {
            wingman.Down = true;
        }
    }

    private static bool IsPointInFriendlyCone(
        Vec3 shooterPos, Vec3 shooterForward, Vec3 friendPos)
    {
        Vec3 delta = friendPos - shooterPos;
        double distSq = delta.LengthSquared;
        if (distSq <= 0.25 || distSq >= 160_000.0)
        {
            return false;
        }

        double fwdProj = delta.Dot(shooterForward);
        if (fwdProj <= 0.5 || fwdProj >= 400.0)
        {
            return false;
        }

        double perpSq = distSq - fwdProj * fwdProj;
        double maxPerpSq = DeterministicMath.Max(100.0, fwdProj * fwdProj * 0.0064);
        return perpSq <= maxPerpSq;
    }

    private bool HasFriendlyInLineOfFire(Enemy shooter)
    {
        Vec3 pos = shooter.Sim.State.Position;
        Vec3 fwd = shooter.Sim.State.Orientation.Rotate(Vec3.UnitX);
        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy other = _enemies[i];
            if (ReferenceEquals(other, shooter) || other.Down || other.Sim.Destroyed)
            {
                continue;
            }

            if (IsPointInFriendlyCone(pos, fwd, other.Sim.State.Position))
            {
                return true;
            }
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber bomber = _bombers[i];
            if (bomber.Down || bomber.Sim.Destroyed)
            {
                continue;
            }

            if (IsPointInFriendlyCone(pos, fwd, bomber.Sim.State.Position))
            {
                return true;
            }
        }

        return false;
    }

    private bool HasFriendlyInLineOfFire(Wingman shooter)
    {
        Vec3 pos = shooter.Sim.State.Position;
        Vec3 fwd = shooter.Sim.State.Orientation.Rotate(Vec3.UnitX);
        if (!_sim.Destroyed && IsPointInFriendlyCone(pos, fwd, _sim.State.Position))
        {
            return true;
        }

        for (int i = 0; i < _wingmen.Count; i++)
        {
            Wingman other = _wingmen[i];
            if (ReferenceEquals(other, shooter) || other.Down || other.Sim.Destroyed)
            {
                continue;
            }

            if (IsPointInFriendlyCone(pos, fwd, other.Sim.State.Position))
            {
                return true;
            }
        }

        return false;
    }

    private bool TryFindVisibleEnemy(
        Wingman wingman, WeatherCloudLineOfSight sight, out AircraftState state, out Vec3 ecef)
    {
        AircraftState? best = null;
        ecef = default;
        double bestDistance = double.MaxValue;
        foreach (Enemy enemy in _enemies)
        {
            if (!enemy.Down)
                Consider(enemy.Sim.State, enemy.Target, ref ecef);
        }

        foreach (Bomber bomber in _bombers)
        {
            if (!bomber.Down)
                Consider(bomber.Sim.State, bomber.Target, ref ecef);
        }

        state = best!;
        return best is not null;

        void Consider(AircraftState candidate, DamageTarget target, ref Vec3 bestEcef)
        {
            Vec3 own = wingman.Sim.State.Position;
            double distance = wingman.Globe is { } flight
                ? (target.Position - flight.PositionEcef).Length
                : (candidate.Position - own).Length;
            if (distance < bestDistance && sight.IsClear(
                    own, wingman.Globe?.GridDirectionTo(target.Position) ?? candidate.Position - own))
            {
                (bestDistance, best, bestEcef) = (distance, candidate, target.Position);
            }
        }
    }

    private GlobeFlight? CreateCombatFlight(AircraftState state, AircraftDefinition definition) =>
        _globe ? new GlobeFlight(_heightmap.Meta.Origin, _ground, state, definition, airborne: true,
            radialGravity: HasUserFlag("--globe-radial-gravity"),
            diagnostics: _globeCombatDiagnostics) : null;

    private static void PublishCombatTarget(DamageTarget target, AircraftState state, GlobeFlight? flight)
    {
        if (flight is not null)
            flight.PublishTarget(target);
        else
        {
            target.Position = state.Position;
            target.Orientation = state.Orientation;
        }
    }

    private static void SyncTargetHealthAfterStep(
        AircraftSimulator sim, DamageTarget target, double healthBeforeStep)
    {
        double simDamage = DeterministicMath.Max(0.0, healthBeforeStep - sim.Health);
        target.Health = DeterministicMath.Clamp(
            target.Health - simDamage - sim.Damage.StructuralBurnPerSecond * PhysicsDt,
            0.0, target.MaxHealth);
        sim.Health = target.Health;
    }

    private Vec3 CombatGridPosition(Vec3 position) => _renderOrigin.Globe is { } globe
        ? globe.GridAt(GlobeGeodesy.FromEcef(position)) : position;

    private Vector3 CombatRenderPosition(Vec3 position) =>
        _renderOrigin.Globe?.EcefPosition(position) ?? SimBridge.ToGodot(position, _renderOrigin);

    private void CreateEnemies(double playerEast, double playerNorth, double playerAltitude, bool playerAirborne = true)
    {
        foreach (Enemy existing in _enemies)
        {
            existing.Visual.QueueFree();
        }

        _enemies.Clear();
        _playerLearnedPilot = CreatePlayerLearnedPilot();
        _playerTarget = new DamageTarget
        {
            Position = _sim.State.Position,
            Radius = 6.0,
            MaxHealth = _definition.StructuralHealth,
            Health = _definition.StructuralHealth,
            Static = false,
            AirframeDamage = _sim.AirframeDamage,
            HitboxLayout = _sim.HitboxLayout,
            Stores = _sim.Stores,
        };
        if (_definition.EngineCount > 1)
        {
            _playerTarget.ConfigureEngines(_definition.EngineUnits);
        }

        if (_damageTest)
        {
            _playerTarget.Health = _definition.StructuralHealth * 0.25;
        }
        if (_demoDamage is { } demoDmg)
        {
            _playerTarget.Health = _definition.StructuralHealth * (1.0 - demoDmg.StructuralLoss);
            _playerTarget.EngineDamage = demoDmg.Engine;
            _playerTarget.FuelDamage = demoDmg.Fuel;
            _sim.Health = _playerTarget.Health;
            _sim.Damage.SetComponents(demoDmg.Engine, 0.0, demoDmg.Fuel);
            _sim.Damage.SetFire(demoDmg.Fire);
            _sim.Damage.Update(_sim.Health, _definition.StructuralHealth);
            // Seed representative ballistic hit points (starboard engine cowl, radiator wing root,
            // mid fuselage, and starboard wing) so hit decals sit at recorded ballistic impacts.
            _playerTarget.RecordHitPointBody(new Vec3(2.85, 0.42, -0.32));
            _playerTarget.RecordHitPointBody(new Vec3(2.40, 0.40, -0.18));
            _playerTarget.RecordHitPointBody(new Vec3(1.15, 1.35, -0.05));
            _playerTarget.RecordHitPointBody(new Vec3(1.35, 2.35, -0.10));
            _playerTarget.RecordHitPointBody(new Vec3(0.25, 0.42, -0.36));
            _playerTarget.RecordHitPointBody(new Vec3(-1.85, 0.34, -0.44));
        }

        bool closeSpawn = playerAirborne && (_duel || _huntStart);
        bool useScenarioHeading = _scriptedMission is not null || _hasScenarioOverride;
        double fwdE = useScenarioHeading ? Math.Sin(_resolvedStartHeadingRad) : 0.0;
        double fwdN = useScenarioHeading ? Math.Cos(_resolvedStartHeadingRad) : 1.0;
        double rightE = fwdN;
        double rightN = -fwdE;
        double baseAhead = _scriptedMission is not null
            ? (closeSpawn ? 900.0 : 1500.0)
            : (closeSpawn ? 400.0 : 1500.0);
        double enemyHeading = useScenarioHeading
            ? _resolvedStartHeadingRad + System.Math.PI
            : System.Math.PI;
        for (int i = 0; i < _banditCount; i++)
        {
            double lateral = (i - (_banditCount - 1) * 0.5) * 500.0;
            double ahead = baseAhead + i * 260.0;
            double east = playerEast + fwdE * ahead + rightE * lateral;
            double north = playerNorth + fwdN * ahead + rightN * lateral;
            double ground = _heightmap.HeightAt(east, north);
            double altitude = closeSpawn
                ? System.Math.Max(playerAltitude + (i - (_banditCount - 1) * 0.5) * 80.0, ground + 150.0)
                : System.Math.Max(playerAltitude + 300.0, ground + 400.0) + i * 80.0;
            double enemySpeed = _aiDefinition.VneIasMs > 0.0 && _aiDefinition.VneIasMs * 0.80 < 130.0
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _aiDefinition, altitude)
                : SinglePlayerMissionSettingsModel.ScaleAiSpeedForAltitude(130.0, altitude);

            AircraftState state = AircraftState.CreateAirborne(
                _aiDefinition, altitude, enemySpeed, enemyHeading, east, north);
            GlobeFlight? flight = CreateCombatFlight(state, _aiDefinition);
            var sim = new AircraftSimulator(
                _aiDefinition, state, flight ?? _ground,
                0x51A7C0DE12345678UL + (ulong)i * 0x9E3779B9UL, SimBridge.ObstaclesFor(_obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            sim.SetGearAndFlaps(0.0, 0.0);
            var target = new DamageTarget
            {
                Position = state.Position,
                Orientation = state.Orientation,
                Radius = 6.0,
                MaxHealth = _aiDefinition.StructuralHealth,
                Health = _aiDefinition.StructuralHealth,
                Static = false,
                AirframeDamage = sim.AirframeDamage,
                HitboxLayout = sim.HitboxLayout,
                Stores = sim.Stores,
            };
            if (_aiDefinition.EngineCount > 1)
            {
                target.ConfigureEngines(_aiDefinition.EngineUnits);
            }

            var visual = new AircraftVisual();
            visual.Build(_aiDefinition.Id, _aiDefinition.Id is "bf109-f2" or "bf109-g6" or "bf109-k4"
                ? new Color(0.42f, 0.44f, 0.42f)
                : new Color(0.20f, 0.27f, 0.17f));
            visual.SetHumidityOverride(_humidityOverride);
            visual.SetContrailsEnabled(!_noContrails);
            AddChild(visual);
            var smoke = new DamageSmoke();
            visual.GetSmokeAnchor().AddChild(smoke);
            smoke.Build();
            visual.GlobalTransform = SimBridge.ToGodot(
                state.Orientation, state.Position, _renderOrigin);
            visual.UpdateFrom(sim, 0.0);

            _sim.AddTarget(target);
            sim.AddTarget(_playerTarget);
            if (_damageTest)
            {
                target.Health = _aiDefinition.StructuralHealth * 0.25;
            }

            AiPilotPersonality personality = ResolveEnemyPersonality(i);
            AiPilotProfile aiProfile = AiPilotProfile.Create(personality, _aiSkillTier, _aiDefinition.Perception);
            PolicyNetwork? enemyPolicy = ResolveEnemyPolicy(personality);
            PilotPerception? perception = _aiSenses
                ? new PilotPerception(aiProfile.Perception, seed: 0x0036_0000UL + (ulong)i)
                : null;
            _enemies.Add(new Enemy
            {
                Sim = sim,
                Target = target,
                Visual = visual,
                Smoke = smoke,
                Globe = flight,
                // Fixed per-bandit seeds keep replays and restarts deterministic.
                Pilot = perception is not null
                    ? new PursuitPilot(perception)
                    : new PursuitPilot(),
                LearnedPilot = enemyPolicy is not null
                    ? new LearnedPilot(
                        enemyPolicy,
                        aiProfile,
                        perception,
                        noiseSeed: 0x0036_A100UL + (ulong)i,
                        tactical: _aiTactical ? new TacticalIntentLayer() : null)
                    : null,
            });
        }

        _playerDown = false;
        _allBanditsDownElapsedSeconds = -1.0;
        _downTimer = 0.0;
    }

    private AiPilotPersonality ResolveEnemyPersonality(int banditIndex) =>
        ParseAiPersonality(_aiPersonalityArg, banditIndex);

    private static AiPilotPersonality ParseAiPersonality(string arg, int banditIndex = 0) => arg switch
    {
        "turn" or "turnfighter" or "turn_fighter" => AiPilotPersonality.TurnFighter,
        "bnz" or "boomandzoom" or "boom_and_zoom" => AiPilotPersonality.BoomAndZoom,
        "survivor" or "survivalfirst" or "survival_first" => AiPilotPersonality.SurvivalFirst,
        "mixed" => (AiPilotPersonality)(banditIndex % 4),
        _ => AiPilotPersonality.Balanced,
    };

    private PolicyNetwork? ResolveEnemyPolicy(AiPilotPersonality personality) =>
        _learnedAi ? LoadPolicyForPersonality(personality) : null;

    private PolicyNetwork? LoadPolicyForPersonality(AiPilotPersonality personality)
    {
        if (!string.IsNullOrWhiteSpace(_learnedAiPolicyPath))
        {
            return LoadPolicyCached(_learnedAiPolicyPath);
        }

        if (_learnedAiPolicies.TryGetValue(personality, out PolicyNetwork? cached))
        {
            return cached;
        }

        string path = $"res://assets/ai/policies/{AiPilotProfile.DefaultPolicyFileName(personality)}";
        PolicyNetwork? loaded = LoadPolicyFromPath(path);
        if (loaded is not null)
        {
            _learnedAiPolicies[personality] = loaded;
            return loaded;
        }

        if (personality != AiPilotPersonality.Balanced)
        {
            return LoadPolicyCached();
        }

        return null;
    }

    private PolicyNetwork? LoadPolicyCached(string? explicitPath = null)
    {
        if (string.IsNullOrWhiteSpace(explicitPath) && _learnedAiPolicy is not null)
        {
            return _learnedAiPolicy;
        }

        string candidate = string.IsNullOrWhiteSpace(explicitPath)
            ? (string.IsNullOrWhiteSpace(_learnedAiPolicyPath)
                ? "res://assets/ai/policies/fighter_v1.ispn"
                : _learnedAiPolicyPath)
            : explicitPath;
        PolicyNetwork? loaded = LoadPolicyFromPath(candidate);
        if (string.IsNullOrWhiteSpace(explicitPath))
        {
            _learnedAiPolicy = loaded;
        }

        return loaded;
    }

    private LearnedPilot? CreatePlayerLearnedPilot()
    {
        if (!_playerLearnedAi)
        {
            return null;
        }

        AiPilotPersonality personality = ParseAiPersonality(_playerAiPersonalityArg);
        PolicyNetwork? net = LoadPolicyForPersonality(personality);
        if (net is null)
        {
            return null;
        }

        AiPilotProfile aiProfile = AiPilotProfile.Create(personality, _aiSkillTier, _definition.Perception);
        PilotPerception? perception = _aiSenses
            ? new PilotPerception(aiProfile.Perception, seed: 0x0036_B001UL)
            : null;
        return new LearnedPilot(
            net,
            aiProfile,
            perception,
            noiseSeed: 0x0036_C001UL,
            tactical: _aiTactical ? new TacticalIntentLayer() : null);
    }

    private Controls ComputePlayerLearnedAiControls(Controls fallback)
    {
        if (_playerLearnedPilot is null)
        {
            return fallback;
        }

        AircraftSimulator? nearest = null;
        Vec3 targetPos = default;
        double bestDistSq = double.MaxValue;
        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy e = _enemies[i];
            if (e.Down || e.Sim.Destroyed)
            {
                continue;
            }

            double dSq = (e.Sim.State.Position - _sim.State.Position).LengthSquared;
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                nearest = e.Sim;
                targetPos = e.Target.Position;
            }
        }

        if (nearest is null)
        {
            for (int i = 0; i < _bombers.Count; i++)
            {
                Bomber b = _bombers[i];
                if (b.Down || b.Sim.Destroyed)
                {
                    continue;
                }

                double dSq = (b.Sim.State.Position - _sim.State.Position).LengthSquared;
                if (dSq < bestDistSq)
                {
                    bestDistSq = dSq;
                    nearest = b.Sim;
                    targetPos = b.Target.Position;
                }
            }
        }

        if (nearest is null)
        {
            return _levelPilot.Compute(_sim.State, _sim.State.Position + _sim.State.Orientation.Rotate(Vec3.UnitX) * 5000.0, 0.85, PhysicsDt);
        }

        Vec3? localDisp = _globeFlight?.GridDirectionTo(targetPos);
        if (_playerLearnedPilot.Perception is not null)
        {
            Vec3? sunDir = ResolveEnemySunDirection();
            return _playerLearnedPilot.Compute(_sim, nearest.State, PhysicsDt, localDisp, sunDir, AiCloudSight());
        }

        return _playerLearnedPilot.Compute(_sim, nearest.State, PhysicsDt, localDisp);
    }

    private static PolicyNetwork? LoadPolicyFromPath(string candidate)
    {
        bool isGodotVirtual = candidate.StartsWith("res://", StringComparison.OrdinalIgnoreCase)
            || candidate.StartsWith("user://", StringComparison.OrdinalIgnoreCase);
        string globalPath = isGodotVirtual ? ProjectSettings.GlobalizePath(candidate) : candidate;

        try
        {
            PolicyNetwork net;
            string sourceLabel;
            if (!isGodotVirtual || System.IO.File.Exists(globalPath))
            {
                net = PolicyNetwork.Load(globalPath);
                sourceLabel = globalPath;
            }
            else if (FileAccess.FileExists(candidate))
            {
                byte[] bytes = FileAccess.GetFileAsBytes(candidate);
                if (bytes.Length == 0)
                {
                    throw new System.IO.IOException($"Empty policy resource '{candidate}'.");
                }

                net = PolicyNetwork.FromBytes(bytes);
                sourceLabel = candidate;
            }
            else
            {
                throw new System.IO.FileNotFoundException($"Policy file not found: '{candidate}'.", globalPath);
            }

            GD.Print($"[learned-ai] Loaded ISPN policy ({net.ObsDim}->{net.ActDim}) from {sourceLabel}");
            return net;
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[learned-ai] Failed to load policy from '{candidate}' ({ex.Message}); falling back to PursuitPilot.");
            return null;
        }
    }

    private int EnemiesDown()
    {
        int down = 0;
        foreach (Enemy enemy in _enemies)
        {
            if (enemy.Down)
            {
                down++;
            }
        }

        return down;
    }

    private void AddTargets(AircraftSimulator sim)
    {
        // Free any trucks from a previous reset before rebuilding the cluster.
        for (int i = 0; i < _strikeTrucks.Count; i++)
        {
            _strikeTrucks[i].Node.QueueFree();
        }

        _strikeTrucks.Clear();

        if (TryAddScriptedStrategicMissionTargets(sim))
        {
            return;
        }

        if (_scriptedMission is { StrikeTargets: > 0 }
            || (_hasScenarioOverride && _scenario.Id == SingleMissionScenarioId.Strike))
        {
            int count = _scriptedMission is { StrikeTargets: > 0 }
                ? _scriptedMission.StrikeTargets
                : 3;
            double fwdE = Math.Sin(_resolvedStartHeadingRad);
            double fwdN = Math.Cos(_resolvedStartHeadingRad);
            double rightE = fwdN;
            double rightN = -fwdE;
            double standOff = _scriptedMission is not null
                ? (_scriptedMission.AltitudeM > 0.5 ? 1400.0 : 4200.0)
                : 1400.0;
            float baseYaw = (float)(-_resolvedStartHeadingRad * 180.0 / Math.PI);
            for (int t = 0; t < count; t++)
            {
                double lateral = (t - (count - 1) * 0.5) * 9.0;
                double e = _resolvedStartEast + fwdE * standOff + rightE * lateral;
                double n = _resolvedStartNorth + fwdN * standOff + rightN * lateral;
                (e, n) = ClearSpot(e, n);
                double ground = _globe ? _ground.HeightAt(e, n) : _heightmap.HeightAt(e, n);
                Vec3 position = new(e, n, ground + 1.5);
                var target = new DamageTarget
                {
                    Position = _globeNavigation?.GridToEcef(position) ?? position,
                    Radius = 4.5,
                    MaxHealth = 100.0,
                    Health = 100.0,
                };
                sim.AddTarget(target);
                _missionTargets.Add(target);
                StrikeTruck truck = StrikeTruck.Build(target, new Vec3(e, n, ground), baseYaw + (t - 1) * 9.0f);
                AddChild(truck.Node);
                _strikeTrucks.Add(truck);
            }

            return;
        }

        // Three supply trucks parked together on open ground east of the airfield and
        // north of the runway clear zone (spec 0011 S5b goal 5). The tight cluster lets
        // a single well-placed pair of 500 lb bombs (15 m blast radius) destroy the dump.
        (double East, double North, float Yaw)[] positions =
        {
            (198.0, 400.0, -12.0f),
            (206.0, 403.0, 6.0f),
            (214.0, 399.0, 15.0f),
        };

        for (int t = 0; t < positions.Length; t++)
        {
            (double east, double north, float yaw) = positions[t];
            double e = 700.0 + east;
            double n = 6750.0 + north;
            (e, n) = ClearSpot(e, n);
            double ground = _globe ? _ground.HeightAt(e, n) : _heightmap.HeightAt(e, n);
            Vec3 position = new(e, n, ground + 1.5);
            var target = new DamageTarget
            {
                Position = _globeNavigation?.GridToEcef(position) ?? position,
                Radius = 4.5,
                MaxHealth = 100.0,
                Health = 100.0,
            };
            sim.AddTarget(target);
            if (_strikeStart)
            {
                _missionTargets.Add(target);
                // A visible truck at the target so the cluster reads at camera range
                // (spec 0011 S5b rework goal 2). The 1.5 m target height is the aim point.
                StrikeTruck truck = StrikeTruck.Build(target, new Vec3(e, n, ground), yaw);
                AddChild(truck.Node);
                _strikeTrucks.Add(truck);
            }
        }
    }


    private void UpdateStrikeTrucks()
    {
        for (int i = 0; i < _strikeTrucks.Count; i++)
        {
            StrikeTruck truck = _strikeTrucks[i];
            truck.Node.GlobalPosition = SimBridge.ToGodot(truck.Position, _renderOrigin);
            if (!truck.Wrecked && !truck.Target.Alive)
            {
                // The sim destroyed this truck: darken and tilt the wreck and light the
                // fire/smoke so the aftermath shows burning vehicles (goal 3).
                truck.Wrecked = true;
                truck.Body.AlbedoColor = new Color(0.10f, 0.10f, 0.09f);
                truck.Canvas.AlbedoColor = new Color(0.07f, 0.07f, 0.06f);
                truck.Node.Rotation = new Vector3(0.06f, truck.Yaw, 0.13f);
                if (truck.Smoke is not null)
                {
                    truck.Smoke.Visible = true;
                    truck.Smoke.Update(1.0, 1.0);
                }

                if (truck.Fire is not null)
                {
                    truck.Fire.Visible = true;
                }
            }

            if (truck.Wrecked && truck.Fire is not null)
            {
                // Cheap flicker so the flame is not a static disc (visual only).
                float pulse = 0.85f + 0.22f * Mathf.Sin((float)_tick * 0.19f + i * 1.7f);
                truck.Fire.Scale = Vector3.One * pulse;
            }
        }
    }

    private static readonly (double East, double North)[] ClearOffsets =
    {
        (0.0, 0.0), (20.0, 0.0), (-20.0, 0.0), (0.0, 20.0), (0.0, -20.0),
        (20.0, 20.0), (-20.0, -20.0), (20.0, -20.0), (-20.0, 20.0),
        (40.0, 0.0), (-40.0, 0.0), (0.0, 40.0), (0.0, -40.0),
    };

    /// <summary>
    /// Returns the first offset position that is not inside a structure (spec 0011 S5b
    /// goal 5: targets sit on open ground). With no obstacle field (tests, headless)
    /// the first offset is always clear, so the layout is unchanged.
    /// </summary>
    private (double East, double North) ClearSpot(double east, double north)
    {
        for (int i = 0; i < ClearOffsets.Length; i++)
        {
            double e = east + ClearOffsets[i].East;
            double n = north + ClearOffsets[i].North;
            if (!_obstacles.Intersects(new Vec3(e, n, 0.0)))
            {
                return (e, n);
            }
        }

        return (east, north);
    }

}
