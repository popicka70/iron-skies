using System;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Primary exterior airframe material family (Spec 0080). Controls surface gloss, clear-coat
/// resin binder response, stressed-skin oil-canning waviness, brushed bare-metal anisotropy,
/// and doped-fabric roughness across the entire 47-aircraft fleet without editing 3D geometry.
/// </summary>
public enum AirframeFinishClass : byte
{
    /// <summary>Wartime satin/semi-matte painted metal airframes (RAF Type S, RLM 74/75/76/81/82, VVS metal).</summary>
    SatinCamoPainted = 0,

    /// <summary>Flatter chalkier USAAF Olive Drab 41 / Neutral Grey 43 camouflaged metal airframes.</summary>
    MatteOliveDrabCamo = 1,

    /// <summary>Unpainted Alclad 24S-T bare aluminum sheet skins with panel-to-panel grain and tone variation.</summary>
    NaturalBareMetal = 2,

    /// <summary>Dead-matte soot-absorbing night bomber finishes (RAF Night RDM2, Luftwaffe night black).</summary>
    NightBomberMatte = 3,

    /// <summary>Taut doped-linen fabric and hybrid metal-cowling / fabric-fuselage airframes.</summary>
    DopedFabricAndWood = 4,

    /// <summary>Smooth waxed molded plywood / Madapolam composite high-speed airframes (Mosquito, La-5/7, Yak, Ho 229).</summary>
    WaxedPlywoodLacquer = 5,

    /// <summary>Corrugated duralumin skin (Junkers Ju 52/3m) preserving baked corrugation normal maps.</summary>
    CorrugatedMetal = 6,
}

/// <summary>
/// Operational airframe wear tier driven deterministically from the mission seed (Spec 0080).
/// Heavy wear quickly reads like a toy model; <see cref="Used"/> is the balanced wartime default.
/// </summary>
public enum SquadronWearPreset : byte
{
    /// <summary>Fresh factory or Maintenance Unit delivery with minimal edge scuffing and clean paint.</summary>
    New = 0,

    /// <summary>Standard frontline squadron airframe: subtle panel breakup, light service scuffing and exhaust trails.</summary>
    Used = 1,

    /// <summary>Hard-fought veteran airframe: richer exhaust/oil airflow streaks and wing-root wear, still restrained.</summary>
    Worn = 2,
}

/// <summary>
/// Classification of exterior glTF material slots for unified PBR shader assignment.
/// Excludes glass, propellers, exhausts, lights/emissive lenses, and interior cockpit/pilot stubs.
/// </summary>
public enum ExteriorSurfaceRole : byte
{
    /// <summary>Do not replace with the exterior airframe shader (glass, props, exhausts, lights, interior).</summary>
    Excluded = 0,

    /// <summary>Main 4K textured painted or bare-metal airframe skin (<c>airframe</c>).</summary>
    AirframeSkin = 1,

    /// <summary>Untextured painted exterior hardware (canopy frames, spinners, cowl flaps, gear door inners, radomes).</summary>
    PaintedHardware = 2,

    /// <summary>Machined bare metal exterior hardware (landing gear struts, wheel hubs, chrome oleos, gun barrels).</summary>
    MachinedMetal = 3,

    /// <summary>Vulcanized rubber landing-gear tyres.</summary>
    RubberTyre = 4,

    /// <summary>WW1 carved laminated mahogany/walnut propeller blades with brass leading-edge tip sheathing.</summary>
    LaminatedWoodProp = 5,

    /// <summary>WW1 varnished spruce struts, mahogany cockpit decking, and ash tail skids.</summary>
    VarnishedWood = 6,

    /// <summary>WW1 padded cowhide leather open-cockpit coaming rim and breech crash pads.</summary>
    WornLeather = 7,

    /// <summary>WW1 taut doped-linen main-wheel spoke covers with radial tension pleats and airfield dust.</summary>
    FabricWheelCover = 8,
}

/// <summary>
/// Resolved physical material parameters uploaded once per aircraft type/instance during load/preload
/// (zero per-frame heap allocations, deterministic across clients and replays).
/// </summary>
public readonly record struct ExteriorMaterialParams(
    AirframeFinishClass FinishClass,
    SquadronWearPreset WearPreset,
    double RoughnessScale,
    double RoughnessMin,
    double RoughnessMax,
    double BareMetalRoughnessTarget,
    double ClearcoatStrength,
    double ClearcoatRoughness,
    double SpecularStrength,
    double SkinWavinessStrength,
    double SkinRibSpacingM,
    double PanelVariationStrength,
    double BrushedAnisotropyStrength,
    double EdgeWearStrength,
    double ExhaustAndOilStrength,
    double GrimeStrength,
    double SkyFresnelBoost,
    double FabricControlBlend,
    double WearScale,
    double WearSeed);

/// <summary>
/// Engine-free, zero-allocation exterior PBR finish and deterministic wear catalog covering all
/// 47 flyable Iron Skies aircraft (Spec 0080). Preserves original 4K albedo/normal/ORM textures
/// and keeps neutral white-sky paint reflectance drift strictly below 5%.
/// </summary>
public static class AircraftMaterialFinishModel
{
    /// <summary>Maximum permitted mean albedo reflectance drift under neutral white sky (Spec 0080).</summary>
    public const double MaxNeutralReflectanceDrift = 0.05;

