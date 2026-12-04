using System;

namespace IronSkies.Game.World;

/// <summary>
/// A single per-frame main-thread budget shared by every world streamer.
///
/// Before this, each streamer had its own fixed budget (structures 1.5 ms, forests
/// 3 ms, OSM 4 ms, plus unbudgeted terrain chunk builds, far-mesh sampling and
/// waterway tiles). The budgets are per-subsystem, not global, so in the seconds
/// after a spawn they sum past the 16.7 ms frame and the game drops to vsync 30 fps
/// (the startup streaming stall). <see cref="BeginFrame"/> is called once per frame
/// from <c>Main._Process</c> (which runs before the streamer children); every streamer
/// then draws from the same remaining budget, nearest work first (terrain is the
/// first child, so the near chunks get the first claim). The budget only reorders
/// visual work; the server-authoritative obstacle field is built once at init and is
/// unaffected, so the simulation stays bit-identical.
/// </summary>
public static class StreamBudget
{
    /// <summary>
    /// Total main-thread milliseconds the streamers may use in one frame. The base
    /// frame is ~6 ms, so 8 ms leaves ~2.5 ms of headroom under the 16.7 ms 60 Hz
    /// budget while still filling detail quickly (time-to-full-detail is measured in
    /// the spec; the value is the single tuning knob).
    /// </summary>
    public const double FrameBudgetMilliseconds = 8.0;

    private static double _remaining = FrameBudgetMilliseconds;

    /// <summary>Main-thread milliseconds still available to streamers this frame.</summary>
    public static double RemainingMilliseconds => _remaining;

    /// <summary>Resets the shared budget. Call once per frame, before any streamer runs.</summary>
    public static void BeginFrame()
    {
        _remaining = FrameBudgetMilliseconds;
    }

    /// <summary>Subtracts work already done this frame from the shared budget.</summary>
    public static void Consume(double milliseconds)
    {
        if (milliseconds <= 0.0)
        {
            return;
        }

        _remaining = Math.Max(0.0, _remaining - milliseconds);
    }

    /// <summary>Clamps a streamer's own budget to what is left of the shared budget.</summary>
    public static double Clamp(double desiredMilliseconds) =>
        Math.Min(desiredMilliseconds, _remaining);
}