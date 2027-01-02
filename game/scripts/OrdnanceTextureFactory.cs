using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Procedural weathered PBR texture and material factory for WW2 bombs, rockets, drop tanks,
/// racks, and bomb-bay surfaces (ADR-0015: 100% original code-generated art, zero external assets).
/// All textures and materials are cached statically so building pools allocates zero duplicates.
/// </summary>
public static class OrdnanceTextureFactory
{
    private const int TexWidth = 256;
    private const int TexHeight = 512;

    private readonly record struct BandSpec(float VCenter, float VHalfWidth, Color Color);

    private readonly record struct PaintSpec(
        Color BaseColor,
        Color SecondaryColor,
        float SecondaryVStart,
        float Roughness,
        float Metallic,
        float SeamStrength,
        float GrimeStrength,
        bool IsPaper,
        bool IsCorrugated,
        BandSpec[] Bands);

    private static readonly Dictionary<string, StandardMaterial3D> s_schemeMaterials =
        new(StringComparer.Ordinal);
    private static readonly Dictionary<string, PaintSpec> s_paintSpecs = BuildPaintSpecs();

    private static StandardMaterial3D? s_darkSteel;
    private static StandardMaterial3D? s_gunmetal;
    private static StandardMaterial3D? s_brassVane;
    private static StandardMaterial3D? s_naturalAlloy;
    private static StandardMaterial3D? s_plywoodRack;
    private static StandardMaterial3D? s_usPylon;
    private static StandardMaterial3D? s_rafPylon;
    private static StandardMaterial3D? s_lwPylon;
    private static StandardMaterial3D? s_vvsPylon;
    private static StandardMaterial3D? s_diveBrakeMat;
    private static StandardMaterial3D? s_corrugatedDoorMat;
    private static StandardMaterial3D? s_corrugatedInteriorMat;

    private static readonly Color UsOliveDrab = ColorFromHex(0x55533b);
    private static readonly Color UsLightGrey = ColorFromHex(0xa4a9a8);
    private static readonly Color UsYellowBand = ColorFromHex(0xdab22a);
    private static readonly Color UsPurpleBand = ColorFromHex(0x7a3a86);
    private static readonly Color UsAluminum = ColorFromHex(0xc2c7ca);
    private static readonly Color UsPaperSilver = ColorFromHex(0xaeb0a8);

    private static readonly Color RafBronzeGreen = ColorFromHex(0x3a4430);
    private static readonly Color RafRedBand = ColorFromHex(0xa82a26);
    private static readonly Color RafGreenBand = ColorFromHex(0x4c8444);
    private static readonly Color RafPinkBand = ColorFromHex(0xce7684);
    private static readonly Color RafMsg = ColorFromHex(0x969b96);
    private static readonly Color RafRp3Head = ColorFromHex(0x282b2c);
    private static readonly Color RafWhiteBand = ColorFromHex(0xd8d6ce);

    private static readonly Color LwRlm02 = ColorFromHex(0x767666);
    private static readonly Color LwRlm65 = ColorFromHex(0x8ea6b4);
    private static readonly Color LwRlm76 = ColorFromHex(0xa4b4bc);
    private static readonly Color LwKhaki = ColorFromHex(0x6d6a54);
    private static readonly Color LwYellow = ColorFromHex(0xd8b024);
    private static readonly Color LwRed = ColorFromHex(0xb02e26);
    private static readonly Color LwBlue = ColorFromHex(0x305692);
    private static readonly Color LwDarkSteel = ColorFromHex(0x3a3f42);

    private static readonly Color VvsFabGrey = ColorFromHex(0x6c726c);
    private static readonly Color VvsOliveGreen = ColorFromHex(0x4c583c);
    private static readonly Color VvsDarkGrey = ColorFromHex(0x484d4b);
    private static readonly Color VvsRedBand = ColorFromHex(0xa8322a);
    private static readonly Color VvsYellowBand = ColorFromHex(0xd4ae2a);

