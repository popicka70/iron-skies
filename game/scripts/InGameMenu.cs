using System;
using Godot;

namespace IronSkies.Game;

/// <summary>Always-process pause and multiplayer menu shared by gameplay scenes.</summary>
public sealed partial class InGameMenu : CanvasLayer
{
    public enum MenuKind
    {
        SinglePlayer,
        Multiplayer,
    }

    public event Action? Opened;
    public event Action? Continued;

    private Control _root = null!;
    private Control _buttons = null!;
    private Control _confirmation = null!;
    private Button _continueButton = null!;
    private Button _confirmYesButton = null!;
    private Label _confirmationText = null!;
    private Action? _pendingAction;
    private MenuKind _kind;

    public bool IsOpen => _root is not null && _root.Visible;

    public void Configure(
        MenuKind kind,
        Action restart,
        Action changeFlight,
        Action leaveServer,
        Action mainMenu,
        Action exitGame)
    {
        UiInputSanitizer.SanitizeInputMap();
        ProcessMode = ProcessModeEnum.Always;
        Layer = 100;
        _kind = kind;

        _root = new Control();
        _root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.MouseFilter = Control.MouseFilterEnum.Stop;
        _root.Visible = false;
        AddChild(_root);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.72f) };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(dim);

        var panel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -230.0f,
            OffsetTop = -250.0f,
            OffsetRight = 230.0f,
            OffsetBottom = 250.0f,
        };
        var style = new StyleBoxFlat
        {
            BgColor = new Color(0.075f, 0.095f, 0.11f),
            BorderColor = new Color(0.22f, 0.27f, 0.25f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            ContentMarginLeft = 24.0f,
            ContentMarginRight = 24.0f,
            ContentMarginTop = 22.0f,
            ContentMarginBottom = 22.0f,
        };
        panel.AddThemeStyleboxOverride("panel", style);
        _root.AddChild(panel);

        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 10);
        panel.AddChild(column);
        _buttons = column;

        var title = new Label
        {
            Text = kind == MenuKind.SinglePlayer ? "PAUSED" : "IN-GAME MENU",
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        title.AddThemeFontSizeOverride("font_size", 26);
        title.AddThemeColorOverride("font_color", new Color(0.92f, 0.94f, 0.88f));
        column.AddChild(title);

        var subtitle = new Label
        {
            Text = kind == MenuKind.SinglePlayer
                ? "Simulation stopped"
                : "The server and flight continue while this menu is open.",
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        subtitle.AddThemeFontSizeOverride("font_size", 13);
        subtitle.AddThemeColorOverride("font_color", new Color(0.65f, 0.72f, 0.66f));
        column.AddChild(subtitle);

        column.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 4.0f) });
        _continueButton = AddButton("Continue", ContinueFlight);

        if (kind == MenuKind.SinglePlayer)
        {
            AddButton("Restart mission", () => Confirm("Restart the current mission?", restart));
            AddButton("Change mission / aircraft", changeFlight);
        }
        else
        {
            AddButton("Leave server", () => Confirm("Leave the current server?", leaveServer));
        }

        AddButton("Main menu", () => Confirm("Return to the main menu?", mainMenu));
        AddButton("Exit game", () => Confirm("Exit the game?", exitGame));

        BuildConfirmation();
    }

    private Button AddButton(string text, Action action)
    {
        var button = new Button
        {
            Text = text,
            CustomMinimumSize = new Vector2(0.0f, 40.0f),
        };
        button.AddThemeFontSizeOverride("font_size", 18);
        button.Pressed += action;
        _buttons.AddChild(button);
        return button;
    }

    private void BuildConfirmation()
    {
        _confirmation = new Control { Visible = false };
        _confirmation.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(_confirmation);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.72f) };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _confirmation.AddChild(dim);

        var panel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -220.0f,
            OffsetTop = -85.0f,
            OffsetRight = 220.0f,
            OffsetBottom = 85.0f,
        };
        var style = new StyleBoxFlat
        {
            BgColor = new Color(0.075f, 0.095f, 0.11f),
            BorderColor = new Color(0.22f, 0.27f, 0.25f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            ContentMarginLeft = 20.0f,
            ContentMarginRight = 20.0f,
            ContentMarginTop = 18.0f,
            ContentMarginBottom = 18.0f,
        };
        panel.AddThemeStyleboxOverride("panel", style);
        _confirmation.AddChild(panel);

        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 16);
        panel.AddChild(column);

        var heading = new Label
        {
            Text = "Leave the current flight?",
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        heading.AddThemeFontSizeOverride("font_size", 16);
        column.AddChild(heading);
        _confirmationText = new Label
        {
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        column.AddChild(_confirmationText);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 10);
        column.AddChild(row);
        var yes = new Button
        {
            Text = "Yes",
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        yes.Pressed += ConfirmAction;
        row.AddChild(yes);
        _confirmYesButton = yes;
        var no = new Button
        {
            Text = "No",
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        no.Pressed += CancelConfirmation;
        row.AddChild(no);
    }

    public void Open()
    {
        if (IsOpen)
        {
            return;
        }

        _pendingAction = null;
        _confirmation.Visible = false;
        _buttons.Visible = true;
        _root.Visible = true;
        Opened?.Invoke();
        _continueButton.CallDeferred(Control.MethodName.GrabFocus);
    }

    public void Close()
    {
        _pendingAction = null;
        _confirmation.Visible = false;
        _buttons.Visible = true;
        _root.Visible = false;
    }

    private void ContinueFlight()
    {
        Close();
        Continued?.Invoke();
    }

    public void Continue()
    {
        if (IsOpen && !_confirmation.Visible)
        {
            ContinueFlight();
        }
    }

    public void ShowConfirmationForScreenshot()
    {
        if (IsOpen)
        {
            Confirm(
                _kind == MenuKind.SinglePlayer
                    ? "Restart the current mission?"
                    : "Leave the current server?",
                () => { });
        }
    }

    private void Confirm(string message, Action action)
    {
        _pendingAction = action;
        _confirmationText.Text = message;
        _buttons.Visible = false;
        _confirmation.Visible = true;
        _confirmYesButton.GrabFocus();
    }

    private void ConfirmAction()
    {
        Action? action = _pendingAction;
        Close();
        action?.Invoke();
    }

    private void CancelConfirmation()
    {
        _pendingAction = null;
        _confirmation.Visible = false;
        _buttons.Visible = true;
        _continueButton.GrabFocus();
    }

    public override void _Input(InputEvent @event)
    {
        if (UiInputSanitizer.ShouldConsumeUiEvent(
                @event, uiActive: IsOpen, awaitingHotasAxisBind: false))
        {
            GetViewport().SetInputAsHandled();
        }
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (!IsOpen)
        {
            return;
        }

        bool back = @event is InputEventKey key && key.Pressed && !key.Echo
            && (key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape);
        back |= @event is InputEventJoypadButton joypad && joypad.Pressed
            && (joypad.ButtonIndex == JoyButton.Start || joypad.ButtonIndex == JoyButton.Back);
        if (!back)
        {
            return;
        }

        if (_confirmation.Visible)
        {
            CancelConfirmation();
        }
        else
        {
            ContinueFlight();
        }

        GetViewport().SetInputAsHandled();
    }
}
