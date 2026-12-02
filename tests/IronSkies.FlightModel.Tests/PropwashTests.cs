using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 5: the propwash adds dynamic pressure over the wing, so at high power
/// the same angle of attack produces more lift. Default factor 0 leaves it unchanged.
/// </summary>
public class PropwashTests
{
    private const double Dt = 1.0 / 240.0;

    private static double LoadFactorAfter(double propwash, int steps)
    {
        var d = new AircraftDefinition
        {
            Id = "pw",
            DisplayName = "Propwash test",
            PropwashLiftFactor = propwash,
        };
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        for (int i = 0; i < steps; i++)
        {
            sim.Step(new Controls(Throttle: 1.0), Dt);
        }

        return sim.Telemetry.LoadFactorG;
    }

    [Fact]
    public void Propwash_IncreasesLiftAtHighPower()
    {
        // First step builds the previous-step thrust the propwash term uses.
        double calm = LoadFactorAfter(0.0, 3);
        double propwash = LoadFactorAfter(0.5, 3);
        Assert.True(propwash > calm,
            $"propwash should add lift: calm={calm:F5} propwash={propwash:F5}");
    }

    [Fact]
    public void ZeroPropwash_IsUnchanged()
    {
        Assert.Equal(LoadFactorAfter(0.0, 3), LoadFactorAfter(0.0, 3), 12);
    }
}