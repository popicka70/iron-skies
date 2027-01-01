using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

/// <summary>
/// Runtime loader and GPU texture/material cache for the modular 3-layer aircraft livery
/// system (ADR-0073 / Spec 0178). Zero steady-state per-frame allocations.
/// </summary>
public static class AircraftLiveryRuntime
{
    private const string MarkingsJsonPath = "res://assets/liveries/markings.json";
    private const string ImmatriculationsJsonPath = "res://assets/liveries/immatriculations.json";
    private const string MarkingsDir = "res://assets/liveries/markings/";

    private static readonly StringName ParamAlbedoTex = "albedo_tex";
    private static readonly StringName ParamHasAlbedoTex = "has_albedo_tex";
    private static readonly StringName ParamLiveryActive = "livery_active";
    private static readonly StringName ParamLiveryHasMarking = "livery_has_marking";
    private static readonly StringName ParamLiveryHasImmat = "livery_has_immat";
    private static readonly StringName ParamLiveryMarkingTex = "livery_marking_tex";
    private static readonly StringName ParamLiveryImmatTex = "livery_immat_tex";
    private static readonly StringName ParamLiveryWingRect = "livery_wing_rect";
    private static readonly StringName ParamLiveryWingBounds = "livery_wing_bounds";
    private static readonly StringName ParamLiveryFuseRect = "livery_fuse_rect";
    private static readonly StringName ParamLiveryFinRect = "livery_fin_rect";
    private static readonly StringName ParamLiveryMarkingFlags = "livery_marking_flags";
    private static readonly StringName ParamLiveryOverpaint = "livery_overpaint";
    private static readonly StringName ParamLiveryImmatRect = "livery_immat_rect";
    private static readonly StringName ParamLiveryFinSerialRect = "livery_fin_serial_rect";
    private static readonly StringName ParamLiveryBandParams = "livery_band_params";
    private static readonly StringName ParamLiveryBandColor = "livery_band_color";
    private static readonly StringName ParamLiveryNoseParams = "livery_nose_params";
    private static readonly StringName ParamLiveryNoseColor = "livery_nose_color";
    private static readonly StringName ParamLiverySpinnerParams = "livery_spinner_params";
    private static readonly StringName ParamLiverySpinnerColor = "livery_spinner_color";
    private static readonly StringName ParamLiverySurfaceParams = "livery_surface_params";
    private static readonly StringName ParamLiveryCamoPattern = "livery_camo_pattern";
    private static readonly StringName ParamLiveryCamoColA = "livery_camo_col_a";
    private static readonly StringName ParamLiveryCamoColB = "livery_camo_col_b";
    private static readonly StringName ParamLiveryCamoColLower = "livery_camo_col_lower";
    private static readonly StringName ParamLiveryCamoColAccent = "livery_camo_col_accent";
    private static readonly StringName ParamLiveryCamoParams = "livery_camo_params";
    private static readonly StringName ParamLiveryAirframeBounds = "livery_airframe_bounds";
    private static readonly StringName ParamLiveryTopoParams = "livery_topo_params";

    private static readonly AircraftLiveryCatalog s_catalog = new();
    private static bool s_sharedLoaded;
    private static readonly HashSet<string> s_probedAircraft = new(StringComparer.Ordinal);
    private static readonly Dictionary<string, Texture2D?> s_textureCache = new(StringComparer.Ordinal);
    private static readonly Dictionary<string, ImageTexture?> s_immatTexCache = new(StringComparer.Ordinal);
    private static readonly Dictionary<(ulong BaseMatId, string LiveryKey), ShaderMaterial> s_materialCache = new();

    public static AircraftLiveryCatalog Catalog
    {
        get
        {
            EnsureSharedCatalogLoaded();
            return s_catalog;
        }
    }

    public static bool HasLiverySupport(string aircraftId)
    {
        EnsureAircraftLoaded(aircraftId);
        return s_catalog.HasAircraft(aircraftId);
    }

    public static bool TryGetConfig(string aircraftId, out AircraftLiveryConfig config)
    {
        EnsureAircraftLoaded(aircraftId);
        return s_catalog.TryGetAircraft(aircraftId, out config);
    }

    public static bool TryResolve(
        string aircraftId,
        AircraftLiverySelection selection,
        out ResolvedAircraftLivery resolved)
    {
        EnsureAircraftLoaded(aircraftId);
        return s_catalog.TryResolve(aircraftId, selection, out resolved);
    }

    public static bool TryCoerce(
        string aircraftId,
        AircraftLiverySelection selection,
        bool historicalOnly,
        out AircraftLiverySelection coerced)
    {
        EnsureAircraftLoaded(aircraftId);
        if (!s_catalog.HasAircraft(aircraftId))
        {
            coerced = selection.Normalized();
            return false;
        }

        coerced = s_catalog.CoerceSelection(aircraftId, selection, historicalOnly);
        return true;
    }

