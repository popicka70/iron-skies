using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Compact, minimal WW2 bombing status edge-strip placed at the top-right below compass
/// height so it never obstructs the gunsight center or compass tape. Displays bay state,
/// release mode, train interval, fuze, station group, autopilot mode, and remaining bombs.
/// Auto-hides 4.5 s after state changes unless <c>forceShow</c> is true.
/// </summary>
public sealed partial class BombingHudStrip : PanelContainer
{
    private const double AutoHideSeconds = 4.5;

    private Label _label = null!;
    private StyleBoxFlat _style = null!;
    private double _hideTimer;
    private bool _hasSnapshot;
    private bool _forceShow;

    private int _qBayPct;
    private bool _qBayReady;
    private ReleaseMode _qMode;
    private int _qIntervalCs;
    private BombFuzeMode _qFuze;
    private StationGroupFilter _qGroup;
    private bool _qApEngaged;
    private BombingAutopilotMode _qApMode;
    private bool _qAutoRel;
    private bool _qDiveBrakes;
    private int _qBombs;
    private BombsightKind _qSight;
    private string _qLang = string.Empty;
    private ColorVisionMode _qColorVision;
    private bool _qHighContrast;
    private bool _accessibilityInit;

    public override void _Ready()
    {
        Name = "BombingHudStrip";
        MouseFilter = MouseFilterEnum.Ignore;

        _style = new StyleBoxFlat
        {
            BgColor = new Color(0.03f, 0.045f, 0.040f, 0.80f),
            BorderColor = new Color(0.32f, 0.38f, 0.31f, 0.85f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 3,
            CornerRadiusTopRight = 3,
            CornerRadiusBottomLeft = 3,
            CornerRadiusBottomRight = 3,
            ContentMarginLeft = 10.0f,
            ContentMarginRight = 10.0f,
            ContentMarginTop = 5.0f,
            ContentMarginBottom = 5.0f,
        };
        AddThemeStyleboxOverride("panel", _style);

        _label = new Label
        {
            MouseFilter = MouseFilterEnum.Ignore,
            HorizontalAlignment = HorizontalAlignment.Right,
        };
        _label.AddThemeFontSizeOverride("font_size", 12);
        _label.AddThemeColorOverride("font_color", new Color(0.92f, 0.94f, 0.86f, 0.96f));
        _label.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.85f));
        _label.AddThemeConstantOverride("shadow_offset_x", 1);
        _label.AddThemeConstantOverride("shadow_offset_y", 1);
        AddChild(_label);

        AnchorLeft = 1.0f;
        AnchorRight = 1.0f;
        AnchorTop = 0.0f;
        AnchorBottom = 0.0f;
        GrowHorizontal = GrowDirection.Begin;
        OffsetTop = 74.0f;
        OffsetRight = -18.0f;
        OffsetLeft = -18.0f;
        OffsetBottom = 102.0f;
        Resized += OnPanelResized;

