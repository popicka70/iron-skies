using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.UI;

namespace IronSkies.Game;

/// <summary>
/// In-server Online Theatre Operations Ready Room &amp; Interactive Briefing Map
/// (ADR-0063 / Specs 0127–0130). Framed cleanly at 1280x720 below the top-right Language bar.
/// Tab contents live in <c>ReadyRoomPanel.Tabs.cs</c> and <c>ReadyRoomPanel.LogbookTab.cs</c>.
/// </summary>
public sealed partial class ReadyRoomPanel : CanvasLayer
{
    public const int OverlayLayer = 75;

    private static readonly Color BackdropColor = new(0.025f, 0.036f, 0.050f, 0.92f);
    private static readonly Color FrameBg = new(0.056f, 0.070f, 0.088f, 0.97f);
    private static readonly Color CardBg = new(0.078f, 0.096f, 0.118f, 0.95f);
    private static readonly Color SubCardBg = new(0.096f, 0.118f, 0.144f, 0.94f);
    private static readonly Color BrassBorder = new(0.76f, 0.60f, 0.31f, 0.90f);
    private static readonly Color BrassAccent = new(0.90f, 0.74f, 0.42f, 1.0f);
    private static readonly Color SubtleBorder = new(0.32f, 0.40f, 0.48f, 0.62f);
    private static readonly Color TextIvory = new(0.95f, 0.94f, 0.90f, 1.0f);
    private static readonly Color TextMuted = new(0.70f, 0.77f, 0.82f, 1.0f);
    private static readonly Color AlliesColor = new(0.28f, 0.62f, 0.96f, 1.0f);
    private static readonly Color AlliesFill = new(0.12f, 0.28f, 0.48f, 0.92f);
    private static readonly Color AxisColor = new(0.90f, 0.34f, 0.28f, 1.0f);
    private static readonly Color AxisFill = new(0.42f, 0.15f, 0.14f, 0.92f);
    private static readonly Color ContestedColor = new(0.98f, 0.76f, 0.22f, 1.0f);
    private static readonly Color FlyGreenBg = new(0.15f, 0.36f, 0.20f, 0.98f);
    private static readonly Color FlyGreenBorder = new(0.46f, 0.86f, 0.54f, 1.0f);
    private static readonly Color DangerBg = new(0.30f, 0.12f, 0.12f, 0.95f);
    private static readonly Color DangerBorder = new(0.84f, 0.36f, 0.32f, 0.95f);

    public event Action<string>? CoalitionSelected;
    public event Action<OnlineSortieRequestPacket>? SortieRequested;
    public event Action<string>? LogbookRefreshRequested;
    public event Action<string>? SquadronTagChangeRequested;
    public event Action? ServerAdminRequested;
    public event Action? LeaveServerRequested;
    public event Action? SettingsChanged;

    private readonly OnlineBriefingMapModel _mapModel = new();
    private readonly List<(Control Control, int BaseFontSize)> _scaledControls = new();

    private Control _root = null!;
    private PanelContainer _languageBarPanel = null!;
    private Label _languageLabel = null!;
    private OptionButton _languageOption = null!;
    private PanelContainer _mainFrame = null!;

    private Label _opTitleLabel = null!;
    private Label _opDateClockLabel = null!;
    private Label _missionStateBadge = null!;
    private readonly List<Button> _coalitionButtons = new();
    private HBoxContainer _coalitionButtonsRow = null!;
    private Label _leftTicketsLabel = null!;
    private ProgressBar _leftTicketsBar = null!;
    private Label _rightTicketsLabel = null!;
    private ProgressBar _rightTicketsBar = null!;

    private PanelContainer _mapCard = null!;
    private Label _mapHeaderLabel = null!;
    private Label _mapLegendLabel = null!;
    private OnlineBriefingMapCanvas _mapCanvas = null!;
    private Label _mapBriefingFooter = null!;

    private PanelContainer _rightCard = null!;
    private readonly Button[] _tabButtons = new Button[5];
    private readonly Control[] _tabPages = new Control[5];
    private int _activeTab;
    private Button _flyButton = null!;
    private Button _serverAdminButton = null!;
    private Button _leaveButton = null!;
    private bool _serverAdminVisible;

    private OnlineBriefingPacket? _briefing;
    private OnlineFrontlinePacket? _frontline;
    private OnlineObjectivePacket? _objectives;
    private OnlineRosterPacket? _roster;
    private WeatherPreset? _weatherPreset;
    private long _localPeerId;
    private string _selectedCoalition = string.Empty;
    private string _selectedAirfieldId = string.Empty;
    private SpawnKind _selectedSpawnKind = SpawnKind.RunwayThreshold;
    private string _selectedAircraftId = string.Empty;
    private string _selectedLoadout = string.Empty;
    private double _selectedFuelFraction = 0.80;
    private double _selectedConvergenceM = 250.0;
    private double _localElapsedOffsetS;
    private bool _syncingUi;
    private bool _built;
    private bool _uiRefreshPendingWhileHidden;
    private AirfieldCatalog? _latestCatalog;

    public bool IsOpen => _built && Visible;
    public OnlineBriefingMapModel MapModel => _mapModel;

