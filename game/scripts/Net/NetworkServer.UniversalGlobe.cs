using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Universal round-Earth globe multiplayer server support (ADR-0076, Spec 0193):
/// multi-AO <see cref="GeodeticTerrain.CreateMultiPack"/> + <see cref="RegionalZoneManager"/>
/// residency for simultaneous players anywhere on Earth (e.g. London and Guadalcanal
/// concurrently inside bounded RAM), pack-compatibility awareness, and zero UTM calls.
/// </summary>
public sealed partial class NetworkServer
{
    private readonly record struct UniversalSpawnAo(
        string Label, double LatDeg, double LonDeg, double AltMslM, double HeadingDeg);

    private static readonly UniversalSpawnAo[] UniversalNetTestSpawns =
    [
        new("London",       51.50,  -0.12, 3_000.0,  90.0),
        new("Guadalcanal",  -9.43, 160.05, 3_000.0, 270.0),
        new("DateLine",      0.00, 179.95, 3_000.0,  90.0),
        new("PearlHarbor",  21.35,-157.95, 3_000.0,   0.0),
    ];

    internal bool UniversalGlobe { get; init; }
    internal bool UniversalGlobeNetTest { get; init; }
    internal bool EmptyGlobeOcean { get; init; }
    internal bool RequireAoPacks { get; init; }
    internal double? UniversalSpawnLatDeg { get; init; }
    internal double? UniversalSpawnLonDeg { get; init; }
    internal GeodeticTerrain? SharedUniversalTerrain { get; init; }

    private bool IsUniversalGlobeServer =>
        UniversalGlobe || TheatreCatalog.IsUniversalGlobe(ActiveTheatreId);

    private GeodeticTerrain? _universalTerrain;
    private RegionalZoneManager? _universalZoneManager;
    private readonly List<ObserverGeoPoint> _universalAoObservers = new();
    private readonly List<string> _universalActiveZoneScratch = new();
    private readonly Dictionary<long, UniversalSpawnAo> _universalPlayerSpawnAOs = new();
    private double _universalZoneTickAccum;
    private double _universalNetTestLogAccum;
    private bool _universalServerInitialized;

    private void InitUniversalGlobeServer()
    {
        if (_universalServerInitialized)
        {
            return;
        }

        _universalServerInitialized = true;
        ActiveTheatreId = TheatreCatalog.EarthGlobeId;
        GlobeRender.SetActiveTheatre(TheatreCatalog.EarthGlobeId);
        GlobeGeodesy.ResetUniversalUtmCallCounter();

        var meta = new TerrainMeta
        {
            Id = TheatreCatalog.EarthGlobeId,
            Name = "Earth — Universal Globe",
            Crs = "EPSG:4326",
            HalfExtentMeters = GlobeTangentAnchor.WindowHalfExtentMeters,
        };
        _universalTerrain = SharedUniversalTerrain ?? GeodeticTerrain.CreateMultiPack(
            meta,
            allowBaseDemFallback: !EmptyGlobeOcean,
            fineCapacity: 24,
            midCapacity: 64,
            inset30Capacity: 16);

        var manager = new RegionalZoneManager();
        manager.ZoneActivated += zone =>
            GD.Print(FormattableString.Invariant(
                $"[universal-globe-server] zone_activated id={zone.Id} crs={zone.Crs} active={manager.ActiveZones.Count}"));
        manager.ZoneDeactivated += zone =>
            GD.Print(FormattableString.Invariant(
                $"[universal-globe-server] zone_deactivated id={zone.Id} crs={zone.Crs} active={manager.ActiveZones.Count}"));
        _universalZoneManager = manager;

        GD.Print(FormattableString.Invariant(
            $"[universal-globe-server] ready packs={_universalTerrain.MountedPacks.Count} baseDem={!EmptyGlobeOcean} requireAoPacks={RequireAoPacks} installedZones={manager.InstalledZones.Count} utmCalls={GlobeGeodesy.UniversalModeUtmCalls}"));
    }

