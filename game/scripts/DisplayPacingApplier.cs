using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Applies the persisted VSync mode and frame-rate cap (spec 0038, lane L4) to the window and the
/// engine: <c>DisplayServer.WindowSetVsyncMode</c> and <c>Engine.MaxFps</c>. Called from
/// <see cref="GameSettings.ApplyDisplay"/> at startup and again by both settings menus on every change,
/// so single-player, multiplayer, the launcher and the in-game menu share one path. It also installs the
/// <see cref="FrameClockGovernor"/> (spec 0038 L8: frame-clock policy and the <c>auto</c> limit), which
/// owns <c>Engine.MaxFps</c> while the limit is <c>auto</c>.
/// <para>
/// Diagnostic and benchmark runs keep winning: with <c>--globe-profile</c>, <c>--traversal-test</c>,
/// <c>--benchmark</c> or <c>--pacing-trace</c> on the command line, and on the headless display server
/// (fast-forwarded tests), the settings are not applied and those modes' own VSync/cap rules stand.
/// </para>
/// </summary>
public static class DisplayPacingApplier
{
    private static readonly string[] DiagnosticFlags =
    [
        "--globe-profile",
        "--traversal-test",
        "--benchmark",
        "--pacing-trace",
    ];

    private static bool? s_diagnosticRun;
    private static string s_lastLogged = "";

    /// <summary>
    /// True when the command line asks for a measurement mode that owns VSync and the frame cap.
    /// </summary>
    public static bool DiagnosticRun => s_diagnosticRun ??= DetectDiagnosticRun(OS.GetCmdlineUserArgs());

    public static DisplayServer.VSyncMode ToEngine(DisplayVsyncMode mode) => mode switch
    {
        DisplayVsyncMode.Adaptive => DisplayServer.VSyncMode.Adaptive,
        DisplayVsyncMode.Mailbox => DisplayServer.VSyncMode.Mailbox,
        DisplayVsyncMode.Off => DisplayServer.VSyncMode.Disabled,
        _ => DisplayServer.VSyncMode.Enabled,
    };

    /// <summary>Refresh rate of the screen the window is on; <c>0</c> when the platform cannot say.</summary>
    public static double CurrentRefreshRateHz()
    {
        double hz = DisplayServer.ScreenGetRefreshRate(DisplayServer.WindowGetCurrentScreen());
        return DisplayPacingModel.IsPlausibleRefresh(hz) ? hz : 0.0;
    }

    /// <summary>Applies <see cref="GameSettings.VsyncMode"/> and <see cref="GameSettings.FrameRateCap"/>.</summary>
    public static void Apply()
    {
        if (DisplayServer.GetName() == "headless")
        {
            return;
        }

        // Spec 0038 L8: the frame-clock policy is default behaviour, so it also runs in diagnostic runs.
        FrameClockGovernor? governor = FrameClockGovernor.Ensure();
        if (DiagnosticRun)
        {
            governor?.Reconfigure();
            return;
        }

        DisplayServer.VSyncMode wanted = ToEngine(GameSettings.VsyncMode);
        if (DisplayServer.WindowGetVsyncMode() != wanted)
        {
            DisplayServer.WindowSetVsyncMode(wanted);
        }

        double refreshHz = CurrentRefreshRateHz();
        bool auto = GameSettings.FrameRateCap == FrameRateCapSetting.Auto && governor is not null;
        governor?.SetAutoCap(auto);
        int capFps = auto ? governor!.AutoCapFps : DisplayPacingModel.ResolveCapFps(GameSettings.FrameRateCap, refreshHz);
        if (Engine.MaxFps != capFps)
        {
            Engine.MaxFps = capFps;
        }

        governor?.Reconfigure();

        string state = string.Create(CultureInfo.InvariantCulture,
            $"vsync={DisplayPacingModel.ToConfigString(GameSettings.VsyncMode)} engine={DisplayServer.WindowGetVsyncMode()} cap={DisplayPacingModel.ToConfigString(GameSettings.FrameRateCap)} maxFps={Engine.MaxFps} refresh={refreshHz:F2}");
        if (state != s_lastLogged)
        {
            s_lastLogged = state;
            GD.Print("[display] " + state);
        }
    }

    internal static bool DetectDiagnosticRun(string[] userArgs)
    {
        foreach (string arg in userArgs)
        {
            foreach (string flag in DiagnosticFlags)
            {
                if (string.Equals(arg, flag, StringComparison.Ordinal))
                {
                    return true;
                }
            }
        }

        return false;
    }
}
