using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Player-selectable cockpit FOV zoom control mode.</summary>
public enum CockpitFovMode
{
    Presets = 0,
    JoystickAxis = 1,
}

/// <summary>The three predefined cockpit FOV positions.</summary>
public enum CockpitFovPreset
{
    Wide = 0,
    Normal = 1,
    Zoom = 2,
}

/// <summary>
/// Engine-free, zero-allocation, deterministic model for cockpit camera FOV control.
/// Supports three predefined key-switched presets (<c>Wide 88°</c>, <c>Normal 72°</c>,
/// <c>Zoomed Gunsight 42°</c>) or continuous joystick/HOTAS axis mapping across
/// <c>[42°, 88°]</c> with critically-damped smooth interpolation.
/// Uses pure <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public sealed class CockpitFovModel
{
    public const double WideFovDegrees = 88.0;
    public const double NormalFovDegrees = 72.0;
    public const double ZoomFovDegrees = 42.0;
    public const double MinFovDegrees = 30.0;
    public const double MaxFovDegrees = 90.0;

    // Natural angular frequency (rad/s) for critically-damped FOV smoothing (~0.25s settle).
    public const double DefaultOmegaRadPerSec = 18.0;

    private double _velocityDegPerSec;

    public CockpitFovModel(double initialFovDegrees = NormalFovDegrees)
    {
        double clamped = ClampFov(initialFovDegrees);
        CurrentFovDegrees = clamped;
        TargetFovDegrees = clamped;
        ActivePreset = ClosestPreset(clamped);
    }

    public double CurrentFovDegrees { get; private set; }
    public double TargetFovDegrees { get; private set; }
    public CockpitFovPreset ActivePreset { get; private set; }

    public static double ClampFov(double fovDegrees) =>
        double.IsFinite(fovDegrees)
            ? DeterministicMath.Clamp(fovDegrees, MinFovDegrees, MaxFovDegrees)
            : NormalFovDegrees;

    public static double PresetFovDegrees(CockpitFovPreset preset) => preset switch
    {
        CockpitFovPreset.Wide => WideFovDegrees,
        CockpitFovPreset.Zoom => ZoomFovDegrees,
        _ => NormalFovDegrees,
    };

    /// <summary>
    /// Maps a unipolar joystick/HOTAS axis value in <c>[0, 1]</c> linearly onto
    /// <c>[42°, 88°]</c> (<c>0.0 -> 42°</c>, <c>1.0 -> 88°</c>).
    /// </summary>
    public static double MapAxisToFovDegrees(double axisUnipolar01)
    {
        if (!double.IsFinite(axisUnipolar01))
        {
            return NormalFovDegrees;
        }

        double t = DeterministicMath.Clamp(axisUnipolar01, 0.0, 1.0);
        return ZoomFovDegrees + (WideFovDegrees - ZoomFovDegrees) * t;
    }

    public static string ToConfigString(CockpitFovMode mode) => mode switch
    {
        CockpitFovMode.JoystickAxis => "joystick_axis",
        _ => "presets",
    };

    public static CockpitFovMode ParseMode(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return CockpitFovMode.Presets;
        }

        string trimmed = value.Trim();
        if (string.Equals(trimmed, "joystick_axis", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "joystick", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "axis", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "1", StringComparison.Ordinal))
        {
            return CockpitFovMode.JoystickAxis;
        }

        return CockpitFovMode.Presets;
    }

    public void SetImmediate(double fovDegrees)
    {
        double clamped = ClampFov(fovDegrees);
        CurrentFovDegrees = clamped;
        TargetFovDegrees = clamped;
        _velocityDegPerSec = 0.0;
        ActivePreset = ClosestPreset(clamped);
    }

    public void SelectPreset(CockpitFovPreset preset)
    {
        ActivePreset = preset;
        TargetFovDegrees = PresetFovDegrees(preset);
    }

    /// <summary>
    /// Advances target selection and critically-damped FOV interpolation for one frame
    /// with zero heap allocations.
    /// </summary>
    public void Update(
        CockpitFovMode mode,
        bool wideJustPressed,
        bool normalJustPressed,
        bool zoomJustPressed,
        bool joystickAxisAvailable,
        double joystickAxisValue,
        double deltaSeconds)
    {
        if (mode == CockpitFovMode.JoystickAxis)
        {
            if (joystickAxisAvailable)
            {
                TargetFovDegrees = MapAxisToFovDegrees(joystickAxisValue);
                ActivePreset = ClosestPreset(TargetFovDegrees);
            }
        }
        else
        {
            if (zoomJustPressed)
            {
                SelectPreset(CockpitFovPreset.Zoom);
            }
            else if (wideJustPressed)
            {
                SelectPreset(CockpitFovPreset.Wide);
            }
            else if (normalJustPressed)
            {
                SelectPreset(CockpitFovPreset.Normal);
            }
        }

        StepSmoothing(deltaSeconds);
    }

    public void StepSmoothing(double deltaSeconds)
    {
        if (!double.IsFinite(deltaSeconds) || deltaSeconds <= 0.0)
        {
            return;
        }

        double dt = DeterministicMath.Clamp(deltaSeconds, 0.0, 0.1);
        double error = CurrentFovDegrees - TargetFovDegrees;
        if (DeterministicMath.Abs(error) < 1e-4 && DeterministicMath.Abs(_velocityDegPerSec) < 1e-3)
        {
            CurrentFovDegrees = TargetFovDegrees;
            _velocityDegPerSec = 0.0;
            return;
        }

        // Exact analytical critically-damped harmonic spring step:
        // x(dt) = target + (e + (v + w*e)*dt) * exp(-w*dt)
        double omega = DefaultOmegaRadPerSec;
        double expTerm = DeterministicMath.Exp(-omega * dt);
        double temp = (_velocityDegPerSec + omega * error) * dt;
        double nextError = (error + temp) * expTerm;
        double nextVel = (_velocityDegPerSec - omega * temp) * expTerm;

        _velocityDegPerSec = nextVel;
        CurrentFovDegrees = ClampFov(TargetFovDegrees + nextError);
    }

    private static CockpitFovPreset ClosestPreset(double fovDegrees)
    {
        double dWide = DeterministicMath.Abs(fovDegrees - WideFovDegrees);
        double dNorm = DeterministicMath.Abs(fovDegrees - NormalFovDegrees);
        double dZoom = DeterministicMath.Abs(fovDegrees - ZoomFovDegrees);
        if (dZoom <= dNorm && dZoom <= dWide)
        {
            return CockpitFovPreset.Zoom;
        }

        return dWide < dNorm ? CockpitFovPreset.Wide : CockpitFovPreset.Normal;
    }
}
