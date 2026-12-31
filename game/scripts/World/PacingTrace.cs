using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>World-side values the host scene fills once per traced frame.</summary>
public struct PacingWorldSample
{
    /// <summary>Simulation ticks executed so far (the host's tick counter).</summary>
    public long Tick;
    /// <summary>Absolute ENU position of the drawn player-aircraft node.</summary>
    public Vec3 AircraftAbs;
    /// <summary>Absolute ENU position of the drawn camera.</summary>
    public Vec3 CameraAbs;
    /// <summary>Player velocity, ENU m/s (only the direction and speed are used).</summary>
    public Vec3 Velocity;
    public double ViewYawDeg;
    public double ViewPitchDeg;
    public long HtPacketsTotal;
    public double HtAgeMs;
    public int PendChunks;
    public int PendStruct;
    public int PendForest;
    public int PendWater;
    public long OriginEpoch;
    public long ObsLoadsTotal;
    public double ObsLoadTotalMs;
}

/// <summary>
/// Spec 0038 frame-pacing trace behind <c>--pacing-trace &lt;file.csv&gt;</c> (off by default).
///
/// Two <see cref="PacingTraceProbe"/> nodes bracket every Godot iteration: one runs first in
/// the physics and idle passes (lowest priority value), one runs last. At the end of each
/// idle pass the trace stores one <see cref="PacingFrame"/> in a preallocated buffer — no
/// allocation, I/O or logging while measuring. The window starts <c>--pacing-warmup</c>
/// seconds (default 8) after the spawn hand-off and lasts <c>--pacing-seconds</c> (default
/// 25); then the CSV and a one-line <c>[pacing] {json}</c> summary are written, an optional
/// downscaled screenshot is saved, and the host quits. <c>--pacing-vsync off|on|adaptive|mailbox</c>
/// (default off) and <c>--pacing-max-fps</c> (default 0) set the presentation for the run;
/// <c>--pacing-cap &lt;setting&gt;</c> resolves a frame-rate-limit setting against the display refresh (<c>auto</c>
/// runs the automatic limit, spec 0038 L8) and
/// <c>--pacing-window-mode windowed|fullscreen|exclusive</c> switches the window mode (spec 0038, L4).
/// </summary>
public sealed class PacingTrace
{
    /// <summary>Fills the world-side sample; called once per frame after the hand-off.</summary>
    public delegate void WorldSampler(ref PacingWorldSample sample);

    private const int ScreenshotMaxWidth = 1200;
    private const int MaxFramesPerSecond = 1500;
    private const int InteractiveMaxFramesPerSecond = 300;
    private const int MaxInteractiveCapacity = 300_000;

    // Secondary-viewport re-render requests. Always counted (one int add, so the cockpits can
    // call it unconditionally); the trace reports the per-frame delta.
    private static int s_subViewportRequests;
    private static int s_interactiveSequence;

    private enum Phase { WaitingHandoff, Warmup, Recording, Done }

    private readonly Node _host;
    private readonly string _csvPath;
    private readonly string? _screenshotPath;
    private readonly double _warmupSeconds;
    private readonly double _windowSeconds;
    private readonly bool _interactive;
    private readonly WorldSampler _sampler;
    private readonly Action _onFinished;
    private readonly Rid _viewport;
    private readonly PacingTraceBuffer _buffer;
    private readonly double _tickMs;
    private readonly double _msPerTimestamp = 1000.0 / Stopwatch.Frequency;

    private Phase _phase = Phase.WaitingHandoff;
    private bool _truncated;
    private bool _wroteCsv;
    private string _renderSize = "unknown";
    private double _windowStartUnixMs;
    private long _handoffTs;
    private long _windowStartTs;
    private long _lastEndTs;
    private long _processStartTs;
    private long _physicsStartTs;
    private long _physicsAccum;
    private long _physSimAccum;
    private long _physAiAccum;
    private long _physVisAccum;
    private int _physSteps;

