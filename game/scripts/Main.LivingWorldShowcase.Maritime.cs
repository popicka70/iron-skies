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
    private Vec3 _navalTorpStartA;
    private Vec3 _navalTorpStartB;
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
            (951u, "freighter", 0.0, 0.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (952u, "oil-tanker", -560.0, 480.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (953u, "freighter", 580.0, 480.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (954u, "destroyer", -540.0, -520.0, DeterministicMath.HalfPi, VesselFaction.Axis),
            (955u, "vorpostenboot", 580.0, -480.0, DeterministicMath.HalfPi, VesselFaction.Axis),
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

        // Fixed water-space torpedo launch points so bubble wakes run dead-straight across the Channel.
        if (_vessels.Count > 0)
        {
            _navalTorpStartA = new Vec3(_vessels[0].EastM + 18.0, _vessels[0].NorthM - 380.0, 0.25);
            _vessels[0].ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                VesselHitZone.Bow, VesselWeaponKind.Rocket, 45.0, 55.0, 18.0, 10.0,
                IsIncendiary: true, TargetModule: VesselVitalModule.FuelBunker, SideSign: 1.0));
        }
        if (_vessels.Count > 1)
        {
            _navalTorpStartB = new Vec3(_vessels[1].EastM + 45.0, _vessels[1].NorthM - 380.0, 0.25);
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
        var cruise = new MaritimeControlInput(Throttle: 0.65, Rudder: 0.0);
        for (int i = 0; i < _vessels.Count; i++)
        {
            _vessels[i].Step(in cruise, deepWater, _weatherPreset, dt);
        }

        MaritimeVesselSim leadShip = _vessels[0];
        MaritimeVesselSim tanker = _vessels.Count > 1 ? _vessels[1] : leadShip;

        // Drive two straight foaming torpedo bubble wakes from fixed water launch points.
        _navalTorpShowcaseProgressM = System.Math.Min(370.0, _navalTorpShowcaseProgressM + 52.0 * dt);
        Vec3 torpHeadA = new(_navalTorpStartA.X, _navalTorpStartA.Y + _navalTorpShowcaseProgressM, 0.25);
        _torpedoWakeVisual?.UpsertWake(901, in torpHeadA, 0.0);

        Vec3 torpHeadB = new(_navalTorpStartB.X, _navalTorpStartB.Y + System.Math.Min(370.0, _navalTorpShowcaseProgressM * 0.85), 0.25);
        _torpedoWakeVisual?.UpsertWake(902, in torpHeadB, 0.0);

        if (!_navalTankerHitTriggered && _lwShowcaseElapsedSec >= 3.2)
        {
            _navalTankerHitTriggered = true;
            // Waterline torpedo plume + fire/list while keeping the burning lead ship clearly visible above waves.
            leadShip.ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                VesselHitZone.Bow, VesselWeaponKind.Rocket, 55.0, 90.0, 28.0, 14.0,
                IsIncendiary: true, IsWaterline: true, SideSign: -1.0));
            _detonationFx?.EnqueueEvent(new DetonationEvent(
                new Vec3(leadShip.EastM + 10.0, leadShip.NorthM - 12.0, 0.5),
                32.0, 272.0, WarheadClass.Torpedo, ExplosiveFillerKind.Aluminized, ImpactMediumKind.Water), isEcef: false);
        }

        if (!_navalTorpImpactTriggered && _lwShowcaseElapsedSec >= 6.5 && _vessels.Count > 1)
        {
            _navalTorpImpactTriggered = true;
            tanker.ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                VesselHitZone.Bow, VesselWeaponKind.Torpedo, 250.0, 280.0, 200.0, 24.0,
                IsWaterline: true, SideSign: -1.0, Filler: ExplosiveFillerKind.Aluminized, IsBelowWaterline: true));
            _detonationFx?.EnqueueEvent(new DetonationEvent(
                new Vec3(tanker.EastM + 30.0, tanker.NorthM - 8.0, 0.5),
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
        fov = 50.0f;
        if (_vessels.Count == 0)
        {
            desiredPos = Vector3.Zero;
            desiredLook = Vector3.Zero;
            return false;
        }

        MaritimeVesselSim leadShip = _vessels[0];
        Vector3 leadShipPos = SimBridge.ToGodot(new Vec3(leadShip.EastM, leadShip.NorthM, leadShip.WaterSurfaceM + 10.0), _renderOrigin);
        double sweep = System.Math.Clamp(t / 14.0, 0.0, 1.0);
        double camE = leadShip.EastM - 210.0 + sweep * 120.0;
        double camN = leadShip.NorthM - 470.0 + sweep * 80.0;
        double camZ = 105.0 + sweep * 30.0;
        desiredPos = SimBridge.ToGodot(new Vec3(camE, camN, camZ), _renderOrigin);
        desiredLook = leadShipPos + Vector3.Up * 14.0f;
        return true;
    }
}
