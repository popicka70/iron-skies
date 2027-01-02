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
    public override void _PhysicsProcess(double delta)
    {
        if (_quitAfterInit)
        {
            return;
        }

        long allocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
        if (_headlessFastForward)
        {
            int burst = _destructionTest ? (_destructionTestDetonated ? 1 : 32) : (_bridgeDamTest || _visibilityTest) ? 1 : 64;
            for (int i = 0; i < burst && !_quitAfterInit; i++)
            {
                StepPhysicsTick(PhysicsDt, updateVisuals: i == burst - 1);
            }

            if (_allocProbeRecording)
            {
                _allocProbeFramePhysicsAllBytes += GC.GetAllocatedBytesForCurrentThread() - allocStart;
            }
            return;
        }

        StepPhysicsTick(delta, updateVisuals: true);
        if (_allocProbeRecording)
        {
            _allocProbeFramePhysicsAllBytes += GC.GetAllocatedBytesForCurrentThread() - allocStart;
        }
    }

    private void StepPhysicsTick(double delta, bool updateVisuals)
    {
        if (_quitAfterInit)
        {
            return;
        }

        if (_mapEditor is { IsEditing: true })
        {
            StepMapEditor(delta);
            return;
        }

        if (_formationTest)
        {
            _formationFrameMsTotal += delta * 1000.0;
            _formationFrameCount++;
        }

        HotasInput.Update();

        if (_replaying)
        {
            if (FlightInput.Pressed(FlightAction.Reset)
                || HotasInput.JustPressed(HotasButton.Reset))
            {
                ResetFlight();
            }
        }
        else
        {
            ReadControls();
        }

        if (_strikeTest)
        {
            RunStrikeTest();
        }

        if (_gunnerTest)
        {
            RunGunnerTest();
        }

        if (_destructionTest)
        {
            RunDestructionTestControls();
        }

        if (_bridgeDamTest && !_bridgeDamTestDone && _tick >= 10)
        {
            RunBridgeDamTest();
            return;
        }

        if (_railBedCheck && !_quitAfterInit && _tick >= 4)
        {
            RunRailBedCheck();
            return;
        }

        if (_visibilityTest && !_visibilityTestDone && _tick >= 4)
        {
            RunVisibilityTest();
            return;
        }

        Controls playerControls = BuildPlayerControlsForTick(delta);
        UpdateObstaclePrewarmAndWeather();

        // The takeoff golden is a fixed input trace, not a frame-time test.
        // Godot normally calls _PhysicsProcess once per fixed tick, but feeding the
        // variable callback delta through an accumulator also permits stale controls
        // when it catches up more than one step. Keep the test at exactly one step.
        bool forceSingleStep = _headlessFastForward || _takeoffTest || _strikeTest || _gunnerTest || _destructionTest;
        _stepClock.BeginFrame(delta, PhysicsDt, forceSingleStep);

        long splitStart = (_pacing is not null || _perfBox) ? Stopwatch.GetTimestamp() : 0;
        if (_perfBox)
        {
            _perfBoxSimStart = splitStart;
        }

        if (!StepSimulationSubsteps(delta, ref playerControls, out int steps, out long aiTicks))
        {
            return;
        }

        long simEnd = _pacing is not null ? Stopwatch.GetTimestamp() : 0;
        if (_perfBox)
        {
            // Accumulate the fixed-step cost for the per-second [perf-box] line. The
            // stopwatch is only read in the measurement scene, so the normal path is
            // untouched (no extra timestamp calls).
            double simMs = (Stopwatch.GetTimestamp() - _perfBoxSimStart) * 1000.0 / Stopwatch.Frequency;
            _perfBoxSimSumMs += simMs;
            _perfBoxSimSteps += steps;
        }

        if (_globe)
        {
            UpdateRenderOrigin();
        }

        _lastPlayerControls = playerControls;
        if (steps > 0)
        {
            RecordRenderPoseTickEnd();
        }

        foreach (Enemy enemy in _enemies)
        {
            if (enemy.Sim.Destroyed)
            {
                enemy.Down = true;
            }
        }

        foreach (Bomber bomber in _bombers)
        {
            if (bomber.Sim.Destroyed)
            {
                bomber.Down = true;
            }
        }

        if (_sim.Crashed && !_structureCrashLogged)
        {
            _structureCrashLogged = true;
            double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
            string cause = AircraftSimulator.CrashCauseLabel(_sim.CrashCause);
            GD.Print($"[crash] {cause} impact east={_sim.State.Position.X:F1} "
                     + $"north={_sim.State.Position.Y:F1} "
                     + $"altitude={_sim.State.Position.Z:F1} "
                     + $"agl={_sim.State.Position.Z - ground:F1} "
                     + $"speed={_sim.Telemetry.SpeedMs:F1}");
        }

        if (_headlessFastForward && updateVisuals)
        {
            SyncVisualsAndCameraForFrame(delta);
        }

        if (_pacing is not null)
        {
            long visEnd = Stopwatch.GetTimestamp();
            long simTicks = System.Math.Max(0L, (simEnd - splitStart) - aiTicks);
            long visTicks = (_headlessFastForward && updateVisuals) ? visEnd - simEnd : 0L;
            _pacing.AddPhysicsSplit(simTicks, aiTicks, visTicks);
        }
        EvaluatePostTickTestsAndRecovery(delta);
    }

    private Controls BuildPlayerControlsForTick(double delta)
    {
        var playerControls = new Controls(
            Elevator: _elevator,
            Aileron: _aileron,
            Rudder: _rudder,
            Throttle: _throttle,
            Brake: _brake,
            BrakeLeft: _brakeLeft,
            BrakeRight: _brakeRight,
            Radiator: _radiator,
            Mixture: HotasInput.IsAxisAvailable(HotasAxis.Mixture)
                ? HotasInput.GetAxis(HotasAxis.Mixture) : _mixture,
            Flaps: _flapTarget,
            GearDown: _gearTarget,
            TrimElevator: _trimElevator,
            TrimAileron: _trimAileron,
            TrimRudder: _trimRudder,
            Fire: _fire,
            Extinguish: FlightInput.Pressed(FlightAction.Extinguish)
                || HotasInput.Pressed(HotasButton.Extinguish),
            Release: _release,
            Jettison: _jettison,
            FireRockets: _fireRockets,
            FireMask: _fireMask,
            BlipSwitch: FlightInput.Pressed(FlightAction.BlipSwitch)
                || HotasInput.Pressed(HotasButton.BlipSwitch));

        if (_structuresTest)
        {
            // Level cruise controls only keep the engine, fuel and derived
            // telemetry alive; the kinematic path below replaces the integrated
            // state every step, so the autopilot cannot change the altitude.
            playerControls = new Controls(
                Throttle: 1.0,
                GearDown: 0.0,
                Flaps: 0.0,
                Radiator: 0.5,
                Mixture: 0.9);
        }

        if (_demoControls is { } demoControls && !_structuresTest)
        {
            playerControls = demoControls with { Fire = _autoFire || demoControls.Fire };
        }
        else if (_autopilot && !_structuresTest)
        {
            // Hold the spawn heading and the altitude at the first autopilot tick with
            // the gentle bomber autopilot, so screenshots see a level aircraft.
            if (_autopilotAltitude <= 0.0)
            {
                _autopilotAltitude = _sim.State.Position.Z;
            }

            Vec3 ahead;
            AircraftState autopilotState = _sim.State;
            if (_globeFlight is { } globe)
            {
                globe.CopyNavigationState(_sim.State, _globePlayerNavigationState);
                // BomberPilot's simple heading hold takes a local Cartesian target.
                // Preserve the original spawn course, expressed in true bearings.
                double course = _autopilotTrueHeading;
                var (sin, cos) = GlobeGeodesy.SinCos(course);
                _globePlayerNavigationState.Position = new(0, 0, globe.PositionMsl.Height);
                ahead = new Vec3(50_000 * sin, 50_000 * cos, _autopilotAltitude);
                autopilotState = _globePlayerNavigationState;
            }
            else
            {
                double autopilotHeading = _hasScenarioOverride ? _resolvedStartHeadingRad : _spawnHeadingRad;
                ahead = new Vec3(
                    _sim.State.Position.X + 50_000.0 * System.Math.Sin(autopilotHeading),
                    _sim.State.Position.Y + 50_000.0 * System.Math.Cos(autopilotHeading),
                    _autopilotAltitude);
            }
            bool approachAutopilot = _hasScenarioOverride && _scenario.UseApproachGeometry;
            if (approachAutopilot)
            {
                Vec3 fwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
                Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
                Vec3 omega = _sim.State.AngularVelocityBody;
                double bank = System.Math.Asin(System.Math.Clamp(-right.Z, -1.0, 1.0));
                double pitch = System.Math.Asin(System.Math.Clamp(fwd.Z, -1.0, 1.0));
                double runFwdE = System.Math.Sin(_resolvedStartHeadingRad);
                double runFwdN = System.Math.Cos(_resolvedStartHeadingRad);
                double de = _sim.State.Position.X - _resolvedStartEast;
                double dn = _sim.State.Position.Y - _resolvedStartNorth;
                double along = de * runFwdE + dn * runFwdN;
                double crossTrack = de * runFwdN - dn * runFwdE;
                double desiredHeading = _resolvedStartHeadingRad - System.Math.Clamp(crossTrack * 0.0025, -0.18, 0.18);
                double hdgErr = desiredHeading - System.Math.Atan2(fwd.X, fwd.Y);
                while (hdgErr > System.Math.PI) hdgErr -= 2.0 * System.Math.PI;
                while (hdgErr < -System.Math.PI) hdgErr += 2.0 * System.Math.PI;
                double glideslopeSlope = SingleMissionScenarioModel.ApproachAltitudeAglMeters
                    / SingleMissionScenarioModel.ApproachDistanceMeters;
                double targetAlt = _autopilotAltitude - System.Math.Max(0.0, along) * glideslopeSlope;
                double altErr = targetAlt - _sim.State.Position.Z;
                double targetPitchRad = System.Math.Clamp(-0.045 + altErr * 0.0025, -0.12, 0.06);
                double targetBankRad = System.Math.Clamp(hdgErr * 1.8, -0.18, 0.18);
                playerControls = playerControls with
                {
                    Elevator = System.Math.Clamp((targetPitchRad - pitch) * 3.5 - omega.Y * 0.9, -1.0, 1.0),
                    Aileron = System.Math.Clamp((targetBankRad - bank) * 5.0 - omega.X * 0.9, -1.0, 1.0),
                    Rudder = System.Math.Clamp(hdgErr * 3.0 - omega.Z * 0.6, -1.0, 1.0),
                    Throttle = System.Math.Clamp(_throttle + (50.0 - _sim.Telemetry.SpeedMs) * 0.03, 0.20, 0.75),
                    GearDown = _gearTarget,
                    Flaps = _flapTarget,
                    Fire = false,
                };
            }
            else if (_autopilotBankDeg != 0.0 && !_hasScenarioOverride)
            {
                Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
                Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
                Vec3 omega = _sim.State.AngularVelocityBody;
                double bank = System.Math.Atan2(-right.Z, up.Z);
                double alt = _globeFlight is { } altGlobe ? altGlobe.PositionMsl.Height : _sim.State.Position.Z;
                double bankScale = alt < 220.0 ? System.Math.Clamp((alt - 100.0) / 120.0, 0.0, 1.0) : 1.0;
                double targetBankRad = _autopilotBankDeg * (System.Math.PI / 180.0) * bankScale;
                double desiredVz = System.Math.Clamp((_autopilotAltitude - alt) * 0.25, -18.0, 18.0);
                double baseTurnPull = 0.22 * System.Math.Abs(System.Math.Sin(bank));
                playerControls = playerControls with
                {
                    Elevator = System.Math.Clamp(
                        baseTurnPull + (desiredVz - _sim.State.VelocityEnu.Z) * 0.045 - omega.Y * 0.35,
                        -0.45, 0.70),
                    Aileron = System.Math.Clamp((targetBankRad - bank) * 2.2 - omega.X * 0.45, -1.0, 1.0),
                    Rudder = System.Math.Clamp(-omega.Z * 0.35, -0.3, 0.3),
                    Throttle = 0.92,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = false,
                };
            }
            else
            {
                Controls level = _levelPilot.Compute(autopilotState, ahead, _throttle, PhysicsDt);
                playerControls = playerControls with
                {
                    Elevator = level.Elevator,
                    Aileron = level.Aileron,
                    Rudder = level.Rudder,
                    Throttle = level.Throttle,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = false,
                };
            }
        }

        if (_demoAudioSequence is { } audioSeq && !_structuresTest)
        {
            playerControls = ApplyDemoAudioSequenceControls(audioSeq, playerControls, delta);
        }

        if (!_cockpitImpulseSuppressed
            && _demoCockpitImpulseMode == CockpitCameraImpulseDemoMode.Recoil
            && _tick >= 120)
        {
            playerControls = playerControls with { Fire = true };
        }

        if (_scriptedFireBurstTicks is { } burst
            && _tick >= burst.StartTick && _tick <= burst.EndTick)
        {
            playerControls = playerControls with { Fire = true };
        }

        return playerControls;
    }

    private void UpdateObstaclePrewarmAndWeather()
    {
        QueueObstaclePrewarmsForTick();

        // Weather (spec 0012 step 7): sample the preset wind/turbulence at each
        // aircraft's height above the terrain once per frame (the field varies over
        // minutes, so per-frame is ample) and feed the air-relative airflow. Calm (the
        // default) leaves wind and turbulence at zero, so the pre-spec path is
        // byte-identical. In --globe mode, weather is sampled per tick inside the step
        // loop in each aircraft's local-level tangent frame (GlobeFlight.Axes).
        if (!_globe)
        {
            foreach (Enemy enemy in _enemies)
            {
                ApplyWeather(enemy.Sim);
            }

            foreach (Bomber bomber in _bombers)
            {
                ApplyWeather(bomber.Sim);
            }

            foreach (Wingman wingman in _wingmen)
            {
                ApplyWeather(wingman.Sim);
            }

            ApplyLivingWorldAirWeatherFlat();
        }
    }

    private void QueueObstaclePrewarmsForTick()
    {
        if (_obstacles is StructureObstacleField obstacleField)
        {
            obstacleField.DrainPrewarmed();
            foreach (Enemy enemy in _enemies)
            {
                if (!enemy.Down && !enemy.Sim.Destroyed)
                {
                    QueueAircraftObstaclePrewarm(obstacleField, enemy.Sim, enemy.Globe, 2500.0, leadSeconds: 2.5,
                        firingLead: enemy.Sim.Weapons.TotalAmmo > 0 && (_sim.State.Position - enemy.Sim.State.Position).LengthSquared <= 1500.0 * 1500.0);
                }
            }
            foreach (Bomber bomber in _bombers)
            {
                if (!bomber.Down && !bomber.Sim.Destroyed)
                {
                    QueueAircraftObstaclePrewarm(obstacleField, bomber.Sim, bomber.Globe, 2500.0, leadSeconds: 2.5,
                        firingLead: false);
                }
            }
            foreach (Wingman wingman in _wingmen)
            {
                if (!wingman.Sim.Destroyed)
                {
                    QueueAircraftObstaclePrewarm(obstacleField, wingman.Sim, wingman.Globe, 2500.0, leadSeconds: 2.5,
                        firingLead: false);
                }
            }
            QueueFallingStoresObstaclePrewarm(obstacleField, _sim, _globeFlight);
            QueueLivingWorldAirObstaclePrewarm(obstacleField);
            // The player comes last: a full cache drops the cells that were asked for first.
            QueueAircraftObstaclePrewarm(obstacleField, _sim, _globeFlight, 3000.0, leadSeconds: 2.5,
                firingLead: _fire || _lastPlayerControls.Fire);
        }
        else if (_obstacles is FrameProjectedObstacleField projectedField)
        {
            projectedField.DrainPrewarmed();
            Vec3 origin = _globeFlight is not null ? Vec3.Zero : _sim.State.Position;
            projectedField.QueuePrewarm(origin, 3000.0);
            if (_sim.State.VelocityEnu.LengthSquared > 1.0)
            {
                projectedField.QueuePrewarm(origin + _sim.State.VelocityEnu * 2.5, 3000.0);
            }
            if ((_fire || _lastPlayerControls.Fire))
            {
                Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
                projectedField.QueuePrewarm(origin + forward * 1200.0, 2000.0);
            }
        }
    }

    // An aircraft this far above the roofs reaches them in two seconds or more, even in a dive.
    private const double PrewarmDescentM = 500.0;

    private static void QueueAircraftObstaclePrewarm(
        StructureObstacleField obstacleField,
        AircraftSimulator sim,
        GlobeFlight? globeFlight,
        double radiusMeters,
        double leadSeconds,
        bool firingLead)
    {
        if (globeFlight is not null)
        {
            if (!globeFlight.TryIntegrationLocalToObstacleSpace(Vec3.Zero, out Vec3 obsPos, out double scale))
            {
                return;
            }
            double baseRadius = scale > 1.0 ? Math.Min(radiusMeters * scale, 5000.0) : radiusMeters;
            obstacleField.QueuePrewarm(obsPos.X, obsPos.Y, baseRadius, obsPos.Z - PrewarmDescentM);
            if (leadSeconds > 0.0
                && sim.State.VelocityEnu.LengthSquared > 1.0
                && globeFlight.TryIntegrationLocalToObstacleSpace(
                    sim.State.VelocityEnu * leadSeconds, out Vec3 leadObs, out double leadScale))
            {
                double leadRadius = leadScale > 1.0 ? Math.Min(radiusMeters * leadScale, 5000.0) : radiusMeters;
                obstacleField.QueuePrewarm(leadObs.X, leadObs.Y, leadRadius, leadObs.Z - PrewarmDescentM);
            }
            if (firingLead)
            {
                Vec3 muzzleLead = sim.State.Orientation.Rotate(Vec3.UnitX) * 1200.0;
                if (globeFlight.TryIntegrationLocalToObstacleSpace(muzzleLead, out Vec3 gunObs, out double gunScale))
                {
                    double gunRadius = gunScale > 1.0 ? Math.Min(2000.0 * gunScale, 5000.0) : 2000.0;
                    obstacleField.QueuePrewarm(gunObs.X, gunObs.Y, gunRadius);
                }
            }
            return;
        }

        obstacleField.QueuePrewarm(sim.State.Position.X, sim.State.Position.Y, radiusMeters, sim.State.Position.Z - PrewarmDescentM);
        if (leadSeconds > 0.0 && sim.State.VelocityEnu.LengthSquared > 1.0)
        {
            Vec3 leadPos = sim.State.Position + sim.State.VelocityEnu * leadSeconds;
            obstacleField.QueuePrewarm(leadPos.X, leadPos.Y, radiusMeters, leadPos.Z - PrewarmDescentM);
        }
        if (firingLead)
        {
            Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 gunPos = sim.State.Position + forward * 1200.0;
            obstacleField.QueuePrewarm(gunPos.X, gunPos.Y, 2000.0);
        }
    }

    private static void QueueFallingStoresObstaclePrewarm(
        StructureObstacleField obstacleField,
        AircraftSimulator sim,
        GlobeFlight? globeFlight)
    {
        if (sim.Stores is not { FallingCount: > 0 } stores)
        {
            return;
        }

        int count = stores.FallingCount;
        for (int i = 0; i < count; i++)
        {
            Vec3 pos = stores.FallingPositionAt(i);
            Vec3 vel = stores.FallingVelocityAt(i);
            Vec3 leadPos = pos + vel * 3.0;
            if (globeFlight is not null)
            {
                if (GlobeObstacleMapping.TryEcefToObstacleSpace(
                    leadPos, globeFlight.Origin.Easting, globeFlight.Origin.Northing,
                    globeFlight.Datum, out Vec3 obsPos, out double scale))
                {
                    double radius = scale > 1.0 ? Math.Min(2000.0 * scale, 5000.0) : 2000.0;
                    obstacleField.QueuePrewarm(obsPos.X, obsPos.Y, radius);
                }
            }
            else
            {
                obstacleField.QueuePrewarm(leadPos.X, leadPos.Y, 2000.0);
            }
        }
    }

    private bool StepSimulationSubsteps(double delta, ref Controls playerControls, out int steps, out long aiTicks)
    {
        steps = 0;
        aiTicks = 0;
        BeginRenderPoseTick();
        Controls pilotControls = playerControls;
        Span<ActiveDamFlood> activeFloods = stackalloc ActiveDamFlood[8];
        while (steps < 8 && _stepClock.TryTakeStep(PhysicsDt))
        {
            if (_sessionDestructionState is not null)
            {
                if (_sessionDamageResolver is not null)
                {
                    _sessionDamageResolver.CurrentTick = (uint)_tick;
                }
                _sessionDestructionState.StepFire((uint)_tick);
                _sessionDestructionState.StepSegmentedAndFloods(PhysicsDt, (uint)_tick);
                if (_sessionDamageResolver is not null && _damHydrologyRenderer is not null
                    && (_tick % 24) == 0 && _sessionDestructionState.SegmentedEntryCount > 0)
                {
                    _sessionDestructionState.CopyActiveDamFloods(activeFloods, out int floodCount);
                    if (floodCount > 0)
                    {
                        _sessionDamageResolver.StepDamFloodDestruction(
                            activeFloods[..floodCount], _damHydrologyRenderer.LookupFloodChannel,
                            dtSeconds: 0.1, (uint)_tick);
                    }
                }
            }

            if (_structuresTest)
            {
                AdvanceStructuresTest(PhysicsDt);
                _tick++;
                steps++;
                continue;
            }

            if (_replaying && _replayData is not null)
            {
                if (!StepReplaySubstep(ref playerControls))
                {
                    break;
                }
                _tick++;
                steps++;
                continue;
            }

            if (_takeoffPilot is not null)
            {
                playerControls = _takeoffPilot.Compute(
                    _sim.State, _sim.Telemetry, PhysicsDt);
            }
            else
            {
                playerControls = ApplyFlightAssist(pilotControls, IsCrewStationAwayFromPilotSeat());
            }

            // Every step also in flat flights, so that a recording meets the same air again.
            ApplyWeather(_sim, _globeFlight);

            if (_recordPath is not null && _recordInitial is not null)
            {
                _recordFrames.Add(playerControls);
                if (_recordGlobe is not null)
                    _recordGlobeInputs.Add(new(
                        _sim.WindVelocityEnu, _sim.TurbulenceIntensity, _sim.Icing, _sim.Runway));
                else if (_sim.EngineCount > 1)
                {
                    var engineFrame = new EngineControlFrame[_sim.EngineCount];
                    for (int e = 0; e < engineFrame.Length; e++)
                    {
                        engineFrame[e] = new EngineControlFrame(
                            playerControls.Throttle,
                            playerControls.Mixture,
                            _sim.EngineFeatheredAt(e),
                            _sim.EngineFailedAt(e));
                    }

                    _recordEngineFrames.Add(engineFrame);
                }
            }

            long aiAllocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
            if (_pacing is not null)
            {
                long aiStart = Stopwatch.GetTimestamp();
                StepAiUnitsFixedTick();
                aiTicks += Stopwatch.GetTimestamp() - aiStart;
            }
            else
            {
                StepAiUnitsFixedTick();
            }
            if (_allocProbeRecording)
            {
                _allocProbeFramePhysicsCombatBytes += GC.GetAllocatedBytesForCurrentThread() - aiAllocStart;
            }

            _sim.Damage.SetComponents(
                _playerTarget.EngineDamage,
                _playerTarget.ControlDamage,
                _playerTarget.FuelDamage);
            _sim.Damage.SetEngineComponents(_playerTarget.EngineDamageByEngine);
            _takeoffObstacles?.Reset();
            if (_scriptedReleaseTicks.Length > 0)
            {
                bool triggerRelease = false;
                for (int r = 0; r < _scriptedReleaseTicks.Length; r++)
                {
                    int releaseTick = _scriptedReleaseTicks[r];
                    if (_tick >= releaseTick && _tick < releaseTick + 2)
                    {
                        triggerRelease = true;
                        break;
                    }
                }
                _release = triggerRelease;
                playerControls = playerControls with { Release = triggerRelease };
            }
            // Store HUD remaining: apply the release/jettison edges once per press so the
            // per-kind counts stay in step with the StoreSystem (which edge-triggers too).
            // This runs here (not in ReadControls) so a scripted release (strike test) and a
            // keyboard release both update the HUD in lockstep with the sim step.
            playerControls = ApplyBombingAutoRelease(playerControls);
            if (_release && !_prevReleaseKey)
            {
                _storeHud.ApplyRelease();
            }

            if (_jettison && !_prevJettisonKey)
            {
                _storeHud.Clear();
            }

            _prevReleaseKey = _release;
            _prevJettisonKey = _jettison;
            if (_playerLearnedAi && !_structuresTest)
            {
                playerControls = ComputePlayerLearnedAiControls(playerControls);
            }
            EnsureMaritimeStoreTargetAdapter();
            double playerHealthBefore = _sim.Health;
            if (_globeFlight is { } globeFlight)
            {
                globeFlight.Step(_sim, playerControls, PhysicsDt);
                if (_recordGlobe is not null && _globeReplayCheckTicks > 0)
                    AccumulateReplayHash(globeFlight, _recordFrames.Count, _globeReplayCheckTicks);
            }
            else
                _sim.Step(playerControls, PhysicsDt);
            _storeHud.SyncFromStoreSystem(_sim.Stores);
            if (_strikeTest)
            {
                // Detonation events are per-step; accumulate them for the report.
                int detonations = _sim.Stores.DetonationCount;
                for (int i = 0; i < detonations; i++)
                {
                    _strikeDetonations.Add(CombatGridPosition(_sim.Stores.DetonationAt(i).Position));
                }

                // Schedule the detonation/aftermath shots off the first detonation tick.
                if (detonations > 0 && _strikeDetonationTick < 0)
                {
                    _strikeDetonationTick = _tick;
                    if (_strikeShotsDir is not null)
                    {
                        // detonation.jpg 0.1 s after impact, while the 0.15 s flash is
                        // still bright and the dust fountain has started; aftermath.jpg
                        // 5 s later (smoke column, wrecks).
                        ScheduleStrikeShot(StrikeShotKind.Detonation, _strikeDetonationTick + 24);
                        int aftermath = _strikeDetonationTick + 1200;
                        ScheduleStrikeShot(StrikeShotKind.Aftermath, aftermath);
                        int lastShot = aftermath;
                        if (_strikeSmokeShots)
                        {
                            // closeup.jpg 4.5 s after impact (~58 m from cluster); fading.jpg 11.5 s
                            // after impact once emission has ended and the column is dissipating.
                            int closeup = _strikeDetonationTick + 1080;
                            int fading = _strikeDetonationTick + 2760;
                            ScheduleStrikeShot(StrikeShotKind.Closeup, closeup);
                            ScheduleStrikeShot(StrikeShotKind.Fading, fading);
                            lastShot = fading;
                        }
                        if (lastShot + 60 > _strikeReportTick)
                        {
                            _strikeReportTick = lastShot + 60;
                        }
                    }
                }
            }
            _detonationFx?.CaptureStores(_sim.Stores, isEcef: _globe);
            ForwardLivingWorldDetonations();
            if (_camFixedTrackBombs && _sim.Stores.DetonationCount > 0)
            {
                if (_camFixedFirstImpactTick < 0)
                {
                    _camFixedFirstImpactTick = _tick;
                }
                for (int i = 0; i < _sim.Stores.DetonationCount; i++)
                {
                    _camFixedImpactSum += _sim.Stores.DetonationAt(i).Position;
                    _camFixedImpactCount++;
                }
            }
            if (_destructionTest && _sim.Stores.DetonationCount > 0)
            {
                for (int i = 0; i < _sim.Stores.DetonationCount; i++)
                {
                    DetonationEvent det = _sim.Stores.DetonationAt(i);
                    _destructionTestDetonations.Add((det.Position, det.Radius, det.ExplosiveKg, (uint)_tick));
                }
                if (!_destructionTestDetonated)
                {
                    _destructionTestDetonated = true;
                    _destructionTestPostDetTicks = 0;
                }
            }
            SyncTargetHealthAfterStep(_sim, _playerTarget, playerHealthBefore);

            // Defensive gunners (spec 0011 S2b): step every mount after all aircraft have
            // moved, using the same target-snapshot timing in both worlds. The player's
            // target pose stays at the start of the tick even though its aircraft has moved.
            if (_playerGunner is not null)
            {
                FlightTelemetry gt = _sim.Telemetry;
                _playerGunner.SetFlightEnvironment(gt.DynamicPressurePa, gt.SpeedMs, gt.LoadFactorG);
            }
            StepGunners(PhysicsDt);
            StepLivingWorld(PhysicsDt);

            _tick++;
            if (_gunnerParityTrace && _tick % 240 == 0)
                TraceGunnerEncounter();
            if (_gunnerGlobeGate && _tick == GunnerFirstPassTick)
                ReportGunnerGlobeGate();
            if (_gunnerFineTrace)
                TraceGunnerFine(_tick);
            if (_formationTest)
            {
                UpdateFormationTestMetrics();
            }

            if (_takeoffTrace && (_tick % _takeoffTraceEvery) == 0)
            {
                TraceTakeoffTick(playerControls, delta, steps);
            }
            steps++;
            if (_recordGlobe is not null && _globeReplayCheckTicks > 0
                && _recordFrames.Count >= _globeReplayCheckTicks)
                return false;
        }

        return true;
    }

    private bool StepReplaySubstep(ref Controls playerControls)
    {
        int frameIndex = _replayIndex;
        Controls frame = frameIndex < _replayData!.Frames.Length
            ? _replayData.Frames[frameIndex]
            : Controls.Neutral;
        _replayIndex++;
        if (_replayData.EngineFrames is { } engineFrames
            && frameIndex < engineFrames.Length)
        {
            EngineControlFrame[] engines = engineFrames[frameIndex];
            for (int e = 0; e < engines.Length; e++)
            {
                _sim.SetEngineThrottle(e, engines[e].Throttle);
                _sim.SetEngineMixture(e, engines[e].Mixture);
                _sim.SetEngineFeathered(e, engines[e].Feathered);
                _sim.SetEngineFailed(e, engines[e].Failed);
            }
        }
        else
        {
            _sim.ClearEngineControls();
        }

        _throttle = frame.Throttle;
        _brake = frame.Brake;
        _brakeLeft = frame.BrakeLeft;
        _brakeRight = frame.BrakeRight;
        _fire = frame.Fire;
        playerControls = frame;
        if (_globeFlight is { } replayFlight && _replayData.GlobeInputs is { } inputs)
        {
            if (frameIndex >= inputs.Length)
                return false;
            _sim.WindVelocityEnu = inputs[frameIndex].Wind;
            _sim.TurbulenceIntensity = inputs[frameIndex].Turbulence;
            _sim.Icing = inputs[frameIndex].Icing;
            _sim.Runway = inputs[frameIndex].Runway ?? RunwayCondition.Dry;
            replayFlight.Step(_sim, frame, PhysicsDt);
            _detonationFx?.CaptureStores(_sim.Stores, isEcef: true);
            if (_verifyGlobeReplay)
                AccumulateReplayHash(replayFlight, frameIndex + 1, inputs.Length);
        }
        else
        {
            ApplyWeather(_sim);
            _sim.Step(frame, PhysicsDt);
            _detonationFx?.CaptureStores(_sim.Stores, isEcef: false);
            if (frameIndex + 1 == _replayData.Frames.Length)
                GD.Print(ReplayEndLine());
        }
        return true;
    }

    private void StepAiUnitsFixedTick()
    {
        PublishCombatTarget(_playerTarget, _sim.State, _globeFlight);
        foreach (Enemy enemy in _enemies)
        {
            PublishCombatTarget(enemy.Target, enemy.Sim.State, enemy.Globe);
        }
        PublishAllWingmanTargets();

        bool flatFormationTick = !_globe || _gunnerGlobeFlatPhysics;
        if (_bomberFormation is not null
            && (flatFormationTick || _tick % GlobeNavigation.FormationControlTicks == 0))
        {
            if (_formationTest && _tick == 120 * 240)
            {
                DestroyFormationLeader();
            }

            for (int i = 0; i < _bombers.Count; i++)
            {
                Bomber bomber = _bombers[i];
                if (bomber.Globe is { } bomberFlight && !_gunnerGlobeFlatPhysics)
                    bomberFlight.CopyNavigationState(bomber.Sim.State, _bomberStates[i]);
                else
                    _bomberStates[i] = bomber.Sim.State;
                _bomberDestroyed[i] = _bombers[i].Sim.Destroyed;
            }

            _bomberFormation.Compute(
                _bomberStates,
                _bomberDestroyed,
                _bomberControls,
                flatFormationTick
                    ? PhysicsDt
                    : PhysicsDt * GlobeNavigation.FormationControlTicks);
        }

        int bomberIndex = 0;
        foreach (Bomber bomber in _bombers)
        {
            PublishCombatTarget(bomber.Target, bomber.Sim.State, bomber.Globe);
        }

        int enemyIndex = 0;
        foreach (Enemy enemy in _enemies)
        {
            if (_globe && (!enemy.WeatherInitialized || ((_tick + enemyIndex) % 24) == 0))
            {
                ApplyWeather(enemy.Sim, enemy.Globe);
                enemy.WeatherInitialized = true;
            }
            enemyIndex++;

            enemy.Sim.Damage.SetComponents(
                enemy.Target.EngineDamage,
                enemy.Target.ControlDamage,
                enemy.Target.FuelDamage);
            enemy.Sim.Damage.SetEngineComponents(enemy.Target.EngineDamageByEngine);
            Controls aiControls;
            if (enemy.Sim.Destroyed)
            {
                aiControls = new Controls(GearDown: 0.0, Mixture: 0.9);
            }
            else if (enemy.LearnedPilot is not null)
            {
                if (enemy.LearnedPilot.Perception is not null)
                {
                    Vec3? sunDir = ResolveEnemySunDirection();
                    aiControls = enemy.LearnedPilot.Compute(enemy.Sim, _sim.State, PhysicsDt,
                        enemy.Globe?.GridDirectionTo(_playerTarget.Position),
                        sunDir,
                        AiCloudSight());
                }
                else
                {
                    aiControls = enemy.LearnedPilot.Compute(enemy.Sim, _sim.State, PhysicsDt,
                        enemy.Globe?.GridDirectionTo(_playerTarget.Position));
                }
            }
            else if (enemy.Pilot.Perception is not null)
            {
                Vec3? sunDir = ResolveEnemySunDirection();
                aiControls = enemy.Pilot.Compute(enemy.Sim, _sim.State, PhysicsDt,
                    enemy.Globe?.GridDirectionTo(_playerTarget.Position),
                    sunDir,
                    AiCloudSight());
            }
            else
            {
                aiControls = enemy.Pilot.Compute(enemy.Sim, _sim.State, PhysicsDt,
                    enemy.Globe?.GridDirectionTo(_playerTarget.Position));
            }
            if (aiControls.Fire && HasFriendlyInLineOfFire(enemy))
                aiControls = aiControls with { Fire = false };
            double enemyHealthBefore = enemy.Sim.Health;
            if (enemy.Globe is { } enemyFlight)
                enemyFlight.Step(enemy.Sim, aiControls, PhysicsDt);
            else
                enemy.Sim.Step(aiControls, PhysicsDt);
            _detonationFx?.CaptureStores(enemy.Sim.Stores, isEcef: enemy.Globe is not null);
            SyncTargetHealthAfterStep(enemy.Sim, enemy.Target, enemyHealthBefore);
            PublishCombatTarget(enemy.Target, enemy.Sim.State, enemy.Globe);
        }

        foreach (Bomber bomber in _bombers)
        {
            if (_globe && (!bomber.WeatherInitialized || ((_tick + bomberIndex) % 24) == 0))
            {
                ApplyWeather(bomber.Sim, bomber.Globe);
                bomber.WeatherInitialized = true;
            }

            bomber.Sim.Damage.SetComponents(
                bomber.Target.EngineDamage,
                bomber.Target.ControlDamage,
                bomber.Target.FuelDamage);
            bomber.Sim.Damage.SetEngineComponents(bomber.Target.EngineDamageByEngine);
            Controls bomberControls = bomber.Sim.Destroyed
                ? new Controls(GearDown: 0.0, Mixture: 0.9)
                : _bomberFormation is not null
                    ? _bomberControls[bomberIndex]
                    : bomber.Pilot.Compute(
                        bomber.Sim, bomber.Waypoint, PhysicsDt,
                        bomber.Globe?.GridNavigationTo(GlobeNavigation.Decode(bomber.Waypoint)));
            double bomberHealthBefore = bomber.Sim.Health;
            if (bomber.Globe is { } bomberFlight)
                bomberFlight.Step(bomber.Sim, bomberControls, PhysicsDt);
            else
                bomber.Sim.Step(bomberControls, PhysicsDt);
            _detonationFx?.CaptureStores(bomber.Sim.Stores, isEcef: bomber.Globe is not null);
            SyncTargetHealthAfterStep(bomber.Sim, bomber.Target, bomberHealthBefore);
            PublishCombatTarget(bomber.Target, bomber.Sim.State, bomber.Globe);
            bomberIndex++;
        }

        int wingmanIndex = 0;
        foreach (Wingman wingman in _wingmen)
        {
            if (_globe && (!wingman.WeatherInitialized || ((_tick + wingmanIndex) % 24) == 0))
            {
                ApplyWeather(wingman.Sim, wingman.Globe);
                wingman.WeatherInitialized = true;
            }
            wingmanIndex++;

            SyncWingmanDamageInputs(wingman);
            Controls wingControls;
            if (wingman.Sim.Destroyed)
            {
                wingControls = new Controls(GearDown: 0.0, Mixture: 0.9);
            }
            else if (_wingmenTrail && _enemies.Count == 0 && _bombers.Count == 0)
            {
                Vec3 playerFwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
                Vec3 playerRight = _sim.State.Orientation.Rotate(Vec3.UnitY);
                _wingmanTrailTarget.Position = _sim.State.Position
                    - playerFwd * 24.0
                    + playerRight * (wingman.Side * 6.5)
                    + new Vec3(0.0, 0.0, 2.2);
                _wingmanTrailTarget.VelocityEnu = _sim.State.VelocityEnu;
                _wingmanTrailTarget.Orientation = _sim.State.Orientation;
                wingControls = wingman.Pilot.Compute(wingman.Sim, _wingmanTrailTarget, PhysicsDt);
                wingControls = wingControls with { Fire = false, GearDown = 0.0, Flaps = 0.0 };
            }
            else
            {
                (AircraftState target, Vec3 targetEcef) = WingmanTarget(wingman, out bool visible);
                wingControls = wingman.Pilot.Compute(wingman.Sim, target, PhysicsDt,
                    wingman.Globe?.GridDirectionTo(targetEcef));
                if (!visible)
                    wingControls = wingControls with { Fire = false };
            }
            if (wingControls.Fire && HasFriendlyInLineOfFire(wingman))
                wingControls = wingControls with { Fire = false };
            double wingHealthBefore = wingman.Sim.Health;
            if (wingman.Globe is { } wingmanFlight)
                wingmanFlight.Step(wingman.Sim, wingControls, PhysicsDt);
            else
                wingman.Sim.Step(wingControls, PhysicsDt);
            _detonationFx?.CaptureStores(wingman.Sim.Stores, isEcef: wingman.Globe is not null);
            FinishWingmanStep(wingman, wingHealthBefore);
        }
        StepLivingWorldAirFixedTick();
    }

    private void EvaluatePostTickTestsAndRecovery(double delta)
    {

        _sessionPersistence?.Tick(delta, (uint)_tick, _tick * PhysicsDt);

        if (_audio.RecordingCompleted)
        {
            GetTree().Quit(0);
            return;
        }

        if (_takeoffTest)
        {
            double agl = _globeFlight?.HeightAboveGround ?? (_sim.State.Position.Z
                - _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y));
            int seconds = _tick / 240;
            if (!_takeoffLiftOffReported && _takeoffPilot is { } pilot)
            {
                TrackTakeoffLiftOff(pilot.RotateSpeedMs);
            }

            if (_tick % 240 == 0)
            {
                GD.Print($"[takeoff] t={seconds}s speed={_sim.Telemetry.SpeedMs:F1} " +
                         $"east={_sim.State.Position.X:F0} north={_sim.State.Position.Y:F0} " +
                         $"agl={agl:F1} health={_sim.Health:F0} " +
                         $"ground={_sim.Telemetry.OnGround}");
            }

            // A terrain step can toss a slow aircraft above 15 m without a takeoff.
            if (!_sim.Telemetry.OnGround && agl > 15.0
                && _sim.Telemetry.SpeedMs >= _takeoffPilot!.RotateSpeedMs
                && _sim.State.VelocityEnu.Z > 0.0)
            {
                GD.Print($"[takeoff] success at {_sim.State.Position.Y - (Airfield.SouthThreshold + 120.0):F0} m " +
                         $"({seconds}s, {_sim.Telemetry.SpeedMs:F1} m/s)");
                GD.Print($"[takeoff] control max-bank={_takeoffPilot.MaximumBankRad / DeterministicMath.DegToRad:F2} deg "
                    + $"max-heading-error={_takeoffPilot.MaximumHeadingErrorRad / DeterministicMath.DegToRad:F2} deg");
                GD.Print($"[takeoff] finish tick={_tick} hash={_sim.State.StateHash():X16}");
                if (_globeFlight is { } flight)
                    GD.Print(FormattableString.Invariant(
                        $"[globe-takeoff] runway={GlobePhase2.NormandyRunway} datum={GlobeDatum.PayloadHash} distance={flight.GroundTrackMetres:F3}m tick={_tick} hash={flight.StateHash(_sim.State):X16} reanchors={flight.Reanchors} maxRoundTrip={flight.MaxRebaseError * 1000:F6}mm"));
                _quitAfterInit = true;
                GetTree().Quit();
            }
            else if (_sim.Crashed)
            {
                GD.Print($"[takeoff] fail: crashed ({AircraftSimulator.CrashCauseLabel(_sim.CrashCause)}) at {seconds}s");
                _quitAfterInit = true;
                GetTree().Quit();
            }
            else if (_sim.Telemetry.OnGround
                && _sim.State.Position.Y > Airfield.SouthThreshold + Airfield.LengthMeters + 150.0)
            {
                GD.Print("[takeoff] fail: overran the runway");
                _quitAfterInit = true;
                GetTree().Quit();
            }
            else if (seconds > 45)
            {
                GD.Print($"[takeoff] fail: still on the ground after 45 s; "
                    + $"max-bank={_takeoffPilot!.MaximumBankRad / DeterministicMath.DegToRad:F2} deg "
                    + $"max-heading-error={_takeoffPilot.MaximumHeadingErrorRad / DeterministicMath.DegToRad:F2} deg");
                _quitAfterInit = true;
                GetTree().Quit();
            }
        }

        if (_sim.Destroyed && !_playerDown && !_traversalTest)
        {
            _playerDown = true;
            _downTimer = 0.0;
        }

        if (_mission is not null)
        {
            UpdateMission(delta);
        }

        if (_missionTest)
        {
            RunMissionTest();
        }

        if (_destructionTest && !_destructionTestDone)
        {
            if (_destructionTestDetonated && _sim.Stores.FallingCount == 0)
            {
                _destructionTestPostDetTicks++;
                StructureStreamer.DestructionRenderDiagnostics diag = _structures.GetDestructionDiagnostics();
                if ((_destructionTestPostDetTicks >= 60
                     && diag.DirtyCellQueue == 0
                     && diag.DirtyBlockQueue == 0
                     && diag.ResidentCellsWithOverlays > 0
                     && diag.ResidentBlocksWithMask > 0)
                    || _tick >= 240 * 15)
                {
                    VerifyAndQuitDestructionTest();
                }
            }
            else if (_tick >= 240 * 15)
            {
                _destructionTestDone = true;
                GD.PushError("[destruction-test] FAIL: timed out waiting for bomb detonation over Caen.");
                _quitAfterInit = true;
                GetTree().Quit(1);
                return;
            }
        }

        if (_playerDown)
        {
            _downTimer += delta;
            if (_downTimer > 5.0 && _mission is null)
            {
                ResetFlight();
                return;
            }
        }

        if (!_sim.State.IsFinite)
        {
            GD.PushError("Simulation diverged; resetting.");
            ResetFlight();
        }
    }

    private static Vec3? ResolveEnemySunDirection()
    {
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        Vec3 sunEnu = SimBridge.ToSim(new Vector3(sx, sy, sz)).NormalizedOrZero();
        return sunEnu.Z > 0.0 ? sunEnu : null;
    }
}