    public void Build()
    {
        if (_built) return;
        Name = "ReadyRoomPanel";
        Layer = OverlayLayer;
        ProcessMode = ProcessModeEnum.Always;
        Visible = false;

        _root = new Control { MouseFilter = Control.MouseFilterEnum.Stop };
        _root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        AddChild(_root);

        var backdrop = new ColorRect { Color = BackdropColor, MouseFilter = Control.MouseFilterEnum.Stop };
        backdrop.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(backdrop);

        BuildLanguageBar();
        BuildMainFrame();

        LocalizationService.LanguageChanged += OnLanguageChanged;
        _built = true;
        SelectTab(0);
        ApplyTheme();
        ApplyLocalizedTexts();
    }

    public override void _ExitTree() => LocalizationService.LanguageChanged -= OnLanguageChanged;

    public void Open()
    {
        Build();
        if (_uiRefreshPendingWhileHidden)
        {
            FlushDeferredUiRefresh();
        }
        ApplyTheme();
        SyncLanguageSelection();
        Visible = true;
        _mapCanvas.QueueRedraw();
    }

    private void FlushDeferredUiRefresh()
    {
        _uiRefreshPendingWhileHidden = false;
        if (_briefing is not null)
        {
            _mapModel.UpdateState(_briefing, _frontline, _objectives, _latestCatalog);
            SyncCoalitionForPlayMode(_briefing, opChanged: false);
            EnsureValidSelectedAirfield();
        }
        if (_logistics is not null)
        {
            _mapModel.UpdateLogistics(_logistics);
        }
        RefreshHeader();
        RefreshSortieTab();
        RefreshWeatherTab();
        RefreshObjectivesTab();
        RefreshRosterTab();
        RefreshLogbookTab();
        RefreshCampaignHeaderStrip();
        RefreshSelectedAirfieldLogisticsCard();
        RefreshMapSelection();
        RefreshFlyButtonState();
    }

    public void Close() => Visible = false;

    public void SetServerAdminVisible(bool visible)
    {
        _serverAdminVisible = visible;
        if (_built && _serverAdminButton is not null)
        {
            _serverAdminButton.Visible = visible;
        }
    }

    public void TickClock(double delta)
    {
        if (!IsOpen || _briefing is null || delta <= 0.0) return;
        _localElapsedOffsetS += delta;
        RefreshClockHeader();
    }

    public void UpdateBriefing(OnlineBriefingPacket briefing, AirfieldCatalog? airfieldCatalog)
    {
        Build();
        bool opChanged = _briefing is null || !string.Equals(_briefing.OperationId, briefing.OperationId, StringComparison.Ordinal);
        bool modeChanged = _briefing is null
            || _briefing.PlayMode != briefing.PlayMode
            || !string.Equals(_briefing.CoopPlayerCoalition, briefing.CoopPlayerCoalition, StringComparison.OrdinalIgnoreCase);
        _briefing = briefing;
        _latestCatalog = airfieldCatalog;
        _localElapsedOffsetS = 0.0;

        if (!Visible)
        {
            if (opChanged || modeChanged)
            {
                _mapModel.UpdateState(_briefing, _frontline, _objectives, airfieldCatalog);
                SyncCoalitionForPlayMode(briefing, opChanged);
                if (opChanged) _selectedSpawnKind = briefing.PreferredDefaultSpawn;
                EnsureValidSelectedAirfield();
            }
            _uiRefreshPendingWhileHidden = true;
            return;
        }

        _mapModel.UpdateState(_briefing, _frontline, _objectives, airfieldCatalog);

        SyncCoalitionForPlayMode(briefing, opChanged);
        if (opChanged) _selectedSpawnKind = briefing.PreferredDefaultSpawn;

        EnsureValidSelectedAirfield();
        RefreshHeader();
        RefreshCampaignHeaderStrip();
        RefreshSortieTab();
        RefreshWeatherTab();
        RefreshObjectivesTab();
        RefreshRosterTab();
        RefreshLogbookTab();
        RefreshMapSelection();
        RefreshFlyButtonState();
    }

    private void SyncCoalitionForPlayMode(OnlineBriefingPacket briefing, bool opChanged)
    {
        if (briefing.PlayMode == OnlinePlayMode.Coop
            && !string.IsNullOrWhiteSpace(briefing.CoopPlayerCoalition)
            && HasCoalition(briefing.CoopPlayerCoalition))
        {
            _selectedCoalition = briefing.CoopPlayerCoalition;
            return;
        }

        if (opChanged || string.IsNullOrEmpty(_selectedCoalition) || !HasCoalition(_selectedCoalition))
        {
            _selectedCoalition = briefing.Coalitions.Count > 0 ? briefing.Coalitions[0].Id : "allies";
        }
    }

    private bool IsCoalitionAiOnly(string coalitionId) =>
        _briefing is not null
        && _briefing.PlayMode == OnlinePlayMode.Coop
        && !string.IsNullOrWhiteSpace(_briefing.CoopPlayerCoalition)
        && !string.Equals(coalitionId, _briefing.CoopPlayerCoalition, StringComparison.OrdinalIgnoreCase);

    public void UpdateFrontline(OnlineFrontlinePacket frontline)
    {
        Build();
        _frontline = frontline;
        if (!Visible)
        {
            _uiRefreshPendingWhileHidden = true;
            return;
        }
        _mapModel.UpdateFrontline(frontline);
        _mapCanvas.QueueRedraw();
    }

    public void UpdateObjectives(OnlineObjectivePacket objectives)
    {
        Build();
        _objectives = objectives;
        if (!Visible)
        {
            _uiRefreshPendingWhileHidden = true;
            return;
        }
        _mapModel.UpdateObjectives(objectives);
        RefreshTicketBars();
        RefreshObjectivesTab();
        _mapCanvas.QueueRedraw();
    }

