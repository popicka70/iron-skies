using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Mission;

/// <summary>Supported objective types for scripted and user-authored sorties.</summary>
public enum ScriptedObjectiveKind
{
    AirCombat = 0,
    StrikeDump = 1,
    InterceptBombers = 2,
    ReturnToBase = 3,
}

/// <summary>Result of validating a <see cref="ScriptedMissionDefinition"/>.</summary>
public readonly record struct MissionValidationResult(bool IsValid, IReadOnlyList<string> Errors);

/// <summary>Snapshot of one objective slot during an active scripted sortie.</summary>
public readonly record struct ScriptedObjectiveProgress(
    ScriptedObjectiveKind Kind,
    string Label,
    int Progress,
    int Required,
    bool Complete);

/// <summary>
/// Data-driven definition for one historical or user-authored WW2 sortie.
/// </summary>
public sealed class ScriptedMissionDefinition
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = "";

    [JsonPropertyName("title")]
    public string Title { get; set; } = "";

    [JsonPropertyName("theatre")]
    public string Theatre { get; set; } = ScriptedMissionCatalog.NormandyTheatreId;

    [JsonPropertyName("aircraft")]
    public string Aircraft { get; set; } = "spitfire-mk9";

    [JsonPropertyName("weather")]
    public string Weather { get; set; } = "clear-summer";

    [JsonPropertyName("spawn_lat")]
    public double SpawnLat { get; set; } = 49.268483;

    [JsonPropertyName("spawn_lon")]
    public double SpawnLon { get; set; } = -0.357798;

    [JsonPropertyName("altitude_m")]
    public double AltitudeM { get; set; } = 1200.0;

    [JsonPropertyName("heading_deg")]
    public double HeadingDeg { get; set; } = 0.0;

    [JsonPropertyName("bandits")]
    public int Bandits { get; set; } = 2;

    [JsonPropertyName("escorts")]
    public int Escorts { get; set; } = 1;

    [JsonPropertyName("bomber_count")]
    public int BomberCount { get; set; }

    [JsonPropertyName("strike_targets")]
    public int StrikeTargets { get; set; }

    [JsonPropertyName("strategic_target_kind")]
    [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingDefault)]
    public string? StrategicTargetKind { get; set; }

    [JsonPropertyName("strategic_facility_id")]
    [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingDefault)]
    public int StrategicFacilityId { get; set; }

    [JsonPropertyName("time_limit_s")]
    public double TimeLimitS { get; set; } = 900.0;

    [JsonPropertyName("briefing")]
    public string Briefing { get; set; } = "";

    [JsonPropertyName("objectives")]
    public List<ScriptedObjectiveKind> Objectives { get; set; } = new()
    {
        ScriptedObjectiveKind.AirCombat,
        ScriptedObjectiveKind.ReturnToBase,
    };

    public ScriptedMissionDefinition Clone() => new()
    {
        Id = Id,
        Title = Title,
        Theatre = Theatre,
        Aircraft = Aircraft,
        Weather = Weather,
        SpawnLat = SpawnLat,
        SpawnLon = SpawnLon,
        AltitudeM = AltitudeM,
        HeadingDeg = HeadingDeg,
        Bandits = Bandits,
        Escorts = Escorts,
        BomberCount = BomberCount,
        StrikeTargets = StrikeTargets,
        StrategicTargetKind = StrategicTargetKind,
        StrategicFacilityId = StrategicFacilityId,
        TimeLimitS = TimeLimitS,
        Briefing = Briefing,
        Objectives = new List<ScriptedObjectiveKind>(Objectives),
    };
}

/// <summary>
/// Engine-free parser, validator, serializer and directory loader for scripted
/// and user-authored WW2 missions.
/// </summary>
public static class ScriptedMissionCatalog
{
    public const string NormandyTheatreId = "normandy-1944";
    public const string EuropeTheatreId = "europe-1944";

    public const int MaxBandits = 6;
    public const int MaxEscorts = 3;
    public const int MaxBombers = 18;
    public const int MaxStrikeTargets = 12;
    public const double MaxAltitudeMeters = 15000.0;
    public const double MaxTimeLimitSeconds = 14400.0;

    private static readonly string[] ValidTheatres =
    {
        NormandyTheatreId,
        EuropeTheatreId,
    };

    public static IReadOnlyList<string> SupportedTheatres => ValidTheatres;

