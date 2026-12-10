using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class BallisticImpactFxTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class ConstantGround(double height) : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => height;
    }

    private static AircraftDefinition CreateTestFighter(params WeaponDefinition[] weapons) =>
        new()
        {
            Id = "test-strafer",
            DisplayName = "Test Strafer",
            EmptyMassKg = 2500.0,
            WingAreaM2 = 22.0,
            WingSpanM = 11.2,
            MeanChordM = 2.0,
            Weapons = weapons,
        };

    [Fact]
    public void WeaponSystem_RecordsGroundImpacts_WithInterpolatedSurfaceAndCaliber()
    {
        var def = CreateTestFighter(
            new WeaponDefinition
            {
                Name = "Hispano Mk II",
                MuzzleVelocityMs = 850.0,
                RoundsPerMinute = 600.0,
                Ammo = 10,
                Damage = 8.0,
                DispersionRad = 0.0,
                ProjectileMassKg = 0.130,
                MuzzleOffsetBody = new Vec3(1.5, -2.0, 0.0),
            },
            new WeaponDefinition
            {
                Name = ".50 M2",
                MuzzleVelocityMs = 850.0,
                RoundsPerMinute = 600.0,
                Ammo = 10,
                Damage = 3.0,
                DispersionRad = 0.0,
                ProjectileMassKg = 0.046,
                MuzzleOffsetBody = new Vec3(1.5, 2.0, 0.0),
            });

        var weapons = new WeaponSystem(def, 42UL);
        var ground = new ConstantGround(42.5);
        // Rotate body +X down by 45 degrees around +Y so rounds dive into the 42.5 m surface.
        Quat noseDown = Quat.FromAxisAngle(Vec3.UnitY, DeterministicMath.Pi / 4.0);
        Vec3 pos = new(100.0, 200.0, 120.0);

        weapons.Step(fire: true, noseDown, pos, Vec3.Zero, ground, Dt);
        Assert.Equal(2, weapons.Projectiles.Count);
        Assert.Equal(0, weapons.ImpactEventCount);

        for (int i = 0; i < 120 && weapons.Projectiles.Count > 0; i++)
        {
            weapons.Step(fire: false, noseDown, pos, Vec3.Zero, ground, Dt);
        }

        Assert.Empty(weapons.Projectiles);
        Assert.Equal(2, weapons.ImpactEventCount);
        Assert.Equal(2L, weapons.ImpactEventTotal);

        ProjectileImpactEvent e0 = weapons.ImpactEventAt(0);
        ProjectileImpactEvent e1 = weapons.ImpactEventAt(1);
        Assert.Equal(ProjectileImpactKind.Ground, e0.Kind);
        Assert.Equal(ProjectileImpactKind.Ground, e1.Kind);
        Assert.Equal(42.5, e0.Position.Z, precision: 6);
        Assert.Equal(42.5, e1.Position.Z, precision: 6);
        Assert.True(e0.Velocity.Z < 0.0);
        Assert.True(e1.Velocity.Z < 0.0);

        // One 20 mm HE cannon shell and one 12.7 mm non-explosive MG round.
        Assert.Contains(new[] { e0, e1 }, e => e.CaliberMm == 20.0 && e.Explosive);
        Assert.Contains(new[] { e0, e1 }, e => e.CaliberMm == 12.7 && !e.Explosive);
        Assert.True(weapons.TryGetImpactEvent(0, out ProjectileImpactEvent seq0));
        Assert.Equal(e0, seq0);
    }

    [Fact]
    public void WeaponSystem_RecordsTargetImpact_WithoutChangingDamageResolution()
    {
        var def = CreateTestFighter(new WeaponDefinition
        {
            Name = "MK 108",
            MuzzleVelocityMs = 540.0,
            RoundsPerMinute = 600.0,
            Ammo = 10,
            Damage = 24.0,
            DispersionRad = 0.0,
            ProjectileMassKg = 0.330,
            MuzzleOffsetBody = new Vec3(1.5, 0.0, 0.0),
        });

        var weapons = new WeaponSystem(def, 7UL);
        var ground = new ConstantGround(0.0);
        var target = new DamageTarget
        {
            Position = new Vec3(60.0, 0.0, 500.0),
            Radius = 5.0,
            MaxHealth = 100.0,
            Health = 100.0,
            Static = true,
        };
        weapons.AddTarget(target);

        // Aim due East (+X in ENU corresponds to heading +90 deg? Wait: Quat.Identity has body +X = ENU +X!).
        Quat levelEast = Quat.Identity;
        Vec3 pos = new(0.0, 0.0, 500.0);

        weapons.Step(fire: true, levelEast, pos, Vec3.Zero, ground, Dt);
        for (int i = 0; i < 80 && weapons.Projectiles.Count > 0; i++)
        {
            weapons.Step(fire: false, levelEast, pos, Vec3.Zero, ground, Dt);
        }

        Assert.Equal(76.0, target.Health, precision: 6);
        Assert.Equal(1, weapons.ImpactEventCount);
        ProjectileImpactEvent hit = weapons.ImpactEventAt(0);
        Assert.Equal(ProjectileImpactKind.Target, hit.Kind);
        Assert.Equal(30.0, hit.CaliberMm);
        Assert.True(hit.Explosive);
        Assert.InRange((hit.Position - target.Position).Length, 4.9, 5.1);
    }

    [Fact]
    public void WeaponSystem_ImpactBuffer_RespectsCapacityBoundsAndReset()
    {
        var def = CreateTestFighter(new WeaponDefinition
        {
            Name = "Rapid .303",
            MuzzleVelocityMs = 900.0,
            RoundsPerMinute = 14_400.0, // 1 round per 1/240 s tick
            Ammo = 400,
            Damage = 1.4,
            DispersionRad = 0.0,
            ProjectileMassKg = 0.0113,
            MuzzleOffsetBody = new Vec3(1.0, 0.0, 0.0),
        });

        var weapons = new WeaponSystem(def, 1234UL);
        var ground = new ConstantGround(0.0);
        Quat straightDown = Quat.FromAxisAngle(Vec3.UnitY, DeterministicMath.Pi / 2.0);
        Vec3 pos = new(0.0, 0.0, 2.0);

        // Fire 310 rounds straight down into ground 2 m below (impact on every tick).
        for (int i = 0; i < 310; i++)
        {
            weapons.Step(fire: true, straightDown, pos, Vec3.Zero, ground, Dt);
        }
        for (int i = 0; i < 10; i++)
        {
            weapons.Step(fire: false, straightDown, pos, Vec3.Zero, ground, Dt);
        }

        Assert.True(weapons.ImpactEventTotal >= 300);
        Assert.Equal(WeaponSystem.MaxImpactEvents, weapons.ImpactEventCount);

        long total = weapons.ImpactEventTotal;
        long oldest = total - WeaponSystem.MaxImpactEvents;
        Assert.False(weapons.TryGetImpactEvent(0, out _));
        Assert.False(weapons.TryGetImpactEvent(oldest - 1, out _));
        Assert.True(weapons.TryGetImpactEvent(oldest, out ProjectileImpactEvent oldestEvt));
        Assert.Equal(oldestEvt, weapons.ImpactEventAt(0));
        Assert.True(weapons.TryGetImpactEvent(total - 1, out ProjectileImpactEvent newestEvt));
        Assert.Equal(newestEvt, weapons.ImpactEventAt(WeaponSystem.MaxImpactEvents - 1));
        Assert.False(weapons.TryGetImpactEvent(total, out _));
        Assert.Equal(7.7, newestEvt.CaliberMm);
        Assert.False(newestEvt.Explosive);

        // Reset clears observational buffer, projectiles, and restores ammo.
        weapons.Reset();
        Assert.Equal(0, weapons.ImpactEventCount);
        Assert.Equal(0L, weapons.ImpactEventTotal);
        Assert.Empty(weapons.Projectiles);
        Assert.Equal(400, weapons.TotalAmmo);
        Assert.False(weapons.TryGetImpactEvent(0, out _));
    }

    [Fact]
    public void WeaponSystem_ImpactRecordingStep_AllocatesZeroBytes()
    {
        var def = CreateTestFighter(
            new WeaponDefinition
            {
                Name = "Hispano Mk II",
                MuzzleVelocityMs = 850.0,
                RoundsPerMinute = 600.0,
                Ammo = 100,
                Damage = 8.0,
                DispersionRad = 0.0,
                ProjectileMassKg = 0.130,
                MuzzleOffsetBody = new Vec3(1.5, -1.5, 0.0),
            });

        var ground = new ConstantGround(0.0);
        Quat noseDown = Quat.FromAxisAngle(Vec3.UnitY, DeterministicMath.Pi / 4.0);
        Quat straightDown = Quat.FromAxisAngle(Vec3.UnitY, DeterministicMath.Pi / 2.0);
        Vec3 pos = new(0.0, 0.0, 30.0);

        var weapons = new WeaponSystem(def, 99UL);
        var target = new DamageTarget
        {
            Position = new Vec3(18.0, -1.5, 13.0),
            Radius = 4.0,
            MaxHealth = 1000.0,
            Health = 1000.0,
            Static = true,
        };
        weapons.AddTarget(target);

        // Warm up JIT on both ground and target impact paths.
        for (int warm = 0; warm < 20; warm++)
        {
            weapons.Reset();
            target.Reset();
            weapons.Step(fire: true, noseDown, pos, Vec3.Zero, ground, Dt);
            weapons.Step(fire: true, straightDown, new Vec3(0.0, 50.0, 20.0), Vec3.Zero, ground, Dt);
            for (int t = 0; t < 40; t++)
            {
                weapons.Step(fire: false, noseDown, pos, Vec3.Zero, ground, Dt);
            }
        }

        long impactsRecorded = 0;
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                weapons.Reset();
                target.Reset();
                // Pre-spawn two in-flight rounds (one hits target, one hits ground).
                weapons.Step(fire: true, noseDown, pos, Vec3.Zero, ground, Dt);
                weapons.Step(fire: false, noseDown, pos, Vec3.Zero, ground, 0.15);
                weapons.Step(fire: true, straightDown, new Vec3(0.0, 50.0, 15.0), Vec3.Zero, ground, Dt);
            },
            body: () =>
            {
                for (int t = 0; t < 50; t++)
                {
                    weapons.Step(fire: false, noseDown, pos, Vec3.Zero, ground, Dt);
                }
                impactsRecorded = weapons.ImpactEventTotal;
            });

        Assert.Equal(0L, allocated);
        Assert.True(impactsRecorded >= 2, $"Expected >= 2 recorded impacts, got {impactsRecorded}");
    }

    [Fact]
    public void BallisticImpactFxModel_ClassifiesGroundWaterAndArmorCorrectly()
    {
        // Target hits always produce armor sparks, even above water.
        Assert.Equal(
            BallisticImpactVisualKind.ArmorSparks,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Target, isWaterSurface: true, caliberMm: 20.0, explosive: true));
        Assert.Equal(
            BallisticImpactVisualKind.ArmorSparks,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Target, isWaterSurface: false, caliberMm: 7.7, explosive: false));

        // Water hits produce water columns regardless of caliber/HE.
        Assert.Equal(
            BallisticImpactVisualKind.WaterColumn,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, isWaterSurface: true, caliberMm: 7.7, explosive: false));
        Assert.Equal(
            BallisticImpactVisualKind.WaterColumn,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, isWaterSurface: true, caliberMm: 20.0, explosive: true));

        // Ground hits distinguish MG dirt kick-ups from 20/30 mm HE cannon bursts.
        Assert.Equal(
            BallisticImpactVisualKind.GroundDirt,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, isWaterSurface: false, caliberMm: 7.7, explosive: false));
        Assert.Equal(
            BallisticImpactVisualKind.GroundDirt,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, isWaterSurface: false, caliberMm: 12.7, explosive: false));
        Assert.Equal(
            BallisticImpactVisualKind.GroundHeBurst,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, isWaterSurface: false, caliberMm: 20.0, explosive: true));
        Assert.Equal(
            BallisticImpactVisualKind.GroundHeBurst,
            BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, isWaterSurface: false, caliberMm: 30.0, explosive: true));
    }

    [Fact]
    public void BallisticImpactFxModel_IsDeterministicAndScalesWithCaliberAndHe()
    {
        BallisticImpactSample a = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundHeBurst, 0.04f, 20.0f, explosive: true, sunElevationDeg: 30.0f, seed: 0.42f);
        BallisticImpactSample b = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundHeBurst, 0.04f, 20.0f, explosive: true, sunElevationDeg: 30.0f, seed: 0.42f);
        Assert.Equal(a, b);
        Assert.Equal(
            BallisticImpactFxModel.HashSeed(123.4, -567.8, 12.0, 99L),
            BallisticImpactFxModel.HashSeed(123.4, -567.8, 12.0, 99L));

        // Monotonic caliber/HE scale progression.
        float s77 = BallisticImpactFxModel.ComputeCaliberScale(7.7f, explosive: false);
        float s127 = BallisticImpactFxModel.ComputeCaliberScale(12.7f, explosive: false);
        float s20 = BallisticImpactFxModel.ComputeCaliberScale(20.0f, explosive: true);
        float s30 = BallisticImpactFxModel.ComputeCaliberScale(30.0f, explosive: true);
        Assert.True(s77 < s127 && s127 < s20 && s20 < s30);

        // Ground MG dirt vs 20 mm HE burst: HE has bright flash core and larger plume.
        BallisticImpactSample mgDirt = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundDirt, 0.04f, 12.7f, explosive: false);
        BallisticImpactSample he20 = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundHeBurst, 0.04f, 20.0f, explosive: true);
        BallisticImpactSample he30 = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundHeBurst, 0.04f, 30.0f, explosive: true);

        Assert.Equal(0.0f, mgDirt.FlashIntensity);
        Assert.True(he20.FlashIntensity > 0.70f);
        Assert.True(he20.PlumeHeightMeters > mgDirt.PlumeHeightMeters);
        Assert.True(he30.PlumeHeightMeters > he20.PlumeHeightMeters);

        // Water column: tall slender spray spire + expanding surface foam splash ring.
        BallisticImpactSample waterEarly = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.WaterColumn, 0.20f, 20.0f, explosive: true);
        BallisticImpactSample waterMid = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.WaterColumn, 0.90f, 20.0f, explosive: true);
        Assert.True(waterEarly.PlumeHeightMeters > waterEarly.PlumeWidthMeters * 2.0f);
        Assert.True(waterEarly.RingOpacity > 0.5f);
        Assert.True(waterMid.RingRadiusMeters > waterEarly.RingRadiusMeters);
        Assert.Equal(0.0f, waterEarly.FlashIntensity);

        // Armor sparks: sharp early incandescent spark burst + dusk/night visibility boost.
        BallisticImpactSample sparksDay = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.ArmorSparks, 0.03f, 20.0f, explosive: true, sunElevationDeg: 35.0f);
        BallisticImpactSample sparksNight = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.ArmorSparks, 0.03f, 20.0f, explosive: true, sunElevationDeg: -4.0f);
        Assert.True(sparksDay.SparkIntensity > 0.75f);
        Assert.True(sparksDay.PlumeOpacity > 0.1f);
        Assert.Equal(1.0f, sparksDay.NightVisibilityBoost);
        Assert.True(sparksNight.NightVisibilityBoost > 1.5f);
    }

    [Theory]
    [InlineData(BallisticImpactVisualKind.GroundDirt, 7.7f, false)]
    [InlineData(BallisticImpactVisualKind.GroundHeBurst, 20.0f, true)]
    [InlineData(BallisticImpactVisualKind.WaterColumn, 20.0f, true)]
    [InlineData(BallisticImpactVisualKind.ArmorSparks, 12.7f, false)]
    public void BallisticImpactFxModel_DecaysCleanlyToInactive(
        BallisticImpactVisualKind kind, float caliberMm, bool explosive)
    {
        float duration = BallisticImpactFxModel.ComputeDurationSeconds(kind, caliberMm, explosive, seed: 0.5f);
        Assert.True(duration > 0.3f && duration < 5.0f);

        float age = 0.0f;
        bool active = true;
        int steps = 0;
        while (active && steps < 1000)
        {
            age = BallisticImpactFxModel.AdvanceAge(age, 0.05f, duration, out active);
            steps++;
        }

        Assert.False(active);
        BallisticImpactSample decayed = BallisticImpactFxModel.Evaluate(kind, age, caliberMm, explosive, seed: 0.5f);
        Assert.False(decayed.Active);
        Assert.Equal(0.0f, decayed.PlumeOpacity);
        Assert.Equal(0.0f, decayed.FlashIntensity);
        Assert.Equal(0.0f, decayed.RingOpacity);
        Assert.Equal(0.0f, decayed.SparkIntensity);
        Assert.Equal(0.0f, decayed.PlumeWidthMeters);
        Assert.Equal(0.0f, decayed.PlumeHeightMeters);
        Assert.Equal(0.0f, decayed.RingRadiusMeters);
    }

    [Fact]
    public void BallisticImpactFxModel_SanitizesNaNInfinityAndNegativeInputs()
    {
        Assert.False(BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundDirt, float.NaN, float.NaN, false, float.NaN, float.NaN).Active);
        Assert.False(BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.WaterColumn, float.PositiveInfinity, float.NegativeInfinity, true, float.PositiveInfinity, float.NegativeInfinity).Active);
        Assert.False(BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.ArmorSparks, -0.5f, 20.0f, true).Active);

        // Valid age with NaN caliber/sun/seed produces strictly finite active output.
        BallisticImpactSample sanitized = BallisticImpactFxModel.Evaluate(
            BallisticImpactVisualKind.GroundHeBurst, 0.05f, float.NaN, true, float.NaN, float.PositiveInfinity);
        Assert.True(sanitized.Active);
        Assert.True(float.IsFinite(sanitized.PlumeWidthMeters));
        Assert.True(float.IsFinite(sanitized.PlumeHeightMeters));
        Assert.True(float.IsFinite(sanitized.PlumeOpacity));
        Assert.True(float.IsFinite(sanitized.FlashIntensity));
        Assert.True(float.IsFinite(sanitized.NightVisibilityBoost));

        float badAge = BallisticImpactFxModel.AdvanceAge(float.NaN, float.NaN, float.NaN, out bool active);
        Assert.False(active);
        Assert.Equal(0.0f, badAge);

        float seed = BallisticImpactFxModel.HashSeed(double.NaN, double.PositiveInfinity, double.NegativeInfinity, 5L);
        Assert.InRange(seed, 0.0f, 1.0f);
    }

    [Fact]
    public void BallisticImpactFxModel_HotPath_AllocatesZeroBytes()
    {
        Span<DemoStrafeImpactSpec> demo = stackalloc DemoStrafeImpactSpec[16];
        // Warm up JIT.
        for (int i = 0; i < 500; i++)
        {
            _ = BallisticImpactFxModel.ClassifyImpact(ProjectileImpactKind.Ground, (i & 1) == 0, 20.0, true);
            _ = BallisticImpactFxModel.Evaluate((BallisticImpactVisualKind)(i & 3), 0.12f, 20.0f, true, 12.0f, 0.4f);
            _ = BallisticImpactFxModel.HashSeed(i, -i, 10.0, i);
            _ = BallisticImpactFxModel.AdvanceAge(0.1f, 0.016f, 2.0f, out _);
            _ = BallisticImpactFxModel.FillDemoPattern("ground", demo);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<DemoStrafeImpactSpec> localDemo = stackalloc DemoStrafeImpactSpec[16];
            for (int i = 0; i < 4000; i++)
            {
                BallisticImpactVisualKind kind = BallisticImpactFxModel.ClassifyImpact(
                    (i & 3) == 3 ? ProjectileImpactKind.Target : ProjectileImpactKind.Ground,
                    isWaterSurface: (i & 3) == 2,
                    caliberMm: (i & 1) == 0 ? 20.0 : 12.7,
                    explosive: (i & 1) == 0);
                float seed = BallisticImpactFxModel.HashSeed(i * 1.5, -i * 0.7, 5.0, i);
                float dur = BallisticImpactFxModel.ComputeDurationSeconds(kind, 20.0f, true, seed);
                float age = BallisticImpactFxModel.AdvanceAge(0.05f + (i % 10) * 0.05f, 0.016f, dur, out _);
                BallisticImpactSample sample = BallisticImpactFxModel.Evaluate(kind, age, 20.0f, true, 2.0f, seed);
                sink += sample.PlumeOpacity + sample.FlashIntensity + sample.RingOpacity + sample.SparkIntensity;
            }
            sink += BallisticImpactFxModel.FillDemoPattern("water", localDemo);
        });

        Assert.Equal(0L, allocated);
        Assert.True(sink > 0.0f);
    }
}
