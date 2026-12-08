using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Supported colour-vision accessibility modes for HUD and menu palettes.
/// </summary>
public enum ColorVisionMode
{
    Default = 0,
    Deuteranopia = 1,
    Protanopia = 2,
    Tritanopia = 3,
}

/// <summary>
/// Engine-free RGBA colour triple plus opacity using pure <c>double</c> channels in [0, 1].
/// </summary>
public readonly record struct AccessibilityRgba(double R, double G, double B, double A)
{
    public AccessibilityRgba WithAlpha(double alpha) =>
        new(R, G, B, DeterministicMath.Clamp(double.IsFinite(alpha) ? alpha : 0.0, 0.0, 1.0));

    public double RelativeLuminance() => 0.2126 * R + 0.7152 * G + 0.0722 * B;

    public double MaxChannelDelta(AccessibilityRgba other)
    {
        double dr = DeterministicMath.Abs(R - other.R);
        double dg = DeterministicMath.Abs(G - other.G);
        double db = DeterministicMath.Abs(B - other.B);
        return DeterministicMath.Max(dr, DeterministicMath.Max(dg, db));
    }

    public double EuclideanDistance(AccessibilityRgba other)
    {
        double dr = R - other.R;
        double dg = G - other.G;
        double db = B - other.B;
        return DeterministicMath.Sqrt(dr * dr + dg * dg + db * db);
    }
}

/// <summary>
/// Complete semantic colour palette for a given <see cref="ColorVisionMode"/>.
/// </summary>
public readonly record struct AccessibilityPalette(
    ColorVisionMode Mode,
    AccessibilityRgba Friendly,
    AccessibilityRgba Hostile,
    AccessibilityRgba Caution,
    AccessibilityRgba Danger,
    AccessibilityRgba Accent,
    AccessibilityRgba TargetReticle,
    AccessibilityRgba Horizon,
    AccessibilityRgba TextPrimary,
    AccessibilityRgba TextMuted,
    AccessibilityRgba PanelBackground,
    AccessibilityRgba PanelBorder,
    AccessibilityRgba FocusHighlight);

/// <summary>
/// Pure deterministic colourblind palette selection, high-contrast backdrop scaling,
/// and UI text-scale clamping without any engine dependencies.
/// </summary>
public static class AccessibilityModel
{
    public const double MinUiTextScale = 0.85;
    public const double MaxUiTextScale = 1.40;
    public const double DefaultUiTextScale = 1.00;
    public const double MinHighContrastBackdropAlpha = 0.92;
    public const double MaxHighContrastBackdropAlpha = 0.98;

    private static readonly AccessibilityPalette DefaultPalette = new(
        Mode: ColorVisionMode.Default,
        Friendly: new AccessibilityRgba(0.32, 0.86, 0.48, 1.00),
        Hostile: new AccessibilityRgba(0.96, 0.34, 0.28, 1.00),
        Caution: new AccessibilityRgba(0.98, 0.76, 0.22, 1.00),
        Danger: new AccessibilityRgba(0.98, 0.24, 0.24, 1.00),
        Accent: new AccessibilityRgba(0.36, 0.80, 0.98, 1.00),
        TargetReticle: new AccessibilityRgba(1.00, 0.85, 0.40, 0.90),
        Horizon: new AccessibilityRgba(0.42, 0.92, 0.66, 1.00),
        TextPrimary: new AccessibilityRgba(0.90, 0.94, 0.88, 1.00),
        TextMuted: new AccessibilityRgba(0.62, 0.70, 0.66, 1.00),
        PanelBackground: new AccessibilityRgba(0.030, 0.045, 0.055, 0.80),
        PanelBorder: new AccessibilityRgba(0.26, 0.36, 0.33, 0.90),
        FocusHighlight: new AccessibilityRgba(0.98, 0.82, 0.32, 1.00));

    // Deuteranopia (M-cone deficient): blue / bright yellow / vivid vermilion / magenta-rose.
    private static readonly AccessibilityPalette DeuteranopiaPalette = new(
        Mode: ColorVisionMode.Deuteranopia,
        Friendly: new AccessibilityRgba(0.24, 0.70, 0.98, 1.00),
        Hostile: new AccessibilityRgba(0.92, 0.24, 0.62, 1.00),
        Caution: new AccessibilityRgba(0.98, 0.88, 0.20, 1.00),
        Danger: new AccessibilityRgba(0.96, 0.38, 0.06, 1.00),
        Accent: new AccessibilityRgba(0.52, 0.88, 1.00, 1.00),
        TargetReticle: new AccessibilityRgba(1.00, 0.92, 0.30, 0.95),
        Horizon: new AccessibilityRgba(0.34, 0.78, 0.98, 1.00),
        TextPrimary: new AccessibilityRgba(0.94, 0.96, 0.98, 1.00),
        TextMuted: new AccessibilityRgba(0.68, 0.74, 0.82, 1.00),
        PanelBackground: new AccessibilityRgba(0.030, 0.045, 0.065, 0.82),
        PanelBorder: new AccessibilityRgba(0.32, 0.50, 0.68, 0.92),
        FocusHighlight: new AccessibilityRgba(0.98, 0.90, 0.26, 1.00));

