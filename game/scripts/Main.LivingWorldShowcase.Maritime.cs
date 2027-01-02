using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private double _navalTorpShowcaseProgressM;
    private bool _navalTorpImpactTriggered;
    private bool _navalTankerHitTriggered;

    private void StageShowcaseNavalTorpedoStrike(LivingWorldCatalogs catalogs, double cx, double cy)
    {
        _navWaterQuery = new NavigableWaterQuery(_heightmap, _waterMask);
        _vessels.Clear();
        _navalTorpShowcaseProgressM = 0.0;
        _navalTorpImpactTriggered = false;
        _navalTankerHitTriggered = false;
        BuildTorpedoWakeVisual();
        _torpedoWakeVisual?.Clear();

        // Spaced WW2 convoy: tankers/freighters >= 550 m apart, escorts wide on flanks.
        var placements = new (uint Id, string Archetype, double OffE, double OffN, double HeadingRad, VesselFaction Faction)[]
        {
            (951u, "oil-tanker", 0.0, 0.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (952u, "freighter", -620.0, 520.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (953u, "freighter", 640.0, 520.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (954u, "destroyer", -580.0, -560.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (955u, "vorpostenboot", 620.0, -520.0, DeterministicMath.HalfPi, VesselFaction.Axis),
        };

        var deepWater = new DeepChannelShowcaseWater(surfaceM: 0.0);
        var cruise = new MaritimeControlInput(Throttle: 0.72, Rudder: 0.0);
        foreach (var p in placements)
        {
            if (!catalogs.Vessels.TryGetById(p.Archetype, out MaritimeVesselSpec spec))
            {
                continue;
            }

            var v = new MaritimeVesselSim(p.Id, spec, cx + p.OffE, cy + p.OffN, p.HeadingRad)
            {
                RuntimeFaction = p.Faction,
            };
            for (int k = 0; k < 20; k++)
            {
                v.Step(in cruise, deepWater, _weatherPreset, 0.5);
            }
            _vessels.Add(v);
        }

        // Ignite a dramatic tanker fuel-bunker fire at staging so the 60 km Major Burning Target plume develops.
        if (_vessels.Count > 0)
        {
            _vessels[0].ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.Rocket, 50.0, 75.0, 22.0, 10.0,
                IsIncendiary: true, TargetModule: VesselVitalModule.FuelBunker, SideSign: 1.0));
        }

        DrainMaritimeHazardsAndSyncBurningPlumes();
        GD.Print($"[living-world-showcase] staged 'naval-torpedo-strike' {_vessels.Count} spaced vessels at E={cx:F0} N={cy:F0}");
    }

    private void StepShowcaseNavalTorpedoStrike(double dt)
    {
        if (_vessels.Count == 0)
        {
            return;
        }

        var deepWater = new DeepChannelShowcaseWater(surfaceM: 0.0);
        var cruise = new MaritimeControlInput(Throttle: 0.70, Rudder: 0.0);
        for (int i = 0; i < _vessels.Count; i++)
        {
            _vessels[i].Step(in cruise, deepWater, _weatherPreset, dt);
        }

        MaritimeVesselSim tanker = _vessels[0];
        MaritimeVesselSim freighter = _vessels.Count > 1 ? _vessels[1] : tanker;

        // Drive two visible foaming torpedo bubble wakes converging on the tanker and freighter.
        _navalTorpShowcaseProgressM = System.Math.Min(420.0, _navalTorpShowcaseProgressM + 48.0 * dt);
        Vec3 torpStartA = new(tanker.EastM + 40.0, tanker.NorthM - 420.0, 0.25);
        Vec3 torpHeadA = new(tanker.EastM + 40.0, tanker.NorthM - 420.0 + _navalTorpShowcaseProgressM, 0.25);
        _torpedoWakeVisual?.UpsertWake(901, in torpHeadA, 0.0);

        Vec3 torpHeadB = new(freighter.EastM + 10.0, freighter.NorthM - 420.0 + System.Math.Min(380.0, _navalTorpShowcaseProgressM * 0.9), 0.25);
        _torpedoWakeVisual?.UpsertWake(902, in torpHeadB, 0.0);
        _ = torpStartA;

        if (!_navalTankerHitTriggered && _lwShowcaseElapsedSec >= 2.2)
        {
            _navalTankerHitTriggered = true;
            tanker.ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.Torpedo, 250.0, 320.0, 272.0, 27.0,
                IsIncendiary: true, IsWaterline: true, SideSign: -1.0,
                Filler: ExplosiveFillerKind.Aluminized, IsBelowWaterline: true));
            _detonationFx?.EnqueueEvent(new DetonationEvent(
                new Vec3(tanker.EastM, tanker.NorthM - 10.0, 0.5),
                32.0, 272.0, WarheadClass.Torpedo, ExplosiveFillerKind.Aluminized, ImpactMediumKind.Water), isEcef: false);
        }

        if (!_navalTorpImpactTriggered && _lwShowcaseElapsedSec >= 5.2 && _vessels.Count > 1)
        {
            _navalTorpImpactTriggered = true;
            freighter.ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                VesselHitZone.Bow, VesselWeaponKind.Torpedo, 250.0, 280.0, 200.0, 24.0,
                IsWaterline: true, SideSign: -1.0, Filler: ExplosiveFillerKind.Aluminized, IsBelowWaterline: true));
            _detonationFx?.EnqueueEvent(new DetonationEvent(
                new Vec3(freighter.EastM + 40.0, freighter.NorthM - 8.0, 0.5),
                26.0, 200.0, WarheadClass.Torpedo, ExplosiveFillerKind.Aluminized, ImpactMediumKind.Water), isEcef: false);
        }

        DrainMaritimeHazardsAndSyncBurningPlumes();
    }

    private bool TryComputeNavalTorpedoShowcaseCamera(
        double t,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        lookUp = Vector3.Up;
        fov = 52.0f;
        if (_vessels.Count == 0)
        {
            desiredPos = Vector3.Zero;
            desiredLook = Vector3.Zero;
            return false;
        }

        MaritimeVesselSim tanker = _vessels[0];
        Vector3 tankerPos = SimBridge.ToGodot(new Vec3(tanker.EastM, tanker.NorthM, tanker.WaterSurfaceM + 10.0), _renderOrigin);
        double sweep = System.Math.Clamp(t / 14.0, 0.0, 1.0);
        double camE = tanker.EastM - 280.0 + sweep * 140.0;
        double camN = tanker.NorthM - 620.0 + sweep * 120.0;
        double camZ = 145.0 + sweep * 45.0;
        desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, camZ), _renderOrigin);
        desiredLook = tankerPos + Vector3.Up * 18.0f;
        return true;
    }
}
