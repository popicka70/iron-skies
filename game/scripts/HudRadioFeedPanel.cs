using System;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>Accent category for a WW2 VHF tactical radio subtitle entry.</summary>
public enum RadioFeedAccent : byte
{
    Advisory = 0,
    Warning = 1,
    Objective = 2,
    Pilot = 3,
}

/// <summary>
/// Procedural Canvas2D top-center WW2 VHF tactical radio subtitle strip positioned cleanly
/// below <see cref="HudCompassPanel"/> (Spec 0147). Displays up to 2 stacked recent radio
/// transmissions with smooth tail fade-out, full <see cref="ColorVisionMode"/> &amp;
/// <see cref="GameSettings.HudHighContrast"/> support, zero interference with
/// <see cref="HudBottomStack"/> / status toasts, and zero per-frame heap allocations.
/// </summary>
public sealed partial class HudRadioFeedPanel : Control
{
    public const int MaxEntries = 2;
    public const double DefaultDurationSeconds = 9.5;
    private const double FadeOutSeconds = 1.5;
    private const float CompassTopPx = 12.0f;
    private const float CompassHeightPx = 56.0f;
    private const float CompassGapPx = 8.0f;
    private const float RowGapPx = 4.0f;
    private const float PadXPx = 10.0f;
    private const float PadYPx = 5.0f;
    private const float MaxPanelWidthPx = 940.0f;

    private struct RadioEntry
    {
        public bool Active;
        public string Tag;
        public string Text;
        public RadioFeedAccent Accent;
        public double RemainingSeconds;
        public float WidthPx;
    }

    private readonly RadioEntry[] _entries = new RadioEntry[MaxEntries];
    private Font _font = null!;

    private Color _bgColor = new(0.03f, 0.045f, 0.055f, 0.80f);
    private Color _borderColor = new(0.26f, 0.36f, 0.33f, 0.88f);
    private Color _textColor = new(0.95f, 0.96f, 0.93f);
    private Color _advisoryColor = new(0.96f, 0.78f, 0.34f);
    private Color _warningColor = new(0.98f, 0.36f, 0.28f);
    private Color _objectiveColor = new(0.36f, 0.86f, 0.74f);
    private Color _pilotColor = new(0.68f, 0.80f, 0.92f);

    private ColorVisionMode _colorVisionMode = ColorVisionMode.Default;
    private bool _hudHighContrast;
    private bool _accessibilityInitialized;

    private int _activeCount;
    private int _cachedFontSize = 13;
    private float _rowHeightPx = 26.0f;
    private float _panelWidthPx = 420.0f;
    private float _panelHeightPx = 26.0f;
    private float _cachedHudScale = -1.0f;
    private float _cachedTextScale = -1.0f;
    private Vector2 _cachedViewport = new(-1.0f, -1.0f);

