using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class SteadyCruiseAutopilotTests
{
    private const double PhysicsDt = 1.0 / 240.0;

    private static AircraftDefinition LoadSpitfireMk9() =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

    [Fact]
    public void LowAltitudeHoldBelow300m_HasNoPullUpSpike_AndPreservesTrimmedThrottle()
    {
        AircraftDefinition def = LoadSpitfireMk9();
        AircraftState state = AircraftState.CreateAirborne(
            def, altitudeMeters: 240.0, speedMs: 115.0, headingRad: 1.32);

        var pilot = new SteadyCruiseAutopilot();
        Vec3 ahead = new(
            state.Position.X + 50_000.0 * DeterministicMath.Sin(1.32),
            state.Position.Y + 50_000.0 * DeterministicMath.Cos(1.32),
            240.0);

        Controls cmd = pilot.Compute(state, ahead, trimmedThrottle: 0.55, dt: PhysicsDt);

        Assert.InRange(cmd.Elevator, -0.20, 0.20);
        Assert.InRange(cmd.Aileron, -0.18, 0.18);
        Assert.InRange(cmd.Rudder, -0.12, 0.12);
        Assert.Equal(0.55, cmd.Throttle, precision: 10);
    }

    [Fact]
    public void SuddenAttitudePerturbation_IsStrictlySlewRateLimited()
    {
        AircraftDefinition def = LoadSpitfireMk9();
        Quat perturbed = Quat.FromAxisAngle(Vec3.UnitX, 10.0 * DeterministicMath.DegToRad)
            * Quat.FromAxisAngle(Vec3.UnitY, 10.0 * DeterministicMath.DegToRad);
        AircraftState state = AircraftState.CreateAirborne(
            def, altitudeMeters: 260.0, speedMs: 115.0, headingRad: 0.0);
        state.Orientation = perturbed.Normalized();
        state.VelocityEnu = state.Orientation.Rotate(Vec3.UnitX) * 115.0;

        var pilot = new SteadyCruiseAutopilot();
        Vec3 ahead = new(0.0, 50_000.0, 260.0);

        double maxAllowedStep = 0.30 * PhysicsDt + 1e-9;
        Controls prev = pilot.Compute(state, ahead, 0.55, PhysicsDt);
        Assert.True(DeterministicMath.Abs(prev.Elevator) <= maxAllowedStep);
        Assert.True(DeterministicMath.Abs(prev.Aileron) <= maxAllowedStep);
        Assert.True(DeterministicMath.Abs(prev.Rudder) <= maxAllowedStep);

        for (int i = 0; i < 60; i++)
        {
            Controls next = pilot.Compute(state, ahead, 0.55, PhysicsDt);
            Assert.True(DeterministicMath.Abs(next.Elevator - prev.Elevator) <= maxAllowedStep);
            Assert.True(DeterministicMath.Abs(next.Aileron - prev.Aileron) <= maxAllowedStep);
            Assert.True(DeterministicMath.Abs(next.Rudder - prev.Rudder) <= maxAllowedStep);
            Assert.InRange(next.Elevator, -0.20, 0.20);
            Assert.InRange(next.Aileron, -0.18, 0.18);
            Assert.InRange(next.Rudder, -0.12, 0.12);
            prev = next;
        }
    }

    [Fact]
    public void ClosedLoop_SpitfireMk9At250m_HoldsSteadyLevelFlight_AndIsDeterministic()
    {
        AircraftDefinition def = LoadSpitfireMk9();
        const double altitudeM = 250.0;
        const double headingRad = 1.32645; // 76 deg
        const double speedMs = 115.0;

        (double maxBankDeg, double maxPitchDeg, double maxAltDriftM, double maxStickRate, ulong hash) Run10s()
        {
            AircraftState state = AircraftState.CreateAirborne(
                def, altitudeMeters: altitudeM, speedMs: speedMs, headingRad: headingRad);
            var sim = new AircraftSimulator(def, state);
            AirborneTrimResult settled = AirborneSpawnTrimmer.SolveAndSettle(
                sim, headingRad, speedMs, 0.0, 0.0, 0.0, 0.85, 0.5);

            double targetAlt = sim.State.Position.Z;
            var pilot = new SteadyCruiseAutopilot();

            double maxBankDeg = 0.0;
            double maxPitchDeg = 0.0;
            double maxAltDrift = 0.0;
            double maxRate = 0.0;
            double prevElev = 0.0;
            double prevAil = 0.0;

            for (int t = 0; t < 240 * 10; t++)
            {
                Vec3 ahead = new(
                    sim.State.Position.X + 50_000.0 * DeterministicMath.Sin(headingRad),
                    sim.State.Position.Y + 50_000.0 * DeterministicMath.Cos(headingRad),
                    targetAlt);

                Controls cmd = pilot.Compute(sim.State, ahead, settled.Throttle, PhysicsDt);
                double stepElevRate = DeterministicMath.Abs(cmd.Elevator - prevElev) / PhysicsDt;
                double stepAilRate = DeterministicMath.Abs(cmd.Aileron - prevAil) / PhysicsDt;
                maxRate = DeterministicMath.Max(maxRate, DeterministicMath.Max(stepElevRate, stepAilRate));
                prevElev = cmd.Elevator;
                prevAil = cmd.Aileron;

                Controls fullCmd = cmd with
                {
                    TrimElevator = settled.TrimElevator,
                    TrimAileron = settled.TrimAileron,
                    TrimRudder = settled.TrimRudder,
                    Mixture = 0.85,
                };
                sim.Step(fullCmd, PhysicsDt);

                Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
                Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
                Vec3 up = -sim.State.Orientation.Rotate(Vec3.UnitZ);
                double pitchDeg = DeterministicMath.Abs(DeterministicMath.Atan2(
                    fwd.Z, DeterministicMath.Sqrt(fwd.X * fwd.X + fwd.Y * fwd.Y))) / DeterministicMath.DegToRad;
                double bankDeg = DeterministicMath.Abs(DeterministicMath.Atan2(-right.Z, up.Z)) / DeterministicMath.DegToRad;
                double altDrift = DeterministicMath.Abs(sim.State.Position.Z - targetAlt);

                maxBankDeg = DeterministicMath.Max(maxBankDeg, bankDeg);
                maxPitchDeg = DeterministicMath.Max(maxPitchDeg, pitchDeg);
                maxAltDrift = DeterministicMath.Max(maxAltDrift, altDrift);
            }

            return (maxBankDeg, maxPitchDeg, maxAltDrift, maxRate, sim.State.StateHash());
        }

        var r1 = Run10s();
        var r2 = Run10s();

        Assert.Equal(r1.hash, r2.hash);
        Assert.True(r1.maxBankDeg < 2.0, $"Expected peak |bank| < 2 deg, got {r1.maxBankDeg:F3}");
        Assert.True(r1.maxPitchDeg < 3.0, $"Expected peak |pitch| < 3 deg, got {r1.maxPitchDeg:F3}");
        Assert.True(r1.maxAltDriftM < 5.0, $"Expected altitude drift < 5 m, got {r1.maxAltDriftM:F3}");
        Assert.True(r1.maxStickRate <= 0.31, $"Expected max stick step rate <= 0.31/s, got {r1.maxStickRate:F3}");
    }
}
