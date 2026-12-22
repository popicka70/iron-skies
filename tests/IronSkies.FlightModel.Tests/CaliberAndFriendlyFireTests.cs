using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class CaliberAndFriendlyFireTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static AmmunitionCatalogue LoadCatalogue() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    private static Projectile MakeRound(AmmunitionDefinition ammo, double muzzleMs, double baseDamage) => new()
    {
        Velocity = new Vec3(-muzzleMs, 0.0, 0.0),
        MuzzleSpeedMs = muzzleMs,
        Damage = baseDamage * ammo.DamageScale,
        CaliberMm = ammo.CaliberMm,
        Kind = ammo.Kind,
        PenetrationMmRha = ammo.PenetrationMmRha,
        ExplosiveMassKg = ammo.ExplosiveMassKg,
        BlastRadiusM = ammo.BlastRadiusM,
        Incendiary = ammo.Incendiary,
    };

    private static int HitsToDetachPart(
        string aircraftId,
        AirframePartId partId,
        AmmunitionDefinition ammo,
        double muzzleMs,
        double baseDamage,
        int maxShots = 600,
        bool fromRear = false)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);
        var state = new AirframeDamageState(def.EngineCount);
        var rng = new DeterministicRandom(99UL);
        DamagePartVolume vol = layout.Volumes.First(v => v.PartId == partId);

        int hits = 0;
        double dir = fromRear ? -1.0 : 1.0;
        for (int shot = 0; shot < maxShots && !state.IsDestroyed && !state.IsDetached(partId); shot++)
        {
            Projectile proj = MakeRound(ammo, muzzleMs, baseDamage);
            if (fromRear)
            {
                proj.Velocity = new Vec3(muzzleMs, 0.0, 0.0);
            }
            Vec3 segA = vol.CenterBody + new Vec3(6.0 * dir, 0.0, 0.0);
            Vec3 segB = vol.CenterBody + new Vec3(-6.0 * dir, 0.0, 0.0);
            if (BallisticHitResolver.ResolveProjectileHit(
                segA, segB, proj, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _))
            {
                hits++;
            }
        }

        Assert.True(state.IsDestroyed || state.IsDetached(partId),
            $"{ammo.Id} failed to detach {partId} on {aircraftId} within {maxShots} hits");
        return hits;
    }

    private static double SingleHitLoss(
        string aircraftId,
        AirframePartId partId,
        AmmunitionDefinition ammo,
        double muzzleMs,
        double baseDamage)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);
        var state = new AirframeDamageState(def.EngineCount);
        var rng = new DeterministicRandom(17UL);
        DamagePartVolume vol = layout.Volumes.First(v => v.PartId == partId);
        Projectile proj = MakeRound(ammo, muzzleMs, baseDamage);

        bool hit = BallisticHitResolver.ResolveProjectileHit(
            vol.CenterBody + new Vec3(6.0, 0.0, 0.0),
            vol.CenterBody + new Vec3(-6.0, 0.0, 0.0),
            proj, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _);

        Assert.True(hit);
        return 1.0 - state.GetIntegrity(partId);
    }

    [Fact]
    public void FleetData_EveryArmedWeaponAndGunnerMount_HasValidBeltId()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        int armedWeapons = 0;
        int gunnerMounts = 0;

        foreach (string dir in Directory.GetDirectories(aircraftRoot).OrderBy(d => d, StringComparer.Ordinal))
        {
            if (!File.Exists(Path.Combine(dir, "aircraft.json")))
            {
                continue;
            }

            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            foreach (WeaponDefinition w in def.Weapons)
            {
                armedWeapons++;
                Assert.False(string.IsNullOrWhiteSpace(w.BeltId), $"{def.Id}/{w.Name} missing beltId");
                Assert.True(catalogue.TryGetBelt(w.BeltId!, out BeltDefinition belt),
                    $"{def.Id}/{w.Name} unknown beltId '{w.BeltId}'");
                Assert.NotEmpty(belt.Rounds);
            }

            GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(dir);
            foreach (GunMountDefinition m in mounts)
            {
                gunnerMounts++;
                Assert.False(string.IsNullOrWhiteSpace(m.Gun.BeltId), $"{def.Id}/gunners/{m.Name} missing beltId");
                Assert.True(catalogue.TryGetBelt(m.Gun.BeltId!, out BeltDefinition belt),
                    $"{def.Id}/gunners/{m.Name} unknown beltId '{m.Gun.BeltId}'");
                Assert.NotEmpty(belt.Rounds);
            }
        }

        Assert.True(armedWeapons > 100);
        Assert.True(gunnerMounts >= 45);
    }

    [Fact]
    public void CaliberScaling_SingleHitDamageAndHitsToKill_MatchHistoricalHierarchy()
    {
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("762-shkas-ball", out AmmunitionDefinition r762));
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r77));
        Assert.True(cat.TryGetAmmunition("50-m8-api", out AmmunitionDefinition r127));
        Assert.True(cat.TryGetAmmunition("20mm-hispano-hei", out AmmunitionDefinition r20Hispano));
        Assert.True(cat.TryGetAmmunition("20mm-mg151-minengeschoss", out AmmunitionDefinition r20Mg151));
        Assert.True(cat.TryGetAmmunition("30mm-mk108-minengeschoss", out AmmunitionDefinition r30Mk108));
        Assert.True(cat.TryGetAmmunition("30mm-mk103-minengeschoss", out AmmunitionDefinition r30Mk103));

        // Single-hit structural damage on Spitfire inner wing: 7.62/7.7 << 12.7 << 20 << 30
        double sp762 = SingleHitLoss("spitfire-mk9", AirframePartId.WingInnerL, r762, 825.0, 2.2);
        double sp77 = SingleHitLoss("spitfire-mk9", AirframePartId.WingInnerL, r77, 745.0, 2.2);
        double sp127 = SingleHitLoss("spitfire-mk9", AirframePartId.WingInnerL, r127, 885.0, 4.0);
        double sp20 = SingleHitLoss("spitfire-mk9", AirframePartId.WingInnerL, r20Hispano, 860.0, 10.0);
        double sp20M = SingleHitLoss("spitfire-mk9", AirframePartId.WingInnerL, r20Mg151, 785.0, 10.0);
        double sp30 = SingleHitLoss("spitfire-mk9", AirframePartId.WingInnerL, r30Mk108, 540.0, 24.0);

        Assert.True(sp762 < sp127 && sp77 < sp127);
        Assert.True(sp127 >= 3.0 * sp77, $"12.7mm ({sp127:F4}) should be >= 3x 7.7mm ({sp77:F4})");
        Assert.True(sp127 < sp20 && sp20 < sp20M && sp20M < sp30);

        // Hits to detach wing root on Spitfire Mk IX and B-17G
        int spHits77 = HitsToDetachPart("spitfire-mk9", AirframePartId.WingInnerL, r77, 745.0, 2.2);
        int spHits127 = HitsToDetachPart("spitfire-mk9", AirframePartId.WingInnerL, r127, 885.0, 4.0);
        int spHits20 = HitsToDetachPart("spitfire-mk9", AirframePartId.WingInnerL, r20Mg151, 785.0, 10.0);
        int spHits30 = HitsToDetachPart("spitfire-mk9", AirframePartId.WingInnerL, r30Mk108, 540.0, 24.0);
        int spTail30 = HitsToDetachPart("spitfire-mk9", AirframePartId.TailplaneL, r30Mk108, 540.0, 24.0);
        int spAil20 = HitsToDetachPart("spitfire-mk9", AirframePartId.AileronL, r20Hispano, 860.0, 10.0, fromRear: true);

        int b17Hits77 = HitsToDetachPart("b17g", AirframePartId.WingInnerL, r77, 745.0, 2.2);
        int b17Hits127 = HitsToDetachPart("b17g", AirframePartId.WingInnerL, r127, 885.0, 4.0);
        int b17Hits20 = HitsToDetachPart("b17g", AirframePartId.WingInnerL, r20Mg151, 785.0, 10.0);
        int b17Hits30 = HitsToDetachPart("b17g", AirframePartId.WingInnerL, r30Mk108, 540.0, 24.0);
        int b17Hits30Mk103 = HitsToDetachPart("b17g", AirframePartId.WingInnerL, r30Mk103, 960.0, 28.0);

        Console.WriteLine(
            $"HitsToDetach WingInnerL — Spitfire: 7.7={spHits77} 12.7={spHits127} 20M={spHits20} 30={spHits30} (tail30={spTail30} ail20={spAil20}) | " +
            $"B-17G: 7.7={b17Hits77} 12.7={b17Hits127} 20M={b17Hits20} 30={b17Hits30} mk103={b17Hits30Mk103}");

        Assert.InRange(spHits30, 1, 2);
        Assert.InRange(spTail30, 1, 2);
        Assert.InRange(spAil20, 1, 5);
        Assert.InRange(b17Hits30, 3, 5);
        Assert.InRange(b17Hits30Mk103, 3, 5);
        Assert.True(spHits77 > spHits127 && spHits127 > spHits20 && spHits20 > spHits30);
        Assert.True(b17Hits77 > b17Hits127 && b17Hits127 > b17Hits20 && b17Hits20 > b17Hits30);
    }

    [Fact]
    public void ArmorPenetration_RifleCaliberStoppedByArmoredPlate_WhileHeavyMgAndCannonPenetrate()
    {
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("762-shkas-ball", out AmmunitionDefinition r762));
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r303Ball));
        Assert.True(cat.TryGetAmmunition("303-api", out AmmunitionDefinition r303Api));
        Assert.True(cat.TryGetAmmunition("792-smk", out AmmunitionDefinition r792Smk));
        Assert.True(cat.TryGetAmmunition("50-m8-api", out AmmunitionDefinition r50));
        Assert.True(cat.TryGetAmmunition("20mm-hispano-apt", out AmmunitionDefinition r20Ap));
        Assert.True(cat.TryGetAmmunition("30mm-mk103-apcr", out AmmunitionDefinition r30Apcr));

        AirframeHitboxLayout MakePlate(double armorMm) => new(
            new[]
            {
                new DamagePartVolume(
                    AirframePartId.Cockpit, Vec3.Zero, new Vec3(0.5, 0.5, 0.5),
                    armorMm, StructuralHp: 60.0, IsSpar: false, SelfSealing: false,
                    MassFraction: 0.05, LiftShare: 0.0, StabilityShare: 0.0),
            },
            boundingRadiusM: 2.0);

        bool PenetratesPlate(AmmunitionDefinition ammo, double muzzleMs, double dmg, double armorMm)
        {
            var state = new AirframeDamageState(1);
            var rng = new DeterministicRandom(3UL);
            Projectile proj = MakeRound(ammo, muzzleMs, dmg);
            BallisticHitResolver.ResolveProjectileHit(
                new Vec3(2.0, 0.0, 0.0), new Vec3(-2.0, 0.0, 0.0),
                proj, Vec3.Zero, Quat.Identity, MakePlate(armorMm), state, ref rng, out _);
            return state.GetIntegrity(AirframePartId.Cockpit) < 1.0;
        }

        Assert.False(PenetratesPlate(r762, 825.0, 2.2, 8.0));
        Assert.False(PenetratesPlate(r303Ball, 745.0, 2.2, 9.5));
        Assert.False(PenetratesPlate(r303Api, 745.0, 2.2, 9.5));
        Assert.False(PenetratesPlate(r792Smk, 755.0, 2.5, 11.5));

        Assert.True(PenetratesPlate(r50, 885.0, 4.0, 9.5));
        Assert.True(PenetratesPlate(r20Ap, 860.0, 10.0, 9.5));
        Assert.True(PenetratesPlate(r30Apcr, 960.0, 28.0, 9.5));
    }

    [Fact]
    public void TankPunctureAndEngineLeak_ScaleByCaliber()
    {
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r77));
        Assert.True(cat.TryGetAmmunition("50-m2-ball", out AmmunitionDefinition r127));
        Assert.True(cat.TryGetAmmunition("20mm-hispano-hei", out AmmunitionDefinition r20He));
        Assert.True(cat.TryGetAmmunition("30mm-mk108-minengeschoss", out AmmunitionDefinition r30He));

        AirframeHitboxLayout tankLayout = new(
            new[]
            {
                new DamagePartVolume(
                    AirframePartId.FuelTankMain, Vec3.Zero, new Vec3(0.6, 0.6, 0.4),
                    ArmorMmRha: 1.5, StructuralHp: 45.0, IsSpar: false, SelfSealing: true,
                    MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0),
            },
            boundingRadiusM: 2.0);

        double LeakAfterHit(AmmunitionDefinition ammo, double muzzleMs, double dmg, double waitSec)
        {
            var state = new AirframeDamageState(1);
            var rng = new DeterministicRandom(5UL);
            Projectile proj = MakeRound(ammo, muzzleMs, dmg);
            BallisticHitResolver.ResolveProjectileHit(
                new Vec3(2.0, 0.0, 0.0), new Vec3(-2.0, 0.0, 0.0),
                proj, Vec3.Zero, Quat.Identity, tankLayout, state, ref rng, out _);
            double initial = state.TotalFuelLeakKgPerSecond();
            for (int i = 0; i < (int)(waitSec * 240); i++)
            {
                state.TickSystems(Dt, extinguish: false);
            }
            return waitSec > 0.0 ? state.TotalFuelLeakKgPerSecond() : initial;
        }

        double leak77 = LeakAfterHit(r77, 745.0, 2.2, 0.0);
        double leak127 = LeakAfterHit(r127, 885.0, 4.0, 0.0);
        double leak20 = LeakAfterHit(r20He, 860.0, 10.0, 0.0);
        double leak30 = LeakAfterHit(r30He, 540.0, 24.0, 0.0);
        Assert.True(leak77 < leak127 && leak127 < leak20 && leak20 < leak30);

        // 7.7 mm small hole self-seals, while 20 mm HE tear defeats self-sealing.
        Assert.Equal(0.0, LeakAfterHit(r77, 745.0, 2.2, 40.0), 1e-6);
        Assert.True(LeakAfterHit(r20He, 860.0, 10.0, 40.0) > 0.5);

        // Engine coolant leak rate timing across calibers.
        AirframeHitboxLayout engLayout = new(
            new[]
            {
                new DamagePartVolume(
                    AirframePartId.Engine0, Vec3.Zero, new Vec3(0.8, 0.55, 0.55),
                    ArmorMmRha: 4.0, StructuralHp: 95.0, IsSpar: false, SelfSealing: false,
                    MassFraction: 0.12, LiftShare: 0.0, StabilityShare: 0.0),
            },
            boundingRadiusM: 2.0);

        double CoolantAfter(AmmunitionDefinition ammo, double muzzleMs, double dmg, double seconds)
        {
            var state = new AirframeDamageState(1);
            var rng = new DeterministicRandom(9UL);
            Projectile proj = MakeRound(ammo, muzzleMs, dmg);
            BallisticHitResolver.ResolveProjectileHit(
                new Vec3(2.0, 0.0, 0.0), new Vec3(-2.0, 0.0, 0.0),
                proj, Vec3.Zero, Quat.Identity, engLayout, state, ref rng, out _);
            for (int i = 0; i < (int)(seconds * 240); i++)
            {
                state.TickSystems(Dt, extinguish: false);
            }
            return state.EngineCoolantLevel(0);
        }

        // 7.7 mm drains over ~40-80 s; still has coolant at 20 s, empty by 80 s.
        Assert.True(CoolantAfter(r77, 745.0, 2.2, 20.0) > 0.4);
        Assert.Equal(0.0, CoolantAfter(r77, 745.0, 2.2, 80.0), 1e-6);
        // 12.7 mm drains faster than 7.7 mm, 20 mm HE faster than 12.7 mm, 30 mm fastest.
        Assert.True(CoolantAfter(r127, 885.0, 4.0, 10.0) < CoolantAfter(r77, 745.0, 2.2, 10.0));
        Assert.True(CoolantAfter(r20He, 860.0, 10.0, 5.0) < CoolantAfter(r127, 885.0, 4.0, 5.0));
        Assert.True(CoolantAfter(r30He, 540.0, 24.0, 3.0) < CoolantAfter(r20He, 860.0, 10.0, 3.0));
    }

    [Fact]
    public void WeaponSystem_DisabledSlotMask_BlocksDisabledBankAndDecrementsCooldown()
    {
        var def = new AircraftDefinition
        {
            Id = "mask-test",
            DisplayName = "Mask Test",
            Weapons = new[]
            {
                new WeaponDefinition { Name = "Slot0", RoundsPerMinute = 120.0, Ammo = 50, MuzzleOffsetBody = new Vec3(1, -1, 0) },
                new WeaponDefinition { Name = "Slot1", RoundsPerMinute = 120.0, Ammo = 50, MuzzleOffsetBody = new Vec3(1, 1, 0) },
            },
        };
        var ws = new WeaponSystem(def, 1UL);

        // Fire once on both slots to put both on a 0.5 s cooldown.
        ws.Step(true, Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, Dt);
        Assert.Equal(49, ws.SlotAmmo(0));
        Assert.Equal(49, ws.SlotAmmo(1));

        // Disable slot 0 and hold trigger for 0.6 s: only slot 1 fires, slot 0 stays at 49.
        ws.DisabledSlotMask = 1UL << 0;
        for (int i = 0; i < 144; i++)
        {
            ws.Step(true, Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, Dt);
        }
        Assert.Equal(49, ws.SlotAmmo(0));
        Assert.True(ws.SlotAmmo(1) < 49);

        // Re-enable slot 0: cooldown was already decremented to 0, so it fires on the very next tick.
        ws.DisabledSlotMask = 0UL;
        ws.Step(true, Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, Dt);
        Assert.Equal(48, ws.SlotAmmo(0));
    }

    [Fact]
    public void WeaponSystem_DamagesAnyAddedTargetIncludingFriendly()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk9");
        var ws = new WeaponSystem(def, 11UL, LoadCatalogue());
        AircraftDefinition friendlyDef = LoadAircraft("spitfire-mk9");
        var friendly = new DamageTarget
        {
            Position = new Vec3(120.0, 0.0, 1000.0),
            Orientation = Quat.Identity,
            Radius = 5.0,
            MaxHealth = 100.0,
            Health = 100.0,
            AirframeDamage = new AirframeDamageState(1),
            HitboxLayout = AirframeHitboxLayout.FromDefinition(friendlyDef),
            Static = false,
        };
        ws.AddTarget(friendly);

        for (int i = 0; i < 180; i++)
        {
            ws.Step(true, Quat.Identity, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(friendly.Health < friendly.MaxHealth);
        Assert.False(friendly.AirframeDamage!.IsIntact);
    }

    [Fact]
    public void GunnerSystem_NeverAimsAtFriendly_YetStrayRoundsHitFriendlyAirframe()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        AircraftDefinition spit = LoadAircraft("spitfire-mk9");
        var mount = new GunMountDefinition
        {
            Name = "test_fwd",
            PivotBody = Vec3.Zero,
            Gun = new WeaponDefinition
            {
                Name = ".50 M2",
                MuzzleVelocityMs = 870.0,
                RoundsPerMinute = 800.0,
                Ammo = 200,
                Damage = 4.0,
                DispersionRad = 0.0,
                ProjectileMassKg = 0.046,
                BeltId = "usaaf-50-bomber-m21",
            },
            GunCount = 1,
            AzimuthMinDeg = -30.0,
            AzimuthMaxDeg = 30.0,
            ElevationMinDeg = -30.0,
            ElevationMaxDeg = 30.0,
            TraverseRateDegPerSec = 90.0,
            ElevationRateDegPerSec = 90.0,
            Powered = true,
            CrewStationBody = Vec3.Zero,
            Source = "unit test",
        };

        // (a) SelectTarget ignores friendly hit targets completely.
        var noEnemyGunner = new GunnerSystem(new[] { mount }, 123UL, catalogue);
        var onlyFriendly = new DamageTarget
        {
            Position = new Vec3(200.0, 0.0, 1000.0),
            Radius = 5.0,
            MaxHealth = 100.0,
            Health = 100.0,
            Static = false,
        };
        noEnemyGunner.AddFriendlyHitTarget(onlyFriendly);
        for (int i = 0; i < 240 * 3; i++)
        {
            noEnemyGunner.Step(Quat.Identity, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, Dt);
        }
        Assert.Equal(-1, noEnemyGunner.MountTargetIndex(0));
        Assert.Equal(200, noEnemyGunner.MountAmmo(0));

        // (b) Gunner engages hostile target, then a friendly moves into the path of in-flight bullets.
        //     FriendInLine only blocks firing new rounds; rounds already in flight strike the friendly!
        var gunner = new GunnerSystem(new[] { mount }, 77UL, catalogue);
        var enemy = new DamageTarget
        {
            Position = new Vec3(160.0, 0.0, 1000.0),
            Radius = 5.0,
            MaxHealth = 500.0,
            Health = 500.0,
            Static = false,
        };
        var friendly = new DamageTarget
        {
            Position = new Vec3(500.0, 500.0, 1000.0), // far away while firing begins
            Orientation = Quat.Identity,
            Radius = 5.0,
            MaxHealth = 100.0,
            Health = 100.0,
            AirframeDamage = new AirframeDamageState(1),
            HitboxLayout = AirframeHitboxLayout.FromDefinition(spit),
            Static = false,
        };
        var friendBlocker = new GunnerFriend { Position = friendly.Position, ClearanceRadius = 15.0 };
        gunner.AddTarget(enemy);
        gunner.AddFriendlyHitTarget(friendly);
        gunner.AddFriend(friendBlocker);

        bool movedFriendIntoStream = false;
        for (int i = 0; i < 240 * 8; i++)
        {
            if (!movedFriendIntoStream && gunner.ActiveProjectileCount >= 3)
            {
                // Move the friendly onto the exact position of an in-flight round!
                Vec3 bulletPos = gunner.ProjectilePositionAt(0);
                friendly.Position = bulletPos + new Vec3(3.0, 0.0, 0.0);
                friendBlocker.Position = friendly.Position;
                movedFriendIntoStream = true;
            }

            gunner.Step(Quat.Identity, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, Dt);
            if (friendly.Health < friendly.MaxHealth)
            {
                break;
            }
        }

        Assert.True(movedFriendIntoStream, "Expected gunner to fire at enemy target.");
        Assert.True(friendly.Health < friendly.MaxHealth,
            "In-flight gunner rounds must physically hit a friendly airframe that crosses the stream.");
        Assert.False(friendly.AirframeDamage!.IsIntact);
    }

    [Fact]
    public void GunnerSystem_WithAirframeHitboxAndFriendlyTargets_AllocatesZeroBytes()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        AircraftDefinition spit = LoadAircraft("spitfire-mk9");
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b17g"));
        var gunner = new GunnerSystem(mounts, 42UL, catalogue) { Skill = GunnerSkill.Veteran };

        DamageTarget MakeAirframeTarget(Vec3 pos, Vec3 vel) => new()
        {
            Position = pos,
            Velocity = vel,
            Orientation = Quat.Identity,
            Radius = 5.0,
            MaxHealth = 100.0,
            Health = 100.0,
            AirframeDamage = new AirframeDamageState(1),
            HitboxLayout = AirframeHitboxLayout.FromDefinition(spit),
            Static = false,
        };

        DamageTarget enemy = MakeAirframeTarget(new Vec3(400.0, 0.0, 7000.0), new Vec3(-120.0, 0.0, 0.0));
        DamageTarget friend = MakeAirframeTarget(new Vec3(150.0, 40.0, 7000.0), new Vec3(70.0, 0.0, 0.0));
        gunner.AddTarget(enemy);
        gunner.AddFriendlyHitTarget(friend);

        for (int i = 0; i < 600; i++)
        {
            gunner.Step(Quat.Identity, new Vec3(0.0, 0.0, 7000.0), new Vec3(70.0, 0.0, 0.0), FlatGround.Instance, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                enemy.Reset();
                friend.Reset();
            },
            body: () =>
            {
                for (int i = 0; i < 1200; i++)
                {
                    gunner.Step(Quat.Identity, new Vec3(0.0, 0.0, 7000.0), new Vec3(70.0, 0.0, 0.0), FlatGround.Instance, Dt);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
