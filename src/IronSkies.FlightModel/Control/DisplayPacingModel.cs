using System;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Presentation (VSync) mode the player picks; maps one to one onto Godot's
/// <c>DisplayServer.VSyncMode</c>. <see cref="On"/> is today's engine default.
/// </summary>
public enum DisplayVsyncMode
{
    On = 0,
    Adaptive = 1,
    Mailbox = 2,
    Off = 3,
}

/// <summary>
/// Frame-rate limiter the player picks. <see cref="Auto"/> (spec 0038 L8, default) caps at the largest
/// refresh divisor the game currently holds (<see cref="AutoFrameCapModel"/>); it is last so the menu
/// index equals the enum value. <see cref="Off"/> is uncapped (only the VSync mode paces the game).
/// The refresh-relative values resolve against the display refresh rate.
/// </summary>
public enum FrameRateCapSetting
{
    Off = 0,
    Refresh = 1,
    HalfRefresh = 2,
    ThirdRefresh = 3,
    Fps60 = 4,
    Fps90 = 5,
    Fps120 = 6,
    Auto = 7,
}

/// <summary>
/// Engine-free model of the VSync-mode and frame-rate-cap settings (spec 0038, lane L4): menu order,
/// <c>settings.cfg</c> strings and the cap in frames per second for a given display refresh rate.
/// </summary>
public static class DisplayPacingModel
{
    public const DisplayVsyncMode DefaultVsyncMode = DisplayVsyncMode.On;
    public const FrameRateCapSetting DefaultFrameRateCap = FrameRateCapSetting.Auto;

    /// <summary>Refresh rates outside this range are treated as "unknown" (compositors report -1 or 0).</summary>
    public const double MinPlausibleRefreshHz = 24.0;
    public const double MaxPlausibleRefreshHz = 1000.0;

    /// <summary>Every VSync mode in menu order (allocation-free enumeration).</summary>
    public static ReadOnlySpan<DisplayVsyncMode> VsyncModes =>
    [
        DisplayVsyncMode.On,
        DisplayVsyncMode.Adaptive,
        DisplayVsyncMode.Mailbox,
        DisplayVsyncMode.Off,
    ];

    /// <summary>Every frame-rate cap in menu order (allocation-free enumeration).</summary>
    public static ReadOnlySpan<FrameRateCapSetting> FrameRateCaps =>
    [
        FrameRateCapSetting.Off,
        FrameRateCapSetting.Refresh,
        FrameRateCapSetting.HalfRefresh,
        FrameRateCapSetting.ThirdRefresh,
        FrameRateCapSetting.Fps60,
        FrameRateCapSetting.Fps90,
        FrameRateCapSetting.Fps120,
        FrameRateCapSetting.Auto,
    ];

    public static bool IsPlausibleRefresh(double refreshHz) =>
        double.IsFinite(refreshHz) && refreshHz >= MinPlausibleRefreshHz && refreshHz <= MaxPlausibleRefreshHz;

    /// <summary>
    /// True when the CLI flags ask for a non-interactive benchmark/profiling mode that owns VSync
    /// and the frame cap. Pairing <c>--pacing-trace</c> with <c>--pacing-interactive</c>
    /// preserves the player's saved display settings (spec 0042).
    /// </summary>
    public static bool IsDiagnosticRun(ReadOnlySpan<string> userArgs)
    {
        bool pacingTrace = false;
        bool pacingInteractive = false;
        foreach (string arg in userArgs)
        {
            if (string.Equals(arg, "--globe-profile", StringComparison.Ordinal)
                || string.Equals(arg, "--traversal-test", StringComparison.Ordinal)
                || string.Equals(arg, "--benchmark", StringComparison.Ordinal))
            {
                return true;
            }

            if (string.Equals(arg, "--pacing-trace", StringComparison.Ordinal))
            {
                pacingTrace = true;
            }
            else if (string.Equals(arg, "--pacing-interactive", StringComparison.Ordinal))
            {
                pacingInteractive = true;
            }
        }

        return pacingTrace && !pacingInteractive;
    }