    private PacingWorldSample _sample;
    private bool _havePrev;
    private long _prevTick;
    private Vec3 _prevAircraft;
    private Vec3 _prevCamera;
    private int _prevGc0;
    private int _prevGc1;
    private int _prevGc2;
    private TimeSpan _prevPause;
    private long _prevAllocMain;
    private long _prevAllocTotal;
    private TimeSpan _prevJitTime;
    private long _prevJitMethods;
    private long _prevObsLoads;
    private double _prevObsLoadMs;
    private int _prevSubViewports;
    private long _prevHtPackets;
    private int _pendingMarkers;
    private readonly SchedulerWait _schedulerWait = new();
    private double _prevQueueMs = double.NaN;

    private PacingTrace(
        Node host, string csvPath, string? screenshotPath, double warmupSeconds, double windowSeconds,
        bool interactive, WorldSampler sampler, Action onFinished)
    {
        _host = host;
        _csvPath = csvPath;
        _screenshotPath = screenshotPath;
        _warmupSeconds = warmupSeconds;
        _windowSeconds = windowSeconds;
        _interactive = interactive;
        _sampler = sampler;
        _onFinished = onFinished;
        _viewport = host.GetViewport().GetViewportRid();
        _tickMs = 1000.0 / Engine.PhysicsTicksPerSecond;
        int fpsEstimate = interactive ? InteractiveMaxFramesPerSecond : MaxFramesPerSecond;
        int rawCapacity = (int)Math.Ceiling(windowSeconds * fpsEstimate) + 256;
        int capacity = interactive ? Math.Min(MaxInteractiveCapacity, rawCapacity) : rawCapacity;
        _buffer = new PacingTraceBuffer(capacity);
    }

    /// <summary>A cockpit asked a secondary viewport to re-render this frame.</summary>
    public static void CountSubViewportRender() => s_subViewportRequests++;

