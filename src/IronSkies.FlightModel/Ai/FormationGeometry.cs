using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// One desired position in the leader's frame: metres right, back and down.
/// </summary>
public readonly record struct FormationSlot(
    double RightMeters,
    double BackMeters,
    double DownMeters);

/// <summary>
/// Formation-control parameters for one aircraft type. Types without an authored
/// profile use 12 degrees, 3.5 aileron gain, 1.0 recovery gain and no extra clearance.
/// (ADR-0018: 12 degrees turns a box at ~1.4 deg/s at 85 m/s; the former 20 degrees only gave
/// that rate because the old integration needed twice the physical lift to turn.)
/// </summary>
public readonly record struct FormationTypeProfile(
    double LeaderBankLimitDeg,
    double SlotAileronGain,
    double StationRecoveryGain,
    double RecoveryClearanceMeters)
{
    /// <summary>Default parameters used when no aircraft-type profile is present.</summary>
    public static FormationTypeProfile Defaults { get; } = new(12.0, 3.5, 1.0, 0.0);
}

/// <summary>
/// Immutable slot layout for one formation instance. Construction scales authored
/// offsets to the aircraft wingspan; simulation code must not rebuild this data per tick.
/// </summary>
public sealed class FormationGeometry
{
    public FormationGeometry(
        string id,
        double minimumSeparationMeters,
        double referenceWingSpanMeters,
        int closeUpGroupSize,
        FormationSlot[] slots)
        : this(
            id,
            minimumSeparationMeters,
            referenceWingSpanMeters,
            closeUpGroupSize,
            slots,
            FormationRole.Unspecified,
            null,
            null,
            null,
            false,
            false,
            null)
    {
    }

    public FormationGeometry(
        string id,
        double minimumSeparationMeters,
        double referenceWingSpanMeters,
        int closeUpGroupSize,
        FormationSlot[] slots,
        FormationRole role,
        MissionDate? activeFrom,
        MissionDate? activeTo,
        int[]? parentSlot,
        bool isCrossOverCapable,
        bool isDefensiveCircle,
        double? defaultBankLimitDeg)
    {
        Id = id;
        MinimumSeparationMeters = minimumSeparationMeters;
        ReferenceWingSpanMeters = referenceWingSpanMeters;
        CloseUpGroupSize = closeUpGroupSize;
        Slots = slots;
        Role = role;
        ActiveFrom = activeFrom;
        ActiveTo = activeTo;
        ParentSlot = parentSlot is null
            ? CreateFlatParents(slots.Length)
            : ValidatePrefixParents(parentSlot, slots.Length);
        Hierarchy = slots.Length > 0 ? new FormationHierarchy(ParentSlot) : null;
        IsCrossOverCapable = isCrossOverCapable;
        IsDefensiveCircle = isDefensiveCircle;
        DefaultBankLimitDeg = defaultBankLimitDeg;
    }

    public string Id { get; }
    public double MinimumSeparationMeters { get; }
    public double ReferenceWingSpanMeters { get; }
    public int CloseUpGroupSize { get; }
    public FormationSlot[] Slots { get; }
    public FormationRole Role { get; }
    public MissionDate? ActiveFrom { get; }
    public MissionDate? ActiveTo { get; }
    public int[] ParentSlot { get; }
    public FormationHierarchy? Hierarchy { get; }
    public bool IsCrossOverCapable { get; }
    public bool IsDefensiveCircle { get; }
    public double? DefaultBankLimitDeg { get; }

    private static int[] CreateFlatParents(int count)
    {
        if (count <= 0)
        {
            return Array.Empty<int>();
        }

        var parents = new int[count];
        parents[0] = -1;
        return parents;
    }

    private static int[] ValidatePrefixParents(int[] source, int count)
    {
        if (source.Length < count)
        {
            throw new InvalidDataException($"parentSlot length {source.Length} < slot count {count}.");
        }

        var copy = new int[count];
        Array.Copy(source, copy, count);
        return copy;
    }
}

