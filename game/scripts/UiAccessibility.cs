using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Shared Godot UI theme, colour conversion, text scaling, and keyboard/controller
/// focus-navigation helpers backed by <see cref="AccessibilityModel"/>.
/// </summary>
public static class UiAccessibility
{
    public static Color ToColor(AccessibilityRgba c) =>
        new((float)c.R, (float)c.G, (float)c.B, (float)c.A);

    public static Color ToColor(AccessibilityRgba c, float alphaOverride) =>
        new((float)c.R, (float)c.G, (float)c.B, Mathf.Clamp(alphaOverride, 0.0f, 1.0f));

    public static int ScaledFontSize(int basePx, float uiTextScale)
    {
        float clamped = (float)AccessibilityModel.ClampUiTextScale(uiTextScale);
        return Mathf.Max(10, Mathf.RoundToInt(basePx * clamped));
    }

    public static StyleBoxFlat CreatePanelStyle(
        AccessibilityPalette palette,
        bool highContrast,
        float marginX = 24.0f,
        float marginY = 18.0f)
    {
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.90, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.92, highContrast);
        Color bg = highContrast
            ? new Color(0.035f, 0.045f, 0.055f, bgAlpha)
            : new Color(0.075f, 0.095f, 0.11f, bgAlpha);
        Color border = ToColor(palette.PanelBorder, borderAlpha);

