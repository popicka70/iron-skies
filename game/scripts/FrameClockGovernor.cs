using System;
using System.Diagnostics;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Spec 0038 L8: runs the frame-clock policy (<see cref="FrameClockPolicy"/>: Godot's delta smoothing
/// only while the frame rate holds a whole-number cadence) once per frame. One instance under the
/// scene-tree root, installed by <see cref="DisplayPacingApplier.Apply"/>, so the launcher, single player
/// and multiplayer share it and it survives scene changes.
/// <para>
/// Not installed on the headless display server or with <c>--fixed-fps</c> (the engine then ignores the
/// frame clock; gate runs and frame-dump captures stay untouched). <c>--frame-delta-smoothing on|off</c>
/// fixes <c>OS.DeltaSmoothing</c> for the run and disables the policy. Every switch is logged once as
/// <c>[display] frame clock …</c>.
/// </para>
/// </summary>
public sealed partial class FrameClockGovernor : Node
{
    private static FrameClockGovernor? s_instance;

    private readonly FrameClockPolicy _clock = new();
    private readonly double _msPerTimestamp = 1000.0 / Stopwatch.Frequency;

    private bool _policyEnabled;
    private long _lastTimestamp;
    private long _iterationTimestamp;
    private ulong _iterationFrame = ulong.MaxValue;
    private double _sinceConfigMs;

    /// <summary>The installed governor, or null (headless, <c>--fixed-fps</c>, not yet installed).</summary>
    public static FrameClockGovernor? Instance => s_instance;

    /// <summary>
    /// Installs the governor once (deferred under the scene-tree root) and returns it; null where the
    /// frame clock does not apply. Safe to call again on every settings apply.
    /// </summary>
    public static FrameClockGovernor? Ensure()
    {
        if (s_instance is not null && IsInstanceValid(s_instance))
        {
            return s_instance;
        }

        if (DisplayServer.GetName() == "headless" || HasEngineArg("--fixed-fps")
            || Engine.GetMainLoop() is not SceneTree tree)
        {
            return null;
        }

        var governor = new FrameClockGovernor
        {
            Name = "FrameClockGovernor",
            ProcessMode = ProcessModeEnum.Always,
            // First in the physics and idle passes: the frame interval is taken where the engine
            // iteration starts (see MarkIteration), the point Godot times its own frame delta.
            ProcessPriority = int.MinValue,
            ProcessPhysicsPriority = int.MinValue,
        };
        governor.ConfigureOverride();
        s_instance = governor;
        tree.Root.CallDeferred(Node.MethodName.AddChild, governor);
        return governor;
    }

    /// <summary>Re-reads refresh rate, VSync mode and cap (settings applied, window changed).</summary>
    public void Reconfigure()
    {
        double refreshHz = DisplayPacingApplier.CurrentRefreshRateHz();
        DisplayServer.VSyncMode vsync = DisplayServer.WindowGetVsyncMode();
        ConfigureClock(refreshHz, vsync);
    }

    public override void _Ready()
    {
        MarkIteration();
        _lastTimestamp = _iterationTimestamp;
        Reconfigure();
        if (_policyEnabled)
        {
            OS.DeltaSmoothing = _clock.Smoothing;
            LogClock();
        }
    }

    public override void _ExitTree()
    {
        if (s_instance == this)
        {
            s_instance = null;
        }
    }

    public override void _PhysicsProcess(double delta) => MarkIteration();

    public override void _Process(double delta)
    {
        MarkIteration();
        long now = _iterationTimestamp;
        double rawMs = (now - _lastTimestamp) * _msPerTimestamp;
        _lastTimestamp = now;

        // Cheap re-read of what can change without a settings apply (a pacing run's own cap, the
        // compositor's VSync answer) once per second.
        _sinceConfigMs += rawMs;
        if (_sinceConfigMs >= 1000.0)
        {
            _sinceConfigMs = 0.0;
            ConfigureClock(DisplayPacingApplier.CurrentRefreshRateHz(), DisplayServer.WindowGetVsyncMode());
        }

        if (_policyEnabled && _clock.Push(rawMs, delta * 1000.0))
        {
            OS.DeltaSmoothing = _clock.Smoothing;
            LogClock();
        }
    }

    /// <summary>
    /// Timestamps the start of the engine iteration: its first physics tick, or its idle pass when it
    /// ran none. Measured after the physics ticks, a stall inside a tick would land one frame before
    /// Godot's own frame delta counts it.
    /// </summary>
    private void MarkIteration()
    {
        ulong frame = Engine.GetProcessFrames();
        if (frame != _iterationFrame)
        {
            _iterationFrame = frame;
            _iterationTimestamp = Stopwatch.GetTimestamp();
        }
    }

    private void ConfigureClock(double refreshHz, DisplayServer.VSyncMode vsync)
    {
        if (!_policyEnabled)
        {
            return;
        }

        // The launcher draws no motion worth smoothing, and Godot locks its rate estimate for good after
        // about 1,200 smoothed frames: smoothing there would pin it to the menu's rate (160 at 160 Hz)
        // before the flight can hold a capped divisor. Treat the launcher as "no cadence".
        bool flightScene = !IsInsideTree() || GetTree().CurrentScene is not Launcher;
        if (_clock.Configure(refreshHz, Engine.MaxFps, flightScene && vsync == DisplayServer.VSyncMode.Enabled))
        {
            OS.DeltaSmoothing = _clock.Smoothing;
            LogClock();
        }
    }

    private void ConfigureOverride()
    {
        string? forced = ReadUserOption("--frame-delta-smoothing");
        if (forced is "on" or "off")
        {
            _policyEnabled = false;
            OS.DeltaSmoothing = forced == "on";
            GD.Print($"[display] frame clock smoothing={forced} (fixed by --frame-delta-smoothing)");
            return;
        }

        _policyEnabled = true;
        OS.DeltaSmoothing = false;
    }

    private void LogClock()
    {
        GD.Print(string.Create(CultureInfo.InvariantCulture,
            $"[display] frame clock smoothing={(_clock.Smoothing ? "on" : "off")} cadence={_clock.CadenceFps} reason={FrameClockPolicy.ToLogString(_clock.Reason)} candidates={_clock.CandidateCount} maxFps={Engine.MaxFps} t={Time.GetTicksMsec() / 1000.0:F1}s"));
    }

    private static bool HasEngineArg(string flag)
    {
        foreach (string arg in OS.GetCmdlineArgs())
        {
            if (string.Equals(arg, flag, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    private static string? ReadUserOption(string flag)
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (string.Equals(args[i], flag, StringComparison.Ordinal))
            {
                return args[i + 1];
            }
        }

        return null;
    }
}
