using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Primary or secondary WW2 bombsight architecture assigned to an airframe (ADR-0030).</summary>
public enum BombsightKind : byte
{
    None = 0,
    NordenM9 = 1,
    RafMk14 = 2,
    RafSabs = 3,
    Lotfe7 = 4,
    Lotfe7K = 5,
    Stuvi5B = 6,
    GoerzGv219 = 7,
    ReflectorDive = 8,
}

/// <summary>Selectable WW2 bomb fuze delay/safety preset (ADR-0030).</summary>
public enum BombFuzeMode : byte
{
    /// <summary>Use the store definition's default <see cref="StoreDefinition.FuzeDelaySeconds"/>.</summary>
    Auto = 0,

    /// <summary>Unarmed/safe: impact registers as an inert kinetic dud with no detonation.</summary>
    Safe = 1,

    /// <summary>Instantaneous nose/impact detonation (0.0 s delay).</summary>
    Instant = 2,

    /// <summary>Short penetration delay (0.12 s, masonry/deck/bridge).</summary>
    ShortDelay = 3,

    /// <summary>Low-level escape delay (4.5 s, masthead/low-level runs).</summary>
    LowLevel = 4,

    /// <summary>Long skip-bombing tail delay (8.0 s, anti-shipping/water ricochet).</summary>
    Skip = 5,
}

/// <summary>Filter restricting normal release commands to internal bay or external racks.</summary>
public enum StationGroupFilter : byte
{
    All = 0,
    InternalBay = 1,
    ExternalRacks = 2,
}

/// <summary>Aerodynamic bombing-run autopilot / talk-on steering mode (ADR-0030).</summary>
public enum BombingAutopilotMode : byte
{
    None = 0,
    LevelHold = 1,
    C1 = 2,
    KurssteuerungK4u = 3,
    PatinPds = 4,
    VirtualPilotPdi = 5,
}

/// <summary>Structural bomb-bay door geometry style (ADR-0030).</summary>
public enum BombBayStyle : byte
{
    None = 0,
    Clamshell = 1,
    RollUp = 2,
    VerticalCells = 3,
    WingCells = 4,
}

/// <summary>Engine-free linear-agnostic sRGB color triple in [0, 1].</summary>
public readonly record struct BombingColor(double R, double G, double B)
{
    public bool IsFinite => double.IsFinite(R) && double.IsFinite(G) && double.IsFinite(B);

    /// <summary>Parses <c>#rrggbb</c> / <c>#rrggbbaa</c> (leading '#' optional) into [0, 1] RGB.</summary>
    public static bool TryParseHex(string? hex, out BombingColor color)
    {
        color = default;
        if (string.IsNullOrWhiteSpace(hex))
        {
            return false;
        }

        ReadOnlySpan<char> span = hex.AsSpan().Trim();
        if (span.Length > 0 && span[0] == '#')
        {
            span = span[1..];
        }

        if (span.Length != 6 && span.Length != 8)
        {
            return false;
        }

        if (!TryHexByte(span[0], span[1], out int r)
            || !TryHexByte(span[2], span[3], out int g)
            || !TryHexByte(span[4], span[5], out int b))
        {
            return false;
        }

        color = new BombingColor(r / 255.0, g / 255.0, b / 255.0);
        return true;
    }

    private static bool TryHexByte(char hi, char lo, out int value)
    {
        value = 0;
        int h = HexNibble(hi);
        int l = HexNibble(lo);
        if (h < 0 || l < 0)
        {
            return false;
        }

        value = (h << 4) | l;
        return true;
    }

    private static int HexNibble(char c) => c switch
    {
        >= '0' and <= '9' => c - '0',
        >= 'a' and <= 'f' => c - 'a' + 10,
        >= 'A' and <= 'F' => c - 'A' + 10,
        _ => -1,
    };
}

/// <summary>Optical bombsight magnification, field of view, and angular dial limits.</summary>
public sealed class BombingOpticsSpec
{
    public double Magnification { get; init; } = 1.0;
    public double FovDeg { get; init; } = 35.0;
    public double MaxForwardDeg { get; init; } = 70.0;
    public double TrailMaxMrad { get; init; } = 230.0;

    public void Validate()
    {
        if (!double.IsFinite(Magnification) || Magnification <= 0.0)
        {
            throw new InvalidDataException("bombing.optics.magnification must be finite and > 0.");
        }

        if (!double.IsFinite(FovDeg) || FovDeg <= 0.0 || FovDeg >= 180.0)
        {
            throw new InvalidDataException("bombing.optics.fovDeg must be in (0, 180).");
        }

        if (!double.IsFinite(MaxForwardDeg) || MaxForwardDeg < 0.0 || MaxForwardDeg > 90.0)
        {
            throw new InvalidDataException("bombing.optics.maxForwardDeg must be in [0, 90].");
        }

        if (!double.IsFinite(TrailMaxMrad) || TrailMaxMrad < 0.0)
        {
            throw new InvalidDataException("bombing.optics.trailMaxMrad must be finite and >= 0.");
        }
    }
}