    public static bool IsSupportedTheatre(string? theatre)
    {
        if (string.IsNullOrWhiteSpace(theatre))
        {
            return false;
        }

        for (int i = 0; i < ValidTheatres.Length; i++)
        {
            if (string.Equals(ValidTheatres[i], theatre, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    public static bool IsValidId(string? id)
    {
        if (string.IsNullOrWhiteSpace(id) || id.Length > 64)
        {
            return false;
        }

        for (int i = 0; i < id.Length; i++)
        {
            char c = id[i];
            bool ok = (c >= 'a' && c <= 'z')
                || (c >= 'A' && c <= 'Z')
                || (c >= '0' && c <= '9')
                || c == '-'
                || c == '_';
            if (!ok)
            {
                return false;
            }
        }

        return true;
    }

    public static string SanitizeId(string? raw, string fallback = "custom-sortie")
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return fallback;
        }

        Span<char> buffer = stackalloc char[64];
        int len = 0;
        bool lastDash = false;
        for (int i = 0; i < raw.Length && len < buffer.Length; i++)
        {
            char c = raw[i];
            if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'))
            {
                buffer[len++] = c;
                lastDash = false;
            }
            else if (c >= 'A' && c <= 'Z')
            {
                buffer[len++] = (char)(c + ('a' - 'A'));
                lastDash = false;
            }
            else if ((c == '-' || c == '_' || c == ' ') && len > 0 && !lastDash)
            {
                buffer[len++] = c == '_' ? '_' : '-';
                lastDash = true;
            }
        }

        while (len > 0 && (buffer[len - 1] == '-' || buffer[len - 1] == '_'))
        {
            len--;
        }

        return len > 0 ? new string(buffer[..len]) : fallback;
    }

    public static int ClampInt(int value, int min, int max) =>
        value < min ? min : value > max ? max : value;

    public static double NormalizeHeadingDegrees(double headingDeg)
    {
        if (!double.IsFinite(headingDeg))
        {
            return 0.0;
        }

        double wrapped = headingDeg - 360.0 * DeterministicMath.Floor(headingDeg / 360.0);
        if (wrapped >= 360.0 || wrapped < 0.0)
        {
            wrapped = 0.0;
        }

        return wrapped;
    }

    /// <summary>
    /// Returns a copy with counts, altitude, heading and time limit clamped to safe bounds.
    /// Coordinates are kept as-is when finite (or reset to 0.0 if non-finite) so
    /// <see cref="Validate"/> can still reject out-of-range coordinates.
    /// </summary>
    public static ScriptedMissionDefinition Clamp(ScriptedMissionDefinition mission)
    {
        ArgumentNullException.ThrowIfNull(mission);
        ScriptedMissionDefinition copy = mission.Clone();
        copy.Id = copy.Id.Trim();
        copy.Title = copy.Title.Trim();
        copy.Theatre = copy.Theatre.Trim();
        copy.Aircraft = copy.Aircraft.Trim();
        copy.Weather = copy.Weather.Trim();
        copy.Briefing = copy.Briefing.Trim();
        copy.Bandits = ClampInt(copy.Bandits, 0, MaxBandits);
        copy.Escorts = ClampInt(copy.Escorts, 0, MaxEscorts);
        copy.BomberCount = ClampInt(copy.BomberCount, 0, MaxBombers);
        copy.StrikeTargets = ClampInt(copy.StrikeTargets, 0, MaxStrikeTargets);
        copy.AltitudeM = double.IsFinite(copy.AltitudeM)
            ? DeterministicMath.Clamp(copy.AltitudeM, 0.0, MaxAltitudeMeters)
            : 0.0;
        copy.HeadingDeg = NormalizeHeadingDegrees(copy.HeadingDeg);
        copy.TimeLimitS = double.IsFinite(copy.TimeLimitS)
            ? DeterministicMath.Clamp(copy.TimeLimitS, 0.0, MaxTimeLimitSeconds)
            : 0.0;
        return copy;
    }

    public static MissionValidationResult Validate(
        ScriptedMissionDefinition? mission,
        IReadOnlyCollection<string>? validAircraftIds = null,
        IReadOnlyCollection<string>? validWeatherIds = null)
    {
        var errors = new List<string>();
        if (mission is null)
        {
            errors.Add("Mission definition is null.");
            return new MissionValidationResult(false, errors);
        }

        if (!IsValidId(mission.Id))
        {
            errors.Add("Mission id must be 1..64 ASCII letters, digits, '-' or '_'.");
        }

        if (string.IsNullOrWhiteSpace(mission.Title))
        {
            errors.Add("Mission title must not be empty.");
        }

        if (!IsSupportedTheatre(mission.Theatre))
        {
            errors.Add($"Unsupported theatre '{mission.Theatre}'. Expected normandy-1944 or europe-1944.");
        }

        if (string.IsNullOrWhiteSpace(mission.Aircraft))
        {
            errors.Add("Aircraft id must not be empty.");
        }
        else if (validAircraftIds is not null && !ContainsExact(validAircraftIds, mission.Aircraft))
        {
            errors.Add($"Unknown aircraft '{mission.Aircraft}'.");
        }

        if (string.IsNullOrWhiteSpace(mission.Weather))
        {
            errors.Add("Weather preset id must not be empty.");
        }
        else if (validWeatherIds is not null
            && !ContainsExact(validWeatherIds, mission.Weather)
            && !(PresetWeatherCode.TryParse(mission.Weather, out PresetWeatherCode presetCode)
                && ContainsExact(validWeatherIds, presetCode.PresetId)))
        {
            errors.Add($"Unknown weather preset '{mission.Weather}'.");
        }

        if (!double.IsFinite(mission.SpawnLat) || mission.SpawnLat < -90.0 || mission.SpawnLat > 90.0)
        {
            errors.Add("spawn_lat must be a finite latitude in [-90, 90].");
        }

        if (!double.IsFinite(mission.SpawnLon) || mission.SpawnLon < -180.0 || mission.SpawnLon > 180.0)
        {
            errors.Add("spawn_lon must be a finite longitude in [-180, 180].");
        }

        if (!double.IsFinite(mission.AltitudeM) || mission.AltitudeM < 0.0 || mission.AltitudeM > MaxAltitudeMeters)
        {
            errors.Add($"altitude_m must be finite in [0, {MaxAltitudeMeters:0}].");
        }

        if (!double.IsFinite(mission.HeadingDeg) || mission.HeadingDeg < 0.0 || mission.HeadingDeg > 360.0)
        {
            errors.Add("heading_deg must be finite in [0, 360].");
        }

        if (mission.Bandits < 0 || mission.Bandits > MaxBandits)
        {
            errors.Add($"bandits must be in [0, {MaxBandits}].");
        }

        if (mission.Escorts < 0 || mission.Escorts > MaxEscorts)
        {
            errors.Add($"escorts must be in [0, {MaxEscorts}].");
        }

        if (mission.BomberCount < 0 || mission.BomberCount > MaxBombers)
        {
            errors.Add($"bomber_count must be in [0, {MaxBombers}].");
        }

        if (mission.StrikeTargets < 0 || mission.StrikeTargets > MaxStrikeTargets)
        {
            errors.Add($"strike_targets must be in [0, {MaxStrikeTargets}].");
        }

        if (!double.IsFinite(mission.TimeLimitS) || mission.TimeLimitS < 0.0 || mission.TimeLimitS > MaxTimeLimitSeconds)
        {
            errors.Add($"time_limit_s must be finite in [0, {MaxTimeLimitSeconds:0}].");
        }

        if (mission.StrategicFacilityId < 0)
        {
            errors.Add("strategic_facility_id must be >= 0.");
        }

        if (!string.IsNullOrEmpty(mission.StrategicTargetKind)
            && mission.StrategicTargetKind is not ("ammo_depot" or "oil_refinery" or "fuel_train"))
        {
            errors.Add($"Unsupported strategic_target_kind '{mission.StrategicTargetKind}'.");
        }

        if (string.IsNullOrWhiteSpace(mission.Briefing))
        {
            errors.Add("briefing must not be empty.");
        }

        if (mission.Objectives is null || mission.Objectives.Count == 0)
        {
            errors.Add("objectives must contain at least one objective.");
        }
        else
        {
            bool hasAirCombat = false;
            bool hasStrikeDump = false;
            bool hasInterceptBombers = false;
            for (int i = 0; i < mission.Objectives.Count; i++)
            {
                ScriptedObjectiveKind kind = mission.Objectives[i];
                if (!Enum.IsDefined(kind))
                {
                    errors.Add($"Unknown objective kind at index {i}.");
                    continue;
                }

                if (kind == ScriptedObjectiveKind.AirCombat)
                {
                    hasAirCombat = true;
                }
                else if (kind == ScriptedObjectiveKind.StrikeDump)
                {
                    hasStrikeDump = true;
                }
                else if (kind == ScriptedObjectiveKind.InterceptBombers)
                {
                    hasInterceptBombers = true;
                }
            }

            if (hasAirCombat && mission.Bandits < 1)
            {
                errors.Add("AirCombat objective requires bandits >= 1.");
            }

            if (hasStrikeDump && mission.StrikeTargets < 1)
            {
                errors.Add("StrikeDump objective requires strike_targets >= 1.");
            }

            if (hasInterceptBombers && mission.BomberCount < 1)
            {
                errors.Add("InterceptBombers objective requires bomber_count >= 1.");
            }
        }

        return new MissionValidationResult(errors.Count == 0, errors);
    }

    public static ScriptedMissionDefinition Parse(string json)
    {
        if (!TryParse(json, out ScriptedMissionDefinition? mission, out string? error) || mission is null)
        {
            throw new InvalidDataException(error ?? "Invalid scripted mission JSON.");
        }

        return mission;
    }

    public static bool TryParse(
        string json,
        out ScriptedMissionDefinition? mission,
        out string? error)
    {
        mission = null;
        if (string.IsNullOrWhiteSpace(json))
        {
            error = "Mission JSON is empty.";
            return false;
        }

        try
        {
            ScriptedMissionDefinition? parsed = JsonSerializer.Deserialize(
                json,
                ScriptedMissionJsonContext.Default.ScriptedMissionDefinition);
            if (parsed is null)
            {
                error = "Mission JSON deserialized to null.";
                return false;
            }

            parsed.Objectives ??= new List<ScriptedObjectiveKind>();
            mission = parsed;
            error = null;
            return true;
        }
        catch (JsonException ex)
        {
            error = $"Invalid mission JSON: {ex.Message}";
            return false;
        }
    }

    public static string Serialize(ScriptedMissionDefinition mission)
    {
        ArgumentNullException.ThrowIfNull(mission);
        return JsonSerializer.Serialize(
            mission,
            ScriptedMissionJsonContext.Default.ScriptedMissionDefinition);
    }

    public static ScriptedMissionDefinition[] LoadFromDirectory(
        string directory,
        IReadOnlyCollection<string>? validAircraftIds = null,
        IReadOnlyCollection<string>? validWeatherIds = null)
    {
        if (!Directory.Exists(directory))
        {
            return Array.Empty<ScriptedMissionDefinition>();
        }

        string[] files = Directory.GetFiles(directory, "*.json");
        Array.Sort(files, StringComparer.Ordinal);
        var missions = new List<ScriptedMissionDefinition>(files.Length);
        for (int i = 0; i < files.Length; i++)
        {
            string json = File.ReadAllText(files[i]);
            ScriptedMissionDefinition parsed = Parse(json);
            MissionValidationResult validation = Validate(parsed, validAircraftIds, validWeatherIds);
            if (!validation.IsValid)
            {
                throw new InvalidDataException(
                    $"Mission '{files[i]}' failed validation: {string.Join("; ", validation.Errors)}");
            }

            missions.Add(parsed);
        }

        return missions.ToArray();
    }

    public static string ObjectiveLabel(ScriptedObjectiveKind kind, ScriptedMissionDefinition definition) =>
        kind switch
        {
            ScriptedObjectiveKind.AirCombat => definition.Bandits == 1
                ? "Shoot down 1 enemy fighter"
                : $"Shoot down {ClampInt(definition.Bandits, 1, MaxBandits)} enemy fighters",
            ScriptedObjectiveKind.StrikeDump => definition.StrikeTargets == 1
                ? "Destroy 1 supply target"
                : $"Destroy {ClampInt(definition.StrikeTargets, 1, MaxStrikeTargets)} supply targets",
            ScriptedObjectiveKind.InterceptBombers => definition.BomberCount == 1
                ? "Intercept 1 enemy bomber"
                : $"Intercept {ClampInt(definition.BomberCount, 1, MaxBombers)} enemy bombers",
            ScriptedObjectiveKind.ReturnToBase => "Return to base and land safely",
            _ => kind.ToString(),
        };

    private static bool ContainsExact(IReadOnlyCollection<string> collection, string value)
    {
        if (collection is ISet<string> set)
        {
            return set.Contains(value);
        }

        foreach (string item in collection)
        {
            if (string.Equals(item, value, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }
}

/// <summary>
/// Zero-allocation per-tick mission evaluator for a <see cref="ScriptedMissionDefinition"/>.
/// </summary>
public sealed class ScriptedMissionSession
{
    private struct ObjectiveSlot
    {
        public ScriptedObjectiveKind Kind;
        public string Label;
        public int Required;
        public int Progress;
        public bool Complete => Progress >= Required;
    }

    private readonly ObjectiveSlot[] _slots;

    public ScriptedMissionDefinition Definition { get; }
    public double ElapsedSeconds { get; private set; }
    public bool Complete { get; private set; }
    public bool Failed { get; private set; }
    public bool Active => !Complete && !Failed;
    public int ObjectivesCount => _slots.Length;

    public ScriptedMissionSession(ScriptedMissionDefinition definition)
    {
        ArgumentNullException.ThrowIfNull(definition);
        Definition = definition;
        int count = definition.Objectives.Count;
        _slots = new ObjectiveSlot[count];
        for (int i = 0; i < count; i++)
        {
            ScriptedObjectiveKind kind = definition.Objectives[i];
            int required = kind switch
            {
                ScriptedObjectiveKind.AirCombat => ScriptedMissionCatalog.ClampInt(definition.Bandits, 1, ScriptedMissionCatalog.MaxBandits),
                ScriptedObjectiveKind.StrikeDump => ScriptedMissionCatalog.ClampInt(definition.StrikeTargets, 1, ScriptedMissionCatalog.MaxStrikeTargets),
                ScriptedObjectiveKind.InterceptBombers => ScriptedMissionCatalog.ClampInt(definition.BomberCount, 1, ScriptedMissionCatalog.MaxBombers),
                _ => 1,
            };
            _slots[i] = new ObjectiveSlot
            {
                Kind = kind,
                Label = ScriptedMissionCatalog.ObjectiveLabel(kind, definition),
                Required = required,
                Progress = 0,
            };
        }
    }

    public ScriptedObjectiveProgress GetObjective(int index)
    {
        ref readonly ObjectiveSlot slot = ref _slots[index];
        return new ScriptedObjectiveProgress(
            slot.Kind,
            slot.Label,
            slot.Progress,
            slot.Required,
            slot.Complete);
    }

    /// <summary>
    /// Advances the mission clock, updates all objective slots, and evaluates win/fail
    /// state without allocating on the managed heap.
    /// </summary>
    public void Update(
        double dt,
        int banditsDown,
        int bombersDown,
        int targetsDestroyed,
        bool returnedToBase,
        bool playerDestroyed)
    {
        if (!Active)
        {
            return;
        }

        if (dt > 0.0 && double.IsFinite(dt))
        {
            ElapsedSeconds += dt;
        }

        bool allPrimaryComplete = true;
        for (int i = 0; i < _slots.Length; i++)
        {
            ScriptedObjectiveKind kind = _slots[i].Kind;
            if (kind == ScriptedObjectiveKind.ReturnToBase)
            {
                continue;
            }

            int raw = kind switch
            {
                ScriptedObjectiveKind.AirCombat => banditsDown,
                ScriptedObjectiveKind.StrikeDump => targetsDestroyed,
                ScriptedObjectiveKind.InterceptBombers => bombersDown,
                _ => 0,
            };
            int clamped = ScriptedMissionCatalog.ClampInt(raw, 0, _slots[i].Required);
            _slots[i].Progress = clamped;
            if (clamped < _slots[i].Required)
            {
                allPrimaryComplete = false;
            }
        }

        bool allComplete = true;
        for (int i = 0; i < _slots.Length; i++)
        {
            if (_slots[i].Kind == ScriptedObjectiveKind.ReturnToBase)
            {
                int rtbProgress = allPrimaryComplete && returnedToBase ? 1 : 0;
                _slots[i].Progress = rtbProgress;
            }

            if (!_slots[i].Complete)
            {
                allComplete = false;
            }
        }

        if (allComplete)
        {
            Complete = true;
            return;
        }

        if (playerDestroyed || (Definition.TimeLimitS > 0.0 && ElapsedSeconds >= Definition.TimeLimitS))
        {
            Failed = true;
        }
    }
}

[JsonSerializable(typeof(ScriptedMissionDefinition))]
[JsonSourceGenerationOptions(
    WriteIndented = true,
    PropertyNameCaseInsensitive = true,
    UseStringEnumConverter = true)]
internal partial class ScriptedMissionJsonContext : JsonSerializerContext;
