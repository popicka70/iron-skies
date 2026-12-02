using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// One desired position in the leader's frame: metres right, back and down.
/// </summary>
public readonly record struct FormationSlot(
    double RightMeters,
    double BackMeters,
    double DownMeters);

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
    {
        Id = id;
        MinimumSeparationMeters = minimumSeparationMeters;
        ReferenceWingSpanMeters = referenceWingSpanMeters;
        CloseUpGroupSize = closeUpGroupSize;
        Slots = slots;
    }

    public string Id { get; }
    public double MinimumSeparationMeters { get; }
    public double ReferenceWingSpanMeters { get; }
    public int CloseUpGroupSize { get; }
    public FormationSlot[] Slots { get; }
}

/// <summary>
/// Validated formation templates loaded from <c>formations.json</c>.
/// </summary>
public sealed class FormationCatalog
{
    private readonly FormationTemplate[] _templates;
    private readonly double _minimumSeparationMeters;

    private FormationCatalog(
        FormationTemplate[] templates,
        double minimumSeparationMeters)
    {
        _templates = templates;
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

        if (file.Version != 1)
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

        return new FormationCatalog(templates, file.MinimumSeparationM);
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

        return new FormationGeometry(
            template.Id,
            _minimumSeparationMeters,
            template.ReferenceWingSpanMeters,
            template.CloseUpGroupSize,
            slots);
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

            return new FormationTemplate(
                id,
                dto.ReferenceWingSpanM,
                slots,
                dto.CloseUpGroupSize,
                maxSlots: null);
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
            scatter: new FormationSlot(scatter[0], 0.0, scatter[2]));
    }

    private static double[] RequireVector(double[]? values, string name)
    {
        if (values is not { Length: 3 } || !AllFinite(values))
        {
            throw new InvalidDataException($"{name} must be [right, back, down].");
        }

        return values;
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

    private readonly struct FormationTemplate
    {
        public FormationTemplate(
            string id,
            double referenceWingSpanMeters,
            FormationSlot[]? slots,
            int closeUpGroupSize,
            int? maxSlots,
            FormationSlot columnStep = default,
            FormationSlot scatter = default)
        {
            Id = id;
            ReferenceWingSpanMeters = referenceWingSpanMeters;
            Slots = slots;
            CloseUpGroupSize = closeUpGroupSize;
            MaxSlots = slots?.Length ?? maxSlots!.Value;
            ColumnStep = columnStep;
            Scatter = scatter;
        }

        public string Id { get; }
        public double ReferenceWingSpanMeters { get; }
        public int CloseUpGroupSize { get; }
        public int MaxSlots { get; }
        public FormationSlot[]? Slots { get; }
        public FormationSlot ColumnStep { get; }
        public FormationSlot Scatter { get; }
    }
}

internal sealed class FormationFile
{
    public int Version { get; init; }
    public double MinimumSeparationM { get; init; }
    public FormationDto[]? Formations { get; init; }
}

internal sealed class FormationDto
{
    public string? Id { get; init; }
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