    /// <summary>
    /// Creates the trace when <c>--pacing-trace</c> is given: applies the VSync mode and the
    /// frame cap, enables render-time measurement and adds the two probes under
    /// <paramref name="host"/>. Returns null when the flag is absent.
    /// </summary>
    public static PacingTrace? FromCommandLine(
        Node host, Func<string, string?> readOption, WorldSampler sampler, Action onFinished)
    {
        string? csvPath = readOption("--pacing-trace");
        if (csvPath is null)
        {
            return null;
        }

        bool interactive = HasCmdlineFlag("--pacing-interactive");
        double warmup = ParseNonNegative(readOption("--pacing-warmup"), interactive ? 2.0 : 8.0);
        double seconds = Math.Max(1.0, ParseNonNegative(readOption("--pacing-seconds"), interactive ? 600.0 : 25.0));
        string? explicitVsync = readOption("--pacing-vsync");
        string vsyncOption = explicitVsync ?? "off";
        DisplayServer.VSyncMode vsync = vsyncOption.ToLowerInvariant() switch
        {
            "on" or "enabled" => DisplayServer.VSyncMode.Enabled,
            "adaptive" => DisplayServer.VSyncMode.Adaptive,
            "mailbox" => DisplayServer.VSyncMode.Mailbox,
            "off" or "disabled" => DisplayServer.VSyncMode.Disabled,
            _ => (DisplayServer.VSyncMode)(-1),
        };
        if ((int)vsync < 0)
        {
            GD.PushError($"--pacing-vsync must be off|on|adaptive|mailbox, got '{vsyncOption}'; using off");
            vsync = DisplayServer.VSyncMode.Disabled;
        }

        bool applyVsync = (!interactive || explicitVsync is not null) && DisplayServer.GetName() != "headless";
        if (applyVsync)
        {
            DisplayServer.WindowSetVsyncMode(vsync);
        }

        bool hasMaxFps = int.TryParse(readOption("--pacing-max-fps"), NumberStyles.Integer, CultureInfo.InvariantCulture,
            out int maxFps) && maxFps >= 0;
        string? capOption = readOption("--pacing-cap");
        bool autoCap = false;

        if (DisplayServer.GetName() != "headless" && (!interactive || hasMaxFps || capOption is not null))
        {
            if (hasMaxFps)
            {
                FrameClockGovernor.Instance?.SetAutoCap(false);
                Engine.MaxFps = maxFps;
            }
            else if (capOption is not null)
            {
                // Spec 0038 (L4): --pacing-cap <off|refresh|half_refresh|third_refresh|60|90|120|auto>
                // resolves the setting against the display refresh like the Frame-rate limit option.
                FrameRateCapSetting cap = DisplayPacingModel.ParseFrameRateCap(capOption);
                if (!string.Equals(DisplayPacingModel.ToConfigString(cap), capOption.Trim(),
                        StringComparison.OrdinalIgnoreCase))
                {
                    GD.PushError($"--pacing-cap must be off|refresh|half_refresh|third_refresh|60|90|120|auto, got '{capOption}'; using off");
                    FrameClockGovernor.Instance?.SetAutoCap(false);
                    Engine.MaxFps = 0;
                }
                else if (cap == FrameRateCapSetting.Auto)
                {
                    // Spec 0038 L8: the automatic limit, run by FrameClockGovernor (applied below, after the window mode).
                    autoCap = true;
                }
                else
                {
                    FrameClockGovernor.Instance?.SetAutoCap(false);
                    Engine.MaxFps = DisplayPacingModel.ResolveCapFps(cap, DisplayPacingApplier.CurrentRefreshRateHz());
                }
            }
            else if (vsync == DisplayServer.VSyncMode.Disabled)
            {
                // Raw VSync-off runs stay uncapped unless a cap was explicitly requested.
                FrameClockGovernor.Instance?.SetAutoCap(false);
                Engine.MaxFps = 0;
            }
            else if (GameSettings.FrameRateCap == FrameRateCapSetting.Auto)
            {
                // VSync-on/adaptive/mailbox runs without an explicit cap exercise the default FrameRateCap setting.
                autoCap = true;
            }
            else
            {
                FrameClockGovernor.Instance?.SetAutoCap(false);
                Engine.MaxFps = DisplayPacingModel.ResolveCapFps(
                    GameSettings.FrameRateCap, DisplayPacingApplier.CurrentRefreshRateHz());
            }
        }

        // --pacing-window-mode windowed|fullscreen|exclusive: borderless / exclusive fullscreen runs.
        string? windowMode = readOption("--pacing-window-mode");
        if (windowMode is not null && DisplayServer.GetName() != "headless")
        {
            switch (windowMode.ToLowerInvariant())
            {
                case "windowed":
                    DisplayServer.WindowSetMode(DisplayServer.WindowMode.Windowed);
                    break;
                case "fullscreen":
                    DisplayServer.WindowSetMode(DisplayServer.WindowMode.Fullscreen);
                    break;
                case "exclusive":
                    DisplayServer.WindowSetMode(DisplayServer.WindowMode.ExclusiveFullscreen);
                    break;
                default:
                    GD.PushError($"--pacing-window-mode must be windowed|fullscreen|exclusive, got '{windowMode}'");
                    break;
            }
        }

        if (autoCap)
        {
            Engine.MaxFps = 0;
            FrameClockGovernor.Ensure()?.SetAutoCap(true);
        }

        if (!interactive || explicitVsync is not null || hasMaxFps || capOption is not null || windowMode is not null)
        {
            FrameClockGovernor.Instance?.Reconfigure();
        }

        string fullPath = Path.GetFullPath(csvPath);
        if (interactive)
        {
            fullPath = ResolveInteractiveCsvPath(fullPath);
        }

        Directory.CreateDirectory(Path.GetDirectoryName(fullPath) ?? ".");
        var trace = new PacingTrace(
            host, fullPath, readOption("--pacing-screenshot"), warmup, seconds, interactive, sampler, onFinished);
        PerfTrace.Pacing = true;
        RenderingServer.ViewportSetMeasureRenderTime(trace._viewport, true);

        host.AddChild(PacingTraceProbe.Create(trace, isEnd: false));
        host.AddChild(PacingTraceProbe.Create(trace, isEnd: true));
        string activeVsync = DisplayServer.GetName() == "headless"
            ? "headless"
            : DisplayServer.WindowGetVsyncMode().ToString();
        GD.Print(FormattableString.Invariant(
            $"[pacing] armed csv={fullPath} interactive={interactive} warmup={warmup:F1}s seconds={seconds:F1}s vsync={activeVsync} maxFps={Engine.MaxFps}"));
        return trace;
    }

