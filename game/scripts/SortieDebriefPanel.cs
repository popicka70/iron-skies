using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Period 1944 Squadron Intelligence Operations Log overlay presenting live or post-flight
/// sortie telemetry, combat tallies, and landing touchdown assessment.
/// <para>
/// Layered cleanly above the HUD (1), G-vision (20), and MapEditor (50), and strictly below
/// <see cref="InGameMenu"/> (100). Strictly <c>Visible = false</c> by default in normal
/// flight (0 draw calls, 0 per-frame formatting allocations while hidden).
/// </para>
/// </summary>
public sealed partial class SortieDebriefPanel : CanvasLayer
{
    /// <summary>Canvas layer above gameplay HUD/overlays and below <see cref="InGameMenu"/> (100).</summary>
    public const int OverlayLayer = 80;

    private static readonly Color BackdropDim = new(0.02f, 0.03f, 0.045f, 0.56f);
    private static readonly Color CardBg = new(0.064f, 0.078f, 0.094f, 0.96f);
    private static readonly Color CardBgHighContrast = new(0.035f, 0.044f, 0.055f, 0.98f);
    private static readonly Color SectionBg = new(0.088f, 0.106f, 0.128f, 0.94f);
    private static readonly Color SectionBgHighContrast = new(0.055f, 0.068f, 0.084f, 0.98f);
    private static readonly Color BrassBorder = new(0.76f, 0.60f, 0.31f, 0.94f);
    private static readonly Color BrassAccent = new(0.88f, 0.72f, 0.40f, 1.0f);
    private static readonly Color BrassRule = new(0.76f, 0.60f, 0.31f, 0.36f);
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

    private static readonly Color BadgeMutedFill = new(0.12f, 0.14f, 0.17f, 0.94f);
    private static readonly Color BadgeMutedBorder = new(0.45f, 0.50f, 0.55f, 0.75f);

    /// <summary>Raised whenever the panel is closed by the user (Tab, Esc, or Close button).</summary>
    public event Action? Closed;

    private Control _root = null!;
    private PanelContainer _card = null!;
    private PanelContainer _flightSection = null!;
    private PanelContainer _combatSection = null!;
    private PanelContainer _landingSection = null!;
    private PanelContainer _outcomeBadge = null!;
    private PanelContainer _touchdownBadge = null!;

    private Label _stampLabel = null!;
    private Label _titleLabel = null!;
    private Label _aircraftLabel = null!;
    private Label _outcomeLabel = null!;

    private Label _flightHeader = null!;
    private Label _combatHeader = null!;
    private Label _landingHeader = null!;

    private Label _durationKey = null!;
    private Label _durationVal = null!;
    private Label _distanceKey = null!;
    private Label _distanceVal = null!;
    private Label _peakIasKey = null!;
    private Label _peakIasVal = null!;
    private Label _peakAltKey = null!;
    private Label _peakAltVal = null!;
    private Label _peakGKey = null!;
    private Label _peakGVal = null!;

    private Label _fightersKey = null!;
    private Label _fightersVal = null!;
    private Label _bombersKey = null!;
    private Label _bombersVal = null!;
    private Label _targetsKey = null!;
    private Label _targetsVal = null!;
    private Label _gunneryKey = null!;
    private Label _gunneryVal = null!;
    private Label _accuracyKey = null!;
    private Label _accuracyVal = null!;
    private Label _ordnanceKey = null!;
    private Label _ordnanceVal = null!;

    private Label _touchdownGradeKey = null!;
    private Label _touchdownGradeVal = null!;
    private Label _touchdownSinkKey = null!;
    private Label _touchdownSinkVal = null!;

    private Label _hintLabel = null!;
    private Button _closeButton = null!;

    private readonly List<(Control Control, int BaseFontSize)> _scaledFontControls = new();