    public static ShaderMaterial GetOrCreateLiveryMaterial(
        ShaderMaterial baseAirframeMaterial,
        ResolvedAircraftLivery resolved)
    {
        var key = (baseAirframeMaterial.GetInstanceId(), resolved.CacheKey);
        if (s_materialCache.TryGetValue(key, out ShaderMaterial? cached) && GodotObject.IsInstanceValid(cached))
        {
            return cached;
        }

        var mat = (ShaderMaterial)baseAirframeMaterial.Duplicate();
        mat.ResourceName = $"{baseAirframeMaterial.ResourceName}_livery_{resolved.Camouflage.Id}";
        ApplyToShaderMaterial(mat, resolved);
        s_materialCache[key] = mat;
        return mat;
    }

    public static void ApplyToShaderMaterial(ShaderMaterial mat, ResolvedAircraftLivery resolved)
    {
        LiveryCamouflageEntry camo = resolved.Camouflage;
        int patternCode = camo.UseOriginalTexture ? 0 : MapPatternCode(camo.Pattern);

        // Layer 1: Either bespoke unmarked PNG texture, GPU procedural pattern, or original 4K baked texture.
        if (patternCode == 0 && !camo.UseOriginalTexture && !string.IsNullOrEmpty(camo.TextureFile))
        {
            string camoPath = $"res://assets/aircraft/{resolved.AircraftId}/camo/{camo.TextureFile}";
            Texture2D? camoTex = LoadCachedTexture(camoPath);
            if (camoTex is not null)
            {
                mat.SetShaderParameter(ParamAlbedoTex, camoTex);
                mat.SetShaderParameter(ParamHasAlbedoTex, true);
            }
        }

        mat.SetShaderParameter(ParamLiveryCamoPattern, patternCode);
        mat.SetShaderParameter(ParamLiveryCamoColA, ToColor(camo.ColorA));
        mat.SetShaderParameter(ParamLiveryCamoColB, ToColor(camo.ColorB));
        mat.SetShaderParameter(ParamLiveryCamoColLower, ToColor(camo.LowerColor));
        mat.SetShaderParameter(ParamLiveryCamoColAccent, ToColor(camo.AccentColor));
        mat.SetShaderParameter(ParamLiveryCamoParams, new Vector4(
            (float)camo.DemarcationHeight,
            (float)camo.PatternSoftness,
            (float)camo.MottleStrength,
            MapExtraTrimCode(camo.ExtraTrim)));

        AircraftLiveryPlacement p = resolved.Placement;
        mat.SetShaderParameter(ParamLiveryAirframeBounds, new Vector4(
            (float)p.AirframeHalfSpan,
            (float)p.AirframeNoseZ,
            (float)p.AirframeTailZ,
            (float)p.AirframeWingY));
        mat.SetShaderParameter(ParamLiveryTopoParams, new Vector4(
            (float)p.FinAbsXCenter,
            (float)p.FuseAbsXCenter,
            p.AllowFuselageMarkings ? 1.0f : 0.0f,
            p.AllowFinMarkings ? 1.0f : 0.0f));

        mat.SetShaderParameter(ParamLiveryWingRect, new Vector4((float)p.WingAbsX, (float)p.WingZ, (float)p.WingUpperSize, (float)p.WingLowerSize));
        mat.SetShaderParameter(ParamLiveryWingBounds, new Vector4((float)p.WingAbsXMin, (float)p.WingAbsXMax, (float)p.WingZMin, (float)p.WingZMax));
        mat.SetShaderParameter(ParamLiveryFuseRect, new Vector4((float)p.FuseZ, (float)p.FuseY, (float)p.FuseSize, (float)p.FuseAbsXMax));
        mat.SetShaderParameter(ParamLiveryFinRect, new Vector4((float)p.FinZMin, (float)p.FinZMax, (float)p.FinYMin, (float)p.FinYMax));
        mat.SetShaderParameter(ParamLiveryImmatRect, new Vector4((float)p.ImmatZMin, (float)p.ImmatZMax, (float)p.ImmatYMin, (float)p.ImmatYMax));
        mat.SetShaderParameter(ParamLiveryFinSerialRect, new Vector4((float)p.FinSerialZMin, (float)p.FinSerialZMax, (float)p.FinSerialYMin, (float)p.FinSerialYMax));

        // Layer 2: National Markings 2x2 atlas.
        LiveryMarkingsEntry mk = resolved.Markings;
        Texture2D? markTex = !string.IsNullOrEmpty(mk.AtlasFile)
            ? LoadCachedTexture(MarkingsDir + mk.AtlasFile)
            : null;
        bool hasMarking = markTex is not null && (mk.HasWingUpper || mk.HasWingLower || mk.HasFuselage || mk.HasFinRudder);
        mat.SetShaderParameter(ParamLiveryHasMarking, hasMarking);
        if (hasMarking && markTex is not null)
        {
            mat.SetShaderParameter(ParamLiveryMarkingTex, markTex);
            mat.SetShaderParameter(ParamLiveryMarkingFlags, new Vector4(
                mk.HasWingUpper ? 1.0f : 0.0f,
                mk.HasWingLower ? 1.0f : 0.0f,
                mk.HasFuselage ? 1.0f : 0.0f,
                mk.HasFinRudder ? 1.0f : 0.0f));
            mat.SetShaderParameter(ParamLiveryOverpaint, new Color(
                (float)mk.OverpaintPatchColor.R,
                (float)mk.OverpaintPatchColor.G,
                (float)mk.OverpaintPatchColor.B,
                (float)mk.OverpaintStrength));
        }
        else
        {
            mat.SetShaderParameter(ParamLiveryMarkingFlags, Vector4.Zero);
            mat.SetShaderParameter(ParamLiveryOverpaint, new Color(0.0f, 0.0f, 0.0f, 0.0f));
        }

        // Layer 3: Runtime-rasterized non-mirrored immatriculation strip + fin serial.
        ImageTexture? immatTex = GetOrCreateImmatTexture(resolved);
        mat.SetShaderParameter(ParamLiveryHasImmat, immatTex is not null);
        if (immatTex is not null)
        {
            mat.SetShaderParameter(ParamLiveryImmatTex, immatTex);
        }

        // Optional theatre accents (fuselage band, nose cowl, spinner style).
        LiveryImmatriculationEntry im = resolved.Immatriculation;
        float bandStyle = im.FuselageBandStyle switch
        {
            "solid" => 1.0f,
            "tricolour-slovak" => 2.0f,
            "tricolour-swiss" => 3.0f,
            _ => 0.0f,
        };
        mat.SetShaderParameter(ParamLiveryBandParams, new Vector4((float)p.BandZMin, (float)p.BandZMax, bandStyle, (float)p.FinAbsXMax));
        mat.SetShaderParameter(ParamLiveryBandColor, new Color((float)im.FuselageBandColor.R, (float)im.FuselageBandColor.G, (float)im.FuselageBandColor.B, 1.0f));

        float noseStyle = im.NoseAccentStyle switch
        {
            "lower-cowl" => 1.0f,
            "full-nose" => 2.0f,
            _ => 0.0f,
        };
        mat.SetShaderParameter(ParamLiveryNoseParams, new Vector4((float)p.NoseZMin, (float)p.NoseZMax, (float)p.NoseLowerYMax, noseStyle));
        mat.SetShaderParameter(ParamLiveryNoseColor, new Color((float)im.NoseAccentColor.R, (float)im.NoseAccentColor.G, (float)im.NoseAccentColor.B, 1.0f));

        float spinnerStyle = im.SpinnerStyle switch
        {
            "white-spiral" => 1.0f,
            "solid" => 2.0f,
            "tricolour-slovak" => 3.0f,
            "segmented" => 4.0f,
            _ => 0.0f,
        };
        mat.SetShaderParameter(ParamLiverySpinnerParams, new Vector4((float)p.SpinnerZTip, (float)p.SpinnerZBack, (float)p.SpinnerCenterY, spinnerStyle));
        mat.SetShaderParameter(ParamLiverySpinnerColor, new Color((float)im.SpinnerColor.R, (float)im.SpinnerColor.G, (float)im.SpinnerColor.B, 1.0f));

        bool isWw1 = IronSkies.FlightModel.Combat.AircraftFactionResolver.IsWw1Aircraft(resolved.AircraftId);
        mat.SetShaderParameter(ParamLiverySurfaceParams, new Vector4(
            camo.IsBareMetal ? 0.85f : 0.0f,
            (float)camo.RoughnessBias,
            p.IsMultiWing ? 1.0f : 0.0f,
            isWw1 ? 1.0f : 0.0f));

        // Pure pass-through when Original Baked is paired with no markings, no immatriculation, and no accents.
        bool anyOverlay = patternCode > 0 || !camo.UseOriginalTexture || hasMarking || immatTex is not null
            || bandStyle > 0.5f || noseStyle > 0.5f || spinnerStyle > 0.5f || camo.IsBareMetal
            || MathF.Abs((float)camo.RoughnessBias) > 0.001f;
        mat.SetShaderParameter(ParamLiveryActive, anyOverlay);
    }