    /// <summary>Per-preset wear multiplier applied to edge wear, exhaust/oil streaks, and crevice grime.</summary>
    public static double WearPresetScale(SquadronWearPreset preset) => preset switch
    {
        SquadronWearPreset.New => 0.35,
        SquadronWearPreset.Worn => 1.55,
        _ => 1.00,
    };

    /// <summary>
    /// Deterministically chooses a squadron wear preset from the mission seed, aircraft ID, and slot
    /// index. Returns <see cref="SquadronWearPreset.Used"/> when <paramref name="missionSeed"/> is 0
    /// so gallery snapshots and unseeded sessions remain repeatable at the Spec 0080 default.
    /// </summary>
    public static SquadronWearPreset ResolveWearPreset(ulong missionSeed, string aircraftId, int slotIndex = 0)
    {
        if (missionSeed == 0UL)
        {
            return SquadronWearPreset.Used;
        }

        ulong h = MixHash(missionSeed, aircraftId, slotIndex, 0x517CC1B727220A95UL);
        uint bucket = (uint)(h % 100UL);
        if (bucket < 18u)
        {
            return SquadronWearPreset.New;
        }

        if (bucket < 78u)
        {
            return SquadronWearPreset.Used;
        }

        return SquadronWearPreset.Worn;
    }

    /// <summary>
    /// Deterministic phase seed in <c>[0, 100)</c> for per-aircraft panel hash, grime, and airflow
    /// streak placement across formations and multiplayer sessions. Zero heap allocations.
    /// </summary>
    public static double ComputeWearSeed(ulong missionSeed, string aircraftId, int slotIndex = 0)
    {
        ulong h = MixHash(missionSeed, aircraftId, slotIndex, 0x9E3779B97F4A7C15UL);
        return (h & 0xFFFFFUL) * (100.0 / 1048576.0);
    }

    /// <summary>
    /// Resolves the complete physical exterior finish parameters for <paramref name="aircraftId"/>.
    /// </summary>
    public static ExteriorMaterialParams Resolve(
        string? aircraftId,
        SquadronWearPreset? wearOverride = null,
        ulong missionSeed = 0UL,
        int slotIndex = 0)
    {
        string id = aircraftId ?? string.Empty;
        SquadronWearPreset preset = wearOverride ?? ResolveWearPreset(missionSeed, id, slotIndex);
        double wearScale = WearPresetScale(preset);
        double wearSeed = ComputeWearSeed(missionSeed, id, slotIndex);
        BaseProfile profile = ResolveBaseProfile(id);

        // Fresh deliveries keep slightly tighter paint gloss; hard-worn airframes chalk slightly.
        double presetRoughShift = preset switch
        {
            SquadronWearPreset.New => -0.03,
            SquadronWearPreset.Worn => 0.04,
            _ => 0.00,
        };
        double presetCoatScale = preset switch
        {
            SquadronWearPreset.New => 1.12,
            SquadronWearPreset.Worn => 0.82,
            _ => 1.00,
        };

        double roughScale = System.Math.Clamp(profile.RoughnessScale + presetRoughShift, 0.45, 1.08);
        double clearcoat = System.Math.Clamp(profile.ClearcoatStrength * presetCoatScale, 0.0, 0.55);

        return new ExteriorMaterialParams(
            FinishClass: profile.FinishClass,
            WearPreset: preset,
            RoughnessScale: roughScale,
            RoughnessMin: profile.RoughnessMin,
            RoughnessMax: profile.RoughnessMax,
            BareMetalRoughnessTarget: profile.BareMetalRoughnessTarget,
            ClearcoatStrength: clearcoat,
            ClearcoatRoughness: profile.ClearcoatRoughness,
            SpecularStrength: profile.SpecularStrength,
            SkinWavinessStrength: profile.SkinWavinessStrength,
            SkinRibSpacingM: profile.SkinRibSpacingM,
            PanelVariationStrength: profile.PanelVariationStrength,
            BrushedAnisotropyStrength: profile.BrushedAnisotropyStrength,
            EdgeWearStrength: profile.EdgeWearStrength,
            ExhaustAndOilStrength: profile.ExhaustAndOilStrength,
            GrimeStrength: profile.GrimeStrength,
            SkyFresnelBoost: profile.SkyFresnelBoost,
            FabricControlBlend: profile.FabricControlBlend,
            WearScale: wearScale,
            WearSeed: wearSeed);
    }

    /// <summary>
    /// True when <paramref name="aircraftId"/> has an explicit historical finish entry in the
    /// 47-aircraft fleet table (used by unit tests to ensure no shipped aircraft falls through).
    /// </summary>
    public static bool HasExplicitProfile(string? aircraftId) =>
        !string.IsNullOrEmpty(aircraftId) && TryResolveExplicitProfile(aircraftId, out _);

