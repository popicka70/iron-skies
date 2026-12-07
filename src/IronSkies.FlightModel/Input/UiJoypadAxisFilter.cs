using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.Input;

/// <summary>Engine-free classification of input events for UI filtering policy.</summary>
public enum UiInputEventKind
{
    Key,
    MouseButton,
    MouseMotion,
    JoypadButton,
    JoypadMotion,
    Other,
}

/// <summary>
/// Policy governing which input events may drive built-in UI navigation actions and
/// active menu overlays. Keeps analog HOTAS/joypad axis motion (<c>InputEventJoypadMotion</c>)
/// out of UI focus and list navigation while preserving keyboard, mouse, joypad button,
/// and HOTAS axis-binding capture.
/// </summary>
public static class UiJoypadAxisFilter
{
    public static readonly IReadOnlyList<string> UiNavigationActions = new[]
    {
        "ui_up",
        "ui_down",
        "ui_left",
        "ui_right",
        "ui_page_up",
        "ui_page_down",
        "ui_focus_next",
        "ui_focus_prev",
    };

    public static bool IsUiNavigationAction(string? actionName)
    {
        if (string.IsNullOrEmpty(actionName))
        {
            return false;
        }

        for (int i = 0; i < UiNavigationActions.Count; i++)
        {
            if (string.Equals(actionName, UiNavigationActions[i], StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    public static bool ShouldRemoveFromUiAction(string? actionName, UiInputEventKind eventKind) =>
        eventKind == UiInputEventKind.JoypadMotion && IsUiNavigationAction(actionName);

    public static IReadOnlyList<TEvent> SelectEventsToRemove<TEvent>(
        string? actionName,
        IReadOnlyList<TEvent> events,
        Func<TEvent, UiInputEventKind> classify)
    {
        ArgumentNullException.ThrowIfNull(events);
        ArgumentNullException.ThrowIfNull(classify);

        if (!IsUiNavigationAction(actionName) || events.Count == 0)
        {
            return Array.Empty<TEvent>();
        }

        List<TEvent>? toRemove = null;
        for (int i = 0; i < events.Count; i++)
        {
            TEvent item = events[i];
            if (ShouldRemoveFromUiAction(actionName, classify(item)))
            {
                toRemove ??= new List<TEvent>();
                toRemove.Add(item);
            }
        }

        return toRemove is null ? Array.Empty<TEvent>() : toRemove;
    }

    public static bool ShouldConsumeUiEvent(
        UiInputEventKind eventKind,
        bool uiActive,
        bool awaitingHotasAxisBind) =>
        uiActive && !awaitingHotasAxisBind && eventKind == UiInputEventKind.JoypadMotion;
}