    // Protanopia (L-cone deficient): cyan-blue / lemon yellow / vivid magenta (bright via B+G).
    private static readonly AccessibilityPalette ProtanopiaPalette = new(
        Mode: ColorVisionMode.Protanopia,
        Friendly: new AccessibilityRgba(0.20, 0.76, 0.98, 1.00),
        Hostile: new AccessibilityRgba(0.96, 0.34, 0.56, 1.00),
        Caution: new AccessibilityRgba(0.96, 0.92, 0.24, 1.00),
        Danger: new AccessibilityRgba(0.94, 0.24, 0.82, 1.00),
        Accent: new AccessibilityRgba(0.48, 0.92, 1.00, 1.00),
        TargetReticle: new AccessibilityRgba(1.00, 0.95, 0.36, 0.95),
        Horizon: new AccessibilityRgba(0.32, 0.84, 0.98, 1.00),
        TextPrimary: new AccessibilityRgba(0.94, 0.96, 0.98, 1.00),
        TextMuted: new AccessibilityRgba(0.68, 0.76, 0.82, 1.00),
        PanelBackground: new AccessibilityRgba(0.030, 0.045, 0.065, 0.82),
        PanelBorder: new AccessibilityRgba(0.30, 0.54, 0.70, 0.92),
        FocusHighlight: new AccessibilityRgba(0.98, 0.92, 0.30, 1.00));

    // Tritanopia (S-cone deficient): teal-cyan / warm coral-peach / vivid crimson.
    private static readonly AccessibilityPalette TritanopiaPalette = new(
        Mode: ColorVisionMode.Tritanopia,
        Friendly: new AccessibilityRgba(0.14, 0.84, 0.80, 1.00),
        Hostile: new AccessibilityRgba(0.94, 0.14, 0.38, 1.00),
        Caution: new AccessibilityRgba(1.00, 0.62, 0.48, 1.00),
        Danger: new AccessibilityRgba(0.98, 0.16, 0.24, 1.00),
        Accent: new AccessibilityRgba(0.34, 0.94, 0.90, 1.00),
        TargetReticle: new AccessibilityRgba(1.00, 0.82, 0.82, 0.95),
        Horizon: new AccessibilityRgba(0.22, 0.88, 0.84, 1.00),
        TextPrimary: new AccessibilityRgba(0.95, 0.95, 0.95, 1.00),
        TextMuted: new AccessibilityRgba(0.66, 0.74, 0.74, 1.00),
        PanelBackground: new AccessibilityRgba(0.035, 0.048, 0.055, 0.82),
        PanelBorder: new AccessibilityRgba(0.24, 0.56, 0.56, 0.92),
        FocusHighlight: new AccessibilityRgba(1.00, 0.70, 0.56, 1.00));

    public static double ClampUiTextScale(double scale) =>
        double.IsFinite(scale)
            ? DeterministicMath.Clamp(scale, MinUiTextScale, MaxUiTextScale)
            : DefaultUiTextScale;

    public static double ComputeBackdropAlpha(double baseAlpha, bool highContrast)
    {
        double clamped = double.IsFinite(baseAlpha)
            ? DeterministicMath.Clamp(baseAlpha, 0.0, 1.0)
            : 0.80;
        if (!highContrast)
        {
            return clamped;
        }

        double boosted = clamped + 0.16;
        return DeterministicMath.Clamp(boosted, MinHighContrastBackdropAlpha, MaxHighContrastBackdropAlpha);
    }

    public static double ComputeBorderAlpha(double baseAlpha, bool highContrast)
    {
        double clamped = double.IsFinite(baseAlpha)
            ? DeterministicMath.Clamp(baseAlpha, 0.0, 1.0)
            : 0.90;
        return highContrast ? 1.0 : clamped;
    }

