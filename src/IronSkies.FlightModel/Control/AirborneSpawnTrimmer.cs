using System;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Solved steady-state airborne spawn trim and attitude returned by
/// <see cref="AirborneSpawnTrimmer.SolveAndSettle"/>.
/// </summary>
public readonly record struct AirborneTrimResult(
    double Throttle,
    double TrimElevator,
    double TrimAileron,
    double TrimRudder,
    double PitchRad,
    double AlphaRad,
    double FlightPathAngleRad);

/// <summary>
/// Engine-free, deterministic equilibrium auto-trimmer for airborne starts across all
/// aircraft (piston, multi-engine, and turbojet). Uses only the public API of
/// <see cref="AircraftSimulator"/> so it stays decoupled from internal dynamics.
/// </summary>
public static class AirborneSpawnTrimmer
{
    public const double MinThrottle = 0.08;
    public const double MaxThrottle = 0.95;

    private const double MinSpeedMs = 15.0;
    private const double MaxFlightPathAngleRad = 0.35;
    private const double ProbeDt = 1.0 / 240.0;
    private const double SpoolDt = 0.1;
    private const double AlphaPerturbationRad = 0.002;
    private const double TrimPerturbation = 0.05;
    private const double RpmSettleTolerance = 0.25;

    private readonly record struct ProbeSample(
        double AccelAlong,
        double AccelNormal,
        double RollAccel,
        double PitchAccel,
        double YawAccel);

