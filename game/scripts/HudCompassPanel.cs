using System;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Top-center procedural Canvas2D aviation heading tape HUD panel.
/// Renders scrollable <c>5°</c>/<c>10°</c> heading ticks, cardinal/intercardinal and
/// <c>30°</c> labels, a center lubber line with cached <c>000°</c>..<c>359°</c> digital
/// readout, and a home-airfield bearing bug with zero per-frame heap allocations.
/// </summary>
public sealed partial class HudCompassPanel : Control
{
    private const float PanelWidth = 324.0f;
    private const float PanelHeight = 56.0f;
    private const float TopMarginPx = 12.0f;
    private const float TapeLeft = 16.0f;
    private const float TapeRight = PanelWidth - 16.0f;
    private const float TapeHalfSpanDeg = 45.0f;
    private const float TapeCenterX = PanelWidth * 0.5f;
    private const float PxPerDeg = (TapeRight - TapeLeft) * 0.5f / TapeHalfSpanDeg;

    private readonly HudCompassModel _model = new();
    private Font _font = null!;

    private Color _bgColor = new(0.03f, 0.045f, 0.055f, 0.80f);
    private Color _boxBgColor = new(0.025f, 0.035f, 0.045f, 0.94f);
    private Color _borderColor = new(0.26f, 0.36f, 0.33f, 0.90f);
    private Color _tickColor = new(0.76f, 0.84f, 0.78f, 0.90f);
    private Color _minorTickColor = new(0.56f, 0.65f, 0.60f, 0.72f);
    private Color _textColor = new(0.92f, 0.96f, 0.90f);
    private Color _mutedColor = new(0.72f, 0.80f, 0.75f);
    private Color _cardinalColor = new(0.98f, 0.88f, 0.42f);
    private Color _lubberColor = new(0.98f, 0.88f, 0.42f);
    private Color _homeBugColor = new(0.36f, 0.86f, 0.56f);

    private ColorVisionMode _colorVisionMode = ColorVisionMode.Default;
    private bool _hudHighContrast;
    private bool _accessibilityInitialized;

    private bool _hasSnapshot;
    private int _qHeadingFifths = int.MinValue;
    private int _qHomeHalves = int.MinValue;
    private bool _qHasHome;
    private float _cachedScale = -1.0f;
    private Vector2 _cachedViewport = new(-1.0f, -1.0f);

    private static readonly Vector2[] LubberPoints = new Vector2[3];
    private static readonly Vector2[] BugPoints = new Vector2[4];
    private static readonly Vector2[] ChevronPoints = new Vector2[3];

