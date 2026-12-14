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
    private void RunMissionTest()
    {
        _missionTestTick++;
        if (_missionTestTick == 30)
        {
            foreach (DamageTarget target in _missionTargets)
            {
                target.Health = 0.0;
            }

            foreach (Enemy enemy in _enemies)
            {
                enemy.Target.Health = 0.0;
            }

            foreach (Bomber bomber in _bombers)
            {
                bomber.Target.Health = 0.0;
            }
        }
        else if (_missionTestTick == 90)
        {
            double ground = _ground.HeightAt(Airfield.East, Airfield.North);
            _sim.State.Position = new Vec3(Airfield.East, Airfield.North, ground + 0.05);
            _sim.State.VelocityEnu = Vec3.Zero;
            _sim.State.AngularVelocityBody = Vec3.Zero;
            _sim.State.Orientation = Quat.FromHeading(0.0);
            _globeFlight?.ResetPoseFromGrid(_sim.State, _definition);
            _throttle = 0.0;
            _brake = 1.0;
            _brakeLeft = 0.0;
            _brakeRight = 0.0;
            _gearTarget = 1.0;
            _flapTarget = 1.0;
            // Airborne starts begin gear-up now; seed a landing configuration for
            // the forced mission-test touchdown.
            _sim.SetGearAndFlaps(1.0, 1.0);
        }
        else if (_missionTestTick >= 600)
        {
            GD.Print($"[mission-test] complete={_mission?.Complete} " +
                     $"failed={_mission?.Failed} " +
                     $"objective0={_mission?.Objectives[0].Progress}/{_mission?.Objectives[0].Required} " +
                     $"landed={_mission?.Objectives[1].Progress} " +
                     $"bombers={_bombers.Count} " +
                     $"elapsed={_mission?.ElapsedText()}");
            _quitAfterInit = true;
            GetTree().Quit(_globe && _mission?.Complete != true ? 1 : 0);
        }
    }

    /// <summary>Predicted forward travel of a bomb released now (vacuum fall time from the
    /// current height above the target and vertical speed, scaled by the measured drag factor).</summary>
    private double StrikePredictedBombRange()
    {
        double ground = _globe
            ? _ground.HeightAt(StrikeTargetEast, StrikeTargetNorth)
            : _heightmap.HeightAt(StrikeTargetEast, StrikeTargetNorth);
        double agl = DeterministicMath.Max(1.0, _sim.State.Position.Z - ground);
        double vz = _sim.State.VelocityEnu.Z;
        double fallSeconds = (vz + DeterministicMath.Sqrt(vz * vz + 2.0 * Isa.Gravity * agl)) / Isa.Gravity;
        return StrikeBombRangeFactor * _sim.State.VelocityEnu.Y * fallSeconds;
    }

    /// <summary>
    /// Scripted strike-test pass (spec 0011 S5b rework goal 1): the P-47 flies the real
    /// simulator with a level-flight autopilot (scripted controls through the normal
    /// <see cref="AircraftSimulator.Step"/> path, exactly like <c>--takeoff-test</c> — not a
    /// kinematic pose). It holds the release altitude and a north heading, releases the
    /// 2x500lb pair with <c>Controls.Release</c> on the predicted impact (<see cref="StrikePredictedBombRange"/>), and the
    /// report logs the stores before/after, each detonation position and the hits. The state
    /// is a pure function of the fixed-step tick, so two runs are identical.
    /// </summary>
    private void RunStrikeTest()
    {
        _strikeTestTick++;

        // Level-flight autopilot (the BomberPilot law without its low-altitude pitch-up):
        // hold the release altitude and a north heading with shallow corrections. It is a
        // pure function of the current state, so the pass is deterministic.
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        // Hold the ground track on the StrikeEast line, not only a north heading: with the
        // spec 0012 adverse-yaw/torque data the P-47 drifts sideways on a heading hold, which
        // moved the bombs ~9 m off the target line (1/3 hits). Steer back onto the line with a
        // bounded cross-track course correction (400 m look-ahead, at most ~6 deg).
        double crossTrack = StrikeEast - _sim.State.Position.X;
        // A constant torque/yaw disturbance leaves a proportional law banked off the line, so
        // integrate the cross-track error (bounded) into the desired course.
        _strikeTrackIntegral = DeterministicMath.Clamp(
            _strikeTrackIntegral + crossTrack * (1.0 / 240.0), -400.0, 400.0);
        double desiredHeading = DeterministicMath.Clamp(
            crossTrack / 400.0 + _strikeTrackIntegral * 0.0004, -0.15, 0.15);
        // Steer the ground track (velocity direction), not the nose: with sideslip the nose
        // can point north while the aircraft (and the released bombs) move west.
        double course = DeterministicMath.Atan2(
            _sim.State.VelocityEnu.X, _sim.State.VelocityEnu.Y);
        double headingError = NormalizeAngle(desiredHeading - course);
        double altitudeError = _strikeHoldAltitude - _sim.State.Position.Z;
        double desiredPitch = DeterministicMath.Clamp(altitudeError * 0.008, -0.11, 0.11);
        double bankError = headingError * 1.1 - bank;
        // Integral aileron trim holds off the steady propeller-torque roll.
        _strikeAileronTrim = DeterministicMath.Clamp(
            _strikeAileronTrim + bankError * 3.0 * (1.0 / 240.0), -0.3, 0.3);
        _aileron = DeterministicMath.Clamp(
            bankError * 1.4 + _strikeAileronTrim - _sim.State.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        _elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.2 - _sim.State.AngularVelocityBody.Y * 0.45,
            -1.0, 1.0);
        _rudder = DeterministicMath.Clamp(
            headingError * 0.12 - _sim.State.AngularVelocityBody.Z * 0.30, -0.5, 0.5);
        _throttle = 0.70;

        double north = _sim.State.Position.Y;
        if (!_strikeReleased && north + StrikePredictedBombRange() >= StrikeTargetNorth)
        {
            // Capture the HUD line before the release step (full loadout) and release the
            // pair through the normal Controls.Release path into _sim.Step.
            _strikeStoresBefore = StoreLine();
            _release = true;
            _strikeReleased = true;
            _strikeReleaseTick = _tick;
            _strikeReleaseEast = _sim.State.Position.X;
            _strikeReportTick = _strikeReleaseTick + StrikeReportDelayTicks;
            if (_strikeShotsDir is not null)
            {
                // release.jpg 0.3 s after release; falling.jpg halfway down the ~7.3 s fall.
                ScheduleStrikeShot(StrikeShotKind.Release, _strikeReleaseTick + 72);
                ScheduleStrikeShot(StrikeShotKind.Falling, _strikeReleaseTick + 876);
            }

            GD.Print($"[strike-test] release tick={_tick} east={_sim.State.Position.X:F1} north={north:F1} "
                + $"veast={_sim.State.VelocityEnu.X:F2} "
                + $"alt={_sim.State.Position.Z:F1} speed={_sim.Telemetry.SpeedMs:F1} "
                + $"stores_before='{_strikeStoresBefore}'");
        }
        else if (_strikeReleased && !_strikeAfterCaptured)
        {
            // The next tick the HUD mirror has applied the release: capture the after line.
            _strikeStoresAfter = StoreLine();
            _strikeAfterCaptured = true;
            GD.Print($"[strike-test] stores_after='{_strikeStoresAfter}'");
        }

        if (!_strikeReported && _strikeReportTick >= 0 && _tick >= _strikeReportTick)
        {
            _strikeReported = true;
            int hits = 0;
            foreach (DamageTarget target in _missionTargets)
            {
                if (!target.Alive)
                {
                    hits++;
                }
            }

            _strikeHits = hits;
            var text = new System.Text.StringBuilder();
            text.Append($"[strike-test] hits={hits}/{_missionTargets.Count} " +
                        $"detonations={_strikeDetonations.Count} " +
                        $"remaining={_sim.Stores.RemainingStores} " +
                        $"stores_before='{_strikeStoresBefore}' " +
                        $"stores_after='{_strikeStoresAfter}'");
            for (int i = 0; i < _strikeDetonations.Count; i++)
            {
                Vec3 p = _strikeDetonations[i];
                text.Append($" d{i}=({p.X:F0},{p.Y:F0})");
            }

            GD.Print(text.ToString());
            _quitAfterInit = true;
            GetTree().Quit(_globe && (hits != _missionTargets.Count || _strikeDetonations.Count != 2) ? 1 : 0);
        }
    }

    private static double NormalizeAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }

    private void RunDestructionTestControls()
    {
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        double crossTrack = DestructionTestStartEast - _sim.State.Position.X;
        _destructionTestTrackIntegral = DeterministicMath.Clamp(
            _destructionTestTrackIntegral + crossTrack * (1.0 / 240.0), -400.0, 400.0);
        double desiredHeading = DeterministicMath.Clamp(
            crossTrack / 400.0 + _destructionTestTrackIntegral * 0.0004, -0.15, 0.15);
        double course = DeterministicMath.Atan2(
            _sim.State.VelocityEnu.X, _sim.State.VelocityEnu.Y);
        double headingError = NormalizeAngle(desiredHeading - course);
        double altitudeError = _destructionTestHoldAltitude - _sim.State.Position.Z;
        double desiredPitch = DeterministicMath.Clamp(altitudeError * 0.008, -0.11, 0.11);
        double bankError = headingError * 1.1 - bank;
        _destructionTestAileronTrim = DeterministicMath.Clamp(
            _destructionTestAileronTrim + bankError * 3.0 * (1.0 / 240.0), -0.3, 0.3);
        _aileron = DeterministicMath.Clamp(
            bankError * 1.4 + _destructionTestAileronTrim - _sim.State.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        _elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.2 - _sim.State.AngularVelocityBody.Y * 0.45,
            -1.0, 1.0);
        _rudder = DeterministicMath.Clamp(
            headingError * 0.12 - _sim.State.AngularVelocityBody.Z * 0.30, -0.5, 0.5);
        _throttle = 0.75;
        _gearTarget = 0.0;
        _flapTarget = 0.0;

        // Ticks 10..69: fire 20mm cannons over Caen and assert zero building damage.
        _fire = _tick is >= 10 and < 70;
        if (!_destructionTestGunChecked && _tick >= 75 && _sessionDestructionState is not null)
        {
            _destructionTestGunChecked = true;
            if (_sessionDestructionState.TotalTrackedBuildings != 0
                || _sessionDestructionState.StateHash() != _destructionEmptyHash)
            {
                _destructionTestDone = true;
                GD.PushError("[destruction-test] FAIL: gun/cannon fire damaged buildings (must be bombs/rockets only).");
                _quitAfterInit = true;
                GetTree().Quit(1);
                return;
            }
        }

        if (!_destructionTestReleased && _tick >= 80)
        {
            _release = true;
            _destructionTestReleased = true;
        }
        else if (_destructionTestReleased && _tick > 82)
        {
            _release = false;
        }
    }

    private void VerifyAndQuitDestructionTest()
    {
        _destructionTestDone = true;
        _quitAfterInit = true;

        bool Fail(string msg)
        {
            GD.PushError($"[destruction-test] FAIL: {msg}");
            _quitAfterInit = true;
            GetTree().Quit(1);
            return false;
        }

        if (_obstacles is not StructureObstacleField field)
        {
            Fail("StructureObstacleField not loaded (normandy-1944 bundle required).");
            return;
        }

        if (_sessionDestructionState is null || _sessionDamageResolver is null)
        {
            Fail("Single-player destruction state/resolver was not initialized.");
            return;
        }

        if (!_structures.IsEnabled)
        {
            Fail("StructureStreamer is disabled.");
            return;
        }

        if (!_destructionTestGunChecked || _destructionTestDetonations.Count == 0)
        {
            Fail("Missing gun-immunity check or bomb detonation.");
            return;
        }

        (Vec3 rawDetPos, double detRadius, double detExplosiveKg, uint detTick) = _destructionTestDetonations[0];
        Vec3 localDetPos = rawDetPos;
        if (_globe && !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                rawDetPos, _heightmap.Meta.Origin, GlobeRender.Datum, out localDetPos))
        {
            Fail("Could not map --globe detonation back to theatre-local coordinates.");
            return;
        }

        int detCellX = (int)System.Math.Floor(localDetPos.X / WorldDestructionState.CellSizeMeters);
        int detCellY = (int)System.Math.Floor(localDetPos.Y / WorldDestructionState.CellSizeMeters);
        if (detCellX != 0 || detCellY != -3)
        {
            Fail($"Expected Caen detonation in cell (0,-3), got ({detCellX},{detCellY}) at ({localDetPos.X:F1},{localDetPos.Y:F1}).");
            return;
        }

        uint cellRev = _sessionDestructionState.GetCellRevision(detCellX, detCellY);
        int tracked = _sessionDestructionState.GetCellTrackedCount(detCellX, detCellY);
        if (cellRev < 1 || tracked < 3)
        {
            Fail($"Expected cell (0,-3) rev>=1 and tracked>=3, got rev={cellRev} tracked={tracked}.");
            return;
        }

        Span<CellBuildingDamageSample> samples = stackalloc CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        int sampleCount = _sessionDestructionState.CopyCellBuildingDamageSamples(detCellX, detCellY, samples);
        int lightCount = 0;
        int guttedCount = 0;
        int rubbleCount = 0;
        int fireCount = 0;
        for (int i = 0; i < sampleCount; i++)
        {
            switch (samples[i].Flags.Stage)
            {
                case DamageStage.Light: lightCount++; break;
                case DamageStage.Gutted: guttedCount++; break;
                case DamageStage.Rubble: rubbleCount++; break;
            }
            if (samples[i].Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
            {
                fireCount++;
            }
        }

        if (lightCount < 1 || guttedCount < 1 || rubbleCount < 1)
        {
            Fail($"Expected Light>=1, Gutted>=1, Rubble>=1 in Caen cell (0,-3), got Light={lightCount} Gutted={guttedCount} Rubble={rubbleCount}.");
            return;
        }

        // Verify StructureStreamer L0/L1 overlay + L2 block mask rendering hooks updated.
        StructureStreamer.DestructionRenderDiagnostics renderDiag = _structures.GetDestructionDiagnostics();
        if (_structures.ResidentCells < 1 || renderDiag.ResidentCellsWithOverlays < 1 || renderDiag.OverlayInstanceCount < 1)
        {
            Fail($"Expected StructureStreamer L0/L1 overlays committed, got tick={_tick} postDet={_destructionTestPostDetTicks} det=({detCellX},{detCellY}) rev={cellRev} tracked={tracked} light={lightCount} gutted={guttedCount} rubble={rubbleCount} cells={_structures.ResidentCells} blocks={_structures.ResidentBlocks} pending={_structures.PendingCount} dirtyCell={renderDiag.DirtyCellQueue} dirtyBlock={renderDiag.DirtyBlockQueue} overlayCells={renderDiag.ResidentCellsWithOverlays} overlays={renderDiag.OverlayInstanceCount} blocksWithMask={renderDiag.ResidentBlocksWithMask}.");
            return;
        }
        if (renderDiag.ResidentBlocksWithMask < 1)
        {
            Fail($"Expected L2 block damage mask applied, got blocksWithMask={renderDiag.ResidentBlocksWithMask}.");
            return;
        }

        // Find a Rubble building in the blast radius to verify swept fly-through above 2.2 m passes & below 2.2 m crashes.
        ObstacleRadiusHit[] hitScratch = new ObstacleRadiusHit[256];
        field.DamageReader = null;
        int nearBoxes = field.QueryRadius(localDetPos, detRadius * 2.2, hitScratch);
        field.DamageReader = _sessionDestructionState;

        bool foundFlyThroughBox = false;
        ObstacleBox targetBox = default;
        for (int i = 0; i < nearBoxes; i++)
        {
            ref readonly ObstacleBox candidate = ref hitScratch[i].Box;
            if (candidate.IsLandmark || candidate.IsDeferredBridgeOrDam || !candidate.IsDestructible)
            {
                continue;
            }
            if (candidate.TopZ - candidate.BaseZ < 7.0)
            {
                continue;
            }

            BuildingDamageFlags f = _sessionDestructionState.GetBuildingFlags(
                hitScratch[i].CellX, hitScratch[i].CellY, candidate.BuildingId,
                hitScratch[i].LocalEastM, hitScratch[i].LocalNorthM);
            if (f.Stage != DamageStage.Rubble)
            {
                continue;
            }

            double cClearAlt = candidate.BaseZ + 4.5;
            double cImpactAlt = candidate.BaseZ + 1.0;
            double halfSpan = System.Math.Max(candidate.HalfLength, candidate.HalfWidth) + 2.0;
            var cFrom = new Vec3(candidate.CentreEast, candidate.CentreNorth - halfSpan, cClearAlt);
            var cTo = new Vec3(candidate.CentreEast, candidate.CentreNorth + halfSpan, cClearAlt);
            var cLowFrom = new Vec3(candidate.CentreEast, candidate.CentreNorth - halfSpan, cImpactAlt);
            var cLowTo = new Vec3(candidate.CentreEast, candidate.CentreNorth + halfSpan, cImpactAlt);
            field.DamageReader = null;
            bool intactHit = field.SegmentHits(cFrom, cTo, out _);
            field.DamageReader = _sessionDestructionState;
            bool ruinClear = !field.SegmentHits(cFrom, cTo, out _);
            bool ruinLowHit = field.SegmentHits(cLowFrom, cLowTo, out _);
            if (intactHit && ruinClear && ruinLowHit)
            {
                targetBox = candidate;
                foundFlyThroughBox = true;
                break;
            }
        }

        if (!foundFlyThroughBox)
        {
            Fail("Could not find a Rubble building >= 7 m tall in Caen blast zone passing intact/ruin segment checks.");
            return;
        }

        double clearAlt = targetBox.BaseZ + 4.5;
        double impactAlt = targetBox.BaseZ + 1.0;
        var ruinIndex = new ObstacleIndex(new[] { targetBox }, 32.0)
        {
            DamageReader = _sessionDestructionState,
        };
        var levelGround = new ConstantGroundSurface(targetBox.BaseZ - 5.0);
        AircraftDefinition trainer = AircraftDefinition.TrainingAircraft;
        var flyHigh = new AircraftSimulator(
            trainer,
            AircraftState.CreateAirborne(trainer, clearAlt, 120.0, 0.0, targetBox.CentreEast, targetBox.CentreNorth - 30.0),
            levelGround,
            obstacles: ruinIndex);
        var flyLow = new AircraftSimulator(
            trainer,
            AircraftState.CreateAirborne(trainer, impactAlt, 120.0, 0.0, targetBox.CentreEast, targetBox.CentreNorth - 30.0),
            levelGround,
            obstacles: ruinIndex);
        for (int s = 0; s < 120; s++)
        {
            flyHigh.Step(new Controls(Throttle: 0.8, GearDown: 0.0), PhysicsDt);
            flyLow.Step(new Controls(Throttle: 0.8, GearDown: 0.0), PhysicsDt);
        }

        if (flyHigh.Crashed)
        {
            Fail($"Fly-through above 2.2 m rubble crashed unexpectedly at agl={clearAlt - targetBox.BaseZ:F1}m.");
            return;
        }
        if (!flyLow.Crashed)
        {
            Fail($"Fly-through below 2.2 m rubble did not crash at agl={impactAlt - targetBox.BaseZ:F1}m.");
            return;
        }

        // Verify deterministic StateHash & CellWireStateHash across independent replay of all recorded detonations.
        ulong liveStateHash = _sessionDestructionState.StateHash();
        ulong liveCellHash = _sessionDestructionState.CellWireStateHash(detCellX, detCellY);
        DestructionConfig cfg = StructureObstacleBootstrap.LoadDestructionConfig();
        var replayState = new WorldDestructionState(cfg);
        replayState.Prewarm(16, entriesPerCell: 128, landmarkCount: 16);
        field.DamageReader = replayState;
        IDestructibleObstacleField replayField = _globe
            ? new FrameProjectedObstacleField(
                field,
                new GlobeEcefObstacleMapper(
                    _heightmap.Meta.Origin.Easting,
                    _heightmap.Meta.Origin.Northing,
                    GlobeRender.Datum))
            : field;
        var replayResolver = new StructureDamageResolver(replayField, replayState);
        foreach ((Vec3 pos, double rad, double expKg, uint t) in _destructionTestDetonations)
        {
            replayResolver.ResolveDetonation(pos, rad, expKg, t);
        }
        replayState.StepFire((uint)_tick);
        ulong replayStateHash = replayState.StateHash();
        ulong replayCellHash = replayState.CellWireStateHash(detCellX, detCellY);
        if (replayStateHash != liveStateHash || replayCellHash != liveCellHash)
        {
            field.DamageReader = _sessionDestructionState;
            Fail($"Hash mismatch: live={liveStateHash:X16}/{liveCellHash:X16} vs replay={replayStateHash:X16}/{replayCellHash:X16}.");
            return;
        }

        // Verify landmark progression (caen-castle Intact -> Light -> Gutted -> Rubble while pegasus-bridge stays Intact).
        ulong castleKey = 0;
        (double East, double North) castlePos = default;
        ulong bridgeKey = 0;
        (double East, double North) bridgePos = default;
        foreach ((ulong key, (double East, double North) pos) in field.LandmarkPositions)
        {
            if (castleKey == 0 && pos.East is > 650 and < 850 && pos.North is > -3750 and < -3550)
            {
                castleKey = key;
                castlePos = pos;
            }
            if (bridgeKey == 0 && pos.East is > 6800 and < 7000 && pos.North is > 2650 and < 2850)
            {
                bridgeKey = key;
                bridgePos = pos;
            }
        }

        if (castleKey == 0 || bridgeKey == 0)
        {
            field.DamageReader = _sessionDestructionState;
            Fail($"Missing normandy landmark positions (castle={castleKey:X16}, bridge={bridgeKey:X16}).");
            return;
        }

        var lmState = new WorldDestructionState(cfg);
        field.DamageReader = lmState;
        var lmResolver = new StructureDamageResolver(field, lmState);
        double castleGround = _ground.HeightAt(castlePos.East, castlePos.North);
        double bridgeGround = _ground.HeightAt(bridgePos.East, bridgePos.North);

        // Multiple 500 lb hits on caen-castle advance Intact -> Light -> Gutted -> Rubble.
        // Bridges route to multi-section segmented destruction rather than legacy whole-box _landmarks.
        bool sawLmLight = false, sawLmGutted = false, sawLmRubble = false;
        for (int hit = 1; hit <= 8; hit++)
        {
            lmResolver.ResolveDetonation(new Vec3(castlePos.East, castlePos.North, castleGround), 17.0, 102.0, (uint)hit);
            DamageStage st = lmState.GetLandmarkFlags(castleKey).Stage;
            if (st == DamageStage.Light) sawLmLight = true;
            if (st == DamageStage.Gutted) sawLmGutted = true;
            if (st == DamageStage.Rubble) { sawLmRubble = true; break; }
        }
        lmResolver.ResolveDetonation(new Vec3(bridgePos.East, bridgePos.North, bridgeGround + 6.0), 42.0, 1360.0, 20u);
        bool bridgeSegmentedHit = lmState.TryGetSegmentedState(bridgeKey, out SegmentedStructureSnapshot bridgeSeg)
            && bridgeSeg.StageBits != 0;
        if (!sawLmLight || !sawLmGutted || !sawLmRubble
            || lmState.GetLandmarkFlags(bridgeKey) != BuildingDamageFlags.Intact
            || !bridgeSegmentedHit)
        {
            field.DamageReader = _sessionDestructionState;
            Fail($"Landmark progression/bridge check failed: light={sawLmLight} gutted={sawLmGutted} rubble={sawLmRubble} bridgeLegacy={lmState.GetLandmarkFlags(bridgeKey)} segStageBits=0x{bridgeSeg.StageBits:X}.");
            return;
        }

        // Verify --globe ECEF impact adapter parity against the real StructureObstacleField.
        var globeState = new WorldDestructionState(cfg);
        field.DamageReader = globeState;
        var globeField = new FrameProjectedObstacleField(
            field,
            new GlobeEcefObstacleMapper(
                _heightmap.Meta.Origin.Easting,
                _heightmap.Meta.Origin.Northing,
                GlobeRender.Datum));
        var globeResolver = new StructureDamageResolver(globeField, globeState);
        GlobeGeodesy.Geodetic detGeo = GlobeRender.Datum.ToEllipsoidal(
            GlobeGeodesy.Unproject(
                _heightmap.Meta.Origin.Easting + localDetPos.X,
                _heightmap.Meta.Origin.Northing + localDetPos.Y,
                localDetPos.Z));
        Vec3 detEcef = GlobeGeodesy.ToEcef(detGeo);
        globeResolver.ResolveDetonation(detEcef, detRadius, detExplosiveKg, detTick);
        if (globeState.GetCellTrackedCount(detCellX, detCellY) < 1)
        {
            field.DamageReader = _sessionDestructionState;
            Fail("Globe ECEF impact bridge produced zero damaged buildings.");
            return;
        }

        // Verify Reset() cleanup restores empty state & hash.
        lmState.Reset();
        if (lmState.ActiveCellCount != 0 || lmState.TotalTrackedBuildings != 0
            || lmState.TrackedLandmarkCount != 0 || lmState.StateHash() != _destructionEmptyHash)
        {
            field.DamageReader = _sessionDestructionState;
            Fail("WorldDestructionState.Reset() did not restore clean empty state.");
            return;
        }

        field.DamageReader = _sessionDestructionState;
        GD.Print(FormattableString.Invariant(
            $"[destruction-test] PASS cell=({detCellX},{detCellY}) rev={cellRev} tracked={tracked} light={lightCount} gutted={guttedCount} rubble={rubbleCount} fires={fireCount} overlays={renderDiag.OverlayInstanceCount} blocksWithMask={renderDiag.ResidentBlocksWithMask} fxEmitters={_structureDamageFx?.ActiveEmitterCount ?? 0} flyHighCrashed={flyHigh.Crashed} flyLowCrashed={flyLow.Crashed} hash={liveStateHash:X16} cellHash={liveCellHash:X16}"));
        _quitAfterInit = true;
        GetTree().Quit(0);
    }

    private void ScheduleStrikeShot(StrikeShotKind kind, int tick)
    {
        string file = kind switch
        {
            StrikeShotKind.Release => "release.jpg",
            StrikeShotKind.Falling => "falling.jpg",
            StrikeShotKind.Detonation => "detonation.jpg",
            StrikeShotKind.Closeup => "closeup.jpg",
            StrikeShotKind.Fading => "fading.jpg",
            _ => "aftermath.jpg",
        };
        _strikeShots.Add(new StrikeShot { Kind = kind, File = file, Tick = tick });
        GD.Print($"[strike-shots] scheduled {file} tick={tick}");
    }

    /// <summary>
    /// Sets the scripted camera for the next strike-test shot (spec 0011 S5b rework goal 2)
    /// in the half second before its tick, so the capture at the tick uses the framed view.
    /// </summary>
    private void UpdateStrikeShotCamera()
    {
        if (_strikeShotsDir is null || _strikeShots.Count == 0)
        {
            return;
        }
        _camPosOverride = null;
        _camTargetOverride = null;
        _camFovOverride = null;

        StrikeShot? next = null;
        for (int i = 0; i < _strikeShots.Count; i++)
        {
            StrikeShot s = _strikeShots[i];
            if (s.Captured)
            {
                continue;
            }

            if (next is null || s.Tick < next.Tick)
            {
                next = s;
            }
        }

        if (next is null || _tick < next.Tick - 120 || _tick > next.Tick + 20)
        {
            return;
        }

        switch (next.Kind)
        {
            case StrikeShotKind.Release:
                ComputeReleaseCamera();
                break;
            case StrikeShotKind.Falling:
                ComputeFallingCamera();
                break;
            case StrikeShotKind.Closeup:
                ComputeCloseupCamera();
                break;
            default:
                ComputeGroundCamera();
                break;
        }
    }

    private void ComputeReleaseCamera()
    {
        Vector3 planePos = SimBridge.ToGodot(_sim.State.Position, _renderOrigin);
        Basis basis = SimBridge.ToGodot(_sim.State.Orientation);
        // 13 m behind, 6 m below and 8 m to the right of the P-47, looking at the bomb
        // pair just after release so both 500 lb bombs read against the sky (a camera
        // directly on the tail axis sees them end-on and they disappear into the fuselage).
        Vector3 bombMid = planePos - Vector3.Up * 1.5f;
        if (_sim.Stores.FallingCount > 0)
        {
            Vec3 b0 = _sim.Stores.FallingPositionAt(0);
            Vec3 b1 = _sim.Stores.FallingCount > 1
                ? _sim.Stores.FallingPositionAt(1) : b0;
            bombMid = CombatRenderPosition((b0 + b1) * 0.5);
        }

        _camPosOverride = planePos + basis.Z * 13.0f + basis.X * 8.0f
            - Vector3.Up * 6.0f;
        _camTargetOverride = bombMid;
        _camFovOverride = 55.0f;
    }

    private void ComputeFallingCamera()
    {
        Vec3 b0 = _sim.Stores.FallingPositionAt(0);
        Vec3 b1 = _sim.Stores.FallingCount > 1 ? _sim.Stores.FallingPositionAt(1) : b0;
        Vec3 bombMid = new Vec3(
            (b0.X + b1.X) * 0.5, (b0.Y + b1.Y) * 0.5, (b0.Z + b1.Z) * 0.5);
        Vector3 bombG = CombatRenderPosition(bombMid);
        Vector3 clusterG = SimBridge.ToGodot(ClusterCenter(), _renderOrigin);
        // 17 m from the bomb pair (10 m abeam, 13 m astern, 5 m above), seen ~37 deg
        // off the tail so the AN-M64s are side-on (~23 px) with the ground cluster still
        // in the same frame. A 60 m abeam camera puts the cluster ~90 deg off the eye line.
        _camPosOverride = bombG + new Vector3(-10.0f, 5.0f, 13.0f);
        _camTargetOverride = clusterG + new Vector3(0.0f, 8.0f, 0.0f);
        _camFovOverride = 72.0f;
    }

    private void ComputeGroundCamera()
    {
        Vector3 clusterG = SimBridge.ToGodot(ClusterCenter(), _renderOrigin);
        // ~150 m from the cluster, 40 m up, from the south-east so the trucks are seen
        // three-quarter (length and width) rather than end-on. A 42 deg lens (screenshot
        // only) makes the 6 m trucks, the 13 m flash and the smoke column dominate.
        _camPosOverride = clusterG + new Vector3(70.0f, 40.0f, 140.0f);
        _camTargetOverride = clusterG + new Vector3(0.0f, 6.0f, 0.0f);
        _camFovOverride = 42.0f;
    }

    private void ComputeCloseupCamera()
    {
        Vector3 clusterG = SimBridge.ToGodot(ClusterCenter(), _renderOrigin);
        // ~60 m from the cluster, 22 m up, aimed at the lower-mid smoke column so both the
        // ground blast/dust base and the rising billowing plume fill the frame.
        _camPosOverride = clusterG + new Vector3(26.0f, 22.0f, 52.0f);
        _camTargetOverride = clusterG + new Vector3(0.0f, 18.0f, 0.0f);
        _camFovOverride = 46.0f;
    }

    private Vec3 ClusterCenter()
    {
        if (_missionTargets.Count == 0)
        {
            return new Vec3(906.0, 7150.0, 0.0);
        }

        double x = 0.0;
        double y = 0.0;
        double z = 0.0;
        for (int i = 0; i < _missionTargets.Count; i++)
        {
            Vec3 p = CombatGridPosition(_missionTargets[i].Position);
            x += p.X;
            y += p.Y;
            z += p.Z;
        }

        int n = _missionTargets.Count;
        return new Vec3(x / n, y / n, z / n);
    }

    private void UpdateStrikeShots()
    {
        for (int i = 0; i < _strikeShots.Count; i++)
        {
            StrikeShot s = _strikeShots[i];
            // Capture on the first frame at or after the shot tick (a frame hitch can make
            // the fixed step jump by two, so an exact-equality test would miss the shot).
            if (s.Captured || s.Tick > _tick)
            {
                continue;
            }

            s.Captured = true;
            string path = System.IO.Path.Combine(_strikeShotsDir!, s.File);
            Vector3 cam = _camera.GlobalPosition;
            string target = _camTargetOverride is { } t
                ? $"({t.X:F1},{t.Y:F1},{t.Z:F1})" : "(chase)";
            GD.Print($"[strike-shots] capture {s.File} tick={_tick} "
                + $"cam=({cam.X:F1},{cam.Y:F1},{cam.Z:F1}) target={target}");
            CaptureScreenshot(path, quit: false);
        }
    }

    // --- Defensive gunners: scripted fighter attack + framed captures (spec 0011 S2b) ---

    /// <summary>
    /// Flies the scripted curve-of-pursuit attack on the B-17G box (spec 0011 S2b goal 5).
    /// The controls are a pure function of the current state (like <see cref="RunStrikeTest"/>),
    /// so two runs are bit-identical. It also schedules the three framed captures (when
    /// <c>--gunner-shots</c> is set) and prints the per-mount report at the report tick.
    /// </summary>
}