    /// <summary>
    /// Conservative upper bound on global mean diffuse reflectance drift under a uniform neutral
    /// white test sky. Painted panel variation is zero-mean; crevice grime, localized exhaust
    /// wash, and narrow bevel edge chipping affect small surface fractions and stay well under 5%.
    /// </summary>
    public static double EstimateMeanNeutralAlbedoDrift(in ExteriorMaterialParams p)
    {
        // Zero-mean panel breakup contributes ~0 mean shift; localized grime (~8% crevice area),
        // exhaust/oil streak band (~3.5% area), and narrow edge chips (~2% area) bound total drift.
        double grimeShift = p.GrimeStrength * p.WearScale * 0.24 * 0.08;
        double exhaustShift = p.ExhaustAndOilStrength * p.WearScale * 0.16 * 0.035;
        double edgeShift = p.EdgeWearStrength * p.WearScale * 0.22 * 0.02;
        return grimeShift + exhaustShift + edgeShift;
    }

    /// <summary>
    /// Classifies an exterior material slot by name and rendering flags so glass, propellers,
    /// exhausts, lights/emissive surfaces, and cockpit/pilot placeholders are strictly excluded.
    /// Zero allocations.
    /// </summary>
    public static ExteriorSurfaceRole ClassifyExteriorMaterial(
        string? materialName,
        bool isTransparent,
        bool isUnshaded,
        bool hasEmission) =>
        ClassifyExteriorMaterial(materialName, isTransparent, isUnshaded, hasEmission, isWw1: false);

    public static ExteriorSurfaceRole ClassifyExteriorMaterial(
        string? materialName,
        bool isTransparent,
        bool isUnshaded,
        bool hasEmission,
        bool isWw1)
    {
        if (isTransparent || isUnshaded || hasEmission || string.IsNullOrEmpty(materialName))
        {
            return ExteriorSurfaceRole.Excluded;
        }

        ReadOnlySpan<char> name = materialName.AsSpan();

        if (ContainsIgnoreCase(name, "airframe"))
        {
            return ExteriorSurfaceRole.AirframeSkin;
        }

        if (isWw1)
        {
            if (EqualsIgnoreCase(name, "prop_wood"))
            {
                return ExteriorSurfaceRole.LaminatedWoodProp;
            }

            if (EqualsIgnoreCase(name, "wood_strut")
                || EqualsIgnoreCase(name, "varnished_mahogany")
                || EqualsIgnoreCase(name, "wood_skid"))
            {
                return ExteriorSurfaceRole.VarnishedWood;
            }

            if (EqualsIgnoreCase(name, "leather"))
            {
                return ExteriorSurfaceRole.WornLeather;
            }

            if (EqualsIgnoreCase(name, "wheel_red")
                || EqualsIgnoreCase(name, "wheel_pc10")
                || EqualsIgnoreCase(name, "wheel_linen"))
            {
                return ExteriorSurfaceRole.FabricWheelCover;
            }
        }

        // Strict exclusions: glass, propellers, exhausts, lights/lenses, cockpit interior, pilot figures.
        if (ContainsIgnoreCase(name, "glass")
            || ContainsIgnoreCase(name, "perspex")
            || ContainsIgnoreCase(name, "window")
            || ContainsIgnoreCase(name, "lens")
            || ContainsIgnoreCase(name, "nav_")
            || ContainsIgnoreCase(name, "bulb")
            || ContainsIgnoreCase(name, "light")
            || ContainsIgnoreCase(name, "glow")
            || ContainsIgnoreCase(name, "flame")
            || ContainsIgnoreCase(name, "flare")
            || ContainsIgnoreCase(name, "smoke")
            || ContainsIgnoreCase(name, "prop")
            || ContainsIgnoreCase(name, "tip_yellow")
            || ContainsIgnoreCase(name, "yellow_tip")
            || ContainsIgnoreCase(name, "fan_blade")
            || ContainsIgnoreCase(name, "exhaust")
            || ContainsIgnoreCase(name, "hot_steel")
            || ContainsIgnoreCase(name, "interior")
            || ContainsIgnoreCase(name, "cockpit")
            || ContainsIgnoreCase(name, "cabin_dark")
            || ContainsIgnoreCase(name, "pilot")
            || ContainsIgnoreCase(name, "leather")
            || ContainsIgnoreCase(name, "harness")
            || ContainsIgnoreCase(name, "headrest")
            || ContainsIgnoreCase(name, "gauge")
            || ContainsIgnoreCase(name, "dial")
            || ContainsIgnoreCase(name, "needle")
            || ContainsIgnoreCase(name, "wheel_well")
            || ContainsIgnoreCase(name, "turret_bay")
            || ContainsIgnoreCase(name, "rad_core")
            || ContainsIgnoreCase(name, "radiator_core")
            || ContainsIgnoreCase(name, "canvas")
            || ContainsIgnoreCase(name, "wood_skid")
            || EqualsIgnoreCase(name, "dark")
            || EqualsIgnoreCase(name, "dark_ext")
            || EqualsIgnoreCase(name, "black"))
        {
            return ExteriorSurfaceRole.Excluded;
        }

        if (ContainsIgnoreCase(name, "tyre") || ContainsIgnoreCase(name, "tire"))
        {
            return ExteriorSurfaceRole.RubberTyre;
        }

        if (ContainsIgnoreCase(name, "frame")
            || ContainsIgnoreCase(name, "spinner")
            || ContainsIgnoreCase(name, "cowl_flap")
            || ContainsIgnoreCase(name, "cowl_rim")
            || ContainsIgnoreCase(name, "door_inner")
            || ContainsIgnoreCase(name, "radome")
            || ContainsIgnoreCase(name, "white_trim"))
        {
            return ExteriorSurfaceRole.PaintedHardware;
        }

        if (ContainsIgnoreCase(name, "chrome")
            || ContainsIgnoreCase(name, "metal_strut")
            || ContainsIgnoreCase(name, "metal_hub")
            || ContainsIgnoreCase(name, "gun_metal")
            || ContainsIgnoreCase(name, "dark_metal")
            || ContainsIgnoreCase(name, "radial_metal")
            || ContainsIgnoreCase(name, "cowl_strap")
            || ContainsIgnoreCase(name, "cowl_clamp")
            || ContainsIgnoreCase(name, "cowl_shutter")
            || ContainsIgnoreCase(name, "hydraulic_brass")
            || ContainsIgnoreCase(name, "collector_bronze")
            || ContainsIgnoreCase(name, "rigging_wire")
            || ContainsIgnoreCase(name, "intake_bezel")
            || ContainsIgnoreCase(name, "engine_iron")
            || ContainsIgnoreCase(name, "engine_grey")
            || ContainsIgnoreCase(name, "cyl_iron")
            || ContainsIgnoreCase(name, "crankcase")
            || ContainsIgnoreCase(name, "compressor_blade"))
        {
            return ExteriorSurfaceRole.MachinedMetal;
        }

        return ExteriorSurfaceRole.Excluded;
    }