/// <summary>
/// Validated formation templates loaded from <c>formations.json</c>.
/// </summary>
public sealed class FormationCatalog
{
    private readonly FormationTemplate[] _templates;
    private readonly FormationTypeProfileEntry[] _typeProfiles;
    private readonly double _minimumSeparationMeters;

    private FormationCatalog(
        FormationTemplate[] templates,
        FormationTypeProfileEntry[] typeProfiles,
        double minimumSeparationMeters)
    {
        _templates = templates;
        _typeProfiles = typeProfiles;
        _minimumSeparationMeters = minimumSeparationMeters;
    }

    /// <summary>Loads and validates a formation catalog from disk.</summary>
    public static FormationCatalog Load(string path)
    {
        string json = File.ReadAllText(path);
        try
        {
            return Parse(json);
        }
        catch (Exception exception) when (exception is JsonException or InvalidDataException)
        {
            throw new InvalidDataException($"{path}: {exception.Message}", exception);
        }
    }

    /// <summary>Parses and validates formation catalog JSON.</summary>
    public static FormationCatalog Parse(string json)
    {
        FormationFile? file = JsonSerializer.Deserialize(
            json, FormationJsonContext.Default.FormationFile);
        if (file is null)
        {
            throw new InvalidDataException("Empty formation catalog.");
        }

        if (file.Version is not (1 or 2))
        {
            throw new InvalidDataException($"Unsupported formation catalog version {file.Version}.");
        }

        if (!double.IsFinite(file.MinimumSeparationM)
            || file.MinimumSeparationM <= 0.0)
        {
            throw new InvalidDataException("minimumSeparationM must be finite and positive.");
        }

        if (file.Formations is not { Length: > 0 })
        {
            throw new InvalidDataException("formations must contain at least one template.");
        }

        var templates = new FormationTemplate[file.Formations.Length];
        for (int i = 0; i < file.Formations.Length; i++)
        {
            templates[i] = Validate(file.Formations[i], i);
            for (int earlier = 0; earlier < i; earlier++)
            {
                if (string.Equals(
                    templates[earlier].Id,
                    templates[i].Id,
                    StringComparison.OrdinalIgnoreCase))
                {
                    throw new InvalidDataException(
                        $"Duplicate formation id '{templates[i].Id}'.");
                }
            }
        }

        Dictionary<string, FormationTypeProfileDto>? profileDtos = file.TypeProfiles;
        var typeProfiles = profileDtos is null
            ? Array.Empty<FormationTypeProfileEntry>()
            : new FormationTypeProfileEntry[profileDtos.Count];
        if (profileDtos is not null)
        {
            int profileIndex = 0;
            foreach ((string aircraftTypeId, FormationTypeProfileDto dto) in profileDtos)
            {
                string requiredId = Require(aircraftTypeId, "typeProfiles key");
                typeProfiles[profileIndex++] = ValidateTypeProfile(requiredId, dto);
                for (int earlier = 0; earlier < profileIndex - 1; earlier++)
                {
                    if (string.Equals(
                        typeProfiles[earlier].AircraftTypeId,
                        requiredId,
                        StringComparison.OrdinalIgnoreCase))
                    {
                        throw new InvalidDataException(
                            $"Duplicate type profile '{requiredId}'.");
                    }
                }
            }
        }

        return new FormationCatalog(
            templates,
            typeProfiles,
            file.MinimumSeparationM);
    }

    /// <summary>Number of templates in this catalog.</summary>
    public int TemplateCount => _templates.Length;

    /// <summary>Returns the template ID at <paramref name="index"/>.</summary>
    public string TemplateIdAt(int index) => _templates[index].Id;

    /// <summary>Returns the authored doctrine role for <paramref name="id"/>.</summary>
    public FormationRole RoleFor(string id) => Find(id).Role;

