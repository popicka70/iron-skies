using System;

namespace IronSkies.Game;

/// <summary>
/// Pure-math, engine-free, allocation-free propeller motion-blur disc and exhaust FX model
/// covering all 26 aircraft (24 propeller aircraft + 2 axial turbojets).
/// Preserves <c>spitfire-mk9</c> bit-identically (exact Rotol 4-blade 1.642 m disc, shader
/// defaults, Merlin 66 12-stub coordinates, dusk flame ramp, and 3.5 s start-up cough smoke).
/// </summary>
public static partial class FleetExhaustAndPropModel
{
    public const int MaxEngines = 4;
    public const int MaxEmittersPerAircraft = 64;
    private const float TwoPi = MathF.PI * 2.0f;

    public static readonly string[] All26Aircraft =
    {
        "a20g", "a6m2", "a6m5", "ar234-b2", "b17g", "b24j", "b25j", "b26b", "d3a1", "g4m1",
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "he177", "hs129", "ju52-3m", "ju87d", "ju88-a4", "ki43", "la5fn", "la7", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "pe2", "po2", "hurricane-mk2b", "il2m3", "il4", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b", "wellington-bx", "ho229-v3", "me163-b1a", "yak1", "yak3", "yak9", "i16", "cr42", "mc202", "sm79", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel",
    };

    public enum ExhaustTopology
    {
        InlineEjectorBanks = 0,
        InlineFlameDampers = 1,
        InlineCollector = 2,
        RadialSideStubs = 3,
        RadialCollectorRing = 4,
        RadialTurboWastegate = 5,
        InlineTurboWastegate = 6,
        AxialTurbojet = 7,
        RocketPlume = 8,
    }

    public readonly record struct Vec3F(float X, float Y, float Z);

    public readonly record struct RgbF(float R, float G, float B);

    public readonly record struct PropBlurProfile(
        bool Enabled,
        int ExpectedEngineCount,
        int BladeCount,
        float NominalRadiusM,
        float InnerRadiusFrac,
        float BladeZOffsetM,
        float PropReductionRatio,
        float MaxEngineRpm,
        RgbF BladeColor,
        RgbF TipColor,
        float TipBandStrength,
        bool CounterRotatingPortEngine);

    public readonly record struct PropBlurUpdate(
        bool DiscVisible,
        bool BladesVisible,
        float RpmNorm,
        float SpinPhaseRad);

    public readonly record struct ExhaustEmitter(
        Vec3F Position,
        Vec3F Direction,
        float PlumeLengthM,
        float StartHalfWidthM,
        float EndHalfWidthM,
        float SmokeScale,
        float SideSign,
        int EngineIndex,
        float PhaseSeed);

    public readonly record struct ExhaustProfile(
        bool Enabled,
        ExhaustTopology Topology,
        int ExpectedEngineCount,
        float MinRunningRpm,
        float IdlePowerRpm,
        float MaxPowerRpm,
        RgbF FlameCoreColor,
        RgbF FlameTipColor,
        float FlameIntensity,
        float ShimmerIntensity,
        bool IsJet,
        float SmokeLateralDriftScale,
        RgbF SmokeTintDark,
        RgbF SmokeTintLight,
        float StartupSmokeDurationSec);

    public struct ExhaustRuntimeState
    {
        public float ExhaustTime;
        public double PrevRpm0;
        public double PrevRpm1;
        public double PrevRpm2;
        public double PrevRpm3;
        public float SmokeAge0;
        public float SmokeAge1;
        public float SmokeAge2;
        public float SmokeAge3;
        public bool Initialized;

        public void Reset()
        {
            ExhaustTime = 0.0f;
            PrevRpm0 = 0.0;
            PrevRpm1 = 0.0;
            PrevRpm2 = 0.0;
            PrevRpm3 = 0.0;
            SmokeAge0 = 1.0f;
            SmokeAge1 = 1.0f;
            SmokeAge2 = 1.0f;
            SmokeAge3 = 1.0f;
            Initialized = true;
        }
    }

    public readonly record struct ExhaustFrameOutput(
        bool AnyPlumeVisible,
        float PrimaryPowerNorm,
        float Power0,
        float Power1,
        float Power2,
        float Power3,
        float DuskFactor,
        float ExhaustTime,
        bool AnySmokeVisible,
        float PrimarySmokeAge,
        float SmokeAge0,
        float SmokeAge1,
        float SmokeAge2,
        float SmokeAge3);

    // Exact Spitfire LF Mk IX shader defaults (100% invariant).
    public static readonly RgbF SpitfireBladeColor = new(0.017f, 0.019f, 0.022f);
    public static readonly RgbF SpitfireTipColor = new(0.46f, 0.31f, 0.042f);
    public static readonly RgbF UsaafTipColor = new(0.50f, 0.35f, 0.048f);
    public static readonly RgbF LuftwaffeRlm70BladeColor = new(0.018f, 0.026f, 0.019f);
    public static readonly RgbF LuftwaffeWornTipColor = new(0.068f, 0.074f, 0.066f);

    public static readonly RgbF SpitfireFlameCore = new(0.48f, 0.58f, 1.45f);
    public static readonly RgbF SpitfireFlameTip = new(0.76f, 0.38f, 1.05f);
    public static readonly RgbF MerlinBlueOrangeCore = new(0.32f, 0.56f, 1.60f);
    public static readonly RgbF MerlinBlueOrangeTip = new(1.48f, 0.40f, 0.08f);
    public static readonly RgbF InlineAmberCore = new(0.50f, 0.55f, 1.42f);
    public static readonly RgbF InlineAmberTip = new(1.32f, 0.44f, 0.12f);
    public static readonly RgbF RadialFlameCore = new(0.68f, 0.52f, 1.12f);
    public static readonly RgbF RadialFlameTip = new(1.38f, 0.44f, 0.12f);
    public static readonly RgbF TurboGlowCore = new(1.18f, 0.48f, 0.18f);
    public static readonly RgbF TurboGlowTip = new(1.00f, 0.30f, 0.12f);
    public static readonly RgbF JetTurbineCore = new(1.38f, 0.48f, 0.14f);
    public static readonly RgbF JetTurbineTip = new(0.36f, 0.48f, 1.28f);

    public static readonly RgbF PistonSmokeDark = new(0.30f, 0.34f, 0.40f);
    public static readonly RgbF PistonSmokeLight = new(0.50f, 0.54f, 0.59f);
    public static readonly RgbF JetHazeDark = new(0.34f, 0.36f, 0.38f);
    public static readonly RgbF JetHazeLight = new(0.54f, 0.55f, 0.56f);

    // Measured Spitfire LF Mk IX Merlin 66 exhaust bores in Godot coords (|X|, Y, Z).
    public static readonly (float AbsX, float Y, float Z)[] SpitfireExhaustStubs =
    {
        (0.390f, 0.362f, -3.242f),
        (0.401f, 0.362f, -3.064f),
        (0.408f, 0.362f, -2.886f),
        (0.412f, 0.362f, -2.708f),
        (0.415f, 0.362f, -2.530f),
        (0.418f, 0.362f, -2.352f),
    };

    private static readonly float[] MultiEngineInitialPhases = { 0.0f, 1.73f, 3.91f, 5.17f };

    public static bool IsJetAircraft(string aircraftId) =>
        aircraftId is "ar234-b2" or "me262-a1a" or "ho229-v3";
    public static bool IsRocketAircraft(string aircraftId) => aircraftId == "me163-b1a";
    public static bool IsDirectThrustAircraft(string aircraftId) => IsJetAircraft(aircraftId) || IsRocketAircraft(aircraftId);

    public static bool UsesShowcasePropBlur(string aircraftId) =>
        ResolvePropBlurProfile(aircraftId).Enabled;

    public static bool UsesShowcaseExhaust(string aircraftId) =>
        ResolveExhaustProfile(aircraftId).Enabled;

    /// <summary>
    /// Converts an engine body coordinate (+X forward, +Y right, +Z down) to Godot local
    /// aircraft coordinates (+X right, +Y up, -Z forward).
    /// </summary>
    public static Vec3F BodyToGodot(double bodyX, double bodyY, double bodyZ) =>
        new((float)bodyY, (float)-bodyZ, (float)-bodyX);

    /// <summary>
    /// Returns true if a child mesh name under a <c>Propeller*</c> contract node represents
    /// rotating propeller blades/tips/cuffs (hidden when the motion-blur disc takes over),
    /// as opposed to a spinner, hub dome, hub cap, root collar, or cooling fan (which stay visible).
    /// </summary>
    public static bool IsPropellerBladeNodeName(string nodeName)
    {
        if (string.IsNullOrEmpty(nodeName))
        {
            return false;
        }
        return nodeName.Contains("Blade", StringComparison.OrdinalIgnoreCase)
            || nodeName.Contains("Tip", StringComparison.OrdinalIgnoreCase);
    }