    /// <summary>Gets (or generates and caches) the PBR material for a store paint scheme.</summary>
    public static StandardMaterial3D GetStoreMaterial(StoreDefinition store)
    {
        string key = !string.IsNullOrWhiteSpace(store.VisualPaintScheme)
            ? store.VisualPaintScheme!
            : InferFallbackScheme(store);
        if (s_schemeMaterials.TryGetValue(key, out StandardMaterial3D? cached))
        {
            return cached;
        }

        if (!s_paintSpecs.TryGetValue(key, out PaintSpec spec))
        {
            spec = s_paintSpecs["us-od-he-yellow"];
        }

        StandardMaterial3D mat = BuildWeatheredMaterial(key, spec);
        s_schemeMaterials[key] = mat;
        return mat;
    }

    /// <summary>Shared forged dark steel for sway braces, hooks, lugs, and tail rings.</summary>
    public static StandardMaterial3D DarkSteel => s_darkSteel ??= new StandardMaterial3D
    {
        ResourceName = "ordnance_dark_steel",
        AlbedoColor = ColorFromHex(0x36393c),
        Roughness = 0.52f,
        Metallic = 0.68f,
    };

    /// <summary>Shared matte gunmetal for fuze pockets, venturi collars, and mortar bores.</summary>
    public static StandardMaterial3D Gunmetal => s_gunmetal ??= new StandardMaterial3D
    {
        ResourceName = "ordnance_gunmetal",
        AlbedoColor = ColorFromHex(0x25272a),
        Roughness = 0.58f,
        Metallic = 0.55f,
    };

    /// <summary>Shared weathered brass for US nose/tail arming vanes and fuze plugs.</summary>
    public static StandardMaterial3D BrassVane => s_brassVane ??= new StandardMaterial3D
    {
        ResourceName = "ordnance_brass_vane",
        AlbedoColor = ColorFromHex(0xb89648),
        Roughness = 0.42f,
        Metallic = 0.78f,
    };

    /// <summary>Shared bare satin alloy for natural metal lugs, caps, and weld flanges.</summary>
    public static StandardMaterial3D NaturalAlloy => s_naturalAlloy ??= new StandardMaterial3D
    {
        ResourceName = "ordnance_natural_alloy",
        AlbedoColor = ColorFromHex(0xb8bec2),
        Roughness = 0.38f,
        Metallic = 0.80f,
    };

    /// <summary>Shared weathered plywood for Me 262 R4M comb racks.</summary>
    public static StandardMaterial3D PlywoodRack => s_plywoodRack ??= BuildWoodRackMaterial();

    public static StandardMaterial3D PylonMaterialForStyle(string? rackStyle)
    {
        if (string.IsNullOrEmpty(rackStyle))
        {
            return DarkSteel;
        }

        if (rackStyle.StartsWith("etc-", StringComparison.OrdinalIgnoreCase)
            || rackStyle.StartsWith("pvc-", StringComparison.OrdinalIgnoreCase)
            || rackStyle.Equals("er4", StringComparison.OrdinalIgnoreCase)
            || rackStyle.Equals("wikingerschiff", StringComparison.OrdinalIgnoreCase)
            || rackStyle.Equals("wgr21-tube", StringComparison.OrdinalIgnoreCase))
        {
            return s_lwPylon ??= new StandardMaterial3D
            {
                ResourceName = "rack_lw_rlm02",
                AlbedoColor = LwRlm02.Darkened(0.06f),
                Roughness = 0.68f,
                Metallic = 0.24f,
            };
        }

        if (rackStyle.Equals("r4m-comb", StringComparison.OrdinalIgnoreCase))
        {
            return PlywoodRack;
        }

        if (rackStyle.StartsWith("raf-", StringComparison.OrdinalIgnoreCase)
            || rackStyle.Equals("rp3-rail", StringComparison.OrdinalIgnoreCase))
        {
            return rackStyle.Equals("rp3-rail", StringComparison.OrdinalIgnoreCase)
                ? DarkSteel
                : (s_rafPylon ??= new StandardMaterial3D
                {
                    ResourceName = "rack_raf_msg",
                    AlbedoColor = RafMsg.Darkened(0.08f),
                    Roughness = 0.66f,
                    Metallic = 0.22f,
                });
        }

        if (rackStyle.Equals("ro82-rail", StringComparison.OrdinalIgnoreCase)
            || rackStyle.Equals("ro132-rail", StringComparison.OrdinalIgnoreCase))
        {
            return DarkSteel;
        }

        if (rackStyle.StartsWith("vvs-", StringComparison.OrdinalIgnoreCase))
        {
            return s_vvsPylon ??= new StandardMaterial3D
            {
                ResourceName = "rack_vvs_grey_olive",
                AlbedoColor = VvsFabGrey.Darkened(0.10f),
                Roughness = 0.70f,
                Metallic = 0.24f,
            };
        }

        return rackStyle.Equals("hvar-stub", StringComparison.OrdinalIgnoreCase)
            ? DarkSteel
            : (s_usPylon ??= new StandardMaterial3D
            {
                ResourceName = "rack_us_alloy",
                AlbedoColor = ColorFromHex(0x888d86),
                Roughness = 0.62f,
                Metallic = 0.34f,
            });
    }

