using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class StoreSystemDetonationTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class StubGround(GroundSurfaceKind kind) : IGroundSurface, ISurfaceMaterialQuery
    {
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) => new(kind, 0.0);
    }

    private sealed class StubForest(double height) : IForestCanopyQuery
    {
        public double CanopyHeightAt(double eastMeters, double northMeters) => height;
    }

    private sealed class StubStructureHandler : IStructureImpactHandler
    {
        public bool Hit;
        public int Detonations;
        public bool TrySegmentHit(Vec3 from, Vec3 to, out double t, out Vec3 contactPoint)
        {
            if (Hit && to.Z <= 20.0)
            {
                t = 0.5;
                contactPoint = new Vec3(to.X, to.Y, 20.0);
                return true;
            }
            t = 0.0;
            contactPoint = default;
            return false;
        }
        public void OnDetonation(Vec3 position, double damageRadiusM, double explosiveMassKg) => Detonations++;
    }

    private static LoadoutDefinition Single(string id) => new()
    {
        Name = "test",
        Stations = new[] { new StoreStation { StoreId = id, Count = 1, PositionBody = Vec3.Zero } },
    };

    private static Dictionary<string, StoreDefinition> LoadCatalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    [Theory]
    [InlineData(GroundSurfaceKind.Grass, 0.0, ImpactMediumKind.SoilGrass)]
    [InlineData(GroundSurfaceKind.DesertSand, 0.0, ImpactMediumKind.DrySand)]
    [InlineData(GroundSurfaceKind.Mud, 0.0, ImpactMediumKind.Mud)]
    [InlineData(GroundSurfaceKind.WinterSnow, 0.0, ImpactMediumKind.Snow)]
    [InlineData(GroundSurfaceKind.Concrete, 0.0, ImpactMediumKind.ConcreteTarmac)]
    [InlineData(GroundSurfaceKind.Tarmac, 0.0, ImpactMediumKind.ConcreteTarmac)]
    [InlineData(GroundSurfaceKind.Water, 0.0, ImpactMediumKind.Water)]
    [InlineData(GroundSurfaceKind.Grass, 12.0, ImpactMediumKind.ForestWoodland)]
    public void GroundDetonation_ClassifiesMediumDeterministically(
        GroundSurfaceKind surface, double canopyH, ImpactMediumKind expected)
    {
        var cat = LoadCatalogue();
        var sys = new StoreSystem(Single("an-m64-500"), cat)
        {
            ForestCanopyQuery = canopyH > 0.0 ? new StubForest(canopyH) : null,
        };
        var ground = new StubGround(surface);
        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 30), Vec3.Zero, ground, Dt);

        DetonationEvent? got = null;
        for (int i = 0; i < 240 * 10 && sys.FallingCount > 0; i++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 30), Vec3.Zero, ground, Dt);
            if (sys.DetonationCount > 0) got = sys.DetonationAt(0);
        }

        Assert.NotNull(got);
        Assert.Equal(expected, got!.Value.Medium);
        Assert.Equal(WarheadClass.GeneralPurpose, got.Value.Warhead);
        Assert.Equal(ExplosiveFillerKind.Tnt, got.Value.Filler);
        Assert.Equal(DetonationEventKind.Explosive, got.Value.EventKind);
        Assert.True(got.Value.ImpactVelocity.Z < -10.0);
    }

    [Fact]
    public void DelayedFuzeOnFlatGround_EmitsKineticThenBuriedDetonation()
    {
        var delayed = new StoreDefinition
        {
            Id = "sap-test",
            DisplayName = "SAP Test",
            Kind = StoreKind.Bomb,
            WarheadClass = WarheadClass.SemiArmorPiercing,
            ExplosiveFiller = ExplosiveFillerKind.Amatol,
            MassKg = 227.0,
            ReferenceAreaM2 = 0.073,
            LengthM = 1.24,
            DiameterM = 0.305,
            ExplosiveMassKg = 32.0,
            DamageRadiusM = 12.0,
            Fuze = "impact+delay",
            FuzeDelaySeconds = 0.20,
        };
        var cat = new Dictionary<string, StoreDefinition> { [delayed.Id] = delayed };
        var sys = new StoreSystem(Single(delayed.Id), cat);
        var ground = new StubGround(GroundSurfaceKind.CompactedEarth);

        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 20), Vec3.Zero, ground, Dt);
        int kineticTick = -1, detTick = -1;
        DetonationEvent kinetic = default, blast = default;
        for (int t = 1; t < 240 * 5 && sys.FallingCount > 0; t++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 20), Vec3.Zero, ground, Dt);
            if (sys.ImpactFxCount > 0 && kineticTick < 0)
            {
                kineticTick = t;
                kinetic = sys.ImpactFxAt(0);
            }
            if (sys.DetonationCount > 0 && detTick < 0)
            {
                detTick = t;
                blast = sys.DetonationAt(0);
            }
        }

        Assert.True(kineticTick > 0);
        Assert.Equal(DetonationEventKind.KineticImpact, kinetic.EventKind);
        Assert.True(kinetic.IsBuriedOrInterior);
        Assert.True(detTick >= kineticTick + 45, $"Expected ~48-tick delay, got {detTick - kineticTick}");
        Assert.Equal(DetonationEventKind.Explosive, blast.EventKind);
        Assert.True(blast.IsBuriedOrInterior);
        Assert.Equal(WarheadClass.SemiArmorPiercing, blast.Warhead);
        Assert.Equal(ExplosiveFillerKind.Amatol, blast.Filler);
        Assert.Equal(ImpactMediumKind.SoilGrass, blast.Medium);
    }

    [Fact]
    public void DropTank_FullEmitsFuelDeflagration_EmptyEmitsKinetic_ZeroBlastDetonations()
    {
        var cat = LoadCatalogue();

        // Full tank
        var fullSys = new StoreSystem(Single("tank-108us"), cat);
        fullSys.Step(false, true, Quat.Identity, new Vec3(0, 0, 25), Vec3.Zero, FlatGround.Instance, Dt);
        int fullDet = 0;
        DetonationEvent? fullFx = null;
        for (int i = 0; i < 240 * 6 && fullSys.FallingCount > 0; i++)
        {
            fullSys.Step(false, false, Quat.Identity, new Vec3(0, 0, 25), Vec3.Zero, FlatGround.Instance, Dt);
            fullDet += fullSys.DetonationCount;
            if (fullSys.ImpactFxCount > 0) fullFx = fullSys.ImpactFxAt(0);
        }
        Assert.Equal(0, fullDet);
        Assert.NotNull(fullFx);
        Assert.Equal(DetonationEventKind.FuelDeflagration, fullFx!.Value.EventKind);
        Assert.Equal(WarheadClass.FuelTank, fullFx.Value.Warhead);
        Assert.Equal(ExplosiveFillerKind.HydrocarbonFuel, fullFx.Value.Filler);
        Assert.InRange(fullFx.Value.FuelMassKg, 330.0, 332.0);

        // Empty tank
        var emptySys = new StoreSystem(Single("tank-108us"), cat);
        emptySys.ConsumeFuel(331.0);
        emptySys.Step(false, true, Quat.Identity, new Vec3(0, 0, 25), Vec3.Zero, FlatGround.Instance, Dt);
        DetonationEvent? emptyFx = null;
        for (int i = 0; i < 240 * 6 && emptySys.FallingCount > 0; i++)
        {
            emptySys.Step(false, false, Quat.Identity, new Vec3(0, 0, 25), Vec3.Zero, FlatGround.Instance, Dt);
            if (emptySys.ImpactFxCount > 0) emptyFx = emptySys.ImpactFxAt(0);
        }
        Assert.NotNull(emptyFx);
        Assert.Equal(DetonationEventKind.KineticImpact, emptyFx!.Value.EventKind);
        Assert.Equal(0.0, emptyFx.Value.FuelMassKg);
    }

    [Fact]
    public void StructureImpact_SetsUrbanStructureMedium()
    {
        var cat = LoadCatalogue();
        var handler = new StubStructureHandler { Hit = true };
        var sys = new StoreSystem(Single("uk-mc-500"), cat, handler);
        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 35), Vec3.Zero, FlatGround.Instance, Dt);
        DetonationEvent? got = null;
        for (int i = 0; i < 240 * 5 && sys.FallingCount > 0; i++)
        {
            sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 35), Vec3.Zero, FlatGround.Instance, Dt);
            if (sys.DetonationCount > 0) got = sys.DetonationAt(0);
        }

        Assert.NotNull(got);
        Assert.Equal(ImpactMediumKind.UrbanStructure, got!.Value.Medium);
        Assert.Equal(1, handler.Detonations);
    }

    [Fact]
    public void Step_AllocatesZeroBytes()
    {
        var cat = LoadCatalogue();
        var ground = new StubGround(GroundSurfaceKind.Grass);
        StoreSystem sys = null!;

        // A fresh drop per attempt, so every attempt covers the whole fall and the detonation.
        long allocated = AllocationProbe.MinAllocatedBytes(
            () =>
            {
                sys = new StoreSystem(Single("an-m64-500"), cat);
                sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 50), new Vec3(50, 0, 0), ground, Dt);
                sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 50), new Vec3(50, 0, 0), ground, Dt);
                Assert.True(sys.FallingCount > 0);
            },
            () =>
            {
                for (int i = 0; i < 600 && sys.FallingCount > 0; i++)
                {
                    sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 50), new Vec3(50, 0, 0), ground, Dt);
                }
            });
        Assert.Equal(0L, allocated);
    }
}
