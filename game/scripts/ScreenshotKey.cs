using System;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Saves the current frame as a PNG on Print Screen (autoload <c>ScreenshotKey</c>). F12 does the
/// same, because desktops such as GNOME and KDE often take Print Screen for their own screenshot
/// tool before the game sees it. Works in every scene, paused or not, and never consumes other keys.
/// </summary>
public sealed partial class ScreenshotKey : CanvasLayer
{
    private Label _toast = null!;
    private Tween? _toastTween;
    private bool _capturing;

    public override void _Ready()
    {
        ProcessMode = ProcessModeEnum.Always;
        Layer = 129; // above the loading screen so the confirmation is always visible
        _toast = new Label
        {
            AnchorLeft = 0.0f,
            AnchorRight = 1.0f,
            AnchorTop = 1.0f,
            AnchorBottom = 1.0f,
            OffsetTop = -44.0f,
            OffsetBottom = -16.0f,
            HorizontalAlignment = HorizontalAlignment.Center,
            MouseFilter = Control.MouseFilterEnum.Ignore,
            Visible = false,
        };
        _toast.AddThemeFontSizeOverride("font_size", 16);
        _toast.AddThemeColorOverride("font_color", new Color(0.92f, 0.94f, 0.88f));
        _toast.AddThemeColorOverride("font_outline_color", new Color(0.0f, 0.0f, 0.0f, 0.85f));
        _toast.AddThemeConstantOverride("outline_size", 6);
        AddChild(_toast);

        // --screenshot-key-test: press Print Screen through the input pipeline 6 s in (review).
        if (Array.IndexOf(OS.GetCmdlineUserArgs(), "--screenshot-key-test") >= 0)
        {
            GetTree().CreateTimer(6.0, processAlways: true).Timeout += () =>
                Input.ParseInputEvent(new InputEventKey { Keycode = Key.Print, Pressed = true });
        }
    }

    public override void _Input(InputEvent @event)
    {
        if (@event is InputEventKey { Pressed: true, Echo: false } key
            && (key.Keycode is Key.Print or Key.F12 || key.PhysicalKeycode is Key.Print))
        {
            GetViewport().SetInputAsHandled();
            Capture();
        }
    }

    /// <summary>Directory screenshots go to: the user's Pictures folder, else user://.</summary>
    public static string ScreenshotDirectory()
    {
        string pictures = OS.GetSystemDir(OS.SystemDir.Pictures);
        if (!string.IsNullOrEmpty(pictures) && DirAccess.DirExistsAbsolute(pictures))
        {
            return System.IO.Path.Combine(pictures, "Iron Skies");
        }

        return ProjectSettings.GlobalizePath("user://screenshots");
    }

    /// <summary>File name for a capture taken at <paramref name="when"/>.</summary>
    public static string FileName(DateTime when) => $"iron-skies-{when:yyyyMMdd-HHmmss-fff}.png";

    private async void Capture()
    {
        if (_capturing)
        {
            return;
        }

        _capturing = true;
        try
        {
            // Read back the frame that has just been drawn (the toast is hidden first so it is
            // never in the picture).
            _toast.Visible = false;
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            Image image = GetViewport().GetTexture().GetImage();

            string directory = ScreenshotDirectory();
            Error dirError = DirAccess.MakeDirRecursiveAbsolute(directory);
            string path = System.IO.Path.Combine(directory, FileName(DateTime.Now));
            Error error = dirError == Error.Ok ? image.SavePng(path) : dirError;
            if (error == Error.Ok)
            {
                GD.Print($"Screenshot saved to {path}");
                ShowToast($"Screenshot saved: {path}");
            }
            else
            {
                GD.PushWarning($"Screenshot failed ({error}): {path}");
                ShowToast($"Screenshot failed: {error}");
            }
        }
        finally
        {
            _capturing = false;
        }
    }

    private void ShowToast(string text)
    {
        _toastTween?.Kill();
        _toast.Text = text;
        _toast.Modulate = Colors.White;
        _toast.Visible = true;
        _toastTween = CreateTween();
        _toastTween.SetPauseMode(Tween.TweenPauseMode.Process);
        _toastTween.TweenInterval(2.5f);
        _toastTween.TweenProperty(_toast, "modulate:a", 0.0f, 0.6f);
        _toastTween.TweenCallback(Callable.From(() => _toast.Visible = false));
    }
}
