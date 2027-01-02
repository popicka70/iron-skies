using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Universal round-Earth globe (<c>earth-globe</c> / <c>--universal-globe</c>) client and
/// dedicated-server bootstrap helpers for <see cref="MultiplayerMain"/> (ADR-0076, Spec 0193).
/// Keeps <c>MultiplayerMain.cs</c> and <c>MultiplayerMain.Network.cs</c> safely below the 1,200-line cap.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const double MpZoneUpdateThresholdDeg = 0.05;

    private bool _universalGlobe;
    private bool _emptyGlobeOcean;
    private GeodeticTerrain? _universalGlobeTerrain;
    private RegionalZoneManager? _mpRegionalZoneManager;
    private double _mpLastZoneLatDeg = double.NaN;
    private double _mpLastZoneLonDeg = double.NaN;
    private double? _cliSpawnLatDeg;
    private double? _cliSpawnLonDeg;

    private bool InitUniversalGlobeCliOptions(string? explicitTheatre)
    {
        _emptyGlobeOcean = HasFlag(GeodeticTerrain.EmptyGlobeOceanFlag);
        _universalGlobe = HasFlag("--universal-globe")
            || TheatreCatalog.IsUniversalGlobe(explicitTheatre)
            || TheatreCatalog.IsUniversalGlobe(LaunchConfig.ServerTheatre);
        if (_universalGlobe)
        {
            _globe = true;
        }

        if (double.TryParse(ReadOption("--spawn-lat"), NumberStyles.Float, CultureInfo.InvariantCulture, out double lat)
            && double.TryParse(ReadOption("--spawn-lon"), NumberStyles.Float, CultureInfo.InvariantCulture, out double lon)
            && double.IsFinite(lat) && double.IsFinite(lon))
        {
            _cliSpawnLatDeg = lat;
            _cliSpawnLonDeg = lon;
        }

        return _universalGlobe;
    }

    private void InitUniversalGlobeWorldForMp(out string terrainDirectory, out string terrainOsmPath)
    {
        GlobeRender.SetActiveTheatre(TheatreCatalog.EarthGlobeId);
        GlobeGeodesy.ResetUniversalUtmCallCounter();

        double initLatDeg = _cliSpawnLatDeg ?? 51.50;
        double initLonDeg = _cliSpawnLonDeg ?? -0.12;
        var meta = new TerrainMeta
        {
            Id = TheatreCatalog.EarthGlobeId,
            Name = "Earth — Universal Globe",
            Crs = "EPSG:4326",
            HalfExtentMeters = GlobeTangentAnchor.WindowHalfExtentMeters,
        };
        _universalGlobeTerrain = _geographic = GeodeticTerrain.CreateMultiPack(
            meta,
            allowBaseDemFallback: !_emptyGlobeOcean,
            fineCapacity: 24,
            midCapacity: 64,
            inset30Capacity: 16);
        _geographicCollision = _serverMode
            ? _universalGlobeTerrain
            : GeodeticTerrain.CreateMultiPack(meta, authoritative: true, allowBaseDemFallback: !_emptyGlobeOcean);

        var uGlobe = GlobeRender.CreateUniversal(initLatDeg, initLonDeg, showHorizon: false);
        _renderOrigin.Globe = uGlobe;
        CloudFields.ActiveUniversalAnchor = uGlobe.Anchor;

        _map = new UniversalGlobeTerrainSource(meta, _geographic, () => uGlobe.Anchor);
        _ground = new UniversalGlobeGroundSurface(_geographicCollision, () => uGlobe.Anchor);
        _riverData = new RiverData();
        _waterMask = null;
        _obstacles = NoObstacles.Instance;
        _structureObstacles = null;
        terrainDirectory = $"res://assets/terrain/{TheatreCatalog.EarthGlobeId}";
        terrainOsmPath = string.Empty;
        Airfield.RegisterCatalog(Array.Empty<AirfieldPlacementSpec>(), Airfield.LoadCatalog());

        _mpRegionalZoneManager = new RegionalZoneManager();
        _mpRegionalZoneManager.UpdateObservers(initLatDeg, initLonDeg);
        GD.Print(FormattableString.Invariant(
            $"[universal-globe-mp] ready server={_serverMode} packs={_geographic.MountedPacks.Count} baseDem={!_emptyGlobeOcean} installedZones={_mpRegionalZoneManager.InstalledZones.Count} utmCalls={GlobeGeodesy.UniversalModeUtmCalls}"));
    }

    private Vec3 ResolveInitialLocalPositionOnWelcome(Vec3 welcomeEcef)
    {
        if (_universalGlobe && _renderOrigin.Globe is { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            GlobeTangentAnchor.FromEcefGeodetic(welcomeEcef, out double latRad, out double lonRad, out double ellipH);
            double latDeg = latRad * GlobeTangentAnchor.RadToDeg;
            double lonDeg = GlobeTangentAnchor.WrapLonDeg(lonRad * GlobeTangentAnchor.RadToDeg);
            var anchor = GlobeTangentAnchor.FromGeodetic(latRad, lonRad);
            uGlobe.RebaseAnchor(anchor, 0.0, 0.0);
            CloudFields.ActiveUniversalAnchor = anchor;
            _terrain?.BeginUniversalAnchorRebase();
            UpdateMpRegionalZones(latDeg, lonDeg, force: true);
            double undulation = uGlobe.ActiveDatum.Undulation(latRad, lonRad);
            GD.Print(FormattableString.Invariant(
                $"[universal-globe-client] welcome lat={latDeg:F4} lon={lonDeg:F4} hMsl={ellipH - undulation:F1}m packs={_universalGlobeTerrain?.MountedPacks.Count ?? 0} utmCalls={GlobeGeodesy.UniversalModeUtmCalls}"));
            return new Vec3(0.0, 0.0, ellipH - undulation);
        }

        return _renderOrigin.Globe?.TryGridAtEcef(welcomeEcef, out Vec3 grid) == true ? grid : welcomeEcef;
    }

    private GlobeFlight CreateMpGlobeFlight(AircraftState localState)
    {
        if (_universalGlobe && _renderOrigin.Globe is { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            return new GlobeFlight(
                uGlobe.Anchor,
                _geographicCollision,
                _ground,
                localState,
                _definition,
                airborne: true,
                uGlobe.ActiveDatum,
                anchorProvider: () => uGlobe.Anchor);
        }

        return new GlobeFlight(
            _map.Meta.Origin, _clientGlobeGround?.AirborneSurface ?? _ground, localState, _definition, airborne: true);
    }

    private bool UpdateMpUniversalAnchorAndZones(bool force)
    {
        if (_renderOrigin.Globe is not { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe || _localSim is null)
        {
            return false;
        }

        bool anchorRebased = false;
        if (_renderOrigin.UpdateAnchorIfNeeded(_localSim.State.Position.X, _localSim.State.Position.Y, out GlobeTangentAnchor newAnchor))
        {
            anchorRebased = true;
            _localGlobe?.RebaseAnchor(newAnchor, _localSim.State);
            CloudFields.ActiveUniversalAnchor = newAnchor;
            _terrain?.BeginUniversalAnchorRebase();
        }
        else
        {
            CloudFields.ActiveUniversalAnchor = uGlobe.Anchor;
        }

        if (uGlobe.Anchor.TryUnproject(_localSim.State.Position.X, _localSim.State.Position.Y, out _, out double latRad, out double lonRad))
        {
            UpdateMpRegionalZones(latRad * GlobeTangentAnchor.RadToDeg, lonRad * GlobeTangentAnchor.RadToDeg, anchorRebased || force);
        }
        return anchorRebased;
    }

    private Func<GlobeNetworkGround>? CreateServerGlobeGroundFactory(
        string theatreId, bool isGlobeNative, GeodeticTerrain.Catalog? catalog)
    {
        if (_universalGlobe && _universalGlobeTerrain is { } uTerrain)
        {
            var sharedUniversal = new GlobeNetworkGround(uTerrain, _ground, _ground);
            return () => sharedUniversal;
        }

        if (catalog is not { } globeCatalog)
        {
            return null;
        }

        RiverData? srvRivers = _geographicCollision is { } srvCol
            ? (srvCol.HalfExtent == _map.HalfExtent
                ? _riverData
                : (isGlobeNative
                    ? new RiverData()
                    : RiverData.Load("res://assets/water/europe-rivers.json", _terrainOsmPath, srvCol)))
            : null;
        Heightmap? normandy = string.Equals(theatreId, TheatreCatalog.EuropeId, StringComparison.OrdinalIgnoreCase)
            ? Heightmap.Load(TheatreCatalog.Directory(TheatreCatalog.DefaultId))
            : null;
        GlobeNetworkGround sharedServerGround = GlobeNetworkGround.Create(
            GeodeticTerrain.CreateServerShared(_map.Meta, globeCatalog, normandy),
            srvRivers!,
            _waterMask,
            Airfield.RegisteredAirfields as AirfieldPlacementSpec[] ?? [.. Airfield.RegisteredAirfields]);
        return () => sharedServerGround;
    }

    private void UpdateMpRegionalZones(double latDeg, double lonDeg, bool force)
    {
        if (_mpRegionalZoneManager is null || !double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
        {
            return;
        }

        double wrappedLon = GlobeTangentAnchor.WrapLonDeg(lonDeg);
        if (!force
            && !double.IsNaN(_mpLastZoneLatDeg)
            && Math.Abs(latDeg - _mpLastZoneLatDeg) < MpZoneUpdateThresholdDeg
            && Math.Abs(GlobeTangentAnchor.WrapLonDeg(wrappedLon - _mpLastZoneLonDeg)) < MpZoneUpdateThresholdDeg)
        {
            return;
        }

        _mpLastZoneLatDeg = latDeg;
        _mpLastZoneLonDeg = wrappedLon;
        _mpRegionalZoneManager.UpdateObservers(latDeg, wrappedLon);
    }
}
