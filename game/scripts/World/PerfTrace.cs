using System;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Per-frame main-thread timing per streaming subsystem, behind <c>--perf-trace</c>.
///
/// When the flag is off every <see cref="Add"/> is a single bool check and the frame
/// hooks return immediately, so the cost is zero. When it is on, each streamer reports
/// the main-thread milliseconds it spent and <c>Main</c> logs the breakdown of any
/// frame longer than <see cref="SlowFrameMilliseconds"/> (the 60 Hz budget), so a
/// streaming stall names the subsystem that caused it (the startup stall was 33 ms
/// frames while the draw calls climbed; this shows which streamer ate the frame).
///
/// The streamers run after <c>Main</c> in the same idle frame, so the accumulation is
/// read at the start of the next frame (one frame of lag, which is fine for a
/// diagnostic). The reported frame time is the <c>delta</c> of the frame that just
/// ended, which matches the accumulated per-subsystem times.
/// </summary>
public static class PerfTrace
{
    /// <summary>A frame longer than this (the 60 Hz budget) is logged with its breakdown.</summary>
    public const double SlowFrameMilliseconds = 16.7;

    private enum Subsystem
    {
        Terrain = 0,
        Far = 1,
        Struct = 2,
        Osm = 3,
        Forest = 4,
        Water = 5,
        Aircraft = 6,
        Count = 7,
    }

    private static readonly double[] _accum = new double[(int)Subsystem.Count];
    private static bool _enabled;
    private static long _frameStart;
    private static bool _hasFrameStart;
    private static double _totalSeconds;

    /// <summary>Total elapsed seconds since the first frame (for correlating the
    /// per-frame [frame] and per-second [pipe] lines). Only advances with --perf-trace.</summary>
    public static double TotalSeconds => _totalSeconds;

    /// <summary>Starts the main-thread frame stopwatch (Main._Process, first line).</summary>
    public static void MarkFrameStart(double delta)
    {
        _frameStart = System.Diagnostics.Stopwatch.GetTimestamp();
        _hasFrameStart = true;
        if (_enabled)
        {
            _totalSeconds += delta;
        }
    }

    /// <summary>Main-thread milliseconds since <see cref="MarkFrameStart"/> (all _Process).</summary>
    public static double FrameElapsedMs =>
        _hasFrameStart
            ? (System.Diagnostics.Stopwatch.GetTimestamp() - _frameStart) * 1000.0
                / System.Diagnostics.Stopwatch.Frequency
            : 0.0;

    /// <summary>Set from <c>--perf-trace</c>. When false, every hook is a no-op.</summary>
    public static bool Enabled
    {
        get => _enabled;
        set => _enabled = value;
    }

    /// <summary>Reports the main-thread milliseconds a subsystem spent this frame.</summary>
    private static void Add(Subsystem subsystem, double milliseconds)
    {
        if (!_enabled || milliseconds <= 0.0)
        {
            return;
        }

        _accum[(int)subsystem] += milliseconds;
    }

    public static void AddTerrain(double ms) => Add(Subsystem.Terrain, ms);
    public static void AddFar(double ms) => Add(Subsystem.Far, ms);
    public static void AddStruct(double ms) => Add(Subsystem.Struct, ms);
    public static void AddOsm(double ms) => Add(Subsystem.Osm, ms);
    public static void AddForest(double ms) => Add(Subsystem.Forest, ms);
    public static void AddWater(double ms) => Add(Subsystem.Water, ms);

    /// <summary>
    /// Reports the main-thread milliseconds the aircraft static-surface merge spent
    /// (the first, cache-miss build of a type; the merge runs inside Build, which
    /// also happens when an AI aircraft spawns mid-flight).
    /// </summary>
    public static void AddAircraftMerge(double ms) => Add(Subsystem.Aircraft, ms);

    /// <summary>
    /// Logs the per-subsystem breakdown of the frame that just ended when it was slow.
    /// Call at the start of <c>Main._Process</c> (before <see cref="BeginFrame"/>), so
    /// the accumulation still holds the frame that just ended.
    /// </summary>
    public static void LogSlowFrame(double frameMilliseconds)
    {
        if (!_enabled || frameMilliseconds <= SlowFrameMilliseconds)
        {
            return;
        }

        double total = 0.0;
        for (int i = 0; i < (int)Subsystem.Count; i++)
        {
            total += _accum[i];
        }

        // A frame can be slow for reasons other than streaming (a GC pause, a one-off
        // texture upload); only log when the streamers actually spent measurable time.
        if (total < 0.5)
        {
            return;
        }

        GD.Print($"[perf-trace] frame={frameMilliseconds:F1} ms stream={total:F2} ms"
            + $" terrain={_accum[(int)Subsystem.Terrain]:F2}"
            + $" far={_accum[(int)Subsystem.Far]:F2}"
            + $" struct={_accum[(int)Subsystem.Struct]:F2}"
            + $" osm={_accum[(int)Subsystem.Osm]:F2}"
            + $" forest={_accum[(int)Subsystem.Forest]:F2}"
            + $" water={_accum[(int)Subsystem.Water]:F2}"
            + $" aircraft={_accum[(int)Subsystem.Aircraft]:F2}");
    }

    /// <summary>Clears the per-subsystem accumulation for the new frame.</summary>
    public static void BeginFrame()
    {
        if (!_enabled)
        {
            return;
        }

        Array.Clear(_accum, 0, _accum.Length);
    }
}