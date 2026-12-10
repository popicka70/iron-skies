using System;

namespace IronSkies.Game;

/// <summary>
/// Pure-math exterior animation kinematics for the showcase Supermarine Spitfire LF Mk IX.
/// Engine-free (no Godot dependency) and allocation-free so every surface, gear, canopy,
/// and radiator-flap mapping can be unit-tested directly alongside the flight model.
/// </summary>
public static class SpitfireExteriorMotionModel
{
    // -----------------------------------------------------------------------
    // Authoritative Spitfire LF Mk IX travel limits (A.P. 1565J & Supermarine rigging)
    // -----------------------------------------------------------------------

    // All-metal Frise differential ailerons: +26 deg trailing-edge UP, -18 deg DOWN
    // (differential throw counteracts adverse yaw during roll entry).
    public const float AileronUpMaxDeg = 26.0f;
    public const float AileronDownMaxDeg = 18.0f;

    // Fabric-covered horn-balanced elevators: +28 deg UP, -23 deg DOWN.
    public const float ElevatorUpMaxDeg = 28.0f;
    public const float ElevatorDownMaxDeg = 23.0f;

    // Fabric-covered horn-balanced rudder: +/-28 deg left/right about vertical rudder post.
    public const float RudderMaxDeg = 28.0f;

    // Pneumatic two-position split flaps (A.P. 1565J Part I §16): UP (0 deg) or full DOWN (85 deg).
    public const float SplitFlapMaxDeg = 85.0f;

    // Hydraulic outward-up main undercarriage retraction (A.P. 1565J Part I §§13-14;
    // real hydraulic pump cycle ~6-10 s, synchronised here to sim.GearPosition so exterior
    // legs/wheels/fairings match the cockpit UP/DOWN lamps). Standard LF Mk IX tailwheel is FIXED.
    public const float MainGearRetractMaxDeg = 87.5f;
    public const double GearLockedUpThreshold = SpitfireCockpitMotionModel.GearLockedUpThreshold;
    public const double GearLockedDownThreshold = SpitfireCockpitMotionModel.GearLockedDownThreshold;
    // Subtle realistic Spitfire hydraulic line stagger (~3.5% mid-transit lead on port leg;
    // both legs are strictly locked at 0 deg when DOWN >= 0.99 and 84 deg when UP <= 0.01).
    public const double MainGearPortLeadFraction = 0.035;

    // Bulged sliding canopy hood travel along external fuselage rails (measured on MH434:
    // +0.52 m aft in Godot +Z clears the rear cockpit sill while stopping 2.9 cm ahead of the
    // dorsal aerial mast and riding 4.7-5.7 cm clear above the aft turtledeck spine).
    public const float CanopySlideMaxM = 0.52f;
    public const double CanopySlideDurationSec = 1.2;
    public const double CanopyAutoOpenMaxSpeedMs = 14.0;
    public const double CanopyAutoCloseMinSpeedMs = 16.0;
    public const double EngineOffRpmThreshold = 50.0;

    // Merlin 66 automatic pneumatic thermostatic twin underwing radiator exit flaps
    // (A.P. 1565J Part I §§17, 22): thermostat opens flaps by 115 deg C coolant (ramping from
    // 92 deg C); ground/low-speed taxi holds flaps open (0.85) for propwash ground cooling;
    // manual override (> 0.5) can also command extra opening.
    public const float RadiatorFlapMaxDeg = 28.0f;
    public const double RadiatorThermostatStartC = 92.0;
    public const double RadiatorThermostatFullC = 115.0;
    public const double RadiatorGroundMinOpen = 0.85;
    public const double RadiatorGroundMaxSpeedMs = 20.0;

    // -----------------------------------------------------------------------
    // Exact unit 3D hinge axes in Godot local space (+X right, +Y up, -Z forward)
    // fitted directly to the MH434 Spitfire LF Mk IXc leading-edge / trunnion geometry.
    // -----------------------------------------------------------------------

