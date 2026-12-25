using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Engine-free JSON loader for per-aircraft <c>bombing.json</c> files using
/// <see cref="System.Text.Json"/> source generation (zero runtime reflection).
/// </summary>
public static class BombingSpecLoader
{
    /// <summary>Loads <c>bombing.json</c> from an aircraft directory; returns <see langword="null"/> if absent.</summary>
    public static BombingSpec? LoadFromDirectory(string directory)
    {
        string path = Path.Combine(directory, "bombing.json");
        if (!File.Exists(path))
        {
            return null;
        }

        return Parse(File.ReadAllText(path));
    }

    /// <summary>Parses a <c>bombing.json</c> payload into a validated <see cref="BombingSpec"/>.</summary>
    public static BombingSpec Parse(string json)
    {
        BombingSpecDto? dto = JsonSerializer.Deserialize(json, BombingSpecJsonContext.Default.BombingSpecDto)
            ?? throw new InvalidDataException("bombing.json is empty.");

        BombingOpticsSpec? optics = dto.Optics is null
            ? null
            : new BombingOpticsSpec
            {
                Magnification = dto.Optics.Magnification,
                FovDeg = dto.Optics.FovDeg,
                MaxForwardDeg = dto.Optics.MaxForwardDeg,
                TrailMaxMrad = dto.Optics.TrailMaxMrad,
            };

        BombardierStationSpec? station = null;
        if (dto.Station is not null)
        {
            station = new BombardierStationSpec
            {
                EyeBody = ParseVec3(dto.Station.EyeBody, "station.eyeBody", required: false, Vec3.Zero),
                LookDirBody = ParseVec3(dto.Station.LookDirBody, "station.lookDirBody", required: false, new Vec3(1.0, 0.0, 0.0)),
                FreeLookFovDeg = dto.Station.FreeLookFovDeg,
                OpticalFlatBody = dto.Station.OpticalFlatBody is null
                    ? null
                    : ParseVec3(dto.Station.OpticalFlatBody, "station.opticalFlatBody", required: true, Vec3.Zero),
                IsGlazedNose = dto.Station.IsGlazedNose,
                HasExteriorCutout = dto.Station.HasExteriorCutout,
                Posture = string.IsNullOrWhiteSpace(dto.Station.Posture) ? "seated" : dto.Station.Posture.Trim(),
            };
        }

        BombBaySpec? bombBay = null;
        if (dto.BombBay is not null)
        {
            BombBayStyle style = ParseBayStyle(dto.BombBay.Style);
            string interiorHex = string.IsNullOrWhiteSpace(dto.BombBay.InteriorColor)
                ? "#405633"
                : dto.BombBay.InteriorColor.Trim();
            string exteriorHex = string.IsNullOrWhiteSpace(dto.BombBay.ExteriorColor)
                ? "#707068"
                : dto.BombBay.ExteriorColor.Trim();
            if (!BombingColor.TryParseHex(interiorHex, out BombingColor interiorColor))
            {
                throw new InvalidDataException($"bombing.bombBay.interiorColor: invalid hex '{interiorHex}'.");
            }
            if (!BombingColor.TryParseHex(exteriorHex, out BombingColor exteriorColor))
            {
                throw new InvalidDataException($"bombing.bombBay.exteriorColor: invalid hex '{exteriorHex}'.");
            }

            WingCellSpec[] wingCells = Array.Empty<WingCellSpec>();
            if (dto.BombBay.WingCells is { Length: > 0 } cellDtos)
            {
                wingCells = new WingCellSpec[cellDtos.Length];
                for (int i = 0; i < cellDtos.Length; i++)
                {
                    WingCellDto c = cellDtos[i];
                    wingCells[i] = new WingCellSpec
                    {
                        XLocal = c.XLocal,
                        YLocal = c.YLocal,
                        ZLocal = c.ZLocal,
                        Width = c.Width,
                        Length = c.Length,
                    };
                }
            }

            bombBay = new BombBaySpec
            {
                Style = style,
                ZMin = dto.BombBay.ZMin,
                ZMax = dto.BombBay.ZMax,
                HalfWidth = dto.BombBay.HalfWidth,
                BottomY = dto.BombBay.BottomY,
                TopY = dto.BombBay.TopY,
                HasCenterCatwalk = dto.BombBay.HasCenterCatwalk,
                InteriorColorHex = interiorHex,
                ExteriorColorHex = exteriorHex,
                InteriorColor = interiorColor,
                ExteriorColor = exteriorColor,
                TransitSeconds = dto.BombBay.TransitSeconds,
                OpenDragAreaM2 = dto.BombBay.OpenDragAreaM2,
                PitchMomentCue = dto.BombBay.PitchMomentCue,
                CameraPosLocal = ParseVec3(dto.BombBay.CameraPosLocal, "bombBay.cameraPosLocal", required: false, Vec3.Zero),
                CameraLookLocal = ParseVec3(dto.BombBay.CameraLookLocal, "bombBay.cameraLookLocal", required: false, new Vec3(0.0, -3.0, 0.5)),
                CameraFovDeg = dto.BombBay.CameraFovDeg,
                WingCells = wingCells,
            };
        }

        DiveBrakeSpec? diveBrakes = dto.DiveBrakes is null
            ? null
            : new DiveBrakeSpec
            {
                Cd0Increment = dto.DiveBrakes.Cd0Increment,
                TransitSeconds = dto.DiveBrakes.TransitSeconds,
                HasAutoPullout = dto.DiveBrakes.HasAutoPullout,
                PulloutG = dto.DiveBrakes.PulloutG,
                DefaultReleaseAglM = dto.DiveBrakes.DefaultReleaseAglM,
                HasDiveSiren = dto.DiveBrakes.HasDiveSiren,
            };

        var spec = new BombingSpec
        {
            Sight = ParseSight(dto.Sight),
            SecondarySight = ParseSight(dto.SecondarySight),
            SightVariantId = string.IsNullOrWhiteSpace(dto.SightVariantId) ? null : dto.SightVariantId.Trim(),
            SecondarySightVariantId = string.IsNullOrWhiteSpace(dto.SecondarySightVariantId) ? null : dto.SecondarySightVariantId.Trim(),
            Optics = optics,
            Station = station,
            Autopilot = ParseAutopilot(dto.Autopilot),
            BombBay = bombBay,
            DiveBrakes = diveBrakes,
            DefaultApproach = string.IsNullOrWhiteSpace(dto.DefaultApproach) ? "none" : dto.DefaultApproach.Trim(),
            DefaultFuze = ParseFuze(dto.DefaultFuze),
            RackProfile = string.IsNullOrWhiteSpace(dto.RackProfile) ? null : dto.RackProfile.Trim(),
        };
        spec.Validate();
        return spec;
    }

