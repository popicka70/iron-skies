using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const uint PlumeCategoryShip = 3u;
    private TorpedoWakeVisual? _torpedoWakeVisual;
    private MaritimeStoreTargetAdapter? _maritimeStoreAdapter;

    private sealed class MaritimeStoreTargetAdapter(
        List<MaritimeVesselSim> vessels,
        Func<INavigableWaterQuery?> waterProvider) : IMaritimeStoreTargetQuery
    {
        public bool TryIntersectVesselSegment(
            in Vec3 enuP0,
            in Vec3 enuP1,
            out uint vesselId,
            out MaritimeSegmentHit hit)
        {
            vesselId = 0u;
            hit = default;
            double bestT = 2.0;
            bool found = false;

            for (int i = 0; i < vessels.Count; i++)
            {
                MaritimeVesselSim v = vessels[i];
                if (v.State == SubmarineState.Sunk)
                {
                    continue;
                }

                if (MaritimeHitGeometry.TryIntersectSegment(v, enuP0, enuP1, out MaritimeSegmentHit cand)
                    && cand.T < bestT)
                {
                    bestT = cand.T;
                    vesselId = v.Id;
                    hit = cand;
                    found = true;
                }
            }

            return found;
        }

        public bool TrySampleWaterDepth(
            double eastM,
            double northM,
            out double surfaceElevM,
            out double waterDepthM,
            out bool isWater)
        {
            INavigableWaterQuery? wq = waterProvider();
            if (wq is null)
            {
                surfaceElevM = 0.0;
                waterDepthM = 0.0;
                isWater = false;
                return false;
            }

            wq.SampleWater(eastM, northM, out WaterSample sample);
            surfaceElevM = sample.SurfaceElevationM;
            waterDepthM = sample.WaterDepthM;
            isWater = sample.IsWater;
            return true;
        }
    }

    private void EnsureMaritimeStoreTargetAdapter()
    {
        if (_sim is null)
        {
            return;
        }

        _maritimeStoreAdapter ??= new MaritimeStoreTargetAdapter(_vessels, () => _navWaterQuery);
        if (!ReferenceEquals(_sim.Stores.MaritimeTargetQuery, _maritimeStoreAdapter))
        {
            _sim.Stores.MaritimeTargetQuery = _maritimeStoreAdapter;
        }
    }

    private void BuildTorpedoWakeVisual()
    {
        if (_torpedoWakeVisual is not null)
        {
            return;
        }

        _torpedoWakeVisual = new TorpedoWakeVisual
        {
            Name = "TorpedoWakeVisual",
            Globe = _renderOrigin.Globe,
        };
        AddChild(_torpedoWakeVisual);
        _torpedoWakeVisual.Initialize(_renderOrigin);
    }

    private void SyncTorpedoWakesPerFrame(double delta)
    {
        if (_torpedoWakeVisual is null)
        {
            return;
        }

        _torpedoWakeVisual.SyncFromStoreSystem(_sim?.Stores, delta);
    }

    private void IncludeMaritimeVesselBounds(
        ref double minX, ref double maxX, ref double minY, ref double maxY, ref double maxZ, ref bool any)
    {
        for (int i = 0; i < _vessels.Count; i++)
        {
            MaritimeVesselSim v = _vessels[i];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            double halfSpan = 0.5 * v.Spec.LengthM + 10.0;
            double topZ = v.ElevationM + v.Spec.FreeboardM + v.Spec.BeamM * 0.75 + 10.0;
            if (v.EastM - halfSpan < minX) minX = v.EastM - halfSpan;
            if (v.EastM + halfSpan > maxX) maxX = v.EastM + halfSpan;
            if (v.NorthM - halfSpan < minY) minY = v.NorthM - halfSpan;
            if (v.NorthM + halfSpan > maxY) maxY = v.NorthM + halfSpan;
            if (topZ > maxZ) maxZ = topZ;
            any = true;
        }
    }

    private int ForwardWeaponSegmentToMaritimeVessels(
        Vec3 segStartEnu,
        Vec3 segEndEnu,
        double caliberMm,
        double penetrationMmRha,
        double kineticDamage,
        double explosiveMassKg,
        bool incendiary)
    {
        if (_vessels.Count == 0)
        {
            return 0;
        }

        int hits = 0;
        VesselWeaponKind weaponKind = caliberMm >= 30.0
            ? VesselWeaponKind.HeavyCannon
            : (caliberMm >= 18.0 ? VesselWeaponKind.Cannon20mm : VesselWeaponKind.MachineGun);

        for (int i = 0; i < _vessels.Count; i++)
        {
            MaritimeVesselSim vessel = _vessels[i];
            if (vessel.State == SubmarineState.Sunk)
            {
                continue;
            }

            if (!MaritimeHitGeometry.TryIntersectSegment(vessel, segStartEnu, segEndEnu, out MaritimeSegmentHit hit))
            {
                continue;
            }

            var projHit = new MaritimeProjectileHit(
                hit.Zone,
                weaponKind,
                penetrationMmRha,
                kineticDamage,
                explosiveMassKg,
                explosiveMassKg > 0.0 ? 2.5 : 0.0,
                IsIncendiary: incendiary,
                IsWaterline: hit.IsWaterline,
                SideSign: hit.SideSign,
                TargetModule: hit.Module,
                DeckMountIndex: hit.DeckMountIndex,
                ImpactObliquityDeg: hit.ImpactObliquityDeg,
                IsBelowWaterline: hit.LocalUpM <= 0.0);

            MaritimeHitResult res = vessel.ApplyDetailedProjectileHit(in projHit);
            if (res.Applied)
            {
                hits++;
                SyncMaritimeDamageToDirector(vessel);
            }
        }

        return hits;
    }

    private void ApplyBlastToMaritimeVessels(StoreSystem? stores, int detIndex, in DetonationEvent det, Vec3 localPos)
    {
        if (_vessels.Count == 0)
        {
            return;
        }

        uint skipVesselId = 0u;
        if (stores is not null && stores.TryGetDetonationDirectVesselHit(detIndex, out uint directVid, out MaritimeSegmentHit directHit))
        {
            skipVesselId = directVid;
            int slot = FindPromotedMaritimeSlotById(directVid);
            if (slot >= 0)
            {
                MaritimeVesselSim directVessel = _vessels[slot];
                VesselWeaponKind kind = det.Warhead == WarheadClass.Torpedo
                    ? VesselWeaponKind.Torpedo
                    : (det.Warhead == WarheadClass.RocketHe ? VesselWeaponKind.Rocket : VesselWeaponKind.DirectBomb);
                double penMm = MaritimeHitGeometry.EstimateBombArmorPenetrationMm(
                    det.ExplosiveKg, det.ExplosiveKg * 2.2, det.ImpactVelocity.Length, det.Warhead);
                bool incendiary = det.Warhead is WarheadClass.IncendiaryOil or WarheadClass.IncendiaryThermite;
                var dHit = new MaritimeProjectileHit(
                    directHit.Zone,
                    kind,
                    penMm,
                    det.ExplosiveKg * 8.0,
                    det.ExplosiveKg,
                    det.Radius,
                    IsIncendiary: incendiary,
                    IsWaterline: directHit.IsWaterline,
                    SideSign: directHit.SideSign,
                    TargetModule: directHit.Module,
                    DeckMountIndex: directHit.DeckMountIndex,
                    ImpactObliquityDeg: directHit.ImpactObliquityDeg,
                    Warhead: det.Warhead,
                    Filler: det.Filler,
                    IsBelowWaterline: det.Warhead == WarheadClass.Torpedo || det.Medium == ImpactMediumKind.Water);
                directVessel.ApplyDetailedProjectileHit(in dHit);
                SyncMaritimeDamageToDirector(directVessel);
            }
        }

        double blastReach = det.Medium == ImpactMediumKind.Water ? det.Radius * MaritimeDamageModel.MiningShockRadiusMultiplier : det.Radius;
        for (int v = 0; v < _vessels.Count; v++)
        {
            MaritimeVesselSim vessel = _vessels[v];
            if (vessel.Id == skipVesselId || vessel.State == SubmarineState.Sunk)
            {
                continue;
            }

            if (!MaritimeHitGeometry.TryEvaluateBlastOnVessel(vessel, localPos, blastReach, out MaritimeBlastHit blast))
            {
                continue;
            }

            if (blast.IsBelowWaterline || det.Medium == ImpactMediumKind.Water)
            {
                var shock = new MaritimeBlastShock(
                    localPos, det.ExplosiveKg, det.Radius, det.Filler, ImpactMediumKind.Water);
                if (vessel.ApplyUnderwaterShock(in shock))
                {
                    SyncMaritimeDamageToDirector(vessel);
                }
            }
            else
            {
                double falloff = DeterministicMath.Clamp(1.0 - blast.ClosestDistanceM / DeterministicMath.Max(1.0, det.Radius), 0.15, 1.0);
                double penMm = MaritimeHitGeometry.EstimateBombArmorPenetrationMm(
                    det.ExplosiveKg, det.ExplosiveKg * 2.2, det.ImpactVelocity.Length, det.Warhead);
                var hit = new MaritimeProjectileHit(
                    blast.Zone,
                    det.Warhead == WarheadClass.RocketHe ? VesselWeaponKind.Rocket : VesselWeaponKind.DirectBomb,
                    penMm,
                    det.ExplosiveKg * 8.0 * falloff,
                    det.ExplosiveKg * falloff,
                    det.Radius,
                    IsIncendiary: det.Warhead is WarheadClass.IncendiaryOil or WarheadClass.IncendiaryThermite,
                    IsWaterline: false,
                    SideSign: blast.SideSign,
                    TargetModule: blast.Module,
                    DeckMountIndex: blast.DeckMountIndex,
                    Warhead: det.Warhead,
                    Filler: det.Filler);
                vessel.ApplyDetailedProjectileHit(in hit);
                SyncMaritimeDamageToDirector(vessel);
            }
        }
    }

    private void SyncMaritimeDamageToDirector(MaritimeVesselSim vessel)
    {
        if (_trafficDirector is null)
        {
            return;
        }

        if (vessel.State == SubmarineState.Sunk)
        {
            _trafficDirector.MarkActorDead(vessel.Id, (uint)_tick);
            return;
        }

        int dIdx = _trafficDirector.GetActorIndexById(vessel.Id);
        if (dIdx >= 0)
        {
            ushort dmgSummary = (ushort)System.Math.Clamp(
                (int)((vessel.Damage.TotalFlood01 * 0.6 + vessel.Damage.FireIntensity01 * 0.4) * 65535.0),
                0,
                65535);
            _trafficDirector.TrySyncActorDamage(dIdx, aliveMask: 1, dmgSummary, inCombat: true, (uint)_tick);
        }
    }

    private void DrainMaritimeHazardsAndSyncBurningPlumes()
    {
        if (_vessels.Count == 0)
        {
            return;
        }

        for (int i = 0; i < _vessels.Count; i++)
        {
            MaritimeVesselSim vessel = _vessels[i];
            ulong plumeKey = StrategicPlumeSimulation.MakeDynamicSourceKey(PlumeCategoryShip, vessel.Id);

            while (vessel.Damage.TryDequeueHazardEvent(out MaritimeHazardEvent evt))
            {
                bool isBleve = evt.Kind == MaritimeHazardEventKind.TankerBleve;
                bool isMag = evt.Kind == MaritimeHazardEventKind.MagazineDetonation;
                if (evt.IsCatastrophic)
                {
                    _detonationFx?.EnqueueEvent(new DetonationEvent(
                        evt.Position,
                        isBleve ? 48.0 : 38.0,
                        DeterministicMath.Max(evt.EquivalentTntKg, isBleve ? 1800.0 : 900.0),
                        isBleve ? WarheadClass.IncendiaryOil : WarheadClass.HighCapacity,
                        isBleve ? ExplosiveFillerKind.HydrocarbonFuel : ExplosiveFillerKind.Tnt,
                        ImpactMediumKind.Water,
                        FuelMassKg: evt.FuelMassKg,
                        EventKind: isBleve ? DetonationEventKind.FuelDeflagration : DetonationEventKind.Explosive),
                        isEcef: false);

                    if (_strategicPlumeRenderer is not null && (isBleve || isMag))
                    {
                        _strategicPlumeRenderer.Simulation.UpsertDynamicSource(
                            plumeKey,
                            HazardPlumeKind.OilyBlack,
                            new Vec3(vessel.EastM, vessel.NorthM, vessel.WaterSurfaceM + 2.0),
                            isBleve ? 2400.0 : 1900.0,
                            isBleve ? 22.0 : 16.0,
                            isBleve ? 900.0 : 600.0,
                            intensity01: 1.0,
                            seed: unchecked(vessel.Id ^ 0x517C_C1B7u),
                            _stratPlumeWindE,
                            _stratPlumeWindN);
                    }
                }
            }

            if (_strategicPlumeRenderer is null)
            {
                continue;
            }

            Vec3 shipPlumePos = new(vessel.EastM, vessel.NorthM, vessel.WaterSurfaceM + System.Math.Max(1.0, vessel.Spec.FreeboardM * 0.5));
            if (vessel.Damage.IsMajorBurningTarget && vessel.State != SubmarineState.Sunk)
            {
                double intensity = DeterministicMath.Clamp(
                    System.Math.Max(vessel.Damage.FireIntensity01, vessel.Damage.OilSlickIgnited ? 0.72 : 0.45),
                    0.35,
                    1.0);
                if (!_strategicPlumeRenderer.Simulation.UpdateDynamicSourcePosition(plumeKey, in shipPlumePos, intensity, active: true))
                {
                    bool isTanker = vessel.Spec.CargoHazardClass is VesselCargoHazardClass.FuelTanker or VesselCargoHazardClass.Fuel;
                    double heightM = isTanker ? 2200.0 : (vessel.Spec.LengthM >= 120.0 ? 1750.0 : 1150.0);
                    double fireRadiusM = DeterministicMath.Clamp(vessel.Spec.BeamM * 0.65, 6.5, 22.0);
                    _strategicPlumeRenderer.Simulation.UpsertDynamicSource(
                        plumeKey,
                        HazardPlumeKind.OilyBlack,
                        shipPlumePos,
                        heightM,
                        fireRadiusM,
                        durationSec: 600.0,
                        intensity01: intensity,
                        seed: unchecked(vessel.Id ^ 0xB0A7_F1FEu),
                        _stratPlumeWindE,
                        _stratPlumeWindN);
                }
            }
            else if (vessel.State == SubmarineState.Sunk)
            {
                _strategicPlumeRenderer.Simulation.UpdateDynamicSourcePosition(plumeKey, in shipPlumePos, 0.0, active: false);
            }
        }
    }

    private static VesselFaction MapTrafficFactionToVessel(TrafficFaction f) => f switch
    {
        TrafficFaction.Axis => VesselFaction.Axis,
        TrafficFaction.Allies or TrafficFaction.Soviet => VesselFaction.Allied,
        _ => VesselFaction.Neutral,
    };
}
