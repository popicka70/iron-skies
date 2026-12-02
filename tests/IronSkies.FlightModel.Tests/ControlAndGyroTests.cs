using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 2: adverse yaw (CnAileron), roll due to rudder (ClRudder) and the
/// propeller gyroscopic precession moment (ω × L_prop). Each is off by default and only
/// appears when the data set declares the coefficient / inertia.
/// </summary>
public class ControlAndGyroTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Def(double cnAileron = 0.0, double clRudder = 0.0) => new()
    {
        Id = "ctrl",
        DisplayName = "Control test",
        CnAileronPerRad = cnAileron,
        ClRudderPerRad = clRudder,
    };

    [Fact]
    public void AdverseYaw_TurnsOppositeTheRoll()
    {
        var sim = new AircraftSimulator(Def(cnAileron: -0.05), AircraftState.CreateAirborne(Def(), 2000.0, 120.0));
        sim.Step(new Controls(Aileron: 0.5), Dt);

        Assert.True(sim.State.AngularVelocityBody.X > 0.0, "aileron should roll right (+X)");
        Assert.True(sim.State.AngularVelocityBody.Z < 0.0,
            "adverse yaw (CnAileron < 0) should yaw left (−Z), opposite the roll");
    }

    [Fact]
    public void NoAdverseYaw_ProducesNoYawFromAileron()
    {
        var sim = new AircraftSimulator(Def(), AircraftState.CreateAirborne(Def(), 2000.0, 120.0));
        sim.Step(new Controls(Aileron: 0.5), Dt);

        Assert.True(DeterministicMath.Abs(sim.State.AngularVelocityBody.Z) < 1e-9,
            "default CnAileron = 0 should produce no yaw from aileron");
    }

    [Fact]
    public void RudderProducesRoll()
    {
        var sim = new AircraftSimulator(Def(clRudder: 0.05), AircraftState.CreateAirborne(Def(), 2000.0, 120.0));
        sim.Step(new Controls(Rudder: 0.5), Dt);

        Assert.True(sim.State.AngularVelocityBody.X > 0.0,
            "ClRudder > 0 should roll the aircraft when the rudder is applied");
    }

    [Fact]
    public void SpinningProp_PrecessesWhenPitched()
    {
        AircraftDefinition d = new()
        {
            Id = "gyro",
            DisplayName = "Gyro test",
            Engines = new[]
            {
                new EngineDefinition
                {
                    Id = "prop",
                    Rotation = EngineRotation.Clockwise,
                    PropellerInertiaKgM2 = 10.0,
                },
            },
        };

        var state = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        state.AngularVelocityBody = new Vec3(0.0, 1.0, 0.0); // pitch rate
        var sim = new AircraftSimulator(d, state);
        sim.Step(Controls.Neutral, Dt);
        double yawFromPositivePitch = sim.State.AngularVelocityBody.Z;

        var state2 = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        state2.AngularVelocityBody = new Vec3(0.0, -1.0, 0.0); // opposite pitch rate
        var sim2 = new AircraftSimulator(d, state2);
        sim2.Step(Controls.Neutral, Dt);
        double yawFromNegativePitch = sim2.State.AngularVelocityBody.Z;

        // A spinning prop precesses: the induced yaw is proportional to the pitch rate
        // and flips sign with it (ω × L). The magnitude is what matters, not the sign
        // convention, so assert the coupling is antisymmetric and non-zero.
        Assert.True(DeterministicMath.Abs(yawFromPositivePitch) > 1e-6,
            "a spinning prop should precess (yaw) when the aircraft pitches");
        Assert.True(yawFromPositivePitch * yawFromNegativePitch < 0.0,
            "the gyroscopic yaw should reverse when the pitch rate reverses");
    }

    [Fact]
    public void NoPropInertia_NoGyroscopicPrecession()
    {
        AircraftDefinition d = new()
        {
            Id = "gyro0",
            DisplayName = "Gyro off",
            Engines = new[]
            {
                new EngineDefinition { Id = "prop", Rotation = EngineRotation.Clockwise },
            },
        };

        var state = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        state.AngularVelocityBody = new Vec3(0.0, 1.0, 0.0);
        var sim = new AircraftSimulator(d, state);
        sim.Step(Controls.Neutral, Dt);

        Assert.True(DeterministicMath.Abs(sim.State.AngularVelocityBody.Z) < 1e-9,
            "zero propeller inertia should produce no gyroscopic yaw");
    }
}