using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game;

/// <summary>
/// Period 1944 online sortie debrief overlay shown when a pilot finishes a sortie,
/// crashes, or bails out during a Theatre Operation (ADR-0063 / Spec 0127).
/// Returns the player cleanly to <see cref="ReadyRoomPanel"/> without disconnecting ENet.
/// </summary>
public sealed partial class OnlineDebriefOverlay : CanvasLayer
{
    public const int OverlayLayer = 85;

    private static readonly Color BackdropDim = new(0.02f, 0.03f, 0.045f, 0.72f);
    private static readonly Color CardBg = new(0.064f, 0.078f, 0.094f, 0.97f);
    private static readonly Color SectionBg = new(0.088f, 0.106f, 0.128f, 0.94f);
    private static readonly Color BrassBorder = new(0.76f, 0.60f, 0.31f, 0.94f);
    private static readonly Color BrassAccent = new(0.88f, 0.72f, 0.40f, 1.0f);
    private static readonly Color BrassRule = new(0.76f, 0.60f, 0.31f, 0.38f);
    private static readonly Color SectionBorder = new(0.50f, 0.41f, 0.25f, 0.62f);
    private static readonly Color TextIvory = new(0.96f, 0.94f, 0.89f, 1.0f);
    private static readonly Color TextMuted = new(0.72f, 0.77f, 0.80f, 1.0f);
    private static readonly Color TextHighlight = new(0.98f, 0.83f, 0.45f, 1.0f);

    private static readonly Color BadgeGreenFill = new(0.09f, 0.22f, 0.14f, 0.96f);
    private static readonly Color BadgeGreenBorder = new(0.42f, 0.82f, 0.52f, 0.96f);
    private static readonly Color BadgeGreenText = new(0.76f, 0.98f, 0.81f, 1.0f);

    private static readonly Color BadgeAmberFill = new(0.21f, 0.16f, 0.07f, 0.96f);
    private static readonly Color BadgeAmberBorder = new(0.86f, 0.69f, 0.35f, 0.96f);
    private static readonly Color BadgeAmberText = new(0.99f, 0.88f, 0.58f, 1.0f);

    private static readonly Color BadgeBlueFill = new(0.09f, 0.16f, 0.24f, 0.96f);
    private static readonly Color BadgeBlueBorder = new(0.46f, 0.72f, 0.92f, 0.96f);
    private static readonly Color BadgeBlueText = new(0.78f, 0.91f, 0.99f, 1.0f);

    private static readonly Color BadgeRedFill = new(0.26f, 0.09f, 0.09f, 0.96f);
    private static readonly Color BadgeRedBorder = new(0.88f, 0.36f, 0.32f, 0.96f);
    private static readonly Color BadgeRedText = new(0.99f, 0.68f, 0.64f, 1.0f);

    public event Action? ReturnToReadyRoomRequested;

    private Control _root = null!;
    private PanelContainer _card = null!;
    private PanelContainer _outcomeBadge = null!;
    private PanelContainer _refundBanner = null!;
    private PanelContainer _metricsSection = null!;
    private Label _stampLabel = null!;
    private Label _titleLabel = null!;
    private Label _contextLabel = null!;
    private Label _outcomeLabel = null!;
    private Label _refundLabel = null!;
    private Label _durationKey = null!;
    private Label _durationVal = null!;
    private Label _airKillsKey = null!;
    private Label _airKillsVal = null!;
    private Label _groundKillsKey = null!;
    private Label _groundKillsVal = null!;
    private Label _strategicHitsKey = null!;
    private Label _strategicHitsVal = null!;
    private Label _scoreDeltaKey = null!;
    private Label _scoreDeltaVal = null!;
    private Button _returnButton = null!;

    private readonly List<(Control Control, int BaseFontSize)> _scaledControls = new();
    private OnlineSortieResultPacket? _lastResult;
    private string _lastOperationTitle = string.Empty;
    private string _lastAircraftName = string.Empty;
    private bool _built;

    public bool IsOpen => _built && Visible;

