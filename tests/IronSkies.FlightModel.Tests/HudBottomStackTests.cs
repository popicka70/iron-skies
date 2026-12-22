using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class HudBottomStackTests
{
    [Theory]
    [InlineData(900.0f, 36.0f, 1.0f)]
    [InlineData(900.0f, 36.0f, 0.8f)]
    [InlineData(900.0f, 36.0f, 1.6f)]
    [InlineData(900.0f, 48.0f, 1.6f)]
    [InlineData(1200.0f, 48.0f, 3.0f)]
    public void Rows_NeverOverlap_AndStayOnScreen(float viewportHeight, float panelHeight, float hudScale)
    {
        float captionTop = HudBottomStack.CaptionTop(viewportHeight, panelHeight, hudScale);
        float indicatorTop = HudBottomStack.IndicatorTop(captionTop);
        float statusTop = HudBottomStack.StatusTop(captionTop);

        Assert.True(captionTop + panelHeight * HudBottomStack.ClampScale(hudScale) < viewportHeight);
        Assert.True(indicatorTop + HudBottomStack.IndicatorHeightPx < captionTop);
        Assert.True(statusTop + HudBottomStack.StatusHeightPx < indicatorTop);
        Assert.True(statusTop > viewportHeight * 0.75f);
    }
}