    /// <summary>Alpha-cutout perforated RLM 65 metal slat material for Ju 88 A-4 dive brakes.</summary>
    public static StandardMaterial3D DiveBrakeMaterial => s_diveBrakeMat ??= BuildDiveBrakeMaterial();

    /// <summary>Corrugated tambour door material for B-24J roll-up bomb-bay curtains.</summary>
    public static StandardMaterial3D GetCorrugatedDoorMaterial(Color baseColor)
    {
        if (s_corrugatedDoorMat is not null && s_corrugatedDoorMat.AlbedoColor == Colors.White)
        {
            // Cache keyed by tint would be overkill since B-24J is the sole RollUp bomber.
            return s_corrugatedDoorMat;
        }

        s_corrugatedDoorMat = BuildCorrugatedMaterial("bay_rollup_door", baseColor, 0.56f, 0.45f, 18);
        return s_corrugatedDoorMat;
    }

    /// <summary>Corrugated Junkers sheet-metal interior/door finish for Ju 52/3m.</summary>
    public static StandardMaterial3D GetCorrugatedSkinMaterial(Color baseColor) =>
        s_corrugatedInteriorMat ??= BuildCorrugatedMaterial("bay_ju52_corrugated", baseColor, 0.72f, 0.24f, 16);

    private static string InferFallbackScheme(StoreDefinition store) => store.Kind switch
    {
        StoreKind.Torpedo => store.Id.StartsWith("uk-", StringComparison.Ordinal)
            ? "rn-torpedo-green"
            : store.Id.StartsWith("us-", StringComparison.Ordinal)
                ? "usn-torpedo-olive"
                : store.Id.StartsWith("vvs-", StringComparison.Ordinal)
                    ? "vvs-torpedo-grey"
                    : store.Id.StartsWith("ijn-", StringComparison.Ordinal)
                        ? "ijn-torpedo-black"
                        : store.Id.StartsWith("it-", StringComparison.Ordinal)
                            ? "it-torpedo-steel"
                            : "lw-torpedo-grey",
        StoreKind.Rocket => store.Id.StartsWith("rp3", StringComparison.Ordinal)
            ? "raf-rp3-od-black"
            : store.Id.StartsWith("hvar", StringComparison.Ordinal)
                ? "us-grey-he-yellow"
                : store.Id.StartsWith("wgr", StringComparison.Ordinal)
                    ? "lw-rlm02-wgr21"
                    : store.Id.StartsWith("rs-", StringComparison.Ordinal)
                        ? "vvs-rocket-grey-green"
                        : "lw-r4m-dark-steel",
        StoreKind.DropTank => store.Id.Contains("lw", StringComparison.Ordinal)
            ? "lw-rlm76"
            : store.Id.Contains("imp", StringComparison.Ordinal)
                ? "raf-medium-sea-grey"
                : store.Id.Contains("ija", StringComparison.Ordinal)
                    ? "ija-aluminum-tank"
                    : store.Id.Contains("ijn", StringComparison.Ordinal)
                        ? "ijn-ameiro-tank"
                        : "us-aluminum",
        _ => store.Id.StartsWith("uk-", StringComparison.Ordinal)
            ? "raf-dbg-he"
            : store.Id.StartsWith("sc-", StringComparison.Ordinal)
                ? "lw-rlm65-sc-yellow"
                : store.Id.StartsWith("sd-", StringComparison.Ordinal)
                    ? "lw-rlm02-sd-red"
                    : store.Id.StartsWith("pc-", StringComparison.Ordinal)
                        ? "lw-rlm02-pc-blue"
                        : store.Id.StartsWith("fab-", StringComparison.Ordinal)
                            ? "vvs-grey-fab"
                            : store.Id.StartsWith("ija-", StringComparison.Ordinal)
                                ? "ija-olive-brown"
                                : store.Id.StartsWith("ijn-type99", StringComparison.Ordinal)
                                    ? "ijn-ap-grey-band"
                                    : store.Id.StartsWith("ijn-", StringComparison.Ordinal)
                                        ? "ijn-navy-grey"
                                        : store.Id.StartsWith("it-", StringComparison.Ordinal)
                                            ? "it-bomb-grey-blue"
                                            : "us-od-he-yellow",
    };

