using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.Audio;
using IronSkies.Game.Combat;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private readonly RailNetworkState _mpRailState = new();
    private readonly RailCutWireEntry[] _mpRailWireScratch = new RailCutWireEntry[RailNetProtocol.MaxEntriesPerPacket];
    private readonly AaaSiteNetEntry[] _mpAaaWireScratch = new AaaSiteNetEntry[32];
    private readonly StrategicComponentNetEntry[] _mpHazardWireScratch = new StrategicComponentNetEntry[32];
    private readonly EntitySpawnEntry[] _mpSpawnScratch = new EntitySpawnEntry[32];
    private readonly uint[] _mpDespawnScratch = new uint[280];
    private readonly byte[] _mpAckScratch = new byte[12];
    private readonly Dictionary<ushort, AaaSiteNetEntry> _mpAaaSiteStates = new();
    private readonly Dictionary<(uint FacilityId, ushort CompIndex), StrategicComponentNetEntry> _mpHazardStates = new();
    private uint _mpLastEntitySeq;
    private uint _mpLastRailRev;
    private ushort _mpLastAaaRev;
    private ushort _mpLastHazardRev;
    private long _mpLivingWorldPacketsReceived;
    private long _mpLivingWorldBytesReceived;
    private FlakBurstPoolFx? _mpFlakBurstPoolFx;
    private AaaBallisticVisuals? _mpAaaBallisticVisuals;
    private FlakAndSearchlightFx? _mpAaaSearchlightFx;
    private AaaAudio? _mpAaaAudio;
    private readonly FlakAndSearchlightFx.ExternalSearchlightBeam[] _mpSearchlightScratch =
        new FlakAndSearchlightFx.ExternalSearchlightBeam[FlakAndSearchlightModel.MaxActiveSearchlights];

    private void BuildClientAaaPresentation()
    {
        _mpFlakBurstPoolFx = new FlakBurstPoolFx
        {
            Name = "MpFlakBurstPoolFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_mpFlakBurstPoolFx);
        _mpFlakBurstPoolFx.SetRenderOrigin(_renderOrigin);

        _mpAaaBallisticVisuals = new AaaBallisticVisuals
        {
            Name = "MpAaaBallisticVisuals",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_mpAaaBallisticVisuals);
        _mpAaaBallisticVisuals.SetRenderOrigin(_renderOrigin);

        _mpAaaSearchlightFx = new FlakAndSearchlightFx
        {
            Name = "MpAaaSearchlightFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_mpAaaSearchlightFx);
        _mpAaaSearchlightFx.SetRenderOrigin(_renderOrigin);
        _mpAaaSearchlightFx.SetMap(_map);

        if (_mpAaaAudio is not null && GodotObject.IsInstanceValid(_mpAaaAudio))
        {
            _mpAaaAudio.GetParent()?.RemoveChild(_mpAaaAudio);
            _mpAaaAudio.QueueFree();
        }
        _mpAaaAudio = new AaaAudio
        {
            Name = "MpAaaAudio",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_mpAaaAudio);
        _mpAaaAudio.SetRenderOrigin(_renderOrigin);
        _mpAaaAudio.Build();

        if (_weatherPreset is not null)
        {
            _mpFlakBurstPoolFx.SetWind(_weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }
    }

    private void ResetClientLivingWorldForTheatreSwitch()
    {
        _mpAaaSiteStates.Clear();
        _mpHazardStates.Clear();
        _mpLastRailRev = 0u;
        _mpLastAaaRev = 0;
        _mpLastHazardRev = 0;
    }

    private void UpdateClientAaaPresentation(double delta)
    {
        if (_weatherVisual?.LatestSample is { } wx)
        {
            _mpFlakBurstPoolFx?.SetWind(wx.WindSpeedMs, wx.WindDirectionDeg);
        }

        _mpFlakBurstPoolFx?.UpdateFx(delta);
        _mpAaaBallisticVisuals?.UpdateFx(delta, aaaModel: null);

        if (_mpAaaSearchlightFx is not null && _mpAaaBallisticVisuals is not null)
        {
            int beams = _mpAaaBallisticVisuals.StepAndCopyRemoteSearchlights(delta, _mpSearchlightScratch);
            _mpAaaSearchlightFx.SetExternalSearchlightBeams(_mpSearchlightScratch.AsSpan(0, beams));
            _mpAaaSearchlightFx.StepFx(
                _tick * PhysicsDt,
                delta,
                _renderOrigin.East,
                _renderOrigin.North,
                flakEnabled: false,
                searchlightsEnabled: beams > 0,
                hasSearchlightTarget: false,
                0.0, 0.0, 0.0);
        }

        if (_mpAaaAudio is not null && _camera is not null)
        {
            bool cockpit = _cameraMode == CameraMode.Cockpit;
            double openFrac = cockpit ? (_playerVisual?.CanopyOpenFraction ?? 0.0) : 1.0;
            _mpAaaAudio.UpdateListener(_camera.GlobalPosition, _camera.GlobalTransform.Basis.X, cockpit, openFrac);
        }
    }

    private void WireClientLivingWorldEvents()
    {
        if (_client is null)
        {
            return;
        }

        _client.RailPacketReceived += OnClientRailPacket;
        _client.AaaSitePacketReceived += OnClientAaaSitePacket;
        _client.AaaFireEventReceived += OnClientAaaFireEvent;
        _client.AaaBallisticEventReceived += OnClientAaaBallisticEvent;
        _client.EntityPacketReceived += OnClientEntityPacket;
        _client.HazardPacketReceived += OnClientHazardPacket;
    }

    private void OnClientRailPacket(byte[] packet)
    {
        _mpLivingWorldPacketsReceived++;
        _mpLivingWorldBytesReceived += packet.Length;
        if (!RailNetProtocol.TryDecode(packet, _mpRailWireScratch, out RailCutPacketHeader header)
            || header.Kind == RailCutPacketKind.Ack)
        {
            return;
        }

        for (int i = 0; i < header.EntryCount; i++)
        {
            ref readonly RailCutWireEntry e = ref _mpRailWireScratch[i];
            _mpRailState.ApplyReplicatedCut(e.EdgeId, e.SegmentIndex, e.DistanceM, e.RadiusM, e.CutTick, header.Revision);
        }

        if (header.Revision > _mpLastRailRev)
        {
            _mpLastRailRev = header.Revision;
            int len = RailNetProtocol.EncodeAck(_mpLastRailRev, _mpAckScratch);
            _client?.SendLivingWorldAck(_mpAckScratch.AsSpan(0, len).ToArray(), RailNetProtocol.Channel);
        }
    }

    private void OnClientAaaSitePacket(byte[] packet)
    {
        _mpLivingWorldPacketsReceived++;
        _mpLivingWorldBytesReceived += packet.Length;
        if (!AaaNetProtocol.TryDecodeSiteStates(
                packet, _mpAaaWireScratch, out uint tick, out ushort batchRev, out bool isAck, out _, out int count)
            || isAck)
        {
            return;
        }

        for (int i = 0; i < count; i++)
        {
            _mpAaaSiteStates[_mpAaaWireScratch[i].SiteId] = _mpAaaWireScratch[i];
        }

        if (batchRev > _mpLastAaaRev)
        {
            _mpLastAaaRev = batchRev;
            int len = AaaNetProtocol.EncodeSiteStateAck(tick, _mpLastAaaRev, _mpAckScratch);
            _client?.SendLivingWorldAck(_mpAckScratch.AsSpan(0, len).ToArray(), RailNetProtocol.Channel);
        }
    }

    private void OnClientAaaFireEvent(byte[] packet)
    {
        _mpLivingWorldPacketsReceived++;
        _mpLivingWorldBytesReceived += packet.Length;
        if (!AaaNetProtocol.TryDecodeFireEvent(packet, out AaaFireNetEvent evt))
        {
            return;
        }

        if (evt.Kind == AaaFireEventKind.HeavyAirburst)
        {
            // Spec 0164: render legacy flak airbursts via flak_burst.gdshader pool (never bomb _detonationFx).
            byte calCode = evt.RadiusCode >= 3 ? (byte)3 : (byte)2;
            _mpFlakBurstPoolFx?.SpawnAirburst(
                evt.Position, AaaFaction.Axis, calCode, evt.RadiusCode, evt.Seed, isSelfDestruct: false);
            _mpAaaAudio?.TriggerAirburstEnu(evt.Position, calCode, isSelfDestruct: false);
        }
    }

    private void OnClientAaaBallisticEvent(byte[] packet)
    {
        _mpLivingWorldPacketsReceived++;
        _mpLivingWorldBytesReceived += packet.Length;
        if (!AaaNetProtocolBallistic.TryDecode(packet, out AaaBallisticNetEvent evt))
        {
            return;
        }

        switch (evt.SubKind)
        {
            case AaaBallisticEventSubKind.AirburstHeavy:
                _mpFlakBurstPoolFx?.SpawnAirburst(
                    evt.Position, evt.Faction, evt.CaliberCode,
                    evt.AuxFlag ? (byte)3 : (byte)2, evt.Seed, isSelfDestruct: false);
                _mpAaaAudio?.TriggerAirburstEnu(evt.Position, evt.CaliberCode, isSelfDestruct: false);
                break;

            case AaaBallisticEventSubKind.SelfDestructLight:
                _mpFlakBurstPoolFx?.SpawnAirburst(
                    evt.Position, evt.Faction, evt.CaliberCode, 1, evt.Seed, isSelfDestruct: true);
                _mpAaaAudio?.TriggerAirburstEnu(evt.Position, evt.CaliberCode, isSelfDestruct: true);
                break;

            case AaaBallisticEventSubKind.MuzzleHeavy:
                _mpAaaBallisticVisuals?.SpawnMuzzleFlash(evt.Position, evt.Vector, evt.CaliberCode, evt.Seed);
                _mpFlakBurstPoolFx?.SpawnMuzzleDust(evt.Position, evt.Faction, evt.CaliberCode, evt.Seed);
                _mpAaaAudio?.TriggerHeavyMuzzleEnu(evt.Position, evt.CaliberCode);
                break;

            case AaaBallisticEventSubKind.MuzzleLightTracer:
                _mpAaaBallisticVisuals?.SpawnMuzzleFlash(evt.Position, evt.Vector, evt.CaliberCode, evt.Seed);
                _mpAaaBallisticVisuals?.SpawnClientTracer(evt.Position, evt.Vector, evt.Faction, evt.CaliberCode, evt.Seed);
                _mpAaaAudio?.TriggerLightFireEnu(evt.Position, evt.CaliberCode);
                break;

            case AaaBallisticEventSubKind.SearchlightBeam:
                _mpAaaBallisticVisuals?.UpsertRemoteSearchlight(
                    evt.SiteId, evt.UnitIndex, evt.Position, evt.Vector, evt.AuxFlag, evt.Seed);
                break;

            case AaaBallisticEventSubKind.CookOff:
                _detonationFx?.EnqueueEvent(new DetonationEvent(
                    evt.Position,
                    18.0,
                    28.0,
                    WarheadClass.GeneralPurpose,
                    ExplosiveFillerKind.Tnt,
                    ImpactMediumKind.SoilGrass,
                    EventKind: DetonationEventKind.Explosive),
                    isEcef: evt.IsEcef);
                break;
        }
    }

    private void OnClientEntityPacket(byte[] packet)
    {
        _mpLivingWorldPacketsReceived++;
        _mpLivingWorldBytesReceived += packet.Length;
        if (packet.Length == 0)
        {
            return;
        }

        uint seq = 0;
        bool ackable = false;
        switch (packet[0])
        {
            case EntityNetProtocol.TypeEntitySpawnBatch:
                ackable = EntityNetProtocol.TryDecodeSpawnBatch(packet, _mpSpawnScratch, out seq, out int spawnCount);
                if (ackable && spawnCount > 0)
                {
                    ReadOnlySpan<EntitySpawnEntry> span = _mpSpawnScratch.AsSpan(0, spawnCount);
                    OnClientEntitySpawnBatch(span);
                    OnOnlineTrafficSpawnBatch(span);
                }
                break;
            case EntityNetProtocol.TypeEntityStateDelta:
                ackable = EntityNetProtocol.TryReadBatchHeader(
                    packet, EntityNetProtocol.TypeEntityStateDelta, out seq, out ushort deltaCount);
                if (ackable && deltaCount > 0)
                {
                    OnOnlineTrafficDeltaPacket(packet, deltaCount);
                }
                break;
            case EntityNetProtocol.TypeEntityDespawnBatch:
                ackable = EntityNetProtocol.TryDecodeDespawnBatch(packet, _mpDespawnScratch, out seq, out int despawnCount);
                if (ackable && despawnCount > 0)
                {
                    ReadOnlySpan<uint> span = _mpDespawnScratch.AsSpan(0, despawnCount);
                    OnOnlineTrafficDespawnBatch(span);
                    OnClientEntityDespawnBatch(span);
                }
                break;
            case EntityNetProtocol.TypeEntityEvent:
                ackable = EntityNetProtocol.TryDecodeEvent(packet, out EntityEventMessage evt);
                seq = evt.Sequence;
                if (ackable)
                {
                    HandleClientEntityEvent(in evt);
                    OnOnlineTrafficEntityEvent(in evt);
                }
                break;
        }

        if (ackable && seq > _mpLastEntitySeq)
        {
            _mpLastEntitySeq = seq;
            var ack = new EntityAckMessage(_mpLastEntitySeq, 1u);
            int len = EntityNetProtocol.WriteAck(in ack, _mpAckScratch);
            _client?.SendLivingWorldAck(_mpAckScratch.AsSpan(0, len).ToArray(), EntityNetProtocol.EntityChannel);
        }
    }

    private void OnClientHazardPacket(byte[] packet)
    {
        _mpLivingWorldPacketsReceived++;
        _mpLivingWorldBytesReceived += packet.Length;
        if (packet.Length == 0)
        {
            return;
        }

        if (packet[0] == HazardNetProtocol.TypeStrategicState)
        {
            if (HazardNetProtocol.TryDecodeStrategicState(
                    packet, _mpHazardWireScratch, out uint tick, out ushort batchRev, out bool isAck, out _, out int count)
                && !isAck)
            {
                for (int i = 0; i < count; i++)
                {
                    StrategicComponentNetEntry e = _mpHazardWireScratch[i];
                    _mpHazardStates[(e.FacilityId, e.ComponentIndex)] = e;
                }
                if (count > 0)
                {
                    OnClientStrategicStateUpdated();
                }

                if (batchRev > _mpLastHazardRev)
                {
                    _mpLastHazardRev = batchRev;
                    int len = HazardNetProtocol.EncodeStrategicStateAck(tick, _mpLastHazardRev, _mpAckScratch);
                    _client?.SendLivingWorldAck(_mpAckScratch.AsSpan(0, len).ToArray(), RailNetProtocol.Channel);
                }
            }
        }
        else if (packet[0] == HazardNetProtocol.TypeStrategicCascadeEvent
                 && HazardNetProtocol.TryDecodeCascadeEvent(packet, out StrategicCascadeNetEvent evt)
                 && _detonationFx is not null)
        {
            double fuelKg = evt.TriggersBleve
                ? System.Math.Clamp(evt.EquivalentTntKg * 2.5, 450.0, 6500.0)
                : 0.0;
            _detonationFx.EnqueueEvent(new DetonationEvent(
                evt.Position,
                System.Math.Max(18.0, System.Math.Cbrt(System.Math.Max(1.0, evt.EquivalentTntKg)) * 6.0),
                evt.EquivalentTntKg,
                WarheadClass.GeneralPurpose,
                ExplosiveFillerKind.Tnt,
                ImpactMediumKind.UrbanStructure,
                FuelMassKg: fuelKg,
                EventKind: evt.TriggersBleve ? DetonationEventKind.FuelDeflagration : DetonationEventKind.Explosive),
                isEcef: evt.IsEcef);
            if (!evt.IsEcef)
            {
                _structures?.NotifyBlastEpicenterAbs(evt.Position.X, evt.Position.Y, evt.EquivalentTntKg);
                if (evt.TriggersBleve)
                {
                    _entityDestructionFx?.SpawnStrategicFacilityCollapse(
                        "storage_tank",
                        StrategicComponentStage.CatastrophicDestroyed,
                        evt.Position.X, evt.Position.Y, evt.Position.Z,
                        11.0, 12.0, 0.0,
                        evt.Position.X, evt.Position.Y, evt.EquivalentTntKg, evt.Seed);
                }
            }
            OnClientStrategicCascadeVisual(in evt);
        }
    }
}
