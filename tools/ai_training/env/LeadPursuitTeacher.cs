using IronSkies.FlightModel;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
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
        double baseGCap = DeterministicMath.Min(6.4, limitPosG * (0.42 + 0.42 * minSpar));
        if (_style == RewardProfile.SurvivalFirst)
        {
            baseGCap *= 0.85;
        }

        double energyScale = DeterministicMath.Clamp((speed - 68.0) / 42.0, 0.0, 1.0);
        double gCap = 1.15 + (baseGCap - 1.15) * energyScale;
        double qScale = speed > 140.0
            ? DeterministicMath.Clamp((140.0 / speed) * (140.0 / speed), 0.28, 1.0)
            : 1.0;

        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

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
                if (aimBody.X > 0.94)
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

        // Predictive continuous G-limiter & alpha stall guard (zero +0.05 bias at gCap).
        double maxSafeElev = DeterministicMath.Clamp((gCap - tm.LoadFactorG) * 0.24, -0.65, 0.88 * qScale);
        if (tm.AlphaRad > 0.17)
        {
            maxSafeElev = DeterministicMath.Min(maxSafeElev, 0.12 - (tm.AlphaRad - 0.17) * 2.8);
        }
        elevator = DeterministicMath.Min(elevator, maxSafeElev);

        // Dive-aware terrain-floor protection (6s sink-rate lookahead).
        double predictedAlt = alt + self.VelocityEnu.Z * 6.0;
        if (alt < 650.0 || predictedAlt < 500.0)
        {
            aileron = DeterministicMath.Clamp(-bank * 2.4 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
            elevator = DeterministicMath.Clamp((0.30 - pitch) * 2.4 * qScale - self.AngularVelocityBody.Y * 0.50, 0.14, maxSafeElev);
            throttle = 1.0;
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
