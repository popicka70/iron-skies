using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 3: the body inertia scales with the current mass, so the same control
/// input produces a larger angular acceleration when the aircraft is lighter (less fuel).
/// </summary>
public class FuelInertiaTests
{
    private const double Dt = 1.0 / 240.0;

    private static double RollRateAfterOneStep(double fuelKg)
    {
        AircraftDefinition d = new()
        {
            Id = "inertia",
            DisplayName = "Inertia test",
            ScaleInertiaWithFuel = true,
        };
        var state = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        state.FuelKg = fuelKg;
        state.MassKg = d.EmptyMassKg + fuelKg;
        var sim = new AircraftSimulator(d, state);
        sim.Step(new Controls(Aileron: 0.5), Dt);
        return sim.State.AngularVelocityBody.X;
    }

    [Fact]
    public void LighterAircraft_RollsFasterForTheSameInput()
    {
        double full = RollRateAfterOneStep(AircraftDefinition.TrainingAircraft.FuelMassKg);
        double light = RollRateAfterOneStep(50.0);

        Assert.True(light > full,
            $"a lighter aircraft should roll faster: light={light:F6} full={full:F6}");
    }
}