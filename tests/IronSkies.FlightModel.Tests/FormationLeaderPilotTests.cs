using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class FormationLeaderPilotTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void LeaderPilot_ReachesRouteWithinThreeHundredMeters()
    {
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 1200.0),
            VelocityEnu = new Vec3(0.0, 105.0, 0.0),
            Orientation = Quat.FromHeading(0.0),
            MassKg = 15_000.0,
            FuelKg = 2_000.0,
        };
        var pilot = new FormationLeaderPilot(
        [
            new(new Vec3(0.0, 2000.0, 1200.0), 105.0, 4.0),
            new(new Vec3(0.0, 5000.0, 1200.0), 105.0, 4.0),
            new(new Vec3(0.0, 8000.0, 1200.0), 105.0, 4.0),
        ]);
        double heading = 0.0;
        double maximumBank = 0.0;

        for (int tick = 0; tick < 240 * 240; tick++)
        {
            _ = pilot.Compute(state, Dt);
            maximumBank = DeterministicMath.Max(
                maximumBank,
                DeterministicMath.Abs(pilot.DesiredBankRad));
            double turnRate = 9.80665
                * DeterministicMath.Sin(pilot.DesiredBankRad)
                / (105.0 * DeterministicMath.Cos(pilot.DesiredBankRad));
            heading += turnRate * Dt;
            state.Orientation = Quat.FromHeading(heading);
            state.VelocityEnu = state.Orientation.Rotate(new Vec3(105.0, 0.0, 0.0));
            state.Position += state.VelocityEnu * Dt;
        }

        Assert.True(state.IsFinite);
        Assert.True(
            pilot.RouteComplete,
            $"stopped at waypoint {pilot.WaypointIndex}, position {state.Position}");
        Assert.True(maximumBank <= 20.0 * DeterministicMath.DegToRad);
    }

    [Fact]
    public void LeaderPilot_HoldsAirspeedAndDoesNotExceedBankLimit()
    {
        AircraftDefinition definition = Load("b26b");
        var simulator = new AircraftSimulator(
            definition,
            AircraftState.CreateAirborne(definition, 1400.0, 105.0));
        var pilot = new FormationLeaderPilot(
        [
            new(new Vec3(0.0, 12_000.0, 1400.0), 105.0, 3.0),
        ]);
        double maximumBank = 0.0;

        for (int tick = 0; tick < 40 * 240; tick++)
        {
            simulator.Step(pilot.Compute(simulator.State, Dt), Dt);
            maximumBank = DeterministicMath.Max(
                maximumBank,
                DeterministicMath.Abs(Bank(simulator.State)));
        }

        double speedError = DeterministicMath.Abs(simulator.State.VelocityEnu.Length - 105.0);
        Assert.True(
            speedError <= 5.25,
            $"airspeed {simulator.State.VelocityEnu.Length:F2} m/s, error {speedError:F2}");
        Assert.True(maximumBank <= 20.0 * DeterministicMath.DegToRad);
        Assert.True(simulator.State.Position.Z > 300.0);
    }

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Fact]
    public void FlightPathHoldCorrectsASinkBeforeAltitudeDrops()
    {
        var state = new AircraftState
        {
            Position = new Vec3(0, 0, 6000),
            Orientation = Quat.FromHeading(0),
            VelocityEnu = new Vec3(0, 105, -3),
        };
        var pilot = new FormationLeaderPilot(
            [new(new Vec3(0, 2000, 6000), 105, 4)],
            controlFlightPathAngle: true);

        Assert.True(pilot.Compute(state, Dt).Elevator > 0);
        state.VelocityEnu = new Vec3(0, 105, 3);
        Assert.True(pilot.Compute(state, Dt).Elevator < 0);
    }

    private static double Bank(AircraftState state)
    {
        Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -state.Orientation.Rotate(Vec3.UnitZ);
        return DeterministicMath.Atan2(-right.Z, up.Z);
    }
}