    private readonly record struct BaseProfile(
        AirframeFinishClass FinishClass,
        double RoughnessScale,
        double RoughnessMin,
        double RoughnessMax,
        double BareMetalRoughnessTarget,
        double ClearcoatStrength,
        double ClearcoatRoughness,
        double SpecularStrength,
        double SkinWavinessStrength,
        double SkinRibSpacingM,
        double PanelVariationStrength,
        double BrushedAnisotropyStrength,
        double EdgeWearStrength,
        double ExhaustAndOilStrength,
        double GrimeStrength,
        double SkyFresnelBoost,
        double FabricControlBlend);

    // Reusable historical archetypes tuned against period photographs and ORM map distributions:
    // - RAF Type S smooth satin fighter paint (Spitfire Mk IX/XIV, Tempest V, Typhoon Ib)
    private static readonly BaseProfile RafSatinFighter = new(
        AirframeFinishClass.SatinCamoPainted,
        RoughnessScale: 0.76, RoughnessMin: 0.28, RoughnessMax: 0.88,
        BareMetalRoughnessTarget: 0.30, ClearcoatStrength: 0.30, ClearcoatRoughness: 0.20,
        SpecularStrength: 0.56, SkinWavinessStrength: 0.30, SkinRibSpacingM: 0.42,
        PanelVariationStrength: 0.036, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.42, ExhaustAndOilStrength: 0.56, GrimeStrength: 0.44,
        SkyFresnelBoost: 0.04, FabricControlBlend: 0.55);

    // - Early-war RAF Temperate Land satin-matte (Spitfire Mk IIa)
    private static readonly BaseProfile RafEarlyFighter = RafSatinFighter with
    {
        RoughnessScale = 0.80, ClearcoatStrength = 0.22, ClearcoatRoughness = 0.24,
        SkyFresnelBoost = 0.04, FabricControlBlend = 0.58,
    };

    // - High-speed flush-riveted late-war RAF fighter (Spitfire Mk XIV, Tempest V)
    private static readonly BaseProfile RafHighSpeedFighter = RafSatinFighter with
    {
        RoughnessScale = 0.73, ClearcoatStrength = 0.34, ClearcoatRoughness = 0.18,
        SkinWavinessStrength = 0.26, SkyFresnelBoost = 0.05, FabricControlBlend = 0.30,
    };

    // - Luftwaffe satin RLM 74/75/76 & 81/82 metal fighters (Bf 109 F/G/K, Fw 190 A/D)
    private static readonly BaseProfile LuftwaffeSatinFighter = new(
        AirframeFinishClass.SatinCamoPainted,
        RoughnessScale: 0.77, RoughnessMin: 0.28, RoughnessMax: 0.88,
        BareMetalRoughnessTarget: 0.30, ClearcoatStrength: 0.28, ClearcoatRoughness: 0.20,
        SpecularStrength: 0.55, SkinWavinessStrength: 0.28, SkinRibSpacingM: 0.44,
        PanelVariationStrength: 0.036, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.44, ExhaustAndOilStrength: 0.58, GrimeStrength: 0.46,
        SkyFresnelBoost: 0.04, FabricControlBlend: 0.45);

