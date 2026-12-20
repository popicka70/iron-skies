using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class StoreBombingPhysicsTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class MaterialGround : IGroundSurface, ISurfaceMaterialQuery
    {
        private readonly GroundSurfaceKind _kind;
        public MaterialGround(GroundSurfaceKind kind) => _kind = kind;
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) => new(_kind);
    }

    private static StoreDefinition AnM64() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .First(s => s.Id == "an-m64-500");

    private static StoreSystem MakeSystem(StoreDefinition store) =>
        new(
            new LoadoutDefinition
            {
                Name = "test",
                Stations = [new StoreStation { StoreId = store.Id, Count = 1, PositionBody = Vec3.Zero }],
            },
            new Dictionary<string, StoreDefinition>(StringComparer.Ordinal) { [store.Id] = store });

    [Fact]
    public void WaterSkip_ShallowFastDrop_Bounces1To3TimesAndArmsDelay()
    {
        StoreDefinition bomb = AnM64();
        StoreSystem sys = MakeSystem(bomb);
        sys.SetFuzeMode(BombFuzeMode.LowLevel);
        var water = new MaterialGround(GroundSurfaceKind.Water);

        // 15 m altitude at 95 m/s hits water at ~10.2 deg (< 12 deg) and > 75 m/s.
        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), water, Dt);
        int waterSplashFx = 0;
        int detonations = 0;
        double detAge = 0.0;
        double firstSplashAge = -1.0;

        for (int i = 0; i < 240 * 12 && sys.FallingCount > 0; i++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), water, Dt);
            for (int f = 0; f < sys.ImpactFxCount; f++)
            {
                if (sys.ImpactFxAt(f).Medium == ImpactMediumKind.Water
                    && sys.ImpactFxAt(f).EventKind == DetonationEventKind.KineticImpact)
                {
                    waterSplashFx++;
                    if (firstSplashAge < 0.0) firstSplashAge = (i + 1) * Dt;
                }
            }

            if (sys.DetonationCount > 0)
            {
                detonations += sys.DetonationCount;
                detAge = (i + 1) * Dt;
            }
        }

        Assert.InRange(sys.LastSkipBounceCount, 1, 3);
        Assert.True(waterSplashFx >= sys.LastSkipBounceCount);
        Assert.Equal(1, detonations);
        Assert.True(detAge - firstSplashAge >= 4.4, $"Expected ~4.5 s delay after first skip, got {detAge - firstSplashAge:F2} s");
    }

    [Fact]
    public void WaterSkip_SteepOrSlowOrNonSkipStore_DoesNotSkip()
    {
        StoreDefinition bomb = AnM64();
        var water = new MaterialGround(GroundSurfaceKind.Water);

        // Steep drop (> 12 deg).
        StoreSystem steepSys = MakeSystem(bomb);
        steepSys.SetFuzeMode(BombFuzeMode.Skip);
        steepSys.Step(true, false, Quat.Identity, new Vec3(0, 0, 100.0), new Vec3(0, 90.0, 0), water, Dt);
        for (int i = 0; i < 240 * 16 && steepSys.FallingCount > 0; i++)
        {
            steepSys.Step(false, false, Quat.Identity, new Vec3(0, 0, 100.0), new Vec3(0, 90.0, 0), water, Dt);
        }
        Assert.Equal(0, steepSys.LastSkipBounceCount);

        // Slow shallow drop (< 75 m/s).
        StoreSystem slowSys = MakeSystem(bomb);
        slowSys.SetFuzeMode(BombFuzeMode.Skip);
        slowSys.Step(true, false, Quat.Identity, new Vec3(0, 0, 8.0), new Vec3(0, 60.0, 0), water, Dt);
        for (int i = 0; i < 240 * 16 && slowSys.FallingCount > 0; i++)
        {
            slowSys.Step(false, false, Quat.Identity, new Vec3(0, 0, 8.0), new Vec3(0, 60.0, 0), water, Dt);
        }
        Assert.Equal(0, slowSys.LastSkipBounceCount);

        // Non-skip store.
        var nonSkip = new StoreDefinition
        {
            Id = "non-skip-test",
            DisplayName = "Cookie",
            Kind = StoreKind.Bomb,
            MassKg = 1000.0,
            ReferenceAreaM2 = 0.5,
            LengthM = 2.0,
            DiameterM = 0.8,
            ExplosiveMassKg = 500.0,
            DamageRadiusM = 30.0,
            WarheadClass = WarheadClass.HighCapacity,
            SkipCapable = false,
        };
        StoreSystem cookieSys = MakeSystem(nonSkip);
        cookieSys.SetFuzeMode(BombFuzeMode.Skip);
        cookieSys.Step(true, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), water, Dt);
        for (int i = 0; i < 240 * 16 && cookieSys.FallingCount > 0; i++)
        {
            cookieSys.Step(false, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), water, Dt);
        }
        Assert.Equal(0, cookieSys.LastSkipBounceCount);
    }

    [Fact]
    public void SafeFuze_ProducesKineticDudWithoutDetonationOrDamage()
    {
        StoreDefinition bomb = AnM64();
        StoreSystem sys = MakeSystem(bomb);
        sys.SetFuzeMode(BombFuzeMode.Safe);
        var target = new DamageTarget { Position = Vec3.Zero, Health = 100.0 };
        sys.AddTarget(target);
        var ground = new MaterialGround(GroundSurfaceKind.Grass);

        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 50.0), Vec3.Zero, ground, Dt);
        int detCount = 0;
        int dudFx = 0;
        for (int i = 0; i < 240 * 8 && sys.FallingCount > 0; i++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 50.0), Vec3.Zero, ground, Dt);
            detCount += sys.DetonationCount;
            if (sys.ImpactFxCount > 0 && sys.ImpactFxAt(0).EventKind == DetonationEventKind.KineticImpact)
            {
                dudFx++;
            }
        }

        Assert.Equal(0, detCount);
        Assert.Equal(1, dudFx);
        Assert.Equal(100.0, target.Health, 9);
    }

    [Theory]
    [InlineData(BombFuzeMode.Instant, 0.0)]
    [InlineData(BombFuzeMode.ShortDelay, 0.12)]
    [InlineData(BombFuzeMode.LowLevel, 4.5)]
    [InlineData(BombFuzeMode.Skip, 8.0)]
    public void SelectableFuzeModes_ApplyExpectedDelay(BombFuzeMode mode, double expectedDelay)
    {
        StoreDefinition bomb = AnM64();
        StoreSystem sys = MakeSystem(bomb);
        sys.SetFuzeMode(mode);
        var ground = new MaterialGround(GroundSurfaceKind.Grass);

        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 50.0), Vec3.Zero, ground, Dt);
        double impactTime = -1.0;
        double detTime = -1.0;
        for (int i = 0; i < 240 * 20 && sys.FallingCount > 0; i++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 50.0), Vec3.Zero, ground, Dt);
            if (impactTime < 0.0 && sys.ImpactFxCount > 0) impactTime = (i + 1) * Dt;
            if (detTime < 0.0 && sys.DetonationCount > 0) detTime = (i + 1) * Dt;
        }

        Assert.True(detTime > 0.0);
        if (expectedDelay == 0.0)
        {
            Assert.True(impactTime < 0.0);
        }
        else
        {
            Assert.InRange(detTime - impactTime, expectedDelay - 0.05, expectedDelay + 0.05);
        }
    }

    [Fact]
    public void ArmingVane_LowDropIsDudAndHighDropDetonates()
    {
        var vaned = new StoreDefinition
        {
            Id = "vaned-bomb",
            DisplayName = "Vaned",
            Kind = StoreKind.Bomb,
            MassKg = 227.0,
            ReferenceAreaM2 = 0.0995,
            LengthM = 1.5,
            DiameterM = 0.35,
            ExplosiveMassKg = 68.0,
            DamageRadiusM = 15.0,
            ArmingVaneMinSeconds = 2.0,
        };
        var ground = new MaterialGround(GroundSurfaceKind.Grass);

        StoreSystem lowSys = MakeSystem(vaned);
        lowSys.Step(true, false, Quat.Identity, new Vec3(0, 0, 10.0), Vec3.Zero, ground, Dt);
        int lowDet = 0;
        int lowDud = 0;
        for (int i = 0; i < 240 * 5 && lowSys.FallingCount > 0; i++)
        {
            lowSys.Step(false, false, Quat.Identity, new Vec3(0, 0, 10.0), Vec3.Zero, ground, Dt);
            lowDet += lowSys.DetonationCount;
            lowDud += lowSys.ImpactFxCount;
        }
        Assert.Equal(0, lowDet);
        Assert.Equal(1, lowDud);

        StoreSystem highSys = MakeSystem(vaned);
        highSys.Step(true, false, Quat.Identity, new Vec3(0, 0, 100.0), Vec3.Zero, ground, Dt);
        int highDet = 0;
        for (int i = 0; i < 240 * 10 && highSys.FallingCount > 0; i++)
        {
            highSys.Step(false, false, Quat.Identity, new Vec3(0, 0, 100.0), Vec3.Zero, ground, Dt);
            highDet += highSys.DetonationCount;
        }
        Assert.Equal(1, highDet);
    }

    [Fact]
    public void StoreSystemStep_WithWindAndFallingBomb_DoesNotAllocate()
    {
        StoreDefinition bomb = AnM64();
        var loadout = new LoadoutDefinition
        {
            Name = "alloc",
            Stations = [new StoreStation { StoreId = bomb.Id, Count = 2, PositionBody = Vec3.Zero }],
        };
        var sys = new StoreSystem(loadout, new Dictionary<string, StoreDefinition>(StringComparer.Ordinal) { [bomb.Id] = bomb });
        var ground = new MaterialGround(GroundSurfaceKind.Water);
        var wind = new Vec3(12.0, -4.0, 0.0);

        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), ground, Dt, null, wind);
        for (int i = 0; i < 32; i++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), ground, Dt, null, wind);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 15.0), new Vec3(0, 95.0, 0), ground, Dt, null, wind);
            }
        });
        Assert.Equal(0, allocated);
    }
}
