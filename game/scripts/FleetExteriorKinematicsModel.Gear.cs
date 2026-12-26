using System;

namespace IronSkies.Game;

public static partial class FleetExteriorKinematicsModel
{
    /// <summary>How a fleet aircraft's main undercarriage retracts in flight.</summary>
    public enum MainGearRetractMode
    {
        /// <summary>Legacy vertical scale-and-hide retraction.</summary>
        ScaleAndHide = 0,
        /// <summary>Swings outward-up into wing bays (e.g. Bf 109 family).</summary>
        SwingOutwardUp = 1,
        /// <summary>Swings inward-up into wing/belly bays (e.g. Fw 190, Me 262, Ho 229).</summary>
        SwingInwardUp = 2,
        /// <summary>Swings aft-up into engine nacelles (e.g. Bf 110).</summary>
        SwingAft = 3,
        /// <summary>Jettisonable takeoff dolly that detaches cleanly once airborne (Me 163 Komet).</summary>
        JettisonDolly = 4,
    }

    /// <summary>How a fleet aircraft's tailwheel or nose gear retracts in flight.</summary>
    public enum TailGearRetractMode
    {
        /// <summary>Legacy vertical scale-and-hide retraction.</summary>
        ScaleAndHide = 0,
        /// <summary>Non-retractable fixed tailwheel that always stays extended and visible.</summary>
        Fixed = 1,
        /// <summary>Cable-linked semi-retractable tailwheel that lifts partway up into the tailcone.</summary>
        SemiRetractUp = 2,
        /// <summary>Swings aft-up into a tailcone or forward nose bay (Bf 109 K-4, Me 262, Ho 229).</summary>
        SwingAft = 3,
    }

    /// <summary>Per-aircraft visual retraction kinematics for main and third (tail/nose) gear legs.</summary>
    public readonly record struct GearKinematicsSpec(
        MainGearRetractMode MainMode,
        float MainTransitMaxDeg,
        TailGearRetractMode TailMode,
        float TailTransitMaxDeg,
        float TailSemiRetractLiftM)
    {
        public static readonly GearKinematicsSpec Default = new(
            MainGearRetractMode.ScaleAndHide,
            0.0f,
            TailGearRetractMode.ScaleAndHide,
            0.0f,
            0.0f);
    }

    /// <summary>Resolved per-frame visual pose for a single landing-gear leg and its optional stowed bay node.</summary>
    public readonly record struct GearPoseVisualState(
        bool ExtendedVisible,
        bool StowedVisible,
        Vec3F RotationAxis,
        float RotationDeg,
        float ScaleY,
        float OffsetY);

    /// <summary>Gear extension threshold at or below which retractable legs count as fully stowed.</summary>
    public const double GearStowedThreshold = 0.04;

    private static readonly Vec3F UnitZ = new(0.0f, 0.0f, 1.0f);

    /// <summary>
    /// Resolves the exterior landing-gear retraction kinematics for <paramref name="aircraftId"/>.
    /// Zero allocations.
    /// </summary>
    public static GearKinematicsSpec ResolveGearKinematics(string? aircraftId) => aircraftId switch
    {
        // Bf 109 F-2 & G-6: outward-up main gear into open circular wing wells (GearStowedL/R holds
        // stowed tyres+hubs & leg covers in flight) and fixed non-retractable tailwheel.
        "bf109-f2" or "bf109-g6" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingOutwardUp,
            MainTransitMaxDeg: 62.0f,
            TailMode: TailGearRetractMode.Fixed,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.0f),

