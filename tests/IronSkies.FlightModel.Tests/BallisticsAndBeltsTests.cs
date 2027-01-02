using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class BallisticsAndBeltsTests
{
    private const double Dt = 1.0 / 240.0;

    private static AmmunitionCatalogue LoadCatalogue() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    [Fact]
    public void AmmunitionCatalogue_LoadsAllCartridgesAndBelts()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        Assert.Equal(94, catalogue.AmmunitionCount);
        Assert.Equal(37, catalogue.BeltCount);

        Assert.True(catalogue.TryGetBelt("raf-hispano-1944", out BeltDefinition hispano));
        Assert.Equal(4, hispano.Rounds.Length);
        Assert.Equal(TracerColorKind.YellowWhite, hispano.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("usaaf-20mm-anm2", out BeltDefinition anm2));
        Assert.Equal(4, anm2.Rounds.Length);
        Assert.Equal(TracerColorKind.Red, anm2.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("lw-mg151-mgeschoss", out BeltDefinition mg151));
        Assert.Equal(AmmunitionKind.Minengeschoss, mg151.Rounds[0].Kind);
        Assert.Equal(TracerColorKind.Green, mg151.Rounds[2].TracerColor);
        Assert.True(mg151.Rounds[2].SelfDestructSeconds > 2.0);

        Assert.True(catalogue.TryGetBelt("lw-mg151-night-glimmspur", out BeltDefinition glimm));
        Assert.Equal(TracerColorKind.DimGlimmspur, glimm.Rounds[2].TracerColor);
        Assert.Equal(0.120, glimm.Rounds[2].TracerIgnitionDelaySeconds, 6);

        Assert.True(catalogue.TryGetBelt("lw-mk108-night-glimmspur", out BeltDefinition mk108Night));
        Assert.Equal(3, mk108Night.Rounds.Length);
        Assert.Equal(TracerColorKind.DimGlimmspur, mk108Night.Rounds[2].TracerColor);
        Assert.Equal(0.160, mk108Night.Rounds[2].TracerIgnitionDelaySeconds, 6);

        Assert.True(catalogue.TryGetBelt("lw-mg17-fighter", out BeltDefinition mg17));
        Assert.Equal(4, mg17.Rounds.Length);
        Assert.Equal(TracerColorKind.YellowWhite, mg17.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("lw-mg131-mix", out BeltDefinition mg131));
        Assert.Equal(3, mg131.Rounds.Length);
        Assert.Equal(1, mg131.Rounds.Count(r => r.TracerColor != TracerColorKind.None));

        Assert.True(catalogue.TryGetBelt("lw-mg151-15", out BeltDefinition mg15115));
        Assert.Equal(3, mg15115.Rounds.Length);
        Assert.Equal(15.0, mg15115.Rounds[0].CaliberMm);
        Assert.Equal(1, mg15115.Rounds.Count(r => r.TracerColor != TracerColorKind.None));

        Assert.True(catalogue.TryGetBelt("lw-mk103-heavy", out BeltDefinition mk103));
        Assert.Equal(3, mk103.Rounds.Length);
        Assert.Equal(AmmunitionKind.Minengeschoss, mk103.Rounds[0].Kind);
        Assert.Equal(70.0, mk103.Rounds[2].PenetrationMmRha);

        Assert.True(catalogue.TryGetAmmunition("50-m23-i", out AmmunitionDefinition m23));
        Assert.Equal(AmmunitionKind.Incendiary, m23.Kind);
        Assert.True(catalogue.TryGetAmmunition("303-de-wilde", out AmmunitionDefinition deWilde));
        Assert.Equal(AmmunitionKind.Incendiary, deWilde.Kind);
        Assert.True(catalogue.TryGetAmmunition("50-m21-headlight", out AmmunitionDefinition m21));
        Assert.Equal(TracerColorKind.RedHeadlight, m21.TracerColor);

        Assert.True(catalogue.TryGetAmmunition("762-shkas-ball", out AmmunitionDefinition shkasBall));
        Assert.Equal(7.62, shkasBall.CaliberMm);
        Assert.True(catalogue.TryGetAmmunition("762-shkas-api", out AmmunitionDefinition shkasApi));
        Assert.True(shkasApi.Incendiary);

        // Eastern Front (Spec 0115) cartridges & belts
        Assert.True(catalogue.TryGetBelt("vvs-shkas", out BeltDefinition vvsShkas));
        Assert.Equal(5, vvsShkas.Rounds.Length);
        Assert.Equal(1, vvsShkas.Rounds.Count(r => r.TracerColor != TracerColorKind.None));
        Assert.Equal(TracerColorKind.Green, vvsShkas.Rounds[4].TracerColor);
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, vvsShkas.Rounds[2].Kind);

        Assert.True(catalogue.TryGetBelt("vvs-ub-127", out BeltDefinition vvsUb));
        Assert.Equal(4, vvsUb.Rounds.Length);
        Assert.Equal(12.7, vvsUb.Rounds[0].CaliberMm);
        Assert.Equal(1, vvsUb.Rounds.Count(r => r.TracerColor != TracerColorKind.None));
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, vvsUb.Rounds[1].Kind);
        Assert.True(vvsUb.Rounds[1].ExplosiveMassKg > 0.0);

        Assert.True(catalogue.TryGetBelt("vvs-shvak", out BeltDefinition vvsShvak));
        Assert.Equal(4, vvsShvak.Rounds.Length);
        Assert.Equal(20.0, vvsShvak.Rounds[0].CaliberMm);
        Assert.Equal(1, vvsShvak.Rounds.Count(r => r.TracerColor != TracerColorKind.None));
        Assert.Equal(TracerColorKind.Red, vvsShvak.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("vvs-vya23", out BeltDefinition vvsVya23));
        Assert.Equal(4, vvsVya23.Rounds.Length);
        Assert.Equal(23.0, vvsVya23.Rounds[0].CaliberMm);
        Assert.Equal(1, vvsVya23.Rounds.Count(r => r.TracerColor != TracerColorKind.None));
        Assert.True(vvsVya23.Rounds[1].PenetrationMmRha >= 25.0);

        Assert.True(catalogue.TryGetBelt("vvs-ns37", out BeltDefinition vvsNs37));
        Assert.Equal(2, vvsNs37.Rounds.Length);
        Assert.Equal(37.0, vvsNs37.Rounds[0].CaliberMm);
        Assert.True(vvsNs37.Rounds[0].ExplosiveMassKg > 0.03);
        Assert.True(vvsNs37.Rounds[1].PenetrationMmRha >= 45.0);

        Assert.True(catalogue.TryGetBelt("usaaf-37mm-m4", out BeltDefinition m4));
        Assert.Equal(3, m4.Rounds.Length);
        Assert.Equal(37.0, m4.Rounds[0].CaliberMm);
        Assert.True(m4.Rounds[0].SelfDestructSeconds > 3.0);
        Assert.Equal(AmmunitionKind.ArmorPiercing, m4.Rounds[2].Kind);

        Assert.True(catalogue.TryGetBelt("lw-bk37-at", out BeltDefinition bk37));
        Assert.Equal(3, bk37.Rounds.Length);
        Assert.Equal(37.0, bk37.Rounds[0].CaliberMm);
        Assert.True(bk37.Rounds[0].PenetrationMmRha >= 130.0);
        Assert.True(bk37.Rounds[2].SelfDestructSeconds > 2.5);

        // WW1 (ADR-0072 / Spec 0175) cartridges & belts
        Assert.True(catalogue.TryGetBelt("imperial-792-lmg0815", out BeltDefinition lmg0815));
        Assert.Equal(5, lmg0815.Rounds.Length);
        Assert.Equal(7.92, lmg0815.Rounds[0].CaliberMm);
        Assert.Equal(TracerColorKind.YellowWhite, lmg0815.Rounds[4].TracerColor);

        Assert.True(catalogue.TryGetBelt("entente-303-vickers-ww1", out BeltDefinition vickersWw1));
        Assert.Equal(5, vickersWw1.Rounds.Length);
        Assert.Equal(7.7, vickersWw1.Rounds[0].CaliberMm);
        Assert.True(vickersWw1.Rounds[2].Incendiary);

        Assert.True(catalogue.TryGetBelt("entente-303-lewis-ww1", out BeltDefinition lewisWw1));
        Assert.Equal(4, lewisWw1.Rounds.Length);
        Assert.Equal(7.7, lewisWw1.Rounds[0].CaliberMm);

        // Imperial Japanese Navy (Spec 0181) cartridges & belts
        Assert.True(catalogue.TryGetBelt("ijn-77-type97", out BeltDefinition ijn77));
        Assert.Equal(5, ijn77.Rounds.Length);
        Assert.Equal(7.7, ijn77.Rounds[0].CaliberMm);
        Assert.Equal(TracerColorKind.Red, ijn77.Rounds[4].TracerColor);

        Assert.True(catalogue.TryGetBelt("ijn-20-type99-mk1", out BeltDefinition ijn20));
        Assert.Equal(4, ijn20.Rounds.Length);
        Assert.Equal(20.0, ijn20.Rounds[0].CaliberMm);
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, ijn20.Rounds[0].Kind);
        Assert.True(ijn20.Rounds[0].ExplosiveMassKg > 0.008);
        Assert.Equal(TracerColorKind.Red, ijn20.Rounds[3].TracerColor);

        // Spec 0194 Axis Pacific (IJA / late-IJN) & Italian (Regia Aeronautica) belts
        Assert.True(catalogue.TryGetBelt("ija-77-type89", out BeltDefinition ija77));
        Assert.Equal(5, ija77.Rounds.Length);
        Assert.Equal(7.7, ija77.Rounds[0].CaliberMm);
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, ija77.Rounds[2].Kind);
        Assert.Equal(TracerColorKind.Red, ija77.Rounds[4].TracerColor);

        Assert.True(catalogue.TryGetBelt("ijn-77-type92-flex", out BeltDefinition ijn77Flex));
        Assert.Equal(4, ijn77Flex.Rounds.Length);
        Assert.Equal(7.7, ijn77Flex.Rounds[0].CaliberMm);
        Assert.Equal(AmmunitionKind.Incendiary, ijn77Flex.Rounds[2].Kind);
        Assert.Equal(TracerColorKind.Red, ijn77Flex.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("ija-127-ho103", out BeltDefinition ho103));
        Assert.Equal(4, ho103.Rounds.Length);
        Assert.Equal(12.7, ho103.Rounds[0].CaliberMm);
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, ho103.Rounds[1].Kind);
        Assert.Equal(0.0008, ho103.Rounds[1].ExplosiveMassKg, 6);
        Assert.Equal(TracerColorKind.Red, ho103.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("ijn-132-type3", out BeltDefinition type3));
        Assert.Equal(4, type3.Rounds.Length);
        Assert.Equal(13.2, type3.Rounds[0].CaliberMm);
        Assert.Equal(23.0, type3.Rounds[0].PenetrationMmRha);
        Assert.Equal(0.0015, type3.Rounds[1].ExplosiveMassKg, 6);
        Assert.Equal(TracerColorKind.Red, type3.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("ijn-20-type99-mk2", out BeltDefinition type99Mk2));
        Assert.Equal(4, type99Mk2.Rounds.Length);
        Assert.Equal(20.0, type99Mk2.Rounds[0].CaliberMm);
        Assert.Equal(22.0, type99Mk2.Rounds[2].PenetrationMmRha);
        Assert.Equal(4.0, type99Mk2.Rounds[3].SelfDestructSeconds, 6);
        Assert.Equal(TracerColorKind.Red, type99Mk2.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("ija-20-ho5", out BeltDefinition ho5));
        Assert.Equal(4, ho5.Rounds.Length);
        Assert.Equal(20.0, ho5.Rounds[0].CaliberMm);
        Assert.Equal(0.0785, ho5.Rounds[0].MassKg, 6);
        Assert.Equal(19.0, ho5.Rounds[2].PenetrationMmRha);
        Assert.Equal(TracerColorKind.Red, ho5.Rounds[3].TracerColor);

        Assert.True(catalogue.TryGetBelt("ijn-30-type5", out BeltDefinition type5));
        Assert.Equal(3, type5.Rounds.Length);
        Assert.Equal(30.0, type5.Rounds[0].CaliberMm);
        Assert.Equal(0.045, type5.Rounds[0].ExplosiveMassKg, 6);
        Assert.Equal(3.5, type5.Rounds[0].SelfDestructSeconds, 6);
        Assert.Equal(36.0, type5.Rounds[2].PenetrationMmRha);
        Assert.Equal(TracerColorKind.Orange, type5.Rounds[2].TracerColor);

        Assert.True(catalogue.TryGetBelt("ija-37-ho203", out BeltDefinition ho203));
        Assert.Equal(3, ho203.Rounds.Length);
        Assert.Equal(37.0, ho203.Rounds[0].CaliberMm);
        Assert.Equal(0.040, ho203.Rounds[0].ExplosiveMassKg, 6);
        Assert.Equal(4.0, ho203.Rounds[0].SelfDestructSeconds, 6);
        Assert.Equal(32.0, ho203.Rounds[2].PenetrationMmRha);
        Assert.Equal(TracerColorKind.Red, ho203.Rounds[2].TracerColor);

        Assert.True(catalogue.TryGetBelt("it-77-breda-safat", out BeltDefinition it77));
        Assert.Equal(5, it77.Rounds.Length);
        Assert.Equal(7.7, it77.Rounds[0].CaliberMm);
        Assert.Equal(AmmunitionKind.ArmorPiercing, it77.Rounds[1].Kind);
        Assert.Equal(AmmunitionKind.Incendiary, it77.Rounds[2].Kind);
        Assert.Equal(TracerColorKind.YellowWhite, it77.Rounds[4].TracerColor);

        Assert.True(catalogue.TryGetBelt("it-127-breda-safat", out BeltDefinition it127));
        Assert.Equal(4, it127.Rounds.Length);
        Assert.Equal(12.7, it127.Rounds[0].CaliberMm);
        Assert.Equal(19.0, it127.Rounds[0].PenetrationMmRha);
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, it127.Rounds[1].Kind);
        Assert.Equal(0.0008, it127.Rounds[1].ExplosiveMassKg, 6);
        Assert.Equal(TracerColorKind.White, it127.Rounds[3].TracerColor);
    }

    [Fact]
    public void LegacyWeaponDefinition_WithoutBeltOrDrag_IsBitIdentical()
    {
        AircraftDefinition baseDef = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        // Strip belt/drag explicitly because spitfire-mk9/aircraft.json now wires historical beltId.
        var strippedWeapons = baseDef.Weapons
            .Select(w => new WeaponDefinition
            {
                Name = w.Name,
                MuzzleVelocityMs = w.MuzzleVelocityMs,
                RoundsPerMinute = w.RoundsPerMinute,
                Ammo = w.Ammo,
                Damage = w.Damage,
                DispersionRad = w.DispersionRad,
                ProjectileMassKg = w.ProjectileMassKg,
                RecoilGasFactor = w.RecoilGasFactor,
                MuzzleOffsetBody = w.MuzzleOffsetBody,
                Group = w.Group,
            })
            .ToArray();
        var def = new AircraftDefinition
        {
            Id = baseDef.Id,
            DisplayName = baseDef.DisplayName,
            EmptyMassKg = baseDef.EmptyMassKg,
            FuelMassKg = baseDef.FuelMassKg,
            WingAreaM2 = baseDef.WingAreaM2,
            WingSpanM = baseDef.WingSpanM,
            MeanChordM = baseDef.MeanChordM,
            Weapons = strippedWeapons,
        };
        var simA = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 120.0));
        var simB = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, 2000.0, 120.0),
            ammoCatalogue: LoadCatalogue());

        for (int i = 0; i < 240; i++)
        {
            var controls = new Controls(Fire: i < 60, Throttle: 0.85, GearDown: 0.0);
            simA.Step(controls, Dt);
            simB.Step(controls, Dt);
        }

        Assert.Equal(simA.State.StateHash(), simB.State.StateHash());
        Assert.Equal(simA.Weapons.Projectiles.Count, simB.Weapons.Projectiles.Count);
        for (int i = 0; i < simA.Weapons.Projectiles.Count; i++)
        {
            Assert.Equal(simA.Weapons.Projectiles[i].Position, simB.Weapons.Projectiles[i].Position);
            Assert.Equal(simA.Weapons.Projectiles[i].Velocity, simB.Weapons.Projectiles[i].Velocity);
        }
    }

    [Theory]
    [InlineData("50-m2-ball", 885.0, 620.0, 720.0, 450.0, 560.0)]
    [InlineData("20mm-hispano-hei", 860.0, 540.0, 660.0, 360.0, 480.0)]
    [InlineData("20mm-mg151-minengeschoss", 785.0, 410.0, 520.0, 230.0, 340.0)]
    [InlineData("30mm-mk108-minengeschoss", 525.0, 310.0, 395.0, 200.0, 285.0)]
    public void QuadraticDrag_MatchesHistoricalDownrangeVelocityBand(
        string ammoId, double muzzleMs, double min500Yd, double max500Yd, double min1000Yd, double max1000Yd)
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        Assert.True(catalogue.TryGetAmmunition(ammoId, out AmmunitionDefinition ammo));

        var def = new AircraftDefinition
        {
            Id = "test-ballistics",
            DisplayName = "Test",
            Weapons = new[]
            {
                new WeaponDefinition
                {
                    Name = ammoId,
                    MuzzleVelocityMs = muzzleMs,
                    RoundsPerMinute = 600.0,
                    Ammo = 10,
                    Damage = 10.0,
                    DispersionRad = 0.0,
                    DragFactorM2PerKg = ammo.DragFactorM2PerKg,
                    MuzzleOffsetBody = Vec3.Zero,
                },
            },
        };

        var ws = new WeaponSystem(def, 1234UL, catalogue);
        ws.Step(true, Quat.Identity, new Vec3(0.0, 0.0, 100.0), Vec3.Zero, FlatGround.Instance, Dt);
        Assert.Single(ws.Projectiles);

        double v500 = 0.0;
        double v1000 = 0.0;
        for (int i = 0; i < 720; i++)
        {
            ws.Step(false, Quat.Identity, new Vec3(0.0, 0.0, 100.0), Vec3.Zero, FlatGround.Instance, Dt);
            if (ws.Projectiles.Count == 0)
            {
                break;
            }
            Projectile p = ws.Projectiles[0];
            if (v500 == 0.0 && p.Position.X >= 457.2)
            {
                v500 = p.Velocity.Length;
            }
            if (v1000 == 0.0 && p.Position.X >= 914.4)
            {
                v1000 = p.Velocity.Length;
                break;
            }
        }

        Assert.InRange(v500, min500Yd, max500Yd);
        Assert.InRange(v1000, min1000Yd, max1000Yd);
    }

    [Fact]
    public void Convergence_ClustersWideWingGunsAtHarmonizedRange()
    {
        var def = new AircraftDefinition
        {
            Id = "conv-test",
            DisplayName = "Conv Test",
            ConvergenceDistanceM = 275.0,
            Weapons = new[]
            {
                new WeaponDefinition
                {
                    Name = "Left Outer",
                    MuzzleVelocityMs = 880.0,
                    RoundsPerMinute = 600.0,
                    Ammo = 10,
                    DispersionRad = 0.0,
                    MuzzleOffsetBody = new Vec3(1.0, -3.8, 0.0),
                },
                new WeaponDefinition
                {
                    Name = "Right Outer",
                    MuzzleVelocityMs = 880.0,
                    RoundsPerMinute = 600.0,
                    Ammo = 10,
                    DispersionRad = 0.0,
                    MuzzleOffsetBody = new Vec3(1.0, 3.8, 0.0),
                },
            },
        };

        var ws = new WeaponSystem(def, 1UL);
        Quat headingNorth = Quat.FromHeading(0.0);
        ws.Step(true, headingNorth, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, Dt);
        Assert.Equal(2, ws.Projectiles.Count);

        while (ws.Projectiles[0].Position.Y < 275.0)
        {
            ws.Step(false, headingNorth, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, Dt);
        }

        double lateralSpread = System.Math.Abs(ws.Projectiles[0].Position.X - ws.Projectiles[1].Position.X);
        Assert.True(lateralSpread < 0.25, $"Expected wing guns to converge at 275 m, spread={lateralSpread:F3} m");
        Assert.InRange(ws.Projectiles[0].Position.Z, 999.85, 1000.15);
    }

    [Fact]
    public void ZerlegerBelt_EmitsAirburstImpactAtSelfDestructTime()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        var def = new AircraftDefinition
        {
            Id = "zerleger-test",
            DisplayName = "Zerleger Test",
            Weapons = new[]
            {
                new WeaponDefinition
                {
                    Name = "MG 151/20",
                    MuzzleVelocityMs = 785.0,
                    RoundsPerMinute = 700.0,
                    Ammo = 10,
                    Damage = 10.0,
                    DispersionRad = 0.0,
                    BeltId = "lw-mg151-mgeschoss",
                    MuzzleOffsetBody = new Vec3(1.0, 0.0, 0.0),
                },
            },
        };

        var ws = new WeaponSystem(def, 1UL, catalogue);
        // Fire 4 rounds (index 2 in belt is 20mm-mg151-heit-sd with selfDestructS = 2.60)
        for (int i = 0; i < 70; i++)
        {
            ws.Step(true, Quat.Identity, new Vec3(0.0, 0.0, 4000.0), Vec3.Zero, FlatGround.Instance, Dt);
        }

        bool sawAirburst = false;
        for (int i = 0; i < 720; i++)
        {
            ws.Step(false, Quat.Identity, new Vec3(0.0, 0.0, 4000.0), Vec3.Zero, FlatGround.Instance, Dt);
            for (int e = 0; e < ws.ImpactEventCount; e++)
            {
                if (ws.ImpactEventAt(e).Kind == ProjectileImpactKind.Airburst)
                {
                    sawAirburst = true;
                    break;
                }
            }
            if (sawAirburst)
            {
                break;
            }
        }

        Assert.True(sawAirburst, "20mm-mg151-heit-sd should trigger ProjectileImpactKind.Airburst on self-destruct");
    }

    [Fact]
    public void WeaponFireMask_SeparatesPrimaryAndSecondaryGuns()
    {
        var def = new AircraftDefinition
        {
            Id = "group-test",
            DisplayName = "Group Test",
            Weapons = new[]
            {
                new WeaponDefinition { Name = "MG", Ammo = 100, Group = WeaponGroup.Primary },
                new WeaponDefinition { Name = "Cannon", Ammo = 50, Group = WeaponGroup.Secondary },
            },
        };
        var ws = new WeaponSystem(def, 1UL);

        ws.Step(true, Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, Dt,
            null, Vec3.Zero, WeaponFireMask.Primary);
        Assert.Equal(99, ws.SlotAmmo(0));
        Assert.Equal(50, ws.SlotAmmo(1));

        ws.Step(true, Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, Dt,
            null, Vec3.Zero, WeaponFireMask.Secondary);
        Assert.Equal(99, ws.SlotAmmo(0));
        Assert.Equal(49, ws.SlotAmmo(1));
    }

    [Fact]
    public void LoadoutWeaponAdditions_AddsPodMassDragAndGunSlots()
    {
        const string json = """
        {
          "loadouts": [
            {
              "name": "r6-pods",
              "releaseMode": "single",
              "source": "Bf 109 G-6/R6 twin MG 151/20 gondola kit",
              "stations": [],
              "weaponAdditions": [
                {
                  "podMassKg": 107.5,
                  "podDragAreaM2": 0.045,
                  "weapon": {
                    "name": "MG 151/20 Pod L",
                    "muzzleVelocity": 790,
                    "rpm": 700,
                    "ammo": 135,
                    "damage": 10,
                    "dispersion": 0.006,
                    "projectileMassKg": 0.092,
                    "muzzle": [0.5, -1.8, 0.35],
                    "beltId": "lw-mg151-mgeschoss",
                    "group": "secondary"
                  }
                }
              ]
            }
          ]
        }
        """;

        LoadoutDefinition[] parsed = LoadoutLoader.Parse(json);
        LoadoutDefinition r6 = Assert.Single(parsed);
        Assert.Single(r6.WeaponAdditions);

        AircraftDefinition bf109 = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf109-g6"));
        var sim = new AircraftSimulator(
            bf109,
            AircraftState.CreateAirborne(bf109, 2000.0, 130.0),
            loadout: r6,
            ammoCatalogue: LoadCatalogue());

        Assert.Equal(bf109.Weapons.Length + 1, sim.Weapons.SlotCount);
        Assert.Equal(107.5, sim.Stores.AttachedMassKg, 1e-6);
        Assert.Equal(0.045, sim.Stores.AttachedDragArea, 1e-6);
    }

    [Fact]
    public void WeaponSystemStep_WithBeltsAndDrag_AllocatesZeroBytes()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        var def = new AircraftDefinition
        {
            Id = "alloc-combat",
            DisplayName = "Alloc Combat",
            ConvergenceDistanceM = 275.0,
            Weapons = new[]
            {
                new WeaponDefinition
                {
                    Name = "Hispano",
                    MuzzleVelocityMs = 860.0,
                    RoundsPerMinute = 600.0,
                    Ammo = 50000,
                    Damage = 10.0,
                    DispersionRad = 0.0025,
                    BeltId = "raf-hispano-1944",
                    MuzzleOffsetBody = new Vec3(1.4, -2.2, -0.05),
                },
            },
        };

        var ws = new WeaponSystem(def, 42UL, catalogue);
        for (int i = 0; i < 600; i++)
        {
            ws.Step(true, Quat.Identity, new Vec3(0, 0, 2000), new Vec3(120, 0, 0), FlatGround.Instance, Dt,
                null, new Vec3(5, -3, 0), WeaponFireMask.All);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => ws.Reset(),
            body: () =>
            {
                for (int i = 0; i < 1200; i++)
                {
                    ws.Step(true, Quat.Identity, new Vec3(0, 0, 2000), new Vec3(120, 0, 0), FlatGround.Instance, Dt,
                        null, new Vec3(5, -3, 0), WeaponFireMask.All);
                }
            });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void IdleFlightBeforeFiring_DoesNotDumpAmmoAt240Rps()
    {
        AircraftDefinition fw190d9 = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "fw190-d9"));
        AmmunitionCatalogue catalogue = LoadCatalogue();
        var ws = new WeaponSystem(fw190d9, 77UL, catalogue);
        Quat q = Quat.FromHeading(0.0);
        var pos = new Vec3(0.0, 0.0, 1500.0);
        var vel = new Vec3(0.0, 130.0, 0.0);

        // Fly idle for 30 seconds before touching the trigger.
        for (int i = 0; i < 240 * 30; i++)
        {
            ws.Step(false, q, pos, vel, FlatGround.Instance, Dt);
        }

        // Fire continuously for 1.0 second: MG 131 (850 RPM -> ~14-15 rounds), MG 151/20 (600 RPM -> ~10-11 rounds).
        for (int i = 0; i < 240; i++)
        {
            ws.Step(true, q, pos, vel, FlatGround.Instance, Dt);
        }

        Assert.InRange(ws.SlotFiredCount(0), 13, 16); // MG 131 left
        Assert.InRange(ws.SlotFiredCount(2), 9, 12);  // MG 151/20 left
        Assert.True(ws.SlotAmmo(2) > 235);            // Must not dump 250 cannon rounds in 1 s
    }

    [Fact]
    public void ExplicitBeltId_EquipsFw190D9WithTracerBeltsWhenCatalogueLoaded()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        var def = new AircraftDefinition
        {
            Id = "fw190-d9",
            DisplayName = "Fw 190 D-9",
            Weapons = new[]
            {
                new WeaponDefinition
                {
                    Name = "MG 131",
                    MuzzleVelocityMs = 750.0,
                    RoundsPerMinute = 850.0,
                    Ammo = 475,
                    Damage = 3.0,
                    DispersionRad = 0.015,
                    ProjectileMassKg = 0.036,
                    BeltId = "lw-mg131-mix",
                    MuzzleOffsetBody = new Vec3(3.97, -0.17, -0.22),
                },
                new WeaponDefinition
                {
                    Name = "MG 151/20",
                    MuzzleVelocityMs = 790.0,
                    RoundsPerMinute = 600.0,
                    Ammo = 250,
                    Damage = 10.0,
                    DispersionRad = 0.010,
                    ProjectileMassKg = 0.092,
                    BeltId = "lw-mg151-mgeschoss",
                    MuzzleOffsetBody = new Vec3(1.9, -1.08, 0.45),
                },
            },
        };
        var ws = new WeaponSystem(def, 77UL, catalogue);

        Assert.True(ws.SlotHasBelt(0));
        Assert.True(ws.SlotHasBelt(1));

        Quat q = Quat.FromHeading(0.0);
        var pos = new Vec3(0.0, 0.0, 1500.0);
        var vel = new Vec3(0.0, 130.0, 0.0);
        for (int i = 0; i < 120; i++)
        {
            ws.Step(true, q, pos, vel, FlatGround.Instance, Dt);
        }

        bool sawTracer = ws.Projectiles.Any(p => p.TracerColor != TracerColorKind.None);
        Assert.True(sawTracer);
    }

    [Theory]
    [InlineData("127-ub-b32-api", 850.0, 595.0, 695.0, 425.0, 535.0)]
    [InlineData("20mm-shvak-oz-hei", 790.0, 440.0, 545.0, 260.0, 365.0)]
    [InlineData("23mm-vya-oz-hei", 900.0, 600.0, 710.0, 415.0, 525.0)]
    [InlineData("37mm-ns37-ap-t", 880.0, 665.0, 765.0, 515.0, 625.0)]
    [InlineData("37mm-m4-he-t", 610.0, 405.0, 495.0, 280.0, 375.0)]
    [InlineData("37mm-bk37-pzgr40-apcr", 1140.0, 725.0, 865.0, 485.0, 625.0)]
    public void EasternFrontRounds_QuadraticDrag_MatchHistoricalVelocityBands(
        string ammoId, double muzzleMs, double min500Yd, double max500Yd, double min1000Yd, double max1000Yd)
    {
        QuadraticDrag_MatchesHistoricalDownrangeVelocityBand(
            ammoId, muzzleMs, min500Yd, max500Yd, min1000Yd, max1000Yd);
    }

    [Theory]
    [InlineData("vvs-shkas", 7.62, 825.0, 1800.0)]
    [InlineData("vvs-ub-127", 12.7, 850.0, 1000.0)]
    [InlineData("vvs-shvak", 20.0, 790.0, 800.0)]
    [InlineData("vvs-vya23", 23.0, 900.0, 600.0)]
    [InlineData("vvs-ns37", 37.0, 880.0, 250.0)]
    [InlineData("usaaf-37mm-m4", 37.0, 610.0, 150.0)]
    [InlineData("lw-bk37-at", 37.0, 1140.0, 160.0)]
    [InlineData("ija-77-type89", 7.7, 795.0, 850.0)]
    [InlineData("ijn-77-type92-flex", 7.7, 750.0, 600.0)]
    [InlineData("ija-127-ho103", 12.7, 770.0, 800.0)]
    [InlineData("ijn-132-type3", 13.2, 790.0, 800.0)]
    [InlineData("ijn-20-type99-mk2", 20.0, 750.0, 500.0)]
    [InlineData("ija-20-ho5", 20.0, 740.0, 800.0)]
    [InlineData("ijn-30-type5", 30.0, 730.0, 480.0)]
    [InlineData("ija-37-ho203", 37.0, 570.0, 120.0)]
    [InlineData("it-77-breda-safat", 7.7, 740.0, 850.0)]
    [InlineData("it-127-breda-safat", 12.7, 765.0, 650.0)]
    public void EasternFrontBelts_FireDeterministicallyWithZeroAllocation(
        string beltId, double expectedCaliberMm, double muzzleMs, double rpm)
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        Assert.True(catalogue.TryGetBelt(beltId, out BeltDefinition belt));

        var def = new AircraftDefinition
        {
            Id = $"ef-{beltId}",
            DisplayName = beltId,
            Weapons =
            [
                new WeaponDefinition
                {
                    Name = beltId,
                    MuzzleVelocityMs = muzzleMs,
                    RoundsPerMinute = rpm,
                    Ammo = 5000,
                    Damage = 10.0,
                    DispersionRad = 0.003,
                    BeltId = beltId,
                    MuzzleOffsetBody = new Vec3(1.5, 0.0, 0.0),
                },
            ],
        };

        var ws = new WeaponSystem(def, 99UL, catalogue);
        Assert.True(ws.SlotHasBelt(0));
        for (int i = 0; i < 480; i++)
        {
            ws.Step(true, Quat.Identity, new Vec3(0, 0, 2500), new Vec3(130, 0, 0), FlatGround.Instance, Dt);
        }

        Assert.True(ws.SlotFiredCount(0) >= belt.Rounds.Length, $"Expected full belt cycle for {beltId}");
        Assert.All(ws.Projectiles, p => Assert.Equal(expectedCaliberMm, p.CaliberMm));
        Assert.Contains(ws.Projectiles, p => p.TracerColor != TracerColorKind.None);

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => ws.Reset(),
            body: () =>
            {
                for (int i = 0; i < 480; i++)
                {
                    ws.Step(true, Quat.Identity, new Vec3(0, 0, 2500), new Vec3(130, 0, 0), FlatGround.Instance, Dt);
                }
            });
        Assert.Equal(0L, allocated);
    }

    private sealed class CountingBoundedGround(double hillPeakM, double upperBoundM) : IGroundSurface, IGroundSurfaceBounds
    {
        public int ExactCalls { get; private set; }

        public double HeightAt(double eastMeters, double northMeters)
        {
            ExactCalls++;
            double h = eastMeters > 600.0 ? hillPeakM : 20.0;
            return h;
        }

        public double UpperBoundHeightAt(double eastMeters, double northMeters) => upperBoundM;
    }

    private sealed class PlainHillGround(double hillPeakM) : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => eastMeters > 600.0 ? hillPeakM : 20.0;
    }

    [Fact]
    public void WeaponSystem_GroundSurfaceBoundsSkipsHighAltitudeQueriesWithExactImpactParity()
    {
        var def = new AircraftDefinition
        {
            Id = "bounds-test",
            DisplayName = "Bounds Test",
            Weapons =
            [
                new WeaponDefinition
                {
                    Name = "MG",
                    MuzzleVelocityMs = 800.0,
                    RoundsPerMinute = 1200.0,
                    Ammo = 100,
                    Damage = 5.0,
                    DispersionRad = 0.002,
                    MuzzleOffsetBody = new Vec3(1.0, 0.0, 0.0),
                },
            ],
        };

        var wsPlain = new WeaponSystem(def, 42UL);
        var wsBounded = new WeaponSystem(def, 42UL);
        var plain = new PlainHillGround(hillPeakM: 180.0);
        var bounded = new CountingBoundedGround(hillPeakM: 180.0, upperBoundM: 220.0);

        // Aim gently downward from 350 m MSL so projectiles fly high above 220 m then descend into the 180 m hill.
        Quat dive = Quat.FromAxisAngle(new Vec3(0.0, 1.0, 0.0), 0.18);
        var origin = new Vec3(0.0, 0.0, 350.0);
        var vel = new Vec3(100.0, 0.0, -18.0);

        for (int i = 0; i < 600; i++)
        {
            bool fire = i < 40;
            wsPlain.Step(fire, dive, origin, vel, plain, Dt);
            wsBounded.Step(fire, dive, origin, vel, bounded, Dt);
        }

        Assert.Equal(wsPlain.ImpactEventTotal, wsBounded.ImpactEventTotal);
        Assert.True(wsPlain.ImpactEventTotal > 0, "Expected projectiles to impact ground.");
        for (int i = 0; i < wsPlain.ImpactEventCount; i++)
        {
            ProjectileImpactEvent a = wsPlain.ImpactEventAt(i);
            ProjectileImpactEvent b = wsBounded.ImpactEventAt(i);
            Assert.Equal(a.Kind, b.Kind);
            Assert.Equal(a.Position.X, b.Position.X);
            Assert.Equal(a.Position.Y, b.Position.Y);
            Assert.Equal(a.Position.Z, b.Position.Z);
        }

        // Most ticks were above the 220 m upper bound and skipped exact HeightAt.
        Assert.True(bounded.ExactCalls < 4000, $"Expected bounded ground to skip high ticks, got {bounded.ExactCalls} calls.");
    }
}
