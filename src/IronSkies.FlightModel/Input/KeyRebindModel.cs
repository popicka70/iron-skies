using System;

namespace IronSkies.FlightModel.Input;

/// <summary>Outcome of evaluating a candidate key or joystick input during interactive rebinding.</summary>
public enum RebindConflictResolution
{
    /// <summary>No conflict; apply the binding immediately.</summary>
    Accept = 0,

    /// <summary>Conflicts only with an uncustomized Look* default; clear the default and bind immediately.</summary>
    AutoYieldConflict = 1,

    /// <summary>First press of an already-bound input; keep capture open and prompt for a confirming second press.</summary>
    PromptOverwrite = 2,

    /// <summary>Second consecutive press of the same conflicting input; steal the binding from the conflicting action.</summary>
    ConfirmOverwrite = 3,
}

/// <summary>
/// Engine-free interactive rebinding policy and two-step conflict confirmation state machine
/// (Spec 0132). Prevents standalone modifier presses from locking out chord bindings and lets
/// players reassign conflicting keys or joystick controls without hunting through the binding list.
/// </summary>
public sealed class KeyRebindConflictTracker
{
    private string? _pendingToken;

    /// <summary>Clears any pending conflict confirmation token (on capture start, cancel, or success).</summary>
    public void Reset() => _pendingToken = null;

    /// <summary>
    /// Evaluates a candidate input token against an optional conflict and advances the two-step
    /// overwrite confirmation state.
    /// </summary>
    public RebindConflictResolution Evaluate(
        string candidateToken,
        bool hasConflict,
        bool conflictIsUncustomizedLookDefault = false)
    {
        if (!hasConflict)
        {
            _pendingToken = null;
            return RebindConflictResolution.Accept;
        }

        if (conflictIsUncustomizedLookDefault)
        {
            _pendingToken = null;
            return RebindConflictResolution.AutoYieldConflict;
        }

        if (!string.IsNullOrEmpty(candidateToken)
            && string.Equals(_pendingToken, candidateToken, StringComparison.Ordinal))
        {
            _pendingToken = null;
            return RebindConflictResolution.ConfirmOverwrite;
        }

        _pendingToken = candidateToken;
        return RebindConflictResolution.PromptOverwrite;
    }
}

/// <summary>
/// Engine-free digital threshold helpers for binding spring-centered joystick axes (such as
/// throttle rudder/trim rocker paddles) to digital button actions without false-triggering
/// on parked throttle or slider levers.
/// </summary>
public static class AxisDigitalTriggerModel
{
    /// <summary>Minimum change from capture-start resting value required to bind an axis half.</summary>
    public const double BindDeltaThreshold = 0.40;

    /// <summary>Minimum absolute deflection required to bind an axis half (matches <see cref="PressThreshold"/>).</summary>
    public const double BindDeflectionThreshold = 0.55;

    /// <summary>Maximum resting magnitude accepted when lazily seeding an un-snapshotted axis baseline.</summary>
    public const double FallbackBaselineMaxResting = 0.25;

    /// <summary>Deflection threshold to assert a bound digital axis half during flight.</summary>
    public const double PressThreshold = 0.55;

    /// <summary>Deflection threshold to release an already-asserted digital axis half (hysteresis).</summary>
    public const double ReleaseThreshold = 0.42;

    /// <summary>
    /// Seeds a capture baseline for an axis that was not snapshotted at capture start.
    /// Small near-center values (&lt;= <see cref="FallbackBaselineMaxResting"/>) become the resting
    /// baseline, while mid-stroke samples (e.g. 0.45) resolve to 0.0 so continuing to push still binds.
    /// </summary>
    public static double ResolveFallbackBaseline(double firstObservedValue)
    {
        if (!double.IsFinite(firstObservedValue))
        {
            return 0.0;
        }

        return System.Math.Abs(firstObservedValue) <= FallbackBaselineMaxResting
            ? firstObservedValue
            : 0.0;
    }

    /// <summary>
    /// Returns true when an axis moved deliberately away from its resting baseline into the
    /// positive (+1) or negative (-1) half during digital button capture.
    /// </summary>
    public static bool TryDetectBindTrigger(
        double baselineValue,
        double currentValue,
        out int direction)
    {
        direction = 0;
        if (!double.IsFinite(baselineValue) || !double.IsFinite(currentValue))
        {
            return false;
        }

        double delta = currentValue - baselineValue;
        if (System.Math.Abs(delta) < BindDeltaThreshold
            || System.Math.Abs(currentValue) < BindDeflectionThreshold)
        {
            return false;
        }

        // Deflection direction must match the direction the user actually pushed the axis.
        if (currentValue > 0.0 && delta > 0.0)
        {
            direction = 1;
            return true;
        }

        if (currentValue < 0.0 && delta < 0.0)
        {
            direction = -1;
            return true;
        }

        return false;
    }

    /// <summary>
    /// Evaluates a bound digital axis half with hysteresis so trim or switch actions do not
    /// chatter near the activation threshold.
    /// </summary>
    public static bool IsPressed(double rawAxisValue, int axisDirection, bool wasPressed)
    {
        if (!double.IsFinite(rawAxisValue) || axisDirection == 0)
        {
            return false;
        }

        double signed = axisDirection > 0 ? rawAxisValue : -rawAxisValue;
        double threshold = wasPressed ? ReleaseThreshold : PressThreshold;
        return signed >= threshold;
    }
}

/// <summary>
/// Edge-triggered capture latch for binding spring-centered axis halves. Ensures a single
/// continuous push emits one bind trigger and must release below <see cref="AxisDigitalTriggerModel.ReleaseThreshold"/>
/// before a second push can confirm a conflict overwrite.
/// </summary>
public sealed class AxisHalfCaptureLatch
{
    private bool _latched;
    private int _device;
    private int _axis;
    private int _direction;

    /// <summary>Clears any latched axis half (on capture start, cancel, or bind completion).</summary>
    public void Reset() => _latched = false;

    /// <summary>
    /// Evaluates one motion sample and returns true only on a fresh rising edge into a valid axis half.
    /// </summary>
    public bool TryTriggerEdge(
        int device,
        int axis,
        double baselineValue,
        double currentValue,
        out int direction)
    {
        if (_latched && _device == device && _axis == axis)
        {
            if (AxisDigitalTriggerModel.IsPressed(currentValue, _direction, wasPressed: true))
            {
                direction = 0;
                return false;
            }

            _latched = false;
        }

        if (!AxisDigitalTriggerModel.TryDetectBindTrigger(baselineValue, currentValue, out direction))
        {
            return false;
        }

        _latched = true;
        _device = device;
        _axis = axis;
        _direction = direction;
        return true;
    }
}
