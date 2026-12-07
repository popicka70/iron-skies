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

    // Pilot-eye life (engine-RPM vibration & G-induced head offset):
    // Strictly zero vibration at engine off (<= 50 RPM) and strictly zero G-offset at 1.0 G.
    public const double EngineOffRpmThreshold = 50.0;
    public const float MaxPositiveGSinkM = 0.030f;
    public const float MaxNegativeGLiftM = 0.020f;
    public const float MaxLateralHeadShiftM = 0.014f;

    /// <summary>Value-type filter/phase state for pilot-eye life (zero heap allocations).</summary>
    public struct PilotLifeState
    {
        public double PhasePropRad;
        public double PhaseCrankRad;
        public float FilteredLoadG;
        public float FilteredLateral;
        public bool Initialized;

        public void Reset()
        {
            PhasePropRad = 0.0;
            PhaseCrankRad = 0.0;
            FilteredLoadG = 1.0f;
            FilteredLateral = 0.0f;
            Initialized = true;
        }
    }

    public readonly record struct PilotLifeOffsets(
        float EyeOffsetX,
        float EyeOffsetY,
        float EyeOffsetZ,
        float EyePitchRad,
        float EyeRollRad,
        float PanelOffsetX,
        float PanelOffsetY,
        float PanelOffsetZ)
    {
        public static readonly PilotLifeOffsets Zero = default;
    }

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

    /// <summary>
    /// Advances subtle Spitfire Merlin 66 engine-RPM vibration (eye point + panel) and
    /// G-induced head inertia. Returns <see cref="PilotLifeOffsets.Zero"/> when disabled.
    /// Vibration is strictly zero when engine RPM &lt;= <see cref="EngineOffRpmThreshold"/>.
    /// </summary>
    public static PilotLifeOffsets StepPilotLife(
        ref PilotLifeState state,
        double deltaSec,
        double engineRpm,
        double loadFactorG,
        double sideslipRad,
        bool enabled)
    {
        if (!enabled)
        {
            state.Reset();
            return PilotLifeOffsets.Zero;
        }

        if (!state.Initialized)
        {
            state.Reset();
        }

        double dt = double.IsFinite(deltaSec) && deltaSec > 0.0 ? Math.Min(deltaSec, 0.1) : 0.0;

        // 1. Engine-RPM vibration (Merlin 66 prop ratio 0.477, 4-blade Rotol).
        float eyeVibX = 0.0f;
        float eyeVibY = 0.0f;
        float eyeVibZ = 0.0f;
        float eyeVibPitch = 0.0f;
        float eyeVibRoll = 0.0f;
        float panelVibX = 0.0f;
        float panelVibY = 0.0f;
        float panelVibZ = 0.0f;

        if (double.IsFinite(engineRpm) && engineRpm > EngineOffRpmThreshold)
        {
            const double twoPi = Math.PI * 2.0;
            double rpm = Math.Clamp(engineRpm, EngineOffRpmThreshold, 3600.0);
            double rpmNorm = Math.Clamp((rpm - EngineOffRpmThreshold) / 2950.0, 0.0, 1.0);
            double ramp = Math.Clamp((rpm - EngineOffRpmThreshold) / 350.0, 0.0, 1.0);
            double idleDelta = (rpm - 800.0) / 420.0;
            double idleRumble = Math.Exp(-(idleDelta * idleDelta)) * 0.55;
            double powerBuzz = 0.35 + 0.65 * rpmNorm;
            double amp = ramp * (0.45 * powerBuzz + idleRumble);

            double fCrank = rpm / 60.0;
            double fProp = fCrank * 0.477;
            state.PhasePropRad = (state.PhasePropRad + dt * twoPi * fProp) % twoPi;
            state.PhaseCrankRad = (state.PhaseCrankRad + dt * twoPi * fCrank) % twoPi;

            double p1 = state.PhasePropRad;
            double c1 = state.PhaseCrankRad;
            double b4 = p1 * 4.0;

            double waveY = 0.58 * Math.Sin(p1) + 0.30 * Math.Sin(c1 * 1.0 + 0.7) + 0.12 * Math.Sin(b4 + 1.1);
            double waveX = 0.52 * Math.Cos(p1 + 0.4) + 0.34 * Math.Sin(c1 + 1.9) + 0.14 * Math.Cos(b4 + 0.5);
            double waveZ = 0.60 * Math.Sin(p1 + 2.1) + 0.40 * Math.Cos(c1 + 0.3);

            // Panel & cockpit frame hum slightly more than the pilot's cushioned head.
            panelVibX = (float)(amp * 0.00070 * waveX);
            panelVibY = (float)(amp * 0.00110 * waveY);
            panelVibZ = (float)(amp * 0.00040 * waveZ);

            // Eye point lags slightly in phase and is damped by the seat/body.
            double eyeWaveY = 0.62 * Math.Sin(p1 - 0.55) + 0.28 * Math.Sin(c1 + 0.15) + 0.10 * Math.Sin(b4 + 0.4);
            double eyeWaveX = 0.56 * Math.Cos(p1 - 0.15) + 0.32 * Math.Sin(c1 + 1.35) + 0.12 * Math.Cos(b4 - 0.1);
            eyeVibX = (float)(amp * 0.00045 * eyeWaveX);
            eyeVibY = (float)(amp * 0.00065 * eyeWaveY);
            eyeVibZ = (float)(amp * 0.00025 * waveZ);
            eyeVibPitch = (float)(amp * 0.00035 * eyeWaveY);
            eyeVibRoll = (float)(amp * 0.00045 * eyeWaveX);
        }

        // 2. G-induced head offset (first-order inertial lag so manoeuvres feel weighted).
        double targetG = double.IsFinite(loadFactorG) ? Math.Clamp(loadFactorG, -4.0, 10.0) : 1.0;
        double targetLat = double.IsFinite(sideslipRad) ? Math.Clamp(sideslipRad / 0.15, -1.0, 1.0) : 0.0;
        if (dt > 0.0)
        {
            float alphaG = (float)(1.0 - Math.Exp(-dt / 0.14));
            float alphaLat = (float)(1.0 - Math.Exp(-dt / 0.16));
            state.FilteredLoadG += ((float)targetG - state.FilteredLoadG) * alphaG;
            state.FilteredLateral += ((float)targetLat - state.FilteredLateral) * alphaLat;
        }

        float deltaG = state.FilteredLoadG - 1.0f;
        float gOffsetY = Math.Clamp(-deltaG * 0.0075f, -MaxPositiveGSinkM, MaxNegativeGLiftM);
        float gOffsetZ = Math.Clamp(deltaG * 0.0022f, -0.006f, 0.010f);
        float gOffsetX = Math.Clamp(-state.FilteredLateral * 0.012f, -MaxLateralHeadShiftM, MaxLateralHeadShiftM);
        float gPitchRad = Math.Clamp(-deltaG * 0.0035f, -0.018f, 0.010f);

        return new PilotLifeOffsets(
            EyeOffsetX: eyeVibX + gOffsetX,
            EyeOffsetY: eyeVibY + gOffsetY,
            EyeOffsetZ: eyeVibZ + gOffsetZ,
            EyePitchRad: eyeVibPitch + gPitchRad,
            EyeRollRad: eyeVibRoll,
            PanelOffsetX: panelVibX,
            PanelOffsetY: panelVibY,
            PanelOffsetZ: panelVibZ);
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
