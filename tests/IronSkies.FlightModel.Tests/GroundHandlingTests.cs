using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>Ground handling: gear support, brakes, takeoff and the taildragger stance.</summary>
public class GroundHandlingTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void NeutralControls_KeepGearDown()
    {
        Assert.Equal(1.0, Controls.Neutral.GearDown);
        Assert.Equal(1.0, new Controls(Throttle: 0.5).GearDown);
    }

    [Fact]
    public void Aircraft_SettlesOnItsGearNoseUp()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        Assert.True(sim.State.IsFinite);
        Assert.InRange(sim.State.Position.Z, 1.0, 1.4);
        Assert.InRange(pitchDegrees, 5.0, 15.0);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void C47_SettlesOnItsGearNoseUp()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "c47"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // The de-rotated drawing sits at 9.6 deg; the spring compression shifts
        // the equilibrium by a few tenths of a degree.
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, 7.0, 12.0);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void B17g_SettlesOnItsGearNoseUp()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b17g"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // Published B-17 three-point ground angle ~6.5 deg nose-high (Schiff,
        // AOPA Pilot 2012; EAA B-17 training manual). The spring compression
        // shifts the equilibrium by a few tenths of a degree.
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, 5.0, 9.0);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void LancasterB1_SettlesOnItsGearNoseUp()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "lancaster-b1"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // Three-point stance from the model gear (main contact 2.54 m below the
        // datum at s 6.75, tail 1.70 m below at s 17.75, wheelbase 11.0 m):
        // atan(0.84 / 11.0) = 4.4 deg nose-high; spring compression shifts the
        // equilibrium by a few tenths.
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, 3.0, 6.5);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void He111_SettlesOnItsGearNoseUp()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "he111-h16"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // Taildragger stance from the model gear (main contact 2.88 m below the
        // datum at s 3.90, tail 1.38 m below at s 14.60, wheelbase 10.70 m):
        // atan(1.50 / 10.70) = 8.0 deg nose-high. Spring compression shifts the
        // equilibrium by a few tenths of a degree. The published 4.00 m height
        // is the independent check (fin top 2.72 m above the datum).
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, 6.5, 9.5);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void B26b_SettlesLevelOnItsTricycleGear()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b26b"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // All three contacts sit on the same ground line, so the tricycle
        // stance is level; the drawing is a level arrangement too.
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, -1.5, 1.5);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void B26b_NosewheelSteersInTheCommandedYawDirection()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b26b"));
        AircraftState state = AircraftState.CreateOnGround(d, 0.0, speedMs: 10.0);
        state.Position -= Vec3.UnitZ * 0.20;
        var neutral = new AircraftSimulator(d, state.Clone());
        var steered = new AircraftSimulator(d, state);

        neutral.Step(Controls.Neutral, Dt);
        steered.Step(new Controls(Rudder: 0.3), Dt);

        Assert.True(steered.State.AngularVelocityBody.Z > neutral.State.AngularVelocityBody.Z + 0.001);
    }

    [Fact]
    public void B25j_SettlesLevelOnItsTricycleGear()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "b25j"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // All three contacts sit on the same ground line (z 2.21 below the
        // origin), so the tricycle stance is level; the drawing is a level
        // arrangement too.
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, -1.5, 1.5);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void A20g_SettlesLevelOnItsTricycleGear()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "a20g"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double pitchDegrees = System.Math.Asin(forward.Z) * 57.2957795;

        // All three contacts sit on the same ground line (z 2.21 below the
        // origin), so the tricycle stance is level; the drawing is a level
        // arrangement too.
        Assert.True(sim.State.IsFinite);
        Assert.InRange(pitchDegrees, -1.5, 1.5);
        Assert.True(sim.State.VelocityEnu.Length < 0.2);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void FullThrottle_AcceleratesOnTheGround()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 8 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0), Dt);
        }

        Assert.True(sim.State.VelocityEnu.Length > 15.0);
        Assert.InRange(sim.State.Position.Z, 1.0, 1.6);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Theory]
    [InlineData("bf109-g6", 45.0, false)]
    [InlineData("ju88-a4", 51.75, true)]
    public void FullThrottleRoll_HoldsWingsLevel(string id, double rotateSpeed, bool hasTorque)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        double maximumBank = 0.0;
        double maximumGroundTorque = 0.0;
        double maximumGroundSpeed = 0.0;
        double groundPitch = 0.0;
        string? firstExcessBank = null;

        for (int i = 0; i < 35 * 240; i++)
        {
            Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
            double aileron = System.Math.Clamp(
                Bank(sim.State.Orientation) * 3.0 - sim.State.AngularVelocityBody.X * 0.8,
                -1.0, 1.0);
            double heading = System.Math.Atan2(forward.X, forward.Y);
            double rudder = System.Math.Clamp(
                -heading * 0.8 - sim.State.AngularVelocityBody.Z * 0.3, -0.6, 0.6);
            double speed = sim.Telemetry.SpeedMs;
            bool rotate = speed > rotateSpeed;
            double pitch = System.Math.Asin(forward.Z);
            double pitchRate = sim.State.AngularVelocityBody.Y;
            double elevator = rotate ? 0.14 : 0.0;
            if (i < 2 * 240 && sim.Telemetry.OnGround)
            {
                groundPitch += (pitch - groundPitch) * 0.025;
            }

            if (!sim.Telemetry.OnGround
                && sim.State.Position.Z > 0.15
                    - d.GearLegs.Min(leg => sim.State.Orientation.Rotate(leg.ContactBody).Z))
            {
                elevator = System.Math.Clamp(
                    ((rotate ? 0.20 : 0.08) - pitch) * 4.0 - pitchRate * 0.8, -1.0, 1.0);
            }
            else if (!rotate && i >= 2 * 240)
            {
                elevator = System.Math.Clamp((groundPitch + 0.025 - pitch) * 8.0 - pitchRate * 1.5,
                    -1.0, 0.0);
            }

            sim.Step(new Controls(Elevator: elevator,
                Aileron: aileron, Rudder: rudder, Throttle: 1.0, Mixture: 0.9), Dt);

            double bank = System.Math.Abs(Bank(sim.State.Orientation));
            maximumBank = System.Math.Max(maximumBank, bank);
            if (bank > 15.0 * DeterministicMath.DegToRad)
            {
                firstExcessBank ??= $"t={i * Dt:F2}s, speed={sim.Telemetry.SpeedMs:F1} m/s, "
                    + $"ground={sim.Telemetry.OnGround}, Z={sim.State.Position.Z:F2} m, "
                    + $"moments gear/aero={sim.LastGearRollMoment:F0}/{sim.LastAeroRollMoment:F0} N m, "
                    + $"heading={heading / DeterministicMath.DegToRad:F1} deg, "
                    + $"v={sim.State.VelocityEnu}";
            }
            if (sim.Telemetry.OnGround)
            {
                maximumGroundSpeed = System.Math.Max(maximumGroundSpeed, sim.Telemetry.SpeedMs);
                maximumGroundTorque = System.Math.Max(maximumGroundTorque,
                    System.Math.Abs(sim.LastEngineRollMoment));
            }
        }

        Assert.True(sim.State.IsFinite);
        Assert.True(maximumGroundSpeed > 0.95 * rotateSpeed, $"{id}: {maximumGroundSpeed:F1} m/s");
        Assert.Equal(hasTorque, maximumGroundTorque > 1000.0);
        Assert.True(maximumBank <= 15.0 * DeterministicMath.DegToRad,
            $"{id} reached {maximumBank * 180.0 / System.Math.PI:F1} degrees bank; {firstExcessBank}");
    }

    [Theory]
    [InlineData("bf109-g6")]
    [InlineData("ju88-a4")]
    public void CrabbedSingleWheelTouchdown_FromOneMeterDoesNotRollOver(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        AircraftState state = AircraftState.CreateAirborne(d, 0.0, 60.0);
        state.Orientation *= Quat.FromAxisAngle(Vec3.UnitX, 3.0 * DeterministicMath.DegToRad);
        state.Position = new Vec3(0.0, 0.0,
            1.0 - d.GearLegs.Min(leg => state.Orientation.Rotate(leg.ContactBody).Z));
        state.VelocityEnu = new Vec3(3.0, System.Math.Sqrt(60.0 * 60.0 - 9.0), 0.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        bool touched = false;
        double maximumBank = 0.0;
        double minimumForwardSpeed = 60.0;

        for (int i = 0; i < 3 * 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
            Assert.True(sim.LastTunnelCorrectionMeters == 0.0,
                $"{id}: {sim.LastTunnelCorrectionMeters:F3} m correction at {i * Dt:F3}s");
            touched |= sim.Telemetry.OnGround;
            maximumBank = System.Math.Max(maximumBank, System.Math.Abs(Bank(state.Orientation)));
            minimumForwardSpeed = System.Math.Min(minimumForwardSpeed, state.VelocityEnu.Y);
            foreach (GearLeg leg in d.GearLegs)
            {
                double height = state.Position.Z + state.Orientation.Rotate(leg.ContactBody).Z;
                Assert.True(height >= -1.25 * leg.MaxCompressionMeters,
                    $"{id}: wheel depth {-height:F3} m at {i * Dt:F3}s exceeds elastic travel");
            }
        }

        Assert.True(touched);
        Assert.True(state.IsFinite);
        Assert.True(maximumBank < 15.0 * DeterministicMath.DegToRad,
            $"{id} banked {maximumBank * 180.0 / System.Math.PI:F1} degrees");
        Assert.True(minimumForwardSpeed > 45.0, $"{id} slowed to {minimumForwardSpeed:F1} m/s");
    }

    [Fact]
    public void ReboundingWheels_DoNotPullOnTheSurface()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var state = AircraftState.CreateOnGround(d, 0.0);
        state.Position -= Vec3.UnitZ * 0.06;
        state.VelocityEnu = Vec3.UnitZ * 3.0;
        var sim = new AircraftSimulator(d, state);

        sim.Step(Controls.Neutral, Dt);

        Assert.False(sim.Telemetry.OnGround);
        Assert.InRange((3.0 - state.VelocityEnu.Z) / Dt, 9.0, 11.0);
    }

    [Fact]
    public void TerrainStep_DoesNotHalveRollingSpeed()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        AircraftState state = AircraftState.CreateOnGround(d, 0.0, northMeters: -2.0);
        state.VelocityEnu = new Vec3(0.0, 50.0, 0.0);
        var sim = new AircraftSimulator(d, state, new RaisedGround());

        for (int i = 0; i < 10 && sim.LastTunnelCorrectionMeters == 0.0; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Assert.True(sim.LastTunnelCorrectionMeters > 0.4,
            $"Expected step recovery, got {sim.LastTunnelCorrectionMeters:F2} m");
        Assert.True(state.Position.Z > 1.5);
        Assert.InRange(state.VelocityEnu.Y, 49.0, 51.0);
    }

    [Fact]
    public void ReplacedPose_DoesNotLaunchFromBuriedGear()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        AircraftState state = AircraftState.CreateAirborne(d, 30.0, 40.0);
        var sim = new AircraftSimulator(d, state);
        var controls = new Controls(Brake: 1.0);
        sim.Step(controls, Dt);
        state.Position = new Vec3(0.0, 0.0, 0.05);
        state.VelocityEnu = Vec3.Zero;
        state.AngularVelocityBody = Vec3.Zero;
        state.Orientation = Quat.FromHeading(0.0);

        sim.Step(controls, Dt);

        Assert.True(sim.LastTunnelCorrectionMeters > 0.75);
        Assert.InRange(state.VelocityEnu.Length, 0.0, 2.0);
        for (int i = 0; i < 2 * 240; i++)
        {
            sim.Step(controls, Dt);
        }
        Assert.True(sim.Telemetry.OnGround);
        Assert.InRange(state.VelocityEnu.Length, 0.0, 1.0);
    }

    private sealed class RaisedGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => northMeters >= 0.0 ? 1.5 : 0.0;
    }

    private static double Bank(Quat orientation)
    {
        Vec3 forward = orientation.Rotate(Vec3.UnitX);
        Vec3 horizonUp = Vec3.UnitZ - forward * forward.Z;
        return System.Math.Atan2(orientation.Rotate(Vec3.UnitY).Dot(horizonUp),
            -orientation.Rotate(Vec3.UnitZ).Dot(horizonUp));
    }

    [Fact]
    public void Brakes_HoldTheAircraftAgainstThrottle()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 6 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.7, Brake: 1.0), Dt);
        }

        Assert.True(sim.State.VelocityEnu.Length < 2.0);
        Assert.True(sim.Telemetry.OnGround);
    }

    [Fact]
    public void SpitfireTakeoff_RotatesAndLeavesTheGround()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        double liftoffNorth = 0.0;
        for (int i = 0; i < 40 * 240; i++)
        {
            double time = i * Dt;
            double elevator = time > 11.0 ? 0.55 : 0.0;
            sim.Step(new Controls(Elevator: elevator, Throttle: 1.0), Dt);
            if (!sim.Telemetry.OnGround && liftoffNorth == 0.0)
            {
                liftoffNorth = sim.State.Position.Y;
            }
        }

        Assert.True(sim.State.IsFinite);
        Assert.False(sim.Telemetry.OnGround);
        Assert.True(sim.State.Position.Z > 5.0);
        Assert.True(sim.State.VelocityEnu.Length > 35.0);
        Assert.InRange(liftoffNorth, 0.0, 1500.0);
        Assert.True(liftoffNorth < 700.0, $"liftoff at {liftoffNorth:F0} m");
    }

    [Fact]
    public void Flaps_DeployAtTheConfiguredRate()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));

        for (int i = 0; i < 2 * 240; i++)
        {
            sim.Step(new Controls(Flaps: 1.0), Dt);
        }

        Assert.InRange(sim.FlapPosition, 0.20, 0.30);

        for (int i = 0; i < 10 * 240; i++)
        {
            sim.Step(new Controls(Flaps: 1.0), Dt);
        }

        Assert.Equal(1.0, sim.FlapPosition, 1e-9);
    }

    [Fact]
    public void Gear_RetractsOverTimeAndStopsSupporting()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));

        for (int i = 0; i < 13 * 240; i++)
        {
            sim.Step(new Controls(GearDown: 0.0), Dt);
        }

        Assert.Equal(0.0, sim.GearPosition, 1e-9);
        Assert.False(sim.Telemetry.OnGround);
    }

    [Fact]
    public void ElevatorTrim_PitchesTheAircraftUp()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;

        static double PitchAfterTrim(AircraftDefinition d, double trim)
        {
            var sim = new AircraftSimulator(
                d, AircraftState.CreateAirborne(d, 2000.0, 120.0), FlatGround.Instance);
            for (int i = 0; i < 240; i++)
            {
                sim.Step(new Controls(TrimElevator: trim, Throttle: 0.7), 1.0 / 240.0);
            }

            return sim.State.Orientation.Rotate(Vec3.UnitX).Z;
        }

        double neutral = PitchAfterTrim(d, 0.0);
        double trimmed = PitchAfterTrim(d, 1.0);
        Assert.True(trimmed > neutral + 0.01);
    }

    [Fact]
    public void SpitfireData_HasTrimAndActuatorTravel()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        Assert.Equal(0.30, d.TrimElevatorAuthority, 1e-9);
        Assert.Equal(8.0, d.FlapTravelSeconds, 1e-9);
        Assert.Equal(12.0, d.GearTravelSeconds, 1e-9);
    }

    [Fact]
    public void SpitfireData_HasThreeGearLegsIncludingSteerableTailWheel()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        Assert.Equal(3, d.GearLegs.Length);
        Assert.Contains(d.GearLegs, leg => leg.Steerable);
        Assert.Equal(2, d.GearLegs.Count(leg => leg.Braked));
    }

    [Fact]
    public void Engine_IdlesWithNoThrust()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));

        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0), Dt);
        }

        Assert.InRange(sim.EngineRpm, 650.0, 760.0);
        Assert.True(sim.EnginePowerWatts < 1.0);
    }

    [Fact]
    public void Engine_FullThrottleHeatsCoolant()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 60 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, Brake: 1.0, Radiator: 0.5), Dt);
        }

        Assert.InRange(sim.CoolantC, 75.0, 120.0);
        Assert.True(sim.BoostSeconds > 55.0);
    }

    [Fact]
    public void Engine_ClosedRadiatorOverheatsAndDerates()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);

        for (int i = 0; i < 180 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, Brake: 1.0, Radiator: 0.0), Dt);
        }

        Assert.True(sim.CoolantC > 140.0, $"coolant={sim.CoolantC:F1}C");
        // Overheat derating is feedback-limited: the engine settles well above the
        // redline but still makes partial power.
        Assert.True(sim.EnginePowerWatts < 0.75 * 1650.0 * 745.7,
            $"power={sim.EnginePowerWatts:F0}W coolant={sim.CoolantC:F1}C");
        Assert.True(sim.EngineRpm > 2500.0);
    }

    [Fact]
    public void Engine_FullThrottleBurnsMoreFuelThanIdle()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;

        static double Burn(AircraftDefinition d, double throttle)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
            for (int i = 0; i < 10 * 240; i++)
            {
                sim.Step(new Controls(Throttle: throttle), 1.0 / 240.0);
            }

            return d.FuelMassKg - sim.State.FuelKg;
        }

        double idleBurn = Burn(d, 0.0);
        double fullBurn = Burn(d, 1.0);
        Assert.True(fullBurn > idleBurn * 5.0);
    }

    [Fact]
    public void SpitfireData_HasMerlinEngineLimits()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        Assert.Equal(3000.0, d.MaxRpm, 1e-9);
        Assert.Equal(67.0, d.MaxManifoldPressureInHg, 1e-9);
        Assert.Equal(300.0, d.BoostLimitSeconds, 1e-9);
        Assert.Equal(135.0, d.CoolantMaxC, 1e-9);
    }

    [Fact]
    public void Landing_TouchesDownAndSettles()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        Quat orientation = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitY, 10.0 * DeterministicMath.DegToRad);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 2.0),
            VelocityEnu = new Vec3(0.0, 42.0, -1.0),
            Orientation = orientation,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        for (int i = 0; i < 12 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, Elevator: 0.08), Dt);
        }

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.Telemetry.OnGround);
        Assert.InRange(sim.State.Position.Z, 1.10, 1.45);
        Assert.True(DeterministicMath.Abs(sim.State.VelocityEnu.Z) < 0.25);
        Assert.True(sim.State.VelocityEnu.Length < 40.0);
    }
}
