using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class AmmunitionMgFfTests
{
    private const double Dt = 1.0 / 240.0;

    private static AmmunitionCatalogue LoadCatalogue() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    [Fact]
    public void MgFfCartridgesAndBelt_LoadWithHistoricalSpecs()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();

        Assert.True(catalogue.TryGetAmmunition("20mm-mgff-minengeschoss", out AmmunitionDefinition mine));
        Assert.Equal(20.0, mine.CaliberMm, 6);
        Assert.Equal(0.0920, mine.MassKg, 6);
        Assert.Equal(0.00185, mine.DragFactorM2PerKg, 6);
        Assert.Equal(AmmunitionKind.Minengeschoss, mine.Kind);
        Assert.Equal(0.0186, mine.ExplosiveMassKg, 6);
        Assert.True(mine.BlastRadiusM >= 1.2);

        Assert.True(catalogue.TryGetAmmunition("20mm-mgff-heit-sd", out AmmunitionDefinition heit));
        Assert.Equal(20.0, heit.CaliberMm, 6);
        Assert.Equal(0.1150, heit.MassKg, 6);
        Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, heit.Kind);
        Assert.True(heit.Incendiary);
        Assert.Equal(TracerColorKind.Green, heit.TracerColor);
        Assert.Equal(2.20, heit.SelfDestructSeconds, 6);

        Assert.True(catalogue.TryGetAmmunition("20mm-mgff-api", out AmmunitionDefinition api));
        Assert.Equal(20.0, api.CaliberMm, 6);
        Assert.Equal(AmmunitionKind.ArmorPiercingIncendiary, api.Kind);
        Assert.Equal(15.0, api.PenetrationMmRha, 6);
        Assert.True(api.Incendiary);

        Assert.True(catalogue.TryGetBelt("lw-mgff", out BeltDefinition belt));
        Assert.Equal(4, belt.Rounds.Length);
        Assert.Equal("20mm-mgff-minengeschoss", belt.Rounds[0].Id);
        Assert.Equal("20mm-mgff-minengeschoss", belt.Rounds[1].Id);
        Assert.Equal("20mm-mgff-heit-sd", belt.Rounds[2].Id);
        Assert.Equal("20mm-mgff-api", belt.Rounds[3].Id);
    }

    [Fact]
    public void MgFfBeltInGunnerSystem_AppliesQuadraticDragAndZerlegerAirburst()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        var mount = new GunMountDefinition
        {
            Name = "nose",
            PivotBody = Vec3.Zero,
            Gun = new WeaponDefinition
            {
                Name = "MG FF/M",
                MuzzleVelocityMs = 600.0,
                RoundsPerMinute = 540.0,
                Ammo = 240,
                Damage = 10.0,
                DispersionRad = 0.0,
                ProjectileMassKg = 0.092,
                BeltId = "lw-mgff",
            },
            GunCount = 1,
            AzimuthMinDeg = -25.0,
            AzimuthMaxDeg = 25.0,
            ElevationMinDeg = -18.0,
            ElevationMaxDeg = 15.0,
            TraverseRateDegPerSec = 40.0,
            ElevationRateDegPerSec = 38.0,
            FeedKind = GunFeedKind.Drum,
            MagazineCapacity = 30,
            ReserveMagazines = 7,
            ReloadDurationSec = 4.5,
            CrewStationBody = Vec3.Zero,
            Source = "He 111 H-16 A-Stand MG FF/M unit test",
        };

        var gunner = new GunnerSystem(new[] { mount }, 555UL, catalogue);
        Assert.True(gunner.MountHasBelt(0));
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 0.0, 0.0, trigger: true);

        // Fire 4 rounds (cycles through M-Geschoss, M-Geschoss, HEI-T Zerleger, AP-I).
        for (int i = 0; i < 100; i++)
        {
            gunner.Step(Quat.Identity, new Vec3(0.0, 0.0, 3000.0), Vec3.Zero, FlatGround.Instance, Dt);
            if (gunner.MountFiredCount(0) >= 4)
            {
                break;
            }
        }

        Assert.True(gunner.MountFiredCount(0) >= 4);
        gunner.SetManualAim(0, 0.0, 0.0, trigger: false);

        double speedAfterOneSec = 0.0;
        bool sawAirburst = false;
        for (int i = 0; i < 240 * 3; i++)
        {
            gunner.Step(Quat.Identity, new Vec3(0.0, 0.0, 3000.0), Vec3.Zero, FlatGround.Instance, Dt);
            if (i == 240 && gunner.ActiveProjectileCount > 0)
            {
                speedAfterOneSec = gunner.ProjectileVelocityAt(0).Length;
            }

            for (int e = 0; e < gunner.ImpactEventCount; e++)
            {
                if (gunner.ImpactEventAt(e).Kind == ProjectileImpactKind.Airburst)
                {
                    sawAirburst = true;
                }
            }
        }

        Assert.InRange(speedAfterOneSec, 280.0, 520.0);
        Assert.True(sawAirburst, "20mm-mgff-heit-sd must emit ProjectileImpactKind.Airburst at self-destruct (~2.2 s).");
    }
}
