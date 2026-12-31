using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Independently selectable 3-layer aircraft exterior livery (ADR-0073 / Spec 0178):
/// basic unmarked camouflage, national markings/insignia, and tactical immatriculation.
/// </summary>
public readonly record struct AircraftLiverySelection(
    string CamouflageId,
    string MarkingsId,
    string ImmatriculationId,
    string CustomCode = "",
    string CustomColor = "white")
{
    public const int MaxCustomCodeLength = 6;
    public const string CustomImmatriculationId = "custom";
    public const string NoneId = "none";

    public static readonly AircraftLiverySelection Empty = new("", "", "", "", "white");

    public static readonly string[] CustomColorIds =
    [
        "white",
        "yellow",
        "black",
        "red",
        "green",
        "blue",
    ];

    public bool IsEmpty =>
        string.IsNullOrWhiteSpace(CamouflageId)
        && string.IsNullOrWhiteSpace(MarkingsId)
        && string.IsNullOrWhiteSpace(ImmatriculationId)
        && string.IsNullOrWhiteSpace(CustomCode);

    public AircraftLiverySelection Normalized() => new(
        SanitizeId(CamouflageId),
        SanitizeId(MarkingsId),
        SanitizeId(ImmatriculationId),
        SanitizeCustomCode(CustomCode),
        SanitizeCustomColor(CustomColor));

    public string ToConfigString()
    {
        AircraftLiverySelection n = Normalized();
        return $"{n.CamouflageId}|{n.MarkingsId}|{n.ImmatriculationId}|{n.CustomCode}|{n.CustomColor}";
    }

    public static bool TryParseConfigString(string? raw, out AircraftLiverySelection selection)
    {
        selection = Empty;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string[] parts = raw.Split('|');
        if (parts.Length < 3 || parts.Length > 5)
        {
            return false;
        }

        string camo = SanitizeId(parts[0]);
        string markings = SanitizeId(parts[1]);
        string immat = SanitizeId(parts[2]);
        string code = parts.Length >= 4 ? SanitizeCustomCode(parts[3]) : "";
        string color = parts.Length >= 5 ? SanitizeCustomColor(parts[4]) : "white";
        selection = new AircraftLiverySelection(camo, markings, immat, code, color);
        return !selection.IsEmpty;
    }

    public static string SanitizeId(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return "";
        }

        string trimmed = raw.Trim().ToLowerInvariant();
        var sb = new StringBuilder(System.Math.Min(trimmed.Length, 48));
        for (int i = 0; i < trimmed.Length && sb.Length < 48; i++)
        {
            char c = trimmed[i];
            if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c is '-' or '_')
            {
                sb.Append(c);
            }
        }

        return sb.ToString();
    }

    public static string SanitizeCustomCode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return "";
        }

        string upper = raw.Trim().ToUpperInvariant();
        var sb = new StringBuilder(MaxCustomCodeLength);
        for (int i = 0; i < upper.Length && sb.Length < MaxCustomCodeLength; i++)
        {
            char c = upper[i];
            if ((c >= 'A' && c <= 'Z')
                || (c >= '0' && c <= '9')
                || c is '-' or '.' or '<' or '~' or '+' or ' ')
            {
                sb.Append(c);
            }
        }

        return sb.ToString().Trim();
    }

    public static string SanitizeCustomColor(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return "white";
        }

        string low = raw.Trim().ToLowerInvariant();
        for (int i = 0; i < CustomColorIds.Length; i++)
        {
            if (string.Equals(low, CustomColorIds[i], StringComparison.Ordinal))
            {
                return CustomColorIds[i];
            }
        }

        return "white";
    }

    public static (LiveryColorRgb Fill, LiveryColorRgb Outline) CustomColorPalette(string colorId) =>
        SanitizeCustomColor(colorId) switch
        {
            "yellow" => (LiveryColorRgb.FromHex("#D0A226"), LiveryColorRgb.FromHex("#18191A")),
            "black" => (LiveryColorRgb.FromHex("#1B1C1E"), LiveryColorRgb.FromHex("#D4D2C8")),
            "red" => (LiveryColorRgb.FromHex("#B83228"), LiveryColorRgb.FromHex("#D4D2C8")),
            "green" => (LiveryColorRgb.FromHex("#3B8A40"), LiveryColorRgb.FromHex("#18191A")),
            "blue" => (LiveryColorRgb.FromHex("#245294"), LiveryColorRgb.FromHex("#D4D2C8")),
            _ => (LiveryColorRgb.FromHex("#D4D2C8"), LiveryColorRgb.FromHex("#18191A")),
        };
}