    private string _aircraftDisplayName = "Aircraft";
    private SortieDebriefSnapshot _snapshot;
    private bool _hasRenderedSnapshot;
    private SortieDebriefSnapshot _lastRendered;
    private string _lastRenderedLanguage = string.Empty;
    private bool _demoLocked;
    private bool _built;

    /// <summary>True while the debrief card is actively displayed.</summary>
    public bool IsOpen => _built && Visible;

    /// <summary>Builds the dark-slate &amp; brass-amber 1944 debrief card; starts strictly hidden.</summary>
    public void Build(string aircraftDisplayName)
    {
        if (_built)
        {
            SetAircraftName(aircraftDisplayName);
            return;
        }

        _aircraftDisplayName = string.IsNullOrWhiteSpace(aircraftDisplayName)
            ? "Aircraft"
            : aircraftDisplayName.Trim();

        Name = "SortieDebriefPanel";
        Layer = OverlayLayer;
        ProcessMode = ProcessModeEnum.Always;
        Visible = false;

        _root = new Control { Name = "DebriefRoot", MouseFilter = Control.MouseFilterEnum.Stop };
        _root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        AddChild(_root);

        var dim = new ColorRect
        {
            Color = BackdropDim,
            MouseFilter = Control.MouseFilterEnum.Stop,
        };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(dim);

        var center = new CenterContainer { MouseFilter = Control.MouseFilterEnum.Stop };
        center.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(center);

        _card = new PanelContainer
        {
            CustomMinimumSize = new Vector2(820.0f, 0.0f),
            MouseFilter = Control.MouseFilterEnum.Stop,
        };
        center.AddChild(_card);

        var outer = new VBoxContainer();
        outer.AddThemeConstantOverride("separation", 12);
        _card.AddChild(outer);

        // Decorative 1944 brass header bar.
        var topAccentBar = new ColorRect
        {
            Color = BrassAccent,
            CustomMinimumSize = new Vector2(0.0f, 3.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        outer.AddChild(topAccentBar);

        // Header row: Squadron stamp + title + airframe (left) and outcome status badge (right).
        var headerRow = new HBoxContainer();
        headerRow.AddThemeConstantOverride("separation", 16);
        outer.AddChild(headerRow);

        var titleCol = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        titleCol.AddThemeConstantOverride("separation", 2);
        headerRow.AddChild(titleCol);

        _stampLabel = CreateLabel(11, BrassAccent);
        titleCol.AddChild(_stampLabel);

        _titleLabel = CreateLabel(22, TextIvory);
        titleCol.AddChild(_titleLabel);

        _aircraftLabel = CreateLabel(13, TextMuted);
        titleCol.AddChild(_aircraftLabel);

        var badgeHolder = new VBoxContainer
        {
            Alignment = BoxContainer.AlignmentMode.Center,
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        headerRow.AddChild(badgeHolder);

        _outcomeBadge = new PanelContainer();
        badgeHolder.AddChild(_outcomeBadge);

        _outcomeLabel = CreateLabel(13, BadgeBlueText, HorizontalAlignment.Center);
        _outcomeBadge.AddChild(_outcomeLabel);

        outer.AddChild(CreateRule());

        // Two-column main metrics body: Flight Envelope (left) + Combat Tally (right).
        var columns = new HBoxContainer();
        columns.AddThemeConstantOverride("separation", 16);
        outer.AddChild(columns);

        _flightSection = CreateSectionCard(out VBoxContainer flightBody, out _flightHeader);
        columns.AddChild(_flightSection);

        (_durationKey, _durationVal) = AddMetricRow(flightBody);
        (_distanceKey, _distanceVal) = AddMetricRow(flightBody);
        (_peakIasKey, _peakIasVal) = AddMetricRow(flightBody);
        (_peakAltKey, _peakAltVal) = AddMetricRow(flightBody);
        (_peakGKey, _peakGVal) = AddMetricRow(flightBody);

        _combatSection = CreateSectionCard(out VBoxContainer combatBody, out _combatHeader);
        columns.AddChild(_combatSection);

        (_fightersKey, _fightersVal) = AddMetricRow(combatBody);
        (_bombersKey, _bombersVal) = AddMetricRow(combatBody);
        (_targetsKey, _targetsVal) = AddMetricRow(combatBody);
        (_gunneryKey, _gunneryVal) = AddMetricRow(combatBody);
        (_accuracyKey, _accuracyVal) = AddMetricRow(combatBody);
        (_ordnanceKey, _ordnanceVal) = AddMetricRow(combatBody);

        // Full-width Landing & Airframe Assessment strip.
        _landingSection = CreateSectionCard(out VBoxContainer landingBody, out _landingHeader);
        outer.AddChild(_landingSection);

        var landingRow = new HBoxContainer();
        landingRow.AddThemeConstantOverride("separation", 24);
        landingBody.AddChild(landingRow);

        var gradeGroup = new HBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        gradeGroup.AddThemeConstantOverride("separation", 12);
        landingRow.AddChild(gradeGroup);

        _touchdownGradeKey = CreateLabel(13, TextMuted);
        _touchdownGradeKey.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        _touchdownGradeKey.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        gradeGroup.AddChild(_touchdownGradeKey);

        _touchdownBadge = new PanelContainer { SizeFlagsVertical = Control.SizeFlags.ShrinkCenter };
        gradeGroup.AddChild(_touchdownBadge);

        _touchdownGradeVal = CreateLabel(12, TextMuted, HorizontalAlignment.Center);
        _touchdownBadge.AddChild(_touchdownGradeVal);

        var sinkGroup = new HBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        sinkGroup.AddThemeConstantOverride("separation", 12);
        landingRow.AddChild(sinkGroup);

        _touchdownSinkKey = CreateLabel(13, TextMuted);
        _touchdownSinkKey.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        _touchdownSinkKey.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        sinkGroup.AddChild(_touchdownSinkKey);

        _touchdownSinkVal = CreateLabel(14, TextIvory, HorizontalAlignment.Right);
        _touchdownSinkVal.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        sinkGroup.AddChild(_touchdownSinkVal);

        outer.AddChild(CreateRule());

        // Footer row: localized toggle hint (left) + Close button (right).
        var footerRow = new HBoxContainer();
        footerRow.AddThemeConstantOverride("separation", 12);
        outer.AddChild(footerRow);

        _hintLabel = CreateLabel(12, TextMuted);
        _hintLabel.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        _hintLabel.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        footerRow.AddChild(_hintLabel);

        _closeButton = new Button
        {
            CustomMinimumSize = new Vector2(124.0f, 34.0f),
        };
        RegisterFontScale(_closeButton, 14);
        _closeButton.Pressed += () => Close();
        footerRow.AddChild(_closeButton);

        LocalizationService.LanguageChanged += OnLanguageChanged;
        _built = true;

        ApplyAccessibility();
        ApplyLocalizedLabels();
        RenderSnapshot(_snapshot, force: true);
    }

    public override void _ExitTree()
    {
        if (_built)
        {
            LocalizationService.LanguageChanged -= OnLanguageChanged;
        }
    }

    public override void _Input(InputEvent @event)
    {
        if (!IsOpen)
        {
            return;
        }

        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            if (key.Keycode == Key.Tab || key.PhysicalKeycode == Key.Tab
                || key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape)
            {
                Close();
                GetViewport().SetInputAsHandled();
            }
        }
    }

    /// <summary>Updates the displayed aircraft name.</summary>
    public void SetAircraftName(string displayName)
    {
        _aircraftDisplayName = string.IsNullOrWhiteSpace(displayName) ? "Aircraft" : displayName.Trim();
        if (_built)
        {
            _aircraftLabel.Text = LocalizationService.Tr("debrief.aircraft_line", _aircraftDisplayName);
        }
    }

    /// <summary>
    /// Locks the panel to a deterministic <c>--demo-debrief</c> showcase snapshot.
    /// </summary>
    public void SetDemoSnapshot(in SortieDebriefSnapshot snapshot)
    {
        _demoLocked = true;
        _snapshot = snapshot;
        if (_built)
        {
            RenderSnapshot(in _snapshot, force: true);
        }
    }

    /// <summary>
    /// Synchronizes live sortie data. When the panel is hidden, stores the value struct
    /// without formatting any strings (0 B allocation).
    /// </summary>
    public void SyncLiveSnapshot(in SortieDebriefSnapshot snapshot)
    {
        if (_demoLocked)
        {
            return;
        }

        _snapshot = snapshot;
        if (IsOpen)
        {
            RenderSnapshot(in _snapshot, force: false);
        }
    }

    /// <summary>Opens the debrief card and renders the latest snapshot.</summary>
    public void Open()
    {
        if (!_built)
        {
            return;
        }

        ApplyAccessibility();
        ApplyLocalizedLabels();
        RenderSnapshot(in _snapshot, force: true);
        Visible = true;
    }

    /// <summary>Hides the debrief card (0 draw calls while hidden).</summary>
    public void Close(bool notify = true)
    {
        if (!_built || !Visible)
        {
            return;
        }

        Visible = false;
        if (notify)
        {
            Closed?.Invoke();
        }
    }

    /// <summary>Re-applies high-contrast and UI text-scale accessibility settings.</summary>
    public void ApplyAccessibility()
    {
        if (!_built)
        {
            return;
        }

        bool hc = GameSettings.HudHighContrast;
        float uiScale = GameSettings.UiTextScale;

        _card.AddThemeStyleboxOverride("panel", CreateBoxStyle(
            hc ? CardBgHighContrast : CardBg,
            BrassBorder,
            borderWidth: 2,
            radius: 4,
            padX: 24.0f,
            padY: 20.0f));

        StyleBoxFlat sectionStyle = CreateBoxStyle(
            hc ? SectionBgHighContrast : SectionBg,
            hc ? BrassBorder : SectionBorder,
            borderWidth: 1,
            radius: 3,
            padX: 14.0f,
            padY: 12.0f);
        _flightSection.AddThemeStyleboxOverride("panel", sectionStyle);
        _combatSection.AddThemeStyleboxOverride("panel", sectionStyle);
        _landingSection.AddThemeStyleboxOverride("panel", sectionStyle);

        StyleBoxFlat btnNormal = CreateBoxStyle(
            new Color(0.11f, 0.135f, 0.165f, 0.96f),
            BrassBorder,
            borderWidth: 1,
            radius: 3,
            padX: 16.0f,
            padY: 6.0f);
        StyleBoxFlat btnHover = CreateBoxStyle(
            new Color(0.17f, 0.20f, 0.23f, 0.98f),
            BrassAccent,
            borderWidth: 1,
            radius: 3,
            padX: 16.0f,
            padY: 6.0f);
        StyleBoxFlat btnPressed = CreateBoxStyle(
            new Color(0.22f, 0.18f, 0.10f, 0.98f),
            BrassAccent,
            borderWidth: 2,
            radius: 3,
            padX: 16.0f,
            padY: 6.0f);

        _closeButton.AddThemeStyleboxOverride("normal", btnNormal);
        _closeButton.AddThemeStyleboxOverride("hover", btnHover);
        _closeButton.AddThemeStyleboxOverride("pressed", btnPressed);
        _closeButton.AddThemeStyleboxOverride("focus", btnHover);
        _closeButton.AddThemeColorOverride("font_color", TextIvory);
        _closeButton.AddThemeColorOverride("font_hover_color", TextHighlight);
        _closeButton.AddThemeColorOverride("font_pressed_color", TextHighlight);
        _closeButton.AddThemeColorOverride("font_focus_color", TextHighlight);

        for (int i = 0; i < _scaledFontControls.Count; i++)
        {
            (Control ctrl, int baseSize) = _scaledFontControls[i];
            ctrl.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(baseSize, uiScale));
        }
    }

    private void OnLanguageChanged()
    {
        if (!_built)
        {
            return;
        }

        ApplyLocalizedLabels();
        RenderSnapshot(in _snapshot, force: true);
    }

    private void ApplyLocalizedLabels()
    {
        _stampLabel.Text = LocalizationService.Tr("debrief.header_stamp");
        _titleLabel.Text = LocalizationService.Tr("debrief.title");
        _aircraftLabel.Text = LocalizationService.Tr("debrief.aircraft_line", _aircraftDisplayName);

        _flightHeader.Text = LocalizationService.Tr("debrief.section.flight");
        _combatHeader.Text = LocalizationService.Tr("debrief.section.combat");
        _landingHeader.Text = LocalizationService.Tr("debrief.section.landing");

        _durationKey.Text = LocalizationService.Tr("debrief.metric.duration");
        _distanceKey.Text = LocalizationService.Tr("debrief.metric.distance");
        _peakIasKey.Text = LocalizationService.Tr("debrief.metric.peak_ias");
        _peakAltKey.Text = LocalizationService.Tr("debrief.metric.peak_altitude");
        _peakGKey.Text = LocalizationService.Tr("debrief.metric.peak_g");

        _fightersKey.Text = LocalizationService.Tr("debrief.metric.fighters_downed");
        _bombersKey.Text = LocalizationService.Tr("debrief.metric.bombers_downed");
        _targetsKey.Text = LocalizationService.Tr("debrief.metric.strike_targets");
        _gunneryKey.Text = LocalizationService.Tr("debrief.metric.gunnery");
        _accuracyKey.Text = LocalizationService.Tr("debrief.metric.accuracy");
        _ordnanceKey.Text = LocalizationService.Tr("debrief.metric.ordnance");

        _touchdownGradeKey.Text = LocalizationService.Tr("debrief.metric.touchdown_grade");
        _touchdownSinkKey.Text = LocalizationService.Tr("debrief.metric.touchdown_sink");

        _hintLabel.Text = LocalizationService.Tr("debrief.hint");
        _closeButton.Text = LocalizationService.Tr("debrief.close");
    }

    private void RenderSnapshot(in SortieDebriefSnapshot snap, bool force)
    {
        string currentLang = LocalizationService.CurrentLanguage;
        if (!force && _hasRenderedSnapshot
            && string.Equals(_lastRenderedLanguage, currentLang, StringComparison.Ordinal)
            && SnapshotsDisplayEquivalent(in _lastRendered, in snap))
        {
            return;
        }

        _hasRenderedSnapshot = true;
        _lastRendered = snap;
        _lastRenderedLanguage = currentLang;

        CultureInfo inv = CultureInfo.InvariantCulture;

        // Duration MM:SS
        Span<char> durBuf = stackalloc char[8];
        int durLen = SortieDebriefModel.FormatDuration(snap.DurationSeconds, durBuf);
        _durationVal.Text = new string(durBuf[..durLen]);

        // Ground track distance
        _distanceVal.Text = LocalizationService.Tr("debrief.unit.km", snap.DistanceKm.ToString("F1", inv));

        // Peak IAS (km/h & kt)
        int iasKmh = (int)System.Math.Round(snap.PeakIasKmh);
        int iasKt = (int)System.Math.Round(snap.PeakIasKt);
        _peakIasVal.Text = LocalizationService.Tr("debrief.unit.ias", iasKmh.ToString(inv), iasKt.ToString(inv));

        // Peak Altitude (m)
        int altM = (int)System.Math.Round(snap.PeakAltitudeM);
        _peakAltVal.Text = LocalizationService.Tr("debrief.unit.meters", altM.ToString("N0", inv));

        // Peak Load Factor (+G / -G)
        string posG = snap.PeakPositiveG.ToString("F1", inv);
        string negG = snap.PeakNegativeG < -0.05
            ? snap.PeakNegativeG.ToString("F1", inv)
            : "0.0";
        _peakGVal.Text = LocalizationService.Tr("debrief.unit.g_range", posG, negG);

        // Combat tallies
        _fightersVal.Text = snap.EnemyFightersDowned.ToString(inv);
        _fightersVal.AddThemeColorOverride("font_color", snap.EnemyFightersDowned > 0 ? TextHighlight : TextIvory);

        _bombersVal.Text = snap.BombersDowned.ToString(inv);
        _bombersVal.AddThemeColorOverride("font_color", snap.BombersDowned > 0 ? TextHighlight : TextIvory);

        _targetsVal.Text = snap.StrikeTargetsDestroyed.ToString(inv);
        _targetsVal.AddThemeColorOverride("font_color", snap.StrikeTargetsDestroyed > 0 ? TextHighlight : TextIvory);

        _gunneryVal.Text = LocalizationService.Tr(
            "debrief.unit.hits_fired",
            snap.RoundsHit.ToString(inv),
            snap.RoundsFired.ToString(inv));

        _accuracyVal.Text = LocalizationService.Tr(
            "debrief.unit.percent",
            snap.HitAccuracyPercent.ToString("F1", inv));
        _accuracyVal.AddThemeColorOverride("font_color", snap.HitAccuracyPercent > 0.0 ? TextHighlight : TextIvory);

        _ordnanceVal.Text = snap.OrdnanceReleased.ToString(inv);

        // Touchdown assessment
        _touchdownGradeVal.Text = LocalizationService.Tr(SortieDebriefModel.TouchdownGradeLocaleKey(snap.TouchdownGrade));
        ApplyTouchdownBadgeStyle(snap.TouchdownGrade);

        _touchdownSinkVal.Text = snap.HasTouchdown
            ? LocalizationService.Tr("debrief.unit.sink_ms", snap.TouchdownSinkRateMs.ToString("F1", inv))
            : LocalizationService.Tr("debrief.unit.na");

        // Outcome status badge
        _outcomeLabel.Text = LocalizationService.Tr(SortieDebriefModel.OutcomeLocaleKey(snap.Outcome));
        ApplyOutcomeBadgeStyle(snap.Outcome);
    }

    private void ApplyOutcomeBadgeStyle(SortieOutcome outcome)
    {
        (Color fill, Color border, Color text) = outcome switch
        {
            SortieOutcome.MissionAccomplished => (BadgeGreenFill, BadgeGreenBorder, BadgeGreenText),
            SortieOutcome.Landed => (BadgeAmberFill, BadgeAmberBorder, BadgeAmberText),
            SortieOutcome.AirframeLost => (BadgeRedFill, BadgeRedBorder, BadgeRedText),
            _ => (BadgeBlueFill, BadgeBlueBorder, BadgeBlueText),
        };

        _outcomeBadge.AddThemeStyleboxOverride(
            "panel",
            CreateBoxStyle(fill, border, borderWidth: 1, radius: 3, padX: 14.0f, padY: 7.0f));
        _outcomeLabel.AddThemeColorOverride("font_color", text);
    }

    private void ApplyTouchdownBadgeStyle(TouchdownGrade grade)
    {
        (Color fill, Color border, Color text) = grade switch
        {
            TouchdownGrade.Smooth => (BadgeGreenFill, BadgeGreenBorder, BadgeGreenText),
            TouchdownGrade.Firm => (BadgeAmberFill, BadgeAmberBorder, BadgeAmberText),
            TouchdownGrade.Hard => (BadgeRedFill, BadgeRedBorder, BadgeRedText),
            _ => (BadgeMutedFill, BadgeMutedBorder, TextMuted),
        };

        _touchdownBadge.AddThemeStyleboxOverride(
            "panel",
            CreateBoxStyle(fill, border, borderWidth: 1, radius: 3, padX: 10.0f, padY: 3.0f));
        _touchdownGradeVal.AddThemeColorOverride("font_color", text);
    }

    private PanelContainer CreateSectionCard(out VBoxContainer body, out Label headerLabel)
    {
        var panel = new PanelContainer
        {
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };

        body = new VBoxContainer();
        body.AddThemeConstantOverride("separation", 6);
        panel.AddChild(body);

        headerLabel = CreateLabel(12, BrassAccent);
        body.AddChild(headerLabel);
        body.AddChild(CreateRule());

        return panel;
    }

    private (Label Key, Label Value) AddMetricRow(VBoxContainer parent)
    {
        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 12);
        parent.AddChild(row);

        Label keyLabel = CreateLabel(13, TextMuted);
        keyLabel.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        row.AddChild(keyLabel);

        Label valLabel = CreateLabel(13, TextIvory, HorizontalAlignment.Right);
        row.AddChild(valLabel);

        return (keyLabel, valLabel);
    }

