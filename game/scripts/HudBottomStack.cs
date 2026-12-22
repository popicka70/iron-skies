using System;

namespace IronSkies.Game;

/// <summary>
/// Vertical layout of the bottom-centre HUD, from the bottom up: caption strip, player-aid
/// indicator, transient status message. Every row is placed from the one below it, so they cannot
/// overlap at any HUD or text scale. The caption strip's space stays reserved while it is empty,
/// so the rows above do not jump when a caption appears.
/// </summary>
public static class HudBottomStack
{
    public const float CaptionBottomMarginPx = 38.0f;
    public const float IndicatorHeightPx = 24.0f;
    public const float StatusHeightPx = 28.0f;
    public const float RowGapPx = 4.0f;

    private const float MinTopPx = 12.0f;

    public static float CaptionTop(float viewportHeight, float panelHeight, float hudScale) =>
        MathF.Max(MinTopPx, viewportHeight - panelHeight * ClampScale(hudScale) - CaptionBottomMarginPx);

    public static float IndicatorTop(float captionTop) => captionTop - RowGapPx - IndicatorHeightPx;

    public static float StatusTop(float captionTop) => IndicatorTop(captionTop) - RowGapPx - StatusHeightPx;

    public static float ClampScale(float hudScale) => Math.Clamp(hudScale, 0.8f, 1.6f);
}
