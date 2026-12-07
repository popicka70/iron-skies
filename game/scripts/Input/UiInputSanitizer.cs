using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Input;

namespace IronSkies.Game;

/// <summary>
/// Sanitizes Godot's default UI navigation <see cref="InputMap"/> actions and guards
/// active UI overlays against analog <see cref="InputEventJoypadMotion"/> drift from
/// connected HOTAS hardware.
/// </summary>
public static class UiInputSanitizer
{
    public static UiInputEventKind Classify(InputEvent @event) => @event switch
    {
        InputEventKey => UiInputEventKind.Key,
        InputEventMouseButton => UiInputEventKind.MouseButton,
        InputEventMouseMotion => UiInputEventKind.MouseMotion,
        InputEventJoypadButton => UiInputEventKind.JoypadButton,
        InputEventJoypadMotion => UiInputEventKind.JoypadMotion,
        _ => UiInputEventKind.Other,
    };

    /// <summary>
    /// Removes <see cref="InputEventJoypadMotion"/> bindings from built-in UI navigation
    /// actions while leaving keyboard and joypad button bindings intact. Idempotent.
    /// </summary>
    public static void SanitizeInputMap()
    {
        foreach (string action in UiJoypadAxisFilter.UiNavigationActions)
        {
            var actionName = new StringName(action);
            if (!InputMap.HasAction(actionName))
            {
                continue;
            }

            Godot.Collections.Array<InputEvent> events = InputMap.ActionGetEvents(actionName);
            IReadOnlyList<InputEvent> toRemove = UiJoypadAxisFilter.SelectEventsToRemove(
                action, events, Classify);
            for (int i = 0; i < toRemove.Count; i++)
            {
                InputMap.ActionEraseEvent(actionName, toRemove[i]);
            }
        }
    }

    public static bool ShouldConsumeUiEvent(
        InputEvent @event, bool uiActive, bool awaitingHotasAxisBind) =>
        UiJoypadAxisFilter.ShouldConsumeUiEvent(
            Classify(@event), uiActive, awaitingHotasAxisBind);
}