    public readonly record struct Axis3(float X, float Y, float Z);

    // Swept + dihedral wing leading-edge hinge axes (oriented generally +X so positive
    // right-hand rotation moves the aft trailing edge DOWN in Godot space).
    public static readonly Axis3 AileronLeftAxis = new(0.9665f, -0.1028f, 0.2352f);
    public static readonly Axis3 AileronRightAxis = new(0.9665f, 0.1028f, -0.2352f);
    public static readonly Axis3 FlapLeftAxis = new(0.9911f, -0.1141f, 0.0681f);
    public static readonly Axis3 FlapRightAxis = new(0.9911f, 0.1141f, -0.0681f);
    public static readonly Axis3 ElevatorLeftAxis = new(0.9999f, 0.0000f, -0.0131f);
    public static readonly Axis3 ElevatorRightAxis = new(0.9999f, 0.0000f, 0.0131f);
    public static readonly Axis3 RudderAxis = new(0.0f, 1.0f, 0.0f);
    public static readonly Axis3 RadiatorFlapAxis = new(1.0f, 0.0f, 0.0f);

    // Canted Spitfire main-gear pintle trunnion axes (swinging legs outward, slightly aft,
    // and upward into the circular wheel wells at (|x|=1.54, y=1.62) with >=26 mm upper-skin
    // clearance and fairing doors closing flush over the lower-wing leg troughs).
    public static readonly Axis3 MainGearLeftAxis = new(-0.05923f, 0.14808f, -0.98720f);
    public static readonly Axis3 MainGearRightAxis = new(0.05923f, 0.14808f, -0.98720f);

    // Vickers oleo-pneumatic strut compression unit axes in Godot local space (pointing UP
    // into the upper leg cylinder from wheel axle toward trunnion, measured from build_spitfire.py).
    public static readonly Axis3 OleoLeftUpAxis = new(0.1382f, 0.9215f, 0.3629f);
    public static readonly Axis3 OleoRightUpAxis = new(-0.1382f, 0.9215f, 0.3629f);

    // Measured Dunlop tyre outer radii (m) on spitfire-mk9_lod0.glb (7.50x10 main, tailwheel).
    public const float MainTyreRadiusM = 0.3143f;
    public const float TailTyreRadiusM = 0.1298f;
    public const double WheelAirborneSpinDecaySec = 3.5;
    public const double WheelBrakeArrestRatePerSec = 14.0;

    // Vickers main oleo stroke calibration (aircraft.json spring=70,000 N/m, static ~15,000 N
    // / ~0.214 m penetration at 3,357 kg; static mesh sits at 0.0 m offset for runway/gallery
    // parity; airborne droops -0.075 m, hard landing compresses up to +0.115 m -> 0.19 m total).
    public const double OleoStaticReferenceM = 0.214;
    public const double OleoStaticReferenceLoadN = 15_000.0;
    public const float OleoAirborneDroopM = -0.075f;
    public const float OleoMaxCompressUpM = 0.115f;
    public const double OleoRetractFadeMinGear = 0.85;

    // Rotol R12/4F5/4 constant-speed 4-blade propeller (A.P. 1565J Part I §20):
    // 35 deg operational pitch range (fine ~23 deg at 0.7R -> coarse ~58 deg at high J);
    // feathered pitch delta +55 deg if EngineModel.Feathered is set.
    public const float PropFinePitchDeg = 23.0f;
    public const float PropMaxCoarseDeltaDeg = 35.0f;
    public const float PropFeatheredDeltaDeg = 55.0f;
    public const double PropReductionRatio = 0.477;
    public const double PropDiameterM = 3.27;

    public enum CanopyOverrideMode
    {
        Auto = 0,
        ForceOpen = 1,
        ForceClosed = 2,
        FixedFraction = 3,
        SmoothTarget = 4,
    }