        return new StyleBoxFlat
        {
            BgColor = bg,
            BorderColor = border,
            BorderWidthLeft = highContrast ? 2 : 1,
            BorderWidthTop = highContrast ? 2 : 1,
            BorderWidthRight = highContrast ? 2 : 1,
            BorderWidthBottom = highContrast ? 2 : 1,
            CornerRadiusTopLeft = 4,
            CornerRadiusTopRight = 4,
            CornerRadiusBottomLeft = 4,
            CornerRadiusBottomRight = 4,
            ContentMarginLeft = marginX,
            ContentMarginRight = marginX,
            ContentMarginTop = marginY,
            ContentMarginBottom = marginY,
        };
    }

    public static StyleBoxFlat CreateHudBackdropStyle(
        AccessibilityPalette palette,
        bool highContrast,
        float padX = 10.0f,
        float padY = 6.0f)
    {
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.72, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.88, highContrast);
        return new StyleBoxFlat
        {
            BgColor = new Color((float)palette.PanelBackground.R, (float)palette.PanelBackground.G, (float)palette.PanelBackground.B, bgAlpha),
            BorderColor = ToColor(palette.PanelBorder, borderAlpha),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 3,
            CornerRadiusTopRight = 3,
            CornerRadiusBottomLeft = 3,
            CornerRadiusBottomRight = 3,
            ContentMarginLeft = padX,
            ContentMarginRight = padX,
            ContentMarginTop = padY,
            ContentMarginBottom = padY,
        };
    }

    public static Theme BuildMenuTheme(ColorVisionMode mode, float uiTextScale, bool highContrast = false)
    {
        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        Color focus = ToColor(p.FocusHighlight);
        Color accent = ToColor(p.Accent);
        Color textPrimary = highContrast ? new Color(0.98f, 0.99f, 0.98f) : ToColor(p.TextPrimary);
        Color textMuted = ToColor(p.TextMuted);
        Color border = ToColor(p.PanelBorder);

        var theme = new Theme();
        int bodySize = ScaledFontSize(14, uiTextScale);

        StyleBoxFlat MakeBox(Color bg, Color bdr, int borderWidth, float padX = 10.0f, float padY = 5.0f) =>
            new()
            {
                BgColor = bg,
                BorderColor = bdr,
                BorderWidthLeft = borderWidth,
                BorderWidthTop = borderWidth,
                BorderWidthRight = borderWidth,
                BorderWidthBottom = borderWidth,
                CornerRadiusTopLeft = 3,
                CornerRadiusTopRight = 3,
                CornerRadiusBottomLeft = 3,
                CornerRadiusBottomRight = 3,
                ContentMarginLeft = padX,
                ContentMarginRight = padX,
                ContentMarginTop = padY,
                ContentMarginBottom = padY,
            };

        Color btnBg = highContrast ? new Color(0.08f, 0.10f, 0.13f) : new Color(0.11f, 0.145f, 0.175f);
        Color btnHoverBg = new(0.16f, 0.21f, 0.25f);
        Color btnPressBg = highContrast ? new Color(0.10f, 0.15f, 0.20f) : new Color(0.13f, 0.18f, 0.22f);
        Color btnFocusBg = new(
            Mathf.Lerp(0.14f, focus.R, 0.16f),
            Mathf.Lerp(0.18f, focus.G, 0.16f),
            Mathf.Lerp(0.22f, focus.B, 0.16f));
        Color btnDisabledBg = new(0.07f, 0.085f, 0.095f, 0.75f);

        StyleBoxFlat btnNormal = MakeBox(btnBg, border, highContrast ? 2 : 1);
        StyleBoxFlat btnHover = MakeBox(btnHoverBg, accent, 2);
        StyleBoxFlat btnPressed = MakeBox(btnPressBg, accent, 1);
        StyleBoxFlat btnFocus = MakeBox(btnFocusBg, focus, 2);
        StyleBoxFlat btnDisabled = MakeBox(btnDisabledBg, new Color(border.R, border.G, border.B, 0.4f), 1);

        foreach (string type in new[] { "Button", "OptionButton", "CheckButton" })
        {
            theme.SetStylebox("normal", type, btnNormal);
            theme.SetStylebox("hover", type, btnHover);
            theme.SetStylebox("pressed", type, btnPressed);
            theme.SetStylebox("focus", type, btnFocus);
            theme.SetStylebox("hover_pressed", type, btnHover);
            theme.SetStylebox("disabled", type, btnDisabled);
            theme.SetColor("font_color", type, textPrimary);
            theme.SetColor("font_hover_color", type, new Color(1.0f, 1.0f, 1.0f));
            theme.SetColor("font_focus_color", type, new Color(1.0f, 1.0f, 0.96f));
            theme.SetColor("font_pressed_color", type, textPrimary);
            theme.SetColor("font_hover_pressed_color", type, new Color(1.0f, 1.0f, 1.0f));
            theme.SetColor("font_disabled_color", type, textMuted);
            theme.SetFontSize("font_size", type, bodySize);
        }

        // LineEdit
        theme.SetStylebox("normal", "LineEdit", MakeBox(new Color(0.055f, 0.075f, 0.095f), border, 1, 8.0f, 4.0f));
        theme.SetStylebox("focus", "LineEdit", MakeBox(new Color(0.075f, 0.105f, 0.135f), focus, 2, 8.0f, 4.0f));
        theme.SetColor("font_color", "LineEdit", textPrimary);
        theme.SetColor("font_placeholder_color", "LineEdit", textMuted);
        theme.SetColor("caret_color", "LineEdit", focus);
        theme.SetFontSize("font_size", "LineEdit", bodySize);

        // ItemList
        StyleBoxFlat itemListFocus = MakeBox(new Color(0.0f, 0.0f, 0.0f, 0.0f), focus, 2, 6.0f, 6.0f);
        itemListFocus.DrawCenter = false;
        theme.SetStylebox("panel", "ItemList", MakeBox(new Color(0.05f, 0.07f, 0.085f), border, 1, 6.0f, 6.0f));
        theme.SetStylebox("focus", "ItemList", itemListFocus);
        theme.SetStylebox("selected", "ItemList",
            MakeBox(new Color(accent.R, accent.G, accent.B, 0.25f), accent, 1, 6.0f, 3.0f));
        theme.SetStylebox("selected_focus", "ItemList",
            MakeBox(new Color(focus.R, focus.G, focus.B, 0.28f), focus, 2, 6.0f, 3.0f));
        theme.SetColor("font_color", "ItemList", textPrimary);
        theme.SetColor("font_selected_color", "ItemList", new Color(1.0f, 1.0f, 1.0f));
        theme.SetFontSize("font_size", "ItemList", bodySize);

        // HSlider
        var sliderTrack = MakeBox(new Color(0.10f, 0.13f, 0.16f), border, 1, 4.0f, 4.0f);
        var sliderFill = MakeBox(new Color(accent.R, accent.G, accent.B, 0.72f), accent, 1, 4.0f, 4.0f);
        var sliderFillHi = MakeBox(focus, focus, 1, 4.0f, 4.0f);
        theme.SetStylebox("slider", "HSlider", sliderTrack);
        theme.SetStylebox("grabber_area", "HSlider", sliderFill);
        theme.SetStylebox("grabber_area_highlight", "HSlider", sliderFillHi);

        // Label
        theme.SetColor("font_color", "Label", textPrimary);
        theme.SetFontSize("font_size", "Label", bodySize);

        return theme;
    }

    public static void WireVerticalChain(IReadOnlyList<Control> controls, bool wrap = true)
    {
        if (controls.Count == 0)
        {
            return;
        }

        for (int i = 0; i < controls.Count; i++)
        {
            Control current = controls[i];
            current.FocusMode = Control.FocusModeEnum.All;

            int prevIdx = i > 0 ? i - 1 : (wrap ? controls.Count - 1 : -1);
            int nextIdx = i + 1 < controls.Count ? i + 1 : (wrap ? 0 : -1);

            if (prevIdx >= 0)
            {
                NodePath prevPath = controls[prevIdx].GetPath();
                current.FocusNeighborTop = prevPath;
                current.FocusPrevious = prevPath;
            }

            if (nextIdx >= 0)
            {
                NodePath nextPath = controls[nextIdx].GetPath();
                current.FocusNeighborBottom = nextPath;
                current.FocusNext = nextPath;
            }
        }
    }

    public static void WireHorizontalChain(IReadOnlyList<Control> controls, bool wrap = false)
    {
        if (controls.Count == 0)
        {
            return;
        }

        for (int i = 0; i < controls.Count; i++)
        {
            Control current = controls[i];
            current.FocusMode = Control.FocusModeEnum.All;

            int prevIdx = i > 0 ? i - 1 : (wrap ? controls.Count - 1 : -1);
            int nextIdx = i + 1 < controls.Count ? i + 1 : (wrap ? 0 : -1);

            if (prevIdx >= 0)
            {
                current.FocusNeighborLeft = controls[prevIdx].GetPath();
            }

            if (nextIdx >= 0)
            {
                current.FocusNeighborRight = controls[nextIdx].GetPath();
            }
        }
    }
}
