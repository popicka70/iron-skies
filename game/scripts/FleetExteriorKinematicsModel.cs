using System;

namespace IronSkies.Game;

/// <summary>
/// Engine-free, zero-allocation exterior control-surface, twin-rudder, radiator-flap,
/// rolling-wheel, and sliding-canopy kinematics model for all 25 non-Spitfire-Mk-IX
/// flyable aircraft.
/// <para>
/// <c>spitfire-mk9</c> continues to use <see cref="SpitfireExteriorMotionModel"/>
/// bit-for-bit unchanged (<see cref="UsesFleetLivingExterior"/> returns
/// <see langword="false"/> for <c>spitfire-mk9</c>).
/// </para>
/// <para>
/// All hinge axes, local hinge pivots, wheel axle axes, wheel centers, and tyre radii
/// are calibrated directly from the authored <c>*_lod0.glb</c> hierarchies (which match
/// <c>_lod1</c> and <c>_lod2</c> with zero parity mismatches) in Godot local space
/// (<c>+X</c> right, <c>+Y</c> up, <c>-Z</c> forward, <c>+Z</c> aft).
/// </para>
/// </summary>
public static partial class FleetExteriorKinematicsModel
{
    public const double RadiatorThermostatStartC = 90.0;
    public const double RadiatorThermostatFullC = 115.0;
    public const double RadiatorGroundMinOpen = 0.80;
    public const double RadiatorGroundMaxSpeedMs = 20.0;
    public const double CanopySlideDurationSec = 1.25;

    /// <summary>Immutable 3D vector in Godot local coordinates (+X right, +Y up, -Z forward).</summary>
    public readonly record struct Vec3F(float X, float Y, float Z)
    {
        public static readonly Vec3F Zero = new(0.0f, 0.0f, 0.0f);
        public static readonly Vec3F UnitX = new(1.0f, 0.0f, 0.0f);
        public static readonly Vec3F UnitY = new(0.0f, 1.0f, 0.0f);

        public Vec3F Normalized()
        {
            float lenSq = X * X + Y * Y + Z * Z;
            if (lenSq <= 1e-12f)
            {
                return UnitX;
            }

            float inv = 1.0f / MathF.Sqrt(lenSq);
            return new Vec3F(X * inv, Y * inv, Z * inv);
        }
    }

    /// <summary>
    /// Local hinge specification: unit rotation axis and local pivot point in the bound
    /// node's rest coordinate frame. Rotating about <see cref="Pivot"/> preserves rest
    /// transform orientation while keeping horn-balanced or root-space twin-tail meshes
    /// strictly locked to their real aerodynamic hinge lines.
    /// </summary>
    public readonly record struct HingeSpec(Vec3F Axis, Vec3F Pivot)
    {
        public HingeSpec MirrorLeftToRightX() =>
            new(new Vec3F(Axis.X, -Axis.Y, -Axis.Z).Normalized(),
                new Vec3F(-Pivot.X, Pivot.Y, Pivot.Z));

        public HingeSpec MirrorLeftToRightRudder() =>
            new(Axis.Normalized(),
                new Vec3F(-Pivot.X, Pivot.Y, Pivot.Z));
    }

    /// <summary>
    /// Dedicated rolling wheel specification in the wheel node's rest local frame.
    /// </summary>
    public readonly record struct WheelSpec(
        Vec3F AxleAxis,
        Vec3F LocalCenter,
        float RadiusM,
        bool Enabled)
    {
        public static readonly WheelSpec Disabled = new(Vec3F.UnitX, Vec3F.Zero, 0.0f, false);

        public WheelSpec MirrorLeftToRight() =>
            new(new Vec3F(AxleAxis.X, -AxleAxis.Y, -AxleAxis.Z).Normalized(),
                new Vec3F(-LocalCenter.X, LocalCenter.Y, LocalCenter.Z),
                RadiusM,
                Enabled);
    }

    /// <summary>
    /// Radiator exit-flap specification for liquid-cooled types with authored flap nodes.
    /// </summary>
    public readonly record struct RadiatorSpec(
        bool HasRadiator,
        bool IsSingleCenter,
        float MaxDeg,
        HingeSpec Hinge)
    {
        public static readonly RadiatorSpec None =
            new(false, false, 0.0f, new HingeSpec(Vec3F.UnitX, Vec3F.Zero));

        /// <summary>Starboard radiator hinge mirrored across aircraft YZ plane for dihedralled twin radiators.</summary>
        public HingeSpec RightHinge => IsSingleCenter ? Hinge : Hinge.MirrorLeftToRightX();
    }

    /// <summary>
    /// Wingtip split-clamshell drag-rudder specification for tailless flying wings
    /// (e.g. Horten Ho 229 V3). Left yaw opens the port upper/lower clamshell; right yaw
    /// opens the starboard clamshell; zero yaw holds all four panels flush.
    /// </summary>
    public readonly record struct DragRudderSpec(
        bool HasDragRudders,
        float MaxDeg,
        HingeSpec UpperLeft,
        HingeSpec LowerLeft,
        HingeSpec UpperRight,
        HingeSpec LowerRight)
    {
        public static readonly DragRudderSpec None = new(
            false,
            0.0f,
            new HingeSpec(Vec3F.UnitX, Vec3F.Zero),
            new HingeSpec(Vec3F.UnitX, Vec3F.Zero),
            new HingeSpec(Vec3F.UnitX, Vec3F.Zero),
            new HingeSpec(Vec3F.UnitX, Vec3F.Zero));
    }

    /// <summary>
    /// Elevon pitch+roll mixing specification for tailless swept-wing aircraft
    /// (Horten Ho 229 V3, Messerschmitt Me 163 B-1a Komet).
    /// </summary>
    public readonly record struct ElevonSpec(
        bool Enabled,
        float OuterPitchUpDeg,
        float OuterPitchDownDeg,
        float OuterMaxUpDeg,
        float OuterMaxDownDeg,
        float InnerRollMix,
        float InnerMaxUpDeg,
        float InnerMaxDownDeg)
    {
        public static readonly ElevonSpec None = default;
    }

    public readonly record struct DragRudderAngles(
        float UpperLeftDeg,
        float LowerLeftDeg,
        float UpperRightDeg,
        float LowerRightDeg);

