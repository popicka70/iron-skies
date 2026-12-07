using System;

namespace IronSkies.Game;

/// <summary>
/// Pure-math kinematics for the showcase Spitfire LF Mk IX living cockpit.
/// Engine-free (no Godot dependency) and allocation-free so every mapping can be
/// unit-tested directly alongside the flight model.
/// </summary>
public static class SpitfireCockpitMotionModel
{
    // Control column pitch about its floor pivot (A.P. 1565J; cited Spitfire total
    // fore/aft pitch travel 22-40 deg, +/-18 deg = 36 deg total, ~+/-136 mm at the
    // spade top, preserving >210 mm clearance to the blind-flying panel forward and
    // clean clearance ahead of the pilot seat aft).
    public const float StickPitchMaxDeg = 18.0f;

    // Spade grip lateral roll about the articulated column-top hinge pin
    // (A.P. 1565J / Supermarine chain-and-sprocket column-top pivot; cited +/-30 deg,
    // 60 deg total side-to-side arc).
    public const float SpadeGripRollMaxDeg = 30.0f;

    public readonly record struct StickAngles(float ColumnPitchDeg, float SpadeRollDeg);

    /// <summary>
    /// Maps normalised pilot pitch/roll inputs (-1..+1) to Godot local Euler angles:
    /// <list type="bullet">
    ///   <item><c>ColumnPitchDeg</c>: rotation around +X at the floor pivot (+ = aft pull / nose up).</item>
    ///   <item><c>SpadeRollDeg</c>: rotation around +Z at the column-top hinge (- = tilt right / roll right).</item>
    /// </list>
    /// </summary>
    public static StickAngles ComputeStickAnglesDeg(double elevator, double aileron)
    {
        double e = SanitizeClamp(elevator, -1.0, 1.0);
        double a = SanitizeClamp(aileron, -1.0, 1.0);
        return new StickAngles(
            ColumnPitchDeg: (float)(e * StickPitchMaxDeg),
            SpadeRollDeg: (float)(-a * SpadeGripRollMaxDeg));
    }

    private static double SanitizeClamp(double value, double min, double max)
    {
        if (!double.IsFinite(value))
        {
            return 0.0;
        }
        return Math.Clamp(value, min, max);
    }
}