    private Label CreateLabel(
        int baseFontSize,
        Color color,
        HorizontalAlignment align = HorizontalAlignment.Left)
    {
        var label = new Label
        {
            HorizontalAlignment = align,
        };
        label.AddThemeColorOverride("font_color", color);
        RegisterFontScale(label, baseFontSize);
        return label;
    }

    private void RegisterFontScale(Control control, int baseFontSize)
    {
        _scaledFontControls.Add((control, baseFontSize));
    }

    private static ColorRect CreateRule() => new()
    {
        Color = BrassRule,
        CustomMinimumSize = new Vector2(0.0f, 1.0f),
        SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
    };

    private static StyleBoxFlat CreateBoxStyle(
        Color bg,
        Color border,
        int borderWidth,
        int radius,
        float padX,
        float padY) => new()
        {
            BgColor = bg,
            BorderColor = border,
            BorderWidthLeft = borderWidth,
            BorderWidthTop = borderWidth,
            BorderWidthRight = borderWidth,
            BorderWidthBottom = borderWidth,
            CornerRadiusTopLeft = radius,
            CornerRadiusTopRight = radius,
            CornerRadiusBottomLeft = radius,
            CornerRadiusBottomRight = radius,
            ContentMarginLeft = padX,
            ContentMarginRight = padX,
            ContentMarginTop = padY,
            ContentMarginBottom = padY,
        };