    /// <summary>
    /// Evaluates whether a client's reported regional pack list can join an AO inside
    /// <paramref name="requiredZoneId"/>. When ETOPO1 base DEM fallback is enabled and
    /// <see cref="RequireAoPacks"/> is false, missing optional regional packs degrade
    /// gracefully instead of disconnecting the player (ADR-0076).
    /// </summary>
    internal (bool Compatible, bool FallbackToBaseDem, string Reason) EvaluateClientPackCoverage(
        string? requiredZoneId, IReadOnlyCollection<string>? clientPackIds)
    {
        if (string.IsNullOrWhiteSpace(requiredZoneId)
            || _universalZoneManager is null
            || !_universalZoneManager.Registry.TryGetZone(requiredZoneId, out RegionalZoneDescriptor? zone)
            || zone is null)
        {
            return (true, false, "ok");
        }

        string packId = zone.PackSubdir;
        if (string.IsNullOrEmpty(packId))
        {
            return (true, false, "ok");
        }

        bool clientHasPack = false;
        if (clientPackIds is not null)
        {
            foreach (string id in clientPackIds)
            {
                if (string.Equals(id, packId, StringComparison.OrdinalIgnoreCase))
                {
                    clientHasPack = true;
                    break;
                }
            }
        }

        if (clientHasPack)
        {
            return (true, false, $"pack={packId}");
        }

        if (RequireAoPacks || EmptyGlobeOcean)
        {
            return (false, false, $"missing required AO pack '{packId}'");
        }

        return (true, true, $"fallback=etopo1-coarse missing={packId}");
    }

    private UniversalSpawnAo ResolveUniversalSpawnAo(byte playerId)
    {
        if (UniversalGlobeNetTest)
        {
            return UniversalNetTestSpawns[(playerId - 1) % UniversalNetTestSpawns.Length];
        }

        if (UniversalSpawnLatDeg is { } lat && UniversalSpawnLonDeg is { } lon)
        {
            return new UniversalSpawnAo("Custom", lat, GlobeTangentAnchor.WrapLonDeg(lon), 3_000.0, 0.0);
        }

        return UniversalNetTestSpawns[0];
    }

    private bool TryAddUniversalGlobePlayer(long peerId, PendingPeer pending)
    {
        if (!_universalServerInitialized)
        {
            InitUniversalGlobeServer();
        }

        byte playerId = AllocatePlayerSlotId();
        if (playerId == 0)
        {
            GD.Print($"Rejecting peer {peerId}: no player slot");
            _multiplayer.DisconnectPeer((int)peerId);
            return true;
        }

        UniversalSpawnAo ao = ResolveUniversalSpawnAo(playerId);
        byte aircraftType = (byte)System.Math.Clamp((int)pending.AircraftType, 0, _definitions.Length - 1);
        AircraftDefinition definition = _definitions[aircraftType];

        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(ao.LatDeg, ao.LonDeg);
        var groundSurface = new UniversalGlobeGroundSurface(_universalTerrain!, () => anchor);
        double groundMsl = _universalTerrain!.HeightAtLatLon(ao.LatDeg, ao.LonDeg, GeodeticTerrain.Coarse);
        double altMsl = System.Math.Max(ao.AltMslM, groundMsl + 1_500.0);
        double headingRad = ao.HeadingDeg * GlobeTangentAnchor.DegToRad;
        AircraftState spawn = AircraftState.CreateAirborne(definition, altMsl, 120.0, headingRad, 0.0, 0.0);
        var flight = new GlobeFlight(
            anchor,
            _universalTerrain,
            groundSurface,
            spawn,
            definition,
            airborne: true,
            GlobeRender.Datum,
            anchorProvider: () => anchor);
        ulong aircraftSeed = WeatherSeed.DeriveAircraftSeed(_weatherSeed, playerId);
        LoadoutDefinition? loadout = StoreCatalog.Find(definition.Id, _loadoutName);
        var sim = new AircraftSimulator(
            definition,
            spawn,
            flight,
            aircraftSeed,
            NoObstacles.Instance,
            loadout: loadout,
            storeCatalogue: StoreCatalog.Catalogue,
            ammoCatalogue: AmmoCatalog.Catalogue);
        sim.Stores.StructureImpactHandler = _impactHandler;
        ConfigureServerPlayerBombing(playerId, sim, definition);

        var player = new ServerPlayer
        {
            Id = playerId,
            AircraftType = aircraftType,
            Definition = definition,
            Sim = sim,
            Callsign = pending.Callsign,
            RemoteIp = pending.RemoteIp,
            Livery = pending.Livery,
            Globe = flight,
            GlobeGround = new GlobeNetworkGround(_universalTerrain, groundSurface, groundSurface),
            Gunner = CreateGunner(definition, aircraftSeed),
            PrevHealth = sim.Health,
            PrevFallingCount = sim.Stores.FallingCount,
            Controls = new Controls(GearDown: 0.0, Throttle: 0.72, Mixture: 0.85),
        };

        _relevanceScheduler.ResetPeer(playerId);
        foreach (ServerPlayer other in _players.Values)
        {
            AttachTarget(player, other);
            AttachTarget(other, player);
            player.Gunner?.AddTarget(player.Targets[other.Id]);
            other.Gunner?.AddTarget(other.Targets[player.Id]);
        }

        _players[peerId] = player;
        _playersById[playerId] = player;
        _universalPlayerSpawnAOs[peerId] = ao;
        _destructionScheduler.AddPeer(peerId);

        SendSessionWeatherAndTime(peerId);
        NetPlayerState state = PlayerState(player);
        _multiplayer.SendBytes(
            GlobeNetProtocol.EncodeWelcome(playerId, state, loadout?.Name ?? ""),
            (int)peerId,
            MultiplayerPeer.TransferModeEnum.Reliable,
            0);
        SendDestructionCompatToPeer(peerId);

        UpdateUniversalGlobeZonesFromPlayers(forceLog: true);
        GD.Print(FormattableString.Invariant(
            $"[universal-globe-server] player={playerId} joined ao={ao.Label} lat={ao.LatDeg:F4} lon={ao.LonDeg:F4} alt={altMsl:F1}m ecef=({flight.PositionEcef.X:F1},{flight.PositionEcef.Y:F1},{flight.PositionEcef.Z:F1}) activeZones=[{FormatActiveUniversalZones()}] packs={_universalTerrain.MountedPacks.Count} utmCalls={GlobeGeodesy.UniversalModeUtmCalls}"));
        return true;
    }

