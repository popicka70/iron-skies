using System;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// One presented frame of the spec 0038 pacing trace (<c>--pacing-trace</c>). All times
/// are milliseconds. A record covers the interval between two consecutive ends of the
/// idle-process pass (the last <c>_Process</c> callback, just before Godot draws), so it
/// holds the previous frame's render and present wait, this frame's physics ticks and
/// this frame's <c>_Process</c> pass, and the pose read at its end is the pose drawn next.
/// </summary>
public struct PacingFrame
{
    public double TMs;
    public double FrameMs;
    public int Ticks;
    public double SimMs;
    public double ShownMs;
    public double ShownCamMs;
    public int PhysSteps;
    public double PhysicsMs;
    public double ProcessMs;
    public double OtherMs;
    public double RenderCpuMs;
    public double RenderSetupMs;
    public double GpuMs;
    public int Gc0;
    public int Gc1;
    public int Gc2;
    public double GcPauseMs;
    public double AllocKb;
    public double AllocTotalKb;
    public int SubViewports;
    public double ViewYawDeg;
    public double ViewPitchDeg;
    public int HtPackets;
    public double HtAgeMs;
    public double StTerrainMs;
    public double StFarMs;
    public double StStructMs;
    public double StOsmMs;
    public double StForestMs;
    public double StWaterMs;
    public double StAircraftMs;
    public int PendChunks;
    public int PendStruct;
    public int PendForest;
    public int PendWater;
    public int DrawCalls;
    public long OriginEpoch;
    public double SpeedMps;
    /// <summary>Engine frame clock: the process delta Godot handed to this frame (spec 0038 L8).</summary>
    public double EngineMs;
    /// <summary>1 when Godot's delta smoothing was on for this frame, else 0 (spec 0038 L8).</summary>
    public int Smoothing;
    /// <summary><c>Engine.MaxFps</c> this frame (0 = uncapped; changes under the automatic cap).</summary>
    public int CapFps;
    /// <summary>Main-thread .NET JIT compilation time in this frame (ms, <c>JitInfo</c>; spec 0042).</summary>
    public double JitMs;
    /// <summary>Methods JIT-compiled on the main thread in this frame (spec 0042).</summary>
    public int JitMethods;
    /// <summary>Synchronous obstacle-cell cache misses decoded inside simulation/query calls (spec 0042).</summary>
    public int ObsLoads;
    /// <summary>Time spent in synchronous obstacle-cell decodes this frame (ms; spec 0042).</summary>
    public double ObsLoadMs;
    /// <summary>Per-tick physics simulation substeps minus AI cost (ms; spec 0042).</summary>
    public double PhysSimMs;
    /// <summary>Per-tick AI unit updates inside physics substeps (ms; spec 0042).</summary>
    public double PhysAiMs;
    /// <summary>Per-tick visual/camera/audio updates called at the end of physics ticks (ms; spec 0042).</summary>
    public double PhysVisMs;
    /// <summary>Unaccounted idle/present wait: <c>other_ms - render_cpu_ms - render_setup_ms</c> (ms; spec 0042).</summary>
    public double CpuWaitMs;
    /// <summary>Time the main thread was ready to run but had to wait for a CPU core: other programs on
    /// this computer (ms, Linux only, otherwise NaN).</summary>
    public double CpuQueueMs;
    /// <summary>Count of owner "felt it" hotkey presses captured during this frame (spec 0042).</summary>
    public int FeltMarker;
}

/// <summary>
/// Engine-free part of the pacing trace: the preallocated frame buffer, the displayed-motion
/// metric, the CSV writer and the one-line summary. Appending never allocates; the CSV and
/// the summary are built once, after the measured window.
/// </summary>
public sealed class PacingTraceBuffer
{
    /// <summary>CSV column names, in <see cref="WriteRow"/> order. Keep in sync with
    /// <c>tools/pacing_report.py</c>.</summary>
    public static readonly string[] Columns =
    [
        "frame", "t_ms", "frame_ms", "ticks", "sim_ms", "shown_ms", "shown_cam_ms",
        "phys_steps", "physics_ms", "process_ms", "other_ms", "render_cpu_ms", "render_setup_ms",
        "gpu_ms", "gc0", "gc1", "gc2", "gc_pause_ms", "alloc_kb", "alloc_total_kb",
        "subviewports", "view_yaw_deg", "view_pitch_deg", "ht_packets", "ht_age_ms",
        "st_terrain_ms", "st_far_ms", "st_struct_ms", "st_osm_ms", "st_forest_ms", "st_water_ms",
        "st_aircraft_ms", "pend_chunks", "pend_struct", "pend_forest", "pend_water",
        "draw_calls", "origin_epoch", "speed_mps", "engine_ms", "smoothing", "cap_fps",
        "jit_ms", "jit_methods", "obs_loads", "obs_load_ms",
        "phys_sim_ms", "phys_ai_ms", "phys_vis_ms", "cpu_wait_ms", "felt_marker", "cpu_queue_ms",
    ];

