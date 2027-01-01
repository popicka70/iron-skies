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
    /// <summary>
    /// Updates aircraft poses, cockpit/exterior visuals, contrails, weather, visibility FX,
    /// camera, and audio once per rendered frame (spec 0042 S2; also called cleanly at the
    /// end of headless fast-forward bursts).
    /// </summary>
    private void SyncVisualsAndCameraForFrame(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("sync-visuals");
        long poseStart = PerfTrace.GlobeStages ? Stopwatch.GetTimestamp() : 0;
        UpdateRenderOrigin();
        ApplyRenderPoseForFrame();
        Controls playerControls = _lastPlayerControls;

        Transform3D playerXform = SimBridge.ToGodot(
            _viewOrientation, _viewPosition, _renderOrigin);
        _aircraft.GlobalTransform = playerXform;
        if (PerfTrace.GlobeStages)
            PerfTrace.AddPose(Stopwatch.GetElapsedTime(poseStart).TotalMilliseconds);

        double relHumidity;
        double? ambientTempK = null;
        double tempOffsetC = _weatherPreset?.SurfaceTemperatureOffsetC ?? 0.0;
        if (_weatherPreset is not null && _weatherPreset.Varies)
        {
            WeatherSample wxSample = WeatherPresetDiscovery.SampleAtObserver(
                _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _tick * PhysicsDt, _globeFlight);
            relHumidity = _humidityOverride >= 0.0
                ? _humidityOverride
                : FleetContrailModel.EstimateHumidity(in wxSample, _weatherPreset.Name);
            ambientTempK = wxSample.TemperatureK;
        }
        else
        {
            relHumidity = _humidityOverride >= 0.0
                ? _humidityOverride
                : FleetContrailModel.EstimateHumidity(_weatherPreset);
        }

        _fleetContrails?.BeginFrame(
            delta, _renderOrigin, relHumidity, ambientTempK, tempOffsetC, _sun);
        using (PerfTrace.Span("player-visual")) _aircraft.UpdateFrom(_sim, delta, playerControls,
            _globeFlight is { } navigationFlight ? navigationFlight.TrueHeading / GlobeGeodesy.Degrees : null,
            _playerTarget,
            relHumidity);
        _aircraft.UpdateCrewStationAnimation(_playerGunner, delta);
        SyncBombingBayAndDiveBrakeVisuals(delta);
        _fleetContrails?.UpdateAircraft(_sim, _aircraft, _renderOrigin, playerXform);
        using (PerfTrace.Span("ground-contact")) _aircraft.UpdateGroundContact(_ground, _renderOrigin, _sim.State.Position, _sim.GearPosition);
        UpdateStrikeTrucks();
        long storeAllocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
        _storeVisual.Update(
            _sim, _aircraft.GlobalTransform, _renderOrigin, delta,
            _storeHud.StationRemaining);
        UpdateExplosionsAndDestructionVisuals(delta, relHumidity);
        if (_allocProbeRecording)
        {
            _allocProbeFrameVisualCombatBytes += GC.GetAllocatedBytesForCurrentThread() - storeAllocStart;
        }
        if (AircraftVisual.UsesShowcaseCombatFx(_definition.Id))
        {
            _playerSmoke.Update(0.0, 0.0);
        }
        else
        {
            _playerSmoke.Update(_sim.Damage.Smoke, _sim.Damage.Fire);
        }

        foreach (Enemy enemy in _enemies)
        {
            if (AircraftVisual.UsesShowcaseCombatFx(enemy.Sim.Definition.Id))
            {
                enemy.Smoke.Update(0.0, 0.0);
            }
            else
            {
                enemy.Smoke.Update(enemy.Sim.Damage.Smoke, enemy.Sim.Damage.Fire);
            }
            Transform3D enemyXform = EvaluateAiTransform(in enemy.Pose, enemy.Sim);
            enemy.Visual.GlobalTransform = enemyXform;
            enemy.Visual.UpdateFrom(enemy.Sim, delta, damageTarget: enemy.Target, relativeHumidity: relHumidity);
            _fleetContrails?.UpdateAircraft(enemy.Sim, enemy.Visual, _renderOrigin, enemyXform);
            enemy.Visual.Visible = !enemy.Sim.Destroyed
                || enemy.Sim.State.Position.Z > _heightmap.HeightAt(
                    enemy.Sim.State.Position.X, enemy.Sim.State.Position.Y) + 2.0;
            enemy.Visual.UpdateGroundContact(
                _ground, _renderOrigin, enemy.Sim.State.Position, enemy.Sim.GearPosition);
        }

        foreach (Bomber bomber in _bombers)
        {
            if (AircraftVisual.UsesShowcaseCombatFx(bomber.Sim.Definition.Id))
            {
                bomber.Smoke.Update(0.0, 0.0);
            }
            else
            {
                bomber.Smoke.Update(bomber.Sim.Damage.Smoke, bomber.Sim.Damage.Fire);
            }
            Transform3D bomberXform = EvaluateAiTransform(in bomber.Pose, bomber.Sim);
            bomber.Visual.GlobalTransform = bomberXform;
            bomber.Visual.UpdateFrom(bomber.Sim, delta, damageTarget: bomber.Target, relativeHumidity: relHumidity);
            bomber.Visual.UpdateCrewStationAnimation(bomber.Gunner, delta);
            _fleetContrails?.UpdateAircraft(bomber.Sim, bomber.Visual, _renderOrigin, bomberXform);
            bomber.Visual.Visible = !bomber.Sim.Destroyed
                || bomber.Sim.State.Position.Z > _heightmap.HeightAt(
                    bomber.Sim.State.Position.X, bomber.Sim.State.Position.Y) + 2.0;
            bomber.Visual.UpdateGroundContact(
                _ground, _renderOrigin, bomber.Sim.State.Position, bomber.Sim.GearPosition);
        }

        foreach (Wingman wingman in _wingmen)
        {
            if (AircraftVisual.UsesShowcaseCombatFx(wingman.Sim.Definition.Id))
            {
                wingman.Smoke.Update(0.0, 0.0);
            }
            else
            {
                wingman.Smoke.Update(wingman.Sim.Damage.Smoke, wingman.Sim.Damage.Fire);
            }
            Transform3D wingmanXform = EvaluateAiTransform(in wingman.Pose, wingman.Sim);
            wingman.Visual.GlobalTransform = wingmanXform;
            wingman.Visual.UpdateFrom(wingman.Sim, delta, damageTarget: wingman.Target, relativeHumidity: relHumidity);
            _fleetContrails?.UpdateAircraft(wingman.Sim, wingman.Visual, _renderOrigin, wingmanXform);
            wingman.Visual.Visible = !wingman.Sim.Destroyed
                || wingman.Sim.State.Position.Z > _heightmap.HeightAt(
                    wingman.Sim.State.Position.X, wingman.Sim.State.Position.Y) + 2.0;
            wingman.Visual.UpdateGroundContact(
                _ground, _renderOrigin, wingman.Sim.State.Position, wingman.Sim.GearPosition);
        }
        SyncLivingWorldAirVisuals((float)delta, relHumidity);
        using (PerfTrace.Span("contrails")) _fleetContrails?.EndFrame();

        _hud.Visible = HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible);
        _keyLegend.Visible = _hudVisible
            && _cameraMode == CameraMode.Cockpit
            && !(_inGameMenu is { IsOpen: true })
            && !GetTree().Paused;
        if (!_hudVisible)
        {
            _message.Visible = false;
            _compassPanel.Visible = false;
            _enginePanel.Visible = false;
            _telemetryGraphPanel.Visible = false;
            _visualCaptionsPanel.Visible = false;
            if (_kneeboardPanel is not null)
            {
                _kneeboardPanel.Visible = false;
            }
            if (_cinemaCameraBadge is not null)
            {
                _cinemaCameraBadge.Visible = false;
            }
            HideBombingOverlays();
            HideGunnerSightOverlay();
            HideCrewSchematicOverlay();
        }
        _viewRange.Tick(delta);
        if (_renderOrigin.Globe is { } rangeGlobe)
        {
            _clouds?.SetOuterRange(
                rangeGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
        }

        if (_headlessFastForward)
        {
            UpdateWorldStreamerFocus();
        }

        UpdateFlakAndSearchlightFx(delta);

        poseStart = PerfTrace.GlobeStages ? Stopwatch.GetTimestamp() : 0;
        UpdateCamera(delta);
        GraphicsQualityApplier.FitFirstShadowCascade(
            _sun, _moon, IsInteriorCrewStationMode(_cameraMode),
            _camera.GlobalPosition.DistanceTo(_aircraft.GlobalPosition), _definition.WingSpanM);
        UpdateBombingOverlays();
        UpdateCrewSchematicOverlay(delta);
        if (PerfTrace.GlobeStages)
            PerfTrace.AddPose(Stopwatch.GetElapsedTime(poseStart).TotalMilliseconds);

        bool inInteriorStation = IsInteriorCrewStationMode(_cameraMode) && _audioFlybyCamEnu is null;
        double stationCanopyOpen = _cameraMode == CameraMode.Cockpit
            ? _aircraft.CanopyOpenFraction
            : (IsActiveStationOpenSlipstream() ? 1.0 : 0.0);
        using (PerfTrace.Span("weather")) _weatherVisual?.Update(
            _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _globeFlight,
            _weatherSessionSeed, _tick * PhysicsDt * _weatherShowRate, delta, _camera,
            inInteriorStation,
            stationCanopyOpen);
        long visFxAllocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
        UpdateAircraftVisibilityFx();
        if (_allocProbeRecording)
        {
            _allocProbeFrameVisualCombatBytes += GC.GetAllocatedBytesForCurrentThread() - visFxAllocStart;
        }

        if (_pilotGVisionOverlay is not null)
        {
            double normalG = _demoGLoadOverride ?? _sim.Telemetry.LoadFactorG;
            bool inCockpit = _cameraMode == CameraMode.Cockpit && _audioFlybyCamEnu is null;
            AirframeDamageState af = _sim.AirframeDamage;
            bool pilotInjured = af.Pilot != PilotCondition.Ok;
            _pilotGVisionOverlay.Step(
                normalG, delta, inCockpit, pilotInjured,
                af.PilotHealth, af.PilotPainShock, af.IsPilotBleeding);
        }

        if (_sortieDebriefPanel is not null && !GetTree().Paused && !_replaying)
        {
            UpdateSortieDebrief(delta);
        }

        if (_demoStrafeImpactsMode is not null && !ShouldSuppressDemoStrafeImpacts())
        {
            UpdateDemoStrafeImpacts();
        }

        if (_detonationShowcaseDir is not null || _detonationBench)
        {
            UpdateDetonationShowcase();
        }
        if (_damageShowcaseDir is not null)
        {
            UpdateDamageShowcase();
        }

        UpdateAudioFromScene(delta);
        UpdateLivingWorldVisuals(delta);
    }

    private void UpdateWorldStreamerFocus()
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("streamer-focus");
        if (_sim is null || _lastFocusUpdateTick == _tick)
        {
            return;
        }

        _lastFocusUpdateTick = _tick;
        double focusE = _detonationShowcaseFocusOverride?.X ?? _sim.State.Position.X;
        double focusN = _detonationShowcaseFocusOverride?.Y ?? _sim.State.Position.Y;
        double focusAlt = _detonationShowcaseFocusOverride?.Z ?? _sim.State.Position.Z;
        _terrain.SetFocus(_detonationShowcaseFocusOverride is { } detFocus
            ? SimBridge.ToGodot(detFocus)
            : (_lwShowcaseHasTerrainFocus
                ? new Vector3((float)_lwShowcaseTerrainFocusE, 0.0f, (float)-_lwShowcaseTerrainFocusN)
                : SimBridge.ToGodot(_sim.State.Position)));
        long osmStart = Stopwatch.GetTimestamp();
        _osm.SetFocus(focusE, focusN);
        _forests.SetFocus(focusE, focusN, focusAlt);
        _structures.SetFocus(focusE, focusN);
        _structureDamageFx?.SetFocus(focusE, focusN);
        if (_damHydrologyRenderer is not null)
        {
            _damHydrologyRenderer.EnsureNear(focusE, focusN);
            Vector3 sunDir = _sun is not null ? _sun.GlobalTransform.Basis.Z.Normalized() : new Vector3(0.4f, 0.7f, -0.5f);
            Color sunCol = _sun is not null ? _sun.LightColor : Colors.White;
            _damHydrologyRenderer.Update(GetProcessDeltaTime(), sunDir, sunCol);
        }
        _airfields.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        if ((_groundClutter is { Enabled: true } || _alpineOutcrops is { Enabled: true }) && _camera is not null)
        {
            double ce, cn, calt;
            if (_renderOrigin.Globe is { } clutterGlobe)
            {
                IronSkies.FlightModel.Math.Vec3 grid = clutterGlobe.GridPosition(_camera.GlobalPosition);
                ce = grid.X;
                cn = grid.Y;
                calt = grid.Z;
            }
            else
            {
                Vector3 cp = _camera.GlobalPosition;
                ce = _renderOrigin.AbsoluteEast(cp.X);
                cn = _renderOrigin.AbsoluteNorth(cp.Z);
                calt = cp.Y;
            }
            _groundClutter?.UpdateFocus(ce, cn, calt);
            if (_alpineOutcrops is { Enabled: true })
            {
                if (_sun is not null)
                {
                    float sunElev = MathF.Asin(Math.Clamp(_sun.GlobalTransform.Basis.Z.Y, -1.0f, 1.0f)) * (180.0f / MathF.PI);
                    _alpineOutcrops.SetLighting(sunElev);
                }
                _alpineOutcrops.UpdateFocus(ce, cn, calt);
            }
        }
        double osmMilliseconds =
            (Stopwatch.GetTimestamp() - osmStart) * 1000.0 / Stopwatch.Frequency;
        if (osmMilliseconds > 16.0)
        {
            GD.Print($"[stream] OSM focus update {osmMilliseconds:0.0} ms");
        }
    }

    private double _injectStallMs;
    private bool _injectStallFired;
    private long _injectStallStartTs;

    public override void _Process(double delta)
    {
        if (_quitAfterInit)
        {
            return;
        }

        if (!TickQuitAndGlobeProfile(delta))
        {
            return;
        }

        TickPostLoadCollection(delta);
        if (_injectStallMs > 0.0 && !_injectStallFired)
        {
            if (_injectStallStartTs == 0L)
            {
                _injectStallStartTs = Stopwatch.GetTimestamp();
            }
            else if (Stopwatch.GetElapsedTime(_injectStallStartTs).TotalSeconds >= 12.0)
            {
                _injectStallFired = true;
                long stallStart = Stopwatch.GetTimestamp();
                while (Stopwatch.GetElapsedTime(stallStart).TotalMilliseconds < _injectStallMs)
                {
                }
                GD.Print(FormattableString.Invariant(
                    $"[inject-stall] injected={_injectStallMs:F2}ms actual={Stopwatch.GetElapsedTime(stallStart).TotalMilliseconds:F2}ms t=12.0s"));
            }
        }

        if (_allocProbe)
        {
            BeginAllocProbeFrame();
        }
        PerfTrace.MarkFrameStart(delta);
        PerfTrace.LogSlowFrame(delta * 1000.0);
        StreamBudget.BeginFrame();
        PerfTrace.BeginFrame();
        SlicedTexture.Step();
        if (!_headlessFastForward && _mapEditor is not { IsEditing: true })
        {
            double visualDelta = Math.Clamp(delta, 0.0, 0.1);
            long visAllocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
            SyncVisualsAndCameraForFrame(visualDelta);
            if (_allocProbeRecording)
            {
                _allocProbeFrameVisualAllBytes += GC.GetAllocatedBytesForCurrentThread() - visAllocStart;
            }
            long streamAllocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
            UpdateWorldStreamerFocus();
            if (_allocProbeRecording)
            {
                _allocProbeFrameStreamersBytes += GC.GetAllocatedBytesForCurrentThread() - streamAllocStart;
            }
        }

        long hudAllocStart = _allocProbeRecording ? GC.GetAllocatedBytesForCurrentThread() : 0L;
        TickPerfMonitorsAndBoxes(delta);

        _graphLastFrameMs = delta * 1000.0;
        if (_graphLastFrameMs > _graphMaxFrameMs)
        {
            _graphMaxFrameMs = _graphLastFrameMs;
        }

        EmitTelemetry(delta);

        // The HUD is not a hot path: update it at 10 Hz and reuse one builder.
        _captionDeltaAccum += delta;
        _hudTimer += delta;
        if (_hudTimer >= 0.1)
        {
            double hudDelta = _hudTimer;
            _hudTimer = 0.0;
            UpdateHudBannersAndScreenshots(hudDelta);
        }
        if (_allocProbeRecording)
        {
            _allocProbeFrameHudBytes += GC.GetAllocatedBytesForCurrentThread() - hudAllocStart;
        }
        if (_allocProbe)
        {
            EndAllocProbeFrame();
        }
    }

    private bool TickQuitAndGlobeProfile(double delta)
    {

        // --quit-after <s>: wall-clock quit so a headless probe of a normal sortie
        // ends cleanly (the test flags quit on their own verdict). Default off.
        if (_quitAfterSeconds > 0.0 || _globeProfileFrames is not null)
        {
            double elapsed = delta;
            if (_globeProfileFrames is not null)
            {
                long now = Stopwatch.GetTimestamp();
                elapsed = _globeProfileTimestamp == 0 ? 0 :
                    Stopwatch.GetElapsedTime(_globeProfileTimestamp, now).TotalSeconds;
                _globeProfileTimestamp = now;
            }
            _quitAfterElapsed += elapsed;
            if (_quitAfterElapsed >= 1.0)
            {
                _globeProfileFrames?.Add(elapsed * 1000);
                if (PerfTrace.GlobeStages)
                    PerfTrace.SampleGlobeStages(GetViewport().GetViewportRid());
            }
            if (_quitAfterSeconds > 0 && _quitAfterElapsed >= _quitAfterSeconds)
            {
                PrintGlobeProfile();
                GD.Print($"[quit-after] {_quitAfterElapsed:F1} s elapsed; quitting");
                _mapEditor?.FlushOnExit();
                if (_mapEditorShowcase)
                {
                    _mapEditor?.Model.MarkSaved();
                }
                _sessionPersistence?.FlushAndClose(_tick * PhysicsDt, (uint)_tick, _backupSessionDest);
                _quitAfterInit = true;
                GetTree().Quit();
                return false;
            }
        }

        return true;
    }

    private bool TickBenchmarkMode(double delta)
    {

        if (_benchmarkMode)
        {
            long now = Stopwatch.GetTimestamp();
            double frameMs = _benchmarkLastTimestamp == 0
                ? delta * 1000.0
                : Stopwatch.GetElapsedTime(_benchmarkLastTimestamp, now).TotalMilliseconds;
            _benchmarkLastTimestamp = now;
            double dtSec = frameMs / 1000.0;
            if (_benchmarkWarmupElapsed < _benchmarkWarmupSeconds)
            {
                _benchmarkWarmupElapsed += dtSec;
            }
            else
            {
                _benchmarkMeasureElapsed += dtSec;
                _benchmarkWindow.RecordFrame(frameMs);
                if (_benchmarkMeasureElapsed >= _benchmarkSeconds || _benchmarkWindow.IsFull)
                {
                    BenchmarkSummary summary = _benchmarkWindow.ComputeSummary();
                    GD.Print(string.Format(
                        CultureInfo.InvariantCulture,
                        "[benchmark] preset={0} frames={1} min_ms={2:F2} mean_ms={3:F2} p50_ms={4:F2} p95_ms={5:F2} p99_ms={6:F2} max_ms={7:F2} fps={8:F1}",
                        GraphicsQualityModel.ToConfigString(GameSettings.GraphicsQuality),
                        summary.FrameCount,
                        summary.MinMs,
                        summary.MeanMs,
                        summary.P50Ms,
                        summary.P95Ms,
                        summary.P99Ms,
                        summary.MaxMs,
                        summary.EffectiveFps));
                    _quitAfterInit = true;
                    GetTree().Quit(0);
                    return false;
                }
            }
        }

        return true;
    }

    private bool TickTraversalTest()
    {

        if (_traversalTest)
        {
            long now = Stopwatch.GetTimestamp();
            if (_traversalWarmupFrames < 3)
            {
                _traversalWarmupFrames++;
                _traversalLastTimestamp = now;
                _traversalRecordedDistance = _traversalDistanceMeters;
            }
            else if (_traversalLastTimestamp == 0)
            {
                _traversalLastTimestamp = now;
                _traversalRecordedDistance = _traversalDistanceMeters;
            }
            else
            {
                double frameMs = Stopwatch.GetElapsedTime(_traversalLastTimestamp, now).TotalMilliseconds;
                _traversalLastTimestamp = now;
                double distDelta = Math.Max(0.0, _traversalDistanceMeters - _traversalRecordedDistance);
                _traversalRecordedDistance = _traversalDistanceMeters;
                var queues = new StreamingQueueDepths(
                    _terrain.PendingChunkCount,
                    _structures.PendingCount,
                    _forests.PendingCount,
                    _terrain.PendingWaterCount,
                    _terrain.PendingOrthoCount);
                _traversalModel.RecordSample(frameMs, distDelta, frameMs * 0.001, in queues);
                if (_traversalModel.TotalDistanceMeters >= _traversalKm * 1000.0)
                {
                    _structuresFinished = true;
                }
            }

            if (_structuresFinished && !_traversalReported)
            {
                _traversalReported = true;
                TraversalSummary summary = _traversalModel.ComputeSummary(
                    targetDistanceMeters: _traversalKm * 1000.0);
                GD.Print(string.Format(
                    CultureInfo.InvariantCulture,
                    "[traversal] theatre={0} globe={1} dist_km={2:F2} duration_s={3:F1} frames={4} fps={5:F1} min_ms={6:F2} mean_ms={7:F2} p50_ms={8:F2} p95_ms={9:F2} p99_ms={10:F2} max_ms={11:F2} hitches_16ms={12} hitches_33ms={13} hitches_50ms={14} peak_chunks={15} peak_struct={16} peak_forest={17} peak_water={18} peak_ortho={19} pass={20}",
                    _heightmap.Meta.Id,
                    _globe,
                    summary.TotalDistanceKm,
                    summary.DurationSeconds,
                    summary.FrameCount,
                    summary.EffectiveFps,
                    summary.MinMs,
                    summary.MeanMs,
                    summary.P50Ms,
                    summary.P95Ms,
                    summary.P99Ms,
                    summary.MaxMs,
                    summary.Hitches16Ms,
                    summary.Hitches33Ms,
                    summary.Hitches50Ms,
                    summary.PeakPendingChunks,
                    summary.PeakPendingStructures,
                    summary.PeakPendingForests,
                    summary.PeakPendingWater,
                    summary.PeakPendingOrtho,
                    summary.Passed));
                _quitAfterInit = true;
                GetTree().Quit(summary.Passed ? 0 : 1);
                return false;
            }
        }

        return true;
    }

    private void TickPerfMonitorsAndBoxes(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("monitors");

        // Strike-test shots must be checked every frame, before the 10 Hz HUD early-return.
        if (_strikeShotsDir is not null)
        {
            UpdateStrikeShots();
        }

        // Gunner-test shots (spec 0011 S2b) are checked every frame too.
        if (_gunnerShotsDir is not null)
        {
            UpdateGunnerShots();
        }

        // The player hit flash (a gunner round hit the player) fades over a few frames.
        // Guarded: it is not built with --gunner-no-visuals.
        if (_playerHitFlash is not null)
        {
            if (_playerHitFlashTimer > 0.0)
            {
                _playerHitFlashTimer -= delta;
                _playerHitFlash.Visible = _playerHitFlashTimer > 0.0;
            }
            else if (_playerHitFlash.Visible)
            {
                _playerHitFlash.Visible = false;
            }
        }

        // Rework goal 1: [perf] once a second in the gunner test — the steady-state frame
        // time, the tracer/flash counts and the draw calls, so the gunner visuals' cost is
        // measurable (run with and without --gunner-no-visuals for the comparison).
        if (_gunnerTest)
        {
            _perfFrameSumMs += delta * 1000.0;
            _perfFrameCount++;
            _perfTimer += delta;
            if (_perfTimer >= 1.0)
            {
                double avg = _perfFrameSumMs / _perfFrameCount;
                int drawCalls = (int)Performance.GetMonitor(
                    Performance.Monitor.RenderTotalDrawCallsInFrame);
                // Stream-stall diagnostic: main-thread process time (all _Process
                // callbacks) vs the frame delta. When frameMs is 33 but processMs is
                // ~6 the frame is GPU/vsync-bound, not main-thread streaming.
                double processMs = Performance.GetMonitor(
                    Performance.Monitor.TimeProcess) * 1000.0;
                GD.Print($"[perf] frameMs={avg:F2} processMs={processMs:F2} "
                    + $"tracers={_combat.TracerCount} "
                    + $"flashes={_gunnerVisual.ActiveFlashCount} drawCalls={drawCalls}");
                _perfTimer = 0.0;
                _perfFrameSumMs = 0.0;
                _perfFrameCount = 0;
            }
        }

        // Render-stall: sample the five pipeline-compilation monitors every frame and
        // log the per-second sum/max next to the frame time. A 33 ms frame that lines up
        // with a non-zero pipeline count is a first-use pipeline compile (the orchestrator
        // hypothesis); a zero count with the stall still present rules it out. The
        // monitors are RenderingServer-wide, so this also covers the second spawn.
        if (PerfTrace.Enabled)
        {
            SamplePipelineMonitors(delta);
        }

        // Render-stall: one extra ResetFlight (a second spawn at the same point) after
        // --perf-respawn seconds, so the same spawn runs twice in one process.
        if (_perfRespawnAt > 0.0 && !_perfRespawnDone)
        {
            _perfRespawnTimer += delta;
            if (_perfRespawnTimer >= _perfRespawnAt)
            {
                _perfRespawnDone = true;
                GD.Print($"[perf-respawn] second spawn at {_perfRespawnTimer:F1} s");
                ResetFlight();
            }
        }

        // --perf-box measurement scene (spec 0011 W2-09 follow-up): once a second log the
        // draw calls, the mean frame time and the mean fixed-step sim cost, then quit after
        // the requested duration. The escorts follow the leader so the 36 + 16 mix stays in
        // the same LOD band. Draw calls are read from the previous frame (the same monitor
        // the gunner [perf] line uses), so a real GPU window is required.
        if (_perfBox)
        {
            UpdatePerfEscorts();
            _perfBoxFrameSumMs += delta * 1000.0;
            _perfBoxFrameCount++;
            _perfBoxTimer += delta;
            _perfBoxElapsed += delta;
            if (_perfBoxTimer >= 1.0)
            {
                if (!_perfBoxSurfacesLogged)
                {
                    _perfBoxSurfacesLogged = true;
                    // Match the terrain-free gallery the 2,877 figure was measured in: hide
                    // the streamed terrain/forest/OSM meshes (the sim keeps _ground) so the
                    // draw-call count is the aircraft cost, not the ~1,000-call terrain base.
                    if (_worldRoot is not null)
                    {
                        _worldRoot.Visible = false;
                    }
                    if (_bombers.Count > 0)
                    {
                        GD.Print($"[perf-box] surfaces bomber0={CountSurfaces(_bombers[0].Visual)}");
                    }
                    if (_perfEscortVisuals.Count > 0)
                    {
                        GD.Print($"[perf-box] surfaces escort0={CountSurfaces(_perfEscortVisuals[0])}");
                    }
                }
                double avgFrame = _perfBoxFrameSumMs / _perfBoxFrameCount;
                double avgSim = _perfBoxSimSteps > 0 ? _perfBoxSimSumMs / _perfBoxSimSteps : 0.0;
                int drawCalls = (int)Performance.GetMonitor(
                    Performance.Monitor.RenderTotalDrawCallsInFrame);
                // VRAM for the merge-on vs --no-merge comparison (rework defect 2:
                // per-instance merged meshes would multiply the buffer memory).
                long videoMem = (long)Performance.GetMonitor(
                    Performance.Monitor.RenderVideoMemUsed);
                long textureMem = (long)Performance.GetMonitor(
                    Performance.Monitor.RenderTextureMemUsed);
                long bufferMem = (long)Performance.GetMonitor(
                    Performance.Monitor.RenderBufferMemUsed);
                GD.Print($"[perf-box] t={_perfBoxElapsed:F1} size={_bombers.Count} "
                    + $"escorts={_perfEscortVisuals.Count} drawCalls={drawCalls} "
                    + $"frameMs={avgFrame:F2} simMs={avgSim:F3} simSteps={_perfBoxSimSteps} "
                    + $"vram={videoMem / 1048576.0:F1}MiB tex={textureMem / 1048576.0:F1}MiB "
                    + $"buf={bufferMem / 1048576.0:F1}MiB");
                _perfBoxTimer = 0.0;
                _perfBoxFrameSumMs = 0.0;
                _perfBoxFrameCount = 0;
                _perfBoxSimSumMs = 0.0;
                _perfBoxSimSteps = 0;
            }

            if (_perfBoxElapsed >= _perfSeconds && !_perfBoxQuit)
            {
                _perfBoxQuit = true;
                GD.Print($"[perf-box] done t={_perfBoxElapsed:F1} size={_bombers.Count} "
                    + $"escorts={_perfEscortVisuals.Count}");
                PrintGlobeProfile();
                GetTree().Quit();
            }
        }

        // --warmup-test: spawn the five probe types ~20 s in and log each first-appearance
        // frame (the frame that paid the build). Runs before the HUD early-return so it
        // sees every frame.
        if (_warmupTest)
        {
            RunWarmupTest(delta);
        }
    }

    private void UpdateHudBannersAndScreenshots(double hudDelta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("hud");
        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        _crosshair.Position = new Vector2(viewport.X * 0.5f - 16.0f, viewport.Y * 0.5f - 18.0f);
        _message.Position = new Vector2(viewport.X * 0.5f - 210.0f, viewport.Y * 0.5f + 48.0f);
        bool allBanditsDown = EnemiesDown() == _enemies.Count && _enemies.Count > 0;
        if (!allBanditsDown)
        {
            _allBanditsDownElapsedSeconds = -1.0;
        }
        else if (_allBanditsDownElapsedSeconds < 0.0)
        {
            _allBanditsDownElapsedSeconds = 0.0;
        }
        else
        {
            _allBanditsDownElapsedSeconds += hudDelta;
        }

        bool showAllBanditsDown = HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown, _allBanditsDownElapsedSeconds);
        bool allBombersDown = _bombers.Count > 0 && BombersDown() == _bombers.Count;
        bool missionOver = _mission is { Active: false };
        bool showCrashBanner = _sim.Crashed && !IsAutomatedOrHeadlessRun();
        _message.Visible = HudMessagePolicy.ShouldShowBanner(
            _hudVisible, _playerDown || showCrashBanner, showAllBanditsDown, allBombersDown, missionOver);
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        if (showCrashBanner)
        {
            _message.Size = new Vector2(560.0f, 84.0f);
            _message.Position = new Vector2(viewport.X * 0.5f - 280.0f, viewport.Y * 0.34f);
            _message.Text = FormatCrashBanner(_sim.CrashCause);
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
        }
        else if (_mission is { Failed: true })
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.mission_failed");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
        }
        else if (_mission is { Complete: true })
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.mission_complete", _mission.ElapsedText());
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Friendly));
        }
        else if (_playerDown)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr(
                _sim.AirframeDamage.IsPilotKilled
                    ? "hud.banner.pilot_killed_resetting"
                    : "hud.banner.shot_down_resetting");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
        }
        else if (allBombersDown)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.bombers_down");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Friendly));
        }
        else if (showAllBanditsDown)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.all_bandits_down");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Friendly));
        }

        UpdateHud();
        UpdateIceWarning();

        if (_cockpitAuditDir is not null && !_cockpitAuditStarted && _tick >= _cockpitAuditStart)
        {
            _cockpitAuditStarted = true;
            RunCockpitAudit(_cockpitAuditDir);
        }

        if (_screenshotPath is not null && !_screenshotStarted && _tick >= _screenshotTicks)
        {
            _screenshotStarted = true;
            if (HasUserFlag("--lod-pair"))
                CaptureLodPair(_screenshotPath, forest: false);
            else if (HasUserFlag("--forest-lod-pair"))
                CaptureLodPair(_screenshotPath, forest: true);
            else
                CaptureScreenshot(_screenshotPath, quit: !_traversalTest);
        }
    }

    private void UpdateFlakAndSearchlightFx(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("flak-fx");
        if (_flakFx is null)
        {
            return;
        }

        if (_takeoffTest || _missionTest || _strikeTest || _formationTest || _gunnerTest
            || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof || _warmupTest || _benchmarkMode || _perfBox
            || _replaying || _structuresTest || _forestsTest || _traversalTest
            || _damageTest || _damageShowcaseDir is not null || _mapEditorMode)
        {
            _flakFx.HideAll();
            return;
        }

        // Spec 0164: whenever live AaaBatteryModel is active, retire fake synthetic flak bursts
        // and slave night searchlight beams exclusively to real surviving searchlight units.
        // Preserve legacy --no-aaa --flak showcase and visual-only tests unchanged.
        bool liveAaaActive = _livingWorldEnabled && _aaaModel is not null && !_noAaaFlag;
        bool flakEnabled = !liveAaaActive
            && (_flakFlag
                || _missionKind == MissionKind.Bomber
                || _missionKind == MissionKind.Strike);
        bool searchlightsEnabled = liveAaaActive
            || _searchlightsFlag
            || _missionKind == MissionKind.Bomber
            || _missionKind == MissionKind.Strike
            || _airfields.ActiveCount > 0
            || _structures.IsEnabled;

        double playerE = _sim.State.Position.X;
        double playerN = _sim.State.Position.Y;
        double playerAlt = _sim.State.Position.Z;

        bool hasTarget = false;
        double tgtE = playerE;
        double tgtN = playerN;
        double tgtAlt = playerAlt;
        double focusE = playerE;
        double focusN = playerN;

        int aliveBombers = 0;
        double sumBE = 0.0;
        double sumBN = 0.0;
        double sumBAlt = 0.0;
        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber b = _bombers[i];
            if (b.Down || b.Sim.Destroyed)
            {
                continue;
            }

            aliveBombers++;
            sumBE += b.Sim.State.Position.X;
            sumBN += b.Sim.State.Position.Y;
            sumBAlt += b.Sim.State.Position.Z;
        }

        if (aliveBombers > 0)
        {
            hasTarget = true;
            tgtE = sumBE / aliveBombers;
            tgtN = sumBN / aliveBombers;
            tgtAlt = sumBAlt / aliveBombers;
            focusE = 0.5 * (playerE + tgtE);
            focusN = 0.5 * (playerN + tgtN);
        }
        else if (_missionKind == MissionKind.Strike && _missionTargets.Count > 0)
        {
            double se = 0.0;
            double sn = 0.0;
            double sa = 0.0;
            for (int i = 0; i < _missionTargets.Count; i++)
            {
                Vec3 p = CombatGridPosition(_missionTargets[i].Position);
                se += p.X;
                sn += p.Y;
                sa += p.Z;
            }

            double inv = 1.0 / _missionTargets.Count;
            hasTarget = true;
            tgtE = se * inv;
            tgtN = sn * inv;
            tgtAlt = Math.Max(sa * inv + 220.0, playerAlt);
            focusE = 0.5 * (playerE + tgtE);
            focusN = 0.5 * (playerN + tgtN);
        }
        else if (!_sim.Telemetry.OnGround)
        {
            hasTarget = true;
            tgtE = playerE;
            tgtN = playerN;
            tgtAlt = playerAlt;
        }

        if (flakEnabled)
        {
            _flakFx.ClearFlakAnchors();
            if (aliveBombers > 0)
            {
                int stride = Math.Max(1, _bombers.Count / 6);
                int added = 0;
                for (int i = 0; i < _bombers.Count && added < 6; i += stride)
                {
                    Bomber b = _bombers[i];
                    if (b.Down || b.Sim.Destroyed)
                    {
                        continue;
                    }

                    Vec3 bp = b.Sim.State.Position;
                    Vec3 bv = b.Sim.State.VelocityEnu;
                    _flakFx.AddFlakAnchor(
                        bp.X, bp.Y, bp.Z,
                        bv.X, bv.Y, bv.Z,
                        radiusScale: 1.0f,
                        seed: unchecked((uint)(i + 1) * 0x9E3779B9u));
                    added++;
                }
            }
            else if (_missionKind == MissionKind.Strike && _missionTargets.Count > 0)
            {
                _flakFx.AddFlakAnchor(
                    tgtE, tgtN, tgtAlt,
                    0.0, 0.0, 0.0,
                    radiusScale: 1.2f,
                    seed: 0x57A1CE01u);
            }
            else if (_flakFlag)
            {
                Vec3 vel = _sim.State.VelocityEnu;
                double hSpeed = Math.Sqrt(vel.X * vel.X + vel.Y * vel.Y);
                double fwdE = hSpeed > 5.0 ? vel.X / hSpeed : 0.0;
                double fwdN = hSpeed > 5.0 ? vel.Y / hSpeed : 1.0;
                _flakFx.AddFlakAnchor(
                    playerE + fwdE * 520.0,
                    playerN + fwdN * 520.0,
                    Math.Max(playerAlt, _heightmap.HeightAt(playerE, playerN) + 250.0),
                    vel.X, vel.Y, vel.Z,
                    radiusScale: 1.0f,
                    seed: 0xF1AC0001u);
            }
        }

        if (liveAaaActive && _aaaModel is not null)
        {
            double sunElevDeg = SkyAtmosphereModel.Current.SunElevationDegrees;
            int liveCount = _aaaModel.CopyActiveSearchlightBeams(
                sunElevDeg, focusE, focusN, 20_000.0, _aaaSearchlightScratch);
            for (int i = 0; i < liveCount; i++)
            {
                ref readonly AaaSearchlightBeamInfo b = ref _aaaSearchlightScratch[i];
                Vec3 dir = AaaTurretKinematics.DirectionFromAngles(b.AzimuthRad, b.ElevationRad);
                _aaaExternalBeamsScratch[i] = new FlakAndSearchlightFx.ExternalSearchlightBeam(
                    b.BasePosition.X,
                    b.BasePosition.Y,
                    b.BasePosition.Z,
                    (float)dir.X,
                    (float)dir.Y,
                    (float)dir.Z,
                    b.Locked,
                    b.Seed);
            }
            _flakFx.SetExternalSearchlightBeams(_aaaExternalBeamsScratch.AsSpan(0, liveCount));
        }
        else
        {
            _flakFx.ClearExternalSearchlightBeams();
        }

        _flakFx.StepFx(
            _tick * PhysicsDt,
            delta,
            focusE,
            focusN,
            flakEnabled,
            searchlightsEnabled,
            hasTarget,
            tgtE,
            tgtN,
            tgtAlt);
    }

    private void UpdateAircraftVisibilityFx()
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("visibility-fx");
        if (_aircraftVisibility is null || _sim is null)
        {
            return;
        }

        double visMeters = (_weatherVisual?.LatestSample?.EffectiveVisibilityKm()
            ?? _weatherPreset?.VisibilityKm
            ?? 40.0) * 1000.0;
        _aircraftVisibility.BeginFrame(_camera, GetViewport(), _sun, visMeters);

        bool cockpitView = IsInteriorCrewStationMode(_cameraMode) && _audioFlybyCamEnu is null;
        if (_aircraft.Visible)
        {
            double len = _definition.FuselageLengthM > 1.0
                ? _definition.FuselageLengthM
                : _definition.MeanChordM * 4.5;
            _aircraftVisibility.SubmitAircraft(
                _definition.Id,
                _definition.WingSpanM,
                len,
                _aircraft.GlobalTransform,
                _sim.State.Position,
                _ground,
                _renderOrigin,
                isLocalPlayer: true,
                cockpitView: cockpitView,
                _aircraft);
        }

        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy enemy = _enemies[i];
            if (!enemy.Visual.Visible)
            {
                continue;
            }

            AircraftDefinition def = enemy.Sim.Definition;
            double len = def.FuselageLengthM > 1.0 ? def.FuselageLengthM : def.MeanChordM * 4.5;
            _aircraftVisibility.SubmitAircraft(
                def.Id,
                def.WingSpanM,
                len,
                enemy.Visual.GlobalTransform,
                enemy.Sim.State.Position,
                _ground,
                _renderOrigin,
                isLocalPlayer: false,
                cockpitView: false,
                enemy.Visual);
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber bomber = _bombers[i];
            if (!bomber.Visual.Visible)
            {
                continue;
            }

            AircraftDefinition def = bomber.Sim.Definition;
            double len = def.FuselageLengthM > 1.0 ? def.FuselageLengthM : def.MeanChordM * 4.5;
            _aircraftVisibility.SubmitAircraft(
                def.Id,
                def.WingSpanM,
                len,
                bomber.Visual.GlobalTransform,
                bomber.Sim.State.Position,
                _ground,
                _renderOrigin,
                isLocalPlayer: false,
                cockpitView: false,
                bomber.Visual);
        }

        for (int i = 0; i < _wingmen.Count; i++)
        {
            Wingman wingman = _wingmen[i];
            if (!wingman.Visual.Visible)
            {
                continue;
            }

            AircraftDefinition def = wingman.Sim.Definition;
            double len = def.FuselageLengthM > 1.0 ? def.FuselageLengthM : def.MeanChordM * 4.5;
            _aircraftVisibility.SubmitAircraft(
                def.Id,
                def.WingSpanM,
                len,
                wingman.Visual.GlobalTransform,
                wingman.Sim.State.Position,
                _ground,
                _renderOrigin,
                isLocalPlayer: false,
                cockpitView: false,
                wingman.Visual);
        }

        SubmitLivingWorldAirVisibilityFx();
        _aircraftVisibility.EndFrame();
    }
}