    /// <summary>
    /// Solves steady-state equilibrium angle of attack, throttle, and cockpit-fitted trim
    /// surfaces for rectilinear flight along (<paramref name="headingRad"/>,
    /// <paramref name="flightPathAngleRad"/>) at <paramref name="speedMs"/>, pre-settles
    /// the propulsion models (RPM, manifold pressure, supercharger stage, propwash), and
    /// restores initial position, zero angular rates, fuel, and mass.
    /// </summary>
    public static AirborneTrimResult SolveAndSettle(
        AircraftSimulator sim,
        double headingRad,
        double speedMs,
        double flightPathAngleRad,
        double gearDown,
        double flaps,
        double mixture = 0.85,
        double radiator = 0.5)
    {
        ArgumentNullException.ThrowIfNull(sim);

        AircraftDefinition d = sim.Definition;
        Vec3 anchorPos = sim.State.Position;
        double initialFuelKg = sim.State.FuelKg;
        double initialMassKg = sim.State.MassKg;
        double savedTurbulence = sim.TurbulenceIntensity;

        double clampedSpeed = DeterministicMath.Max(speedMs, MinSpeedMs);
        double clampedGamma = DeterministicMath.Clamp(
            flightPathAngleRad, -MaxFlightPathAngleRad, MaxFlightPathAngleRad);
        double clampedGear = DeterministicMath.Clamp(gearDown, 0.0, 1.0);
        double clampedFlaps = DeterministicMath.Clamp(flaps, 0.0, 1.0);
        double clampedMixture = DeterministicMath.Clamp(mixture, 0.0, 1.0);
        double clampedRadiator = DeterministicMath.Clamp(radiator, 0.0, 1.0);

        double sinHdg = DeterministicMath.Sin(headingRad);
        double cosHdg = DeterministicMath.Cos(headingRad);
        double sinGamma = DeterministicMath.Sin(clampedGamma);
        double cosGamma = DeterministicMath.Cos(clampedGamma);

        Vec3 velDir = new(cosGamma * sinHdg, cosGamma * cosHdg, sinGamma);
        Vec3 velEnu = velDir * clampedSpeed;
        Vec3 upNormalDir = new(-sinGamma * sinHdg, -sinGamma * cosHdg, cosGamma);
        Quat qHeading = Quat.FromHeading(headingRad);

        bool hasJet = false;
        double minJetFlameoutRate = 0.5;
        EngineDefinition[] engines = d.EngineUnits;
        for (int i = 0; i < engines.Length; i++)
        {
            if (engines[i].IsDirectThrust)
            {
                hasJet = true;
                if (engines[i].IsJet && engines[i].JetFlameoutThrottleRatePerSec > 0.0)
                {
                    minJetFlameoutRate = DeterministicMath.Min(
                        minJetFlameoutRate, engines[i].JetFlameoutThrottleRatePerSec);
                }
            }
        }

        sim.TurbulenceIntensity = 0.0;
        sim.SetGearAndFlaps(clampedGear, clampedFlaps);
        double effectiveGear = sim.GearPosition;

        double minAlpha = -0.14;
        double maxAlpha = DeterministicMath.Max(0.12, d.AlphaStallRad * 0.88);

        // Phase 1: Analytical initial guess for alpha, throttle, and elevator trim.
        AtmosphereSample atm = Isa.Sample(anchorPos.Z);
        double qbar = 0.5 * atm.DensityKgM3 * clampedSpeed * clampedSpeed;
        double mach = clampedSpeed / atm.SpeedOfSoundMs;
        double wingArea = DeterministicMath.Max(d.WingAreaM2, 1.0);
        double targetCl = (initialMassKg * Isa.Gravity * cosGamma) / DeterministicMath.Max(qbar * wingArea, 1.0);

        double alpha = SolveInitialAlpha(d, targetCl, clampedFlaps, mach, minAlpha, maxAlpha);
        double cd = AeroModel.DragCoefficient(
            d, alpha, 0.0, clampedFlaps, effectiveGear, clampedRadiator, mach: mach)
            + sim.Stores.AttachedDragArea / wingArea;
        double reqThrustN = qbar * wingArea * cd + initialMassKg * Isa.Gravity * sinGamma;
        double maxThrustN = EstimateFullThrottleThrustN(engines, atm, anchorPos.Z, clampedSpeed, mach);

        double throttle = EstimateInitialThrottle(engines, hasJet, reqThrustN, maxThrustN);
        double trimElevator = EstimateInitialElevatorTrim(
            d, alpha, clampedFlaps, effectiveGear, mach);
        double trimAileron = 0.0;
        double trimRudder = 0.0;

        try
        {
            // Phase 2: Initial engine spool at constant initial throttle (flameout-safe for jets).
            SpoolEngines(
                sim, anchorPos, velEnu, qHeading, clampedGamma, alpha,
                throttle, trimElevator, trimAileron, trimRudder,
                clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                initialFuelKg, initialMassKg,
                maxSteps: hasJet ? 300 : 180,
                minSteps: hasJet ? 25 : 15);

            // Phase 3: Coupled outer trim solve (longitudinal, lateral-directional, throttle).
            double prevThrottle = throttle;
            double prevAccelAlong = double.NaN;
            double analyticalThrottleSlope = EstimateThrottleAccelSlope(
                engines, hasJet, throttle, maxThrustN, initialMassKg);

            for (int outer = 0; outer < 7; outer++)
            {
                SolveLongitudinal(
                    sim, d, anchorPos, velEnu, velDir, upNormalDir, qHeading, clampedGamma,
                    ref alpha, ref trimElevator,
                    throttle, trimAileron, trimRudder,
                    clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                    initialFuelKg, initialMassKg,
                    minAlpha, maxAlpha,
                    maxIterations: 4);

                SolveLateralDirectional(
                    sim, d, anchorPos, velEnu, velDir, upNormalDir, qHeading, clampedGamma,
                    alpha, trimElevator, throttle,
                    ref trimAileron, ref trimRudder,
                    clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                    initialFuelKg, initialMassKg,
                    maxIterations: 3);

                ProbeSample check = Probe(
                    sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, clampedGamma,
                    alpha, throttle, trimElevator, trimAileron, trimRudder,
                    clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                    initialFuelKg, initialMassKg);

                bool longOk = DeterministicMath.Abs(check.AccelNormal) < 0.015
                    && (!d.Trim.Elevator || DeterministicMath.Abs(check.PitchAccel) < 0.001);
                bool latOk = (!d.Trim.Aileron || DeterministicMath.Abs(check.RollAccel) < 0.001)
                    && (!d.Trim.Rudder || DeterministicMath.Abs(check.YawAccel) < 0.001);
                bool speedOk = DeterministicMath.Abs(check.AccelAlong) < 0.015;

                if (longOk && latOk && speedOk)
                {
                    break;
                }

                // Compute throttle update via secant (falling back to analytical slope).
                double slope = analyticalThrottleSlope;
                if (double.IsFinite(prevAccelAlong)
                    && DeterministicMath.Abs(throttle - prevThrottle) > 1e-4)
                {
                    double secant = (check.AccelAlong - prevAccelAlong) / (throttle - prevThrottle);
                    if (double.IsFinite(secant) && secant > 0.25 && secant < 200.0)
                    {
                        slope = secant;
                    }
                }

                double deltaThrottle = DeterministicMath.Clamp(-check.AccelAlong / slope, -0.25, 0.25);
                double nextThrottle = DeterministicMath.Clamp(
                    throttle + deltaThrottle, MinThrottle, MaxThrottle);

                prevThrottle = throttle;
                prevAccelAlong = check.AccelAlong;

                if (DeterministicMath.Abs(nextThrottle - throttle) < 1e-4)
                {
                    // Throttle hit a clamp or already converged.
                    break;
                }

                if (hasJet && nextThrottle > throttle)
                {
                    RampJetThrottle(
                        sim, anchorPos, velEnu, qHeading, clampedGamma, alpha,
                        throttle, nextThrottle, minJetFlameoutRate,
                        trimElevator, trimAileron, trimRudder,
                        clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                        initialFuelKg, initialMassKg);
                }

                throttle = nextThrottle;
                SpoolEngines(
                    sim, anchorPos, velEnu, qHeading, clampedGamma, alpha,
                    throttle, trimElevator, trimAileron, trimRudder,
                    clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                    initialFuelKg, initialMassKg,
                    maxSteps: hasJet ? 180 : 120,
                    minSteps: hasJet ? 15 : 8);
            }

            // Phase 4: Final micro-polish at the settled engine RPM and propwash.
            SolveLongitudinal(
                sim, d, anchorPos, velEnu, velDir, upNormalDir, qHeading, clampedGamma,
                ref alpha, ref trimElevator,
                throttle, trimAileron, trimRudder,
                clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                initialFuelKg, initialMassKg,
                minAlpha, maxAlpha,
                maxIterations: 3);

            SolveLateralDirectional(
                sim, d, anchorPos, velEnu, velDir, upNormalDir, qHeading, clampedGamma,
                alpha, trimElevator, throttle,
                ref trimAileron, ref trimRudder,
                clampedGear, clampedFlaps, clampedMixture, clampedRadiator,
                initialFuelKg, initialMassKg,
                maxIterations: 3);

            // Strictly enforce TrimFit contract: unfitted axes remain exact 0.0.
            if (!d.Trim.Elevator) trimElevator = 0.0;
            if (!d.Trim.Aileron) trimAileron = 0.0;
            if (!d.Trim.Rudder) trimRudder = 0.0;

            double finalPitchRad = clampedGamma + alpha;
            Quat finalPose = PoseForAlpha(qHeading, clampedGamma, alpha);
            Controls finalControls = BuildControls(
                throttle, trimElevator, trimAileron, trimRudder,
                clampedGear, clampedFlaps, clampedMixture, clampedRadiator);

            // Run 3 anchored micro-steps so Telemetry, _lastThrust, and alpha-dot filter
            // match the exact equilibrium pose on frame 1.
            for (int i = 0; i < 3; i++)
            {
                AnchorForProbe(sim, anchorPos, velEnu, finalPose, initialFuelKg, initialMassKg);
                sim.Step(finalControls, ProbeDt);
            }

            // Restore exact spawn pose, zero angular rates, gear/flaps, and initial fuel/mass.
            sim.ReframePose(anchorPos, velEnu, finalPose);
            sim.State.AngularVelocityBody = Vec3.Zero;
            sim.State.FuelKg = initialFuelKg;
            sim.State.MassKg = initialMassKg;
            sim.SetGearAndFlaps(clampedGear, clampedFlaps);

            return new AirborneTrimResult(
                Throttle: throttle,
                TrimElevator: trimElevator,
                TrimAileron: trimAileron,
                TrimRudder: trimRudder,
                PitchRad: finalPitchRad,
                AlphaRad: alpha,
                FlightPathAngleRad: clampedGamma);
        }
        finally
        {
            sim.TurbulenceIntensity = savedTurbulence;
        }
    }

