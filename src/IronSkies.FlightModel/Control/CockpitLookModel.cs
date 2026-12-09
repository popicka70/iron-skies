using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Engine-free, zero-allocation, deterministic model for cockpit pilot head look.
/// Supports ±145° yaw around the cockpit seat spine and asymmetrical pitch
/// (<c>[-0.9, 1.25]</c> rad) so pilots can check their high six through bubble canopies.
/// Uses pure <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public sealed class CockpitLookModel
{
    public const double MaxYawDegrees = 145.0;
    public const double MaxYawRadians = 145.0 * DeterministicMath.Pi / 180.0;
    public const double MinPitchRadians = -0.9;
    public const double MaxPitchRadians = 1.25;
    public const double DefaultCockpitPitchRadians = -0.10;
    public const double DefaultMouseSensitivityRadPerPx = 0.0025;
    public const double DefaultPanYawRateRadPerSec = 2.4;
    public const double DefaultPanPitchRateRadPerSec = 1.6;

    public CockpitLookModel(
        double initialYawRad = 0.0,
        double initialPitchRad = DefaultCockpitPitchRadians)
    {
        YawRadians = ClampYaw(initialYawRad);
        PitchRadians = ClampPitch(initialPitchRad);
    }

    public double YawRadians { get; private set; }
    public double PitchRadians { get; private set; }
    public double YawDegrees => YawRadians / DeterministicMath.DegToRad;
    public double PitchDegrees => PitchRadians / DeterministicMath.DegToRad;

    /// <summary>
    /// Clamps yaw to <c>[-MaxYawRadians, MaxYawRadians]</c>. Non-finite inputs return <c>0.0</c>.
    /// </summary>
    public static double ClampYaw(double yawRad) =>
        double.IsFinite(yawRad)
            ? DeterministicMath.Clamp(yawRad, -MaxYawRadians, MaxYawRadians)
            : 0.0;

    /// <summary>
    /// Clamps pitch to <c>[MinPitchRadians, MaxPitchRadians]</c>. Non-finite inputs return
    /// <see cref="DefaultCockpitPitchRadians"/>.
    /// </summary>
    public static double ClampPitch(double pitchRad) =>
        double.IsFinite(pitchRad)
            ? DeterministicMath.Clamp(pitchRad, MinPitchRadians, MaxPitchRadians)
            : DefaultCockpitPitchRadians;

    public void SetImmediate(double yawRad, double pitchRad)
    {
        YawRadians = ClampYaw(yawRad);
        PitchRadians = ClampPitch(pitchRad);
    }

    public void Reset(double defaultPitchRad = DefaultCockpitPitchRadians)
    {
        YawRadians = 0.0;
        PitchRadians = ClampPitch(defaultPitchRad);
    }

    /// <summary>
    /// Applies mouse drag deltas in pixels using Godot's right-handed camera convention:
    /// dragging right (<c>+deltaXPx</c>) turns right (decreases <see cref="YawRadians"/>),
    /// and dragging down (<c>+deltaYPx</c>) pitches down (decreases <see cref="PitchRadians"/>).
    /// Non-finite deltas or non-positive/non-finite sensitivities are ignored safely.
    /// </summary>
    public void ApplyMouseDelta(
        double deltaXPx,
        double deltaYPx,
        double sensitivityRadPerPx = DefaultMouseSensitivityRadPerPx)
    {
        if (!double.IsFinite(sensitivityRadPerPx) || sensitivityRadPerPx <= 0.0)
        {
            return;
        }

        if (double.IsFinite(deltaXPx) && deltaXPx != 0.0)
        {
            YawRadians = ClampYaw(YawRadians - deltaXPx * sensitivityRadPerPx);
        }

        if (double.IsFinite(deltaYPx) && deltaYPx != 0.0)
        {
            PitchRadians = ClampPitch(PitchRadians - deltaYPx * sensitivityRadPerPx);
        }
    }

    /// <summary>
    /// Integrates normalized keyboard/HAT/axis pan input over <paramref name="deltaSeconds"/>.
    /// Convention: <c>+yawAxis</c> looks left (<c>+YawRadians</c>), <c>-yawAxis</c> looks right,
    /// <c>+pitchAxis</c> looks up (<c>+PitchRadians</c>), <c>-pitchAxis</c> looks down.
    /// Axis inputs are clamped to <c>[-1, 1]</c>; non-finite inputs or <c>deltaSeconds &lt;= 0</c>
    /// are ignored safely.
    /// </summary>
    public void ApplyPanInput(
        double yawAxis,
        double pitchAxis,
        double deltaSeconds,
        double yawRateRadPerSec = DefaultPanYawRateRadPerSec,
        double pitchRateRadPerSec = DefaultPanPitchRateRadPerSec)
    {
        if (!double.IsFinite(deltaSeconds) || deltaSeconds <= 0.0)
        {
            return;
        }

        double clampedYaw = double.IsFinite(yawAxis)
            ? DeterministicMath.Clamp(yawAxis, -1.0, 1.0)
            : 0.0;
        double clampedPitch = double.IsFinite(pitchAxis)
            ? DeterministicMath.Clamp(pitchAxis, -1.0, 1.0)
            : 0.0;

        if (double.IsFinite(yawRateRadPerSec) && yawRateRadPerSec > 0.0 && clampedYaw != 0.0)
        {
            YawRadians = ClampYaw(YawRadians + clampedYaw * yawRateRadPerSec * deltaSeconds);
        }

        if (double.IsFinite(pitchRateRadPerSec) && pitchRateRadPerSec > 0.0 && clampedPitch != 0.0)
        {
            PitchRadians = ClampPitch(PitchRadians + clampedPitch * pitchRateRadPerSec * deltaSeconds);
        }
    }
}