    // - Luftwaffe high-speed putty-faired twin jets (Me 262, Ar 234)
    private static readonly BaseProfile LuftwaffeJet = LuftwaffeSatinFighter with
    {
        RoughnessScale = 0.70, ClearcoatStrength = 0.27, SkinWavinessStrength = 0.21,
        SkinRibSpacingM = 0.48, ExhaustAndOilStrength = 0.38, FabricControlBlend = 0.18,
    };

    // - Luftwaffe tactical twin/dive bombers (Bf 110, Ju 87, Ju 88, Hs 129)
    private static readonly BaseProfile LuftwaffeTactical = new(
        AirframeFinishClass.SatinCamoPainted,
        RoughnessScale: 0.76, RoughnessMin: 0.30, RoughnessMax: 0.90,
        BareMetalRoughnessTarget: 0.32, ClearcoatStrength: 0.19, ClearcoatRoughness: 0.28,
        SpecularStrength: 0.54, SkinWavinessStrength: 0.28, SkinRibSpacingM: 0.56,
        PanelVariationStrength: 0.038, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.46, ExhaustAndOilStrength: 0.66, GrimeStrength: 0.50,
        SkyFresnelBoost: 0.05, FabricControlBlend: 0.42);

    // - Soviet metal tactical & twin bombers (Il-2M3, Pe-2, Tu-2, Il-4)
    private static readonly BaseProfile SovietMetalTactical = new(
        AirframeFinishClass.SatinCamoPainted,
        RoughnessScale: 0.74, RoughnessMin: 0.28, RoughnessMax: 0.90,
        BareMetalRoughnessTarget: 0.32, ClearcoatStrength: 0.24, ClearcoatRoughness: 0.24,
        SpecularStrength: 0.56, SkinWavinessStrength: 0.26, SkinRibSpacingM: 0.50,
        PanelVariationStrength: 0.038, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.48, ExhaustAndOilStrength: 0.68, GrimeStrength: 0.50,
        SkyFresnelBoost: 0.05, FabricControlBlend: 0.38);

    // - USAAF Olive Drab 41 / Neutral Grey fighters (P-47B/D, P-39Q)
    private static readonly BaseProfile UsaafOliveFighter = new(
        AirframeFinishClass.MatteOliveDrabCamo,
        RoughnessScale: 0.72, RoughnessMin: 0.30, RoughnessMax: 0.92,
        BareMetalRoughnessTarget: 0.28, ClearcoatStrength: 0.24, ClearcoatRoughness: 0.24,
        SpecularStrength: 0.55, SkinWavinessStrength: 0.28, SkinRibSpacingM: 0.46,
        PanelVariationStrength: 0.040, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.46, ExhaustAndOilStrength: 0.62, GrimeStrength: 0.48,
        SkyFresnelBoost: 0.05, FabricControlBlend: 0.32);

    // - USAAF Olive Drab 41 heavy/medium bombers & transports (B-17G, B-25J, B-26B, A-20G, C-47)
    private static readonly BaseProfile UsaafOliveBomber = new(
        AirframeFinishClass.MatteOliveDrabCamo,
        RoughnessScale: 0.78, RoughnessMin: 0.34, RoughnessMax: 0.93,
        BareMetalRoughnessTarget: 0.30, ClearcoatStrength: 0.16, ClearcoatRoughness: 0.30,
        SpecularStrength: 0.50, SkinWavinessStrength: 0.30, SkinRibSpacingM: 0.64,
        PanelVariationStrength: 0.040, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.48, ExhaustAndOilStrength: 0.74, GrimeStrength: 0.52,
        SkyFresnelBoost: 0.04, FabricControlBlend: 0.40);

    // - Natural bare Alclad aluminum fighters (P-51D, P-38J)
    private static readonly BaseProfile BareMetalFighter = new(
        AirframeFinishClass.NaturalBareMetal,
        RoughnessScale: 0.78, RoughnessMin: 0.16, RoughnessMax: 0.90,
        BareMetalRoughnessTarget: 0.22, ClearcoatStrength: 0.20, ClearcoatRoughness: 0.22,
        SpecularStrength: 0.60, SkinWavinessStrength: 0.34, SkinRibSpacingM: 0.44,
        PanelVariationStrength: 0.105, BrushedAnisotropyStrength: 0.85,
        EdgeWearStrength: 0.36, ExhaustAndOilStrength: 0.52, GrimeStrength: 0.36,
        SkyFresnelBoost: 0.04, FabricControlBlend: 0.22);

    // - Natural bare Alclad aluminum heavy bomber (B-24J)
    private static readonly BaseProfile BareMetalBomber = BareMetalFighter with
    {
        BareMetalRoughnessTarget = 0.28,
        SkinWavinessStrength = 0.36,
        SkinRibSpacingM = 0.66,
        PanelVariationStrength = 0.110,
        BrushedAnisotropyStrength = 0.80,
        ExhaustAndOilStrength = 0.70,
        GrimeStrength = 0.44,
        SkyFresnelBoost = 0.04,
        FabricControlBlend = 0.34,
    };