/// <summary>
/// Bombardier or sight eyepiece station in the aircraft body frame
/// (<c>+X</c> forward, <c>+Y</c> right, <c>+Z</c> down).
/// </summary>
public sealed class BombardierStationSpec
{
    public Vec3 EyeBody { get; init; }
    public Vec3 LookDirBody { get; init; } = new(1.0, 0.0, 0.0);
    public double FreeLookFovDeg { get; init; } = 62.0;
    public Vec3? OpticalFlatBody { get; init; }
    public bool IsGlazedNose { get; init; }
    public bool HasExteriorCutout { get; init; }
    public string Posture { get; init; } = "seated";

    public void Validate()
    {
        if (!EyeBody.IsFinite || !LookDirBody.IsFinite)
        {
            throw new InvalidDataException("bombing.station eyeBody/lookDirBody must be finite.");
        }

        if (OpticalFlatBody.HasValue && !OpticalFlatBody.Value.IsFinite)
        {
            throw new InvalidDataException("bombing.station.opticalFlatBody must be finite.");
        }

        if (!double.IsFinite(FreeLookFovDeg) || FreeLookFovDeg <= 0.0 || FreeLookFovDeg >= 180.0)
        {
            throw new InvalidDataException("bombing.station.freeLookFovDeg must be in (0, 180).");
        }
    }
}

/// <summary>One inner-wing bomb cell cutout descriptor in Godot local coordinates (<c>+X</c> right, <c>+Y</c> up, <c>-Z</c> fwd).</summary>
public sealed class WingCellSpec
{
    public double XLocal { get; init; }
    public double YLocal { get; init; }
    public double ZLocal { get; init; }
    public double Width { get; init; }
    public double Length { get; init; }

    public void Validate(int index)
    {
        if (!double.IsFinite(XLocal) || !double.IsFinite(YLocal) || !double.IsFinite(ZLocal)
            || !double.IsFinite(Width) || !double.IsFinite(Length)
            || Width <= 0.0 || Length <= 0.0)
        {
            throw new InvalidDataException($"bombing.bombBay.wingCells[{index}] has invalid geometry.");
        }
    }
}

/// <summary>
/// Internal bomb-bay geometry, colors, camera, and aerodynamic penalty.
/// Spatial coordinates (<c>ZMin/ZMax/HalfWidth/BottomY/TopY</c>, <c>CameraPosLocal</c>,
/// <c>CameraLookLocal</c>, <c>WingCells</c>) use Godot local axes (<c>+X</c> right, <c>+Y</c> up, <c>-Z</c> fwd).
/// </summary>
public sealed class BombBaySpec
{
    public BombBayStyle Style { get; init; } = BombBayStyle.None;
    public double ZMin { get; init; }
    public double ZMax { get; init; }
    public double HalfWidth { get; init; }
    public double BottomY { get; init; }
    public double TopY { get; init; }
    public bool HasCenterCatwalk { get; init; }
    public string InteriorColorHex { get; init; } = "#405633";
    public string ExteriorColorHex { get; init; } = "#707068";
    public BombingColor InteriorColor { get; init; } = new(0.25, 0.34, 0.20);
    public BombingColor ExteriorColor { get; init; } = new(0.44, 0.44, 0.41);
    public double TransitSeconds { get; init; } = 5.0;
    public double OpenDragAreaM2 { get; init; }
    public double PitchMomentCue { get; init; }
    public Vec3 CameraPosLocal { get; init; }
    public Vec3 CameraLookLocal { get; init; } = new(0.0, -3.0, 0.5);
    public double CameraFovDeg { get; init; } = 64.0;
    public WingCellSpec[] WingCells { get; init; } = Array.Empty<WingCellSpec>();

    public bool HasBay => Style != BombBayStyle.None;