    /// <summary>Returns whether <paramref name="id"/> is historically active on <paramref name="date"/>.</summary>
    public bool IsActiveOn(string id, MissionDate date)
    {
        FormationTemplate template = Find(id);
        if (template.ActiveFrom is MissionDate from && date < from)
        {
            return false;
        }

        if (template.ActiveTo is MissionDate to && date > to)
        {
            return false;
        }

        return true;
    }

    /// <summary>
    /// Returns the validated profile for <paramref name="aircraftTypeId"/>, or the
    /// documented defaults when the catalog has no profile for that type.
    /// </summary>
    public FormationTypeProfile TypeProfileFor(string aircraftTypeId)
    {
        if (string.IsNullOrWhiteSpace(aircraftTypeId))
        {
            throw new ArgumentException("Aircraft type id is required.", nameof(aircraftTypeId));
        }

        for (int i = 0; i < _typeProfiles.Length; i++)
        {
            if (string.Equals(
                _typeProfiles[i].AircraftTypeId,
                aircraftTypeId,
                StringComparison.OrdinalIgnoreCase))
            {
                return _typeProfiles[i].Profile;
            }
        }

        return FormationTypeProfile.Defaults;
    }

    /// <summary>
    /// Creates a formation of <paramref name="size"/> slots for an aircraft with the
    /// given wingspan. Stream scatter is deterministic for <paramref name="seed"/>.
    /// </summary>
    public FormationGeometry CreateGeometry(
        string id,
        int size,
        double wingSpanMeters,
        ulong seed = 0UL)
    {
        if (size <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(size), "Formation size must be positive.");
        }

