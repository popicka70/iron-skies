using IronSkies.FlightModel;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Deterministic, human-sense-respecting energy-aware lift-vector BFM teacher for generating
/// behavioral-cloning warm-start datasets (<c>ISBC</c> v1). Strictly lives in
/// <c>tools/ai_training/env/</c>, reads only the slot's <see cref="PerceivedContact"/>,
/// and acts solely via <see cref="Controls"/>.
/// </summary>
internal sealed class LeadPursuitTeacher
{
    private readonly RewardProfile _style;
    private double _extendSeconds;

    public LeadPursuitTeacher(RewardProfile style = RewardProfile.Balanced)
    {
        _style = style;
    }

    public Controls Compute(
        AircraftSimulator selfSim,
        in PerceivedContact contact,
        double dt)
    {
        AircraftState self = selfSim.State;
        FlightTelemetry tm = selfSim.Telemetry;
        double speed = tm.SpeedMs;
        double alt = self.Position.Z;
        double limitPosG = selfSim.Definition.LimitLoadPositiveG > 0.0
            ? selfSim.Definition.LimitLoadPositiveG
            : 7.5;

        double minSpar = DeterministicMath.Min(
            selfSim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL),
            selfSim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerR));
        double baseGCap = DeterministicMath.Min(5.8, limitPosG * (0.40 + 0.36 * minSpar));
        if (_style == RewardProfile.SurvivalFirst)
        {
            baseGCap *= 0.85;
        }

        double energyScale = DeterministicMath.Clamp((speed - 68.0) / 42.0, 0.0, 1.0);
        double gCap = 1.15 + (baseGCap - 1.15) * energyScale;
        double qScale = speed > 120.0
            ? DeterministicMath.Clamp((120.0 / speed) * (120.0 / speed), 0.14, 1.0)
            : 1.0;

        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        // Rolling-terrain 4-point lookahead computed up front so pursuit avoids low-AGL split-S dives.
        double g0 = selfSim.GroundHeightAt(self.Position.X, self.Position.Y);
        double g25 = selfSim.GroundHeightAt(self.Position.X + self.VelocityEnu.X * 2.5, self.Position.Y + self.VelocityEnu.Y * 2.5);
        double g50 = selfSim.GroundHeightAt(self.Position.X + self.VelocityEnu.X * 5.0, self.Position.Y + self.VelocityEnu.Y * 5.0);
        double g75 = selfSim.GroundHeightAt(self.Position.X + self.VelocityEnu.X * 7.5, self.Position.Y + self.VelocityEnu.Y * 7.5);
        double groundAhead = DeterministicMath.Max(
            DeterministicMath.Max(g0, g25),
            DeterministicMath.Max(g50, g75));
        double agl = alt - g0;
        double predictedAgl = (alt + self.VelocityEnu.Z * 6.5) - groundAhead;

        double elevator;
        double aileron;
        double rudder;
        double throttle = 1.0;
        bool fire = false;

        if (speed < 72.0)
        {
            aileron = DeterministicMath.Clamp(-bank * 1.8 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
            elevator = DeterministicMath.Clamp((-0.14 - pitch) * 1.8 - self.AngularVelocityBody.Y * 0.50, -0.65, 0.20);
            rudder = DeterministicMath.Clamp(-tm.BetaRad * 1.1 - self.AngularVelocityBody.Z * 0.4, -0.5, 0.5);
        }
        else if (!contact.Known)
        {
            double desiredBank = _style == RewardProfile.BoomAndZoom ? 0.38 : 0.58;
            aileron = DeterministicMath.Clamp((desiredBank - bank) * 1.8 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
            elevator = DeterministicMath.Clamp((0.02 - pitch) * 2.0 * qScale - self.AngularVelocityBody.Y * 0.55, -0.65, 0.65 * qScale);
            rudder = DeterministicMath.Clamp(-tm.BetaRad * 1.1 - self.AngularVelocityBody.Z * 0.4, -0.5, 0.5);
            throttle = 0.95;
        }
        else
        {
            Vec3 relPos = contact.RelativePosition;
            double range = relPos.Length;
            Vec3 relDir = range > 1e-6 ? relPos / range : forward;

            // Ballistic lead + reaction-lag anticipation + gravity drop compensation.
            double leadTime = DeterministicMath.Clamp(range / 800.0, 0.0, 0.85) + 0.22;
            Vec3 leadPos = relPos + contact.RelativeVelocity * leadTime
                + new Vec3(0.0, 0.0, 0.5 * 9.81 * leadTime * leadTime);
            double leadDist = leadPos.Length;
            Vec3 aimDir = leadDist > 1e-6 ? leadPos / leadDist : relDir;
            Vec3 aimBody = self.Orientation.InverseRotate(aimDir);
            Vec3 rawBody = self.Orientation.InverseRotate(relDir);

            double leadAngle = AngleBetween(forward, aimDir);
            double extendThresh = _style == RewardProfile.BoomAndZoom ? 200.0 : 125.0;
            bool threatenedBehind = rawBody.X < -0.55 && range < (_style == RewardProfile.SurvivalFirst ? 620.0 : 420.0);

            if (_extendSeconds > 0.0)
            {
                _extendSeconds -= dt;
                double climbPitch = _style == RewardProfile.BoomAndZoom ? 0.14 : 0.03;
                aileron = DeterministicMath.Clamp((0.0 - bank) * 2.0 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
                elevator = DeterministicMath.Clamp((climbPitch - pitch) * 2.2 * qScale - self.AngularVelocityBody.Y * 0.55, -0.75, 0.75 * qScale);
                rudder = DeterministicMath.Clamp(-tm.BetaRad * 1.1 - self.AngularVelocityBody.Z * 0.4, -0.5, 0.5);
            }
            else if (range < extendThresh && rawBody.X < 0.0 && leadAngle > 0.55)
            {
                _extendSeconds = _style == RewardProfile.BoomAndZoom ? 4.0 : 1.8;
                aileron = DeterministicMath.Clamp((0.0 - bank) * 2.0 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
                elevator = DeterministicMath.Clamp((0.05 - pitch) * 2.2 * qScale - self.AngularVelocityBody.Y * 0.55, -0.75, 0.75 * qScale);
                rudder = DeterministicMath.Clamp(-tm.BetaRad * 1.1 - self.AngularVelocityBody.Z * 0.4, -0.5, 0.5);
            }
            else if (threatenedBehind)
            {
                double breakBank = rawBody.Y >= 0.0 ? 1.30 : -1.30;
                double rollErr = breakBank - bank;
                aileron = DeterministicMath.Clamp(rollErr * 2.2 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
                double rollAlign = DeterministicMath.Max(0.15, DeterministicMath.Cos(DeterministicMath.Clamp(rollErr, -1.4, 1.4)));
                elevator = DeterministicMath.Clamp(0.62 * rollAlign * energyScale * qScale - self.AngularVelocityBody.Y * 0.45, -0.4, 0.85 * qScale);
                rudder = DeterministicMath.Clamp(-tm.BetaRad * 1.2 - self.AngularVelocityBody.Z * 0.45, -0.55, 0.55);
            }
            else
            {
                double liftRollErr;
                if (agl < 750.0 && (aimBody.Z > -0.15 || pitch < -0.12))
                {
                    double bankCap = agl < 500.0 ? 0.65 : 0.95;
                    double desiredBank = DeterministicMath.Clamp(aimBody.Y * 1.4, -bankCap, bankCap);
                    liftRollErr = desiredBank - bank;
                }
                else if (aimBody.X > 0.94)
                {
                    liftRollErr = DeterministicMath.Clamp(aimBody.Y * 1.3 - bank * 0.25, -0.55, 0.55);
                }
                else if (aimBody.Z > 0.05 && DeterministicMath.Abs(aimBody.Y) < 0.35 && aimBody.X > 0.35)
                {
                    liftRollErr = aimBody.Z > 0.24
                        ? (aimBody.Y >= 0.0 ? 1.40 : -1.40)
                        : DeterministicMath.Clamp(aimBody.Y * 1.5, -0.8, 0.8);
                }
                else
                {
                    liftRollErr = DeterministicMath.Atan2(aimBody.Y, -aimBody.Z);
                }

                aileron = DeterministicMath.Clamp(liftRollErr * 2.2 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
                double rollAlign = DeterministicMath.Max(0.20, DeterministicMath.Cos(DeterministicMath.Clamp(liftRollErr, -1.4, 1.4)));

                if (aimBody.X > 0.0)
                {
                    double pitchErr = DeterministicMath.Atan2(-aimBody.Z, DeterministicMath.Max(0.15, aimBody.X));
                    double rawPitchCmd = pitchErr * 3.4 * rollAlign;
                    if (rawPitchCmd > 0.0)
                    {
                        rawPitchCmd *= qScale;
                    }
                    elevator = DeterministicMath.Clamp(
                        rawPitchCmd - self.AngularVelocityBody.Y * 0.48,
                        -0.80,
                        0.90 * qScale);
                }
                else
                {
                    elevator = DeterministicMath.Clamp(
                        0.72 * rollAlign * energyScale * qScale - self.AngularVelocityBody.Y * 0.42,
                        -0.45,
                        0.88 * qScale);
                }

                double yawTrack = aimBody.X > 0.72 ? DeterministicMath.Clamp(aimBody.Y, -0.25, 0.25) * 2.5 : 0.0;
                rudder = DeterministicMath.Clamp(
                    -tm.BetaRad * 1.1 - self.AngularVelocityBody.Z * 0.42 + yawTrack,
                    -0.65,
                    0.65);

                throttle = (range < 140.0 && aimBody.X > 0.88) ? 0.65 : 1.0;

                double maxFireAngle = range < 220.0 ? 0.070 : 0.045;
                fire = contact.Visible
                    && selfSim.Weapons.TotalAmmo > 0
                    && range >= 50.0
                    && range <= 380.0
                    && leadAngle < maxFireAngle
                    && speed > 55.0;
            }
        }

        // Predictive continuous +/-G-limiter, universal alpha stall guard, and Vne/Mcrit speed governor.
        double alphaSafeElev = tm.AlphaRad > 0.15
            ? DeterministicMath.Clamp(0.14 - (tm.AlphaRad - 0.15) * 3.6, -0.45, 0.85)
            : 1.0;
        double negGCap = selfSim.Definition.LimitLoadNegativeG < 0.0
            ? selfSim.Definition.LimitLoadNegativeG * 0.62
            : -2.1;
        double minSafeElev = DeterministicMath.Clamp((negGCap - tm.LoadFactorG) * 0.25, -0.70 * qScale, 0.30);
        double maxSafeElev = DeterministicMath.Clamp((gCap - tm.LoadFactorG) * 0.24, -0.65, 0.85 * qScale);
        maxSafeElev = DeterministicMath.Min(maxSafeElev, alphaSafeElev);
        if (minSafeElev > maxSafeElev)
        {
            minSafeElev = maxSafeElev;
        }
        elevator = DeterministicMath.Clamp(elevator, minSafeElev, maxSafeElev);

        double easMs = tm.DynamicPressurePa > 0.0
            ? DeterministicMath.Sqrt(2.0 * tm.DynamicPressurePa / Isa.SeaLevelDensityKgM3)
            : speed;
        double vneMs = selfSim.Definition.VneIasMs > 0.0 ? selfSim.Definition.VneIasMs : 210.0;
        double critMach = selfSim.Definition.CriticalMachLimit > 0.0 ? selfSim.Definition.CriticalMachLimit : 0.80;
        double speedStress = DeterministicMath.Max(easMs / vneMs, tm.Mach / critMach);
        double uprightFactor = DeterministicMath.Clamp(up.Z, 0.0, 1.0);
        if (speedStress > 0.78)
        {
            double cut = DeterministicMath.Clamp((speedStress - 0.78) / 0.07, 0.0, 1.0);
            throttle = DeterministicMath.Min(throttle, 1.0 - cut);
            if (speedStress > 0.80 && (pitch < -0.02 || speedStress > 0.86))
            {
                aileron = DeterministicMath.Clamp(-bank * 2.6 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
                double diveGCap = DeterministicMath.Max(gCap, limitPosG * 0.84 * (0.45 + 0.55 * minSpar));
                double diveMaxElev = DeterministicMath.Clamp((diveGCap - tm.LoadFactorG) * 0.34, -0.35, 0.85 * qScale);
                diveMaxElev = DeterministicMath.Min(diveMaxElev, alphaSafeElev);
                double recoverCmd = (0.16 - pitch) * 2.8 * uprightFactor - self.AngularVelocityBody.Y * 0.45;
                elevator = DeterministicMath.Clamp(recoverCmd, DeterministicMath.Min(uprightFactor > 0.3 ? 0.08 : -0.1, diveMaxElev), diveMaxElev);
                fire = false;
            }
        }

        // Rolling-terrain AGL lookahead protection (zero-alloc ground queries).
        double pullMargin = 380.0
            + DeterministicMath.Max(0.0, -self.VelocityEnu.Z) * 7.2
            + DeterministicMath.Max(0.0, speed - 110.0) * 2.5;
        if (agl < 420.0 || predictedAgl < 400.0 || agl < pullMargin)
        {
            aileron = DeterministicMath.Clamp(-bank * 2.8 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
            if (DeterministicMath.Abs(bank) > 0.35)
            {
                rudder = DeterministicMath.Clamp(-bank * 1.1 - tm.BetaRad * 0.9 - self.AngularVelocityBody.Z * 0.45, -0.95, 0.95);
            }
            double uprightPull = DeterministicMath.Clamp((up.Z - 0.30) / 0.70, 0.0, 1.0);
            double emergGCap = DeterministicMath.Max(gCap, limitPosG * 0.88 * (0.45 + 0.55 * minSpar));
            double emergMaxElev = DeterministicMath.Clamp((emergGCap - tm.LoadFactorG) * 0.35, -0.35, 0.92 * qScale);
            emergMaxElev = DeterministicMath.Min(emergMaxElev, alphaSafeElev);
            double pullCmd = (0.36 - pitch) * 3.0 * uprightPull - self.AngularVelocityBody.Y * 0.45;
            double pullMin = uprightPull > 0.35 ? 0.08 : -0.15;
            elevator = DeterministicMath.Clamp(pullCmd, DeterministicMath.Min(pullMin, emergMaxElev), emergMaxElev);
            throttle = ((pitch < -0.12 && speed > 130.0) || speedStress > 0.82) ? 0.0 : 1.0;
            fire = false;
        }

        // Universal spin/stall break guard above 0.24 rad (~13.8 deg).
        if (tm.AlphaRad > 0.24)
        {
            elevator = DeterministicMath.Min(elevator, -0.20);
            rudder = DeterministicMath.Clamp(-self.AngularVelocityBody.Z * 1.4, -0.95, 0.95);
            aileron = DeterministicMath.Clamp(-self.AngularVelocityBody.X * 0.6, -0.5, 0.5);
            throttle = speedStress > 0.82 ? 0.0 : 1.0;
            fire = false;
        }

        return new Controls(
            Elevator: DeterministicMath.Clamp(elevator, -1.0, 1.0),
            Aileron: DeterministicMath.Clamp(aileron, -1.0, 1.0),
            Rudder: DeterministicMath.Clamp(rudder, -1.0, 1.0),
            Throttle: DeterministicMath.Clamp(throttle, 0.0, 1.0),
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Mixture: 0.9,
            Fire: fire).Clamped();
    }

    private static double AngleBetween(Vec3 a, Vec3 b)
    {
        Vec3 cross = Vec3.Cross(a, b);
        return DeterministicMath.Atan2(cross.Length, a.Dot(b));
    }
}