    private readonly PacingFrame[] _frames;

    public PacingTraceBuffer(int capacity)
    {
        _frames = new PacingFrame[Math.Max(16, capacity)];
    }

    public int Count { get; private set; }
    public int Capacity => _frames.Length;
    public bool IsFull => Count >= _frames.Length;

    public ref readonly PacingFrame this[int index] => ref _frames[index];

    /// <summary>Copies one record into the preallocated buffer; false when it is full.</summary>
    public bool TryAppend(in PacingFrame frame)
    {
        if (Count >= _frames.Length)
        {
            return false;
        }

        _frames[Count++] = frame;
        return true;
    }

    public void Clear() => Count = 0;

    /// <summary>
    /// Simulated time (ms) that a pose displacement represents: the displacement projected
    /// on the velocity, divided by the speed. Equals the frame's sim advance when the drawn
    /// pose is the latest physics tick, and the real frame interval when it is interpolated.
    /// NaN below 1 m/s, where the projection is meaningless.
    /// </summary>
    public static double ShownMilliseconds(Vec3 displacement, Vec3 velocity)
    {
        double speedSquared = velocity.Dot(velocity);
        if (!(speedSquared >= 1.0))
        {
            return double.NaN;
        }

        return displacement.Dot(velocity) / speedSquared * 1000.0;
    }

    /// <summary>Writes <c># {meta}</c>, the header and one row per frame.</summary>
    public void WriteCsv(TextWriter writer, string metaJson)
    {
        writer.Write("# ");
        writer.WriteLine(metaJson);
        writer.WriteLine(string.Join(",", Columns));
        var row = new StringBuilder(768);
        for (int i = 0; i < Count; i++)
        {
            row.Clear();
            WriteRow(row, i, in _frames[i]);
            writer.WriteLine(row);
        }
    }

    private static void WriteRow(StringBuilder b, int index, in PacingFrame f)
    {
        CultureInfo c = CultureInfo.InvariantCulture;
        b.Append(index.ToString(c));
        Num(b, f.TMs, "F3"); Num(b, f.FrameMs, "F4"); Int(b, f.Ticks); Num(b, f.SimMs, "F4");
        Num(b, f.ShownMs, "F4"); Num(b, f.ShownCamMs, "F4"); Int(b, f.PhysSteps);
        Num(b, f.PhysicsMs, "F4"); Num(b, f.ProcessMs, "F4"); Num(b, f.OtherMs, "F4");
        Num(b, f.RenderCpuMs, "F4"); Num(b, f.RenderSetupMs, "F4"); Num(b, f.GpuMs, "F4");
        Int(b, f.Gc0); Int(b, f.Gc1); Int(b, f.Gc2);
        Num(b, f.GcPauseMs, "F4"); Num(b, f.AllocKb, "F3"); Num(b, f.AllocTotalKb, "F3");
        Int(b, f.SubViewports); Num(b, f.ViewYawDeg, "F3"); Num(b, f.ViewPitchDeg, "F3");
        Int(b, f.HtPackets); Num(b, f.HtAgeMs, "F3");
        Num(b, f.StTerrainMs, "F4"); Num(b, f.StFarMs, "F4"); Num(b, f.StStructMs, "F4");
        Num(b, f.StOsmMs, "F4"); Num(b, f.StForestMs, "F4"); Num(b, f.StWaterMs, "F4");
        Num(b, f.StAircraftMs, "F4"); Int(b, f.PendChunks); Int(b, f.PendStruct);
        Int(b, f.PendForest); Int(b, f.PendWater); Int(b, f.DrawCalls);
        b.Append(',').Append(f.OriginEpoch.ToString(c));
        Num(b, f.SpeedMps, "F3");
        Num(b, f.EngineMs, "F4"); Int(b, f.Smoothing); Int(b, f.CapFps);
        Num(b, f.JitMs, "F4"); Int(b, f.JitMethods); Int(b, f.ObsLoads); Num(b, f.ObsLoadMs, "F4");
        Num(b, f.PhysSimMs, "F4"); Num(b, f.PhysAiMs, "F4"); Num(b, f.PhysVisMs, "F4");
        Num(b, f.CpuWaitMs, "F4"); Int(b, f.FeltMarker); Num(b, f.CpuQueueMs, "F4");

        static void Num(StringBuilder sb, double v, string format)
        {
            sb.Append(',');
            sb.Append(double.IsFinite(v) ? v.ToString(format, CultureInfo.InvariantCulture) : "nan");
        }

        static void Int(StringBuilder sb, int v) =>
            sb.Append(',').Append(v.ToString(CultureInfo.InvariantCulture));
    }

