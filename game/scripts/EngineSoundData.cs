using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.Game;

internal sealed class EngineSoundData
{
    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
    };

    public required string Layout { get; init; }
    public int Cylinders { get; init; }
    public double DisplacementL { get; init; }
    public int[]? FiringOrder { get; init; }
    public double[]? FiringIntervalsDeg { get; init; }
    public string Exhaust { get; init; } = "";
    public int OutletCount { get; init; }
    public double OutletDiameterM { get; init; }
    public string? OutletNote { get; init; }
    public double PropRatio { get; init; }
    public int Blades { get; init; }
    public double DiameterM { get; init; }
    public string BoostDrive { get; init; } = "";
    public int BoostStages { get; init; }
    public double[] BoostRatios { get; init; } = [];
    public int BoostVanes { get; init; }
    public double ShiftM { get; init; }
    public double TurboMaxRpm { get; init; }
    public int CompressorStages { get; init; }
    public int TurbineStages { get; init; }
    public int CompressorBlades { get; init; }
    public int TurbineBlades { get; init; }
    public bool IsJet => Layout == "jet";
    public bool IsRocket => Layout == "rocket";
    public bool IsDirectThrust => IsJet || IsRocket;

    public static EngineSoundData?[] Parse(string json, int engineCount)
    {
        using var document = JsonDocument.Parse(json);
        var result = new EngineSoundData?[engineCount];
        if (!document.RootElement.TryGetProperty("engineSound", out var block))
            return result;

        if (block.ValueKind != JsonValueKind.Array)
        {
            Array.Fill(result, Read(block));
        }
        else
        {
            if (block.GetArrayLength() != engineCount)
                throw new InvalidDataException("Audio engine count differs from the simulator.");
            int index = 0;
            foreach (var engine in block.EnumerateArray())
                result[index++] = engine.ValueKind == JsonValueKind.Null ? null : Read(engine);
        }

        return result;
    }

    private static EngineSoundData Read(JsonElement block)
    {
        var data = block.Deserialize<EngineSoundData>(Options)
            ?? throw new InvalidDataException("engineSound must be an object.");
        data.Validate();
        return data;
    }

    private void Validate()
    {
        int expected = Layout switch
        {
            "v12" => 12, "h24" => 24, "radial5" => 5, "radial9" => 9, "rotary9" => 9,
            "radial14" => 14, "radial18" => 18, "inline" => Cylinders, "jet" or "rocket" => 0, _ => -1,
        };
        if (IsJet)
        {
            if (Cylinders != 0 || CompressorStages <= 0 || TurbineStages <= 0
                || CompressorBlades is < 1 or > 150 || TurbineBlades is < 1 or > 150)
                throw new InvalidDataException("Invalid jet stage or blade count.");
            return;
        }
        if (IsRocket)
        {
            if (Cylinders != 0)
                throw new InvalidDataException("Rocket layout must declare cylinders = 0.");
            return;
        }

        if (Cylinders != expected || Cylinders is < 1 or > 24
            || !(DisplacementL is > 0 and <= 100) || !(PropRatio is > 0 and <= 1)
            || Blades is < 2 or > 8 || !(DiameterM is >= 0 and <= 8)
            || Exhaust is not ("stubs" or "collector" or "dampers" or "turbo"))
            throw new InvalidDataException("Invalid piston layout, displacement, exhaust or propeller.");

        // Older profiles have no outlet geometry and retain the original piston voice.
        if ((OutletCount != 0 || OutletDiameterM != 0)
            && (OutletCount is < 1 or > 24 || !(OutletDiameterM is >= 0.015 and <= 0.30)))
            throw new InvalidDataException("Invalid exhaust outlet count or equivalent diameter.");

        if (FiringOrder is { } order)
        {
            int seen = 0;
            if (order.Length != Cylinders)
                throw new InvalidDataException("Firing order must contain every cylinder.");
            foreach (int id in order)
            {
                if (id < 1 || id > Cylinders || (seen & (1 << id)) != 0)
                    throw new InvalidDataException("Firing order must contain each cylinder once.");
                seen |= 1 << id;
            }
        }
        if (FiringIntervalsDeg is { } intervals)
        {
            double sum = 0;
            foreach (double interval in intervals)
            {
                if (!(interval >= 0))
                    throw new InvalidDataException("Firing intervals cannot be negative.");
                sum += interval;
            }
            if (intervals.Length != Cylinders || Math.Abs(sum - 720) > 0.01)
                throw new InvalidDataException("Firing intervals must span one 720 degree cycle.");
        }
        bool validBoost = BoostDrive switch
        {
            "" => BoostRatios is { Length: 0 } && BoostStages == 0,
            "gear" => BoostRatios is { Length: 1 or 2 } && (BoostRatios.Length == 1 || ShiftM > 0),
            "fluid" => BoostRatios is { Length: 2 },
            _ => false,
        };
        if (!validBoost || TurboMaxRpm is < 0 or > 60_000
            || ((BoostDrive != "" || TurboMaxRpm > 0) && BoostVanes is < 1 or > 40)
            || (BoostDrive != "" && BoostStages is < 1 or > 3))
            throw new InvalidDataException("Invalid boost drive, stages or vane count.");
        foreach (double ratio in BoostRatios)
        {
            if (!(ratio is > 0 and <= 20))
                throw new InvalidDataException("Invalid impeller-to-crank ratio.");
        }
    }
}
