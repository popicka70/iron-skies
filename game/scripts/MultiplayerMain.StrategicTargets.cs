using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Spec 0168 client-side multiplayer parity for major destructible targets (oil refineries,
/// ammo depots, fuel depots, fuel/munition trains, and oil tankers). Mirrors server-authoritative
/// <c>HazardNetProtocol</c> states &amp; cascades into <see cref="StrategicFacilityKit"/> and
/// <see cref="StrategicPlumeRenderer"/> so all clients — including late-joining peers — see
/// facility geometry, multi-tongue base fires, and developing wind-advected 60 km smoke clouds.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const uint MpPlumeCategoryTrain = 11u;
    private const uint MpPlumeCategoryShip = 12u;
    private const uint MpPlumeCategoryRoad = 13u;

    private StrategicFacilityKit? _mpStrategicFacilityKit;
    private StrategicPlumeRenderer? _mpStrategicPlumeRenderer;
    private LivingWorldCatalogs? _mpStrategicCatalogs;
    private StrategicFacilitySpec[] _mpActiveFacilities = Array.Empty<StrategicFacilitySpec>();
    private Vec3[] _mpFacilityOrigins = Array.Empty<Vec3>();
    private double[][] _mpFacilityCompGroundZ = Array.Empty<double[]>();
    private readonly Dictionary<uint, int> _mpFacilityIndexById = new();
    private StrategicComponentRenderItem[] _mpStratRenderScratch = new StrategicComponentRenderItem[512];
    private readonly StrategicPlumeAnchor[] _mpPlumeAnchorScratch =
        new StrategicPlumeAnchor[StrategicPlumeSimulation.MaxPlumes];
    private double _mpStratKitSyncAccumSec = 1.0;
    private double _mpStratPlumeWindE = 5.0;
    private double _mpStratPlumeWindN = 1.5;
    private bool _mpStratPlumesDirty;
    private MissionDate _mpStrategicMissionDate = new(1944, 6, 20);

    private void BuildClientStrategicTargets()
    {
        if (_headlessClient || _worldRoot is null)
        {
            return;
        }

        if (ReadOption("--mission-date") is { } rawDate && MissionDate.TryParse(rawDate, out MissionDate parsed))
        {
            _mpStrategicMissionDate = parsed;
        }
        else if (LaunchConfig.MissionDate is { } launchDate)
        {
            _mpStrategicMissionDate = launchDate;
        }

        _mpStrategicFacilityKit = new StrategicFacilityKit
        {
            Name = "MpStrategicFacilityKit",
            Globe = _renderOrigin.Globe,
            DestructionFx = _entityDestructionFx,
        };
        _worldRoot.AddChild(_mpStrategicFacilityKit);
        _mpStrategicFacilityKit.SetRenderOrigin(_renderOrigin);

        _mpStrategicPlumeRenderer = new StrategicPlumeRenderer
        {
            Name = "MpStrategicPlumeRenderer",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_mpStrategicPlumeRenderer);
        _mpStrategicPlumeRenderer.SetRenderOrigin(_renderOrigin);

        RefreshClientStrategicPlumeWind();

        _mpStrategicCatalogs = _mpOnlineLwCatalogs;
        if (_mpStrategicCatalogs is null
            && !LivingWorldCatalogs.TryLoadAll(out _mpStrategicCatalogs, out string? err))
        {
            GD.PushWarning($"[mp-strategic] catalog load skipped: {err}");
            return;
        }

        RebuildClientStrategicTargetsForDate(_mpStrategicMissionDate);
    }

    private void RebuildClientStrategicTargetsForDate(MissionDate date)
    {
        _mpStrategicMissionDate = date;
        if (_headlessClient || _mpStrategicCatalogs is null || _map is null)
        {
            return;
        }

        if (TheatreCatalog.IsGlobeNativeTheatre(_activeTheatreId) || _universalGlobe)
        {
            _mpActiveFacilities = Array.Empty<StrategicFacilitySpec>();
            _mpFacilityOrigins = Array.Empty<Vec3>();
            _mpFacilityCompGroundZ = Array.Empty<double[]>();
            _mpFacilityIndexById.Clear();
            _mpStratKitSyncAccumSec = 1.0;
            _mpStratPlumesDirty = true;
            return;
        }

        var active = new List<StrategicFacilitySpec>(32);
        _mpStrategicCatalogs.StrategicFacilities.GetActiveFacilities(date, active);
        active.RemoveAll(fac => !GlobeGeodesy.IsWithinProjection(fac.Latitude, fac.Longitude));
        _mpActiveFacilities = active.ToArray();
        _mpFacilityOrigins = new Vec3[_mpActiveFacilities.Length];
        _mpFacilityCompGroundZ = new double[_mpActiveFacilities.Length][];
        _mpFacilityIndexById.Clear();

        var nav = new GlobeNavigation(_map.Meta.Origin);
        int totalComponents = 0;
        for (int f = 0; f < _mpActiveFacilities.Length; f++)
        {
            StrategicFacilitySpec fac = _mpActiveFacilities[f];
            _mpFacilityIndexById[fac.Id] = f;
            Vec3 origin = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(fac.Latitude, fac.Longitude));
            origin = new Vec3(origin.X, origin.Y, _map.HeightAt(origin.X, origin.Y));
            _mpFacilityOrigins[f] = origin;

            var compZ = new double[fac.Components.Length];
            for (int c = 0; c < fac.Components.Length; c++)
            {
                StrategicComponentSpec comp = fac.Components[c];
                compZ[c] = _map.HeightAt(origin.X + comp.OffsetEastM, origin.Y + comp.OffsetNorthM);
            }
            _mpFacilityCompGroundZ[f] = compZ;
            totalComponents += fac.Components.Length;
        }

        if (_mpStratRenderScratch.Length < totalComponents)
        {
            _mpStratRenderScratch = new StrategicComponentRenderItem[Math.Max(totalComponents, 512)];
        }

        _mpStratKitSyncAccumSec = 1.0;
        _mpStratPlumesDirty = true;
    }

    private void ResetClientStrategicTargets()
    {
        _mpHazardStates.Clear();
        _mpLastHazardRev = 0;
        _mpStrategicPlumeRenderer?.ResetAll();
        _mpStratKitSyncAccumSec = 1.0;
        _mpStratPlumesDirty = false;
    }

    private void UpdateClientStrategicTargets(double delta)
    {
        if (_headlessClient)
        {
            return;
        }

        RefreshClientStrategicPlumeWind();

        if (_mpStratPlumesDirty && _mpStrategicPlumeRenderer is not null)
        {
            SyncClientStrategicPlumeAnchors();
            _mpStratPlumesDirty = false;
        }

        if (_mpStrategicPlumeRenderer is not null && _camera is not null)
        {
            _mpStrategicPlumeRenderer.StepAndRender(
                delta,
                _mpStrategicPlumeRenderer.Simulation,
                _camera.GlobalPosition,
                hasCameraPos: true);
        }

        _mpStratKitSyncAccumSec += Math.Clamp(delta, 0.0, 0.25);
        if (_mpStratKitSyncAccumSec >= 0.05)
        {
            _mpStratKitSyncAccumSec = 0.0;
            SyncClientStrategicFacilityKit();
        }
    }

    private void SyncClientStrategicFacilityKit()
    {
        if (_mpStrategicFacilityKit is null || _mpActiveFacilities.Length == 0)
        {
            return;
        }

        const double StrategicRenderBubbleSq = 45_000.0 * 45_000.0;
        double focusE = _renderOrigin.East;
        double focusN = _renderOrigin.North;
        int written = 0;
        for (int f = 0; f < _mpActiveFacilities.Length && written < _mpStratRenderScratch.Length; f++)
        {
            StrategicFacilitySpec fac = _mpActiveFacilities[f];
            Vec3 origin = _mpFacilityOrigins[f];
            double de = origin.X - focusE;
            double dn = origin.Y - focusN;
            if (de * de + dn * dn > StrategicRenderBubbleSq)
            {
                continue;
            }
            double[] compZ = _mpFacilityCompGroundZ[f];
            for (int c = 0; c < fac.Components.Length && written < _mpStratRenderScratch.Length; c++)
            {
                StrategicComponentSpec comp = fac.Components[c];
                StrategicComponentStage stage = StrategicComponentStage.Intact;
                if (_mpHazardStates.TryGetValue((fac.Id, (ushort)c), out StrategicComponentNetEntry net))
                {
                    stage = net.Stage;
                }

                _mpStratRenderScratch[written++] = new StrategicComponentRenderItem(
                    comp.ShapeKind,
                    stage,
                    origin.X + comp.OffsetEastM,
                    origin.Y + comp.OffsetNorthM,
                    compZ[c],
                    comp.RadiusM,
                    comp.HeightM);
            }
        }

        _mpStrategicFacilityKit.UpdateComponents(_mpStratRenderScratch.AsSpan(0, written));
    }

    private void OnClientStrategicStateUpdated()
    {
        _mpStratKitSyncAccumSec = 1.0;
        _mpStratPlumesDirty = true;
    }

    private void OnClientStrategicCascadeVisual(in StrategicCascadeNetEvent evt)
    {
        if (_headlessClient)
        {
            return;
        }

        Vec3 localPos = evt.Position;
        if (evt.IsEcef && _renderOrigin.Globe is { } globe
            && !globe.TryGridAt(GlobeGeodesy.FromEcef(evt.Position), out localPos))
        {
            return;
        }

        _mpStrategicFacilityKit?.NotifyStrategicCascade(
            evt.Kind, localPos.X, localPos.Y, localPos.Z, evt.EquivalentTntKg);

        if (_mpStrategicPlumeRenderer is not null)
        {
            RefreshClientStrategicPlumeWind();
            ulong key = StrategicPlumeSimulation.MakeFacilitySourceKey(evt.FacilityId, evt.ComponentIndex);
            double strength = evt.Kind switch
            {
                StrategicCascadeKind.BleveFireball => 1.4,
                StrategicCascadeKind.PrimarySympathetic => 1.35,
                StrategicCascadeKind.SecondaryCookOff => 0.9,
                _ => 0.5,
            };
            _mpStrategicPlumeRenderer.Simulation.NotifyFireSurge(
                key, _mpStratPlumeWindE, _mpStratPlumeWindN, strength);
            _mpStratPlumesDirty = true;
        }
    }

    private void OnClientOnlineTrafficMajorFire(
        in EntityEventMessage evt,
        double eastM,
        double northM,
        double altM,
        TrafficDomain domain,
        uint archetypeId)
    {
        if (_headlessClient || _mpStrategicPlumeRenderer is null)
        {
            return;
        }

        bool isRail = domain == TrafficDomain.Rail;
        bool isTankerShip = domain == TrafficDomain.Sea
            && (evt.Kind == EntityEventKind.HullBreak || evt.Kind == EntityEventKind.FireStart);
        bool isMajorRoad = domain == TrafficDomain.Road
            && evt.Kind is EntityEventKind.Kill or EntityEventKind.FireStart
            && archetypeId != 0u;
        if (!isRail && !isTankerShip && !isMajorRoad)
        {
            return;
        }

        if (isRail && evt.Kind is not (EntityEventKind.Kill or EntityEventKind.FireStart or EntityEventKind.Derail or EntityEventKind.BoilerBurst))
        {
            return;
        }

        RefreshClientStrategicPlumeWind();
        uint category = isRail ? MpPlumeCategoryTrain : (isTankerShip ? MpPlumeCategoryShip : MpPlumeCategoryRoad);
        ulong key = StrategicPlumeSimulation.MakeDynamicSourceKey(category, evt.ActorId);
        double heightM = isRail
            ? (evt.Kind == EntityEventKind.BoilerBurst ? 1150.0 : 1850.0)
            : (isTankerShip ? (evt.Param1 == 1 ? 2350.0 : 1450.0) : 680.0);
        double fireRadiusM = isRail ? 13.0 : (isTankerShip ? 15.0 : 6.5);
        double durationSec = isRail ? 480.0 : (isTankerShip ? 540.0 : 210.0);
        HazardPlumeKind kind = (isRail && evt.Kind == EntityEventKind.BoilerBurst)
            ? HazardPlumeKind.WhiteSteam
            : HazardPlumeKind.OilyBlack;

        _mpStrategicPlumeRenderer.Simulation.UpsertDynamicSource(
            key,
            kind,
            new Vec3(eastM, northM, altM),
            heightM,
            fireRadiusM,
            durationSec,
            intensity01: isMajorRoad ? 0.65 : 1.0,
            seed: unchecked((uint)(evt.ActorId ^ evt.Sequence ^ 0x4F1B_BCDAUL)),
            _mpStratPlumeWindE,
            _mpStratPlumeWindN);
    }

    private void UpdateClientShipBurningPlume(ulong actorId, in Vec3 pos, double intensity01, bool active)
    {
        if (_headlessClient || _mpStrategicPlumeRenderer is null)
        {
            return;
        }

        ulong key = StrategicPlumeSimulation.MakeDynamicSourceKey(MpPlumeCategoryShip, actorId);
        if (!_mpStrategicPlumeRenderer.Simulation.UpdateDynamicSourcePosition(key, in pos, intensity01, active) && active)
        {
            _mpStrategicPlumeRenderer.Simulation.UpsertDynamicSource(
                key,
                HazardPlumeKind.OilyBlack,
                pos,
                targetHeightM: 1750.0,
                fireRadiusM: 13.0,
                durationSec: 600.0,
                intensity01: Math.Clamp(intensity01, 0.35, 1.0),
                seed: unchecked((uint)(actorId ^ 0x517C_C1B7UL)),
                _mpStratPlumeWindE,
                _mpStratPlumeWindN);
        }
    }

    private void SyncClientStrategicPlumeAnchors()
    {
        if (_mpStrategicPlumeRenderer is null || _mpStrategicCatalogs is null)
        {
            return;
        }

        int count = 0;
        foreach (KeyValuePair<(uint FacilityId, ushort CompIndex), StrategicComponentNetEntry> kv in _mpHazardStates)
        {
            if (count >= _mpPlumeAnchorScratch.Length)
            {
                break;
            }

            StrategicComponentNetEntry e = kv.Value;
            bool burning = (e.Flags & HazardNetProtocol.CompFlagOnFire) != 0 || e.FireTimerSec > 0;
            if (!burning)
            {
                continue;
            }

            if (!_mpFacilityIndexById.TryGetValue(e.FacilityId, out int fIdx))
            {
                continue;
            }

            StrategicFacilitySpec fac = _mpActiveFacilities[fIdx];
            if (e.ComponentIndex >= fac.Components.Length)
            {
                continue;
            }

            StrategicComponentSpec comp = fac.Components[e.ComponentIndex];
            _mpStrategicCatalogs.Hazards.TryGetProfile(comp.ProfileId, out HazardPropertyProfile? profile);
            double fullDuration = profile is { PlumeDurationSec: > 0.0 } ? profile.PlumeDurationSec : 480.0;
            double remaining = e.FireTimerSec > 0 ? e.FireTimerSec : 90.0;
            double elapsed = Math.Max(0.0, fullDuration - remaining);
            double heightM = profile is { PlumeHeightM: > 0.0 } ? profile.PlumeHeightM : 1600.0;
            HazardPlumeKind kind = profile?.PlumeKind ?? HazardPlumeKind.OilyBlack;
            double fireRadiusM = Math.Clamp(comp.RadiusM * 1.15, 7.0, 28.0);
            double intensity = Math.Clamp(remaining / Math.Max(1.0, fullDuration * 0.25), 0.28, 1.0);

            Vec3 origin = _mpFacilityOrigins[fIdx];
            double gz = _mpFacilityCompGroundZ[fIdx][e.ComponentIndex];
            _mpPlumeAnchorScratch[count++] = new StrategicPlumeAnchor(
                e.FacilityId,
                e.ComponentIndex,
                kind,
                new Vec3(origin.X + comp.OffsetEastM, origin.Y + comp.OffsetNorthM, gz),
                heightM,
                remaining,
                intensity,
                unchecked(e.FacilityId * 31u + e.ComponentIndex * 17u),
                elapsed,
                fireRadiusM);
        }

        _mpStrategicPlumeRenderer.Simulation.SyncAnchors(
            _mpPlumeAnchorScratch.AsSpan(0, count),
            _mpStratPlumeWindE,
            _mpStratPlumeWindN);
    }

    private void RefreshClientStrategicPlumeWind()
    {
        if (_mpStrategicPlumeRenderer is null)
        {
            return;
        }

        double speedMs;
        double dirFromDeg;
        if (_weatherVisual?.LatestSample is { } wx)
        {
            speedMs = wx.WindSpeedMs;
            dirFromDeg = wx.WindDirectionDeg;
        }
        else if (_weatherPreset is not null)
        {
            speedMs = _weatherPreset.SurfaceWindSpeedMs;
            dirFromDeg = _weatherPreset.SurfaceWindDirectionDeg;
        }
        else
        {
            return;
        }

        double blowRad = (dirFromDeg + 180.0) * DeterministicMath.DegToRad;
        double clamped = DeterministicMath.Clamp(speedMs, 0.0, 40.0);
        _mpStratPlumeWindE = DeterministicMath.Sin(blowRad) * clamped;
        _mpStratPlumeWindN = DeterministicMath.Cos(blowRad) * clamped;
        _mpStrategicPlumeRenderer.SetWind(_mpStratPlumeWindE, _mpStratPlumeWindN);
    }
}
