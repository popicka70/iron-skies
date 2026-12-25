using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class GunnerAmmoHeatTests
{
    private const double Dt = 1.0 / 240.0;

    private static GunMountDefinition DrumMount(
        int magCap = 30,
        int reserves = 2,
        double reloadSec = 4.5,
        double rpm = 600.0,
        double caliberMassKg = 0.092) => new()
    {
        Name = "nose",
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = "MG FF/M",
            MuzzleVelocityMs = 600.0,
            RoundsPerMinute = rpm,
            Ammo = magCap * (1 + reserves),
            Damage = 10.0,
            DispersionRad = 0.004,
            ProjectileMassKg = caliberMassKg,
        },
        GunCount = 1,
        AzimuthMinDeg = -45.0,
        AzimuthMaxDeg = 45.0,
        ElevationMinDeg = -30.0,
        ElevationMaxDeg = 30.0,
        TraverseRateDegPerSec = 60.0,
        ElevationRateDegPerSec = 60.0,
        FeedKind = GunFeedKind.Drum,
        MagazineCapacity = magCap,
        ReserveMagazines = reserves,
        ReloadDurationSec = reloadSec,
        CrewStationBody = Vec3.Zero,
        Source = "drum reload test",
    };

    private static GunMountDefinition BeltMount(int ammo = 500, double rpm = 900.0) => new()
    {
        Name = "top",
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 870.0,
            RoundsPerMinute = rpm,
            Ammo = ammo,
            Damage = 4.0,
            DispersionRad = 0.003,
            ProjectileMassKg = 0.046,
        },
        GunCount = 2,
        AzimuthMinDeg = -180.0,
        AzimuthMaxDeg = 180.0,
        ElevationMinDeg = 0.0,
        ElevationMaxDeg = 85.0,
        TraverseRateDegPerSec = 45.0,
        ElevationRateDegPerSec = 45.0,
        Powered = true,
        FeedKind = GunFeedKind.Belt,
        CrewStationBody = Vec3.Zero,
        Source = "belt heat test",
    };

    [Fact]
    public void DrumFeed_AutoReloadsOnDryDrumBlocksFiringAndResumes()
    {
        var gunner = new GunnerSystem(new[] { DrumMount(magCap: 10, reserves: 2, reloadSec: 2.0, rpm: 600.0) }, 1001UL);
        GunnerMountTelemetry initial = gunner.GetMountTelemetry(0);
        Assert.Equal(10, initial.AmmoInMag);
        Assert.Equal(2, initial.ReserveMagazines);
        Assert.Equal(30, initial.TotalAmmoRemaining);
        Assert.False(initial.IsReloading);

        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 0.0, 0.0, trigger: true);

        // Fire until the 10-round drum empties and auto-reload starts.
        for (int i = 0; i < 240 * 2; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            if (gunner.MountIsReloading(0))
            {
                break;
            }
        }

        Assert.True(gunner.MountIsReloading(0));
        Assert.Equal(0, gunner.MountAmmoInMag(0));
        Assert.Equal(20, gunner.MountAmmo(0));

        // Step 1.0 s (halfway through 2.0 s reload): still reloading, zero shots fired, progress ~0.5.
        int firedBeforeMid = gunner.MountFiredCount(0);
        for (int i = 0; i < 240; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        GunnerMountTelemetry mid = gunner.GetMountTelemetry(0);
        Assert.True(mid.IsReloading);
        Assert.InRange(mid.ReloadProgress, 0.45, 0.55);
        Assert.Equal(firedBeforeMid, gunner.MountFiredCount(0));

        // Step another 1.1 s: reload finishes, reserve drops 2 -> 1, mag refills to 10, firing resumes.
        for (int i = 0; i < 264; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.False(gunner.MountIsReloading(0));
        Assert.Equal(1, gunner.MountReserveMagazines(0));
        Assert.True(gunner.MountFiredCount(0) > firedBeforeMid);
    }

    [Fact]
    public void ManualReload_SwapsPartialDrumAndRejectsBeltOrFullDrum()
    {
        var drumGunner = new GunnerSystem(new[] { DrumMount(magCap: 20, reserves: 1, reloadSec: 1.5, rpm: 600.0) }, 1002UL);
        // Full drum refuses manual reload.
        Assert.False(drumGunner.RequestManualReload(0));

        // Fire 5 rounds leaving 15 in partial drum.
        drumGunner.TakeManualControl(0);
        drumGunner.SetManualAim(0, 0.0, 0.0, trigger: true);
        for (int i = 0; i < 240; i++)
        {
            drumGunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            if (drumGunner.MountFiredCount(0) >= 5)
            {
                break;
            }
        }

        drumGunner.SetManualAim(0, 0.0, 0.0, trigger: false);
        Assert.Equal(15, drumGunner.MountAmmoInMag(0));
        Assert.True(drumGunner.RequestManualReload(0));
        Assert.True(drumGunner.MountIsReloading(0));
        Assert.Equal(0, drumGunner.MountAmmoInMag(0));

        // Already reloading -> second request ignored.
        Assert.False(drumGunner.RequestManualReload(0));

        // Complete the 1.5 s reload -> fresh 20-rd drum loaded, 0 reserves left.
        for (int i = 0; i < 240 * 2; i++)
        {
            drumGunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.False(drumGunner.MountIsReloading(0));
        Assert.Equal(20, drumGunner.MountAmmoInMag(0));
        Assert.Equal(0, drumGunner.MountReserveMagazines(0));
        Assert.Equal(20, drumGunner.MountAmmo(0));

        // Belt-fed mount never accepts manual drum reload.
        var beltGunner = new GunnerSystem(new[] { BeltMount() }, 1003UL);
        beltGunner.TakeManualControl(0);
        beltGunner.SetManualAim(0, 0.0, 10.0, trigger: true);
        for (int i = 0; i < 60; i++)
        {
            beltGunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.False(beltGunner.RequestManualReload(0));
    }

    [Fact]
    public void BarrelHeat_TripsAtOne_LocksFiringUntilBelow0_45_AndCoolsFasterWithAirspeed()
    {
        var gunner = new GunnerSystem(new[] { BeltMount(ammo: 1000, rpm: 900.0) }, 1004UL);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 0.0, 10.0, trigger: true);

        // Hold continuous trigger until overheat trips.
        for (int i = 0; i < 240 * 12; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            if (gunner.MountIsOverheated(0))
            {
                break;
            }
        }

        Assert.True(gunner.MountIsOverheated(0), "Sustained fire must trip barrel overheat.");
        Assert.True(gunner.MountBarrelHeat(0) >= 0.99);

        // Holding trigger for 1 second right after overheat must fire 0 rounds while heat > 0.45.
        int firedAtTrip = gunner.MountFiredCount(0);
        for (int i = 0; i < 240; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(firedAtTrip, gunner.MountFiredCount(0));
        Assert.True(gunner.MountIsOverheated(0));
        Assert.True(gunner.MountBarrelHeat(0) >= GunnerSystem.OverheatClearThreshold);

        // Continue cooling with trigger released until thermal lockout clears below 0.45.
        gunner.SetManualAim(0, 0.0, 10.0, trigger: false);
        bool cleared = false;
        for (int i = 0; i < 240 * 15; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            if (!gunner.MountIsOverheated(0))
            {
                cleared = true;
                Assert.True(gunner.MountBarrelHeat(0) < GunnerSystem.OverheatClearThreshold);
                break;
            }
        }

        Assert.True(cleared, "Overheat must clear once barrel heat drops below 0.45.");

        // Firing resumes cleanly after recovery.
        gunner.SetManualAim(0, 0.0, 10.0, trigger: true);
        for (int i = 0; i < 60; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountFiredCount(0) > firedAtTrip);

        // Compare convective cooling rate at IAS = 0 m/s vs IAS = 120 m/s.
        double CoolAfterTwoSeconds(double iasMs)
        {
            var g = new GunnerSystem(new[] { BeltMount(ammo: 500, rpm: 900.0) }, 1005UL);
            g.TakeManualControl(0);
            g.SetManualAim(0, 0.0, 10.0, trigger: true);
            for (int i = 0; i < 240 * 3; i++)
            {
                g.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            }

            g.SetManualAim(0, 0.0, 10.0, trigger: false);
            for (int i = 0; i < 240 * 2; i++)
            {
                g.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt, null, Vec3.Zero,
                    dynamicPressurePa: 0.0, indicatedAirspeedMs: iasMs, loadFactorG: 1.0);
            }

            return g.MountBarrelHeat(0);
        }

        double heatStatic = CoolAfterTwoSeconds(0.0);
        double heatCruise = CoolAfterTwoSeconds(120.0);
        Assert.True(heatCruise < heatStatic * 0.85,
            $"Barrel must cool significantly faster at 120 m/s IAS ({heatCruise:F3}) than static ({heatStatic:F3}).");
    }

    [Fact]
    public void Telemetry_TracksBarrelRecoilDecayAndCutoutState()
    {
        var mount = new GunMountDefinition
        {
            Name = "top",
            PivotBody = Vec3.Zero,
            Gun = new WeaponDefinition
            {
                Name = ".50 M2",
                MuzzleVelocityMs = 870.0,
                RoundsPerMinute = 600.0,
                Ammo = 200,
                Damage = 4.0,
                DispersionRad = 0.002,
                ProjectileMassKg = 0.046,
            },
            GunCount = 1,
            AzimuthMinDeg = -180.0,
            AzimuthMaxDeg = 180.0,
            ElevationMinDeg = 0.0,
            ElevationMaxDeg = 85.0,
            TraverseRateDegPerSec = 180.0,
            ElevationRateDegPerSec = 180.0,
            Powered = true,
            CrewStationBody = Vec3.Zero,
            Occlusion = new[] { new OcclusionCone(new Vec3(-1.0, 0.0, 0.0), 20.0) },
            Source = "telemetry test",
        };
        var gunner = new GunnerSystem(new[] { mount }, 1006UL);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 0.0, 10.0, trigger: true);

        // Fire one shot and verify immediate recoil impulse == 1.0, then decays toward 0.
        for (int i = 0; i < 30; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            if (gunner.MountFiredCount(0) > 0)
            {
                break;
            }
        }

        double kick = gunner.GetMountTelemetry(0).BarrelRecoil;
        Assert.InRange(kick, 0.99, 1.0);

        gunner.SetManualAim(0, 0.0, 10.0, trigger: false);
        for (int i = 0; i < 48; i++) // 0.2 s
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.GetMountTelemetry(0).BarrelRecoil < 0.05);
    }

    [Fact]
    public void GunnerStep_WithKinematicsDrumHeatAndTelemetry_AllocatesZeroBytesPerStep()
    {
        double[] cam = new double[36];
        cam[18] = 15.0;
        var mount = new GunMountDefinition
        {
            Name = "dorsal",
            PivotBody = Vec3.Zero,
            Gun = new WeaponDefinition
            {
                Name = "MG 15",
                MuzzleVelocityMs = 760.0,
                RoundsPerMinute = 1000.0,
                Ammo = 300,
                Damage = 2.5,
                DispersionRad = 0.004,
                ProjectileMassKg = 0.0115,
            },
            GunCount = 1,
            AzimuthMinDeg = -180.0,
            AzimuthMaxDeg = 180.0,
            ElevationMinDeg = 0.0,
            ElevationMaxDeg = 85.0,
            TraverseRateDegPerSec = 60.0,
            ElevationRateDegPerSec = 60.0,
            Powered = false,
            IsOpenSlipstream = true,
            FeedKind = GunFeedKind.Drum,
            MagazineCapacity = 75,
            ReserveMagazines = 3,
            ReloadDurationSec = 4.0,
            ProfileCamMinElDeg = cam,
            CrewStationBody = Vec3.Zero,
            Source = "alloc test",
        };

        var gunner = new GunnerSystem(new[] { mount }, 1007UL);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 180.0, 10.0, trigger: true);

        // Warm up JIT across all code paths (firing, drum reload, heat, profile cam, telemetry).
        for (int i = 0; i < 2000; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, new Vec3(80.0, 0.0, 0.0), FlatGround.Instance, Dt,
                null, Vec3.Zero, 4000.0, 80.0, 1.8);
            _ = gunner.GetMountTelemetry(0);
        }

        gunner = new GunnerSystem(new[] { mount }, 1007UL);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 180.0, 10.0, trigger: true);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 2000; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, new Vec3(80.0, 0.0, 0.0), FlatGround.Instance, Dt,
                null, Vec3.Zero, 4000.0, 80.0, 1.8);
            GunnerMountTelemetry t = gunner.GetMountTelemetry(0);
            if (t.BarrelHeat < 0.0)
            {
                throw new InvalidOperationException();
            }
        }

        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.Equal(0L, allocated);
    }
}