    private static Color ToColor(LiveryColorRgb c) => new((float)c.R, (float)c.G, (float)c.B, 1.0f);

    private static int MapPatternCode(string pattern) => pattern switch
    {
        "raf_disruptive" => 1,
        "lw_splinter" => 2,
        "vvs_wave" => 3,
        "usaaf_solid" => 4,
        "bare_metal" => 5,
        "desert_spots" => 6,
        "winter_whitewash" => 7,
        "night_bomber" => 8,
        "nachtjaeger_squiggle" => 9,
        "ww1_lozenge" => 10,
        "ww1_streaked" => 11,
        "ww1_dazzle_stripes" => 12,
        "ww2_field_bicolor" => 13,
        "ww1_doped_linen" => 14,
        "ww1_aluminum_dope" => 15,
        _ => 0,
    };

    private static float MapExtraTrimCode(string extraTrim) => extraTrim switch
    {
        "dday-stripes" => 1.0f,
        "sky-tail-band" => 2.0f,
        "anti-glare" => 3.0f,
        "anti-glare-trim" => 4.0f,
        "vvs-3tone" => 5.0f,
        "dday-lower" => 6.0f,
        "jv44-belly" => 7.0f,
        "checker-nose" => 8.0f,
        "ww1-bicolor-tail" => 9.0f,
        "plywood-hull" => 10.0f,
        "bob-black-white-belly" => 11.0f,
        "plywood-hull-trim" => 12.0f,
        "ww1-white-rudder" => 13.0f,
        _ => 0.0f,
    };

