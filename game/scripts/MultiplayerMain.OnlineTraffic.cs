using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Client-side ENet Channel 3 (<c>34..37</c>) <see cref="TrafficWorld"/> proxy tracker and
/// multi-domain renderer for Road, Rail, Maritime, and Tier-1/2 ambient Liaison Air traffic
/// (ADR-0039 / Spec 0073 step 3 / Spec 0128).
/// Reuses <see cref="GroundVehicleRenderer"/>, <see cref="TrainRenderer"/>,
/// <see cref="MaritimeVesselRenderer"/>, <see cref="EntityDestructionFx"/>, and
/// <see cref="DetonationFxSystem"/> with pooled, low-GC per-frame updates.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const int MaxOnlineTrafficProxies = 512;
    private const int MaxOnlineAirProxies = 128;
    private const double OnlineTrafficLogIntervalSec = 5.0;
    private const double OnlineTrafficGroundCacheHysteresisSq = 16.0; // >= 4 m horizontal move

    private struct OnlineTrafficProxy
    {
        public bool Active, HasLastProgressDm, Dead, Derailed, HullBroken, HasCachedGroundZ;
        public ulong ActorId;
        public uint ActorId32, ArchetypeId, RouteId, LastProgressDm;
        public TrafficDomain Domain;
        public TrafficFaction Faction;
        public byte Flags, CarCount;
        public ushort AliveMask, DamageSummary;
        public double EastM, NorthM, AltitudeM, AnchorEastM, AnchorNorthM, TargetEastM, TargetNorthM, TargetAltitudeM;
        public double CachedGroundEastM, CachedGroundNorthM, CachedGroundZ;
        public double HeadingRad, VisualHeadingRad, SpeedMs, DepthM, AgeSinceDeltaS; // HeadingRad: compass azimuth (0=N, +pi/2=E)
        public float Fire01;
    }

    private readonly OnlineTrafficProxy[] _onlineTrafficPool = new OnlineTrafficProxy[MaxOnlineTrafficProxies];
    private readonly Dictionary<uint, int> _onlineTrafficSlotById32 = new(MaxOnlineTrafficProxies);
    private readonly int[] _onlineTrafficActiveSlots = new int[MaxOnlineTrafficProxies];
    private readonly int[] _onlineTrafficFreeStack = new int[MaxOnlineTrafficProxies];
    private int _onlineTrafficActiveCount, _onlineTrafficFreeTop;
    private bool _onlineTrafficPoolInit, _onlineTrafficFirstLogDone, _mpOnlineRenderersInitialized;
    private int _onlineTrafficRoadCount, _onlineTrafficRailCount, _onlineTrafficSeaCount, _onlineTrafficAirCount;
    private long _onlineTrafficEventsReceived, _onlineTrafficDeltasReceived;
    private double _onlineTrafficLogTimerS, _onlineTrafficEventLogCooldownS;

    private LivingWorldCatalogs? _mpOnlineLwCatalogs;
    private GroundVehicleSim? _mpOnlineRoadSim;
    private GroundVehicleRenderer? _mpOnlineRoadRenderer;
    private TrainConsistSim? _mpOnlineTrainSim;
    private TrainRenderer? _mpOnlineTrainRenderer;
    private MaritimeVesselRenderer? _mpOnlineVesselRenderer;
    private readonly List<MaritimeVesselSim> _mpOnlineVesselList = new(MaritimeVesselRenderer.MaxActiveVessels);
    private MultiMesh? _mpOnlineAirMultiMesh;
    private MultiMeshInstance3D? _mpOnlineAirNode;
    private Rid _mpOnlineAirMmRid;
    private readonly float[] _mpOnlineAirBuffer = new float[MaxOnlineAirProxies * MultiMeshBulkUpload.StrideTransformColor];
    private int _mpOnlineAirLastVisible;
    private readonly string[] _mpTrainCarIdsScratch = new string[TrainConsist.MaxCars];

    private void EnsureOnlineTrafficPoolInitialized()
    {
        if (_onlineTrafficPoolInit) return;
        _onlineTrafficPoolInit = true;
        _onlineTrafficFreeTop = MaxOnlineTrafficProxies;
        for (int i = 0; i < MaxOnlineTrafficProxies; i++) _onlineTrafficFreeStack[i] = MaxOnlineTrafficProxies - 1 - i;
    }

    private void ResetOnlineTrafficState()
    {
        EnsureOnlineTrafficPoolInitialized();
        _onlineTrafficSlotById32.Clear();
        Array.Clear(_onlineTrafficPool);
        _onlineTrafficActiveCount = 0;
        _onlineTrafficFreeTop = MaxOnlineTrafficProxies;
        for (int i = 0; i < MaxOnlineTrafficProxies; i++) _onlineTrafficFreeStack[i] = MaxOnlineTrafficProxies - 1 - i;
        _onlineTrafficRoadCount = _onlineTrafficRailCount = _onlineTrafficSeaCount = _onlineTrafficAirCount = 0;
        _mpOnlineRoadSim?.Clear();
        _mpOnlineTrainSim?.Clear();
        _mpOnlineVesselList.Clear();
        _mpVessels.Clear();
        _mpVesselLastPos.Clear();
        _mpLastEntitySeq = 0u;
        ResetClientStrategicTargets();
        if (_mpOnlineAirMultiMesh is not null)
        {
            MultiMeshBulkUpload.Commit(
                _mpOnlineAirMmRid, _mpOnlineAirNode, _mpOnlineAirBuffer, 0, ref _mpOnlineAirLastVisible);
        }
    }

    private void OnOnlineTrafficSpawnBatch(ReadOnlySpan<EntitySpawnEntry> entries)
    {
        EnsureOnlineTrafficPoolInitialized();
        EnsureOnlineTrafficRenderers();

        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly EntitySpawnEntry e = ref entries[i];
            double headingRad = TrafficWorld.DecodeHeadingCdeg(e.HeadingCdeg);
            double speedMs = e.SpeedCmS * 0.01;
            bool dead = (e.Flags & (byte)TrafficActorFlags.Dead) != 0;

            if (_onlineTrafficSlotById32.TryGetValue(e.ActorId32, out int existingSlot))
            {
                // Snap on corridor turnaround (HeadingRev++) or large jumps; pre-ack repeats along the
                // same course update target smoothly so flying air proxies never visibly step backward.
                ref OnlineTrafficProxy p = ref _onlineTrafficPool[existingSlot];
                bool snap = OnlineTrafficProxyMotion.ShouldSnapOnSpawnRepeat(
                    p.EastM, p.NorthM, p.HeadingRad, e.EastMeters, e.NorthMeters, headingRad);
                p.RouteId = e.RouteId;
                p.Flags = e.Flags;
                p.AliveMask = e.AliveMask;
                p.DamageSummary = e.DamageSummary;
                p.AnchorEastM = p.TargetEastM = e.EastMeters;
                p.AnchorNorthM = p.TargetNorthM = e.NorthMeters;
                p.TargetAltitudeM = e.AltitudeMeters;
                p.HeadingRad = headingRad;
                p.SpeedMs = speedMs;
                p.AgeSinceDeltaS = 0.0;
                p.HasLastProgressDm = false;
                p.Dead = dead;
                if (snap)
                {
                    p.EastM = e.EastMeters;
                    p.NorthM = e.NorthMeters;
                    p.AltitudeM = e.AltitudeMeters;
                    p.VisualHeadingRad = headingRad;
                    p.HasCachedGroundZ = false;
                    SnapDomainVisualAfterRespawn(ref p);
                }
                continue;
            }

            int slot = AllocateOnlineTrafficSlot(e.ActorId32, e.Domain);
            if (slot < 0) continue;

            byte carCount = e.Domain == TrafficDomain.Rail ? CountBitsOrDefault(e.AliveMask, 6) : (byte)0;
            _onlineTrafficPool[slot] = new OnlineTrafficProxy
            {
                Active = true, ActorId = e.ActorId, ActorId32 = e.ActorId32, ArchetypeId = e.ArchetypeId,
                RouteId = e.RouteId, Domain = e.Domain, Faction = e.Faction, Flags = e.Flags,
                AliveMask = e.AliveMask, DamageSummary = e.DamageSummary, CarCount = carCount,
                EastM = e.EastMeters, NorthM = e.NorthMeters, AltitudeM = e.AltitudeMeters,
                AnchorEastM = e.EastMeters, AnchorNorthM = e.NorthMeters,
                TargetEastM = e.EastMeters, TargetNorthM = e.NorthMeters, TargetAltitudeM = e.AltitudeMeters,
                HeadingRad = headingRad, VisualHeadingRad = headingRad, SpeedMs = speedMs, Dead = dead,
            };
            SpawnDomainVisual(ref _onlineTrafficPool[slot]);
        }

        if (!_onlineTrafficFirstLogDone && _onlineTrafficActiveCount > 0)
        {
            _onlineTrafficFirstLogDone = true;
            _onlineTrafficLogTimerS = 0.0;
            LogOnlineTrafficSummary();
        }
    }

    private void OnOnlineTrafficDeltaPacket(ReadOnlySpan<byte> packet, ushort entryCount)
    {
        EnsureOnlineTrafficPoolInitialized();
        int offset = EntityNetProtocol.BatchHeaderSize;
        for (int i = 0; i < entryCount && offset < packet.Length; i++)
        {
            if (!EntityNetProtocol.TryDecodeDeltaEntry(
                    packet, ref offset, out byte domain,
                    out AirProxyDelta air, out RoadVehicleDelta road,
                    out TrainConsistDelta train, out VesselDelta vessel))
                break;

            _onlineTrafficDeltasReceived++;
            switch (domain)
            {
                case EntityNetProtocol.DomainAir: ApplyAirProxyDelta(in air); break;
                case EntityNetProtocol.DomainRoad: ApplyRoadVehicleDelta(in road); break;
                case EntityNetProtocol.DomainTrain: ApplyTrainConsistDelta(in train); break;
                case EntityNetProtocol.DomainSea: ApplyVesselDelta(in vessel); break;
            }
        }
    }

    private void OnOnlineTrafficDespawnBatch(ReadOnlySpan<uint> actorIds32)
    {
        for (int i = 0; i < actorIds32.Length; i++)
        {
            if (!_onlineTrafficSlotById32.TryGetValue(actorIds32[i], out int slot)) continue;
            RemoveDomainVisual(in _onlineTrafficPool[slot]);
            FreeOnlineTrafficSlot(slot);
        }
    }

    private void OnOnlineTrafficEntityEvent(in EntityEventMessage evt)
    {
        _onlineTrafficEventsReceived++;
        uint id32 = unchecked((uint)evt.ActorId);
        bool hasProxy = _onlineTrafficSlotById32.TryGetValue(id32, out int slot);
        double eastM = 0.0, northM = 0.0, altM = 0.0, headingRad = 0.0;
        TrafficDomain domain = TrafficDomain.Road;
        TrafficFaction faction = TrafficFaction.Neutral;
        uint archetypeId = 0u;

        if (hasProxy)
        {
            ref OnlineTrafficProxy p = ref _onlineTrafficPool[slot];
            eastM = p.EastM; northM = p.NorthM; headingRad = p.HeadingRad;
            domain = p.Domain; faction = p.Faction; archetypeId = p.ArchetypeId;
            altM = domain == TrafficDomain.Air ? p.AltitudeM
                : (domain == TrafficDomain.Sea ? 0.0 : (_ground?.HeightAt(p.EastM, p.NorthM) ?? p.AltitudeM));

            switch (evt.Kind)
            {
                case EntityEventKind.Kill: p.Dead = true; p.SpeedMs = 0.0; p.Fire01 = MathF.Max(p.Fire01, 0.85f); break;
                case EntityEventKind.FireStart: p.Fire01 = 1.0f; break;
                case EntityEventKind.Derail: p.Derailed = true; p.SpeedMs = 0.0; break;
                case EntityEventKind.HullBreak: p.HullBroken = true; p.Dead = true; p.SpeedMs = 0.0; break;
            }
        }
        else if (_mpVesselLastPos.TryGetValue(evt.ActorId, out Vec3 vPos))
        {
            eastM = vPos.X; northM = vPos.Y; altM = vPos.Z; domain = TrafficDomain.Sea; hasProxy = true;
        }

        if (hasProxy && !_headlessClient)
            TriggerOnlineTrafficEventFx(in evt, eastM, northM, altM, headingRad, domain, faction, archetypeId);

        if (_onlineTrafficEventLogCooldownS <= 0.0)
        {
            _onlineTrafficEventLogCooldownS = 1.0;
            LogOnlineTrafficSummary();
        }
    }

    private void TickOnlineTrafficClient(double delta)
    {
        if (delta <= 0.0) return;
        if (_onlineTrafficEventLogCooldownS > 0.0)
            _onlineTrafficEventLogCooldownS = Math.Max(0.0, _onlineTrafficEventLogCooldownS - delta);

        if (_onlineTrafficActiveCount > 0 && (_onlineTrafficLogTimerS += delta) >= OnlineTrafficLogIntervalSec)
        {
            _onlineTrafficLogTimerS = 0.0;
            LogOnlineTrafficSummary();
        }

        double clampedDt = Math.Clamp(delta, 0.001, 0.1);
        StepOnlineTrafficProxies(clampedDt);
        if (!_headlessClient && _mpOnlineRenderersInitialized && _mpOnlineLwCatalogs is not null)
            SyncOnlineTrafficRenderers(clampedDt);
    }

    private void ApplyAirProxyDelta(in AirProxyDelta d)
    {
        if (!_onlineTrafficSlotById32.TryGetValue(d.ActorId32, out int slot)) return;
        ref OnlineTrafficProxy p = ref _onlineTrafficPool[slot];
        p.TargetEastM = d.EastMeters; p.TargetNorthM = d.NorthMeters; p.TargetAltitudeM = d.AltitudeMeters;
        p.HeadingRad = TrafficWorld.DecodeHeadingByte(d.HeadingByte);
        p.SpeedMs = d.SpeedByte * 2.0; p.Flags = d.Flags;
        p.Dead = (d.Flags & (byte)TrafficActorFlags.Dead) != 0; p.AgeSinceDeltaS = 0.0;
        double dx = p.TargetEastM - p.EastM, dy = p.TargetNorthM - p.NorthM;
        if (dx * dx + dy * dy > 800.0 * 800.0) { p.EastM = p.TargetEastM; p.NorthM = p.TargetNorthM; p.AltitudeM = p.TargetAltitudeM; }
    }

    private void ApplyRoadVehicleDelta(in RoadVehicleDelta d)
    {
        if (!_onlineTrafficSlotById32.TryGetValue(d.ActorId32, out int slot)) return;
        ref OnlineTrafficProxy p = ref _onlineTrafficPool[slot];
        p.RouteId = d.RouteId; p.SpeedMs = d.SpeedCmS * 0.01; p.Flags = d.Flags; p.DamageSummary = d.Damage;
        p.Dead = (d.Flags & (byte)TrafficActorFlags.Dead) != 0;
        // Reversing ping-pong actors decrement ProgressDm while advancing along spawn HeadingCdeg.
        if (p.HasLastProgressDm)
        {
            double distM = Math.Abs((double)d.ProgressDm - p.LastProgressDm) * 0.1;
            if (distM > 0.0 && distM < 5_000.0) { p.AnchorEastM += Math.Sin(p.HeadingRad) * distM; p.AnchorNorthM += Math.Cos(p.HeadingRad) * distM; }
        }
        else if (!p.Dead && p.SpeedMs > 0.05 && p.AgeSinceDeltaS > 0.0)
        {
            double initStep = p.SpeedMs * OnlineTrafficProxyMotion.EffectiveLeadSeconds(p.Domain, p.AgeSinceDeltaS);
            p.AnchorEastM += Math.Sin(p.HeadingRad) * initStep; p.AnchorNorthM += Math.Cos(p.HeadingRad) * initStep;
        }
        p.TargetEastM = p.AnchorEastM; p.TargetNorthM = p.AnchorNorthM;
        p.AgeSinceDeltaS = 0.0; p.LastProgressDm = d.ProgressDm; p.HasLastProgressDm = true;
    }

    private void ApplyTrainConsistDelta(in TrainConsistDelta d)
    {
        if (!_onlineTrafficSlotById32.TryGetValue(d.ActorId32, out int slot)) return;
        ref OnlineTrafficProxy p = ref _onlineTrafficPool[slot];
        p.RouteId = d.EdgeId; p.SpeedMs = d.SpeedCmS * 0.01; p.Flags = d.Flags;
        if (d.CarCount > 0) p.CarCount = d.CarCount;
        p.DamageSummary = (ushort)(d.DamageMask48 & 0xFFFFUL);
        p.Dead = (d.Flags & (byte)TrafficActorFlags.Dead) != 0;
        if (p.HasLastProgressDm)
        {
            double distM = Math.Abs((double)d.ProgressDm - p.LastProgressDm) * 0.1;
            if (distM > 0.0 && distM < 8_000.0) { p.AnchorEastM += Math.Sin(p.HeadingRad) * distM; p.AnchorNorthM += Math.Cos(p.HeadingRad) * distM; }
        }
        else if (!p.Dead && !p.Derailed && p.SpeedMs > 0.05 && p.AgeSinceDeltaS > 0.0)
        {
            double initStep = p.SpeedMs * OnlineTrafficProxyMotion.EffectiveLeadSeconds(p.Domain, p.AgeSinceDeltaS);
            p.AnchorEastM += Math.Sin(p.HeadingRad) * initStep; p.AnchorNorthM += Math.Cos(p.HeadingRad) * initStep;
        }
        p.TargetEastM = p.AnchorEastM; p.TargetNorthM = p.AnchorNorthM;
        p.AgeSinceDeltaS = 0.0; p.LastProgressDm = d.ProgressDm; p.HasLastProgressDm = true;
    }

    private void ApplyVesselDelta(in VesselDelta d)
    {
        if (!_onlineTrafficSlotById32.TryGetValue(d.ActorId32, out int slot)) return;
        ref OnlineTrafficProxy p = ref _onlineTrafficPool[slot];
        p.TargetEastM = d.EastMeters; p.TargetNorthM = d.NorthMeters;
        p.HeadingRad = TrafficWorld.DecodeCourseCdeg(d.CourseCdeg);
        p.SpeedMs = d.SpeedCmS * 0.01; p.DepthM = d.DepthDm * 0.1; p.AliveMask = d.FloodMask;
        p.Flags = d.Flags; p.Fire01 = MathF.Max(p.Fire01, d.FireByte / 255.0f);
        p.Dead = (d.Flags & (byte)TrafficActorFlags.Dead) != 0; p.AgeSinceDeltaS = 0.0;
        _mpVesselLastPos[p.ActorId] = new Vec3(p.TargetEastM, p.TargetNorthM, -p.DepthM);
        double dx = p.TargetEastM - p.EastM, dy = p.TargetNorthM - p.NorthM;
        if (dx * dx + dy * dy > 350.0 * 350.0) { p.EastM = p.TargetEastM; p.NorthM = p.TargetNorthM; }
    }

    private void StepOnlineTrafficProxies(double dt)
    {
        for (int i = 0; i < _onlineTrafficActiveCount; i++)
        {
            ref OnlineTrafficProxy p = ref _onlineTrafficPool[_onlineTrafficActiveSlots[i]];
            if (!p.Active) continue;
            OnlineTrafficProxyMotion.Step(
                p.Domain,
                moving: !p.Dead && !p.Derailed,
                p.SpeedMs,
                p.HeadingRad,
                dt,
                p.AnchorEastM,
                p.AnchorNorthM,
                ref p.AgeSinceDeltaS,
                ref p.TargetEastM,
                ref p.TargetNorthM,
                p.TargetAltitudeM,
                ref p.EastM,
                ref p.NorthM,
                ref p.AltitudeM,
                ref p.VisualHeadingRad);
        }
    }

    private void EnsureOnlineTrafficRenderers()
    {
        if (_headlessClient || _mpOnlineRenderersInitialized || _worldRoot is null) return;
        _mpOnlineRenderersInitialized = true;
        if (!LivingWorldCatalogs.TryLoadAll(out LivingWorldCatalogs? catalogs, out string? error) || catalogs is null)
        {
            GD.PushWarning($"[online-traffic] LivingWorldCatalogs load skipped: {error}");
            return;
        }

        _mpOnlineLwCatalogs = catalogs;
        _mpOnlineRoadSim = new GroundVehicleSim(catalogs.Vehicles, Array.Empty<RoadEdgeSpan>(), maxVehicles: 256);
        _mpOnlineRoadRenderer = new GroundVehicleRenderer { Name = "OnlineGroundVehicleRenderer", Globe = _renderOrigin.Globe, DestructionFx = _entityDestructionFx };
        AddChild(_mpOnlineRoadRenderer);
        _mpOnlineRoadRenderer.Initialize();

        _mpOnlineTrainSim = new TrainConsistSim(catalogs.Vehicles, BuildMinimalProxyRailGraph(), maxConsists: 32);
        _mpOnlineTrainRenderer = new TrainRenderer { Name = "OnlineTrainRenderer", Globe = _renderOrigin.Globe, DestructionFx = _entityDestructionFx };
        AddChild(_mpOnlineTrainRenderer);
        _mpOnlineTrainRenderer.Initialize();

        _mpOnlineVesselRenderer = new MaritimeVesselRenderer { Name = "OnlineMaritimeVesselRenderer", Globe = _renderOrigin.Globe, DestructionFx = _entityDestructionFx };
        AddChild(_mpOnlineVesselRenderer);
        _mpOnlineVesselRenderer.Initialize(_renderOrigin);

        BuildOnlineAirProxyMultiMesh();
    }

    private void BuildOnlineAirProxyMultiMesh()
    {
        var mat = new StandardMaterial3D { VertexColorUseAsAlbedo = true, Roughness = 0.72f, Metallic = 0.16f };
        _mpOnlineAirMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, UseColors = true,
            Mesh = BuildLiaisonAirProxyMesh(), InstanceCount = MaxOnlineAirProxies, VisibleInstanceCount = 0,
        };
        _mpOnlineAirMmRid = _mpOnlineAirMultiMesh.GetRid();
        _mpOnlineAirLastVisible = 0;
        _mpOnlineAirNode = new MultiMeshInstance3D
        {
            Name = "OnlineAirTrafficProxies", TopLevel = true, GlobalTransform = Transform3D.Identity,
            Multimesh = _mpOnlineAirMultiMesh, MaterialOverride = mat,
            CustomAabb = new Aabb(new Vector3(-120_000f, -6_000f, -120_000f), new Vector3(240_000f, 32_000f, 240_000f)),
            GIMode = GeometryInstance3D.GIModeEnum.Disabled, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        AddChild(_mpOnlineAirNode);
    }

    private void SpawnDomainVisual(ref OnlineTrafficProxy p)
    {
        if (_headlessClient || _mpOnlineLwCatalogs is null) return;
        double yawRad = Math.PI * 0.5 - p.HeadingRad;
        switch (p.Domain)
        {
            case TrafficDomain.Road when _mpOnlineRoadSim is not null && _mpOnlineRoadSim.Count < _mpOnlineRoadSim.Capacity:
                _mpOnlineRoadSim.SpawnParked(p.ActorId, ResolveRoadArchetypeId(p.Faction, p.ArchetypeId), p.EastM, p.NorthM, yawRad, _ground, seed: p.ActorId);
                break;
            case TrafficDomain.Rail when _mpOnlineTrainSim is not null && _mpOnlineTrainSim.Count < 32:
                int cars = BuildTrainConsistCarIds(p.Faction, p.ArchetypeId, p.CarCount, _mpTrainCarIdsScratch);
                if (cars > 0)
                {
                    Span<int> edges = stackalloc int[1] { 0 };
                    int idx = _mpOnlineTrainSim.SpawnConsist(p.ActorId32, edges, _mpTrainCarIdsScratch.AsSpan(0, cars), 0.0, p.SpeedMs, _ground, seed: p.ActorId);
                    if (idx >= 0) _mpOnlineTrainSim.SetConsistActorId(idx, p.ActorId);
                }
                break;
            case TrafficDomain.Sea when _mpOnlineVesselList.Count < MaritimeVesselRenderer.MaxActiveVessels:
                var vessel = new MaritimeVesselSim(p.ActorId32, ResolveVesselSpec(p.Faction, p.ArchetypeId, p.ActorId), p.EastM, p.NorthM, p.HeadingRad, p.ActorId);
                _mpVessels[p.ActorId] = vessel;
                _mpOnlineVesselList.Add(vessel);
                break;
        }
    }

    private void SnapDomainVisualAfterRespawn(ref OnlineTrafficProxy p)
    {
        if (_headlessClient || _mpOnlineLwCatalogs is null || p.Domain != TrafficDomain.Sea) return;
        if (_mpVessels.TryGetValue(p.ActorId, out MaritimeVesselSim? old) && !old.IsHullBroken && old.State != SubmarineState.Sinking)
            ReplaceTrackedVessel(p.ActorId, old, new MaritimeVesselSim(p.ActorId32, old.Spec, p.EastM, p.NorthM, p.HeadingRad, p.ActorId));
    }

    private void RemoveDomainVisual(in OnlineTrafficProxy p)
    {
        if (_headlessClient) return;
        switch (p.Domain)
        {
            case TrafficDomain.Road: _mpOnlineRoadSim?.RemoveVehicle(p.ActorId); break;
            case TrafficDomain.Rail: _mpOnlineTrainSim?.RemoveConsist(p.ActorId); break;
            case TrafficDomain.Sea:
                if (_mpVessels.TryGetValue(p.ActorId, out MaritimeVesselSim? vessel)) _mpOnlineVesselList.Remove(vessel);
                break;
        }
    }

    private void SyncOnlineTrafficRenderers(double dt)
    {
        double camE = _localSim is not null ? _localSim.State.Position.X : _renderOrigin.East;
        double camN = _localSim is not null ? _localSim.State.Position.Y : _renderOrigin.North;
        double windSpd = _weatherVisual?.LatestSample?.WindSpeedMs ?? _weatherPreset?.SurfaceWindSpeedMs ?? 3.0;
        double windDir = _weatherVisual?.LatestSample?.WindDirectionDeg ?? _weatherPreset?.SurfaceWindDirectionDeg ?? 270.0;
        GlobeRender? globe = _renderOrigin.Globe;
        GlobeGeodesy.Frame? globeAnchor = globe is { } g ? g.UnitAt(_renderOrigin.East, _renderOrigin.North).Basis : null;
        int airWritten = 0;

        for (int i = 0; i < _onlineTrafficActiveCount; i++)
        {
            ref OnlineTrafficProxy p = ref _onlineTrafficPool[_onlineTrafficActiveSlots[i]];
            if (!p.Active) continue;
            switch (p.Domain)
            {
                case TrafficDomain.Road: SyncRoadProxyToSim(ref p); break;
                case TrafficDomain.Rail: SyncTrainProxyToSim(ref p, dt); break;
                case TrafficDomain.Sea: SyncVesselProxyToSim(in p, windSpd, windDir, dt); break;
                case TrafficDomain.Air when !p.Dead && _mpOnlineAirMultiMesh is not null && airWritten < MaxOnlineAirProxies:
                    WriteAirProxyInstance(in p, globe, globeAnchor, airWritten++);
                    break;
            }
        }

        if (_mpOnlineRoadRenderer is not null && _mpOnlineRoadSim is not null)
            _mpOnlineRoadRenderer.Sync(_mpOnlineRoadSim, _mpOnlineLwCatalogs!.Vehicles, _renderOrigin, camE, camN, (float)dt, 0.0);
        if (_mpOnlineTrainRenderer is not null && _mpOnlineTrainSim is not null)
            _mpOnlineTrainRenderer.Sync(_mpOnlineTrainSim, _mpOnlineLwCatalogs!.Vehicles, _renderOrigin, camE, camN, (float)dt, 0.0);
        _mpOnlineVesselRenderer?.SyncVessels(_mpOnlineVesselList, interpAlpha: 1.0f, dtSec: (float)dt);
        if (_mpOnlineAirMultiMesh is not null)
        {
            MultiMeshBulkUpload.Commit(
                _mpOnlineAirMmRid, _mpOnlineAirNode, _mpOnlineAirBuffer, airWritten, ref _mpOnlineAirLastVisible);
        }
    }

    private double SampleCachedProxyGroundZ(ref OnlineTrafficProxy p, out bool refreshed)
    {
        if (_ground is null)
        {
            refreshed = false;
            return p.AltitudeM;
        }

        double dx = p.EastM - p.CachedGroundEastM;
        double dy = p.NorthM - p.CachedGroundNorthM;
        if (p.HasCachedGroundZ && (dx * dx + dy * dy) < OnlineTrafficGroundCacheHysteresisSq)
        {
            refreshed = false;
            return p.CachedGroundZ;
        }

        p.CachedGroundEastM = p.EastM;
        p.CachedGroundNorthM = p.NorthM;
        p.CachedGroundZ = _ground.HeightAt(p.EastM, p.NorthM);
        p.HasCachedGroundZ = true;
        refreshed = true;
        return p.CachedGroundZ;
    }

    private void SyncRoadProxyToSim(ref OnlineTrafficProxy p)
    {
        if (_mpOnlineRoadSim is null) return;
        int idx = _mpOnlineRoadSim.FindVehicleIndex(p.ActorId);
        if (idx < 0) return;

        ref GroundVehicleInstance v = ref _mpOnlineRoadSim.GetVehicleRef(idx);
        double groundZ = SampleCachedProxyGroundZ(ref p, out _);
        v.PrevWorldPosition = v.WorldPosition; v.PrevYawRad = v.YawRad; v.PrevPitchRad = v.PitchRad; v.PrevRollRad = v.RollRad;
        v.EastM = p.EastM; v.NorthM = p.NorthM; v.WorldPosition = new Vec3(p.EastM, p.NorthM, groundZ);
        v.YawRad = Math.PI * 0.5 - p.HeadingRad; v.PitchRad = 0.0; v.RollRad = 0.0;
        v.SpeedMs = v.TargetSpeedMs = p.Dead ? 0.0 : p.SpeedMs;
        v.IsParked = p.Dead || p.SpeedMs < 0.25; v.StepPeriodSubTicks = 0; v.HasStepped = true;
        if (p.Dead) v.Damage.Stage = VehicleDamageStage.Wrecked;
        else if (p.Fire01 > 0.2f) v.Damage.Stage = VehicleDamageStage.Burning;
        else if (p.DamageSummary > 96) v.Damage.Stage = VehicleDamageStage.Immobilized;
    }

    private void SyncTrainProxyToSim(ref OnlineTrafficProxy p, double dt)
    {
        if (_mpOnlineTrainSim is null) return;
        int ci = _mpOnlineTrainSim.FindConsistIndex(p.ActorId);
        if (ci < 0) return;

        TrainConsist c = _mpOnlineTrainSim.GetConsist(ci);
        c.SpeedMs = (p.Dead || p.Derailed) ? 0.0 : p.SpeedMs;
        c.IsParked = c.SpeedMs < 0.25; c.HasDerailed = p.Derailed; c.StepPeriodSubTicks = 0;
        if (!c.IsParked) c.ChuffPhaseRad += dt * Math.Max(1.0, c.SpeedMs) * 0.9;

        double leadGroundZ = SampleCachedProxyGroundZ(ref p, out bool refreshCarHeights);
        double fwdE = Math.Sin(p.HeadingRad), fwdN = Math.Cos(p.HeadingRad), yawRad = Math.PI * 0.5 - p.HeadingRad;
        for (int k = 0; k < c.CarCount; k++)
        {
            ref RailCarInstance car = ref c.Cars[k];
            double ce = p.EastM - fwdE * car.CenterOffsetBehindLeadM, cn = p.NorthM - fwdN * car.CenterOffsetBehindLeadM;
            double cz = refreshCarHeights || !double.IsFinite(car.WorldPosition.Z)
                ? (_ground is not null ? _ground.HeightAt(ce, cn) : leadGroundZ)
                : car.WorldPosition.Z;
            car.PrevWorldPosition = car.WorldPosition; car.PrevYawRad = car.YawRad; car.PrevPitchRad = car.PitchRad; car.PrevRollRad = car.RollRad;
            car.WorldPosition = new Vec3(ce, cn, cz); car.YawRad = yawRad; car.PitchRad = 0.0;
            car.RollRad = p.Derailed ? ((k & 1) == 0 ? 0.38 : -0.34) : 0.0;
            car.InTunnel = false; car.Derailed = p.Derailed;
            if (p.Dead) car.Damage.Stage = VehicleDamageStage.Wrecked;
            else if (p.Fire01 > 0.2f) car.Damage.Stage = VehicleDamageStage.Burning;
        }
    }

    private void SyncVesselProxyToSim(in OnlineTrafficProxy p, double windSpd, double windDir, double dt)
    {
        if (!_mpVessels.TryGetValue(p.ActorId, out MaritimeVesselSim? vessel)) return;
        if (!vessel.IsHullBroken && vessel.State != SubmarineState.Sinking && vessel.State != SubmarineState.Sunk)
        {
            double dx = p.EastM - vessel.EastM, dy = p.NorthM - vessel.NorthM, distSq = dx * dx + dy * dy;
            if (distSq > 140.0 * 140.0)
            {
                var fresh = new MaritimeVesselSim(p.ActorId32, vessel.Spec, p.EastM, p.NorthM, p.HeadingRad, p.ActorId);
                ReplaceTrackedVessel(p.ActorId, vessel, fresh);
                vessel = fresh;
            }
            else
            {
                double desiredHdg = distSq > 25.0 ? Math.Atan2(dx, dy) : p.HeadingRad;
                double rudder = Math.Clamp(WrapSignedAngleRad(desiredHdg - vessel.HeadingRad) * 1.4, -1.0, 1.0);
                double throttle = p.Dead ? 0.0 : Math.Clamp(p.SpeedMs / Math.Max(1.0, vessel.Spec.MaxSpeedMs), 0.0, 1.0);
                var input = new MaritimeControlInput(throttle, rudder);
                vessel.Step(in input, ConstantWaterQuery.OpenOcean, windSpd, windDir, dt);
                return;
            }
        }

        var sinkInput = new MaritimeControlInput(0.0, 0.0);
        vessel.Step(in sinkInput, ConstantWaterQuery.OpenOcean, windSpd, windDir, dt);
    }

    private void ReplaceTrackedVessel(ulong actorId, MaritimeVesselSim oldVessel, MaritimeVesselSim fresh)
    {
        _mpVessels[actorId] = fresh;
        int listIdx = _mpOnlineVesselList.IndexOf(oldVessel);
        if (listIdx >= 0) _mpOnlineVesselList[listIdx] = fresh;
        else if (_mpOnlineVesselList.Count < MaritimeVesselRenderer.MaxActiveVessels) _mpOnlineVesselList.Add(fresh);
    }

    private void WriteAirProxyInstance(in OnlineTrafficProxy p, GlobeRender? globe, GlobeGeodesy.Frame? globeAnchor, int instanceIndex)
    {
        MaritimeVesselRenderer.ComputeLocalFrame(
            globe, p.EastM, p.NorthM, p.AltitudeM, _renderOrigin.East, _renderOrigin.North, globeAnchor,
            out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
        Basis basis = RailDamageVisual.ComputeTangentBasis(eastAxis, northAxis, upAxis, (float)(Math.PI * 0.5 - p.VisualHeadingRad));
        Color tint = p.Faction switch
        {
            TrafficFaction.Axis => new Color(0.42f, 0.44f, 0.42f, 1.0f),
            TrafficFaction.Soviet => new Color(0.24f, 0.34f, 0.22f, 1.0f),
            TrafficFaction.Neutral => new Color(0.62f, 0.64f, 0.66f, 1.0f),
            _ => new Color(0.25f, 0.31f, 0.22f, 1.0f),
        };
        var xf = new Transform3D(basis, pos);
        MultiMeshBulkUpload.WriteTransformColor(_mpOnlineAirBuffer, instanceIndex, in xf, tint);
    }

    private void TriggerOnlineTrafficEventFx(
        in EntityEventMessage evt, double eastM, double northM, double altM,
        double headingRad, TrafficDomain domain, TrafficFaction faction, uint archetypeId)
    {
        ulong seed = evt.ActorId ^ evt.Sequence ^ 0x517C_C1B7UL;
        ImpactMediumKind medium = domain switch
        {
            TrafficDomain.Sea => ImpactMediumKind.Water,
            TrafficDomain.Air => ImpactMediumKind.Air,
            _ => ImpactMediumKind.SoilGrass,
        };

        switch (evt.Kind)
        {
            case EntityEventKind.Kill:
                _detonationFx?.EnqueueEvent(new DetonationEvent(
                    new Vec3(eastM, northM, altM), domain == TrafficDomain.Sea ? 26.0 : 16.0,
                    domain == TrafficDomain.Sea ? 120.0 : 35.0, WarheadClass.GeneralPurpose,
                    ExplosiveFillerKind.Tnt, medium, EventKind: DetonationEventKind.Explosive), isEcef: false);
                if (domain == TrafficDomain.Road && archetypeId == 2u)
                    _entityDestructionFx?.SpawnTankTurretPop(eastM, northM, altM + 1.8, altM, Math.PI * 0.5 - headingRad,
                        2.5, 1.5, 16.0, 3.2, 2.4, faction == TrafficFaction.Axis, seed);
                break;

            case EntityEventKind.FireStart:
                if (domain == TrafficDomain.Sea)
                    _entityDestructionFx?.SpawnMaritimeFireSmoke(eastM, northM, altM + 3.0, 0.85f, 11.0, seed);
                else
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(eastM, northM, altM + 1.2), 10.0, 12.0, WarheadClass.GeneralPurpose,
                        ExplosiveFillerKind.Tnt, medium, FuelMassKg: 180.0, EventKind: DetonationEventKind.FuelDeflagration), isEcef: false);
                break;

            case EntityEventKind.Derail:
                _entityDestructionFx?.SpawnRailCutBurst(eastM, northM, altM, Math.Sin(headingRad), Math.Cos(headingRad), 12.0, seed);
                _detonationFx?.EnqueueEvent(new DetonationEvent(
                    new Vec3(eastM, northM, altM + 1.0), 18.0, 40.0, WarheadClass.GeneralPurpose,
                    ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass, EventKind: DetonationEventKind.Explosive), isEcef: false);
                break;

            case EntityEventKind.BoilerBurst:
                _detonationFx?.EnqueueEvent(new DetonationEvent(
                    new Vec3(eastM, northM, altM + 2.8), 20.0, 55.0, WarheadClass.GeneralPurpose,
                    ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass, EventKind: DetonationEventKind.Explosive), isEcef: false);
                break;

            case EntityEventKind.HullBreak:
                // HandleClientEntityEvent handles SpawnMaritimeHullBreak; Param1 == 1 adds fuel-tanker BLEVE explosion.
                if (evt.Param1 == 1)
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        new Vec3(eastM, northM, Math.Max(0.0, altM) + 4.0), 42.0, 450.0, WarheadClass.GeneralPurpose,
                        ExplosiveFillerKind.Tnt, ImpactMediumKind.Water, FuelMassKg: 3500.0,
                        EventKind: DetonationEventKind.FuelDeflagration), isEcef: false);
                break;
        }

        OnClientOnlineTrafficMajorFire(in evt, eastM, northM, altM, domain, archetypeId);
    }

    private int AllocateOnlineTrafficSlot(uint actorId32, TrafficDomain domain)
    {
        if (_onlineTrafficFreeTop <= 0) return -1;
        int slot = _onlineTrafficFreeStack[--_onlineTrafficFreeTop];
        _onlineTrafficSlotById32[actorId32] = slot;
        _onlineTrafficActiveSlots[_onlineTrafficActiveCount++] = slot;
        AdjustDomainCount(domain, +1);
        return slot;
    }

    private void FreeOnlineTrafficSlot(int slot)
    {
        ref OnlineTrafficProxy p = ref _onlineTrafficPool[slot];
        if (!p.Active) return;
        _onlineTrafficSlotById32.Remove(p.ActorId32);
        AdjustDomainCount(p.Domain, -1);
        p = default;
        for (int i = 0; i < _onlineTrafficActiveCount; i++)
            if (_onlineTrafficActiveSlots[i] == slot) { _onlineTrafficActiveSlots[i] = _onlineTrafficActiveSlots[--_onlineTrafficActiveCount]; break; }
        if (_onlineTrafficFreeTop < MaxOnlineTrafficProxies) _onlineTrafficFreeStack[_onlineTrafficFreeTop++] = slot;
    }

    private void AdjustDomainCount(TrafficDomain domain, int delta)
    {
        switch (domain)
        {
            case TrafficDomain.Road: _onlineTrafficRoadCount = Math.Max(0, _onlineTrafficRoadCount + delta); break;
            case TrafficDomain.Rail: _onlineTrafficRailCount = Math.Max(0, _onlineTrafficRailCount + delta); break;
            case TrafficDomain.Sea: _onlineTrafficSeaCount = Math.Max(0, _onlineTrafficSeaCount + delta); break;
            case TrafficDomain.Air: _onlineTrafficAirCount = Math.Max(0, _onlineTrafficAirCount + delta); break;
        }
    }

    private void LogOnlineTrafficSummary() => GD.Print(string.Create(CultureInfo.InvariantCulture,
        $"[online-traffic] actors={_onlineTrafficActiveCount} road={_onlineTrafficRoadCount} " +
        $"rail={_onlineTrafficRailCount} sea={_onlineTrafficSeaCount} air={_onlineTrafficAirCount} " +
        $"events={_onlineTrafficEventsReceived} deltas={_onlineTrafficDeltasReceived}"));

    private string ResolveRoadArchetypeId(TrafficFaction faction, uint archetypeId)
    {
        GroundVehicleCatalog cat = _mpOnlineLwCatalogs!.Vehicles;
        string preferred = (faction, archetypeId) switch
        {
            (TrafficFaction.Axis, 2u) => "sdkfz_251",
            (TrafficFaction.Axis, _) => "opel_blitz_36",
            (TrafficFaction.Neutral, _) => "civ_sedan_1939",
            (_, 2u) => "willys_mb",
            _ => "cckw_353",
        };
        return cat.TryGetIndex(preferred, out _) ? preferred
            : (_mpOnlineLwCatalogs.GroundOnly.Count > 0 ? _mpOnlineLwCatalogs.GroundOnly.GetAt(0).Id : cat.GetAt(0).Id);
    }

    private int BuildTrainConsistCarIds(TrafficFaction faction, uint archetypeId, byte requestedCars, string[] dest)
    {
        GroundVehicleCatalog cat = _mpOnlineLwCatalogs!.Vehicles;
        int count = Math.Clamp(requestedCars > 0 ? (int)requestedCars : 6, 2, Math.Min(12, dest.Length));
        string loco = faction == TrafficFaction.Axis ? "br52_kriegslok" : "usatc_s160";
        if (!cat.TryGetIndex(loco, out _)) loco = _mpOnlineLwCatalogs.TrainsOnly.GetAt(0).Id;
        string tender = cat.TryGetIndex("tender_br52", out _) ? "tender_br52" : loco;
        string boxcar = cat.TryGetIndex("boxcar_g10", out _) ? "boxcar_g10" : loco;
        string flatbed = cat.TryGetIndex("flatbed_ssys", out _) ? "flatbed_ssys" : boxcar;
        string tanker = cat.TryGetIndex("tanker_zas", out _) ? "tanker_zas" : boxcar;
        dest[0] = loco;
        if (count > 1) dest[1] = tender;
        for (int i = 2; i < count; i++)
            dest[i] = archetypeId == 4u ? ((i & 1) == 0 ? flatbed : boxcar) : ((i % 3) == 1 ? tanker : boxcar);
        return count;
    }

    private MaritimeVesselSpec ResolveVesselSpec(TrafficFaction faction, uint archetypeId, ulong actorId)
    {
        MaritimeVesselCatalog cat = _mpOnlineLwCatalogs!.Vessels;
        string preferred = (faction, archetypeId) switch
        {
            (TrafficFaction.Axis, 2u) => "vorpostenboot",
            (_, 2u) => "mtb-mgb",
            _ => (actorId & 3UL) == 1UL ? "oil-tanker" : "freighter",
        };
        return cat.TryGetById(preferred, out MaritimeVesselSpec spec) ? spec : cat.All[0];
    }

    private static RailNetworkGraph BuildMinimalProxyRailGraph() => new(new RailNetworkData
    {
        Nodes =
        [
            new RailNode(1UL, 0.0, 0.0, RailNodeKind.Endpoint, 1, 1435),
            new RailNode(2UL, 100.0, 0.0, RailNodeKind.Endpoint, 1, 1435),
        ],
        Edges = [new RailEdge(1UL, 0u, 1u, 0u, 2, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 100.0, 500.0)],
        VertexEastM = [0.0, 100.0], VertexNorthM = [0.0, 0.0], Yards = Array.Empty<RailYardRecord>(),
        CsrOffsets = [0u, 1u, 2u], CsrEdgeRefs = [new RailCsrEdgeRef(0u, 1u), new RailCsrEdgeRef(0u, 0u)],
        SourcePinFingerprint = 0UL,
    });

    private static ArrayMesh BuildLiaisonAirProxyMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddProxyBox(st, new Vector3(0.0f, 0.0f, 0.0f), new Vector3(10.5f, 1.35f, 1.2f));
        AddProxyBox(st, new Vector3(1.1f, -0.05f, 0.0f), new Vector3(2.2f, 0.28f, 13.4f));
        AddProxyBox(st, new Vector3(-4.4f, 0.25f, 0.0f), new Vector3(1.2f, 0.18f, 4.2f));
        AddProxyBox(st, new Vector3(-4.5f, 1.10f, 0.0f), new Vector3(1.4f, 1.75f, 0.20f));
        st.GenerateNormals();
        return st.Commit();
    }

    private static void AddProxyBox(SurfaceTool st, Vector3 c, Vector3 s)
    {
        Vector3 h = s * 0.5f;
        Vector3 p000 = c + new Vector3(-h.X, -h.Y, -h.Z), p100 = c + new Vector3(h.X, -h.Y, -h.Z);
        Vector3 p010 = c + new Vector3(-h.X, h.Y, -h.Z), p110 = c + new Vector3(h.X, h.Y, -h.Z);
        Vector3 p001 = c + new Vector3(-h.X, -h.Y, h.Z), p101 = c + new Vector3(h.X, -h.Y, h.Z);
        Vector3 p011 = c + new Vector3(-h.X, h.Y, h.Z), p111 = c + new Vector3(h.X, h.Y, h.Z);
        AddQuad(st, p011, p111, p110, p010); AddQuad(st, p000, p100, p101, p001);
        AddQuad(st, p101, p100, p110, p111); AddQuad(st, p000, p001, p011, p010);
        AddQuad(st, p001, p101, p111, p011); AddQuad(st, p100, p000, p010, p110);
    }

    private static void AddQuad(SurfaceTool st, Vector3 a, Vector3 b, Vector3 c, Vector3 d)
    {
        st.SetColor(Colors.White); st.AddVertex(a); st.SetColor(Colors.White); st.AddVertex(b); st.SetColor(Colors.White); st.AddVertex(c);
        st.SetColor(Colors.White); st.AddVertex(a); st.SetColor(Colors.White); st.AddVertex(c); st.SetColor(Colors.White); st.AddVertex(d);
    }

    private static byte CountBitsOrDefault(ushort mask, byte fallback)
    {
        int bits = 0;
        for (int b = 0; b < 16; b++) if (((mask >> b) & 1) != 0) bits++;
        return bits > 0 ? (byte)bits : fallback;
    }

    private static double WrapSignedAngleRad(double rad)
    {
        double w = rad % (Math.PI * 2.0);
        return w > Math.PI ? w - Math.PI * 2.0 : (w < -Math.PI ? w + Math.PI * 2.0 : w);
    }
}