    /// <summary>Nearest-rank percentile (the <c>[globe-profile]</c> convention).</summary>
    public static double Percentile(double[] sorted, double p)
    {
        if (sorted.Length == 0)
        {
            return double.NaN;
        }

        int index = (int)Math.Ceiling(sorted.Length * p) - 1;
        return sorted[Math.Clamp(index, 0, sorted.Length - 1)];
    }

    /// <summary>
    /// One-line JSON summary of the window: frame percentiles, spike (p95 − p50), judder
    /// (RMS of shown − frame), the ticks-per-frame histogram, GC and allocation totals.
    /// <c>tools/pacing_report.py</c> computes the full metric set from the CSV.
    /// </summary>
    public string SummaryJson(string csvPath, bool truncated, Action<Utf8JsonWriter>? writeExtra = null)
    {
        int n = Count;
        var frameMs = new double[n];
        double durationMs = 0.0;
        double judderSq = 0.0;
        int judderN = 0;
        var ticks = new int[10];
        int gc0 = 0, gc1 = 0, gc2 = 0, subViewports = 0, htPackets = 0;
        long jitMethods = 0, obsLoads = 0, feltMarkers = 0;
        double gcPauseMs = 0.0, allocKb = 0.0, allocTotalKb = 0.0, jitMs = 0.0, obsLoadMs = 0.0;
        for (int i = 0; i < n; i++)
        {
            ref readonly PacingFrame f = ref _frames[i];
            frameMs[i] = f.FrameMs;
            durationMs += f.FrameMs;
            double d = f.ShownMs - f.FrameMs;
            if (double.IsFinite(d))
            {
                judderSq += d * d;
                judderN++;
            }
            ticks[Math.Clamp(f.Ticks, 0, ticks.Length - 1)]++;
            gc0 += f.Gc0;
            gc1 += f.Gc1;
            gc2 += f.Gc2;
            gcPauseMs += f.GcPauseMs;
            allocKb += f.AllocKb;
            allocTotalKb += f.AllocTotalKb;
            subViewports += f.SubViewports;
            htPackets += f.HtPackets;
            jitMs += f.JitMs;
            jitMethods += f.JitMethods;
            obsLoads += f.ObsLoads;
            obsLoadMs += f.ObsLoadMs;
            feltMarkers += f.FeltMarker;
        }

        Array.Sort(frameMs);
        double seconds = durationMs / 1000.0;
        double p50 = Percentile(frameMs, 0.50);
        double p95 = Percentile(frameMs, 0.95);
        using var stream = new MemoryStream();
        using (var json = new Utf8JsonWriter(stream))
        {
            json.WriteStartObject();
            json.WriteString("csv", csvPath);
            json.WriteNumber("frames", n);
            json.WriteBoolean("truncated", truncated);
            json.WriteNumber("seconds", Round(seconds));
            json.WriteNumber("fps", Round(seconds > 0 ? n / seconds : 0.0));
            json.WriteNumber("p50_ms", Round(p50));
            json.WriteNumber("p95_ms", Round(p95));
            json.WriteNumber("p99_ms", Round(Percentile(frameMs, 0.99)));
            json.WriteNumber("max_ms", Round(n > 0 ? frameMs[^1] : double.NaN));
            json.WriteNumber("spike_ms", Round(p95 - p50));
            json.WriteNumber("judder_rms_ms", Round(judderN > 0 ? Math.Sqrt(judderSq / judderN) : double.NaN));
            json.WriteStartObject("ticks");
            for (int t = 0; t < ticks.Length; t++)
            {
                if (ticks[t] > 0)
                {
                    json.WriteNumber(t == ticks.Length - 1 ? $"{t}+" : t.ToString(CultureInfo.InvariantCulture), ticks[t]);
                }
            }
            json.WriteEndObject();
            json.WriteNumber("gc0", gc0);
            json.WriteNumber("gc1", gc1);
            json.WriteNumber("gc2", gc2);
            json.WriteNumber("gc_pause_ms", Round(gcPauseMs));
            json.WriteNumber("alloc_main_mb_s", Round(seconds > 0 ? allocKb / 1024.0 / seconds : 0.0));
            json.WriteNumber("alloc_total_mb_s", Round(seconds > 0 ? allocTotalKb / 1024.0 / seconds : 0.0));
            json.WriteNumber("subviewports", subViewports);
            json.WriteNumber("ht_packets", htPackets);
            json.WriteNumber("jit_ms", Round(jitMs));
            json.WriteNumber("jit_methods", jitMethods);
            json.WriteNumber("obs_loads", obsLoads);
            json.WriteNumber("obs_load_ms", Round(obsLoadMs));
            json.WriteNumber("felt_markers", feltMarkers);
            writeExtra?.Invoke(json);
            json.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray());

        static double Round(double v) => double.IsFinite(v) ? Math.Round(v, 3) : -1.0;
    }
}