    /// <summary>The spawn hand-off finished: the warm-up clock starts now.</summary>
    public void MarkHandoff()
    {
        if (_phase == Phase.WaitingHandoff)
        {
            _handoffTs = Stopwatch.GetTimestamp();
            _phase = Phase.Warmup;
        }
    }

    internal void PhysicsBegin() => _physicsStartTs = Stopwatch.GetTimestamp();

    internal void PhysicsEnd()
    {
        _physicsAccum += Stopwatch.GetTimestamp() - _physicsStartTs;
        _physSteps++;
    }

    internal void AddPhysicsSplit(long simTicks, long aiTicks, long visTicks)
    {
        _physSimAccum += simTicks;
        _physAiAccum += aiTicks;
        _physVisAccum += visTicks;
    }

    /// <summary>Records an owner-pressed "felt stutter" marker for the current frame.</summary>
    public void MarkFeltStutter() => _pendingMarkers++;

    /// <summary>Writes any in-progress interactive recording cleanly when exiting the scene/window.</summary>
    public void FlushIfRecording()
    {
        if (_phase == Phase.Recording && !_wroteCsv && _buffer.Count > 0)
        {
            _phase = Phase.Done;
            WriteCsvAndSummary(captureImage: false);
        }
        else
        {
            _phase = Phase.Done;
        }
    }

    internal void ProcessBegin() => _processStartTs = Stopwatch.GetTimestamp();