    private static Quat PoseForAlpha(Quat qHeading, double gammaRad, double alphaRad)
    {
        double pitchRad = gammaRad + alphaRad;
        return (qHeading * Quat.FromAxisAngle(Vec3.UnitY, pitchRad)).Normalized();
    }

    private static Controls BuildControls(
        double throttle,
        double trimElevator,
        double trimAileron,
        double trimRudder,
        double gearDown,
        double flaps,
        double mixture,
        double radiator) => new(
            Elevator: 0.0,
            Aileron: 0.0,
            Rudder: 0.0,
            Throttle: throttle,
            Flaps: flaps,
            GearDown: gearDown,
            Radiator: radiator,
            Brake: 0.0,
            TrimElevator: trimElevator,
            TrimAileron: trimAileron,
            TrimRudder: trimRudder,
            Mixture: mixture);

    /// <summary>
    /// Anchors position/velocity/orientation for a single probe step. When the orientation
    /// changes, intentionally leaves <c>_lastStepOrientation</c> different so
    /// <see cref="AircraftSimulator.Step"/> resets its internal alpha-dot filter and never
    /// injects a synthetic <c>CmAlphaDot</c> transient into the steady-state probe.
    /// </summary>
    private static void AnchorForProbe(
        AircraftSimulator sim,
        Vec3 anchorPos,
        Vec3 velEnu,
        Quat qPose,
        double initialFuelKg,
        double initialMassKg)
    {
        if (qPose.Equals(sim.State.Orientation))
        {
            sim.ReframePose(anchorPos, velEnu, qPose);
        }
        else
        {
            sim.ReframePose(anchorPos, velEnu, sim.State.Orientation);
            sim.State.Orientation = qPose;
        }

        sim.State.AngularVelocityBody = Vec3.Zero;
        sim.State.FuelKg = initialFuelKg;
        sim.State.MassKg = initialMassKg;
    }

