using IronSkies.FlightModel.Input;

namespace IronSkies.FlightModel.Tests;

public sealed class UiJoypadAxisFilterTests
{
    private sealed record FakeInputEvent(string Label, UiInputEventKind Kind);

    [Theory]
    [InlineData("ui_up")]
    [InlineData("ui_down")]
    [InlineData("ui_left")]
    [InlineData("ui_right")]
    [InlineData("ui_page_up")]
    [InlineData("ui_page_down")]
    [InlineData("ui_focus_next")]
    [InlineData("ui_focus_prev")]
    public void NavigationActionsAreRecognized(string actionName)
    {
        Assert.True(UiJoypadAxisFilter.IsUiNavigationAction(actionName));
        Assert.Contains(actionName, UiJoypadAxisFilter.UiNavigationActions);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("ui_accept")]
    [InlineData("ui_cancel")]
    [InlineData("ui_text_submit")]
    [InlineData("UI_UP")]
    [InlineData("flight_pitch")]
    public void NonNavigationActionsAreNotFlagged(string? actionName)
    {
        Assert.False(UiJoypadAxisFilter.IsUiNavigationAction(actionName));
        Assert.False(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.JoypadMotion));
    }

    [Theory]
    [InlineData("ui_up")]
    [InlineData("ui_down")]
    [InlineData("ui_left")]
    [InlineData("ui_right")]
    [InlineData("ui_page_up")]
    [InlineData("ui_page_down")]
    public void JoypadMotionIsRemovedFromNavigationActionsWhileKeysAndButtonsStay(
        string actionName)
    {
        Assert.True(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.JoypadMotion));

        Assert.False(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.Key));
        Assert.False(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.JoypadButton));
        Assert.False(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.MouseButton));
        Assert.False(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.MouseMotion));
        Assert.False(UiJoypadAxisFilter.ShouldRemoveFromUiAction(
            actionName, UiInputEventKind.Other));
    }

    [Fact]
    public void SelectEventsToRemoveStripsOnlyJoypadMotionAndIsIdempotent()
    {
        var keyArrow = new FakeInputEvent("Key:Down", UiInputEventKind.Key);
        var dpadDown = new FakeInputEvent("JoypadButton:DpadDown", UiInputEventKind.JoypadButton);
        var stickAxis = new FakeInputEvent("JoypadMotion:Axis1+1", UiInputEventKind.JoypadMotion);

        var defaults = new[] { keyArrow, dpadDown, stickAxis };
        IReadOnlyList<FakeInputEvent> removed = UiJoypadAxisFilter.SelectEventsToRemove(
            "ui_down", defaults, e => e.Kind);

        FakeInputEvent singleRemoved = Assert.Single(removed);
        Assert.Same(stickAxis, singleRemoved);

        var remaining = defaults.Where(e => !removed.Contains(e)).ToArray();
        Assert.Equal(new[] { keyArrow, dpadDown }, remaining);

        // Second pass on already-sanitized action removes nothing.
        IReadOnlyList<FakeInputEvent> secondPass = UiJoypadAxisFilter.SelectEventsToRemove(
            "ui_down", remaining, e => e.Kind);
        Assert.Empty(secondPass);
    }

    [Fact]
    public void SelectEventsToRemovePreservesNonNavigationActionsAndHandlesEmpty()
    {
        var acceptKey = new FakeInputEvent("Key:Enter", UiInputEventKind.Key);
        var joyMotion = new FakeInputEvent("JoypadMotion:Axis0+1", UiInputEventKind.JoypadMotion);

        Assert.Empty(UiJoypadAxisFilter.SelectEventsToRemove(
            "ui_accept", new[] { acceptKey, joyMotion }, e => e.Kind));
        Assert.Empty(UiJoypadAxisFilter.SelectEventsToRemove(
            "ui_cancel", new[] { acceptKey, joyMotion }, e => e.Kind));
        Assert.Empty(UiJoypadAxisFilter.SelectEventsToRemove(
            "ui_up", Array.Empty<FakeInputEvent>(), e => e.Kind));

        Assert.Throws<ArgumentNullException>(() =>
            UiJoypadAxisFilter.SelectEventsToRemove<FakeInputEvent>(
                "ui_up", null!, e => e.Kind));
        Assert.Throws<ArgumentNullException>(() =>
            UiJoypadAxisFilter.SelectEventsToRemove(
                "ui_up", Array.Empty<FakeInputEvent>(), null!));
    }

    [Fact]
    public void RuntimeGuardConsumesJoypadMotionOnlyInActiveUiOutsideAxisBinding()
    {
        // Active menu / dialog (Launcher or open InGameMenu) suppresses analog axis drift.
        Assert.True(UiJoypadAxisFilter.ShouldConsumeUiEvent(
            UiInputEventKind.JoypadMotion, uiActive: true, awaitingHotasAxisBind: false));

        // HOTAS axis-bind capture must still receive InputEventJoypadMotion.
        Assert.False(UiJoypadAxisFilter.ShouldConsumeUiEvent(
            UiInputEventKind.JoypadMotion, uiActive: true, awaitingHotasAxisBind: true));

        // In-flight (InGameMenu closed) must never suppress axis events.
        Assert.False(UiJoypadAxisFilter.ShouldConsumeUiEvent(
            UiInputEventKind.JoypadMotion, uiActive: false, awaitingHotasAxisBind: false));

        // Keyboard, mouse, and joypad buttons must pass through in active UI.
        foreach (UiInputEventKind kind in new[]
                 {
                     UiInputEventKind.Key,
                     UiInputEventKind.MouseButton,
                     UiInputEventKind.MouseMotion,
                     UiInputEventKind.JoypadButton,
                     UiInputEventKind.Other,
                 })
        {
            Assert.False(UiJoypadAxisFilter.ShouldConsumeUiEvent(
                kind, uiActive: true, awaitingHotasAxisBind: false));
        }
    }
}
