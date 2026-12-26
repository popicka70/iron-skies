using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class HighSpeedAndEnvelopeTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private const double KmhPerMs = 3.6;
    private readonly ITestOutputHelper _output;

    public HighSpeedAndEnvelopeTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IEnumerable<string> AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)!;

    public static IEnumerable<object[]> AllAircraftTheoryData() =>
        AllAircraftIds().Select(id => new object[] { id });

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"env-test\", \"displayName\": \"Env Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"maxStaticThrustN\": 8000, \"propellerEfficiency\": 0.85, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
        "\"idleRpm\": 600, \"maxRpm\": 2800, \"rpmLagSeconds\": 1, " +
        "\"maxManifoldPressureInHg\": 36, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95" +
        (string.IsNullOrWhiteSpace(extra) ? "" : ", " + extra) + " }";

    [Fact]
    public void AbsentStiffeningAndRolloffKeys_DefaultToZero_AndRemainBitIdentical()
    {
        AircraftDefinition legacy = AircraftDefinition.TrainingAircraft;
        Assert.Equal(0.0, legacy.AileronStiffeningQPa);
        Assert.Equal(0.0, legacy.ElevatorStiffeningQPa);
        Assert.Equal(0.0, legacy.RudderStiffeningQPa);
        Assert.Equal(0.0, legacy.MachControlRolloff);

        AircraftDefinition parsedDefault = AircraftLoader.Parse(MinimalJson(""));
        AircraftDefinition parsedExplicitZero = AircraftLoader.Parse(MinimalJson(
            "\"aileronStiffeningQPa\": 0.0, \"elevatorStiffeningQPa\": 0.0, " +
            "\"rudderStiffeningQPa\": 0.0, \"machControlRolloff\": 0.0"));

        static ulong Run(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 150.0));
            for (int i = 0; i < 720; i++)
            {
                double t = i * Dt;
                sim.Step(new Controls(
                    Elevator: 0.10 * System.Math.Sin(t * 2.0),
                    Aileron: 0.25 * System.Math.Cos(t * 1.5),
                    Rudder: 0.08 * System.Math.Sin(t * 0.9),
                    Throttle: 0.85,
                    GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(parsedDefault), Run(parsedExplicitZero));
    }

    [Theory]
    [InlineData("\"aileronStiffeningQPa\": -1.0")]
    [InlineData("\"aileronStiffeningQPa\": 1000001.0")]
    [InlineData("\"elevatorStiffeningQPa\": -0.5")]
    [InlineData("\"elevatorStiffeningQPa\": 1000001.0")]
    [InlineData("\"rudderStiffeningQPa\": -0.1")]
    [InlineData("\"rudderStiffeningQPa\": 1000001.0")]
    [InlineData("\"machControlRolloff\": -0.1")]
    [InlineData("\"machControlRolloff\": 10.1")]
    [InlineData("\"superchargerGears\": [{\"ratedPowerHp\": 1500, \"fullThrottleHeightM\": 4000, \"decayExponent\": 1}, {\"ratedPowerHp\": 1300, \"fullThrottleHeightM\": 2000, \"decayExponent\": 1}]")]
    [InlineData("\"superchargerGears\": [{\"ratedPowerHp\": 1500, \"fullThrottleHeightM\": 2000, \"decayExponent\": 6.0}]")]
    public void InvalidStiffeningRolloffOrSuperchargerBounds_AreRejected(string extra)
    {
        Assert.Throws<InvalidOperationException>(() => AircraftLoader.Parse(MinimalJson(extra)));
    }

    [Fact]
    public void StiffeningAndRolloff_AllocateZeroBytesPerStep()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"criticalMach\": 0.70, \"aileronStiffeningQPa\": 18000, " +
            "\"elevatorStiffeningQPa\": 32000, \"rudderStiffeningQPa\": 28000, " +
            "\"machControlRolloff\": 1.0"));
        var controls = new Controls(
            Elevator: 0.10, Aileron: 0.50, Rudder: 0.05, Throttle: 0.85, GearDown: 0.0);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 5000.0, 260.0));
        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 5000.0, 260.0)),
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
    public void StiffeningAndRolloff_IsBitForBitDeterministic()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"criticalMach\": 0.70, \"aileronStiffeningQPa\": 18000, " +
            "\"elevatorStiffeningQPa\": 32000, \"rudderStiffeningQPa\": 28000, " +
            "\"machControlRolloff\": 1.0"));

        ulong Run()
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 4000.0, 240.0, 0.2));
            for (int i = 0; i < 5 * 240; i++)
            {
                double t = i * Dt;
                sim.Step(new Controls(
                    Elevator: 0.12 * System.Math.Sin(t * 1.9),
                    Aileron: 0.60 * System.Math.Cos(t * 1.1),
                    Rudder: 0.08 * System.Math.Sin(t * 0.7),
                    Throttle: 0.85,
                    GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(), Run());
    }

    [Theory]
    [InlineData("me262-a1a")]
    [InlineData("ar234-b2")]
    public void JetRunwayIdleSlam_AndQuantizedHotasRamp_DoNotFlameOut(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

        // Scenario 1: spawn on runway at idle, pause 1 s, then slam throttle straight to 1.0.
        var simSlam = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 240; i++)
        {
            simSlam.Step(new Controls(Throttle: 0.0, Brake: 1.0, Mixture: 1.0), Dt);
        }
        for (int i = 0; i < 5 * 240; i++)
        {
            simSlam.Step(new Controls(Throttle: 1.0, Brake: 0.0, Mixture: 1.0), Dt);
        }
        for (int e = 0; e < d.EngineCount; e++)
        {
            Assert.False(simSlam.EngineFlamedOutAt(e), $"{id}: engine {e} flamed out on runway slam");
        }

        // Scenario 2: airborne low-RPM quantized 60 Hz HOTAS advance at 0.36/s (4-tick steps of 0.006).
        var simHotas = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 120.0));
        simHotas.SetGearAndFlaps(0.0, 0.0);
        double throttle = 0.0;
        for (int i = 0; i < 4 * 240; i++)
        {
            if (i % 4 == 0 && i > 0)
            {
                throttle = System.Math.Min(1.0, throttle + 0.006);
            }
            simHotas.Step(new Controls(Throttle: throttle, GearDown: 0.0, Mixture: 1.0), Dt);
        }
        for (int e = 0; e < d.EngineCount; e++)
        {
            Assert.False(simHotas.EngineFlamedOutAt(e), $"{id}: engine {e} flamed out on 60Hz HOTAS advance");
        }
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void All26Aircraft_HighSpeedRollRate_ReflectsControlStiffening(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
        Assert.True(d.AileronStiffeningQPa > 0.0, $"{id}: missing aileronStiffeningQPa");
        Assert.True(d.ElevatorStiffeningQPa > 0.0, $"{id}: missing elevatorStiffeningQPa");
        Assert.True(d.RudderStiffeningQPa > 0.0, $"{id}: missing rudderStiffeningQPa");
        Assert.True(d.MachControlRolloff > 0.0, $"{id}: missing machControlRolloff");

        double r300 = MeasurePeakRollRateDegS(d, 1000.0, 300.0 / KmhPerMs);
        double r450 = MeasurePeakRollRateDegS(d, 1000.0, 450.0 / KmhPerMs);
        double r600 = MeasurePeakRollRateDegS(d, 1000.0, 600.0 / KmhPerMs);
        double r700 = MeasurePeakRollRateDegS(d, 1000.0, 700.0 / KmhPerMs);

        _output.WriteLine($"{id,-14} | Roll(300/450/600/700 IAS): {r300,5:F1} {r450,5:F1} {r600,5:F1} {r700,5:F1} deg/s");

        Assert.True(r300 > 10.0 && r700 > 10.0, $"{id}: roll authority must not collapse to zero");
        Assert.True(r700 < r300 * (700.0 / 300.0) * 0.85,
            $"{id}: 700 km/h roll ({r700:F1}) did not stiffen vs linear scaling from 300 km/h ({r300:F1})");

        if (id is "bf109-f2" or "bf109-g6" or "bf109-k4" or "spitfire-mk2a" or "spitfire-mk9" or "p38j")
        {
            double peak = System.Math.Max(r450, r600);
            Assert.True(peak > r300 && peak > r700,
                $"{id}: expected peak in 450-600 km/h band (300={r300:F1}, 450={r450:F1}, 600={r600:F1}, 700={r700:F1})");
            Assert.True(r700 <= 75.0, $"{id}: heavy-stick roll at 700 km/h={r700:F1} > 75 deg/s");
        }
        else if (id is "fw190-a8" or "fw190-d9" or "tempest-v")
        {
            Assert.True(r700 >= 95.0, $"{id}: light-aileron roll at 700 km/h={r700:F1} < 95 deg/s");
        }
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void All26Aircraft_PropulsionSchedulesAndAltitudeEnvelope(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
        bool isJet = d.EngineUnits.Any(e => e.IsDirectThrust);

        if (!isJet)
        {
            foreach (EngineDefinition eng in d.EngineUnits)
            {
                Assert.NotNull(eng.Gearbox);
                Assert.NotNull(eng.PropellerEfficiencySchedule);
                Assert.True(eng.PropellerDiameterM > 0.0, $"{id}: missing propellerDiameterM");
            }
        }

        double v0 = FindVmaxAtAltitude(d, 0.0) * KmhPerMs;
        double v3 = FindVmaxAtAltitude(d, 3000.0) * KmhPerMs;
        double v6 = FindVmaxAtAltitude(d, 6000.0) * KmhPerMs;
        double v9 = FindVmaxAtAltitude(d, 9000.0) * KmhPerMs;

        _output.WriteLine($"{id,-14} | Vmax(0/3/6/9k): {v0,5:F1} {v3,5:F1} {v6,5:F1} {v9,5:F1} km/h");

        if (d.VneIasMs < 80.0)
        {
            Assert.True(v0 >= 140.0, $"{id}: light-biplane SL Vmax={v0:F1} km/h unexpectedly low");
        }
        else
        {
            Assert.True(v0 >= 250.0, $"{id}: SL Vmax={v0:F1} km/h unexpectedly low");
            Assert.True(v6 >= 220.0, $"{id}: 6km Vmax={v6:F1} km/h unexpectedly low");
        }

        if (id is "spitfire-mk2a" or "spitfire-mk9" or "spitfire-mk14" or "bf109-f2" or "bf109-g6" or "bf109-k4"
            or "p51d-25" or "p47b" or "p47d-25" or "p38j" or "mosquito-fb6"
            or "me262-a1a" or "ar234-b2" or "b17g" or "b24j")
        {
            Assert.True(v9 >= 400.0, $"{id}: high-alt Vmax at 9km={v9:F1} km/h < 400 km/h");
        }
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void All26Aircraft_PhugoidOscillation_IsBoundedAndDamped(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
        double vmax2k = FindVmaxAtAltitude(d, 2000.0);
        double v80 = 0.80 * vmax2k;

        (double firstHalfExcursion, double secondHalfExcursion, double totalExcursion, double minV, double maxV) =
            MeasurePhugoid120s(d, 2000.0, v80);

        _output.WriteLine(
            $"{id,-14} | Phugoid 120s: total={totalExcursion,5:F1}m first60={firstHalfExcursion,5:F1}m second60={secondHalfExcursion,5:F1}m V=({minV * KmhPerMs:F0}..{maxV * KmhPerMs:F0} km/h)");

        double maxExcursion = v80 > 192.0 && d.EngineUnits[0].IsDirectThrust
            ? System.Math.Max(400.0, 1.65 * (v80 + 7.5) * 15.0 / Isa.Gravity)
            : 400.0;
        Assert.True(totalExcursion <= maxExcursion,
            $"{id}: phugoid altitude excursion {totalExcursion:F1} m > {maxExcursion:F0} m");
        Assert.True(secondHalfExcursion <= firstHalfExcursion * 1.05,
            $"{id}: phugoid not damped (first60={firstHalfExcursion:F1} m, second60={secondHalfExcursion:F1} m)");
    }

    [Fact]
    public void LegacyCalibratedPolars_MatchTurnStallAndDistinctPolarAnchors()
    {
        AircraftDefinition spit = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "spitfire-mk9"));
        AircraftDefinition bf109 = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "bf109-g6"));
        AircraftDefinition mossie = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "mosquito-fb6"));

        // 1. bf109-g6 is no longer a copy of spitfire-mk9's polar.
        Assert.NotEqual(spit.Table!.ClAt(0.0), bf109.Table!.ClAt(0.0));
        Assert.NotEqual(spit.Table!.CdAt(8.0 * DeterministicMath.DegToRad),
            bf109.Table!.CdAt(8.0 * DeterministicMath.DegToRad));

        // 2. Spitfire Mk IX and Bf 109 G-6 SL sustained 360° turns are realistic (vs bogus 11.2 s / 14.0 s).
        (double spitTurnS, double spitMaxG) = MeasureSeaLevelSustainedTurn(spit);
        (double bf109TurnS, double bf109MaxG) = MeasureSeaLevelSustainedTurn(bf109);
        _output.WriteLine($"SL sustained turn: spitfire-mk9={spitTurnS:F1}s ({spitMaxG:F2}G), bf109-g6={bf109TurnS:F1}s ({bf109MaxG:F2}G)");

        Assert.InRange(spitTurnS, 15.0, 22.0);
        Assert.InRange(spitMaxG, 2.5, 4.3);
        Assert.InRange(bf109TurnS, 19.0, 27.0);
        Assert.InRange(bf109MaxG, 2.0, 3.2);

        // 3. Mosquito FB VI CLmax raised from 1.063 to ~1.40 so it does not prematurely stall in turns.
        double mossieClMax = 0.0;
        for (double a = 0.0; a <= 20.0; a += 0.25)
        {
            mossieClMax = System.Math.Max(mossieClMax,
                AeroModel.LiftCoefficient(mossie, a * DeterministicMath.DegToRad, 0.0, 0.0));
        }
        _output.WriteLine($"mosquito-fb6 CLmax={mossieClMax:F3}");
        Assert.InRange(mossieClMax, 1.35, 1.48);
    }

    private static (double turnSeconds, double maxG) MeasureSeaLevelSustainedTurn(AircraftDefinition d)
    {
        AtmosphereSample atm = Isa.Sample(0.0);
        double weight = d.MassKg * Isa.Gravity;
        double bestTurnS = double.MaxValue;
        double bestG = 1.0;

        for (double v = 60.0; v <= 150.0; v += 2.0)
        {
            double qS = 0.5 * atm.DensityKgM3 * v * v * d.WingAreaM2;
            double thrust = TotalSteadyThrust(d, 0.0, v, 1.0, out _);
            for (double alphaDeg = 2.0; alphaDeg <= 15.0; alphaDeg += 0.2)
            {
                double a = alphaDeg * DeterministicMath.DegToRad;
                double cd = AeroModel.DragCoefficient(d, a, 0.0, 0.0, 0.0, 0.5);
                double drag = qS * cd;
                if (drag > thrust) break;
                double cl = AeroModel.LiftCoefficient(d, a, 0.0, 0.0);
                double n = qS * cl / weight;
                if (n <= 1.01) continue;
                double omega = Isa.Gravity * DeterministicMath.Sqrt(n * n - 1.0) / v;
                double turnS = DeterministicMath.TwoPi / omega;
                if (turnS < bestTurnS)
                {
                    bestTurnS = turnS;
                    bestG = n;
                }
            }
        }
        return (bestTurnS, bestG);
    }

    private static double MeasurePeakRollRateDegS(AircraftDefinition d, double altM, double iasMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double tasMs = iasMs / DeterministicMath.Sqrt(atm.DensityRatio);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, altM, tasMs))
        {
            // Wind-tunnel aero stiffening probe runs bombers up to 700 km/h IAS above structural Vne.
            StructuralEnvelopeEnabled = false,
        };
        sim.SetGearAndFlaps(0.0, 0.0);
        double peak = 0.0;
        for (int i = 0; i < 480; i++)
        {
            sim.Step(new Controls(Aileron: 1.0, Throttle: 0.7, GearDown: 0.0, Mixture: 0.85), Dt);
            peak = System.Math.Max(peak, System.Math.Abs(sim.State.AngularVelocityBody.X) * RadToDeg);
        }
        return peak;
    }

    private static (double first60, double second60, double total, double minV, double maxV) MeasurePhugoid120s(
        AircraftDefinition d, double altM, double vTrim)
    {
        (double alpha, double thr, double elev) = FindLevelTrimWithPitchAndEngine(d, altM, vTrim);
        double vStart = vTrim + 15.0;
        Quat q = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alpha)).Normalized();
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, altM),
            VelocityEnu = new Vec3(0.0, vStart, 0.0),
            Orientation = q,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        var ctrl = new Controls(Throttle: thr, Elevator: elev, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
        int settleSteps = (d.EngineUnits[0].IsJet ? 28 : 8) * 240;
        for (int i = 0; i < settleSteps; i++)
        {
            sim.Step(ctrl, Dt);
            sim.ReframePose(new Vec3(0.0, 0.0, altM), new Vec3(0.0, vStart, 0.0), q);
            sim.State.AngularVelocityBody = Vec3.Zero;
            sim.State.FuelKg = d.FuelMassKg;
            sim.State.MassKg = d.MassKg;
        }

        double min1 = altM, max1 = altM;
        double min2 = double.MaxValue, max2 = double.MinValue;
        double minV = vStart, maxV = vStart;
        for (int i = 0; i < 120 * 240; i++)
        {
            double bank = BankRad(sim.State.Orientation);
            double aileron = DeterministicMath.Clamp(-bank * 2.0 - sim.State.AngularVelocityBody.X * 0.5, -0.5, 0.5);
            sim.Step(new Controls(Throttle: thr, Elevator: elev, Aileron: aileron, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
            if (d.EngineUnits[0].IsRocket)
            {
                sim.State.FuelKg = d.FuelMassKg;
                sim.State.MassKg = d.MassKg;
            }
            double alt = sim.State.AltitudeMeters;
            double v = sim.Telemetry.SpeedMs;
            if (i < 60 * 240)
            {
                if (alt < min1) min1 = alt;
                if (alt > max1) max1 = alt;
            }
            else
            {
                if (alt < min2) min2 = alt;
                if (alt > max2) max2 = alt;
            }
            if (v < minV) minV = v;
            if (v > maxV) maxV = v;
        }
        double first60 = max1 - min1;
        double second60 = max2 - min2;
        double total = System.Math.Max(max1, max2) - System.Math.Min(min1, min2);
        return (first60, second60, total, minV, maxV);
    }

    private static (double alpha, double throttle, double elevator) FindLevelTrimWithPitchAndEngine(
        AircraftDefinition d, double altM, double speedMs)
    {
        (double alpha, double thr, _) = FindLevelTrimWithPitch(d, altM, speedMs);
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec);
        double engPitchMoment = 0.0;
        foreach (EngineDefinition eng in d.EngineUnits)
        {
            double perEngThrust = thrustTotal / d.EngineCount;
            Vec3 f = eng.ThrustAxisBody * perEngThrust;
            engPitchMoment += Vec3.Cross(eng.PositionBody, f).Y;
        }
        if (d.EngineCount == 1 && d.EngineUnits[0].PositionBody == Vec3.Zero
            && (d.EngineSideCantDeg != 0.0 || d.EngineDownThrustDeg != 0.0))
        {
            double propArmX = d.FuselageLengthM > 0.0 ? d.FuselageLengthM * 0.28 : d.MeanChordM * 1.25;
            engPitchMoment += -propArmX * thrustVec.Z;
        }
        double engCm = qbar * d.WingAreaM2 * d.MeanChordM > 1e-6
            ? engPitchMoment / (qbar * d.WingAreaM2 * d.MeanChordM)
            : 0.0;
        double cmZero = AeroModel.PitchMomentCoefficient(d, alpha, d.FixedElevatorTabBias, 0.0, mach) + engCm;
        double elev = d.CmElevatorPerRad > 1e-6
            ? DeterministicMath.Clamp(-cmZero / d.CmElevatorPerRad, -1.0, 1.0)
            : 0.0;
        return (alpha, thr, elev);
    }

    private static double BankRad(Quat q)
    {
        Vec3 forward = q.Rotate(Vec3.UnitX);
        Vec3 right = q.Rotate(Vec3.UnitY);
        Vec3 up = -q.Rotate(Vec3.UnitZ);
        Vec3 horizonUp = (Vec3.UnitZ - forward * forward.Z).NormalizedOrZero();
        if (horizonUp.LengthSquared < 0.5) return 0.0;
        return DeterministicMath.Atan2(-right.Dot(horizonUp), up.Dot(horizonUp));
    }

    private static double FindVmaxAtAltitude(AircraftDefinition d, double altM)
    {
        double lo = 25.0, hi = 280.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double v = 0.5 * (lo + hi);
            (_, double netThrust) = NetHorizontalForceAtFullThrottle(d, altM, v);
            if (netThrust > 0.0) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }

    private static (double alpha, double netHorizontal) NetHorizontalForceAtFullThrottle(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double thrustTotal = TotalSteadyThrust(d, altM, speedMs, 1.0, out Vec3 thrustDirWeighted);
        double weight = d.MassKg * Isa.Gravity;

        double alphaLo = -0.10, alphaHi = 0.25;
        for (int i = 0; i < 50; i++)
        {
            double a = 0.5 * (alphaLo + alphaHi);
            double qWing = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cl = AeroModel.LiftCoefficient(d, a, d.FixedElevatorTabBias, 0.0, double.PositiveInfinity, mach);
            double lift = qWing * d.WingAreaM2 * cl;
            double vertical = lift - weight + thrustDirWeighted.X * DeterministicMath.Sin(a)
                - thrustDirWeighted.Z * DeterministicMath.Cos(a);
            if (vertical < 0.0) alphaLo = a; else alphaHi = a;
        }
        double alpha = 0.5 * (alphaLo + alphaHi);
        double qWingFinal = d.PropwashLiftFactor > 0.0
            ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
        double cd = AeroModel.DragCoefficient(d, alpha, d.FixedElevatorTabBias, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
        double drag = qWingFinal * d.WingAreaM2 * cd;
        double horiz = thrustDirWeighted.X * DeterministicMath.Cos(alpha)
            + thrustDirWeighted.Z * DeterministicMath.Sin(alpha) - drag;
        return (alpha, horiz);
    }

    private static (double alpha, double throttle, double elevator) FindLevelTrimWithPitch(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double weight = d.MassKg * Isa.Gravity;

        double tLo = 0.05, tHi = 1.0;
        double alphaBest = 0.0;
        double elevBest = 0.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double thr = 0.5 * (tLo + tHi);
            double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec);
            double aLo = -0.10, aHi = 0.25;
            double elev = 0.0;
            for (int j = 0; j < 45; j++)
            {
                double a = 0.5 * (aLo + aHi);
                double cmZero = AeroModel.PitchMomentCoefficient(d, a, d.FixedElevatorTabBias, 0.0, mach);
                elev = d.CmElevatorPerRad > 1e-6
                    ? DeterministicMath.Clamp(-cmZero / d.CmElevatorPerRad, -1.0, 1.0)
                    : 0.0;
                double totalElev = DeterministicMath.Clamp(elev + d.FixedElevatorTabBias, -1.0, 1.0);
                double qWing = d.PropwashLiftFactor > 0.0
                    ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
                double cl = AeroModel.LiftCoefficient(d, a, totalElev, 0.0, double.PositiveInfinity, mach);
                double lift = qWing * d.WingAreaM2 * cl;
                double vert = lift - weight + thrustVec.X * DeterministicMath.Sin(a)
                    - thrustVec.Z * DeterministicMath.Cos(a);
                if (vert < 0.0) aLo = a; else aHi = a;
            }
            alphaBest = 0.5 * (aLo + aHi);
            double cmB = AeroModel.PitchMomentCoefficient(d, alphaBest, d.FixedElevatorTabBias, 0.0, mach);
            elevBest = d.CmElevatorPerRad > 1e-6
                ? DeterministicMath.Clamp(-cmB / d.CmElevatorPerRad, -1.0, 1.0)
                : 0.0;
            double totalElevF = DeterministicMath.Clamp(elevBest + d.FixedElevatorTabBias, -1.0, 1.0);
            double qWingF = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cd = AeroModel.DragCoefficient(d, alphaBest, totalElevF, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
            double drag = qWingF * d.WingAreaM2 * cd;
            double horiz = thrustVec.X * DeterministicMath.Cos(alphaBest)
                + thrustVec.Z * DeterministicMath.Sin(alphaBest) - drag;
            if (horiz < 0.0) tLo = thr; else tHi = thr;
        }
        return (alphaBest, 0.5 * (tLo + tHi), elevBest);
    }

    private static double TotalSteadyThrust(
        AircraftDefinition d, double altM, double speedMs, double throttle, out Vec3 thrustVec)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double total = 0.0;
        Vec3 vec = Vec3.Zero;
        foreach (EngineDefinition cfg in d.EngineUnits)
        {
            Propulsion.IEngineModel eng = cfg.IsJet
                ? new Propulsion.JetEngineModel(cfg)
                : cfg.IsRocket
                    ? new Propulsion.RocketEngineModel(cfg)
                    : new Propulsion.EngineModel(cfg);
            double mix = EnvelopeMixture(cfg, atm.DensityRatio);
            int engineSteps = (cfg.IsJet ? 28 : 8) * 240;
            for (int i = 0; i < engineSteps; i++)
            {
                eng.Step(throttle, mix, 0.5, atm, Dt, d.FuelMassKg);
            }
            double t = eng.ThrustN(speedMs, atm);
            total += t;
            vec += cfg.ThrustAxisBody * t;
        }
        thrustVec = vec;
        return total;
    }

    private static double EnvelopeMixture(EngineDefinition cfg, double densityRatio) =>
        cfg.MixtureLeaningEnabled && !cfg.AutoMixtureControl
            ? DeterministicMath.Clamp(cfg.BestPowerMixture * densityRatio, 0.15, 0.85)
            : 0.85;
}