        if (!double.IsFinite(wingSpanMeters) || wingSpanMeters <= 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(wingSpanMeters), "Aircraft wingspan must be finite and positive.");
        }

        FormationTemplate template = Find(id);
        if (size > template.MaxSlots)
        {
            throw new ArgumentOutOfRangeException(
                nameof(size),
                $"Formation '{id}' supports at most {template.MaxSlots} slots.");
        }

        double scale = wingSpanMeters / template.ReferenceWingSpanMeters;
        var slots = new FormationSlot[size];
        if (template.Slots is not null)
        {
            for (int i = 0; i < size; i++)
            {
                FormationSlot source = template.Slots[i];
                slots[i] = new FormationSlot(
                    source.RightMeters * scale,
                    source.BackMeters * scale,
                    source.DownMeters * scale);
            }
        }
        else
        {
            var random = new DeterministicRandom(seed);
            for (int i = 0; i < size; i++)
            {
                double rightScatter = i == 0
                    ? 0.0
                    : (random.NextDouble() * 2.0 - 1.0) * template.Scatter.RightMeters;
                double downScatter = i == 0
                    ? 0.0
                    : (random.NextDouble() * 2.0 - 1.0) * template.Scatter.DownMeters;
                slots[i] = new FormationSlot(
                    (template.ColumnStep.RightMeters * i + rightScatter) * scale,
                    template.ColumnStep.BackMeters * i * scale,
                    (template.ColumnStep.DownMeters * i + downScatter) * scale);
            }
        }

        int[]? parents = null;
        if (template.ParentSlot is not null)
        {
            parents = new int[size];
            Array.Copy(template.ParentSlot, parents, size);
        }

        return new FormationGeometry(
            template.Id,
            _minimumSeparationMeters,
            template.ReferenceWingSpanMeters,
            template.CloseUpGroupSize,
            slots,
            template.Role,
            template.ActiveFrom,
            template.ActiveTo,
            parents,
            template.IsCrossOverCapable,
            template.IsDefensiveCircle,
            template.DefaultBankLimitDeg);
    }

    private FormationTemplate Find(string id)
    {
        for (int i = 0; i < _templates.Length; i++)
        {
            if (string.Equals(_templates[i].Id, id, StringComparison.OrdinalIgnoreCase))
            {
                return _templates[i];
            }
        }

        throw new ArgumentException($"Unknown formation '{id}'.", nameof(id));
    }

    private static FormationTemplate Validate(FormationDto dto, int index)
    {
        string id = Require(dto.Id, $"formations[{index}].id");
        if (!double.IsFinite(dto.ReferenceWingSpanM) || dto.ReferenceWingSpanM <= 0.0)
        {
            throw new InvalidDataException(
                $"formations[{index}].referenceWingSpanM must be finite and positive.");
        }

        if (string.IsNullOrWhiteSpace(dto.Source?.Name))
        {
            throw new InvalidDataException($"formations[{index}].source.name is required.");
        }

        if (dto.CloseUpGroupSize <= 0)
        {
            throw new InvalidDataException(
                $"formations[{index}].closeUpGroupSize must be positive.");
        }

        FormationRole role = ParseRole(dto.Role, index);
        MissionDate? activeFrom = ParseOptionalDate(dto.ActiveFrom, isUpperBound: false, $"formations[{index}].activeFrom");
        MissionDate? activeTo = ParseOptionalDate(dto.ActiveTo, isUpperBound: true, $"formations[{index}].activeTo");
        if (activeFrom is MissionDate f && activeTo is MissionDate t && f > t)
        {
            throw new InvalidDataException($"formations[{index}] activeFrom > activeTo.");
        }

        if (dto.DefaultBankLimitDeg is double bankLimit
            && (!double.IsFinite(bankLimit) || bankLimit <= 0.0 || bankLimit > 45.0))
        {
            throw new InvalidDataException($"formations[{index}].defaultBankLimitDeg must be in (0, 45].");
        }

        if (dto.Slots is { Length: > 0 })
        {
            if (dto.CloseUpGroupSize > dto.Slots.Length)
            {
                throw new InvalidDataException(
                    $"Formation '{id}' close-up group exceeds its slot count.");
            }

            var slots = new FormationSlot[dto.Slots.Length];
            for (int slotIndex = 0; slotIndex < dto.Slots.Length; slotIndex++)
            {
                double[]? values = dto.Slots[slotIndex];
                if (values is not { Length: 3 } || !AllFinite(values))
                {
                    throw new InvalidDataException(
                        $"formations[{index}].slots[{slotIndex}] must be [right, back, down].");
                }

                slots[slotIndex] = new FormationSlot(values[0], values[1], values[2]);
            }

            if (slots[0] != default)
            {
                throw new InvalidDataException(
                    $"Formation '{id}' must put its leader in slot zero.");
            }

            int[]? parentSlot = null;
            if (dto.ParentSlot is not null)
            {
                if (dto.ParentSlot.Length != slots.Length)
                {
                    throw new InvalidDataException(
                        $"Formation '{id}' parentSlot length ({dto.ParentSlot.Length}) must match slots length ({slots.Length}).");
                }

                // Validate acyclic parent tree and max depth <= 4 immediately on load.
                var validatedTree = new FormationHierarchy(dto.ParentSlot);
                parentSlot = validatedTree.CloneParentSlots();
            }

            return new FormationTemplate(
                id,
                dto.ReferenceWingSpanM,
                slots,
                dto.CloseUpGroupSize,
                maxSlots: null,
                columnStep: default,
                scatter: default,
                role: role,
                activeFrom: activeFrom,
                activeTo: activeTo,
                parentSlot: parentSlot,
                isCrossOverCapable: dto.IsCrossOverCapable,
                isDefensiveCircle: dto.IsDefensiveCircle,
                defaultBankLimitDeg: dto.DefaultBankLimitDeg);
        }

        double[] spacing = RequireVector(
            dto.ColumnStepM, $"formations[{index}].columnStepM");
        double[] scatter = RequireVector(
            dto.ScatterM, $"formations[{index}].scatterM");
        if (dto.MaxSlots <= 1
            || dto.CloseUpGroupSize > dto.MaxSlots
            || spacing[1] <= 0.0
            || scatter[0] < 0.0
            || scatter[2] < 0.0)
        {
            throw new InvalidDataException(
                $"Formation '{id}' needs maxSlots > 1, positive along-track spacing and non-negative scatter.");
        }

        return new FormationTemplate(
            id,
            dto.ReferenceWingSpanM,
            slots: null,
            closeUpGroupSize: dto.CloseUpGroupSize,
            maxSlots: dto.MaxSlots,
            columnStep: new FormationSlot(spacing[0], spacing[1], spacing[2]),
            scatter: new FormationSlot(scatter[0], 0.0, scatter[2]),
            role: role,
            activeFrom: activeFrom,
            activeTo: activeTo,
            parentSlot: null,
            isCrossOverCapable: dto.IsCrossOverCapable,
            isDefensiveCircle: dto.IsDefensiveCircle,
            defaultBankLimitDeg: dto.DefaultBankLimitDeg);
    }

    private static double[] RequireVector(double[]? values, string name)
    {
        if (values is not { Length: 3 } || !AllFinite(values))
        {
            throw new InvalidDataException($"{name} must be [right, back, down].");
        }

        return values;
    }

    private static FormationTypeProfileEntry ValidateTypeProfile(
        string aircraftTypeId,
        FormationTypeProfileDto dto)
    {
        double leaderBankLimitDeg = dto.LeaderBankLimitDeg
            ?? throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.leaderBankLimitDeg is required.");
        double slotAileronGain = dto.SlotAileronGain
            ?? throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.slotAileronGain is required.");
        double stationRecoveryGain = dto.StationRecoveryGain
            ?? throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.stationRecoveryGain is required.");
        double recoveryClearanceMeters = dto.RecoveryClearanceMeters
            ?? throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.recoveryClearanceMeters is required.");

        if (!double.IsFinite(leaderBankLimitDeg)
            || leaderBankLimitDeg <= 0.0
            || leaderBankLimitDeg > 20.0)
        {
            throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.leaderBankLimitDeg must be in (0, 20].");
        }

        if (!double.IsFinite(slotAileronGain)
            || slotAileronGain <= 0.0
            || slotAileronGain > 8.0)
        {
            throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.slotAileronGain must be in (0, 8].");
        }

        if (!double.IsFinite(stationRecoveryGain)
            || stationRecoveryGain < 1.0
            || stationRecoveryGain > 2.0)
        {
            throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.stationRecoveryGain must be in [1, 2].");
        }

        if (!double.IsFinite(recoveryClearanceMeters)
            || recoveryClearanceMeters < 0.0
            || recoveryClearanceMeters > 100.0)
        {
            throw new InvalidDataException(
                $"typeProfiles.{aircraftTypeId}.recoveryClearanceMeters must be in [0, 100].");
        }

        return new FormationTypeProfileEntry(
            aircraftTypeId,
            new FormationTypeProfile(
                leaderBankLimitDeg,
                slotAileronGain,
                stationRecoveryGain,
                recoveryClearanceMeters));
    }

    private static bool AllFinite(double[] values)
    {
        for (int i = 0; i < values.Length; i++)
        {
            if (!double.IsFinite(values[i]))
            {
                return false;
            }
        }

        return true;
    }

    private static string Require(string? value, string name)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            throw new InvalidDataException($"{name} is required.");
        }

        return value;
    }

    private static FormationRole ParseRole(string? roleText, int index)
    {
        if (string.IsNullOrWhiteSpace(roleText))
        {
            return FormationRole.Unspecified;
        }

        return roleText.Trim().ToLowerInvariant() switch
        {
            "fighter" => FormationRole.Fighter,
            "heavybomber" => FormationRole.HeavyBomber,
            "mediumbomber" => FormationRole.MediumBomber,
            "divebomber" => FormationRole.DiveBomber,
            "transport" => FormationRole.Transport,
            "escort" => FormationRole.Escort,
            _ => throw new InvalidDataException($"formations[{index}].role '{roleText}' is invalid."),
        };
    }

    private static MissionDate? ParseOptionalDate(string? text, bool isUpperBound, string fieldName)
    {
        if (string.IsNullOrWhiteSpace(text))
        {
            return null;
        }

        if (!MissionDate.TryParseRangeBound(text, isUpperBound, out MissionDate date))
        {
            throw new InvalidDataException($"{fieldName} '{text}' is not a valid ISO date.");
        }

        return date;
    }

    private readonly struct FormationTemplate
    {
        public FormationTemplate(
            string id,
            double referenceWingSpanMeters,
            FormationSlot[]? slots,
            int closeUpGroupSize,
            int? maxSlots,
            FormationSlot columnStep = default,
            FormationSlot scatter = default,
            FormationRole role = FormationRole.Unspecified,
            MissionDate? activeFrom = null,
            MissionDate? activeTo = null,
            int[]? parentSlot = null,
            bool isCrossOverCapable = false,
            bool isDefensiveCircle = false,
            double? defaultBankLimitDeg = null)
        {
            Id = id;
            ReferenceWingSpanMeters = referenceWingSpanMeters;
            Slots = slots;
            CloseUpGroupSize = closeUpGroupSize;
            MaxSlots = slots?.Length ?? maxSlots!.Value;
            ColumnStep = columnStep;
            Scatter = scatter;
            Role = role;
            ActiveFrom = activeFrom;
            ActiveTo = activeTo;
            ParentSlot = parentSlot;
            IsCrossOverCapable = isCrossOverCapable;
            IsDefensiveCircle = isDefensiveCircle;
            DefaultBankLimitDeg = defaultBankLimitDeg;
        }

        public string Id { get; }
        public double ReferenceWingSpanMeters { get; }
        public int CloseUpGroupSize { get; }
        public int MaxSlots { get; }
        public FormationSlot[]? Slots { get; }
        public FormationSlot ColumnStep { get; }
        public FormationSlot Scatter { get; }
        public FormationRole Role { get; }
        public MissionDate? ActiveFrom { get; }
        public MissionDate? ActiveTo { get; }
        public int[]? ParentSlot { get; }
        public bool IsCrossOverCapable { get; }
        public bool IsDefensiveCircle { get; }
        public double? DefaultBankLimitDeg { get; }
    }

    private readonly record struct FormationTypeProfileEntry(
        string AircraftTypeId,
        FormationTypeProfile Profile);
}

