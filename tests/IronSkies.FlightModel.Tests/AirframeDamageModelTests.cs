using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class AirframeDamageModelTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static AmmunitionCatalogue LoadAmmo() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    [Fact]
    public void ParentPartDetachment_CascadesToAllStructuralChildren()
    {
        var state = new AirframeDamageState(engineCount: 4);
        state.DetachPart(AirframePartId.WingInnerL);

        Assert.True(state.IsDetached(AirframePartId.WingInnerL));
        Assert.True(state.IsDetached(AirframePartId.WingOuterL));
        Assert.True(state.IsDetached(AirframePartId.AileronL));
        Assert.True(state.IsDetached(AirframePartId.FlapL));
        Assert.True(state.IsDetached(AirframePartId.GearMainL));
        Assert.True(state.IsDetached(AirframePartId.FuelTankWingL));
        Assert.False(state.IsDetached(AirframePartId.WingInnerR));
        Assert.False(state.IsDetached(AirframePartId.WingOuterR));

        state.DetachPart(AirframePartId.FuselageRear);
        Assert.True(state.IsDetached(AirframePartId.Fin));
        Assert.True(state.IsDetached(AirframePartId.Rudder));
        Assert.True(state.IsDetached(AirframePartId.TailplaneL));
        Assert.True(state.IsDetached(AirframePartId.ElevatorR));
        Assert.True(state.IsDestroyed);
    }

    [Fact]
    public void ObliqueArmorHit_RicochetsWithoutKillingProtectedPilot()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(spitfire);
        var state = new AirframeDamageState(1);
        var rng = new DeterministicRandom(77UL);

        // Shallow grazing shot across the cockpit top armor (~82 deg from normal).
        var weakRound = new Projectile
        {
            Position = new Vec3(0.0, 0.0, 0.0),
            Velocity = new Vec3(740.0, 0.0, 0.0),
            MuzzleSpeedMs = 745.0,
            Damage = 2.0,
            CaliberMm = 7.7,
            Kind = AmmunitionKind.Ball,
            PenetrationMmRha = 7.0,
        };

        DamagePartVolume cockpit = layout.Volumes.First(v => v.PartId == AirframePartId.Cockpit);
        Vec3 start = cockpit.CenterBody + new Vec3(-2.0, 0.0, -cockpit.HalfExtentsBody.Z - 0.08);
        Vec3 end = cockpit.CenterBody + new Vec3(2.0, 0.0, -cockpit.HalfExtentsBody.Z + 0.12);

        bool hit = BallisticHitResolver.ResolveProjectileHit(
            start, end, weakRound, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _);

        Assert.True(hit);
        Assert.Equal(PilotCondition.Ok, state.Pilot);
    }

    [Fact]
    public void SelfSealingTank_SealsSmallLeak_WhileHeTearKeepsLeaking()
    {
        var state = new AirframeDamageState(1);
        var rng = new DeterministicRandom(11UL);

        state.PunctureTank(0, holeAreaCm2: 2.0, selfSealing: true, incendiary: false, ref rng);
        double initialLeak = state.TotalFuelLeakKgPerSecond();
        Assert.True(initialLeak > 0.0);

        for (int i = 0; i < 240 * 40; i++)
        {
            state.TickSystems(Dt, extinguish: false);
        }
        Assert.Equal(0.0, state.TotalFuelLeakKgPerSecond(), 1e-6);

        // Large HE tear (> 6 cm^2) exceeds self-sealing limit.
        state.PunctureTank(0, holeAreaCm2: 12.0, selfSealing: true, incendiary: false, ref rng);
        for (int i = 0; i < 240 * 20; i++)
        {
            state.TickSystems(Dt, extinguish: false);
        }
        Assert.True(state.TotalFuelLeakKgPerSecond() > 0.5);
    }

    [Fact]
    public void PistonEngine_OverheatsAndSelfSeizesAfterCoolantAndOilDrain()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var engine = new EngineModel(spitfire.EngineUnits[0])
        {
            CoolantLevel = 0.05,
            OilLevel = 0.05,
        };

        AtmosphereSample atm = Isa.Sample(1000.0);
        for (int i = 0; i < 240 * 60; i++)
        {
            engine.Step(1.0, 1.0, 0.5, atm, Dt, 200.0);
            if (engine.SelfSeized)
            {
                break;
            }
        }

        Assert.True(engine.SelfSeized, $"Expected thermal seizure; coolant={engine.CoolantC:F1}C oil={engine.OilC:F1}C");
        Assert.True(engine.Seized);
    }

    [Theory]
    [InlineData("30mm-mk108-minengeschoss", 540.0, 24.0, 2, 10)]
    [InlineData("20mm-mg151-minengeschoss", 785.0, 10.0, 8, 30)]
    [InlineData("50-m8-api", 885.0, 4.0, 25, 85)]
    public void RoundsToKillCalibration_OnB17G_MatchesHistoricalBand(
        string ammoId, double muzzleMs, double scalarDmg, int minHits, int maxHits)
    {
        AmmunitionCatalogue catalogue = LoadAmmo();
        Assert.True(catalogue.TryGetAmmunition(ammoId, out AmmunitionDefinition ammo));
        AircraftDefinition b17 = Load("b17g");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(b17);
        var state = new AirframeDamageState(4);
        var rng = new DeterministicRandom(99UL);

        // Aim at port wing root / inner wing spar area.
        DamagePartVolume targetVol = layout.Volumes.First(v => v.PartId == AirframePartId.WingInnerL);
        int hits = 0;
        for (int shot = 0; shot < 150 && !state.IsDestroyed && !state.IsDetached(AirframePartId.WingInnerL); shot++)
        {
            var proj = new Projectile
            {
                Position = targetVol.CenterBody,
                Velocity = new Vec3(-muzzleMs, 0.0, 0.0),
                MuzzleSpeedMs = muzzleMs,
                Damage = scalarDmg * ammo.DamageScale,
                CaliberMm = ammo.CaliberMm,
                Kind = ammo.Kind,
                PenetrationMmRha = ammo.PenetrationMmRha,
                ExplosiveMassKg = ammo.ExplosiveMassKg,
                BlastRadiusM = ammo.BlastRadiusM,
                Incendiary = ammo.Incendiary,
            };

            Vec3 segA = targetVol.CenterBody + new Vec3(4.0, (shot % 3 - 1) * 0.15, 0.0);
            Vec3 segB = targetVol.CenterBody + new Vec3(-4.0, (shot % 3 - 1) * 0.15, 0.0);
            if (BallisticHitResolver.ResolveProjectileHit(
                segA, segB, proj, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _))
            {
                hits++;
            }
        }

        Assert.True(state.IsDestroyed || state.IsDetached(AirframePartId.WingInnerL),
            $"{ammoId}: wing root did not fail after {hits} hits");
        Assert.InRange(hits, minHits, maxHits);
    }

    [Fact]
    public void BallisticHitResolver_MissesEmptyAirInsideBoundingSphere()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(spitfire);
        var state = new AirframeDamageState(1);
        var rng = new DeterministicRandom(5UL);

        var proj = new Projectile
        {
            Position = new Vec3(0.0, 0.0, -3.5),
            Velocity = new Vec3(860.0, 0.0, 0.0),
            MuzzleSpeedMs = 860.0,
            Damage = 10.0,
            PenetrationMmRha = 15.0,
        };

        // 3.5 m above the spine is inside the old 6 m sphere, but misses all airframe OBBs.
        bool hit = BallisticHitResolver.ResolveProjectileHit(
            new Vec3(-5.0, 0.0, -3.5),
            new Vec3(5.0, 0.0, -3.5),
            proj, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _);

        Assert.False(hit);
        Assert.True(state.IsIntact);
    }

    [Fact]
    public void BallisticHitResolver_AndTickSystems_AllocateZeroBytes()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(spitfire);
        var state = new AirframeDamageState(1);
        var rng = new DeterministicRandom(33UL);
        var proj = new Projectile
        {
            Velocity = new Vec3(850.0, 0.0, 0.0),
            MuzzleSpeedMs = 850.0,
            Damage = 4.0,
            Kind = AmmunitionKind.ArmorPiercingIncendiary,
            PenetrationMmRha = 18.0,
            Incendiary = true,
        };

        for (int i = 0; i < 100; i++)
        {
            BallisticHitResolver.ResolveProjectileHit(
                new Vec3(-4.0, 0.0, 0.0), new Vec3(4.0, 0.0, 0.0),
                proj, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _);
            state.TickSystems(Dt, false);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => state.Reset(),
            body: () =>
            {
                for (int i = 0; i < 500; i++)
                {
                    BallisticHitResolver.ResolveProjectileHit(
                        new Vec3(-4.0, 1.5, 0.0), new Vec3(4.0, 1.5, 0.0),
                        proj, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _);
                    state.TickSystems(Dt, false);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