    public static ColorVisionMode ParseColorVisionMode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return ColorVisionMode.Default;
        }

        string trimmed = raw.Trim();
        if (string.Equals(trimmed, "deuteranopia", StringComparison.OrdinalIgnoreCase))
        {
            return ColorVisionMode.Deuteranopia;
        }

        if (string.Equals(trimmed, "protanopia", StringComparison.OrdinalIgnoreCase))
        {
            return ColorVisionMode.Protanopia;
        }

        if (string.Equals(trimmed, "tritanopia", StringComparison.OrdinalIgnoreCase))
        {
            return ColorVisionMode.Tritanopia;
        }

        return ColorVisionMode.Default;
    }

    public static string ToConfigString(ColorVisionMode mode) => mode switch
    {
        ColorVisionMode.Deuteranopia => "deuteranopia",
        ColorVisionMode.Protanopia => "protanopia",
        ColorVisionMode.Tritanopia => "tritanopia",
        _ => "default",
    };

    public static string DisplayName(ColorVisionMode mode) => mode switch
    {
        ColorVisionMode.Deuteranopia => "Deuteranopia (Red-Green)",
        ColorVisionMode.Protanopia => "Protanopia (Red-Weak)",
        ColorVisionMode.Tritanopia => "Tritanopia (Blue-Yellow)",
        _ => "Default",
    };

    public static AccessibilityPalette PaletteFor(ColorVisionMode mode) => mode switch
    {
        ColorVisionMode.Deuteranopia => DeuteranopiaPalette,
        ColorVisionMode.Protanopia => ProtanopiaPalette,
        ColorVisionMode.Tritanopia => TritanopiaPalette,
        _ => DefaultPalette,
    };
}

/// <summary>Priority severity levels for visual alert captions.</summary>
public enum AlertSeverity
{
    Advisory = 0,
    Warning = 1,
    Critical = 2,
}

/// <summary>Structured visual caption categories emitted during flight.</summary>
public enum VisualCaptionKind
{
    None = 0,
    Fire = 1,
    Stall = 2,
    EngineOverheat = 3,
    DamageHit = 4,
    LowFuel = 5,
    GearTransit = 6,
    WepBoost = 7,
    Flaps = 8,
}

/// <summary>Immutable snapshot entry for one active visual caption.</summary>
public readonly record struct VisualCaptionEntry(
    VisualCaptionKind Kind,
    AlertSeverity Severity,
    string Label,
    double HoldRemainingSeconds);

/// <summary>Pure value-type inputs for updating <see cref="AccessibilityAlertBannerModel"/>.</summary>
public readonly record struct AccessibilityAlertSignals(
    bool IsStalling,
    bool IsEngineOverheating,
    bool IsOnFire,
    bool IsLowFuel,
    bool IsGearInTransit,
    bool AreFlapsDeployed,
    bool DamageHitTriggered,
    bool IsWepBoostActive,
    double DeltaSeconds);

/// <summary>
/// Deterministic, zero-steady-allocation visual caption priority queue and snapshot model.
/// Emits structured short visual captions ordered strictly by severity (<see cref="AlertSeverity"/>)
/// and priority without allocating during steady flight.
/// </summary>
public sealed class AccessibilityAlertBannerModel
{
    public const int MaxCaptions = 8;
    public const double DamageHitHoldSeconds = 2.5;

    public const string FireLabel = "FIRE";
    public const string StallLabel = "STALL";
    public const string EngineOverheatLabel = "ENGINE OVERHEAT";
    public const string DamageHitLabel = "DAMAGE HIT";
    public const string LowFuelLabel = "LOW FUEL";
    public const string GearTransitLabel = "GEAR TRANSIT";
    public const string WepBoostLabel = "WEP BOOST";
    public const string FlapsLabel = "FLAPS";

    private readonly VisualCaptionEntry[] _entries = new VisualCaptionEntry[MaxCaptions];
    private readonly char[] _formatBuffer = new char[160];
    private int _activeCount;
    private int _activeMask;
    private double _damageHitRemainingSeconds;
    private string _formattedBanner = string.Empty;

    public int ActiveCount => _activeCount;
    public AlertSeverity HighestSeverity => _activeCount > 0 ? _entries[0].Severity : AlertSeverity.Advisory;
    public string FormattedBanner => _formattedBanner;

    public VisualCaptionEntry GetEntry(int index)
    {
        if ((uint)index >= (uint)_activeCount)
        {
            return default;
        }

        return _entries[index];
    }

    public static double BackdropAlpha(bool highContrast, double baseAlpha = 0.78) =>
        AccessibilityModel.ComputeBackdropAlpha(baseAlpha, highContrast);

