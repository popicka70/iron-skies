using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    public const int LivingWorldChannelCount = 4; // Ch 0 ctrl, Ch 1 flight, Ch 2 rail/AAA/hazard, Ch 3 traffic/fire
    private const int LivingWorldChannel2 = 2;
    private const int LivingWorldChannel3 = EntityNetProtocol.EntityChannel;
    private const int MaxLivingWorldNetPeers = 64;
    private const double LivingWorldServerTickSec = 0.1; // 10 Hz

    internal bool DisableAaa { get; init; }
    internal TrafficDensityPreset TrafficDensity { get; init; } = TrafficDensityPreset.Medium;

    private LivingWorldCatalogs? _lwCatalogs;
    private TrafficWorld? _trafficWorld;
    private WorldTrafficDirector? _lwTraffic;
    private EntityInterestScheduler? _lwEntityScheduler;
    private RailNetworkGraph? _lwRailGraph;
    private RailNetworkState? _lwRailState;
    private TrainConsistSim? _lwTrains;
    private AaaBatteryModel? _lwAaa;
    private StrategicHazardResolver? _lwHazards;
    private AaaSiteSpec[] _lwAaaSites = Array.Empty<AaaSiteSpec>();
    private Vec3[] _lwAaaOrigins = Array.Empty<Vec3>();
    private double[] _lwAaaSiteElevations = Array.Empty<double>();
    private StrategicFacilitySpec[] _lwFacilities = Array.Empty<StrategicFacilitySpec>();
    private Vec3[] _lwFacilityOrigins = Array.Empty<Vec3>();

    private readonly Dictionary<long, int> _lwPeerSlots = new();
    private readonly long[] _lwSlotPeerIds = new long[MaxLivingWorldNetPeers];
    private readonly bool[] _lwSlotInUse = new bool[MaxLivingWorldNetPeers];
    private readonly Dictionary<ulong, byte> _lwTrainCarCounts = new();
    private readonly Dictionary<long, uint> _lwAckedRailRev = new();
    private readonly Dictionary<long, ushort> _lwAckedAaaRev = new();
    private readonly Dictionary<long, ushort> _lwAckedHazardRev = new();
    private readonly HashSet<long> _lwInitialStrategicSent = new();
    private readonly Dictionary<ushort, long> _lwLastAaaAttacker = new();
    private readonly Dictionary<uint, long> _lwLastFacilityAttacker = new();

    private readonly byte[] _lwCh2Scratch = new byte[1100];
    private RailCutEntry[] _lwRailCutScratch = new RailCutEntry[RailNetProtocol.MaxEntriesPerPacket];
    private readonly RailCutWireEntry[] _lwRailWireScratch = new RailCutWireEntry[RailNetProtocol.MaxEntriesPerPacket];
    private readonly AaaSiteNetEntry[] _lwAaaWireScratch = new AaaSiteNetEntry[32];
    private readonly AaaUnitState[] _lwAaaStateScratch = new AaaUnitState[AaaNetProtocol.MaxUnitsPerSiteEntry];
    private readonly AaaFireRecord[] _lwAaaFireScratch = new AaaFireRecord[64];
    private readonly int[] _lwAaaPeerBytesSec = new int[MaxLivingWorldNetPeers];
    private double _lwAaaRateWindowSec;
    private readonly byte[] _lwAaaBallistic18 = new byte[AaaNetProtocolBallistic.BurstEventPacketSize];
    private readonly byte[] _lwAaaBallistic24 = new byte[AaaNetProtocolBallistic.KinematicEventPacketSize];
    private readonly AaaAirframeDamageEvent[] _lwAaaDmgScratch = new AaaAirframeDamageEvent[32];
    private readonly AaaAircraftTarget[] _lwAaaTargetScratch = new AaaAircraftTarget[MaxLivingWorldNetPeers];
    private readonly Vec3[] _lwHazardPosScratch = new Vec3[MaxLivingWorldNetPeers];
    private readonly StrategicAircraftBlastHazard[] _lwHazardOutScratch = new StrategicAircraftBlastHazard[MaxLivingWorldNetPeers];
    private readonly StrategicComponentNetEntry[] _lwHazardWireScratch = new StrategicComponentNetEntry[32];
    private readonly StrategicCascadeRecord[] _lwCascadeScratch = new StrategicCascadeRecord[16];
    private readonly StrategicBlastImpulse[] _lwBlastImpulseScratch = new StrategicBlastImpulse[16];
    private readonly TrafficPlayerFocus[] _lwFocusScratch = new TrafficPlayerFocus[MaxLivingWorldNetPeers];
    private readonly (double EastM, double NorthM)[] _lwTrafficPosScratch = new (double EastM, double NorthM)[MaxLivingWorldNetPeers];
    private readonly long[] _lwPlayerPeerIdsScratch = new long[MaxLivingWorldNetPeers];
    private readonly List<ServerPlayer> _lwPlayersScratch = new(MaxLivingWorldNetPeers);
    private readonly SegmentedStructureSnapshot[] _lwSegmentedScratch = new SegmentedStructureSnapshot[16];
    private readonly Dictionary<long, long> _twPeerLastBytes = new();

    private EntityPacketSink? _lwCachedEntitySink;
    private EntityPacketSink? _twCachedEntitySink;
    private Func<ulong, byte>? _lwCachedTrainCarLookup;
    private long _twActiveSinkPeerId;
    private long _twAckCount;
    private double _twStatsAccumSec;
    private double _twPeakPeerBytesPerSec;
    private double _lwAccumSec;
    private uint _lwRailLastSentRev;
    private ushort _lwAaaBatchRev;
    private ushort _lwHazardBatchRev;
    private bool _lwInitialized;

    private void InitLivingWorld()
    {
        if (_lwInitialized)
        {
            return;
        }

        _lwInitialized = true;
        if (IsUniversalGlobeServer)
        {
            GD.Print("[living-world-server] universal-globe mode: skipping static Europe UTM30 Living World (scoped per active regional zone)");
            return;
        }
        if (TrafficDensity == TrafficDensityPreset.Off && DisableAaa)
        {
            return;
        }

        MissionDate date = _missionDatePacked != 0 && MissionDate.TryFromPacked(_missionDatePacked, out MissionDate md)
            ? md
            : new MissionDate(1944, 6, 20);
        TerrainOrigin origin = GlobeOrigin ?? DefaultWeatherOrigin;
        var nav = new GlobeNavigation(origin);

        LivingWorldCatalogs? catalogs = null;
        if (!LivingWorldCatalogs.TryLoadAll(out catalogs, out string? error) || catalogs is null)
        {
            GD.PushWarning($"[living-world-server] catalog load skipped: {error}");
        }

        _lwCatalogs = catalogs;
        if (catalogs is not null)
        {
            _lwRailGraph = LivingWorldCatalogs.CreateEmptyRailGraph();
            _lwRailState = new RailNetworkState();
            _lwTrains = new TrainConsistSim(catalogs.Vehicles, _lwRailGraph, maxConsists: 16);

            _lwTraffic = new WorldTrafficDirector(
                0x5E27_1944_0068UL ^ (ulong)(uint)date.Packed,
                date,
                TrafficDensity,
                maxActors: 512,
                tickRateHz: 240);
            _lwEntityScheduler = new EntityInterestScheduler(
                maxPeers: MaxLivingWorldNetPeers,
                maxActors: 512);
            _lwCachedTrainCarLookup = LookupTrainCarCount;
            _lwEntityScheduler.SetTrainCarCountLookup(_lwCachedTrainCarLookup);
            _lwCachedEntitySink = SendEntityPacketToSlot;

            bool isGlobeNative = GlobeGeodesy.ActiveProjection != GlobeGeodesy.EuropeUtm30N;
            if (!DisableAaa)
            {
                OperationDefinition? activeOp = _onlineDirector?.Operation;
                (int maxRingSites, double ringDensity, bool includeTier3, double fireTempoScale) =
                    ResolveOnlineAaaProfile(activeOp);

                var activeSites = new List<AaaSiteSpec>();
                catalogs.Aaa.GetActiveSites(date, activeSites);
                if (isGlobeNative)
                {
                    activeSites.RemoveAll(s => s.ExactLocalEast.HasValue || !GlobeGeodesy.IsWithinProjection(s.Latitude, s.Longitude));
                }
                if (activeOp is not null)
                {
                    activeSites.RemoveAll(s => !IsAaaSiteInOperationScope(s, activeOp));
                }
                var siteOrigins = new List<Vec3>(activeSites.Count + 32);
                for (int i = 0; i < activeSites.Count; i++)
                {
                    Vec3 pos = activeSites[i].ExactLocalEast is double e && activeSites[i].ExactLocalNorth is double n
                        ? new Vec3(e, n, 0.0)
                        : nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(activeSites[i].Latitude, activeSites[i].Longitude));
                    siteOrigins.Add(new Vec3(pos.X, pos.Y, _map.HeightAt(pos.X, pos.Y)));
                }

                // Append deterministic seeded procedural airfield point-defence rings scoped to operation airfields & AAA intensity.
                AirfieldPlacementSpec[] airfields = FilterOperationAirfieldsForAaa(Airfield.RegisteredAirfields, activeOp);
                if (airfields.Length > 0 && maxRingSites > 0 && ringDensity > 0.0)
                {
                    var ringSites = new List<AaaSiteSpec>(32);
                    var ringPositions = new List<Vec3>(32);
                    AaaAirfieldRingGenerator.GenerateRings(
                        airfields,
                        activeSites.ToArray(),
                        siteOrigins.ToArray(),
                        catalogs.Aaa,
                        catalogs.Frontlines,
                        date,
                        ringSites,
                        ringPositions,
                        maxGeneratedSites: maxRingSites,
                        gunDensityScale: ringDensity,
                        includeTier3: includeTier3);
                    for (int r = 0; r < ringSites.Count; r++)
                    {
                        Vec3 rp = ringPositions[r];
                        activeSites.Add(ringSites[r]);
                        siteOrigins.Add(new Vec3(rp.X, rp.Y, _map.HeightAt(rp.X, rp.Y)));
                    }
                }

                _lwAaaSites = activeSites.ToArray();
                _lwAaaOrigins = siteOrigins.ToArray();
                _lwAaaSiteElevations = new double[_lwAaaSites.Length];
                for (int i = 0; i < _lwAaaSites.Length; i++)
                {
                    _lwAaaSiteElevations[i] = _lwAaaOrigins[i].Z;
                }
                catalogs.Aaa.PrewarmAllBallisticsTables();
                _lwAaa = new AaaBatteryModel(_lwAaaSites, _lwAaaOrigins, catalogs.Aaa, missionDate: date)
                {
                    FireTempoScale = fireTempoScale,
                };
                SyncOnlineAaaSiteFactions();
            }

            if (!isGlobeNative)
            {
                var activeFacilities = new List<StrategicFacilitySpec>();
                catalogs.StrategicFacilities.GetActiveFacilities(date, activeFacilities);
                activeFacilities.RemoveAll(f => !GlobeGeodesy.IsWithinProjection(f.Latitude, f.Longitude));
                _lwFacilities = activeFacilities.ToArray();
                _lwFacilityOrigins = new Vec3[_lwFacilities.Length];
                for (int i = 0; i < _lwFacilities.Length; i++)
                {
                    Vec3 pos = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(_lwFacilities[i].Latitude, _lwFacilities[i].Longitude));
                    _lwFacilityOrigins[i] = new Vec3(pos.X, pos.Y, _map.HeightAt(pos.X, pos.Y));
                }
            }
            else
            {
                _lwFacilities = Array.Empty<StrategicFacilitySpec>();
                _lwFacilityOrigins = Array.Empty<Vec3>();
            }
            _lwHazards = new StrategicHazardResolver(_lwFacilities, _lwFacilityOrigins, catalogs.Hazards);
        }

        InitServerTrafficWorld(origin, date, catalogs);
        GD.Print($"[living-world-server] ready channels={LivingWorldChannelCount} density={TrafficDensity} aaa={!DisableAaa} sites={_lwAaaSites.Length} facilities={_lwFacilities.Length} trafficActors={_trafficWorld?.ActorCount ?? 0}");
    }

    private void InitServerTrafficWorld(TerrainOrigin origin, MissionDate date, LivingWorldCatalogs? catalogs)
    {
        _trafficWorld = null;
        _twPeerLastBytes.Clear();
        _twAckCount = 0;
        _twStatsAccumSec = 0.0;
        _twPeakPeerBytesPerSec = 0.0;
        if (TrafficDensity == TrafficDensityPreset.Off)
        {
            return;
        }

        RoadNetworkGraph? roadGraph = null;
        bool isEuropeTheatre = !TheatreCatalog.IsGlobeNativeTheatre(ActiveTheatreId);
        const string defaultRoadPath = "res://assets/terrain/normandy-1944/roads.isrd";
        if (isEuropeTheatre && FileAccess.FileExists(defaultRoadPath))
        {
            roadGraph = StructureStreamer.TryLoadRoadGraphFile(defaultRoadPath);
        }

        _trafficWorld = new TrafficWorld(
            maxActors: TrafficWorld.DefaultMaxActors,
            maxPeers: MaxLivingWorldNetPeers,
            originEasting: origin.Easting,
            originNorthing: origin.Northing,
            roadGraph: roadGraph,
            maritimeLanes: isEuropeTheatre ? catalogs?.MaritimeLanes : null,
            nominalBytesPerSecond: 5800.0,
            burstBytes: 4096.0,
            crs: ActiveTheatreCrs);
        _twCachedEntitySink = SendTrafficWorldPacketToActivePeer;

        OperationDefinition seedOp = _onlineDirector?.Operation ?? BuildFallbackTrafficOperation(origin, date);
        AirfieldCatalog? afCatalog = OnlineOpsConfig?.AirfieldCatalog ?? Airfield.RegisteredCatalog;
        ulong seed = 0x5E27_1944_0073UL ^ _weatherSeed ^ (ulong)(uint)date.Packed;
        int seeded = _trafficWorld.SeedOperationAo(seedOp, afCatalog, TrafficDensity, seed);
        GD.Print(FormattableString.Invariant(
            $"[online-traffic] seeded op={seedOp.Id} density={TrafficDensity} actors={seeded} roadGraph={(roadGraph is not null)} maritime={(catalogs?.MaritimeLanes is not null)}"));
    }

    private static OperationDefinition BuildFallbackTrafficOperation(TerrainOrigin origin, MissionDate date)
    {
        WeatherPresetDiscovery.LocalToGeodetic(origin, 0.0, 6000.0, out double cLat, out double cLon);
        var bounds = new OperationAoBounds(cLat - 0.45, cLat + 0.45, cLon - 0.65, cLon + 0.65);
        return new OperationDefinition(
            OperationDefinition.CurrentSchemaVersion,
            "theatre-ambient",
            "Theatre Ambient",
            "online.op.ambient.title",
            "online.op.ambient.briefing",
            "europe-1944",
            date,
            12.0,
            10800.0,
            60.0,
            bounds,
            new OperationWeatherConfig("calm", 1UL, false),
            new[]
            {
                new OperationCoalitionDef("allies", "Allies", 1000, 0),
                new OperationCoalitionDef("axis", "Axis", 1000, 0),
            },
            Array.Empty<OperationAirfieldDef>(),
            new[]
            {
                new OperationSectorDef("ao-west", "West Sector", "allies", true, cLat, cLon - 0.15, 25.0, Array.Empty<string>()),
                new OperationSectorDef("ao-east", "East Sector", "axis", true, cLat, cLon + 0.15, 25.0, Array.Empty<string>()),
            },
            Array.Empty<OperationStaticTargetDef>());
    }

    private void ResetLivingWorldForOperationRotation()
    {
        if (!_lwInitialized || IsUniversalGlobeServer)
        {
            return;
        }

        _lwInitialized = false;
        _lwPeerSlots.Clear();
        Array.Clear(_lwSlotInUse);
        Array.Clear(_lwSlotPeerIds);
        _lwTrainCarCounts.Clear();
        _lwAckedRailRev.Clear();
        _lwAckedAaaRev.Clear();
        _lwAckedHazardRev.Clear();
        _lwInitialStrategicSent.Clear();
        _lwLastAaaAttacker.Clear();
        _lwLastFacilityAttacker.Clear();
        _twPeerLastBytes.Clear();
        _trafficWorld = null;
        _lwAaaSiteElevations = Array.Empty<double>();
        _lwAccumSec = 0.0;
        _lwRailLastSentRev = 0;
        InitLivingWorld();
    }

    private void OnPeerDisconnectedLivingWorld(long peerId)
    {
        if (_lwPeerSlots.Remove(peerId, out int slot))
        {
            _lwEntityScheduler?.RemovePeer(slot);
            _lwSlotInUse[slot] = false;
            _lwSlotPeerIds[slot] = 0;
        }
        _lwAckedRailRev.Remove(peerId);
        _lwAckedAaaRev.Remove(peerId);
        _lwAckedHazardRev.Remove(peerId);
        _lwInitialStrategicSent.Remove(peerId);
        _trafficWorld?.RemovePeer(peerId);
        _twPeerLastBytes.Remove(peerId);
    }

    private int EnsureLivingWorldPeerSlot(long peerId)
    {
        if (_lwPeerSlots.TryGetValue(peerId, out int existing))
        {
            return existing;
        }

        for (int s = 0; s < MaxLivingWorldNetPeers; s++)
        {
            if (!_lwSlotInUse[s])
            {
                _lwSlotInUse[s] = true;
                _lwSlotPeerIds[s] = peerId;
                _lwPeerSlots[peerId] = s;
                _lwEntityScheduler?.RegisterPeer(s, peerId);
                return s;
            }
        }

        return -1;
    }

    private byte LookupTrainCarCount(ulong actorId) =>
        _lwTrainCarCounts.TryGetValue(actorId, out byte count) ? count : (byte)0;

    private bool TryHandleLivingWorldPacket(long peerId, byte[] packet)
    {
        if (packet.Length == 0)
        {
            return false;
        }

        switch (packet[0])
        {
            case RailNetProtocol.TypeRailCut:
                if (RailNetProtocol.TryDecode(packet, _lwRailWireScratch, out RailCutPacketHeader rh)
                    && rh.Kind == RailCutPacketKind.Ack)
                {
                    _lwAckedRailRev[peerId] = rh.Revision;
                }
                return true;

            case AaaNetProtocol.TypeAaaSiteState:
                if (AaaNetProtocol.TryDecodeSiteStates(
                        packet, _lwAaaWireScratch, out _, out ushort aaaRev, out bool aaaAck, out _, out _)
                    && aaaAck)
                {
                    _lwAckedAaaRev[peerId] = aaaRev;
                }
                return true;

            case HazardNetProtocol.TypeStrategicState:
                if (HazardNetProtocol.TryDecodeStrategicState(
                        packet, _lwHazardWireScratch, out _, out ushort hazRev, out bool hazAck, out _, out _)
                    && hazAck)
                {
                    _lwAckedHazardRev[peerId] = hazRev;
                }
                return true;

            case EntityNetProtocol.TypeEntityAck:
                if (_trafficWorld is not null && _trafficWorld.TryHandlePeerAckPacket(peerId, packet))
                {
                    _twAckCount++;
                }
                if (EntityNetProtocol.TryDecodeAck(packet, out EntityAckMessage ack)
                    && _lwPeerSlots.TryGetValue(peerId, out int slot))
                {
                    _lwEntityScheduler?.OnAck(slot, in ack);
                }
                return true;

            default:
                return false;
        }
    }

    private void ForwardLivingWorldDetonation(in DetonationEvent det, long attackerPeerId = 0)
    {
        if (!_lwInitialized || IsUniversalGlobeServer)
        {
            return;
        }

        Vec3 localPos = det.Position;
        if (IsGlobe)
        {
            if (GlobeOrigin is null
                || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    det.Position, GlobeOrigin, GlobeRender.Datum, out localPos))
            {
                return;
            }
        }

        if (_lwRailGraph is not null && _lwRailState is not null)
        {
            uint railRevBefore = _lwRailState.Revision;
            _lwRailState.ApplyBlast(_lwRailGraph, localPos.X, localPos.Y, det.Radius, (uint)_simStep);
            if (IsOnlineOpsActive && _lwRailState.Revision != railRevBefore)
            {
                OnLivingWorldRailBlastCut(localPos.X, localPos.Y);
            }
        }

        if (_trafficWorld is not null)
        {
            double radiusM = DeterministicMath.Max(det.Radius, 12.0);
            double dmg01 = DeterministicMath.Clamp(det.ExplosiveKg / 12.0, 0.25, 1.0);
            if (_trafficWorld.ApplyAreaDamageLocal(localPos.X, localPos.Y, radiusM, dmg01, attackerPeerId) > 0)
            {
                SyncTrafficConvoysToTaskGenerator(attackerPeerId);
            }
        }

        if (_lwAaa is not null)
        {
            if (attackerPeerId != 0)
            {
                double reach = det.Radius + 250.0;
                double reachSq = reach * reach;
                for (int i = 0; i < _lwAaaSites.Length; i++)
                {
                    double dx = localPos.X - _lwAaaOrigins[i].X;
                    double dy = localPos.Y - _lwAaaOrigins[i].Y;
                    if (dx * dx + dy * dy <= reachSq)
                    {
                        _lwLastAaaAttacker[_lwAaaSites[i].Id] = attackerPeerId;
                    }
                }
            }
            _lwAaa.ApplyBlastDamage(localPos, det.Radius, det.ExplosiveKg);
        }

        if (_lwHazards is not null)
        {
            for (int f = 0; f < _lwFacilities.Length; f++)
            {
                StrategicFacilitySpec fac = _lwFacilities[f];
                Vec3 origin = _lwFacilityOrigins[f];
                for (int c = 0; c < fac.Components.Length; c++)
                {
                    StrategicComponentSpec comp = fac.Components[c];
                    double dx = localPos.X - (origin.X + comp.OffsetEastM);
                    double dy = localPos.Y - (origin.Y + comp.OffsetNorthM);
                    double reach = comp.RadiusM + det.Radius;
                    if (dx * dx + dy * dy <= reach * reach)
                    {
                        if (attackerPeerId != 0)
                        {
                            _lwLastFacilityAttacker[fac.Id] = attackerPeerId;
                        }
                        _lwHazards.ApplyOrdnanceHit(
                            fac.Id, c, det.ExplosiveKg * 12.0, det.ExplosiveKg * 0.5, det.ExplosiveKg);
                    }
                }
            }
        }
    }

    private WeatherCloudLineOfSight? _aiCloudSight;

    /// <summary>Cloud sight of gunners and flak, from the server's weather at the current step.</summary>
    private WeatherCloudLineOfSight AiCloudSight()
    {
        _aiCloudSight ??= CloudFields.CreateSight(() => _weatherSeed, GlobeOrigin ?? DefaultWeatherOrigin);
        _aiCloudSight.SetWeather(_weather, _simStep / 240.0);
        return _aiCloudSight;
    }

    private void TickLivingWorldSync()
    {
        if (!_lwInitialized || IsUniversalGlobeServer || _players.Count == 0 || _multiplayer is null)
        {
            return;
        }

        _lwAccumSec += DestructionTickInterval / 30.0;
        if (_lwAccumSec < LivingWorldServerTickSec)
        {
            return;
        }

        double dt = _lwAccumSec;
        _lwAccumSec = 0.0;
        double nowSec = _simStep / 240.0;

        _lwPlayersScratch.Clear();
        int playerCount = 0;
        int aaaTargetCount = 0;
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            Vec3 localPos = Position(player);
            if (IsGlobe)
            {
                if (GlobeOrigin is null
                    || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                        localPos, GlobeOrigin, GlobeRender.Datum, out localPos))
                {
                    continue;
                }
            }

            int slot = EnsureLivingWorldPeerSlot(peerId);
            if (slot >= 0)
            {
                _lwEntityScheduler?.UpdatePeerPose(slot, localPos.X, localPos.Y);
            }

            if (playerCount < MaxLivingWorldNetPeers)
            {
                _lwPlayersScratch.Add(player);
                _lwPlayerPeerIdsScratch[playerCount] = peerId;
                _lwTrafficPosScratch[playerCount] = (localPos.X, localPos.Y);
                _lwFocusScratch[playerCount] = new TrafficPlayerFocus(localPos.X, localPos.Y, localPos.Z);
                double aglM = ComputePlayerAglMeters(player);
                if (!OnlineSpawnProtection.IsGroundedForAaa(
                        aglM, player.Sim.State.VelocityEnu.Length))
                {
                    _lwAaaTargetScratch[aaaTargetCount++] = LivingWorldCatalogs.CreateAaaTarget(
                        (uint)playerCount, player.Sim, localPos,
                        GetOnlineOpsAaaFaction(peerId, player.Sim.Definition.Id), localPos.Z - aglM);
                }
                _lwHazardPosScratch[playerCount] = localPos;
                playerCount++;
            }
        }

        // Refresh live train car count lookup map (zero alloc).
        if (_lwTrains is not null)
        {
            _lwTrainCarCounts.Clear();
            for (int t = 0; t < _lwTrains.Count; t++)
            {
                TrainConsist consist = _lwTrains.GetConsist(t);
                _lwTrainCarCounts[consist.ConsistId] = (byte)System.Math.Clamp(consist.CarCount, 0, byte.MaxValue);
            }
        }

        if (_trafficWorld is not null && _twCachedEntitySink is not null)
        {
            _trafficWorld.Tick(dt, _lwTrafficPosScratch.AsSpan(0, playerCount));
            for (int i = 0; i < playerCount; i++)
            {
                _twActiveSinkPeerId = _lwPlayerPeerIdsScratch[i];
                _trafficWorld.EmitPeerChannel3Packets(
                    _twActiveSinkPeerId,
                    _lwTrafficPosScratch[i].EastM,
                    _lwTrafficPosScratch[i].NorthM,
                    maxBytesPerTick: 1024.0,
                    _twCachedEntitySink);
            }

            _twStatsAccumSec += dt;
            if (_twStatsAccumSec >= 2.0 && playerCount > 0)
            {
                double windowSec = _twStatsAccumSec;
                _twStatsAccumSec = 0.0;
                double sumPeerBps = 0.0;
                int maxKnown = 0;
                for (int i = 0; i < playerCount; i++)
                {
                    long pid = _lwPlayerPeerIdsScratch[i];
                    long total = _trafficWorld.GetPeerBytesSent(pid);
                    _twPeerLastBytes.TryGetValue(pid, out long prev);
                    _twPeerLastBytes[pid] = total;
                    double bps = (total - prev) / windowSec;
                    sumPeerBps += bps;
                    if (bps > _twPeakPeerBytesPerSec) _twPeakPeerBytesPerSec = bps;
                    int known = _trafficWorld.GetPeerKnownActorCount(pid);
                    if (known > maxKnown) maxKnown = known;
                }

                double avgPeerBps = sumPeerBps / playerCount;
                GD.Print(FormattableString.Invariant(
                    $"[online-traffic] actors={_trafficWorld.ActorCount} alive={_trafficWorld.AliveActorCount} tier0={_trafficWorld.TotalActiveTier0} road={_trafficWorld.ActiveTier0Road} rail={_trafficWorld.ActiveTier0Rail} sea={_trafficWorld.ActiveTier0Sea} air={_trafficWorld.ActiveTier0Air} convoys={_trafficWorld.TaskConvoyCount} peers={playerCount} knownMax={maxKnown} ch3Bps={avgPeerBps:F0} peakPeerBps={_twPeakPeerBytesPerSec:F0} acks={_twAckCount}"));
            }
        }
        else if (_lwTraffic is not null)
        {
            _lwTraffic.Tick((uint)_simStep, dt, _lwFocusScratch.AsSpan(0, playerCount));
            if (_lwEntityScheduler is not null && _lwCachedEntitySink is not null)
            {
                _lwEntityScheduler.Tick(nowSec, dt, _lwTraffic, _lwCachedEntitySink);
            }
        }

        // Step authoritative AAA with real solar elevation & live weather wind, then replicate
        // dirty Ch 2 states + interest-culled (<= 20 km, <= 2.5 KB/s/peer) Ch 3 Type 58 ballistic events.
        SyncServerMaritimeCombatMirror(dt, playerCount);
        if (_lwAaa is not null && playerCount > 0)
        {
            double sunElevDeg = ComputeServerAaaSunElevationDeg();
            Vec3 windVec = ComputeServerAaaSurfaceWindEnu();

            _lwAaa.Step(dt, _lwAaaTargetScratch.AsSpan(0, aaaTargetCount), sunElevDeg, AiCloudSight(), windVec);
            _lwAaa.StepMobileMounts(
                dt,
                _lwCatalogs?.Vehicles,
                groundVehicles: null,
                _lwTrains,
                _serverMaritimeVessels,
                _lwAaaTargetScratch.AsSpan(0, aaaTargetCount),
                sunElevDeg,
                AiCloudSight(),
                windVec);

            int dmgCount = _lwAaa.DrainDamageEvents(_lwAaaDmgScratch);
            for (int i = 0; i < dmgCount; i++)
            {
                ref readonly AaaAirframeDamageEvent dmg = ref _lwAaaDmgScratch[i];
                int idx = (int)dmg.AircraftId;
                if ((uint)idx < (uint)_lwPlayersScratch.Count)
                {
                    LivingWorldCatalogs.ApplyAaaDamageEvent(_lwPlayersScratch[idx].Sim, in dmg);
                }
            }

            _lwAaaRateWindowSec += dt;
            if (_lwAaaRateWindowSec >= 1.0)
            {
                _lwAaaRateWindowSec = 0.0;
                Array.Clear(_lwAaaPeerBytesSec);
            }

            int fireCount = _lwAaa.DrainFireEvents(_lwAaaFireScratch);
            for (int i = 0; i < fireCount; i++)
            {
                ref readonly AaaFireRecord rec = ref _lwAaaFireScratch[i];
                // rec.Position is theatre-local ENU metres, never ECEF even when IsGlobe is true.
                AaaBallisticNetEvent wireEvt = AaaNetProtocolBallistic.FromFireRecord(in rec, isEcef: false);
                byte[] pktBuf = AaaNetProtocolBallistic.HasVectorPayload(wireEvt.SubKind)
                    ? _lwAaaBallistic24
                    : _lwAaaBallistic18;
                int bytes = AaaNetProtocolBallistic.Encode(in wireEvt, pktBuf);
                bool highPriority = wireEvt.SubKind is AaaBallisticEventSubKind.AirburstHeavy
                    or AaaBallisticEventSubKind.SelfDestructLight
                    or AaaBallisticEventSubKind.CookOff
                    or AaaBallisticEventSubKind.MuzzleHeavy;

                for (int p = 0; p < playerCount; p++)
                {
                    (double pe, double pn) = _lwTrafficPosScratch[p];
                    if (!AaaNetProtocolBallistic.IsWithinInterestRadius(wireEvt.Position, pe, pn))
                    {
                        continue;
                    }

                    int limit = highPriority ? 2500 : 2100;
                    if (_lwAaaPeerBytesSec[p] + bytes > limit)
                    {
                        continue;
                    }

                    _multiplayer.SendBytes(pktBuf, (int)_lwPlayerPeerIdsScratch[p], MultiplayerPeer.TransferModeEnum.Unreliable, LivingWorldChannel3);
                    _lwAaaPeerBytesSec[p] += bytes;
                    _bytesThisSecond += bytes;
                }
            }

            BroadcastDirtyAaaSites();
        }

        // Step authoritative strategic hazards and replicate dirty states + cascade events on Ch 2.
        if (_lwHazards is not null)
        {
            Vec3 hazWind = ComputeServerAaaSurfaceWindEnu();
            _lwHazards.Step(dt, hazWind.X, hazWind.Y, 0.0, _lwHazardPosScratch.AsSpan(0, playerCount), _lwHazardOutScratch, out int hazCount);
            for (int i = 0; i < hazCount; i++)
            {
                ref readonly StrategicAircraftBlastHazard haz = ref _lwHazardOutScratch[i];
                int idx = haz.AircraftIndex;
                if ((uint)idx < (uint)_lwPlayersScratch.Count)
                {
                    LivingWorldCatalogs.ApplyAirframeHazard(
                        _lwPlayersScratch[idx].Sim, haz.NormalizedAirframeDamage, haz.TurbulenceImpulseMs, haz.BlastPosition);
                }
            }

            int blastCount = _lwHazards.DrainBlastImpulses(_lwBlastImpulseScratch);
            for (int i = 0; i < blastCount; i++)
            {
                ref readonly StrategicBlastImpulse bi = ref _lwBlastImpulseScratch[i];
                _lwAaa?.ApplyBlastDamage(bi.Position, bi.RadiusM, bi.EquivalentTntKg);
                if (_lwRailGraph is not null && _lwRailState is not null)
                {
                    _lwRailState.ApplyBlast(_lwRailGraph, bi.Position.X, bi.Position.Y, bi.RadiusM * 0.5, (uint)_simStep);
                }
                if (_trafficWorld is not null)
                {
                    double dmg01 = DeterministicMath.Clamp(bi.EquivalentTntKg / 180.0, 0.25, 1.0);
                    _trafficWorld.ApplyAreaDamageLocal(bi.Position.X, bi.Position.Y, bi.RadiusM, dmg01, 0L);
                }
            }

            int cascadeCount = _lwHazards.DrainCascadeRecords(_lwCascadeScratch);
            for (int i = 0; i < cascadeCount; i++)
            {
                StrategicCascadeRecord cr = _lwCascadeScratch[i];
                // cr.Position is theatre-local ENU metres, never ECEF even when IsGlobe is true.
                var wire = new StrategicCascadeNetEvent(
                    cr.FacilityId, cr.ComponentIndex, cr.Kind, IsEcef: false, cr.IsPrimary, cr.TriggersBleve,
                    cr.Seed, cr.EquivalentTntKg, cr.Position, cr.DurationSec);
                int bytes = HazardNetProtocol.EncodeCascadeEvent(in wire, _lwCh2Scratch);
                BroadcastLivingWorldBytes(_lwCh2Scratch.AsSpan(0, bytes), LivingWorldChannel2, MultiplayerPeer.TransferModeEnum.Unreliable);
            }

            BroadcastDirtyStrategicComponents();
            SyncInitialStrategicStateToNewPeers(playerCount);
        }

        // Broadcast new rail cuts on Channel 2 in MTU-safe chunks.
        if (_lwRailState is not null && _lwRailState.Revision != _lwRailLastSentRev)
        {
            int totalCuts = _lwRailState.CutCount;
            if (totalCuts > 0)
            {
                if (_lwRailCutScratch.Length < totalCuts)
                {
                    Array.Resize(ref _lwRailCutScratch, totalCuts);
                }
                _lwRailState.CopyActiveCuts(_lwRailCutScratch, out int cutCount);
                int chunkSize = RailNetProtocol.MaxEntriesPerPacket;
                int chunkCount = (cutCount + chunkSize - 1) / chunkSize;
                for (int ci = 0; ci < chunkCount; ci++)
                {
                    int start = ci * chunkSize;
                    int len = System.Math.Min(chunkSize, cutCount - start);
                    for (int i = 0; i < len; i++)
                    {
                        _lwRailWireScratch[i] = RailCutWireEntry.FromEntry(in _lwRailCutScratch[start + i]);
                    }
                    int bytes = RailNetProtocol.Encode(
                        RailCutPacketKind.Delta, _lwRailState.Revision, (byte)ci, (byte)chunkCount,
                        _lwRailWireScratch.AsSpan(0, len), _lwCh2Scratch);
                    BroadcastLivingWorldBytes(_lwCh2Scratch.AsSpan(0, bytes), LivingWorldChannel2, MultiplayerPeer.TransferModeEnum.Unreliable);
                }
            }
            _lwRailLastSentRev = _lwRailState.Revision;
        }

        if (IsOnlineOpsActive && _destructionState.SegmentedEntryCount > 0)
        {
            SyncLivingWorldBridgeCollapsesToLogistics();
        }
    }

    private void BroadcastDirtyAaaSites()
    {
        if (_lwAaa is null) return;
        int written = 0;
        for (int s = 0; s < _lwAaa.SiteCount && written < _lwAaaWireScratch.Length; s++)
        {
            if (!_lwAaa.IsSiteDirty(s)) continue;
            int uCount = _lwAaa.CopySiteUnitStates(s, _lwAaaStateScratch);
            ushort siteId = _lwAaa.GetSiteId(s);
            if (IsOnlineOpsActive && uCount > 0)
            {
                double sum = 0.0;
                for (int u = 0; u < uCount; u++)
                {
                    sum += _lwAaaStateScratch[u] switch
                    {
                        AaaUnitState.Destroyed => 0.0,
                        AaaUnitState.Damaged => 0.5,
                        _ => 1.0,
                    };
                }
                _lwLastAaaAttacker.TryGetValue(siteId, out long attackerPeerId);
                OnLivingWorldAaaSiteHealthChanged(siteId, sum / uCount, attackerPeerId);
            }
            AaaNetProtocol.PackUnitStates(_lwAaaStateScratch.AsSpan(0, uCount), out byte packedCount, out ulong lo, out ulong hi);
            _lwAaaWireScratch[written++] = new AaaSiteNetEntry(siteId, _lwAaa.GetSiteRevision(s), packedCount, lo, hi);
            _lwAaa.ClearSiteDirty(s);
        }

        if (written == 0) return;
        int bytes = AaaNetProtocol.EncodeSiteStates((uint)_simStep, ++_lwAaaBatchRev, IsGlobe, _lwAaaWireScratch.AsSpan(0, written), _lwCh2Scratch, out _);
        BroadcastLivingWorldBytes(_lwCh2Scratch.AsSpan(0, bytes), LivingWorldChannel2, MultiplayerPeer.TransferModeEnum.Unreliable);
    }

    private void BroadcastDirtyStrategicComponents()
    {
        if (_lwHazards is null) return;
        int written = 0;
        for (int f = 0; f < _lwFacilities.Length && written < _lwHazardWireScratch.Length; f++)
        {
            StrategicFacilitySpec fac = _lwFacilities[f];
            bool facDirty = false;
            for (int c = 0; c < fac.Components.Length && written < _lwHazardWireScratch.Length; c++)
            {
                if (!_lwHazards.IsComponentDirty(f, c)) continue;
                facDirty = true;
                double fireSec = _lwHazards.GetComponentFireTimer(f, c);
                byte flags = 0;
                if (fireSec > 0.0) flags |= HazardNetProtocol.CompFlagOnFire;
                if (_lwHazards.IsComponentBlevePending(f, c)) flags |= HazardNetProtocol.CompFlagBlevePending;
                _lwHazardWireScratch[written++] = new StrategicComponentNetEntry(
                    fac.Id,
                    (ushort)c,
                    _lwHazards.GetComponentStage(f, c),
                    HazardNetProtocol.QuantizeUnit01(_lwHazards.GetComponentIntegrity(f, c)),
                    HazardNetProtocol.QuantizeUnit01(_lwHazards.GetComponentThermalHeat(f, c)),
                    flags,
                    (ushort)System.Math.Clamp(fireSec, 0.0, ushort.MaxValue));
                _lwHazards.ClearComponentDirty(f, c);
            }
            if (facDirty && IsOnlineOpsActive)
            {
                ulong componentMask = 0UL;
                int maskLimit = System.Math.Min(fac.Components.Length, 64);
                for (int c = 0; c < maskLimit; c++)
                {
                    if (_lwHazards.GetComponentStage(f, c) != StrategicComponentStage.Intact)
                    {
                        componentMask |= 1UL << c;
                    }
                }
                _lwLastFacilityAttacker.TryGetValue(fac.Id, out long attackerPeerId);
                OnLivingWorldFacilityHealthChanged(
                    (int)fac.Id, _lwHazards.GetFacilityOutputMultiplier(f), attackerPeerId, componentMask);
            }
        }

        if (written == 0) return;
        int bytes = HazardNetProtocol.EncodeStrategicState((uint)_simStep, ++_lwHazardBatchRev, IsGlobe, _lwHazardWireScratch.AsSpan(0, written), _lwCh2Scratch, out _);
        BroadcastLivingWorldBytes(_lwCh2Scratch.AsSpan(0, bytes), LivingWorldChannel2, MultiplayerPeer.TransferModeEnum.Unreliable);
    }

    private void SyncInitialStrategicStateToNewPeers(int playerCount)
    {
        if (_lwHazards is null || _multiplayer is null)
        {
            return;
        }

        for (int p = 0; p < playerCount; p++)
        {
            long peerId = _lwPlayerPeerIdsScratch[p];
            if (!_lwInitialStrategicSent.Add(peerId))
            {
                continue;
            }

            int written = 0;
            for (int f = 0; f < _lwFacilities.Length; f++)
            {
                StrategicFacilitySpec fac = _lwFacilities[f];
                for (int c = 0; c < fac.Components.Length; c++)
                {
                    StrategicComponentStage stage = _lwHazards.GetComponentStage(f, c);
                    double fireSec = _lwHazards.GetComponentFireTimer(f, c);
                    bool blevePending = _lwHazards.IsComponentBlevePending(f, c);
                    if (stage == StrategicComponentStage.Intact && fireSec <= 0.0 && !blevePending)
                    {
                        continue;
                    }

                    byte flags = 0;
                    if (fireSec > 0.0) flags |= HazardNetProtocol.CompFlagOnFire;
                    if (blevePending) flags |= HazardNetProtocol.CompFlagBlevePending;
                    _lwHazardWireScratch[written++] = new StrategicComponentNetEntry(
                        fac.Id,
                        (ushort)c,
                        stage,
                        HazardNetProtocol.QuantizeUnit01(_lwHazards.GetComponentIntegrity(f, c)),
                        HazardNetProtocol.QuantizeUnit01(_lwHazards.GetComponentThermalHeat(f, c)),
                        flags,
                        (ushort)System.Math.Clamp(fireSec, 0.0, ushort.MaxValue));

                    if (written == _lwHazardWireScratch.Length)
                    {
                        int chunkBytes = HazardNetProtocol.EncodeStrategicState(
                            (uint)_simStep, ++_lwHazardBatchRev, IsGlobe,
                            _lwHazardWireScratch.AsSpan(0, written), _lwCh2Scratch, out _);
                        _multiplayer.SendBytes(
                            _lwCh2Scratch.AsSpan(0, chunkBytes).ToArray(),
                            (int)peerId,
                            MultiplayerPeer.TransferModeEnum.Reliable,
                            LivingWorldChannel2);
                        _bytesThisSecond += chunkBytes;
                        written = 0;
                    }
                }
            }

            if (written > 0)
            {
                int chunkBytes = HazardNetProtocol.EncodeStrategicState(
                    (uint)_simStep, ++_lwHazardBatchRev, IsGlobe,
                    _lwHazardWireScratch.AsSpan(0, written), _lwCh2Scratch, out _);
                _multiplayer.SendBytes(
                    _lwCh2Scratch.AsSpan(0, chunkBytes).ToArray(),
                    (int)peerId,
                    MultiplayerPeer.TransferModeEnum.Reliable,
                    LivingWorldChannel2);
                _bytesThisSecond += chunkBytes;
            }
        }
    }

    private void SendTrafficWorldPacketToActivePeer(int _, ReadOnlySpan<byte> packet)
    {
        if (_twActiveSinkPeerId == 0 || packet.IsEmpty)
        {
            return;
        }

        byte[] copy = packet.ToArray();
        _multiplayer.SendBytes(copy, (int)_twActiveSinkPeerId, MultiplayerPeer.TransferModeEnum.Unreliable, LivingWorldChannel3);
        _bytesThisSecond += copy.Length;
    }

    private void SendEntityPacketToSlot(int peerSlot, ReadOnlySpan<byte> packet)
    {
        if ((uint)peerSlot >= MaxLivingWorldNetPeers || !_lwSlotInUse[peerSlot])
        {
            return;
        }

        long peerId = _lwSlotPeerIds[peerSlot];
        byte[] copy = packet.ToArray();
        _multiplayer.SendBytes(copy, (int)peerId, MultiplayerPeer.TransferModeEnum.Unreliable, LivingWorldChannel3);
        _bytesThisSecond += copy.Length;
    }

    private void SyncOnlineAaaSiteFactions()
    {
        if (_lwAaa is null || _onlineDirector is null || _lwAaaSites.Length == 0)
        {
            return;
        }

        OperationDefinition op = _onlineDirector.Operation;
        ReadOnlySpan<SectorControlState> sectors = _onlineDirector.Sectors;
        CoalitionPlaneset planeset = _onlineDirector.Planeset;
        for (int i = 0; i < _lwAaaSites.Length; i++)
        {
            AaaSiteSpec spec = _lwAaaSites[i];
            AaaFaction liveFaction = OnlineSpawnProtection.ResolveOnlineAaaSiteFaction(
                op, sectors, planeset, spec.Id, spec.Latitude, spec.Longitude, spec.Faction);
            _lwAaa.SetSiteFaction(i, liveFaction);
        }
    }

    private double ComputeServerAaaSunElevationDeg()
    {
        double utc = _onlineDirector is not null
            ? _onlineDirector.CurrentUtcHour
            : (_timeOfDayUtcHours ?? 12.0);
        int day = _onlineDirector is not null
            ? _onlineDirector.CurrentMissionDate.DayOfYear
            : _dayOfYear;
        double lat;
        double lon;
        if (_onlineDirector is not null)
        {
            lat = _onlineDirector.Operation.AoBounds.CenterLat;
            lon = _onlineDirector.Operation.AoBounds.CenterLon;
        }
        else
        {
            WeatherPresetDiscovery.LocalToGeodetic(GlobeOrigin ?? DefaultWeatherOrigin, 0.0, 0.0, out lat, out lon);
        }

        return CelestialEphemeris.Evaluate(utc, lat, lon, day).SolarElevationDeg;
    }

    private Vec3 ComputeServerAaaSurfaceWindEnu()
    {
        if (_weather is null || _weather.SurfaceWindSpeedMs <= 0.0)
        {
            return Vec3.Zero;
        }

        double dirRad = _weather.SurfaceWindDirectionDeg * DeterministicMath.DegToRad;
        return new Vec3(
            -DeterministicMath.Sin(dirRad) * _weather.SurfaceWindSpeedMs,
            -DeterministicMath.Cos(dirRad) * _weather.SurfaceWindSpeedMs,
            0.0);
    }

    private void BroadcastLivingWorldBytes(
        ReadOnlySpan<byte> payload,
        int channel,
        MultiplayerPeer.TransferModeEnum mode)
    {
        byte[] copy = payload.ToArray();
        foreach (long peerId in _players.Keys)
        {
            _multiplayer.SendBytes(copy, (int)peerId, mode, channel);
            _bytesThisSecond += copy.Length;
        }
    }
}