    /// <summary>End of the idle pass: the pose is now what Godot draws next.</summary>
    internal void ProcessEnd()
    {
        long now = Stopwatch.GetTimestamp();
        if (_phase is Phase.WaitingHandoff or Phase.Done)
        {
            EndFrame(now);
            return;
        }

        if (_host.GetTree().Paused)
        {
            _havePrev = false;
            _pendingMarkers = 0;
            EndFrame(now);
            return;
        }

        _sampler(ref _sample);
        ReportPipelineCompilations(now);
        int gc0 = GC.CollectionCount(0);
        int gc1 = GC.CollectionCount(1);
        int gc2 = GC.CollectionCount(2);
        TimeSpan pause = GC.GetTotalPauseDuration();
        long allocMain = GC.GetAllocatedBytesForCurrentThread();
        long allocTotal = GC.GetTotalAllocatedBytes(false);
        TimeSpan jitTime = JitInfo.GetCompilationTime(currentThread: true);
        long jitMethods = JitInfo.GetCompiledMethodCount(currentThread: true);
        int subViewports = s_subViewportRequests;
        double queueMs = _schedulerWait.TotalMs();

        bool finish = false;
        if (_phase == Phase.Recording && _havePrev)
        {
            PacingFrame f = default;
            f.TMs = (now - _windowStartTs) * _msPerTimestamp;
            f.FrameMs = (now - _lastEndTs) * _msPerTimestamp;
            f.Ticks = (int)(_sample.Tick - _prevTick);
            f.SimMs = f.Ticks * _tickMs;
            f.ShownMs = PacingTraceBuffer.ShownMilliseconds(_sample.AircraftAbs - _prevAircraft, _sample.Velocity);
            f.ShownCamMs = PacingTraceBuffer.ShownMilliseconds(_sample.CameraAbs - _prevCamera, _sample.Velocity);
            f.PhysSteps = _physSteps;
            f.PhysicsMs = _physicsAccum * _msPerTimestamp;
            f.ProcessMs = (now - _processStartTs) * _msPerTimestamp;
            f.OtherMs = f.FrameMs - f.ProcessMs - f.PhysicsMs;
            f.RenderCpuMs = RenderingServer.ViewportGetMeasuredRenderTimeCpu(_viewport);
            f.RenderSetupMs = RenderingServer.GetFrameSetupTimeCpu();
            f.GpuMs = RenderingServer.ViewportGetMeasuredRenderTimeGpu(_viewport);
            f.Gc0 = gc0 - _prevGc0;
            f.Gc1 = gc1 - _prevGc1;
            f.Gc2 = gc2 - _prevGc2;
            f.GcPauseMs = (pause - _prevPause).TotalMilliseconds;
            f.AllocKb = (allocMain - _prevAllocMain) / 1024.0;
            f.AllocTotalKb = (allocTotal - _prevAllocTotal) / 1024.0;
            f.SubViewports = subViewports - _prevSubViewports;
            f.ViewYawDeg = _sample.ViewYawDeg;
            f.ViewPitchDeg = _sample.ViewPitchDeg;
            f.HtPackets = (int)(_sample.HtPacketsTotal - _prevHtPackets);
            f.HtAgeMs = _sample.HtAgeMs;
            PerfTrace.ReadStreaming(
                out f.StTerrainMs, out f.StFarMs, out f.StStructMs, out f.StOsmMs,
                out f.StForestMs, out f.StWaterMs, out f.StAircraftMs);
            f.PendChunks = _sample.PendChunks;
            f.PendStruct = _sample.PendStruct;
            f.PendForest = _sample.PendForest;
            f.PendWater = _sample.PendWater;
            f.DrawCalls = (int)Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame);
            f.OriginEpoch = _sample.OriginEpoch;
            f.SpeedMps = Math.Sqrt(_sample.Velocity.Dot(_sample.Velocity));
            f.EngineMs = _host.GetProcessDeltaTime() * 1000.0;
            f.Smoothing = OS.DeltaSmoothing ? 1 : 0;
            f.CapFps = Engine.MaxFps;
            f.JitMs = Math.Max(0.0, (jitTime - _prevJitTime).TotalMilliseconds);
            f.JitMethods = (int)Math.Max(0L, jitMethods - _prevJitMethods);
            f.ObsLoads = (int)Math.Max(0L, _sample.ObsLoadsTotal - _prevObsLoads);
            f.ObsLoadMs = Math.Max(0.0, _sample.ObsLoadTotalMs - _prevObsLoadMs);
            f.PhysSimMs = _physSimAccum * _msPerTimestamp;
            f.PhysAiMs = _physAiAccum * _msPerTimestamp;
            f.PhysVisMs = _physVisAccum * _msPerTimestamp;
            f.CpuWaitMs = f.OtherMs - f.RenderCpuMs - f.RenderSetupMs;
            f.CpuQueueMs = queueMs - _prevQueueMs;
            f.FeltMarker = _pendingMarkers;
            _pendingMarkers = 0;
            if (!_buffer.TryAppend(in f))
            {
                _truncated = true;
                finish = true;
            }
            else if (f.TMs >= _windowSeconds * 1000.0)
            {
                finish = true;
            }
        }
        else if (_phase == Phase.Warmup && (now - _handoffTs) * _msPerTimestamp >= _warmupSeconds * 1000.0)
        {
            _phase = Phase.Recording;
            _windowStartTs = now;
            PerfTrace.StartSpanClock(now);
            // Wall clock of t_ms = 0, so the report can test whether spikes lock to the system
            // clock's seconds (a periodic source outside this process).
            _windowStartUnixMs = (DateTime.UtcNow - DateTime.UnixEpoch).TotalMilliseconds;
            _renderSize = ReadViewportSizeText();
            _pendingMarkers = 0;
        }