    public static PropBlurProfile ResolvePropBlurProfile(string aircraftId) => aircraftId switch
    {
        // Spitfire LF Mk IX: 100% invariant showcase baseline (Rotol 4-blade, 1.642 m).
        "spitfire-mk9" => new(true, 1, 4, 1.642f, 0.122f, 0.0f, 0.477f, 3000.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),

        // Single-engine Allied fighters
        "spitfire-mk14" => new(true, 1, 5, 1.590f, 0.115f, 0.0f, 0.510f, 2750.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),
        "p51d-25" => new(true, 1, 4, 1.900f, 0.112f, 0.0f, 0.479f, 3000.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "p47b" or "p47d-25" => new(true, 1, 4, 1.855f, 0.115f, 0.0f, 0.500f, 2700.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "tempest-v" => new(true, 1, 4, 2.135f, 0.105f, 0.0f, 0.274f, 3700.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),
        "typhoon-1b" => new(true, 1, 3, 2.135f, 0.105f, 0.0f, 0.274f, 3700.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),

        // Single-engine Luftwaffe fighters (RLM 70 black-green blades, subtle metal tip edge)
        "bf109-f2" or "bf109-g6" => new(true, 1, 3, 1.501f, 0.128f, 0.0f, 0.593f, 2800.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),
        "bf109-k4" => new(true, 1, 3, 1.501f, 0.128f, 0.0f, 0.532f, 2800.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),
        "fw190-a8" => new(true, 1, 3, 1.661f, 0.130f, 0.0f, 0.540f, 2700.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),
        "fw190-d9" => new(true, 1, 3, 1.751f, 0.115f, 0.0f, 0.417f, 3000.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),

        // Twin-engine fighters & bombers
        "p38j" => new(true, 2, 3, 1.755f, 0.125f, 0.150f, 0.500f, 3000.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, true),
        "mosquito-fb6" => new(true, 2, 3, 1.905f, 0.210f, 0.0f, 0.477f, 3000.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),
        "bf110-g4" => new(true, 2, 3, 1.700f, 0.155f, 0.0f, 0.593f, 2800.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),
        "a20g" => new(true, 2, 3, 1.755f, 0.132f, 0.0f, 0.5625f, 2600.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "b25j" => new(true, 2, 3, 1.920f, 0.130f, 0.0f, 0.5625f, 2600.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "b26b" => new(true, 2, 4, 2.055f, 0.155f, 0.0f, 0.500f, 2600.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "c47" => new(true, 2, 3, 1.753f, 0.095f, 0.0f, 0.5625f, 2700.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "he111-h16" => new(true, 2, 3, 1.750f, 0.215f, 0.0f, 0.645f, 2600.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),
        "ju88-a4" => new(true, 2, 3, 1.680f, 0.198f, 0.0f, 0.645f, 2400.0f, LuftwaffeRlm70BladeColor, LuftwaffeWornTipColor, 0.18f, false),

        // Tri-engine transport (Ju 52/3m: 2-blade metal props with yellow tips)
        "ju52-3m" => new(true, 3, 2, 1.450f, 0.162f, 0.0f, 1.000f, 2050.0f, SpitfireBladeColor, UsaafTipColor, 0.85f, false),

        // Quad-engine heavy bombers
        "b17g" => new(true, 4, 3, 1.765f, 0.092f, 0.0f, 0.5625f, 2500.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "b24j" => new(true, 4, 3, 1.765f, 0.090f, 0.0f, 0.5625f, 2700.0f, SpitfireBladeColor, UsaafTipColor, 1.0f, false),
        "lancaster-b1" => new(true, 4, 3, 1.980f, 0.175f, 0.0f, 0.477f, 3000.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),
        "halifax-b3" => new(true, 4, 3, 1.980f, 0.098f, 0.0f, 0.444f, 2800.0f, SpitfireBladeColor, SpitfireTipColor, 1.0f, false),

        // Axial turbojets: static compressor faces untouched (0 propeller blur discs).
        "ar234-b2" => new(false, 2, 0, 0.0f, 0.0f, 0.0f, 0.0f, 8700.0f, SpitfireBladeColor, SpitfireTipColor, 0.0f, false),
        "me262-a1a" => new(false, 2, 0, 0.0f, 0.0f, 0.0f, 0.0f, 8700.0f, SpitfireBladeColor, SpitfireTipColor, 0.0f, false),

        _ => TryResolveWave3PropBlurProfile(aircraftId, out var w3p) ? w3p : new(false, 0, 0, 0.0f, 0.122f, 0.0f, 0.477f, 3000.0f, SpitfireBladeColor, SpitfireTipColor, 0.0f, false),
    };

    /// <summary>
    /// Resolves the propeller blur disc radius using measured blade-node bounds when plausible,
    /// falling back to the calibrated nominal radius. Locks <c>spitfire-mk9</c> to 1.642 m and
    /// jets to 0 m.
    /// </summary>
    public static float ResolveDiscRadius(string aircraftId, float measuredBladeRadiusM)
    {
        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            return 1.642f;
        }

        PropBlurProfile profile = ResolvePropBlurProfile(aircraftId);
        if (!profile.Enabled || profile.NominalRadiusM <= 0.0f)
        {
            return 0.0f;
        }

        if (float.IsFinite(measuredBladeRadiusM)
            && measuredBladeRadiusM >= profile.NominalRadiusM * 0.80f
            && measuredBladeRadiusM <= profile.NominalRadiusM * 1.25f)
        {
            return measuredBladeRadiusM;
        }

        return profile.NominalRadiusM;
    }

    public static float GetInitialPhaseRad(string aircraftId, int engineIndex)
    {
        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal) || engineIndex <= 0)
        {
            return 0.0f;
        }
        return MultiEngineInitialPhases[engineIndex % MultiEngineInitialPhases.Length];
    }

    /// <summary>
    /// Steps a single propeller motion-blur disc state (0 B allocation). Preserves
    /// <c>spitfire-mk9</c> bit-identically.
    /// </summary>
    public static PropBlurUpdate StepPropBlur(
        string aircraftId,
        in PropBlurProfile profile,
        int engineIndex,
        double rpm,
        double deltaSec,
        float prevPhaseRad)
    {
        if (!profile.Enabled)
        {
            return new PropBlurUpdate(false, true, 0.0f, prevPhaseRad);
        }

        double safeRpm = double.IsFinite(rpm) ? rpm : 0.0;
        double safeDt = double.IsFinite(deltaSec) && deltaSec > 0.0 ? deltaSec : 0.0;
        float safePrev = float.IsFinite(prevPhaseRad) ? prevPhaseRad : 0.0f;

        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            bool spSpinning = safeRpm > 320.0;
            bool spBlades = safeRpm <= 550.0;
            if (!spSpinning)
            {
                return new PropBlurUpdate(false, spBlades, 0.0f, safePrev);
            }
            float spRpmNorm = Math.Clamp((float)((safeRpm - 320.0) / 2380.0), 0.0f, 1.0f);
            float spPhase = (safePrev + (float)(safeRpm / 60.0) * 0.477f * 0.65f * (float)safeDt) % TwoPi;
            return new PropBlurUpdate(true, spBlades, spRpmNorm, spPhase);
        }

        bool spinning = safeRpm > 320.0;
        bool bladesVisible = safeRpm <= 550.0;
        if (!spinning)
        {
            return new PropBlurUpdate(false, bladesVisible, 0.0f, safePrev);
        }

        float normSpan = MathF.Max(1200.0f, profile.MaxEngineRpm * 0.90f - 320.0f);
        float rpmNorm = Math.Clamp((float)((safeRpm - 320.0) / normSpan), 0.0f, 1.0f);
        float spinDir = profile.CounterRotatingPortEngine && engineIndex == 0 ? -1.0f : 1.0f;
        float multiDesync = engineIndex > 0 ? 1.0f + engineIndex * 0.017f : 1.0f;
        float deltaPhase = spinDir * (float)(safeRpm / 60.0) * profile.PropReductionRatio * 0.65f * multiDesync * (float)safeDt;
        float phase = (safePrev + deltaPhase) % TwoPi;
        if (phase < 0.0f)
        {
            phase += TwoPi;
        }
        return new PropBlurUpdate(true, bladesVisible, rpmNorm, phase);
    }

    public static ExhaustProfile ResolveExhaustProfile(string aircraftId) => aircraftId switch
    {
        // Spitfire LF Mk IX: 100% invariant Merlin 66 showcase baseline.
        "spitfire-mk9" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 3000.0f,
            SpitfireFlameCore, SpitfireFlameTip, 1.0f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),

        // Single-engine inline / V-12 / H-24 fighters
        "spitfire-mk14" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2750.0f,
            SpitfireFlameCore, SpitfireFlameTip, 1.05f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "p51d-25" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 3000.0f,
            MerlinBlueOrangeCore, MerlinBlueOrangeTip, 1.25f, 1.05f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "bf109-f2" or "bf109-g6" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2800.0f,
            InlineAmberCore, InlineAmberTip, 1.05f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "bf109-k4" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 2800.0f,
            InlineAmberCore, InlineAmberTip, 1.10f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "fw190-d9" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 450.0f, 3000.0f,
            InlineAmberCore, InlineAmberTip, 1.05f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "tempest-v" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 500.0f, 3700.0f,
            MerlinBlueOrangeCore, MerlinBlueOrangeTip, 1.10f, 1.05f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "typhoon-1b" => new(true, ExhaustTopology.InlineEjectorBanks, 1, 180.0f, 500.0f, 3700.0f,
            MerlinBlueOrangeCore, MerlinBlueOrangeTip, 1.10f, 1.05f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),

        // Single-engine radial fighters
        "p47b" or "p47d-25" => new(true, ExhaustTopology.RadialSideStubs, 1, 180.0f, 450.0f, 2700.0f,
            RadialFlameCore, RadialFlameTip, 1.05f, 1.15f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.6f),
        "fw190-a8" => new(true, ExhaustTopology.RadialSideStubs, 1, 180.0f, 450.0f, 2700.0f,
            RadialFlameCore, RadialFlameTip, 1.00f, 1.10f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.6f),

        // Twin-engine inline / V-12
        "mosquito-fb6" => new(true, ExhaustTopology.InlineEjectorBanks, 2, 180.0f, 450.0f, 3000.0f,
            SpitfireFlameCore, SpitfireFlameTip, 1.00f, 1.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "p38j" => new(true, ExhaustTopology.InlineTurboWastegate, 2, 180.0f, 450.0f, 3000.0f,
            MerlinBlueOrangeCore, MerlinBlueOrangeTip, 0.80f, 1.05f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "bf110-g4" => new(true, ExhaustTopology.InlineFlameDampers, 2, 180.0f, 450.0f, 2800.0f,
            InlineAmberCore, InlineAmberTip, 0.55f, 1.0f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.5f),
        "he111-h16" => new(true, ExhaustTopology.InlineCollector, 2, 180.0f, 450.0f, 2600.0f,
            InlineAmberCore, InlineAmberTip, 0.85f, 1.0f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.6f),
        "ju88-a4" => new(true, ExhaustTopology.InlineCollector, 2, 180.0f, 450.0f, 2400.0f,
            InlineAmberCore, InlineAmberTip, 0.85f, 1.0f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.6f),

        // Twin & tri-engine radials
        "a20g" => new(true, ExhaustTopology.RadialSideStubs, 2, 180.0f, 450.0f, 2600.0f,
            RadialFlameCore, RadialFlameTip, 0.95f, 1.05f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.6f),
        "b25j" => new(true, ExhaustTopology.RadialSideStubs, 2, 180.0f, 450.0f, 2600.0f,
            RadialFlameCore, RadialFlameTip, 0.95f, 1.05f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.6f),
        "b26b" => new(true, ExhaustTopology.RadialSideStubs, 2, 180.0f, 450.0f, 2600.0f,
            RadialFlameCore, RadialFlameTip, 0.95f, 1.10f, false, 0.9f, PistonSmokeDark, PistonSmokeLight, 3.6f),
        "c47" => new(true, ExhaustTopology.RadialCollectorRing, 2, 180.0f, 450.0f, 2700.0f,
            RadialFlameCore, RadialFlameTip, 0.80f, 1.10f, false, 0.85f, PistonSmokeDark, PistonSmokeLight, 3.8f),
        "ju52-3m" => new(true, ExhaustTopology.RadialCollectorRing, 3, 180.0f, 420.0f, 2050.0f,
            RadialFlameCore, RadialFlameTip, 0.80f, 1.05f, false, 0.85f, PistonSmokeDark, PistonSmokeLight, 3.8f),

        // Quad-engine heavy bombers
        "b17g" => new(true, ExhaustTopology.RadialTurboWastegate, 4, 180.0f, 450.0f, 2500.0f,
            TurboGlowCore, TurboGlowTip, 0.85f, 1.25f, false, 0.70f, PistonSmokeDark, PistonSmokeLight, 3.8f),
        "b24j" => new(true, ExhaustTopology.RadialTurboWastegate, 4, 180.0f, 450.0f, 2700.0f,
            TurboGlowCore, TurboGlowTip, 0.85f, 1.25f, false, 0.70f, PistonSmokeDark, PistonSmokeLight, 3.8f),
        "halifax-b3" => new(true, ExhaustTopology.RadialCollectorRing, 4, 180.0f, 450.0f, 2800.0f,
            RadialFlameCore, RadialFlameTip, 0.80f, 1.10f, false, 0.80f, PistonSmokeDark, PistonSmokeLight, 3.8f),
        "lancaster-b1" => new(true, ExhaustTopology.InlineFlameDampers, 4, 180.0f, 450.0f, 3000.0f,
            SpitfireFlameCore, SpitfireFlameTip, 0.60f, 1.0f, false, 0.85f, PistonSmokeDark, PistonSmokeLight, 3.6f),

        // Twin axial turbojets (rear tailpipe heat shimmer + subtle dusk/night turbine glow + spool haze)
        "me262-a1a" => new(true, ExhaustTopology.AxialTurbojet, 2, 1200.0f, 2800.0f, 8700.0f,
            JetTurbineCore, JetTurbineTip, 1.15f, 1.60f, true, 0.14f, JetHazeDark, JetHazeLight, 4.0f),
        "ar234-b2" => new(true, ExhaustTopology.AxialTurbojet, 2, 1200.0f, 2800.0f, 8700.0f,
            JetTurbineCore, JetTurbineTip, 1.15f, 1.60f, true, 0.14f, JetHazeDark, JetHazeLight, 4.0f),

        _ => TryResolveWave3ExhaustProfile(aircraftId, out var w3e) ? w3e : new(false, ExhaustTopology.InlineEjectorBanks, 0, 180.0f, 450.0f, 3000.0f,
            SpitfireFlameCore, SpitfireFlameTip, 0.0f, 0.0f, false, 1.0f, PistonSmokeDark, PistonSmokeLight, 3.5f),
    };

    /// <summary>
    /// Generates all exhaust emitter anchors in Godot local coordinates (+X right, +Y up, -Z forward)
    /// into <paramref name="destination"/> with 0 B heap allocation. Returns the emitter count.
    /// <c>spitfire-mk9</c> emits the exact 12 Merlin 66 stub positions verbatim.
    /// </summary>
    public static int GenerateExhaustEmitters(
        string aircraftId,
        ReadOnlySpan<Vec3F> enginePropPositions,
        Span<ExhaustEmitter> destination)
    {
        ExhaustProfile profile = ResolveExhaustProfile(aircraftId);
        if (!profile.Enabled || destination.Length == 0)
        {
            return 0;
        }

        int count = 0;

        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            int stubCounter = 0;
            for (int sideIdx = 0; sideIdx < 2; sideIdx++)
            {
                float side = sideIdx == 0 ? -1.0f : 1.0f;
                for (int i = 0; i < SpitfireExhaustStubs.Length && count < destination.Length; i++)
                {
                    var (absX, y, z) = SpitfireExhaustStubs[i];
                    var origin = new Vec3F(side * (absX + 0.015f), y, z + 0.025f);
                    var dir = Normalize(new Vec3F(side * 0.16f, -0.02f, 1.0f));
                    float seed = (stubCounter * 0.37f) % 1.0f;
                    stubCounter++;
                    destination[count++] = new ExhaustEmitter(
                        Position: origin,
                        Direction: dir,
                        PlumeLengthM: 0.52f,
                        StartHalfWidthM: 0.030f,
                        EndHalfWidthM: 0.085f,
                        SmokeScale: 1.0f,
                        SideSign: side,
                        EngineIndex: 0,
                        PhaseSeed: seed);
                }
            }
            return count;
        }

        // Resolve engine hub anchors (use actual loaded Propeller* positions when provided,
        // otherwise use canonical GLB hub positions so pure tests & fallback visuals stay aligned).
        Span<Vec3F> hubs = stackalloc Vec3F[MaxEngines];
        int engineCount = ResolveEngineHubAnchors(aircraftId, enginePropPositions, hubs);
        int emitterCounter = 0;

        for (int engIdx = 0; engIdx < engineCount && count < destination.Length; engIdx++)
        {
            Vec3F hub = hubs[engIdx];
            count = AppendEngineEmitters(
                aircraftId, engIdx, hub, ref emitterCounter, destination, count);
        }

        return count;
    }

    /// <summary>
    /// Advances per-frame exhaust flame/shimmer and start-up cough smoke state across up to 4 engines
    /// with 0 B heap allocation. Preserves <c>spitfire-mk9</c> bit-identically.
    /// </summary>
    public static ExhaustFrameOutput StepExhaust(
        string aircraftId,
        in ExhaustProfile profile,
        ref ExhaustRuntimeState state,
        double rpm0,
        double rpm1,
        double rpm2,
        double rpm3,
        int engineCount,
        double gearPosition,
        float sunElevationSin,
        double deltaSec)
    {
        if (!state.Initialized)
        {
            state.Reset();
        }

        if (!profile.Enabled)
        {
            return new ExhaustFrameOutput(
                false, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, state.ExhaustTime,
                false, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f);
        }

        double dt = double.IsFinite(deltaSec) && deltaSec > 0.0 ? deltaSec : 0.0;
        float safeSun = float.IsFinite(sunElevationSin) ? sunElevationSin : 0.5f;
        double safeGear = double.IsFinite(gearPosition) ? gearPosition : 0.0;

        double r0 = double.IsFinite(rpm0) ? rpm0 : 0.0;
        double r1 = engineCount > 1 && double.IsFinite(rpm1) ? rpm1 : r0;
        double r2 = engineCount > 2 && double.IsFinite(rpm2) ? rpm2 : r1;
        double r3 = engineCount > 3 && double.IsFinite(rpm3) ? rpm3 : r2;

        // Spitfire LF Mk IX: preserve exact legacy arithmetic verbatim.
        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            bool spRunning = r0 > 180.0;
            float spPower = 0.0f;
            float spDusk = 0.0f;
            if (spRunning)
            {
                state.ExhaustTime = (state.ExhaustTime + (float)dt) % 1000.0f;
                spPower = Math.Clamp((float)((r0 - 450.0) / 2550.0), 0.0f, 1.0f);
                spDusk = Math.Clamp((0.25f - safeSun) / 0.20f, 0.0f, 1.0f);
            }

            if (state.PrevRpm0 < 180.0 && r0 >= 180.0 && safeGear > 0.5)
            {
                state.SmokeAge0 = 0.0f;
            }
            state.PrevRpm0 = r0;

            bool spSmokeActive = false;
            if (state.SmokeAge0 < 1.0f)
            {
                state.SmokeAge0 += (float)dt / 3.5f;
                spSmokeActive = state.SmokeAge0 < 1.0f;
            }

            return new ExhaustFrameOutput(
                AnyPlumeVisible: spRunning,
                PrimaryPowerNorm: spPower,
                Power0: spPower,
                Power1: spPower,
                Power2: spPower,
                Power3: spPower,
                DuskFactor: spDusk,
                ExhaustTime: state.ExhaustTime,
                AnySmokeVisible: spSmokeActive,
                PrimarySmokeAge: state.SmokeAge0,
                SmokeAge0: state.SmokeAge0,
                SmokeAge1: state.SmokeAge0,
                SmokeAge2: state.SmokeAge0,
                SmokeAge3: state.SmokeAge0);
        }

        int nEng = Math.Clamp(engineCount > 0 ? engineCount : profile.ExpectedEngineCount, 1, MaxEngines);
        float minRpm = profile.MinRunningRpm;
        float idleRpm = profile.IdlePowerRpm;
        float spanRpm = MathF.Max(500.0f, profile.MaxPowerRpm - idleRpm);

        float EvalPower(double rpm, int idx) =>
            idx < nEng && rpm > minRpm
                ? Math.Clamp((float)((rpm - idleRpm) / spanRpm), 0.02f, 1.0f)
                : 0.0f;

        float p0 = EvalPower(r0, 0);
        float p1 = EvalPower(r1, 1);
        float p2 = EvalPower(r2, 2);
        float p3 = EvalPower(r3, 3);
        float maxPower = MathF.Max(MathF.Max(p0, p1), MathF.Max(p2, p3));
        bool anyRunning = maxPower > 0.0f;

        float dusk = profile.IsJet
            ? Math.Clamp((0.30f - safeSun) / 0.22f, 0.0f, 1.0f)
            : Math.Clamp((0.25f - safeSun) / 0.20f, 0.0f, 1.0f);

        if (anyRunning)
        {
            state.ExhaustTime = (state.ExhaustTime + (float)dt) % 1000.0f;
        }

        float dur = MathF.Max(1.0f, profile.StartupSmokeDurationSec);
        StepEngineSmoke(r0, ref state.PrevRpm0, ref state.SmokeAge0, minRpm, safeGear, dt, dur, 0 < nEng);
        StepEngineSmoke(r1, ref state.PrevRpm1, ref state.SmokeAge1, minRpm, safeGear, dt, dur, 1 < nEng);
        StepEngineSmoke(r2, ref state.PrevRpm2, ref state.SmokeAge2, minRpm, safeGear, dt, dur, 2 < nEng);
        StepEngineSmoke(r3, ref state.PrevRpm3, ref state.SmokeAge3, minRpm, safeGear, dt, dur, 3 < nEng);

        float minSmokeAge = MathF.Min(MathF.Min(state.SmokeAge0, state.SmokeAge1), MathF.Min(state.SmokeAge2, state.SmokeAge3));
        bool anySmoke = minSmokeAge < 1.0f;

        return new ExhaustFrameOutput(
            AnyPlumeVisible: anyRunning,
            PrimaryPowerNorm: maxPower,
            Power0: p0,
            Power1: p1,
            Power2: p2,
            Power3: p3,
            DuskFactor: dusk,
            ExhaustTime: state.ExhaustTime,
            AnySmokeVisible: anySmoke,
            PrimarySmokeAge: minSmokeAge,
            SmokeAge0: state.SmokeAge0,
            SmokeAge1: state.SmokeAge1,
            SmokeAge2: state.SmokeAge2,
            SmokeAge3: state.SmokeAge3);
    }

    private static void StepEngineSmoke(
        double rpm,
        ref double prevRpm,
        ref float smokeAge,
        float minRunningRpm,
        double gearPosition,
        double dt,
        float durationSec,
        bool present)
    {
        if (!present)
        {
            smokeAge = 1.0f;
            prevRpm = 0.0;
            return;
        }

        if (prevRpm < minRunningRpm && rpm >= minRunningRpm && gearPosition > 0.5)
        {
            smokeAge = 0.0f;
        }
        prevRpm = rpm;

        if (smokeAge < 1.0f)
        {
            smokeAge += (float)dt / durationSec;
            if (smokeAge >= 1.0f)
            {
                smokeAge = 1.0f;
            }
        }
    }

    private static int ResolveEngineHubAnchors(
        string aircraftId,
        ReadOnlySpan<Vec3F> provided,
        Span<Vec3F> hubs)
    {
        if (provided.Length > 0)
        {
            int n = Math.Min(provided.Length, MaxEngines);
            for (int i = 0; i < n; i++)
            {
                hubs[i] = provided[i];
            }
            return n;
        }

        // Canonical GLB Propeller* node origins (Godot local metres) for fallback / pure unit tests.
        switch (aircraftId)
        {
            case "spitfire-mk9": hubs[0] = new(0.0f, 0.230f, -3.834f); return 1;
            case "spitfire-mk14": hubs[0] = new(0.0f, 0.150f, -4.380f); return 1;
            case "p51d-25": hubs[0] = new(0.0f, -0.057f, -4.217f); return 1;
            case "p47b": hubs[0] = new(0.0f, 0.000f, -3.040f); return 1;
            case "p47d-25": hubs[0] = new(0.0f, -0.720f, -4.090f); return 1;
            case "bf109-f2": case "bf109-g6": hubs[0] = new(0.0f, 0.060f, -3.145f); return 1;
            case "bf109-k4": hubs[0] = new(0.0f, 0.060f, -3.145f); return 1;
            case "fw190-a8": hubs[0] = new(0.0f, -0.020f, -3.445f); return 1;
            case "fw190-d9": hubs[0] = new(0.0f, 0.000f, -4.050f); return 1;
            case "tempest-v": hubs[0] = new(0.0f, 0.000f, -4.130f); return 1;
            case "typhoon-1b": hubs[0] = new(0.0f, -0.050f, -4.020f); return 1;

            case "a20g": hubs[0] = new(-2.565f, 0.835f, -1.620f); hubs[1] = new(2.565f, 0.835f, -1.620f); return 2;
            case "ar234-b2": hubs[0] = new(-2.000f, -0.195f, -1.500f); hubs[1] = new(2.000f, -0.195f, -1.500f); return 2;
            case "b25j": hubs[0] = new(-2.850f, 0.120f, -1.990f); hubs[1] = new(2.850f, 0.120f, -1.990f); return 2;
            case "b26b": hubs[0] = new(-3.550f, -0.500f, -2.600f); hubs[1] = new(3.550f, -0.500f, -2.600f); return 2;
            case "bf110-g4": hubs[0] = new(-2.420f, 0.000f, -2.580f); hubs[1] = new(2.420f, 0.000f, -2.580f); return 2;
            case "c47": hubs[0] = new(-2.820f, -1.040f, -4.140f); hubs[1] = new(2.820f, -1.040f, -4.140f); return 2;
            case "he111-h16": hubs[0] = new(-2.840f, -0.440f, -3.725f); hubs[1] = new(2.840f, -0.440f, -3.725f); return 2;
            case "ju88-a4": hubs[0] = new(-2.720f, 0.855f, -3.140f); hubs[1] = new(2.720f, 0.855f, -3.140f); return 2;
            case "me262-a1a": hubs[0] = new(-2.220f, -0.772f, -1.564f); hubs[1] = new(2.220f, -0.772f, -1.564f); return 2;
            case "mosquito-fb6": hubs[0] = new(-2.489f, -0.120f, -2.830f); hubs[1] = new(2.489f, -0.120f, -2.830f); return 2;
            case "p38j": hubs[0] = new(-2.430f, -0.240f, -2.400f); hubs[1] = new(2.430f, -0.240f, -2.400f); return 2;

            case "ju52-3m":
                hubs[0] = new(0.000f, 0.300f, -4.540f);
                hubs[1] = new(-3.950f, -0.660f, -3.020f);
                hubs[2] = new(3.950f, -0.660f, -3.020f);
                return 3;

            case "b17g":
                hubs[0] = new(-3.220f, -0.520f, -3.277f);
                hubs[1] = new(3.220f, -0.520f, -3.277f);
                hubs[2] = new(-6.720f, -0.440f, -2.777f);
                hubs[3] = new(6.720f, -0.440f, -2.777f);
                return 4;

            case "b24j":
                hubs[0] = new(-3.378f, 0.620f, -2.610f);
                hubs[1] = new(3.378f, 0.620f, -2.610f);
                hubs[2] = new(-7.798f, 0.680f, -2.400f);
                hubs[3] = new(7.798f, 0.680f, -2.400f);
                return 4;

            case "halifax-b3":
                hubs[0] = new(-3.780f, -0.410f, -3.810f);
                hubs[1] = new(3.780f, -0.410f, -3.810f);
                hubs[2] = new(-7.720f, -0.230f, -2.880f);
                hubs[3] = new(7.720f, -0.230f, -2.880f);
                return 4;

            case "lancaster-b1":
                hubs[0] = new(-3.500f, -0.350f, -3.970f);
                hubs[1] = new(3.500f, -0.350f, -3.970f);
                hubs[2] = new(-7.650f, 0.070f, -3.069f);
                hubs[3] = new(7.650f, 0.070f, -3.069f);
                return 4;

            default: if (TryGetWave3PropHubs(aircraftId, hubs, out int w3c)) return w3c; hubs[0] = new(0.0f, 0.0f, -3.5f); return 1;
        }
    }

    private static int AppendEngineEmitters(
        string aircraftId,
        int engineIndex,
        Vec3F hub,
        ref int emitterCounter,
        Span<ExhaustEmitter> dst,
        int count)
    {
        float outboardSign = hub.X < -0.1f ? -1.0f : (hub.X > 0.1f ? 1.0f : 1.0f);

        switch (aircraftId)
        {
            // Single-engine inline / V-12 / H-24 (6 stubs per bank = 12 per engine, hugging measured cowl banks)
            case "p51d-25":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.464f, xAft: 0.487f, yFront: 0.090f, yAft: 0.090f, // open ends of the stubs (spec 0141)
                    zFront: 0.677f, zAft: 1.447f,
                    outwardDirX: 0.18f, dirY: -0.02f,
                    lengthM: 0.74f, startHalfW: 0.036f, endHalfW: 0.095f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            case "spitfire-mk14":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.468f, xAft: 0.468f, yFront: 0.100f, yAft: 0.100f,
                    zFront: 0.75f, zAft: 1.80f,
                    outwardDirX: 0.16f, dirY: -0.02f,
                    lengthM: 0.55f, startHalfW: 0.031f, endHalfW: 0.086f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            case "bf109-f2": case "bf109-g6":
            case "bf109-k4":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.312f, xAft: 0.312f, yFront: -0.221f, yAft: -0.221f,
                    zFront: 0.60f, zAft: 1.38f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.48f, startHalfW: 0.028f, endHalfW: 0.080f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);

            case "fw190-d9":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.502f, xAft: 0.585f, yFront: -0.255f, yAft: -0.266f,
                    zFront: 0.84f, zAft: 1.66f,
                    outwardDirX: 0.18f, dirY: -0.02f,
                    lengthM: 0.52f, startHalfW: 0.030f, endHalfW: 0.084f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            case "tempest-v":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.630f, xAft: 0.612f, yFront: -0.055f, yAft: -0.052f,
                    zFront: 0.75f, zAft: 1.70f,
                    outwardDirX: 0.17f, dirY: -0.02f,
                    lengthM: 0.54f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            case "typhoon-1b":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.625f, xAft: 0.606f, yFront: -0.060f, yAft: -0.057f,
                    zFront: 0.75f, zAft: 1.70f,
                    outwardDirX: 0.17f, dirY: -0.02f,
                    lengthM: 0.54f, startHalfW: 0.032f, endHalfW: 0.088f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            // Single-engine radials (lower/side collector stubs behind the cowling)
            case "p47b":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 3, xFront: 0.560f, xAft: 0.580f, yFront: -0.560f, yAft: -0.580f,
                    zFront: 1.35f, zAft: 1.95f, outwardDirX: 0.20f, dirY: -0.04f, lengthM: 0.64f, startHalfW: 0.048f, endHalfW: 0.118f, smokeScale: 1.15f, ref emitterCounter, dst, count);
            case "p47d-25":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 3, xFront: 0.672f, xAft: 0.692f, yFront: -0.382f, yAft: -0.382f,
                    zFront: 0.99f, zAft: 1.47f, outwardDirX: 0.20f, dirY: -0.04f, lengthM: 0.64f, startHalfW: 0.048f, endHalfW: 0.118f, smokeScale: 1.15f, ref emitterCounter, dst, count);

            case "fw190-a8":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 3,
                    xFront: 0.595f, xAft: 0.625f, yFront: -0.220f, yAft: -0.300f,
                    zFront: 1.02f, zAft: 1.48f,
                    outwardDirX: 0.18f, dirY: -0.04f,
                    lengthM: 0.56f, startHalfW: 0.044f, endHalfW: 0.105f, smokeScale: 1.10f,
                    ref emitterCounter, dst, count);

