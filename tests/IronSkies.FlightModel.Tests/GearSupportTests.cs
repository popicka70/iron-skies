using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Every shipped aircraft must stand on its gear with travel to spare and roll under full
/// throttle. A leg whose static compression reaches <c>maxCompression</c> lets the body sink
/// onto the ground and the aircraft never moves (the Ju 88 takeoff test held 0 m/s for 45 s
/// with 0.51 m static compression on 0.38 m legs).
/// </summary>
public class GearSupportTests
{
    private const double Dt = 1.0 / 240.0;
    private const double Gravity = 9.80665;

    public static IEnumerable<object[]> AircraftIds() =>
        Directory.GetDirectories(Path.Combine(AppContext.BaseDirectory, "aircraft"))
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(dir => new object[] { Path.GetFileName(dir) })
            .OrderBy(row => (string)row[0], StringComparer.Ordinal);

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Theory]
    [MemberData(nameof(AircraftIds))]
    public void StaticCompression_LeavesTravelOnEveryLeg(string id)
    {
        AircraftDefinition d = Load(id);
        GearLeg[] main = d.GearLegs.Where(leg => leg.ContactBody.X > 0.0).ToArray();
        GearLeg[] tail = d.GearLegs.Where(leg => leg.ContactBody.X <= 0.0).ToArray();
        Assert.NotEmpty(main);
        Assert.NotEmpty(tail);

        // Moment balance about the centre of gravity (x = 0) at full internal fuel.
        double weight = d.MassKg * Gravity;
        double xMain = main.Average(leg => leg.ContactBody.X);
        double xTail = tail.Average(leg => leg.ContactBody.X);
        double tailLoad = weight * xMain / (xMain - xTail);
        double mainLoad = weight - tailLoad;

        foreach (GearLeg leg in main)
        {
            double compression = mainLoad / main.Length / leg.SpringNPerMeter;
            Assert.True(compression < 0.75 * leg.MaxCompressionMeters,
                $"{id} main leg static compression {compression:F2} m of {leg.MaxCompressionMeters:F2} m");
        }

        foreach (GearLeg leg in tail)
        {
            double compression = tailLoad / tail.Length / leg.SpringNPerMeter;
            Assert.True(compression < 0.75 * leg.MaxCompressionMeters,
                $"{id} tail leg static compression {compression:F2} m of {leg.MaxCompressionMeters:F2} m");
        }
    }

    [Theory]
    [MemberData(nameof(AircraftIds))]
    public void TakeoffPilot_RollsOnTheGround(string id)
    {
        AircraftDefinition d = Load(id);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        var pilot = new TakeoffPilot(d);

        // A turbojet spools idle -> full over ~15 s (spec 0011 S3), so it needs
        // longer than a piston type to show a ground roll; the 10 m/s assertion
        // is unchanged.
        int seconds = d.EngineUnits.Any(engine => engine.IsJet) ? 20 : 10;
        for (int i = 0; i < seconds * 240; i++)
        {
            sim.Step(pilot.Compute(sim.State, sim.Telemetry, Dt), Dt);
        }

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.State.VelocityEnu.Length > 10.0,
            $"{id} reached only {sim.State.VelocityEnu.Length:F1} m/s after {seconds} s "
            + "with the take-off pilot");
    }

    [Fact]
    public void Ju88_FirstContactDoesNotSpikeOrCancelEngineTorque()
    {
        AircraftDefinition d = Load("ju88-a4");
        AircraftState state = AircraftState.CreateOnGround(d, 0.0);
        state.Position -= Vec3.UnitZ * 0.051; // Symmetric 1 mm main-wheel compression.
        state.VelocityEnu = -Vec3.UnitZ * 4.55;
        var sim = new AircraftSimulator(d, state);

        sim.Step(new Controls(Throttle: 1.0), Dt);

        Assert.True(sim.Telemetry.OnGround);
        Assert.True(state.VelocityEnu.Z < -4.55, "One millimetre of contact should not transmit full damping.");
        Assert.True(sim.LastEngineRollMoment < -1000.0);
        Assert.Equal(0.0, sim.LastGearRollMoment, 12);
        Assert.Equal((sim.LastEngineRollMoment + sim.LastAeroRollMoment) * Dt / d.IxxKgM2,
            state.AngularVelocityBody.X, 9);
    }
}