        Visible = false;
        SetProcess(false);
        ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
    }

    public override void _ExitTree()
    {
        Resized -= OnPanelResized;
    }

    private void OnPanelResized()
    {
        PivotOffset = new Vector2(Size.X, 0.0f);
    }

    public override void _Process(double delta)
    {
        if (_forceShow)
        {
            return;
        }

        _hideTimer -= delta;
        if (_hideTimer <= 0.0)
        {
            _hideTimer = 0.0;
            Visible = false;
            SetProcess(false);
        }
    }

    /// <summary>Updates the compact bombing strip; auto-hides 4.5 s after changes unless <paramref name="forceShow"/>.</summary>
    public void UpdateState(in BombsightOverlayState state, bool forceShow)
    {
        _forceShow = forceShow;
        ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);

        bool hasBay = double.IsFinite(state.BayOpenFraction) && state.BayOpenFraction >= 0.0;
        int qBayPct = hasBay
            ? (int)System.Math.Round(System.Math.Clamp(state.BayOpenFraction, 0.0, 1.0) * 100.0)
            : -1;
        int qIntervalCs = double.IsFinite(state.TrainIntervalSec)
            ? (int)System.Math.Round(state.TrainIntervalSec * 100.0)
            : 50;
        string lang = LocalizationService.CurrentLanguage;

        bool changed = !_hasSnapshot
            || _qBayPct != qBayPct
            || _qBayReady != state.BayReady
            || _qMode != state.ReleaseMode
            || _qIntervalCs != qIntervalCs
            || _qFuze != state.FuzeMode
            || _qGroup != state.StationGroup
            || _qApEngaged != state.AutopilotEngaged
            || _qApMode != state.AutopilotMode
            || _qAutoRel != state.AutoReleaseArmed
            || _qDiveBrakes != state.DiveBrakesDeployed
            || _qBombs != state.RemainingBombs
            || _qSight != state.Sight
            || !string.Equals(_qLang, lang, StringComparison.Ordinal);

        if (changed)
        {
            bool firstSnapshot = !_hasSnapshot;
            _hasSnapshot = true;
            _qBayPct = qBayPct;
            _qBayReady = state.BayReady;
            _qMode = state.ReleaseMode;
            _qIntervalCs = qIntervalCs;
            _qFuze = state.FuzeMode;
            _qGroup = state.StationGroup;
            _qApEngaged = state.AutopilotEngaged;
            _qApMode = state.AutopilotMode;
            _qAutoRel = state.AutoReleaseArmed;
            _qDiveBrakes = state.DiveBrakesDeployed;
            _qBombs = state.RemainingBombs;
            _qSight = state.Sight;
            _qLang = lang;

            if (_label is not null)
            {
                _label.Text = BuildText(in state, qBayPct, qIntervalCs);
            }

            if (!firstSnapshot)
            {
                _hideTimer = AutoHideSeconds;
            }
        }

        if (forceShow)
        {
            Visible = true;
            SetProcess(false);
        }
        else if (_hideTimer > 0.0)
        {
            Visible = true;
            SetProcess(true);
        }
        else if (Visible)
        {
            Visible = false;
            SetProcess(false);
        }

        float scale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.4f);
        PivotOffset = new Vector2(Size.X, 0.0f);
        Scale = new Vector2(scale, scale);
    }

    private void ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInit && _qColorVision == mode && _qHighContrast == highContrast)
        {
            return;
        }

        _accessibilityInit = true;
        _qColorVision = mode;
        _qHighContrast = highContrast;

        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.78, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.86, highContrast);
        if (_style is not null)
        {
            _style.BgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
            _style.BorderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        }

        if (_label is not null)
        {
            _label.AddThemeColorOverride(
                "font_color",
                highContrast ? new Color(0.99f, 1.00f, 0.99f) : UiAccessibility.ToColor(p.TextPrimary));
        }
    }

    private static string BuildText(in BombsightOverlayState s, int bayPct, int intervalCs)
    {
        string mode = s.ReleaseMode switch
        {
            ReleaseMode.Single => LocalizationService.Tr("bombing.mode.single"),
            ReleaseMode.Pairs => LocalizationService.Tr("bombing.mode.pairs"),
            ReleaseMode.Train => LocalizationService.Tr("bombing.mode.train"),
            ReleaseMode.Salvo => LocalizationService.Tr("bombing.mode.salvo"),
            _ => LocalizationService.Tr("bombing.mode.single"),
        };
        string interval = LocalizationService.Tr(
            "bombing.hud.interval_fmt",
            (intervalCs * 0.01).ToString("0.00", CultureInfo.InvariantCulture));
        string modePart = s.ReleaseMode == ReleaseMode.Train ? $"{mode} ({interval})" : mode;
        string fuze = s.FuzeMode switch
        {
            BombFuzeMode.Auto => LocalizationService.Tr("bombing.fuze.auto"),
            BombFuzeMode.Safe => LocalizationService.Tr("bombing.fuze.safe"),
            BombFuzeMode.Instant => LocalizationService.Tr("bombing.fuze.instant"),
            BombFuzeMode.ShortDelay => LocalizationService.Tr("bombing.fuze.short_delay"),
            BombFuzeMode.LowLevel => LocalizationService.Tr("bombing.fuze.low_level"),
            BombFuzeMode.Skip => LocalizationService.Tr("bombing.fuze.skip"),
            _ => LocalizationService.Tr("bombing.fuze.auto"),
        };
        string group = s.StationGroup switch
        {
            StationGroupFilter.InternalBay => LocalizationService.Tr("bombing.group.internal"),
            StationGroupFilter.ExternalRacks => LocalizationService.Tr("bombing.group.external"),
            _ => LocalizationService.Tr("bombing.group.all"),
        };
        string ap = s.AutopilotEngaged
            ? s.AutopilotMode switch
            {
                BombingAutopilotMode.LevelHold => LocalizationService.Tr("bombing.ap.level"),
                BombingAutopilotMode.C1 => LocalizationService.Tr("bombing.ap.c1"),
                BombingAutopilotMode.KurssteuerungK4u => LocalizationService.Tr("bombing.ap.k4u"),
                BombingAutopilotMode.PatinPds => LocalizationService.Tr("bombing.ap.patin"),
                BombingAutopilotMode.VirtualPilotPdi => LocalizationService.Tr("bombing.ap.pdi"),
                _ => LocalizationService.Tr("bombing.ap.off"),
            }
            : LocalizationService.Tr("bombing.ap.off");
        string bombs = LocalizationService.Tr("bombing.hud.bombs_remaining", s.RemainingBombs);

        if (bayPct < 0)
        {
            return $"{modePart}  ·  {fuze}  ·  {group}  ·  {ap}  ·  {bombs}";
        }

        string bay = ResolveBayText(s.BayReady, bayPct, s.StationGroup);
        return LocalizationService.TrFormat("bombing.hud.status_fmt", bay, modePart, fuze, group, ap, bombs);
    }

    private static string ResolveBayText(bool bayReady, int bayPct, StationGroupFilter group)
    {
        if (bayReady && bayPct >= 90)
        {
            return LocalizationService.Tr("bombing.bay.open");
        }

        if (bayPct <= 2)
        {
            return group == StationGroupFilter.ExternalRacks && bayReady
                ? LocalizationService.Tr("bombing.bay.none")
                : LocalizationService.Tr("bombing.bay.closed");
        }

        return bayReady
            ? LocalizationService.Tr("bombing.bay.closing")
            : LocalizationService.Tr("bombing.hud.bay_interlock");
    }
}
