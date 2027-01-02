using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Server-side Blitz Wave Defense automation (airborne auto-respawn, mission-assigned aircraft,
/// mixed bomber + ground-attack wave spawning, per-operation AAA intensity profiles) and live
/// multi-theatre (<c>europe-1944</c> &lt;-&gt; <c>solomons-1942</c>) server hot-switching (Spec 0185).
/// </summary>
public sealed partial class NetworkServer
{
    internal string ActiveTheatreId { get; set; } = TheatreCatalog.EuropeId;
    internal bool StructuresEnabled { get; init; } = true;

    private string? ActiveTheatreCrs =>
        IsUniversalGlobeServer
            ? null
            : TheatreCatalog.IsGlobeNativeTheatre(ActiveTheatreId)
                ? AirfieldCatalog.SolomonsCrs
                : null;

    private readonly Dictionary<long, double> _blitzAutoRespawnRemaining = new();
    private readonly List<long> _blitzRespawnReadyScratch = new(8);

    private byte ResolveModeQueryRejection(bool globeJoin, byte[] packet)
    {
        if (globeJoin != IsGlobe)
        {
            return IsGlobe ? GlobeNetProtocol.RequiresGlobe : GlobeNetProtocol.RequiresFlat;
        }

        if (!globeJoin)
        {
            return 0;
        }

        if (packet.Length == 3 && packet[1] == 0 && packet[2] == 0 && IsUniversalGlobeServer)
        {
            return GlobeNetProtocol.GlobeUniversalMode;
        }

        if (packet.Length == 3 && packet[1] == 0 && packet[2] == 0
            && string.Equals(ActiveTheatreId, TheatreCatalog.SolomonsId, StringComparison.OrdinalIgnoreCase))
        {
            return GlobeNetProtocol.GlobeSolomonsMode;
        }

        return packet.Length != 3 || packet[1] != GlobeNetProtocol.Version
            ? GlobeNetProtocol.WrongVersion
            : (byte)0;
    }

    /// <summary>
    /// Rewrites an incoming spawn request to enforce the mission-assigned aircraft, loadout,
    /// coalition, and airborne gate when <see cref="OperationAiTuning.MissionAssignedAircraft"/> is enabled.
    /// </summary>
    private OnlineSortieRequestPacket NormalizeOnlineSortieRequestForBlitz(
        long peerId, OnlineSortieRequestPacket request)
    {
        if (_onlineDirector is null) return request;
        OperationAiTuning tuning = _onlineDirector.Operation.EffectiveAiTuning;
        if (!tuning.MissionAssignedAircraft) return request;

        if (!_onlineDirector.TryResolveMissionAssignedSortie(
                peerId, request.Coalition,
                out string coalitionId, out string airfieldId, out string aircraftId,
                out string loadoutName, out SpawnKind spawnKind))
        {
            return request;
        }

        return request with
        {
            Coalition = coalitionId,
            AirfieldId = airfieldId,
            SpawnKind = spawnKind,
            AircraftId = aircraftId,
            LoadoutName = loadoutName,
        };
    }

    private bool TryScheduleBlitzAutoRespawn(long peerId, OnlineSortieResultPacket debrief)
    {
        if (_onlineDirector is null || _onlineDirector.InDebrief) return false;
        OperationAiTuning tuning = _onlineDirector.Operation.EffectiveAiTuning;
        if (!tuning.AutoRespawn) return false;

        double delay = (OnlineOpsConfig?.FastTestTimers ?? false)
            ? DeterministicMath.Min(1.2, tuning.AutoRespawnDelaySeconds > 0.0 ? tuning.AutoRespawnDelaySeconds : 1.2)
            : (tuning.AutoRespawnDelaySeconds > 0.25 ? tuning.AutoRespawnDelaySeconds : 4.5);

        RemoveFlightPlayerKeepSession(peerId, out _);
        SendOnlineSortieResult(peerId, debrief);
        _blitzAutoRespawnRemaining[peerId] = delay;

        GD.Print(FormattableString.Invariant(
            $"[online-blitz] peer={peerId} auto_respawn_scheduled delay={delay:F1}s outcome={debrief.OutcomeKind}"));
        FlushOnlineOpsBroadcasts(forceBriefing: false);
        BroadcastOnlineLogbookSnapshots();
        return true;
    }

    private void CancelBlitzAutoRespawn(long peerId) => _blitzAutoRespawnRemaining.Remove(peerId);

    private void ClearAllBlitzAutoRespawns() => _blitzAutoRespawnRemaining.Clear();

    private void TickOnlineBlitzAutoRespawns(double delta)
    {
        if (_onlineDirector is null || _blitzAutoRespawnRemaining.Count == 0 || delta <= 0.0) return;

        if (_onlineDirector.InDebrief || !_onlineDirector.Operation.EffectiveAiTuning.AutoRespawn)
        {
            _blitzAutoRespawnRemaining.Clear();
            return;
        }

        _blitzRespawnReadyScratch.Clear();
        foreach (long peerId in _blitzAutoRespawnRemaining.Keys)
        {
            _blitzRespawnReadyScratch.Add(peerId);
        }

        for (int i = 0; i < _blitzRespawnReadyScratch.Count; i++)
        {
            long peerId = _blitzRespawnReadyScratch[i];
            if (!_onlineLobbyPeers.ContainsKey(peerId) || _players.ContainsKey(peerId))
            {
                _blitzAutoRespawnRemaining.Remove(peerId);
                continue;
            }

            double rem = _blitzAutoRespawnRemaining[peerId] - delta;
            if (rem > 0.0)
            {
                _blitzAutoRespawnRemaining[peerId] = rem;
                continue;
            }

            _blitzAutoRespawnRemaining.Remove(peerId);
            if (_onlineDirector.TryResolveMissionAssignedSortie(
                    peerId, preferredCoalitionId: null,
                    out string coalitionId, out string airfieldId, out string aircraftId,
                    out string loadoutName, out SpawnKind spawnKind))
            {
                var req = new OnlineSortieRequestPacket(
                    SortieRequestAction.Spawn,
                    Coalition: coalitionId,
                    AirfieldId: airfieldId,
                    SpawnKind: spawnKind,
                    AircraftId: aircraftId,
                    LoadoutName: loadoutName,
                    FuelFraction: 0.75,
                    ConvergenceMeters: 250.0);
                GD.Print(FormattableString.Invariant(
                    $"[online-blitz] peer={peerId} auto_respawn_deploy ac={aircraftId} af={airfieldId} kind={spawnKind}"));
                HandleOnlineSpawnRequest(peerId, req);
            }
        }
    }

    private void SpawnOnlineAiGroundAttackPackage(in OnlineTaskSpawnRequest req)
    {
        if (_onlineAiScaler is null || _onlineDirector is null) return;
        OnlineAiBudget budget = _onlineAiScaler.CurrentBudget;
        OnlineAiSlotCounts counts = CountActiveOnlineAiSlots();
        OnlineAiRoleDeficits deficits = OnlineAiScaler.ComputeDeficits(in budget, in counts);

        int attackerCount = System.Math.Min(req.UnitCount > 0 ? req.UnitCount : 4, deficits.BomberDeficit);
        if (attackerCount > 0)
        {
            SpawnOnlineAiFlight(
                OnlineAiRole.GroundAttack, req.CoalitionId, req.TargetLat, req.TargetLon,
                attackerCount, req.TaskId, req.PairedTaskId);
        }

        int desiredEscorts = _onlineDirector.MissionProfile == OnlineMissionProfile.BlitzWaveDefense ? 1 : 2;
        int escortCount = System.Math.Min(desiredEscorts, deficits.EscortDeficit);
        if (escortCount > 0)
        {
            SpawnOnlineAiFlight(
                OnlineAiRole.EscortFighter, req.CoalitionId, req.TargetLat, req.TargetLon,
                escortCount, req.TaskId, req.PairedTaskId);
        }
    }

    private static (int MaxRingSites, double GunDensityScale, bool IncludeTier3, double FireTempoScale)
        ResolveOnlineAaaProfile(OperationDefinition? op)
    {
        OnlineAaaIntensity intensity = op?.EffectiveAiTuning.AaaIntensity ?? OnlineAaaIntensity.Moderate;
        return intensity switch
        {
            OnlineAaaIntensity.Off => (0, 0.0, false, 0.0),
            OnlineAaaIntensity.Light => (0, 0.0, false, 0.35),
            OnlineAaaIntensity.Heavy => (64, 0.85, true, 0.85),
            _ => (24, 0.45, false, 0.58),
        };
    }

    private static bool IsAaaSiteInOperationScope(AaaSiteSpec site, OperationDefinition? op)
    {
        if (op is null) return true;
        const double MarginDeg = 0.5;
        if (site.Latitude >= op.AoBounds.MinLat - MarginDeg && site.Latitude <= op.AoBounds.MaxLat + MarginDeg
            && site.Longitude >= op.AoBounds.MinLon - MarginDeg && site.Longitude <= op.AoBounds.MaxLon + MarginDeg)
        {
            return true;
        }

        for (int i = 0; i < op.StaticTargets.Length; i++)
        {
            if (op.StaticTargets[i].AaaSiteId == site.Id) return true;
        }

        return false;
    }

    private static AirfieldPlacementSpec[] FilterOperationAirfieldsForAaa(
        AirfieldPlacementSpec[] registeredAirfields, OperationDefinition? op)
    {
        if (op is null || registeredAirfields.Length == 0) return registeredAirfields;
        var matched = new List<AirfieldPlacementSpec>(op.Airfields.Length);
        for (int i = 0; i < registeredAirfields.Length; i++)
        {
            if (op.FindAirfieldIndex(registeredAirfields[i].Id) >= 0)
            {
                matched.Add(registeredAirfields[i]);
            }
        }
        return matched.ToArray();
    }

    /// <summary>
    /// Hot-swaps the dedicated server's active globe theatre (<c>europe-1944</c> &lt;-&gt; <c>solomons-1942</c>)
    /// during live playlist rotation without dropping connected ENet or OIDC sessions (Spec 0185).
    /// </summary>
    private bool EnsureServerTheatreForOperation(OperationDefinition nextOp, out string error)
    {
        error = string.Empty;
        string targetTheatre = TheatreCatalog.Resolve(nextOp.Theatre);
        string currentTheatre = TheatreCatalog.Resolve(ActiveTheatreId);
        if (string.Equals(targetTheatre, currentTheatre, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        if (!IsGlobe)
        {
            error = $"Cannot rotate from flat theatre '{currentTheatre}' to '{targetTheatre}' without --globe.";
            return false;
        }

        GeodeticTerrain.Catalog? catalog = GeodeticTerrain.Catalog.Load(targetTheatre);
        if (!TheatreCatalog.SupportsGlobe(targetTheatre) || catalog is null)
        {
            error = $"Target globe theatre '{targetTheatre}' geodetic pack is not installed on this server.";
            return false;
        }

        GeodeticTerrain terrain = TheatreCatalog.LoadGlobeTerrain(
            catalog, targetTheatre, out GeodeticTerrain collisionTerrain,
            out _, out string osmPath);

        WaterMask? waterMask = WaterMaskLoader.Load(terrain.Meta.WaterMaskFile);
        RiverData rivers = TheatreCatalog.IsGlobeNativeTheatre(targetTheatre)
            ? new RiverData()
            : RiverData.Load("res://assets/water/europe-rivers.json", osmPath, collisionTerrain);

        AirfieldCatalog afCatalog = Airfield.LoadCatalog()
            .FilterForTheatre(targetTheatre)
            .FilterForDate(nextOp.MissionDate);
        AirfieldPlacementSpec[] resolvedAirfields = afCatalog.ResolveAllForTheatre(
            targetTheatre, terrain.Meta.Origin.Easting, terrain.Meta.Origin.Northing, terrain.Meta.Crs);
        Airfield.RegisterCatalog(resolvedAirfields, afCatalog);

        Heightmap? normandy = string.Equals(targetTheatre, TheatreCatalog.EuropeId, StringComparison.OrdinalIgnoreCase)
            ? Heightmap.Load(TheatreCatalog.Directory(TheatreCatalog.DefaultId))
            : null;
        GlobeNetworkGround newSharedGround = GlobeNetworkGround.Create(
            GeodeticTerrain.CreateServerShared(terrain.Meta, catalog, normandy),
            rivers,
            waterMask,
            resolvedAirfields);

        ActiveTheatreId = targetTheatre;
        GlobeOrigin = terrain.Meta.Origin;
        GlobeGroundFactory = () => newSharedGround;
        _aiSharedGlobeGround = newSharedGround;
        _aiGlobeNav = new GlobeNavigation(terrain.Meta.Origin);
        _map = newSharedGround.Surface;

        bool enableStructures = StructuresEnabled && !TheatreCatalog.IsGlobeNativeTheatre(targetTheatre);
        _obstacles = enableStructures
            ? StructureObstacleBootstrap.Build(terrain, enabled: true, terrainSource: terrain)
            : NoObstacles.Instance;
        _structureObstacles = _obstacles as StructureObstacleField;
        if (_structureObstacles is not null)
        {
            _structureObstacles.SetMaxLoadedCells(ServerObstacleLruCells);
            _structureObstacles.DamageReader = _destructionState;
            _sourcePinFingerprint = _structureObstacles.SourcePinFingerprint;
            _structureRegionCount = (ushort)System.Math.Min(_structureObstacles.RegionCount, ushort.MaxValue);
            _globeEcefObstacles = new FrameProjectedObstacleField(
                _structureObstacles,
                new GlobeEcefObstacleMapper(
                    terrain.Meta.Origin.Easting, terrain.Meta.Origin.Northing, GlobeRender.Datum));
            _damageResolver = new StructureDamageResolver(_globeEcefObstacles, _destructionState);
            _impactHandler = _damageResolver;
        }
        else
        {
            _globeEcefObstacles = null;
            _damageResolver = null;
            _impactHandler = null;
        }

        GD.Print(FormattableString.Invariant(
            $"[online-ops] server_theatre_switched from={currentTheatre} to={targetTheatre} crs={terrain.Meta.Crs ?? "EPSG:32630"} op={nextOp.Id}"));
        return true;
    }
}