    public void Reset()
    {
        _activeCount = 0;
        _activeMask = 0;
        _damageHitRemainingSeconds = 0.0;
        _formattedBanner = string.Empty;
        Array.Clear(_entries, 0, _entries.Length);
    }

    public void UpdateFrom(
        AircraftSimulator sim,
        HudEngineGaugeModel engineModel,
        bool damageHitTriggered,
        double deltaSeconds)
    {
        ArgumentNullException.ThrowIfNull(sim);
        ArgumentNullException.ThrowIfNull(engineModel);

        bool isStalling = !sim.Telemetry.OnGround
            && DeterministicMath.Abs(sim.Telemetry.AlphaRad) > sim.Definition.AlphaStallRad;
        bool isOverheating = engineModel.IsOverheating;
        bool isOnFire = sim.Damage.Fire > 0.15;
        bool isLowFuel = engineModel.IsLowFuel;
        bool isGearTransit = engineModel.GearState == GearIndicatorState.Transit;
        bool areFlapsDeployed = engineModel.FlapsPercent > 1.0;
        bool isWepBoost = engineModel.IsWep || engineModel.IsBoostActive;

        Update(new AccessibilityAlertSignals(
            IsStalling: isStalling,
            IsEngineOverheating: isOverheating,
            IsOnFire: isOnFire,
            IsLowFuel: isLowFuel,
            IsGearInTransit: isGearTransit,
            AreFlapsDeployed: areFlapsDeployed,
            DamageHitTriggered: damageHitTriggered,
            IsWepBoostActive: isWepBoost,
            DeltaSeconds: deltaSeconds));
    }

    public void Update(in AccessibilityAlertSignals signals)
    {
        double dt = double.IsFinite(signals.DeltaSeconds) && signals.DeltaSeconds > 0.0
            ? signals.DeltaSeconds
            : 0.0;

        if (signals.DamageHitTriggered)
        {
            _damageHitRemainingSeconds = DamageHitHoldSeconds;
        }
        else if (_damageHitRemainingSeconds > 0.0)
        {
            _damageHitRemainingSeconds = DeterministicMath.Max(0.0, _damageHitRemainingSeconds - dt);
        }

        int count = 0;
        int mask = 0;

        // Critical alerts first
        if (signals.IsOnFire)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.Fire, AlertSeverity.Critical, FireLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.Fire;
        }

        if (signals.IsStalling)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.Stall, AlertSeverity.Critical, StallLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.Stall;
        }

        if (signals.IsEngineOverheating)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.EngineOverheat, AlertSeverity.Critical, EngineOverheatLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.EngineOverheat;
        }

        if (_damageHitRemainingSeconds > 0.0)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.DamageHit, AlertSeverity.Critical, DamageHitLabel, _damageHitRemainingSeconds);
            mask |= 1 << (int)VisualCaptionKind.DamageHit;
        }

        // Warning alerts second
        if (signals.IsLowFuel)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.LowFuel, AlertSeverity.Warning, LowFuelLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.LowFuel;
        }

        if (signals.IsGearInTransit)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.GearTransit, AlertSeverity.Warning, GearTransitLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.GearTransit;
        }

        // Advisory alerts third
        if (signals.IsWepBoostActive)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.WepBoost, AlertSeverity.Advisory, WepBoostLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.WepBoost;
        }

        if (signals.AreFlapsDeployed)
        {
            _entries[count++] = new VisualCaptionEntry(VisualCaptionKind.Flaps, AlertSeverity.Advisory, FlapsLabel, 0.0);
            mask |= 1 << (int)VisualCaptionKind.Flaps;
        }

        for (int i = count; i < _activeCount; i++)
        {
            _entries[i] = default;
        }

        _activeCount = count;

        if (mask != _activeMask)
        {
            _activeMask = mask;
            _formattedBanner = BuildFormattedBanner(count);
        }
    }

    private string BuildFormattedBanner(int count)
    {
        if (count <= 0)
        {
            return string.Empty;
        }

        if (count == 1)
        {
            return _entries[0].Label;
        }

        int pos = 0;
        for (int i = 0; i < count; i++)
        {
            if (i > 0)
            {
                pos = AppendText(_formatBuffer, pos, "  ·  ");
            }

            pos = AppendText(_formatBuffer, pos, _entries[i].Label);
        }

        return new string(_formatBuffer, 0, pos);
    }

    private static int AppendText(char[] dest, int pos, string text)
    {
        int available = dest.Length - pos;
        int len = text.Length < available ? text.Length : available;
        for (int i = 0; i < len; i++)
        {
            dest[pos + i] = text[i];
        }

        return pos + len;
    }
}