    public readonly record struct ControlSurfaceAngles(
        float AileronLeftDeg,
        float AileronRightDeg,
        float ElevatorLeftDeg,
        float ElevatorRightDeg,
        float RudderDeg);

    public readonly record struct MainGearAngles(
        float LeftDeg,
        float RightDeg,
        bool TailWheelVisible);

    public struct CanopyState
    {
        public float OpenFraction;
        public bool Initialized;

        public void Reset(float initialOpen = 0.0f)
        {
            OpenFraction = (float)SanitizeClamp(initialOpen, 0.0, 1.0);
            Initialized = true;
        }
    }

    public struct WheelSpinState
    {
        public float AngleRad;
        public float AngularVelocityRadPerSec;

        public void Reset()
        {
            AngleRad = 0.0f;
            AngularVelocityRadPerSec = 0.0f;
        }
    }

    /// <summary>
    /// Maps read-only flight-model surface deflections (-1..+1) to Godot axis-angle rotations (degrees)
    /// about each surface's real 3D hinge line:
    /// <list type="bullet">
    ///   <item><c>AileronLeftDeg</c>/<c>AileronRightDeg</c>: positive = trailing edge DOWN, negative = UP (Frise differential +26°/-18°).</item>
    ///   <item><c>ElevatorLeftDeg</c>/<c>ElevatorRightDeg</c>: positive = trailing edge DOWN, negative = UP (+28°/-23°).</item>
    ///   <item><c>RudderDeg</c>: positive = trailing edge RIGHT (+X about +Y rudder post, ±28°).</item>
    /// </list>
    /// </summary>
    public static ControlSurfaceAngles ComputeControlSurfacesDeg(
        double elevator,
        double aileron,
        double rudder)
    {
        double e = SanitizeClamp(elevator, -1.0, 1.0);
        double a = SanitizeClamp(aileron, -1.0, 1.0);
        double r = SanitizeClamp(rudder, -1.0, 1.0);

        // Positive aileron (+1) = roll right -> starboard TE UP (-26 deg), port TE DOWN (+18 deg).
        // Negative aileron (-1) = roll left -> port TE UP (-26 deg), starboard TE DOWN (+18 deg).
        float aileronRightDeg = a >= 0.0
            ? (float)(-a * AileronUpMaxDeg)
            : (float)(-a * AileronDownMaxDeg);
        float aileronLeftDeg = a >= 0.0
            ? (float)(a * AileronDownMaxDeg)
            : (float)(a * AileronUpMaxDeg);

        // Positive elevator (+1) = pitch nose UP -> trailing edge UP (-28 deg).
        // Negative elevator (-1) = pitch nose DOWN -> trailing edge DOWN (+23 deg).
        float elevatorDeg = e >= 0.0
            ? (float)(-e * ElevatorUpMaxDeg)
            : (float)(-e * ElevatorDownMaxDeg);

        // Positive rudder (+1) = yaw right -> trailing edge RIGHT (+28 deg about +Y).
        float rudderDeg = (float)(r * RudderMaxDeg);

        return new ControlSurfaceAngles(
            AileronLeftDeg: aileronLeftDeg,
            AileronRightDeg: aileronRightDeg,
            ElevatorLeftDeg: elevatorDeg,
            ElevatorRightDeg: elevatorDeg,
            RudderDeg: rudderDeg);
    }

    /// <summary>
    /// Maps split-flap extension (0 = UP, 1 = DOWN) to Godot hinge rotation (0°..+85° trailing edge down).
    /// </summary>
    public static float ComputeSplitFlapDeg(double flapPosition)
    {
        double f = SanitizeClamp(flapPosition, 0.0, 1.0);
        return (float)(f * SplitFlapMaxDeg);
    }