    /// <summary>
    /// The limiter in frames per second for <paramref name="refreshHz"/>; <c>0</c> means uncapped
    /// (Godot's <c>Engine.MaxFps</c> convention). Refresh-relative caps resolve to the nearest whole
    /// frame rate (160 Hz: 160 / 80 / 53) and to <c>0</c> when the display refresh rate is unknown, so
    /// an unreadable refresh never produces a surprising slow-down. Fixed caps ignore the refresh rate.
    /// <see cref="FrameRateCapSetting.Auto"/> starts uncapped; <c>FrameClockGovernor</c> sets the cap it picks.
    /// </summary>
    public static int ResolveCapFps(FrameRateCapSetting cap, double refreshHz)
    {
        switch (cap)
        {
            case FrameRateCapSetting.Fps60:
                return 60;
            case FrameRateCapSetting.Fps90:
                return 90;
            case FrameRateCapSetting.Fps120:
                return 120;
            case FrameRateCapSetting.Refresh:
                return RefreshDivided(refreshHz, 1);
            case FrameRateCapSetting.HalfRefresh:
                return RefreshDivided(refreshHz, 2);
            case FrameRateCapSetting.ThirdRefresh:
                return RefreshDivided(refreshHz, 3);
            default:
                return 0;
        }
    }

    private static int RefreshDivided(double refreshHz, int divisor)
    {
        if (!IsPlausibleRefresh(refreshHz))
        {
            return 0;
        }

        // Positive and bounded (IsPlausibleRefresh), so adding one half rounds half up.
        return (int)(refreshHz / divisor + 0.5);
    }

    public static DisplayVsyncMode ParseVsyncMode(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return DefaultVsyncMode;
        }

        ReadOnlySpan<char> trimmed = value.AsSpan().Trim();
        foreach (DisplayVsyncMode mode in VsyncModes)
        {
            if (trimmed.Equals(ToConfigString(mode), StringComparison.OrdinalIgnoreCase))
            {
                return mode;
            }
        }

        return DefaultVsyncMode;
    }

    public static FrameRateCapSetting ParseFrameRateCap(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return DefaultFrameRateCap;
        }

        ReadOnlySpan<char> trimmed = value.AsSpan().Trim();
        foreach (FrameRateCapSetting cap in FrameRateCaps)
        {
            if (trimmed.Equals(ToConfigString(cap), StringComparison.OrdinalIgnoreCase))
            {
                return cap;
            }
        }

        return DefaultFrameRateCap;
    }

    public static string ToConfigString(DisplayVsyncMode mode) => mode switch
    {
        DisplayVsyncMode.Adaptive => "adaptive",
        DisplayVsyncMode.Mailbox => "mailbox",
        DisplayVsyncMode.Off => "off",
        _ => "on",
    };

    public static string ToConfigString(FrameRateCapSetting cap) => cap switch
    {
        FrameRateCapSetting.Refresh => "refresh",
        FrameRateCapSetting.HalfRefresh => "half_refresh",
        FrameRateCapSetting.ThirdRefresh => "third_refresh",
        FrameRateCapSetting.Fps60 => "60",
        FrameRateCapSetting.Fps90 => "90",
        FrameRateCapSetting.Fps120 => "120",
        FrameRateCapSetting.Auto => "auto",
        _ => "off",
    };

    public static string DisplayName(DisplayVsyncMode mode) => mode switch
    {
        DisplayVsyncMode.Adaptive => "Adaptive",
        DisplayVsyncMode.Mailbox => "Mailbox",
        DisplayVsyncMode.Off => "Off",
        _ => "On",
    };

    public static string DisplayName(FrameRateCapSetting cap) => cap switch
    {
        FrameRateCapSetting.Refresh => "Display refresh rate",
        FrameRateCapSetting.HalfRefresh => "Half the refresh rate",
        FrameRateCapSetting.ThirdRefresh => "Third of the refresh rate",
        FrameRateCapSetting.Fps60 => "60 fps",
        FrameRateCapSetting.Fps90 => "90 fps",
        FrameRateCapSetting.Fps120 => "120 fps",
        FrameRateCapSetting.Auto => "Automatic (refresh divisor)",
        _ => "Off",
    };
}
