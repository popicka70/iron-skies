using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double UniversalZoneUpdateThresholdDeg = 0.05;

    private GeodeticTerrain? _universalGlobeTerrain;
    private RegionalZoneManager? _regionalZoneManager;
    private AirfieldCatalog? _universalAirfieldCatalog;
    private AirfieldPlacementSpec[] _universalGlobalAirfields = Array.Empty<AirfieldPlacementSpec>();
    private AirfieldSurface? _universalAirfieldSurface;
    private double _lastZoneLatDeg = double.NaN;
    private double _lastZoneLonDeg = double.NaN;

    private (double LatDeg, double LonDeg) ResolveUniversalAnchorDegrees()
    {
        if (_geodeticSpawn is { } spawnGeo)
        {
            return (spawnGeo.Latitude * GlobeTangentAnchor.RadToDeg,
                GlobeTangentAnchor.WrapLonDeg(spawnGeo.Longitude * GlobeTangentAnchor.RadToDeg));
        }

        if (TheatreCatalog.FindStartLocation(_startLocationId) is { } startEntry)
        {
            return (startEntry.Latitude, GlobeTangentAnchor.WrapLonDeg(startEntry.Longitude));
        }

        return (51.50, -0.12);
    }

    private void InitUniversalRegionalZones(double latDeg, double lonDeg)
    {
        if (_regionalZoneManager is not null)
        {
            UpdateUniversalRegionalZones(latDeg, lonDeg, force: true);
            return;
        }

        var manager = new RegionalZoneManager();
        manager.ZoneActivated += zone =>
            GD.Print(FormattableString.Invariant(
                $"[regional-zone] activated id={zone.Id} crs={zone.Crs} active={manager.ActiveZones.Count}"));
        manager.ZoneDeactivated += zone =>
            GD.Print(FormattableString.Invariant(
                $"[regional-zone] deactivated id={zone.Id} crs={zone.Crs} active={manager.ActiveZones.Count}"));
        _regionalZoneManager = manager;
        GD.Print(FormattableString.Invariant(
            $"[regional-zone] initialized installed={manager.InstalledZones.Count} total={manager.Registry.Count}"));
        UpdateUniversalRegionalZones(latDeg, lonDeg, force: true);
    }

    private void UpdateUniversalRegionalZones(double latDeg, double lonDeg, bool force = false)
    {
        if (_regionalZoneManager is null || !double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
        {
            return;
        }

        double wrappedLon = GlobeTangentAnchor.WrapLonDeg(lonDeg);
        if (!force
            && !double.IsNaN(_lastZoneLatDeg)
            && Math.Abs(latDeg - _lastZoneLatDeg) < UniversalZoneUpdateThresholdDeg
            && Math.Abs(GlobeTangentAnchor.WrapLonDeg(wrappedLon - _lastZoneLonDeg)) < UniversalZoneUpdateThresholdDeg)
        {
            return;
        }

        _lastZoneLatDeg = latDeg;
        _lastZoneLonDeg = wrappedLon;
        _regionalZoneManager.UpdateObservers(latDeg, wrappedLon);
        if (_worldRoot is not null && _universalAirfieldSurface is not null)
        {
            SyncUniversalSceneryZone(latDeg, wrappedLon, immediate: false);
        }
    }

    private void UpdateUniversalRegionalZonesFromCurrentSim(bool force = false)
    {
        if (_regionalZoneManager is null || _renderOrigin.Globe is not { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            return;
        }

        if (uGlobe.Anchor.TryUnproject(_sim.State.Position.X, _sim.State.Position.Y, out _, out double latRad, out double lonRad))
        {
            UpdateUniversalRegionalZones(
                latRad * GlobeTangentAnchor.RadToDeg,
                lonRad * GlobeTangentAnchor.RadToDeg,
                force);
        }
        else
        {
            UpdateUniversalRegionalZones(uGlobe.AnchorLatitudeDeg, uGlobe.AnchorLongitudeDeg, force);
        }
    }

    private GlobeFlight CreateUniversalGlobeFlight(AircraftState state, bool airborne)
    {
        GlobeRender uGlobe = _renderOrigin.Globe
            ?? throw new InvalidOperationException("Universal globe render frame is not initialized.");
        return new GlobeFlight(
            uGlobe.Anchor,
            _universalGlobeTerrain,
            _ground,
            state,
            _definition,
            airborne,
            uGlobe.ActiveDatum,
            anchorProvider: () => uGlobe.Anchor,
            radialGravity: HasUserFlag("--globe-radial-gravity"),
            diagnostics: _globeCombatDiagnostics);
    }

    private AirfieldStreamer BuildUniversalGlobeAirfields(GlobeRender universalGlobe)
    {
        MissionDate? missionDate = ResolveMissionDate();
        AirfieldCatalog rawCatalog = Airfield.LoadCatalog().FilterForEarthGlobe();
        AirfieldCatalog catalog = missionDate.HasValue ? rawCatalog.FilterForDate(missionDate.Value) : rawCatalog;
        AirfieldPlacementSpec[] globalSpecs = catalog.ResolveAllGlobal();
        _universalAirfieldCatalog = catalog;
        _universalGlobalAirfields = globalSpecs;

        AirfieldCatalog.ProjectAllForUniversalAnchor(
            globalSpecs,
            catalog,
            universalGlobe.Anchor,
            out AirfieldPlacementSpec[] registered,
            out AirfieldPlacementSpec[] localGraded);
        Airfield.RegisterCatalog(registered, catalog);

        _universalAirfieldSurface = new AirfieldSurface(_ground, localGraded, allowEmpty: true);
        _ground = _universalAirfieldSurface;

        AirfieldProfileLibrary airfieldProfileLibrary = Airfield.LoadProfileLibrary();
        string? airfieldProfileOpt = ReadUserOption("--airfield-profile");
        string? airfieldSurfaceOpt = ReadUserOption("--airfield-surface");
        _impulseAirfieldProfileLibrary = airfieldProfileLibrary;
        _impulseAirfieldProfileOverride = airfieldProfileOpt;
        _impulseAirfieldSurfaceOverride = airfieldSurfaceOpt;
        _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface("default", AirfieldSurfaceType.Grass, onAirfield: false);
        _cachedImpulseAirfieldIndex = int.MinValue;

        GD.Print(FormattableString.Invariant(
            $"[globe] universal airfields registered={registered.Length} localGraded={localGraded.Length}"));

        return new AirfieldStreamer(
            _heightmap,
            _heightmap.Meta.Origin,
            registered,
            airfieldProfileLibrary,
            UniversalGlobeTheatreId,
            airfieldProfileOpt,
            airfieldSurfaceOpt,
            null,
            () => _weatherPreset,
            universalGlobe,
            enableProps: !HasUserFlag("--no-airfield-props"),
            airfieldSurface: _universalAirfieldSurface);
    }

    private void ReprojectUniversalAirfieldsForAnchor(GlobeTangentAnchor anchor)
    {
        if (_universalGlobalAirfields.Length == 0)
        {
            return;
        }

        AirfieldCatalog.ProjectAllForUniversalAnchor(
            _universalGlobalAirfields,
            _universalAirfieldCatalog,
            anchor,
            out AirfieldPlacementSpec[] registered,
            out AirfieldPlacementSpec[] localGraded);
        Airfield.RegisterCatalog(registered, _universalAirfieldCatalog);
        _universalAirfieldSurface?.ReplaceAirfields(localGraded, allowEmpty: true);
        _airfields?.OnUniversalAnchorRebased();
    }

    private void LogUniversalSpawnPackCoverage(double latDeg, double lonDeg)
    {
        if (_universalGlobeTerrain is null || !double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
        {
            return;
        }

        double wrappedLon = GlobeTangentAnchor.WrapLonDeg(lonDeg);
        var key = new GeodeticTerrain.Key(
            GeodeticTerrain.WrapLonDeg((int)Math.Floor(wrappedLon)),
            Math.Clamp((int)Math.Floor(latDeg), -90, 89));
        if (_universalGlobeTerrain.HasPage(key))
        {
            return;
        }

        string packHint = "a regional geodetic terrain pack";
        RegionalZoneRegistry reg = RegionalZoneRegistry.Default;
        for (int i = 0; i < reg.Count; i++)
        {
            RegionalZoneDescriptor zone = reg.GetAt(i);
            if (!string.IsNullOrEmpty(zone.PackSubdir)
                && RegionalZoneRegistry.DistanceToZoneKm(zone, latDeg, wrappedLon) <= 1.0)
            {
                packHint = $"{zone.DisplayName} ({zone.PackSubdir})";
                break;
            }
        }

        GD.PushWarning(FormattableString.Invariant(
            $"[globe] coarse ETOPO1 base DEM at ({latDeg:F3}, {wrappedLon:F3}): high-res pack '{packHint}' is not installed locally (install world packs or copy game/assets/terrain/<pack> to see coastlines & satellite imagery)."));
    }

    private void RebaseUniversalAnchorForSpawn(double latDeg, double lonDeg)
    {
        if (_renderOrigin.Globe is not { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            return;
        }

        double wrappedLon = GlobeTangentAnchor.WrapLonDeg(lonDeg);
        if (Math.Abs(uGlobe.AnchorLatitudeDeg - latDeg) > 1e-6
            || Math.Abs(GlobeTangentAnchor.WrapLonDeg(uGlobe.AnchorLongitudeDeg - wrappedLon)) > 1e-6)
        {
            var newAnchor = GlobeTangentAnchor.FromDegrees(latDeg, wrappedLon);
            uGlobe.RebaseAnchor(newAnchor, 0.0, 0.0);
            CloudFields.ActiveUniversalAnchor = newAnchor;
            _terrain?.BeginUniversalAnchorRebase();
            ReprojectUniversalAirfieldsForAnchor(newAnchor);
            _groundClutter?.OnUniversalAnchorRebased();
        }

        UpdateUniversalRegionalZones(latDeg, wrappedLon, force: true);
        LogUniversalSpawnPackCoverage(latDeg, wrappedLon);
    }
}
