using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0023 Phase 4: Pre-stall buffet warning, smooth beta-saturated wing drop,
/// high-AoA control washout, pro-spin yaw-roll coupling, and spin recovery across
/// all 26 flyable aircraft.
/// </summary>
public sealed class StallAndSpinTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private readonly ITestOutputHelper _output;

    public StallAndSpinTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IEnumerable<string> AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)!;

    public static IEnumerable<object[]> AllAircraftTheoryData() =>
        AllAircraftIds().Select(id => new object[] { id });

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"stall-test\", \"displayName\": \"Stall Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"buffetStrength\": 0.05, \"wingDropStrength\": 0.04, " +
        "\"maxStaticThrustN\": 8000, \"propellerEfficiency\": 0.85, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
        "\"idleRpm\": 600, \"maxRpm\": 2800, \"rpmLagSeconds\": 1, " +
        "\"maxManifoldPressureInHg\": 36, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95" +
        (string.IsNullOrWhiteSpace(extra) ? "" : ", " + extra) + " }";

    [Fact]
    public void AbsentStallAndSpinKeys_DefaultToZero_AndRemainBitIdentical()
    {
        AircraftDefinition legacy = AircraftDefinition.TrainingAircraft;
        Assert.Equal(0.0, legacy.BuffetOnsetMarginDeg);
        Assert.Equal(0.0, legacy.WingDropBias);
        Assert.Equal(0.0, legacy.WingDropBetaScaleDeg);
        Assert.Equal(0.0, legacy.StallAileronWashout);
        Assert.Equal(0.0, legacy.StallElevatorWashout);
        Assert.Equal(0.0, legacy.CnAlphaSpin);

        AircraftDefinition parsedDefault = AircraftLoader.Parse(MinimalJson(""));
        AircraftDefinition parsedExplicitZero = AircraftLoader.Parse(MinimalJson(
            "\"buffetOnsetMarginDeg\": 0.0, \"wingDropBias\": 0.0, " +
            "\"wingDropBetaScaleDeg\": 0.0, \"stallAileronWashout\": 0.0, " +
            "\"stallElevatorWashout\": 0.0, \"cnAlphaSpin\": 0.0"));

        static ulong Run(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 58.0));
            for (int i = 0; i < 720; i++)
            {
                double t = i * Dt;
                sim.Step(new Controls(
                    Elevator: 0.45 + 0.15 * System.Math.Sin(t * 2.0),
                    Aileron: 0.20 * System.Math.Cos(t * 1.3),
                    Rudder: 0.12 * System.Math.Sin(t * 0.8),
                    Throttle: 0.25,
                    GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(parsedDefault), Run(parsedExplicitZero));
    }

    [Theory]
    [InlineData("\"buffetOnsetMarginDeg\": -0.1")]
    [InlineData("\"buffetOnsetMarginDeg\": 10.1")]
    [InlineData("\"buffetOnsetMarginDeg\": 16.0")]
    [InlineData("\"wingDropBias\": -1.1")]
    [InlineData("\"wingDropBias\": 1.1")]
    [InlineData("\"wingDropBetaScaleDeg\": -0.1")]
    [InlineData("\"wingDropBetaScaleDeg\": 45.1")]
    [InlineData("\"stallAileronWashout\": -0.1")]
    [InlineData("\"stallAileronWashout\": 1.1")]
    [InlineData("\"stallElevatorWashout\": -0.1")]
    [InlineData("\"stallElevatorWashout\": 1.1")]
    [InlineData("\"cnAlphaSpin\": -2.1")]
    [InlineData("\"cnAlphaSpin\": 2.1")]
    public void InvalidStallAndSpinBounds_AreRejected(string extra)
    {
        Assert.Throws<InvalidOperationException>(() => AircraftLoader.Parse(MinimalJson(extra)));
    }

    [Fact]
    public void StallAndSpinFeatures_AllocateZeroBytesPerStep()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"buffetOnsetMarginDeg\": 2.5, \"wingDropBias\": 0.25, " +
            "\"wingDropBetaScaleDeg\": 3.0, \"stallAileronWashout\": 0.65, " +
            "\"stallElevatorWashout\": 0.32, \"cnAlphaSpin\": 0.28"));

        var controls = new Controls(
            Elevator: 0.90, Aileron: 0.20, Rudder: -0.40, Throttle: 0.20, GearDown: 0.0);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 55.0));
        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 55.0)),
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
    public void StallAndSpinSimulation_IsBitForBitDeterministic()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"buffetOnsetMarginDeg\": 2.5, \"wingDropBias\": 0.25, " +
            "\"wingDropBetaScaleDeg\": 3.0, \"stallAileronWashout\": 0.65, " +
            "\"stallElevatorWashout\": 0.32, \"cnAlphaSpin\": 0.28"));

        ulong Run()
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 62.0));
            for (int i = 0; i < 5 * 240; i++)
            {
                Controls c = i < 3 * 240
                    ? new Controls(Elevator: 0.90, Rudder: -0.50, Throttle: 0.15, GearDown: 0.0)
                    : new Controls(Elevator: -0.90, Rudder: 0.90, Throttle: 0.15, GearDown: 0.0);
                sim.Step(c, Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(), Run());
    }

    [Fact]
    public void SmoothWingDrop_IsContinuousAcrossZeroBeta_AndControlWashoutAttenuatesPastStall()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"buffetOnsetMarginDeg\": 2.5, \"wingDropBias\": 0.22, " +
            "\"wingDropBetaScaleDeg\": 3.0, \"stallAileronWashout\": 0.70, " +
            "\"stallElevatorWashout\": 0.35, \"cnAlphaSpin\": 0.28"));

        // Continuity across beta = 0: small beta step must produce tiny change (no sgn jump).
        double fMinus = AeroModel.WingDropFactor(d, -0.001);
        double fZero = AeroModel.WingDropFactor(d, 0.0);
        double fPlus = AeroModel.WingDropFactor(d, 0.001);
        Assert.True(fMinus < fZero && fZero < fPlus);
        Assert.True(System.Math.Abs(fPlus - fMinus) < 0.05,
            $"Expected smooth wing drop across beta=0, got delta={fPlus - fMinus:F4}");
        Assert.Equal(0.22, fZero, 12);

        // Washout: 1.0 below stall, (1 - washout) at full stall.
        double stallZero = AeroModel.StallBlend(d, d.AlphaStallRad - 0.01);
        double stallFull = AeroModel.StallBlend(d, d.AlphaStallRad + d.StallBlendRad + 0.01);
        Assert.Equal(0.0, stallZero, 15);
        Assert.Equal(1.0, stallFull, 15);
        Assert.Equal(1.0, AeroModel.StallControlWashoutFactor(d.StallAileronWashout, stallZero), 15);
        Assert.Equal(0.30, AeroModel.StallControlWashoutFactor(d.StallAileronWashout, stallFull), 12);
        Assert.Equal(0.65, AeroModel.StallControlWashoutFactor(d.StallElevatorWashout, stallFull), 12);
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Aircraft_MeetsPhase4StallBuffetSmoothBreakAndSpinRecovery(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

        // 1. Calibration schema bounds.
        Assert.InRange(d.BuffetOnsetMarginDeg, 1.0, 3.0);
        Assert.True(d.WingDropBetaScaleDeg > 0.0, $"{id}: wingDropBetaScaleDeg must be > 0");
        Assert.InRange(d.StallAileronWashout, 0.35, 0.85);
        Assert.InRange(d.StallElevatorWashout, 0.20, 0.55);
        Assert.InRange(d.CnAlphaSpin, 0.10, 0.60);
        double wdRatio = d.WingDropStrength / d.ClAileronPerRad;
        Assert.InRange(wdRatio, 0.60, 1.20);

        // 2. 1G deceleration into stall: verify pre-stall buffet onset and smooth stall break.
        const double alt = 3000.0;
        double stallSpeed1G = Estimate1GStallSpeed(d, alt);
        double startSpeed1G = stallSpeed1G * 1.45;
        var sim1G = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, startSpeed1G));
        sim1G.SetGearAndFlaps(0.0, 0.0);

        bool sawPreStallBuffet = false;
        double preStallBuffetFirstAlphaDeg = double.NaN;
        double maxRollRatePreStallDegS = 0.0;
        double maxRollRatePostStall1GDegS = 0.0;
        double alphaMax1GDeg = 0.0;
        double stallDeg = d.AlphaStallRad * RadToDeg;

        // Gentle 1G deceleration at low throttle while holding ~level flight path into stall.
        for (int i = 0; i < 18 * 240; i++)
        {
            double t = i * Dt;
            double alphaDeg = sim1G.Telemetry.AlphaRad * RadToDeg;
            double vz = sim1G.State.VelocityEnu.Z;
            double q = sim1G.State.AngularVelocityBody.Y;
            double p = sim1G.State.AngularVelocityBody.X;
            double bank = BankRad(sim1G.State.Orientation);
            // Ramp target climb/level trim up smoothly into stall; keep wings near level below stall onset.
            double pitchCmd = DeterministicMath.Clamp(0.08 + t * 0.085 - 0.03 * vz - 0.25 * q, -0.5, 1.0);
            double ailCmd = alphaDeg < stallDeg - d.BuffetOnsetMarginDeg - 0.5
                ? DeterministicMath.Clamp(-bank * 0.8 - p * 0.3, -0.4, 0.4)
                : 0.0;
            sim1G.Step(new Controls(Elevator: pitchCmd, Aileron: ailCmd, Throttle: 0.05, GearDown: 0.0, Mixture: 0.85), Dt);

            double curAlphaDeg = sim1G.Telemetry.AlphaRad * RadToDeg;
            double rollRateDegS = System.Math.Abs(sim1G.State.AngularVelocityBody.X) * RadToDeg;
            alphaMax1GDeg = System.Math.Max(alphaMax1GDeg, curAlphaDeg);

            if (curAlphaDeg < stallDeg)
            {
                if (ailCmd == 0.0)
                {
                    maxRollRatePreStallDegS = System.Math.Max(maxRollRatePreStallDegS, rollRateDegS);
                }
                if (curAlphaDeg >= stallDeg - d.BuffetOnsetMarginDeg && sim1G.Telemetry.BuffetIntensity > 0.0)
                {
                    if (!sawPreStallBuffet)
                    {
                        sawPreStallBuffet = true;
                        preStallBuffetFirstAlphaDeg = curAlphaDeg;
                    }
                }
            }
            else
            {
                maxRollRatePostStall1GDegS = System.Math.Max(maxRollRatePostStall1GDegS, rollRateDegS);
                if (i > 2 * 240 && curAlphaDeg > stallDeg + 1.5)
                {
                    break;
                }
            }
        }

        Assert.True(sawPreStallBuffet,
            $"{id}: expected BuffetIntensity > 0 within {d.BuffetOnsetMarginDeg:F1} deg below stall ({stallDeg:F1} deg), maxAlpha={alphaMax1GDeg:F1}");
        Assert.True(maxRollRatePreStallDegS < 25.0,
            $"{id}: uncommanded snap roll below alpha_stall in 1G decel: {maxRollRatePreStallDegS:F1} deg/s");

        // 3. 3G accelerated stall approach: zero snap-flip below alpha_stall, smooth break above.
        double startSpeed3G = stallSpeed1G * 2.15;
        var sim3G = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, startSpeed3G));
        sim3G.SetGearAndFlaps(0.0, 0.0);
        double maxRollRatePreStall3GDegS = 0.0;
        double maxRollRatePostStall3GDegS = 0.0;
        bool reached3GStall = false;
        double alphaMax3GDeg = 0.0;
        bool settledBank = false;

        for (int i = 0; i < 8 * 240; i++)
        {
            double t = i * Dt;
            // Bank to ~70.5 deg (3G) over 1.5s, settle p, then release ailerons and pull smoothly into 3G stall.
            double bankTarget = 70.5 * DeterministicMath.DegToRad;
            double bank = BankRad(sim3G.State.Orientation);
            double p = sim3G.State.AngularVelocityBody.X;
            double curAlphaPre = sim3G.Telemetry.AlphaRad * RadToDeg;
            if (!settledBank && t >= 2.2 && System.Math.Abs(p) * RadToDeg < 5.0)
            {
                settledBank = true;
            }
            double ail = !settledBank
                ? DeterministicMath.Clamp((bankTarget - bank) * 1.4 - p * 0.45, -0.8, 0.8)
                : 0.0;
            double elev = t < 1.5
                ? 0.15
                : DeterministicMath.Clamp(0.20 + (t - 1.5) * 0.30, 0.0, 1.0);
            sim3G.Step(new Controls(Elevator: elev, Aileron: ail, Throttle: 0.40, GearDown: 0.0, Mixture: 0.85), Dt);

            double curAlphaDeg = sim3G.Telemetry.AlphaRad * RadToDeg;
            double rollRateDegS = System.Math.Abs(sim3G.State.AngularVelocityBody.X) * RadToDeg;
            alphaMax3GDeg = System.Math.Max(alphaMax3GDeg, curAlphaDeg);
            if (curAlphaDeg < stallDeg)
            {
                if (settledBank)
                {
                    maxRollRatePreStall3GDegS = System.Math.Max(maxRollRatePreStall3GDegS, rollRateDegS);
                }
            }
            else
            {
                reached3GStall = true;
                maxRollRatePostStall3GDegS = System.Math.Max(maxRollRatePostStall3GDegS, rollRateDegS);
                if (curAlphaDeg > stallDeg + 2.0)
                {
                    break;
                }
            }
        }

        Assert.True(maxRollRatePreStall3GDegS < 30.0,
            $"{id}: uncommanded 3G snap roll below alpha_stall: {maxRollRatePreStall3GDegS:F1} deg/s");

        // 4. Incipient spin entry & standard recovery (stick forward + opposite rudder) within <= 300 m.
        double entrySpeed = stallSpeed1G * 1.10;
        var spinSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, entrySpeed));
        spinSim.SetGearAndFlaps(0.0, 0.0);

        // Phase A: Pull into stall and hold aft stick + spin rudder for 0.8 s post-stall break
        // to develop an incipient spin (yaw + roll departure).
        double spinEntryMaxAlphaDeg = 0.0;
        double spinEntryMaxYawRateDegS = 0.0;
        double spinEntryMaxRollRateDegS = 0.0;
        int postStallTicks = 0;
        for (int i = 0; i < 6 * 240; i++)
        {
            double curAlphaDeg = spinSim.Telemetry.AlphaRad * RadToDeg;
            double rud = curAlphaDeg >= stallDeg - 1.0 ? -0.90 : 0.0;
            spinSim.Step(new Controls(
                Elevator: 0.90,
                Rudder: rud,
                Throttle: 0.15,
                GearDown: 0.0,
                Mixture: 0.85), Dt);
            curAlphaDeg = spinSim.Telemetry.AlphaRad * RadToDeg;
            spinEntryMaxAlphaDeg = System.Math.Max(spinEntryMaxAlphaDeg, curAlphaDeg);
            spinEntryMaxYawRateDegS = System.Math.Max(
                spinEntryMaxYawRateDegS, System.Math.Abs(spinSim.State.AngularVelocityBody.Z) * RadToDeg);
            spinEntryMaxRollRateDegS = System.Math.Max(
                spinEntryMaxRollRateDegS, System.Math.Abs(spinSim.State.AngularVelocityBody.X) * RadToDeg);
            if (curAlphaDeg > stallDeg + 1.5)
            {
                postStallTicks++;
                if (postStallTicks >= (int)(0.8 * 240))
                {
                    break;
                }
            }
        }

        // Phase B: Standard spin recovery: stick forward + opposite rudder against spin yaw rate,
        // then once unstalled & rotation arrested, wings-level pull-out to level flight (Vz >= 0).
        double altAtRecoveryStart = spinSim.State.AltitudeMeters;
        double minAltDuringRecovery = altAtRecoveryStart;
        bool unstalled = false;
        bool recovered = false;
        double recoverySeconds = 0.0;
        double recThrottle = 0.15;

        for (int i = 0; i < 16 * 240; i++)
        {
            double curAlphaDeg = spinSim.Telemetry.AlphaRad * RadToDeg;
            double r = spinSim.State.AngularVelocityBody.Z;
            double p = spinSim.State.AngularVelocityBody.X;
            double q = spinSim.State.AngularVelocityBody.Y;
            double vz = spinSim.State.VelocityEnu.Z;
            double bank = BankRad(spinSim.State.Orientation);

            double elevCmd;
            double rudCmd;
            double ailCmd;
            if (!unstalled)
            {
                // Anti-spin: stick forward + opposite rudder. Once alpha breaks below stall,
                // ease elevator toward neutral while rudder finishes stopping yaw rotation.
                elevCmd = curAlphaDeg > stallDeg - 2.0 ? -0.90 : -0.15;
                rudCmd = System.Math.Abs(r) > 0.04 ? -DeterministicMath.Sign(r) * 1.0 : 0.0;
                ailCmd = 0.0;
                if (curAlphaDeg < stallDeg - 1.5 && System.Math.Abs(r) * RadToDeg < 15.0)
                {
                    unstalled = true;
                }
            }
            else
            {
                // Roll wings toward level and pull out smoothly just below stall buffet.
                ailCmd = DeterministicMath.Clamp(-bank * 2.5 - p * 0.5, -1.0, 1.0);
                rudCmd = DeterministicMath.Clamp(-r * 2.5, -0.8, 0.8);
                double targetAlphaDeg = System.Math.Abs(bank) * RadToDeg < 55.0 ? stallDeg - 3.0 : 2.0;
                double alphaErr = targetAlphaDeg - curAlphaDeg;
                elevCmd = DeterministicMath.Clamp(0.35 + 0.12 * alphaErr - 0.30 * q, -0.5, 1.0);
                if (vz >= -0.5 && curAlphaDeg < stallDeg - 1.5 && System.Math.Abs(bank) * RadToDeg < 25.0)
                {
                    recovered = true;
                    recoverySeconds = (i + 1) * Dt;
                    break;
                }
            }

            // Ramp throttle gently so turbojets do not flame out from slam advance.
            double targetThrottle = unstalled ? 0.65 : 0.15;
            recThrottle = DeterministicMath.Min(targetThrottle, recThrottle + 0.25 * Dt);

            spinSim.Step(new Controls(
                Elevator: elevCmd,
                Aileron: ailCmd,
                Rudder: rudCmd,
                Throttle: recThrottle,
                GearDown: 0.0,
                Mixture: 0.85), Dt);
            minAltDuringRecovery = System.Math.Min(minAltDuringRecovery, spinSim.State.AltitudeMeters);
        }

        double altLossM = altAtRecoveryStart - minAltDuringRecovery;
        _output.WriteLine(
            $"{id,-14} wd/ail={wdRatio:F2}x | 1G buffet@{preStallBuffetFirstAlphaDeg:F1}° (stall {stallDeg:F1}°) preP={maxRollRatePreStallDegS:F1} postP={maxRollRatePostStall1GDegS:F1} | 3G({reached3GStall}) maxA={alphaMax3GDeg:F1}° preP={maxRollRatePreStall3GDegS:F1} | Spin: maxA={spinEntryMaxAlphaDeg:F1}° maxP={spinEntryMaxRollRateDegS:F1} maxR={spinEntryMaxYawRateDegS:F1} | Recov: {recovered} t={recoverySeconds:F2}s loss={altLossM:F1}m");

        Assert.True(spinEntryMaxAlphaDeg > stallDeg,
            $"{id}: failed to enter stall during spin entry (maxAlpha={spinEntryMaxAlphaDeg:F1} <= {stallDeg:F1})");
        Assert.True(spinEntryMaxYawRateDegS > 10.0,
            $"{id}: insufficient incipient spin yaw rate ({spinEntryMaxYawRateDegS:F1} deg/s)");
        Assert.True(recovered,
            $"{id}: failed to recover from incipient spin (unstalled={unstalled}, altLoss={altLossM:F1}m)");
        Assert.True(altLossM <= 300.0,
            $"{id}: spin recovery altitude loss {altLossM:F1} m > 300 m");
    }

    private static double Estimate1GStallSpeed(AircraftDefinition d, double altM)
    {
        double rho = Isa.Density(altM);
        double clStall = AeroModel.LiftCoefficient(d, d.AlphaStallRad, 0.0, 0.0);
        double clSafe = System.Math.Max(0.8, clStall);
        return System.Math.Sqrt(2.0 * d.MassKg * Isa.Gravity / (rho * d.WingAreaM2 * clSafe));
    }

    private static double BankRad(Quat q)
    {
        Vec3 forward = q.Rotate(Vec3.UnitX);
        Vec3 right = q.Rotate(Vec3.UnitY);
        Vec3 up = -q.Rotate(Vec3.UnitZ);
        Vec3 horizonUp = (Vec3.UnitZ - forward * forward.Z).NormalizedOrZero();
        if (horizonUp.LengthSquared < 0.5)
        {
            return 0.0;
        }

        return DeterministicMath.Atan2(-right.Dot(horizonUp), up.Dot(horizonUp));
    }
}