    public void UpdateRoster(OnlineRosterPacket roster, long localPeerId)
    {
        Build();
        _roster = roster;
        _localPeerId = localPeerId;
        if (!Visible)
        {
            _uiRefreshPendingWhileHidden = true;
            return;
        }
        RefreshRosterTab();
    }

    public void UpdateLogbook(OnlineLogbookSnapshotPacket? snapshot)
    {
        Build();
        _logbook = snapshot;
        if (!Visible)
        {
            _uiRefreshPendingWhileHidden = true;
            return;
        }
        RefreshLogbookTab();
    }

    public void SetWeatherPreset(WeatherPreset? preset)
    {
        Build();
        _weatherPreset = preset;
        if (!Visible)
        {
            _uiRefreshPendingWhileHidden = true;
            return;
        }
        RefreshWeatherTab();
    }

    public void SelectTab(int index)
    {
        if (!_built || index < 0 || index >= _tabPages.Length) return;
        _activeTab = index;
        for (int i = 0; i < _tabPages.Length; i++)
        {
            _tabPages[i].Visible = i == index;
            StyleTabButton(_tabButtons[i], active: i == index);
        }

        if (index == 1) RefreshWeatherTab();
        else if (index == 4) RefreshLogbookTab();
    }

    public bool SelectTabByName(string? nameOrIndex)
    {
        if (string.IsNullOrWhiteSpace(nameOrIndex)) return false;
        string trimmed = nameOrIndex.Trim().ToLowerInvariant();
        if (int.TryParse(trimmed, NumberStyles.Integer, CultureInfo.InvariantCulture, out int idx)
            && idx >= 0 && idx < _tabPages.Length)
        {
            SelectTab(idx);
            return true;
        }

        int mapped = trimmed switch
        {
            "sortie" => 0,
            "weather" => 1,
            "objectives" or "obj" => 2,
            "roster" => 3,
            "logbook" or "leaderboard" or "career" => 4,
            _ => -1,
        };
        if (mapped < 0) return false;
        SelectTab(mapped);
        return true;
    }

    private void BuildLanguageBar()
    {
        _languageBarPanel = new PanelContainer
        {
            AnchorLeft = 1.0f, AnchorTop = 0.0f, AnchorRight = 1.0f, AnchorBottom = 0.0f,
            GrowHorizontal = Control.GrowDirection.Begin,
            OffsetLeft = -270.0f, OffsetTop = 10.0f, OffsetRight = -16.0f, OffsetBottom = 44.0f,
        };
        _root.AddChild(_languageBarPanel);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 8);
        _languageBarPanel.AddChild(row);

        _languageLabel = MakeLabel(13, TextMuted);
        _languageLabel.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        row.AddChild(_languageLabel);

