using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class AirborneSpawnTrimmerTests
{
    private const double PhysicsDt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public AirborneSpawnTrimmerTests(ITestOutputHelper output)
    {
        _output = output;
    }

    private static string AircraftRootDir =>
        Path.Combine(AppContext.BaseDirectory, "aircraft");

    internal static AircraftDefinition[] LoadAll26Aircraft()
    {
        string[] files = Directory.GetFiles(AircraftRootDir, "aircraft.json", SearchOption.AllDirectories)
            .OrderBy(p => p, StringComparer.Ordinal)
            .ToArray();
        Assert.Equal(41, files.Length);

        var defs = new AircraftDefinition[files.Length];
        for (int i = 0; i < files.Length; i++)
        {
            defs[i] = AircraftLoader.LoadFromDirectory(Path.GetDirectoryName(files[i])!);
        }

        return defs;
    }

    /// <summary>
    /// Picks a representative level-cruise speed inside each aircraft's envelope
    /// (slower transports/bombers around 75–95 m/s, fighters/jets around 120 m/s).
    /// </summary>
    internal static double CruiseSpeedFor(AircraftDefinition def)
    {
        double approachMs = SingleMissionScenarioModel.ComputeApproachSpeedMs(def);
        // Estimate clean level speed from wing loading & power; clamp to realistic WW2 cruise band.
        double totalPowerW = 0.0;
        bool isJet = false;
        foreach (EngineDefinition eng in def.EngineUnits)
        {
            if (eng.IsDirectThrust)
            {
                isJet = true;
            }
            else
            {
                totalPowerW += eng.Gearbox?.PowerWattsAt(1500.0, 0.86)
                    ?? eng.EnginePower?.PowerWattsAt(1500.0)
                    ?? eng.MaxStaticThrustN * 120.0;
            }
        }

        if (isJet)
        {
            return 145.0;
        }

        // Rough max-cruise estimate: (0.72 * eta * P / (0.5 * rho * S * Cd0))^(1/3)
        double cd0 = DeterministicMath.Max(def.Cd0, 0.015);
        double denom = 0.5 * 1.058 * DeterministicMath.Max(def.WingAreaM2, 5.0) * cd0;
        double vCube = (0.65 * totalPowerW) / denom;
        double vEst = System.Math.Cbrt(DeterministicMath.Max(vCube, 1.0));
        double minCruise = DeterministicMath.Max(approachMs * 1.20, DeterministicMath.Min(65.0, vEst * 0.80));
        return DeterministicMath.Clamp(vEst * 0.85, minCruise, 125.0);
    }

    private static double ExtractBankRad(Quat orientation)
    {
        Vec3 forward = orientation.Rotate(Vec3.UnitX);
        Vec3 right = orientation.Rotate(Vec3.UnitY);
        Vec3 up = -orientation.Rotate(Vec3.UnitZ);
        Vec3 horizonUp = (Vec3.UnitZ - forward * forward.Z).NormalizedOrZero();
        return horizonUp.LengthSquared > 0.5
            ? DeterministicMath.Atan2(right.Dot(horizonUp), up.Dot(horizonUp))
            : 0.0;
    }

    private static double ExtractFlightPathAngleRad(Vec3 velocityEnu)
    {
        double horiz = DeterministicMath.Sqrt(
            velocityEnu.X * velocityEnu.X + velocityEnu.Y * velocityEnu.Y);
        return DeterministicMath.Atan2(velocityEnu.Z, horiz);
    }

    [Fact]
    public void LevelCruise_All26Aircraft_SettleIntoDeterministicStableEquilibrium()
    {
        AircraftDefinition[] all = LoadAll26Aircraft();
        const double altitudeM = 1500.0;
        const double headingRad = 0.42;

        foreach (AircraftDefinition def in all)
        {
            double cruiseMs = CruiseSpeedFor(def);
            VerifyEquilibrium(
                def,
                label: "cruise",
                altitudeM: altitudeM,
                headingRad: headingRad,
                speedMs: cruiseMs,
                gammaRad: 0.0,
                gearDown: 0.0,
                flaps: 0.0);
        }
    }

    [Fact]
    public void StabilizedApproach_All26Aircraft_SettleIntoDeterministicStableGlideslope()
    {
        AircraftDefinition[] all = LoadAll26Aircraft();
        const double altitudeM = SingleMissionScenarioModel.ApproachAltitudeAglMeters;
        const double headingRad = 1.15;
        double gammaRad = SingleMissionScenarioModel.ApproachGlideslopeRad;

        foreach (AircraftDefinition def in all)
        {
            double approachMs = SingleMissionScenarioModel.ComputeApproachSpeedMs(def);
            VerifyEquilibrium(
                def,
                label: "approach",
                altitudeM: altitudeM,
                headingRad: headingRad,
                speedMs: approachMs,
                gammaRad: gammaRad,
                gearDown: SingleMissionScenarioModel.ApproachGearDown,
                flaps: SingleMissionScenarioModel.ApproachFlaps);
        }
    }

    private void VerifyEquilibrium(
        AircraftDefinition def,
        string label,
        double altitudeM,
        double headingRad,
        double speedMs,
        double gammaRad,
        double gearDown,
        double flaps)
    {
        const double mixture = 0.85;
        const double radiator = 0.5;

        // Run #1
        AircraftState state1 = AircraftState.CreateAirborne(
            def, altitudeMeters: altitudeM, speedMs: speedMs, headingRad: headingRad);
        double initialFuelKg = state1.FuelKg;
        double initialMassKg = state1.MassKg;
        var sim1 = new AircraftSimulator(def, state1);

        AirborneTrimResult res1 = AirborneSpawnTrimmer.SolveAndSettle(
            sim1, headingRad, speedMs, gammaRad, gearDown, flaps, mixture, radiator);
        ulong hash1 = sim1.State.StateHash();

        // Run #2 (determinism check)
        AircraftState state2 = AircraftState.CreateAirborne(
            def, altitudeMeters: altitudeM, speedMs: speedMs, headingRad: headingRad);
        var sim2 = new AircraftSimulator(def, state2);

        AirborneTrimResult res2 = AirborneSpawnTrimmer.SolveAndSettle(
            sim2, headingRad, speedMs, gammaRad, gearDown, flaps, mixture, radiator);
        ulong hash2 = sim2.State.StateHash();

        Assert.Equal(res1, res2);
        Assert.Equal(hash1, hash2);

        // Fuel & mass restored identically.
        Assert.Equal(initialFuelKg, sim1.State.FuelKg, precision: 10);
        Assert.Equal(initialMassKg, sim1.State.MassKg, precision: 10);

        // TrimFit contract strictly respected.
        if (!def.Trim.Elevator)
        {
            Assert.Equal(0.0, res1.TrimElevator);
        }
        if (!def.Trim.Aileron)
        {
            Assert.Equal(0.0, res1.TrimAileron);
        }
        if (!def.Trim.Rudder)
        {
            Assert.Equal(0.0, res1.TrimRudder);
        }

        // Throttle & trim ranges valid and finite.
        Assert.InRange(res1.Throttle, AirborneSpawnTrimmer.MinThrottle, AirborneSpawnTrimmer.MaxThrottle);
        Assert.InRange(res1.TrimElevator, -1.0, 1.0);
        Assert.InRange(res1.TrimAileron, -1.0, 1.0);
        Assert.InRange(res1.TrimRudder, -1.0, 1.0);
        Assert.True(sim1.State.IsFinite, $"{def.Id} ({label}): non-finite state");

        // Engines spooled up above idle and never flamed out.
        for (int e = 0; e < sim1.EngineCount; e++)
        {
            EngineDefinition eng = def.EngineUnits[e];
            Assert.False(sim1.EngineFlamedOutAt(e), $"{def.Id} ({label}): engine {e} flamed out");
            Assert.True(
                sim1.EngineRpmAt(e) > eng.IdleRpm + (eng.IsRocket ? 10.0 : 50.0),
                $"{def.Id} ({label}): engine {e} RPM {sim1.EngineRpmAt(e):F0} not settled above idle {eng.IdleRpm:F0}");
        }

        // Angular rates zeroed at spawn.
        Assert.Equal(0.0, sim1.State.AngularVelocityBody.Length, precision: 12);

        // Hands-off flight test: 3 s longitudinal/rate check, 5 s bank check for 3-axis trim aircraft.
        Controls hold = new(
            Elevator: 0.0,
            Aileron: 0.0,
            Rudder: 0.0,
            Throttle: res1.Throttle,
            Flaps: flaps,
            GearDown: gearDown,
            Radiator: radiator,
            Brake: 0.0,
            TrimElevator: res1.TrimElevator,
            TrimAileron: res1.TrimAileron,
            TrimRudder: res1.TrimRudder,
            Mixture: mixture);

        double maxPitchRateDegPerSec3s = 0.0;
        double maxAlphaDriftDeg3s = 0.0;
        double maxGammaDriftDeg3s = 0.0;
        double maxAltErrM3s = 0.0;
        double maxBankDeg5s = 0.0;
        double initialAlt = sim1.State.Position.Z;
        double expectedVerticalSpeed = speedMs * DeterministicMath.Sin(gammaRad);

        int ticks3s = 240 * 3;
        int ticks5s = 240 * 5;
        for (int t = 1; t <= ticks5s; t++)
        {
            sim1.Step(hold, PhysicsDt);
            double elapsed = t * PhysicsDt;
            double bankDeg = DeterministicMath.Abs(ExtractBankRad(sim1.State.Orientation)) / DeterministicMath.DegToRad;
            if (bankDeg > maxBankDeg5s) maxBankDeg5s = bankDeg;

            if (t <= ticks3s)
            {
                double qDeg = DeterministicMath.Abs(sim1.State.AngularVelocityBody.Y) / DeterministicMath.DegToRad;
                double alphaDriftDeg = DeterministicMath.Abs(sim1.Telemetry.AlphaRad - res1.AlphaRad) / DeterministicMath.DegToRad;
                double gammaNow = ExtractFlightPathAngleRad(sim1.State.VelocityEnu);
                double gammaDriftDeg = DeterministicMath.Abs(gammaNow - gammaRad) / DeterministicMath.DegToRad;
                double expectedAlt = initialAlt + expectedVerticalSpeed * elapsed;
                double altErr = DeterministicMath.Abs(sim1.State.Position.Z - expectedAlt);

                if (qDeg > maxPitchRateDegPerSec3s) maxPitchRateDegPerSec3s = qDeg;
                if (alphaDriftDeg > maxAlphaDriftDeg3s) maxAlphaDriftDeg3s = alphaDriftDeg;
                if (gammaDriftDeg > maxGammaDriftDeg3s) maxGammaDriftDeg3s = gammaDriftDeg;
                if (altErr > maxAltErrM3s) maxAltErrM3s = altErr;
            }
        }

        _output.WriteLine(
            $"{def.Id,-15} {label,-8} V={speedMs,5:F1} thr={res1.Throttle:F2} te={res1.TrimElevator,6:F3} ta={res1.TrimAileron,6:F3} tr={res1.TrimRudder,6:F3} " +
            $"a={res1.AlphaRad / DeterministicMath.DegToRad,5:F2}deg maxQ3s={maxPitchRateDegPerSec3s:F3}deg/s maxDa3s={maxAlphaDriftDeg3s:F3}deg " +
            $"maxDg3s={maxGammaDriftDeg3s:F3}deg maxAltErr3s={maxAltErrM3s:F2}m maxBank5s={maxBankDeg5s:F2}deg rpm={sim1.EngineRpm:F0}");

        Assert.True(
            maxPitchRateDegPerSec3s < 0.5,
            $"{def.Id} ({label}): pitch rate {maxPitchRateDegPerSec3s:F3} deg/s exceeded 0.5 deg/s");
        Assert.True(
            maxAlphaDriftDeg3s < 1.5,
            $"{def.Id} ({label}): alpha drift {maxAlphaDriftDeg3s:F3} deg exceeded 1.5 deg");
        Assert.True(
            maxGammaDriftDeg3s < 2.0,
            $"{def.Id} ({label}): flight-path drift {maxGammaDriftDeg3s:F3} deg exceeded 2.0 deg");
        Assert.True(
            maxAltErrM3s < 6.0,
            $"{def.Id} ({label}): altitude deviation {maxAltErrM3s:F2} m over 3 s exceeded 6.0 m");

        if (def.Trim.Aileron && def.Trim.Rudder)
        {
            Assert.True(
                maxBankDeg5s <= 2.5,
                $"{def.Id} ({label}): 3-axis trimmed bank drift {maxBankDeg5s:F2} deg exceeded 2.5 deg over 5 s");
        }
    }

    private sealed class CountingObstacles : IronSkies.FlightModel.World.IObstacleField
    {
        public int Queries { get; private set; }

        public bool Intersects(Vec3 point)
        {
            Queries++;
            return false;
        }

        public bool SegmentHits(Vec3 from, Vec3 to, out double t)
        {
            Queries++;
            t = 0.0;
            return false;
        }
    }

    /// <summary>New traffic is trimmed on a worker, where the shared obstacle field must stay untouched (spec 0109).</summary>
    [Fact]
    public void TrimWithSuspendedObstacleCheck_AsksNoObstacles_AndGivesTheSameState()
    {
        AircraftDefinition def = LoadAll26Aircraft()[0];
        double speed = CruiseSpeedFor(def);
        (ulong Hash, int TrimQueries, int FlightQueries) Run(bool suspend)
        {
            var obstacles = new CountingObstacles();
            var sim = new AircraftSimulator(
                def,
                AircraftState.CreateAirborne(def, altitudeMeters: 1500.0, speedMs: speed, headingRad: 0.0),
                obstacles: obstacles)
            {
                ObstacleCheckSuspended = suspend,
            };
            AirborneSpawnTrimmer.SolveAndSettle(sim, 0.0, speed, 0.0, 0.0, 0.0);
            int trimQueries = obstacles.Queries;
            sim.ObstacleCheckSuspended = false;
            ulong hash = sim.State.StateHash();
            sim.Step(new Controls(Throttle: 0.6), PhysicsDt);
            return (hash, trimQueries, obstacles.Queries - trimQueries);
        }

        var normal = Run(suspend: false);
        var suspended = Run(suspend: true);
        Assert.True(normal.TrimQueries > 0);
        Assert.Equal(0, suspended.TrimQueries);
        Assert.True(suspended.FlightQueries > 0);
        Assert.Equal(normal.Hash, suspended.Hash);
    }
}