            // Twin-engine inline / V-12
            case "mosquito-fb6":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 6,
                    xFront: 0.482f, xAft: 0.496f, yFront: 0.154f, yAft: 0.138f,
                    zFront: 0.60f, zAft: 1.18f,
                    outwardDirX: 0.16f, dirY: -0.02f,
                    lengthM: 0.52f, startHalfW: 0.030f, endHalfW: 0.085f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);

            case "p38j":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.575f, xAft: 0.575f, yFront: 0.145f, yAft: 0.145f,
                    zFront: 0.92f, zAft: 1.82f,
                    outwardDirX: 0.16f, dirY: -0.01f,
                    lengthM: 0.54f, startHalfW: 0.036f, endHalfW: 0.092f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);

            case "bf110-g4":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.595f, xAft: 0.595f, yFront: -0.140f, yAft: -0.140f,
                    zFront: 0.36f, zAft: 1.36f,
                    outwardDirX: 0.15f, dirY: -0.02f,
                    lengthM: 0.50f, startHalfW: 0.036f, endHalfW: 0.090f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);

            case "he111-h16":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.765f, xAft: 0.765f, yFront: -0.125f, yAft: -0.125f,
                    zFront: 0.64f, zAft: 1.66f,
                    outwardDirX: 0.16f, dirY: -0.02f,
                    lengthM: 0.58f, startHalfW: 0.040f, endHalfW: 0.098f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            case "ju88-a4":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.745f, xAft: 0.745f, yFront: -0.310f, yAft: -0.310f,
                    zFront: 0.88f, zAft: 1.78f,
                    outwardDirX: 0.16f, dirY: -0.02f,
                    lengthM: 0.58f, startHalfW: 0.040f, endHalfW: 0.098f, smokeScale: 1.0f,
                    ref emitterCounter, dst, count);

            // Twin-engine radials (side radial exhaust stub rows)
            case "a20g":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.645f, xAft: 0.645f, yFront: -0.400f, yAft: -0.400f,
                    zFront: 0.86f, zAft: 1.70f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.58f, startHalfW: 0.042f, endHalfW: 0.105f, smokeScale: 1.05f,
                    ref emitterCounter, dst, count);

            case "b25j":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.645f, xAft: 0.645f, yFront: -0.340f, yAft: -0.340f,
                    zFront: 0.60f, zAft: 1.42f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.60f, startHalfW: 0.044f, endHalfW: 0.108f, smokeScale: 1.05f,
                    ref emitterCounter, dst, count);

            case "b26b":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.725f, xAft: 0.725f, yFront: -0.420f, yAft: -0.420f,
                    zFront: 1.04f, zAft: 1.88f,
                    outwardDirX: 0.18f, dirY: -0.03f,
                    lengthM: 0.64f, startHalfW: 0.046f, endHalfW: 0.115f, smokeScale: 1.10f,
                    ref emitterCounter, dst, count);

            // C-47: single outboard collector tailpipe per nacelle
            case "c47":
                return AppendSingleEmitter(
                    pos: new Vec3F(hub.X + outboardSign * 0.785f, hub.Y - 0.420f, hub.Z + 1.76f),
                    dir: Normalize(new Vec3F(outboardSign * 0.12f, -0.04f, 1.0f)),
                    lengthM: 0.88f, startHalfW: 0.068f, endHalfW: 0.155f, smokeScale: 1.25f,
                    sideSign: outboardSign, engineIndex: engineIndex,
                    ref emitterCounter, dst, count);

            // Ju 52/3m: twin lower collector tailpipes per BMW 132 radial (nose + port/stbd wings)
            case "ju52-3m":
            {
                bool isNose = MathF.Abs(hub.X) < 0.5f;
                float yOff = isNose ? -0.460f : -0.360f;
                float zOff = isNose ? 1.700f : 1.580f;
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 1,
                    xFront: 0.750f, xAft: 0.750f, yFront: yOff, yAft: yOff,
                    zFront: zOff, zAft: zOff,
                    outwardDirX: 0.14f, dirY: -0.05f,
                    lengthM: 0.82f, startHalfW: 0.062f, endHalfW: 0.145f, smokeScale: 1.20f,
                    ref emitterCounter, dst, count);
            }

            // Quad-engine heavy bombers
            case "b17g":
            {
                // Inner nacelles (|X| < 5 m) have longer turbo ducting than outer nacelles.
                bool isInner = MathF.Abs(hub.X) < 5.0f;
                float zOff = isInner ? 3.98f : 3.08f;
                float yOff = isInner ? -0.44f : -0.50f;
                return AppendSingleEmitter(
                    pos: new Vec3F(hub.X + outboardSign * 0.18f, hub.Y + yOff, hub.Z + zOff),
                    dir: Normalize(new Vec3F(outboardSign * 0.06f, -0.05f, 1.0f)),
                    lengthM: 0.96f, startHalfW: 0.082f, endHalfW: 0.185f, smokeScale: 1.35f,
                    sideSign: outboardSign, engineIndex: engineIndex,
                    ref emitterCounter, dst, count);
            }

            case "b24j":
                return AppendSingleEmitter(
                    pos: new Vec3F(hub.X + outboardSign * 0.19f, hub.Y - 0.59f, hub.Z + 2.58f),
                    dir: Normalize(new Vec3F(outboardSign * 0.06f, -0.05f, 1.0f)),
                    lengthM: 0.92f, startHalfW: 0.080f, endHalfW: 0.180f, smokeScale: 1.35f,
                    sideSign: outboardSign, engineIndex: engineIndex,
                    ref emitterCounter, dst, count);

            case "halifax-b3":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 1,
                    xFront: 0.590f, xAft: 0.590f, yFront: -0.250f, yAft: -0.250f,
                    zFront: 2.38f, zAft: 2.38f,
                    outwardDirX: 0.12f, dirY: -0.04f,
                    lengthM: 0.88f, startHalfW: 0.068f, endHalfW: 0.155f, smokeScale: 1.25f,
                    ref emitterCounter, dst, count);

            case "lancaster-b1":
                return AppendSymmetricBank(hub, engineIndex, stubsPerSide: 4,
                    xFront: 0.745f, xAft: 0.745f, yFront: 0.045f, yAft: 0.045f,
                    zFront: 0.62f, zAft: 1.72f,
                    outwardDirX: 0.14f, dirY: -0.02f,
                    lengthM: 0.54f, startHalfW: 0.036f, endHalfW: 0.092f, smokeScale: 0.95f,
                    ref emitterCounter, dst, count);

            // Axial turbojets (Junkers Jumo 004B rear tailpipe nozzle plumes — NO side stacks!)
            case "me262-a1a":
                return AppendSingleEmitter(
                    pos: new Vec3F(hub.X, hub.Y - 0.105f, hub.Z + 3.32f),
                    dir: new Vec3F(0.0f, 0.0f, 1.0f),
                    lengthM: 2.75f, startHalfW: 0.220f, endHalfW: 0.440f, smokeScale: 1.45f,
                    sideSign: 0.0f, engineIndex: engineIndex,
                    ref emitterCounter, dst, count);

            case "ar234-b2":
                return AppendSingleEmitter(
                    pos: new Vec3F(hub.X, hub.Y, hub.Z + 3.28f),
                    dir: new Vec3F(0.0f, 0.0f, 1.0f),
                    lengthM: 2.85f, startHalfW: 0.225f, endHalfW: 0.450f, smokeScale: 1.45f,
                    sideSign: 0.0f, engineIndex: engineIndex,
                    ref emitterCounter, dst, count);

            default: TryAppendWave3Emitters(aircraftId, engineIndex, hub, ref emitterCounter, dst, ref count); return count;
        }
    }

    private static int AppendSymmetricBank(
        Vec3F hub,
        int engineIndex,
        int stubsPerSide,
        float xFront,
        float xAft,
        float yFront,
        float yAft,
        float zFront,
        float zAft,
        float outwardDirX,
        float dirY,
        float lengthM,
        float startHalfW,
        float endHalfW,
        float smokeScale,
        ref int emitterCounter,
        Span<ExhaustEmitter> dst,
        int count)
    {
        for (int sideIdx = 0; sideIdx < 2; sideIdx++)
        {
            float side = sideIdx == 0 ? -1.0f : 1.0f;
            var dir = Normalize(new Vec3F(side * outwardDirX, dirY, 1.0f));
            for (int i = 0; i < stubsPerSide && count < dst.Length; i++)
            {
                float t = stubsPerSide > 1 ? (float)i / (stubsPerSide - 1) : 0.0f;
                float absX = xFront + (xAft - xFront) * t;
                float dy = yFront + (yAft - yFront) * t;
                float dz = zFront + (zAft - zFront) * t;
                var pos = new Vec3F(hub.X + side * absX, hub.Y + dy, hub.Z + dz);
                float seed = (emitterCounter * 0.37f) % 1.0f;
                emitterCounter++;
                dst[count++] = new ExhaustEmitter(
                    Position: pos,
                    Direction: dir,
                    PlumeLengthM: lengthM,
                    StartHalfWidthM: startHalfW,
                    EndHalfWidthM: endHalfW,
                    SmokeScale: smokeScale,
                    SideSign: side,
                    EngineIndex: engineIndex,
                    PhaseSeed: seed);
            }
        }
        return count;
    }

    private static int AppendSingleEmitter(
        Vec3F pos,
        Vec3F dir,
        float lengthM,
        float startHalfW,
        float endHalfW,
        float smokeScale,
        float sideSign,
        int engineIndex,
        ref int emitterCounter,
        Span<ExhaustEmitter> dst,
        int count)
    {
        if (count >= dst.Length)
        {
            return count;
        }
        float seed = (emitterCounter * 0.37f) % 1.0f;
        emitterCounter++;
        dst[count++] = new ExhaustEmitter(
            Position: pos,
            Direction: dir,
            PlumeLengthM: lengthM,
            StartHalfWidthM: startHalfW,
            EndHalfWidthM: endHalfW,
            SmokeScale: smokeScale,
            SideSign: sideSign,
            EngineIndex: engineIndex,
            PhaseSeed: seed);
        return count;
    }

    private static Vec3F Normalize(Vec3F v)
    {
        float len = MathF.Sqrt(v.X * v.X + v.Y * v.Y + v.Z * v.Z);
        return len > 1e-5f
            ? new Vec3F(v.X / len, v.Y / len, v.Z / len)
            : new Vec3F(0.0f, 0.0f, 1.0f);
    }

    // -------------------------------------------------------------------------
    // Fleet-wide aircraft navigation lights (Port RED, Starboard GREEN, Tail WHITE)
    // and player gear-down landing light (SpotLight3D + forward lens flare).
    // Pure, engine-free, 0 B steady-state allocation.
    // -------------------------------------------------------------------------

    /// <summary>Solar elevation (deg) at or above which aircraft nav lights stay strictly off.</summary>
    public const float NavLightTwilightStartDeg = 5.0f;

    /// <summary>Solar elevation (deg) at or below which aircraft nav lights reach full intensity.</summary>
    public const float NavLightFullNightDeg = -5.0f;

    /// <summary>Minimum gear extension required before the landing light begins illuminating.</summary>
    public const double LandingLightGearThreshold = 0.70;

    /// <summary>Gear extension at which the landing light reaches full extension gain.</summary>
    public const double LandingLightGearFull = 0.95;

    /// <summary>Solar elevation (deg) at or above which the landing light remains strictly off.</summary>
    public const float LandingLightSunStartDeg = 3.0f;

    /// <summary>Solar elevation (deg) at or below which the landing light reaches full night gain.</summary>
    public const float LandingLightSunFullDeg = -4.0f;

    public static readonly RgbF NavPortRedColor = new(1.00f, 0.08f, 0.04f);
    public static readonly RgbF NavStarboardGreenColor = new(0.06f, 1.00f, 0.30f);
    public static readonly RgbF NavTailWhiteColor = new(1.00f, 0.95f, 0.82f);
    public static readonly RgbF LandingLightWarmWhiteColor = new(1.00f, 0.92f, 0.74f);

    public readonly record struct NavLightAnchors(
        Vec3F PortPosition,
        Vec3F StarboardPosition,
        Vec3F TailPosition,
        Vec3F LandingLightPosition,
        float BulbRadiusM,
        float HaloDiameterM,
        float LandingLightPitchDeg,
        float LandingLightRangeM,
        float LandingLightAngleDeg);

    public readonly record struct NavAndLandingLightState(
        bool NavVisible,
        float NavIntensity,
        bool LandingLightVisible,
        float LandingLightFactor,
        float LandingSpotEnergy);

    /// <summary>
    /// Smooth C1 dusk/night navigation-light activation curve: exact <c>0.0</c> at
    /// <c>sunElevationDegrees &gt;= +5°</c> (midday invariant), ramping monotonically to
    /// <c>1.0</c> at <c>&lt;= -5°</c>. Zero allocations.
    /// </summary>
    public static float ComputeNavLightFactor(float sunElevationDegrees)
    {
        if (!float.IsFinite(sunElevationDegrees) || sunElevationDegrees >= NavLightTwilightStartDeg)
        {
            return 0.0f;
        }

        if (sunElevationDegrees <= NavLightFullNightDeg)
        {
            return 1.0f;
        }

        float t = (NavLightTwilightStartDeg - sunElevationDegrees)
            / (NavLightTwilightStartDeg - NavLightFullNightDeg);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Smooth gear-down &amp; low-sun landing-light activation factor: strictly <c>0.0</c>
    /// whenever <c>gearPosition &lt;= 0.70</c> or <c>sunElevationDegrees &gt;= 3.0°</c>.
    /// Zero allocations.
    /// </summary>
    public static float ComputeLandingLightFactor(double gearPosition, float sunElevationDegrees)
    {
        if (!double.IsFinite(gearPosition) || gearPosition <= LandingLightGearThreshold
            || !float.IsFinite(sunElevationDegrees) || sunElevationDegrees >= LandingLightSunStartDeg)
        {
            return 0.0f;
        }

        float tg = (float)Math.Clamp(
            (gearPosition - LandingLightGearThreshold) / (LandingLightGearFull - LandingLightGearThreshold),
            0.0, 1.0);
        float gearSmooth = tg * tg * (3.0f - 2.0f * tg);

        float ts = Math.Clamp(
            (LandingLightSunStartDeg - sunElevationDegrees) / (LandingLightSunStartDeg - LandingLightSunFullDeg),
            0.0f, 1.0f);
        float sunSmooth = ts * ts * (3.0f - 2.0f * ts);

        return gearSmooth * sunSmooth;
    }

    /// <summary>
    /// Evaluates per-frame aircraft navigation-light and player landing-light state with 0 B allocation.
    /// </summary>
    public static NavAndLandingLightState EvaluateNavAndLandingLights(
        float sunElevationDegrees,
        double gearPosition,
        bool isPlayerAircraft)
    {
        float nav = ComputeNavLightFactor(sunElevationDegrees);
        float landing = isPlayerAircraft ? ComputeLandingLightFactor(gearPosition, sunElevationDegrees) : 0.0f;
        return new NavAndLandingLightState(
            NavVisible: nav > 0.0f,
            NavIntensity: nav,
            LandingLightVisible: landing > 0.0f,
            LandingLightFactor: landing,
            LandingSpotEnergy: 30.0f * landing);
    }

    /// <summary>
    /// Returns the GLB-verified canonical port/starboard/tail navigation-light and landing-light
    /// anchors for all 26 aircraft (Godot local metres: +X starboard, +Y up, -Z forward).
    /// </summary>
    public static bool TryGetCanonicalNavLightAnchors(string aircraftId, out NavLightAnchors anchors)
    {
        switch (aircraftId)
        {
            // Single-engine fighters (taildraggers: -11.0 deg landing beam pitch)
            case "spitfire-mk9":
                anchors = new(new(-5.500f, 0.266f, -1.494f), new(5.500f, 0.266f, -1.494f), new(0.0f, 0.422f, 5.137f),
                    new(-2.350f, -0.220f, -1.680f), 0.032f, 0.52f, -11.5f, 175.0f, 33.0f);
                return true;
            case "spitfire-mk14":
                anchors = new(new(-5.500f, 0.186f, -1.748f), new(5.500f, 0.186f, -1.748f), new(0.0f, 0.420f, 5.095f),
                    new(-2.350f, -0.240f, -1.880f), 0.032f, 0.52f, -11.5f, 175.0f, 33.0f);
                return true;
            case "p51d-25":
                anchors = new(new(-5.625f, -0.212f, -1.360f), new(5.625f, -0.212f, -1.360f), new(0.0f, 0.100f, 5.090f),
                    new(-2.450f, -0.520f, -1.720f), 0.032f, 0.52f, -11.0f, 175.0f, 33.0f);
                return true;
            case "p47b":
                anchors = new(new(-6.200f, 0.015f, -0.010f), new(6.200f, 0.015f, -0.010f), new(0.0f, 0.225f, 7.350f), new(-4.250f, -0.120f, -0.820f), 0.034f, 0.54f, -11.0f, 175.0f, 33.0f); return true;
            case "p47d-25":
                anchors = new(new(-6.170f, -0.407f, -1.182f), new(6.170f, -0.407f, -1.182f), new(0.0f, -0.350f, 6.480f), new(-4.250f, -0.580f, -1.550f), 0.034f, 0.54f, -11.0f, 175.0f, 33.0f); return true;
            case "tempest-v":
                anchors = new(new(-6.220f, -0.390f, -1.750f), new(6.220f, -0.390f, -1.750f), new(0.0f, 0.159f, 5.650f),
                    new(-2.850f, -0.520f, -2.020f), 0.034f, 0.54f, -11.0f, 175.0f, 33.0f);
                return true;
            case "typhoon-1b":
                anchors = new(new(-6.280f, -0.161f, -1.963f), new(6.280f, -0.161f, -1.963f), new(0.0f, 0.161f, 5.325f),
                    new(-2.850f, -0.360f, -2.180f), 0.034f, 0.54f, -11.0f, 175.0f, 33.0f);
                return true;
            case "bf109-f2": case "bf109-g6":
                anchors = new(new(-4.910f, 0.210f, -0.720f), new(4.910f, 0.210f, -0.720f), new(0.0f, 0.443f, 5.352f),
                    new(-2.300f, -0.100f, -1.150f), 0.030f, 0.50f, -11.5f, 165.0f, 32.0f);
                return true;
            case "bf109-k4":
                anchors = new(new(-4.910f, 0.210f, -0.720f), new(4.910f, 0.210f, -0.720f), new(0.0f, 0.445f, 5.417f),
                    new(-2.300f, -0.100f, -1.150f), 0.030f, 0.50f, -11.5f, 165.0f, 32.0f);
                return true;
            case "fw190-a8":
                anchors = new(new(-5.213f, 0.131f, -1.289f), new(5.213f, 0.131f, -1.289f), new(0.0f, 0.530f, 5.080f),
                    new(-2.550f, -0.120f, -1.580f), 0.031f, 0.52f, -11.5f, 170.0f, 32.0f);
                return true;
            case "fw190-d9":
                anchors = new(new(-5.209f, 0.151f, -1.068f), new(5.209f, 0.151f, -1.068f), new(0.0f, 0.460f, 5.842f),
                    new(-2.550f, -0.100f, -1.380f), 0.031f, 0.52f, -11.5f, 170.0f, 32.0f);
                return true;

            // Twin-engine fighters, bombers & transports
            case "bf110-g4":
                anchors = new(new(-8.095f, 0.653f, -0.216f), new(8.095f, 0.653f, -0.216f), new(0.0f, 0.560f, 8.028f),
                    new(-4.350f, 0.482f, -1.049f), 0.038f, 0.62f, -10.5f, 185.0f, 32.0f);
                return true;
            case "mosquito-fb6":
                anchors = new(new(-8.220f, 0.430f, -0.500f), new(8.220f, 0.430f, -0.500f), new(0.0f, 0.440f, 8.810f),
                    new(-4.150f, 0.180f, -1.180f), 0.038f, 0.62f, -10.5f, 185.0f, 32.0f);
                return true;
            case "p38j":
                anchors = new(new(-7.860f, 0.780f, 0.303f), new(7.860f, 0.780f, 0.303f), new(0.0f, 0.850f, 7.740f),
                    new(-3.900f, 0.500f, -0.480f), 0.038f, 0.62f, -6.5f, 185.0f, 32.0f);
                return true;
            case "a20g":
                anchors = new(new(-9.307f, 1.316f, -0.170f), new(9.307f, 1.316f, -0.170f), new(0.0f, 0.800f, 9.280f),
                    new(-4.100f, 0.920f, -0.820f), 0.040f, 0.66f, -6.5f, 190.0f, 32.0f);
                return true;
            case "b25j":
                anchors = new(new(-10.250f, 0.124f, 0.339f), new(10.250f, 0.124f, 0.339f), new(0.0f, 0.586f, 10.300f),
                    new(-4.650f, 0.080f, -0.780f), 0.042f, 0.70f, -6.5f, 195.0f, 32.0f);
                return true;
            case "b26b":
                anchors = new(new(-10.760f, 0.127f, 0.963f), new(10.760f, 0.127f, 0.963f), new(0.0f, 0.117f, 10.980f),
                    new(-5.450f, 0.060f, -0.350f), 0.042f, 0.70f, -6.5f, 195.0f, 32.0f);
                return true;
            case "c47":
                anchors = new(new(-14.475f, 0.478f, 1.201f), new(14.475f, 0.478f, 1.201f), new(0.0f, 0.220f, 12.390f),
                    new(-5.250f, -0.403f, -1.709f), 0.046f, 0.76f, -10.0f, 205.0f, 34.0f);
                return true;
            case "he111-h16":
                anchors = new(new(-11.160f, 0.139f, 0.333f), new(11.160f, 0.139f, 0.333f), new(0.0f, 0.440f, 11.355f),
                    new(-4.950f, -0.140f, -1.150f), 0.042f, 0.70f, -10.0f, 195.0f, 32.0f);
                return true;
            case "ju88-a4":
                anchors = new(new(-10.024f, 1.686f, 0.597f), new(10.024f, 1.686f, 0.597f), new(0.0f, 1.480f, 10.340f),
                    new(-4.650f, 1.150f, -0.820f), 0.042f, 0.70f, -10.0f, 195.0f, 32.0f);
                return true;
            case "ju52-3m":
                anchors = new(new(-14.545f, 0.643f, 0.575f), new(14.545f, 0.643f, 0.575f), new(0.0f, 0.180f, 13.860f),
                    new(-6.100f, -0.150f, -0.950f), 0.046f, 0.76f, -10.0f, 200.0f, 34.0f);
                return true;

            // Quad-engine heavy bombers
            case "b17g":
                anchors = new(new(-15.710f, 0.385f, 1.247f), new(15.710f, 0.385f, 1.247f), new(0.0f, -0.680f, 16.443f),
                    new(-5.150f, -0.350f, -2.050f), 0.050f, 0.82f, -10.0f, 220.0f, 34.0f);
                return true;
            case "b24j":
                anchors = new(new(-16.680f, 1.233f, 0.117f), new(16.680f, 1.233f, 0.117f), new(0.0f, 0.740f, 12.210f),
                    new(-5.650f, 0.850f, -1.450f), 0.050f, 0.82f, -6.5f, 220.0f, 34.0f);
                return true;
            case "halifax-b3":
                anchors = new(new(-15.760f, 0.759f, 0.965f), new(15.760f, 0.759f, 0.965f), new(0.0f, 1.155f, 13.540f),
                    new(-5.800f, 0.050f, -1.750f), 0.050f, 0.82f, -10.0f, 220.0f, 34.0f);
                return true;
            case "lancaster-b1":
                anchors = new(new(-15.425f, 1.278f, 0.554f), new(15.425f, 1.278f, 0.554f), new(0.0f, 0.200f, 13.931f),
                    new(-5.600f, 0.250f, -1.850f), 0.050f, 0.82f, -10.0f, 220.0f, 34.0f);
                return true;

            // Twin axial turbojets (tricycle gear: -6.5 deg landing beam pitch)
            case "me262-a1a":
                anchors = new(new(-6.300f, -0.161f, 1.085f), new(6.300f, -0.161f, 1.085f), new(0.0f, -0.264f, 6.612f),
                    new(-3.250f, -0.380f, -0.250f), 0.034f, 0.56f, -6.5f, 185.0f, 31.0f);
                return true;
            case "ar234-b2":
                anchors = new(new(-7.160f, 0.335f, 0.338f), new(7.160f, 0.335f, 0.338f), new(0.0f, 0.386f, 7.510f),
                    new(-3.350f, 0.050f, -0.650f), 0.036f, 0.58f, -6.5f, 185.0f, 31.0f);
                return true;

            default: return TryGetWave3NavLightAnchors(aircraftId, out anchors);
        }
    }

    /// <summary>
    /// Resolves navigation-light and landing-light anchors in Godot local coordinates,
    /// preferring explicit GLB lens node/surface measurements when valid, falling back
    /// to verified per-aircraft canonical anchors, and finally to data-driven airframe
    /// bounds / <c>AircraftDefinition</c> wingspan and length.
    /// </summary>
    public static NavLightAnchors ResolveNavLightAnchors(
        string aircraftId,
        Vec3F? measuredPort = null,
        Vec3F? measuredStarboard = null,
        Vec3F? measuredTail = null,
        Vec3F? measuredLanding = null,
        float boundsWingtipX = 0.0f,
        float boundsWingtipY = 0.0f,
        float boundsWingtipZ = 0.0f,
        float boundsTailY = 0.0f,
        float boundsMaxZ = 0.0f,
        float boundsMinZ = 0.0f,
        double wingspanMeters = 0.0,
        double lengthMeters = 0.0)
    {
        bool hasCanonical = TryGetCanonicalNavLightAnchors(aircraftId, out NavLightAnchors fallback);
        if (!hasCanonical)
        {
            float halfSpan = float.IsFinite(boundsWingtipX) && boundsWingtipX > 1.0f
                ? boundsWingtipX
                : (double.IsFinite(wingspanMeters) && wingspanMeters > 2.0 ? (float)(wingspanMeters * 0.5) : 5.6f);
            float tipY = float.IsFinite(boundsWingtipY) ? boundsWingtipY : 0.15f;
            float tipZ = float.IsFinite(boundsWingtipZ) && boundsWingtipX > 1.0f ? boundsWingtipZ : -0.6f;
            float tailZ = float.IsFinite(boundsMaxZ) && boundsMaxZ > 2.0f
                ? boundsMaxZ
                : (double.IsFinite(lengthMeters) && lengthMeters > 3.0 ? (float)(lengthMeters * 0.56) : 5.2f);
            float tailY = float.IsFinite(boundsTailY) ? boundsTailY : 0.35f;
            float noseZ = float.IsFinite(boundsMinZ) && boundsMinZ < -1.0f
                ? boundsMinZ
                : (double.IsFinite(lengthMeters) && lengthMeters > 3.0 ? -(float)(lengthMeters * 0.44) : -4.2f);
            float spanScale = Math.Clamp(halfSpan / 5.6f, 0.85f, 1.75f);

            fallback = new NavLightAnchors(
                PortPosition: new(-halfSpan, tipY, tipZ),
                StarboardPosition: new(halfSpan, tipY, tipZ),
                TailPosition: new(0.0f, tailY, tailZ),
                LandingLightPosition: new(-halfSpan * 0.44f, tipY - 0.18f, noseZ * 0.36f),
                BulbRadiusM: 0.036f * MathF.Sqrt(spanScale),
                HaloDiameterM: 0.90f * MathF.Sqrt(spanScale),
                LandingLightPitchDeg: -10.0f,
                LandingLightRangeM: 155.0f + (spanScale - 1.0f) * 60.0f,
                LandingLightAngleDeg: 30.0f);
        }

        Vec3F port = measuredPort is { } mp && IsValidVec3(mp) && mp.X < -1.0f
            ? mp
            : fallback.PortPosition;
        Vec3F stbd = measuredStarboard is { } ms && IsValidVec3(ms) && ms.X > 1.0f
            ? ms
            : fallback.StarboardPosition;
        Vec3F tail = measuredTail is { } mt && IsValidVec3(mt) && mt.Z > 2.0f && MathF.Abs(mt.X) < 1.2f
            ? mt
            : fallback.TailPosition;
        Vec3F landing = measuredLanding is { } ml && IsValidVec3(ml) && ml.Z < 2.0f
            ? ml
            : fallback.LandingLightPosition;

        return fallback with
        {
            PortPosition = port,
            StarboardPosition = stbd,
            TailPosition = tail,
            LandingLightPosition = landing,
        };
    }

    private static bool IsValidVec3(Vec3F v) =>
        float.IsFinite(v.X)
        && float.IsFinite(v.Y)
        && float.IsFinite(v.Z);
}