internal sealed class FormationFile
{
    public int Version { get; init; }
    public double MinimumSeparationM { get; init; }
    public FormationDto[]? Formations { get; init; }
    public Dictionary<string, FormationTypeProfileDto>? TypeProfiles { get; init; }
}

internal sealed class FormationTypeProfileDto
{
    public double? LeaderBankLimitDeg { get; init; }
    public double? SlotAileronGain { get; init; }
    public double? StationRecoveryGain { get; init; }
    public double? RecoveryClearanceMeters { get; init; }
}

internal sealed class FormationDto
{
    public string? Id { get; init; }
    public string? Role { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
    public double? DefaultBankLimitDeg { get; init; }
    public bool IsCrossOverCapable { get; init; }
    public bool IsDefensiveCircle { get; init; }
    public int[]? ParentSlot { get; init; }
    public double ReferenceWingSpanM { get; init; }
    public int CloseUpGroupSize { get; init; }
    public FormationSourceDto? Source { get; init; }
    public double[][]? Slots { get; init; }
    public int MaxSlots { get; init; }
    public double[]? ColumnStepM { get; init; }
    public double[]? ScatterM { get; init; }
}

internal sealed class FormationSourceDto
{
    public string? Name { get; init; }
    public string? Url { get; init; }
}

[JsonSerializable(typeof(FormationFile))]
[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
internal partial class FormationJsonContext : JsonSerializerContext;