        // Bf 109 K-4: outward-up main gear with outer wheel-well doors (GearStowedL/R) and
        // taller retractable tailwheel folding aft into clamshell tail bay (GearStowedTail).
        "bf109-k4" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingOutwardUp,
            MainTransitMaxDeg: 62.0f,
            TailMode: TailGearRetractMode.SwingAft,
            TailTransitMaxDeg: 85.0f,
            TailSemiRetractLiftM: 0.0f),

        // Fw 190 A-8: inward-up wide-track main gear (GearStowedL/R closes keyhole bays) and
        // cable-linked semi-retractable tailwheel lifting partway into the fin base (~0.16 m)
        // so the lower half of the tyre remains visibly protruding in flight.
        "fw190-a8" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingInwardUp,
            MainTransitMaxDeg: 84.0f,
            TailMode: TailGearRetractMode.SemiRetractUp,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.16f),

        // Fw 190 D-9: inward-up wide-track main gear + semi-retractable tailwheel lifted into tailcone
        // leaving lower tyre arc visibly protruding below the aft fuselage.
        "fw190-d9" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingInwardUp,
            MainTransitMaxDeg: 84.0f,
            TailMode: TailGearRetractMode.SemiRetractUp,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.50f),

        // Bf 110 G-4 & Hs 129 B-2: main gear swings aft into engine nacelle wheel wells (GearStowedL/R
        // holds closed nacelle doors + slightly protruding stowed tyre) and fixed tailwheel.
        "bf110-g4" or "hs129" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingAft,
            MainTransitMaxDeg: 88.0f,
            TailMode: TailGearRetractMode.Fixed,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.0f),

        // Me 262 A-1a: inward-up main gear + aft-folding nose gear with closed bay doors (GearStowed*).
        "me262-a1a" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingInwardUp,
            MainTransitMaxDeg: 90.0f,
            TailMode: TailGearRetractMode.SwingAft,
            TailTransitMaxDeg: 90.0f,
            TailSemiRetractLiftM: 0.0f),

        // Me 163 B-1a Komet: jettisonable 2-wheel takeoff dolly hides once retracted (leaving the
        // ventral steel landing skid), and retractable tailwheel stows into the aft fuselage.
        "me163-b1a" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.JettisonDolly,
            MainTransitMaxDeg: 0.0f,
            TailMode: TailGearRetractMode.ScaleAndHide,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.0f),

        // Ho 229 V3: tricycle inward-up main gear + aft-folding He 177 nose wheel.
        "ho229-v3" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingInwardUp,
            MainTransitMaxDeg: 85.0f,
            TailMode: TailGearRetractMode.SwingAft,
            TailTransitMaxDeg: 85.0f,
            TailSemiRetractLiftM: 0.0f),

        // Yak-3: wide-track legs fold inward into the wing roots; GearStowed* holds the closed doors. The
        // angle is STOW_DEG in refine_yak3.py, which cuts the doors from the wing skin with it. The open
        // inner wheel doors and the side braces hang under GearTail, so they fold away with the tail wheel.
        "yak3" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingInwardUp,
            MainTransitMaxDeg: 77.0f,
            TailMode: TailGearRetractMode.ScaleAndHide,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.0f),

        // Polikarpov I-16 Type 24: manual cable inward-up main gear (GearStowedL/R) and fixed tailwheel.
        "i16" => new GearKinematicsSpec(
            MainMode: MainGearRetractMode.SwingInwardUp,
            MainTransitMaxDeg: 85.0f,
            TailMode: TailGearRetractMode.Fixed,
            TailTransitMaxDeg: 0.0f,
            TailSemiRetractLiftM: 0.0f),

        _ => GearKinematicsSpec.Default,
    };

    /// <summary>
    /// Computes the instantaneous visual pose for a main undercarriage leg and its optional
    /// <c>GearStowedL/R</c> bay node. Zero heap allocations.
    /// </summary>
    public static GearPoseVisualState ComputeMainGearPose(
        in GearKinematicsSpec spec,
        double gearPosition,
        bool detached,
        bool retractable,
        bool isRight,
        bool hasStowedMesh)
    {
        if (detached)
        {
            return new GearPoseVisualState(false, false, UnitZ, 0.0f, 1.0f, 0.0f);
        }

        if (!retractable)
        {
            return new GearPoseVisualState(true, false, UnitZ, 0.0f, 1.0f, 0.0f);
        }

        double g = SanitizeClamp(gearPosition, 0.0, 1.0);
        bool stowed = g <= GearStowedThreshold;
        float folding = 1.0f - (float)g;
        float sideSign = isRight ? -1.0f : 1.0f;

        return spec.MainMode switch
        {
            MainGearRetractMode.SwingOutwardUp => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: UnitZ,
                RotationDeg: -sideSign * folding * spec.MainTransitMaxDeg,
                ScaleY: 1.0f,
                OffsetY: 0.0f),

            MainGearRetractMode.SwingInwardUp => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: UnitZ,
                RotationDeg: sideSign * folding * spec.MainTransitMaxDeg,
                ScaleY: 1.0f,
                OffsetY: 0.0f),

            MainGearRetractMode.SwingAft => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: Vec3F.UnitX,
                RotationDeg: -folding * spec.MainTransitMaxDeg,
                ScaleY: 1.0f,
                OffsetY: 0.0f),

            MainGearRetractMode.JettisonDolly => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: Vec3F.UnitX,
                RotationDeg: 0.0f,
                ScaleY: 1.0f,
                OffsetY: 0.0f),

            _ => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: Vec3F.UnitX,
                RotationDeg: 0.0f,
                ScaleY: (float)Math.Max(0.05, g),
                OffsetY: 0.0f),
        };
    }

    /// <summary>
    /// Computes the instantaneous visual pose for the third (tail or nose) landing-gear leg and
    /// its optional <c>GearStowedTail</c> bay-door node. Zero heap allocations.
    /// </summary>
    public static GearPoseVisualState ComputeTailGearPose(
        in GearKinematicsSpec spec,
        double gearPosition,
        bool detached,
        bool retractable,
        bool hasStowedMesh)
    {
        if (detached)
        {
            return new GearPoseVisualState(false, false, Vec3F.UnitX, 0.0f, 1.0f, 0.0f);
        }

        if (!retractable || spec.TailMode == TailGearRetractMode.Fixed)
        {
            return new GearPoseVisualState(true, false, Vec3F.UnitX, 0.0f, 1.0f, 0.0f);
        }

        double g = SanitizeClamp(gearPosition, 0.0, 1.0);
        bool stowed = g <= GearStowedThreshold;
        float folding = 1.0f - (float)g;

        return spec.TailMode switch
        {
            TailGearRetractMode.SemiRetractUp => stowed && hasStowedMesh
                ? new GearPoseVisualState(
                    ExtendedVisible: false,
                    StowedVisible: true,
                    RotationAxis: Vec3F.UnitX,
                    RotationDeg: 0.0f,
                    ScaleY: 1.0f,
                    OffsetY: 0.0f)
                : new GearPoseVisualState(
                    ExtendedVisible: true,
                    StowedVisible: false,
                    RotationAxis: Vec3F.UnitX,
                    RotationDeg: 0.0f,
                    ScaleY: 1.0f,
                    OffsetY: folding * spec.TailSemiRetractLiftM),

            TailGearRetractMode.SwingAft => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: Vec3F.UnitX,
                RotationDeg: -folding * spec.TailTransitMaxDeg,
                ScaleY: 1.0f,
                OffsetY: 0.0f),

            _ => new GearPoseVisualState(
                ExtendedVisible: !stowed,
                StowedVisible: stowed && hasStowedMesh,
                RotationAxis: Vec3F.UnitX,
                RotationDeg: 0.0f,
                ScaleY: (float)Math.Max(0.05, g),
                OffsetY: 0.0f),
        };
    }
}
