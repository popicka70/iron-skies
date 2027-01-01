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
    /// Total main-thread milliseconds the streamers may use in one frame. Sized for
    /// 120-160 Hz displays (6.25-8.33 ms frame budget) so terrain, structures, forests,
    /// waterways, and aircraft preloads cannot stack 6-9 ms onto a single frame while
    /// still filling detail smoothly across consecutive frames.
    /// </summary>
    public const double FrameBudgetMilliseconds = 3.0;

    private static double _remaining = FrameBudgetMilliseconds;
    private static int _suppressFrames;
    private static bool _rebaseSuppressedThisFrame;

    /// <summary>Main-thread milliseconds still available to streamers this frame.</summary>
    public static double RemainingMilliseconds => _remaining;

    /// <summary>
    /// True while floating-origin rebase suppression is active on this frame.
    /// Streamers with starvation-deferral fallbacks must honour this flag instead of
    /// forcing an upload onto a rebase frame.
    /// </summary>
    public static bool IsRebaseSuppressed => _rebaseSuppressedThisFrame;

    /// <summary>Resets the shared budget. Call once per frame, before any streamer runs.</summary>
    public static void BeginFrame()
    {
        if (_suppressFrames > 0)
        {
            _suppressFrames--;
            _remaining = 0.0;
            _rebaseSuppressedThisFrame = true;
            return;
        }

        _rebaseSuppressedThisFrame = false;
        _remaining = FrameBudgetMilliseconds;
    }

    /// <summary>
    /// Suppresses streamer work for the rest of this frame and the following
    /// <paramref name="additionalFrames"/> frames (e.g. across a floating-origin rebase
    /// while Godot's render thread re-indexes shifted world-root AABBs).
    /// </summary>
    public static void SuppressForRebase(int additionalFrames = 1)
    {
        _remaining = 0.0;
        _rebaseSuppressedThisFrame = true;
        if (additionalFrames > _suppressFrames)
        {
            _suppressFrames = additionalFrames;
        }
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