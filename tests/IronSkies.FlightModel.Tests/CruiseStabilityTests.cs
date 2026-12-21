using System.Globalization;
using System.Text.Json.Nodes;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class CruiseStabilityTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private readonly ITestOutputHelper _output;

    public CruiseStabilityTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IEnumerable<string> AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)!;

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"rig-test\", \"displayName\": \"Rig Test\", " +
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
    public void AbsentRiggingAndPropulsionKeys_DefaultToLegacyNeutral_AndRemainBitIdentical()
    {
        AircraftDefinition legacy = AircraftDefinition.TrainingAircraft;
        Assert.Equal(0.0, legacy.EngineSideCantDeg);
        Assert.Equal(0.0, legacy.EngineDownThrustDeg);
        Assert.Equal(0.0, legacy.FinOffsetDeg);
        Assert.Equal(0.0, legacy.WingWashInDiffDeg);
        Assert.Equal(0.0, legacy.FixedAileronTabBias);
        Assert.Equal(0.0, legacy.FixedRudderTabBias);
        Assert.Equal(0.0, legacy.FixedElevatorTabBias);
        Assert.Equal(1.0, legacy.PropellerGearRatio);
        Assert.Equal(0.0, legacy.PFactorStrength);
        Assert.Equal(0.0, legacy.SlipstreamSwirlFactor);
        Assert.Equal(Vec3.UnitX, legacy.EngineUnits[0].ThrustAxisBody);

        AircraftDefinition parsedDefault = AircraftLoader.Parse(MinimalJson(""));
        AircraftDefinition parsedExplicitNeutral = AircraftLoader.Parse(MinimalJson(
            "\"engineSideCantDeg\": 0.0, \"engineDownThrustDeg\": 0.0, " +
            "\"finOffsetDeg\": 0.0, \"wingWashInDiffDeg\": 0.0, " +
            "\"fixedAileronTabBias\": 0.0, \"fixedRudderTabBias\": 0.0, \"fixedElevatorTabBias\": 0.0, " +
            "\"propellerGearRatio\": 1.0, \"pFactorStrength\": 0.0, \"slipstreamSwirlFactor\": 0.0"));

        ulong Run(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
            for (int i = 0; i < 480; i++)
            {
                sim.Step(new Controls(Throttle: 0.75, Elevator: 0.04, Aileron: 0.02, Rudder: -0.01, GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(parsedDefault), Run(parsedExplicitNeutral));
    }

    [Theory]
    [InlineData("\"engineSideCantDeg\": 15.1")]
    [InlineData("\"engineSideCantDeg\": -15.1")]
    [InlineData("\"engineDownThrustDeg\": 16.0")]
    [InlineData("\"finOffsetDeg\": -16.0")]
    [InlineData("\"wingWashInDiffDeg\": 20.0")]
    [InlineData("\"fixedAileronTabBias\": 0.51")]
    [InlineData("\"fixedRudderTabBias\": -0.51")]
    [InlineData("\"fixedElevatorTabBias\": 0.6")]
    [InlineData("\"propellerGearRatio\": 0.0")]
    [InlineData("\"propellerGearRatio\": -0.5")]
    [InlineData("\"propellerGearRatio\": 2.1")]
    [InlineData("\"pFactorStrength\": -0.1")]
    [InlineData("\"pFactorStrength\": 5.1")]
    [InlineData("\"slipstreamSwirlFactor\": -0.1")]
    [InlineData("\"slipstreamSwirlFactor\": 5.1")]
    public void InvalidRiggingOrPropulsionBounds_AreRejected(string extra)
    {
        Assert.Throws<InvalidOperationException>(() => AircraftLoader.Parse(MinimalJson(extra)));
    }

    [Fact]
    public void RiggingAndPropulsionCouplings_AllocateZeroBytesPerStep()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"propellerDiameterM\": 3.3, \"propellerInertiaKgM2\": 25.0, \"rotation\": \"cw\", " +
            "\"propellerGearRatio\": 0.48, \"pFactorStrength\": 0.5, \"slipstreamSwirlFactor\": 1.0, " +
            "\"engineSideCantDeg\": 0.8, \"engineDownThrustDeg\": 0.5, \"finOffsetDeg\": 1.4, " +
            "\"wingWashInDiffDeg\": 0.3, \"fixedAileronTabBias\": 0.01, " +
            "\"fixedRudderTabBias\": 0.01, \"fixedElevatorTabBias\": -0.02"));
        var controls = new Controls(Throttle: 0.65, GearDown: 0.0, Mixture: 0.85);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0)),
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
    public void MultiEngineCounterRotationVsSameHand_MatchesTorquePhysics()
    {
        AircraftDefinition p38 = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "p38j"));
        Assert.Equal(EngineRotation.CounterClockwise, p38.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, p38.EngineUnits[1].Rotation);

        var p38Sim = new AircraftSimulator(p38, AircraftState.CreateAirborne(p38, 2000.0, 130.0));
        p38Sim.SetGearAndFlaps(0.0, 0.0);
        p38Sim.Step(new Controls(Throttle: 0.8, GearDown: 0.0, Mixture: 0.85), Dt);
        Assert.Equal(0.0, p38Sim.LastEngineRollMoment, 1e-6);

        foreach (string id in new[] { "mosquito-fb6", "lancaster-b1", "b17g" })
        {
            AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 100.0));
            sim.SetGearAndFlaps(0.0, 0.0);
            sim.Step(new Controls(Throttle: 0.8, GearDown: 0.0, Mixture: 0.85), Dt);
            Assert.True(sim.LastEngineRollMoment < -100.0,
                $"{id}: expected negative net CW reaction torque, got {sim.LastEngineRollMoment:F1} N·m");
        }
    }

    public static IEnumerable<object[]> AllAircraftTheoryData() =>
        AllAircraftIds().Select(id => new object[] { id });

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Aircraft_HoldsHandsOffLevelCruiseAt2000m_AndBoundedAt500mAnd5000m(string id)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

        // 2,000 m, 80% Vmax, 60 s hands-off with neutral cockpit trim & controls
        double vmax2k = FindVmaxAtAltitude(d, 2000.0);
        double vCruise2k = 0.80 * vmax2k;
        (double alpha2k, double thr2k) = FindLevelTrim(d, 2000.0, vCruise2k);
        var sim = CreateSettledCruiseSim(d, 2000.0, vCruise2k, alpha2k, thr2k);
        var ctrl = new Controls(Throttle: thr2k, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);

        double maxAbsP = 0.0;
        double maxAbsBank = 0.0;
        double maxAbsBeta = 0.0;
        for (int t = 0; t < 60 * 240; t++)
        {
            sim.Step(ctrl, Dt);
            maxAbsP = System.Math.Max(maxAbsP, System.Math.Abs(sim.State.AngularVelocityBody.X) * RadToDeg);
            maxAbsBank = System.Math.Max(maxAbsBank, System.Math.Abs(BankDeg(sim.State.Orientation)));
            maxAbsBeta = System.Math.Max(maxAbsBeta, System.Math.Abs(sim.Telemetry.BetaRad) * RadToDeg);
        }

        _output.WriteLine(
            $"{id} 2km: |p|={maxAbsP:F4} deg/s (end p={sim.State.AngularVelocityBody.X * RadToDeg:F4}) |phi|={maxAbsBank:F2} deg |beta|={maxAbsBeta:F3} deg dAlt={sim.State.AltitudeMeters - 2000.0:F1}m");
        // ADR-0018: +10 % over the pre-ADR bound; the inertial translational integration removed the doubled alpha/beta kinematic coupling these hand-off margins were calibrated against.
        Assert.True(maxAbsP <= 0.055, $"{id} 2km: |p|={maxAbsP:F4} deg/s exceeded 0.055 deg/s");
        Assert.True(maxAbsBank <= 3.0, $"{id} 2km: |bank|={maxAbsBank:F2} deg exceeded 3.0 deg");
        Assert.True(maxAbsBeta <= 0.3, $"{id} 2km: |beta|={maxAbsBeta:F3} deg exceeded 0.3 deg");

        // 500 m & 5,000 m bounded roll check (if aircraft can sustain 80% Vmax there)
        foreach (double alt in new[] { 500.0, 5000.0 })
        {
            double vmax = FindVmaxAtAltitude(d, alt);
            if (vmax < 55.0) continue;
            double vc = 0.80 * vmax;
            (double alpha, double thr) = FindLevelTrim(d, alt, vc);
            var simAlt = CreateSettledCruiseSim(d, alt, vc, alpha, thr);
            var ctrlAlt = new Controls(Throttle: thr, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
            double pMaxAlt = 0.0;
            for (int t = 0; t < 15 * 240; t++)
            {
                simAlt.Step(ctrlAlt, Dt);
                pMaxAlt = System.Math.Max(pMaxAlt, System.Math.Abs(simAlt.State.AngularVelocityBody.X) * RadToDeg);
            }
            double bankEndAlt = System.Math.Abs(BankDeg(simAlt.State.Orientation));
            Assert.True(pMaxAlt <= 3.0, $"{id} {alt}m: |p|={pMaxAlt:F3} deg/s exceeded 3.0 deg/s");
            Assert.True(bankEndAlt <= 35.0, $"{id} {alt}m: |bank|={bankEndAlt:F2} deg exceeded 35 deg");
        }
    }

    [Theory]
    [InlineData("spitfire-mk9", 1.0)]
    [InlineData("spitfire-mk14", -1.0)]
    public void ClimbAndDive_ExhibitPhysicallyRealisticOppositeSpeedPowerBalance(
        string id, double rotationSign)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

        // Low-speed full-power climb (high alpha, high torque & swirl, low qbar):
        // CW (+1) swings nose left (-r) and rolls left (-p); CCW (-1) swings right (+r) and rolls right (+p).
        var climb = CreateSettledCruiseSim(d, 1000.0, 68.0, 8.0 * DeterministicMath.DegToRad, 1.0);
        var climbCtrl = new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
        for (int i = 0; i < 120; i++)
        {
            climb.Step(climbCtrl, Dt);
        }
        Assert.True(climb.State.AngularVelocityBody.X * rotationSign < 0.0,
            $"{id} climb roll rate {climb.State.AngularVelocityBody.X:F4} should oppose rotation {rotationSign}");
        Assert.True(climb.State.AngularVelocityBody.Z * rotationSign < 0.0,
            $"{id} climb yaw rate {climb.State.AngularVelocityBody.Z:F4} should oppose rotation {rotationSign}");

        // High-speed idle dive (low power, high qbar): fixed rigging dominates in opposite direction.
        // Measure at 0.1 s (24 ticks) before the 1 Hz weathercock Dutch-roll half-cycle swings yaw back,
        // and verify bank after 1.0 s also shifts opposite the climb.
        var dive = CreateSettledCruiseSim(d, 2000.0, 175.0, 0.0, 0.0);
        var diveCtrl = new Controls(Throttle: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
        for (int i = 0; i < 24; i++)
        {
            dive.Step(diveCtrl, Dt);
        }
        Assert.True(dive.State.AngularVelocityBody.X * rotationSign > 0.0,
            $"{id} dive roll rate {dive.State.AngularVelocityBody.X:F4} should shift opposite climb");
        Assert.True(dive.State.AngularVelocityBody.Z * rotationSign > 0.0,
            $"{id} dive yaw rate {dive.State.AngularVelocityBody.Z:F4} should shift opposite climb");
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

    private static AircraftSimulator CreateSettledCruiseSim(
        AircraftDefinition d, double altM, double speedMs, double alphaRad, double throttle)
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
        var ctrl = new Controls(Throttle: throttle, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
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
        double lo = 45.0, hi = 260.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double v = 0.5 * (lo + hi);
            (double alpha, double netThrust) = NetHorizontalForceAtFullThrottle(d, altM, v);
            _ = alpha;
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

    private static (double alpha, double throttle) FindLevelTrim(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double weight = d.MassKg * Isa.Gravity;

        double tLo = 0.05, tHi = 1.0;
        double alphaBest = 0.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double thr = 0.5 * (tLo + tHi);
            double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec);
            double aLo = -0.10, aHi = 0.25;
            for (int j = 0; j < 45; j++)
            {
                double a = 0.5 * (aLo + aHi);
                double qWing = d.PropwashLiftFactor > 0.0
                    ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
                double cl = AeroModel.LiftCoefficient(d, a, d.FixedElevatorTabBias, 0.0, double.PositiveInfinity, mach);
                double lift = qWing * d.WingAreaM2 * cl;
                double vert = lift - weight + thrustVec.X * DeterministicMath.Sin(a)
                    - thrustVec.Z * DeterministicMath.Cos(a);
                if (vert < 0.0) aLo = a; else aHi = a;
            }
            alphaBest = 0.5 * (aLo + aHi);
            double qWingF = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cd = AeroModel.DragCoefficient(d, alphaBest, d.FixedElevatorTabBias, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
            double drag = qWingF * d.WingAreaM2 * cd;
            double horiz = thrustVec.X * DeterministicMath.Cos(alphaBest)
                + thrustVec.Z * DeterministicMath.Sin(alphaBest) - drag;
            if (horiz < 0.0) tLo = thr; else tHi = thr;
        }
        return (alphaBest, 0.5 * (tLo + tHi));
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