    private static ProbeSample Probe(
        AircraftSimulator sim,
        Vec3 anchorPos,
        Vec3 velEnu,
        Vec3 velDir,
        Vec3 upNormalDir,
        Quat qHeading,
        double gammaRad,
        double alpha,
        double throttle,
        double trimElevator,
        double trimAileron,
        double trimRudder,
        double gearDown,
        double flaps,
        double mixture,
        double radiator,
        double initialFuelKg,
        double initialMassKg)
    {
        Quat qPose = PoseForAlpha(qHeading, gammaRad, alpha);
        AnchorForProbe(sim, anchorPos, velEnu, qPose, initialFuelKg, initialMassKg);

        Controls c = BuildControls(
            throttle, trimElevator, trimAileron, trimRudder,
            gearDown, flaps, mixture, radiator);
        sim.Step(c, ProbeDt);

        Vec3 deltaVel = sim.State.VelocityEnu - velEnu;
        double invDt = 1.0 / ProbeDt;
        Vec3 omega = sim.State.AngularVelocityBody;

        return new ProbeSample(
            AccelAlong: deltaVel.Dot(velDir) * invDt,
            AccelNormal: deltaVel.Dot(upNormalDir) * invDt,
            RollAccel: omega.X * invDt,
            PitchAccel: omega.Y * invDt,
            YawAccel: omega.Z * invDt);
    }