        _prevTick = _sample.Tick;
        _prevAircraft = _sample.AircraftAbs;
        _prevCamera = _sample.CameraAbs;
        _prevGc0 = gc0;
        _prevGc1 = gc1;
        _prevGc2 = gc2;
        _prevPause = pause;
        _prevAllocMain = allocMain;
        _prevAllocTotal = allocTotal;
        _prevJitTime = jitTime;
        _prevJitMethods = jitMethods;
        _prevObsLoads = _sample.ObsLoadsTotal;
        _prevObsLoadMs = _sample.ObsLoadTotalMs;
        _prevSubViewports = subViewports;
        _prevHtPackets = _sample.HtPacketsTotal;
        _prevQueueMs = queueMs;
        _havePrev = true;
        EndFrame(now);
        if (finish)
        {
            Finish();
        }
    }

    private static readonly Performance.Monitor[] s_pipelineMonitors =
    [
        Performance.Monitor.PipelineCompilationsCanvas, Performance.Monitor.PipelineCompilationsMesh,
        Performance.Monitor.PipelineCompilationsSurface, Performance.Monitor.PipelineCompilationsDraw,
        Performance.Monitor.PipelineCompilationsSpecialization,
    ];

    private readonly double[] _pipelines = new double[s_pipelineMonitors.Length];

    /// <summary>Prints a line when the renderer compiled a pipeline: a new material or effect in flight.</summary>
    private void ReportPipelineCompilations(long now)
    {
        for (int i = 0; i < s_pipelineMonitors.Length; i++)
        {
            double count = Performance.GetMonitor(s_pipelineMonitors[i]);
            if (_phase == Phase.Recording && count > _pipelines[i])
            {
                GD.Print(FormattableString.Invariant(
                    $"[span] t={(now - _windowStartTs) * _msPerTimestamp / 1000.0:F2}s {s_pipelineMonitors[i]} +{count - _pipelines[i]:F0}"));
            }

            _pipelines[i] = count;
        }
    }

    private void EndFrame(long now)
    {
        _lastEndTs = now;
        _physicsAccum = 0;
        _physSimAccum = 0;
        _physAiAccum = 0;
        _physVisAccum = 0;
        _physSteps = 0;
    }

    private void Finish()
    {
        _phase = Phase.Done;
        _schedulerWait.Dispose();
        WriteCsvAndSummary(captureImage: !_interactive);
        if (!_interactive)
        {
            _onFinished();
        }
    }

    private void WriteCsvAndSummary(bool captureImage)
    {
        if (_wroteCsv)
        {
            return;
        }

        _wroteCsv = true;
        Image? image = null;
        if (captureImage)
        {
            // The last drawn frame: its size is the real 3D render size (the window can be
            // clamped by the desktop), and it is the optional end-of-window screenshot.
            image = _host.GetViewport().GetTexture().GetImage();
            _renderSize = image is null
                ? ReadViewportSizeText()
                : FormattableString.Invariant($"{image.GetWidth()}x{image.GetHeight()}");
        }
        else if (_renderSize == "unknown")
        {
            _renderSize = ReadViewportSizeText();
        }

        string meta = MetaJson();
        try
        {
            using var writer = new StreamWriter(_csvPath, append: false, new UTF8Encoding(false));
            _buffer.WriteCsv(writer, meta);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            GD.PushError($"[pacing] cannot write {_csvPath}: {ex.Message}");
        }

        GD.Print("[pacing] " + _buffer.SummaryJson(_csvPath, _truncated, WriteMetaFields));
        if (captureImage && _screenshotPath is not null)
        {
            SaveScreenshot(image, _screenshotPath);
        }
    }

    private string ReadViewportSizeText()
    {
        if (_host.IsInsideTree() && DisplayServer.GetName() != "headless")
        {
            if (_host.GetViewport()?.GetTexture() is { } tex)
            {
                Vector2 texSize = tex.GetSize();
                int w = (int)Math.Round(texSize.X);
                int h = (int)Math.Round(texSize.Y);
                if (w > 0 && h > 0)
                {
                    return FormattableString.Invariant($"{w}x{h}");
                }
            }
        }

        Vector2I win = DisplayServer.WindowGetSize();
        return win.X > 0 && win.Y > 0
            ? FormattableString.Invariant($"{win.X}x{win.Y}")
            : "unknown";
    }

    private static bool HasCmdlineFlag(string flag)
    {
        foreach (string arg in OS.GetCmdlineUserArgs())
        {
            if (string.Equals(arg, flag, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    private static string ResolveInteractiveCsvPath(string fullPath)
    {
        int seq = ++s_interactiveSequence;
        if (seq == 1 && !File.Exists(fullPath))
        {
            return fullPath;
        }

        string dir = Path.GetDirectoryName(fullPath) ?? ".";
        string stem = Path.GetFileNameWithoutExtension(fullPath);
        string ext = Path.GetExtension(fullPath);
        int suffix = Math.Max(2, seq);
        string candidate;
        do
        {
            candidate = Path.Combine(dir, FormattableString.Invariant($"{stem}-{suffix}{ext}"));
            suffix++;
        }
        while (File.Exists(candidate));

        return candidate;
    }

    private static void SaveScreenshot(Image? image, string path)
    {
        if (image is null || image.GetWidth() <= 0)
        {
            GD.PushError("[pacing] screenshot: no viewport image");
            return;
        }

        int width = image.GetWidth();
        int height = image.GetHeight();
        if (width > ScreenshotMaxWidth)
        {
            int scaledHeight = (int)Math.Round(height * (double)ScreenshotMaxWidth / width);
            image.Resize(ScreenshotMaxWidth, scaledHeight, Image.Interpolation.Lanczos);
        }

        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path)) ?? ".");
        Error error = image.SavePng(path);
        GD.Print(error == Error.Ok
            ? $"[pacing] screenshot {width}x{height} -> {image.GetWidth()}x{image.GetHeight()} {path}"
            : $"[pacing] screenshot failed: {error}");
    }

    private string MetaJson()
    {
        using var stream = new MemoryStream();
        using (var json = new Utf8JsonWriter(stream))
        {
            json.WriteStartObject();
            WriteMetaFields(json);
            json.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray());
    }

    private void WriteMetaFields(Utf8JsonWriter json)
    {
        Vector2I size = DisplayServer.WindowGetSize();
        bool headless = DisplayServer.GetName() == "headless";
        json.WriteString("vsync", headless ? "headless" : DisplayServer.WindowGetVsyncMode().ToString());
        json.WriteNumber("max_fps", Engine.MaxFps);
        json.WriteString("window_mode", headless ? "headless" : DisplayServer.WindowGetMode().ToString());
        json.WriteNumber("refresh_hz", headless ? -1.0 : Math.Round(DisplayServer.ScreenGetRefreshRate(), 3));
        json.WriteString("size", FormattableString.Invariant($"{size.X}x{size.Y}"));
        json.WriteString("render_size", _renderSize);
        json.WriteString("quality", GraphicsQualityModel.ToConfigString(GameSettings.GraphicsQuality));
        json.WriteNumber("physics_hz", Engine.PhysicsTicksPerSecond);
        json.WriteNumber("window_start_unix_ms", Math.Round(_windowStartUnixMs, 3));
        json.WriteBoolean("interactive", _interactive);
        json.WriteNumber("warmup_s", _warmupSeconds);
        json.WriteNumber("window_s", _windowSeconds);
        json.WriteString("adapter", RenderingServer.GetVideoAdapterName());
        json.WriteString("godot", (string)Engine.GetVersionInfo()["string"]);
        json.WriteString("args", string.Join(" ", OS.GetCmdlineUserArgs()));
    }

    private static double ParseNonNegative(string? text, double fallback) =>
        double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double value)
            && double.IsFinite(value) && value >= 0.0
            ? value
            : fallback;
}