    public void Validate()
    {
        if (!double.IsFinite(ZMin) || !double.IsFinite(ZMax) || !double.IsFinite(HalfWidth)
            || !double.IsFinite(BottomY) || !double.IsFinite(TopY))
        {
            throw new InvalidDataException("bombing.bombBay bounds must be finite.");
        }

        if (HasBay && (ZMax <= ZMin || HalfWidth <= 0.0 || TopY <= BottomY))
        {
            throw new InvalidDataException("bombing.bombBay active bay requires zMax>zMin, halfWidth>0, topY>bottomY.");
        }

        if (!InteriorColor.IsFinite || !ExteriorColor.IsFinite)
        {
            throw new InvalidDataException("bombing.bombBay colors must be finite.");
        }

        if (!double.IsFinite(TransitSeconds) || TransitSeconds < 0.0)
        {
            throw new InvalidDataException("bombing.bombBay.transitSeconds must be finite and >= 0.");
        }

        if (!double.IsFinite(OpenDragAreaM2) || OpenDragAreaM2 < 0.0)
        {
            throw new InvalidDataException("bombing.bombBay.openDragAreaM2 must be finite and >= 0.");
        }

        if (!double.IsFinite(PitchMomentCue))
        {
            throw new InvalidDataException("bombing.bombBay.pitchMomentCue must be finite.");
        }

        if (!CameraPosLocal.IsFinite || !CameraLookLocal.IsFinite)
        {
            throw new InvalidDataException("bombing.bombBay camera vectors must be finite.");
        }

        if (!double.IsFinite(CameraFovDeg) || CameraFovDeg <= 0.0 || CameraFovDeg >= 180.0)
        {
            throw new InvalidDataException("bombing.bombBay.cameraFovDeg must be in (0, 180).");
        }

        for (int i = 0; i < WingCells.Length; i++)
        {
            WingCells[i].Validate(i);
        }
    }
}

/// <summary>Perforated wing dive-brake aerodynamics and optional automatic pull-out (e.g. Ju 88 A-4).</summary>
public sealed class DiveBrakeSpec
{
    public double Cd0Increment { get; init; }
    public double TransitSeconds { get; init; } = 1.5;
    public bool HasAutoPullout { get; init; }
    public bool HasDiveSiren { get; init; }
    public double PulloutG { get; init; } = 4.2;
    public double DefaultReleaseAglM { get; init; } = 600.0;

    public void Validate()
    {
        if (!double.IsFinite(Cd0Increment) || Cd0Increment < 0.0)
        {
            throw new InvalidDataException("bombing.diveBrakes.cd0Increment must be finite and >= 0.");
        }

        if (!double.IsFinite(TransitSeconds) || TransitSeconds < 0.0)
        {
            throw new InvalidDataException("bombing.diveBrakes.transitSeconds must be finite and >= 0.");
        }

        if (!double.IsFinite(PulloutG) || PulloutG < 1.5 || PulloutG > 9.0)
        {
            throw new InvalidDataException("bombing.diveBrakes.pulloutG must be in [1.5, 9.0].");
        }

        if (!double.IsFinite(DefaultReleaseAglM) || DefaultReleaseAglM < 0.0)
        {
            throw new InvalidDataException("bombing.diveBrakes.defaultReleaseAglM must be finite and >= 0.");
        }
    }
}

/// <summary>
/// Per-aircraft bombing systems specification loaded from optional
/// <c>game/assets/aircraft/&lt;id&gt;/bombing.json</c> (ADR-0030). Absent file = legacy behaviour.
/// </summary>
public sealed class BombingSpec
{
    public BombsightKind Sight { get; init; } = BombsightKind.None;
    public BombsightKind SecondarySight { get; init; } = BombsightKind.None;
    public string? SightVariantId { get; init; }
    public string? SecondarySightVariantId { get; init; }
    public BombingOpticsSpec? Optics { get; init; }
    public BombardierStationSpec? Station { get; init; }
    public BombingAutopilotMode Autopilot { get; init; } = BombingAutopilotMode.None;
    public BombBaySpec? BombBay { get; init; }
    public DiveBrakeSpec? DiveBrakes { get; init; }
    public string DefaultApproach { get; init; } = "none";
    public BombFuzeMode DefaultFuze { get; init; } = BombFuzeMode.Auto;
    public string? RackProfile { get; init; }

    public bool HasBombBay => BombBay is { HasBay: true };
    public bool HasDiveBrakes => DiveBrakes is { Cd0Increment: > 0.0 };
    public bool HasDiveSiren => DiveBrakes is { HasDiveSiren: true };

    public void Validate()
    {
        Optics?.Validate();
        Station?.Validate();
        BombBay?.Validate();
        DiveBrakes?.Validate();
    }

    /// <summary>Maps a <see cref="BombFuzeMode"/> to its fixed delay in seconds (or store default for <see cref="BombFuzeMode.Auto"/>).</summary>
    public static double ResolveFuzeDelaySeconds(BombFuzeMode mode, double storeDefaultDelaySeconds) => mode switch
    {
        BombFuzeMode.Auto => DeterministicMath.Max(0.0, storeDefaultDelaySeconds),
        BombFuzeMode.Safe => 0.0,
        BombFuzeMode.Instant => 0.0,
        BombFuzeMode.ShortDelay => 0.12,
        BombFuzeMode.LowLevel => 4.5,
        BombFuzeMode.Skip => 8.0,
        _ => DeterministicMath.Max(0.0, storeDefaultDelaySeconds),
    };
}
