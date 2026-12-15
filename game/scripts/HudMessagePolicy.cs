namespace IronSkies.Game;

/// <summary>
/// Pure visibility rules for the centre-screen status and take-off tutorial banner.
/// Shared between <see cref="Main"/> and the unit test project so <c>--no-hud</c>
/// (and the interactive HUD toggle) always hides prompts for every aircraft.
/// </summary>
public static class HudMessagePolicy
{
    public const double AllBanditsDownBannerDurationSeconds = 5.0;

    public static bool ShouldShowTakeoffPrompt(bool hudVisible, bool replaying, bool onGround, long tick) =>
        hudVisible && !replaying && onGround && tick > 30;

    public static bool ShouldShowAllBanditsDownBanner(bool allBanditsDown, double elapsedSinceAllDownSeconds) =>
        allBanditsDown
        && double.IsFinite(elapsedSinceAllDownSeconds)
        && elapsedSinceAllDownSeconds >= 0.0
        && elapsedSinceAllDownSeconds < AllBanditsDownBannerDurationSeconds;

    public static bool ShouldShowBanner(
        bool hudVisible,
        bool playerDown,
        bool allBanditsDown,
        bool allBombersDown,
        bool missionOver,
        bool replaying,
        bool onGround,
        long tick)
    {
        if (!hudVisible)
        {
            return false;
        }

        return playerDown
            || allBanditsDown
            || allBombersDown
            || missionOver
            || ShouldShowTakeoffPrompt(hudVisible, replaying, onGround, tick);
    }

    public static bool ShouldShowEnginePanel(
        bool hudVisible,
        bool enginePanelEnabled,
        bool paused,
        bool inHeroCockpit) =>
        hudVisible && enginePanelEnabled && !paused && !inHeroCockpit;

    public static bool ShouldShowTelemetryGraphs(
        bool hudVisible,
        bool telemetryGraphsEnabled,
        bool paused) =>
        hudVisible && telemetryGraphsEnabled && !paused;

    public static bool ShouldShowVisualCaptions(
        bool hudVisible,
        bool visualCaptionsEnabled,
        bool paused,
        int activeCaptionCount) =>
        hudVisible && visualCaptionsEnabled && !paused && activeCaptionCount > 0;

    public static bool ShouldShowLegacyTelemetryText(
        bool hudVisible,
        bool debugTelemetryTextEnabled) =>
        hudVisible && debugTelemetryTextEnabled;

    public static bool ShouldShowCompassPanel(
        bool hudVisible,
        bool paused) =>
        hudVisible && !paused;

    public static bool ShouldShowFallbackCrosshair(
        bool hudVisible,
        bool inCockpit,
        bool hasHeroCockpit) =>
        hudVisible && inCockpit && !hasHeroCockpit;
}