    private static Dictionary<string, PaintSpec> BuildPaintSpecs() => new(StringComparer.Ordinal)
    {
        ["us-od-he-yellow"] = new(UsOliveDrab, UsOliveDrab, 1f, 0.78f, 0.14f, 0.16f, 0.10f, false, false, new[]
        {
            new BandSpec(0.24f, 0.022f, UsYellowBand),
            new BandSpec(0.46f, 0.010f, UsYellowBand),
            new BandSpec(0.68f, 0.022f, UsYellowBand),
        }),
        ["us-od-inc-purple"] = new(UsOliveDrab, UsOliveDrab, 1f, 0.78f, 0.14f, 0.15f, 0.10f, false, false, new[]
        {
            new BandSpec(0.32f, 0.030f, UsPurpleBand),
            new BandSpec(0.64f, 0.022f, UsPurpleBand),
        }),
        ["us-grey-he-yellow"] = new(UsLightGrey, UsLightGrey.Darkened(0.06f), 0.30f, 0.66f, 0.18f, 0.14f, 0.08f, false, false, new[]
        {
            new BandSpec(0.20f, 0.024f, UsYellowBand),
            new BandSpec(0.32f, 0.012f, LwRed),
        }),
        ["us-grey-inc-purple"] = new(UsLightGrey, UsLightGrey, 1f, 0.74f, 0.12f, 0.15f, 0.10f, false, false, new[]
        {
            new BandSpec(0.34f, 0.032f, UsPurpleBand),
            new BandSpec(0.50f, 0.014f, LwRed),
        }),
        ["us-aluminum"] = new(UsAluminum, UsAluminum.Darkened(0.05f), 0.50f, 0.36f, 0.78f, 0.20f, 0.08f, false, false, Array.Empty<BandSpec>()),
        ["us-paper-silver"] = new(UsPaperSilver, ColorFromHex(0x9a9788), 0.52f, 0.84f, 0.18f, 0.24f, 0.12f, true, false, new[]
        {
            new BandSpec(0.34f, 0.012f, DarkStrap()),
            new BandSpec(0.66f, 0.012f, DarkStrap()),
        }),

        ["raf-dbg-he"] = new(RafBronzeGreen, RafBronzeGreen, 1f, 0.75f, 0.15f, 0.16f, 0.10f, false, false, new[]
        {
            new BandSpec(0.16f, 0.024f, RafRedBand),
            new BandSpec(0.46f, 0.028f, RafGreenBand),
        }),
        ["raf-dbg-hc"] = new(RafBronzeGreen, RafBronzeGreen.Darkened(0.08f), 0.78f, 0.76f, 0.18f, 0.24f, 0.12f, false, false, new[]
        {
            new BandSpec(0.16f, 0.022f, RafRedBand),
            new BandSpec(0.38f, 0.026f, RafGreenBand),
            new BandSpec(0.52f, 0.018f, RafPinkBand),
            new BandSpec(0.66f, 0.014f, RafWhiteBand),
        }),
        ["raf-dbg-sap"] = new(RafBronzeGreen, RafBronzeGreen, 1f, 0.72f, 0.20f, 0.15f, 0.09f, false, false, new[]
        {
            new BandSpec(0.18f, 0.024f, RafRedBand),
            new BandSpec(0.50f, 0.022f, RafGreenBand),
        }),
        ["raf-dbg-inc"] = new(RafBronzeGreen, ColorFromHex(0x2b2e2c), 0.82f, 0.74f, 0.22f, 0.22f, 0.12f, false, false, new[]
        {
            new BandSpec(0.24f, 0.026f, RafRedBand),
            new BandSpec(0.50f, 0.022f, RafPinkBand),
            new BandSpec(0.76f, 0.026f, RafRedBand),
        }),
        ["raf-ti-red"] = new(RafBronzeGreen, RafMsg, 0.60f, 0.72f, 0.16f, 0.16f, 0.08f, false, false, new[]
        {
            new BandSpec(0.20f, 0.048f, ColorFromHex(0xd42c28)),
            new BandSpec(0.42f, 0.018f, RafWhiteBand),
        }),
        ["raf-rp3-od-black"] = new(RafRp3Head, RafBronzeGreen.Lightened(0.06f), 0.38f, 0.68f, 0.22f, 0.16f, 0.09f, false, false, new[]
        {
            new BandSpec(0.16f, 0.018f, RafRedBand),
            new BandSpec(0.22f, 0.016f, RafWhiteBand),
            new BandSpec(0.28f, 0.018f, UsYellowBand),
        }),
        ["raf-medium-sea-grey"] = new(RafMsg, RafMsg.Darkened(0.04f), 0.50f, 0.62f, 0.22f, 0.18f, 0.09f, false, false, Array.Empty<BandSpec>()),

        ["lw-rlm02-sc-yellow"] = new(LwRlm02, LwRlm02, 1f, 0.74f, 0.15f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.84f, 0.046f, LwYellow),
        }),
        ["lw-rlm65-sc-yellow"] = new(LwRlm65, LwRlm65, 1f, 0.68f, 0.16f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.84f, 0.046f, LwYellow),
        }),
        ["lw-rlm02-sd-red"] = new(LwRlm02, LwRlm02.Darkened(0.08f), 0.68f, 0.74f, 0.18f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.84f, 0.046f, LwRed),
        }),
        ["lw-rlm02-pc-blue"] = new(LwRlm02, ColorFromHex(0x8e9294), 0.72f, 0.68f, 0.26f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.84f, 0.046f, LwBlue),
        }),
        ["lw-rlm65-pc-blue"] = new(LwRlm65, ColorFromHex(0xa8b0b4), 0.72f, 0.66f, 0.26f, 0.18f, 0.09f, false, false, new[]
        {
            new BandSpec(0.84f, 0.046f, LwBlue),
        }),
        ["lw-khaki-ab-red2"] = new(LwKhaki, LwKhaki.Darkened(0.06f), 0.65f, 0.76f, 0.16f, 0.22f, 0.12f, false, false, new[]
        {
            new BandSpec(0.79f, 0.022f, LwRed),
            new BandSpec(0.87f, 0.022f, LwRed),
        }),
        ["lw-rlm02-wgr21"] = new(LwRlm02.Darkened(0.18f), ColorFromHex(0x4b4c42), 0.45f, 0.74f, 0.24f, 0.18f, 0.12f, false, false, new[]
        {
            new BandSpec(0.28f, 0.016f, LwYellow),
        }),
        ["lw-r4m-dark-steel"] = new(LwDarkSteel, ColorFromHex(0x2c322b), 0.35f, 0.60f, 0.50f, 0.15f, 0.10f, false, false, new[]
        {
            new BandSpec(0.18f, 0.016f, RafWhiteBand),
        }),
        ["lw-rlm76"] = new(LwRlm76, LwRlm76.Darkened(0.04f), 0.50f, 0.62f, 0.24f, 0.20f, 0.09f, false, false, Array.Empty<BandSpec>()),

        ["vvs-grey-fab"] = new(VvsFabGrey, VvsDarkGrey, 0.68f, 0.76f, 0.18f, 0.20f, 0.12f, false, false, new[]
        {
            new BandSpec(0.22f, 0.016f, VvsYellowBand),
            new BandSpec(0.64f, 0.012f, DarkStrap()),
        }),
        ["vvs-rocket-grey-green"] = new(VvsOliveGreen, VvsDarkGrey, 0.42f, 0.70f, 0.24f, 0.16f, 0.11f, false, false, new[]
        {
            new BandSpec(0.20f, 0.018f, VvsRedBand),
            new BandSpec(0.41f, 0.012f, DarkStrap()),
        }),

        ["ijn-ameiro-tank"] = new(ColorFromHex(0xa8a896), ColorFromHex(0x989988), 0.50f, 0.54f, 0.18f, 0.16f, 0.08f, false, false, new[]
        {
            new BandSpec(0.50f, 0.014f, ColorFromHex(0x9e2424)),
        }),
        ["ija-aluminum-tank"] = new(ColorFromHex(0xb8bec2), ColorFromHex(0xa6acb0), 0.50f, 0.38f, 0.74f, 0.18f, 0.08f, false, false, new[]
        {
            new BandSpec(0.48f, 0.014f, ColorFromHex(0x9e2424)),
        }),
        ["ijn-navy-grey"] = new(ColorFromHex(0x52585c), ColorFromHex(0x3e4448), 0.65f, 0.74f, 0.22f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.16f, 0.032f, ColorFromHex(0x326a3c)),
            new BandSpec(0.24f, 0.018f, ColorFromHex(0xb82e28)),
        }),
        ["lw-torpedo-grey"] = new(ColorFromHex(0x6e767b), ColorFromHex(0x4b5154), 0.70f, 0.56f, 0.42f, 0.20f, 0.12f, false, false, new[]
        {
            new BandSpec(0.23f, 0.022f, LwRed),
        }),
        ["rn-torpedo-green"] = new(ColorFromHex(0x3f4c3f), ColorFromHex(0x2f3533), 0.66f, 0.58f, 0.36f, 0.20f, 0.12f, false, false, new[]
        {
            new BandSpec(0.22f, 0.024f, UsYellowBand),
        }),
        ["usn-torpedo-olive"] = new(ColorFromHex(0x4f5242), ColorFromHex(0x886b4a), 0.78f, 0.62f, 0.32f, 0.22f, 0.12f, false, false, new[]
        {
            new BandSpec(0.24f, 0.022f, UsYellowBand),
        }),
        ["vvs-torpedo-grey"] = new(ColorFromHex(0x5b6461), ColorFromHex(0x3d4342), 0.68f, 0.58f, 0.38f, 0.20f, 0.13f, false, false, new[]
        {
            new BandSpec(0.23f, 0.020f, VvsRedBand),
        }),
        ["ijn-torpedo-black"] = new(ColorFromHex(0x282b2e), ColorFromHex(0x785f41), 0.78f, 0.54f, 0.44f, 0.20f, 0.12f, false, false, new[]
        {
            new BandSpec(0.22f, 0.022f, LwYellow),
        }),
        ["ija-olive-brown"] = new(ColorFromHex(0x464838), ColorFromHex(0x37392c), 0.68f, 0.76f, 0.18f, 0.18f, 0.11f, false, false, new[]
        {
            new BandSpec(0.16f, 0.024f, ColorFromHex(0xb42c26)),
            new BandSpec(0.24f, 0.020f, UsYellowBand),
        }),
        ["ijn-ap-grey-band"] = new(ColorFromHex(0x495056), ColorFromHex(0x383e43), 0.66f, 0.66f, 0.30f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.15f, 0.026f, ColorFromHex(0x35648e)),
            new BandSpec(0.23f, 0.018f, RafWhiteBand),
        }),
        ["it-bomb-grey-blue"] = new(ColorFromHex(0x66747e), ColorFromHex(0x525e67), 0.68f, 0.72f, 0.20f, 0.18f, 0.10f, false, false, new[]
        {
            new BandSpec(0.20f, 0.024f, ColorFromHex(0xb4302a)),
            new BandSpec(0.84f, 0.036f, UsYellowBand),
        }),
        ["it-torpedo-steel"] = new(ColorFromHex(0x6a7276), ColorFromHex(0x7c6244), 0.78f, 0.56f, 0.42f, 0.20f, 0.12f, false, false, new[]
        {
            new BandSpec(0.22f, 0.024f, ColorFromHex(0xb4302a)),
        }),
    };

    private static Color DarkStrap() => ColorFromHex(0x3a3b38);

    private static StandardMaterial3D BuildWeatheredMaterial(string key, PaintSpec spec)
    {
        var albedo = Image.CreateEmpty(TexWidth, TexHeight, false, Image.Format.Rgba8);
        var rough = Image.CreateEmpty(TexWidth, TexHeight, false, Image.Format.L8);
        int seed = StableHash(key);

        for (int y = 0; y < TexHeight; y++)
        {
            float v = y / (float)(TexHeight - 1);
            Color rowBase = v >= spec.SecondaryVStart ? spec.SecondaryColor : spec.BaseColor;
            float rowBandRough = spec.Roughness;

            // Check crisp painted classification bands in normalized axial V.
            bool inBand = false;
            for (int b = 0; b < spec.Bands.Length; b++)
            {
                BandSpec band = spec.Bands[b];
                if (MathF.Abs(v - band.VCenter) <= band.VHalfWidth)
                {
                    rowBase = band.Color;
                    rowBandRough = MathF.Min(spec.Roughness, 0.58f);
                    inBand = true;
                    break;
                }
            }

            // Circumferential welded seam lines and faint rivet ticks.
            bool onSeam = MathF.Abs(v - 0.28f) < 0.0045f
                || MathF.Abs(v - 0.50f) < 0.0045f
                || MathF.Abs(v - 0.72f) < 0.0045f;
            bool onRivetRow = MathF.Abs(v - 0.295f) < 0.004f || MathF.Abs(v - 0.705f) < 0.004f;
            float oilPool = MathF.Sin(v * MathF.PI) * spec.GrimeStrength;

            for (int x = 0; x < TexWidth; x++)
            {
                float u = x / (float)TexWidth;
                float n = ValueNoise(x, y, seed);
                float streak = ValueNoise(x, y / 5, seed ^ 0x51a7) * 0.65f + n * 0.35f;
                float shade = 1.0f + (streak - 0.5f) * spec.GrimeStrength * 1.4f;

                if (spec.IsPaper)
                {
                    float fiber = ValueNoise(x / 3, y, seed ^ 0x2f19) - 0.5f;
                    shade += fiber * 0.14f;
                    if (MathF.Abs(u - 0.25f) < 0.012f || MathF.Abs(u - 0.75f) < 0.012f)
                    {
                        shade *= 0.88f;
                    }
                }

                Color pixelBase = rowBase;
                // Subtle anti-aliased stenciled marking lines on body flank (smooth at close range).
                if (!inBand && v > 0.355f && v < 0.405f && ((u > 0.19f && u < 0.33f) || (u > 0.69f && u < 0.83f)))
                {
                    int rowInBlock = (y - (int)(0.355f * TexHeight));
                    bool inLine = (rowInBlock >= 2 && rowInBlock <= 6) || (rowInBlock >= 11 && rowInBlock <= 14) || (rowInBlock >= 19 && rowInBlock <= 22);
                    int colMod = x % 7;
                    if (inLine && colMod >= 1 && colMod <= 4)
                    {
                        float edgeFade = (colMod == 1 || colMod == 4) ? 0.30f : 0.58f;
                        float stencilLuma = pixelBase.R * 0.299f + pixelBase.G * 0.587f + pixelBase.B * 0.114f;
                        Color targetCol = stencilLuma > 0.35f ? pixelBase.Darkened(0.55f) : pixelBase.Lightened(0.55f);
                        pixelBase = pixelBase.Lerp(targetCol, edgeFade);
                    }
                }

                if (onSeam)
                {
                    shade *= 1.0f - spec.SeamStrength;
                }
                else if (onRivetRow && (x % 8 == 0 || x % 8 == 1))
                {
                    shade *= 1.0f + spec.SeamStrength * 0.45f;
                }

                // Slight ventral grime darkening along bottom quadrant (u ≈ 0.5).
                float bottomFactor = MathF.Exp(-MathF.Pow((u - 0.5f) * 5.0f, 2.0f));
                shade *= 1.0f - bottomFactor * oilPool * 0.65f;

                Color c = new(
                    Mathf.Clamp(pixelBase.R * shade, 0.0f, 1.0f),
                    Mathf.Clamp(pixelBase.G * shade, 0.0f, 1.0f),
                    Mathf.Clamp(pixelBase.B * shade, 0.0f, 1.0f),
                    1.0f);
                albedo.SetPixel(x, y, c);

                float rVal = Mathf.Clamp(
                    rowBandRough + (n - 0.5f) * 0.14f - (onSeam ? 0.08f : 0.0f) + bottomFactor * 0.08f,
                    0.18f, 0.96f);
                rough.SetPixel(x, y, new Color(rVal, rVal, rVal, 1.0f));
            }
        }

        albedo.GenerateMipmaps();
        rough.GenerateMipmaps();
        return new StandardMaterial3D
        {
            ResourceName = $"ordnance_{key}",
            AlbedoTexture = ImageTexture.CreateFromImage(albedo),
            Roughness = 1.0f,
            RoughnessTexture = ImageTexture.CreateFromImage(rough),
            Metallic = spec.Metallic,
            TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmaps,
        };
    }

    private static StandardMaterial3D BuildWoodRackMaterial()
    {
        const int sz = 64;
        var img = Image.CreateEmpty(sz, sz, false, Image.Format.Rgba8);
        Color baseWood = ColorFromHex(0x8e6b47);
        for (int y = 0; y < sz; y++)
        {
            for (int x = 0; x < sz; x++)
            {
                float grain = MathF.Sin((x * 0.45f) + ValueNoise(x / 2, y / 6, 41) * 3.0f) * 0.5f + 0.5f;
                float s = 0.86f + grain * 0.24f;
                img.SetPixel(x, y, new Color(baseWood.R * s, baseWood.G * s, baseWood.B * s, 1.0f));
            }
        }
        img.GenerateMipmaps();
        return new StandardMaterial3D
        {
            ResourceName = "rack_plywood_r4m",
            AlbedoTexture = ImageTexture.CreateFromImage(img),
            Roughness = 0.82f,
            Metallic = 0.04f,
        };
    }

    private static StandardMaterial3D BuildDiveBrakeMaterial()
    {
        const int w = 128;
        const int h = 32;
        var img = Image.CreateEmpty(w, h, false, Image.Format.Rgba8);
        Color baseCol = LwRlm65;
        Color edgeCol = LwRlm65.Darkened(0.28f);
        for (int y = 0; y < h; y++)
        {
            bool frameY = y < 4 || y >= h - 4 || (y >= h / 2 - 1 && y <= h / 2 + 1);
            for (int x = 0; x < w; x++)
            {
                int cellX = x % 16;
                bool frameX = cellX < 3 || cellX >= 13;
                bool openSlot = !frameY && !frameX && y >= 5 && y < h - 5;
                if (openSlot)
                {
                    img.SetPixel(x, y, new Color(0.0f, 0.0f, 0.0f, 0.0f));
                }
                else
                {
                    bool bevel = (cellX == 3 || cellX == 12 || y == 4 || y == h - 5);
                    img.SetPixel(x, y, bevel ? edgeCol : baseCol);
                }
            }
        }
        img.GenerateMipmaps();
        return new StandardMaterial3D
        {
            ResourceName = "ju88_dive_brake_slat",
            AlbedoTexture = ImageTexture.CreateFromImage(img),
            Roughness = 0.62f,
            Metallic = 0.30f,
            Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor,
            AlphaScissorThreshold = 0.5f,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
    }

    private static StandardMaterial3D BuildCorrugatedMaterial(
        string name, Color baseColor, float roughness, float metallic, int ribCount)
    {
        const int w = 64;
        const int h = 128;
        var img = Image.CreateEmpty(w, h, false, Image.Format.Rgba8);
        for (int y = 0; y < h; y++)
        {
            float v = y / (float)h;
            float wave = MathF.Sin(v * ribCount * MathF.Tau);
            float shade = 0.84f + 0.16f * wave;
            for (int x = 0; x < w; x++)
            {
                float n = (ValueNoise(x, y, StableHash(name)) - 0.5f) * 0.06f;
                float s = shade + n;
                img.SetPixel(x, y, new Color(
                    Mathf.Clamp(baseColor.R * s, 0f, 1f),
                    Mathf.Clamp(baseColor.G * s, 0f, 1f),
                    Mathf.Clamp(baseColor.B * s, 0f, 1f),
                    1.0f));
            }
        }
        img.GenerateMipmaps();
        return new StandardMaterial3D
        {
            ResourceName = name,
            AlbedoTexture = ImageTexture.CreateFromImage(img),
            Roughness = roughness,
            Metallic = metallic,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
    }

    private static int StableHash(string s)
    {
        unchecked
        {
            int h = 17;
            for (int i = 0; i < s.Length; i++)
            {
                h = h * 31 + s[i];
            }
            return h;
        }
    }

    private static float ValueNoise(int x, int y, int seed)
    {
        unchecked
        {
            int n = x * 374761393 + y * 668265263 + seed * 1442695041;
            n = (n ^ (n >> 13)) * 1274126177;
            return ((n ^ (n >> 16)) & 0x7fff) / 32767.0f;
        }
    }

    private static Color ColorFromHex(uint rgb) => new(
        ((rgb >> 16) & 0xff) / 255.0f,
        ((rgb >> 8) & 0xff) / 255.0f,
        (rgb & 0xff) / 255.0f);
}