    public HudCompassModel Model => _model;

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        _font = ThemeDB.FallbackFont;
        Size = new Vector2(PanelWidth, PanelHeight);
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
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.78, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.90, highContrast);

        _bgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _boxBgColor = new Color(_bgColor.R * 0.82f, _bgColor.G * 0.82f, _bgColor.B * 0.82f, highContrast ? 0.98f : 0.92f);
        _borderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _textColor = highContrast ? new Color(0.99f, 1.00f, 0.99f) : UiAccessibility.ToColor(p.TextPrimary);
        _mutedColor = highContrast ? new Color(0.88f, 0.92f, 0.88f) : UiAccessibility.ToColor(p.TextMuted, 0.95f);
        _tickColor = highContrast ? new Color(0.95f, 0.98f, 0.95f) : UiAccessibility.ToColor(p.TextPrimary, 0.86f);
        _minorTickColor = highContrast ? new Color(0.76f, 0.82f, 0.78f) : UiAccessibility.ToColor(p.TextMuted, 0.68f);
        _cardinalColor = UiAccessibility.ToColor(p.TargetReticle);
        _lubberColor = UiAccessibility.ToColor(p.TargetReticle);
        _homeBugColor = UiAccessibility.ToColor(p.Friendly);
        return true;
    }

    public void SyncFrom(
        double headingDegrees,
        double? homeBearingDegrees,
        float hudScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode = ColorVisionMode.Default,
        bool hudHighContrast = false)
    {
        bool paletteDirty = ApplyAccessibility(colorVisionMode, hudHighContrast);
        UpdatePlacement(hudScale, viewportSize);

        double wrappedHeading = HudCompassModel.WrapDegrees(headingDegrees);
        int qHeading = (int)Math.Round(wrappedHeading * 5.0);
        bool hasHome = homeBearingDegrees is double hb && double.IsFinite(hb);
        int qHome = hasHome
            ? (int)Math.Round(HudCompassModel.WrapDegrees(homeBearingDegrees!.Value) * 2.0)
            : int.MinValue;

        if (!paletteDirty
            && _hasSnapshot
            && qHeading == _qHeadingFifths
            && hasHome == _qHasHome
            && qHome == _qHomeHalves)
        {
            return;
        }

        _hasSnapshot = true;
        _qHeadingFifths = qHeading;
        _qHasHome = hasHome;
        _qHomeHalves = qHome;

        _model.Update(wrappedHeading, homeBearingDegrees, TapeHalfSpanDeg);
        QueueRedraw();
    }

    public void RefreshPresentation(
        float hudScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode,
        bool hudHighContrast)
    {
        bool paletteDirty = ApplyAccessibility(colorVisionMode, hudHighContrast);
        UpdatePlacement(hudScale, viewportSize);
        if (paletteDirty)
        {
            QueueRedraw();
        }
    }

    public override void _Draw()
    {
        if (!_hasSnapshot || _font is null)
        {
            return;
        }

        // Main heading tape strip.
        const float stripTop = 16.0f;
        const float stripHeight = 38.0f;
        DrawRect(new Rect2(0.0f, stripTop, PanelWidth, stripHeight), _bgColor);
        DrawRect(
            new Rect2(0.5f, stripTop + 0.5f, PanelWidth - 1.0f, stripHeight - 1.0f),
            _borderColor,
            filled: false,
            width: _hudHighContrast ? 1.5f : 1.0f);

        // Scrollable 5°/10° ticks and labels.
        ReadOnlySpan<CompassTick> ticks = _model.VisibleTicks;
        for (int i = 0; i < ticks.Length; i++)
        {
            CompassTick tick = ticks[i];
            float x = TapeCenterX + (float)tick.DeltaDegrees * PxPerDeg;
            if (x < TapeLeft || x > TapeRight)
            {
                continue;
            }

            float tickLen = tick.IsMajor ? 9.0f : 5.0f;
            Color tickCol = tick.IsCardinalOrIntercardinal
                ? _cardinalColor
                : tick.IsMajor ? _tickColor : _minorTickColor;
            DrawLine(
                new Vector2(x, stripTop + 2.0f),
                new Vector2(x, stripTop + 2.0f + tickLen),
                tickCol,
                tick.IsMajor ? 1.5f : 1.0f);

            if (tick.Label is not null)
            {
                Color labelCol = tick.IsCardinalOrIntercardinal ? _cardinalColor : _textColor;
                int fontSize = tick.IsCardinalOrIntercardinal ? 12 : 10;
                DrawString(
                    _font,
                    new Vector2(x - 16.0f, stripTop + 27.0f),
                    tick.Label,
                    HorizontalAlignment.Center,
                    32.0f,
                    fontSize,
                    labelCol);
            }
        }

        // Home-airfield bearing bug on the tape.
        if (_model.HasHomeBearing)
        {
            if (_model.HomeBearingClampedLeft)
            {
                ChevronPoints[0] = new Vector2(TapeLeft - 8.0f, stripTop + 18.0f);
                ChevronPoints[1] = new Vector2(TapeLeft - 2.0f, stripTop + 13.0f);
                ChevronPoints[2] = new Vector2(TapeLeft - 2.0f, stripTop + 23.0f);
                DrawColoredPolygon(ChevronPoints, _homeBugColor);
            }
            else if (_model.HomeBearingClampedRight)
            {
                ChevronPoints[0] = new Vector2(TapeRight + 8.0f, stripTop + 18.0f);
                ChevronPoints[1] = new Vector2(TapeRight + 2.0f, stripTop + 13.0f);
                ChevronPoints[2] = new Vector2(TapeRight + 2.0f, stripTop + 23.0f);
                DrawColoredPolygon(ChevronPoints, _homeBugColor);
            }
            else
            {
                float bx = TapeCenterX + (float)_model.HomeBearingDeltaDegrees * PxPerDeg;
                float by = stripTop + 4.0f;
                BugPoints[0] = new Vector2(bx, by - 4.0f);
                BugPoints[1] = new Vector2(bx + 4.5f, by);
                BugPoints[2] = new Vector2(bx, by + 4.5f);
                BugPoints[3] = new Vector2(bx - 4.5f, by);
                DrawColoredPolygon(BugPoints, _homeBugColor);
            }

            // Compact home-bearing numeric badge on top-right edge of the panel.
            const float homeBoxW = 54.0f;
            const float homeBoxH = 14.0f;
            float homeBoxX = PanelWidth - homeBoxW;
            DrawRect(new Rect2(homeBoxX, 1.0f, homeBoxW, homeBoxH), _boxBgColor);
            DrawRect(
                new Rect2(homeBoxX + 0.5f, 1.5f, homeBoxW - 1.0f, homeBoxH - 1.0f),
                _homeBugColor,
                filled: false,
                width: 1.0f);
            DrawString(
                _font,
                new Vector2(homeBoxX + 2.0f, 11.5f),
                "H",
                HorizontalAlignment.Left,
                14.0f,
                9,
                _homeBugColor);
            DrawString(
                _font,
                new Vector2(homeBoxX + 12.0f, 11.5f),
                _model.HomeBearingText,
                HorizontalAlignment.Right,
                homeBoxW - 15.0f,
                9,
                _textColor);
        }

        // Center lubber line + digital heading box.
        DrawLine(
            new Vector2(TapeCenterX, stripTop + 1.0f),
            new Vector2(TapeCenterX, stripTop + stripHeight - 2.0f),
            _lubberColor,
            1.4f);

        const float boxW = 54.0f;
        const float boxH = 17.0f;
        float boxX = TapeCenterX - boxW * 0.5f;
        DrawRect(new Rect2(boxX, 0.0f, boxW, boxH), _boxBgColor);
        DrawRect(
            new Rect2(boxX + 0.5f, 0.5f, boxW - 1.0f, boxH - 1.0f),
            _lubberColor,
            filled: false,
            width: _hudHighContrast ? 1.5f : 1.0f);
        DrawString(
            _font,
            new Vector2(boxX, 13.0f),
            _model.HeadingText,
            HorizontalAlignment.Center,
            boxW,
            12,
            _textColor);

        LubberPoints[0] = new Vector2(TapeCenterX - 4.5f, boxH);
        LubberPoints[1] = new Vector2(TapeCenterX + 4.5f, boxH);
        LubberPoints[2] = new Vector2(TapeCenterX, boxH + 5.0f);
        DrawColoredPolygon(LubberPoints, _lubberColor);
    }

    private void UpdatePlacement(float hudScale, Vector2 viewportSize)
    {
        float s = Mathf.Clamp(hudScale, 0.8f, 1.6f);
        if (Mathf.Abs(s - _cachedScale) < 0.001f && _cachedViewport == viewportSize)
        {
            return;
        }

        _cachedScale = s;
        _cachedViewport = viewportSize;
        Scale = new Vector2(s, s);
        Position = new Vector2(
            Mathf.Max(8.0f, (viewportSize.X - PanelWidth * s) * 0.5f),
            TopMarginPx);
    }
}
