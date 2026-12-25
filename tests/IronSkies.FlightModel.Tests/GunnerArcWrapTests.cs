using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class GunnerArcWrapTests
{
    private const double Dt = 1.0 / 240.0;

    private static GunMountDefinition RearMount(
        double azMin,
        double azMax,
        double? startAz = null,
        double? startEl = null,
        OcclusionCone[]? occlusion = null) => new()
    {
        Name = "tail",
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 870.0,
            RoundsPerMinute = 800.0,
            Ammo = 400,
            Damage = 4.0,
            DispersionRad = 0.002,
            ProjectileMassKg = 0.046,
        },
        GunCount = 2,
        AzimuthMinDeg = azMin,
        AzimuthMaxDeg = azMax,
        ElevationMinDeg = -40.0,
        ElevationMaxDeg = 70.0,
        TraverseRateDegPerSec = 120.0,
        ElevationRateDegPerSec = 120.0,
        Powered = false,
        CrewStationBody = Vec3.Zero,
        StartAzimuthDeg = startAz,
        StartElevationDeg = startEl,
        Occlusion = occlusion ?? Array.Empty<OcclusionCone>(),
        Source = "arc wrap unit test",
    };

    private static DamageTarget StationaryTarget(Vec3 bodyPos) => new()
    {
        Position = bodyPos,
        Velocity = Vec3.Zero,
        Radius = 5.0,
        MaxHealth = 1000.0,
        Health = 1000.0,
    };

    [Theory]
    [InlineData(140.0)]  // starboard-rear (+140 deg)
    [InlineData(-140.0)] // port-rear (-140 deg == +220 deg, previously dropped by IsWithinArc bug!)
    [InlineData(180.0)]  // dead-6
    public void AiGunner_RearWrapping100To260_FiresAtBothPortAndStarboardHalves(double targetAzDeg)
    {
        var gunner = new GunnerSystem(new[] { RearMount(100.0, 260.0) }, 1944UL)
        {
            Skill = GunnerSkill.Veteran,
        };

        double rad = targetAzDeg * DeterministicMath.DegToRad;
        Vec3 targetPos = new(300.0 * DeterministicMath.Cos(rad), 300.0 * DeterministicMath.Sin(rad), 0.0);
        gunner.AddTarget(StationaryTarget(targetPos));

        for (int i = 0; i < 240 * 4; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(
            gunner.MountAmmo(0) < 400,
            $"AI gunner on [100..260] tail arc must fire at target azimuth {targetAzDeg}° (remaining ammo={gunner.MountAmmo(0)}).");
    }

    [Theory]
    [InlineData(0.0)]    // dead ahead
    [InlineData(80.0)]   // outside starboard stop (+100)
    [InlineData(-80.0)]  // outside port stop (-100 / +260)
    public void AiGunner_RearWrapping100To260_NeverFiresOutsideArc(double targetAzDeg)
    {
        var gunner = new GunnerSystem(new[] { RearMount(100.0, 260.0) }, 1945UL)
        {
            Skill = GunnerSkill.Veteran,
        };

        double rad = targetAzDeg * DeterministicMath.DegToRad;
        Vec3 targetPos = new(300.0 * DeterministicMath.Cos(rad), 300.0 * DeterministicMath.Sin(rad), 0.0);
        gunner.AddTarget(StationaryTarget(targetPos));

        for (int i = 0; i < 240 * 4; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.Equal(400, gunner.MountAmmo(0));
    }

    [Fact]
    public void MinGreaterThanMaxWrapArc_SpawnsAtRearMidpointAndFiresBothSides()
    {
        // [150, -150] spans 60 deg centered on 180 deg.
        var gunner = new GunnerSystem(new[] { RearMount(150.0, -150.0) }, 2026UL)
        {
            Skill = GunnerSkill.Veteran,
        };

        Assert.InRange(DeterministicMath.Abs(gunner.MountAzimuthDeg(0)), 179.5, 180.5);

        // Target at port-rear -165 deg (+195 deg).
        double rad = -165.0 * DeterministicMath.DegToRad;
        gunner.AddTarget(StationaryTarget(new Vec3(300.0 * DeterministicMath.Cos(rad), 300.0 * DeterministicMath.Sin(rad), 0.0)));

        for (int i = 0; i < 240 * 4; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountAmmo(0) < 400);
    }

    [Fact]
    public void ExplicitStartAngles_AreHonoredAtConstruction()
    {
        var gunner = new GunnerSystem(new[] { RearMount(100.0, 260.0, startAz: -150.0, startEl: 15.0) }, 77UL);
        Assert.InRange(gunner.MountAzimuthDeg(0), -150.01, -149.99);
        Assert.InRange(gunner.MountElevationDeg(0), 14.99, 15.01);
    }

    [Fact]
    public void Ju52Dorsal_AutoSpawnsUnoccludedFacingAft()
    {
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "ju52-3m"));
        var gunner = new GunnerSystem(mounts, 88UL);

        GunnerMountTelemetry telemetry = gunner.GetMountTelemetry(0);
        Assert.False(telemetry.IsCutout, "ju52-3m dorsal must not spawn inside its forward occlusion cone.");
        Assert.InRange(DeterministicMath.Abs(gunner.MountAzimuthDeg(0)), 179.0, 180.5);
    }
}
