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
    private void RunGunnerTest()
    {
        if (_bombers.Count == 0)
        {
            return;
        }

        Bomber lead = _bombers[0];
        Vec3 toTarget = lead.Sim.State.Position - _sim.State.Position;
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double desiredHeading = DeterministicMath.Atan2(toTarget.X, toTarget.Y);
        double currentHeading = DeterministicMath.Atan2(forward.X, forward.Y);
        double headingError = NormalizeAngle(desiredHeading - currentHeading);
        double horizontal = DeterministicMath.Sqrt(
            toTarget.X * toTarget.X + toTarget.Y * toTarget.Y);
        double desiredPitch = DeterministicMath.Atan2(toTarget.Z, horizontal);
        double currentPitch = DeterministicMath.Atan2(
            forward.Z, DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double pitchError = desiredPitch - currentPitch;
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        _aileron = DeterministicMath.Clamp(
            (headingError * 1.2 - bank) * 1.4 - _sim.State.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        _elevator = DeterministicMath.Clamp(
            pitchError * 2.5 - _sim.State.AngularVelocityBody.Y * 0.5, -1.0, 1.0);
        _rudder = DeterministicMath.Clamp(
            headingError * 0.12 - _sim.State.AngularVelocityBody.Z * 0.30, -0.5, 0.5);
        _throttle = 1.0;

        if (_gunnerShotsDir is not null)
        {
            double range = toTarget.Length;
            if (!_gunnerBoxShotScheduled && range <= 900.0)
            {
                _gunnerBoxShotScheduled = true;
                ScheduleGunnerShot(GunnerShotKind.BoxFire, _tick + 30);
            }

            if (!_gunnerTailShotScheduled && range <= 350.0)
            {
                // 30 ticks (0.5 s) before the shot the fighter is ~350 m astern; the
                // scripted 150 m/s closure puts it 250-300 m astern at the shot tick.
                _gunnerTailShotScheduled = true;
                ScheduleGunnerShot(GunnerShotKind.TailFire, _tick + 30);
            }
        }

        if (!_gunnerReported && _gunnerReportTick >= 0 && _tick >= _gunnerReportTick)
        {
            ReportGunnerTest();
        }
    }

    private void ReportGunnerTest()
    {
        _gunnerReported = true;
        int mountCount = _gunnerMountHits.Length;
        int totalRounds = 0;
        var sb = new System.Text.StringBuilder();
        sb.Append("[gunner-test] per-mount rounds/hits (aggregate over the box):");
        for (int m = 0; m < mountCount; m++)
        {
            int rounds = 0;
            for (int i = 0; i < _bombers.Count; i++)
            {
                if (_bombers[i].Gunner is { } gunner)
                {
                    rounds += (gunner.MountInitialAmmo(m) - gunner.MountAmmo(m))
                        * gunner.MountGunCount(m);
                }
            }

            totalRounds += rounds;
            string name = _bombers[0].Gunner is { } g0 ? g0.MountName(m) : m.ToString();
            sb.Append($"\n  {name,-10} rounds={rounds,5} hits={_gunnerMountHits[m],4}");
        }

        double health = _playerTarget.Health;
        sb.Append($"\n[gunner-test] rounds={totalRounds} hits={_gunnerTotalHits} "
            + $"playerHealth={health:F1} deterministic");
        GD.Print(sb.ToString());
        _quitAfterInit = true;
        GetTree().Quit(_globe && _gunnerTotalHits == 0 ? 1 : 0);
    }

    private void TraceGunnerEncounter()
    {
        if (_bombers.Count == 0)
            return;

        Bomber lead = _bombers[0];
        int rounds = GunnerRoundsFired();
        Vec3 separation = lead.Sim.State.Position - _sim.State.Position;
        GD.Print(FormattableString.Invariant(
            $"[gunner-parity] tick={_tick} separation={separation} rounds={rounds} hits={_gunnerTotalHits} playerHealth={_playerTarget.Health:F1}"));
    }

    private void ReportGunnerGlobeGate()
    {
        Vec3 expectedSeparation = new(-32.857, -509.465, -34.386);
        const int expectedRounds = 3256;
        const int expectedHits = 15;
        int rounds = GunnerRoundsFired();
        Vec3 separation = _bombers[0].Sim.State.Position - _sim.State.Position;
        double separationError = (separation - expectedSeparation).Length;
        int roundDelta = System.Math.Abs(rounds - expectedRounds);
        bool pass = _globe
            && _gunnerTotalHits == expectedHits
            && roundDelta <= expectedRounds / 100
            && separationError <= 2.0;
        GD.Print(FormattableString.Invariant(
            $"[gunner-globe-gate] tick={_tick} rounds={rounds}/{expectedRounds} roundDelta={roundDelta} hits={_gunnerTotalHits}/{expectedHits} separationError={separationError:F3}m {(pass ? "PASS" : "FAIL")}"));
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

    private int GunnerRoundsFired()
    {
        int rounds = 0;
        foreach (Bomber bomber in _bombers)
        {
            if (bomber.Gunner is not { } gunner)
                continue;
            for (int mount = 0; mount < gunner.MountCount; mount++)
                rounds += (gunner.MountInitialAmmo(mount) - gunner.MountAmmo(mount))
                    * gunner.MountGunCount(mount);
        }
        return rounds;
    }

    private void TraceGunnerFine(int tick)
    {
        TraceGunnerFineState(tick, "player", _sim.State,
            new Vec3(_elevator, _aileron, _rudder));
        for (int i = 0; i < _bombers.Count; i++)
            TraceGunnerFineState(tick, $"bomber-{i}", _bombers[i].Sim.State, Vec3.Zero);
    }

    private static void TraceGunnerFineState(
        int tick, string entity, AircraftState state, Vec3 controls)
    {
        Vec3 p = state.Position;
        Vec3 v = state.VelocityEnu;
        Vec3 w = state.AngularVelocityBody;
        Quat q = state.Orientation;
        GD.Print(FormattableString.Invariant(
            $"[gunner-fine] tick={tick} entity={entity} p=({p.X:F15},{p.Y:F15},{p.Z:F15}) v=({v.X:F15},{v.Y:F15},{v.Z:F15}) q=({q.X:F15},{q.Y:F15},{q.Z:F15},{q.W:F15}) w=({w.X:F15},{w.Y:F15},{w.Z:F15}) control=({controls.X:F15},{controls.Y:F15},{controls.Z:F15})"));
    }

    private void ScheduleGunnerShot(GunnerShotKind kind, int tick)
    {
        string file = kind switch
        {
            GunnerShotKind.BoxFire => "box-fire.jpg",
            GunnerShotKind.TailFire => "tail-fire.jpg",
            _ => "hit.jpg",
        };
        _gunnerShots.Add(new GunnerShot { Kind = kind, File = file, Tick = tick });
        GD.Print($"[gunner-shots] scheduled {file} tick={tick}");
    }

    /// <summary>
    /// Sets the scripted camera for the next gunner shot in the half second before its tick
    /// (spec 0011 S2b goal 4), so the capture uses the framed view. The hit shot uses the
    /// chase camera (no override).
    /// </summary>
    private void UpdateGunnerShotCamera()
    {
        if (_gunnerShotsDir is null || _gunnerShots.Count == 0)
        {
            return;
        }
        _camPosOverride = null;
        _camTargetOverride = null;
        _camFovOverride = null;

        GunnerShot? next = null;
        for (int i = 0; i < _gunnerShots.Count; i++)
        {
            GunnerShot s = _gunnerShots[i];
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
            case GunnerShotKind.TailFire:
                ComputeGunnerTailCamera();
                break;
            case GunnerShotKind.BoxFire:
                ComputeGunnerBoxCamera();
                break;
        }
    }

    private void ComputeGunnerTailCamera()
    {
        if (_bombers.Count == 0)
        {
            return;
        }

        Vec3 lead = _bombers[0].Sim.State.Position;
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        // 30 m astern and 5 m above the attacking fighter, looking at the lead B-17G, so
        // the bomber fills a good part of the frame and the tail/top-turret tracers come
        // toward the eye (the fighter is 250-300 m astern at the shot tick). A 30 deg
        // vertical FOV (~51 deg horizontal at 16:9) makes the 31.6 m lead read at 250-300 m.
        Vec3 camSim = _sim.State.Position - forward * 30.0 + new Vec3(0.0, 0.0, 5.0);
        _camPosOverride = SimBridge.ToGodot(camSim, _renderOrigin);
        _camTargetOverride = SimBridge.ToGodot(lead, _renderOrigin);
        _camFovOverride = 30.0f;
    }

    private void ComputeGunnerBoxCamera()
    {
        if (_bombers.Count == 0)
        {
            return;
        }

        Bomber lead = _bombers[0];
        Vec3 right = lead.Sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 forward = lead.Sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 centroid = _bombers[0].Sim.State.Position;
        for (int i = 1; i < _bombers.Count; i++)
        {
            centroid += _bombers[i].Sim.State.Position;
        }

        centroid /= _bombers.Count;
        // 200 m to the box's right, 300 m forward and 60 m above it, looking at the box:
        // the 120 m x 170 m box fills the foreground (all six bombers) and the aft fighter
        // comes into the lower frame. The forward offset aligns the view with the
        // box-to-fighter line (a pure abeam camera puts the fighter ~64 deg off the eye
        // line) and the 60 m height brings the below-and-aft fighter up into the frame.
        Vec3 camSim = centroid + right * 200.0 + forward * 300.0 + new Vec3(0.0, 0.0, 60.0);
        _camPosOverride = SimBridge.ToGodot(camSim, _renderOrigin);
        _camTargetOverride = SimBridge.ToGodot(centroid, _renderOrigin);
        _camFovOverride = 82.0f;
    }

    private void UpdateGunnerShots()
    {
        for (int i = 0; i < _gunnerShots.Count; i++)
        {
            GunnerShot s = _gunnerShots[i];
            if (s.Captured || s.Tick > _tick)
            {
                continue;
            }

            s.Captured = true;
            string path = System.IO.Path.Combine(_gunnerShotsDir!, s.File);
            Vector3 cam = _camera.GlobalPosition;
            string target = _camTargetOverride is { } t
                ? $"({t.X:F1},{t.Y:F1},{t.Z:F1})" : "(chase)";
            GD.Print($"[gunner-shots] capture {s.File} tick={_tick} "
                + $"cam=({cam.X:F1},{cam.Y:F1},{cam.Z:F1}) target={target}");
            LogShotRects(s.Kind);
            CaptureScreenshot(path, quit: false);
        }
    }

    /// <summary>
    /// Logs the projected screen rectangle of every bomber (and the player) for a shot, so
    /// the framing is verifiable without image input (spec 0011 S2b rework goal 3): the
    /// centre, the pixel width/height from the type's span/height, and whether the centre
    /// is inside the camera frustum. <c>tail-fire</c> wants the lead large and centred;
    /// <c>box-fire</c> wants at least three bombers in frame.
    /// </summary>
    private void LogShotRects(GunnerShotKind kind)
    {
        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        GD.Print($"[gunner-shots] rect viewport={viewport.X:F0}x{viewport.Y:F0} kind={kind}");
        for (int i = 0; i < _bombers.Count; i++)
        {
            Vector3 world = _bombers[i].Visual.GlobalTransform.Origin;
            LogProjectedRect($"bomber{i}", world, 31.6f, 5.0f, viewport);
        }

        LogProjectedRect("fighter", _aircraft.GlobalTransform.Origin, 9.9f, 3.0f, viewport);
    }

    private void LogProjectedRect(string tag, Vector3 world, float spanM, float heightM, Vector2 viewport)
    {
        Vector3 cam = _camera.GlobalPosition;
        Vector3 forward = -_camera.GlobalTransform.Basis.Z;
        bool inFront = (world - cam).Dot(forward) > 0.0f;
        Vector3 right = _camera.GlobalTransform.Basis.X;
        Vector3 up = _camera.GlobalTransform.Basis.Y;
        Vector2 centre = _camera.UnprojectPosition(world);
        Vector2 left = _camera.UnprojectPosition(world - right * (spanM * 0.5f));
        Vector2 rightP = _camera.UnprojectPosition(world + right * (spanM * 0.5f));
        Vector2 top = _camera.UnprojectPosition(world + up * (heightM * 0.5f));
        Vector2 bottom = _camera.UnprojectPosition(world - up * (heightM * 0.5f));
        float w = Mathf.Abs(rightP.X - left.X);
        float h = Mathf.Abs(top.Y - bottom.Y);
        bool inFrustum = inFront && _camera.IsPositionInFrustum(world);
        bool onScreen = inFrustum
            && centre.X >= 0.0f && centre.X <= viewport.X
            && centre.Y >= 0.0f && centre.Y <= viewport.Y;
        GD.Print($"[gunner-shots] rect {tag} centre=({centre.X:F0},{centre.Y:F0}) "
            + $"size=({w:F0}x{h:F0}) inFront={inFront} inFrustum={inFrustum} onScreen={onScreen}");
    }

    private void DestroyFormationLeader()
    {
        if (_bomberFormation is null)
        {
            return;
        }

        int leader = _bomberFormation.LeaderIndex;
        if (leader < 0 || leader >= _bombers.Count)
        {
            _formationSafe = false;
            return;
        }

        _bombers[leader].Target.Health = 0.0;
        _bombers[leader].Sim.Health = 0.0;
    }

    private void UpdateFormationTestMetrics()
    {
        if (_bomberFormation is null || _formationTestFinished)
        {
            return;
        }

        int leader = _bomberFormation.LeaderIndex;
        if (_formationSuccessionSeconds < 0.0
            && _tick > 120 * 240
            && leader != _formationInitialLeader
            && leader >= 0)
        {
            _formationSuccessionSeconds = (_tick - 120 * 240) * PhysicsDt;
        }

        if (_tick % 60 == 0)
        {
            UpdateFormationSeparation();
        }

        if (_tick % 240 == 0)
        {
            double meanError = SampleFormationErrors();
            CheckFormationSafety();
            double reformLimit = string.Equals(
                _formationId, "stream", StringComparison.OrdinalIgnoreCase)
                ? 100.0
                : 25.0;
            if (_formationTrace)
            {
                TraceFormationMetrics();
            }

            if (_formationSuccessionSeconds >= 0.0
                && _formationReformedSeconds < 0.0
                && _bomberFormation.SuccessionSecondsRemaining <= 0.0
                && (_tick - 120 * 240) * PhysicsDt <= 60.0)
            {
                _formationReformedStableSamples = meanError <= reformLimit
                    ? _formationReformedStableSamples + 1
                    : 0;
                if (_formationReformedStableSamples >= 2)
                {
                    _formationReformedSeconds =
                        (_tick - 120 * 240) * PhysicsDt;
                    _formationReformedMeanError = meanError;
                }
            }

            if (_tick == 180 * 240 && _formationReformedSeconds < 0.0)
            {
                _formationReformedMeanError = meanError;
            }
        }

        if (_tick >= 210 * 240)
        {
            FinishFormationTest();
        }
    }

    private void UpdateFormationSeparation()
    {
        if (_bomberFormation is null)
        {
            return;
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Sim.Destroyed)
            {
                continue;
            }

            for (int j = i + 1; j < _bombers.Count; j++)
            {
                if (_bombers[j].Sim.Destroyed)
                {
                    continue;
                }

                double distance = _bombers[i].Globe is { } first && _bombers[j].Globe is { } second
                    ? GlobeNavigation.Displacement(first.PositionMsl, second.PositionMsl).Length
                    : (_bombers[i].Sim.State.Position - _bombers[j].Sim.State.Position).Length;
                if (distance < _formationMinimumSeparation)
                {
                    _formationMinimumSeparation = distance;
                    _formationMinimumSeparationSeconds = _tick * PhysicsDt;
                    _formationMinimumSeparationFirst = i;
                    _formationMinimumSeparationSecond = j;
                }
            }
        }
    }

    private void TraceFormationMetrics()
    {
        if (_bomberFormation is null)
        {
            return;
        }

        var line = new StringBuilder(1024);
        line.Append("[formation-trace] t=")
            .Append((_tick * PhysicsDt).ToString("F1", CultureInfo.InvariantCulture))
            .Append(" leader=")
            .Append(_bomberFormation.LeaderIndex)
            .Append(" bank=")
            .Append((_bomberFormation.LeaderDesiredBankRad
                * 180.0 / DeterministicMath.Pi)
                .ToString("F2", CultureInfo.InvariantCulture));
        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Sim.Destroyed)
            {
                line.Append(" m").Append(i).Append("=lost");
                continue;
            }

            double nearest = double.MaxValue;
            int nearestMember = -1;
            for (int j = 0; j < _bombers.Count; j++)
            {
                if (i == j || _bombers[j].Sim.Destroyed)
                {
                    continue;
                }

                double distance = (
                    _bombers[i].Sim.State.Position
                    - _bombers[j].Sim.State.Position).Length;
                if (distance < nearest)
                {
                    nearest = distance;
                    nearestMember = j;
                }
            }

            line.Append(" m").Append(i)
                .Append(":s").Append(_bomberFormation.SlotIndexFor(i))
                .Append(":e")
                .Append(_bomberFormation.StationErrorFor(i)
                    .ToString("F1", CultureInfo.InvariantCulture))
                .Append(":v")
                .Append(_bombers[i].Sim.State.VelocityEnu.Length
                    .ToString("F1", CultureInfo.InvariantCulture))
                .Append(":th")
                .Append(_bomberControls[i].Throttle
                    .ToString("F2", CultureInfo.InvariantCulture))
                .Append(":n").Append(nearestMember)
                .Append(":d").Append(nearest.ToString("F1", CultureInfo.InvariantCulture));
        }

        GD.Print(line.ToString());
    }

    private double SampleFormationErrors()
    {
        if (_bomberFormation is null)
        {
            return double.MaxValue;
        }

        double sum = 0.0;
        int count = 0;
        double bank = DeterministicMath.Abs(
            _bomberFormation.LeaderDesiredBankRad);
        double seconds = _tick * PhysicsDt;
        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Sim.Destroyed)
            {
                continue;
            }

            double error = _bomberFormation.StationErrorFor(i);
            if (i == _bomberFormation.LeaderIndex)
            {
                continue;
            }

            sum += error;
            count++;
            if (seconds >= 60.0 && seconds < 120.0
                && bank < 2.0 * DeterministicMath.DegToRad
                && _formationLevelErrorCount < _formationLevelErrors.Length)
            {
                _formationLevelErrors[_formationLevelErrorCount++] = error;
            }
            else if (seconds >= 60.0 && seconds < 120.0
                && bank >= 2.0 * DeterministicMath.DegToRad
                && _formationTurnErrorCount < _formationTurnErrors.Length)
            {
                _formationTurnErrors[_formationTurnErrorCount++] = error;
            }
        }

        return count > 0 ? sum / count : double.MaxValue;
    }

    private void CheckFormationSafety()
    {
        if (_bomberDefinition is null)
        {
            _formationSafe = false;
            return;
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber bomber = _bombers[i];
            if (bomber.Sim.Destroyed)
            {
                continue;
            }

            double agl = bomber.Sim.State.Position.Z - _ground.HeightAt(
                bomber.Sim.State.Position.X, bomber.Sim.State.Position.Y);
            _formationMinimumAgl = System.Math.Min(_formationMinimumAgl, agl);
            _formationMaximumAlphaDeg = System.Math.Max(
                _formationMaximumAlphaDeg,
                DeterministicMath.Abs(bomber.Sim.Telemetry.AlphaRad)
                    * 180.0 / DeterministicMath.Pi);
            if (agl < 300.0
                || DeterministicMath.Abs(bomber.Sim.Telemetry.AlphaRad)
                    >= _bomberDefinition.AlphaStallRad
                || bomber.Sim.Crashed)
            {
                _formationSafe = false;
            }
        }
    }

    private void FinishFormationTest()
    {
        if (_bomberFormation is null || _formationTestFinished)
        {
            return;
        }

        _formationTestFinished = true;
        double levelMean = Mean(_formationLevelErrors, _formationLevelErrorCount);
        double levelP95 = Percentile95(
            _formationLevelErrors, _formationLevelErrorCount);
        double turnP95 = Percentile95(
            _formationTurnErrors, _formationTurnErrorCount);
        double averageFrameMs = _formationFrameCount > 0
            ? _formationFrameMsTotal / _formationFrameCount
            : double.NaN;
        bool stream = string.Equals(
            _formationId, "stream", StringComparison.OrdinalIgnoreCase);
        double levelMeanLimit = stream ? 50.0 : 15.0;
        double levelP95Limit = stream ? 120.0 : 35.0;
        double turnP95Limit = stream ? 100.0 : 60.0;
        double reformLimit = stream ? 100.0 : 25.0;
        bool pass = levelMean <= levelMeanLimit
            && levelP95 <= levelP95Limit
            && turnP95 <= turnP95Limit
            && _formationMinimumSeparation
                >= _bomberFormation.MinimumSeparationMeters
            && _formationSuccessionSeconds >= 0.0
            && _formationSuccessionSeconds <= 1.0
            && _formationReformedSeconds >= 0.0
            && _formationReformedSeconds <= 60.0
            && _formationReformedMeanError <= reformLimit
            && _formationSafe;
        GD.Print(
            $"[formation-test] formation={_formationId} type={_formationTypeId} "
            + $"size={_bombers.Count} levelMean={levelMean:F2}m "
            + $"levelP95={levelP95:F2}m turnP95={turnP95:F2}m "
            + $"minSeparation={_formationMinimumSeparation:F2}m "
            + $"closestPair={_formationMinimumSeparationFirst}/"
            + $"{_formationMinimumSeparationSecond} at "
            + $"{_formationMinimumSeparationSeconds:F1}s "
            + $"succession={_formationSuccessionSeconds:F3}s "
            + $"reformedMean={_formationReformedMeanError:F2}m "
            + $"reformedAt={_formationReformedSeconds:F1}s "
            + $"safe={_formationSafe} avgFrameMs={averageFrameMs:F2} "
            + $"minAgl={_formationMinimumAgl:F1}m "
            + $"maxAlpha={_formationMaximumAlphaDeg:F2}deg "
            + $"pass={pass}");
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

    private static double Mean(double[] values, int count)
    {
        if (count == 0)
        {
            return double.PositiveInfinity;
        }

        double sum = 0.0;
        for (int i = 0; i < count; i++)
        {
            sum += values[i];
        }

        return sum / count;
    }

    private static double Percentile95(double[] values, int count)
    {
        if (count == 0)
        {
            return double.PositiveInfinity;
        }

        System.Array.Sort(values, 0, count);
        int index = (int)(0.95 * (count - 1));
        return values[index];
    }

}
