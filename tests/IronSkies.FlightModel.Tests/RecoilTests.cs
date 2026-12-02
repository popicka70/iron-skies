using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 4: firing a gun produces a recoil impulse on the aircraft — the
/// projectiles carry momentum forward, so the airframe is pushed back (and, for an
/// off-centre gun, yawed). With no shots the recoil is zero.
/// </summary>
public class RecoilTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

    [Fact]
    public void Firing_ProducesABackwardRecoilImpulse()
    {
        var sim = new AircraftSimulator(Load(), AircraftState.CreateAirborne(Load(), 2000.0, 120.0));
        sim.Step(new Controls(Fire: true), Dt);

        RecoilImpulse recoil = sim.Weapons.Recoil;
        Assert.True(recoil.LinearBody.X < 0.0,
            "recoil should push the aircraft backward (−X) when firing forward (+X)");
        Assert.True(recoil.LinearBody.LengthSquared > 0.0);
    }

    [Fact]
    public void NotFiring_ProducesNoRecoil()
    {
        var sim = new AircraftSimulator(Load(), AircraftState.CreateAirborne(Load(), 2000.0, 120.0));
        for (int i = 0; i < 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Assert.Equal(0.0, sim.Weapons.Recoil.LinearBody.LengthSquared, 6);
    }

    [Fact]
    public void Recoil_ReducesForwardSpeed()
    {
        static double SpeedAfter(bool fire)
        {
            var sim = new AircraftSimulator(Load(), AircraftState.CreateAirborne(Load(), 3000.0, 160.0));
            for (int i = 0; i < 240; i++)
            {
                sim.Step(new Controls(Fire: fire), Dt);
            }

            return sim.Telemetry.SpeedMs;
        }

        double calm = SpeedAfter(false);
        double firing = SpeedAfter(true);
        Assert.True(firing < calm,
            $"recoil should slow the aircraft: calm={calm:F4} firing={firing:F4}");
    }
}