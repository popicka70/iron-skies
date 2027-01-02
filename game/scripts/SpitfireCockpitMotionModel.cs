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

    // Spec 0038: the mirror is re-rendered only while its glass can be on screen. Its bounding
    // sphere counts as visible up to this angle outside the view frustum, so a head turn that
    // overshoots the pose used for the test still never shows a stale image.
    public const double MirrorFrustumMarginDeg = 5.0;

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
    /// Conservative visibility test of a convex point set (the corners of the mirror glass box)
    /// against a symmetric perspective view frustum (spec 0038 rear-view mirror skip). The
    /// points are in camera space (the camera looks down -Z), packed as x, y, z triples in
    /// <paramref name="cameraSpaceXyz"/>; <paramref name="tanHalfWidth"/> and
    /// <paramref name="tanHalfHeight"/> are the tangents of the horizontal and vertical half
    /// field of view (1 / P[0][0] and 1 / P[1][1] of the projection), each widened by
    /// <paramref name="marginRad"/>. The set is hidden only when every point lies outside the
    /// same side plane; the near and far planes are not tested. Any non-finite input returns
    /// true (render rather than risk a stale image).
    /// </summary>
    public static bool ArePointsInPerspectiveView(
        ReadOnlySpan<double> cameraSpaceXyz, double tanHalfWidth, double tanHalfHeight, double marginRad)
    {
        if (cameraSpaceXyz.Length < 3 || !double.IsFinite(tanHalfWidth) || !double.IsFinite(tanHalfHeight)
            || !double.IsFinite(marginRad) || tanHalfWidth <= 0.0 || tanHalfHeight <= 0.0)
        {
            return true;
        }

        const double MaxHalfAngle = Math.PI * 0.5 - 1e-3;
        double halfW = Math.Min(Math.Atan(tanHalfWidth) + Math.Max(0.0, marginRad), MaxHalfAngle);
        double halfH = Math.Min(Math.Atan(tanHalfHeight) + Math.Max(0.0, marginRad), MaxHalfAngle);
        double sinW = Math.Sin(halfW), cosW = Math.Cos(halfW);
        double sinH = Math.Sin(halfH), cosH = Math.Cos(halfH);
        // A point is outside a side plane when its signed distance along the plane's unit
        // normal (+-cos, sin) in the x-z or y-z plane is positive.
        bool allRight = true, allLeft = true, allTop = true, allBottom = true;
        for (int i = 0; i + 2 < cameraSpaceXyz.Length; i += 3)
        {
            double x = cameraSpaceXyz[i], y = cameraSpaceXyz[i + 1], z = cameraSpaceXyz[i + 2];
            if (!double.IsFinite(x) || !double.IsFinite(y) || !double.IsFinite(z))
            {
                return true;
            }
            allRight &= x * cosW + z * sinW > 0.0;
            allLeft &= -x * cosW + z * sinW > 0.0;
            allTop &= y * cosH + z * sinH > 0.0;
            allBottom &= -y * cosH + z * sinH > 0.0;
        }
        return !(allRight || allLeft || allTop || allBottom);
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

    // -------------------------------------------------------------------------
    // Fleet-wide historically authentic night cockpit illumination (spec 0016)
    // -------------------------------------------------------------------------

    // Smooth twilight-to-night ramp: strictly 0.0 at/above +5 deg (100% midday
    // invariant) and smoothly reaches 1.0 at/below -6 deg (full civil twilight -> night).
    public const float NightLightingStartElevationDeg = 5.0f;
    public const float NightLightingFullElevationDeg = -6.0f;

    /// <summary>Canonical list of all 26 flyable hero cockpit aircraft IDs.</summary>
    public static readonly string[] AllFleetAircraftIds =
    [
        // RAF / Entente (14)
        "hurricane-mk2b", "il2m3", "spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "typhoon-1b", "tempest-v",
        "mosquito-fb6", "lancaster-b1", "halifax-b3", "wellington-bx",
        "nieuport-17", "sopwith-triplane", "sopwith-camel",
        // USAAF (11)
        "p51d-25", "p47b", "p47d-25", "p38j", "p39q", "a20g", "b25j", "b26b", "b17g", "b24j", "c47",
        // Luftwaffe / Imperial German Air Service (18) + IJN (1)
        "bf109-f2", "bf109-g6", "bf109-k4", "fw190-a8", "fw190-d9", "bf110-g4",
        "hs129", "ju87d", "ju88-a4", "he111-h16", "he177", "ju52-3m", "me262-a1a", "ar234-b2", "ho229-v3", "me163-b1a",
        "fokker-dr1", "albatros-dva", "a6m2", "a6m5", "d3a1", "g4m1", "cr42", "ki43", "mc202", "sm79",
        // VVS (11 — il2m3 listed above)
        "la5fn", "la7", "yak1", "yak9", "yak3", "i16", "pe2", "po2", "tu2", "il4",
    ];

    public enum CockpitLightingNation
    {
        Raf = 0,
        UsaAf = 1,
        Luftwaffe = 2,
        Vvs = 3,
    }

    public readonly record struct NightRgb(float R, float G, float B)
    {
        public static NightRgb Lerp(NightRgb a, NightRgb b, float t)
        {
            float u = Math.Clamp(t, 0.0f, 1.0f);
            return new NightRgb(
                a.R + (b.R - a.R) * u,
                a.G + (b.G - a.G) * u,
                a.B + (b.B - a.B) * u);
        }
    }

    public readonly record struct CockpitNightLightingProfile(
        CockpitLightingNation Nation,
        NightRgb FloodColor,
        float FloodMaxEnergy,
        NightRgb DialLumeColor,
        float DialLumeMaxEnergy,
        NightRgb NeedleLumeColor,
        float NeedleLumeMaxEnergy,
        NightRgb HorizonLumeColor,
        float HorizonLumeMaxEnergy,
        NightRgb NightBounceTint,
        float ReflectorNightDimMax);

    public readonly record struct CockpitLightPlacement(
        float BounceX,
        float BounceY,
        float BounceZ,
        float BounceRange,
        float FloodX,
        float FloodY,
        float FloodZ,
        float FloodRange,
        float FloodAttenuation,
        float FloodEnergyScale,
        float FloodTargetX,
        float FloodTargetY,
        float FloodTargetZ,
        float FloodSpotAngleDeg,
        float FloodSpotAttenuation);

    public readonly record struct CockpitNightLightingState(
        float NightFactor,
        NightRgb BounceColor,
        float BounceEnergy,
        bool FloodVisible,
        NightRgb FloodColor,
        float FloodEnergy,
        bool LumeEnabled,
        NightRgb DialLumeColor,
        float DialLumeEnergy,
        NightRgb NeedleLumeColor,
        float NeedleLumeEnergy,
        NightRgb HorizonLumeColor,
        float HorizonLumeEnergy,
        float ReflectorTransparency);

    // RAF: dark-adaptation-safe crimson/amber-red instrument flood + pale green-white
    // radium-luminous dial graduations & pointers (Air Ministry night-ops standard).
    private static readonly CockpitNightLightingProfile RafNightProfile = new(
        Nation: CockpitLightingNation.Raf,
        FloodColor: new NightRgb(0.95f, 0.25f, 0.12f),
        FloodMaxEnergy: 0.44f,
        DialLumeColor: new NightRgb(0.76f, 0.96f, 0.78f),
        DialLumeMaxEnergy: 0.92f,
        NeedleLumeColor: new NightRgb(0.80f, 0.98f, 0.80f),
        NeedleLumeMaxEnergy: 0.58f,
        HorizonLumeColor: new NightRgb(0.76f, 0.95f, 0.76f),
        HorizonLumeMaxEnergy: 0.72f,
        NightBounceTint: new NightRgb(0.28f, 0.20f, 0.24f),
        ReflectorNightDimMax: 0.48f);

    // USAAF: warm amber-red indirect cockpit flood + C-5/C-8 UV-excited yellow-green
    // fluorescent (AN-L-1) dial markings & pointers.
    private static readonly CockpitNightLightingProfile UsaAfNightProfile = new(
        Nation: CockpitLightingNation.UsaAf,
        FloodColor: new NightRgb(0.96f, 0.36f, 0.14f),
        FloodMaxEnergy: 0.46f,
        DialLumeColor: new NightRgb(0.82f, 0.98f, 0.36f),
        DialLumeMaxEnergy: 0.92f,
        NeedleLumeColor: new NightRgb(0.86f, 1.00f, 0.42f),
        NeedleLumeMaxEnergy: 0.58f,
        HorizonLumeColor: new NightRgb(0.80f, 0.96f, 0.38f),
        HorizonLumeMaxEnergy: 0.72f,
        NightBounceTint: new NightRgb(0.30f, 0.22f, 0.22f),
        ReflectorNightDimMax: 0.48f);

    // Luftwaffe: Fl 32270 UV-A Schwarzlicht cool violet/slate panel flood + crisp
    // pale-green / amber-green luminescent Leuchtfarbe (Fliegernorm) numerals & pointers.
    private static readonly CockpitNightLightingProfile LuftwaffeNightProfile = new(
        Nation: CockpitLightingNation.Luftwaffe,
        FloodColor: new NightRgb(0.46f, 0.44f, 0.80f),
        FloodMaxEnergy: 0.46f,
        DialLumeColor: new NightRgb(0.68f, 0.98f, 0.60f),
        DialLumeMaxEnergy: 0.96f,
        NeedleLumeColor: new NightRgb(0.76f, 1.00f, 0.64f),
        NeedleLumeMaxEnergy: 0.62f,
        HorizonLumeColor: new NightRgb(0.68f, 0.96f, 0.60f),
        HorizonLumeMaxEnergy: 0.74f,
        NightBounceTint: new NightRgb(0.22f, 0.26f, 0.40f),
        ReflectorNightDimMax: 0.48f);

    // VVS (Soviet Air Forces): cool blue-white / ultraviolet-excited cyan-green phosphor
    // instrument flood & dial luminescence (UL-2 / UF cockpit lamps; Spec 0115).
    private static readonly CockpitNightLightingProfile VvsNightProfile = new(
        Nation: CockpitLightingNation.Vvs,
        FloodColor: new NightRgb(0.42f, 0.72f, 0.94f),
        FloodMaxEnergy: 0.44f,
        DialLumeColor: new NightRgb(0.48f, 0.96f, 0.86f),
        DialLumeMaxEnergy: 0.94f,
        NeedleLumeColor: new NightRgb(0.56f, 1.00f, 0.90f),
        NeedleLumeMaxEnergy: 0.60f,
        HorizonLumeColor: new NightRgb(0.50f, 0.95f, 0.84f),
        HorizonLumeMaxEnergy: 0.72f,
        NightBounceTint: new NightRgb(0.18f, 0.30f, 0.38f),
        ReflectorNightDimMax: 0.48f);

    /// <summary>Maps a fleet aircraft ID to its historical cockpit lighting nation.</summary>
    public static CockpitLightingNation GetNightLightingNation(string? aircraftId) =>
        aircraftId switch
        {
            "hurricane-mk2b" or "spitfire-mk2a" or "spitfire-mk9" or "spitfire-mk14" or "typhoon-1b" or "tempest-v"
                or "mosquito-fb6" or "lancaster-b1" or "halifax-b3" or "wellington-bx"
                or "nieuport-17" or "sopwith-triplane" or "sopwith-camel"
                => CockpitLightingNation.Raf,
            "p51d-25" or "p47b" or "p47d-25" or "p38j" or "p39q" or "a20g" or "b25j" or "b26b"
                or "b17g" or "b24j" or "c47"
                => CockpitLightingNation.UsaAf,
            "bf109-f2" or "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9" or "bf110-g4"
                or "hs129" or "ju87d" or "ju88-a4" or "he111-h16" or "he177" or "ju52-3m" or "me262-a1a" or "ar234-b2" or "ho229-v3" or "me163-b1a"
                or "fokker-dr1" or "albatros-dva" or "a6m2" or "a6m5" or "d3a1" or "g4m1" or "cr42" or "ki43" or "mc202" or "sm79"
                => CockpitLightingNation.Luftwaffe,
            "la5fn" or "la7" or "yak1" or "yak9" or "yak3" or "i16" or "il2m3" or "pe2" or "po2" or "tu2" or "il4"
                => CockpitLightingNation.Vvs,
            _ => CockpitLightingNation.Raf,
        };

    /// <summary>Returns the historically calibrated night cockpit lighting profile for a nation.</summary>
    public static CockpitNightLightingProfile GetNightLightingProfile(CockpitLightingNation nation) =>
        nation switch
        {
            CockpitLightingNation.UsaAf => UsaAfNightProfile,
            CockpitLightingNation.Luftwaffe => LuftwaffeNightProfile,
            CockpitLightingNation.Vvs => VvsNightProfile,
            _ => RafNightProfile,
        };

    /// <summary>Returns the historically calibrated night cockpit lighting profile for an aircraft.</summary>
    public static CockpitNightLightingProfile GetNightLightingProfile(string? aircraftId) =>
        GetNightLightingProfile(GetNightLightingNation(aircraftId));

    /// <summary>
    /// Smooth C1 monotonic twilight-to-night ramp: strictly 0.0 for sun elevation &gt;= +5 deg
    /// (preserving midday renders bit-for-bit) and 1.0 at/below -6 deg (full night ops).
    /// </summary>
    public static float ComputeNightLightingFactor(float sunElevationDegrees)
    {
        if (!float.IsFinite(sunElevationDegrees) || sunElevationDegrees >= NightLightingStartElevationDeg)
        {
            return 0.0f;
        }
        if (sunElevationDegrees <= NightLightingFullElevationDeg)
        {
            return 1.0f;
        }
        float t = (NightLightingStartElevationDeg - sunElevationDegrees)
            / (NightLightingStartElevationDeg - NightLightingFullElevationDeg);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Returns the hero cockpit pilot-eye datum (Godot local metres: +X starboard, +Y up, -Z forward)
    /// for every aircraft in the 26-type fleet. This is the only eye table: the single-player and
    /// multiplayer cockpit cameras (<see cref="GetPilotEyeDatum"/>), <c>FighterCockpit</c>, the
    /// Spitfire/Tempest rigs and the gallery all read it. Python mirrors
    /// (<c>tools/measure_windscreen_geometry.py</c>, <c>tools/blender/cockpit_card_audit.py</c>,
    /// <c>art/aircraft/*/cockpit_geometry.toml</c>) are pinned by <c>tests/python/test_hero_eye_datum.py</c>.
    /// </summary>
    public static (float X, float Y, float Z) GetHeroPilotEyeDatum(string? aircraftId) =>
        aircraftId switch
        {
            // Fw 190: the eye sits just above the cowling crown (A-8 y 0.758 m, D-9 y 0.778 m), so
            // the bare crown grazes the level boreline and the 50 mm armoured glass drops it
            // 1.1-1.3 deg below the Revi 16 B / EZ 42 reticle (docs/research/armored-windscreen-refraction.md §3).
            "fw190-a8" => (0.0f, 0.762f, 0.05f),
            "fw190-d9" => (0.0f, 0.783f, 0.20f),
            // Spitfire IX: on the reflector centre (was 0.720), so the reticle ring clears the
            // windscreen deck fairing; Spitfire XIV: shifted forward (+0.255 m) & lowered to match lowered sill.
            "hurricane-mk2b" => (0.0f, 0.920f, 0.02f),
            "yak1" => (0.0f, 0.720f, 0.520f),
            "yak9" => (0.0f, 0.720f, 0.400f),
            "il2m3" => (0.0f, 0.900f, 0.740f),
            "spitfire-mk2a" => (0.0f, 0.731f, 0.05f),
            "spitfire-mk9" => (0.0f, 0.731f, 0.05f),
            "spitfire-mk14" => (0.0f, 0.680f, -0.205f),
            // P-51D: seated with the back of the head ~2.5 cm off the headrest pad (Y=0.325), near
            // the bubble canopy apex (Y=0.50); clears K-14A occlusion over Horizon/Boost/Compass,
            // fits all three dial rows inside 72 deg Normal FOV, and keeps extended see-through at 0.0 deg^2
            // (stations in art/aircraft/p51d-25/cockpit_geometry.toml).
            "p51d-25" => (0.0f, 0.595f, -0.540f),
            "p47b" => (0.0f, 1.015f, 1.020f),
            "p47d-25" => (0.0f, 0.305f, 0.140f),
            "typhoon-1b" => (0.0f, 0.660f, -0.450f),
            "tempest-v" => (0.0f, 0.737f, -0.02f),
            // Me 262: under the peak teardrop crown (Z=0.855 at Y=-0.44), aligned to stepped panel.
            "me262-a1a" => (0.0f, 0.720f, 0.44f),
            "ho229-v3" => (0.0f, 0.90f, -2.50f),
            "me163-b1a" => (0.0f, 0.70f, -0.88f),
            "p38j" => (0.0f, 0.740f, -0.08f),
            "p39q" => (0.0f, 0.635f, -0.160f),
            // Mosquito: centered cleanly on seat datum (-0.238); widened flat windscreen clears port mullion by >=110 mm.
            "mosquito-fb6" => (-0.238f, 0.820f, -0.905f),
            "bf110-g4" => (0.0f, 0.905f, -1.040f),
            "hs129" => (0.0f, 0.735f, -0.850f),
            "ju87d" => (0.0f, 0.935f, 0.450f),
            "po2" => (0.0f, 0.720f, 0.140f),
            "fokker-dr1" => (0.0f, 0.720f, 0.730f),
            "albatros-dva" => (0.0f, 0.775f, 0.890f),
            "nieuport-17" => (0.0f, 0.715f, 0.450f),
            "sopwith-triplane" => (0.0f, 0.675f, 0.520f),
            "sopwith-camel" => (0.0f, 0.770f, 0.460f),
            "ar234-b2" => (0.0f, 0.220f, -3.500f),
            "a20g" => (0.0f, 1.120f, -1.900f),
            "ju88-a4" => (-0.220f, 1.815f, -2.080f),
            "b25j" => (-0.270f, 1.135f, -2.550f),
            "b26b" => (-0.270f, 0.840f, -3.170f),
            "he111-h16" => (-0.285f, 0.715f, -2.260f),
            "c47" => (-0.340f, 1.220f, -4.480f),
            "b17g" => (-0.420f, 0.345f, -2.250f),
            "b24j" => (-0.410f, 1.080f, -3.400f),
            "lancaster-b1" => (-0.340f, 1.445f, -3.860f),
            "halifax-b3" => (-0.300f, 1.120f, -4.300f),
            "wellington-bx" => (-0.310f, 0.450f, -5.920f),
            "ju52-3m" => (-0.310f, 1.290f, -2.160f),
            "la5fn" => (0.0f, 0.785f, 1.160f),
            "la7" => (0.0f, 0.765f, 1.080f),
            "yak3" => (0.0f, 0.680f, 0.295f),
            "i16" => (0.0f, 0.765f, 1.340f),
            "pe2" => (0.000f, 1.045f, -2.080f),
            "il4" => (0.000f, 1.380f, -0.920f),
            "tu2" => (0.000f, 0.855f, -2.240f),
            "a6m2" => (0.000f, 0.790f, 0.320f),
            "a6m5" => (0.000f, 0.815f, 0.560f),
            "d3a1" => (0.000f, 0.765f, 0.340f),
            "g4m1" => (-0.360f, 1.360f, -2.720f),
            "cr42" => (0.000f, 0.873f, 1.560f),
            "ki43" => (0.000f, 0.835f, 0.600f),
            "mc202" => (0.000f, 0.855f, 0.840f),
            "sm79" => (-0.200f, 1.075f, -1.040f),
            "he177" => (-0.280f, 0.220f, -6.980f),
            _ => (0.0f, 0.720f, 0.05f),
        };

    /// <summary>
    /// Cockpit camera eye datum (same frame as <see cref="GetHeroPilotEyeDatum"/>): the hero datum
    /// when the detailed cockpit is shown, otherwise the legacy fallback eye (<c>--legacy-cockpit</c>,
    /// headless runs, a cockpit GLB that failed to load, Tier B types without an interior). Shared
    /// by <c>Main.UpdateCamera</c> and <c>MultiplayerMain</c> so single player and multiplayer
    /// cannot drift apart.
    /// </summary>
    public static (float X, float Y, float Z) GetPilotEyeDatum(string? aircraftId, bool heroCockpit) =>
        heroCockpit ? GetHeroPilotEyeDatum(aircraftId) : aircraftId switch
        {
            // Tier B has no interior. Place the fallback eye just ahead of the opaque glazing.
            "b24j" => (0.0f, 1.39f, -4.35f),
            "halifax-b3" => (0.0f, 1.37f, -5.14f),
            "mosquito-fb6" => (-0.24f, 0.87f, -1.17f),
            // Ar 234 B-2: the glazed nose cockpit sits ~3.55 m ahead of the CoG.
            "ar234-b2" => (0.0f, 0.55f, -3.55f),
            // Me 262 A-1a fallback tub sits under the low canopy ~0.55 m aft of the CoG. The canopy
            // top there is +0.845 m and the sill +0.62 m, so the eye sits +0.76 m (0.09 m under
            // the glass, above the panel top +0.655 m).
            "me262-a1a" => (0.0f, 0.76f, 0.55f),
            // Retain the original P-38 eye for fallback and A/B runs.
            "p38j" => (0.0f, 0.70f, -0.25f),
            "p39q" => (0.0f, 0.635f, -0.160f),
            "p47b" => (0.0f, 1.015f, 1.020f),
            "la5fn" => (0.0f, 0.785f, 1.160f),
            "la7" => (0.0f, 0.765f, 1.080f),
            _ => (0.0f, 0.72f, -0.05f),
        };

    /// <summary>
    /// The cockpit lamps are stand-ins for indirect light and must not shine on canopy glass
    /// (<c>HoodPane</c>, <c>QuarterPanes</c>, <c>RearArmourPane</c>, ...): its clear coat mirrors
    /// the lamp itself as a white spot in the pilot's view.
    /// </summary>
    public static bool IsLitByCockpitLamps(string meshName) =>
        !meshName.EndsWith("Pane", StringComparison.Ordinal) && !meshName.EndsWith("Panes", StringComparison.Ordinal);

    /// <summary>
    /// Computes sky-bounce and night-flood light positions and radii anchored to the actual
    /// flight deck eye datum. Preserves exact midday bounce coordinates and ranges on
    /// <c>spitfire-mk9</c> and single-seat fighters while fixing forward-station multi-engine,
    /// jet, bomber, and transport flight decks with appropriately widened radii (2.4-3.2 m).
    /// </summary>
    public static CockpitLightPlacement ComputeLightPlacement(
        string? aircraftId,
        float eyeX,
        float eyeY,
        float eyeZ)
    {
        float ex = float.IsFinite(eyeX) ? eyeX : 0.0f;
        float ey = float.IsFinite(eyeY) ? eyeY : 0.72f;
        float ez = float.IsFinite(eyeZ) ? eyeZ : 0.05f;

        switch (aircraftId)
        {
            case "spitfire-mk2a":
            case "spitfire-mk9":
                return new CockpitLightPlacement(
                    BounceX: 0.0f, BounceY: 0.58f, BounceZ: -0.08f, BounceRange: 1.60f,
                    FloodX: 0.0f, FloodY: 0.54f, FloodZ: -0.14f, FloodRange: 1.45f,
                    FloodAttenuation: 1.35f, FloodEnergyScale: 1.05f,
                    FloodTargetX: 0.0f, FloodTargetY: 0.22f, FloodTargetZ: -0.58f,
                    FloodSpotAngleDeg: 54.0f, FloodSpotAttenuation: 1.75f);

            case "p51d-25":
                // The panel stands 0.74 m ahead of the seated eye, under the windscreen: the light that enters
                // there comes from above and ahead of the pilot, so the bounce lamp stands ahead too.
                // The flood lamp stays anchored under the K-14A; behind it, it lit the back of the sight.
                return new CockpitLightPlacement(
                    BounceX: 0.0f, BounceY: ey + 0.075f, BounceZ: ez - 0.245f, BounceRange: 1.55f,
                    FloodX: ex, FloodY: ey - 0.27f, FloodZ: ez - 0.435f, FloodRange: 1.55f,
                    FloodAttenuation: 1.25f, FloodEnergyScale: 1.05f,
                    FloodTargetX: ex, FloodTargetY: ey - 0.44f, FloodTargetZ: ez - 0.745f,
                    FloodSpotAngleDeg: 55.0f, FloodSpotAttenuation: 1.72f);

            case "spitfire-mk14":
            case "p47b":
            case "p47d-25":
            case "la5fn":
            case "la7":
            case "yak1":
            case "yak9":
            case "yak3":
            case "i16":
            case "a6m2":
            case "a6m5":
            case "d3a1":
            case "cr42":
            case "ki43":
            case "mc202":
            case "il2m3":
                return new CockpitLightPlacement(
                    BounceX: 0.0f, BounceY: ey + 0.075f, BounceZ: ez + 0.12f, BounceRange: 1.55f,
                    FloodX: ex, FloodY: ey - 0.17f, FloodZ: ez - 0.18f, FloodRange: 1.55f,
                    FloodAttenuation: 1.25f, FloodEnergyScale: 1.05f,
                    FloodTargetX: ex, FloodTargetY: ey - 0.49f, FloodTargetZ: ez - 0.62f,
                    FloodSpotAngleDeg: 55.0f, FloodSpotAttenuation: 1.72f);

            case "tempest-v":
                return new CockpitLightPlacement(
                    BounceX: 0.0f, BounceY: 0.83f, BounceZ: 0.17f, BounceRange: 1.55f,
                    FloodX: ex, FloodY: ey - 0.17f, FloodZ: ez - 0.18f, FloodRange: 1.55f,
                    FloodAttenuation: 1.25f, FloodEnergyScale: 1.05f,
                    FloodTargetX: ex, FloodTargetY: ey - 0.49f, FloodTargetZ: ez - 0.62f,
                    FloodSpotAngleDeg: 55.0f, FloodSpotAttenuation: 1.72f);

            case "bf109-f2":
            case "bf109-g6":
            case "bf109-k4":
            case "fw190-a8":
            case "fw190-d9":
            case "hurricane-mk2b":
            case null:
            case "":
                return new CockpitLightPlacement(
                    BounceX: 0.0f, BounceY: 0.83f, BounceZ: 0.17f, BounceRange: 1.55f,
                    FloodX: ex, FloodY: ey - 0.17f, FloodZ: ez - 0.18f, FloodRange: 1.55f,
                    FloodAttenuation: 1.25f, FloodEnergyScale: 1.05f,
                    FloodTargetX: ex, FloodTargetY: ey - 0.49f, FloodTargetZ: ez - 0.62f,
                    FloodSpotAngleDeg: 55.0f, FloodSpotAttenuation: 1.72f);

            // Centerline jets, twins & tandem night-fighters (pilot on x = 0, forward/aft station)
            case "typhoon-1b":
            case "me262-a1a":
            case "ho229-v3":
            case "me163-b1a":
            case "p38j":
            case "p39q":
            case "bf110-g4":
            case "hs129":
            case "ju87d":
            case "ar234-b2":
            case "a20g":
            case "pe2":
            case "po2":
            case "fokker-dr1":
            case "albatros-dva":
            case "nieuport-17":
            case "sopwith-triplane":
            case "sopwith-camel":
            case "il4":
            case "tu2":
                return new CockpitLightPlacement(
                    BounceX: ex, BounceY: ey + 0.11f, BounceZ: ez + 0.12f, BounceRange: 2.00f,
                    FloodX: ex, FloodY: ey - 0.16f, FloodZ: ez - 0.20f, FloodRange: 2.05f,
                    FloodAttenuation: 1.12f, FloodEnergyScale: 1.18f,
                    FloodTargetX: ex, FloodTargetY: ey - 0.48f, FloodTargetZ: ez - 0.66f,
                    FloodSpotAngleDeg: 58.0f, FloodSpotAttenuation: 1.65f);

            // Side-by-side medium twins: shift inboard slightly so panel, pedestal & co-pilot gauges light evenly
            case "mosquito-fb6":
            case "wellington-bx":
            case "ju88-a4":
            case "he111-h16":
            case "b25j":
            case "b26b":
            {
                float deckX = ex * 0.35f;
                return new CockpitLightPlacement(
                    BounceX: deckX, BounceY: ey + 0.12f, BounceZ: ez + 0.08f, BounceRange: 2.60f,
                    FloodX: deckX, FloodY: ey - 0.12f, FloodZ: ez - 0.16f, FloodRange: 2.70f,
                    FloodAttenuation: 0.95f, FloodEnergyScale: 1.42f,
                    FloodTargetX: deckX, FloodTargetY: ey - 0.46f, FloodTargetZ: ez - 0.64f,
                    FloodSpotAngleDeg: 62.0f, FloodSpotAttenuation: 1.58f);
            }

            // Wide multi-engine heavy bombers & transports: full 3.1-3.2 m radius covering pilot panel,
            // centre throttle quadrant, quad/tri engine clusters, and starboard co-pilot instruments.
            case "b17g":
            case "b24j":
            case "lancaster-b1":
            case "halifax-b3":
            case "he177":
            case "g4m1":
            case "c47":
            case "ju52-3m":
            case "sm79":
            {
                float deckX = ex * 0.35f;
                return new CockpitLightPlacement(
                    BounceX: deckX, BounceY: ey + 0.14f, BounceZ: ez + 0.08f, BounceRange: 3.10f,
                    FloodX: deckX, FloodY: ey - 0.12f, FloodZ: ez - 0.14f, FloodRange: 3.20f,
                    FloodAttenuation: 0.88f, FloodEnergyScale: 1.65f,
                    FloodTargetX: deckX, FloodTargetY: ey - 0.48f, FloodTargetZ: ez - 0.62f,
                    FloodSpotAngleDeg: 64.0f, FloodSpotAttenuation: 1.55f);
            }

            default:
                return new CockpitLightPlacement(
                    BounceX: ex, BounceY: ey + 0.11f, BounceZ: ez + 0.12f, BounceRange: 1.90f,
                    FloodX: ex, FloodY: ey - 0.15f, FloodZ: ez - 0.18f, FloodRange: 1.95f,
                    FloodAttenuation: 1.10f, FloodEnergyScale: 1.05f,
                    FloodTargetX: ex, FloodTargetY: ey - 0.47f, FloodTargetZ: ez - 0.64f,
                    FloodSpotAngleDeg: 56.0f, FloodSpotAttenuation: 1.68f);
        }
    }

    /// <summary>
    /// Evaluates the instantaneous cockpit bounce, flood, instrument luminescence, horizon-ball
    /// glow, and reflector-sight dimming state from solar elevation. Allocation-free and strictly
    /// zero-night-effect for solar elevation &gt;= <see cref="NightLightingStartElevationDeg"/>.
    /// </summary>
    public static CockpitNightLightingState EvaluateNightLighting(
        in CockpitNightLightingProfile profile,
        float sunElevationDegrees,
        NightRgb dayBounceColor,
        float dayBounceEnergy,
        float floodEnergyScale = 1.0f)
    {
        float safeDayEnergy = float.IsFinite(dayBounceEnergy) && dayBounceEnergy >= 0.0f ? dayBounceEnergy : 0.0f;
        float nightFactor = ComputeNightLightingFactor(sunElevationDegrees);
        if (nightFactor <= 0.0f)
        {
            return new CockpitNightLightingState(
                NightFactor: 0.0f,
                BounceColor: dayBounceColor,
                BounceEnergy: safeDayEnergy,
                FloodVisible: false,
                FloodColor: profile.FloodColor,
                FloodEnergy: 0.0f,
                LumeEnabled: false,
                DialLumeColor: profile.DialLumeColor,
                DialLumeEnergy: 0.0f,
                NeedleLumeColor: profile.NeedleLumeColor,
                NeedleLumeEnergy: 0.0f,
                HorizonLumeColor: profile.HorizonLumeColor,
                HorizonLumeEnergy: 0.0f,
                ReflectorTransparency: 0.0f);
        }

        float scale = float.IsFinite(floodEnergyScale) ? Math.Clamp(floodEnergyScale, 0.25f, 2.0f) : 1.0f;
        NightRgb bounceColor = NightRgb.Lerp(dayBounceColor, profile.NightBounceTint, nightFactor);
        float nightBounceFloor = Math.Min(safeDayEnergy, Math.Max(0.045f, safeDayEnergy * 0.24f));
        float bounceEnergy = safeDayEnergy + (nightBounceFloor - safeDayEnergy) * nightFactor;

        return new CockpitNightLightingState(
            NightFactor: nightFactor,
            BounceColor: bounceColor,
            BounceEnergy: bounceEnergy,
            FloodVisible: true,
            FloodColor: profile.FloodColor,
            FloodEnergy: profile.FloodMaxEnergy * scale * nightFactor,
            LumeEnabled: true,
            DialLumeColor: profile.DialLumeColor,
            DialLumeEnergy: profile.DialLumeMaxEnergy * nightFactor,
            NeedleLumeColor: profile.NeedleLumeColor,
            NeedleLumeEnergy: profile.NeedleLumeMaxEnergy * nightFactor,
            HorizonLumeColor: profile.HorizonLumeColor,
            HorizonLumeEnergy: profile.HorizonLumeMaxEnergy * nightFactor,
            ReflectorTransparency: Math.Clamp(profile.ReflectorNightDimMax * nightFactor, 0.0f, 0.75f));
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

/// <summary>Which streamed structures the Spitfire rear-view mirror draws (spec 0038).</summary>
public enum MirrorStructures
{
    /// <summary>Instanced building cells and merged blocks (the full city; legacy).</summary>
    All,
    /// <summary>Instanced building cells and their networks, out to the 4-6 km hand-over (default).</summary>
    NearCells,
    /// <summary>No streamed structures (landmarks, terrain, forests and aircraft only).</summary>
    None,
}

/// <summary>
/// What each rear-view mirror re-render draws, from <c>--mirror-exp a,b,...</c> (spec 0038).
/// Default: lite environment, unshadowed sun copy, near building cells without the merged
/// blocks. Tokens: <c>legacy</c> (full-world mirror), <c>full-env</c>, <c>shadow</c>,
/// <c>structures</c> (cells and blocks), <c>no-structures</c>, <c>every</c> (re-render every
/// visible frame), <c>gpu</c> (log the mirror viewport's render time), <c>far=&lt;m&gt;</c>,
/// <c>lod=&lt;px&gt;</c>. Engine-free so the parsing is unit-tested.
/// </summary>
public readonly record struct MirrorOptions(
    bool LiteEnvironment, bool UnshadowedSun, MirrorStructures Structures,
    bool Every, bool GpuStats, float Far, float Lod)
{
    public static readonly MirrorOptions Default =
        new(true, true, MirrorStructures.NearCells, false, false, 0.0f, 0.0f);

    /// <summary>Parses the value after <c>--mirror-exp</c> in <paramref name="args"/>; unknown tokens are returned.</summary>
    public static MirrorOptions Parse(string[] args, out string? unknown)
    {
        unknown = null;
        int i = Array.IndexOf(args, "--mirror-exp");
        if (i < 0 || i + 1 >= args.Length)
        {
            return Default;
        }
        MirrorOptions o = Default;
        foreach (string raw in args[i + 1].Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            if (raw == "legacy") o = o with { LiteEnvironment = false, UnshadowedSun = false, Structures = MirrorStructures.All };
            else if (raw == "full-env") o = o with { LiteEnvironment = false };
            else if (raw == "shadow") o = o with { UnshadowedSun = false };
            else if (raw == "structures") o = o with { Structures = MirrorStructures.All };
            else if (raw == "no-structures") o = o with { Structures = MirrorStructures.None };
            else if (raw == "every") o = o with { Every = true };
            else if (raw == "gpu") o = o with { GpuStats = true };
            else if (raw.StartsWith("far=", StringComparison.Ordinal)
                && float.TryParse(raw.AsSpan(4), System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out float f)) o = o with { Far = f };
            else if (raw.StartsWith("lod=", StringComparison.Ordinal)
                && float.TryParse(raw.AsSpan(4), System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out float l)) o = o with { Lod = l };
            else unknown = unknown is null ? raw : unknown + "," + raw;
        }
        return o;
    }
}
