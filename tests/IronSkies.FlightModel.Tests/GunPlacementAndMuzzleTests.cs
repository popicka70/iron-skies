using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0091 / ADR-0045 Pillar A unit tests: turret-local perpendicular multi-barrel offsets,
/// <see cref="GunMountDefinition.BarrelLengthM"/> tip projection, quad-turret asymmetric spacing,
/// <c>b17g</c> radio aft-only arc, <c>b24j</c> <c>BallTurretLift</c> binding, 12-gun
/// <c>hurricane-mk2b</c> full-slot firing, and propeller-arc clearance on <c>p51d-25</c> /
/// <c>spitfire-mk14</c>.
/// </summary>
public sealed class GunPlacementAndMuzzleTests
{
    private static string AircraftDir(string id) =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", id);

    private static GunMountDefinition MakeTurret(
        Vec3 pivot,
        int gunCount,
        double barrelLengthM,
        double[]? lateralOffsets = null,
        double azMin = -180.0,
        double azMax = 180.0,
        double elMin = -89.0,
        double elMax = 89.0) => new()
    {
        Name = "turret",
        PivotBody = pivot,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 870.0,
            RoundsPerMinute = 800.0,
            Ammo = 400,
            Damage = 4.0,
            DispersionRad = 0.0,
            ProjectileMassKg = 0.046,
        },
        GunCount = gunCount,
        BarrelLengthM = barrelLengthM,
        BarrelLateralOffsetsM = lateralOffsets,
        AzimuthMinDeg = azMin,
        AzimuthMaxDeg = azMax,
        ElevationMinDeg = elMin,
        ElevationMaxDeg = elMax,
        TraverseRateDegPerSec = 360.0,
        ElevationRateDegPerSec = 360.0,
        Powered = true,
        CrewStationBody = pivot,
        Source = "unit test",
    };

    [Fact]
    public void TurretRightAxis_IsUnitAndPerpendicularAcrossAllAimDirections()
    {
        Vec3[] dirs =
        {
            new(1.0, 0.0, 0.0),   // forward
            new(-1.0, 0.0, 0.0),  // aft
            new(0.0, 1.0, 0.0),   // starboard broadside
            new(0.0, -1.0, 0.0),  // port broadside
            new(0.0, 0.0, -1.0),  // straight up (gimbal-lock fallback)
            new(0.0, 0.0, 1.0),   // straight down (gimbal-lock fallback)
            new Vec3(0.5, -0.7, -0.5).NormalizedOrZero(),
        };

        foreach (Vec3 d in dirs)
        {
            Vec3 right = GunnerSystem.ComputeTurretRightBody(d);
            Assert.InRange(right.Length, 0.999999, 1.000001);
            Assert.Equal(0.0, right.Dot(d), precision: 9);
        }

        // Starboard broadside (+Y) has right axis aft (-X); forward (+X) has right axis starboard (+Y).
        Vec3 rightFwd = GunnerSystem.ComputeTurretRightBody(Vec3.UnitX);
        Assert.Equal(1.0, rightFwd.Y, precision: 6);
        Vec3 rightBroadside = GunnerSystem.ComputeTurretRightBody(Vec3.UnitY);
        Assert.Equal(-1.0, rightBroadside.X, precision: 6);
        Assert.Equal(0.0, rightBroadside.Y, precision: 6);
    }

    [Fact]
    public void BroadsideTwinTurret_SpacesBarrelsPerpendicularToAimAndProjectsBarrelLength()
    {
        Vec3 pivot = new(0.61, 0.0, -0.74);
        GunMountDefinition top = MakeTurret(
            pivot,
            gunCount: 2,
            barrelLengthM: 1.01,
            lateralOffsets: new[] { -0.15, 0.15 });

        // Aimed starboard broadside (+Y): barrels must project +1.01 m along +Y and space +-0.15 m along X.
        Vec3 aimStarboard = Vec3.UnitY;
        Vec3 b0 = GunnerSystem.ComputeBarrelMuzzleBody(top, aimStarboard, 0);
        Vec3 b1 = GunnerSystem.ComputeBarrelMuzzleBody(top, aimStarboard, 1);

        Assert.Equal(pivot.Y + 1.01, b0.Y, precision: 6);
        Assert.Equal(pivot.Y + 1.01, b1.Y, precision: 6);
        Assert.Equal(pivot.Z, b0.Z, precision: 6);
        Assert.Equal(pivot.Z, b1.Z, precision: 6);
        Assert.Equal(0.30, (b1 - b0).Length, precision: 6);
        Assert.Equal(0.0, (b1 - b0).Dot(aimStarboard), precision: 6);
        Assert.Equal(pivot.X + 0.15, b0.X, precision: 6);
        Assert.Equal(pivot.X - 0.15, b1.X, precision: 6);
    }

    [Fact]
    public void GunnerSystemFire_SpawnsBroadsideTwinProjectilesAtBarrelTipsWithZeroAllocation()
    {
        Vec3 pivot = new(0.0, 0.0, -1.0);
        GunMountDefinition mount = MakeTurret(
            pivot,
            gunCount: 2,
            barrelLengthM: 1.0,
            lateralOffsets: new[] { -0.20, 0.20 });

        var gunner = new GunnerSystem(new[] { mount }, randomSeed: 42);
        gunner.SetManualAim(0, targetAzimuthDeg: 90.0, targetElevationDeg: 0.0, trigger: true);

        const double dt = 1.0 / 240.0;
        // Slew mount onto 90 deg starboard broadside first (trigger off during slew).
        gunner.SetManualAim(0, targetAzimuthDeg: 90.0, targetElevationDeg: 0.0, trigger: false);
        for (int i = 0; i < 120; i++)
        {
            gunner.Step(Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, dt);
        }

        // Fire one salvo on starboard broadside (orientation = Identity so body == local ENU here).
        gunner.SetManualAim(0, targetAzimuthDeg: 90.0, targetElevationDeg: 0.0, trigger: true);
        gunner.Step(Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, dt);

        Assert.Equal(2, gunner.ActiveProjectileCount);
        Vec3 p0 = gunner.ProjectilePositionAt(0);
        Vec3 p1 = gunner.ProjectilePositionAt(1);
        // Separation must be 0.40 m along X (perpendicular to +Y aim), NOT along Y!
        Assert.Equal(0.40, System.Math.Abs(p0.X - p1.X), precision: 3);
        Assert.Equal(0.0, System.Math.Abs(p0.Y - p1.Y), precision: 3);
        // Spawned at barrel tip (Y = 1.0 m) plus one dt of muzzle velocity (870 * dt).
        Assert.InRange(p0.Y, 1.0 + 870.0 * dt - 0.05, 1.0 + 870.0 * dt + 0.05);

        // Verify zero allocation in Step with barrel-tip kinematics.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 60; i++)
            {
                gunner.Step(Quat.Identity, new Vec3(0, 0, 1000), Vec3.Zero, FlatGround.Instance, dt);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void QuadTurretBombers_LoadAsymmetricBarrelLateralOffsets()
    {
        GunMountDefinition[] halifax = GunnerLoader.LoadFromDirectory(AircraftDir("halifax-b3"));
        GunMountDefinition hTail = halifax.Single(m => m.Name == "tail");
        Assert.Equal(4, hTail.GunCount);
        Assert.Equal(new[] { -0.37, -0.30, 0.30, 0.37 }, hTail.BarrelLateralOffsetsM);
        Assert.True(hTail.BarrelLengthM > 0.5);

        Vec3 aimAft = new(-1.0, 0.0, 0.0);
        Vec3 outerL = GunnerSystem.ComputeBarrelMuzzleBody(hTail, aimAft, 0);
        Vec3 innerL = GunnerSystem.ComputeBarrelMuzzleBody(hTail, aimAft, 1);
        Vec3 innerR = GunnerSystem.ComputeBarrelMuzzleBody(hTail, aimAft, 2);
        Vec3 outerR = GunnerSystem.ComputeBarrelMuzzleBody(hTail, aimAft, 3);
        // Center gunner gap (0.60 m) is much wider than paired barrel spacing (0.07 m).
        Assert.Equal(0.07, (innerL - outerL).Length, precision: 6);
        Assert.Equal(0.60, (innerR - innerL).Length, precision: 6);
        Assert.Equal(0.07, (outerR - innerR).Length, precision: 6);

        GunMountDefinition[] lancaster = GunnerLoader.LoadFromDirectory(AircraftDir("lancaster-b1"));
        GunMountDefinition lTail = lancaster.Single(m => m.Name == "tail");
        Assert.Equal(4, lTail.GunCount);
        Assert.Equal(new[] { -0.30, -0.18, 0.18, 0.30 }, lTail.BarrelLateralOffsetsM);
        GunMountDefinition lMid = lancaster.Single(m => m.Name == "mid_upper");
        Assert.InRange(lMid.PivotBody.X, -7.0, -6.2);
    }

    [Fact]
    public void B17gRadio_IsAftOnlyAndNeverFiresForwardThroughCockpit()
    {
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(AircraftDir("b17g"));
        GunMountDefinition radio = mounts.Single(m => m.Name == "radio");

        // ADR-0047 / Spec 0096: B-17G radio room K-5 hatch is strictly aft-only [135, 225] az / [5, 65] el.
        Assert.Equal(135.0, radio.AzimuthMinDeg, precision: 3);
        Assert.Equal(225.0, radio.AzimuthMaxDeg, precision: 3);
        Assert.Equal(5.0, radio.ElevationMinDeg, precision: 3);
        Assert.Equal(65.0, radio.ElevationMaxDeg, precision: 3);
        Assert.False(GunnerSystem.IsWithinMountArc(radio, azDeg: 0.0, elDeg: 10.0));
        Assert.True(GunnerSystem.IsWithinMountArc(radio, azDeg: 180.0, elDeg: 20.0));

        // Put a target directly ahead at 12 o'clock (body +X): radio mount must never fire.
        var gunner = new GunnerSystem(new[] { radio }, randomSeed: 777);
        Quat level = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
        gunner.AddTarget(new DamageTarget
        {
            Position = new Vec3(400.0, 0.0, 1000.0),
            Velocity = Vec3.Zero,
            Radius = 5.0,
            Static = false,
        });
        for (int i = 0; i < 240 * 5; i++)
        {
            gunner.Step(level, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, 1.0 / 240.0);
        }

        Assert.Equal(radio.Gun.Ammo, gunner.MountAmmo(0));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void B24jBall_FiresOnlyWithTheGearUp(bool manual)
    {
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(AircraftDir("b24j"));
        // The top turret is fixed: the gear does not matter to it.
        foreach ((string name, double gear, bool fires) in new[]
        {
            ("ball", 0.0, true), ("ball", 0.5, false), ("ball", 1.0, false), ("top", 1.0, true),
        })
        {
            GunMountDefinition mount = mounts.Single(m => m.Name == name);
            double side = name == "ball" ? -1.0 : 1.0;
            var gunner = new GunnerSystem(new[] { mount }, randomSeed: 777) { GearPosition = gear };
            if (manual)
            {
                gunner.TakeManualControl(0);
                gunner.SetManualAim(0, 90.0, 45.0 * side, trigger: true);
            }
            else
            {
                gunner.AddTarget(new DamageTarget { Position = new Vec3(0.0, -250.0, 1000.0 + 250.0 * side), Radius = 5.0 });
            }

            Quat level = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
            for (int i = 0; i < 240 * 10; i++)
            {
                gunner.Step(level, new Vec3(0.0, 0.0, 1000.0), Vec3.Zero, FlatGround.Instance, 1.0 / 240.0);
            }

            Assert.Equal(fires, gunner.MountFiredCount(0) > 0);
            Assert.Equal(!fires, gunner.GetMountTelemetry(0).IsCutout);
        }
    }

    [Fact]
    public void B24jBallTurretAndA20gTurrets_LoadRetractNodeAndModeledMounts()
    {
        GunMountDefinition[] b24 = GunnerLoader.LoadFromDirectory(AircraftDir("b24j"));
        GunMountDefinition ball = b24.Single(m => m.Name == "ball");
        Assert.Equal("BallTurretLift", ball.RetractNode);
        Assert.Equal(-4.50, ball.PivotBody.X, precision: 2);
        // Where the ball hangs in flight: modeled at 1.42, lowered 0.33 m with the gear up (spec 0119).
        Assert.Equal(1.75, ball.PivotBody.Z, precision: 2);

        GunMountDefinition[] a20 = GunnerLoader.LoadFromDirectory(AircraftDir("a20g"));
        Assert.Equal(2, a20.Length);
        Assert.Equal(2, a20.Single(m => m.Name == "dorsal").GunCount);
        Assert.Equal(1, a20.Single(m => m.Name == "ventral").GunCount);
    }

    [Fact]
    public void HurricaneMk2b_AllTwelveSlotsFireWithPositiveBodyZ()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(AircraftDir("hurricane-mk2b"));
        Assert.Equal(12, def.Weapons.Length);
        Assert.All(def.Weapons, w => Assert.True(w.MuzzleOffsetBody.Z > 0.2, $"{w.Name} Z={w.MuzzleOffsetBody.Z}"));

        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1000.0, 110.0));
        sim.Step(new Controls(Throttle: 0.8, Fire: true), 1.0 / 240.0);

        Assert.Equal(12, sim.Weapons.SlotCount);
        for (int s = 0; s < 12; s++)
        {
            Assert.True(sim.Weapons.SlotFiredCount(s) >= 1, $"slot {s} must fire");
        }
    }

    [Fact]
    public void P51d25AndSpitfireMk14_UnsynchronizedWingGunsClearPropellerDisc()
    {
        AircraftDefinition p51 = AircraftLoader.LoadFromDirectory(AircraftDir("p51d-25"));
        double p51RProp = 0.5 * p51.PropellerDiameterM;
        Assert.All(p51.Weapons, w =>
        {
            Assert.False(w.Synchronized);
            Assert.True(System.Math.Abs(w.MuzzleOffsetBody.Y) > p51RProp + 0.05,
                $"p51d-25 {w.Name} |Y|={System.Math.Abs(w.MuzzleOffsetBody.Y):F3} <= R_prop+0.05={p51RProp + 0.05:F3}");
            Assert.True(w.MuzzleOffsetBody.Z > 0.4, $"p51d-25 {w.Name} Z={w.MuzzleOffsetBody.Z} (must be +Z down)");
        });

        AircraftDefinition mk14 = AircraftLoader.LoadFromDirectory(AircraftDir("spitfire-mk14"));
        double mk14RProp = 0.5 * mk14.PropellerDiameterM;
        Assert.All(mk14.Weapons, w =>
        {
            Assert.False(w.Synchronized);
            Assert.True(System.Math.Abs(w.MuzzleOffsetBody.Y) > mk14RProp + 0.05,
                $"spitfire-mk14 {w.Name} |Y|={System.Math.Abs(w.MuzzleOffsetBody.Y):F3} <= R_prop+0.05={mk14RProp + 0.05:F3}");
        });
    }
}
