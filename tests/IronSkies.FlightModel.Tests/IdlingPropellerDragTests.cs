using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0070: a throttled engine is turned by its propeller, and that brakes the aircraft.</summary>
public sealed class IdlingPropellerDragTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static EngineModel Engine(string id, double throttle)
    {
        var engine = new EngineModel(Load(id).EngineUnits[0]);
        AtmosphereSample sea = Isa.Sample(0.0);
        for (int i = 0; i < 240; i++)
        {
            engine.Step(throttle, 1.0, 0.5, sea, Dt, 100.0);
        }

        return engine;
    }

    [Fact]
    public void ThrottledEngine_FollowsTheNacaIdlingCurve()
    {
        // NACA TR 464 table: throttled-engine over dead-engine propeller drag is 22/37 at 50 mph,
        // 60/69 at 75 mph and 100/101 at 100 mph, and thrust (no drag) at 25 mph.
        AtmosphereSample sea = Isa.Sample(0.0);
        EngineModel engine = Engine("spitfire-mk9", 0.0);
        double disc = DeterministicMath.Pi * 3.27 * 3.27 * 0.25;
        double Share(double v) => engine.IdlingPropellerDragN(v, sea)
            / (0.5 * sea.DensityKgM3 * v * v * disc * EngineModel.WindmillDragCoefficient);

        Assert.Equal(0.0, Share(11.2));
        Assert.InRange(Share(33.5), 0.70, 0.90);
        Assert.InRange(Share(44.7), 0.88, 1.00);
    }

    [Fact]
    public void Drag_FadesWithPower_AndIsLimitedByEngineFriction()
    {
        AtmosphereSample sea = Isa.Sample(0.0);
        double closed = Engine("spitfire-mk9", 0.0).IdlingPropellerDragN(60.0, sea);
        double cracked = Engine("spitfire-mk9", 0.06).IdlingPropellerDragN(60.0, sea);
        Assert.InRange(closed, 1_500.0, 2_500.0);
        Assert.InRange(cracked, 0.2 * closed, 0.8 * closed);
        Assert.Equal(0.0, Engine("spitfire-mk9", 0.20).IdlingPropellerDragN(60.0, sea));

        // Past the friction limit the drag power is constant, so a fast dive is not a dive brake.
        EngineModel engine = Engine("spitfire-mk9", 0.0);
        Assert.Equal(120.0 * engine.IdlingPropellerDragN(120.0, sea),
            200.0 * engine.IdlingPropellerDragN(200.0, sea), 3);
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("bf109-g6")]
    [InlineData("b17g")]
    [InlineData("c47")]
    public void ClosingTheThrottle_SlowsLevelFlightMoreThanAFeatheredPropeller(string id)
    {
        AircraftDefinition d = Load(id);
        Assert.True(SpeedAfterCut(d, feathered: false) < SpeedAfterCut(d, feathered: true) - 2.0);
    }

    [Fact]
    public void JetsHaveNoPropellerDrag()
    {
        IEngineModel jet = new JetEngineModel(Load("me262-a1a").EngineUnits[0]);
        Assert.Equal(0.0, jet.IdlingPropellerDragN(100.0, Isa.Sample(0.0)));
    }

    private static double SpeedAfterCut(AircraftDefinition d, bool feathered)
    {
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1_000.0, 90.0), FlatGround.Instance);
        for (int i = 0; feathered && i < sim.EngineCount; i++)
        {
            sim.SetEngineFeathered(i, true);
        }

        var assist = new FlightAssist();
        var idle = new Controls(Throttle: 0.0);
        sim.Step(idle, Dt);
        Assert.True(assist.EngageAutopilot(sim.State, sim.Telemetry, idle));
        for (int i = 0; i < 12 * 240; i++)
        {
            sim.Step(assist.Apply(sim.State, sim.Telemetry, idle, Dt), Dt);
        }

        return sim.Telemetry.SpeedMs;
    }
}