    private static void EnsureSharedCatalogLoaded()
    {
        if (s_sharedLoaded)
        {
            return;
        }

        s_sharedLoaded = true;
        try
        {
            if (FileAccess.FileExists(MarkingsJsonPath))
            {
                s_catalog.LoadMarkingsJson(FileAccess.GetFileAsString(MarkingsJsonPath));
            }

            if (FileAccess.FileExists(ImmatriculationsJsonPath))
            {
                s_catalog.LoadImmatriculationsJson(FileAccess.GetFileAsString(ImmatriculationsJsonPath));
            }
        }
        catch (Exception ex)
        {
            GD.PushError($"[livery] Failed to load shared livery manifests: {ex.Message}");
        }
    }

    private static void EnsureAircraftLoaded(string aircraftId)
    {
        EnsureSharedCatalogLoaded();
        if (string.IsNullOrEmpty(aircraftId) || !s_probedAircraft.Add(aircraftId))
        {
            return;
        }

        string path = $"res://assets/aircraft/{aircraftId}/livery.json";
        if (!FileAccess.FileExists(path))
        {
            return;
        }

        try
        {
            s_catalog.LoadAircraftLiveryJson(aircraftId, FileAccess.GetFileAsString(path));
        }
        catch (Exception ex)
        {
            GD.PushError($"[livery] Failed to load {path}: {ex.Message}");
        }
    }

    private static Texture2D? LoadCachedTexture(string resPath)
    {
        if (s_textureCache.TryGetValue(resPath, out Texture2D? cached))
        {
            return cached;
        }

        Texture2D? loaded = null;
        if (ResourceLoader.Exists(resPath))
        {
            loaded = ResourceLoader.Load<Texture2D>(resPath);
        }

        if (loaded is null && FileAccess.FileExists(resPath))
        {
            // Fallback for freshly added PNGs before Godot reimport creates a .ctex.
            string globalPath = ProjectSettings.GlobalizePath(resPath);
            Image img = new();
            if (img.Load(globalPath) == Error.Ok)
            {
                img.GenerateMipmaps();
                loaded = ImageTexture.CreateFromImage(img);
            }
        }

        s_textureCache[resPath] = loaded;
        return loaded;
    }

    private static ImageTexture? GetOrCreateImmatTexture(ResolvedAircraftLivery resolved)
    {
        string key = resolved.ImmatriculationCacheKey;
        if (s_immatTexCache.TryGetValue(key, out ImageTexture? cached))
        {
            return cached;
        }

        ImageTexture? tex = null;
        if (AircraftLiveryGlyphRasterizer.TryRasterize(resolved, out byte[] rgba))
        {
            Image img = Image.CreateFromData(
                AircraftLiveryGlyphRasterizer.StripWidth,
                AircraftLiveryGlyphRasterizer.StripHeight,
                useMipmaps: false,
                Image.Format.Rgba8,
                rgba);
            img.GenerateMipmaps();
            tex = ImageTexture.CreateFromImage(img);
        }

        s_immatTexCache[key] = tex;
        return tex;
    }
}
