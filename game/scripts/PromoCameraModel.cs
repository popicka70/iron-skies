using System;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Timed cockpit head-pose keyframe for deterministic promotional look-around shots.
/// Positive <see cref="YawDeg"/> looks left; negative looks right.
/// Positive <see cref="PitchDeg"/> looks up; negative looks down.
/// </summary>
public readonly record struct CockpitLookKeyframe(double TimeSec, double YawDeg, double PitchDeg);

/// <summary>
/// Engine-free, deterministic, zero-allocation cinema helpers for promotional cockpit
/// look-around sequences, low-altitude ground-object fixation (padlock), and open
/// bomb-bay -> impact camera cuts.
/// </summary>
public static class PromoCameraModel
{
    public const double MinPitchRadians = -55.0 * DeterministicMath.DegToRad;
    public const double MaxPitchRadians = 75.0 * DeterministicMath.DegToRad;
    public const double FixationReturnDurationSeconds = 1.8;

    /// <summary>
    /// Smoothstep-interpolates a sorted sequence of <see cref="CockpitLookKeyframe"/> poses.
    /// Repeated identical yaw/pitch keyframes create clean still holds between head pans.
    /// </summary>
    public static void EvaluateCockpitLookKeyframes(
        double elapsedSec,
        ReadOnlySpan<CockpitLookKeyframe> keyframes,
        out double yawRad,
        out double pitchRad)
    {
        if (keyframes.Length == 0)
        {
            yawRad = 0.0;
            pitchRad = CockpitLookModel.DefaultCockpitPitchRadians;
            return;
        }

        double t = double.IsFinite(elapsedSec) ? elapsedSec : 0.0;
        if (keyframes.Length == 1 || t <= keyframes[0].TimeSec)
        {
            yawRad = ClampYaw(keyframes[0].YawDeg * DeterministicMath.DegToRad);
            pitchRad = ClampPitch(keyframes[0].PitchDeg * DeterministicMath.DegToRad);
            return;
        }

        int last = keyframes.Length - 1;
        if (t >= keyframes[last].TimeSec)
        {
            yawRad = ClampYaw(keyframes[last].YawDeg * DeterministicMath.DegToRad);
            pitchRad = ClampPitch(keyframes[last].PitchDeg * DeterministicMath.DegToRad);
            return;
        }

        for (int i = 0; i < last; i++)
        {
            CockpitLookKeyframe a = keyframes[i];
            CockpitLookKeyframe b = keyframes[i + 1];
            if (t <= b.TimeSec)
            {
                double dt = b.TimeSec - a.TimeSec;
                double alpha = dt > 1e-6 ? Clamp((t - a.TimeSec) / dt, 0.0, 1.0) : 1.0;
                double smooth = alpha * alpha * (3.0 - 2.0 * alpha);
                double yawDeg = a.YawDeg + (b.YawDeg - a.YawDeg) * smooth;
                double pitchDeg = a.PitchDeg + (b.PitchDeg - a.PitchDeg) * smooth;
                yawRad = ClampYaw(yawDeg * DeterministicMath.DegToRad);
                pitchRad = ClampPitch(pitchDeg * DeterministicMath.DegToRad);
                return;
            }
        }

        yawRad = ClampYaw(keyframes[last].YawDeg * DeterministicMath.DegToRad);
        pitchRad = ClampPitch(keyframes[last].PitchDeg * DeterministicMath.DegToRad);
    }

    /// <summary>
    /// Evaluates smooth sinusoidal cockpit look-around around a base head pose.
    /// </summary>
    public static void EvaluateCockpitLookSway(
        double elapsedSec,
        double baseYawRad,
        double basePitchRad,
        double yawAmpDeg,
        double pitchAmpDeg,
        double periodSec,
        out double yawRad,
        out double pitchRad)
    {
        double t = double.IsFinite(elapsedSec) && elapsedSec > 0.0 ? elapsedSec : 0.0;
        double bYaw = double.IsFinite(baseYawRad) ? baseYawRad : 0.0;
        double bPitch = double.IsFinite(basePitchRad) ? basePitchRad : CockpitLookModel.DefaultCockpitPitchRadians;
        double yAmp = double.IsFinite(yawAmpDeg) ? yawAmpDeg : 0.0;
        double pAmp = double.IsFinite(pitchAmpDeg) ? pitchAmpDeg : 0.0;
        double period = double.IsFinite(periodSec) && periodSec > 1e-3 ? periodSec : 12.0;

        double phase = DeterministicMath.TwoPi * t / period;
        double yOff = yAmp * DeterministicMath.Sin(phase) * DeterministicMath.DegToRad;
        double pOff = pAmp * DeterministicMath.Sin(phase * 0.75 + 0.5) * DeterministicMath.DegToRad;

        yawRad = ClampYaw(bYaw + yOff);
        pitchRad = ClampPitch(bPitch + pOff);
    }

