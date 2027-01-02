using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class DynamicStabilityTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private readonly ITestOutputHelper _output;

    public DynamicStabilityTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IEnumerable<string> AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)!;

    public static IEnumerable<object[]> AllAircraftTheoryData() =>
        AllAircraftIds().Select(id => new object[] { id });

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"dyn-test\", \"displayName\": \"Dyn Test\", " +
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
    public void AbsentDynamicDerivatives_DefaultToZero_AndRemainBitIdentical()
    {
        AircraftDefinition legacy = AircraftDefinition.TrainingAircraft;
        Assert.Equal(0.0, legacy.ClR);
        Assert.Equal(0.0, legacy.ClRPerCl);
        Assert.Equal(0.0, legacy.CnP);
        Assert.Equal(0.0, legacy.CnPPerCl);
        Assert.Equal(0.0, legacy.CyR);
        Assert.Equal(0.0, legacy.CyP);
        Assert.Equal(0.0, legacy.CyRudderPerRad);
        Assert.Equal(0.0, legacy.CmAlphaDot);

        AircraftDefinition parsedDefault = AircraftLoader.Parse(MinimalJson(""));
        AircraftDefinition parsedExplicitZero = AircraftLoader.Parse(MinimalJson(
            "\"clR\": 0.0, \"clRPerCl\": 0.0, \"cnP\": 0.0, \"cnPPerCl\": 0.0, " +
            "\"cyR\": 0.0, \"cyP\": 0.0, \"cyRudderPerRad\": 0.0, \"cmAlphaDot\": 0.0"));

        static ulong Run(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 125.0));
            for (int i = 0; i < 720; i++)
            {
                double t = i * Dt;
                sim.Step(new Controls(
                    Elevator: 0.08 * System.Math.Sin(t * 2.0),
                    Aileron: 0.05 * System.Math.Cos(t * 1.5),
                    Rudder: 0.03 * System.Math.Sin(t * 0.9),
                    Throttle: 0.75,
                    GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(parsedDefault), Run(parsedExplicitZero));
    }

    [Theory]
    [InlineData("\"clR\": 2.1")]
    [InlineData("\"clR\": -2.1")]
    [InlineData("\"clRPerCl\": 2.1")]
    [InlineData("\"clRPerCl\": -2.1")]
    [InlineData("\"cnP\": 2.1")]
    [InlineData("\"cnP\": -2.1")]
    [InlineData("\"cnPPerCl\": 2.1")]
    [InlineData("\"cnPPerCl\": -2.1")]
    [InlineData("\"cyR\": 5.1")]
    [InlineData("\"cyR\": -5.1")]
    [InlineData("\"cyP\": 5.1")]
    [InlineData("\"cyP\": -5.1")]
    [InlineData("\"cyRudderPerRad\": -0.1")]
    [InlineData("\"cyRudderPerRad\": 2.1")]
    [InlineData("\"cmAlphaDot\": 0.1")]
    [InlineData("\"cmAlphaDot\": -30.1")]
    public void InvalidDynamicDerivativeBounds_AreRejected(string extra)
    {
        Assert.Throws<InvalidOperationException>(() => AircraftLoader.Parse(MinimalJson(extra)));
    }

    [Fact]
    public void DynamicStabilityDerivatives_AllocateZeroBytesPerStep()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"clR\": 0.04, \"clRPerCl\": 0.24, \"cnP\": 0.015, \"cnPPerCl\": -0.075, " +
            "\"cyR\": 0.30, \"cyP\": -0.02, \"cyRudderPerRad\": 0.14, \"cmAlphaDot\": -4.5"));
        var controls = new Controls(
            Elevator: 0.05, Aileron: 0.03, Rudder: -0.02, Throttle: 0.75, GearDown: 0.0);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 125.0));
        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 125.0)),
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
    public void DynamicStabilitySimulation_IsBitForBitDeterministic()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"clR\": 0.04, \"clRPerCl\": 0.24, \"cnP\": 0.015, \"cnPPerCl\": -0.075, " +
            "\"cyR\": 0.30, \"cyP\": -0.02, \"cyRudderPerRad\": 0.14, \"cmAlphaDot\": -4.5"));

        ulong Run()
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 130.0, 0.2));
            for (int i = 0; i < 5 * 240; i++)
            {
                double t = i * Dt;
                sim.Step(new Controls(
                    Elevator: 0.12 * System.Math.Sin(t * 1.9),
                    Aileron: 0.08 * System.Math.Cos(t * 1.1),
                    Rudder: 0.04 * System.Math.Sin(t * 0.7),
                    Throttle: 0.85,
                    GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(), Run());
    }

    [Fact]
    public void AeroModel_SideAndPitchDerivatives_HaveExpectedSignsAndMagnitudes()
    {
        AircraftDefinition d = new()
        {
            Id = "sign-check",
            DisplayName = "Sign Check",
            CyBetaPerRad = 0.40,
            CyR = 0.32,
            CyP = -0.03,
            CyRudderPerRad = 0.15,
            CmAlphaDot = -5.0,
        };

        // Positive rudder yaws nose right (+Cn) -> pushes tail left (-Y) -> negative Cy.
        Assert.True(AeroModel.SideCoefficient(d, 0.0, 0.5, 0.0, 0.0) < 0.0);
        // Positive yaw rate sweeps tail left -> air pushes tail right (+Y) -> positive Cy.
        Assert.True(AeroModel.SideCoefficient(d, 0.0, 0.0, 0.1, 0.0) > 0.0);
        // Positive alphaDotHat adds nose-down damping moment (negative Cm delta).
        double cmBase = AeroModel.PitchMomentCoefficient(d, 0.05, 0.0, 0.0, 0.0);
        double cmDamped = AeroModel.PitchMomentCoefficient(d, 0.05, 0.0, 0.0, 0.0, 0.05);
        Assert.Equal(-0.25, cmDamped - cmBase, 1e-12);
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Aircraft_MeetsMilF8785CLevel1DynamicStability(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
        const double alt = 2000.0;
        double vmax = FindVmaxAtAltitude(d, alt);
        double v85 = 0.85 * vmax;
        (double alphaTrim, double thrTrim, double elevTrim) = FindLevelTrimWithPitch(d, alt, v85);

        (double zd6, double wn6, double zdwn6) = MeasureDutchRoll6Dof(d, alt, v85, alphaTrim, thrTrim, elevTrim);
        (double zdLin, _, double zdwnLin) = ComputeLinearDutchRoll(d, alt, v85, alphaTrim, elevTrim);
        (double zsp6, double wnsp6) = MeasureShortPeriod6Dof(d, alt, v85, alphaTrim, thrTrim, elevTrim);
        (double zspLin, _) = ComputeLinearShortPeriod(d, alt, v85, alphaTrim, elevTrim);

        _output.WriteLine(
            $"{id,-14} V85={v85:F1}m/s | DR 6DOF: z={zd6:F3} wn={wn6:F2} z*wn={zdwn6:F3} (lin z={zdLin:F3}, z*wn={zdwnLin:F3}) | SP 6DOF: z={zsp6:F3} wn={wnsp6:F2} (lin z={zspLin:F3})");

        Assert.True(zd6 >= 0.19, $"{id}: 6-DOF Dutch roll zeta_d={zd6:F3} < 0.19");
        Assert.True(zdwn6 >= 0.35, $"{id}: 6-DOF Dutch roll zeta_d*wn={zdwn6:F3} < 0.35 rad/s");
        Assert.True(zdLin >= 0.19, $"{id}: linear Dutch roll zeta_d={zdLin:F3} < 0.19");
        Assert.True(zdwnLin >= 0.35, $"{id}: linear Dutch roll zeta_d*wn={zdwnLin:F3} < 0.35 rad/s");

        Assert.InRange(zsp6, 0.35, 1.30);
        Assert.InRange(zspLin, 0.35, 1.30);
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Aircraft_MeetsHardTurnStabilityAndCoordinationBounds(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
        const double alt = 2000.0;
        double vmax = FindVmaxAtAltitude(d, alt);
        double v85 = 0.85 * vmax;
        (double alphaTrim, double thrTrim, double elevTrim) = FindLevelTrimWithPitch(d, alt, v85);

        AtmosphereSample atm = Isa.Sample(alt);
        double qbar = 0.5 * atm.DensityKgM3 * v85 * v85;
        double mach = v85 / atm.SpeedOfSoundMs;
        double clMaxSafe = AeroModel.LiftCoefficient(
            d, d.AlphaStallRad - 1.5 * DeterministicMath.DegToRad, elevTrim, 0.0, double.PositiveInfinity, mach);
        double nMaxSafe = qbar * d.WingAreaM2 * clMaxSafe / (d.MassKg * Isa.Gravity);

        bool isTransportOrBomber = id is "a20g" or "b17g" or "b24j" or "b25j" or "b26b"
            or "c47" or "halifax-b3" or "he111-h16" or "ju52-3m" or "lancaster-b1" or "po2" or "sm79"
            || d.Era == IronSkies.FlightModel.Combat.AircraftEra.Ww1;
        double g3 = isTransportOrBomber
            ? System.Math.Min(2.2, System.Math.Max(1.6, 0.62 * nMaxSafe))
            : 3.0;
        double g4 = isTransportOrBomber
            ? System.Math.Min(2.4, System.Math.Max(1.6, 0.65 * nMaxSafe))
            : (nMaxSafe >= 4.9 ? 4.0 : System.Math.Min(3.6, 0.78 * nMaxSafe));

        double stallDeg = d.AlphaStallRad * RadToDeg;

        TurnMetrics m3c = MeasureTurn(d, alt, v85, alphaTrim, thrTrim, elevTrim, g3, coordinated: true);
        TurnMetrics m4c = MeasureTurn(d, alt, v85, alphaTrim, thrTrim, elevTrim, g4, coordinated: true);
        TurnMetrics m3u = MeasureTurn(d, alt, v85, alphaTrim, thrTrim, elevTrim, g3, coordinated: false);

        _output.WriteLine(
            $"{id,-14} G=({g3:F1},{g4:F1}) | 3Gc: b={m3c.EntryBetaMaxDeg:F2} p={m3c.PostCapturePP2pDegS:F2} q={m3c.PostCaptureQP2pDegS:F2} | 4Gc: b={m4c.EntryBetaMaxDeg:F2} p={m4c.PostCapturePP2pDegS:F2} q={m4c.PostCaptureQP2pDegS:F2} | 3Gu: bPost={m3u.PostCaptureBetaMaxDeg:F2} p={m3u.PostCapturePP2pDegS:F2} q={m3u.PostCaptureQP2pDegS:F2}");

        AssertTurnClean(id, $"{g3:F1}G-coord", m3c, stallDeg, checkEntryBeta: true);
        AssertTurnClean(id, $"{g4:F1}G-coord", m4c, stallDeg, checkEntryBeta: true);
        AssertTurnClean(id, $"{g3:F1}G-uncoord", m3u, stallDeg, checkEntryBeta: false);
    }

    private static void AssertTurnClean(
        string id, string label, TurnMetrics m, double stallDeg, bool checkEntryBeta)
    {
        Assert.True(m.Captured, $"{id} {label}: failed to capture target bank");
        double betaCheck = checkEntryBeta ? m.EntryBetaMaxDeg : m.PostCaptureBetaMaxDeg;
        Assert.True(betaCheck <= 2.5, $"{id} {label}: |beta|={betaCheck:F2} deg > 2.5 deg");
        Assert.True(m.PostCapturePP2pDegS <= 1.5, $"{id} {label}: p_p2p={m.PostCapturePP2pDegS:F2} deg/s > 1.5 deg/s");
        // ADR-0018: +10 % over the pre-ADR bound; the inertial translational integration removed the doubled alpha/beta kinematic coupling these hand-off margins were calibrated against.
        Assert.True(m.PostCaptureQP2pDegS <= 0.55, $"{id} {label}: q_p2p={m.PostCaptureQP2pDegS:F2} deg/s > 0.55 deg/s");
        Assert.True(m.AlphaMaxDeg < stallDeg, $"{id} {label}: alpha_max={m.AlphaMaxDeg:F2} deg >= stall {stallDeg:F2} deg");
    }

    private readonly record struct TurnMetrics(
        bool Captured,
        double EntryBetaMaxDeg,
        double PostCaptureBetaMaxDeg,
        double PostCapturePP2pDegS,
        double PostCaptureQP2pDegS,
        double AlphaMaxDeg);

    private static (double zeta, double wn, double zetaWn) MeasureDutchRoll6Dof(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double thrTrim, double elevTrim)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaTrim, thrTrim, elevTrim);
        sim.State.AngularVelocityBody += new Vec3(0.0, 0.0, 0.20);
        var ctrl = new Controls(Throttle: thrTrim, Elevator: elevTrim, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);

        int steps = 8 * 240;
        double[] beta = new double[steps];
        for (int i = 0; i < steps; i++)
        {
            sim.Step(ctrl, Dt);
            beta[i] = sim.Telemetry.BetaRad;
        }

        return FitDampedMode(beta, Dt, minWn: 1.0, maxWn: 12.0);
    }

    private static (double zeta, double wn) MeasureShortPeriod6Dof(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double thrTrim, double elevTrim)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaTrim, thrTrim, elevTrim);
        sim.State.AngularVelocityBody += new Vec3(0.0, 0.20, 0.0);
        var ctrl = new Controls(Throttle: thrTrim, Elevator: elevTrim, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);

        int steps = 4 * 240;
        double[] qSeries = new double[steps];
        for (int i = 0; i < steps; i++)
        {
            sim.Step(ctrl, Dt);
            qSeries[i] = sim.State.AngularVelocityBody.Y;
        }

        (double zeta, double wn, _) = FitDampedMode(qSeries, Dt, minWn: 1.0, maxWn: 12.0);
        return (zeta, wn);
    }

    private static TurnMetrics MeasureTurn(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double thrTrim, double elevTrim,
        double targetG, bool coordinated)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaTrim, thrTrim, elevTrim);
        double targetBankRad = System.Math.Acos(1.0 / targetG);
        double throttle = System.Math.Max(thrTrim, 1.0);

        double maxAbsBeta = 0.0;
        double postCaptureMaxAbsBeta = 0.0;
        double maxAbsAlpha = 0.0;
        var pWindow = new List<double>();
        var qWindow = new List<double>();

        double gIntegral = 0.0;
        int totalSteps = 12 * 240;
        int captureTick = -1;
        int settleAfterCaptureTicks = 240;

        for (int i = 0; i < totalSteps; i++)
        {
            double bankRad = BankRad(sim.State.Orientation);
            double p = sim.State.AngularVelocityBody.X;
            double q = sim.State.AngularVelocityBody.Y;
            double r = sim.State.AngularVelocityBody.Z;
            double beta = sim.Telemetry.BetaRad;
            double v = System.Math.Max(sim.Telemetry.SpeedMs, 20.0);

            double aileron = DeterministicMath.Clamp((targetBankRad - bankRad) * 2.2 - p * 0.70, -1.0, 1.0);
            double levelG = DeterministicMath.Clamp(
                1.0 / DeterministicMath.Max(DeterministicMath.Cos(bankRad), 0.15), 1.0, targetG);
            double gErr = levelG - sim.Telemetry.LoadFactorG;
            gIntegral = DeterministicMath.Clamp(gIntegral + gErr * Dt, -0.5, 0.5);
            double qSteady = Isa.Gravity * DeterministicMath.Sin(bankRad) * DeterministicMath.Sin(bankRad)
                / (v * DeterministicMath.Max(DeterministicMath.Cos(bankRad), 0.15));
            double elevator = DeterministicMath.Clamp(
                elevTrim + gErr * 0.22 + gIntegral * 0.35 - (q - qSteady) * 0.45, -1.0, 1.0);

            double rudder = 0.0;
            if (coordinated)
            {
                double rCoord = Isa.Gravity * DeterministicMath.Sin(bankRad) / v;
                double ailYawComp = d.CnRudderPerRad > 1e-4
                    ? -(d.CnAileronPerRad / d.CnRudderPerRad) * aileron
                    : 0.0;
                rudder = DeterministicMath.Clamp(
                    ailYawComp + beta * 6.0 - (r - rCoord) * 0.80, -1.0, 1.0);
            }

            var ctrl = new Controls(
                Elevator: elevator,
                Aileron: aileron,
                Rudder: rudder,
                Throttle: throttle,
                GearDown: 0.0,
                Mixture: 0.85,
                Radiator: 0.5);

            sim.Step(ctrl, Dt);

            double betaDeg = System.Math.Abs(sim.Telemetry.BetaRad) * RadToDeg;
            if (betaDeg > maxAbsBeta) maxAbsBeta = betaDeg;
            double alphaDeg = System.Math.Abs(sim.Telemetry.AlphaRad) * RadToDeg;
            if (alphaDeg > maxAbsAlpha) maxAbsAlpha = alphaDeg;

            if (captureTick < 0 &&
                System.Math.Abs(bankRad - targetBankRad) < 1.5 * DeterministicMath.DegToRad &&
                System.Math.Abs(p) < 2.5 * DeterministicMath.DegToRad)
            {
                captureTick = i;
            }

            if (captureTick >= 0 && i >= captureTick + settleAfterCaptureTicks)
            {
                if (betaDeg > postCaptureMaxAbsBeta) postCaptureMaxAbsBeta = betaDeg;
                pWindow.Add(sim.State.AngularVelocityBody.X * RadToDeg);
                qWindow.Add(sim.State.AngularVelocityBody.Y * RadToDeg);
            }
        }

        if (captureTick < 0 || pWindow.Count < 120)
        {
            return new TurnMetrics(false, maxAbsBeta, postCaptureMaxAbsBeta, 999.0, 999.0, maxAbsAlpha);
        }

        return new TurnMetrics(
            true,
            maxAbsBeta,
            postCaptureMaxAbsBeta,
            DetrendedPeakToPeak(pWindow),
            DetrendedPeakToPeak(qWindow),
            maxAbsAlpha);
    }

    private static double DetrendedPeakToPeak(List<double> values)
    {
        int n = values.Count;
        double sumT = 0.0, sumY = 0.0, sumTT = 0.0, sumTY = 0.0;
        for (int i = 0; i < n; i++)
        {
            sumT += i;
            sumY += values[i];
            sumTT += (double)i * i;
            sumTY += i * values[i];
        }
        double denom = n * sumTT - sumT * sumT;
        double slope = denom > 1e-12 ? (n * sumTY - sumT * sumY) / denom : 0.0;
        double intercept = (sumY - slope * sumT) / n;

        double minR = double.MaxValue, maxR = double.MinValue;
        for (int i = 0; i < n; i++)
        {
            double resid = values[i] - (intercept + slope * i);
            if (resid < minR) minR = resid;
            if (resid > maxR) maxR = resid;
        }
        return maxR - minR;
    }

    private static (double zeta, double wn, double zetaWn) FitDampedMode(
        double[] series, double dt, double minWn, double maxWn)
    {
        int stride = 4;
        int maxIdx = System.Math.Min(series.Length, (int)(4.5 / dt));
        int m = maxIdx / stride;
        double[] ts = new double[m];
        double[] ys = new double[m];
        for (int i = 0; i < m; i++)
        {
            ts[i] = i * stride * dt;
            ys[i] = series[i * stride];
        }

        double bestErr = double.MaxValue;
        double bestZeta = 0.5, bestWn = 3.0;

        void SearchGrid(double zLo, double zHi, int nz, double wLo, double wHi, int nw)
        {
            for (int iz = 0; iz <= nz; iz++)
            {
                double z = zLo + (zHi - zLo) * iz / nz;
                double sqrtOneMinusZ2 = System.Math.Sqrt(System.Math.Max(1e-6, 1.0 - z * z));
                for (int iw = 0; iw <= nw; iw++)
                {
                    double wn = wLo + (wHi - wLo) * iw / nw;
                    double sigma = z * wn;
                    double wd = wn * sqrtOneMinusZ2;
                    double err = EvalFitError(ts, ys, sigma, wd);
                    if (err < bestErr)
                    {
                        bestErr = err;
                        bestZeta = z;
                        bestWn = wn;
                    }
                }
            }
        }

        SearchGrid(0.02, 0.96, 47, minWn, maxWn, 44);
        SearchGrid(
            System.Math.Max(0.01, bestZeta - 0.04), System.Math.Min(0.99, bestZeta + 0.04), 20,
            System.Math.Max(0.5, bestWn - 0.5), System.Math.Min(15.0, bestWn + 0.5), 20);
        SearchGrid(
            System.Math.Max(0.01, bestZeta - 0.008), System.Math.Min(0.995, bestZeta + 0.008), 16,
            System.Math.Max(0.5, bestWn - 0.1), System.Math.Min(15.0, bestWn + 0.1), 16);

        return (bestZeta, bestWn, bestZeta * bestWn);
    }

    private static double EvalFitError(double[] ts, double[] ys, double sigma, double wd)
    {
        double s11 = 0, s12 = 0, s13 = 0, s22 = 0, s23 = 0, s33 = ts.Length;
        double r1 = 0, r2 = 0, r3 = 0;
        for (int i = 0; i < ts.Length; i++)
        {
            double t = ts[i];
            double e = System.Math.Exp(-sigma * t);
            double c = e * System.Math.Cos(wd * t);
            double s = e * System.Math.Sin(wd * t);
            double y = ys[i];
            s11 += c * c;
            s12 += c * s;
            s13 += c;
            s22 += s * s;
            s23 += s;
            r1 += c * y;
            r2 += s * y;
            r3 += y;
        }

        double a11 = s11, a12 = s12, a13 = s13;
        double a22 = s22, a23 = s23, a33 = s33;
        double det = a11 * (a22 * a33 - a23 * a23)
                   - a12 * (a12 * a33 - a23 * a13)
                   + a13 * (a12 * a23 - a22 * a13);
        if (System.Math.Abs(det) < 1e-18) return double.MaxValue;

        double invDet = 1.0 / det;
        double b1 = (r1 * (a22 * a33 - a23 * a23) - a12 * (r2 * a33 - a23 * r3) + a13 * (r2 * a23 - a22 * r3)) * invDet;
        double b2 = (a11 * (r2 * a33 - a23 * r3) - r1 * (a12 * a33 - a23 * a13) + a13 * (a12 * r3 - r2 * a13)) * invDet;
        double b3 = (a11 * (a22 * r3 - r2 * a23) - a12 * (a12 * r3 - r2 * a13) + r1 * (a12 * a23 - a22 * a13)) * invDet;

        double sse = 0.0;
        for (int i = 0; i < ts.Length; i++)
        {
            double t = ts[i];
            double e = System.Math.Exp(-sigma * t);
            double pred = b1 * e * System.Math.Cos(wd * t) + b2 * e * System.Math.Sin(wd * t) + b3;
            double diff = ys[i] - pred;
            sse += diff * diff;
        }
        return sse;
    }

    private static (double zeta, double wn, double zetaWn) ComputeLinearDutchRoll(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double elevTrim)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double cl = AeroModel.LiftCoefficient(d, alphaTrim, elevTrim, 0.0, double.PositiveInfinity, mach);

        double m = d.MassKg;
        double S = d.WingAreaM2;
        double b = d.WingSpanM;
        double V = speedMs;

        double yb = -qbar * S * d.CyBetaPerRad / (m * V);
        double yr = qbar * S * d.CyR * b / (2.0 * m * V * V);
        double yp = qbar * S * d.CyP * b / (2.0 * m * V * V);

        double lb = qbar * S * b * d.ClBetaPerRad / d.IxxKgM2;
        double lp = qbar * S * b * b * d.ClP / (2.0 * V * d.IxxKgM2);
        double lr = qbar * S * b * b * (d.ClR + d.ClRPerCl * cl) / (2.0 * V * d.IxxKgM2);

        double nb = qbar * S * b * d.CnBetaPerRad / d.IzzKgM2;
        double np = qbar * S * b * b * (d.CnP + d.CnPPerCl * cl) / (2.0 * V * d.IzzKgM2);
        double nr = qbar * S * b * b * d.CnR / (2.0 * V * d.IzzKgM2);

        double[,] a =
        {
            { yb, yp, yr - 1.0, Isa.Gravity / V },
            { lb, lp, lr, 0.0 },
            { nb, np, nr, 0.0 },
            { 0.0, 1.0, 0.0, 0.0 }
        };

        return ExtractDutchRollFrom4x4(a);
    }

    private static (double zeta, double wn) ComputeLinearShortPeriod(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double elevTrim)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double eps = 0.002;
        double clA = (AeroModel.LiftCoefficient(d, alphaTrim + eps, elevTrim, 0.0, double.PositiveInfinity, mach)
                    - AeroModel.LiftCoefficient(d, alphaTrim - eps, elevTrim, 0.0, double.PositiveInfinity, mach)) / (2.0 * eps);
        double cmA = (AeroModel.PitchMomentCoefficient(d, alphaTrim + eps, elevTrim, 0.0, mach)
                    - AeroModel.PitchMomentCoefficient(d, alphaTrim - eps, elevTrim, 0.0, mach)) / (2.0 * eps);

        double za = -qbar * d.WingAreaM2 * clA / (d.MassKg * speedMs);
        double ma = qbar * d.WingAreaM2 * d.MeanChordM * cmA / d.IyyKgM2;
        double mq = qbar * d.WingAreaM2 * d.MeanChordM * d.MeanChordM * d.CmQ / (2.0 * speedMs * d.IyyKgM2);
        double madot = qbar * d.WingAreaM2 * d.MeanChordM * d.MeanChordM * d.CmAlphaDot / (2.0 * speedMs * d.IyyKgM2);

        double twoZetaWn = -(za + mq + madot);
        double wnSq = za * mq - ma;
        double wn = wnSq > 0.0 ? System.Math.Sqrt(wnSq) : 0.0;
        double zeta = wn > 1e-6 ? twoZetaWn / (2.0 * wn) : 1.0;
        return (zeta, wn);
    }

    private static (double zeta, double wn, double zetaWn) ExtractDutchRollFrom4x4(double[,] m)
    {
        double[,] a = (double[,])m.Clone();
        for (int iter = 0; iter < 200; iter++)
        {
            double[,] q = new double[4, 4];
            double[,] r = new double[4, 4];
            for (int j = 0; j < 4; j++)
            {
                double[] v = new double[4];
                for (int i = 0; i < 4; i++) v[i] = a[i, j];
                for (int i = 0; i < j; i++)
                {
                    double dot = 0.0;
                    for (int k = 0; k < 4; k++) dot += q[k, i] * v[k];
                    r[i, j] = dot;
                    for (int k = 0; k < 4; k++) v[k] -= dot * q[k, i];
                }
                double norm = 0.0;
                for (int k = 0; k < 4; k++) norm += v[k] * v[k];
                norm = System.Math.Sqrt(norm);
                r[j, j] = norm;
                if (norm > 1e-15)
                    for (int k = 0; k < 4; k++) q[k, j] = v[k] / norm;
            }
            double[,] next = new double[4, 4];
            for (int i = 0; i < 4; i++)
                for (int j = 0; j < 4; j++)
                    for (int k = 0; k < 4; k++)
                        next[i, j] += r[i, k] * q[k, j];
            a = next;
        }

        double bestIm = 0.0;
        double bestZeta = 0.0, bestWn = 0.0, bestSigma = 0.0;
        int idx = 0;
        while (idx < 3)
        {
            if (System.Math.Abs(a[idx + 1, idx]) > 1e-4)
            {
                double tr = a[idx, idx] + a[idx + 1, idx + 1];
                double det = a[idx, idx] * a[idx + 1, idx + 1] - a[idx, idx + 1] * a[idx + 1, idx];
                double disc = tr * tr - 4.0 * det;
                if (disc < 0.0)
                {
                    double im = 0.5 * System.Math.Sqrt(-disc);
                    if (im > bestIm)
                    {
                        bestIm = im;
                        double re = 0.5 * tr;
                        bestWn = System.Math.Sqrt(re * re + im * im);
                        bestSigma = -re;
                        bestZeta = bestWn > 1e-6 ? bestSigma / bestWn : 0.0;
                    }
                }
                idx += 2;
            }
            else
            {
                idx++;
            }
        }
        return (bestZeta, bestWn, bestSigma);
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

    private static AircraftSimulator CreateSettledSim(
        AircraftDefinition d, double altM, double speedMs, double alphaRad, double throttle, double elevTrim)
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
        sim.SetGearAndFlaps(0.0, 0.0);
        var ctrl = new Controls(Throttle: throttle, Elevator: elevTrim, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
        int settleSeconds = d.EngineUnits[0].IsJet ? 28 : 8;
        for (int i = 0; i < settleSeconds * 240; i++)
        {
            sim.Step(ctrl, Dt);
            sim.ReframePose(new Vec3(0.0, 0.0, altM), new Vec3(0.0, speedMs, 0.0), q);
            sim.State.AngularVelocityBody = Vec3.Zero;
            sim.State.FuelKg = d.FuelMassKg;
            sim.State.MassKg = d.MassKg;
        }
        return sim;
    }

    private static double FindVmaxAtAltitude(AircraftDefinition d, double altM)
    {
        double lo = 25.0, hi = 260.0;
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
            int engineSteps = (cfg.IsJet ? 28 : 8) * 240;
            for (int i = 0; i < engineSteps; i++)
            {
                eng.Step(throttle, 0.85, 0.5, atm, Dt, d.FuelMassKg);
            }
            double t = eng.ThrustN(speedMs, atm);
            total += t;
            vec += cfg.ThrustAxisBody * t;
        }
        thrustVec = vec;
        return total;
    }
}