    private static Vec3 ParseVec3(double[]? values, string field, bool required, Vec3 fallback)
    {
        if (values is null)
        {
            if (required)
            {
                throw new InvalidDataException($"bombing.{field} must be [x, y, z].");
            }
            return fallback;
        }

        if (values.Length != 3)
        {
            throw new InvalidDataException($"bombing.{field} must have length 3.");
        }

        return new Vec3(values[0], values[1], values[2]);
    }

    private static string Normalize(string raw) =>
        raw.Trim().ToLowerInvariant().Replace("-", "").Replace("_", "").Replace(" ", "");

    private static BombsightKind ParseSight(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return BombsightKind.None;
        }

        return Normalize(raw) switch
        {
            "none" => BombsightKind.None,
            "nordenm9" or "norden" => BombsightKind.NordenM9,
            "rafmk14" or "mk14" => BombsightKind.RafMk14,
            "rafsabs" or "sabs" => BombsightKind.RafSabs,
            "lotfe7" or "lotfe7c" or "lotfe7d" => BombsightKind.Lotfe7,
            "lotfe7k" => BombsightKind.Lotfe7K,
            "stuvi5b" or "stuvi" => BombsightKind.Stuvi5B,
            "goerzgv219" or "gv219" or "gv219d" => BombsightKind.GoerzGv219,
            "reflectordive" or "reflector" => BombsightKind.ReflectorDive,
            _ => throw new InvalidDataException($"bombing: unknown sight '{raw}'."),
        };
    }

    private static BombingAutopilotMode ParseAutopilot(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return BombingAutopilotMode.None;
        }

        return Normalize(raw) switch
        {
            "none" => BombingAutopilotMode.None,
            "levelhold" or "level" => BombingAutopilotMode.LevelHold,
            "c1" => BombingAutopilotMode.C1,
            "kurssteuerungk4u" or "k4u" => BombingAutopilotMode.KurssteuerungK4u,
            "patinpds" or "pds" or "patin" => BombingAutopilotMode.PatinPds,
            "virtualpilotpdi" or "pdi" => BombingAutopilotMode.VirtualPilotPdi,
            _ => throw new InvalidDataException($"bombing: unknown autopilot '{raw}'."),
        };
    }

    private static BombBayStyle ParseBayStyle(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return BombBayStyle.None;
        }

        return Normalize(raw) switch
        {
            "none" => BombBayStyle.None,
            "clamshell" => BombBayStyle.Clamshell,
            "rollup" => BombBayStyle.RollUp,
            "verticalcells" or "vertical" => BombBayStyle.VerticalCells,
            "wingcells" or "wing" => BombBayStyle.WingCells,
            _ => throw new InvalidDataException($"bombing: unknown bombBay.style '{raw}'."),
        };
    }

    private static BombFuzeMode ParseFuze(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return BombFuzeMode.Auto;
        }

        return Normalize(raw) switch
        {
            "auto" => BombFuzeMode.Auto,
            "safe" => BombFuzeMode.Safe,
            "instant" => BombFuzeMode.Instant,
            "shortdelay" or "short" => BombFuzeMode.ShortDelay,
            "lowlevel" or "low" or "lowleveldelay" => BombFuzeMode.LowLevel,
            "skip" or "skiplongdelay" => BombFuzeMode.Skip,
            _ => throw new InvalidDataException($"bombing: unknown defaultFuze '{raw}'."),
        };
    }
}

