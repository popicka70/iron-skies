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
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.Map;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private bool ShouldSuppressKneeboard() =>
        DisplayServer.GetName() == "headless"
        || _takeoffTest || _missionTest || _strikeTest || _formationTest
        || _gunnerTest || _destructionTest || _damageTest
        || _warmupTest || _benchmarkMode || _perfBox
        || _mapEditorSmoke || HasUserFlag("--trim-test")
        || ReadUserOption("--terrain-lod-capture") is not null
        || ReadUserOption("--ortho-capture") is not null;

    private bool ShouldSuppressPilotGVision() =>
        DisplayServer.GetName() == "headless"
        || _takeoffTest || _missionTest || _strikeTest || _formationTest
        || _gunnerTest || _destructionTest || _damageTest
        || _structuresTest || _forestsTest || _traversalTest
        || _warmupTest || _benchmarkMode || _perfBox
        || _replaying || _mapEditorSmoke
        || HasUserFlag("--trim-test")
        || HasUserFlag("--globe-profile")
        || ReadUserOption("--terrain-lod-capture") is not null
        || ReadUserOption("--ortho-capture") is not null
        || ReadUserOption("--menu-shot") is not null;

    private bool ShouldSuppressDemoStrafeImpacts() => ShouldSuppressPilotGVision();

    private bool ShouldSuppressSortieDebrief() => ShouldSuppressPilotGVision();

    private void UpdateSortieDebrief(double delta)
    {
        if (_sim is null)
        {
            return;
        }

        // Drain observational weapon target hits (0 B allocation).
        long impactTotal = _sim.Weapons.ImpactEventTotal;
        if (impactTotal < _debriefPrevWeaponImpactSeq)
        {
            _debriefPrevWeaponImpactSeq = 0;
            _debriefWeaponHits = 0;
        }

        long oldest = impactTotal - _sim.Weapons.ImpactEventCount;
        if (_debriefPrevWeaponImpactSeq < oldest)
        {
            _debriefPrevWeaponImpactSeq = oldest;
        }

        while (_debriefPrevWeaponImpactSeq < impactTotal)
        {
            if (_sim.Weapons.TryGetImpactEvent(_debriefPrevWeaponImpactSeq, out ProjectileImpactEvent ev)
                && ev.Kind == ProjectileImpactKind.Target)
            {
                _debriefWeaponHits++;
            }

            _debriefPrevWeaponImpactSeq++;
        }

        int roundsFired = 0;
        int slotCount = _sim.Weapons.SlotCount;
        for (int i = 0; i < slotCount; i++)
        {
            roundsFired += _sim.Weapons.SlotFiredCount(i);
        }

        int strikeTargetsDestroyed = 0;
        for (int i = 0; i < _missionTargets.Count; i++)
        {
            if (!_missionTargets[i].Alive)
            {
                strikeTargetsDestroyed++;
            }
        }

        int ordnanceReleased = System.Math.Max(0, _debriefInitialStores - _sim.Stores.RemainingStores);
        double vx = _sim.State.VelocityEnu.X;
        double vy = _sim.State.VelocityEnu.Y;
        double groundSpeedMs = DeterministicMath.Sqrt(vx * vx + vy * vy);
        double iasMs = DeterministicMath.Sqrt(
            System.Math.Max(0.0, 2.0 * _sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3));

        var frame = new SortieFrameInput(
            DeltaSeconds: delta,
            GroundSpeedMs: groundSpeedMs,
            IndicatedAirspeedMs: iasMs,
            AltitudeMeters: _sim.State.AltitudeMeters,
            LoadFactorG: _sim.Telemetry.LoadFactorG,
            VerticalSpeedMs: _sim.State.VelocityEnu.Z,
            OnGround: _sim.Telemetry.OnGround,
            AirframeLost: _sim.Destroyed || _sim.Crashed,
            MissionComplete: _mission?.Complete == true,
            EnemyFightersDowned: EnemiesDown(),
            BombersDowned: BombersDown(),
            StrikeTargetsDestroyed: strikeTargetsDestroyed,
            RoundsFired: roundsFired,
            RoundsHit: _debriefWeaponHits,
            OrdnanceReleased: ordnanceReleased);

        _sortieDebriefModel.Step(in frame);

        if (_sortieDebriefPanel is { IsOpen: true } && _demoDebriefMode == SortieDebriefDemoMode.None)
        {
            _sortieDebriefPanel.SyncLiveSnapshot(_sortieDebriefModel.Evaluate());
        }
    }

    private void ToggleSortieDebrief()
    {
        if (_sortieDebriefPanel is null)
        {
            return;
        }

        if (_sortieDebriefPanel.IsOpen)
        {
            _sortieDebriefPanel.Close();
        }
        else
        {
            OpenSortieDebriefOverlay();
        }
    }

    private void OpenSortieDebriefFromMenu()
    {
        OpenSortieDebriefOverlay();
    }

    private void OpenSortieDebriefOverlay()
    {
        if (_sortieDebriefPanel is null)
        {
            return;
        }

        if (_demoDebriefMode == SortieDebriefDemoMode.None)
        {
            _sortieDebriefPanel.SyncLiveSnapshot(_sortieDebriefModel.Evaluate());
        }

        Input.MouseMode = Input.MouseModeEnum.Visible;
        _sortieDebriefPanel.Open();
    }

    private void OnSortieDebriefClosed()
    {
        if (!_inGameMenu.IsOpen && _mapEditor is not { IsEditing: true })
        {
            SyncMouseModeForActiveView();
        }
    }

    private void OnNavMapPointerInteractionStarted()
    {
        _crewControl.OnUiOverlayPointerPressed();
    }

    private void OnNavMapLargeModeChanged(bool largeOpen)
    {
        _kneeboardOpen = _kneeboardPanel?.IsAnyOpen ?? false;
        if (!largeOpen)
        {
            _crewControl.OnUiOverlayClosed(Input.IsMouseButtonPressed(MouseButton.Left));
        }

        SyncMouseModeForActiveView();
    }

    private void InitializeKneeboardCatalog(NavigationChartPanel panel)
    {
        TerrainOrigin origin = _heightmap.Meta.Origin;
        AirfieldCatalog airfieldCatalog = Airfield.RegisteredCatalog;
        AirfieldPlacementSpec[] specs = Airfield.RegisteredAirfields;
        var airfields = new KneeboardAirfieldEntry[specs.Length];
        for (int i = 0; i < specs.Length; i++)
        {
            AirfieldPlacementSpec resolved = specs[i];
            AirfieldSpec? afSpec = airfieldCatalog.FindById(resolved.Id);
            string displayName = afSpec?.Name ?? resolved.Id;
            airfields[i] = new KneeboardAirfieldEntry(
                KneeboardMapModel.ShortenAirfieldName(displayName),
                resolved.CenterEast,
                resolved.CenterNorth,
                resolved.Latitude,
                resolved.Longitude,
                resolved.TrueHeadingDeg,
                resolved.LengthMeters,
                resolved.IsDefault,
                afSpec?.Tier ?? 1);
        }

        panel.Configure(_definition.DisplayName, airfields, origin, _riverData);
        panel.SetTerrainSource(_heightmap, _waterMask, _terrainDirectory, origin, _railGraph, _roadGraph, _structures);

        if (_navMapInitialZoomKm > 0.0)
        {
            panel.SetZoomHalfExtent(_navMapInitialZoomKm * 1000.0, forLarge: _navMapInitialMode == NavMapDisplayMode.Large);
        }
        else
        {
            KneeboardZoomScale initialZoom = _kneeboardInitialZoom >= 0
                ? (KneeboardZoomScale)_kneeboardInitialZoom
                : (_hasScenarioOverride && _scenario.UseApproachGeometry
                    ? KneeboardZoomScale.Approach
                    : KneeboardZoomScale.Sector);
            panel.SetZoomScale(initialZoom);
        }

        if (!string.IsNullOrWhiteSpace(_navMapOnlineDemoOp))
        {
            PopulateNavMapOnlineDemo(panel, _navMapOnlineDemoOp.Trim());
        }

        if (_navMapInitialMode != NavMapDisplayMode.Hidden)
        {
            panel.SetDisplayMode(_navMapInitialMode);
            _kneeboardOpen = true;
            if (_navMapInitialRadioTab)
            {
                panel.SetRightDrawerTab(NavRightDrawerTab.RadioAndOps);
            }
            else if (_navMapInitialLegend)
            {
                panel.SetLegendOpen(true);
            }
        }
    }

    private void PopulateNavMapOnlineDemo(NavigationChartPanel panel, string opSlug)
    {
        string opPath = $"res://assets/online_operations/{opSlug}.json";
        if (!FileAccess.FileExists(opPath))
        {
            GD.PushWarning($"[navmap-demo] operation file not found: {opPath}");
            return;
        }

        try
        {
            OperationDefinition op = OperationDefinition.Parse(FileAccess.GetFileAsString(opPath));
            AirfieldCatalog catalog = Airfield.LoadCatalog().FilterForDate(op.MissionDate);
            var director = new OnlineMissionDirector(op, catalog);
            director.Tick(960.0);

            OnlineBriefingPacket briefing = director.BuildBriefingPacket();
            OnlineFrontlinePacket frontline = director.BuildFrontlinePacket();
            OnlineObjectivePacket objectives = director.BuildObjectivePacket();
            string coalition = op.Coalitions.Length > 0 ? op.Coalitions[0].Id : "allies";

            panel.SetOnlineBriefing(briefing, coalition);

            var alerts = new List<OnlineGciSectorAlert>();
            if (frontline.Sectors.Count > 0)
            {
                OnlineFrontlineSector focusSec = frontline.Sectors[0];
                for (int i = 0; i < frontline.Sectors.Count; i++)
                {
                    if (frontline.Sectors[i].Name.Contains("Prokhorovka", StringComparison.OrdinalIgnoreCase)
                        || frontline.Sectors[i].Contested)
                    {
                        focusSec = frontline.Sectors[i];
                        break;
                    }
                }

                double playerLat = _globeFlight is { } gf ? gf.PositionMsl.Latitude / GlobeGeodesy.Degrees : focusSec.Lat + 0.32;
                double playerLon = _globeFlight is { } gf2 ? gf2.PositionMsl.Longitude / GlobeGeodesy.Degrees : focusSec.Lon - 0.14;
                double playerHdg = _globeFlight is { } gf3 ? gf3.TrueHeading / GlobeGeodesy.Degrees : 120.0;
                double playerAlt = _sim?.State.AltitudeMeters ?? 2200.0;

                NavigationChartViewportModel.ComputeLegBetween(
                    0, 0, playerLat, playerLon, 0, 0, focusSec.Lat, focusSec.Lon, true, out double brg, out double distKm);
                ushort brgU = (ushort)((int)Math.Round(brg) % 360);
                ushort rngU = (ushort)Math.Clamp((int)Math.Round(distKm), 2, 400);
                byte angels = 10;

                alerts.Add(new OnlineGciSectorAlert(
                    focusSec.Id,
                    focusSec.Name,
                    focusSec.Lat,
                    focusSec.Lon,
                    Math.Clamp(focusSec.RadiusKm, 14.0, 28.0),
                    OnlineGciCalloutKind.BanditVector,
                    brgU,
                    rngU,
                    angels,
                    HeadingOctant: 6,
                    ContactSize: 4,
                    RemainingSeconds: 42.0,
                    MaxDurationSeconds: 45.0,
                    ReportedLat: focusSec.Lat + 0.03,
                    ReportedLon: focusSec.Lon - 0.02,
                    HasReportedPoint: true));

                string steerToken = OnlineRadioGuidanceFormatter.FormatSteerToken(
                    brgU, playerHdg, hasLivePilot: true, static (k, a) => LocalizationService.TrArgs(k, a));
                string altToken = OnlineRadioGuidanceFormatter.FormatAltitudeToken(
                    angels, playerAlt, hasLivePilot: true, static (k, a) => LocalizationService.TrArgs(k, a));
                RadioCommsEntry sample1 = RadioCommsService.Emit(
                    60.0, RadioMessageId.GciBanditVector,
                    LocalizationService.Tr("online.gci.size.flight", 4),
                    steerToken, rngU.ToString(CultureInfo.InvariantCulture), altToken,
                    LocalizationService.Tr("online.gci.octant.w"), focusSec.Name);

                panel.PushRadioLogEntry(new NavRadioLogEntry(
                    60.0, LocalizationService.Tr("online.radio.tag_gci"), sample1.FormattedText,
                    OnlineGciCalloutKind.BanditVector, focusSec.Id, focusSec.Name,
                    focusSec.Lat, focusSec.Lon, true, brgU, rngU));

                if (frontline.Sectors.Count > 1)
                {
                    OnlineFrontlineSector s2 = frontline.Sectors[frontline.Sectors.Count - 1];
                    NavigationChartViewportModel.ComputeLegBetween(
                        0, 0, playerLat, playerLon, 0, 0, s2.Lat, s2.Lon, true, out double brg2, out double dist2);
                    ushort brg2U = (ushort)((int)Math.Round(brg2) % 360);
                    ushort rng2U = (ushort)Math.Clamp((int)Math.Round(dist2), 2, 400);
                    string steer2 = OnlineRadioGuidanceFormatter.FormatSteerToken(
                        brg2U, playerHdg, hasLivePilot: true, static (k, a) => LocalizationService.TrArgs(k, a));
                    RadioCommsEntry sample2 = RadioCommsService.Emit(
                        45.0, RadioMessageId.GciStrikeVector, steer2, rng2U.ToString(CultureInfo.InvariantCulture), s2.Name);
                    panel.PushRadioLogEntry(new NavRadioLogEntry(
                        45.0, LocalizationService.Tr("online.radio.tag_ops"), sample2.FormattedText,
                        OnlineGciCalloutKind.StrikeVector, s2.Id, s2.Name,
                        s2.Lat, s2.Lon, true, brg2U, rng2U));
                }
            }

            panel.SetOnlineOperationOverlay(frontline, objectives, coalition, alerts);
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[navmap-demo] failed to build demo overlay for {opSlug}: {ex.Message}");
        }
    }

    private void SyncKneeboardPanel(double headingDeg, Vector2 hudViewport, bool paused)
    {
        if (_kneeboardPanel is null)
        {
            return;
        }

        _kneeboardOpen = _kneeboardPanel.IsAnyOpen;
        bool show = _hudVisible && _kneeboardOpen && !paused;
        _kneeboardPanel.Visible = show;
        if (!show)
        {
            return;
        }

        _kneeboardPanel.SetTrafficGraphs(_railGraph, _roadGraph, _structures);

        double eastM = _sim.State.Position.X;
        double northM = _sim.State.Position.Y;
        bool useGlobe = _globeFlight is not null;
        double latDeg = 0.0;
        double lonDeg = 0.0;
        if (_globeFlight is { } gf)
        {
            latDeg = gf.PositionMsl.Latitude / GlobeGeodesy.Degrees;
            lonDeg = gf.PositionMsl.Longitude / GlobeGeodesy.Degrees;
        }

        double agl = _globeFlight?.HeightAboveGround
            ?? (_sim.State.AltitudeMeters - _ground.HeightAt(eastM, northM));

        double windFromDeg;
        double windSpeedMs;
        if (_weatherVisual?.LatestSample is { } wxSample)
        {
            windFromDeg = wxSample.WindDirectionDeg;
            windSpeedMs = wxSample.WindSpeedMs;
        }
        else if (!useGlobe)
        {
            KneeboardMapModel.ComputeWindFromEnu(
                _sim.WindVelocityEnu.X,
                _sim.WindVelocityEnu.Y,
                out windFromDeg,
                out windSpeedMs);
            if (windSpeedMs < 0.05 && _weatherPreset is not null)
            {
                windFromDeg = _weatherPreset.SurfaceWindDirectionDeg;
                windSpeedMs = _weatherPreset.SurfaceWindSpeedMs;
            }
        }
        else
        {
            windFromDeg = _weatherPreset?.SurfaceWindDirectionDeg ?? 0.0;
            windSpeedMs = _weatherPreset?.SurfaceWindSpeedMs ?? 0.0;
        }

        _kneeboardPanel.BeginEntities();

        for (int i = 0; i < _wingmen.Count; i++)
        {
            Wingman w = _wingmen[i];
            Vec3 wp = w.Sim.State.Position;
            double wLat = 0.0;
            double wLon = 0.0;
            double wHdg;
            if (w.Globe is { } wg)
            {
                wLat = wg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
                wLon = wg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
                wHdg = wg.TrueHeading / GlobeGeodesy.Degrees;
            }
            else
            {
                wHdg = HudCompassModel.HeadingDegreesFromEnuOrientation(w.Sim.State.Orientation);
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.FriendlyWingman,
                wp.X, wp.Y, wLat, wLon, wHdg, Alive: true));
        }

        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy e = _enemies[i];
            if (e.Down)
            {
                continue;
            }

            Vec3 ep = e.Sim.State.Position;
            double eLat = 0.0;
            double eLon = 0.0;
            double eHdg;
            if (e.Globe is { } eg)
            {
                eLat = eg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
                eLon = eg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
                eHdg = eg.TrueHeading / GlobeGeodesy.Degrees;
            }
            else
            {
                eHdg = HudCompassModel.HeadingDegreesFromEnuOrientation(e.Sim.State.Orientation);
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.EnemyFighter,
                ep.X, ep.Y, eLat, eLon, eHdg, Alive: true));
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber b = _bombers[i];
            if (b.Down)
            {
                continue;
            }

            Vec3 bp = b.Sim.State.Position;
            double bLat = 0.0;
            double bLon = 0.0;
            double bHdg;
            if (b.Globe is { } bg)
            {
                bLat = bg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
                bLon = bg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
                bHdg = bg.TrueHeading / GlobeGeodesy.Degrees;
            }
            else
            {
                bHdg = HudCompassModel.HeadingDegreesFromEnuOrientation(b.Sim.State.Orientation);
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.Bomber,
                bp.X, bp.Y, bLat, bLon, bHdg, Alive: true));
        }

        for (int i = 0; i < _missionTargets.Count; i++)
        {
            DamageTarget t = _missionTargets[i];
            if (!t.Alive)
            {
                continue;
            }

            Vec3 tp = CombatGridPosition(t.Position);
            double tLat = 0.0;
            double tLon = 0.0;
            if (useGlobe)
            {
                GlobeGeodesy.Geodetic tg = GlobeGeodesy.FromEcef(t.Position);
                tLat = tg.Latitude / GlobeGeodesy.Degrees;
                tLon = tg.Longitude / GlobeGeodesy.Degrees;
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.StrikeTarget,
                tp.X, tp.Y, tLat, tLon, 0.0, Alive: true));
        }

        float bottomReserve = _enginePanel.Visible
            ? _enginePanel.Size.Y * Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f) + 30.0f
            : 0.0f;

        var snapshot = new KneeboardPlayerSnapshot(
            eastM,
            northM,
            latDeg,
            lonDeg,
            useGlobe,
            headingDeg,
            _sim.Telemetry.SpeedMs,
            _sim.State.AltitudeMeters,
            agl,
            windFromDeg,
            windSpeedMs,
            _atmosphere.SunElevationDegrees);

        bool gunnerCaptured = _cameraMode == CameraMode.Gunner
            && _crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner)
            && Input.MouseMode == Input.MouseModeEnum.Captured;
        _kneeboardPanel.SyncFrom(in snapshot, GameSettings.HudScale, hudViewport, bottomReserve, gunnerCaptured);
    }

}
