using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 1: the aircraft flies through the air mass, so a wind field and the
/// Gauss–Markov gust change the aerodynamic angles and push the aircraft off its
/// ground track. Calm air must stay identical to the pre-spec behaviour.
/// </summary>
public class WindTurbulenceTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void Crosswind_ProducesSideslip()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        sim.WindVelocityEnu = new Vec3(10.0, 0.0, 0.0); // 10 m/s crosswind (aircraft flies north)

        sim.Step(Controls.Neutral, Dt);

        Assert.True(DeterministicMath.Abs(sim.Telemetry.BetaRad) > 1e-3,
            $"expected a sideslip from the crosswind, got beta={sim.Telemetry.BetaRad}");
    }

    [Fact]
    public void Crosswind_DriftsTheGroundTrack()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var calm = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        var windy = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        windy.WindVelocityEnu = new Vec3(15.0, 0.0, 0.0);

        for (int i = 0; i < 2 * 240; i++)
        {
            calm.Step(Controls.Neutral, Dt);
            windy.Step(Controls.Neutral, Dt);
        }

        double calmDrift = DeterministicMath.Abs(calm.State.Position.X);
        double windyDrift = DeterministicMath.Abs(windy.State.Position.X);
        Assert.True(windyDrift > calmDrift + 5.0,
            $"wind should push the aircraft downwind: calm={calmDrift:F2} windy={windyDrift:F2}");
    }

    [Fact]
    public void Turbulence_IsDeterministic()
    {
        static ulong Run()
        {
            var sim = new AircraftSimulator(
                AircraftDefinition.TrainingAircraft,
                AircraftState.CreateAirborne(AircraftDefinition.TrainingAircraft, 2000.0, 120.0));
            sim.TurbulenceIntensity = 0.6;
            for (int i = 0; i < 5 * 240; i++)
            {
                sim.Step(new Controls(Elevator: 0.05, Throttle: 0.7), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.Equal(Run(), Run());
    }

    [Fact]
    public void Turbulence_ChangesTheStateVersusCalm()
    {
        static ulong Run(double intensity)
        {
            var sim = new AircraftSimulator(
                AircraftDefinition.TrainingAircraft,
                AircraftState.CreateAirborne(AircraftDefinition.TrainingAircraft, 2000.0, 120.0));
            sim.TurbulenceIntensity = intensity;
            for (int i = 0; i < 5 * 240; i++)
            {
                sim.Step(new Controls(Elevator: 0.05, Throttle: 0.7), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.NotEqual(Run(0.0), Run(0.8));
    }

    [Fact]
    public void StillAir_ProducesNoSideslip()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        sim.Step(Controls.Neutral, Dt);
        Assert.Equal(0.0, sim.Telemetry.BetaRad, 6);
    }
}