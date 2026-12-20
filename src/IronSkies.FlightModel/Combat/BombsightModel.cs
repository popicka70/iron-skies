using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Inputs for one zero-allocation ballistic bombsight evaluation (ADR-0030).</summary>
public readonly record struct BombsightInput(
    Vec3 PositionEnu,
    Vec3 VelocityEnu,
    Vec3 WindEnu,
    Quat Orientation,
    double TargetElevationM = 0.0,
    Vec3 TargetPositionEnu = default,
    bool HasTarget = false,
    double SightAngleFromNadirRad = 0.0,
    double DialedAltitudeM = 0.0,
    double DialedWindSpeedMs = 0.0,
    double DialedWindFromDeg = 0.0,
    double DialedTerminalVelocityMs = 0.0,
    bool UseDialedVectorInputs = false,
    double CourseOffsetRad = 0.0,
    double OpticalMountPitchRad = 0.0,
    double BayOpenFraction = 1.0,
    bool RequireBayOpen = false,
    BombsightKind SightKind = BombsightKind.NordenM9,
    double PulloutLoadG = 4.2);

/// <summary>Computed bombsight impact solution and optical dial outputs (internal angles in radians).</summary>
public readonly record struct BombsightSolution(
    Vec3 ImpactPointEnu,
    double TimeOfFallSeconds,
    double TrailMeters,
    double DriftAngleRad,
    double ReleaseDepressionRad,
    double DropAngleRad,
    double CurrentSightAngleRad,
    double GroundSpeedMs,
    double HorizontalRangeM,
    bool PulloutWarning,
    bool AutoReleaseReady,
    double PdiDeflectionNorm,
    double MilDepression,
    double StrichDepression,
    bool Valid,
    double HeadingErrorRad = 0.0);

/// <summary>
/// Engine-free, zero-allocation ballistic bombsight solver sharing exact ISA density,
/// drag parameters, and air-relative velocity with <see cref="StoreSystem.Step"/>.
/// Integrates with fixed-step RK2 midpoint (<c>dt = 0.05 s</c>, max <c>2,400</c> steps = <c>120 s</c>).
/// </summary>
public static class BombsightModel
{
    public const double FixedStepSeconds = 0.05;
    public const int MaxIntegrationSteps = 2_400;
    public const double TrueMradPerRad = 1000.0;
    public const double UsMilsPerRad = 6400.0 / DeterministicMath.TwoPi;
    public const double StrichPerRad = 6000.0 / DeterministicMath.TwoPi;

    private const double MinValidHeightM = 5.0;
    private const double AutoReleaseHeadingGateRad = 0.5 * DeterministicMath.DegToRad;
    private const double PdiFullScaleRad = 5.0 * DeterministicMath.DegToRad;
    private const double DiveSightThresholdRad = 5.0 * DeterministicMath.DegToRad;
    private const double PulloutWarningDiveThresholdRad = 10.0 * DeterministicMath.DegToRad;
    private const double PulloutWarningMarginM = 50.0;

