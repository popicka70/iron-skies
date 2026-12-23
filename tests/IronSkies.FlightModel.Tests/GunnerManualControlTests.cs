using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class GunnerManualControlTests
{
    private const double Dt = 1.0 / 240.0;

    private static GunMountDefinition MakeMount(
        string name,
        double azMin,
        double azMax,
        double elMin,
        double elMax,
        double traverse = 90.0,
        double elRate = 90.0,
        int ammo = 400,
        OcclusionCone[]? occlusion = null) => new()
    {
        Name = name,
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 870.0,
            RoundsPerMinute = 800.0,
            Ammo = ammo,
            Damage = 4.0,
            DispersionRad = 0.002,
            ProjectileMassKg = 0.046,
        },
        GunCount = 2,
        AzimuthMinDeg = azMin,
        AzimuthMaxDeg = azMax,
        ElevationMinDeg = elMin,
        ElevationMaxDeg = elMax,
        TraverseRateDegPerSec = traverse,
        ElevationRateDegPerSec = elRate,
        Powered = true,
        CrewStationBody = Vec3.Zero,
        Occlusion = occlusion ?? Array.Empty<OcclusionCone>(),
        Source = "unit test",
    };

    [Fact]
    public void ManualTrigger_FiresOnlyWhenPressedAndSlewsToAim()
    {
        var gunner = new GunnerSystem(
            new[] { MakeMount("chin", -70, 70, -45, 25, traverse: 120, elRate: 120) },
            101);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 30.0, 10.0, trigger: false);

        for (int i = 0; i < 240; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(400, gunner.MountAmmo(0));
        Assert.InRange(gunner.MountAzimuthDeg(0), 29.5, 30.5);
        Assert.InRange(gunner.MountElevationDeg(0), 9.5, 10.5);

        gunner.SetManualAim(0, 30.0, 10.0, trigger: true);
        for (int i = 0; i < 60; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountAmmo(0) < 400, "Holding manual trigger must fire rounds.");
        Assert.True(gunner.MountFiredCount(0) > 0);
        Assert.Equal(0.0, gunner.MountBiasMrad(0));
        Assert.Equal(0.0, gunner.MountWobbleMrad(0));
    }

    [Fact]
    public void TailArc100To260_ClampsAndFiresAcross180Boundary()
    {
        // B-17G late Cheyenne tail arc [100, 260] spans 160 deg centered at 180 deg.
        GunMountDefinition tail = MakeMount("tail", 100, 260, -40, 70, traverse: 180, elRate: 180);
        var gunner = new GunnerSystem(new[] { tail }, 202);
        gunner.TakeManualControl(0);

        // Aim rear-left (-140 deg == +220 deg): strictly inside [100, 260].
        gunner.SetManualAim(0, -140.0, 15.0, trigger: true);
        for (int i = 0; i < 240; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.InRange(gunner.MountAzimuthDeg(0), -140.5, -139.5);
        Assert.True(gunner.MountAmmo(0) < 400, "Rear-left (-140 deg / 220 deg) must be allowed to fire in [100, 260].");

        // Trying to aim far past the port stop (-90 deg == +270 deg) must clamp at -100 deg (+260 deg).
        gunner.SetManualAim(0, -90.0, 0.0, trigger: false);
        Assert.InRange(gunner.MountTargetAzimuthDeg(0), -100.1, -99.9);
    }

    [Fact]
    public void LimitedArcSlew_NeverCrossesForbiddenZone()
    {
        // Tail turret moving from +110 to -110 (+250) must pass through 180, never through 0.
        GunMountDefinition tail = MakeMount("tail", 100, 260, -40, 70, traverse: 60, elRate: 60);
        var gunner = new GunnerSystem(new[] { tail }, 303);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 110.0, 0.0, trigger: false);
        for (int i = 0; i < 240 * 3; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        gunner.SetManualAim(0, -110.0, 0.0, trigger: false);
        for (int i = 0; i < 240 * 4; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            double az = gunner.MountAzimuthDeg(0);
            Assert.True(
                GunnerSystem.IsWithinMountArc(tail, az, gunner.MountElevationDeg(0)),
                $"Turret left permitted arc during slew: az={az:F2}");
        }
    }

    [Fact]
    public void Full360Turret_WrapsContinuouslyAcross180()
    {
        GunMountDefinition top = MakeMount("top", -180, 180, 0, 89);
        var gunner = new GunnerSystem(new[] { top }, 404);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 175.0, 20.0, trigger: false);
        gunner.ApplyManualAimDelta(0, 15.0, 5.0, trigger: false);

        Assert.InRange(gunner.MountTargetAzimuthDeg(0), -170.1, -169.9);
        Assert.InRange(gunner.MountTargetElevationDeg(0), 24.9, 25.1);
    }

    [Fact]
    public void OcclusionInterrupter_BlocksManualFireAndSignalsFlag()
    {
        var occlusion = new[] { new OcclusionCone(new Vec3(-1.0, 0.0, 0.0), 20.0) };
        GunMountDefinition top = MakeMount("top", -180, 180, 0, 89, traverse: 360, elRate: 360, occlusion: occlusion);
        var gunner = new GunnerSystem(new[] { top }, 505);
        gunner.TakeManualControl(0);

        // Slew directly into the tail fin occlusion cone (-X -> az 180, el 0) first.
        gunner.SetManualAim(0, 180.0, 0.0, trigger: false);
        for (int i = 0; i < 240; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        // Pulling trigger while aimed into the occlusion cone must be blocked by interrupter gear.
        gunner.SetManualAim(0, 180.0, 0.0, trigger: true);
        for (int i = 0; i < 120; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountIsOccluded(0));
        Assert.Equal(400, gunner.MountAmmo(0));

        // Elevate clear of the tail fin (30 deg > 20 deg half-angle): fires normally.
        gunner.SetManualAim(0, 180.0, 30.0, trigger: true);
        for (int i = 0; i < 60; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.False(gunner.MountIsOccluded(0));
        Assert.True(gunner.MountAmmo(0) < 400);
    }

    [Fact]
    public void ManualMount_LeavesOtherMountsUnderAiControl()
    {
        var mounts = new[]
        {
            MakeMount("chin", -70, 70, -45, 25),
            MakeMount("top", -180, 180, 0, 89),
        };
        var gunner = new GunnerSystem(mounts, 606);
        // Level aircraft heading North (body -Z is ENU +Z up); target is ahead & above.
        Quat levelNorth = Quat.FromHeading(0.0);
        gunner.AddTarget(new DamageTarget
        {
            Position = new Vec3(0.0, 350.0, 60.0),
            Velocity = Vec3.Zero,
            Radius = 5.0,
            MaxHealth = 1000.0,
            Health = 1000.0,
        });

        // Player takes chin with trigger released; top turret remains AI and engages target.
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 0.0, 0.0, trigger: false);

        for (int i = 0; i < 240 * 3; i++)
        {
            gunner.Step(levelNorth, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(400, gunner.MountAmmo(0));
        Assert.True(gunner.MountAmmo(1) < 400, "AI-controlled top turret should keep engaging targets.");

        // Releasing manual control hands chin back to AI.
        gunner.ReleaseManualControl();
        Assert.Equal(-1, gunner.ManualMountIndex);
        Assert.False(gunner.MountIsManual(0));
    }

    [Fact]
    public void KilledCrew_CannotFireManually()
    {
        var gunner = new GunnerSystem(new[] { MakeMount("chin", -70, 70, -45, 25) }, 707);
        gunner.TakeManualControl(0);
        gunner.ApplyCrewHit(Vec3.Zero, 200.0);
        gunner.SetManualAim(0, 0.0, 0.0, trigger: true);

        for (int i = 0; i < 120; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(GunnerState.Killed, gunner.MountCrewState(0));
        Assert.Equal(400, gunner.MountAmmo(0));
    }

    [Fact]
    public void ManualStep_ZeroAllocations()
    {
        GunMountDefinition[] mounts = new[] { MakeMount("top", -180, 180, 0, 89) };
        var gunner = new GunnerSystem(mounts, 808);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 45.0, 20.0, trigger: true);

        for (int i = 0; i < 2000; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                gunner = new GunnerSystem(mounts, 808);
                gunner.TakeManualControl(0);
                gunner.SetManualAim(0, 45.0, 20.0, trigger: true);
            },
            body: () =>
            {
                for (int i = 0; i < 5_000; i++)
                {
                    gunner.ApplyManualAimDelta(0, 0.05, 0.01, trigger: true);
                    gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