    /// <summary>
    /// Computes cockpit head yaw and pitch angles (in the same sign convention as
    /// <see cref="CockpitLookModel"/>: +yaw looks left, +pitch looks up) to fixate
    /// on <paramref name="targetWorld"/> from <paramref name="eyeWorld"/> in an ENU frame.
    /// </summary>
    public static void ComputeCockpitFixationAnglesEnu(
        Vec3 eyeWorldEnu,
        Vec3 targetWorldEnu,
        Quat orientationEnu,
        double elapsedSec,
        double blendInSec,
        double returnToBaseAtSec,
        double baseYawRad,
        double basePitchRad,
        out double yawRad,
        out double pitchRad)
    {
        ComputeCockpitFixationAngles(
            eyeWorldEnu,
            targetWorldEnu,
            orientationEnu.Rotate(Vec3.UnitX),
            orientationEnu.Rotate(Vec3.UnitY),
            -orientationEnu.Rotate(Vec3.UnitZ),
            elapsedSec,
            blendInSec,
            returnToBaseAtSec,
            baseYawRad,
            basePitchRad,
            out yawRad,
            out pitchRad);
    }

    /// <summary>
    /// Computes cockpit head yaw and pitch angles to fixate on <paramref name="targetWorld"/>
    /// from <paramref name="eyeWorld"/> given orthonormal world-space aircraft basis vectors
    /// (works identically in flat ENU and round-Earth WGS84 render space).
    /// </summary>
    public static void ComputeCockpitFixationAngles(
        Vec3 eyeWorld,
        Vec3 targetWorld,
        Vec3 aircraftFwdWorld,
        Vec3 aircraftRightWorld,
        Vec3 aircraftUpWorld,
        double elapsedSec,
        double blendInSec,
        double returnToBaseAtSec,
        double baseYawRad,
        double basePitchRad,
        out double yawRad,
        out double pitchRad)
    {
        double bYaw = ClampYaw(double.IsFinite(baseYawRad) ? baseYawRad : 0.0);
        double bPitch = ClampPitch(double.IsFinite(basePitchRad)
            ? basePitchRad
            : CockpitLookModel.DefaultCockpitPitchRadians);

        Vec3 rel = targetWorld - eyeWorld;
        double distSq = rel.LengthSquared;
        if (!double.IsFinite(distSq) || distSq < 1e-4)
        {
            yawRad = bYaw;
            pitchRad = bPitch;
            return;
        }

        double fwd = rel.Dot(aircraftFwdWorld);
        double right = rel.Dot(aircraftRightWorld);
        double up = rel.Dot(aircraftUpWorld);
        double horiz = DeterministicMath.Sqrt(fwd * fwd + right * right);

        // Positive cockpit yaw rotates left (-right), positive pitch rotates up (+up).
        double targetYaw = ClampYaw(DeterministicMath.Atan2(-right, fwd));
        double targetPitch = ClampPitch(DeterministicMath.Atan2(up, horiz));

        double t = double.IsFinite(elapsedSec) ? elapsedSec : 0.0;
        double weight = 1.0;
        if (double.IsFinite(blendInSec) && blendInSec > 1e-4 && t < blendInSec)
        {
            double u = Clamp(t / blendInSec, 0.0, 1.0);
            weight *= u * u * (3.0 - 2.0 * u);
        }

        if (double.IsFinite(returnToBaseAtSec) && returnToBaseAtSec > 0.0 && t > returnToBaseAtSec)
        {
            double u = Clamp((t - returnToBaseAtSec) / FixationReturnDurationSeconds, 0.0, 1.0);
            double back = u * u * (3.0 - 2.0 * u);
            weight *= 1.0 - back;
        }

        yawRad = ClampYaw(bYaw + (targetYaw - bYaw) * weight);
        pitchRad = ClampPitch(bPitch + (targetPitch - bPitch) * weight);
    }

    public static bool ShouldCutBombBayToImpact(double elapsedSec, double cutAtSec) =>
        double.IsFinite(cutAtSec) && cutAtSec > 0.0 && double.IsFinite(elapsedSec) && elapsedSec >= cutAtSec;

    private static double ClampYaw(double yawRad) =>
        Clamp(yawRad, -CockpitLookModel.MaxYawRadians, CockpitLookModel.MaxYawRadians);

    private static double ClampPitch(double pitchRad) =>
        Clamp(pitchRad, MinPitchRadians, MaxPitchRadians);

    private static double Clamp(double v, double min, double max) =>
        v < min ? min : v > max ? max : v;
}
