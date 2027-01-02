namespace IronSkies.Game;

public static partial class FleetExteriorKinematicsModel
{
    // Hawker Hurricane Mk IIb (verified rear-sliding greenhouse hood +0.48 m,
    // reworked midspan hinge origins -> Pivot = Vec3F.Zero, 80 deg hydraulic split flaps).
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

    // Vickers Wellington B Mk X (twin-radial bomber, reworked midspan hinge origins -> Pivot = Vec3F.Zero,
    // +4.17 deg raked tall rudder, exact circular-nose NC flap axis, 70 deg hydraulic split flaps).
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
        flapLeft: H(0.9858f, -0.0518f, 0.1596f),
        flapMaxDeg: 70.0f);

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

    // Lavochkin La-7 (verified rear-sliding teardrop canopy +0.55 m, zero-pivot plane-bisected
    // control surfaces, 60 deg pneumatic split landing flaps, differential ailerons +24/-18 deg).
    private static readonly KinematicsProfile ProfileLa7 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.55f,
        aileronLeft: H(0.9715f, -0.0753f, 0.2247f),
        elevatorLeft: H(0.9977f, 0.0001f, -0.0677f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.325f),
        thirdWheel: W(0.155f),
        flapLeft: H(0.9783f, -0.0769f, 0.1924f),
        flapMaxDeg: 60.0f);

    // Bell P-39Q-15 Airacobra (car-door framed cabin -> SlidingCanopyTravelM = 0;
    // midspan bisected hinge origins -> Pivot = Vec3F.Zero; nose-up tricycle gear).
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

    // Yakovlev Yak-1 (1941-42 early-war razorback; exact plane-bisected ailerons, flaps &
    // elevators -> Pivot = Vec3F.Zero, slanted sternpost rudder, sliding framed greenhouse +0.56 m,
    // ventral RadiatorFlap, 600x180 mm main wheels & 300x125 mm tailwheel).
    private static readonly KinematicsProfile ProfileYak1 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.56f,
        aileronLeft: H(0.9721f, -0.1100f, 0.2071f),
        elevatorLeft: H(0.9996f, 0.0f, 0.0279f),
        rudderLeftOrSingle: H(0.0f, 0.9866f, -0.1629f),
        radiator: new RadiatorSpec(true, true, 28.0f, H(1.0f, 0.0f, 0.0f)),
        mainWheelLeft: W(0.300f),
        thirdWheel: W(0.150f),
        flapLeft: H(0.9812f, -0.0707f, 0.1796f),
        flapMaxDeg: 55.0f);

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

    // Yakovlev Yak-3 (verified rear-sliding bubble hood +0.52 m, reworked midspan hinge
    // origins -> Pivot = Vec3F.Zero, 55 deg split flaps, forward-raked -6.8 deg rudder (spec 0119),
    // single tucked ventral water RadiatorFlap).
    private static readonly KinematicsProfile ProfileYak3 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.52f,
        aileronLeft: H(0.9834f, -0.0966f, 0.1536f),
        elevatorLeft: H(0.9998f, 0.0f, -0.0216f),
        rudderLeftOrSingle: H(0.0f, 0.9930f, -0.1182f),
        radiator: new RadiatorSpec(
            HasRadiator: true,
            IsSingleCenter: true,
            MaxDeg: 28.0f,
            Hinge: H(1.0f, 0.0f, 0.0f)),
        mainWheelLeft: W(0.301f),
        thirdWheel: W(0.150f),
        flapLeft: H(0.9858f, -0.0970f, 0.1372f),
        flapMaxDeg: 55.0f);

    // Polikarpov I-16 Type 24 "Ishak" (open cockpit with fixed wrap-around windscreen ->
    // SlidingCanopyTravelM = 0; reworked midspan plane-bisected hinge origins -> Pivot = Vec3F.Zero;
    // narrow-track inward-retracting main wheels 0.335 m + fixed tailwheel 0.075 m).
    private static readonly KinematicsProfile ProfileI16 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9900f, -0.0260f, 0.1385f),
        elevatorLeft: H(0.9997f, 0.0006f, -0.0234f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.335f),
        thirdWheel: W(0.075f),
        flapLeft: H(0.9895f, -0.0287f, 0.1418f),
        flapMaxDeg: 55.0f);

    // Ilyushin Il-2M3 Shturmovik (1944 swept-wing; calibrated directly from il2m3_lod0.glb).
    private static readonly KinematicsProfile ProfileIl2m3 = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.50f,
        aileronLeft: H(0.9970f, -0.0413f, 0.0652f),
        elevatorLeft: H(0.9986f, 0.0f, -0.0528f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.401f),
        thirdWheel: W(0.210f),
        flapLeft: H(0.9936f, -0.0249f, 0.1100f),
        flapMaxDeg: 45.0f);

    // Petlyakov Pe-2FT (twin Klimov VK-105PF dive bomber; twin endplate vertical fins/rudders
    // with vertical hinge at X=+-2.500 m, tapered wing ailerons/flaps, split elevators, concentric
    // wheels at origin, fixed multi-pane greenhouse canopy).
    private static readonly KinematicsProfile ProfilePe2 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9851f, -0.1201f, 0.1235f),
        elevatorLeft: H(0.9958f, -0.0896f, 0.0174f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.450f),
        thirdWheel: W(0.230f),
        flapLeft: H(0.9836f, -0.1212f, 0.1335f),
        flapMaxDeg: 45.0f);

    // Junkers Ju 87 D-5 Stuka (inverted gull wing, Junkers double-wing flaps & ailerons,
    // LE flap pivot minimizes inverted-gull hinge detachment from 12.5 cm to 9.5 cm,
    // fixed spatted main gear 0.395 m + fixed tailwheel 0.180 m, sliding pilot hood 0.62 m).
    private static readonly KinematicsProfile ProfileJu87d = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 14.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.62f,
        aileronLeft: H(0.9277f, -0.1189f, 0.3539f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.395f),
        thirdWheel: W(0.180f),
        flapLeft: H(0.9735f, -0.0907f, 0.2098f, -0.0115f, -0.0890f, 0.0151f),
        flapMaxDeg: 40.0f);

    // Henschel Hs 129 B-2 ("Panzerknacker"): twin Gnome-Rhone 14M-4/5 counter-rotating radials,
    // aft-retracting main gear (0.413 m) + fixed tailwheel (0.174 m), sliding canopy hood 0.55 m.
    private static readonly KinematicsProfile ProfileHs129 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 15.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 18.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.55f,
        aileronLeft: H(0.9812f, -0.0530f, 0.1857f),
        elevatorLeft: H(0.9994f, 0.0001f, -0.0338f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.413f),
        thirdWheel: W(0.174f),
        flapLeft: H(0.9786f, -0.0551f, 0.1984f),
        flapMaxDeg: 42.0f);

    // Polikarpov Po-2 (U-2VS "Night Witches"): open-cockpit biplane with linked upper/lower
    // wing ailerons (zero-pivot measured axes), horn-balanced rudder, fixed 700x150 main wheels
    // (0.345 m), wooden tail skid (WheelSpec.Disabled), and no wing flaps (flapMaxDeg = 0).
    private static readonly KinematicsProfile ProfilePo2 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9998f, -0.0202f, -0.0084f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.345f),
        thirdWheel: WheelSpec.Disabled,
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Ilyushin Il-4 (DB-3F, twin Tumansky M-88B 14-cyl radial medium bomber; tall single
    // dorsal fin/rudder with vertical sternpost hinge at Y=-8.450 m, tapered wing ailerons/flaps,
    // split elevators, 1000x350 mm main wheels & 480x200 mm tailwheel at origin, fixed greenhouse).
    private static readonly KinematicsProfile ProfileIl4 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9912f, -0.0420f, 0.1259f),
        elevatorLeft: H(0.9894f, -0.0240f, 0.1434f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.500f),
        thirdWheel: W(0.240f),
        flapLeft: H(0.9926f, -0.0497f, 0.1111f),
        flapMaxDeg: 45.0f);

    // Tupolev Tu-2S (twin Shvetsov ASh-82FN fast medium/dive bomber; twin endplate vertical
    // fins/rudders with vertical hinge at X=+-2.600 m, plane-bisected zero-pivot ailerons/flaps/
    // elevators, concentric wheels at origin, fixed multi-pane greenhouse canopy).
    private static readonly KinematicsProfile ProfileTu2 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 25.0f,
        hasTwinRudder: true,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9896f, -0.0624f, 0.1299f),
        elevatorLeft: H(1.0f, 0.0f, 0.0078f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.500f),
        thirdWheel: W(0.210f),
        flapLeft: H(0.9881f, -0.0572f, 0.1424f),
        flapMaxDeg: 45.0f);

    // Fokker Dr.I Dreidecker (WW1 triplane: horn-balanced upper ailerons, swept split elevators,
    // finless balanced comma rudder, fixed axle-wing main gear 0.351 m, wooden ash tail skid, no flaps).
    private static readonly KinematicsProfile ProfileFokkerDr1 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 20.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 25.0f,
        rudderMaxDeg: 32.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9956f, -0.0144f, 0.0930f),
        elevatorLeft: H(0.9693f, -0.0001f, 0.2459f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.351f),
        thirdWheel: WheelSpec.Disabled,
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Albatros D.Va (WW1 sesquiplane/biplane: upper horn-balanced ailerons, straight-hinge split
    // elevators, rounded balanced rudder, fixed V-strut main gear 0.362 m, wooden ash tail skid, no flaps).
    private static readonly KinematicsProfile ProfileAlbatrosDva = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9996f, 0.0034f, 0.0268f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.362f),
        thirdWheel: WheelSpec.Disabled,
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Nieuport 17 C.1 (WW1 sesquiplane: tapered upper ailerons, swept split elevators, finless
    // balanced rudder, fixed V-strut main gear 0.339 m, wooden ash tail skid, no flaps).
    private static readonly KinematicsProfile ProfileNieuport17 = BuildProfile(
        aileronUpDeg: 23.0f, aileronDownDeg: 19.0f,
        elevatorUpDeg: 27.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 32.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9994f, -0.0057f, -0.0330f),
        elevatorLeft: H(0.9863f, -0.0003f, -0.1650f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.339f),
        thirdWheel: WheelSpec.Disabled,
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Sopwith Triplane (WW1 equal-span triplane: ALL SIX articulated ailerons across upper/mid/lower
    // wings, straight-hinge split elevators, balanced rudder, fixed V-strut main gear 0.346 m, tail skid).
    private static readonly KinematicsProfile ProfileSopwithTriplane = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9976f, -0.0219f, 0.0663f),
        elevatorLeft: H(1.0f, 0.0f, 0.0f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.346f),
        thirdWheel: WheelSpec.Disabled,
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Sopwith F.1 Camel (WW1 rotary biplane: ALL FOUR articulated upper/lower ailerons, straight-hinge
    // split elevators, balanced rudder, fixed V-strut main gear 0.356 m, wooden ash tail skid).
    private static readonly KinematicsProfile ProfileSopwithCamel = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 20.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 25.0f,
        rudderMaxDeg: 32.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(1.0f, -0.0025f, -0.0073f),
        elevatorLeft: H(1.0f, 0.0f, -0.0022f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.356f),
        thirdWheel: WheelSpec.Disabled,
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Mitsubishi A6M2 Model 21 Zero (Nakajima Sakae 12 carrier fighter; plane-bisected zero-pivot
    // balanced ailerons, split landing flaps 60 deg, elevators, balanced rudder, sliding greenhouse
    // canopy hood, inward-retracting 600x175 mm main wheels and tailwheel).
    private static readonly KinematicsProfile ProfileA6m2 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.62f,
        aileronLeft: H(0.9903f, -0.0859f, 0.1092f),
        elevatorLeft: H(0.9942f, 0.0011f, -0.1076f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.300f),
        thirdWheel: W(0.145f),
        flapLeft: H(0.9905f, -0.0909f, 0.1032f),
        flapMaxDeg: 60.0f);

    // Mitsubishi A6M5 Model 52 Zero ("Zeke 52", Sakae 21 carrier fighter; plane-bisected zero-pivot
    // clipped-wing ailerons, split landing flaps 60 deg, elevators, vertical rudder, sliding canopy hood,
    // inward-retracting wide-track 600x175 mm main wheels and forward-retracting 220 mm tailwheel).
    private static readonly KinematicsProfile ProfileA6m5 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.62f,
        aileronLeft: H(0.9876f, -0.1064f, 0.1156f),
        elevatorLeft: H(0.9996f, 0.0000f, -0.0275f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.300f),
        thirdWheel: W(0.110f),
        flapLeft: H(0.9860f, -0.1111f, 0.1246f),
        flapMaxDeg: 60.0f);

    // Aichi D3A1 Model 11 ("Val", Mitsubishi Kinsei 44 carrier dive bomber; plane-bisected zero-pivot
    // elliptical-wing ailerons, split landing flaps 55 deg, elevators, vertical rudder, sliding pilot
    // canopy hood, fixed spatted 750x210 mm main wheels and fixed 180 mm tailwheel).
    private static readonly KinematicsProfile ProfileD3a1 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 15.0f,
        elevatorUpDeg: 26.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.56f,
        aileronLeft: H(0.9840f, -0.1102f, 0.1399f),
        elevatorLeft: H(0.9990f, 0.0002f, -0.0440f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.375f),
        thirdWheel: W(0.090f),
        flapLeft: H(0.9966f, -0.0786f, 0.0233f),
        flapMaxDeg: 55.0f);

    // Fiat CR.42 Falco (Fiat A.74 RC.38 840 hp sesquiplane biplane fighter; plane-bisected
    // zero-pivot upper-wing ailerons, elevators, vertical rudder, open cockpit, fixed spatted
    // cantilever 618x150 mm main gear, fixed spatted 200x60 mm tailwheel, no wing flaps).
    private static readonly KinematicsProfile ProfileCr42 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 24.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9992f, -0.0361f, 0.0187f),
        elevatorLeft: H(0.9999f, -0.0001f, -0.0162f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.309f),
        thirdWheel: W(0.100f),
        flapLeft: H(1.0f, 0.0f, 0.0f),
        flapMaxDeg: 0.0f);

    // Macchi C.202 Folgore (Alfa Romeo RA.1000 / DB 601Aa Italian fighter; Castoldi +20 cm asymmetric
    // port wing, plane-bisected zero-pivot balanced ailerons, split landing flaps 50 deg, elevators,
    // rudder, side-hinged canopy hood, inward-retracting 650x200 mm main gear, fixed 290x110 mm tailwheel).
    private static readonly KinematicsProfile ProfileMc202 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9930f, -0.0574f, 0.1033f),
        elevatorLeft: H(0.9996f, 0.0001f, 0.0271f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.325f),
        thirdWheel: W(0.145f),
        flapLeft: H(0.9943f, -0.0505f, 0.0939f),
        flapMaxDeg: 50.0f);

    // Savoia-Marchetti SM.79 Sparviero (3x Alfa Romeo 126 RC.34 tri-motor medium/torpedo bomber;
    // plane-bisected zero-pivot ailerons, outboard slotted flaps 45 deg, straight-hinge elevators,
    // vertical rudder, aft-retracting twin-leg 1,150x380 mm main gear, fixed 500x180 mm tailwheel).
    private static readonly KinematicsProfile ProfileSm79 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9915f, -0.0001f, 0.1300f),
        elevatorLeft: H(1.0000f, 0.0002f, 0.0022f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.575f),
        thirdWheel: W(0.250f),
        flapLeft: H(0.9891f, 0.0000f, 0.1474f),
        flapMaxDeg: 45.0f);

    // Heinkel He 177 A-5 Greif (twin coupled 24-cyl DB 610 heavy bomber; plane-bisected zero-pivot
    // ailerons, Fowler flaps 45 deg, elevators, large single rudder, fixed glazed stepless nose,
    // twin-strut 4-wheel main undercarriage with 1300x440 mm tyres and 700x210 mm tailwheel).
    private static readonly KinematicsProfile ProfileHe177 = BuildProfile(
        aileronUpDeg: 20.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 24.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 26.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9916f, -0.0708f, 0.1082f),
        elevatorLeft: H(0.9991f, 0.0001f, -0.0421f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.650f),
        thirdWheel: W(0.350f),
        flapLeft: H(0.9967f, -0.0473f, 0.0654f),
        flapMaxDeg: 45.0f);

    // Mitsubishi G4M1 Model 11 ("Betty", twin MK4A Kasei 11 long-range torpedo/level bomber;
    // plane-bisected zero-pivot ailerons, nacelle-slotted split flaps 45 deg, elevators, single
    // tall rudder, fixed cockpit greenhouse, retractable 1320x400 mm nacelle main gear and fixed
    // 500x170 mm tailwheel).
    private static readonly KinematicsProfile ProfileG4m1 = BuildProfile(
        aileronUpDeg: 22.0f, aileronDownDeg: 16.0f,
        elevatorUpDeg: 25.0f, elevatorDownDeg: 20.0f,
        rudderMaxDeg: 28.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.0f,
        aileronLeft: H(0.9900f, -0.0850f, 0.1129f),
        elevatorLeft: H(0.9999f, 0.0000f, -0.0131f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.660f),
        thirdWheel: W(0.250f),
        flapLeft: H(0.9886f, -0.0904f, 0.1201f),
        flapMaxDeg: 45.0f);

    // Nakajima Ki-43-II Hayabusa ("Oscar", Ha-115 IJA fighter; plane-bisected zero-pivot
    // tapered ailerons, Nakajima Fowler "butterfly" combat flaps 40 deg, elevators, vertical
    // sternpost rudder, sliding framed canopy hood, inward-retracting 580x170 mm main gear,
    // and fixed 200x72 mm tailwheel).
    private static readonly KinematicsProfile ProfileKi43 = BuildProfile(
        aileronUpDeg: 24.0f, aileronDownDeg: 18.0f,
        elevatorUpDeg: 28.0f, elevatorDownDeg: 22.0f,
        rudderMaxDeg: 30.0f,
        hasTwinRudder: false,
        slidingCanopyTravelM: 0.54f,
        aileronLeft: H(0.9774f, -0.1045f, 0.1836f),
        elevatorLeft: H(0.9912f, 0.0000f, 0.1325f),
        rudderLeftOrSingle: H(0.0f, 1.0f, 0.0f),
        radiator: RadiatorSpec.None,
        mainWheelLeft: W(0.290f),
        thirdWheel: W(0.100f),
        flapLeft: H(0.9773f, -0.1084f, 0.1821f),
        flapMaxDeg: 40.0f);
}
