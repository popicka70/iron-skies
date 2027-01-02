using System.Text.Json.Nodes;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class PropTorqueRollCalibrationTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private readonly ITestOutputHelper _output;

    public PropTorqueRollCalibrationTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static string MinimalPropJson(string extra) =>
        "{ \"id\": \"torque-cal-test\", \"displayName\": \"Torque Cal Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 5000, \"iyyKgM2\": 12000, \"izzKgM2\": 16000, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"maxStaticThrustN\": 10000, \"propellerEfficiency\": 0.85, " +
        "\"propellerDiameterM\": 3.2, \"propellerInertiaKgM2\": 25.0, \"rotation\": \"cw\", " +
        "\"propellerGearRatio\": 0.48, \"pFactorStrength\": 0.3, \"slipstreamSwirlFactor\": 1.0, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.08, " +
        "\"idleRpm\": 700, \"maxRpm\": 3000, \"rpmLagSeconds\": 1.0, " +
        "\"maxManifoldPressureInHg\": 60, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95" +
        (string.IsNullOrWhiteSpace(extra) ? "" : ", " + extra) + " }";

    [Fact]
    public void AbsentSlipstreamTorqueRecovery_DefaultsToZero_AndRemainsBitIdentical()
    {
        AircraftDefinition training = AircraftDefinition.TrainingAircraft;
        Assert.Equal(0.0, training.SlipstreamTorqueRecovery);
        Assert.Equal(0.0, training.EngineUnits[0].SlipstreamTorqueRecovery);

        AircraftDefinition absent = AircraftLoader.Parse(MinimalPropJson(""));
        AircraftDefinition explicitZero = AircraftLoader.Parse(
            MinimalPropJson("\"slipstreamTorqueRecovery\": 0.0"));

        Assert.Equal(0.0, absent.SlipstreamTorqueRecovery);
        Assert.Equal(0.0, absent.EngineUnits[0].SlipstreamTorqueRecovery);

        ulong Run(AircraftDefinition def)
        {
            var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 110.0));
            sim.SetGearAndFlaps(0.0, 0.0);
            for (int i = 0; i < 480; i++)
            {
                sim.Step(new Controls(Throttle: 0.85, Elevator: 0.03, Aileron: 0.01, Rudder: -0.02, GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(absent), Run(explicitZero));
    }

    [Fact]
    public void PerEngineSlipstreamTorqueRecovery_InheritsAndOverridesCleanly()
    {
        AircraftDefinition def = AircraftLoader.Parse(MinimalPropJson(
            "\"slipstreamTorqueRecovery\": 0.55, " +
            "\"engines\": [" +
            "  { \"id\": \"left\", \"positionM\": [2.0, -3.0, 0.0], \"rotation\": \"cw\", \"propellerDiameterM\": 3.2 }," +
            "  { \"id\": \"right\", \"positionM\": [2.0, 3.0, 0.0], \"rotation\": \"cw\", \"propellerDiameterM\": 3.2, \"slipstreamTorqueRecovery\": 0.62 }" +
            "]"));

        Assert.Equal(0.55, def.EngineUnits[0].SlipstreamTorqueRecovery, precision: 12);
        Assert.Equal(0.62, def.EngineUnits[1].SlipstreamTorqueRecovery, precision: 12);
    }

    [Theory]
    [InlineData(-0.001)]
    [InlineData(-0.5)]
    [InlineData(0.851)]
    [InlineData(1.0)]
    [InlineData(double.NaN)]
    [InlineData(double.PositiveInfinity)]
    [InlineData(double.NegativeInfinity)]
    public void InvalidSlipstreamTorqueRecovery_IsRejected(double badValue)
    {
        var aircraft = new AircraftDefinition
        {
            Id = "invalid-aircraft-recovery",
            DisplayName = "Invalid Recovery",
            SlipstreamTorqueRecovery = badValue,
        };
        Assert.Throws<InvalidOperationException>(() => aircraft.Validate());

        var engine = new EngineDefinition
        {
            Id = "engine-1",
            SlipstreamTorqueRecovery = badValue,
        };
        Assert.Throws<InvalidOperationException>(() => engine.Validate("invalid-engine-recovery", 0));

        if (double.IsFinite(badValue))
        {
            string valStr = badValue.ToString(System.Globalization.CultureInfo.InvariantCulture);
            Assert.Throws<InvalidOperationException>(() =>
                AircraftLoader.Parse(MinimalPropJson($"\"slipstreamTorqueRecovery\": {valStr}")));
            Assert.Throws<InvalidOperationException>(() =>
                AircraftLoader.Parse(MinimalPropJson(
                    $"\"engines\": [{{ \"id\": \"e1\", \"positionM\": [2.0, 0.0, 0.0], \"rotation\": \"cw\", \"slipstreamTorqueRecovery\": {valStr} }}]")));
        }
    }

    [Fact]
    public void SlipstreamTorqueRecovery_AllocatesZeroBytesPerStep()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalPropJson(
            "\"slipstreamTorqueRecovery\": 0.62, \"wingWashInDiffDeg\": 0.14"));
        var controls = new Controls(Throttle: 0.85, GearDown: 0.0, Mixture: 0.85);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 95.0));
        for (int i = 0; i < 2_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 95.0));
                sim.SetGearAndFlaps(0.0, 0.0);
            },
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void FleetWide_All26Aircraft_HaveCalibratedTorqueRecoveryAndBalancedRigging()
    {
        string[] dirs = Directory.GetDirectories(AircraftRoot)
            .Where(d => File.Exists(Path.Combine(d, "aircraft.json")))
            .OrderBy(d => d, StringComparer.Ordinal)
            .ToArray();
        Assert.Equal(61, dirs.Length);

        var singlePropIds = new HashSet<string>(StringComparer.Ordinal)
        {
            "a6m2", "a6m5", "bf109-f2", "bf109-g6", "bf109-k4", "cr42", "d3a1", "fw190-a8", "fw190-d9", "ju87d", "ki43", "mc202", "p39q", "p47b", "p47d-25",
            "p51d-25", "hurricane-mk2b", "il2m3", "la5fn", "la7", "po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel", "yak1", "yak9", "yak3", "i16", "spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "tempest-v", "typhoon-1b",
        };
        var multiSameHandIds = new HashSet<string>(StringComparer.Ordinal)
        {
            "a20g", "b17g", "b24j", "b25j", "b26b", "bf110-g4", "c47", "g4m1",
            "halifax-b3", "he111-h16", "ju52-3m", "ju88-a4", "lancaster-b1", "mosquito-fb6", "wellington-bx", "pe2", "tu2", "il4", "sm79",
        };
        var unrecoveredIds = new HashSet<string>(StringComparer.Ordinal)
        {
            "ar234-b2", "he177", "ho229-v3", "hs129", "me163-b1a", "me262-a1a", "p38j",
        };

        foreach (string dir in dirs)
        {
            AircraftDefinition d = AircraftLoader.LoadFromDirectory(dir);
            if (unrecoveredIds.Contains(d.Id))
            {
                Assert.Equal(0.0, d.SlipstreamTorqueRecovery);
                Assert.Equal(0.0, d.WingWashInDiffDeg);
                foreach (EngineDefinition eng in d.EngineUnits)
                {
                    Assert.Equal(0.0, eng.SlipstreamTorqueRecovery);
                }
            }
            else if (singlePropIds.Contains(d.Id))
            {
                Assert.Single(d.EngineUnits);
                Assert.InRange(d.EngineUnits[0].SlipstreamTorqueRecovery, 0.60, 0.65);
                Assert.True(System.Math.Abs(d.WingWashInDiffDeg) > 0.05 && System.Math.Abs(d.WingWashInDiffDeg) < 0.25,
                    $"{d.Id}: expected scaled wingWashInDiffDeg in (0.05, 0.25), got {d.WingWashInDiffDeg:F4}");
                // Sign of wash-in opposes reaction torque (CW -> +washIn, CCW -> -washIn).
                Assert.True(d.WingWashInDiffDeg * d.EngineUnits[0].RotationSign > 0.0,
                    $"{d.Id}: wash-in sign {d.WingWashInDiffDeg:F4} should match rotation {d.EngineUnits[0].Rotation}");
            }
            else if (multiSameHandIds.Contains(d.Id))
            {
                Assert.True(d.EngineUnits.Length >= 2);
                foreach (EngineDefinition eng in d.EngineUnits)
                {
                    Assert.InRange(eng.SlipstreamTorqueRecovery, 0.50, 0.58);
                }
                Assert.True(System.Math.Abs(d.WingWashInDiffDeg) > 0.02 && System.Math.Abs(d.WingWashInDiffDeg) < 0.20,
                    $"{d.Id}: expected scaled multi-engine wingWashInDiffDeg in (0.02, 0.20), got {d.WingWashInDiffDeg:F4}");
            }
            else
            {
                Assert.Fail($"Unexpected aircraft id '{d.Id}'");
            }
        }
    }

    [Fact]
    public void SpitfireMk9_IdleApproachAndFullPowerGoAround_AreReducedAndEasilyControllable()
    {
        string dir = Path.Combine(AircraftRoot, "spitfire-mk9");
        AircraftDefinition calibrated = AircraftLoader.LoadFromDirectory(dir);
        AircraftDefinition unrecovered = LoadUnrecoveredBaseline(dir);

        double approachSpeedMs = SingleMissionScenarioModel.ComputeApproachSpeedMs(calibrated);
        const double altitudeM = 300.0;
        double alphaRad = 5.5 * DeterministicMath.DegToRad;

        // 1. Full-power go-around at approach speed (gear down, flaps 0.5, throttle 1.0)
        var (calGoAccel, calGoBank2s, calGoStick) = MeasureRollResponse(
            calibrated, altitudeM, approachSpeedMs, alphaRad, throttle: 1.0, gear: 1.0, flaps: 0.5);
        var (baseGoAccel, baseGoBank2s, baseGoStick) = MeasureRollResponse(
            unrecovered, altitudeM, approachSpeedMs, alphaRad, throttle: 1.0, gear: 1.0, flaps: 0.5);

        // 2. Idle-power approach (gear down, flaps 0.5, throttle 0.0)
        var (calIdleAccel, calIdleBank2s, calIdleStick) = MeasureRollResponse(
            calibrated, altitudeM, approachSpeedMs, alphaRad, throttle: 0.0, gear: 1.0, flaps: 0.5);
        var (baseIdleAccel, baseIdleBank2s, baseIdleStick) = MeasureRollResponse(
            unrecovered, altitudeM, approachSpeedMs, alphaRad, throttle: 0.0, gear: 1.0, flaps: 0.5);

        _output.WriteLine(
            $"Spitfire IX Go-Around (V={approachSpeedMs:F1} m/s): " +
            $"accel {baseGoAccel:F1} -> {calGoAccel:F1} deg/s^2, " +
            $"bank@2s {baseGoBank2s:F1} -> {calGoBank2s:F1} deg, " +
            $"stick {baseGoStick:F3} -> {calGoStick:F3}");
        _output.WriteLine(
            $"Spitfire IX Idle Approach (V={approachSpeedMs:F1} m/s): " +
            $"accel {baseIdleAccel:F1} -> {calIdleAccel:F1} deg/s^2, " +
            $"bank@2s {baseIdleBank2s:F1} -> {calIdleBank2s:F1} deg, " +
            $"stick {baseIdleStick:F3} -> {calIdleStick:F3}");

        // Go-around roll acceleration and required stick drop by ~55-65% and remain easily controllable (< 0.30 stick).
        Assert.True(calGoAccel < 0.0, "CW Spitfire IX must still roll left under full-power go-around torque.");
        Assert.True(System.Math.Abs(calGoAccel) < 0.45 * System.Math.Abs(baseGoAccel),
            $"Expected >55% reduction in go-around roll accel: base={baseGoAccel:F1}, cal={calGoAccel:F1}");
        Assert.True(System.Math.Abs(calGoBank2s) < 0.70 * System.Math.Abs(baseGoBank2s)
            && System.Math.Abs(calGoBank2s) < 20.0,
            $"Expected bounded reduced go-around 2s bank (<20 deg and <70% of baseline): base={baseGoBank2s:F1}, cal={calGoBank2s:F1}");
        Assert.True(calGoStick < 0.30,
            $"Go-around aileron stick {calGoStick:F3} should stay below 0.30");

        // Idle approach wash-in roll drops by ~55-65% and stays gentle (< 0.15 stick).
        Assert.True(calIdleAccel > 0.0, "Idle Spitfire IX wash-in should still slightly roll right.");
        Assert.True(System.Math.Abs(calIdleAccel) < 0.45 * System.Math.Abs(baseIdleAccel),
            $"Expected >55% reduction in idle-approach roll accel: base={baseIdleAccel:F1}, cal={calIdleAccel:F1}");
        Assert.True(System.Math.Abs(calIdleBank2s) < 0.75 * System.Math.Abs(baseIdleBank2s)
            && System.Math.Abs(calIdleBank2s) < 6.0,
            $"Expected bounded reduced idle-approach 2s bank (<6 deg and <75% of baseline): base={baseIdleBank2s:F1}, cal={calIdleBank2s:F1}");
        Assert.True(calIdleStick < 0.15,
            $"Idle-approach aileron stick {calIdleStick:F3} should stay below 0.15");
    }

    [Fact]
    public void SlipstreamTorqueRecovery_PreservesFullGyroscopicPFactorAndTailSwirl()
    {
        AircraftDefinition unrecovered = AircraftLoader.Parse(MinimalPropJson("\"slipstreamTorqueRecovery\": 0.0"));
        AircraftDefinition recovered = AircraftLoader.Parse(MinimalPropJson("\"slipstreamTorqueRecovery\": 0.62"));

        // Settled high-alpha full-power state with non-zero pitch rate to exercise gyroscopic precession,
        // P-factor, and helical tail swirl simultaneously.
        double alphaRad = 8.0 * DeterministicMath.DegToRad;
        var simBase = CreateSettledSim(unrecovered, 1000.0, 68.0, alphaRad, throttle: 1.0, gear: 0.0, flaps: 0.0);
        var simRec = CreateSettledSim(recovered, 1000.0, 68.0, alphaRad, throttle: 1.0, gear: 0.0, flaps: 0.0);
        simBase.State.AngularVelocityBody = new Vec3(0.0, 0.35, 0.0);
        simRec.State.AngularVelocityBody = new Vec3(0.0, 0.35, 0.0);

        var ctrl = new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
        simBase.Step(ctrl, Dt);
        simRec.Step(ctrl, Dt);

        // Roll torque is scaled by (1 - 0.62) = 0.38.
        Assert.Equal(simBase.LastEngineRollMoment * 0.38, simRec.LastEngineRollMoment, precision: 6);
        // Pitch & yaw angular velocities (driven by gyroscopic precession, P-factor, and tail swirl)
        // remain identical on an uncanted thrust axis.
        Assert.Equal(simBase.State.AngularVelocityBody.Y, simRec.State.AngularVelocityBody.Y, precision: 10);
        Assert.Equal(simBase.State.AngularVelocityBody.Z, simRec.State.AngularVelocityBody.Z, precision: 10);
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("bf109-g6")]
    [InlineData("p51d-25")]
    [InlineData("fw190-a8")]
    public void DynamicPowerTransients_ChopAndSlamThrottle_StayGentleAndRecoverable(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
        double approachMs = SingleMissionScenarioModel.ComputeApproachSpeedMs(d);
        double speedMs = DeterministicMath.Max(approachMs * 1.15, 65.0);
        const double altitudeM = 500.0;
        double alphaRad = 4.0 * DeterministicMath.DegToRad;

        // 1. Sudden throttle slam from 0.20 -> 1.00 (go-around transient over 2 s hands-off)
        var slamSim = CreateSettledSim(d, altitudeM, speedMs, alphaRad, throttle: 0.20, gear: 0.0, flaps: 0.0);
        double maxSlamRollRate = 0.0;
        double maxSlamBank = 0.0;
        for (int i = 0; i < 2 * 240; i++)
        {
            slamSim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
            maxSlamRollRate = System.Math.Max(maxSlamRollRate, System.Math.Abs(slamSim.State.AngularVelocityBody.X) * RadToDeg);
            maxSlamBank = System.Math.Max(maxSlamBank, System.Math.Abs(BankDeg(slamSim.State.Orientation)));
        }

        // 2. Sudden power chop from 0.85 -> 0.00 (approach power-cut transient over 2 s hands-off)
        var chopSim = CreateSettledSim(d, altitudeM, speedMs, alphaRad, throttle: 0.85, gear: 0.0, flaps: 0.0);
        double maxChopRollRate = 0.0;
        double maxChopBank = 0.0;
        for (int i = 0; i < 2 * 240; i++)
        {
            chopSim.Step(new Controls(Throttle: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
            maxChopRollRate = System.Math.Max(maxChopRollRate, System.Math.Abs(chopSim.State.AngularVelocityBody.X) * RadToDeg);
            maxChopBank = System.Math.Max(maxChopBank, System.Math.Abs(BankDeg(chopSim.State.Orientation)));
        }

        _output.WriteLine(
            $"{id,-14} V={speedMs:F1} m/s | slam 0.2->1.0: max|p|={maxSlamRollRate:F1} deg/s max|phi|={maxSlamBank:F1} deg | " +
            $"chop 0.85->0.0: max|p|={maxChopRollRate:F1} deg/s max|phi|={maxChopBank:F1} deg");

        Assert.True(maxSlamRollRate < 22.0,
            $"{id} throttle slam peak roll rate {maxSlamRollRate:F1} deg/s exceeded 22 deg/s");
        Assert.True(maxSlamBank < 25.0,
            $"{id} throttle slam 2 s bank {maxSlamBank:F1} deg exceeded 25 deg");
        Assert.True(maxChopRollRate < 12.0,
            $"{id} power chop peak roll rate {maxChopRollRate:F1} deg/s exceeded 12 deg/s");
        Assert.True(maxChopBank < 12.0,
            $"{id} power chop 2 s bank {maxChopBank:F1} deg exceeded 12 deg");
    }

    private static AircraftDefinition LoadUnrecoveredBaseline(string dir)
    {
        JsonObject obj = JsonNode.Parse(File.ReadAllText(Path.Combine(dir, "aircraft.json")))!.AsObject();
        double rec = obj["slipstreamTorqueRecovery"]?.GetValue<double>() ?? 0.0;
        double wash = obj["wingWashInDiffDeg"]?.GetValue<double>() ?? 0.0;
        obj["slipstreamTorqueRecovery"] = 0.0;
        obj["wingWashInDiffDeg"] = wash / (1.0 - rec);
        string? aeroCsv = obj["aeroTable"] is JsonNode an
            ? File.ReadAllText(Path.Combine(dir, an.GetValue<string>()))
            : null;
        return AircraftLoader.Parse(obj.ToJsonString(), aeroCsv);
    }

    private static (double initialRollAccelDegS2, double bankAt2sDeg, double requiredAileronStick) MeasureRollResponse(
        AircraftDefinition d, double altM, double speedMs, double alphaRad, double throttle, double gear, double flaps)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaRad, throttle, gear, flaps);
        var ctrl = new Controls(Throttle: throttle, GearDown: gear, Flaps: flaps, Mixture: 0.85, Radiator: 0.5);

        sim.Step(ctrl, Dt);
        double pDotRadS2 = sim.State.AngularVelocityBody.X / Dt;
        double initialRollAccelDegS2 = pDotRadS2 * RadToDeg;

        // Required aileron stick fraction to cancel initial roll moment at this qbar
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double maxAileronMoment = qbar * d.WingAreaM2 * d.WingSpanM * d.ClAileronPerRad;
        double netRollMoment = System.Math.Abs(pDotRadS2 * d.IxxKgM2);
        double requiredStick = netRollMoment / maxAileronMoment;

        for (int i = 1; i < 2 * 240; i++)
        {
            sim.Step(ctrl, Dt);
        }
        double bankAt2sDeg = BankDeg(sim.State.Orientation);
        return (initialRollAccelDegS2, bankAt2sDeg, requiredStick);
    }

    private static AircraftSimulator CreateSettledSim(
        AircraftDefinition d, double altM, double speedMs, double alphaRad, double throttle, double gear, double flaps)
    {
        Quat q = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alphaRad)).Normalized();
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, altM),
            VelocityEnu = new Vec3(0.0, speedMs, 0.0),
            Orientation = q,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(gear, flaps);
        var ctrl = new Controls(Throttle: throttle, GearDown: gear, Flaps: flaps, Mixture: 0.85, Radiator: 0.5);
        for (int i = 0; i < 6 * 240; i++)
        {
            sim.Step(ctrl, Dt);
            sim.ReframePose(new Vec3(0.0, 0.0, altM), new Vec3(0.0, speedMs, 0.0), q);
            sim.State.AngularVelocityBody = Vec3.Zero;
            sim.State.FuelKg = d.FuelMassKg;
            sim.State.MassKg = d.MassKg;
        }
        return sim;
    }

    private static double BankDeg(Quat q)
    {
        Vec3 forward = q.Rotate(Vec3.UnitX);
        Vec3 right = q.Rotate(Vec3.UnitY);
        Vec3 up = -q.Rotate(Vec3.UnitZ);
        Vec3 horizonUp = (Vec3.UnitZ - forward * forward.Z).NormalizedOrZero();
        if (horizonUp.LengthSquared < 0.5) return 0.0;
        return DeterministicMath.Atan2(right.Dot(horizonUp), up.Dot(horizonUp)) * RadToDeg;
    }
}