    /// <summary>
    /// Complete per-aircraft exterior kinematics profile.
    /// </summary>
    public readonly record struct KinematicsProfile(
        float AileronUpDeg,
        float AileronDownDeg,
        float ElevatorUpDeg,
        float ElevatorDownDeg,
        float RudderMaxDeg,
        float FlapMaxDeg,
        bool HasTwinRudder,
        float SlidingCanopyTravelM,
        HingeSpec AileronLeft,
        HingeSpec AileronRight,
        HingeSpec ElevatorLeft,
        HingeSpec ElevatorRight,
        HingeSpec RudderLeftOrSingle,
        HingeSpec RudderRight,
        HingeSpec FlapLeft,
        HingeSpec FlapRight,
        RadiatorSpec Radiator,
        DragRudderSpec DragRudders,
        ElevonSpec Elevons,
        WheelSpec MainWheelLeft,
        WheelSpec MainWheelRight,
        WheelSpec ThirdWheel);

    public readonly record struct ControlSurfaceAngles(
        float AileronLeftDeg,
        float AileronRightDeg,
        float ElevatorLeftDeg,
        float ElevatorRightDeg,
        float RudderDeg);

    /// <summary>
    /// Returns <see langword="true"/> for all 25 flyable non-Spitfire-Mk-IX aircraft.
    /// <c>spitfire-mk9</c> returns <see langword="false"/> so its showcase exterior
    /// (<see cref="SpitfireExteriorMotionModel"/>) remains bit-identical.
    /// </summary>
    public static bool UsesFleetLivingExterior(string? aircraftId) => aircraftId switch
    {
        "a20g" or "ar234-b2" or "b17g" or "b24j" or "b25j" or "b26b"
            or "bf109-f2" or "bf109-g6" or "bf109-k4" or "bf110-g4" or "c47"
            or "fw190-a8" or "fw190-d9" or "halifax-b3" or "he111-h16"
            or "ju52-3m" or "ju88-a4" or "lancaster-b1" or "me262-a1a"
            or "mosquito-fb6" or "p38j" or "p39q" or "p47b" or "p47d-25" or "p51d-25"
            or "hurricane-mk2b" or "la5fn" or "yak9" or "spitfire-mk14" or "spitfire-mk2a" or "tempest-v" or "typhoon-1b" or "wellington-bx" or "ho229-v3" or "me163-b1a" => true,
        _ => false,
    };

    private static HingeSpec H(float ax, float ay, float az, float px = 0.0f, float py = 0.0f, float pz = 0.0f) =>
        new(new Vec3F(ax, ay, az).Normalized(), new Vec3F(px, py, pz));

    private static WheelSpec W(
        float radiusM,
        float cx = 0.0f, float cy = 0.0f, float cz = 0.0f,
        float ax = 1.0f, float ay = 0.0f, float az = 0.0f) =>
        new(new Vec3F(ax, ay, az).Normalized(), new Vec3F(cx, cy, cz), radiusM, true);

    private const float DefaultFlapMaxDeg = 40.107f; // 0.7 rad legacy fleet flap throw

    private static KinematicsProfile BuildProfile(
        float aileronUpDeg,
        float aileronDownDeg,
        float elevatorUpDeg,
        float elevatorDownDeg,
        float rudderMaxDeg,
        bool hasTwinRudder,
        float slidingCanopyTravelM,
        HingeSpec aileronLeft,
        HingeSpec elevatorLeft,
        HingeSpec rudderLeftOrSingle,
        RadiatorSpec radiator,
        WheelSpec mainWheelLeft,
        WheelSpec thirdWheel,
        HingeSpec? flapLeft = null,
        float flapMaxDeg = DefaultFlapMaxDeg,
        DragRudderSpec? dragRudders = null,
        ElevonSpec? elevons = null)
    {
        HingeSpec aileronRight = aileronLeft.MirrorLeftToRightX();
        HingeSpec elevatorRight = elevatorLeft.MirrorLeftToRightX();
        HingeSpec rudderRight = hasTwinRudder
            ? rudderLeftOrSingle.MirrorLeftToRightRudder()
            : rudderLeftOrSingle;
        HingeSpec resolvedFlapLeft = flapLeft ?? H(1.0f, 0.0f, 0.0f);
        HingeSpec resolvedFlapRight = resolvedFlapLeft.MirrorLeftToRightX();
        WheelSpec mainWheelRight = mainWheelLeft.Enabled
            ? mainWheelLeft.MirrorLeftToRight()
            : WheelSpec.Disabled;

        return new KinematicsProfile(
            AileronUpDeg: aileronUpDeg,
            AileronDownDeg: aileronDownDeg,
            ElevatorUpDeg: elevatorUpDeg,
            ElevatorDownDeg: elevatorDownDeg,
            RudderMaxDeg: rudderMaxDeg,
            FlapMaxDeg: flapMaxDeg,
            HasTwinRudder: hasTwinRudder,
            SlidingCanopyTravelM: slidingCanopyTravelM,
            AileronLeft: aileronLeft,
            AileronRight: aileronRight,
            ElevatorLeft: elevatorLeft,
            ElevatorRight: elevatorRight,
            RudderLeftOrSingle: rudderLeftOrSingle,
            RudderRight: rudderRight,
            FlapLeft: resolvedFlapLeft,
            FlapRight: resolvedFlapRight,
            Radiator: radiator,
            DragRudders: dragRudders ?? DragRudderSpec.None,
            Elevons: elevons ?? ElevonSpec.None,
            MainWheelLeft: mainWheelLeft,
            MainWheelRight: mainWheelRight,
            ThirdWheel: thirdWheel);
    }

    // -----------------------------------------------------------------------
    // Authoritative per-aircraft kinematics profiles (all 25 non-Spitfire-Mk-IX)
    // -----------------------------------------------------------------------

    private static readonly KinematicsProfile DefaultProfile = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(1.0f, 0.0f, 0.0f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: WheelSpec.Disabled,
        thirdWheel: WheelSpec.Disabled);

