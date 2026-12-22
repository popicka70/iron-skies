using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Procedural Canvas2D bottom-center visual caption banner backed by
/// <see cref="AccessibilityAlertBannerModel"/>. Renders structured severity-ordered
/// flight and combat captions (STALL, FIRE, ENGINE OVERHEAT, DAMAGE HIT, LOW FUEL,
/// GEAR TRANSIT, WEP BOOST, FLAPS) using the active <see cref="ColorVisionMode"/>
/// palette and optional high-contrast backdrop without per-frame heap allocations.
/// </summary>
public sealed partial class HudVisualCaptionsPanel : Control
{
    private const float BasePanelHeight = 36.0f;
    private const float HorizontalPaddingPx = 12.0f;
    private const float BadgeGapPx = 8.0f;
    private const float BadgeHeightPx = 22.0f;

    private struct CaptionBadgeCache
    {
        public VisualCaptionKind Kind;
        public AlertSeverity Severity;
        public string Glyph;
        public string Label;
        public float Width;
    }

    private readonly AccessibilityAlertBannerModel _bannerModel = new();
    private readonly CaptionBadgeCache[] _badges = new CaptionBadgeCache[AccessibilityAlertBannerModel.MaxCaptions];
    private Font _font = null!;

    private Color _bgColor = new(0.03f, 0.045f, 0.055f, 0.80f);
    private Color _borderColor = new(0.26f, 0.36f, 0.33f, 0.90f);
    private Color _textColor = new(0.94f, 0.96f, 0.94f);
    private Color _criticalColor = new(0.98f, 0.24f, 0.24f);
    private Color _warningColor = new(0.98f, 0.76f, 0.22f);
    private Color _advisoryColor = new(0.36f, 0.80f, 0.98f);

    private ColorVisionMode _colorVisionMode = ColorVisionMode.Default;
    private bool _hudHighContrast;
    private bool _accessibilityInitialized;
    private string _cachedLanguage = string.Empty;

    private int _badgeCount;
    private int _cachedMask = -1;
    private int _cachedFontSize = -1;
    private float _panelWidth = 220.0f;
    private float _panelHeight = BasePanelHeight;
    private float _cachedScale = -1.0f;
    private Vector2 _cachedViewport = new(-1.0f, -1.0f);

    public int ActiveCount => _bannerModel.ActiveCount;

    /// <summary>Top edge of the strip in canvas pixels, also valid while the strip is hidden.</summary>
    public float TopEdge(float viewportHeight) =>
        HudBottomStack.CaptionTop(viewportHeight, _panelHeight, GameSettings.HudScale);