    public void Build()
    {
        if (_built)
        {
            return;
        }

        Name = "OnlineDebriefOverlay";
        Layer = OverlayLayer;
        ProcessMode = ProcessModeEnum.Always;
        Visible = false;

        _root = new Control { MouseFilter = Control.MouseFilterEnum.Stop };
        _root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        AddChild(_root);

        var dim = new ColorRect { Color = BackdropDim, MouseFilter = Control.MouseFilterEnum.Stop };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(dim);

        var center = new CenterContainer { MouseFilter = Control.MouseFilterEnum.Stop };
        center.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(center);

        _card = new PanelContainer
        {
            CustomMinimumSize = new Vector2(620.0f, 0.0f),
            MouseFilter = Control.MouseFilterEnum.Stop,
        };
        center.AddChild(_card);

        var outer = new VBoxContainer();
        outer.AddThemeConstantOverride("separation", 12);
        _card.AddChild(outer);

        outer.AddChild(new ColorRect
        {
            Color = BrassAccent,
            CustomMinimumSize = new Vector2(0.0f, 3.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        });

        var headerRow = new HBoxContainer();
        headerRow.AddThemeConstantOverride("separation", 14);
        outer.AddChild(headerRow);

        var titleCol = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        titleCol.AddThemeConstantOverride("separation", 2);
        headerRow.AddChild(titleCol);

        _stampLabel = MakeLabel(11, BrassAccent);
        titleCol.AddChild(_stampLabel);
        _titleLabel = MakeLabel(22, TextIvory);
        titleCol.AddChild(_titleLabel);
        _contextLabel = MakeLabel(13, TextMuted);
        titleCol.AddChild(_contextLabel);

        _outcomeBadge = new PanelContainer { SizeFlagsVertical = Control.SizeFlags.ShrinkCenter };
        headerRow.AddChild(_outcomeBadge);
        _outcomeLabel = MakeLabel(13, BadgeBlueText, HorizontalAlignment.Center);
        _outcomeBadge.AddChild(_outcomeLabel);

        outer.AddChild(new ColorRect
        {
            Color = BrassRule,
            CustomMinimumSize = new Vector2(0.0f, 1.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        });

        _refundBanner = new PanelContainer();
        outer.AddChild(_refundBanner);
        _refundLabel = MakeLabel(13, TextIvory, HorizontalAlignment.Center);
        _refundLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _refundBanner.AddChild(_refundLabel);

        _metricsSection = new PanelContainer();
        outer.AddChild(_metricsSection);
        var metricsBody = new VBoxContainer();
        metricsBody.AddThemeConstantOverride("separation", 6);
        _metricsSection.AddChild(metricsBody);

        (_durationKey, _durationVal) = AddMetricRow(metricsBody);
        (_airKillsKey, _airKillsVal) = AddMetricRow(metricsBody);
        (_groundKillsKey, _groundKillsVal) = AddMetricRow(metricsBody);
        (_strategicHitsKey, _strategicHitsVal) = AddMetricRow(metricsBody);
        (_scoreDeltaKey, _scoreDeltaVal) = AddMetricRow(metricsBody);

        _returnButton = new Button
        {
            CustomMinimumSize = new Vector2(240.0f, 40.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter,
        };
        RegisterScale(_returnButton, 16);
        _returnButton.Pressed += OnReturnPressed;
        outer.AddChild(_returnButton);

        LocalizationService.LanguageChanged += OnLanguageChanged;
        ApplyTheme();
        _built = true;
    }

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
    }

    public void ShowDebrief(
        OnlineSortieResultPacket result,
        string operationTitle,
        string aircraftDisplayName)
    {
        Build();
        _lastResult = result;
        _lastOperationTitle = operationTitle ?? string.Empty;
        _lastAircraftName = aircraftDisplayName ?? string.Empty;
        ApplyTheme();
        Render();
        Visible = true;
        _returnButton.CallDeferred(Control.MethodName.GrabFocus);
    }

    public void HideOverlay()
    {
        Visible = false;
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (!IsOpen)
        {
            return;
        }

        if (@event is InputEventKey key && key.Pressed && !key.Echo
            && (key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape
                || key.Keycode == Key.Enter || key.Keycode == Key.KpEnter))
        {
            OnReturnPressed();
            GetViewport().SetInputAsHandled();
        }
    }

    private void OnReturnPressed()
    {
        HideOverlay();
        ReturnToReadyRoomRequested?.Invoke();
    }

    private void OnLanguageChanged()
    {
        if (_built && _lastResult is not null)
        {
            Render();
        }
    }

    private void Render()
    {
        if (_lastResult is null)
        {
            return;
        }

        OnlineSortieResultPacket r = _lastResult;
        _stampLabel.Text = LocalizationService.Tr("online.debrief.stamp");
        _titleLabel.Text = LocalizationService.Tr("online.debrief.title");
        _contextLabel.Text = string.IsNullOrWhiteSpace(_lastAircraftName)
            ? _lastOperationTitle
            : $"{_lastOperationTitle}  ·  {_lastAircraftName}";

        (string outcomeKey, Color fill, Color border, Color text) = r.OutcomeKind switch
        {
            SortieOutcomeKind.Rtb => ("online.debrief.outcome.rtb", BadgeGreenFill, BadgeGreenBorder, BadgeGreenText),
            SortieOutcomeKind.Bailed => ("online.debrief.outcome.bailed", BadgeAmberFill, BadgeAmberBorder, BadgeAmberText),
            SortieOutcomeKind.Crashed => ("online.debrief.outcome.crashed", BadgeRedFill, BadgeRedBorder, BadgeRedText),
            SortieOutcomeKind.ShotDown => ("online.debrief.outcome.shot_down", BadgeRedFill, BadgeRedBorder, BadgeRedText),
            _ => ("online.debrief.outcome.aborted", BadgeBlueFill, BadgeBlueBorder, BadgeBlueText),
        };
        _outcomeLabel.Text = LocalizationService.Tr(outcomeKey);
        _outcomeLabel.AddThemeColorOverride("font_color", text);
        _outcomeBadge.AddThemeStyleboxOverride("panel", MakeBox(fill, border, 1, 14.0f, 6.0f));

        if (r.RtbAirframeReturned)
        {
            _refundLabel.Text = LocalizationService.Tr("online.debrief.rtb_refunded");
            _refundLabel.AddThemeColorOverride("font_color", BadgeGreenText);
            _refundBanner.AddThemeStyleboxOverride("panel", MakeBox(BadgeGreenFill, BadgeGreenBorder, 1, 12.0f, 8.0f));
        }
        else if (r.OutcomeKind == SortieOutcomeKind.Rtb)
        {
            _refundLabel.Text = LocalizationService.Tr("online.debrief.rtb_intact");
            _refundLabel.AddThemeColorOverride("font_color", BadgeBlueText);
            _refundBanner.AddThemeStyleboxOverride("panel", MakeBox(BadgeBlueFill, BadgeBlueBorder, 1, 12.0f, 8.0f));
        }
        else
        {
            _refundLabel.Text = LocalizationService.Tr("online.debrief.no_refund");
            _refundLabel.AddThemeColorOverride("font_color", BadgeAmberText);
            _refundBanner.AddThemeStyleboxOverride("panel", MakeBox(BadgeAmberFill, BadgeAmberBorder, 1, 12.0f, 8.0f));
        }

        _durationKey.Text = LocalizationService.Tr("online.debrief.duration");
        int totalSec = Math.Max(0, (int)Math.Round(r.DurationSeconds));
        _durationVal.Text = string.Format(
            CultureInfo.InvariantCulture, "{0:00}:{1:00}", totalSec / 60, totalSec % 60);

        _airKillsKey.Text = LocalizationService.Tr("online.debrief.air_kills");
        _airKillsVal.Text = r.AirKills.ToString(CultureInfo.InvariantCulture);

        _groundKillsKey.Text = LocalizationService.Tr("online.debrief.ground_kills");
        _groundKillsVal.Text = r.GroundKills.ToString(CultureInfo.InvariantCulture);

        _strategicHitsKey.Text = LocalizationService.Tr("online.debrief.strategic_hits");
        _strategicHitsVal.Text = r.StrategicHits.ToString(CultureInfo.InvariantCulture);

        _scoreDeltaKey.Text = LocalizationService.Tr("online.debrief.score_delta");
        _scoreDeltaVal.Text = string.Format(CultureInfo.InvariantCulture, "{0:+0;-0;0}", r.ScoreDelta);
        _scoreDeltaVal.AddThemeColorOverride(
            "font_color",
            r.ScoreDelta > 0 ? BadgeGreenText : (r.ScoreDelta < 0 ? BadgeRedText : TextHighlight));

        _returnButton.Text = LocalizationService.Tr("online.debrief.return_ready_room");
    }

    private void ApplyTheme()
    {
        if (_root is null)
        {
            return;
        }

        _root.Theme = UiAccessibility.BuildMenuTheme(
            GameSettings.ColorVision, GameSettings.UiTextScale, GameSettings.HudHighContrast);
        _card.AddThemeStyleboxOverride("panel", MakeBox(CardBg, BrassBorder, 2, 20.0f, 18.0f));
        _metricsSection.AddThemeStyleboxOverride("panel", MakeBox(SectionBg, SectionBorder, 1, 14.0f, 10.0f));

        for (int i = 0; i < _scaledControls.Count; i++)
        {
            (Control ctrl, int basePx) = _scaledControls[i];
            ctrl.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(basePx, GameSettings.UiTextScale));
        }
    }

    private (Label Key, Label Val) AddMetricRow(VBoxContainer parent)
    {
        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 12);
        parent.AddChild(row);

        Label k = MakeLabel(14, TextMuted);
        k.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        row.AddChild(k);

        Label v = MakeLabel(14, TextIvory, HorizontalAlignment.Right);
        row.AddChild(v);
        return (k, v);
    }

    private Label MakeLabel(int fontSize, Color color, HorizontalAlignment align = HorizontalAlignment.Left)
    {
        var label = new Label { HorizontalAlignment = align };
        label.AddThemeColorOverride("font_color", color);
        RegisterScale(label, fontSize);
        return label;
    }

    private void RegisterScale(Control c, int basePx) => _scaledControls.Add((c, basePx));

    private static StyleBoxFlat MakeBox(Color bg, Color border, int borderW, float padX, float padY) =>
        new()
        {
            BgColor = bg,
            BorderColor = border,
            BorderWidthLeft = borderW,
            BorderWidthTop = borderW,
            BorderWidthRight = borderW,
            BorderWidthBottom = borderW,
            CornerRadiusTopLeft = 4,
            CornerRadiusTopRight = 4,
            CornerRadiusBottomLeft = 4,
            CornerRadiusBottomRight = 4,
            ContentMarginLeft = padX,
            ContentMarginRight = padX,
            ContentMarginTop = padY,
            ContentMarginBottom = padY,
        };
}