public readonly record struct LiveryColorRgb(float R, float G, float B)
{
    public static readonly LiveryColorRgb White = new(0.83f, 0.82f, 0.78f);
    public static readonly LiveryColorRgb Black = new(0.09f, 0.095f, 0.10f);
    public static readonly LiveryColorRgb Rlm70 = new(0.094f, 0.118f, 0.102f);

    public static LiveryColorRgb FromHex(string? hex, LiveryColorRgb fallback = default)
    {
        if (string.IsNullOrWhiteSpace(hex))
        {
            return fallback;
        }

        string s = hex.Trim();
        if (s.StartsWith('#'))
        {
            s = s[1..];
        }

        if (s.Length != 6
            || !int.TryParse(s[..2], NumberStyles.HexNumber, CultureInfo.InvariantCulture, out int r)
            || !int.TryParse(s.Substring(2, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out int g)
            || !int.TryParse(s.Substring(4, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out int b))
        {
            return fallback;
        }

        return new LiveryColorRgb(r / 255.0f, g / 255.0f, b / 255.0f);
    }

    public byte RByte => (byte)System.Math.Clamp((int)System.Math.Round(R * 255.0f), 0, 255);
    public byte GByte => (byte)System.Math.Clamp((int)System.Math.Round(G * 255.0f), 0, 255);
    public byte BByte => (byte)System.Math.Clamp((int)System.Math.Round(B * 255.0f), 0, 255);
}

public sealed record LiveryCamouflageEntry(
    string Id,
    string DisplayName,
    string Era,
    string TextureFile,
    LiveryColorRgb BaseSpinnerColor,
    bool IsBareMetal = false,
    float RoughnessBias = 0.0f);

public sealed record LiveryMarkingsEntry(
    string Id,
    string DisplayName,
    string Nation,
    string Era,
    string AtlasFile,
    bool HasWingUpper,
    bool HasWingLower,
    bool HasFuselage,
    bool HasFinRudder,
    LiveryColorRgb OverpaintPatchColor,
    float OverpaintStrength);

public sealed record LiveryImmatriculationEntry(
    string Id,
    string DisplayName,
    string Era,
    string LeadingText,
    string TrailingText,
    string FinSerial,
    LiveryColorRgb TextColor,
    LiveryColorRgb OutlineColor,
    int OutlineWidthPx,
    string FuselageBandStyle,
    LiveryColorRgb FuselageBandColor,
    string NoseAccentStyle,
    LiveryColorRgb NoseAccentColor,
    string SpinnerStyle,
    LiveryColorRgb SpinnerColor,
    bool IsCustom = false);

/// <summary>
/// Aircraft-root rest-pose Godot coordinates (+X right, +Y up, -Z forward) for GPU livery projection.
/// </summary>
public readonly record struct AircraftLiveryPlacement(
    float WingAbsX,
    float WingZ,
    float WingUpperSize,
    float WingLowerSize,
    float WingAbsXMin,
    float WingAbsXMax,
    float WingZMin,
    float WingZMax,
    float FuseZ,
    float FuseY,
    float FuseSize,
    float FuseAbsXMax,
    float FinZMin,
    float FinZMax,
    float FinYMin,
    float FinYMax,
    float FinAbsXMax,
    float ImmatZMin,
    float ImmatZMax,
    float ImmatYMin,
    float ImmatYMax,
    float FinSerialZMin,
    float FinSerialZMax,
    float FinSerialYMin,
    float FinSerialYMax,
    float BandZMin,
    float BandZMax,
    float NoseZMin,
    float NoseZMax,
    float NoseLowerYMax,
    float SpinnerZTip,
    float SpinnerZBack,
    float SpinnerCenterY);

public sealed record AircraftLiveryConfig(
    string AircraftId,
    AircraftLiverySelection DefaultSelection,
    IReadOnlyList<LiveryCamouflageEntry> Camouflages,
    AircraftLiveryPlacement Placement);

public sealed record ResolvedAircraftLivery(
    string AircraftId,
    AircraftLiverySelection Selection,
    LiveryCamouflageEntry Camouflage,
    LiveryMarkingsEntry Markings,
    LiveryImmatriculationEntry Immatriculation,
    AircraftLiveryPlacement Placement,
    string LeadingText,
    string TrailingText,
    string FinSerial,
    LiveryColorRgb TextColor,
    LiveryColorRgb OutlineColor,
    int OutlineWidthPx)
{
    public string CacheKey =>
        $"{AircraftId}|{Camouflage.Id}|{Markings.Id}|{Immatriculation.Id}|{LeadingText}|{TrailingText}|{FinSerial}|{TextColor.RByte:X2}{TextColor.GByte:X2}{TextColor.BByte:X2}";

    public string ImmatriculationCacheKey =>
        $"{AircraftId}|{Immatriculation.Id}|{LeadingText}|{TrailingText}|{FinSerial}|{TextColor.RByte:X2}{TextColor.GByte:X2}{TextColor.BByte:X2}|{OutlineWidthPx}";
}

/// <summary>
/// Pure engine-free catalog loading shared national markings, immatriculations, and per-aircraft
/// camouflage/placement definitions. Safe with missing or partial inputs.
/// </summary>
public sealed class AircraftLiveryCatalog
{
    private readonly List<LiveryMarkingsEntry> _markings = new();
    private readonly Dictionary<string, LiveryMarkingsEntry> _markingsById = new(StringComparer.Ordinal);
    private readonly List<LiveryImmatriculationEntry> _immatriculations = new();
    private readonly Dictionary<string, LiveryImmatriculationEntry> _immatriculationsById = new(StringComparer.Ordinal);
    private readonly Dictionary<string, AircraftLiveryConfig> _aircraft = new(StringComparer.Ordinal);

    public IReadOnlyList<LiveryMarkingsEntry> Markings => _markings;
    public IReadOnlyList<LiveryImmatriculationEntry> Immatriculations => _immatriculations;

    public bool HasAircraft(string aircraftId) =>
        !string.IsNullOrEmpty(aircraftId) && _aircraft.ContainsKey(aircraftId);

    public bool TryGetAircraft(string aircraftId, out AircraftLiveryConfig config)
    {
        if (!string.IsNullOrEmpty(aircraftId) && _aircraft.TryGetValue(aircraftId, out AircraftLiveryConfig? found))
        {
            config = found;
            return true;
        }

        config = null!;
        return false;
    }

    public void LoadMarkingsJson(string json)
    {
        _markings.Clear();
        _markingsById.Clear();
        using JsonDocument doc = JsonDocument.Parse(json);
        if (!doc.RootElement.TryGetProperty("markings", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
        {
            return;
        }

        foreach (JsonElement el in arr.EnumerateArray())
        {
            string id = AircraftLiverySelection.SanitizeId(GetString(el, "id"));
            if (id.Length == 0 || _markingsById.ContainsKey(id))
            {
                continue;
            }

            var entry = new LiveryMarkingsEntry(
                Id: id,
                DisplayName: GetString(el, "displayName", id),
                Nation: GetString(el, "nation", ""),
                Era: GetString(el, "era", ""),
                AtlasFile: GetString(el, "atlas", ""),
                HasWingUpper: GetBool(el, "wingUpper", true),
                HasWingLower: GetBool(el, "wingLower", true),
                HasFuselage: GetBool(el, "fuselage", true),
                HasFinRudder: GetBool(el, "finRudder", false),
                OverpaintPatchColor: LiveryColorRgb.FromHex(GetString(el, "overpaintHex", ""), LiveryColorRgb.Rlm70),
                OverpaintStrength: GetFloat(el, "overpaintStrength", 0.0f));
            _markings.Add(entry);
            _markingsById[id] = entry;
        }
    }

    public void LoadImmatriculationsJson(string json)
    {
        _immatriculations.Clear();
        _immatriculationsById.Clear();
        using JsonDocument doc = JsonDocument.Parse(json);
        if (!doc.RootElement.TryGetProperty("immatriculations", out JsonElement arr)
            || arr.ValueKind != JsonValueKind.Array)
        {
            return;
        }

        foreach (JsonElement el in arr.EnumerateArray())
        {
            string id = AircraftLiverySelection.SanitizeId(GetString(el, "id"));
            if (id.Length == 0 || _immatriculationsById.ContainsKey(id))
            {
                continue;
            }

            var entry = new LiveryImmatriculationEntry(
                Id: id,
                DisplayName: GetString(el, "displayName", id),
                Era: GetString(el, "era", ""),
                LeadingText: AircraftLiverySelection.SanitizeCustomCode(GetString(el, "leadingText", "")),
                TrailingText: AircraftLiverySelection.SanitizeCustomCode(GetString(el, "trailingText", "")),
                FinSerial: AircraftLiverySelection.SanitizeCustomCode(GetString(el, "finSerial", "")),
                TextColor: LiveryColorRgb.FromHex(GetString(el, "textColorHex", "#D4D2C8"), LiveryColorRgb.White),
                OutlineColor: LiveryColorRgb.FromHex(GetString(el, "outlineColorHex", "#18191A"), LiveryColorRgb.Black),
                OutlineWidthPx: System.Math.Clamp(GetInt(el, "outlineWidthPx", 2), 0, 8),
                FuselageBandStyle: GetString(el, "fuselageBandStyle", "none").Trim().ToLowerInvariant(),
                FuselageBandColor: LiveryColorRgb.FromHex(GetString(el, "fuselageBandHex", ""), LiveryColorRgb.White),
                NoseAccentStyle: GetString(el, "noseAccentStyle", "none").Trim().ToLowerInvariant(),
                NoseAccentColor: LiveryColorRgb.FromHex(GetString(el, "noseAccentHex", ""), LiveryColorRgb.White),
                SpinnerStyle: GetString(el, "spinnerStyle", "default").Trim().ToLowerInvariant(),
                SpinnerColor: LiveryColorRgb.FromHex(GetString(el, "spinnerHex", ""), LiveryColorRgb.Rlm70),
                IsCustom: GetBool(el, "isCustom", id == AircraftLiverySelection.CustomImmatriculationId));
            _immatriculations.Add(entry);
            _immatriculationsById[id] = entry;
        }
    }

    public AircraftLiveryConfig LoadAircraftLiveryJson(string aircraftId, string json)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        string id = AircraftLiverySelection.SanitizeId(GetString(root, "aircraftId", aircraftId));

        var camos = new List<LiveryCamouflageEntry>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        if (root.TryGetProperty("camouflages", out JsonElement arr) && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement el in arr.EnumerateArray())
            {
                string cid = AircraftLiverySelection.SanitizeId(GetString(el, "id"));
                if (cid.Length == 0 || !seen.Add(cid))
                {
                    continue;
                }

                camos.Add(new LiveryCamouflageEntry(
                    Id: cid,
                    DisplayName: GetString(el, "displayName", cid),
                    Era: GetString(el, "era", ""),
                    TextureFile: GetString(el, "texture", $"{cid}.png"),
                    BaseSpinnerColor: LiveryColorRgb.FromHex(GetString(el, "baseSpinnerHex", "#181E1A"), LiveryColorRgb.Rlm70),
                    IsBareMetal: GetBool(el, "isBareMetal", false),
                    RoughnessBias: System.Math.Clamp(GetFloat(el, "roughnessBias", 0.0f), -0.30f, 0.30f)));
            }
        }

        string defCamo = AircraftLiverySelection.SanitizeId(GetString(root, "defaultCamouflage", camos.Count > 0 ? camos[0].Id : ""));
        string defMarkings = AircraftLiverySelection.SanitizeId(GetString(root, "defaultMarkings", "luftwaffe-1944"));
        string defImmat = AircraftLiverySelection.SanitizeId(GetString(root, "defaultImmatriculation", "none"));

        JsonElement p = root.TryGetProperty("placement", out JsonElement pEl) ? pEl : root;
        var placement = new AircraftLiveryPlacement(
            WingAbsX: GetFloat(p, "wingAbsX", 3.25f),
            WingZ: GetFloat(p, "wingZ", -0.76f),
            WingUpperSize: GetFloat(p, "wingUpperSize", 0.88f),
            WingLowerSize: GetFloat(p, "wingLowerSize", 0.90f),
            WingAbsXMin: GetFloat(p, "wingAbsXMin", 1.85f),
            WingAbsXMax: GetFloat(p, "wingAbsXMax", 4.75f),
            WingZMin: GetFloat(p, "wingZMin", -1.55f),
            WingZMax: GetFloat(p, "wingZMax", 0.20f),
            FuseZ: GetFloat(p, "fuseZ", 2.35f),
            FuseY: GetFloat(p, "fuseY", 0.09f),
            FuseSize: GetFloat(p, "fuseSize", 0.72f),
            FuseAbsXMax: GetFloat(p, "fuseAbsXMax", 0.48f),
            FinZMin: GetFloat(p, "finZMin", 4.70f),
            FinZMax: GetFloat(p, "finZMax", 5.38f),
            FinYMin: GetFloat(p, "finYMin", 0.26f),
            FinYMax: GetFloat(p, "finYMax", 1.54f),
            FinAbsXMax: GetFloat(p, "finAbsXMax", 0.16f),
            ImmatZMin: GetFloat(p, "immatZMin", 0.75f),
            ImmatZMax: GetFloat(p, "immatZMax", 4.15f),
            ImmatYMin: GetFloat(p, "immatYMin", -0.34f),
            ImmatYMax: GetFloat(p, "immatYMax", 0.56f),
            FinSerialZMin: GetFloat(p, "finSerialZMin", 4.16f),
            FinSerialZMax: GetFloat(p, "finSerialZMax", 4.66f),
            FinSerialYMin: GetFloat(p, "finSerialYMin", 0.98f),
            FinSerialYMax: GetFloat(p, "finSerialYMax", 1.22f),
            BandZMin: GetFloat(p, "bandZMin", 3.30f),
            BandZMax: GetFloat(p, "bandZMax", 3.74f),
            NoseZMin: GetFloat(p, "noseZMin", -3.04f),
            NoseZMax: GetFloat(p, "noseZMax", -1.45f),
            NoseLowerYMax: GetFloat(p, "noseLowerYMax", 0.04f),
            SpinnerZTip: GetFloat(p, "spinnerZTip", -3.596f),
            SpinnerZBack: GetFloat(p, "spinnerZBack", -3.026f),
            SpinnerCenterY: GetFloat(p, "spinnerCenterY", 0.06f));

        var config = new AircraftLiveryConfig(
            AircraftId: id,
            DefaultSelection: new AircraftLiverySelection(defCamo, defMarkings, defImmat),
            Camouflages: camos,
            Placement: placement);
        _aircraft[id] = config;
        return config;
    }

    public bool TryResolve(
        string aircraftId,
        AircraftLiverySelection requested,
        out ResolvedAircraftLivery resolved)
    {
        resolved = null!;
        if (!TryGetAircraft(aircraftId, out AircraftLiveryConfig cfg) || cfg.Camouflages.Count == 0)
        {
            return false;
        }

        AircraftLiverySelection req = requested.Normalized();

        string camoId = req.CamouflageId.Length > 0 ? req.CamouflageId : cfg.DefaultSelection.CamouflageId;
        LiveryCamouflageEntry camo = FindCamo(cfg.Camouflages, camoId)
            ?? FindCamo(cfg.Camouflages, cfg.DefaultSelection.CamouflageId)
            ?? cfg.Camouflages[0];

        string markId = req.MarkingsId.Length > 0 ? req.MarkingsId : cfg.DefaultSelection.MarkingsId;
        LiveryMarkingsEntry? markings = null;
        if (!_markingsById.TryGetValue(markId, out markings))
        {
            _markingsById.TryGetValue(cfg.DefaultSelection.MarkingsId, out markings);
        }

        markings ??= _markings.Count > 0
            ? _markings[0]
            : new LiveryMarkingsEntry("none", "None", "", "", "", false, false, false, false, LiveryColorRgb.Rlm70, 0.0f);

        string immatId = req.ImmatriculationId.Length > 0 ? req.ImmatriculationId : cfg.DefaultSelection.ImmatriculationId;
        LiveryImmatriculationEntry? immat = null;
        if (!_immatriculationsById.TryGetValue(immatId, out immat))
        {
            _immatriculationsById.TryGetValue(cfg.DefaultSelection.ImmatriculationId, out immat);
        }

        immat ??= _immatriculations.Count > 0
            ? _immatriculations[0]
            : new LiveryImmatriculationEntry(
                "none", "None", "", "", "", "",
                LiveryColorRgb.White, LiveryColorRgb.Black, 0,
                "none", LiveryColorRgb.White, "none", LiveryColorRgb.White, "default", LiveryColorRgb.Rlm70);

        string leading = immat.LeadingText;
        string trailing = immat.TrailingText;
        string finSerial = immat.FinSerial;
        LiveryColorRgb textColor = immat.TextColor;
        LiveryColorRgb outlineColor = immat.OutlineColor;
        int outlinePx = immat.OutlineWidthPx;

        if (immat.IsCustom)
        {
            SplitCustomCode(req.CustomCode, out leading, out trailing);
            finSerial = "";
            (textColor, outlineColor) = AircraftLiverySelection.CustomColorPalette(req.CustomColor);
            outlinePx = 3;
        }

        var normalizedSel = new AircraftLiverySelection(
            camo.Id,
            markings.Id,
            immat.Id,
            immat.IsCustom ? req.CustomCode : "",
            immat.IsCustom ? req.CustomColor : "white");

        resolved = new ResolvedAircraftLivery(
            AircraftId: cfg.AircraftId,
            Selection: normalizedSel,
            Camouflage: camo,
            Markings: markings,
            Immatriculation: immat,
            Placement: cfg.Placement,
            LeadingText: leading,
            TrailingText: trailing,
            FinSerial: finSerial,
            TextColor: textColor,
            OutlineColor: outlineColor,
            OutlineWidthPx: outlinePx);
        return true;
    }

    public static void SplitCustomCode(string rawCode, out string leading, out string trailing)
    {
        string clean = AircraftLiverySelection.SanitizeCustomCode(rawCode);
        if (clean.Length == 0)
        {
            leading = "";
            trailing = "";
            return;
        }

        int sep = clean.IndexOf('-');
        if (sep > 0 && sep < clean.Length - 1)
        {
            leading = clean[..sep].Trim();
            trailing = clean[(sep + 1)..].Trim();
            return;
        }

        int space = clean.IndexOf(' ');
        if (space > 0 && space < clean.Length - 1)
        {
            leading = clean[..space].Trim();
            trailing = clean[(space + 1)..].Trim();
            return;
        }

        leading = clean;
        trailing = "";
    }

    private static LiveryCamouflageEntry? FindCamo(IReadOnlyList<LiveryCamouflageEntry> list, string id)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i].Id, id, StringComparison.Ordinal))
            {
                return list[i];
            }
        }

        return null;
    }

    private static string GetString(JsonElement el, string prop, string fallback = "") =>
        el.TryGetProperty(prop, out JsonElement v) && v.ValueKind == JsonValueKind.String
            ? v.GetString() ?? fallback
            : fallback;

    private static bool GetBool(JsonElement el, string prop, bool fallback) =>
        el.TryGetProperty(prop, out JsonElement v) && (v.ValueKind == JsonValueKind.True || v.ValueKind == JsonValueKind.False)
            ? v.GetBoolean()
            : fallback;

    private static float GetFloat(JsonElement el, string prop, float fallback) =>
        el.TryGetProperty(prop, out JsonElement v) && v.ValueKind == JsonValueKind.Number
            ? (float)v.GetDouble()
            : fallback;

    private static int GetInt(JsonElement el, string prop, int fallback) =>
        el.TryGetProperty(prop, out JsonElement v) && v.ValueKind == JsonValueKind.Number
            ? v.GetInt32()
            : fallback;
}