internal sealed class BombingSpecDto
{
    public string? Sight { get; init; }
    public string? SecondarySight { get; init; }
    public string? SightVariantId { get; init; }
    public string? SecondarySightVariantId { get; init; }
    public BombingOpticsDto? Optics { get; init; }
    public BombardierStationDto? Station { get; init; }
    public string? Autopilot { get; init; }
    public BombBayDto? BombBay { get; init; }
    public DiveBrakeDto? DiveBrakes { get; init; }
    public string? DefaultApproach { get; init; }
    public string? DefaultFuze { get; init; }
    public string? RackProfile { get; init; }
}

internal sealed class BombingOpticsDto
{
    public double Magnification { get; init; } = 1.0;
    public double FovDeg { get; init; } = 35.0;
    public double MaxForwardDeg { get; init; } = 70.0;
    public double TrailMaxMrad { get; init; } = 230.0;
}

internal sealed class BombardierStationDto
{
    public double[]? EyeBody { get; init; }
    public double[]? LookDirBody { get; init; }
    public double FreeLookFovDeg { get; init; } = 62.0;
    public double[]? OpticalFlatBody { get; init; }
    public bool IsGlazedNose { get; init; }
    public bool HasExteriorCutout { get; init; }
    public string? Posture { get; init; }
}

internal sealed class WingCellDto
{
    public double XLocal { get; init; }
    public double YLocal { get; init; }
    public double ZLocal { get; init; }
    public double Width { get; init; }
    public double Length { get; init; }
}

internal sealed class BombBayDto
{
    public string? Style { get; init; }
    public double ZMin { get; init; }
    public double ZMax { get; init; }
    public double HalfWidth { get; init; }
    public double BottomY { get; init; }
    public double TopY { get; init; }
    public bool HasCenterCatwalk { get; init; }
    public string? InteriorColor { get; init; }
    public string? ExteriorColor { get; init; }
    public double TransitSeconds { get; init; } = 5.0;
    public double OpenDragAreaM2 { get; init; }
    public double PitchMomentCue { get; init; }
    public double[]? CameraPosLocal { get; init; }
    public double[]? CameraLookLocal { get; init; }
    public double CameraFovDeg { get; init; } = 64.0;
    public WingCellDto[]? WingCells { get; init; }
}

internal sealed class DiveBrakeDto
{
    public double Cd0Increment { get; init; }
    public double TransitSeconds { get; init; } = 1.5;
    public bool HasAutoPullout { get; init; }
    public double PulloutG { get; init; } = 4.2;
    public double DefaultReleaseAglM { get; init; } = 600.0;
    public bool HasDiveSiren { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(BombingSpecDto))]
internal partial class BombingSpecJsonContext : JsonSerializerContext
{
}
