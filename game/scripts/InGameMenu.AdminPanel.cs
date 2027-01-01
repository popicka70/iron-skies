using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game;

public sealed partial class InGameMenu : CanvasLayer
{
    public event Action<OidcAdminCommandPacket>? AdminCommandRequested;
    public event Action? AdminNextOperationRequested;
    public event Action<string>? AdminSwitchOperationRequested;
    public event Action<OnlinePlayMode, string>? AdminSetPlayModeRequested;

    private Control? _adminOverlay;
    private PanelContainer? _adminPanel;
    private Label? _adminTitleLabel;
    private Label? _adminRoleBadgeLabel;
    private CheckButton? _adminWhitelistCheck;
    private Button? _adminRefreshButton;
    private Label? _adminStatusLabel;
    private PanelContainer? _adminOpsCard;
    private Label? _adminOpsHeader, _adminOpsCurrentLabel;
    private Button? _adminOpsNextButton, _adminOpsSwitchButton;
    private OptionButton? _adminOpsPaceFilter;
    private OptionButton? _adminOpsSelector;
    private OptionButton? _adminPlayModeSelector;
    private Button? _adminPlayModeApplyButton;
    private Label? _adminPlayersHeader;
    private VBoxContainer? _adminPlayersList;
    private Label? _adminAdminsHeader;
    private HBoxContainer? _adminAdminsAddRow;
    private LineEdit? _adminAdminsInput;
    private Button? _adminAdminsAddButton;
    private VBoxContainer? _adminAdminsList;
    private Label? _adminAllowlistHeader;
    private LineEdit? _adminAllowlistInput;
    private Button? _adminAllowlistAddButton;
    private VBoxContainer? _adminAllowlistList;
    private Label? _adminBansHeader;
    private VBoxContainer? _adminBansList;
    private Button? _adminBackButton;

    private OidcAdminStatePacket? _latestAdminState;
    private bool _adminSyncing;
    private bool _adminOpenedDirectly;
    private int _adminSelectedPaceFilter = -1; // -1 = all, 0 = Fast, 1 = Medium, 2 = LongTerm
    private string[] _adminPlaylistOperationIds = Array.Empty<string>();
    private int _adminActiveOperationIndex = -1;
    private string _adminActiveOperationId = string.Empty;
    private string _adminActiveOperationTitle = string.Empty;
    private OnlinePlayMode _adminPlayMode = OnlinePlayMode.Competitive;
    private string _adminCoopCoalition = string.Empty;
    private (string Id, string Name)[] _adminCoalitions = Array.Empty<(string, string)>();

    private bool IsAdminPanelVisible => _adminOverlay is not null && _adminOverlay.Visible;
    private bool CanManageOperations => _kind == MenuKind.Multiplayer && _latestAdminState is { CallerRole: >= OidcRole.Admin };

    public void UpdateAdminPlaylist(
        IReadOnlyList<string>? playlistOperationIds, int activeOperationIndex,
        string? activeOperationId = null, string? activeOperationTitle = null)
    {
        if (playlistOperationIds is not null)
        {
            _adminPlaylistOperationIds = new string[playlistOperationIds.Count];
            for (int i = 0; i < playlistOperationIds.Count; i++) _adminPlaylistOperationIds[i] = playlistOperationIds[i];
            _adminActiveOperationIndex = activeOperationIndex >= 0 && activeOperationIndex < _adminPlaylistOperationIds.Length ? activeOperationIndex : -1;
        }
        if (!string.IsNullOrWhiteSpace(activeOperationId))
        {
            _adminActiveOperationId = activeOperationId.Trim();
            int matched = Array.FindIndex(_adminPlaylistOperationIds, id => string.Equals(id, _adminActiveOperationId, StringComparison.OrdinalIgnoreCase));
            if (matched >= 0) _adminActiveOperationIndex = matched;
        }
        if (!string.IsNullOrWhiteSpace(activeOperationTitle)) _adminActiveOperationTitle = activeOperationTitle.Trim();
        RefreshAdminOperationsSection();
    }

    public void UpdateAdminPlayMode(
        OnlinePlayMode playMode, string? coopCoalition, IReadOnlyList<OnlineBriefingCoalition>? coalitions)
    {
        _adminPlayMode = playMode;
        _adminCoopCoalition = (coopCoalition ?? string.Empty).Trim();
        if (coalitions is { Count: > 0 })
        {
            _adminCoalitions = new (string, string)[coalitions.Count];
            for (int i = 0; i < coalitions.Count; i++)
                _adminCoalitions[i] = (coalitions[i].Id, coalitions[i].DisplayName);
        }
        RefreshAdminOperationsSection();
    }

    /// <summary>
    /// Applies the latest authoritative <see cref="OidcAdminStatePacket"/> from the server.
    /// Keeps the Server Admin button hidden unless <c>CallerRole &gt;= Admin</c> in Multiplayer mode.
    /// </summary>
    public void UpdateAdminState(OidcAdminStatePacket state)
    {
        ArgumentNullException.ThrowIfNull(state);
        _latestAdminState = state;
        bool canAdmin = _kind == MenuKind.Multiplayer && state.CallerRole >= OidcRole.Admin;
        if (_serverAdminButton is not null)
        {
            bool visibilityChanged = _serverAdminButton.Visible != canAdmin;
            _serverAdminButton.Visible = canAdmin;
            if (visibilityChanged)
            {
                RewireMainMenuFocusChain();
            }
        }

        if (!canAdmin && IsAdminPanelVisible)
        {
            CloseAdminPanel();
            return;
        }

        RefreshAdminPanelUi();
    }