    // Douglas A-20G Havoc (twin-engine attack bomber, single rudder, tricycle gear)
    private static readonly KinematicsProfile ProfileA20g = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 17.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9777f, -0.0678f, 0.1987f, 0.0f, 0.04f, 0.046f),
        elevatorLeft: H(0.9872f, -0.1594f, 0.0086f, 0.008f, 0.051f, -0.033f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.557f, -2.565f, -1.681f, 0.340f),
        thirdWheel: W(0.327f, 0.0f, -1.910f, -3.620f));

    // Arado Ar 234 B-2 Blitz (twin-jet recon bomber, fixed glazed nose)
    private static readonly KinematicsProfile ProfileAr234 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 17.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 24.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9974f, 0.0029f, 0.0721f),
        elevatorLeft: H(0.9996f, -0.0234f, -0.0145f),
        rudderLeftOrSingle: H(0.0f, 0.9998f, -0.0204f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.320f, -0.767f, -1.540f, 0.950f),
        thirdWheel: W(0.240f, 0.0f, -1.620f, -3.150f));

    // Boeing B-17G Flying Fortress (4-engine heavy bomber, tall single rudder)
    private static readonly KinematicsProfile ProfileB17g = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 24.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9958f, -0.0769f, 0.0489f, 0.0f, -0.004f, 0.101f),
        elevatorLeft: H(0.9989f, -0.0436f, -0.0196f),
        // Slanted rudder hinge line from the T.O. 01-20EF-2 drawing
        // (Blender s = 20.2324 + 0.07019*z -> Godot +Y up with +0.07019 in +Z aft);
        // the Rudder node origin sits on the hinge axis, so pivot stays zero.
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.07019f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.707f, -3.220f, -3.041f, -0.100f),
        thirdWheel: W(0.327f, 0.0f, -1.720f, 14.803f));

    // Consolidated B-24J Liberator (4-engine heavy bomber, twin endplate rudders)
    // RudderL/R meshes are in aircraft root coordinates under empty parent Rudder:
    // animate RudderL/R about their true fin posts (±3.960, 1.335, +10.760) and NEVER Rudder!
    private static readonly KinematicsProfile ProfileB24j = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 24.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9979f, -0.0147f, 0.0625f, -3.51f, -0.03f, -0.121f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f, 0.0f, -0.085f, 0.014f),
        rudderLeftOrSingle: H(0.0f, 0.9992f, 0.0393f, -3.960f, 1.335f, 10.760f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.550f, -3.905f, -1.993f, 0.700f),
        thirdWheel: W(0.320f, 0.0f, -2.225f, -3.900f));

    // North American B-25J Mitchell (twin-engine medium bomber, twin rudders pivoted at ±3.3 m)
    private static readonly KinematicsProfile ProfileB25j = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 17.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9945f, 0.0018f, 0.1047f, 0.0f, 0.04f, 0.049f),
        elevatorLeft: H(0.9975f, 0.0064f, -0.0697f, 0.0f, 0.052f, 0.005f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.595f, -2.850f, -1.610f, 0.510f),
        thirdWheel: W(0.358f, 0.0f, -1.850f, -4.230f));

    // Martin B-26B Marauder (twin-engine medium bomber, single rudder)
    private static readonly KinematicsProfile ProfileB26b = BuildProfile(
        aileronUpDeg: 21.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 24.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9974f, -0.0433f, 0.0583f, 0.0f, 0.049f, 0.048f),
        elevatorLeft: H(0.9990f, -0.0450f, 0.0052f, 0.002f, 0.045f, 0.006f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.655f, -3.550f, -2.180f, 0.450f),
        thirdWheel: W(0.458f, 0.0f, -2.380f, -4.850f));

    // Messerschmitt Bf 109 F-2 (1941 framed birdcage side-hinged canopy -> travel = 0;
    // reworked midspan hinge origins -> Pivot = Vec3F.Zero; F-series differential +22.7/-11.3 deg;
    // dihedralled underwing RadiatorFlapL/R with leading-edge zero pivot).
    private static readonly KinematicsProfile ProfileBf109f2 = BuildProfile(
        aileronUpDeg: 22.7f, aileronDownDeg: 11.3f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 32.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9815f, -0.1082f, 0.1578f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: new RadiatorSpec(
            HasRadiator: true,
            IsSingleCenter: false,
            MaxDeg: 26.0f,
            Hinge: H(0.9970f, -0.0778f, 0.0f)),
        mainWheelLeft: W(0.340f),
        thirdWheel: W(0.140f),
        flapLeft: H(0.9849f, -0.1323f, 0.1115f),
        flapMaxDeg: 40.0f);

    // Messerschmitt Bf 109 G-6 (side-hinged Erla/framed canopy -> SlidingCanopyTravelM = 0;
    // cambered splayed main wheels -> calibrated axle axis prevents lateral wobble;
    // rebuilt zero-pivot Aileron/Flap/Elevator/Rudder/RadiatorFlapL/R matching PR #31 GLB).
    private static readonly KinematicsProfile ProfileBf109g6 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9813f, -0.1080f, 0.1593f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: new RadiatorSpec(
            HasRadiator: true,
            IsSingleCenter: false,
            MaxDeg: 26.0f,
            Hinge: H(0.9970f, -0.0778f, 0.0f)),
        mainWheelLeft: W(0.342f, 0.0f, 0.0f, 0.0f, 0.963f, -0.268f, 0.0f),
        thirdWheel: W(0.140f),
        flapLeft: H(0.9849f, -0.1325f, 0.1110f),
        flapMaxDeg: 40.0f);

    // Messerschmitt Bf 109 K-4 (side-hinged Erla Haube -> SlidingCanopyTravelM = 0;
    // rebuilt zero-pivot Aileron/Flap/Elevator/Rudder/RadiatorFlapL/R matching PR #31 GLB).
    private static readonly KinematicsProfile ProfileBf109k4 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9813f, -0.1080f, 0.1593f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: new RadiatorSpec(
            HasRadiator: true,
            IsSingleCenter: false,
            MaxDeg: 26.0f,
            Hinge: H(0.9970f, -0.0778f, 0.0f)),
        mainWheelLeft: W(0.346f, 0.0f, 0.0f, 0.0f, 0.950f, -0.311f, 0.0f),
        thirdWheel: W(0.130f),
        flapLeft: H(0.9849f, -0.1325f, 0.1110f),
        flapMaxDeg: 40.0f);

    // Messerschmitt Bf 110 G-4 (twin-engine night fighter, twin endplate rudders at x = ±2.280 m;
    // straight-tapered FlapL/R hinge line fitted across outboard+inboard non-nacelle stations).
    private static readonly KinematicsProfile ProfileBf110g4 = BuildProfile(
        aileronUpDeg: 23.0f, aileronDownDeg: 17.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9921f, -0.0417f, 0.1185f, 0.0f, -0.002f, 0.025f),
        elevatorLeft: H(0.9986f, 0.0f, 0.0537f, 0.0f, 0.0f, 0.036f),
        rudderLeftOrSingle: H(0.0f, 0.9983f, -0.0583f, -2.280f, 0.0f, -0.055f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.328f, -2.420f, -1.420f, -0.650f),
        thirdWheel: W(0.170f, 0.0f, -0.330f, 7.200f),
        flapLeft: H(0.9916f, -0.0448f, 0.1212f, 0.0f, 0.010f, 0.078f),
        flapMaxDeg: 50.0f);

    // Douglas C-47 Skytrain (twin-engine transport; fixed castoring GearTailWheel at local origin)
    private static readonly KinematicsProfile ProfileC47 = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9947f, -0.0905f, -0.0483f),
        elevatorLeft: H(0.9943f, 0.0f, -0.1064f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.518f, -2.820f, -2.380f, -2.000f),
        thirdWheel: W(0.298f));

    // Focke-Wulf Fw 190 A-8 (fast-rolling fighter; CanopyHoodFrame includes the fixed
    // windscreen arch z=[-0.84,-0.42] in the authored GLB, so SlidingCanopyTravelM = 0
    // to prevent detaching the windscreen framing from the fixed windscreen glass;
    // calibrated Aileron/Elevator/58 deg electric split-flap hinges from fw190-a8_lod0.glb).
    private static readonly KinematicsProfile ProfileFw190a8 = BuildProfile(
        aileronUpDeg: 25.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9919f, -0.1083f, 0.0669f, 0.003f, -0.002f, 0.040f),
        elevatorLeft: H(0.9997f, 0.0f, -0.0227f, 0.006f, 0.0f, 0.032f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.342f),
        thirdWheel: W(0.175f),
        flapLeft: H(0.9914f, -0.1109f, 0.0689f, 0.005f, -0.003f, 0.061f),
        flapMaxDeg: 58.0f);

    // Focke-Wulf Fw 190 D-9 (CanopyHoodFrame also carries windscreen framing -> travel = 0;
    // calibrated Elevator & 58 deg split-flap hinges matching fw190-d9_lod0.glb).
    private static readonly KinematicsProfile ProfileFw190d9 = BuildProfile(
        aileronUpDeg: 25.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9919f, -0.1083f, 0.067f, 0.003f, -0.002f, 0.04f),
        elevatorLeft: H(0.9997f, 0.0f, -0.0227f, 0.006f, 0.0f, 0.032f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.339f),
        thirdWheel: W(0.149f),
        flapLeft: H(0.9914f, -0.1109f, 0.0689f, 0.005f, -0.003f, 0.061f),
        flapMaxDeg: 58.0f);

    // Handley Page Halifax B Mk III (4-engine heavy bomber, twin endplate rudders)
    private static readonly KinematicsProfile ProfileHalifax = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 24.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9933f, -0.1077f, 0.0426f, -2.65f, 0.165f, -0.024f),
        elevatorLeft: H(0.9967f, 0.0f, -0.0807f, 0.0f, -0.110f, 0.005f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f, -4.510f, 1.275f, 11.240f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.730f, -3.780f, -2.760f, -0.803f),
        thirdWheel: W(0.260f, 0.0f, -1.520f, 11.660f));

    // Heinkel He 111 H-16 (twin-engine medium bomber)
    private static readonly KinematicsProfile ProfileHe111 = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9939f, -0.1064f, 0.0279f, 0.0f, -0.007f, 0.091f),
        elevatorLeft: H(0.9978f, -0.0087f, 0.0658f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.550f, -2.800f, -2.330f, -0.905f),
        thirdWheel: W(0.230f, 0.0f, -1.150f, 9.795f));

    // Junkers Ju 52/3m (trimotor transport, fixed gear)
    private static readonly KinematicsProfile ProfileJu52 = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 15.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9941f, -0.1003f, 0.0409f),
        elevatorLeft: H(0.9999f, 0.0f, 0.0118f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.378f, -2.000f, -2.275f, -0.550f),
        thirdWheel: W(0.188f, 0.0f, 0.065f, 12.700f));

    // Junkers Ju 88 A-4 (twin-engine medium bomber)
    private static readonly KinematicsProfile ProfileJu88 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 17.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 19.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9911f, -0.0684f, 0.1143f, 0.0f, 0.042f, 0.043f),
        elevatorLeft: H(0.9997f, 0.0126f, 0.0204f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.550f, -2.720f, -1.013f, -0.650f),
        thirdWheel: W(0.220f, 0.0f, 0.116f, 8.051f));

    // Avro Lancaster B Mk I (4-engine heavy bomber, twin endplate rudders at x = ±5.030 m)
    private static readonly KinematicsProfile ProfileLancaster = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 24.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9914f, -0.1248f, 0.0383f, 0.0f, -0.011f, 0.117f),
        elevatorLeft: H(0.9973f, 0.0f, 0.0731f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f, -5.030f, 1.650f, 11.368f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.720f, -3.500f, -1.823f, -0.439f),
        thirdWheel: W(0.260f, 0.0f, -1.440f, 10.561f));

    // Messerschmitt Me 262 A-1a (swept-wing twin jet; side-hinged canopy -> travel = 0;
    // calibrated Aileron/Elevator/55 deg Flap hinges matching me262-a1a_lod0.glb).
    private static readonly KinematicsProfile ProfileMe262 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9832f, -0.0808f, -0.1638f, -0.017f, 0.013f, 0.030f),
        elevatorLeft: H(1.0f, 0.0002f, -0.0067f, 0.0f, -0.001f, 0.027f),
        rudderLeftOrSingle: H(0.0f, 0.9979f, 0.0636f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.413f),
        thirdWheel: W(0.326f),
        flapLeft: H(0.9960f, -0.0877f, 0.0192f, -0.002f, 0.0f, 0.011f),
        flapMaxDeg: 55.0f);

    // de Havilland Mosquito FB Mk VI (multi-crew framed canopy -> travel = 0;
    // horn-balanced elevators pivot cleanly at z = +0.173 m).
    private static readonly KinematicsProfile ProfileMosquito = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9663f, -0.0605f, 0.2502f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.173f),
        rudderLeftOrSingle: H(0.0f, 0.9950f, -0.0997f, 0.0f, 0.0f, 0.123f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.485f),
        thirdWheel: W(0.214f));

    // Lockheed P-38J Lightning (twin-boom fighter, twin rudders pivoted at local z = +0.480 m;
    // ElevatorL/R & FlapL/R rebuilt via hinged_surface.rebuild_trailing_surface with zero pivots)
    private static readonly KinematicsProfile ProfileP38j = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9891f, -0.0942f, 0.1136f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 0.9816f, -0.1909f, 0.0f, -0.100f, 0.480f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.457f, -2.430f, -1.844f, 0.950f),
        thirdWheel: W(0.343f, 0.0f, -1.958f, -1.750f),
        flapLeft: H(0.9878f, -0.0938f, 0.1240f));

    // Republic P-47B Thunderbolt (razorback, CoG-origin datum, hinged/fixed early canopy -> travel = 0;
    // GearWheelL/R/Tail meshes are repivoted at local [0, 0, 0] under wheel-center empties).
    private static readonly KinematicsProfile ProfileP47b = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9515f, -0.0988f, 0.2914f, 0.0f, -0.056f, 0.135f),
        elevatorLeft: H(0.9998f, -0.0064f, 0.0168f, 0.0f, -0.002f, 0.029f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.425f),
        thirdWheel: W(0.172f));

    // Republic P-47D-25 Thunderbolt (verified rear-sliding bubble hood +0.50 m clearing cut-down
    // aft turtledeck by +5.1 cm across LOD0/1/2; calibrated aileron hinge line from p47d-25_lod0.glb).
    private static readonly KinematicsProfile ProfileP47d = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.50f,
        aileronLeft: H(0.9496f, -0.0986f, 0.2975f, 0.0f, 0.050f, 0.050f),
        elevatorLeft: H(0.9981f, 0.0105f, -0.0607f, 0.0f, 0.040f, -0.001f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.429f, -2.750f, -2.375f, -0.552f),
        thirdWheel: W(0.159f, 0.0f, -1.440f, 5.330f));

    // North American P-51D-25 Mustang (verified rear-sliding bubble hood: +0.56 m clears
    // aft fuselage spine by 7.9 cm; main tyre mesh has ry/rz=0.843 flat-spot silhouette so
    // main wheel spin is disabled to prevent vertical wobble, while circular tailwheel spins).
    private static readonly KinematicsProfile ProfileP51d = BuildProfile(
        aileronUpDeg: 25.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.56f,
        aileronLeft: H(0.9855f, -0.0931f, 0.1422f),
        elevatorLeft: H(0.9996f, -0.0221f, 0.0163f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: WheelSpec.Disabled,
        thirdWheel: W(0.176f));

    // Hawker Hurricane Mk IIb (verified rear-sliding greenhouse hood +0.48 m,
    // reworked midspan hinge origins -> Pivot = Vec3F.Zero, 80 deg hydraulic split flaps).
    // Lavochkin La-5FN (verified rear-sliding teardrop canopy +0.55 m, zero-pivot plane-bisected
    // control surfaces, 60 deg pneumatic split landing flaps, differential ailerons +24/-18 deg).
    private static readonly KinematicsProfile ProfileLa5fn = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.55f,
        aileronLeft: H(0.9709f, -0.0983f, 0.2184f),
        elevatorLeft: H(0.9998f, 0.0f, 0.0204f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.321f),
        thirdWheel: W(0.152f),
        flapLeft: H(0.9847f, -0.0899f, 0.1493f),
        flapMaxDeg: 60.0f);

    private static readonly KinematicsProfile ProfileHurricaneMk2b = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.48f,
        aileronLeft: H(0.9873f, -0.0675f, 0.1440f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.340f),
        thirdWheel: W(0.142f),
        flapLeft: H(0.9875f, -0.0577f, 0.1465f),
        flapMaxDeg: 80.0f);

    // Yakovlev Yak-9D (exact plane-bisected Frise ailerons & 55 deg split flaps -> Pivot = Vec3F.Zero,
    // slanted sternpost rudder hinge, sliding glasshouse hood +0.56 m, ventral RadiatorFlap).
    private static readonly KinematicsProfile ProfileYak9 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.56f,
        aileronLeft: H(0.9745f, -0.0992f, 0.2013f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 0.9917f, -0.1284f),
        radiator: new RadiatorSpec(true, true, 28.0f, H(1.0f, 0.0f, 0.0f)),
        mainWheelLeft: W(0.325f),
        thirdWheel: W(0.150f),
        flapLeft: H(0.9795f, -0.0942f, 0.1778f),
        flapMaxDeg: 55.0f);

    // Supermarine Spitfire Mk IIa (verified rear-sliding hood +0.52 m, reworked midspan
    // hinge origins -> Pivot = Vec3F.Zero, 85 deg pneumatic split flaps, Frise +26/-18 deg).
    private static readonly KinematicsProfile ProfileSpitfireMk2a = BuildProfile(
        aileronUpDeg: 26.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 23.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.52f,
        aileronLeft: H(0.9669f, -0.0896f, 0.2389f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.302f),
        thirdWheel: W(0.128f),
        flapLeft: H(0.9895f, -0.1048f, 0.0998f),
        flapMaxDeg: 85.0f);

    // Supermarine Spitfire FR Mk XIVe (verified rear-sliding teardrop bubble hood +0.52 m,
    // twin underwing RadiatorFlapL/R, Frise differential ailerons +26/-18 deg).
    private static readonly KinematicsProfile ProfileSpitfireMk14 = BuildProfile(
        aileronUpDeg: 26.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 23.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.52f,
        aileronLeft: H(0.9665f, -0.1028f, 0.2352f),
        elevatorLeft: H(0.9989f, -0.0447f, -0.0123f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: new RadiatorSpec(
            HasRadiator: true,
            IsSingleCenter: false,
            MaxDeg: 28.0f,
            Hinge: H(1.0f, 0.0f, 0.0f)),
        mainWheelLeft: W(0.314f),
        thirdWheel: W(0.135f));

    // Hawker Tempest Mk V (verified rear-sliding bubble hood +0.50 m, slightly cambered wheels)
    private static readonly KinematicsProfile ProfileTempest = BuildProfile(
        aileronUpDeg: 25.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.50f,
        aileronLeft: H(0.9577f, -0.0924f, 0.2725f),
        elevatorLeft: H(0.9926f, 0.0911f, -0.0800f, 0.003f, 0.014f, 0.047f),
        rudderLeftOrSingle: H(0.0f, 0.9909f, -0.1349f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.383f, 0.0f, 0.0f, 0.0f, 0.996f, -0.092f, 0.0f),
        thirdWheel: W(0.159f));

    // Hawker Typhoon Mk IB (verified rear-sliding bubble hood +0.48 m, single chin RadiatorFlap)
    private static readonly KinematicsProfile ProfileTyphoon = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 27.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.48f,
        aileronLeft: H(0.9901f, -0.0959f, 0.1029f),
        elevatorLeft: H(0.9985f, 0.0002f, 0.0552f, -0.004f, 0.0f, 0.080f),
        rudderLeftOrSingle: H(0.0f, 0.9942f, -0.1078f),
        radiator: new RadiatorSpec(
            HasRadiator: true,
            IsSingleCenter: true,
            MaxDeg: 28.0f,
            Hinge: H(1.0f, 0.0f, 0.0f)),
        mainWheelLeft: W(0.363f, 0.0f, 0.0f, 0.0f, 0.996f, -0.094f, 0.0f),
        thirdWheel: W(0.160f));

    // Vickers Wellington B Mk X (twin-radial bomber, reworked midspan hinge origins -> Pivot = Vec3F.Zero,
    // +4.17 deg raked tall rudder, 70 deg hydraulic split flaps, circular tailwheel 0.260 m).
    private static readonly KinematicsProfile ProfileWellingtonBx = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 15.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9910f, -0.0472f, 0.1249f),
        elevatorLeft: H(0.9986f, -0.0010f, -0.0525f),
        rudderLeftOrSingle: H(0.0f, 0.9974f, 0.0727f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.650f),
        thirdWheel: W(0.260f),
        flapLeft: H(0.9860f, -0.0638f, 0.1540f),
        flapMaxDeg: 70.0f);

    // Horten Ho 229 V3 (tailless swept flying wing twin jet; outer/inner swept elevons with
    // pitch+roll mixing, inboard 50 deg split flaps, inert center Rudder node, and wingtip
    // clamshell drag rudders opening 0..60 deg on the yaw-inside wingtip).
    private static readonly KinematicsProfile ProfileHo229v3 = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 22.0f, elevatorDownDeg: 16.0f,
        rudderMaxDeg: 0.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9415f, 0.0170f, -0.3367f),
        elevatorLeft: H(0.9639f, -0.0051f, -0.2663f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.377f),
        thirdWheel: W(0.488f),
        flapLeft: H(0.9106f, -0.1052f, 0.3998f),
        flapMaxDeg: 50.0f,
        dragRudders: new DragRudderSpec(
            HasDragRudders: true,
            MaxDeg: 60.0f,
            UpperLeft: H(0.9096f, 0.0708f, -0.4093f),
            LowerLeft: H(0.9119f, 0.0059f, -0.4104f),
            UpperRight: H(0.9096f, -0.0708f, 0.4093f),
            LowerRight: H(0.9119f, -0.0059f, 0.4104f)),
        elevons: new ElevonSpec(
            Enabled: true,
            OuterPitchUpDeg: 20.0f,
            OuterPitchDownDeg: 15.0f,
            OuterMaxUpDeg: 24.0f,
            OuterMaxDownDeg: 24.0f,
            InnerRollMix: 0.30f,
            InnerMaxUpDeg: 24.0f,
            InnerMaxDownDeg: 24.0f));

    // Messerschmitt Me 163 B-1a Komet (swept tailless rocket interceptor; outboard swept elevons
    // mixing roll + pitch, inboard +-12 deg trim flaps, 55 deg ventral split landing flaps, +-26 deg rudder).
    private static readonly KinematicsProfile ProfileMe163b1a = BuildProfile(
        aileronUpDeg: 18.0f, aileronDownDeg: 14.0f,
        elevatorUpDeg: 12.0f, elevatorDownDeg: 12.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9787f, -0.0269f, -0.2037f),
        elevatorLeft: H(0.9924f, -0.0302f, -0.1191f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.280f),
        thirdWheel: W(0.140f),
        flapLeft: H(0.9831f, -0.0715f, -0.1685f),
        flapMaxDeg: 55.0f,
        elevons: new ElevonSpec(
            Enabled: true,
            OuterPitchUpDeg: 20.0f,
            OuterPitchDownDeg: 16.0f,
            OuterMaxUpDeg: 24.0f,
            OuterMaxDownDeg: 20.0f,
            InnerRollMix: 0.0f,
            InnerMaxUpDeg: 12.0f,
            InnerMaxDownDeg: 12.0f));

    // Bell P-39Q-15 Airacobra (car-door framed cabin -> SlidingCanopyTravelM = 0;
    // midspan bisected hinge origins -> Pivot = Vec3F.Zero; level tricycle gear).
    private static readonly KinematicsProfile ProfileP39q = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9765f, -0.1037f, 0.1891f),
        elevatorLeft: H(0.9980f, 0.0f, -0.0638f),
        rudderLeftOrSingle: H(0.0f, 0.9986f, 0.0525f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.304f),
        thirdWheel: W(0.214f),
        flapLeft: H(0.9858f, -0.1097f, 0.1275f),
        flapMaxDeg: 43.0f);

    /// <summary>
    /// Resolves the calibrated kinematics profile for <paramref name="aircraftId"/>.
    /// Zero allocations.
    /// </summary>
    public static KinematicsProfile ResolveProfile(string? aircraftId) => aircraftId switch
    {
        "a20g" => ProfileA20g,
        "ar234-b2" => ProfileAr234,
        "b17g" => ProfileB17g,
        "b24j" => ProfileB24j,
        "b25j" => ProfileB25j,
        "b26b" => ProfileB26b,
        "bf109-f2" => ProfileBf109f2,
        "bf109-g6" => ProfileBf109g6,
        "bf109-k4" => ProfileBf109k4,
        "bf110-g4" => ProfileBf110g4,
        "c47" => ProfileC47,
        "fw190-a8" => ProfileFw190a8,
        "fw190-d9" => ProfileFw190d9,
        "halifax-b3" => ProfileHalifax,
        "he111-h16" => ProfileHe111,
        "ju52-3m" => ProfileJu52,
        "ju88-a4" => ProfileJu88,
        "lancaster-b1" => ProfileLancaster,
        "me262-a1a" => ProfileMe262,
        "mosquito-fb6" => ProfileMosquito,
        "p38j" => ProfileP38j,
        "p39q" => ProfileP39q,
        "p47b" => ProfileP47b,
        "p47d-25" => ProfileP47d,
        "p51d-25" => ProfileP51d,
        "hurricane-mk2b" => ProfileHurricaneMk2b,
        "yak9" => ProfileYak9,
        "spitfire-mk2a" => ProfileSpitfireMk2a,
        "spitfire-mk14" => ProfileSpitfireMk14,
        "tempest-v" => ProfileTempest,
        "typhoon-1b" => ProfileTyphoon,
        "wellington-bx" => ProfileWellingtonBx,
        "ho229-v3" => ProfileHo229v3,
        "me163-b1a" => ProfileMe163b1a,
        "la5fn" => ProfileLa5fn,
        _ => DefaultProfile,
    };

    /// <summary>
    /// Maps normalized simulator deflections (<c>-1..+1</c>) to Godot right-hand axis-angle
    /// deflections (degrees) about each surface's calibrated hinge line:
    /// <list type="bullet">
    ///   <item><c>aileron &gt; 0</c> (roll right): port aileron TE DOWN (<c>&gt; 0</c>), starboard TE UP (<c>&lt; 0</c>).</item>
    ///   <item><c>elevator &gt; 0</c> (pitch nose UP): elevator TE UP (<c>&lt; 0</c>).</item>
    ///   <item><c>rudder &gt; 0</c> (yaw right): rudder TE RIGHT (<c>&gt; 0</c> about <c>+Y</c>).</item>
    /// </list>
    /// </summary>
    public static ControlSurfaceAngles ComputeControlSurfacesDeg(
        in KinematicsProfile profile,
        double elevator,
        double aileron,
        double rudder)
    {
        double e = SanitizeClamp(elevator, -1.0, 1.0);
        double a = SanitizeClamp(aileron, -1.0, 1.0);
        double r = SanitizeClamp(rudder, -1.0, 1.0);

        float aileronRightDeg = a >= 0.0
            ? (float)(-a * profile.AileronUpDeg)
            : (float)(-a * profile.AileronDownDeg);
        float aileronLeftDeg = a >= 0.0
            ? (float)(a * profile.AileronDownDeg)
            : (float)(a * profile.AileronUpDeg);

        float elevatorDeg = e >= 0.0
            ? (float)(-e * profile.ElevatorUpDeg)
            : (float)(-e * profile.ElevatorDownDeg);

        float rudderDeg = (float)(r * profile.RudderMaxDeg);

        if (profile.Elevons.Enabled)
        {
            ElevonSpec ev = profile.Elevons;
            float outerPitchDeg = e >= 0.0
                ? (float)(-e * ev.OuterPitchUpDeg)
                : (float)(-e * ev.OuterPitchDownDeg);
            float outerLeft = Math.Clamp(aileronLeftDeg + outerPitchDeg, -ev.OuterMaxUpDeg, ev.OuterMaxDownDeg);
            float outerRight = Math.Clamp(aileronRightDeg + outerPitchDeg, -ev.OuterMaxUpDeg, ev.OuterMaxDownDeg);
            float innerLeft = Math.Clamp(elevatorDeg + aileronLeftDeg * ev.InnerRollMix, -ev.InnerMaxUpDeg, ev.InnerMaxDownDeg);
            float innerRight = Math.Clamp(elevatorDeg + aileronRightDeg * ev.InnerRollMix, -ev.InnerMaxUpDeg, ev.InnerMaxDownDeg);

            return new ControlSurfaceAngles(
                AileronLeftDeg: outerLeft,
                AileronRightDeg: outerRight,
                ElevatorLeftDeg: innerLeft,
                ElevatorRightDeg: innerRight,
                RudderDeg: rudderDeg);
        }

        return new ControlSurfaceAngles(
            AileronLeftDeg: aileronLeftDeg,
            AileronRightDeg: aileronRightDeg,
            ElevatorLeftDeg: elevatorDeg,
            ElevatorRightDeg: elevatorDeg,
            RudderDeg: rudderDeg);
    }

    /// <summary>
    /// Computes calibrated flap deflection angle (degrees, <c>0..FlapMaxDeg</c>, trailing edge down)
    /// about the aircraft's <see cref="KinematicsProfile.FlapLeft"/> / <see cref="KinematicsProfile.FlapRight"/>
    /// hinge axes.
    /// </summary>
    public static float ComputeFlapDeg(in KinematicsProfile profile, double flapPosition)
    {
        double f = SanitizeClamp(flapPosition, 0.0, 1.0);
        return (float)(f * Math.Max(0.0f, profile.FlapMaxDeg));
    }

    /// <summary>
    /// Computes wingtip clamshell drag-rudder deflections (degrees about each panel's +X-pointing
    /// hinge axis) for tailless flying wings. Left yaw (<c>rudder &lt; 0</c>) opens the port upper panel
    /// UP (<c>&lt; 0</c>) and port lower panel DOWN (<c>&gt; 0</c>); right yaw (<c>rudder &gt; 0</c>)
    /// opens the starboard clamshell; zero yaw closes all four panels flush.
    /// </summary>
    public static DragRudderAngles ComputeDragRuddersDeg(in KinematicsProfile profile, double rudder)
    {
        if (!profile.DragRudders.HasDragRudders || profile.DragRudders.MaxDeg <= 0.0f)
        {
            return default;
        }

        double r = SanitizeClamp(rudder, -1.0, 1.0);
        if (r < 0.0)
        {
            float openDeg = (float)(-r * profile.DragRudders.MaxDeg);
            return new DragRudderAngles(
                UpperLeftDeg: -openDeg,
                LowerLeftDeg: +openDeg,
                UpperRightDeg: 0.0f,
                LowerRightDeg: 0.0f);
        }

        if (r > 0.0)
        {
            float openDeg = (float)(r * profile.DragRudders.MaxDeg);
            return new DragRudderAngles(
                UpperLeftDeg: 0.0f,
                LowerLeftDeg: 0.0f,
                UpperRightDeg: -openDeg,
                LowerRightDeg: +openDeg);
        }

        return default;
    }

    /// <summary>
    /// Computes radiator exit-flap opening angle (degrees, <c>0..MaxDeg</c>, trailing edge down)
    /// from coolant temperature, ground/taxi cooling, and manual radiator override.
    /// Returns <c>0</c> for aircraft without authored radiator flaps.
    /// </summary>
    public static float ComputeRadiatorFlapDeg(
        in KinematicsProfile profile,
        double coolantC,
        bool onGround,
        double speedMs,
        double manualRadiator)
    {
        if (!profile.Radiator.HasRadiator || profile.Radiator.MaxDeg <= 0.0f)
        {
            return 0.0f;
        }

        double temp = double.IsFinite(coolantC) ? coolantC : 65.0;
        double thermoOpen = Math.Clamp(
            (temp - RadiatorThermostatStartC) / (RadiatorThermostatFullC - RadiatorThermostatStartC),
            0.0, 1.0);

        double speed = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double groundOpen = onGround && speed < RadiatorGroundMaxSpeedMs ? RadiatorGroundMinOpen : 0.0;

        double radCtrl = SanitizeClamp(manualRadiator, 0.0, 1.0);
        double manualOpen = radCtrl > 0.5 ? (radCtrl - 0.5) * 2.0 : 0.0;

        double opening = Math.Max(thermoOpen, Math.Max(groundOpen, manualOpen));
        return (float)(Math.Clamp(opening, 0.0, 1.0) * profile.Radiator.MaxDeg);
    }

    /// <summary>
    /// Advances a verified rear-sliding canopy hood along its external rail (+Z aft) and returns
    /// the local Z offset in metres. Always returns <c>0</c> for aircraft with side-hinged,
    /// fixed, or unverified canopies (<see cref="KinematicsProfile.SlidingCanopyTravelM"/> == 0).
    /// </summary>
    public static float StepCanopySlideOffsetM(
        in KinematicsProfile profile,
        ref SpitfireExteriorMotionModel.CanopyState state,
        double deltaSec,
        bool onGround,
        double speedMs,
        double engineRpm,
        SpitfireExteriorMotionModel.CanopyOverrideMode overrideMode =
            SpitfireExteriorMotionModel.CanopyOverrideMode.Auto,
        float overrideFraction = 0.0f)
    {
        if (profile.SlidingCanopyTravelM <= 0.0f)
        {
            state.Reset(0.0f);
            return 0.0f;
        }

        float target = SpitfireExteriorMotionModel.ComputeCanopyTargetOpen(
            onGround, speedMs, engineRpm, state.OpenFraction, overrideMode, overrideFraction);

        if (!state.Initialized || !double.IsFinite(deltaSec) || deltaSec <= 0.0
            || (overrideMode != SpitfireExteriorMotionModel.CanopyOverrideMode.Auto
                && overrideMode != SpitfireExteriorMotionModel.CanopyOverrideMode.SmoothTarget))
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

        return state.OpenFraction * profile.SlidingCanopyTravelM;
    }

    /// <summary>
    /// Advances rolling wheel angle (radians about <see cref="WheelSpec.AxleAxis"/>; negative
    /// rolls forward in Godot <c>-Z</c>). Returns <c>0</c> without mutating spin when the wheel
    /// spec is disabled.
    /// </summary>
    public static float StepWheelSpinRad(
        in WheelSpec spec,
        ref SpitfireExteriorMotionModel.WheelSpinState state,
        double deltaSec,
        double forwardSpeedMs,
        bool wheelInContact,
        double brake,
        double gearPosition)
    {
        if (!spec.Enabled || spec.RadiusM <= 0.01f)
        {
            return 0.0f;
        }

        return SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref state, deltaSec, forwardSpeedMs, wheelInContact, brake, gearPosition, spec.RadiusM);
    }

    /// <summary>
    /// Pure Rodrigues rotation of <paramref name="v"/> about unit <paramref name="axis"/>
    /// by <paramref name="angleRad"/>, used by pivot-offset compensation and unit tests.
    /// </summary>
    public static Vec3F RotateVector(Vec3F v, Vec3F axis, float angleRad)
    {
        float c = MathF.Cos(angleRad);
        float s = MathF.Sin(angleRad);
        float dot = axis.X * v.X + axis.Y * v.Y + axis.Z * v.Z;
        float cx = axis.Y * v.Z - axis.Z * v.Y;
        float cy = axis.Z * v.X - axis.X * v.Z;
        float cz = axis.X * v.Y - axis.Y * v.X;
        float oneMinusC = 1.0f - c;
        return new Vec3F(
            v.X * c + cx * s + axis.X * dot * oneMinusC,
            v.Y * c + cy * s + axis.Y * dot * oneMinusC,
            v.Z * c + cz * s + axis.Z * dot * oneMinusC);
    }

    /// <summary>
    /// Computes the local-space translation delta <c>pivot - R(axis, angle) * pivot</c>
    /// required so a node with an off-origin mesh rotates strictly around <paramref name="pivot"/>
    /// without translating the pivot point.
    /// </summary>
    public static Vec3F ComputePivotCompensationLocal(Vec3F pivot, Vec3F axis, float angleRad)
    {
        if (pivot.X == 0.0f && pivot.Y == 0.0f && pivot.Z == 0.0f)
        {
            return Vec3F.Zero;
        }

        Vec3F rotated = RotateVector(pivot, axis, angleRad);
        return new Vec3F(pivot.X - rotated.X, pivot.Y - rotated.Y, pivot.Z - rotated.Z);
    }

    /// <summary>Per-leg retractability mask derived from <c>aircraft.json</c> <c>gear[].retractable</c>.</summary>
    public readonly record struct GearRetractableMask(bool MainLeft, bool MainRight, bool Third)
    {
        public static readonly GearRetractableMask AllRetractable = new(true, true, true);
        public bool AnyRetractable => MainLeft || MainRight || Third;
    }

    /// <summary>Resolved visual extension state for a single landing-gear leg.</summary>
    public readonly record struct GearLegVisualState(bool Visible, float Extension, float ScaleY);

    /// <summary>
    /// Resolves visual visibility, folding extension (<c>0..1</c>), and vertical scale for a single
    /// landing-gear leg. Non-retractable legs (<paramref name="retractable"/> == <see langword="false"/>)
    /// stay fully extended and visible (unless detached by battle damage) even when Gear-Up is
    /// commanded in flight or the Gallery showroom. Zero heap allocations.
    /// </summary>
    public static GearLegVisualState ResolveGearLegVisualState(
        double gearPosition,
        bool detached,
        bool retractable)
    {
        if (detached)
        {
            return new GearLegVisualState(Visible: false, Extension: 0.0f, ScaleY: 0.05f);
        }

        if (!retractable)
        {
            return new GearLegVisualState(Visible: true, Extension: 1.0f, ScaleY: 1.0f);
        }

        double g = SanitizeClamp(gearPosition, 0.0, 1.0);
        return new GearLegVisualState(
            Visible: g > 0.04,
            Extension: (float)g,
            ScaleY: (float)Math.Max(0.05, g));
    }

    private static double SanitizeClamp(double value, double min, double max) =>
        double.IsFinite(value) ? Math.Clamp(value, min, max) : 0.0;
}
