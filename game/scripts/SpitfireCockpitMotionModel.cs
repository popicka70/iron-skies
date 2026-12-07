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

    // Rudder pedal parallel-link fore/aft travel (cited Spitfire ~100 mm / 4 in each way;
    // bounded to +/-85 mm in the MH434 footwell so pedal front faces stay >=17 mm clear
    // of the forward footwell bulkhead).
    public const float RudderPedalTravelM = 0.085f;

    // Port throttle quadrant lever arcs (A.P. 1565J Part I §§19-20, 25; Supermarine drawings):
    // Throttle 45 deg total (+/-22.5 deg), Airscrew/propeller RPM 55 deg total (+/-27.5 deg),
    // Merlin 66 Bendix-Stromberg idle cut-off / mixture 36 deg total (+/-18 deg).
    public const float ThrottleHalfArcDeg = 22.5f;
    public const float PropHalfArcDeg = 27.5f;
    public const float MixtureHalfArcDeg = 18.0f;

    // Port trim wheels (A.P. 1565J Part I §12; Heritage Flight / Supermarine rigging):
    // Elevator trim wheel: 4 full turns lock-to-lock (+/-720 deg from neutral).
    // Rudder bias handwheel: 1 full turn lock-to-lock (+/-180 deg; clockwise = starboard).
    // Panel elevator trim indicator (#24): +/-50 deg pointer arc (NOSE UP / NOSE DOWN).
    public const float ElevatorTrimWheelMaxDeg = 720.0f;
    public const float RudderTrimWheelMaxDeg = 180.0f;
    public const float ElevatorTrimIndicatorMaxDeg = 50.0f;

    // Undercarriage indicator (#2) & starboard rotary chassis selector (#52, A.P. 1565J §§13-14):
    // UP window (red) lit when locked UP (<= 0.01); DOWN window (green) lit when locked DOWN (>= 0.99);
    // both unlit in transit. Chassis selector swings from -48 deg (forward UP gate) to +118 deg (lower DOWN gate).
    public const double GearLockedUpThreshold = 0.01;
    public const double GearLockedDownThreshold = 0.99;
    public const float ChassisSelectorUpDeg = -48.0f;
    public const float ChassisSelectorDownDeg = 118.0f;

    // Panel pneumatic split-flap selector finger lever (#5, A.P. 1565J §16):
    // 0 deg flipped UP (retracted) to +115 deg flipped DOWN (extended).
    public const float FlapLeverUpDeg = 0.0f;
    public const float FlapLeverDownDeg = 115.0f;

    public enum GearLampState
    {
        Up = 0,
        Transit = 1,
        Down = 2,
    }

    public readonly record struct StickAngles(float ColumnPitchDeg, float SpadeRollDeg);
    public readonly record struct RudderPedalOffsets(float LeftDeltaZ, float RightDeltaZ);
    public readonly record struct EngineLeverAngles(float ThrottlePitchDeg, float PropPitchDeg, float MixturePitchDeg);
    public readonly record struct TrimAngles(float ElevatorWheelDeg, float RudderWheelDeg, float ElevatorIndicatorDeg);
    public readonly record struct UndercarriageState(GearLampState LampState, bool UpLit, bool DownLit, float SelectorPitchDeg);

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

    /// <summary>
    /// Maps rudder input (-1 left .. +1 right) to parallel-link fore/aft Z offsets in Godot
    /// local space (-Z forward, +Z aft): right rudder pushes the right pedal forward (-Z)
    /// and pulls the left pedal aft (+Z).
    /// </summary>
    public static RudderPedalOffsets ComputeRudderPedalOffsetsM(double rudder)
    {
        double r = SanitizeClamp(rudder, -1.0, 1.0);
        float shift = (float)(r * RudderPedalTravelM);
        return new RudderPedalOffsets(LeftDeltaZ: shift, RightDeltaZ: -shift);
    }

    /// <summary>
    /// Maps throttle (0..1), governed engine RPM (Merlin 66 interconnected prop control per
    /// A.P. 1565J §20(ii)), and mixture/idle cut-off (0..1) to Godot local X rotations around
    /// the port quadrant spindle (+X tilts aft toward SHUT/DEC, -X tilts forward toward OPEN/INC).
    /// </summary>
    public static EngineLeverAngles ComputeEngineLeversDeg(
        double throttle,
        double engineRpm,
        double idleRpm,
        double maxRpm,
        double mixture)
    {
        double thr = SanitizeClamp(throttle, 0.0, 1.0);
        double span = maxRpm - idleRpm;
        double rpmFrac = span > 1.0 && double.IsFinite(engineRpm)
            ? Math.Clamp((engineRpm - idleRpm) / span, 0.0, 1.0)
            : thr;
        double mix = SanitizeClamp(mixture, 0.0, 1.0);

        return new EngineLeverAngles(
            ThrottlePitchDeg: (float)(ThrottleHalfArcDeg * (1.0 - 2.0 * thr)),
            PropPitchDeg: (float)(PropHalfArcDeg * (1.0 - 2.0 * rpmFrac)),
            MixturePitchDeg: (float)(MixtureHalfArcDeg * (1.0 - 2.0 * mix)));
    }

    /// <summary>
    /// Maps elevator trim (-1 nose down .. +1 nose up) and rudder trim (-1 port .. +1 stbd)
    /// to port handwheel X rotations and panel indicator (#24) Z rotation.
    /// </summary>
    public static TrimAngles ComputeTrimAnglesDeg(double trimElevator, double trimRudder)
    {
        double te = SanitizeClamp(trimElevator, -1.0, 1.0);
        double tr = SanitizeClamp(trimRudder, -1.0, 1.0);
        // Elevator trim wheel: nose up (+1) rolls top aft (+X rotation in Godot).
        // Rudder bias wheel: starboard (+1) turns clockwise looking at port wall = top forward (-X rotation).
        // Panel elevator trim needle (#24): right-pointing needle swings up (+Z rotation) for NOSE UP.
        return new TrimAngles(
            ElevatorWheelDeg: (float)(te * ElevatorTrimWheelMaxDeg),
            RudderWheelDeg: (float)(-tr * RudderTrimWheelMaxDeg),
            ElevatorIndicatorDeg: (float)(te * ElevatorTrimIndicatorMaxDeg));
    }

    /// <summary>
    /// Computes the A.P. 1565J §14(a) UP/DOWN indicator lamp state and starboard rotary
    /// chassis selector angle (#52) from actual undercarriage extension (0 = UP, 1 = DOWN).
    /// </summary>
    public static UndercarriageState ComputeUndercarriageState(double gearPosition)
    {
        double g = SanitizeClamp(gearPosition, 0.0, 1.0);
        GearLampState lamp = g <= GearLockedUpThreshold
            ? GearLampState.Up
            : g >= GearLockedDownThreshold
                ? GearLampState.Down
                : GearLampState.Transit;
        float selector = (float)(ChassisSelectorUpDeg + (ChassisSelectorDownDeg - ChassisSelectorUpDeg) * g);
        return new UndercarriageState(
            LampState: lamp,
            UpLit: lamp == GearLampState.Up,
            DownLit: lamp == GearLampState.Down,
            SelectorPitchDeg: selector);
    }

    // Live rear-view mirror SubViewport cadence (15 Hz update while in cockpit view;
    // disabled outside cockpit view for 0 ms overhead).
    public const double MirrorUpdateIntervalSec = 1.0 / 15.0;

    /// <summary>
    /// Computes the panel pneumatic flap finger-lever (#5) X rotation from flap extension (0 = UP, 1 = DOWN).
    /// </summary>
    public static float ComputeFlapLeverDeg(double flapPosition)
    {
        double f = SanitizeClamp(flapPosition, 0.0, 1.0);
        return (float)(FlapLeverUpDeg + (FlapLeverDownDeg - FlapLeverUpDeg) * f);
    }

    /// <summary>
    /// Pure update-rate scheduler for the low-res rear-view mirror SubViewport.
    /// Returns true on the first active frame (<paramref name="forceImmediate"/>) and
    /// at most once per <paramref name="intervalSec"/> while <paramref name="cockpitActive"/> is true;
    /// always returns false outside cockpit view.
    /// </summary>
    public static bool ShouldUpdateMirror(
        ref double accumulatorSec,
        double deltaSec,
        double intervalSec,
        bool cockpitActive,
        ref bool forceImmediate)
    {
        if (!cockpitActive)
        {
            accumulatorSec = 0.0;
            return false;
        }
        if (forceImmediate)
        {
            forceImmediate = false;
            accumulatorSec = 0.0;
            return true;
        }
        if (double.IsFinite(deltaSec) && deltaSec > 0.0)
        {
            accumulatorSec += deltaSec;
        }
        double interval = intervalSec > 1e-6 ? intervalSec : MirrorUpdateIntervalSec;
        if (accumulatorSec >= interval)
        {
            accumulatorSec %= interval;
            return true;
        }
        return false;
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
