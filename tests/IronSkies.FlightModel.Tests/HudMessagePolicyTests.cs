using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class HudMessagePolicyTests
{
    [Fact]
    public void TakeoffPromptHiddenWhenNoHud()
    {
        Assert.False(HudMessagePolicy.ShouldShowTakeoffPrompt(
            hudVisible: false, replaying: false, onGround: true, tick: 240));
        Assert.False(HudMessagePolicy.ShouldShowBanner(
            hudVisible: false,
            playerDown: false,
            allBanditsDown: false,
            allBombersDown: false,
            missionOver: false,
            replaying: false,
            onGround: true,
            tick: 240));
    }

    [Fact]
    public void AllBannersHiddenWhenNoHud()
    {
        Assert.False(HudMessagePolicy.ShouldShowBanner(
            hudVisible: false,
            playerDown: true,
            allBanditsDown: true,
            allBombersDown: true,
            missionOver: true,
            replaying: false,
            onGround: true,
            tick: 240));
    }

    [Fact]
    public void TakeoffPromptShownWhenHudVisibleOnGroundAfterWarmup()
    {
        Assert.False(HudMessagePolicy.ShouldShowTakeoffPrompt(
            hudVisible: true, replaying: false, onGround: true, tick: 30));
        Assert.True(HudMessagePolicy.ShouldShowTakeoffPrompt(
            hudVisible: true, replaying: false, onGround: true, tick: 31));
        Assert.True(HudMessagePolicy.ShouldShowBanner(
            hudVisible: true,
            playerDown: false,
            allBanditsDown: false,
            allBombersDown: false,
            missionOver: false,
            replaying: false,
            onGround: true,
            tick: 240));
    }

    [Fact]
    public void TakeoffPromptHiddenInAirOrDuringReplay()
    {
        Assert.False(HudMessagePolicy.ShouldShowTakeoffPrompt(
            hudVisible: true, replaying: true, onGround: true, tick: 240));
        Assert.False(HudMessagePolicy.ShouldShowTakeoffPrompt(
            hudVisible: true, replaying: false, onGround: false, tick: 240));
    }

    [Fact]
    public void EnginePanelVisibilityRespectsNoHudPauseAndHeroCockpit()
    {
        Assert.True(HudMessagePolicy.ShouldShowEnginePanel(
            hudVisible: true, enginePanelEnabled: true, paused: false, inHeroCockpit: false));

        Assert.False(HudMessagePolicy.ShouldShowEnginePanel(
            hudVisible: false, enginePanelEnabled: true, paused: false, inHeroCockpit: false));
        Assert.False(HudMessagePolicy.ShouldShowEnginePanel(
            hudVisible: true, enginePanelEnabled: false, paused: false, inHeroCockpit: false));
        Assert.False(HudMessagePolicy.ShouldShowEnginePanel(
            hudVisible: true, enginePanelEnabled: true, paused: true, inHeroCockpit: false));
        Assert.False(HudMessagePolicy.ShouldShowEnginePanel(
            hudVisible: true, enginePanelEnabled: true, paused: false, inHeroCockpit: true));
    }

    [Fact]
    public void TelemetryGraphsVisibilityRespectsToggleNoHudAndPause()
    {
        Assert.True(HudMessagePolicy.ShouldShowTelemetryGraphs(
            hudVisible: true, telemetryGraphsEnabled: true, paused: false));

        Assert.False(HudMessagePolicy.ShouldShowTelemetryGraphs(
            hudVisible: false, telemetryGraphsEnabled: true, paused: false));
        Assert.False(HudMessagePolicy.ShouldShowTelemetryGraphs(
            hudVisible: true, telemetryGraphsEnabled: false, paused: false));
        Assert.False(HudMessagePolicy.ShouldShowTelemetryGraphs(
            hudVisible: true, telemetryGraphsEnabled: true, paused: true));
    }

    [Fact]
    public void VisualCaptionsVisibilityRespectsToggleNoHudPauseAndActiveCount()
    {
        Assert.True(HudMessagePolicy.ShouldShowVisualCaptions(
            hudVisible: true, visualCaptionsEnabled: true, paused: false, activeCaptionCount: 1));

        Assert.False(HudMessagePolicy.ShouldShowVisualCaptions(
            hudVisible: false, visualCaptionsEnabled: true, paused: false, activeCaptionCount: 2));
        Assert.False(HudMessagePolicy.ShouldShowVisualCaptions(
            hudVisible: true, visualCaptionsEnabled: false, paused: false, activeCaptionCount: 2));
        Assert.False(HudMessagePolicy.ShouldShowVisualCaptions(
            hudVisible: true, visualCaptionsEnabled: true, paused: true, activeCaptionCount: 2));
        Assert.False(HudMessagePolicy.ShouldShowVisualCaptions(
            hudVisible: true, visualCaptionsEnabled: true, paused: false, activeCaptionCount: 0));
    }

    [Fact]
    public void FallbackCrosshairHiddenInOutsideViewsAndHeroCockpits()
    {
        // Only shown in fallback/legacy cockpit view when HUD is enabled.
        Assert.True(HudMessagePolicy.ShouldShowFallbackCrosshair(
            hudVisible: true, inCockpit: true, hasHeroCockpit: false));

        // Never shown in outside views (Chase / Flyby / Track / Top), even with HUD on.
        Assert.False(HudMessagePolicy.ShouldShowFallbackCrosshair(
            hudVisible: true, inCockpit: false, hasHeroCockpit: false));
        Assert.False(HudMessagePolicy.ShouldShowFallbackCrosshair(
            hudVisible: true, inCockpit: false, hasHeroCockpit: true));
        Assert.False(HudMessagePolicy.ShouldShowFallbackCrosshair(
            hudVisible: false, inCockpit: false, hasHeroCockpit: false));

        // Hidden when 3D hero cockpit provides its own reflector gunsight or HUD is off.
        Assert.False(HudMessagePolicy.ShouldShowFallbackCrosshair(
            hudVisible: true, inCockpit: true, hasHeroCockpit: true));
        Assert.False(HudMessagePolicy.ShouldShowFallbackCrosshair(
            hudVisible: false, inCockpit: true, hasHeroCockpit: false));
    }

    [Fact]
    public void AllBanditsDownBannerExpiresAfterDuration()
    {
        double duration = HudMessagePolicy.AllBanditsDownBannerDurationSeconds;
        Assert.True(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: 0.0));
        Assert.True(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: duration - 0.05));

        Assert.False(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: duration));
        Assert.False(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: duration + 1.0));
        Assert.False(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: -1.0));
        Assert.False(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: double.NaN));
        Assert.False(HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: false, elapsedSinceAllDownSeconds: 1.0));

        bool showAfterExpiry = HudMessagePolicy.ShouldShowAllBanditsDownBanner(
            allBanditsDown: true, elapsedSinceAllDownSeconds: duration);
        Assert.False(HudMessagePolicy.ShouldShowBanner(
            hudVisible: true,
            playerDown: false,
            allBanditsDown: showAfterExpiry,
            allBombersDown: false,
            missionOver: false,
            replaying: false,
            onGround: false,
            tick: 240));
    }
}