    private void RewireMainMenuFocusChain()
    {
        var visible = new List<Control>(_mainMenuFocusControls.Count);
        for (int i = 0; i < _mainMenuFocusControls.Count; i++)
        {
            Control ctrl = _mainMenuFocusControls[i];
            if (ctrl.Visible)
            {
                visible.Add(ctrl);
            }
        }

        if (visible.Count > 0)
        {
            UiAccessibility.WireVerticalChain(visible, wrap: true);
        }
    }

    private void BuildAdminPanel()
    {
        _adminOverlay = new Control { Visible = false };
        _adminOverlay.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(_adminOverlay);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.72f) };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _adminOverlay.AddChild(dim);

        _adminPanel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -380.0f,
            OffsetTop = -285.0f,
            OffsetRight = 380.0f,
            OffsetBottom = 285.0f,
        };
        _adminOverlay.AddChild(_adminPanel);

        var outer = new VBoxContainer();
        outer.AddThemeConstantOverride("separation", 8);
        _adminPanel.AddChild(outer);

        var headerRow = new HBoxContainer();
        headerRow.AddThemeConstantOverride("separation", 10);
        outer.AddChild(headerRow);

        _adminTitleLabel = new Label
        {
            Text = LocalizationService.Tr("admin.title"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_adminTitleLabel, 22);
        headerRow.AddChild(_adminTitleLabel);

        _adminRoleBadgeLabel = new Label
        {
            HorizontalAlignment = HorizontalAlignment.Right,
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_adminRoleBadgeLabel, 13);
        headerRow.AddChild(_adminRoleBadgeLabel);

        var toolbar = new HBoxContainer();
        toolbar.AddThemeConstantOverride("separation", 10);
        outer.AddChild(toolbar);

        _adminWhitelistCheck = new CheckButton
        {
            Text = LocalizationService.Tr("admin.whitelist_mode"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_adminWhitelistCheck, 14);
        _adminWhitelistCheck.Toggled += pressed =>
        {
            if (_adminSyncing)
            {
                return;
            }

            EmitAdminCommand(new OidcAdminCommandPacket(OidcAdminOp.SetWhitelistMode, BoolArg: pressed));
        };
        toolbar.AddChild(_adminWhitelistCheck);

        _adminRefreshButton = new Button
        {
            Text = LocalizationService.Tr("admin.refresh"),
            CustomMinimumSize = new Vector2(110.0f, 32.0f),
        };
        RegisterFontScale(_adminRefreshButton, 14);
        _adminRefreshButton.Pressed += () => EmitAdminCommand(new OidcAdminCommandPacket(OidcAdminOp.RequestState));
        toolbar.AddChild(_adminRefreshButton);

        _adminStatusLabel = new Label
        {
            Text = string.Empty,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            CustomMinimumSize = new Vector2(0.0f, 18.0f),
        };
        RegisterFontScale(_adminStatusLabel, 12);
        _adminStatusLabel.AddThemeColorOverride("font_color", new Color(0.85f, 0.78f, 0.56f));
        outer.AddChild(_adminStatusLabel);

        var scroll = new ScrollContainer
        {
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            SizeFlagsVertical = Control.SizeFlags.ExpandFill,
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        outer.AddChild(scroll);

        var body = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        body.AddThemeConstantOverride("separation", 10);
        scroll.AddChild(body);

        // Operation Rotation card (Owner / Admin only)
        BuildAdminOperationsSection(body);

        // Connected players roster
        _adminPlayersHeader = MakeAdminSectionHeader(body, "admin.section_players");
        _adminPlayersList = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        _adminPlayersList.AddThemeConstantOverride("separation", 4);
        body.AddChild(_adminPlayersList);

        // Server admins management (Owner only — supports offline email or canonical iss|sub)
        _adminAdminsHeader = MakeAdminSectionHeader(body, "admin.section_admins");
        _adminAdminsHeader.Visible = false;
        _adminAdminsAddRow = new HBoxContainer { Visible = false };
        _adminAdminsAddRow.AddThemeConstantOverride("separation", 8);
        body.AddChild(_adminAdminsAddRow);

        _adminAdminsInput = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("admin.allowlist_placeholder"),
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_adminAdminsInput, 13);
        _adminAdminsInput.TextSubmitted += _ => SubmitAdminAdd();
        _adminAdminsAddRow.AddChild(_adminAdminsInput);

        _adminAdminsAddButton = new Button
        {
            Text = LocalizationService.Tr("admin.add_admin"),
            CustomMinimumSize = new Vector2(108.0f, 30.0f),
        };
        RegisterFontScale(_adminAdminsAddButton, 13);
        _adminAdminsAddButton.Pressed += SubmitAdminAdd;
        _adminAdminsAddRow.AddChild(_adminAdminsAddButton);

        _adminAdminsList = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, Visible = false };
        _adminAdminsList.AddThemeConstantOverride("separation", 4);
        body.AddChild(_adminAdminsList);

        // Allowlist section
        _adminAllowlistHeader = MakeAdminSectionHeader(body, "admin.section_allowlist");
        var allowAddRow = new HBoxContainer();
        allowAddRow.AddThemeConstantOverride("separation", 8);
        body.AddChild(allowAddRow);

        _adminAllowlistInput = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("admin.allowlist_placeholder"),
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_adminAllowlistInput, 13);
        _adminAllowlistInput.TextSubmitted += _ => SubmitAllowlistAdd();
        allowAddRow.AddChild(_adminAllowlistInput);

        _adminAllowlistAddButton = new Button
        {
            Text = LocalizationService.Tr("admin.add"),
            CustomMinimumSize = new Vector2(88.0f, 30.0f),
        };
        RegisterFontScale(_adminAllowlistAddButton, 13);
        _adminAllowlistAddButton.Pressed += SubmitAllowlistAdd;
        allowAddRow.AddChild(_adminAllowlistAddButton);

        _adminAllowlistList = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        _adminAllowlistList.AddThemeConstantOverride("separation", 4);
        body.AddChild(_adminAllowlistList);

        // Active bans section
        _adminBansHeader = MakeAdminSectionHeader(body, "admin.section_bans");
        _adminBansList = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        _adminBansList.AddThemeConstantOverride("separation", 4);
        body.AddChild(_adminBansList);

        _adminBackButton = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
        };
        RegisterFontScale(_adminBackButton, 16);
        _adminBackButton.Pressed += CloseAdminPanel;
        outer.AddChild(_adminBackButton);
    }

    private Label MakeAdminSectionHeader(VBoxContainer parent, string localeKey)
    {
        var label = new Label { Text = LocalizationService.Tr(localeKey) };
        RegisterFontScale(label, 12);
        label.AddThemeColorOverride("font_color", new Color(0.65f, 0.78f, 0.72f));
        parent.AddChild(label);
        return label;
    }

    /// <summary>
    /// Opens the Server Admin panel directly from the Ready Room without showing the intermediate
    /// pause menu; pressing Back or Escape returns straight to the Ready Room.
    /// </summary>
    public void OpenAdminDirectly()
    {
        if (_kind != MenuKind.Multiplayer || _adminOverlay is null || _latestAdminState is not { CallerRole: >= OidcRole.Admin })
        {
            return;
        }

        if (IsOpen)
        {
            OpenAdminPanel();
            return;
        }

        ApplyAccessibilityTheme();
        _syncingSettings = true;
        try
        {
            SelectLanguageOption(LocalizationService.CurrentLanguage);
        }
        finally
        {
            _syncingSettings = false;
        }

        _pendingAction = null;
        _confirmation.Visible = false;
        _settingsOverlay.Visible = false;
        _mainPanel.Visible = false;
        _buttons.Visible = true;
        _root.Visible = true;
        _adminOpenedDirectly = true;
        RefreshAdminPanelUi();
        _adminOverlay.Visible = true;
        Opened?.Invoke();
        EmitAdminCommand(new OidcAdminCommandPacket(OidcAdminOp.RequestState));
        _adminBackButton?.CallDeferred(Control.MethodName.GrabFocus);
    }

    private void OpenAdminPanel()
    {
        if (_adminOverlay is null)
        {
            return;
        }

        _adminOpenedDirectly = false;
        RefreshAdminPanelUi();
        _mainPanel.Visible = false;
        _adminOverlay.Visible = true;
        EmitAdminCommand(new OidcAdminCommandPacket(OidcAdminOp.RequestState));
        _adminBackButton?.CallDeferred(Control.MethodName.GrabFocus);
    }

    private void CloseAdminPanel()
    {
        if (_adminOverlay is not null)
        {
            _adminOverlay.Visible = false;
        }

        if (_adminOpenedDirectly)
        {
            _adminOpenedDirectly = false;
            ContinueFlight();
            return;
        }

        _mainPanel.Visible = true;
        if (_serverAdminButton is { Visible: true })
        {
            _serverAdminButton.CallDeferred(Control.MethodName.GrabFocus);
        }
        else
        {
            _continueButton.CallDeferred(Control.MethodName.GrabFocus);
        }
    }

    private void HideAdminPanelOnMenuTransition()
    {
        _adminOpenedDirectly = false;
        if (_adminOverlay is not null)
        {
            _adminOverlay.Visible = false;
        }
    }

    private void ApplyAdminPanelAccessibilityTheme(
        AccessibilityPalette palette, StyleBoxFlat panelStyle, Color textPrimary, Color textMuted)
    {
        if (_adminPanel is null)
        {
            return;
        }

        _adminPanel.AddThemeStyleboxOverride("panel", panelStyle);
        _adminTitleLabel?.AddThemeColorOverride("font_color", textPrimary);
        _adminRoleBadgeLabel?.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Accent));
        _adminOpsHeader?.AddThemeColorOverride("font_color", textMuted);
        _adminOpsCurrentLabel?.AddThemeColorOverride("font_color", textPrimary);
        _adminOpsCard?.AddThemeStyleboxOverride("panel", UiAccessibility.CreatePanelStyle(palette, GameSettings.HudHighContrast, 10.0f, 8.0f));
        _adminPlayersHeader?.AddThemeColorOverride("font_color", textMuted);
        _adminAdminsHeader?.AddThemeColorOverride("font_color", textMuted);
        _adminAllowlistHeader?.AddThemeColorOverride("font_color", textMuted);
        _adminBansHeader?.AddThemeColorOverride("font_color", textMuted);
    }

    private void ApplyAdminPanelLocalizedTexts()
    {
        if (_adminPanel is null)
        {
            return;
        }

        if (_adminTitleLabel is not null) _adminTitleLabel.Text = LocalizationService.Tr("admin.title");
        if (_adminWhitelistCheck is not null) _adminWhitelistCheck.Text = LocalizationService.Tr("admin.whitelist_mode");
        if (_adminRefreshButton is not null) _adminRefreshButton.Text = LocalizationService.Tr("admin.refresh");
        if (_adminOpsHeader is not null) _adminOpsHeader.Text = LocalizationService.Tr("admin.section_operations");
        if (_adminOpsNextButton is not null) _adminOpsNextButton.Text = LocalizationService.Tr("admin.ops.next_button");
        if (_adminOpsSwitchButton is not null) _adminOpsSwitchButton.Text = LocalizationService.Tr("admin.ops.switch_button");
        if (_adminPlayModeApplyButton is not null) _adminPlayModeApplyButton.Text = LocalizationService.Tr("admin.ops.apply_mode_button");
        if (_adminPlayersHeader is not null) _adminPlayersHeader.Text = LocalizationService.Tr("admin.section_players");
        if (_adminAdminsHeader is not null) _adminAdminsHeader.Text = LocalizationService.Tr("admin.section_admins");
        if (_adminAdminsInput is not null) _adminAdminsInput.PlaceholderText = LocalizationService.Tr("admin.allowlist_placeholder");
        if (_adminAdminsAddButton is not null) _adminAdminsAddButton.Text = LocalizationService.Tr("admin.add_admin");
        if (_adminAllowlistHeader is not null) _adminAllowlistHeader.Text = LocalizationService.Tr("admin.section_allowlist");
        if (_adminAllowlistInput is not null) _adminAllowlistInput.PlaceholderText = LocalizationService.Tr("admin.allowlist_placeholder");
        if (_adminAllowlistAddButton is not null) _adminAllowlistAddButton.Text = LocalizationService.Tr("admin.add");
        if (_adminBansHeader is not null) _adminBansHeader.Text = LocalizationService.Tr("admin.section_bans");
        if (_adminBackButton is not null) _adminBackButton.Text = LocalizationService.Tr("menu.back");
        RefreshAdminPanelUi();
    }

    private void RefreshAdminPanelUi()
    {
        if (_adminPanel is null || _latestAdminState is null)
        {
            return;
        }

        OidcAdminStatePacket state = _latestAdminState;
        _adminSyncing = true;
        try
        {
            if (_adminRoleBadgeLabel is not null)
            {
                _adminRoleBadgeLabel.Text = LocalizationService.Tr(
                    "admin.role_badge", LocalizedRoleName(state.CallerRole));
            }

            if (_adminWhitelistCheck is not null)
            {
                _adminWhitelistCheck.ButtonPressed = state.WhitelistEnabled;
            }

            if (_adminStatusLabel is not null)
            {
                _adminStatusLabel.Text = state.StatusMessage ?? string.Empty;
            }
        }
        finally
        {
            _adminSyncing = false;
        }

        RefreshAdminOperationsSection();
        RebuildAdminPlayersList(state);
        RebuildAdminAdminsList(state);
        RebuildAdminAllowlist(state);
        RebuildAdminBansList(state);
    }

    private void BuildAdminOperationsSection(VBoxContainer parent)
    {
        _adminOpsHeader = MakeAdminSectionHeader(parent, "admin.section_operations");
        _adminOpsHeader.Visible = false;
        _adminOpsCard = new PanelContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, Visible = false };
        parent.AddChild(_adminOpsCard);

        var col = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        col.AddThemeConstantOverride("separation", 6);
        _adminOpsCard.AddChild(col);

        var topRow = new HBoxContainer(); topRow.AddThemeConstantOverride("separation", 8); col.AddChild(topRow);
        _adminOpsCurrentLabel = new Label { Text = LocalizationService.Tr("admin.ops.none"), SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, SizeFlagsVertical = Control.SizeFlags.ShrinkCenter, ClipText = true };
        RegisterFontScale(_adminOpsCurrentLabel, 13); topRow.AddChild(_adminOpsCurrentLabel);

        _adminOpsNextButton = new Button { Text = LocalizationService.Tr("admin.ops.next_button"), CustomMinimumSize = new Vector2(144.0f, 30.0f), Disabled = true };
        RegisterFontScale(_adminOpsNextButton, 13);
        _adminOpsNextButton.Pressed += () => { if (CanManageOperations) AdminNextOperationRequested?.Invoke(); };
        topRow.AddChild(_adminOpsNextButton);

        var switchRow = new HBoxContainer(); switchRow.AddThemeConstantOverride("separation", 8); col.AddChild(switchRow);
        _adminOpsPaceFilter = new OptionButton { CustomMinimumSize = new Vector2(128.0f, 30.0f), Disabled = true };
        RegisterFontScale(_adminOpsPaceFilter, 12);
        _adminOpsPaceFilter.ItemSelected += idx =>
        {
            if (_adminSyncing || _adminOpsPaceFilter is null) return;
            _adminSelectedPaceFilter = _adminOpsPaceFilter.GetItemMetadata((int)idx).AsInt32();
            RefreshAdminOperationsSection();
        };
        switchRow.AddChild(_adminOpsPaceFilter);

        _adminOpsSelector = new OptionButton { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, CustomMinimumSize = new Vector2(0.0f, 30.0f), Disabled = true };
        RegisterFontScale(_adminOpsSelector, 13); switchRow.AddChild(_adminOpsSelector);

        _adminOpsSwitchButton = new Button { Text = LocalizationService.Tr("admin.ops.switch_button"), CustomMinimumSize = new Vector2(144.0f, 30.0f), Disabled = true };
        RegisterFontScale(_adminOpsSwitchButton, 13);
        _adminOpsSwitchButton.Pressed += OnAdminSwitchOperationPressed;
        switchRow.AddChild(_adminOpsSwitchButton);

        var modeRow = new HBoxContainer(); modeRow.AddThemeConstantOverride("separation", 8); col.AddChild(modeRow);
        _adminPlayModeSelector = new OptionButton { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, CustomMinimumSize = new Vector2(0.0f, 30.0f), Disabled = true };
        RegisterFontScale(_adminPlayModeSelector, 13); modeRow.AddChild(_adminPlayModeSelector);

        _adminPlayModeApplyButton = new Button { Text = LocalizationService.Tr("admin.ops.apply_mode_button"), CustomMinimumSize = new Vector2(144.0f, 30.0f), Disabled = true };
        RegisterFontScale(_adminPlayModeApplyButton, 13);
        _adminPlayModeApplyButton.Pressed += OnAdminApplyPlayModePressed;
        modeRow.AddChild(_adminPlayModeApplyButton);
    }

    private void RefreshAdminOperationsSection()
    {
        if (_adminOpsHeader is null || _adminOpsCard is null || _adminOpsCurrentLabel is null
            || _adminOpsNextButton is null || _adminOpsSelector is null || _adminOpsSwitchButton is null) return;

        bool canAdmin = CanManageOperations;
        bool show = canAdmin && (_adminPlaylistOperationIds.Length > 0 || !string.IsNullOrEmpty(_adminActiveOperationId));
        _adminOpsHeader.Visible = show;
        _adminOpsCard.Visible = show;
        if (!show) { _adminOpsNextButton.Disabled = _adminOpsSelector.Disabled = _adminOpsSwitchButton.Disabled = true; return; }

        string activeId = _adminActiveOperationIndex >= 0 && _adminActiveOperationIndex < _adminPlaylistOperationIds.Length
            ? _adminPlaylistOperationIds[_adminActiveOperationIndex] : _adminActiveOperationId;
        string activeTitle = ReadyRoomPanel.LocalizeOperationId(activeId, _adminActiveOperationTitle);
        _adminOpsCurrentLabel.Text = _adminPlaylistOperationIds.Length > 0 && _adminActiveOperationIndex >= 0
            ? LocalizationService.Tr("admin.ops.current_pos", activeTitle, $"{_adminActiveOperationIndex + 1}/{_adminPlaylistOperationIds.Length}")
            : (!string.IsNullOrEmpty(activeId) ? LocalizationService.Tr("admin.ops.current", activeTitle) : LocalizationService.Tr("admin.ops.none"));
        _adminOpsCurrentLabel.TooltipText = activeId;

        if (_adminOpsPaceFilter is not null)
        {
            bool prevSync = _adminSyncing;
            _adminSyncing = true;
            try
            {
                _adminOpsPaceFilter.Clear();
                _adminOpsPaceFilter.AddItem(LocalizationService.Tr("admin.ops.pace_all")); _adminOpsPaceFilter.SetItemMetadata(0, -1);
                _adminOpsPaceFilter.AddItem(LocalizationService.Tr("online.pace.blitz_badge")); _adminOpsPaceFilter.SetItemMetadata(1, (int)OnlineMissionPace.Blitz);
                _adminOpsPaceFilter.AddItem(LocalizationService.Tr("online.pace.fast_badge")); _adminOpsPaceFilter.SetItemMetadata(2, (int)OnlineMissionPace.Fast);
                _adminOpsPaceFilter.AddItem(LocalizationService.Tr("online.pace.medium_badge")); _adminOpsPaceFilter.SetItemMetadata(3, (int)OnlineMissionPace.Medium);
                _adminOpsPaceFilter.AddItem(LocalizationService.Tr("online.pace.long_term_badge")); _adminOpsPaceFilter.SetItemMetadata(4, (int)OnlineMissionPace.LongTerm);
                int selFilterIdx = _adminSelectedPaceFilter switch
                {
                    (int)OnlineMissionPace.Blitz => 1,
                    (int)OnlineMissionPace.Fast => 2,
                    (int)OnlineMissionPace.Medium => 3,
                    (int)OnlineMissionPace.LongTerm => 4,
                    _ => 0,
                };
                _adminOpsPaceFilter.Selected = selFilterIdx;
                _adminOpsPaceFilter.Disabled = !canAdmin || _adminPlaylistOperationIds.Length == 0;
            }
            finally { _adminSyncing = prevSync; }
        }

        string prevSelectedId = _adminOpsSelector.Selected >= 0 && _adminOpsSelector.Selected < _adminOpsSelector.ItemCount
            ? _adminOpsSelector.GetItemMetadata(_adminOpsSelector.Selected).AsString() : string.Empty;
        _adminOpsSelector.Clear();
        int selectIdx = -1;
        int activeMatchIdx = -1;
        for (int i = 0; i < _adminPlaylistOperationIds.Length; i++)
        {
            string opId = _adminPlaylistOperationIds[i];
            OnlineMissionPace opPace = ReadyRoomPanel.ResolveKnownOperationPace(opId);
            if (_adminSelectedPaceFilter >= 0 && (int)opPace != _adminSelectedPaceFilter) continue;
            int itemIdx = _adminOpsSelector.ItemCount;
            string paceTag = ReadyRoomPanel.LocalizePaceTag(opPace);
            _adminOpsSelector.AddItem($"[{paceTag}] {ReadyRoomPanel.LocalizeOperationId(opId)}");
            _adminOpsSelector.SetItemMetadata(itemIdx, opId);
            if (string.Equals(opId, prevSelectedId, StringComparison.OrdinalIgnoreCase)) selectIdx = itemIdx;
            if (string.Equals(opId, activeId, StringComparison.OrdinalIgnoreCase)) activeMatchIdx = itemIdx;
        }
        if (_adminPlaylistOperationIds.Length == 0 && !string.IsNullOrEmpty(activeId))
        {
            string paceTag = ReadyRoomPanel.LocalizePaceTag(ReadyRoomPanel.ResolveKnownOperationPace(activeId));
            _adminOpsSelector.AddItem($"[{paceTag}] {activeTitle}");
            _adminOpsSelector.SetItemMetadata(0, activeId);
        }

        if (selectIdx < 0 && _adminOpsSelector.ItemCount > 0)
            selectIdx = activeMatchIdx >= 0 ? activeMatchIdx : 0;
        if (selectIdx >= 0) _adminOpsSelector.Selected = selectIdx;

        _adminOpsNextButton.Disabled = !canAdmin;
        _adminOpsSelector.Disabled = _adminOpsSwitchButton.Disabled = !canAdmin || _adminOpsSelector.ItemCount == 0;

        if (_adminPlayModeSelector is not null && _adminPlayModeApplyButton is not null)
        {
            _adminPlayModeSelector.Clear();
            _adminPlayModeSelector.AddItem(LocalizationService.Tr("admin.ops.play_mode_pvp"));
            _adminPlayModeSelector.SetItemMetadata(0, "pvp");
            int activeModeIdx = 0;

            (string Id, string Name)[] cols = _adminCoalitions.Length > 0
                ? _adminCoalitions
                : [("allies", "Allies"), ("axis", "Axis")];
            for (int c = 0; c < cols.Length; c++)
            {
                int idx = _adminPlayModeSelector.ItemCount;
                string colName = ReadyRoomPanel.LocalizeCoalitionName(cols[c].Id, cols[c].Name);
                _adminPlayModeSelector.AddItem(LocalizationService.Tr("admin.ops.play_mode_coop", colName));
                _adminPlayModeSelector.SetItemMetadata(idx, $"coop:{cols[c].Id}");
                if (_adminPlayMode == OnlinePlayMode.Coop
                    && string.Equals(_adminCoopCoalition, cols[c].Id, StringComparison.OrdinalIgnoreCase))
                {
                    activeModeIdx = idx;
                }
            }

            if (_adminPlayMode == OnlinePlayMode.Coop && activeModeIdx == 0 && _adminPlayModeSelector.ItemCount > 1)
                activeModeIdx = 1;
            _adminPlayModeSelector.Selected = activeModeIdx;
            _adminPlayModeSelector.Disabled = _adminPlayModeApplyButton.Disabled = !canAdmin;
        }
    }

    private void OnAdminSwitchOperationPressed()
    {
        if (!CanManageOperations || _adminOpsSelector is null || _adminOpsSelector.Selected < 0 || _adminOpsSelector.Selected >= _adminOpsSelector.ItemCount) return;
        string targetOpId = _adminOpsSelector.GetItemMetadata(_adminOpsSelector.Selected).AsString();
        if (!string.IsNullOrWhiteSpace(targetOpId)) AdminSwitchOperationRequested?.Invoke(targetOpId);
    }

    private void OnAdminApplyPlayModePressed()
    {
        if (!CanManageOperations || _adminPlayModeSelector is null || _adminPlayModeSelector.Selected < 0 || _adminPlayModeSelector.Selected >= _adminPlayModeSelector.ItemCount) return;
        string raw = _adminPlayModeSelector.GetItemMetadata(_adminPlayModeSelector.Selected).AsString();
        if (OidcAdminCommandPacket.TryParsePlayModeTarget(raw, out OnlinePlayMode mode, out string coopSide))
        {
            AdminSetPlayModeRequested?.Invoke(mode, coopSide);
        }
    }

    private void RebuildAdminPlayersList(OidcAdminStatePacket state)
    {
        if (_adminPlayersList is null)
        {
            return;
        }

        ClearChildren(_adminPlayersList);
        if (state.Peers.Count == 0)
        {
            AddEmptyAdminRow(_adminPlayersList, "admin.no_players");
            return;
        }

        int rowFontSize = UiAccessibility.ScaledFontSize(13, GameSettings.UiTextScale);
        int btnFontSize = UiAccessibility.ScaledFontSize(12, GameSettings.UiTextScale);

        for (int i = 0; i < state.Peers.Count; i++)
        {
            OidcAdminPeerEntry peer = state.Peers[i];
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            _adminPlayersList.AddChild(row);

            string shortId = FormatShortCanonicalId(peer.CanonicalId);
            var info = new Label
            {
                Text = $"{peer.Callsign}  [{LocalizedRoleName(peer.Role)}]  ({shortId})",
                SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
                ClipText = true,
            };
            info.AddThemeFontSizeOverride("font_size", rowFontSize);
            row.AddChild(info);

            bool canModerate = CanModeratePeer(state.CallerRole, peer.Role);

            var kickBtn = new Button
            {
                Text = LocalizationService.Tr("admin.kick"),
                CustomMinimumSize = new Vector2(64.0f, 26.0f),
                Disabled = !canModerate,
            };
            kickBtn.AddThemeFontSizeOverride("font_size", btnFontSize);
            string targetId = peer.CanonicalId;
            kickBtn.Pressed += () => EmitAdminCommand(
                new OidcAdminCommandPacket(OidcAdminOp.Kick, Target: targetId, Reason: "Kicked by admin"));
            row.AddChild(kickBtn);

            var banBtn = new Button
            {
                Text = LocalizationService.Tr("admin.ban"),
                CustomMinimumSize = new Vector2(64.0f, 26.0f),
                Disabled = !canModerate,
            };
            banBtn.AddThemeFontSizeOverride("font_size", btnFontSize);
            banBtn.Pressed += () => EmitAdminCommand(
                new OidcAdminCommandPacket(OidcAdminOp.BanIdentity, Target: targetId, Reason: "Banned by admin"));
            row.AddChild(banBtn);

            if (state.CallerRole == OidcRole.Owner && peer.Role != OidcRole.Owner)
            {
                bool isAdminPeer = peer.Role == OidcRole.Admin;
                OidcRole nextRole = isAdminPeer ? OidcRole.Player : OidcRole.Admin;
                var roleBtn = new Button
                {
                    Text = LocalizationService.Tr(isAdminPeer ? "admin.demote_player" : "admin.promote_admin"),
                    CustomMinimumSize = new Vector2(108.0f, 26.0f),
                };
                roleBtn.AddThemeFontSizeOverride("font_size", btnFontSize);
                roleBtn.Pressed += () => EmitAdminCommand(
                    new OidcAdminCommandPacket(OidcAdminOp.SetRole, Target: targetId, RoleArg: nextRole));
                row.AddChild(roleBtn);
            }
        }
    }

    private void RebuildAdminAdminsList(OidcAdminStatePacket state)
    {
        bool isOwner = state.CallerRole == OidcRole.Owner;
        if (_adminAdminsHeader is not null) _adminAdminsHeader.Visible = isOwner;
        if (_adminAdminsAddRow is not null) _adminAdminsAddRow.Visible = isOwner;
        if (_adminAdminsList is not null) _adminAdminsList.Visible = isOwner;
        if (!isOwner || _adminAdminsList is null)
        {
            return;
        }

        ClearChildren(_adminAdminsList);
        IReadOnlyList<string> admins = state.Admins ?? Array.Empty<string>();
        if (admins.Count == 0)
        {
            AddEmptyAdminRow(_adminAdminsList, "admin.no_admins");
            return;
        }

        int rowFontSize = UiAccessibility.ScaledFontSize(13, GameSettings.UiTextScale);
        int btnFontSize = UiAccessibility.ScaledFontSize(12, GameSettings.UiTextScale);

        for (int i = 0; i < admins.Count; i++)
        {
            string entry = admins[i];
            bool isConfig = entry.StartsWith(OidcAccessStore.ConfigAdminPrefix, StringComparison.Ordinal);
            string rawValue = isConfig ? entry[OidcAccessStore.ConfigAdminPrefix.Length..] : entry;
            string formatted = rawValue.Contains('|', StringComparison.Ordinal)
                ? FormatShortCanonicalId(rawValue)
                : rawValue;
            string display = isConfig
                ? $"{formatted}  [{LocalizationService.Tr("admin.source_config")}]"
                : (!rawValue.Contains('|', StringComparison.Ordinal)
                    ? $"{formatted}  [{LocalizationService.Tr("admin.pending_signin")}]"
                    : formatted);

            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            _adminAdminsList.AddChild(row);

            var label = new Label
            {
                Text = display,
                TooltipText = rawValue,
                SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
                ClipText = true,
            };
            label.AddThemeFontSizeOverride("font_size", rowFontSize);
            row.AddChild(label);

            var removeBtn = new Button
            {
                Text = LocalizationService.Tr("admin.remove"),
                CustomMinimumSize = new Vector2(80.0f, 26.0f),
                Disabled = isConfig,
                TooltipText = isConfig ? LocalizationService.Tr("admin.config_managed_hint") : string.Empty,
            };
            removeBtn.AddThemeFontSizeOverride("font_size", btnFontSize);
            if (!isConfig)
            {
                string captured = entry;
                removeBtn.Pressed += () => EmitAdminCommand(
                    new OidcAdminCommandPacket(OidcAdminOp.SetRole, Target: captured, RoleArg: OidcRole.Player));
            }

            row.AddChild(removeBtn);
        }
    }

    private void SubmitAdminAdd()
    {
        if (_adminAdminsInput is null)
        {
            return;
        }

        string entry = _adminAdminsInput.Text.Trim();
        if (string.IsNullOrEmpty(entry))
        {
            return;
        }

        _adminAdminsInput.Text = string.Empty;
        EmitAdminCommand(new OidcAdminCommandPacket(OidcAdminOp.SetRole, Target: entry, RoleArg: OidcRole.Admin));
    }

    private void RebuildAdminAllowlist(OidcAdminStatePacket state)
    {
        if (_adminAllowlistList is null)
        {
            return;
        }

        ClearChildren(_adminAllowlistList);
        if (state.Allowlist.Count == 0)
        {
            AddEmptyAdminRow(_adminAllowlistList, "admin.no_allowlist");
            return;
        }

        int rowFontSize = UiAccessibility.ScaledFontSize(13, GameSettings.UiTextScale);
        int btnFontSize = UiAccessibility.ScaledFontSize(12, GameSettings.UiTextScale);

        for (int i = 0; i < state.Allowlist.Count; i++)
        {
            string entry = state.Allowlist[i];
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            _adminAllowlistList.AddChild(row);

            var label = new Label
            {
                Text = entry.Contains('|', StringComparison.Ordinal) ? FormatShortCanonicalId(entry) : entry,
                SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
                ClipText = true,
            };
            label.AddThemeFontSizeOverride("font_size", rowFontSize);
            row.AddChild(label);

            var removeBtn = new Button
            {
                Text = LocalizationService.Tr("admin.remove"),
                CustomMinimumSize = new Vector2(80.0f, 26.0f),
            };
            removeBtn.AddThemeFontSizeOverride("font_size", btnFontSize);
            string captured = entry;
            removeBtn.Pressed += () => EmitAdminCommand(
                new OidcAdminCommandPacket(OidcAdminOp.AllowlistRemove, Target: captured));
            row.AddChild(removeBtn);
        }
    }

    private void RebuildAdminBansList(OidcAdminStatePacket state)
    {
        if (_adminBansList is null)
        {
            return;
        }

        ClearChildren(_adminBansList);
        if (state.Bans.Count == 0)
        {
            AddEmptyAdminRow(_adminBansList, "admin.no_bans");
            return;
        }

        int rowFontSize = UiAccessibility.ScaledFontSize(13, GameSettings.UiTextScale);
        int btnFontSize = UiAccessibility.ScaledFontSize(12, GameSettings.UiTextScale);

        for (int i = 0; i < state.Bans.Count; i++)
        {
            OidcAdminBanEntry ban = state.Bans[i];
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            _adminBansList.AddChild(row);

            string targetLabel = ban.Target.Contains('|', StringComparison.Ordinal)
                ? FormatShortCanonicalId(ban.Target)
                : ban.Target;
            string display = string.IsNullOrWhiteSpace(ban.Reason)
                ? targetLabel
                : $"{targetLabel} — {ban.Reason}";

            var label = new Label
            {
                Text = display,
                SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
                ClipText = true,
            };
            label.AddThemeFontSizeOverride("font_size", rowFontSize);
            row.AddChild(label);

            var unbanBtn = new Button
            {
                Text = LocalizationService.Tr("admin.unban"),
                CustomMinimumSize = new Vector2(80.0f, 26.0f),
            };
            unbanBtn.AddThemeFontSizeOverride("font_size", btnFontSize);
            string banKey = !string.IsNullOrWhiteSpace(ban.Id) ? ban.Id : ban.Target;
            unbanBtn.Pressed += () => EmitAdminCommand(
                new OidcAdminCommandPacket(OidcAdminOp.Unban, Target: banKey));
            row.AddChild(unbanBtn);
        }
    }

    private void SubmitAllowlistAdd()
    {
        if (_adminAllowlistInput is null)
        {
            return;
        }

        string entry = _adminAllowlistInput.Text.Trim();
        if (string.IsNullOrEmpty(entry))
        {
            return;
        }

        _adminAllowlistInput.Text = string.Empty;
        EmitAdminCommand(new OidcAdminCommandPacket(OidcAdminOp.AllowlistAdd, Target: entry));
    }

    private void EmitAdminCommand(OidcAdminCommandPacket command)
    {
        AdminCommandRequested?.Invoke(command);
    }

    private void AddEmptyAdminRow(VBoxContainer parent, string localeKey)
    {
        var label = new Label { Text = LocalizationService.Tr(localeKey) };
        label.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(12, GameSettings.UiTextScale));
        label.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.TextMuted));
        parent.AddChild(label);
    }

    private static void ClearChildren(Node container)
    {
        for (int i = container.GetChildCount() - 1; i >= 0; i--)
        {
            Node child = container.GetChild(i);
            container.RemoveChild(child);
            child.QueueFree();
        }
    }

    private static bool CanModeratePeer(OidcRole callerRole, OidcRole targetRole) =>
        callerRole >= OidcRole.Admin && callerRole > targetRole;

    private static string LocalizedRoleName(OidcRole role) => role switch
    {
        OidcRole.Owner => LocalizationService.Tr("admin.role.owner"),
        OidcRole.Admin => LocalizationService.Tr("admin.role.admin"),
        _ => LocalizationService.Tr("admin.role.player"),
    };

    private static string FormatShortCanonicalId(string canonicalId)
    {
        if (string.IsNullOrWhiteSpace(canonicalId))
        {
            return "?";
        }

        int pipe = canonicalId.IndexOf('|');
        if (pipe < 0)
        {
            return TruncateMiddle(canonicalId.Trim(), 16);
        }

        string issuer = canonicalId[..pipe].Trim();
        string sub = canonicalId[(pipe + 1)..].Trim();
        string host = issuer;
        if (Uri.TryCreate(issuer, UriKind.Absolute, out Uri? uri) && !string.IsNullOrWhiteSpace(uri.Host))
        {
            host = uri.Host;
        }

        return $"{host}|{TruncateMiddle(sub, 12)}";
    }

    private static string TruncateMiddle(string value, int maxLen)
    {
        if (value.Length <= maxLen || maxLen < 6)
        {
            return value;
        }

        int head = (maxLen - 2) / 2;
        int tail = maxLen - 2 - head;
        return $"{value[..head]}..{value[^tail..]}";
    }
}