    /// <summary>
    /// Computes outward-up hydraulic main undercarriage retraction angles (degrees about
    /// <see cref="MainGearLeftAxis"/> / <see cref="MainGearRightAxis"/>) from <paramref name="gearPosition"/>
    /// (1 = locked DOWN, 0 = locked UP). Port swings +84°, starboard swings -84° outward-up into the
    /// circular wheel bays. Standard Spitfire LF Mk IX tailwheel is fixed (always visible).
    /// </summary>
    public static MainGearAngles ComputeMainGearRetractionDeg(double gearPosition)
    {
        double g = SanitizeClamp(gearPosition, 0.0, 1.0);
        if (g >= GearLockedDownThreshold)
        {
            return new MainGearAngles(LeftDeg: 0.0f, RightDeg: 0.0f, TailWheelVisible: true);
        }
        if (g <= GearLockedUpThreshold)
        {
            return new MainGearAngles(
                LeftDeg: MainGearRetractMaxDeg,
                RightDeg: -MainGearRetractMaxDeg,
                TailWheelVisible: true);
        }

        double retract = (GearLockedDownThreshold - g) / (GearLockedDownThreshold - GearLockedUpThreshold);
        double smooth = SmoothStep(retract);

        // Subtle hydraulic line lead on the port leg during mid-transit (vanishes smoothly at both locks).
        double midEnvelope = 4.0 * retract * (1.0 - retract);
        double leftFrac = Math.Clamp(smooth + MainGearPortLeadFraction * midEnvelope, 0.0, 1.0);
        double rightFrac = Math.Clamp(smooth - 0.5 * MainGearPortLeadFraction * midEnvelope, 0.0, 1.0);

        return new MainGearAngles(
            LeftDeg: (float)(leftFrac * MainGearRetractMaxDeg),
            RightDeg: (float)(-rightFrac * MainGearRetractMaxDeg),
            TailWheelVisible: true);
    }

    /// <summary>
    /// Determines target canopy opening (0 = closed, 1 = slid fully aft) from ground/speed/RPM state
    /// and any explicit CLI override.
    /// </summary>
    public static float ComputeCanopyTargetOpen(
        bool onGround,
        double speedMs,
        double engineRpm,
        float currentOpen,
        CanopyOverrideMode overrideMode,
        float overrideFraction = 0.0f)
    {
        switch (overrideMode)
        {
            case CanopyOverrideMode.ForceOpen:
                return 1.0f;
            case CanopyOverrideMode.ForceClosed:
                return 0.0f;
            case CanopyOverrideMode.FixedFraction:
            case CanopyOverrideMode.SmoothTarget:
                return (float)SanitizeClamp(overrideFraction, 0.0, 1.0);
        }

        if (!onGround)
        {
            return 0.0f;
        }

        double speed = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double rpm = double.IsFinite(engineRpm) ? Math.Max(0.0, engineRpm) : 0.0;
        if (rpm <= EngineOffRpmThreshold)
        {
            return 1.0f;
        }

        // Hysteresis band (14..16 m/s) prevents canopy chatter near taxi/take-off transition.
        if (speed < CanopyAutoOpenMaxSpeedMs)
        {
            return 1.0f;
        }
        if (speed >= CanopyAutoCloseMinSpeedMs)
        {
            return 0.0f;
        }
        return currentOpen >= 0.5f ? 1.0f : 0.0f;
    }

    /// <summary>
    /// Advances the sliding canopy hood along the external rails and returns the Godot +Z aft offset (m).
    /// On the first call (or when <paramref name="deltaSec"/> &lt;= 0) snaps immediately to the target so
    /// initial spawn / screenshot frames never catch a mid-slide artifact unintentionally.
    /// </summary>
    public static float StepCanopySlideOffsetM(
        ref CanopyState state,
        double deltaSec,
        bool onGround,
        double speedMs,
        double engineRpm,
        CanopyOverrideMode overrideMode = CanopyOverrideMode.Auto,
        float overrideFraction = 0.0f)
    {
        float target = ComputeCanopyTargetOpen(
            onGround, speedMs, engineRpm, state.OpenFraction, overrideMode, overrideFraction);

        if (!state.Initialized || !double.IsFinite(deltaSec) || deltaSec <= 0.0
            || (overrideMode != CanopyOverrideMode.Auto && overrideMode != CanopyOverrideMode.SmoothTarget))
        {
            state.Reset(target);
        }
        else
        {
            float maxStep = (float)(Math.Min(deltaSec, 0.25) / CanopySlideDurationSec);
            float diff = target - state.OpenFraction;
            if (Math.Abs(diff) <= maxStep)
            {
                state.OpenFraction = target;
            }
            else
            {
                state.OpenFraction += Math.Sign(diff) * maxStep;
            }
        }

        return state.OpenFraction * CanopySlideMaxM;
    }

