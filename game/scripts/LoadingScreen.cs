using System;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Full-screen loading screen (autoload <c>LoadingScreen</c>). Every user-facing scene change goes
/// through <see cref="Go"/>: it covers the old scene (so no menu or dialog stays on screen while the
/// next scene builds its world on the main thread), lets that cover reach the display, changes the
/// scene, and fades out once the new scene has drawn a few frames behind it.
/// </summary>
/// <remarks>
/// The next scene's <c>_Ready</c> blocks the main thread, so nothing here can animate during the load
/// itself; the screen is deliberately static and reads well as a still frame. Headless runs (servers,
/// tests) skip the cover entirely and change scene at once, so command-line behaviour is unchanged.
/// </remarks>
public sealed partial class LoadingScreen : CanvasLayer
{
    public static LoadingScreen? Instance { get; private set; }

    private const string SplashPath = "res://assets/ui/splash.png";
    private const string FontPath = "res://assets/fonts/BlackOpsOne-Regular.ttf";
    private const string FallbackFontPath = "res://assets/fonts/NotoSans-Regular.ttf";

    private static readonly string[] Tips =
    {
        "Press Print Screen (or F12) to save a screenshot.",
        "Trim for level flight: a trimmed aircraft is a steadier gun platform.",
        "Watch your six. Most pilots shot down never saw their attacker.",
        "Energy is life: trade height for speed, never both at once.",
        "Short bursts at close range save ammunition and hit harder.",
        "Mind the engine temperatures on a long climb.",
    };

    private Control _root = null!;
    private Label _loadingHeading = null!;
    private Label _headline = null!;
    private Label _detail = null!;
    private Label _tip = null!;
    private bool _busy;
    private Tween? _fade;
    private ulong _started;
    private ulong _lastStep;

    public bool IsBusy => _busy;

    public override void _EnterTree()
    {
        Instance = this;
    }

    public override void _ExitTree()
    {
        if (Instance == this)
        {
            Instance = null;
        }
    }

    public override void _Ready()
    {
        UiInputSanitizer.SanitizeInputMap();
        ProcessMode = ProcessModeEnum.Always;
        Layer = 128; // above the in-game menu (100) and every HUD layer
        Build();
        _root.Visible = false;
    }

    private static bool Headless => DisplayServer.GetName() == "headless";

    /// <summary>
    /// Changes scene behind the loading screen. Safe to call from any scene; a second call while a
    /// change is in flight is ignored (double clicks).
    /// </summary>
    public static void Go(string scenePath, string headline, string detail = "")
    {
        if (Instance is not { } screen || Headless)
        {
            // Deferred, like the command-line dispatch it replaces: safe from _Ready.
            ((SceneTree)Engine.GetMainLoop()).CallDeferred(
                SceneTree.MethodName.ChangeSceneToFile, scenePath);
            return;
        }

        screen.Change(scenePath, headline, detail);
    }

    /// <summary>
    /// Shows the cover without changing scene, for waits the caller drives itself (the host
    /// server start-up). Follow with <see cref="Go"/> or <see cref="Dismiss"/>.
    /// </summary>
    public static void Hold(string headline, string detail = "")
    {
        if (Instance is { } screen && !Headless)
        {
            screen.ShowCover(headline, detail);
        }
    }

    /// <summary>Hides a cover shown by <see cref="Hold"/> (for example when start-up failed).</summary>
    public static void Dismiss()
    {
        if (Instance is { } screen && !screen._busy)
        {
            screen.FadeOut();
        }
    }

    private async void Change(string scenePath, string headline, string detail)
    {
        if (_busy)
        {
            return;
        }

        _busy = true;
        ShowCover(headline, detail);
        SceneTree tree = GetTree();
        ulong started = _started = _lastStep = Time.GetTicksMsec();
        GD.Print($"[loading] cover up: {headline} -> {scenePath}");

        // Two process frames guarantee at least one drawn (and presented) frame with the cover
        // before the old scene goes away and the new one blocks the main thread.
        await ToSignal(tree, SceneTree.SignalName.ProcessFrame);
        await ToSignal(tree, SceneTree.SignalName.ProcessFrame);

        Node? previous = tree.CurrentScene;
        Error error = tree.ChangeSceneToFile(scenePath);
        if (error != Error.Ok)
        {
            GD.PushError($"LoadingScreen: cannot open {scenePath}: {error}");
            _busy = false;
            FadeOut();
            return;
        }

        // Wait for the new scene to be current, then let it draw a few frames behind the cover so
        // first-frame uploads and streaming kick-off happen out of sight.
        while (tree.CurrentScene is null || tree.CurrentScene == previous)
        {
            await ToSignal(tree, SceneTree.SignalName.ProcessFrame);
        }

        for (int i = 0; i < 4; i++)
        {
            await ToSignal(tree, SceneTree.SignalName.ProcessFrame);
        }

        GD.Print($"[loading] {tree.CurrentScene.Name} ready after {Time.GetTicksMsec() - started} ms; fading out");
        _busy = false;
        FadeOut();
    }

