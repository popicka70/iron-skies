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

public readonly record struct LiveryColorRgb(double R, double G, double B)
{
    public static readonly LiveryColorRgb White = new(0.83, 0.82, 0.78);
    public static readonly LiveryColorRgb Black = new(0.09, 0.095, 0.10);
    public static readonly LiveryColorRgb Rlm70 = new(0.094, 0.118, 0.102);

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

        return new LiveryColorRgb(r / 255.0, g / 255.0, b / 255.0);
    }

    public byte RByte => (byte)System.Math.Clamp((int)System.Math.Round(R * 255.0), 0, 255);
    public byte GByte => (byte)System.Math.Clamp((int)System.Math.Round(G * 255.0), 0, 255);
    public byte BByte => (byte)System.Math.Clamp((int)System.Math.Round(B * 255.0), 0, 255);
}

public sealed record LiveryCamouflageEntry(
    string Id,
    string DisplayName,
    string Era,
    string TextureFile,
    LiveryColorRgb BaseSpinnerColor,
    bool IsBareMetal = false,
    double RoughnessBias = 0.0,
    string Pattern = "texture",
    LiveryColorRgb ColorA = default,
    LiveryColorRgb ColorB = default,
    LiveryColorRgb LowerColor = default,
    LiveryColorRgb AccentColor = default,
    double DemarcationHeight = 0.0,
    double PatternSoftness = 0.08,
    double MottleStrength = 0.0,
    string ExtraTrim = "none",
    bool UseOriginalTexture = false,
    bool HistoricalForAircraft = true,
    IReadOnlyList<string>? AllowedMarkings = null);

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
    double OverpaintStrength);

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
    bool IsCustom = false,
    IReadOnlyList<string>? CompatibleMarkings = null,
    IReadOnlyList<string>? CompatibleRoles = null,
    IReadOnlyList<string>? CompatibleAircraft = null);

/// <summary>
/// Aircraft-root rest-pose Godot coordinates (+X right, +Y up, -Z forward) for GPU livery projection.
/// </summary>
public readonly record struct AircraftLiveryPlacement(
    double WingAbsX,
    double WingZ,
    double WingUpperSize,
    double WingLowerSize,
    double WingAbsXMin,
    double WingAbsXMax,
    double WingZMin,
    double WingZMax,
    double FuseZ,
    double FuseY,
    double FuseSize,
    double FuseAbsXMax,
    double FinZMin,
    double FinZMax,
    double FinYMin,
    double FinYMax,
    double FinAbsXMax,
    double ImmatZMin,
    double ImmatZMax,
    double ImmatYMin,
    double ImmatYMax,
    double FinSerialZMin,
    double FinSerialZMax,
    double FinSerialYMin,
    double FinSerialYMax,
    double BandZMin,
    double BandZMax,
    double NoseZMin,
    double NoseZMax,
    double NoseLowerYMax,
    double SpinnerZTip,
    double SpinnerZBack,
    double SpinnerCenterY,
    double FinAbsXCenter = 0.0,
    double FuseAbsXCenter = 0.0,
    bool AllowFuselageMarkings = true,
    bool AllowFinMarkings = true,
    double AirframeHalfSpan = 5.0,
    double AirframeNoseZ = -3.6,
    double AirframeTailZ = 5.4,
    double AirframeWingY = -0.35,
    bool IsMultiWing = false);

