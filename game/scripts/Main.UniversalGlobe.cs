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
        }

        UpdateUniversalRegionalZones(latDeg, wrappedLon, force: true);
    }
}