    /// <summary>
    /// Reports a loading stage from inside the next scene's (blocking) build. While a scene change
    /// is in flight it shows the stage, answers the window system (so the desktop never flags the
    /// game as not responding) and redraws the cover. A no-op otherwise (headless, tests, in-game).
    /// </summary>
    public static void Step(string stage)
    {
        if (Instance is not { _busy: true } screen)
        {
            return;
        }

        ulong now = Time.GetTicksMsec();
        GD.Print($"[loading] {stage} (+{now - screen._lastStep} ms, {now - screen._started} ms)");
        screen._lastStep = now;
        screen._detail.Text = stage;
        screen._detail.Visible = true;
        DisplayServer.ProcessEvents();
        RenderingServer.ForceDraw(swapBuffers: true);
    }

    private void ShowCover(string headline, string detail)
    {
        _fade?.Kill();
        _loadingHeading.Text = LocalizationService.Tr("loading.heading");
        _headline.Text = headline;
        _detail.Text = detail;
        _detail.Visible = detail.Length > 0;
        _tip.Text = Tips[(int)(Time.GetTicksMsec() / 1000 % (ulong)Tips.Length)];
        _root.Modulate = Colors.White;
        _root.Visible = true;
    }

    private void FadeOut()
    {
        if (!_root.Visible)
        {
            return;
        }

        _fade?.Kill();
        _fade = CreateTween();
        _fade.SetPauseMode(Tween.TweenPauseMode.Process);
        _fade.TweenProperty(_root, "modulate:a", 0.0f, 0.35f);
        _fade.TweenCallback(Callable.From(() => _root.Visible = false));
    }

    private void Build()
    {
        _root = new Control { MouseFilter = Control.MouseFilterEnum.Stop };
        _root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        AddChild(_root);

        var background = new ColorRect { Color = new Color(0.035f, 0.055f, 0.075f) };
        background.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(background);

        if (ResourceLoader.Exists(SplashPath))
        {
            var art = new TextureRect
            {
                Texture = GD.Load<Texture2D>(SplashPath),
                ExpandMode = TextureRect.ExpandModeEnum.IgnoreSize,
                StretchMode = TextureRect.StretchModeEnum.KeepAspectCovered,
                MouseFilter = Control.MouseFilterEnum.Ignore,
            };
            art.SetAnchorsPreset(Control.LayoutPreset.FullRect);
            _root.AddChild(art);
        }

        // A dark band across the lower third carries the text over the ridgelines.
        var band = new ColorRect
        {
            Color = new Color(0.0f, 0.0f, 0.0f, 0.55f),
            AnchorLeft = 0.0f,
            AnchorRight = 1.0f,
            AnchorTop = 0.74f,
            AnchorBottom = 0.94f,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _root.AddChild(band);

        var box = new VBoxContainer
        {
            AnchorLeft = 0.0f,
            AnchorRight = 1.0f,
            AnchorTop = 0.74f,
            AnchorBottom = 0.94f,
            Alignment = BoxContainer.AlignmentMode.Center,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        box.AddThemeConstantOverride("separation", 6);
        _root.AddChild(box);

        Font? stencil = BuildHeadingFont();

        _loadingHeading = new Label
        {
            Text = LocalizationService.Tr("loading.heading"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        if (stencil is not null)
        {
            _loadingHeading.AddThemeFontOverride("font", stencil);
        }

        _loadingHeading.AddThemeFontSizeOverride("font_size", 18);
        _loadingHeading.AddThemeColorOverride("font_color", new Color(0.77f, 0.59f, 0.36f));
        _loadingHeading.AddThemeConstantOverride("outline_size", 0);
        box.AddChild(_loadingHeading);

        _headline = new Label { HorizontalAlignment = HorizontalAlignment.Center };
        if (stencil is not null)
        {
            _headline.AddThemeFontOverride("font", stencil);
        }

        _headline.AddThemeFontSizeOverride("font_size", 34);
        _headline.AddThemeColorOverride("font_color", new Color(0.91f, 0.93f, 0.88f));
        box.AddChild(_headline);

        _detail = new Label { HorizontalAlignment = HorizontalAlignment.Center };
        _detail.AddThemeFontSizeOverride("font_size", 17);
        _detail.AddThemeColorOverride("font_color", new Color(0.69f, 0.73f, 0.67f));
        box.AddChild(_detail);

        _tip = new Label
        {
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _tip.AddThemeFontSizeOverride("font_size", 14);
        _tip.AddThemeColorOverride("font_color", new Color(0.55f, 0.60f, 0.56f));
        box.AddChild(_tip);
    }

    private static Font? BuildHeadingFont()
    {
        Font? stencilBase = ResourceLoader.Exists(FontPath) ? GD.Load<Font>(FontPath) : null;
        Font? notoBase = ResourceLoader.Exists(FallbackFontPath) ? GD.Load<Font>(FallbackFontPath) : null;
        if (stencilBase is null)
        {
            return notoBase;
        }

        if (notoBase is null)
        {
            return stencilBase;
        }

        var boldFallback = new FontVariation
        {
            BaseFont = notoBase,
            VariationEmbolden = 0.35f,
        };
        var variation = new FontVariation
        {
            BaseFont = stencilBase,
            Fallbacks = new Godot.Collections.Array<Font> { boldFallback },
        };
        return variation;
    }
}
