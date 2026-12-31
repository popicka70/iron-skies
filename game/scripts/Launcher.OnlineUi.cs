using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.Game.Net;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private Control _onlineOverlay = null!;
    private Label _onlineTitleLabel = null!;
    private Label _onlineSubtitleLabel = null!;
    private Label _onlineAircraftLabel = null!;
    private OptionButton _onlineAircraftOption = null!;
    private Label _onlineLoadoutLabel = null!;
    private OptionButton _onlineLoadoutOption = null!;
    private Label _onlineDirectHeaderLabel = null!;
    private OptionButton _managedServerOption = null!;
    private Button _onlineBackButton = null!;
    private Button _onlineSettingsButton = null!;

    private readonly List<ManagedServerEntry> _managedServers = new();
    private CancellationTokenSource? _managedServersCts;
    private Task<ManagedServerFetchResult>? _managedServersFetchTask;
    private bool _managedServersLoading;
    private bool _managedServersFailed;
    private bool _syncingDirectConnect;

    private void BuildOnlineOverlay()
    {
        _onlineOverlay = BuildOverlay();
        var panel = (PanelContainer)_onlineOverlay.GetChild(1);
        panel.OffsetLeft = -400.0f;
        panel.OffsetRight = 400.0f;
        panel.OffsetTop = -304.0f;
        panel.OffsetBottom = 344.0f;

        var content = (VBoxContainer)panel.GetChild(0);
        content.AddThemeConstantOverride("separation", 5);

        _onlineTitleLabel = new Label
        {
            Text = LocalizationService.Tr("online.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_onlineTitleLabel, 22);
        content.AddChild(_onlineTitleLabel);

        _onlineSubtitleLabel = new Label
        {
            Text = LocalizationService.Tr("online.subtitle"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_onlineSubtitleLabel, 12);
        _onlineSubtitleLabel.AddThemeColorOverride("font_color", new Color(0.65f, 0.72f, 0.66f));
        content.AddChild(_onlineSubtitleLabel);

        var scroll = new ScrollContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        content.AddChild(scroll);

        var body = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        body.AddThemeConstantOverride("separation", 5);
        scroll.AddChild(body);

        BuildOnlineOidcSection(body);
        BuildOnlineAircraftRow(body);
        BuildLiveryRow(body, compact: true);
        BuildOnlineServerBrowserSection(body);
        BuildOnlineDirectConnectSection(body);

        _status = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
            CustomMinimumSize = new Vector2(0.0f, 16.0f),
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_status, 12);
        _status.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        content.AddChild(_status);

        BuildOnlineActionButtons(content);

        _mainHintLabel = new Label
        {
            Text = LocalizationService.Tr("menu.dedicated_hint"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_mainHintLabel, 11);
        _mainHintLabel.AddThemeColorOverride("font_color", new Color(0.48f, 0.56f, 0.52f));
        content.AddChild(_mainHintLabel);

        WireOnlineFocusChain();
        SyncAircraftPickers();
    }

    private void BuildOnlineAircraftRow(VBoxContainer content)
    {
        var aircraftRow = new HBoxContainer();
        aircraftRow.AddThemeConstantOverride("separation", 12);
        content.AddChild(aircraftRow);

        var acCol = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        acCol.AddThemeConstantOverride("separation", 2);
        aircraftRow.AddChild(acCol);

        _onlineAircraftLabel = new Label { Text = LocalizationService.Tr("single.aircraft") };
        RegisterFontScale(_onlineAircraftLabel, 12);
        _onlineAircraftLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        acCol.AddChild(_onlineAircraftLabel);

        _onlineAircraftOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_onlineAircraftOption, 14);
        PopulateAircraftOption(_onlineAircraftOption);
        _onlineAircraftOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers)
            {
                return;
            }

            SelectPlayerAircraft(_onlineAircraftOption.GetItemMetadata((int)index).AsString());
        };
        acCol.AddChild(_onlineAircraftOption);

        var loadoutCol = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        loadoutCol.AddThemeConstantOverride("separation", 2);
        aircraftRow.AddChild(loadoutCol);

        _onlineLoadoutLabel = new Label { Text = LocalizationService.Tr("single.loadout") };
        RegisterFontScale(_onlineLoadoutLabel, 12);
        _onlineLoadoutLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        loadoutCol.AddChild(_onlineLoadoutLabel);

        _onlineLoadoutOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_onlineLoadoutOption, 14);
        _onlineLoadoutOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers)
            {
                return;
            }

            string loadout = index == 0
                ? ""
                : _onlineLoadoutOption.GetItemMetadata((int)index).AsString();
            SelectPlayerLoadout(loadout);
        };
        loadoutCol.AddChild(_onlineLoadoutOption);
    }

    private void BuildOnlineServerBrowserSection(VBoxContainer content)
    {
        _mainLanLabel = new Label
        {
            Text = LocalizationService.Tr("menu.servers"),
        };
        RegisterFontScale(_mainLanLabel, 12);
        _mainLanLabel.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        content.AddChild(_mainLanLabel);

        var registryRow = new HBoxContainer();
        registryRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(registryRow);

        _registryUrlInput = new LineEdit
        {
            Text = GameSettings.RegistryUrl,
            PlaceholderText = LocalizationService.Tr("menu.registry_url_placeholder"),
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_registryUrlInput, 13);
        _registryUrlInput.TextSubmitted += _ =>
        {
            CommitRegistryUrlSetting();
            StartScan();
        };
        _registryUrlInput.FocusExited += CommitRegistryUrlSetting;
        registryRow.AddChild(_registryUrlInput);

        _serverSourceFilterOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(118.0f, 28.0f),
        };
        RegisterFontScale(_serverSourceFilterOption, 13);
        PopulateServerSourceFilterOptions();
        _serverSourceFilterOption.ItemSelected += index =>
        {
            _serverSourceFilter = (ServerSourceFilter)_serverSourceFilterOption.GetItemMetadata((int)index).AsInt32();
            RebuildServerList();
            UpdateScanStatusLabel();
        };
        registryRow.AddChild(_serverSourceFilterOption);

        _servers = new ItemList
        {
            CustomMinimumSize = new Vector2(0.0f, 74.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        RegisterFontScale(_servers, 13);
        _servers.ItemSelected += OnServerSelected;
        _servers.ItemActivated += index =>
        {
            OnServerSelected(index);
            OnJoinPressed();
        };
        content.AddChild(_servers);

        var scanRow = new HBoxContainer();
        scanRow.AddThemeConstantOverride("separation", 10);
        content.AddChild(scanRow);

        _mainScanButton = new Button
        {
            Text = LocalizationService.Tr("menu.refresh_servers"),
            CustomMinimumSize = new Vector2(168.0f, 28.0f),
        };
        RegisterFontScale(_mainScanButton, 14);
        _mainScanButton.Pressed += StartScan;
        scanRow.AddChild(_mainScanButton);

        _scanStatus = new Label
        {
            Text = LocalizationService.Tr("menu.scan_prompt"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_scanStatus, 13);
        _scanStatus.AddThemeColorOverride("font_color", new Color(0.6f, 0.68f, 0.62f));
        scanRow.AddChild(_scanStatus);
    }

    private void BuildOnlineDirectConnectSection(VBoxContainer content)
    {
        _onlineDirectHeaderLabel = new Label
        {
            Text = LocalizationService.Tr("online.direct_connect"),
        };
        RegisterFontScale(_onlineDirectHeaderLabel, 12);
        _onlineDirectHeaderLabel.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        content.AddChild(_onlineDirectHeaderLabel);

        _managedServerOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_managedServerOption, 13);
        _managedServerOption.ItemSelected += OnManagedServerOptionSelected;
        content.AddChild(_managedServerOption);

        var addressRow = new HBoxContainer();
        addressRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(addressRow);

        _address = new LineEdit
        {
            Text = GameSettings.LastServerAddress,
            PlaceholderText = LocalizationService.Tr("menu.address_placeholder"),
            CustomMinimumSize = new Vector2(300.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_address, 14);
        _address.TextChanged += _ => SyncManagedServerSelectionFromInputs();
        _address.TextSubmitted += _ => OnJoinPressed();
        addressRow.AddChild(_address);

        _port = new LineEdit
        {
            Text = GameSettings.LastServerPort.ToString(CultureInfo.InvariantCulture),
            PlaceholderText = LocalizationService.Tr("menu.port_placeholder"),
            CustomMinimumSize = new Vector2(132.0f, 30.0f),
        };
        RegisterFontScale(_port, 14);
        _port.TextChanged += _ => SyncManagedServerSelectionFromInputs();
        _port.TextSubmitted += _ => OnJoinPressed();
        addressRow.AddChild(_port);

        _password = new LineEdit
        {
            Secret = true,
            PlaceholderText = LocalizationService.Tr("menu.password_placeholder"),
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_password, 14);
        _password.TextSubmitted += _ => OnJoinPressed();
        content.AddChild(_password);

        RebuildManagedServerDropdown();
    }

    private void OnManagedServerOptionSelected(long index)
    {
        if (_syncingDirectConnect || _managedServerOption is null || index < 0 || index >= _managedServerOption.ItemCount)
        {
            return;
        }

        string meta = _managedServerOption.GetItemMetadata((int)index).AsString();
        if (string.IsNullOrEmpty(meta))
        {
            _address?.CallDeferred(Control.MethodName.GrabFocus);
            return;
        }

        string[] parts = meta.Split('\n');
        if (parts.Length == 2)
        {
            _syncingDirectConnect = true;
            try
            {
                _address.Text = parts[0];
                _port.Text = parts[1];
            }
            finally
            {
                _syncingDirectConnect = false;
            }

            ShowJoinStatus("");
        }
    }

    private void RebuildManagedServerDropdown()
    {
        if (_managedServerOption is null)
        {
            return;
        }

        bool prev = _syncingDirectConnect;
        _syncingDirectConnect = true;
        try
        {
            _managedServerOption.Clear();
            for (int i = 0; i < _managedServers.Count; i++)
            {
                ManagedServerEntry s = _managedServers[i];
                int idx = _managedServerOption.ItemCount;
                _managedServerOption.AddItem(s.DropdownLabel);
                _managedServerOption.SetItemMetadata(idx, $"{s.Address}\n{s.Port.ToString(CultureInfo.InvariantCulture)}");
            }

            string customKey = _managedServers.Count == 0 && _managedServersLoading
                ? "online.direct_custom_loading"
                : (_managedServers.Count == 0 && _managedServersFailed
                    ? "online.direct_custom_offline"
                    : "online.direct_custom");
            int customIdx = _managedServerOption.ItemCount;
            _managedServerOption.AddItem(LocalizationService.Tr(customKey));
            _managedServerOption.SetItemMetadata(customIdx, "");

            SyncManagedServerSelectionCore();
        }
        finally
        {
            _syncingDirectConnect = prev;
        }
    }

    private void SyncManagedServerSelectionFromInputs()
    {
        if (_syncingDirectConnect || _managedServerOption is null || _managedServerOption.ItemCount == 0)
        {
            return;
        }

        _syncingDirectConnect = true;
        try
        {
            SyncManagedServerSelectionCore();
        }
        finally
        {
            _syncingDirectConnect = false;
        }
    }

    private void SyncManagedServerSelectionCore()
    {
        if (_managedServerOption is null || _managedServerOption.ItemCount == 0)
        {
            return;
        }

        int fallbackPort = ParsePort();
        string rawAddress = _address?.Text ?? string.Empty;
        if (ManagedServerListModel.TrySplitHostAndPort(rawAddress, fallbackPort, out string typedHost, out int typedPort))
        {
            for (int i = 0; i < _managedServers.Count; i++)
            {
                if (ManagedServerListModel.EndpointsMatch(typedHost, typedPort, _managedServers[i].Address, _managedServers[i].Port))
                {
                    _managedServerOption.Selected = i;
                    return;
                }
            }
        }

        _managedServerOption.Selected = _managedServerOption.ItemCount - 1;
    }

    private void BuildOnlineActionButtons(VBoxContainer content)
    {
        var actions = new HBoxContainer();
        actions.AddThemeConstantOverride("separation", 8);
        content.AddChild(actions);

        _onlineBackButton = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(124.0f, 34.0f),
        };
        RegisterFontScale(_onlineBackButton, 15);
        _onlineBackButton.Pressed += Back;
        actions.AddChild(_onlineBackButton);

        _onlineSettingsButton = new Button
        {
            Text = LocalizationService.Tr("menu.settings"),
            CustomMinimumSize = new Vector2(140.0f, 34.0f),
        };
        RegisterFontScale(_onlineSettingsButton, 15);
        _onlineSettingsButton.Pressed += ShowSettings;
        actions.AddChild(_onlineSettingsButton);

        _mainJoinButton = new Button
        {
            Text = LocalizationService.Tr("menu.join_server"),
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_mainJoinButton, 16);
        _mainJoinButton.Pressed += OnJoinPressed;
        actions.AddChild(_mainJoinButton);
    }

    private void WireOnlineFocusChain()
    {
        UiAccessibility.WireHorizontalChain(
            new Control[] { _oidcPrimaryButton, _oidcManualToggleButton, _oidcProviderToggleButton });
        UiAccessibility.WireHorizontalChain(new Control[] { _onlineAircraftOption, _onlineLoadoutOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _registryUrlInput, _serverSourceFilterOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _address, _port });
        UiAccessibility.WireHorizontalChain(
            new Control[] { _onlineBackButton, _onlineSettingsButton, _mainJoinButton }, wrap: true);

        UiAccessibility.WireVerticalChain(new Control[]
        {
            _oidcPrimaryButton,
            _oidcCallsignInput,
            _onlineAircraftOption,
            _registryUrlInput,
            _servers,
            _mainScanButton,
            _managedServerOption,
            _address,
            _password,
            _mainJoinButton,
        }, wrap: true);

        _oidcManualToggleButton.FocusMode = FocusModeEnum.All;
        _oidcManualToggleButton.FocusNeighborTop = _mainJoinButton.GetPath();
        _oidcManualToggleButton.FocusNeighborBottom = _oidcCallsignInput.GetPath();

        _oidcProviderToggleButton.FocusMode = FocusModeEnum.All;
        _oidcProviderToggleButton.FocusNeighborTop = _mainJoinButton.GetPath();
        _oidcProviderToggleButton.FocusNeighborBottom = _oidcCallsignInput.GetPath();

        _onlineLoadoutOption.FocusMode = FocusModeEnum.All;
        _onlineLoadoutOption.FocusNeighborTop = _oidcCallsignInput.GetPath();
        _onlineLoadoutOption.FocusNeighborBottom = _serverSourceFilterOption.GetPath();

        _serverSourceFilterOption.FocusMode = FocusModeEnum.All;
        _serverSourceFilterOption.FocusNeighborTop = _onlineLoadoutOption.GetPath();
        _serverSourceFilterOption.FocusNeighborBottom = _servers.GetPath();

        _port.FocusMode = FocusModeEnum.All;
        _port.FocusNeighborTop = _managedServerOption.GetPath();
        _port.FocusNeighborBottom = _password.GetPath();

        _onlineBackButton.FocusNeighborTop = _password.GetPath();
        _onlineBackButton.FocusNeighborBottom = _oidcPrimaryButton.GetPath();
        _onlineSettingsButton.FocusNeighborTop = _password.GetPath();
        _onlineSettingsButton.FocusNeighborBottom = _oidcProviderToggleButton.GetPath();
    }

    private void ApplyOnlineLocalizedTexts()
    {
        if (_onlineTitleLabel is not null) _onlineTitleLabel.Text = LocalizationService.Tr("online.title");
        if (_onlineSubtitleLabel is not null) _onlineSubtitleLabel.Text = LocalizationService.Tr("online.subtitle");
        ApplyOidcLocalizedTexts();
        if (_onlineAircraftLabel is not null) _onlineAircraftLabel.Text = LocalizationService.Tr("single.aircraft");
        if (_onlineLoadoutLabel is not null) _onlineLoadoutLabel.Text = LocalizationService.Tr("single.loadout");
        if (_mainLanLabel is not null) _mainLanLabel.Text = LocalizationService.Tr("menu.servers");
        if (_mainScanButton is not null) _mainScanButton.Text = LocalizationService.Tr("menu.refresh_servers");
        if (_registryUrlInput is not null) _registryUrlInput.PlaceholderText = LocalizationService.Tr("menu.registry_url_placeholder");
        PopulateServerSourceFilterOptions();
        if (_onlineDirectHeaderLabel is not null) _onlineDirectHeaderLabel.Text = LocalizationService.Tr("online.direct_connect");
        RebuildManagedServerDropdown();
        if (_address is not null) _address.PlaceholderText = LocalizationService.Tr("menu.address_placeholder");
        if (_port is not null) _port.PlaceholderText = LocalizationService.Tr("menu.port_placeholder");
        if (_password is not null) _password.PlaceholderText = LocalizationService.Tr("menu.password_placeholder");
        if (_onlineBackButton is not null) _onlineBackButton.Text = LocalizationService.Tr("menu.back");
        if (_onlineSettingsButton is not null) _onlineSettingsButton.Text = LocalizationService.Tr("menu.settings");
        if (_mainJoinButton is not null) _mainJoinButton.Text = LocalizationService.Tr("menu.join_server");
        if (_mainHintLabel is not null) _mainHintLabel.Text = LocalizationService.Tr("menu.dedicated_hint");
    }

    private void ShowOnline(bool startScan = true)
    {
        SyncAircraftPickers();
        if (_registryUrlInput is not null)
        {
            _registryUrlInput.Text = GameSettings.RegistryUrl;
        }
        if (_address is not null && string.IsNullOrWhiteSpace(_address.Text))
        {
            _address.Text = GameSettings.LastServerAddress;
        }
        if (_port is not null && string.IsNullOrWhiteSpace(_port.Text))
        {
            _port.Text = GameSettings.LastServerPort.ToString(CultureInfo.InvariantCulture);
        }

        ShowJoinStatus("");
        SyncManagedServerSelectionFromInputs();
        RefreshOidcAccountUi();
        NavigateTo(LauncherScreen.Online);
        if (startScan)
        {
            StartScan();
        }
        else
        {
            StartManagedServerFetch();
        }
    }

    private void HideOnline()
    {
        CancelJoinProbe();
        CancelOidcUiFlow(showCancelledMessage: false);
        CloseBrowserSocket();
        CancelRegistryFetch();
        CancelManagedServerFetch();
        if (_onlineOverlay is not null)
        {
            _onlineOverlay.Visible = false;
        }
    }
}