    private void TickUniversalGlobeServer(double delta)
    {
        if (!_universalServerInitialized)
        {
            return;
        }

        // Handle destroyed players cleanly in universal mode before NetworkServer.cs runs UTM Respawn.
        foreach (ServerPlayer victim in _players.Values)
        {
            if (victim.Sim.Destroyed && victim.DeadSeconds > 4.0)
            {
                RespawnUniversalGlobePlayer(victim);
            }
        }

        _universalZoneTickAccum += delta;
        if (_universalZoneTickAccum >= 0.5)
        {
            _universalZoneTickAccum = 0.0;
            UpdateUniversalGlobeZonesFromPlayers(forceLog: false);
        }

        if (UniversalGlobeNetTest && _players.Count >= 2)
        {
            _universalNetTestLogAccum += delta;
            if (_universalNetTestLogAccum >= 2.0)
            {
                _universalNetTestLogAccum = 0.0;
                double maxPairKm = ComputeMaxPlayerPairDistanceKm(out bool anyNaN);
                GD.Print(FormattableString.Invariant(
                    $"[universal-globe-net-server] players={_players.Count} maxPairKm={maxPairKm:F1} anyNaN={anyNaN} activeZones=[{FormatActiveUniversalZones()}] packs={_universalTerrain?.MountedPacks.Count ?? 0} utmCalls={GlobeGeodesy.UniversalModeUtmCalls}"));
            }
        }
    }

    private void RespawnUniversalGlobePlayer(ServerPlayer victim)
    {
        long peerId = FindPeerIdForPlayer(victim.Id);
        UniversalSpawnAo ao = peerId != 0 && _universalPlayerSpawnAOs.TryGetValue(peerId, out UniversalSpawnAo saved)
            ? saved
            : ResolveUniversalSpawnAo(victim.Id);
        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(ao.LatDeg, ao.LonDeg);
        var groundSurface = new UniversalGlobeGroundSurface(_universalTerrain!, () => anchor);
        double groundMsl = _universalTerrain!.HeightAtLatLon(ao.LatDeg, ao.LonDeg, GeodeticTerrain.Coarse);
        double altMsl = System.Math.Max(ao.AltMslM, groundMsl + 1_500.0);
        AircraftState spawn = AircraftState.CreateAirborne(
            victim.Definition, altMsl, 120.0, ao.HeadingDeg * GlobeTangentAnchor.DegToRad, 0.0, 0.0);
        var flight = new GlobeFlight(
            anchor, _universalTerrain, groundSurface, spawn, victim.Definition,
            airborne: true, GlobeRender.Datum, anchorProvider: () => anchor);
        LoadoutDefinition? loadout = StoreCatalog.Find(victim.Definition.Id, _loadoutName);
        var newSim = new AircraftSimulator(
            victim.Definition, spawn, flight,
            WeatherSeed.DeriveAircraftSeed(_weatherSeed, victim.Id),
            NoObstacles.Instance, loadout: loadout,
            storeCatalogue: StoreCatalog.Catalogue, ammoCatalogue: AmmoCatalog.Catalogue);
        newSim.Stores.StructureImpactHandler = _impactHandler;
        ConfigureServerPlayerBombing(victim.Id, newSim, victim.Definition);
        OnServerPlayerCrewRespawned(victim);
        foreach (DamageTarget target in victim.Targets.Values)
        {
            newSim.AddTarget(target);
        }

        victim.Globe = flight;
        victim.GlobeGround = new GlobeNetworkGround(_universalTerrain, groundSurface, groundSurface);
        victim.Sim = newSim;
        victim.Poses.Clear();
        victim.HealthLedger.Reset();
        victim.DeadSeconds = 0.0;
        victim.CrashLogged = false;
        victim.PrevHealth = newSim.Health;
        victim.PrevFire = 0;
        victim.PrevFallingCount = newSim.Stores.FallingCount;
        victim.PendingPriorityEvent = true;
        _relevanceScheduler.ResetPeer(victim.Id);
        OnDamageSyncPlayerRespawned(victim.Id);
        victim.Controls = new Controls(GearDown: 0.0, Throttle: 0.72, Mixture: 0.85);
        victim.InputQueueHead = 0;
        victim.InputQueueCount = 0;
        foreach (ServerPlayer other in _players.Values)
        {
            if (other.Targets.TryGetValue(victim.Id, out DamageTarget? target))
            {
                target.Reset();
                target.Position = Position(victim);
                target.AirframeDamage = newSim.AirframeDamage;
                target.HitboxLayout = newSim.HitboxLayout;
                target.Stores = newSim.Stores;
            }
        }
        GD.Print(FormattableString.Invariant($"[universal-globe-server] player={victim.Id} respawned ao={ao.Label}"));
    }

