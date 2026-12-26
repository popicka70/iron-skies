using System;
using System.Globalization;

namespace IronSkies.FlightModel.Input;

/// <summary>
/// Engine-free formatting and device-identity helpers for joystick/HOTAS button bindings.
/// </summary>
public static class JoystickButtonBindingModel
{
    public const int DpadUpButtonIndex = 11;
    public const int DpadDownButtonIndex = 12;
    public const int DpadLeftButtonIndex = 13;
    public const int DpadRightButtonIndex = 14;

    /// <summary>
    /// Formats a Godot <c>JoyButton</c> index as a short (<c>Btn N</c>) or full (<c>button N</c>)
    /// label, naming HAT switches consistently across both forms.
    /// </summary>
    public static string FormatButtonToken(int buttonIndex, bool compact)
    {
        if (buttonIndex < 0)
        {
            return "";
        }

        return buttonIndex switch
        {
            DpadUpButtonIndex => "HAT Up",
            DpadDownButtonIndex => "HAT Down",
            DpadLeftButtonIndex => "HAT Left",
            DpadRightButtonIndex => "HAT Right",
            _ => compact
                ? string.Create(CultureInfo.InvariantCulture, $"Btn {buttonIndex + 1}")
                : string.Create(CultureInfo.InvariantCulture, $"button {buttonIndex + 1}"),
        };
    }

    /// <summary>
    /// Formats a digital axis-half token (<c>Axis N +</c> / <c>Axis N -</c>) when a spring-centered
    /// axis such as a throttle rocker paddle is bound to a digital button action.
    /// </summary>
    public static string FormatAxisHalfToken(int axisIndex, int axisDirection, bool compact)
    {
        if (axisIndex < 0 || axisDirection == 0)
        {
            return "";
        }

        string sign = axisDirection > 0 ? "+" : "-";
        return compact
            ? string.Create(CultureInfo.InvariantCulture, $"Axis {axisIndex + 1}{sign}")
            : string.Create(CultureInfo.InvariantCulture, $"axis {axisIndex + 1} ({sign})");
    }

    /// <summary>
    /// Compact label for table cells so single-stick players see <c>Btn 1</c> / <c>HAT Up</c>
    /// without truncating long vendor device strings.
    /// </summary>
    public static string FormatCompactLabel(
        string? deviceName, int deviceIndex, int buttonIndex, bool connected, bool multiDevice) =>
        FormatCompactLabel(deviceName, deviceIndex, buttonIndex, -1, 0, connected, multiDevice);

    /// <summary>Compact label supporting both standard joypad buttons and digital axis halves.</summary>
    public static string FormatCompactLabel(
        string? deviceName,
        int deviceIndex,
        int buttonIndex,
        int axisIndex,
        int axisDirection,
        bool connected,
        bool multiDevice)
    {
        string token = axisIndex >= 0 && axisDirection != 0
            ? FormatAxisHalfToken(axisIndex, axisDirection, compact: true)
            : FormatButtonToken(buttonIndex, compact: true);
        if (token.Length == 0)
        {
            return "Not bound";
        }

        string prefix = multiDevice && deviceIndex >= 0
            ? string.Create(CultureInfo.InvariantCulture, $"J{deviceIndex + 1} · ")
            : "";
        string suffix = connected ? "" : " (off)";
        return prefix + token + suffix;
    }

    /// <summary>Full label used in tooltips, confirmation banners, and the HOTAS overlay.</summary>
    public static string FormatFullLabel(
        string? deviceName, int deviceIndex, int buttonIndex, bool connected) =>
        FormatFullLabel(deviceName, deviceIndex, buttonIndex, -1, 0, connected);

    /// <summary>Full label supporting both standard joypad buttons and digital axis halves.</summary>
    public static string FormatFullLabel(
        string? deviceName,
        int deviceIndex,
        int buttonIndex,
        int axisIndex,
        int axisDirection,
        bool connected)
    {
        string token = axisIndex >= 0 && axisDirection != 0
            ? FormatAxisHalfToken(axisIndex, axisDirection, compact: false)
            : FormatButtonToken(buttonIndex, compact: false);
        if (token.Length == 0)
        {
            return "Not bound";
        }

        string name = string.IsNullOrEmpty(deviceName)
            ? string.Create(CultureInfo.InvariantCulture, $"Device {deviceIndex}")
            : deviceName;
        string suffix = connected ? "" : " (disconnected)";
        return $"{name} · {token}{suffix}";
    }

    /// <summary>
    /// Compares two joypad bindings/devices for conflict detection using SDL GUID first,
    /// then device name, then device index when richer identifiers are absent.
    /// </summary>
    public static bool IsSameDevice(
        string? guidA, string? nameA, int indexA,
        string? guidB, string? nameB, int indexB)
    {
        if (!string.IsNullOrEmpty(guidA) && !string.IsNullOrEmpty(guidB))
        {
            return string.Equals(guidA, guidB, StringComparison.Ordinal);
        }

        if (!string.IsNullOrEmpty(nameA) && !string.IsNullOrEmpty(nameB))
        {
            return string.Equals(nameA, nameB, StringComparison.Ordinal);
        }

        return indexA >= 0 && indexA == indexB;
    }
}