    private static bool SnapshotsDisplayEquivalent(
        in SortieDebriefSnapshot a,
        in SortieDebriefSnapshot b) =>
        (int)a.DurationSeconds == (int)b.DurationSeconds
        && (int)System.Math.Round(a.DistanceKm * 10.0) == (int)System.Math.Round(b.DistanceKm * 10.0)
        && (int)System.Math.Round(a.PeakIasKmh) == (int)System.Math.Round(b.PeakIasKmh)
        && (int)System.Math.Round(a.PeakAltitudeM) == (int)System.Math.Round(b.PeakAltitudeM)
        && (int)System.Math.Round(a.PeakPositiveG * 10.0) == (int)System.Math.Round(b.PeakPositiveG * 10.0)
        && (int)System.Math.Round(a.PeakNegativeG * 10.0) == (int)System.Math.Round(b.PeakNegativeG * 10.0)
        && a.EnemyFightersDowned == b.EnemyFightersDowned
        && a.BombersDowned == b.BombersDowned
        && a.StrikeTargetsDestroyed == b.StrikeTargetsDestroyed
        && a.RoundsFired == b.RoundsFired
        && a.RoundsHit == b.RoundsHit
        && a.OrdnanceReleased == b.OrdnanceReleased
        && a.HasTouchdown == b.HasTouchdown
        && a.TouchdownGrade == b.TouchdownGrade
        && (int)System.Math.Round(a.TouchdownSinkRateMs * 10.0) == (int)System.Math.Round(b.TouchdownSinkRateMs * 10.0)
        && a.Outcome == b.Outcome;
}