    private void OnUniversalGlobePeerDisconnected(long peerId)
    {
        _universalPlayerSpawnAOs.Remove(peerId);
        UpdateUniversalGlobeZonesFromPlayers(forceLog: true);
    }

    private void UpdateUniversalGlobeZonesFromPlayers(bool forceLog)
    {
        if (_universalZoneManager is null)
        {
            return;
        }

        _universalAoObservers.Clear();
        foreach (ServerPlayer player in _players.Values)
        {
            if (player.Globe is { Mode: GlobeCoordinateMode.UniversalTangent } flight)
            {
                _universalAoObservers.Add(new ObserverGeoPoint(
                    flight.GeodeticPosition.Latitude * GlobeTangentAnchor.RadToDeg,
                    GlobeTangentAnchor.WrapLonDeg(flight.GeodeticPosition.Longitude * GlobeTangentAnchor.RadToDeg)));
            }
        }

        int prevCount = _universalZoneManager.ActiveZones.Count;
        if (_universalAoObservers.Count == 0)
        {
            _universalZoneManager.UnmountAll();
        }
        else
        {
            _universalZoneManager.UpdateObservers(
                System.Runtime.InteropServices.CollectionsMarshal.AsSpan(_universalAoObservers));
        }

        if (forceLog || _universalZoneManager.ActiveZones.Count != prevCount)
        {
            GD.Print(FormattableString.Invariant(
                $"[universal-globe-server] residency players={_players.Count} activeZones=[{FormatActiveUniversalZones()}] terrain={_universalTerrain?.Residency ?? "none"}"));
        }
    }

    private double ComputeMaxPlayerPairDistanceKm(out bool anyNaN)
    {
        anyNaN = false;
        double maxChord = 0.0;
        foreach (ServerPlayer a in _players.Values)
        {
            Vec3 pa = Position(a);
            if (!pa.IsFinite)
            {
                anyNaN = true;
                continue;
            }

            foreach (ServerPlayer b in _players.Values)
            {
                if (a.Id >= b.Id) continue;
                Vec3 pb = Position(b);
                if (!pb.IsFinite)
                {
                    anyNaN = true;
                    continue;
                }

                double chord = (pb - pa).Length;
                if (chord > maxChord) maxChord = chord;
            }
        }

        double halfChordRatio = DeterministicMath.Clamp(maxChord / (2.0 * GlobeTangentAnchor.SemiMajorAxisMeters), 0.0, 1.0);
        double centralAngleRad = 2.0 * DeterministicMath.Asin(halfChordRatio);
        return (centralAngleRad * GlobeTangentAnchor.SemiMajorAxisMeters) * 0.001;
    }

    private string FormatActiveUniversalZones()
    {
        if (_universalZoneManager is null || _universalZoneManager.ActiveZones.Count == 0)
        {
            return string.Empty;
        }

        _universalActiveZoneScratch.Clear();
        IReadOnlyList<RegionalZoneDescriptor> active = _universalZoneManager.ActiveZones;
        for (int i = 0; i < active.Count; i++)
        {
            _universalActiveZoneScratch.Add(active[i].Id);
        }

        return string.Join(",", _universalActiveZoneScratch);
    }
}