    /// <summary>
    /// Computes twin underwing radiator exit flap deflection (0° closed .. +28° trailing edge down)
    /// from the Merlin 66 automatic thermostat (coolant temperature) plus ground cooling and manual override.
    /// </summary>
    public static float ComputeRadiatorFlapDeg(
        double coolantC,
        bool onGround,
        double speedMs,
        double manualRadiator)
    {
        double temp = double.IsFinite(coolantC) ? coolantC : 60.0;
        double thermoOpen = Math.Clamp(
            (temp - RadiatorThermostatStartC) / (RadiatorThermostatFullC - RadiatorThermostatStartC),
            0.0, 1.0);

        double speed = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double groundOpen = onGround && speed < RadiatorGroundMaxSpeedMs ? RadiatorGroundMinOpen : 0.0;

        double radCtrl = SanitizeClamp(manualRadiator, 0.0, 1.0);
        double manualOpen = radCtrl > 0.5 ? (radCtrl - 0.5) * 2.0 : 0.0;

        double opening = Math.Max(thermoOpen, Math.Max(groundOpen, manualOpen));
        return (float)(Math.Clamp(opening, 0.0, 1.0) * RadiatorFlapMaxDeg);
    }

    /// <summary>
    /// Computes Vickers main oleo sliding offset (m along <see cref="OleoLeftUpAxis"/> /
    /// <see cref="OleoRightUpAxis"/>) from read-only simulator gear compression and contact load.
    /// Zero at static runway equilibrium (preserving static ground/Gallery wheel stance),
    /// negative when unloaded/airborne (droop), positive under extra compression, and smoothly
    /// zeroed as the leg retracts into the circular wheel bay so the tyre stays flush in the well.
    /// </summary>
    public static float ComputeOleoOffsetM(
        double compressionM,
        double normalLoadN,
        double gearPosition)
    {
        double gear = SanitizeClamp(gearPosition, 0.0, 1.0);
        if (gear <= OleoRetractFadeMinGear)
        {
            return 0.0f;
        }

        double retractScale = (gear - OleoRetractFadeMinGear) / (1.0 - OleoRetractFadeMinGear);
        double comp = double.IsFinite(compressionM) ? Math.Max(0.0, compressionM) : 0.0;
        double load = double.IsFinite(normalLoadN) ? Math.Max(0.0, normalLoadN) : 0.0;

        // Combine compression depth and normalised spring load so dynamic bounce/landing spikes
        // read smoothly while static equilibrium (~0.214 m, ~15 kN) evaluates to 0.0 m.
        double equivComp = load > 0.0
            ? Math.Max(comp, (load / OleoStaticReferenceLoadN) * OleoStaticReferenceM)
            : 0.0;

        double rawOffset;
        if (equivComp <= 1e-4)
        {
            rawOffset = OleoAirborneDroopM;
        }
        else if (equivComp < OleoStaticReferenceM)
        {
            double t = equivComp / OleoStaticReferenceM;
            rawOffset = OleoAirborneDroopM * (1.0 - t);
        }
        else
        {
            double extra = equivComp - OleoStaticReferenceM;
            // Scale over remaining 0.186 m travel to max visual compression.
            double t = Math.Clamp(extra / 0.186, 0.0, 1.0);
            rawOffset = t * OleoMaxCompressUpM;
        }

        return (float)(rawOffset * retractScale);
    }

