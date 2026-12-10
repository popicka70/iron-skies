using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 remaining work 4: propwash on the tail. At high power and low speed the
/// slipstream raises the dynamic pressure the elevator and rudder see, so the same control
/// deflection produces more pitch/yaw moment. The effect fades as airspeed rises. Default
/// factor 0 leaves the pre-spec behaviour byte-identical.
/// </summary>
public class PropwashTailTests
{
    private const double Dt = 1.0 / 240.0;

    // 1500 hp constant: at 15 m/s the thrust is static-capped (30 kN) but at 60 m/s it is
    // power-limited (~15.8 kN), so the slipstream dynamic pressure falls with airspeed.
    private static EnginePowerTable ConstantPower() =>
        new(new[] { 0.0, 20_000.0 }, new[] { 1_500.0, 1_500.0 });

    /// <summary>One step from a level airborne state; returns (pitch rate, yaw rate).</summary>
    private static (double pitch, double yaw) Step1(
        double factor, double speed, double throttle, double elevator, double rudder,
        params double[] engineY)
    {
        var engines = new EngineDefinition[engineY.Length];
        for (int i = 0; i < engineY.Length; i++)
        {
            engines[i] = new EngineDefinition
            {
                Id = $"e{i}",
                PositionBody = new Vec3(0.0, engineY[i], 0.0),
                PropellerDiameterM = 3.0,
                MaxStaticThrustN = 30_000.0,
                EnginePower = ConstantPower(),
            };
        }

        var d = new AircraftDefinition
        {
            Id = "pt",
            DisplayName = "Propwash tail test",
            PropwashTailFactor = factor,
            Engines = engines,
        };
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, speed));
        sim.Step(new Controls(Elevator: elevator, Rudder: rudder, Throttle: throttle), Dt);
        return (sim.State.AngularVelocityBody.Y, sim.State.AngularVelocityBody.Z);
    }

    [Fact]
    public void PropwashTailOff_TrajectoryIsBitForBitIdentical()
    {
        // Default factor 0 must reproduce the pre-spec trajectory exactly. The hash is the
        // golden value captured before the change.
        // Re-recorded for ADR-0018 (inertial translational integration).
        const ulong Golden = 11297794295624803453;

        static ulong Run()
        {
            AircraftDefinition d = AircraftDefinition.TrainingAircraft;
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 90.0));
            for (int i = 0; i < 4 * 240; i++)
            {
                double t = i * Dt;
                sim.Step(new Controls(
                    Elevator: 0.2 * System.Math.Sin(t * 0.5),
                    Rudder: 0.15 * System.Math.Cos(t * 0.4),
                    Throttle: 0.8), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.Equal(Golden, Run());
    }

    [Fact]
    public void PropwashTailOn_IncreasesElevatorAuthorityAtFullPowerLowSpeed()
    {
        double off = Step1(0.0, 15.0, 1.0, 0.5, 0.0, 0.0).pitch;
        double on = Step1(1.0, 15.0, 1.0, 0.5, 0.0, 0.0).pitch;
        Assert.True(on > off,
            $"propwash should add pitch moment at full power and 15 m/s: off={off:E4} on={on:E4}");
    }

    [Fact]
    public void PropwashTailOn_IncreasesRudderAuthorityAtFullPowerLowSpeed()
    {
        double off = Step1(0.0, 15.0, 1.0, 0.0, 0.5, 0.0).yaw;
        double on = Step1(1.0, 15.0, 1.0, 0.0, 0.5, 0.0).yaw;
        Assert.True(on > off,
            $"propwash should add yaw moment at full power and 15 m/s: off={off:E4} on={on:E4}");
    }

    [Fact]
    public void PropwashTail_FadesWithAirspeed()
    {
        double extra15 = Step1(1.0, 15.0, 1.0, 0.5, 0.0, 0.0).pitch
            - Step1(0.0, 15.0, 1.0, 0.5, 0.0, 0.0).pitch;
        double extra60 = Step1(1.0, 60.0, 1.0, 0.5, 0.0, 0.0).pitch
            - Step1(0.0, 60.0, 1.0, 0.5, 0.0, 0.0).pitch;
        Assert.True(extra15 > extra60,
            $"the propwash pitch effect should fade with airspeed: 15 m/s={extra15:E4} 60 m/s={extra60:E4}");
    }

    [Fact]
    public void PropwashTail_OnlyAffectsControlTerms_NotStability()
    {
        // With neutral elevator/rudder the propwash adds no moment (it scales the control
        // terms only), so the pitch rate is identical on/off.
        double off = Step1(0.0, 15.0, 1.0, 0.0, 0.0, 0.0).pitch;
        double on = Step1(1.0, 15.0, 1.0, 0.0, 0.0, 0.0).pitch;
        Assert.Equal(off, on, 12);
    }

    [Fact]
    public void PropwashTail_WingEngineDoesNotReachTheTail()
    {
        // A second engine far out on the wing (|y| = 5 > prop radius 1.5) does not add
        // propwash to the tail, so the pitch rate equals the centre engine alone.
        double centreOnly = Step1(1.0, 15.0, 1.0, 0.5, 0.0, 0.0).pitch;
        double centrePlusWing = Step1(1.0, 15.0, 1.0, 0.5, 0.0, 0.0, 5.0).pitch;
        Assert.Equal(centreOnly, centrePlusWing, 12);
    }
}