    private static void SolveLongitudinal(
        AircraftSimulator sim,
        AircraftDefinition d,
        Vec3 anchorPos,
        Vec3 velEnu,
        Vec3 velDir,
        Vec3 upNormalDir,
        Quat qHeading,
        double gammaRad,
        ref double alpha,
        ref double trimElevator,
        double throttle,
        double trimAileron,
        double trimRudder,
        double gearDown,
        double flaps,
        double mixture,
        double radiator,
        double initialFuelKg,
        double initialMassKg,
        double minAlpha,
        double maxAlpha,
        int maxIterations)
    {
        bool hasElevTrim = d.Trim.Elevator;
        if (!hasElevTrim)
        {
            trimElevator = 0.0;
        }

        for (int iter = 0; iter < maxIterations; iter++)
        {
            ProbeSample p0 = Probe(
                sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                alpha, throttle, trimElevator, trimAileron, trimRudder,
                gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

            if (DeterministicMath.Abs(p0.AccelNormal) < 0.005
                && (!hasElevTrim || DeterministicMath.Abs(p0.PitchAccel) < 0.0005))
            {
                break;
            }

            double dAlpha = alpha + AlphaPerturbationRad <= maxAlpha
                ? AlphaPerturbationRad
                : -AlphaPerturbationRad;
            ProbeSample pa = Probe(
                sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                alpha + dAlpha, throttle, trimElevator, trimAileron, trimRudder,
                gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

            double j11 = (pa.AccelNormal - p0.AccelNormal) / dAlpha;
            double j21 = (pa.PitchAccel - p0.PitchAccel) / dAlpha;

            if (!hasElevTrim)
            {
                if (DeterministicMath.Abs(j11) > 1e-4)
                {
                    double stepA = DeterministicMath.Clamp(-p0.AccelNormal / j11, -0.06, 0.06);
                    alpha = DeterministicMath.Clamp(alpha + stepA, minAlpha, maxAlpha);
                }
                continue;
            }

            double dTe = trimElevator + TrimPerturbation <= 1.0
                ? TrimPerturbation
                : -TrimPerturbation;
            ProbeSample pt = Probe(
                sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                alpha, throttle, trimElevator + dTe, trimAileron, trimRudder,
                gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

            double j12 = (pt.AccelNormal - p0.AccelNormal) / dTe;
            double j22 = (pt.PitchAccel - p0.PitchAccel) / dTe;

            double det = j11 * j22 - j12 * j21;
            double deltaAlpha;
            double deltaTe;
            if (DeterministicMath.Abs(det) > 1e-6)
            {
                deltaAlpha = (-p0.AccelNormal * j22 + p0.PitchAccel * j12) / det;
                deltaTe = (-j11 * p0.PitchAccel + j21 * p0.AccelNormal) / det;
            }
            else
            {
                deltaAlpha = DeterministicMath.Abs(j11) > 1e-4 ? -p0.AccelNormal / j11 : 0.0;
                deltaTe = DeterministicMath.Abs(j22) > 1e-4 ? -p0.PitchAccel / j22 : 0.0;
            }

            deltaAlpha = DeterministicMath.Clamp(deltaAlpha, -0.06, 0.06);
            deltaTe = DeterministicMath.Clamp(deltaTe, -0.5, 0.5);

            alpha = DeterministicMath.Clamp(alpha + deltaAlpha, minAlpha, maxAlpha);
            trimElevator = DeterministicMath.Clamp(trimElevator + deltaTe, -1.0, 1.0);
        }
    }

    private static void SolveLateralDirectional(
        AircraftSimulator sim,
        AircraftDefinition d,
        Vec3 anchorPos,
        Vec3 velEnu,
        Vec3 velDir,
        Vec3 upNormalDir,
        Quat qHeading,
        double gammaRad,
        double alpha,
        double trimElevator,
        double throttle,
        ref double trimAileron,
        ref double trimRudder,
        double gearDown,
        double flaps,
        double mixture,
        double radiator,
        double initialFuelKg,
        double initialMassKg,
        int maxIterations)
    {
        bool hasAil = d.Trim.Aileron;
        bool hasRud = d.Trim.Rudder;
        if (!hasAil) trimAileron = 0.0;
        if (!hasRud) trimRudder = 0.0;
        if (!hasAil && !hasRud)
        {
            return;
        }

        for (int iter = 0; iter < maxIterations; iter++)
        {
            ProbeSample p0 = Probe(
                sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                alpha, throttle, trimElevator, trimAileron, trimRudder,
                gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

            bool rollOk = !hasAil || DeterministicMath.Abs(p0.RollAccel) < 0.0005;
            bool yawOk = !hasRud || DeterministicMath.Abs(p0.YawAccel) < 0.0005;
            if (rollOk && yawOk)
            {
                break;
            }

            if (hasAil && hasRud)
            {
                double dTa = trimAileron + TrimPerturbation <= 1.0
                    ? TrimPerturbation
                    : -TrimPerturbation;
                ProbeSample pa = Probe(
                    sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                    alpha, throttle, trimElevator, trimAileron + dTa, trimRudder,
                    gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

                double dTr = trimRudder + TrimPerturbation <= 1.0
                    ? TrimPerturbation
                    : -TrimPerturbation;
                ProbeSample pr = Probe(
                    sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                    alpha, throttle, trimElevator, trimAileron, trimRudder + dTr,
                    gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

                double j11 = (pa.RollAccel - p0.RollAccel) / dTa;
                double j21 = (pa.YawAccel - p0.YawAccel) / dTa;
                double j12 = (pr.RollAccel - p0.RollAccel) / dTr;
                double j22 = (pr.YawAccel - p0.YawAccel) / dTr;

                double det = j11 * j22 - j12 * j21;
                double deltaTa;
                double deltaTr;
                if (DeterministicMath.Abs(det) > 1e-6)
                {
                    deltaTa = (-p0.RollAccel * j22 + p0.YawAccel * j12) / det;
                    deltaTr = (-j11 * p0.YawAccel + j21 * p0.RollAccel) / det;
                }
                else
                {
                    deltaTa = DeterministicMath.Abs(j11) > 1e-4 ? -p0.RollAccel / j11 : 0.0;
                    deltaTr = DeterministicMath.Abs(j22) > 1e-4 ? -p0.YawAccel / j22 : 0.0;
                }

                trimAileron = DeterministicMath.Clamp(
                    trimAileron + DeterministicMath.Clamp(deltaTa, -0.6, 0.6), -1.0, 1.0);
                trimRudder = DeterministicMath.Clamp(
                    trimRudder + DeterministicMath.Clamp(deltaTr, -0.6, 0.6), -1.0, 1.0);
            }
            else if (hasRud)
            {
                double dTr = trimRudder + TrimPerturbation <= 1.0
                    ? TrimPerturbation
                    : -TrimPerturbation;
                ProbeSample pr = Probe(
                    sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                    alpha, throttle, trimElevator, 0.0, trimRudder + dTr,
                    gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

                double j = (pr.YawAccel - p0.YawAccel) / dTr;
                if (DeterministicMath.Abs(j) > 1e-4)
                {
                    double deltaTr = DeterministicMath.Clamp(-p0.YawAccel / j, -0.6, 0.6);
                    trimRudder = DeterministicMath.Clamp(trimRudder + deltaTr, -1.0, 1.0);
                }
            }
            else
            {
                double dTa = trimAileron + TrimPerturbation <= 1.0
                    ? TrimPerturbation
                    : -TrimPerturbation;
                ProbeSample pa = Probe(
                    sim, anchorPos, velEnu, velDir, upNormalDir, qHeading, gammaRad,
                    alpha, throttle, trimElevator, trimAileron + dTa, 0.0,
                    gearDown, flaps, mixture, radiator, initialFuelKg, initialMassKg);

                double j = (pa.RollAccel - p0.RollAccel) / dTa;
                if (DeterministicMath.Abs(j) > 1e-4)
                {
                    double deltaTa = DeterministicMath.Clamp(-p0.RollAccel / j, -0.6, 0.6);
                    trimAileron = DeterministicMath.Clamp(trimAileron + deltaTa, -1.0, 1.0);
                }
            }
        }
    }

    private static void RampJetThrottle(
        AircraftSimulator sim,
        Vec3 anchorPos,
        Vec3 velEnu,
        Quat qHeading,
        double gammaRad,
        double alpha,
        double fromThrottle,
        double toThrottle,
        double minJetFlameoutRate,
        double trimElevator,
        double trimAileron,
        double trimRudder,
        double gearDown,
        double flaps,
        double mixture,
        double radiator,
        double initialFuelKg,
        double initialMassKg)
    {
        double safeRate = DeterministicMath.Max(0.02, minJetFlameoutRate * 0.4);
        double maxStep = safeRate * SpoolDt;
        Quat qPose = PoseForAlpha(qHeading, gammaRad, alpha);
        double current = fromThrottle;

        for (int step = 0; step < 300 && current < toThrottle; step++)
        {
            current = DeterministicMath.Min(toThrottle, current + maxStep);
            AnchorForProbe(sim, anchorPos, velEnu, qPose, initialFuelKg, initialMassKg);
            Controls c = BuildControls(
                current, trimElevator, trimAileron, trimRudder,
                gearDown, flaps, mixture, radiator);
            sim.Step(c, SpoolDt);
        }
    }

    private static void SpoolEngines(
        AircraftSimulator sim,
        Vec3 anchorPos,
        Vec3 velEnu,
        Quat qHeading,
        double gammaRad,
        double alpha,
        double throttle,
        double trimElevator,
        double trimAileron,
        double trimRudder,
        double gearDown,
        double flaps,
        double mixture,
        double radiator,
        double initialFuelKg,
        double initialMassKg,
        int maxSteps,
        int minSteps)
    {
        Quat qPose = PoseForAlpha(qHeading, gammaRad, alpha);
        Controls c = BuildControls(
            throttle, trimElevator, trimAileron, trimRudder,
            gearDown, flaps, mixture, radiator);
        int engineCount = sim.EngineCount;

        for (int step = 0; step < maxSteps; step++)
        {
            double prevRpm0 = sim.EngineRpmAt(0);
            double prevRpmLast = engineCount > 1 ? sim.EngineRpmAt(engineCount - 1) : prevRpm0;

            AnchorForProbe(sim, anchorPos, velEnu, qPose, initialFuelKg, initialMassKg);
            sim.Step(c, SpoolDt);

            if (step + 1 >= minSteps)
            {
                double delta0 = DeterministicMath.Abs(sim.EngineRpmAt(0) - prevRpm0);
                double deltaLast = engineCount > 1
                    ? DeterministicMath.Abs(sim.EngineRpmAt(engineCount - 1) - prevRpmLast)
                    : 0.0;
                if (DeterministicMath.Max(delta0, deltaLast) < RpmSettleTolerance)
                {
                    break;
                }
            }
        }
    }

    private static double SolveInitialAlpha(
        AircraftDefinition d,
        double targetCl,
        double flaps,
        double mach,
        double minAlpha,
        double maxAlpha)
    {
        double lo = minAlpha;
        double hi = maxAlpha;
        for (int i = 0; i < 16; i++)
        {
            double mid = 0.5 * (lo + hi);
            double cl = AeroModel.LiftCoefficient(d, mid, 0.0, flaps, mach: mach);
            if (cl < targetCl)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        return 0.5 * (lo + hi);
    }

    private static double EstimateFullThrottleThrustN(
        EngineDefinition[] engines,
        in AtmosphereSample atm,
        double altitudeM,
        double speedMs,
        double mach)
    {
        double total = 0.0;
        double effectiveSpeed = DeterministicMath.Clamp(speedMs, 10.0, 450.0);

        for (int i = 0; i < engines.Length; i++)
        {
            EngineDefinition eng = engines[i];
            if (eng.IsJet)
            {
                double exponent = eng.JetThrustAltitudeExponent
                    + eng.JetThrustAltitudeCurvature * (1.0 - atm.DensityRatio);
                double altFactor = exponent == 1.0
                    ? atm.DensityRatio
                    : DeterministicMath.Pow(atm.DensityRatio, exponent);
                double machFactor = DeterministicMath.Max(0.0, 1.0 - eng.JetRamThrustSlope * mach);
                total += eng.MaxStaticThrustN * altFactor * machFactor;
            }
            else if (eng.IsRocket)
            {
                double pressureRatio = DeterministicMath.Clamp(atm.PressurePa / 101325.0, 0.0, 1.0);
                double vacGain = 1.0 + eng.RocketVacuumThrustGain * (1.0 - pressureRatio);
                total += eng.MaxStaticThrustN * vacGain;
            }
            else
            {
                double powerW = eng.Gearbox is { } gearbox
                    ? gearbox.PowerWattsAt(altitudeM, atm.DensityRatio)
                    : eng.EnginePower is { } table
                        ? table.PowerWattsAt(altitudeM)
                        : eng.MaxStaticThrustN * 150.0 / DeterministicMath.Max(eng.PropellerEfficiency, 0.1);
                double thrust = DeterministicMath.Clamp(
                    powerW * eng.PropellerEfficiency / effectiveSpeed,
                    0.0,
                    eng.MaxStaticThrustN);
                total += thrust;
            }
        }

        return total;
    }

    private static double EstimateInitialThrottle(
        EngineDefinition[] engines,
        bool hasJet,
        double reqThrustN,
        double maxThrustN)
    {
        if (maxThrustN <= 1.0)
        {
            return 0.50;
        }

        if (hasJet)
        {
            double thrustFrac = DeterministicMath.Clamp(reqThrustN / maxThrustN, 0.0, 1.0);
            double rpmFrac = DeterministicMath.Sqrt(thrustFrac);
            EngineDefinition jet = engines[0];
            double rpmSpan = DeterministicMath.Max(jet.MaxRpm - jet.IdleRpm, 1.0);
            double est = (rpmFrac * jet.MaxRpm - jet.IdleRpm) / rpmSpan;
            return DeterministicMath.Clamp(est, MinThrottle, MaxThrottle);
        }

        return DeterministicMath.Clamp(reqThrustN / maxThrustN, MinThrottle, MaxThrottle);
    }

    private static double EstimateThrottleAccelSlope(
        EngineDefinition[] engines,
        bool hasJet,
        double throttle,
        double maxThrustN,
        double massKg)
    {
        double safeMass = DeterministicMath.Max(massKg, 100.0);
        if (hasJet && engines.Length > 0)
        {
            EngineDefinition jet = engines[0];
            double maxRpm = DeterministicMath.Max(jet.MaxRpm, 1.0);
            double rpm = jet.IdleRpm + (jet.MaxRpm - jet.IdleRpm) * throttle;
            double drpmDthr = (jet.MaxRpm - jet.IdleRpm) / maxRpm;
            double dThrustDthr = 2.0 * (rpm / maxRpm) * drpmDthr * maxThrustN;
            return DeterministicMath.Max(dThrustDthr / safeMass, 0.5);
        }

        return DeterministicMath.Max(maxThrustN / safeMass, 0.5);
    }

    private static double EstimateInitialElevatorTrim(
        AircraftDefinition d,
        double alpha,
        double flaps,
        double gear,
        double mach)
    {
        if (!d.Trim.Elevator)
        {
            return 0.0;
        }

        double denom = d.CmElevatorPerRad * d.TrimElevatorAuthority;
        if (DeterministicMath.Abs(denom) < 1e-6)
        {
            return 0.0;
        }

        double cm0 = AeroModel.PitchMomentCoefficient(
            d, alpha, d.FixedElevatorTabBias, 0.0, mach, 0.0, flaps, gear);
        return DeterministicMath.Clamp(-cm0 / denom, -1.0, 1.0);
    }
}