    // - Dead-matte metal night bombers (Lancaster B.I, Halifax B.III, He 111 H-16)
    private static readonly BaseProfile NightBomberMetal = new(
        AirframeFinishClass.NightBomberMatte,
        RoughnessScale: 0.94, RoughnessMin: 0.52, RoughnessMax: 0.96,
        BareMetalRoughnessTarget: 0.34, ClearcoatStrength: 0.05, ClearcoatRoughness: 0.40,
        SpecularStrength: 0.38, SkinWavinessStrength: 0.28, SkinRibSpacingM: 0.66,
        PanelVariationStrength: 0.036, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.44, ExhaustAndOilStrength: 0.82, GrimeStrength: 0.54,
        SkyFresnelBoost: 0.02, FabricControlBlend: 0.42);

    // - Geodetic doped-fabric night bomber (Wellington B Mk X)
    private static readonly BaseProfile NightBomberFabric = new(
        AirframeFinishClass.DopedFabricAndWood,
        RoughnessScale: 0.95, RoughnessMin: 0.56, RoughnessMax: 0.97,
        BareMetalRoughnessTarget: 0.36, ClearcoatStrength: 0.04, ClearcoatRoughness: 0.42,
        SpecularStrength: 0.36, SkinWavinessStrength: 0.06, SkinRibSpacingM: 0.52,
        PanelVariationStrength: 0.034, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.22, ExhaustAndOilStrength: 0.78, GrimeStrength: 0.50,
        SkyFresnelBoost: 0.02, FabricControlBlend: 0.92);

    // - Hybrid metal-nose / doped-fabric fighters (Hurricane Mk IIb, I-16)
    private static readonly BaseProfile HybridFabricFighter = new(
        AirframeFinishClass.DopedFabricAndWood,
        RoughnessScale: 0.78, RoughnessMin: 0.30, RoughnessMax: 0.94,
        BareMetalRoughnessTarget: 0.32, ClearcoatStrength: 0.19, ClearcoatRoughness: 0.28,
        SpecularStrength: 0.48, SkinWavinessStrength: 0.14, SkinRibSpacingM: 0.38,
        PanelVariationStrength: 0.035, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.36, ExhaustAndOilStrength: 0.60, GrimeStrength: 0.46,
        SkyFresnelBoost: 0.04, FabricControlBlend: 0.72);

    // - Full doped-linen and wood biplane (Po-2)
    private static readonly BaseProfile FullFabricBiplane = new(
        AirframeFinishClass.DopedFabricAndWood,
        RoughnessScale: 0.94, RoughnessMin: 0.58, RoughnessMax: 0.97,
        BareMetalRoughnessTarget: 0.38, ClearcoatStrength: 0.06, ClearcoatRoughness: 0.40,
        SpecularStrength: 0.36, SkinWavinessStrength: 0.04, SkinRibSpacingM: 0.34,
        PanelVariationStrength: 0.032, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.16, ExhaustAndOilStrength: 0.58, GrimeStrength: 0.48,
        SkyFresnelBoost: 0.02, FabricControlBlend: 0.96);

    // - WW1 doped-linen & spun-aluminum/plywood fighter scouts (Spec 0186):
    //   RoughnessMin 0.20 preserves gleaming bare-aluminum cowlings, varnished birch/mahogany
    //   wood, and wet rotary castor-oil streaks alongside satin-matte doped-linen wings.
    private static readonly BaseProfile Ww1DopedFabricScout = new(
        AirframeFinishClass.DopedFabricAndWood,
        RoughnessScale: 0.84, RoughnessMin: 0.20, RoughnessMax: 0.94,
        BareMetalRoughnessTarget: 0.26, ClearcoatStrength: 0.14, ClearcoatRoughness: 0.28,
        SpecularStrength: 0.46, SkinWavinessStrength: 0.04, SkinRibSpacingM: 0.26,
        PanelVariationStrength: 0.024, BrushedAnisotropyStrength: 0.65,
        EdgeWearStrength: 0.24, ExhaustAndOilStrength: 0.78, GrimeStrength: 0.52,
        SkyFresnelBoost: 0.03, FabricControlBlend: 0.94);

    // - Smooth waxed molded plywood / composite high-speed finishes (Mosquito, La-5FN/7, Yak-1/3/9, Ho 229, Me 163)
    private static readonly BaseProfile WaxedPlywoodFighter = new(
        AirframeFinishClass.WaxedPlywoodLacquer,
        RoughnessScale: 0.74, RoughnessMin: 0.26, RoughnessMax: 0.88,
        BareMetalRoughnessTarget: 0.30, ClearcoatStrength: 0.34, ClearcoatRoughness: 0.19,
        SpecularStrength: 0.58, SkinWavinessStrength: 0.09, SkinRibSpacingM: 0.46,
        PanelVariationStrength: 0.030, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.32, ExhaustAndOilStrength: 0.52, GrimeStrength: 0.40,
        SkyFresnelBoost: 0.04, FabricControlBlend: 0.30);

