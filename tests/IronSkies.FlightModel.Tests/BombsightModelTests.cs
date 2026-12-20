using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class BombsightModelTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public BombsightModelTests(ITestOutputHelper output) => _output = output;

    private sealed class FlatZeroGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
    }

    private sealed class StubSphereFrame : ICombatFrame
    {
        private const double Radius = 6_371_000.0;
        public Vec3 ToWorldPoint(Vec3 local) => new(local.X, local.Y, Radius + local.Z);
        public Vec3 ToWorldVector(Vec3 local) => local;
        public Vec3 ToLocalPoint(Vec3 world) => new(world.X, world.Y, world.Z - Radius);
        public Vec3 ToLocalVector(Vec3 world) => world;
        public Vec3 Acceleration(Vec3 world, Vec3 velocity, out double atmosphereAltitude)
        {
            atmosphereAltitude = world.Length - Radius;
            return world.NormalizedOrZero() * -9.80665;
        }
        public bool TryGroundContact(Vec3 world, out Vec3 contact)
        {
            double len = world.Length;
            contact = len > 0.0 ? world * (Radius / len) : new Vec3(0.0, 0.0, Radius);
            return len <= Radius;
        }
    }

    private static StoreDefinition AnM64() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .First(s => s.Id == "an-m64-500");

    private static StoreSystem SingleBombSystem(StoreDefinition store) =>
        new(
            new LoadoutDefinition
            {
                Name = "single",
                Stations = [new StoreStation { StoreId = store.Id, Count = 1, PositionBody = Vec3.Zero }],
            },
            new Dictionary<string, StoreDefinition>(StringComparer.Ordinal) { [store.Id] = store });

    [Fact]
    public void Solve_From6000mWith15MsCrosswind_MatchesStoreSystemWithin5m()
    {
        StoreDefinition bomb = AnM64();
        var pos = new Vec3(0.0, 0.0, 6000.0);
        var airVel = new Vec3(0.0, 105.0, 0.0); // flying North at 105 m/s TAS
        var wind = new Vec3(15.0, 0.0, 0.0);    // 15 m/s East crosswind
        var vel = airVel + wind;
        Quat orient = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);

        var input = new BombsightInput(
            PositionEnu: pos,
            VelocityEnu: vel,
            WindEnu: wind,
            Orientation: orient,
            TargetElevationM: 0.0,
            SightKind: BombsightKind.NordenM9);

        BombsightModel.Solve(in input, bomb, out BombsightSolution sol);
        Assert.True(sol.Valid);

        StoreSystem sys = SingleBombSystem(bomb);
        var ground = new FlatZeroGround();
        sys.Step(true, false, orient, pos, vel, ground, Dt, frame: null, wind: wind);

        DetonationEvent? detonation = null;
        for (int i = 0; i < 240 * 90 && sys.FallingCount > 0; i++)
        {
            sys.Step(false, false, orient, pos, vel, ground, Dt, frame: null, wind: wind);
            if (sys.DetonationCount > 0)
            {
                detonation = sys.DetonationAt(0);
            }
        }

        Assert.NotNull(detonation);
        Vec3 actual = detonation!.Value.Position;
        double dx = actual.X - sol.ImpactPointEnu.X;
        double dy = actual.Y - sol.ImpactPointEnu.Y;
        double errM = DeterministicMath.Sqrt(dx * dx + dy * dy);
        _output.WriteLine(
            $"6000m + 15m/s crosswind: solver=({sol.ImpactPointEnu.X:F2}, {sol.ImpactPointEnu.Y:F2}) " +
            $"actual=({actual.X:F2}, {actual.Y:F2}) err={errM:F3} m tFall={sol.TimeOfFallSeconds:F2}s trail={sol.TrailMeters:F1}m");
        Assert.True(errM < 5.0, $"Expected < 5 m impact error, measured {errM:F3} m");
        Assert.True(sol.ImpactPointEnu.X > 500.0, "Crosswind must drift impact eastward");
        Assert.True(sol.TrailMeters > 400.0);
        Assert.True(DeterministicMath.Abs(sol.DriftAngleRad) > 0.1);
    }

    [Fact]
    public void Solve_UniformWindIdentity_ShiftsImpactByWindTimesFallTime()
    {
        StoreDefinition bomb = AnM64();
        var pos = new Vec3(0.0, 0.0, 5000.0);
        var tas = new Vec3(0.0, 100.0, 0.0);
        var wind = new Vec3(18.0, -7.0, 0.0);
        Quat orient = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);

        var calmInput = new BombsightInput(pos, tas, Vec3.Zero, orient);
        var windInput = new BombsightInput(pos, tas + wind, wind, orient);

        BombsightModel.Solve(in calmInput, bomb, out BombsightSolution calm);
        BombsightModel.Solve(in windInput, bomb, out BombsightSolution windy);

        Assert.True(calm.Valid && windy.Valid);
        Assert.Equal(calm.TimeOfFallSeconds, windy.TimeOfFallSeconds, 6);
        Assert.Equal(calm.ImpactPointEnu.X + wind.X * windy.TimeOfFallSeconds, windy.ImpactPointEnu.X, 2);
        Assert.Equal(calm.ImpactPointEnu.Y + wind.Y * windy.TimeOfFallSeconds, windy.ImpactPointEnu.Y, 2);
    }

    [Fact]
    public void Solve_AutoReleaseAndUnitConversions_RespectBayAndHeadingGates()
    {
        StoreDefinition bomb = AnM64();
        var pos = new Vec3(0.0, 0.0, 3000.0);
        var vel = new Vec3(0.0, 100.0, 0.0);
        Quat orient = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);

        var baseIn = new BombsightInput(pos, vel, Vec3.Zero, orient, SightKind: BombsightKind.NordenM9);
        BombsightModel.Solve(in baseIn, bomb, out BombsightSolution baseSol);
        Assert.True(baseSol.Valid);
        Assert.Equal(baseSol.ReleaseDepressionRad * 6400.0 / DeterministicMath.TwoPi, baseSol.MilDepression, 9);
        Assert.Equal(baseSol.ReleaseDepressionRad * 6000.0 / DeterministicMath.TwoPi, baseSol.StrichDepression, 9);

        // Target slightly closer than drop range on track -> ready when bay open, blocked when closed.
        var target = new Vec3(0.0, baseSol.HorizontalRangeM - 5.0, 0.0);
        var openIn = baseIn with { HasTarget = true, TargetPositionEnu = target, RequireBayOpen = true, BayOpenFraction = 0.95 };
        var closedIn = openIn with { BayOpenFraction = 0.50 };
        var offHeadingIn = openIn with { TargetPositionEnu = new Vec3(150.0, baseSol.HorizontalRangeM - 5.0, 0.0) };

        BombsightModel.Solve(in openIn, bomb, out BombsightSolution openSol);
        BombsightModel.Solve(in closedIn, bomb, out BombsightSolution closedSol);
        BombsightModel.Solve(in offHeadingIn, bomb, out BombsightSolution offSol);

        Assert.True(openSol.AutoReleaseReady);
        Assert.False(closedSol.AutoReleaseReady);
        Assert.False(offSol.AutoReleaseReady);
        Assert.True(offSol.PdiDeflectionNorm > 0.2);
    }

    [Fact]
    public void ComputeOpticalDepressionAndDivePulloutClearance_ArePhysicallyMonotonic()
    {
        StoreDefinition bomb = AnM64();
        double dep30 = BombsightModel.ComputeOpticalDepressionRad(
            heightAglM: 610.0, tasMs: 154.0, diveAngleRad: 30.0 * DeterministicMath.DegToRad,
            aoaRad: 0.0, mountPitchRad: 0.0, headwindMs: 0.0, store: bomb);
        double dep45 = BombsightModel.ComputeOpticalDepressionRad(
            heightAglM: 610.0, tasMs: 154.0, diveAngleRad: 45.0 * DeterministicMath.DegToRad,
            aoaRad: 0.0, mountPitchRad: 0.0, headwindMs: 0.0, store: bomb);

        Assert.InRange(dep30 * 1000.0, 100.0, 200.0);
        Assert.True(dep45 > 0.0 && dep45 < dep30, "Steeper dive requires less gravity aim-off depression");

        double clear60 = BombsightModel.ComputeDivePulloutClearanceM(138.9, 60.0 * DeterministicMath.DegToRad, 4.2);
        Assert.InRange(clear60, 350.0, 500.0);
    }

    [Fact]
    public void Solve_DialedVectorModeAndCombatFrame_WorkCleanly()
    {
        StoreDefinition bomb = AnM64();
        var pos = new Vec3(0.0, 0.0, 4000.0);
        var vel = new Vec3(0.0, 100.0, 0.0);
        Quat orient = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);

        var dialed = new BombsightInput(
            pos, vel, Vec3.Zero, orient,
            UseDialedVectorInputs: true,
            DialedAltitudeM: 4000.0,
            DialedWindSpeedMs: 10.0,
            DialedWindFromDeg: 90.0, // East wind blowing West
            DialedTerminalVelocityMs: 228.4,
            SightKind: BombsightKind.RafMk14);
        BombsightModel.Solve(in dialed, bomb, out BombsightSolution dialedSol);
        Assert.True(dialedSol.Valid);
        Assert.True(dialedSol.ImpactPointEnu.X < -200.0, "East wind (from 090) pushes impact West");

        var frame = new StubSphereFrame();
        var globeWind = new Vec3(8.0, 0.0, 0.0);
        var globeIn = new BombsightInput(new Vec3(0.0, 0.0, 3000.0), vel + globeWind, globeWind, orient);
        BombsightModel.Solve(in globeIn, bomb, out BombsightSolution globeSol, frame);
        Assert.True(globeSol.Valid);
        Assert.True(globeSol.ImpactPointEnu.X > 150.0);
    }

    [Fact]
    public void Solve_DoesNotAllocate()
    {
        StoreDefinition bomb = AnM64();
        var input = new BombsightInput(
            new Vec3(0.0, 0.0, 6000.0),
            new Vec3(15.0, 105.0, 0.0),
            new Vec3(15.0, 0.0, 0.0),
            Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi),
            HasTarget: true,
            TargetPositionEnu: new Vec3(600.0, 3500.0, 0.0));

        for (int i = 0; i < 64; i++)
        {
            BombsightModel.Solve(in input, bomb, out _);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 500; i++)
            {
                BombsightModel.Solve(in input, bomb, out _);
            }
        });
        Assert.Equal(0, allocated);
    }
}
