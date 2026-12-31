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
    private bool IsImpactOverWater(Vec3 combatPosition)
    {
        double east, north, impactHeight;
        if (_renderOrigin.Globe is { } globe)
        {
            Vec3 grid = globe.GridAt(GlobeGeodesy.FromEcef(combatPosition));
            east = grid.X;
            north = grid.Y;
            impactHeight = grid.Z;
        }
        else
        {
            east = combatPosition.X;
            north = combatPosition.Y;
            impactHeight = combatPosition.Z;
        }

        if (_heightmap is CarvedTerrain carved)
        {
            if (carved.DynamicWaterSampler is { } dyn && dyn(east, north, out _))
            {
                return true;
            }

            if (carved.Waterways is { } waterways && waterways.Covers(east, north))
            {
                double riverSurface = waterways.SurfaceAt(east, north);
                if (double.IsFinite(riverSurface))
                {
                    return true;
                }

                return waterways.IsInland(east, north)
                    ? _waterMask?.ClassAt(east, north) == WaterClass.Water
                    : _waterMask?.IsWater(east, north, carved.UncarvedHeightAt(east, north)) ?? impactHeight <= 0.5;
            }

            if (carved.IsNearRiver(east, north, 0.0))
            {
                return true;
            }
        }

        double surfaceH = _heightmap is not null ? _heightmap.HeightAt(east, north) : impactHeight;
        return _waterMask?.IsWater(east, north, surfaceH) ?? surfaceH <= 0.5;
    }

    private double ImpactGroundHeightAt(Vec3 combatPosition) =>
        _ground is not null ? _ground.HeightAt(combatPosition.X, combatPosition.Y) : 0.0;

    private void UpdateDemoStrafeImpacts()
    {
        int count = BallisticImpactFxModel.FillDemoPattern(_demoStrafeImpactsMode, _demoStrafeScratch);
        _combat.ClearImpacts();
        if (count <= 0)
        {
            return;
        }

        bool airborneMode = string.Equals(_demoStrafeImpactsMode, "armor", StringComparison.OrdinalIgnoreCase)
            || string.Equals(_demoStrafeImpactsMode, "airburst", StringComparison.OrdinalIgnoreCase);
        if (airborneMode)
        {
            Vec3 anchorGridPos = _sim.State.Position;
            Quat anchorOri = _sim.State.Orientation;
            if (string.Equals(_demoStrafeImpactsMode, "armor", StringComparison.OrdinalIgnoreCase)
                && _enemies.Count > 0
                && (_enemies[0].Sim.State.Position - _sim.State.Position).Length <= 250.0)
            {
                Enemy e = _enemies[0];
                anchorGridPos = e.Sim.State.Position;
                anchorOri = e.Sim.State.Orientation;
            }

            for (int i = 0; i < count; i++)
            {
                DemoStrafeImpactSpec spec = _demoStrafeScratch[i];
                Vec3 localOffset = new(spec.ForwardMeters, spec.LateralMeters, -spec.VerticalOffsetMeters);
                Vec3 gridOffset = anchorOri.Rotate(localOffset);
                Vec3 gridImpact = anchorGridPos + gridOffset;
                Vec3 pos = _renderOrigin.Globe is { } g
                    ? g.SurfaceAt(gridImpact.X, gridImpact.Y).ToEcef(new Vec3(0.0, 0.0, gridImpact.Z))
                    : gridImpact;
                _combat.SpawnDemoImpact(pos, spec.Kind, spec.AgeSeconds, spec.CaliberMm, spec.Explosive, spec.Seed);
            }
            return;
        }

        bool waterMode = string.Equals(_demoStrafeImpactsMode, "water", StringComparison.OrdinalIgnoreCase);
        Vec3 gridPos = _sim.State.Position;
        Vec3 noseEnu = _sim.State.Orientation.Rotate(Vec3.UnitX);
        double horizLen = System.Math.Sqrt(noseEnu.X * noseEnu.X + noseEnu.Y * noseEnu.Y);
        double fwdE = horizLen > 1e-4 ? noseEnu.X / horizLen : 0.0;
        double fwdN = horizLen > 1e-4 ? noseEnu.Y / horizLen : 1.0;
        double rightE = fwdN;
        double rightN = -fwdE;

        for (int i = 0; i < count; i++)
        {
            DemoStrafeImpactSpec spec = _demoStrafeScratch[i];
            double east = gridPos.X + fwdE * spec.ForwardMeters + rightE * spec.LateralMeters;
            double north = gridPos.Y + fwdN * spec.ForwardMeters + rightN * spec.LateralMeters;
            double surfaceZ = waterMode
                ? 0.0
                : (_ground is not null ? _ground.HeightAt(east, north) : 0.0);
            Vec3 simPos = _renderOrigin.Globe is { } globe
                ? globe.SurfaceAt(east, north).ToEcef(new Vec3(0.0, 0.0, surfaceZ))
                : new Vec3(east, north, surfaceZ);
            _combat.SpawnDemoImpact(simPos, spec.Kind, spec.AgeSeconds, spec.CaliberMm, spec.Explosive, spec.Seed);
        }
    }

    private void UpdateAudioFromScene(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("audio");
        bool interiorStation = IsInteriorCrewStationMode(_cameraMode) && _audioFlybyCamEnu is null;
        double effectiveCanopyOpen = _cameraMode == CameraMode.Cockpit
            ? _aircraft.CanopyOpenFraction
            : (IsActiveStationOpenSlipstream() ? 1.0 : 0.0);
        SyncCrewStationAcousticsAndAudio(interiorStation);
        if (_detonationAudio is not null)
        {
            _detonationAudio.UpdateListener(
                _camera.GlobalPosition, _camera.GlobalTransform.Basis.X, interiorStation, effectiveCanopyOpen);
        }
        if (_aaaAudio is not null)
        {
            _aaaAudio.UpdateListener(
                _camera.GlobalPosition, _camera.GlobalTransform.Basis.X, interiorStation, effectiveCanopyOpen);
        }
        if (!_audio.HasShowcaseSoundscape)
        {
            _audio.UpdateFrom(_sim, _throttle, interiorStation);
            SyncPlayerGunnerAudio();
            return;
        }

        Vec3 listenerPosEnu;
        Vec3 listenerVelEnu;
        Vec3 listenerRightEnu;
        if (interiorStation)
        {
            listenerPosEnu = _sim.State.Position;
            listenerVelEnu = _sim.State.VelocityEnu;
            listenerRightEnu = _sim.State.Orientation.Rotate(Vec3.UnitY);
            _hasPrevListenerPos = false;
        }
        else if (_audioFlybyCamEnu is { } flybyPos)
        {
            listenerPosEnu = flybyPos;
            listenerVelEnu = Vec3.Zero;
            listenerRightEnu = SimBridge.ToSim(_camera.GlobalTransform.Basis.X).NormalizedOrZero();
            _hasPrevListenerPos = false;
        }
        else if (_cameraMode == CameraMode.Flyby && _flybyState.Anchored)
        {
            listenerPosEnu = _flybyState.AnchorEnu;
            listenerVelEnu = Vec3.Zero;
            listenerRightEnu = SimBridge.ToSim(_camera.GlobalTransform.Basis.X).NormalizedOrZero();
            _hasPrevListenerPos = false;
        }
        else
        {
            listenerPosEnu = SimBridge.ToSim(_camera.GlobalPosition, _renderOrigin);
            listenerRightEnu = SimBridge.ToSim(_camera.GlobalTransform.Basis.X).NormalizedOrZero();
            if (_hasPrevListenerPos && delta > 1e-4)
            {
                Vec3 rawVel = (listenerPosEnu - _prevListenerPosEnu) / delta;
                // Guard against floating-origin jumps or camera cuts.
                listenerVelEnu = rawVel.LengthSquared < 600.0 * 600.0 ? rawVel : _sim.State.VelocityEnu;
            }
            else
            {
                listenerVelEnu = _sim.State.VelocityEnu;
            }
            _prevListenerPosEnu = listenerPosEnu;
            _hasPrevListenerPos = true;
        }

        _audio.UpdateSoundscape(
            _sim,
            _throttle,
            interiorStation,
            effectiveCanopyOpen,
            _playerTarget,
            listenerPosEnu,
            listenerVelEnu,
            listenerRightEnu);
        SyncPlayerGunnerAudio();

        // Feed up to 4 nearest active AI aircraft into the exterior Doppler flyby pool (0 allocations).
        int count = 0;
        const double maxRangeSq = SpitfireAudioMath.ExteriorMaxAudibleDistanceM * SpitfireAudioMath.ExteriorMaxAudibleDistanceM;
        ConsiderRemoteAi(_wingmen, listenerPosEnu, maxRangeSq, ref count);
        ConsiderRemoteAi(_enemies, listenerPosEnu, maxRangeSq, ref count);
        ConsiderRemoteAi(_bombers, listenerPosEnu, maxRangeSq, ref count);
        for (int i = 0; i < count; i++)
        {
            _audio.UpdateRemoteAircraft(i, _remoteAudioScratch[i], delta);
        }
        _audio.ClearRemoteAircraftFrom(count);
    }

    private void ConsiderRemoteAi(List<Wingman> list, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        for (int i = 0; i < list.Count; i++)
        {
            AircraftSimulator sim = list[i].Sim;
            if (!sim.Destroyed)
                InsertNearestRemote(sim, listenerPos, maxRangeSq, ref count);
        }
    }

    private void ConsiderRemoteAi(List<Enemy> list, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        for (int i = 0; i < list.Count; i++)
        {
            AircraftSimulator sim = list[i].Sim;
            if (!sim.Destroyed)
                InsertNearestRemote(sim, listenerPos, maxRangeSq, ref count);
        }
    }

    private void ConsiderRemoteAi(List<Bomber> list, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        for (int i = 0; i < list.Count; i++)
        {
            AircraftSimulator sim = list[i].Sim;
            if (!sim.Destroyed)
                InsertNearestRemote(sim, listenerPos, maxRangeSq, ref count);
        }
    }

    private void InsertNearestRemote(AircraftSimulator sim, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        double distSq = (sim.State.Position - listenerPos).LengthSquared;
        if (distSq > maxRangeSq)
            return;

        int slot = count;
        if (count >= SpitfireSoundscapeSynth.MaxRemoteVoices)
        {
            int worst = 0;
            for (int j = 1; j < SpitfireSoundscapeSynth.MaxRemoteVoices; j++)
            {
                if (_remoteAudioDistSq[j] > _remoteAudioDistSq[worst])
                    worst = j;
            }
            if (distSq >= _remoteAudioDistSq[worst])
                return;
            slot = worst;
        }
        else
        {
            count++;
        }

        _remoteAudioDistSq[slot] = distSq;
        double rpm = sim.EngineRpmAt(0);
        double maxRpm = Math.Max(1.0, sim.Definition.MaxRpm);
        _remoteAudioScratch[slot] = new RemoteAircraftAudioState(
            Active: true,
            Rpm: rpm,
            Load: Math.Clamp(rpm / maxRpm, 0.15, 1.0),
            PropRatio: 0.477,
            Blades: 4,
            Cylinders: 12,
            Position: sim.State.Position,
            Velocity: sim.State.VelocityEnu);
    }

    private void InitializeMapEditor()
    {
        bool hasSessionEditorItems = false;
        if (_sessionPersistence is not null)
        {
            foreach (PlacedWorldItem item in _sessionPersistence.World.PlacedItems.Values)
            {
                if (item.Kind.StartsWith(MapEditorModel.ObjectKindPrefix, StringComparison.Ordinal)
                    || item.Kind.StartsWith(MapEditorModel.GroundKindPrefix, StringComparison.Ordinal))
                {
                    hasSessionEditorItems = true;
                    break;
                }
            }
        }

        bool hasExplicitDeltaFile = !string.IsNullOrWhiteSpace(_editorDeltasPath)
            && System.IO.File.Exists(ProjectSettings.GlobalizePath(_editorDeltasPath));

        if (!_mapEditorMode && !_mapEditorSmoke && !hasSessionEditorItems && !hasExplicitDeltaFile)
        {
            return;
        }

        MapEditorController editor = EnsureMapEditor();
        editor.LoadPersistedDeltas(preferExplicitDeltaFile: _editorDeltasPath is not null);

        if (_mapEditorSmoke)
        {
            return;
        }

        if (_mapEditorMode)
        {
            if (_mapEditorShowcase)
            {
                editor.SeedShowcaseScene(Airfield.East - 102.0, Airfield.SouthThreshold + 290.0);
            }

            SetMapEditorActive(true);
        }
    }

    private MapEditorController EnsureMapEditor()
    {
        if (_mapEditor is not null)
        {
            return _mapEditor;
        }

        string theatreId = TheatreCatalog.Resolve(_theatreRequest);
        _mapEditor = new MapEditorController(
            theatreId,
            _worldRoot,
            _airfields,
            _heightmap,
            _renderOrigin,
            _camera,
            _sessionPersistence,
            () => (uint)_tick,
            _editorDeltasPath);
        AddChild(_mapEditor);
        return _mapEditor;
    }

    private void ToggleMapEditorFromMenu()
    {
        bool nextActive = !(_mapEditor is { IsEditing: true });
        SetMapEditorActive(nextActive);
    }

    private void SetMapEditorActive(bool active)
    {
        if (active)
        {
            MapEditorController editor = EnsureMapEditor();
            double focusE = _spawnSet || _geodeticSpawn is not null
                ? _resolvedStartEast
                : (_sim is not null && !_mapEditorMode
                    ? _sim.State.Position.X
                    : Airfield.East - 80.0);
            double focusN = _spawnSet || _geodeticSpawn is not null
                ? _resolvedStartNorth
                : (_sim is not null && !_mapEditorMode
                    ? _sim.State.Position.Y
                    : Airfield.North - 60.0);

            _hud.Visible = false;
            _keyLegend.Visible = false;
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
            _message.Visible = false;
            if (_navigationMap is not null)
            {
                _navigationMap.Visible = false;
            }

            if (_mapEditorMode && _aircraft is not null)
            {
                _aircraft.Visible = false;
            }

            if (_mapEditorShowcase)
            {
                double showE = Airfield.East - 102.0;
                double showN = Airfield.SouthThreshold + 290.0;
                editor.SetEditing(
                    true, showE + 2.0, showN + 4.0,
                    yawDeg: -34.0f, pitchDeg: 28.0f, distanceM: 86.0f, preserveHover: true);
            }
            else
            {
                editor.SetEditing(true, focusE, focusN);
            }
        }
        else if (_mapEditor is not null)
        {
            _mapEditor.FlushOnExit();
            _mapEditor.SetEditing(false, 0.0, 0.0);
            if (_aircraft is not null)
            {
                _aircraft.Visible = true;
            }

            _hud.Visible = HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible);
            _keyLegend.Visible = _hudVisible && _cameraMode == CameraMode.Cockpit;
            UpdateEnginePanelVisibility();
            SyncMouseModeForActiveView();
        }
    }

    private void StepMapEditor(double delta)
    {
        if (_mapEditor is null)
        {
            return;
        }

        double focusE = _mapEditor.FocusEast;
        double focusN = _mapEditor.FocusNorth;
        double focusElev = _mapEditor.VisualGroundHeightAt(focusE, focusN);

        if (_renderOrigin.Update(focusE, focusN))
        {
            if (_worldRoot is not null)
            {
                _worldRoot.Position = _renderOrigin.WorldNodePosition;
            }

            if (_renderOrigin.Globe is { } globe)
            {
                globe.Rebase(_renderOrigin.East, _renderOrigin.North);
                _clouds?.UpdateGlobe(
                    globe, _renderOrigin.East, _renderOrigin.North,
                    _viewRange.OuterMeters);
            }

            _terrain.SetRenderOrigin(_renderOrigin);
        }

        _terrain.SetFocus(new Vector3((float)focusE, 0.0f, (float)-focusN));
        _osm.SetFocus(focusE, focusN);
        _forests.SetFocus(focusE, focusN, focusElev + 60.0);
        _structures.SetFocus(focusE, focusN);
        _airfields.SetFocus(focusE, focusN);
        _viewRange.Tick(delta);
        _weatherVisual?.Update(
            _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _globeFlight,
            _weatherSessionSeed, _tick * PhysicsDt, delta, _camera,
            false, 0.0);
        _sessionPersistence?.Tick(delta, (uint)_tick, _tick * PhysicsDt);

        if (_screenshotPath is not null && !_screenshotStarted)
        {
            _editorScreenshotElapsed += delta;
            if (_editorScreenshotElapsed >= _editorScreenshotDelay)
            {
                _screenshotStarted = true;
                CaptureScreenshot(_screenshotPath);
            }
        }
    }

}
