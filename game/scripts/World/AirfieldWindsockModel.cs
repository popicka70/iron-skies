using System;

namespace IronSkies.Game.World;

/// <summary>
/// Instantaneous live-wind kinematics for an airfield windsock swivel &amp; fabric cone.
/// Pure value type (zero allocations per frame).
/// </summary>
public readonly record struct AirfieldWindsockState(
    double YawRad,
    double Fill,
    double SpeedMs,
    double Turbulence);

/// <summary>
/// Pure engine-free windsock aerodynamics model: converts ENU wind velocity (m/s)
/// from <c>WeatherPreset.WindAt(WindsockMastHeightMeters)</c> into downwind swivel yaw
/// (Godot +Y CCW from +X East) and fabric inflation fill (0 = calm limp hang, 1 = taut).
/// </summary>
public static class AirfieldWindsockModel
{
    /// <summary>Height of the windsock swivel bearing above ground (m AGL).</summary>
    public const double MastHeightMeters = 6.55;

    private const double MinDirectionSpeedMs = 0.15;
    private const double ReferenceFillSpeedMs = 5.4;

    /// <summary>
    /// Evaluates downwind swivel yaw and fabric inflation from live ENU wind components.
    /// Zero heap allocations; safe to call every frame.
    /// </summary>
    public static AirfieldWindsockState Evaluate(
        double windEastMs,
        double windNorthMs,
        double turbulence,
        double timeSeconds,
        double defaultYawRad)
    {
        double speed = Math.Sqrt(windEastMs * windEastMs + windNorthMs * windNorthMs);
        double clampedTurb = Math.Clamp(turbulence, 0.0, 1.0);

        if (speed < MinDirectionSpeedMs)
        {
            return new AirfieldWindsockState(defaultYawRad, 0.0, speed, 0.0);
        }

        // Standard 15-knot (~7.7 m/s) aviation windsock inflation curve:
        // 0 m/s -> 0.00, 5 m/s -> 0.59, 7.7 m/s -> 0.82, 9 m/s -> 0.89, 16 m/s -> 0.995.
        double fill = 1.0 - Math.Exp(-Math.Pow(speed / ReferenceFillSpeedMs, 1.55));
        fill = Math.Clamp(fill, 0.0, 1.0);

        // Downwind heading in Godot ENU (+X East, -Z North):
        // local +X rotated by +yaw around +Y maps to (cos(yaw), 0, -sin(yaw)),
        // matching downwind vector (windEast, 0, -windNorth) when yaw = atan2(windNorth, windEast).
        double downwindYaw = Math.Atan2(windNorthMs, windEastMs);
        double wander = clampedTurb * (0.12 * Math.Sin(timeSeconds * 1.15)
            + 0.05 * Math.Sin(timeSeconds * 2.7 + 1.3));

        return new AirfieldWindsockState(downwindYaw + wander, fill, speed, clampedTurb);
    }
}
