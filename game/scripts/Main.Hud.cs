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
using IronSkies.Game.Map;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private void UpdateHud()
    {
        Vector2 hudViewport = GetViewport().GetVisibleRect().Size;
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });

        double compassHeadingDeg;
        double? compassHomeBearingDeg = null;
        GlobeGeodesic.Leg? globeHomeLeg = null;
        GlobeGeodesic.Leg? globeDestLeg = null;
        if (_globeFlight is { } flight)
        {
            GlobeGeodesic.Leg home = GlobeGeodesic.Inverse(flight.PositionMsl, _globeHome);
            globeHomeLeg = home;
            globeDestLeg = _milanRoute
                ? GlobeGeodesic.Inverse(flight.PositionMsl, GlobeNavigation.Milan)
                : null;
            double heading = flight.TrueHeading;
            compassHeadingDeg = HudCompassModel.WrapDegrees(heading / GlobeGeodesy.Degrees);
            if (home.Metres >= 1.0)
            {
                compassHomeBearingDeg = HudCompassModel.WrapDegrees(home.InitialAzimuth / GlobeGeodesy.Degrees);
            }

            if (_navigationMap is { } map)
            {
                map.Visible = _hudVisible && _navigationMapOpen && !_kneeboardOpen;
                if (map.Visible)
                {
                    map.UpdatePlot(heading, home, globeDestLeg);
                }
            }
        }
        else
        {
            compassHeadingDeg = HudCompassModel.HeadingDegreesFromEnuOrientation(_sim.State.Orientation);
            compassHomeBearingDeg = HudCompassModel.HomeBearingDegreesFromEnu(
                _sim.State.Position, _resolvedStartEast, _resolvedStartNorth);
        }

        _compassPanel.SyncFrom(
            compassHeadingDeg,
            compassHomeBearingDeg,
            GameSettings.HudScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);
        _compassPanel.Visible = HudMessagePolicy.ShouldShowCompassPanel(_hudVisible, paused);

        if (_hud.Visible)
        {
            FlightTelemetry t = _sim.Telemetry;
            double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
            double agl = _sim.State.AltitudeMeters - ground;
            _hudText.Clear();
            _hudText.Append("Iron Skies — ").Append(_definition.DisplayName);
            if (_replaying && _replayData is not null)
            {
                _hudText.Append("   REPLAY ")
                    .Append(Math.Min(_replayIndex, _replayData.Frames.Length))
                    .Append('/').Append(_replayData.Frames.Length);
                if (_replayIndex >= _replayData.Frames.Length)
                {
                    _hudText.Append(" ENDED");
                }
            }

            _hudText.Append('\n');
            _hudText.Append("Theatre   ").Append(_heightmap.Meta.Name).Append('\n');
            if (_globeFlight is { } textFlight && globeHomeLeg is { } home)
            {
                double heading = textFlight.TrueHeading;
                _hudText.Append("Heading   ");
                AppendNumber(_hudText, NavigationDegrees(heading), "000");
                _hudText.Append("°T   Home ");
                AppendNumber(_hudText, home.Metres / 1000, "F1");
                _hudText.Append(" km");
                if (home.Metres >= 1)
                {
                    _hudText.Append(" / ");
                    AppendNumber(_hudText, NavigationDegrees(home.InitialAzimuth), "000");
                    _hudText.Append("°T");
                }
                _hudText.Append('\n');
                if (globeDestLeg is { } leg)
                {
                    _hudText.Append("Milan     ");
                    AppendNumber(_hudText, leg.Metres / 1000, "F1");
                    _hudText.Append(" km / ");
                    AppendNumber(_hudText, NavigationDegrees(leg.InitialAzimuth), "000");
                    _hudText.Append("°T\n");
                }
            }
            if (_mission is not null)
            {
                _hudText.Append(_mission.Name).Append("   ")
                    .Append(_mission.ElapsedText()).Append('\n');
                foreach (MissionObjective objective in _mission.Objectives)
                {
                    _hudText.Append(objective.Complete ? "[x] " : "[ ] ")
                        .Append(objective.Label).Append("  ")
                        .Append(objective.Progress).Append('/').Append(objective.Required)
                        .Append('\n');
                }
            }
            AppendNumber(_hudText, t.SpeedMs * 1.94384, "F1");
            _hudText.Append(" kt   (");
            AppendNumber(_hudText, t.SpeedMs, "F1");
            _hudText.Append(" m/s)\n");
            _hudText.Append("Altitude  ");
            AppendNumber(_hudText, _sim.State.AltitudeMeters * 3.28084, "F0");
            _hudText.Append(" ft MSL   ");
            AppendNumber(_hudText, agl * 3.28084, "F0");
            _hudText.Append(" ft AGL\n");
            _hudText.Append("AoA       ");
            AppendNumber(_hudText, t.AlphaRad * 57.2958, "F1");
            _hudText.Append("°")
                .Append(!t.OnGround && t.AlphaRad > _definition.AlphaStallRad ? "   ** STALL **" : "")
                .Append('\n');
            _hudText.Append("V/S       ");
            AppendNumber(_hudText, _sim.State.VelocityEnu.Z * 196.85, "+0;-0;0");
            _hudText.Append(" ft/min\n");
            _hudText.Append("Mach      ");
            AppendNumber(_hudText, t.Mach, "F3");
            _hudText.Append('\n');
            _hudText.Append("Load      ");
            AppendNumber(_hudText, t.LoadFactorG, "F2");
            _hudText.Append(" g\n");
            _hudText.Append("Throttle  ");
            AppendNumber(_hudText, _throttle * 100.0, "F0");
            _hudText.Append(" %\n");
            _hudText.Append("Brake     ");
            AppendNumber(_hudText, System.Math.Max(_brake, 0.5 * (_brakeLeft + _brakeRight)) * 100.0, "F0");
            _hudText.Append(" %   ")
                .Append(_sim.Telemetry.OnGround ? "ON GROUND" : "AIRBORNE").Append('\n');
            _hudText.Append("Engine    ");
            if (_sim.EngineCount > 1)
            {
                _hudText.Append("RPM ");
                for (int i = 0; i < _sim.EngineCount; i++)
                {
                    if (i > 0)
                    {
                        _hudText.Append(" / ");
                    }

                    AppendNumber(_hudText, _sim.EngineRpmAt(i), "F0");
                }

                _hudText.Append("   ");
            }
            else
            {
                AppendNumber(_hudText, _sim.EngineRpm, "F0");
                _hudText.Append(" RPM   ");
            }
            if (_definition.EngineUnits.Length > 0 && _definition.EngineUnits[0].IsJet)
            {
                _hudText.Append("EGT ");
                AppendNumber(_hudText, _sim.EngineExhaustGasTempAt(0) ?? 0.0, "F0");
                _hudText.Append("°C   Fuel ");
            }
            else if (_definition.EngineUnits.Length > 0 && _definition.EngineUnits[0].IsRocket)
            {
                _hudText.Append("CHM ");
                AppendNumber(_hudText, _sim.EngineRpm, "F0");
                _hudText.Append("%   Fuel ");
            }
            else
            {
                AppendNumber(_hudText, _sim.ManifoldPressureInHg, "F1");
                _hudText.Append(" inHg   ");
                AppendNumber(_hudText, _sim.CoolantC, "F0");
                _hudText.Append("°C   Fuel ");
            }
            AppendNumber(_hudText, _sim.State.FuelKg, "F0");
            _hudText.Append(" kg\n");
            _hudText.Append("Trim      E ");
            AppendTrimAxis(_hudText, _definition.Trim.Elevator, _trimElevator);
            _hudText.Append("  A ");
            AppendTrimAxis(_hudText, _definition.Trim.Aileron, _trimAileron);
            _hudText.Append("  R ");
            AppendTrimAxis(_hudText, _definition.Trim.Rudder, _trimRudder);
            _hudText.Append("   Flaps ");
            AppendNumber(_hudText, _sim.FlapPosition * 100.0, "F0");
            _hudText.Append("%   Gear ")
                .Append(_sim.GearPosition > 0.95 ? "DOWN" : _sim.GearPosition < 0.05 ? "UP" : "MOVING")
                .Append('\n');
            int rangeTotal = 0;
            int rangeAlive = 0;
            IReadOnlyList<DamageTarget> targets = _sim.Weapons.Targets;
            for (int i = 0; i < targets.Count; i++)
            {
                DamageTarget target = targets[i];
                if (!target.Static)
                {
                    continue;
                }

                rangeTotal++;
                if (target.Alive)
                {
                    rangeAlive++;
                }
            }

            _hudText.Append("Guns      ").Append(_sim.Weapons.TotalAmmo).Append(" rds   Range ")
                .Append(rangeAlive).Append('/').Append(rangeTotal)
                .Append("   Health ");
            AppendNumber(_hudText, _sim.Health / _definition.StructuralHealth * 100.0, "F0");
            _hudText.Append("%   Bandits ").Append(_enemies.Count - EnemiesDown())
                .Append('/').Append(_enemies.Count);
            foreach (Enemy enemy in _enemies)
            {
                _hudText.Append(' ');
                AppendNumber(_hudText,
                    enemy.Target.Health / _aiDefinition.StructuralHealth * 100.0, "F0");
                _hudText.Append('%');
            }

            _hudText.Append("   Wingmen ").Append(_wingmen.Count).Append('\n');
            _storeHud.AppendTo(_hudText);

            if (_bombers.Count > 0)
            {
                _hudText.Append("Bombers   ").Append(_bombers.Count - BombersDown())
                    .Append('/').Append(_bombers.Count);
                foreach (Bomber bomber in _bombers)
                {
                    _hudText.Append(' ');
                    AppendNumber(_hudText,
                        bomber.Target.Health / _bomberDefinition!.StructuralHealth * 100.0, "F0");
                    _hudText.Append('%');
                }

                _hudText.Append('\n');
            }

            DamageModel damage = _sim.Damage;
            AirframeDamageState af = _sim.AirframeDamage;
            double engineScale = damage.EnginePowerScale;
            double controlScale = damage.ControlScale;
            if (!af.IsIntact)
            {
                double maxZoneFire = System.Math.Max(
                    af.ZoneFire(0), System.Math.Max(af.ZoneFire(1), af.ZoneFire(2)));
                double engSum = 0.0;
                int engCount = _sim.EngineCount;
                for (int e = 0; e < engCount; e++)
                {
                    if (_sim.EngineFailedAt(e))
                    {
                        continue;
                    }
                    double engInt = af.EngineIntegrityAt(e);
                    double fluid = System.Math.Min(af.EngineCoolantAt(e), af.EngineOilAt(e));
                    double firePen = af.EngineFireIntensity(e) * 0.25 + maxZoneFire * 0.15;
                    engSum += System.Math.Clamp(
                        System.Math.Min(engInt, 0.35 + 0.65 * fluid) - firePen, 0.0, 1.0);
                }
                engineScale = engCount > 0 ? engSum / engCount : engineScale;

                double ctrlAvg = (af.SurfaceEffectiveness(AirframePartId.AileronL)
                    + af.SurfaceEffectiveness(AirframePartId.AileronR)
                    + af.SurfaceEffectiveness(AirframePartId.ElevatorL)
                    + af.SurfaceEffectiveness(AirframePartId.ElevatorR)
                    + af.SurfaceEffectiveness(AirframePartId.Rudder)) * 0.2;
                if (af.IsEquipmentFailed(EquipmentFailureFlags.ControlCables)) ctrlAvg *= 0.70;
                if (af.IsEquipmentFailed(EquipmentFailureFlags.Hydraulics)) ctrlAvg *= 0.85;
                controlScale = System.Math.Clamp(ctrlAvg, 0.0, 1.0);
            }
            double activeFuelLeakKgS = af.IsIntact
                ? (_sim.State.FuelKg > 0.0 ? damage.FuelLeakKgPerSecond : 0.0)
                : af.EffectiveFuelLeakKgPerSecond(_sim.State.FuelKg);
            if (engineScale < 0.99 || controlScale < 0.99
                || activeFuelLeakKgS > 0.0)
            {
                _hudText.Append("Damage    Engine ");
                AppendNumber(_hudText, engineScale * 100.0, "F0");
                _hudText.Append("%   Controls ");
                AppendNumber(_hudText, controlScale * 100.0, "F0");
                _hudText.Append('%');
                if (activeFuelLeakKgS > 0.0)
                {
                    _hudText.Append("   Fuel leak ");
                    AppendNumber(_hudText, activeFuelLeakKgS, "F1");
                    _hudText.Append(" kg/s");
                }

                _hudText.Append('\n');
            }

            bool fuelEmpty = _sim.State.FuelKg <= 0.001;
            bool coolantLoss = false;
            bool oilLoss = false;
            bool engFire = false;
            for (int e = 0; e < _sim.EngineCount; e++)
            {
                if (af.EngineCoolantAt(e) < 0.85) coolantLoss = true;
                if (af.EngineOilAt(e) < 0.85) oilLoss = true;
                if (af.EngineFireIntensity(e) > 0.05) engFire = true;
            }
            bool zoneFire = damage.Fire > 0.15
                || af.ZoneFire(0) > 0.05 || af.ZoneFire(1) > 0.05 || af.ZoneFire(2) > 0.05;
            bool overheat = _enginePanel.GaugeModel?.IsOverheating == true;
            bool elecFail = af.IsEquipmentFailed(EquipmentFailureFlags.Electrical);
            bool hydFail = af.IsEquipmentFailed(EquipmentFailureFlags.Hydraulics);
            bool instFail = af.IsEquipmentFailed(EquipmentFailureFlags.Instruments);
            bool radioOut = af.IsEquipmentFailed(EquipmentFailureFlags.Radio);
            bool gunsJam = (af.EquipmentFailures & (EquipmentFailureFlags.GunsLeft
                | EquipmentFailureFlags.GunsRight | EquipmentFailureFlags.GunsNose)) != 0;
            bool cableDmg = af.IsEquipmentFailed(EquipmentFailureFlags.ControlCables);
            bool engControls = af.IsEquipmentFailed(EquipmentFailureFlags.EngineControls);
            bool fuelXfer = af.IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer);
            bool wingTailLoss = (af.DetachedMask & (
                AirframePartHierarchy.Mask(AirframePartId.WingInnerL)
                | AirframePartHierarchy.Mask(AirframePartId.WingOuterL)
                | AirframePartHierarchy.Mask(AirframePartId.WingInnerR)
                | AirframePartHierarchy.Mask(AirframePartId.WingOuterR)
                | AirframePartHierarchy.Mask(AirframePartId.TailplaneL)
                | AirframePartHierarchy.Mask(AirframePartId.TailplaneR)
                | AirframePartHierarchy.Mask(AirframePartId.Fin)
                | AirframePartHierarchy.Mask(AirframePartId.FuselageRear)
                | AirframePartHierarchy.Mask(AirframePartId.AileronL)
                | AirframePartHierarchy.Mask(AirframePartId.AileronR)
                | AirframePartHierarchy.Mask(AirframePartId.FlapL)
                | AirframePartHierarchy.Mask(AirframePartId.FlapR)
                | AirframePartHierarchy.Mask(AirframePartId.ElevatorL)
                | AirframePartHierarchy.Mask(AirframePartId.ElevatorR)
                | AirframePartHierarchy.Mask(AirframePartId.Rudder))) != 0u;

            PilotHealthStatus pilotStatus = af.PilotStatus;
            bool pilotInjured = pilotStatus != PilotHealthStatus.Healthy;
            if (damage.EngineSeized || zoneFire || engFire || activeFuelLeakKgS > 0.0
                || fuelEmpty || coolantLoss || oilLoss || overheat || pilotInjured
                || elecFail || hydFail || instFail || radioOut || gunsJam
                || cableDmg || engControls || fuelXfer || wingTailLoss
                || damage.TrimJammed || damage.RudderJammed
                || damage.AileronJammed || damage.ElevatorJammed)
            {
                _hudText.Append("Status    ");
                if (pilotStatus == PilotHealthStatus.Incapacitated) _hudText.Append("PILOT KIA   ");
                else if (pilotStatus == PilotHealthStatus.SeverelyWounded)
                {
                    _hudText.Append("PILOT CRIT ");
                    AppendNumber(_hudText, af.PilotHealth * 100.0, "F0");
                    _hudText.Append(af.IsPilotBleeding ? "% BLEEDING   " : "%   ");
                }
                else if (pilotStatus == PilotHealthStatus.Wounded)
                {
                    _hudText.Append("PILOT WOUNDED ");
                    AppendNumber(_hudText, af.PilotHealth * 100.0, "F0");
                    _hudText.Append(af.IsPilotBleeding ? "% BLEEDING   " : "%   ");
                }
                if (damage.EngineSeized) _hudText.Append("ENGINE SEIZED   ");
                if (engFire && zoneFire) _hudText.Append("ENG/FUEL FIRE   ");
                else if (engFire) _hudText.Append("ENG FIRE   ");
                else if (zoneFire) _hudText.Append("FIRE   ");
                if (activeFuelLeakKgS > 0.0) _hudText.Append("FUEL LEAK   ");
                if (fuelEmpty) _hudText.Append("FUEL EMPTY   ");
                if (coolantLoss) _hudText.Append("COOLANT LOSS   ");
                if (oilLoss) _hudText.Append("OIL LOSS   ");
                if (overheat) _hudText.Append("OVERHEAT   ");
                if (elecFail) _hudText.Append("ELEC FAIL   ");
                if (hydFail) _hudText.Append("HYD FAIL   ");
                if (instFail) _hudText.Append("INST FAIL   ");
                if (radioOut) _hudText.Append("RADIO OUT   ");
                if (gunsJam) _hudText.Append("GUNS JAM   ");
                if (cableDmg) _hudText.Append("CABLE DMG   ");
                if (engControls) _hudText.Append("ENG CONTROLS   ");
                if (fuelXfer) _hudText.Append("FUEL XFER   ");
                if (wingTailLoss) _hudText.Append("WING/TAIL LOSS   ");
                if (damage.TrimJammed) _hudText.Append("TRIM JAM   ");
                if (damage.RudderJammed) _hudText.Append("RUDDER JAM   ");
                if (damage.AileronJammed) _hudText.Append("AILERON JAM   ");
                if (damage.ElevatorJammed) _hudText.Append("ELEVATOR JAM");
                _hudText.Append('\n');
            }

            _hudText.Append("Camera    ")
                .Append(_cameraMode switch
                {
                    CameraMode.Chase => "Chase",
                    CameraMode.Cockpit => "Cockpit",
                    CameraMode.Flyby => "Fly-By",
                    CameraMode.Track => "Target Track",
                    CameraMode.BombBay => "Bomb Bay",
                    CameraMode.Bombardier => "Bombardier",
                    CameraMode.Gunner => "Gunner",
                    _ => "Top",
                })
                .Append("   C cockpit/chase  F1-F4 cam  F5 top  RMB look  wheel zoom  Home reset  H HUD  F9 eng  F10 graphs  F11 debug")
                .Append("   Stick ").Append(HotasInput.Summary()).Append('\n');
            _hudText.Append("Chunks    ").Append(_terrain.ResidentChunks).Append("   FPS ")
                .Append(Engine.GetFramesPerSecond()).Append('\n');
            PhysicalAtmosphere.AppendDebugText(_hudText);
            _hudText.Append("Tick      ").Append(_tick);
            _hud.Text = _hudText.ToString();
        }
        if (_keyLegend is not null)
        {
            float legendScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.3f);
            _keyLegend.Scale = new Vector2(legendScale, legendScale);
            _keyLegend.Position = new Vector2(
                18.0f,
                Mathf.Max(12.0f, hudViewport.Y - 24.0f * legendScale));
        }
        _enginePanel.SyncFrom(
            _sim,
            in _lastPlayerControls,
            GameSettings.HudScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);
        double frameMs = _graphMaxFrameMs > 0.0 ? _graphMaxFrameMs : _graphLastFrameMs;
        _graphMaxFrameMs = 0.0;
        TimeSpan gcTotal = GC.GetTotalPauseDuration();
        double gcPauseMs = (gcTotal - _graphPrevGcPause).TotalMilliseconds;
        _graphPrevGcPause = gcTotal;
        _telemetryGraphPanel.SyncFrom(
            _sim.State,
            _sim.Telemetry,
            new FrameTimingSample(frameMs, _terrain.ResidentChunks, gcPauseMs),
            GameSettings.HudScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);

        int currentHits = _playerTarget?.HitPointTotal ?? 0;
        bool healthDropped = !double.IsNaN(_prevPlayerHealth) && _sim.Health < _prevPlayerHealth - 0.5;
        bool damageHitTriggered = currentHits > _prevPlayerHitTotal || healthDropped;
        _prevPlayerHitTotal = currentHits;
        _prevPlayerHealth = _sim.Health;

        double captionDt = _captionDeltaAccum;
        _captionDeltaAccum = 0.0;
        _visualCaptionsPanel.SyncFrom(
            _sim,
            _enginePanel.GaugeModel,
            damageHitTriggered,
            captionDt,
            GameSettings.HudScale,
            GameSettings.UiTextScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);
        _visualCaptionsPanel.Visible = HudMessagePolicy.ShouldShowVisualCaptions(
            _hudVisible, GameSettings.VisualCaptionsEnabled, paused, _visualCaptionsPanel.ActiveCount);
        SyncKneeboardPanel(compassHeadingDeg, hudViewport, paused);
    }

    private static void AppendTrimAxis(
        StringBuilder text, bool fitted, double value)
    {
        if (fitted)
        {
            AppendNumber(text, value, "+0.00;-0.00;0.00");
        }
        else
        {
            text.Append('—');
        }
    }

    /// <summary>
    /// Formats into the HUD builder without the intermediate string that
    /// <c>double.ToString(format)</c> would allocate (10 updates a second; spec 0009
    /// item 8). Keeps the current culture like ToString so the displayed digits do
    /// not change.
    /// </summary>
    private static void AppendNumber(StringBuilder text, double value,
        ReadOnlySpan<char> format)
    {
        Span<char> buffer = stackalloc char[32];
        if (value.TryFormat(buffer, out int written, format, CultureInfo.CurrentCulture))
        {
            text.Append(buffer[..written]);
        }
        else
        {
            text.Append(value.ToString(format.ToString(), CultureInfo.CurrentCulture));
        }
    }

    /// <summary>
    /// Rebuilds the per-kind HUD remaining counts from the loadout (spec 0011 S5b
    /// goal 4). The shared <see cref="StoreHudState"/> mirrors the
    /// <see cref="StoreSystem"/> release order so the counts stay in step.
    /// </summary>
    private void BuildStoreHud() => _storeHud.Build(_loadout);

    private static double NavigationDegrees(double radians)
    {
        double degrees = Math.Round(radians / GlobeGeodesy.Degrees);
        return degrees < 0 ? degrees + 360 : degrees;
    }

    /// <summary>The current "STORES ..." HUD line (or a placeholder when there is none).</summary>
    private string StoreLine()
    {
        var sb = new System.Text.StringBuilder();
        _storeHud.AppendTo(sb);
        string line = sb.ToString();
        return line.Length > 0 ? line.TrimEnd('\n') : "(no stores)";
    }

    private void BuildHud()
    {
        var layer = new CanvasLayer();
        AddChild(layer);

        _hud = new Label
        {
            Position = new Vector2(24.0f, 20.0f),
            Text = "Iron Skies",
        };
        _hud.AddThemeFontSizeOverride("font_size", 18);
        _hud.AddThemeColorOverride("font_color", new Color(0.95f, 0.97f, 0.95f));
        _hud.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.8f));
        _hud.AddThemeConstantOverride("shadow_offset_x", 1);
        _hud.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_hud);

        _keyLegend = new Label
        {
            Position = new Vector2(18.0f, 696.0f),
            Text = LocalizationService.Tr("hud.key_legend_sp"),
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _keyLegend.AddThemeFontSizeOverride("font_size", 11);
        _keyLegend.AddThemeColorOverride("font_color", new Color(0.82f, 0.86f, 0.82f, 0.92f));
        _keyLegend.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _keyLegend.AddThemeConstantOverride("shadow_offset_x", 1);
        _keyLegend.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_keyLegend);
        if (_globe)
        {
            _navigationMapOpen = HasUserFlag("--globe-nav-map");
            _navigationMap = new GlobeNavigationMap { MouseFilter = Control.MouseFilterEnum.Ignore, Visible = false };
            layer.AddChild(_navigationMap);
            _navigationMap.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.TopRight);
            _navigationMap.OffsetLeft = -286;
            _navigationMap.OffsetRight = -20;
            _navigationMap.OffsetTop = 20;
            _navigationMap.OffsetBottom = 246;
        }

        _crosshair = new Label
        {
            Text = "+",
            Size = new Vector2(32.0f, 32.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
        };
        _crosshair.AddThemeFontSizeOverride("font_size", 22);
        _crosshair.AddThemeColorOverride("font_color", new Color(1.0f, 0.85f, 0.4f, 0.9f));
        layer.AddChild(_crosshair);

        _cockpitPanel = new CockpitPanel();
        layer.AddChild(_cockpitPanel);

        _compassPanel = new HudCompassPanel();
        layer.AddChild(_compassPanel);

        _enginePanel = new HudEnginePanel();
        layer.AddChild(_enginePanel);
        _enginePanel.Bind(_definition);

        _telemetryGraphPanel = new HudTelemetryGraphPanel();
        layer.AddChild(_telemetryGraphPanel);

        _visualCaptionsPanel = new HudVisualCaptionsPanel();
        layer.AddChild(_visualCaptionsPanel);

        if (ShouldSuppressKneeboard())
        {
            _kneeboardOpen = false;
            _kneeboardPanel = null;
        }
        else
        {
            _kneeboardPanel = new NavigationChartPanel();
            layer.AddChild(_kneeboardPanel);
            _kneeboardPanel.PointerInteractionStarted += OnNavMapPointerInteractionStarted;
            _kneeboardPanel.LargeModeChanged += OnNavMapLargeModeChanged;
            InitializeKneeboardCatalog(_kneeboardPanel);
        }

        _message = new Label
        {
            Text = "",
            Size = new Vector2(420.0f, 44.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Visible = false,
        };
        _message.AddThemeFontSizeOverride("font_size", 30);
        _message.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _message.AddThemeConstantOverride("shadow_offset_x", 2);
        _message.AddThemeConstantOverride("shadow_offset_y", 2);
        layer.AddChild(_message);

        _headTrackStatusLabel = new Label
        {
            Text = "",
            Size = new Vector2(360.0f, 28.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Visible = false,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _headTrackStatusLabel.AddThemeFontSizeOverride("font_size", 16);
        _headTrackStatusLabel.AddThemeColorOverride("font_color", new Color(0.75f, 0.96f, 0.80f));
        _headTrackStatusLabel.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _headTrackStatusLabel.AddThemeConstantOverride("shadow_offset_x", 1);
        _headTrackStatusLabel.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_headTrackStatusLabel);
        _flightAssist.BuildIndicator(layer);

        _cinemaCameraBadge = new Label
        {
            Text = "",
            Position = new Vector2(20.0f, 18.0f),
            Visible = false,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _cinemaCameraBadge.AddThemeFontSizeOverride("font_size", 12);
        _cinemaCameraBadge.AddThemeColorOverride("font_color", new Color(0.98f, 0.92f, 0.72f, 0.96f));
        _cinemaCameraBadge.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _cinemaCameraBadge.AddThemeConstantOverride("shadow_offset_x", 1);
        _cinemaCameraBadge.AddThemeConstantOverride("shadow_offset_y", 1);
        var cinemaBadgeStyle = new StyleBoxFlat
        {
            BgColor = new Color(0.05f, 0.08f, 0.07f, 0.72f),
            BorderColor = new Color(0.76f, 0.68f, 0.44f, 0.65f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 4,
            CornerRadiusTopRight = 4,
            CornerRadiusBottomLeft = 4,
            CornerRadiusBottomRight = 4,
            ContentMarginLeft = 10.0f,
            ContentMarginRight = 10.0f,
            ContentMarginTop = 4.0f,
            ContentMarginBottom = 4.0f,
        };
        _cinemaCameraBadge.AddThemeStyleboxOverride("normal", cinemaBadgeStyle);
        layer.AddChild(_cinemaCameraBadge);
        BuildBombingHud(layer);
        BuildGunnerHud();
    }

    private void ApplyHudAccessibilityStyle()
    {
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        if (_hud is not null)
        {
            _hud.Scale = new Vector2(GameSettings.HudScale, GameSettings.HudScale);
            _hud.AddThemeColorOverride(
                "font_color",
                GameSettings.HudHighContrast
                    ? new Color(0.99f, 1.00f, 0.99f)
                    : UiAccessibility.ToColor(palette.TextPrimary));
            if (GameSettings.HudHighContrast)
            {
                _hud.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 8.0f, 5.0f));
            }
            else
            {
                _hud.RemoveThemeStyleboxOverride("normal");
            }
        }

        if (_keyLegend is not null)
        {
            _keyLegend.AddThemeColorOverride(
                "font_color",
                GameSettings.HudHighContrast
                    ? new Color(0.96f, 0.98f, 0.96f)
                    : UiAccessibility.ToColor(palette.TextMuted, 0.95f));
            if (GameSettings.HudHighContrast)
            {
                _keyLegend.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 6.0f, 2.0f));
            }
            else
            {
                _keyLegend.RemoveThemeStyleboxOverride("normal");
            }
        }

        if (_crosshair is not null)
        {
            _crosshair.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.TargetReticle));
        }

        if (_message is not null)
        {
            if (GameSettings.HudHighContrast)
            {
                _message.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 12.0f, 6.0f));
            }
            else
            {
                _message.RemoveThemeStyleboxOverride("normal");
            }
        }

        _cockpitPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _compassPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _enginePanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _telemetryGraphPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
    }

    private void OnInGameSettingsChanged()
    {
        if (_keyLegend is not null)
        {
            _keyLegend.Text = LocalizationService.Tr("hud.key_legend_sp");
        }

        ApplyGraphicsQuality();
        ApplyHudAccessibilityStyle();
        SyncHeadTrackingConfig();
        if (!GameSettings.CockpitCameraShakeEnabled)
        {
            _cockpitLifeState.Reset();
            _cockpitImpulseModel.Reset();
            _cockpitViewStabilizer.Reset();
        }
        _mapEditor?.ApplyAccessibility();
        _sortieDebriefPanel?.ApplyAccessibility();
        if (_sim is not null)
        {
            Vector2 viewport = GetViewport().GetVisibleRect().Size;
            _compassPanel.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _enginePanel.SyncFrom(
                _sim, in _lastPlayerControls, GameSettings.HudScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            _telemetryGraphPanel.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _visualCaptionsPanel.RefreshPresentation(
                GameSettings.HudScale, GameSettings.UiTextScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            if (_kneeboardPanel is not null)
            {
                float bottomReserve = _enginePanel.Visible
                    ? _enginePanel.Size.Y * Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f) + 30.0f
                    : 0.0f;
                _kneeboardPanel.RefreshPlacement(GameSettings.HudScale, viewport, bottomReserve);
            }
        }
    }

}