    /// <summary>Solves the ballistic impact point and optical sight outputs with zero heap allocations.</summary>
    public static void Solve(
        in BombsightInput input,
        StoreDefinition store,
        out BombsightSolution sol,
        ICombatFrame? frame = null)
    {
        Vec3 forward = input.Orientation.Rotate(Vec3.UnitX);
        double headingRad = DeterministicMath.Atan2(forward.X, forward.Y);

        double massKg = store.MassKg;
        double dragFactor = massKg > 0.0 ? store.CdFreeFall * store.ReferenceAreaM2 / massKg : 0.0;
        Vec3 startPos = input.PositionEnu;
        Vec3 startVel = input.VelocityEnu;
        Vec3 wind = input.WindEnu;
        double heightM = startPos.Z - input.TargetElevationM;

        if (input.UseDialedVectorInputs)
        {
            if (input.DialedAltitudeM > 0.0)
            {
                heightM = input.DialedAltitudeM;
                startPos = new Vec3(startPos.X, startPos.Y, input.TargetElevationM + heightM);
            }

            double windFromRad = input.DialedWindFromDeg * DeterministicMath.DegToRad;
            Vec3 dialedWind = new(
                -input.DialedWindSpeedMs * DeterministicMath.Sin(windFromRad),
                -input.DialedWindSpeedMs * DeterministicMath.Cos(windFromRad),
                0.0);
            Vec3 actualAirVel = input.VelocityEnu - input.WindEnu;
            double tasHoriz = DeterministicMath.Sqrt(actualAirVel.X * actualAirVel.X + actualAirVel.Y * actualAirVel.Y);
            Vec3 dialedAirVel = new(
                tasHoriz * DeterministicMath.Sin(headingRad),
                tasHoriz * DeterministicMath.Cos(headingRad),
                input.VelocityEnu.Z);
            wind = dialedWind;
            startVel = dialedAirVel + dialedWind;

            if (input.DialedTerminalVelocityMs > 10.0)
            {
                double vt = input.DialedTerminalVelocityMs;
                dragFactor = (2.0 * Isa.Gravity) / (Isa.SeaLevelDensityKgM3 * vt * vt);
            }
        }

        if (frame is null && (heightM <= MinValidHeightM || !double.IsFinite(heightM) || massKg <= 0.0))
        {
            sol = default;
            return;
        }

        if (massKg <= 0.0)
        {
            sol = default;
            return;
        }

        Vec3 simPos = frame?.ToWorldPoint(startPos) ?? startPos;
        Vec3 simVel = frame?.ToWorldVector(startVel) ?? startVel;
        Vec3 simWind = frame?.ToWorldVector(wind) ?? wind;
        double tFall = 0.0;
        bool impacted = false;
        Vec3 impactWorld = simPos;

        for (int step = 0; step < MaxIntegrationSteps; step++)
        {
            Vec3 a1 = ComputeAcceleration(simPos, simVel, simWind, dragFactor, frame, out _);
            Vec3 pMid = simPos + simVel * (0.5 * FixedStepSeconds);
            Vec3 vMid = simVel + a1 * (0.5 * FixedStepSeconds);
            Vec3 aMid = ComputeAcceleration(pMid, vMid, simWind, dragFactor, frame, out _);
            Vec3 pNext = simPos + vMid * FixedStepSeconds;
            Vec3 vNext = simVel + aMid * FixedStepSeconds;

            if (frame is null)
            {
                if (pNext.Z <= input.TargetElevationM)
                {
                    double dz = simPos.Z - pNext.Z;
                    double frac = dz > 1e-12
                        ? DeterministicMath.Clamp((simPos.Z - input.TargetElevationM) / dz, 0.0, 1.0)
                        : 1.0;
                    tFall += frac * FixedStepSeconds;
                    impactWorld = simPos + (pNext - simPos) * frac;
                    impacted = true;
                    break;
                }
            }
            else if (frame.TryGroundContact(pNext, out Vec3 contact))
            {
                Vec3 up = contact.NormalizedOrZero();
                if (up.LengthSquared < 0.5)
                {
                    up = Vec3.UnitZ;
                }

                double h1 = (simPos - contact).Dot(up);
                double h2 = (pNext - contact).Dot(up);
                double dh = h1 - h2;
                double frac = dh > 1e-12 ? DeterministicMath.Clamp(h1 / dh, 0.0, 1.0) : 1.0;
                tFall += frac * FixedStepSeconds;
                impactWorld = simPos + (pNext - simPos) * frac;
                impacted = true;
                break;
            }

            simPos = pNext;
            simVel = vNext;
            tFall += FixedStepSeconds;
        }

        if (!impacted)
        {
            sol = new BombsightSolution
            {
                ImpactPointEnu = frame?.ToLocalPoint(simPos) ?? simPos,
                TimeOfFallSeconds = tFall,
                Valid = false,
            };
            return;
        }

        Vec3 impactEnu = frame?.ToLocalPoint(impactWorld) ?? impactWorld;
        double dx = impactEnu.X - startPos.X;
        double dy = impactEnu.Y - startPos.Y;
        double horizontalRangeM = DeterministicMath.Sqrt(dx * dx + dy * dy);
        double groundSpeedMs = DeterministicMath.Sqrt(startVel.X * startVel.X + startVel.Y * startVel.Y);
        double speed3d = startVel.Length;

        if (frame is not null)
        {
            heightM = DeterministicMath.Max(MinValidHeightM, startPos.Z - impactEnu.Z);
        }

        double vacX = startVel.X * tFall;
        double vacY = startVel.Y * tFall;
        double trailX = vacX - dx;
        double trailY = vacY - dy;
        double trailMeters = DeterministicMath.Sqrt(trailX * trailX + trailY * trailY);

        double trackRad = groundSpeedMs > 0.5
            ? DeterministicMath.Atan2(startVel.X, startVel.Y)
            : headingRad;
        double driftAngleRad = WrapAngle(headingRad - trackRad);

        double dropAngleRad = DeterministicMath.Atan2(horizontalRangeM, heightM);
        double diveAngleRad = speed3d > 0.5
            ? -DeterministicMath.Asin(DeterministicMath.Clamp(startVel.Z / speed3d, -1.0, 1.0))
            : 0.0;

        bool isDiveMode = input.SightKind is BombsightKind.Stuvi5B or BombsightKind.ReflectorDive
            || diveAngleRad > DiveSightThresholdRad;
        double releaseDepressionRad;
        if (isDiveMode)
        {
            Vec3 vAirBody = input.Orientation.InverseRotate(input.VelocityEnu - input.WindEnu);
            double aoaRad = DeterministicMath.Atan2(vAirBody.Z, vAirBody.X);
            double losBelowHorizon = DeterministicMath.Atan2(heightM, horizontalRangeM);
            releaseDepressionRad = losBelowHorizon - diveAngleRad + (aoaRad - input.OpticalMountPitchRad);
        }
        else
        {
            releaseDepressionRad = DeterministicMath.Atan2(heightM, horizontalRangeM);
        }

        double currentSightAngleRad = dropAngleRad;
        double headingErrorRad = input.CourseOffsetRad;
        bool autoReleaseReady = false;
        if (input.HasTarget)
        {
            double rE = input.TargetPositionEnu.X - startPos.X;
            double rN = input.TargetPositionEnu.Y - startPos.Y;
            double rG = DeterministicMath.Sqrt(rE * rE + rN * rN);
            currentSightAngleRad = DeterministicMath.Atan2(rG, heightM);
            double targetBearing = DeterministicMath.Atan2(rE, rN);
            double impactBearing = horizontalRangeM > 1e-3 ? DeterministicMath.Atan2(dx, dy) : headingRad;
            headingErrorRad = WrapAngle((targetBearing + input.CourseOffsetRad) - impactBearing);

            bool bayOk = !input.RequireBayOpen || input.BayOpenFraction >= BombBayState.ReleaseInterlockThreshold;
            double activeSightAngle = input.SightAngleFromNadirRad > 0.0
                ? input.SightAngleFromNadirRad
                : currentSightAngleRad;
            autoReleaseReady = bayOk
                && DeterministicMath.Abs(headingErrorRad) <= AutoReleaseHeadingGateRad
                && activeSightAngle <= dropAngleRad;
        }

        double pdiNorm = DeterministicMath.Clamp(headingErrorRad / PdiFullScaleRad, -1.0, 1.0);
        bool pulloutWarning = false;
        if (diveAngleRad > PulloutWarningDiveThresholdRad && speed3d > 1.0)
        {
            double clearanceM = ComputeDivePulloutClearanceM(speed3d, diveAngleRad, input.PulloutLoadG, 1.0);
            pulloutWarning = heightM <= clearanceM + PulloutWarningMarginM;
        }

        sol = new BombsightSolution(
            ImpactPointEnu: impactEnu,
            TimeOfFallSeconds: tFall,
            TrailMeters: trailMeters,
            DriftAngleRad: driftAngleRad,
            ReleaseDepressionRad: releaseDepressionRad,
            DropAngleRad: dropAngleRad,
            CurrentSightAngleRad: currentSightAngleRad,
            GroundSpeedMs: groundSpeedMs,
            HorizontalRangeM: horizontalRangeM,
            PulloutWarning: pulloutWarning,
            AutoReleaseReady: autoReleaseReady,
            PdiDeflectionNorm: pdiNorm,
            MilDepression: RadiansToUsMil(releaseDepressionRad),
            StrichDepression: RadiansToStrich(releaseDepressionRad),
            Valid: true,
            HeadingErrorRad: headingErrorRad);
    }