    // - Junkers corrugated aluminum (Ju 52/3m)
    private static readonly BaseProfile CorrugatedTransport = new(
        AirframeFinishClass.CorrugatedMetal,
        RoughnessScale: 0.80, RoughnessMin: 0.34, RoughnessMax: 0.92,
        BareMetalRoughnessTarget: 0.34, ClearcoatStrength: 0.14, ClearcoatRoughness: 0.32,
        SpecularStrength: 0.48, SkinWavinessStrength: 0.0, SkinRibSpacingM: 0.60,
        PanelVariationStrength: 0.036, BrushedAnisotropyStrength: 0.0,
        EdgeWearStrength: 0.44, ExhaustAndOilStrength: 0.70, GrimeStrength: 0.52,
        SkyFresnelBoost: 0.03, FabricControlBlend: 0.0);

    private static BaseProfile ResolveBaseProfile(string aircraftId) =>
        TryResolveExplicitProfile(aircraftId, out BaseProfile profile) ? profile : RafSatinFighter;

    private static bool TryResolveExplicitProfile(string aircraftId, out BaseProfile profile)
    {
        switch (aircraftId)
        {
            // Natural bare Alclad aluminum fleet
            case "p51d-25":
                profile = BareMetalFighter;
                return true;
            case "p38j":
                profile = BareMetalFighter with { BareMetalRoughnessTarget = 0.26, SkinWavinessStrength = 0.32 };
                return true;
            case "b24j":
                profile = BareMetalBomber;
                return true;

            // RAF satin day fighters
            case "spitfire-mk9":
                profile = RafSatinFighter;
                return true;
            case "spitfire-mk2a":
                profile = RafEarlyFighter;
                return true;
            case "spitfire-mk14":
                profile = RafHighSpeedFighter with { FabricControlBlend = 0.50 };
                return true;
            case "typhoon-1b":
                profile = RafSatinFighter with { RoughnessScale = 0.70, ClearcoatStrength = 0.27, FabricControlBlend = 0.20, SkinWavinessStrength = 0.28 };
                return true;
            case "tempest-v":
                profile = RafHighSpeedFighter with { FabricControlBlend = 0.16 };
                return true;

            // Doped-fabric & hybrid airframes
            case "hurricane-mk2b":
                profile = HybridFabricFighter;
                return true;
            case "i16":
                profile = HybridFabricFighter with { SkinWavinessStrength = 0.12, FabricControlBlend = 0.68 };
                return true;
            case "po2":
                profile = FullFabricBiplane;
                return true;
            case "fokker-dr1":
            case "sopwith-triplane":
            case "sopwith-camel":
                profile = Ww1DopedFabricScout;
                return true;
            case "nieuport-17":
                profile = Ww1DopedFabricScout with { RoughnessScale = 0.76, ClearcoatStrength = 0.16 };
                return true;
            case "albatros-dva":
                profile = Ww1DopedFabricScout with { RoughnessScale = 0.74, ClearcoatStrength = 0.22, FabricControlBlend = 0.68, ExhaustAndOilStrength = 0.66 };
                return true;
            case "wellington-bx":
                profile = NightBomberFabric;
                return true;

            // Night bombers (matte RDM2 / night black)
            case "lancaster-b1":
            case "halifax-b3":
                profile = NightBomberMetal;
                return true;
            case "he111-h16":
                profile = NightBomberMetal with { RoughnessScale = 0.89, ClearcoatStrength = 0.08, ExhaustAndOilStrength = 0.76 };
                return true;

            // USAAF Olive Drab 41 / Neutral Grey
            case "p47b":
                profile = UsaafOliveFighter with { RoughnessScale = 0.75, ClearcoatStrength = 0.18 };
                return true;
            case "p47d-25":
                profile = UsaafOliveFighter;
                return true;
            case "p39q":
                profile = UsaafOliveFighter with { RoughnessScale = 0.71, ClearcoatStrength = 0.23, SkinWavinessStrength = 0.24 };
                return true;
            case "b17g":
            case "b25j":
            case "b26b":
            case "a20g":
                profile = UsaafOliveBomber;
                return true;
            case "c47":
                profile = UsaafOliveBomber with { RoughnessScale = 0.80, FabricControlBlend = 0.46 };
                return true;

            // Luftwaffe fighters, jets & tactical aircraft
            case "bf109-f2":
            case "bf109-g6":
            case "bf109-k4":
                profile = LuftwaffeSatinFighter;
                return true;
            case "fw190-a8":
            case "fw190-d9":
                profile = LuftwaffeSatinFighter with { FabricControlBlend = 0.34, SkinWavinessStrength = 0.26 };
                return true;
            case "me262-a1a":
            case "ar234-b2":
                profile = LuftwaffeJet;
                return true;
            case "bf110-g4":
            case "ju87d":
            case "ju88-a4":
            case "hs129":
                profile = LuftwaffeTactical;
                return true;
            case "he177":
                profile = LuftwaffeTactical with { RoughnessScale = 0.80, ClearcoatStrength = 0.14, ExhaustAndOilStrength = 0.82 };
                return true;

            // Imperial Japanese Navy fighters & dive bombers (J3 Ameiro lacquer / D1 dark green over flush aluminum)
            case "a6m2":
            case "d3a1":
                profile = LuftwaffeSatinFighter with { RoughnessScale = 0.68, ClearcoatStrength = 0.24, FabricControlBlend = 0.42, SkinWavinessStrength = 0.18 };
                return true;
            case "a6m5":
                profile = LuftwaffeSatinFighter with { RoughnessScale = 0.72, ClearcoatStrength = 0.20, FabricControlBlend = 0.36, SkinWavinessStrength = 0.20, ExhaustAndOilStrength = 0.64 };
                return true;

            // Imperial Japanese Army fighters (IJA dark green over natural Alclad aluminum, fabric control surfaces)
            case "ki43":
                profile = LuftwaffeSatinFighter with { RoughnessScale = 0.66, ClearcoatStrength = 0.22, FabricControlBlend = 0.44, SkinWavinessStrength = 0.20 };
                return true;

            // Imperial Japanese Navy land-based medium bombers (D2/D1 dark navy green over J3 grey)
            case "g4m1":
                profile = LuftwaffeTactical with { RoughnessScale = 0.74, ClearcoatStrength = 0.18, FabricControlBlend = 0.42, ExhaustAndOilStrength = 0.78 };
                return true;

            // Regia Aeronautica fighters & bombers (matte-satin Mediterranean enamel over metal/plywood/fabric)
            case "cr42":
                profile = LuftwaffeTactical with { RoughnessScale = 0.82, ClearcoatStrength = 0.12, FabricControlBlend = 0.68, SkinWavinessStrength = 0.14, ExhaustAndOilStrength = 0.72 };
                return true;
            case "mc202":
                profile = LuftwaffeSatinFighter with { RoughnessScale = 0.76, ClearcoatStrength = 0.16, FabricControlBlend = 0.40, SkinWavinessStrength = 0.22 };
                return true;
            case "sm79":
                profile = LuftwaffeTactical with { RoughnessScale = 0.80, ClearcoatStrength = 0.12, FabricControlBlend = 0.52, SkinWavinessStrength = 0.18, ExhaustAndOilStrength = 0.80 };
                return true;

            // Corrugated metal
            case "ju52-3m":
                profile = CorrugatedTransport;
                return true;

            // Waxed molded plywood & composite high-speed finishes
            case "mosquito-fb6":
                profile = WaxedPlywoodFighter with { RoughnessScale = 0.69, ClearcoatStrength = 0.32, SkinRibSpacingM = 0.54 };
                return true;
            case "ho229-v3":
                profile = WaxedPlywoodFighter with { RoughnessScale = 0.73, ClearcoatStrength = 0.25, SkinWavinessStrength = 0.07, ExhaustAndOilStrength = 0.34 };
                return true;
            case "me163-b1a":
                profile = WaxedPlywoodFighter with { RoughnessScale = 0.71, ClearcoatStrength = 0.28, SkinWavinessStrength = 0.10, ExhaustAndOilStrength = 0.22 };
                return true;
            case "la5fn":
            case "la7":
                profile = WaxedPlywoodFighter;
                return true;
            case "yak1":
            case "yak9":
                profile = WaxedPlywoodFighter with { RoughnessScale = 0.69, ClearcoatStrength = 0.32, SkinWavinessStrength = 0.11 };
                return true;
            case "yak3":
                profile = WaxedPlywoodFighter with { RoughnessScale = 0.64, ClearcoatStrength = 0.40, ClearcoatRoughness = 0.18, SkinWavinessStrength = 0.09 };
                return true;

            // Soviet all-metal tactical & bombers
            case "il2m3":
            case "pe2":
            case "tu2":
            case "il4":
                profile = SovietMetalTactical;
                return true;

            default:
                profile = default;
                return false;
        }
    }

    private static ulong MixHash(ulong missionSeed, string aircraftId, int slotIndex, ulong salt)
    {
        // Deterministic FNV-1a over aircraftId + SplitMix64 avalanche (zero allocation, cross-platform).
        ulong h = 14695981039346656037UL ^ missionSeed ^ salt;
        if (!string.IsNullOrEmpty(aircraftId))
        {
            for (int i = 0; i < aircraftId.Length; i++)
            {
                h ^= aircraftId[i];
                h *= 1099511628211UL;
            }
        }

        h ^= (ulong)(uint)slotIndex * 0xBF58476D1CE4E5B9UL;
        h ^= h >> 30;
        h *= 0xBF58476D1CE4E5B9UL;
        h ^= h >> 27;
        h *= 0x94D049BB133111EBUL;
        h ^= h >> 31;
        return h;
    }

    private static bool ContainsIgnoreCase(ReadOnlySpan<char> text, string token) =>
        text.IndexOf(token.AsSpan(), StringComparison.OrdinalIgnoreCase) >= 0;

    private static bool EqualsIgnoreCase(ReadOnlySpan<char> text, string token) =>
        text.Equals(token.AsSpan(), StringComparison.OrdinalIgnoreCase);
}