    public AccessibilityAlertBannerModel Model => _bannerModel;

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        _font = ThemeDB.FallbackFont;
        Size = new Vector2(_panelWidth, _panelHeight);
        Visible = false;
    }

    public void Reset()
    {
        _bannerModel.Reset();
        _badgeCount = 0;
        _cachedMask = -1;
        _cachedScale = -1.0f;
    }

    public bool ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInitialized && _colorVisionMode == mode && _hudHighContrast == highContrast)
        {
            return false;
        }

        _accessibilityInitialized = true;
        _colorVisionMode = mode;
        _hudHighContrast = highContrast;

        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityAlertBannerModel.BackdropAlpha(highContrast, 0.78);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.90, highContrast);

        _bgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _borderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _textColor = highContrast ? new Color(0.99f, 1.00f, 0.99f) : UiAccessibility.ToColor(p.TextPrimary);
        _criticalColor = UiAccessibility.ToColor(p.Danger);
        _warningColor = UiAccessibility.ToColor(p.Caution);
        _advisoryColor = UiAccessibility.ToColor(p.Accent);
        return true;
    }

    public void SyncFrom(
        AircraftSimulator sim,
        HudEngineGaugeModel? engineModel,
        bool damageHitTriggered,
        double deltaSeconds,
        float hudScale,
        float uiTextScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode,
        bool hudHighContrast)
    {
        if (engineModel is not null)
        {
            _bannerModel.UpdateFrom(sim, engineModel, damageHitTriggered, deltaSeconds);
        }
        else
        {
            bool stalling = !sim.Telemetry.OnGround && Math.Abs(sim.Telemetry.AlphaRad) > sim.Definition.AlphaStallRad;
            bool fire = sim.Damage.Fire > 0.15;
            bool gearTransit = sim.GearPosition > 0.05 && sim.GearPosition < 0.95;
            bool flaps = sim.FlapPosition > 0.01;
            _bannerModel.Update(new AccessibilityAlertSignals(
                IsStalling: stalling,
                IsEngineOverheating: false,
                IsOnFire: fire,
                IsLowFuel: false,
                IsGearInTransit: gearTransit,
                AreFlapsDeployed: flaps,
                DamageHitTriggered: damageHitTriggered,
                IsWepBoostActive: false,
                DeltaSeconds: deltaSeconds));
        }

        RefreshPresentation(hudScale, uiTextScale, viewportSize, colorVisionMode, hudHighContrast);
    }

    public void RefreshPresentation(
        float hudScale,
        float uiTextScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode,
        bool hudHighContrast)
    {
        bool paletteChanged = ApplyAccessibility(colorVisionMode, hudHighContrast);
        int fontSize = UiAccessibility.ScaledFontSize(12, uiTextScale);
        int count = _bannerModel.ActiveCount;

        int mask = 0;
        for (int i = 0; i < count; i++)
        {
            mask |= 1 << (int)_bannerModel.GetEntry(i).Kind;
        }

        string activeLanguage = LocalizationService.CurrentLanguage;
        bool layoutChanged = mask != _cachedMask
            || fontSize != _cachedFontSize
            || !string.Equals(activeLanguage, _cachedLanguage, StringComparison.Ordinal);
        if (layoutChanged)
        {
            _cachedMask = mask;
            _cachedFontSize = fontSize;
            _cachedLanguage = activeLanguage;
            _badgeCount = count;
            float charWidth = fontSize * 0.62f;
            float totalWidth = HorizontalPaddingPx * 2.0f;
            for (int i = 0; i < count; i++)
            {
                VisualCaptionEntry entry = _bannerModel.GetEntry(i);
                string glyph = entry.Severity switch
                {
                    AlertSeverity.Critical => "!",
                    AlertSeverity.Warning => "^",
                    _ => "*",
                };
                string label = LocalizedCaptionLabel(entry);
                float w = Mathf.Max(66.0f, (label.Length + 3) * charWidth + 16.0f);
                _badges[i] = new CaptionBadgeCache
                {
                    Kind = entry.Kind,
                    Severity = entry.Severity,
                    Glyph = glyph,
                    Label = label,
                    Width = w,
                };
                totalWidth += w;
                if (i > 0)
                {
                    totalWidth += BadgeGapPx;
                }
            }

            _panelWidth = Mathf.Max(140.0f, totalWidth);
            _panelHeight = Mathf.Max(BasePanelHeight, fontSize + 24.0f);
            Size = new Vector2(_panelWidth, _panelHeight);
            _cachedScale = -1.0f;
        }

        UpdatePlacement(hudScale, viewportSize);

        if ((paletteChanged || layoutChanged) && count > 0)
        {
            QueueRedraw();
        }
    }

    private void UpdatePlacement(float hudScale, Vector2 viewportSize)
    {
        float s = HudBottomStack.ClampScale(hudScale);
        if (Mathf.Abs(s - _cachedScale) < 0.001f && _cachedViewport == viewportSize)
        {
            return;
        }

        _cachedScale = s;
        _cachedViewport = viewportSize;
        Scale = new Vector2(s, s);
        float scaledW = _panelWidth * s;
        Position = new Vector2(
            Mathf.Max(12.0f, (viewportSize.X - scaledW) * 0.5f),
            HudBottomStack.CaptionTop(viewportSize.Y, _panelHeight, s));
    }

    public override void _Draw()
    {
        if (_badgeCount <= 0)
        {
            return;
        }

        Color topAccent = SeverityColor(_bannerModel.HighestSeverity);
        Color border = _hudHighContrast ? topAccent : _borderColor;

        DrawRect(new Rect2(0.0f, 0.0f, _panelWidth, _panelHeight), _bgColor);
        DrawRect(new Rect2(0.0f, 0.0f, _panelWidth, 2.5f), topAccent);
        DrawRect(
            new Rect2(0.5f, 0.5f, _panelWidth - 1.0f, _panelHeight - 1.0f),
            border,
            filled: false,
            width: _hudHighContrast ? 1.5f : 1.0f);

        int fontSize = _cachedFontSize > 0 ? _cachedFontSize : 12;
        float badgeH = Mathf.Max(BadgeHeightPx, fontSize + 10.0f);
        float badgeY = (_panelHeight - badgeH) * 0.5f + 1.0f;
        float cursorX = HorizontalPaddingPx;

        for (int i = 0; i < _badgeCount; i++)
        {
            ref readonly CaptionBadgeCache badge = ref _badges[i];
            Color sevColor = SeverityColor(badge.Severity);
            float fillAlpha = _hudHighContrast ? 0.30f : 0.18f;

            DrawRect(new Rect2(cursorX, badgeY, badge.Width, badgeH),
                new Color(sevColor.R, sevColor.G, sevColor.B, fillAlpha));
            DrawRect(new Rect2(cursorX + 0.5f, badgeY + 0.5f, badge.Width - 1.0f, badgeH - 1.0f),
                sevColor, filled: false, width: 1.25f);

            // Distinct glyph tag on left so severity never relies on colour alone.
            float glyphW = fontSize + 4.0f;
            DrawRect(new Rect2(cursorX + 2.0f, badgeY + 2.0f, glyphW, badgeH - 4.0f), sevColor);
            float textBaseline = badgeY + (badgeH + fontSize) * 0.5f - 2.0f;
            DrawString(_font, new Vector2(cursorX + 2.0f, textBaseline), badge.Glyph,
                HorizontalAlignment.Center, glyphW, fontSize, new Color(0.03f, 0.04f, 0.05f));

            Color labelColor = _hudHighContrast ? _textColor : sevColor;
            DrawString(_font, new Vector2(cursorX + glyphW + 6.0f, textBaseline), badge.Label,
                HorizontalAlignment.Left, badge.Width - glyphW - 8.0f, fontSize, labelColor);

            cursorX += badge.Width + BadgeGapPx;
        }
    }

    private static string LocalizedCaptionLabel(in VisualCaptionEntry entry) => entry.Kind switch
    {
        VisualCaptionKind.Fire => LocalizationService.Tr("caption.fire"),
        VisualCaptionKind.Stall => LocalizationService.Tr("caption.stall"),
        VisualCaptionKind.EngineOverheat => LocalizationService.Tr("caption.engine_overheat"),
        VisualCaptionKind.DamageHit => LocalizationService.Tr("caption.damage_hit"),
        VisualCaptionKind.LowFuel => LocalizationService.Tr("caption.low_fuel"),
        VisualCaptionKind.GearTransit => LocalizationService.Tr("caption.gear_transit"),
        VisualCaptionKind.WepBoost => LocalizationService.Tr("caption.wep_boost"),
        VisualCaptionKind.Flaps => LocalizationService.Tr("caption.flaps"),
        _ => entry.Label,
    };

    private Color SeverityColor(AlertSeverity severity) => severity switch
    {
        AlertSeverity.Critical => _criticalColor,
        AlertSeverity.Warning => _warningColor,
        _ => _advisoryColor,
    };
}