    /// <summary>Computes optical depression (rad) below fixed sight boresight for dive/glide aiming.</summary>
    public static double ComputeOpticalDepressionRad(
        double heightAglM,
        double tasMs,
        double diveAngleRad,
        double aoaRad,
        double mountPitchRad,
        double headwindMs,
        StoreDefinition store)
    {
        double cosDive = DeterministicMath.Cos(diveAngleRad);
        double sinDive = DeterministicMath.Sin(diveAngleRad);
        double groundHoriz = tasMs * cosDive - headwindMs;
        double pitchRad = -(diveAngleRad - aoaRad);
        Quat orient = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi)
            * Quat.FromAxisAngle(Vec3.UnitY, -pitchRad);
        var input = new BombsightInput(
            PositionEnu: new Vec3(0.0, 0.0, heightAglM),
            VelocityEnu: new Vec3(0.0, groundHoriz, -tasMs * sinDive),
            WindEnu: new Vec3(0.0, -headwindMs, 0.0),
            Orientation: orient,
            OpticalMountPitchRad: mountPitchRad,
            SightKind: BombsightKind.ReflectorDive);
        Solve(in input, store, out BombsightSolution sol);
        return sol.Valid ? sol.ReleaseDepressionRad : 0.0;
    }

    /// <summary>Circular pull-out altitude loss estimate (m) matching Spec 0061 research §3.3.</summary>
    public static double ComputeDivePulloutClearanceM(
        double speedMs, double diveAngleRad, double pulloutG, double reactionSeconds = 1.0)
    {
        double theta = DeterministicMath.Clamp(diveAngleRad, 0.0, DeterministicMath.HalfPi);
        double cosTheta = DeterministicMath.Cos(theta);
        double sinTheta = DeterministicMath.Sin(theta);
        double nEff = DeterministicMath.Max(0.5, pulloutG - 0.5 * (1.0 + cosTheta));
        double rArc = speedMs * speedMs / (Isa.Gravity * nEff);
        return speedMs * reactionSeconds * sinTheta + rArc * (1.0 - cosTheta);
    }

    public static double RadiansToMrad(double rad) => rad * TrueMradPerRad;
    public static double RadiansToUsMil(double rad) => rad * UsMilsPerRad;
    public static double RadiansToStrich(double rad) => rad * StrichPerRad;

    private static Vec3 ComputeAcceleration(
        Vec3 pos, Vec3 vel, Vec3 wind, double dragFactor, ICombatFrame? frame, out double altitude)
    {
        Vec3 gravity;
        if (frame is null)
        {
            altitude = pos.Z;
            gravity = new Vec3(0.0, 0.0, -Isa.Gravity);
        }
        else
        {
            gravity = frame.Acceleration(pos, vel, out altitude);
        }

        Vec3 vRel = vel - wind;
        double relSpeed = vRel.Length;
        if (relSpeed <= 0.1 || dragFactor <= 0.0)
        {
            return gravity;
        }

        AtmosphereSample atm = Isa.Sample(DeterministicMath.Max(altitude, 0.0));
        double dragCoeff = 0.5 * atm.DensityKgM3 * relSpeed * dragFactor;
        return gravity - vRel * dragCoeff;
    }

    private static double WrapAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }
}