        _languageOption = new OptionButton { CustomMinimumSize = new Vector2(168.0f, 26.0f), FocusMode = Control.FocusModeEnum.All };
        RegisterScale(_languageOption, 13);
        PopulateLanguageOptions();
        _languageOption.ItemSelected += index =>
        {
            if (_syncingUi) return;
            GameSettings.Language = LocalizationCatalog.NormalizeOrDefault(_languageOption.GetItemMetadata((int)index).AsString());
            GameSettings.Save();
            LocalizationService.SetLanguage(GameSettings.Language);
            SettingsChanged?.Invoke();
        };
        row.AddChild(_languageOption);
    }

    private void BuildMainFrame()
    {
        // Symmetric 18 px side/bottom margins cleanly below the y=10..44 top-right Language bar.
        _mainFrame = new PanelContainer
        {
            AnchorLeft = 0.0f, AnchorTop = 0.0f, AnchorRight = 1.0f, AnchorBottom = 1.0f,
            OffsetLeft = 18.0f, OffsetTop = 52.0f, OffsetRight = -18.0f, OffsetBottom = -18.0f,
        };
        _root.AddChild(_mainFrame);

        var outer = new VBoxContainer();
        outer.AddThemeConstantOverride("separation", 8);
        _mainFrame.AddChild(outer);

        BuildHeader(outer);

        var split = new HBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        split.AddThemeConstantOverride("separation", 12);
        outer.AddChild(split);

        BuildMapPane(split);
        BuildRightPane(split);
    }

    private void BuildHeader(VBoxContainer parent)
    {
        var topRow = new HBoxContainer();
        topRow.AddThemeConstantOverride("separation", 12);
        parent.AddChild(topRow);

        var titleGroup = new HBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        titleGroup.AddThemeConstantOverride("separation", 12);
        topRow.AddChild(titleGroup);

        _opTitleLabel = MakeLabel(19, BrassAccent);
        _opTitleLabel.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        titleGroup.AddChild(_opTitleLabel);

        _opDateClockLabel = MakeLabel(13, TextIvory);
        _opDateClockLabel.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        titleGroup.AddChild(_opDateClockLabel);

        _missionStateBadge = MakeLabel(12, ContestedColor);
        _missionStateBadge.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        titleGroup.AddChild(_missionStateBadge);

        _coalitionButtonsRow = new HBoxContainer();
        _coalitionButtonsRow.AddThemeConstantOverride("separation", 6);
        topRow.AddChild(_coalitionButtonsRow);

        var ticketRow = new HBoxContainer();
        ticketRow.AddThemeConstantOverride("separation", 10);
        parent.AddChild(ticketRow);

        _leftTicketsLabel = MakeLabel(12, AlliesColor);
        _leftTicketsLabel.CustomMinimumSize = new Vector2(142.0f, 0.0f);
        ticketRow.AddChild(_leftTicketsLabel);

        _leftTicketsBar = CreateTicketBar(AlliesColor);
        ticketRow.AddChild(_leftTicketsBar);

        _rightTicketsBar = CreateTicketBar(AxisColor);
        _rightTicketsBar.FillMode = (int)ProgressBar.FillModeEnum.EndToBegin;
        ticketRow.AddChild(_rightTicketsBar);

        _rightTicketsLabel = MakeLabel(12, AxisColor, HorizontalAlignment.Right);
        _rightTicketsLabel.CustomMinimumSize = new Vector2(142.0f, 0.0f);
        ticketRow.AddChild(_rightTicketsLabel);
    }

    private void BuildMapPane(HBoxContainer parent)
    {
        _mapCard = new PanelContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        parent.AddChild(_mapCard);

        var col = new VBoxContainer();
        col.AddThemeConstantOverride("separation", 5);
        _mapCard.AddChild(col);

        var hdrRow = new HBoxContainer();
        hdrRow.AddThemeConstantOverride("separation", 8);
        col.AddChild(hdrRow);

        _mapHeaderLabel = MakeLabel(12, BrassAccent);
        _mapHeaderLabel.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        hdrRow.AddChild(_mapHeaderLabel);

        _mapLegendLabel = MakeLabel(11, TextMuted, HorizontalAlignment.Right);
        hdrRow.AddChild(_mapLegendLabel);

        _mapCanvas = new OnlineBriefingMapCanvas(_mapModel)
        {
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            SizeFlagsVertical = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(460.0f, 360.0f),
            ClipContents = true,
            MouseFilter = Control.MouseFilterEnum.Stop,
        };
        _mapCanvas.AirfieldClicked += OnMapAirfieldClicked;
        _mapCanvas.HoverTextChanged += OnMapHoverTextChanged;
        col.AddChild(_mapCanvas);

        _mapBriefingFooter = MakeLabel(11, TextMuted);
        _mapBriefingFooter.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _mapBriefingFooter.CustomMinimumSize = new Vector2(0.0f, 30.0f);
        col.AddChild(_mapBriefingFooter);
    }

    private void BuildRightPane(HBoxContainer parent)
    {
        _rightCard = new PanelContainer { CustomMinimumSize = new Vector2(484.0f, 0.0f), SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        parent.AddChild(_rightCard);

        var col = new VBoxContainer();
        col.AddThemeConstantOverride("separation", 8);
        _rightCard.AddChild(col);

        var tabBar = new HBoxContainer();
        tabBar.AddThemeConstantOverride("separation", 4);
        col.AddChild(tabBar);

        for (int i = 0; i < _tabButtons.Length; i++)
        {
            int idx = i;
            var btn = new Button
            {
                ToggleMode = true,
                SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
                CustomMinimumSize = new Vector2(0.0f, 28.0f),
                ClipText = true,
                TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
            };
            RegisterScale(btn, 11);
            btn.Pressed += () =>
            {
                SelectTab(idx);
                if (idx == 4) RequestLogbookRefresh();
            };
            tabBar.AddChild(btn);
            _tabButtons[i] = btn;
        }

        _tabPages[0] = BuildSortieTab();
        _tabPages[1] = BuildWeatherTab();
        _tabPages[2] = BuildObjectivesTab();
        _tabPages[3] = BuildRosterTab();
        _tabPages[4] = BuildLogbookTab();
        for (int i = 0; i < _tabPages.Length; i++)
        {
            _tabPages[i].SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            _tabPages[i].SizeFlagsVertical = Control.SizeFlags.ExpandFill;
            col.AddChild(_tabPages[i]);
        }

        var footer = new HBoxContainer();
        footer.AddThemeConstantOverride("separation", 8);
        col.AddChild(footer);

        _flyButton = new Button { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, CustomMinimumSize = new Vector2(120.0f, 38.0f) };
        RegisterScale(_flyButton, 16);
        _flyButton.Pressed += OnFlyPressed;
        footer.AddChild(_flyButton);

        _serverAdminButton = new Button
        {
            Visible = _serverAdminVisible,
            CustomMinimumSize = new Vector2(118.0f, 38.0f),
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterScale(_serverAdminButton, 13);
        _serverAdminButton.Pressed += () => ServerAdminRequested?.Invoke();
        footer.AddChild(_serverAdminButton);

        _leaveButton = new Button
        {
            CustomMinimumSize = new Vector2(118.0f, 38.0f),
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterScale(_leaveButton, 13);
        _leaveButton.Pressed += () => LeaveServerRequested?.Invoke();
        footer.AddChild(_leaveButton);
    }

    private void RefreshHeader()
    {
        if (_briefing is null) return;
        _opTitleLabel.Text = TrOrFallback(_briefing.TitleKey, _briefing.Title).ToUpperInvariant();
        RefreshClockHeader();
        RebuildCoalitionButtons();
        RefreshTicketBars();
        UpdateDefaultBriefingFooter();
    }

    private void RefreshClockHeader()
    {
        if (_briefing is null) return;
        double elapsed = _briefing.ElapsedSeconds + _localElapsedOffsetS;
        double utcHour = (_briefing.UtcStartHour + elapsed / 3600.0) % 24.0;
        int hh = (int)Math.Floor(utcHour);
        int mm = (int)Math.Floor((utcHour - hh) * 60.0);
        double rem = Math.Max(0.0, _briefing.DurationSeconds - elapsed);
        _opDateClockLabel.Text = string.Format(
            CultureInfo.InvariantCulture, "{0}  ·  {1:00}:{2:00} UTC  ·  {3:00}:{4:00}:{5:00}",
            _briefing.MissionDate, hh, mm, (int)(rem / 3600.0), (int)((rem % 3600.0) / 60.0), (int)(rem % 60.0));

        if (_briefing.InDebrief)
        {
            int debRem = Math.Max(0, (int)Math.Ceiling(_briefing.DebriefRemainingSeconds - _localElapsedOffsetS));
            string winner = string.IsNullOrWhiteSpace(_briefing.WinnerCoalition)
                ? LocalizationService.Tr("online.ready.draw")
                : GetCoalitionDisplayName(_briefing.WinnerCoalition);
            _missionStateBadge.Text = LocalizationService.Tr("online.ready.mission_debrief_banner", winner, debRem);
        }
        else
        {
            _missionStateBadge.Text = string.Empty;
        }
    }

    private void RebuildCoalitionButtons()
    {
        if (_briefing is null) return;
        foreach (Node child in _coalitionButtonsRow.GetChildren()) child.QueueFree();
        _coalitionButtons.Clear();

        for (int i = 0; i < _briefing.Coalitions.Count; i++)
        {
            OnlineBriefingCoalition c = _briefing.Coalitions[i];
            bool aiOnly = IsCoalitionAiOnly(c.Id);
            bool selected = !aiOnly && string.Equals(c.Id, _selectedCoalition, StringComparison.OrdinalIgnoreCase);
            Color accent = i == 0 ? AlliesColor : AxisColor;
            Color fill = i == 0 ? AlliesFill : AxisFill;
            string countSuffix = aiOnly
                ? $"({LocalizationService.Tr("online.mode.ai_only_tag")})"
                : $"({c.PlayerCount})";
            var btn = new Button
            {
                Text = $"{LocalizeCoalitionName(c.Id, c.DisplayName)} {countSuffix}",
                ToggleMode = !aiOnly,
                ButtonPressed = selected,
                Disabled = aiOnly,
                TooltipText = aiOnly ? LocalizationService.Tr("online.reject.coalition_ai_only") : string.Empty,
                CustomMinimumSize = new Vector2(106.0f, 28.0f),
            };
            btn.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(12, GameSettings.UiTextScale));
            StyleBoxFlat st = MakeBox(selected ? fill : CardBg, selected ? accent : SubtleBorder, selected ? 2 : 1, 10.0f, 3.0f);
            btn.AddThemeStyleboxOverride("normal", st);
            btn.AddThemeStyleboxOverride("pressed", st);
            btn.AddThemeStyleboxOverride("hover", MakeBox(fill, accent, 2, 10.0f, 3.0f));
            btn.AddThemeStyleboxOverride("disabled", MakeBox(new Color(0.06f, 0.07f, 0.09f, 0.72f), new Color(accent.R, accent.G, accent.B, 0.40f), 1, 10.0f, 3.0f));
            btn.AddThemeColorOverride("font_color", selected ? Colors.White : accent);
            btn.AddThemeColorOverride("font_disabled_color", new Color(accent.R * 0.75f, accent.G * 0.75f, accent.B * 0.75f, 0.78f));
            string cid = c.Id;
            if (!aiOnly) btn.Pressed += () => OnCoalitionButtonPressed(cid);
            _coalitionButtonsRow.AddChild(btn);
            _coalitionButtons.Add(btn);
        }
    }

    private void RefreshTicketBars()
    {
        if (_briefing is null || _briefing.Coalitions.Count < 2) return;
        OnlineBriefingCoalition c0 = _briefing.Coalitions[0], c1 = _briefing.Coalitions[1];
        int t0 = c0.CurrentTickets, m0 = Math.Max(1, c0.InitialTickets);
        int t1 = c1.CurrentTickets, m1 = Math.Max(1, c1.InitialTickets);

        if (_objectives is not null)
        {
            for (int i = 0; i < _objectives.Coalitions.Count; i++)
            {
                OnlineCoalitionTickets ct = _objectives.Coalitions[i];
                if (string.Equals(ct.CoalitionId, c0.Id, StringComparison.OrdinalIgnoreCase)) { t0 = ct.Tickets; m0 = Math.Max(1, ct.MaxTickets); }
                else if (string.Equals(ct.CoalitionId, c1.Id, StringComparison.OrdinalIgnoreCase)) { t1 = ct.Tickets; m1 = Math.Max(1, ct.MaxTickets); }
            }
        }

        _leftTicketsLabel.Text = $"{LocalizeCoalitionName(c0.Id, c0.DisplayName)}  {t0}/{m0}";
        _leftTicketsBar.MaxValue = m0;
        _leftTicketsBar.Value = Math.Clamp(t0, 0, m0);
        _rightTicketsLabel.Text = $"{t1}/{m1}  {LocalizeCoalitionName(c1.Id, c1.DisplayName)}";
        _rightTicketsBar.MaxValue = m1;
        _rightTicketsBar.Value = Math.Clamp(t1, 0, m1);
    }

    private void OnCoalitionButtonPressed(string coalitionId)
    {
        if (IsCoalitionAiOnly(coalitionId))
        {
            ShowInlineWarning(LocalizationService.Tr("online.reject.coalition_ai_only"));
            RebuildCoalitionButtons();
            return;
        }

        if (string.Equals(_selectedCoalition, coalitionId, StringComparison.OrdinalIgnoreCase))
        {
            RebuildCoalitionButtons();
            return;
        }

        _selectedCoalition = coalitionId;
        ClearStatusMessage();
        EnsureValidSelectedAirfield();
        RebuildCoalitionButtons();
        RefreshSortieTab();
        RefreshWeatherTab();
        RefreshObjectivesTab();
        RefreshMapSelection();
        RefreshFlyButtonState();
        CoalitionSelected?.Invoke(coalitionId);
    }

    private void OnMapAirfieldClicked(OnlineBriefingAirfield af)
    {
        if (string.Equals(af.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase))
        {
            _selectedAirfieldId = af.AirfieldId;
            ClearStatusMessage();
            RefreshSortieTab();
            RefreshWeatherTab();
            RefreshMapSelection();
            RefreshFlyButtonState();
        }
        else
        {
            ShowInlineWarning(LocalizationService.Tr(
                "online.ready.enemy_airfield_hint",
                _mapModel.GetFullAirfieldName(af.AirfieldId),
                GetCoalitionDisplayName(af.Coalition)));
        }
    }

    private void OnMapHoverTextChanged(string? hoverText)
    {
        if (!string.IsNullOrWhiteSpace(hoverText))
        {
            _mapBriefingFooter.Text = hoverText;
            _mapBriefingFooter.AddThemeColorOverride("font_color", TextIvory);
        }
        else
        {
            UpdateDefaultBriefingFooter();
        }
    }

    private void UpdateDefaultBriefingFooter()
    {
        if (_briefing is null) return;
        _mapBriefingFooter.Text = TrOrFallback(_briefing.BriefingKey, LocalizationService.Tr("online.ready.map_hint"));
        _mapBriefingFooter.AddThemeColorOverride("font_color", TextMuted);
    }

    private void RefreshMapSelection() => _mapCanvas.SetSelection(_selectedCoalition, _selectedAirfieldId);

    private void OnFlyPressed()
    {
        if (_briefing is null || string.IsNullOrEmpty(_selectedAirfieldId) || string.IsNullOrEmpty(_selectedAircraftId)) return;
        ClearStatusMessage();
        SortieRequested?.Invoke(new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, _selectedCoalition, _selectedAirfieldId, _selectedSpawnKind,
            _selectedAircraftId, _selectedLoadout, _selectedFuelFraction, _selectedConvergenceM));
    }

    private void OnLanguageChanged()
    {
        if (!_built) return;
        SyncLanguageSelection();
        ApplyLocalizedTexts();
        RefreshHeader();
        RefreshSortieTab();
        RefreshWeatherTab();
        RefreshObjectivesTab();
        RefreshRosterTab();
        RefreshLogbookTab();
    }

    private void ApplyLocalizedTexts()
    {
        _languageLabel.Text = LocalizationService.Tr("settings.language");
        _mapHeaderLabel.Text = LocalizationService.Tr("online.ready.map_title");
        _mapLegendLabel.Text = LocalizationService.Tr("online.ready.map_legend");
        _tabButtons[0].Text = LocalizationService.Tr("online.ready.tab.sortie");
        _tabButtons[1].Text = LocalizationService.Tr("online.ready.tab.weather");
        _tabButtons[2].Text = LocalizationService.Tr("online.ready.tab.objectives");
        _tabButtons[3].Text = LocalizationService.Tr("online.ready.tab.roster");
        _tabButtons[4].Text = LocalizationService.Tr("online.ready.tab.logbook");
        _flyButton.Text = LocalizationService.Tr("online.ready.fly_button");
        _serverAdminButton.Text = LocalizationService.Tr("admin.menu_button");
        _serverAdminButton.TooltipText = _serverAdminButton.Text;
        _leaveButton.Text = LocalizationService.Tr("pause.leave_server");
        _leaveButton.TooltipText = _leaveButton.Text;
        ApplyTabsLocalization();
        ApplyLogbookTabLocalization();
    }

    private void ApplyTheme()
    {
        if (_root is null) return;
        AccessibilityPalette pal = GameSettings.CurrentPalette;
        _root.Theme = UiAccessibility.BuildMenuTheme(GameSettings.ColorVision, GameSettings.UiTextScale, GameSettings.HudHighContrast);
        _languageBarPanel.AddThemeStyleboxOverride("panel", UiAccessibility.CreatePanelStyle(pal, GameSettings.HudHighContrast, 12.0f, 5.0f));
        _mainFrame.AddThemeStyleboxOverride("panel", MakeBox(FrameBg, BrassBorder, 2, 12.0f, 10.0f));
        _mapCard.AddThemeStyleboxOverride("panel", MakeBox(CardBg, SubtleBorder, 1, 10.0f, 8.0f));
        _rightCard.AddThemeStyleboxOverride("panel", MakeBox(CardBg, SubtleBorder, 1, 10.0f, 8.0f));

        StyleBoxFlat flyNorm = MakeBox(FlyGreenBg, FlyGreenBorder, 2, 14.0f, 6.0f);
        _flyButton.AddThemeStyleboxOverride("normal", flyNorm);
        _flyButton.AddThemeStyleboxOverride("hover", MakeBox(new Color(0.20f, 0.46f, 0.26f, 1.0f), FlyGreenBorder, 2, 14.0f, 6.0f));
        _flyButton.AddThemeStyleboxOverride("pressed", flyNorm);
        _flyButton.AddThemeColorOverride("font_color", Colors.White);

        StyleBoxFlat adminNorm = MakeBox(SubCardBg, BrassBorder, 1, 10.0f, 6.0f);
        _serverAdminButton.AddThemeStyleboxOverride("normal", adminNorm);
        _serverAdminButton.AddThemeStyleboxOverride("hover", MakeBox(new Color(0.16f, 0.18f, 0.22f, 0.98f), BrassAccent, 2, 10.0f, 6.0f));
        _serverAdminButton.AddThemeStyleboxOverride("pressed", adminNorm);
        _serverAdminButton.AddThemeColorOverride("font_color", BrassAccent);

        StyleBoxFlat leaveNorm = MakeBox(DangerBg, DangerBorder, 1, 10.0f, 6.0f);
        _leaveButton.AddThemeStyleboxOverride("normal", leaveNorm);
        _leaveButton.AddThemeStyleboxOverride("hover", MakeBox(new Color(0.42f, 0.16f, 0.16f, 0.98f), DangerBorder, 2, 10.0f, 6.0f));
        _leaveButton.AddThemeColorOverride("font_color", new Color(0.99f, 0.84f, 0.82f));

        for (int i = 0; i < _scaledControls.Count; i++)
        {
            if (GodotObject.IsInstanceValid(_scaledControls[i].Control))
            {
                _scaledControls[i].Control.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(_scaledControls[i].BaseFontSize, GameSettings.UiTextScale));
            }
        }

        for (int i = 0; i < _tabButtons.Length; i++) StyleTabButton(_tabButtons[i], i == _activeTab);
        if (_briefing is not null)
        {
            RebuildCoalitionButtons();
            RefreshObjectivesTab();
            RefreshRosterTab();
        }

        RefreshLogbookTab();
    }

    private void PopulateLanguageOptions()
    {
        _languageOption.Clear();
        IReadOnlyList<LocaleDescriptor> locales = LocalizationService.AvailableLocales;
        for (int i = 0; i < locales.Count; i++)
        {
            _languageOption.AddItem(locales[i].DisplayLabel);
            _languageOption.SetItemMetadata(i, locales[i].Code);
        }

        SyncLanguageSelection();
    }

    private void SyncLanguageSelection()
    {
        if (_languageOption is null || _languageOption.ItemCount == 0) return;
        _syncingUi = true;
        try
        {
            string resolved = LocalizationService.Catalog.ResolveAvailableCode(LocalizationService.CurrentLanguage);
            for (int i = 0; i < _languageOption.ItemCount; i++)
            {
                if (string.Equals(_languageOption.GetItemMetadata(i).AsString(), resolved, StringComparison.Ordinal))
                {
                    _languageOption.Selected = i;
                    return;
                }
            }

            _languageOption.Selected = 0;
        }
        finally { _syncingUi = false; }
    }

    private bool HasCoalition(string coalitionId)
    {
        if (_briefing is null) return false;
        for (int i = 0; i < _briefing.Coalitions.Count; i++)
            if (string.Equals(_briefing.Coalitions[i].Id, coalitionId, StringComparison.OrdinalIgnoreCase)) return true;
        return false;
    }

    private string GetCoalitionDisplayName(string coalitionId)
    {
        if (_briefing is not null)
        {
            for (int i = 0; i < _briefing.Coalitions.Count; i++)
                if (string.Equals(_briefing.Coalitions[i].Id, coalitionId, StringComparison.OrdinalIgnoreCase))
                    return LocalizeCoalitionName(_briefing.Coalitions[i].Id, _briefing.Coalitions[i].DisplayName);
        }

        return LocalizeCoalitionName(coalitionId, coalitionId);
    }

    internal static string LocalizeCoalitionName(string coalitionId, string fallback) =>
        TrOrFallback("online.coalition." + coalitionId.Trim().ToLowerInvariant(), fallback);

    internal static string LocalizeOperationId(string? operationId, string? fallbackTitle = null)
    {
        string id = (operationId ?? string.Empty).Trim();
        string? titleKey = id.ToLowerInvariant() switch
        {
            "battle-of-britain-1940" => "online.op.battle_of_britain.title",
            "el-alamein-1942" => "online.op.el_alamein.title",
            "kursk-belgorod-1943" => "online.op.kursk_belgorod.title",
            "normandy-breakout-1944" => "online.op.normandy_breakout.title",
            "ardennes-winter-1944" => "online.op.ardennes_winter.title",
            "defense-of-the-reich-1945" => "online.op.defense_of_reich.title",
            "channel-fighter-sweep-1944" => "online.op.channel_fighter_sweep.title",
            "kursk-air-supremacy-1943" => "online.op.kursk_air_supremacy.title",
            "big-week-strategic-raids-1944" => "online.op.big_week_strategic.title",
            "blitz-london-swarm-defense-1940" => "online.op.blitz_swarm_defense.title",
            "ruhr-bomber-swarm-defense-1945" => "online.op.ruhr_swarm_defense.title",
            "caen-scramble-1944" => "online.op.caen_scramble.title",
            "blitz-munda-lagoon-1943" => "online.op.blitz_munda_lagoon.title",
            "blitz-guadalcanal-henderson-1942" => "online.op.blitz_guadalcanal_henderson.title",
            "blitz-vila-kolombangara-1943" => "online.op.blitz_vila_kolombangara.title",
            "blitz-normandy-beachhead-1944" => "online.op.blitz_normandy_beachhead.title",
            "blitz-kursk-prokhorovka-1943" => "online.op.blitz_kursk_prokhorovka.title",
            "blitz-dover-convoy-1940" => "online.op.blitz_dover_convoy.title",
            "blitz-ruhr-jabo-defense-1944" => "online.op.blitz_ruhr_jabo_defense.title",
            _ => null,
        };
        string fallback = !string.IsNullOrWhiteSpace(fallbackTitle)
            ? fallbackTitle!
            : (string.IsNullOrEmpty(id) ? "—" : MultiplayerMain.FormatLogisticsLinkName(id));
        return TrOrFallback(titleKey, fallback);
    }

    internal static OnlineMissionPace ResolveKnownOperationPace(string? operationId) =>
        (operationId ?? string.Empty).Trim().ToLowerInvariant() switch
        {
            "blitz-munda-lagoon-1943"
                or "blitz-guadalcanal-henderson-1942"
                or "blitz-vila-kolombangara-1943"
                or "blitz-normandy-beachhead-1944"
                or "blitz-kursk-prokhorovka-1943"
                or "blitz-dover-convoy-1940"
                or "blitz-ruhr-jabo-defense-1944" => OnlineMissionPace.Blitz,
            "caen-scramble-1944"
                or "channel-fighter-sweep-1944"
                or "kursk-air-supremacy-1943"
                or "blitz-london-swarm-defense-1940" => OnlineMissionPace.Fast,
            "battle-of-britain-1940"
                or "el-alamein-1942"
                or "ardennes-winter-1944"
                or "ruhr-bomber-swarm-defense-1945" => OnlineMissionPace.Medium,
            _ => OnlineMissionPace.LongTerm,
        };

    internal static string LocalizePaceTag(OnlineMissionPace pace) => pace switch
    {
        OnlineMissionPace.Blitz => LocalizationService.Tr("online.pace.tag_blitz"),
        OnlineMissionPace.Fast => LocalizationService.Tr("online.pace.tag_fast"),
        OnlineMissionPace.Medium => LocalizationService.Tr("online.pace.tag_medium"),
        _ => LocalizationService.Tr("online.pace.tag_long_term"),
    };

    private static string TrOrFallback(string? key, string fallback)
    {
        if (string.IsNullOrWhiteSpace(key)) return fallback;
        string translated = LocalizationService.Tr(key);
        return string.Equals(translated, key, StringComparison.Ordinal) ? fallback : translated;
    }

    private Label MakeLabel(int fontSize, Color color, HorizontalAlignment align = HorizontalAlignment.Left, bool registerStaticScale = true)
    {
        var label = new Label { HorizontalAlignment = align };
        label.AddThemeColorOverride("font_color", color);
        if (registerStaticScale)
            RegisterScale(label, fontSize);
        else
            label.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(fontSize, GameSettings.UiTextScale));
        return label;
    }

    private void RegisterScale(Control c, int basePx) => _scaledControls.Add((c, basePx));

    private static ProgressBar CreateTicketBar(Color fillCol)
    {
        var bar = new ProgressBar
        {
            MinValue = 0.0, MaxValue = 1000.0, Value = 1000.0, ShowPercentage = false,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(80.0f, 12.0f), SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        bar.AddThemeStyleboxOverride("background", MakeBox(new Color(0.08f, 0.10f, 0.13f, 0.95f), SubtleBorder, 1, 0, 0));
        bar.AddThemeStyleboxOverride("fill", MakeBox(fillCol, fillCol, 0, 0, 0));
        return bar;
    }

    private static void StyleTabButton(Button btn, bool active)
    {
        btn.SetPressedNoSignal(active);
        StyleBoxFlat st = MakeBox(active ? new Color(0.14f, 0.21f, 0.28f, 0.98f) : SubCardBg, active ? BrassAccent : SubtleBorder, active ? 2 : 1, 5.0f, 3.0f);
        btn.AddThemeStyleboxOverride("normal", st);
        btn.AddThemeStyleboxOverride("pressed", st);
        btn.AddThemeStyleboxOverride("hover", MakeBox(new Color(0.17f, 0.25f, 0.33f, 0.98f), BrassAccent, 2, 5.0f, 3.0f));
        btn.AddThemeColorOverride("font_color", active ? BrassAccent : TextMuted);
        btn.AddThemeColorOverride("font_pressed_color", BrassAccent);
    }

    private static StyleBoxFlat MakeBox(Color bg, Color border, int borderW, float padX, float padY) => new()
    {
        BgColor = bg, BorderColor = border,
        BorderWidthLeft = borderW, BorderWidthTop = borderW, BorderWidthRight = borderW, BorderWidthBottom = borderW,
        CornerRadiusTopLeft = 4, CornerRadiusTopRight = 4, CornerRadiusBottomLeft = 4, CornerRadiusBottomRight = 4,
        ContentMarginLeft = padX, ContentMarginRight = padX, ContentMarginTop = padY, ContentMarginBottom = padY,
    };
}
