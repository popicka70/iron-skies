using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S2 goals 2-3 unit tests: the lead solver, the arc/occlusion and friendly-fire
/// gates, crew damage, ammunition exhaustion, determinism and zero allocation. Every number
/// is measured on this branch. The full headless engagement (per-mount numbers, skill
/// comparison) is in <see cref="GunnerEngagementTests"/>.
/// </summary>
public sealed class GunnerSystemTests
{
    private const double Dt = 1.0 / 240.0;

    private static GunMountDefinition ForwardMount(
        double azMin = -30, double azMax = 30, double elMin = -30, double elMax = 30,
        int count = 1, int ammo = 500, double rpm = 800, double muzzle = 800.0,
        OcclusionCone[]? occlusion = null) => new()
    {
        Name = "test",
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = muzzle,
            RoundsPerMinute = rpm,
            Ammo = ammo,
            Damage = 4.0,
            DispersionRad = 0.0,
            ProjectileMassKg = 0.046,
        },
        GunCount = count,
        AzimuthMinDeg = azMin,
        AzimuthMaxDeg = azMax,
        ElevationMinDeg = elMin,
        ElevationMaxDeg = elMax,
        TraverseRateDegPerSec = 90.0,
        ElevationRateDegPerSec = 90.0,
        Powered = true,
        CrewStationBody = Vec3.Zero,
        Occlusion = occlusion ?? Array.Empty<OcclusionCone>(),
        Source = "unit test",
    };

    private static DamageTarget Target(Vec3 position, Vec3 velocity, double radius = 5.0) => new()
    {
        Position = position,
        Velocity = velocity,
        Radius = radius,
        MaxHealth = 1000.0,
        Health = 1000.0,
        Static = false,
    };

    // --- goal 2: lead solver --------------------------------------------------

    [Fact]
    public void ComputeLead_HitsACrossingTargetWithinOneMetre()
    {
        // Muzzle at the origin, shooter at rest, target 500 m ahead crossing at 100 m/s.
        Vec3 lead = GunnerSystem.ComputeLead(
            Vec3.Zero, Vec3.Zero, new Vec3(500.0, 0.0, 0.0), new Vec3(0.0, 100.0, 0.0),
            800.0, out double tof);

        // Integrate the projectile (gravity drop) and the target; find the closest approach.
        Vec3 p = Vec3.Zero;
        Vec3 v = lead * 800.0;
        Vec3 t = new Vec3(500.0, 0.0, 0.0);
        double best = double.MaxValue;
        for (int i = 0; i < 2000; i++)
        {
            double time = i * 0.0005;
            t = new Vec3(500.0, 100.0 * time, 0.0);
            v = new Vec3(v.X, v.Y, v.Z - Isa.Gravity * 0.0005);
            p += v * 0.0005;
            double d = (p - t).Length;
            if (d < best)
            {
                best = d;
            }
        }

        Assert.True(tof > 0.5 && tof < 0.7, $"time of flight {tof:F3} s");
        Assert.True(best < 1.0, $"closest approach {best:F3} m (should be < 1 m)");
    }

    [Fact]
    public void ComputeLead_AccountsForGravityDrop()
    {
        // A level shot at a stationary target 400 m out must aim above the line of sight.
        Vec3 lead = GunnerSystem.ComputeLead(
            Vec3.Zero, Vec3.Zero, new Vec3(400.0, 0.0, 0.0), Vec3.Zero, 800.0, out _);
        // The launch direction must have a positive (upward) z component to beat gravity.
        Assert.True(lead.Z > 0.0, $"lead z {lead.Z:F4} must be positive (aim above the target)");
    }

    // --- goal 2: arc and friendly gates --------------------------------------

    [Fact]
    public void TargetInBlockedSector_IsNeverFiredAt()
    {
        var gunner = new GunnerSystem(new[] { ForwardMount() }, 12345);
        // Target directly behind the shooter (outside the forward -30..30 arc).
        gunner.AddTarget(Target(new Vec3(-400.0, 0.0, 0.0), Vec3.Zero));

        for (int i = 0; i < 240 * 5; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(500, gunner.MountAmmo(0));  // never fired
        Assert.Equal(0, gunner.ActiveProjectileCount);
    }

    [Fact]
    public void FriendlyInLine_BlocksTheBurst()
    {
        var gunner = new GunnerSystem(new[] { ForwardMount() }, 12345);
        gunner.AddTarget(Target(new Vec3(400.0, 0.0, 0.0), Vec3.Zero));
        var friend = new GunnerFriend { Position = new Vec3(200.0, 0.0, 0.0), ClearanceRadius = 10.0 };
        gunner.AddFriend(friend);

        for (int i = 0; i < 240 * 3; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(500, gunner.MountAmmo(0));  // the friend blocks every burst

        // Move the friend clear; the gunner now fires.
        friend.Position = new Vec3(200.0, 300.0, 0.0);
        for (int i = 0; i < 240 * 2; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountAmmo(0) < 500, "the gunner must fire once the friend is clear");
    }

    // --- goal 3: crew damage -------------------------------------------------

    [Fact]
    public void CrewHit_WoundsThenKillsAndStopsFiring()
    {
        var gunner = new GunnerSystem(new[] { ForwardMount() }, 12345);
        gunner.AddTarget(Target(new Vec3(400.0, 0.0, 0.0), Vec3.Zero));

        gunner.ApplyCrewHit(Vec3.Zero, 40.0);
        Assert.Equal(GunnerState.Wounded, gunner.MountCrewState(0));

        gunner.ApplyCrewHit(Vec3.Zero, 200.0);
        Assert.Equal(GunnerState.Killed, gunner.MountCrewState(0));

        for (int i = 0; i < 240 * 2; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(500, gunner.MountAmmo(0));  // a killed gunner never fires
    }

    [Fact]
    public void CrewHit_FarFromStation_IsIgnored()
    {
        var gunner = new GunnerSystem(new[] { ForwardMount() }, 12345);
        gunner.ApplyCrewHit(new Vec3(50.0, 50.0, 50.0), 500.0);
        Assert.Equal(GunnerState.Ok, gunner.MountCrewState(0));
    }

    // --- goal 2: ammunition --------------------------------------------------

    [Fact]
    public void Ammo_RunsOut()
    {
        var gunner = new GunnerSystem(new[] { ForwardMount(ammo: 20) }, 12345);
        gunner.AddTarget(Target(new Vec3(400.0, 0.0, 0.0), Vec3.Zero));

        for (int i = 0; i < 240 * 20; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(0, gunner.MountAmmo(0));
    }

    [Fact]
    public void Projectiles_DamageTheTarget()
    {
        // Close target (120 m) and a longer burst: this test checks the projectile->damage
        // mechanism, not the (deliberately poor) gunnery accuracy, so it must hit reliably.
        var gunner = new GunnerSystem(new[] { ForwardMount(ammo: 500) }, 12345);
        DamageTarget target = Target(new Vec3(120.0, 0.0, 0.0), Vec3.Zero);
        gunner.AddTarget(target);

        for (int i = 0; i < 240 * 6; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(target.Health < target.MaxHealth, "the target must take damage");
    }

    // --- goal 2/5: determinism and allocation -------------------------------

    [Fact]
    public void Engagement_IsDeterministicAcrossTwoRuns()
    {
        Assert.Equal(RunScenario(), RunScenario());
    }

    private static ulong RunScenario()
    {
        var gunner = new GunnerSystem(new[] { ForwardMount(azMin: -180, azMax: 180, elMin: -89, elMax: 89) }, 999);
        DamageTarget target = Target(new Vec3(400.0, 0.0, 0.0), new Vec3(0.0, 50.0, 0.0));
        gunner.AddTarget(target);
        ulong hash = 0;
        for (int i = 0; i < 240 * 6; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            hash = Hash(hash, target.Health);
            for (int p = 0; p < gunner.ActiveProjectileCount; p++)
            {
                Vec3 pos = gunner.ProjectilePositionAt(p);
                hash = Hash(hash, pos.X);
                hash = Hash(hash, pos.Y);
                hash = Hash(hash, pos.Z);
            }
        }

        return hash;
    }

    private static ulong Hash(ulong hash, double value)
    {
        long bits = BitConverter.DoubleToInt64Bits(value);
        return (hash ^ (ulong)bits) * 16777619UL;
    }

    [Fact]
    public void Step_DoesNotAllocate()
    {
        var gunner = new GunnerSystem(
            new[] { ForwardMount(azMin: -180, azMax: 180, elMin: -89, elMax: 89) }, 999);
        gunner.AddTarget(Target(new Vec3(400.0, 0.0, 0.0), new Vec3(0.0, 50.0, 0.0)));

        for (int i = 0; i < 5_000; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10_000; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.True(allocated == 0, $"gunner Step allocated {allocated} bytes over 10 000 ticks");
    }
}