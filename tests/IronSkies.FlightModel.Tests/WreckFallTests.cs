using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0071 follow-up (owner report 2026-12-22): an aircraft destroyed in flight must fall to the
/// ground. It may never hang at the point where it broke up, or at treetop / rooftop height.
/// </summary>
public sealed class WreckFallTests
{
    private const double Dt = 1.0 / 240.0;

    public enum Kill
    {
        TailOff,
        BothWingsOff,
        CenterFuselage,
        PilotKilled,
    }

    private sealed class UniformCanopy(double heightMeters) : IForestCanopyQuery
    {
        public double CanopyHeightAt(double eastMeters, double northMeters) => heightMeters;
    }

    /// <summary>A wall across the flight path at north = 100 m, 200 m tall.</summary>
    private sealed class Wall : IObstacleField
    {
        public bool Intersects(Vec3 point) => point.Y >= 100.0 && point.Z <= 200.0;

        public bool SegmentHits(Vec3 from, Vec3 to, out double t)
        {
            t = 0.0;
            if (from.Y >= 100.0 || to.Y < 100.0 || from.Z > 200.0)
            {
                return false;
            }
            t = (100.0 - from.Y) / (to.Y - from.Y);
            return true;
        }
    }

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static void Apply(AircraftSimulator sim, Kill kill)
    {
        switch (kill)
        {
            case Kill.TailOff:
                sim.AirframeDamage.DetachPart(AirframePartId.FuselageRear);
                break;
            case Kill.BothWingsOff:
                sim.AirframeDamage.DetachPart(AirframePartId.WingInnerL);
                sim.AirframeDamage.DetachPart(AirframePartId.WingInnerR);
                break;
            case Kill.CenterFuselage:
                sim.AirframeDamage.DetachPart(AirframePartId.FuselageCenter);
                break;
            case Kill.PilotKilled:
                sim.AirframeDamage.DamagePilot(severe: true);
                break;
        }
        Assert.True(sim.AirframeDamage.IsDestroyed);
    }

    public static TheoryData<string, Kill> FleetKills()
    {
        var data = new TheoryData<string, Kill>();
        foreach (string id in new[]
                 { "spitfire-mk9", "bf109-g6", "fw190-a8", "p47d-25", "b17g", "he111-h16", "me262-a1a", "ho229-v3" })
        {
            foreach (Kill kill in Enum.GetValues<Kill>())
            {
                data.Add(id, kill);
            }
        }
        return data;
    }

    [Theory]
    [MemberData(nameof(FleetKills))]
    public void DestroyedInFlight_KeepsMomentumThenFallsToGround(string id, Kill kill)
    {
        AircraftDefinition d = Load(id);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 600.0, 120.0), FlatGround.Instance);
        sim.SetGearAndFlaps(0.0, 0.0);
        var controls = new Controls(GearDown: 0.0, Mixture: 0.9);
        sim.Step(controls, Dt);
        Apply(sim, kill);

        sim.Step(controls, Dt);
        Assert.True(sim.Destroyed);
        Assert.False(sim.Crashed, "Breaking up in the air is not an impact.");
        Assert.True(sim.State.VelocityEnu.Length > 100.0, "The wreck must keep its momentum.");

        int limit = 240 * 180;
        int tick = 0;
        for (; tick < limit && !sim.Crashed; tick++)
        {
            sim.Step(controls, Dt);
            Assert.True(sim.State.IsFinite, $"{id}/{kill} diverged at tick {tick}");
            Assert.True(sim.Destroyed);
        }

        Assert.True(sim.Crashed, $"{id}/{kill} never hit the ground, z={sim.State.Position.Z:F1}");
        Assert.Equal(CrashCause.Terrain, sim.CrashCause);
        Assert.InRange(sim.State.Position.Z, -1.0, d.WingSpanM);
    }

    [Fact]
    public void WreckFallingIntoForest_DoesNotHangInTheTreetops()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 300.0, 120.0), FlatGround.Instance,
            forestCanopy: new UniformCanopy(28.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.AirframeDamage.DetachPart(AirframePartId.FuselageRear);
        var controls = new Controls(GearDown: 0.0);

        for (int i = 0; i < 240 * 60 && !sim.Crashed; i++)
        {
            sim.Step(controls, Dt);
        }
        Assert.Equal(CrashCause.ForestCanopy, sim.CrashCause);

        for (int i = 0; i < 240 * 5; i++)
        {
            sim.Step(controls, Dt);
        }
        Assert.InRange(sim.State.Position.Z, -0.01, 0.01);
        Assert.Equal(Vec3.Zero, sim.State.VelocityEnu);
        Assert.Equal(CrashCause.ForestCanopy, sim.CrashCause);
    }

    [Fact]
    public void AircraftHittingTallStructure_DropsToItsFoot()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 120.0, 120.0), FlatGround.Instance,
            obstacles: new Wall());
        sim.SetGearAndFlaps(0.0, 0.0);
        var controls = new Controls(Throttle: 0.8, GearDown: 0.0);

        for (int i = 0; i < 240 * 5 && !sim.Crashed; i++)
        {
            sim.Step(controls, Dt);
        }
        Assert.Equal(CrashCause.Structure, sim.CrashCause);
        Vec3 impact = sim.State.Position;
        Assert.True(impact.Z > 50.0);

        for (int i = 0; i < 240 * 10; i++)
        {
            sim.Step(controls, Dt);
        }
        Assert.InRange(sim.State.Position.Z, -0.01, 0.01);
        Assert.Equal(impact.X, sim.State.Position.X);
        Assert.Equal(impact.Y, sim.State.Position.Y);
        Assert.Equal(Vec3.Zero, sim.State.VelocityEnu);
    }

    [Fact]
    public void FallingWreck_IsDeterministicAndAllocatesNothing()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        AircraftSimulator Fresh()
        {
            var s = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 300.0, 120.0), FlatGround.Instance,
                forestCanopy: new UniformCanopy(28.0));
            s.SetGearAndFlaps(0.0, 0.0);
            s.AirframeDamage.DetachPart(AirframePartId.FuselageRear);
            return s;
        }
        static void Run(AircraftSimulator s)
        {
            for (int i = 0; i < 240 * 30; i++)
            {
                s.Step(new Controls(GearDown: 0.0), Dt);
            }
        }

        AircraftSimulator a = Fresh();
        AircraftSimulator b = Fresh();
        Run(a);
        Run(b);
        Assert.Equal(a.State.StateHash(), b.State.StateHash());

        AircraftSimulator probe = Fresh();
        Assert.Equal(0L, AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => probe = Fresh(),
            body: () => Run(probe)));
    }
}