    public int ActiveCount => _activeCount;

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        _font = ThemeDB.FallbackFont;
        Visible = false;
    }

    public void Clear()
    {
        for (int i = 0; i < MaxEntries; i++) _entries[i] = default;
        _activeCount = 0;
        Visible = false;
    }

    public bool ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInitialized && _colorVisionMode == mode && _hudHighContrast == highContrast)
            return false;

        _accessibilityInitialized = true;
        _colorVisionMode = mode;
        _hudHighContrast = highContrast;

        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.80, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.88, highContrast);

        _bgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _borderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _textColor = highContrast ? new Color(0.99f, 1.00f, 0.99f) : UiAccessibility.ToColor(p.TextPrimary);
        _advisoryColor = UiAccessibility.ToColor(p.Caution);
        _warningColor = UiAccessibility.ToColor(p.Danger);
        _objectiveColor = UiAccessibility.ToColor(p.Friendly);
        _pilotColor = UiAccessibility.ToColor(p.Accent);
        return true;
    }

    public void PushMessage(
        string channelTag,
        string text,
        RadioFeedAccent accent = RadioFeedAccent.Advisory,
        double durationSeconds = DefaultDurationSeconds)
    {
        if (string.IsNullOrWhiteSpace(text)) return;

        string cleanTag = string.IsNullOrWhiteSpace(channelTag) ? "VHF" : channelTag.Trim();
        string cleanText = text.Trim();
        double dur = double.IsFinite(durationSeconds) && durationSeconds > 1.0
            ? durationSeconds
            : DefaultDurationSeconds;

        // Shift older entry up so the newest radio transmission always reads on the bottom row.
        if (_activeCount >= MaxEntries)
        {
            for (int i = 0; i < MaxEntries - 1; i++) _entries[i] = _entries[i + 1];
            _activeCount = MaxEntries - 1;
        }

        _entries[_activeCount++] = new RadioEntry
        {
            Active = true,
            Tag = cleanTag,
            Text = cleanText,
            Accent = accent,
            RemainingSeconds = dur,
            WidthPx = 0.0f,
        };

        RecomputeLayout(_cachedHudScale > 0.0f ? _cachedHudScale : GameSettings.HudScale,
            _cachedTextScale > 0.0f ? _cachedTextScale : GameSettings.UiTextScale,
            _cachedViewport.X > 0.0f ? _cachedViewport : GetViewport().GetVisibleRect().Size);
        QueueRedraw();
    }

    public void Tick(
        double deltaSeconds,
        bool canShow,
        float hudScale,
        float uiTextScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode,
        bool hudHighContrast)
    {
        bool paletteDirty = ApplyAccessibility(colorVisionMode, hudHighContrast);
        bool scaleDirty = Mathf.Abs(HudBottomStack.ClampScale(hudScale) - _cachedHudScale) >= 0.001f
            || Mathf.Abs(uiTextScale - _cachedTextScale) >= 0.001f
            || _cachedViewport != viewportSize;

        if (_activeCount <= 0)
        {
            if (Visible) Visible = false;
            return;
        }

        bool needsRedraw = paletteDirty || scaleDirty;
        bool expiredAny = false;
        if (deltaSeconds > 0.0)
        {
            for (int i = 0; i < _activeCount; i++)
            {
                double prev = _entries[i].RemainingSeconds;
                double next = prev - deltaSeconds;
                _entries[i].RemainingSeconds = next;
                if (next <= 0.0)
                {
                    expiredAny = true;
                }
                else if (next < FadeOutSeconds || prev < FadeOutSeconds)
                {
                    needsRedraw = true;
                }
            }

            if (expiredAny)
            {
                int write = 0;
                for (int i = 0; i < _activeCount; i++)
                {
                    if (_entries[i].RemainingSeconds > 0.0) _entries[write++] = _entries[i];
                }
                for (int i = write; i < MaxEntries; i++) _entries[i] = default;
                _activeCount = write;
                needsRedraw = true;
            }
        }

        if (_activeCount <= 0)
        {
            Visible = false;
            return;
        }

        if (scaleDirty || expiredAny)
        {
            RecomputeLayout(hudScale, uiTextScale, viewportSize);
        }

        Visible = canShow;
        if (canShow && needsRedraw)
        {
            QueueRedraw();
        }
    }

    public void RefreshPresentation(
        float hudScale,
        float uiTextScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode,
        bool hudHighContrast)
    {
        ApplyAccessibility(colorVisionMode, hudHighContrast);
        if (_activeCount > 0)
        {
            RecomputeLayout(hudScale, uiTextScale, viewportSize);
            QueueRedraw();
        }
    }

    private void RecomputeLayout(float hudScale, float uiTextScale, Vector2 viewportSize)
    {
        float s = HudBottomStack.ClampScale(hudScale);
        _cachedHudScale = s;
        _cachedTextScale = uiTextScale;
        _cachedViewport = viewportSize;
        _cachedFontSize = UiAccessibility.ScaledFontSize(13, uiTextScale);
        _rowHeightPx = Mathf.Max(26.0f, _cachedFontSize + PadYPx * 2.0f + 4.0f);

        float maxAllowedW = Mathf.Clamp(viewportSize.X - 48.0f, 260.0f, MaxPanelWidthPx);
        float maxRowW = 260.0f;
        Font? f = _font ?? ThemeDB.FallbackFont;
        for (int i = 0; i < _activeCount; i++)
        {
            float tagW = MeasureTextWidth(f, _entries[i].Tag, Math.Max(10, _cachedFontSize - 2)) + 14.0f;
            float msgW = MeasureTextWidth(f, _entries[i].Text, _cachedFontSize);
            float rowW = Mathf.Min(maxAllowedW, PadXPx * 2.0f + 6.0f + tagW + 8.0f + msgW + 6.0f);
            _entries[i].WidthPx = rowW;
            if (rowW > maxRowW) maxRowW = rowW;
        }

        _panelWidthPx = maxRowW;
        _panelHeightPx = _activeCount * _rowHeightPx + Math.Max(0, _activeCount - 1) * RowGapPx;
        Size = new Vector2(_panelWidthPx, _panelHeightPx);
        float topY = CompassTopPx + CompassHeightPx * s + CompassGapPx;
        Position = new Vector2(Mathf.Max(12.0f, (viewportSize.X - _panelWidthPx) * 0.5f), topY);
    }

    private static float MeasureTextWidth(Font? font, string text, int fontSize)
    {
        if (string.IsNullOrEmpty(text)) return 0.0f;
        if (font is not null)
        {
            Vector2 sz = font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, fontSize);
            if (sz.X > 1.0f) return sz.X;
        }

        return text.Length * fontSize * 0.58f;
    }

    public override void _Draw()
    {
        if (_activeCount <= 0 || _font is null) return;

        int fontSize = _cachedFontSize;
        int tagFontSize = Math.Max(10, fontSize - 2);
        float y = 0.0f;
        for (int i = 0; i < _activeCount; i++)
        {
            ref readonly RadioEntry e = ref _entries[i];
            float alpha = e.RemainingSeconds < FadeOutSeconds
                ? Mathf.Clamp((float)(e.RemainingSeconds / FadeOutSeconds), 0.0f, 1.0f)
                : 1.0f;
            float rowW = e.WidthPx > 0.0f ? e.WidthPx : _panelWidthPx;
            float x = (_panelWidthPx - rowW) * 0.5f;

            Color accent = AccentColor(e.Accent);
            Color bg = new(_bgColor.R, _bgColor.G, _bgColor.B, _bgColor.A * alpha);
            Color border = _hudHighContrast
                ? new Color(accent.R, accent.G, accent.B, alpha)
                : new Color(_borderColor.R, _borderColor.G, _borderColor.B, _borderColor.A * alpha);
            Color accentA = new(accent.R, accent.G, accent.B, alpha);
            Color textCol = new(_textColor.R, _textColor.G, _textColor.B, alpha);

            DrawRect(new Rect2(x, y, rowW, _rowHeightPx), bg);
            DrawRect(new Rect2(x, y, 3.0f, _rowHeightPx), accentA);
            DrawRect(new Rect2(x + 0.5f, y + 0.5f, rowW - 1.0f, _rowHeightPx - 1.0f),
                border, filled: false, width: _hudHighContrast ? 1.5f : 1.0f);

            float tagW = MeasureTextWidth(_font, e.Tag, tagFontSize) + 12.0f;
            float tagH = _rowHeightPx - 8.0f;
            float tagX = x + PadXPx;
            float tagY = y + 4.0f;
            DrawRect(new Rect2(tagX, tagY, tagW, tagH), new Color(accent.R, accent.G, accent.B, 0.22f * alpha));
            DrawRect(new Rect2(tagX + 0.5f, tagY + 0.5f, tagW - 1.0f, tagH - 1.0f), accentA, filled: false, width: 1.0f);

            float tagBase = tagY + (tagH + tagFontSize) * 0.5f - 2.0f;
            DrawString(_font, new Vector2(tagX, tagBase), e.Tag, HorizontalAlignment.Center, tagW, tagFontSize, accentA);

            float msgX = tagX + tagW + 8.0f;
            float msgMaxW = Mathf.Max(40.0f, x + rowW - PadXPx - msgX);
            float msgBase = y + (_rowHeightPx + fontSize) * 0.5f - 2.0f;
            DrawString(_font, new Vector2(msgX, msgBase), e.Text, HorizontalAlignment.Left, msgMaxW, fontSize, textCol);

            y += _rowHeightPx + RowGapPx;
        }
    }

    private Color AccentColor(RadioFeedAccent accent) => accent switch
    {
        RadioFeedAccent.Warning => _warningColor,
        RadioFeedAccent.Objective => _objectiveColor,
        RadioFeedAccent.Pilot => _pilotColor,
        _ => _advisoryColor,
    };
}