    /// <summary>
    /// Advances rolling tyre angle (radians about local +X axle; negative = rolling forward
    /// in Godot -Z) from forward ground speed while in contact, with brake arrest and smooth
    /// airborne spin-down once wheels leave the runway or retract.
    /// </summary>
    public static float StepWheelSpinRad(
        ref WheelSpinState state,
        double deltaSec,
        double forwardSpeedMs,
        bool wheelInContact,
        double brake,
        double gearPosition,
        float tyreRadiusM)
    {
        if (!double.IsFinite(deltaSec) || deltaSec <= 0.0 || tyreRadiusM <= 0.01f)
        {
            return state.AngleRad;
        }

        double dt = Math.Min(deltaSec, 0.25);
        double v = double.IsFinite(forwardSpeedMs) ? forwardSpeedMs : 0.0;
        double brk = SanitizeClamp(brake, 0.0, 1.0);
        double gear = SanitizeClamp(gearPosition, 0.0, 1.0);

        if (wheelInContact && gear >= 0.95)
        {
            // Rolling without slip (reduced under hard wheel braking lock-up feel).
            double targetOmega = -(v / tyreRadiusM) * (1.0 - 0.35 * brk);
            state.AngularVelocityRadPerSec = (float)targetOmega;
        }
        else
        {
            // Airborne bearing/drag spin-down, accelerated when brakes are tapped or gear retracts.
            double decayRate = (1.0 / WheelAirborneSpinDecaySec)
                + brk * WheelBrakeArrestRatePerSec
                + (gear < 0.98 ? 4.0 : 0.0);
            double factor = Math.Exp(-decayRate * dt);
            state.AngularVelocityRadPerSec = (float)(state.AngularVelocityRadPerSec * factor);
            if (Math.Abs(state.AngularVelocityRadPerSec) < 0.02f)
            {
                state.AngularVelocityRadPerSec = 0.0f;
            }
        }

        const float twoPi = (float)(2.0 * Math.PI);
        state.AngleRad = (state.AngleRad + state.AngularVelocityRadPerSec * (float)dt) % twoPi;
        return state.AngleRad;
    }

    /// <summary>
    /// Computes visual Rotol R12/4F5/4 propeller blade pitch delta (degrees from static fine
    /// pitch) from airspeed, RPM, and feathered state. Note: <c>EngineModel</c> does not model
    /// a separate CSU governor state; this is a kinematic advance-ratio estimate visible when
    /// the 3D blades are shown (idle, start-up, stopped, windmilling, or feathered).
    /// </summary>
    public static float ComputePropBladePitchDeltaDeg(
        double airspeedMs,
        double engineRpm,
        bool feathered)
    {
        if (feathered)
        {
            return PropFeatheredDeltaDeg;
        }

        double speed = double.IsFinite(airspeedMs) ? Math.Max(0.0, airspeedMs) : 0.0;
        double rpm = double.IsFinite(engineRpm) ? Math.Max(0.0, engineRpm) : 0.0;
        if (speed < 5.0 || rpm < 120.0)
        {
            return 0.0f;
        }

        double propRevPerSec = Math.Max(rpm * PropReductionRatio / 60.0, 1.0);
        double advanceRatio = speed / (propRevPerSec * PropDiameterM);
        // Geometric blade angle at 0.7R: atan(J / (0.7 * pi)) + 3 deg nominal blade AoA.
        double pitchRad = Math.Atan(advanceRatio / (0.7 * Math.PI));
        double pitchDeg = pitchRad * (180.0 / Math.PI) + 3.0;
        double delta = Math.Clamp(pitchDeg - PropFinePitchDeg, 0.0, PropMaxCoarseDeltaDeg);
        return (float)delta;
    }

    private static double SmoothStep(double t)
    {
        double x = Math.Clamp(t, 0.0, 1.0);
        return x * x * (3.0 - 2.0 * x);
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