public sealed record AircraftLiveryConfig(
    string AircraftId,
    AircraftLiverySelection DefaultSelection,
    IReadOnlyList<LiveryCamouflageEntry> Camouflages,
    AircraftLiveryPlacement Placement,
    string AircraftRole = "fighter",
    IReadOnlyList<string>? AllowedMarkings = null);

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
                OverpaintStrength: GetDouble(el, "overpaintStrength", 0.0));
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
                IsCustom: GetBool(el, "isCustom", id == AircraftLiverySelection.CustomImmatriculationId),
                CompatibleMarkings: GetIdList(el, "compatibleMarkings"),
                CompatibleRoles: GetIdList(el, "compatibleRoles"),
                CompatibleAircraft: GetIdList(el, "compatibleAircraft"));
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

                bool useOriginal = GetBool(el, "useOriginalTexture", false);
                string pattern = GetString(el, "pattern", useOriginal ? "original" : "texture").Trim().ToLowerInvariant();
                string defaultTex = (useOriginal || !string.Equals(pattern, "texture", StringComparison.Ordinal))
                    ? ""
                    : $"{cid}.png";
                camos.Add(new LiveryCamouflageEntry(
                    Id: cid,
                    DisplayName: GetString(el, "displayName", cid),
                    Era: GetString(el, "era", ""),
                    TextureFile: GetString(el, "texture", defaultTex),
                    BaseSpinnerColor: LiveryColorRgb.FromHex(GetString(el, "baseSpinnerHex", "#181E1A"), LiveryColorRgb.Rlm70),
                    IsBareMetal: GetBool(el, "isBareMetal", false),
                    RoughnessBias: System.Math.Clamp(GetDouble(el, "roughnessBias", 0.0), -0.30, 0.30),
                    Pattern: pattern,
                    ColorA: LiveryColorRgb.FromHex(GetString(el, "colorAHex", "#424D3C"), new LiveryColorRgb(0.26, 0.30, 0.24)),
                    ColorB: LiveryColorRgb.FromHex(GetString(el, "colorBHex", "#5A625B"), new LiveryColorRgb(0.35, 0.38, 0.36)),
                    LowerColor: LiveryColorRgb.FromHex(GetString(el, "lowerHex", "#8B999E"), new LiveryColorRgb(0.55, 0.60, 0.62)),
                    AccentColor: LiveryColorRgb.FromHex(GetString(el, "accentHex", "#C4BA5A"), new LiveryColorRgb(0.77, 0.73, 0.35)),
                    DemarcationHeight: System.Math.Clamp(GetDouble(el, "demarcationHeight", 0.0), -0.60, 0.85),
                    PatternSoftness: System.Math.Clamp(GetDouble(el, "patternSoftness", 0.08), 0.015, 0.35),
                    MottleStrength: System.Math.Clamp(GetDouble(el, "mottleStrength", 0.0), 0.0, 1.5),
                    ExtraTrim: GetString(el, "extraTrim", "none").Trim().ToLowerInvariant(),
                    UseOriginalTexture: useOriginal,
                    HistoricalForAircraft: GetBool(el, "historicalForAircraft", true),
                    AllowedMarkings: GetIdList(el, "allowedMarkings")));
            }
        }

        string defCamo = AircraftLiverySelection.SanitizeId(GetString(root, "defaultCamouflage", camos.Count > 0 ? camos[0].Id : ""));
        string defMarkings = AircraftLiverySelection.SanitizeId(GetString(root, "defaultMarkings", "luftwaffe-1944"));
        string defImmat = AircraftLiverySelection.SanitizeId(GetString(root, "defaultImmatriculation", "none"));
        string aircraftRole = AircraftLiverySelection.SanitizeId(GetString(root, "aircraftRole", "fighter"));
        if (aircraftRole.Length == 0)
        {
            aircraftRole = "fighter";
        }

        IReadOnlyList<string> allowedMarkings = GetIdList(root, "allowedMarkings");

        JsonElement p = root.TryGetProperty("placement", out JsonElement pEl) ? pEl : root;
        var placement = new AircraftLiveryPlacement(
            WingAbsX: GetDouble(p, "wingAbsX", 3.25),
            WingZ: GetDouble(p, "wingZ", -0.76),
            WingUpperSize: GetDouble(p, "wingUpperSize", 0.88),
            WingLowerSize: GetDouble(p, "wingLowerSize", 0.90),
            WingAbsXMin: GetDouble(p, "wingAbsXMin", 1.85),
            WingAbsXMax: GetDouble(p, "wingAbsXMax", 4.75),
            WingZMin: GetDouble(p, "wingZMin", -1.55),
            WingZMax: GetDouble(p, "wingZMax", 0.20),
            FuseZ: GetDouble(p, "fuseZ", 2.35),
            FuseY: GetDouble(p, "fuseY", 0.09),
            FuseSize: GetDouble(p, "fuseSize", 0.72),
            FuseAbsXMax: GetDouble(p, "fuseAbsXMax", 0.48),
            FinZMin: GetDouble(p, "finZMin", 4.70),
            FinZMax: GetDouble(p, "finZMax", 5.38),
            FinYMin: GetDouble(p, "finYMin", 0.26),
            FinYMax: GetDouble(p, "finYMax", 1.54),
            FinAbsXMax: GetDouble(p, "finAbsXMax", 0.16),
            ImmatZMin: GetDouble(p, "immatZMin", 0.75),
            ImmatZMax: GetDouble(p, "immatZMax", 4.15),
            ImmatYMin: GetDouble(p, "immatYMin", -0.34),
            ImmatYMax: GetDouble(p, "immatYMax", 0.56),
            FinSerialZMin: GetDouble(p, "finSerialZMin", 4.16),
            FinSerialZMax: GetDouble(p, "finSerialZMax", 4.66),
            FinSerialYMin: GetDouble(p, "finSerialYMin", 0.98),
            FinSerialYMax: GetDouble(p, "finSerialYMax", 1.22),
            BandZMin: GetDouble(p, "bandZMin", 3.30),
            BandZMax: GetDouble(p, "bandZMax", 3.74),
            NoseZMin: GetDouble(p, "noseZMin", -3.04),
            NoseZMax: GetDouble(p, "noseZMax", -1.45),
            NoseLowerYMax: GetDouble(p, "noseLowerYMax", 0.04),
            SpinnerZTip: GetDouble(p, "spinnerZTip", -3.596),
            SpinnerZBack: GetDouble(p, "spinnerZBack", -3.026),
            SpinnerCenterY: GetDouble(p, "spinnerCenterY", 0.06),
            FinAbsXCenter: GetDouble(p, "finAbsXCenter", 0.0),
            FuseAbsXCenter: GetDouble(p, "fuseAbsXCenter", 0.0),
            AllowFuselageMarkings: GetBool(p, "allowFuselageMarkings", true),
            AllowFinMarkings: GetBool(p, "allowFinMarkings", true),
            AirframeHalfSpan: GetDouble(p, "airframeHalfSpan", 5.0),
            AirframeNoseZ: GetDouble(p, "airframeNoseZ", -3.6),
            AirframeTailZ: GetDouble(p, "airframeTailZ", 5.4),
            AirframeWingY: GetDouble(p, "airframeWingY", -0.35),
            IsMultiWing: GetBool(p, "isMultiWing", false));

        var config = new AircraftLiveryConfig(
            AircraftId: id,
            DefaultSelection: new AircraftLiverySelection(defCamo, defMarkings, defImmat),
            Camouflages: camos,
            Placement: placement,
            AircraftRole: aircraftRole,
            AllowedMarkings: allowedMarkings);
        _aircraft[id] = config;
        return config;
    }

    /// <summary>
    /// Returns national markings available for <paramref name="aircraftId"/>. When
    /// <paramref name="historicalOnly"/> is true (default), filters to historically meaningful
    /// operators declared by the aircraft manifest (preserving manifest priority order).
    /// </summary>
    public IReadOnlyList<LiveryMarkingsEntry> GetAllowedMarkings(string aircraftId, bool historicalOnly)
    {
        if (!historicalOnly
            || !TryGetAircraft(aircraftId, out AircraftLiveryConfig cfg)
            || cfg.AllowedMarkings is null
            || cfg.AllowedMarkings.Count == 0)
        {
            return _markings;
        }

        var filtered = new List<LiveryMarkingsEntry>(cfg.AllowedMarkings.Count);
        for (int i = 0; i < cfg.AllowedMarkings.Count; i++)
        {
            if (_markingsById.TryGetValue(cfg.AllowedMarkings[i], out LiveryMarkingsEntry? entry))
            {
                filtered.Add(entry);
            }
        }

        return filtered.Count > 0 ? filtered : _markings;
    }

    /// <summary>
    /// Returns camouflages available for <paramref name="aircraftId"/> under <paramref name="markingsId"/>.
    /// When <paramref name="historicalOnly"/> is true, hides variant-excluded schemes and schemes restricted
    /// to incompatible national markings. Selecting <c>"none"</c> (unmarked) exposes all historically valid
    /// schemes for the aircraft to avoid dead-ends.
    /// </summary>
    public IReadOnlyList<LiveryCamouflageEntry> GetAllowedCamouflages(
        string aircraftId,
        string? markingsId,
        bool historicalOnly)
    {
        if (!TryGetAircraft(aircraftId, out AircraftLiveryConfig cfg))
        {
            return Array.Empty<LiveryCamouflageEntry>();
        }

        if (!historicalOnly)
        {
            return cfg.Camouflages;
        }

        string markId = AircraftLiverySelection.SanitizeId(markingsId);
        if (markId.Length == 0)
        {
            markId = cfg.DefaultSelection.MarkingsId;
        }

        bool isUnmarked = string.Equals(markId, AircraftLiverySelection.NoneId, StringComparison.Ordinal);
        var filtered = new List<LiveryCamouflageEntry>(cfg.Camouflages.Count);
        for (int i = 0; i < cfg.Camouflages.Count; i++)
        {
            LiveryCamouflageEntry camo = cfg.Camouflages[i];
            if (!camo.HistoricalForAircraft)
            {
                continue;
            }

            if (isUnmarked
                || camo.AllowedMarkings is null
                || camo.AllowedMarkings.Count == 0
                || ContainsId(camo.AllowedMarkings, markId))
            {
                filtered.Add(camo);
            }
        }

        return filtered.Count > 0 ? filtered : cfg.Camouflages;
    }

    /// <summary>
    /// Returns immatriculation presets available for <paramref name="aircraftId"/> under
    /// <paramref name="markingsId"/>. When <paramref name="historicalOnly"/> is true, filters
    /// curated presets by compatible markings, aircraft role, and optional aircraft list,
    /// while always keeping <c>"none"</c> (and <c>"custom"</c> whenever fuselage or fin markings
    /// are supported on the airframe).
    /// </summary>
    public IReadOnlyList<LiveryImmatriculationEntry> GetAllowedImmatriculations(
        string aircraftId,
        string? markingsId,
        bool historicalOnly)
    {
        if (!historicalOnly || !TryGetAircraft(aircraftId, out AircraftLiveryConfig cfg))
        {
            return _immatriculations;
        }

        string markId = AircraftLiverySelection.SanitizeId(markingsId);
        if (markId.Length == 0)
        {
            markId = cfg.DefaultSelection.MarkingsId;
        }

        bool isUnmarked = string.Equals(markId, AircraftLiverySelection.NoneId, StringComparison.Ordinal);
        bool canCarryText = cfg.Placement.AllowFuselageMarkings || cfg.Placement.AllowFinMarkings;
        string role = string.IsNullOrEmpty(cfg.AircraftRole) ? "fighter" : cfg.AircraftRole;

        var filtered = new List<LiveryImmatriculationEntry>(_immatriculations.Count);
        for (int i = 0; i < _immatriculations.Count; i++)
        {
            LiveryImmatriculationEntry im = _immatriculations[i];
            if (string.Equals(im.Id, AircraftLiverySelection.NoneId, StringComparison.Ordinal))
            {
                filtered.Add(im);
                continue;
            }

            if (!canCarryText)
            {
                continue;
            }

            if (im.IsCustom)
            {
                filtered.Add(im);
                continue;
            }

            if (isUnmarked)
            {
                continue;
            }

            if (im.CompatibleMarkings is not null
                && im.CompatibleMarkings.Count > 0
                && !ContainsId(im.CompatibleMarkings, markId))
            {
                continue;
            }

            if (im.CompatibleRoles is not null
                && im.CompatibleRoles.Count > 0
                && !ContainsId(im.CompatibleRoles, role))
            {
                continue;
            }

            if (im.CompatibleAircraft is not null
                && im.CompatibleAircraft.Count > 0
                && !ContainsId(im.CompatibleAircraft, cfg.AircraftId))
            {
                continue;
            }

            filtered.Add(im);
        }

        return filtered.Count > 0 ? filtered : _immatriculations;
    }

    /// <summary>
    /// Checks whether <paramref name="selection"/> satisfies all historical combination filters
    /// for <paramref name="aircraftId"/>.
    /// </summary>
    public bool IsSelectionHistoricallyValid(string aircraftId, AircraftLiverySelection selection)
    {
        if (!TryGetAircraft(aircraftId, out _))
        {
            return false;
        }

        AircraftLiverySelection req = selection.Normalized();
        IReadOnlyList<LiveryMarkingsEntry> marks = GetAllowedMarkings(aircraftId, historicalOnly: true);
        if (!ContainsMarkings(marks, req.MarkingsId))
        {
            return false;
        }

        IReadOnlyList<LiveryCamouflageEntry> camos = GetAllowedCamouflages(aircraftId, req.MarkingsId, historicalOnly: true);
        if (FindCamo(camos, req.CamouflageId) is null)
        {
            return false;
        }

        IReadOnlyList<LiveryImmatriculationEntry> immats = GetAllowedImmatriculations(aircraftId, req.MarkingsId, historicalOnly: true);
        return ContainsImmat(immats, req.ImmatriculationId);
    }

    /// <summary>
    /// Coerces <paramref name="requested"/> so every layer is valid for <paramref name="aircraftId"/>.
    /// When <paramref name="historicalOnly"/> is true, invalid markings, camouflages, and
    /// immatriculations are cleanly promoted to historically compatible choices (preferring
    /// aircraft defaults or the first curated preset for a newly selected air force, while
    /// preserving explicit <c>"none"</c> or <c>"custom"</c> choices).
    /// </summary>
    public AircraftLiverySelection CoerceSelection(
        string aircraftId,
        AircraftLiverySelection requested,
        bool historicalOnly)
    {
        AircraftLiverySelection req = requested.Normalized();
        if (!TryGetAircraft(aircraftId, out AircraftLiveryConfig cfg) || cfg.Camouflages.Count == 0)
        {
            return req;
        }

        if (!historicalOnly)
        {
            return TryResolve(aircraftId, req, out ResolvedAircraftLivery raw) ? raw.Selection : req;
        }

        // 1. Markings filtered by aircraft.
        IReadOnlyList<LiveryMarkingsEntry> allowedMarks = GetAllowedMarkings(aircraftId, historicalOnly: true);
        string markId = req.MarkingsId.Length > 0 ? req.MarkingsId : cfg.DefaultSelection.MarkingsId;
        if (!ContainsMarkings(allowedMarks, markId))
        {
            markId = ContainsMarkings(allowedMarks, cfg.DefaultSelection.MarkingsId)
                ? cfg.DefaultSelection.MarkingsId
                : (allowedMarks.Count > 0 ? allowedMarks[0].Id : AircraftLiverySelection.NoneId);
        }

        // 2. Camouflage filtered by (aircraft, markings).
        IReadOnlyList<LiveryCamouflageEntry> allowedCamos = GetAllowedCamouflages(aircraftId, markId, historicalOnly: true);
        string camoId = req.CamouflageId.Length > 0 ? req.CamouflageId : cfg.DefaultSelection.CamouflageId;
        if (FindCamo(allowedCamos, camoId) is null)
        {
            camoId = FindCamo(allowedCamos, cfg.DefaultSelection.CamouflageId) is not null
                ? cfg.DefaultSelection.CamouflageId
                : (allowedCamos.Count > 0 ? allowedCamos[0].Id : cfg.Camouflages[0].Id);
        }

        // 3. Immatriculation filtered by (aircraft, markings).
        IReadOnlyList<LiveryImmatriculationEntry> allowedImmats = GetAllowedImmatriculations(aircraftId, markId, historicalOnly: true);
        string immatId = req.ImmatriculationId.Length > 0 ? req.ImmatriculationId : cfg.DefaultSelection.ImmatriculationId;
        if (!ContainsImmat(allowedImmats, immatId))
        {
            if (string.Equals(markId, cfg.DefaultSelection.MarkingsId, StringComparison.Ordinal)
                && ContainsImmat(allowedImmats, cfg.DefaultSelection.ImmatriculationId))
            {
                immatId = cfg.DefaultSelection.ImmatriculationId;
            }
            else
            {
                // Promote to the first curated historical preset for the chosen markings when available;
                // otherwise fall back cleanly to "none".
                string? firstCurated = null;
                string? noneEntry = null;
                for (int i = 0; i < allowedImmats.Count; i++)
                {
                    LiveryImmatriculationEntry entry = allowedImmats[i];
                    if (string.Equals(entry.Id, AircraftLiverySelection.NoneId, StringComparison.Ordinal))
                    {
                        noneEntry = entry.Id;
                    }
                    else if (!entry.IsCustom && firstCurated is null)
                    {
                        firstCurated = entry.Id;
                    }
                }

                immatId = firstCurated ?? noneEntry ?? (allowedImmats.Count > 0 ? allowedImmats[0].Id : AircraftLiverySelection.NoneId);
            }
        }

        bool isCustom = string.Equals(immatId, AircraftLiverySelection.CustomImmatriculationId, StringComparison.Ordinal);
        return new AircraftLiverySelection(
            CamouflageId: camoId,
            MarkingsId: markId,
            ImmatriculationId: immatId,
            CustomCode: isCustom ? req.CustomCode : "",
            CustomColor: isCustom ? req.CustomColor : "white");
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
            : new LiveryMarkingsEntry("none", "None", "", "", "", false, false, false, false, LiveryColorRgb.Rlm70, 0.0);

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

    private static double GetDouble(JsonElement el, string prop, double fallback) =>
        el.TryGetProperty(prop, out JsonElement v) && v.ValueKind == JsonValueKind.Number
            ? v.GetDouble()
            : fallback;

    private static bool ContainsId(IReadOnlyList<string> list, string id)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i], id, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    private static bool ContainsMarkings(IReadOnlyList<LiveryMarkingsEntry> list, string id)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i].Id, id, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    private static bool ContainsImmat(IReadOnlyList<LiveryImmatriculationEntry> list, string id)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i].Id, id, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    private static IReadOnlyList<string> GetIdList(JsonElement el, string prop)
    {
        if (!el.TryGetProperty(prop, out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
        {
            return Array.Empty<string>();
        }

        List<string>? list = null;
        foreach (JsonElement item in arr.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.String)
            {
                continue;
            }

            string clean = AircraftLiverySelection.SanitizeId(item.GetString());
            if (clean.Length == 0)
            {
                continue;
            }

            list ??= new List<string>();
            if (!ContainsId(list, clean))
            {
                list.Add(clean);
            }
        }

        return list is not null ? list : Array.Empty<string>();
    }

    private static int GetInt(JsonElement el, string prop, int fallback) =>
        el.TryGetProperty(prop, out JsonElement v) && v.ValueKind == JsonValueKind.Number
            ? v.GetInt32()
            : fallback;
}
