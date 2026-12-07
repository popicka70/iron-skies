using System;

namespace IronSkies.Game;

/// <summary>
/// Pure (engine-free) resolution of the single-player spawn. Precedence, strongest
/// first: explicit <c>--spawn-east/--spawn-north</c>, the command-line
/// <c>--start-location</c>, the launcher's in-process selection
/// (<see cref="LaunchConfig.StartLocation"/>), then the saved default
/// (<see cref="GameSettings.StartLocation"/>).
///
/// Capital and mountain starts carry fixed coordinates in the Europe theatre frame
/// and are streamed by its patch manager, so they require the Europe theatre. A
/// default theatre (saved or launcher) never overrides such a start — it is raised
/// to Europe, matching the launcher's single-player flow. An explicit
/// <c>--theatre</c> wins over the start; the start is then dropped and reported
/// through <see cref="TheatreSelection.StartDropped"/> instead of silently
/// spawning at the airfield.
/// </summary>
public static class StartLocationResolver
{
    /// <summary>Which request level supplied the start-location id.</summary>
    public enum Source
    {
        /// <summary>Nothing requested; the caller's fallback applies.</summary>
        Fallback,

        /// <summary>Saved default (GameSettings).</summary>
        Saved,

        /// <summary>Launcher selection carried in-process (LaunchConfig).</summary>
        Launcher,

        /// <summary>Command-line <c>--start-location</c>.</summary>
        CommandLine,
    }

    /// <summary>Which request level supplied the spawn coordinates.</summary>
    public enum CoordinateSource
    {
        /// <summary>Explicit <c>--spawn-east/--spawn-north</c>.</summary>
        Spawn,

        /// <summary>An applicable capital or mountain start.</summary>
        StartLocation,

        /// <summary>The sortie fallback (airfield, strike corridor, ...).</summary>
        Fallback,
    }

    public sealed record StartSelection(string Id, Source Source);

    public sealed record TheatreSelection(
        string Theatre, bool StartDropped, string? Note);

    public sealed record CoordinateSelection(
        double East, double North, CoordinateSource Source);

    public sealed record GlobeSelection(
        bool Globe, bool AutoEnabled, string? Note);

    /// <summary>
    /// Resolves whether the sortie runs in round-Earth (<c>--globe</c>) mode.
    /// Explicit CLI <c>--globe</c>, launcher globe selection, or a globe replay always
    /// enable it; otherwise a globe-only start location (beyond the flat Europe square)
    /// enables it automatically unless dropped by an explicit conflicting <c>--theatre</c>.
    /// </summary>
    public static GlobeSelection SelectGlobeMode(
        bool commandLineGlobe,
        bool launcherGlobe,
        bool replayHasGlobe,
        bool startIsGlobeOnly,
        bool startDropped)
    {
        if (commandLineGlobe || launcherGlobe || replayHasGlobe)
        {
            return new GlobeSelection(true, false, null);
        }

        if (startIsGlobeOnly && !startDropped)
        {
            return new GlobeSelection(
                true,
                true,
                "enabled round-Earth (--globe) mode automatically for a beyond-square start");
        }

        return new GlobeSelection(false, false, null);
    }

    /// <summary>
    /// Resolves the start-location id: command line, then launcher, then saved
    /// default, then <paramref name="fallbackId"/>. Blank values fall through.
    /// </summary>
    public static StartSelection SelectStartId(
        string? commandLineStartLocation,
        string? launcherStartLocation,
        string? savedStartLocation,
        string fallbackId)
    {
        if (!string.IsNullOrWhiteSpace(commandLineStartLocation))
        {
            return new StartSelection(commandLineStartLocation, Source.CommandLine);
        }

        if (!string.IsNullOrWhiteSpace(launcherStartLocation))
        {
            return new StartSelection(launcherStartLocation, Source.Launcher);
        }

        if (!string.IsNullOrWhiteSpace(savedStartLocation))
        {
            return new StartSelection(savedStartLocation, Source.Saved);
        }

        return new StartSelection(fallbackId, Source.Fallback);
    }

    /// <summary>
    /// Resolves the theatre a sortie runs in. When the start requires Europe
    /// (capital/mountain) and no explicit <c>--theatre</c> was given, the default
    /// theatre is raised to <paramref name="europeTheatre"/>; an explicit
    /// <c>--theatre</c> wins and the start is dropped (with a note).
    /// </summary>
    public static TheatreSelection SelectTheatre(
        string? commandLineTheatre,
        string? defaultTheatre,
        bool startRequiresEurope,
        string europeTheatre)
    {
        bool hasCommandLineTheatre = !string.IsNullOrWhiteSpace(commandLineTheatre);
        string resolved = hasCommandLineTheatre ? commandLineTheatre! : defaultTheatre ?? "";

        if (!startRequiresEurope)
        {
            // No start constraint: an explicit --theatre wins, otherwise the default
            // stands (TheatreCatalog.Resolve maps an empty request to the bundled
            // default theatre).
            return new TheatreSelection(resolved, false, null);
        }

        if (!hasCommandLineTheatre
            && !string.Equals(resolved, europeTheatre, StringComparison.Ordinal))
        {
            return new TheatreSelection(
                europeTheatre,
                false,
                $"default theatre '{resolved}' raised to '{europeTheatre}' "
                    + "for the capital/mountain start");
        }

        if (hasCommandLineTheatre
            && !string.Equals(resolved, europeTheatre, StringComparison.Ordinal))
        {
            return new TheatreSelection(
                resolved,
                true,
                $"start requires the '{europeTheatre}' theatre; the explicit "
                    + $"--theatre '{resolved}' wins, so the start is dropped");
        }

        return new TheatreSelection(resolved, false, null);
    }

    /// <summary>
    /// Resolves the spawn coordinates. An explicit spawn wins over everything; an
    /// applicable capital/mountain start wins over the sortie fallback.
    /// </summary>
    public static CoordinateSelection SelectCoordinates(
        bool spawnSet,
        double spawnEast,
        double spawnNorth,
        bool startApplicable,
        double startEast,
        double startNorth,
        double fallbackEast,
        double fallbackNorth)
    {
        if (spawnSet)
        {
            return new CoordinateSelection(spawnEast, spawnNorth, CoordinateSource.Spawn);
        }

        if (startApplicable)
        {
            return new CoordinateSelection(startEast, startNorth, CoordinateSource.StartLocation);
        }

        return new CoordinateSelection(fallbackEast, fallbackNorth, CoordinateSource.Fallback);
    }
}