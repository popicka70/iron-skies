using System;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private sealed partial class OidcUiPoller : Node
    {
        private readonly Action _tick;
        public OidcUiPoller(Action tick) => _tick = tick;
        public override void _Process(double delta) => _tick();
    }

    private PanelContainer? _oidcCard;
    private Label _oidcBadgeLabel = null!;
    private Button _oidcPrimaryButton = null!;
    private Button _oidcManualToggleButton = null!;
    private Button _oidcProviderToggleButton = null!;
    private Label _oidcCallsignLabel = null!;
    private LineEdit _oidcCallsignInput = null!;
    private HBoxContainer _oidcStatusRow = null!;
    private Label _oidcAuthStatusLabel = null!;
    private Button _oidcCancelButton = null!;

    private VBoxContainer _oidcManualBox = null!;
    private Button _oidcDeviceCodeButton = null!;
    private Button _oidcManualPrepareButton = null!;
    private Button _oidcOpenBrowserButton = null!;
    private LineEdit _oidcCopyableInfoInput = null!;
    private HBoxContainer _oidcManualPasteRow = null!;
    private LineEdit _oidcManualCodeInput = null!;
    private Button _oidcManualCompleteButton = null!;

    private VBoxContainer _oidcProviderBox = null!;
    private Label _oidcProviderLabel = null!;
    private OptionButton _oidcProviderOption = null!;
    private LineEdit _oidcIssuerInput = null!;
    private LineEdit _oidcClientIdInput = null!;
    private Button _oidcProviderSaveButton = null!;

    private OidcUiPoller? _oidcPoller;
    private CancellationTokenSource? _oidcUiCts;
    private Task<OidcStoredTokens>? _oidcLoginTask;
    private Task<OidcDeviceCodeResponse>? _oidcDeviceStartTask;
    private Task<OidcManualLoginSession>? _oidcManualPrepareTask;
    private OidcClientProviderConfig? _oidcPendingDeviceConfig;
    private OidcManualLoginSession? _oidcManualSession;
    private string? _oidcManualOpenUrl;
    private bool _oidcSyncingControls;

    private bool IsOidcUiBusy =>
        _oidcLoginTask is not null
        || _oidcDeviceStartTask is not null
        || _oidcManualPrepareTask is not null;

    private void BuildOnlineOidcSection(VBoxContainer parent)
    {
        OidcSessionService.EnsureInitializedOnMainThread();
        if (_oidcPoller is null)
        {
            _oidcPoller = new OidcUiPoller(PollOidcUiTasks);
            AddChild(_oidcPoller);
        }

        _oidcCard = new PanelContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        parent.AddChild(_oidcCard);

        var cardBody = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        cardBody.AddThemeConstantOverride("separation", 5);
        _oidcCard.AddChild(cardBody);

        // Row 1: Account status badge + Sign-in / Sign-out + Manual / Code + Provider Settings
        var accountRow = new HBoxContainer();
        accountRow.AddThemeConstantOverride("separation", 6);
        cardBody.AddChild(accountRow);

        _oidcBadgeLabel = new Label
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
            ClipText = true,
        };
        RegisterFontScale(_oidcBadgeLabel, 13);
        accountRow.AddChild(_oidcBadgeLabel);

        _oidcPrimaryButton = new Button
        {
            CustomMinimumSize = new Vector2(148.0f, 28.0f),
        };
        RegisterFontScale(_oidcPrimaryButton, 13);
        _oidcPrimaryButton.Pressed += OnOidcPrimaryButtonPressed;
        accountRow.AddChild(_oidcPrimaryButton);

        _oidcManualToggleButton = new Button
        {
            ToggleMode = true,
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
        };
        RegisterFontScale(_oidcManualToggleButton, 12);
        _oidcManualToggleButton.Toggled += pressed =>
        {
            _oidcManualBox.Visible = pressed;
            if (pressed && _oidcProviderToggleButton.ButtonPressed)
            {
                _oidcProviderToggleButton.ButtonPressed = false;
            }
        };
        accountRow.AddChild(_oidcManualToggleButton);

        _oidcProviderToggleButton = new Button
        {
            ToggleMode = true,
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
        };
        RegisterFontScale(_oidcProviderToggleButton, 12);
        _oidcProviderToggleButton.Toggled += pressed =>
        {
            _oidcProviderBox.Visible = pressed;
            if (pressed)
            {
                if (_oidcManualToggleButton.ButtonPressed)
                {
                    _oidcManualToggleButton.ButtonPressed = false;
                }

                SyncOidcProviderInputs();
            }
        };
        accountRow.AddChild(_oidcProviderToggleButton);

        // Row 2: Callsign input
        var callsignRow = new HBoxContainer();
        callsignRow.AddThemeConstantOverride("separation", 8);
        cardBody.AddChild(callsignRow);

        _oidcCallsignLabel = new Label
        {
            Text = LocalizationService.Tr("oidc.callsign"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_oidcCallsignLabel, 12);
        _oidcCallsignLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        callsignRow.AddChild(_oidcCallsignLabel);

        _oidcCallsignInput = new LineEdit
        {
            Text = GameSettings.PlayerCallsign,
            MaxLength = 32,
            PlaceholderText = LocalizationService.Tr("oidc.callsign_placeholder"),
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcCallsignInput, 13);
        _oidcCallsignInput.TextChanged += text =>
        {
            if (_oidcSyncingControls)
            {
                return;
            }

            GameSettings.PlayerCallsign = GameSettings.SanitizeOptionalCallsign(text);
        };
        _oidcCallsignInput.TextSubmitted += _ => CommitOidcCallsignSetting();
        _oidcCallsignInput.FocusExited += CommitOidcCallsignSetting;
        callsignRow.AddChild(_oidcCallsignInput);

        // Row 3: Non-blocking async status + Cancel
        _oidcStatusRow = new HBoxContainer { Visible = false };
        _oidcStatusRow.AddThemeConstantOverride("separation", 8);
        cardBody.AddChild(_oidcStatusRow);

        _oidcAuthStatusLabel = new Label
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_oidcAuthStatusLabel, 12);
        _oidcAuthStatusLabel.AddThemeColorOverride("font_color", new Color(0.86f, 0.78f, 0.56f));
        _oidcStatusRow.AddChild(_oidcAuthStatusLabel);

        _oidcCancelButton = new Button
        {
            Text = LocalizationService.Tr("oidc.cancel"),
            CustomMinimumSize = new Vector2(76.0f, 26.0f),
            Visible = false,
        };
        RegisterFontScale(_oidcCancelButton, 12);
        _oidcCancelButton.Pressed += () => CancelOidcUiFlow(showCancelledMessage: true);
        _oidcStatusRow.AddChild(_oidcCancelButton);

        BuildOnlineOidcManualBox(cardBody);
        BuildOnlineOidcProviderBox(cardBody);
        ApplyOidcLocalizedTexts();
    }

    private void BuildOnlineOidcManualBox(VBoxContainer parent)
    {
        _oidcManualBox = new VBoxContainer
        {
            Visible = false,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        _oidcManualBox.AddThemeConstantOverride("separation", 4);
        parent.AddChild(_oidcManualBox);

        var btnRow = new HBoxContainer();
        btnRow.AddThemeConstantOverride("separation", 6);
        _oidcManualBox.AddChild(btnRow);

        _oidcDeviceCodeButton = new Button
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcDeviceCodeButton, 12);
        _oidcDeviceCodeButton.Pressed += StartDeviceCodeLogin;
        btnRow.AddChild(_oidcDeviceCodeButton);

        _oidcManualPrepareButton = new Button
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcManualPrepareButton, 12);
        _oidcManualPrepareButton.Pressed += StartManualCodePrepare;
        btnRow.AddChild(_oidcManualPrepareButton);

        _oidcOpenBrowserButton = new Button
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            Visible = false,
        };
        RegisterFontScale(_oidcOpenBrowserButton, 12);
        _oidcOpenBrowserButton.Pressed += OnOpenPendingVerificationUrlPressed;
        btnRow.AddChild(_oidcOpenBrowserButton);

        _oidcCopyableInfoInput = new LineEdit
        {
            Editable = false,
            Visible = false,
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcCopyableInfoInput, 12);
        _oidcManualBox.AddChild(_oidcCopyableInfoInput);

        _oidcManualPasteRow = new HBoxContainer { Visible = false };
        _oidcManualPasteRow.AddThemeConstantOverride("separation", 6);
        _oidcManualBox.AddChild(_oidcManualPasteRow);

        _oidcManualCodeInput = new LineEdit
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcManualCodeInput, 12);
        _oidcManualCodeInput.TextSubmitted += _ => CompleteManualCodeLogin();
        _oidcManualPasteRow.AddChild(_oidcManualCodeInput);

        _oidcManualCompleteButton = new Button
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
        };
        RegisterFontScale(_oidcManualCompleteButton, 12);
        _oidcManualCompleteButton.Pressed += CompleteManualCodeLogin;
        _oidcManualPasteRow.AddChild(_oidcManualCompleteButton);
    }

    private void BuildOnlineOidcProviderBox(VBoxContainer parent)
    {
        _oidcProviderBox = new VBoxContainer
        {
            Visible = false,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        _oidcProviderBox.AddThemeConstantOverride("separation", 4);
        parent.AddChild(_oidcProviderBox);

        var row1 = new HBoxContainer();
        row1.AddThemeConstantOverride("separation", 6);
        _oidcProviderBox.AddChild(row1);

        _oidcProviderLabel = new Label
        {
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_oidcProviderLabel, 12);
        _oidcProviderLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        row1.AddChild(_oidcProviderLabel);

        _oidcProviderOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcProviderOption, 12);
        PopulateOidcProviderOptions();
        _oidcProviderOption.ItemSelected += _ => UpdateOidcProviderFieldStates();
        row1.AddChild(_oidcProviderOption);

        _oidcProviderSaveButton = new Button
        {
            CustomMinimumSize = new Vector2(80.0f, 26.0f),
        };
        RegisterFontScale(_oidcProviderSaveButton, 12);
        _oidcProviderSaveButton.Pressed += SaveOidcProviderSettings;
        row1.AddChild(_oidcProviderSaveButton);

        var row2 = new HBoxContainer();
        row2.AddThemeConstantOverride("separation", 6);
        _oidcProviderBox.AddChild(row2);

        _oidcIssuerInput = new LineEdit
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcIssuerInput, 12);
        row2.AddChild(_oidcIssuerInput);

        _oidcClientIdInput = new LineEdit
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_oidcClientIdInput, 12);
        row2.AddChild(_oidcClientIdInput);

        SyncOidcProviderInputs();
    }

    private void PopulateOidcProviderOptions()
    {
        if (_oidcProviderOption is null)
        {
            return;
        }

        bool wasSyncing = _oidcSyncingControls;
        _oidcSyncingControls = true;
        _oidcProviderOption.Clear();
        _oidcProviderOption.AddItem(LocalizationService.Tr("oidc.provider_google"));
        _oidcProviderOption.SetItemMetadata(0, "google");
        _oidcProviderOption.AddItem(LocalizationService.Tr("oidc.provider_custom"));
        _oidcProviderOption.SetItemMetadata(1, "custom");
        _oidcProviderOption.Selected = string.Equals(
            GameSettings.NormalizeOidcProvider(GameSettings.OidcProvider), "custom", StringComparison.Ordinal)
            ? 1
            : 0;
        _oidcSyncingControls = wasSyncing;
    }

    private void SyncOidcProviderInputs()
    {
        if (_oidcProviderOption is null)
        {
            return;
        }

        _oidcSyncingControls = true;
        try
        {
            bool isCustom = string.Equals(
                GameSettings.NormalizeOidcProvider(GameSettings.OidcProvider), "custom", StringComparison.Ordinal);
            _oidcProviderOption.Selected = isCustom ? 1 : 0;
            _oidcIssuerInput.Text = isCustom ? GameSettings.OidcIssuer : OidcProviderConfig.GoogleIssuer;
            _oidcClientIdInput.Text = GameSettings.OidcClientId;
            UpdateOidcProviderFieldStates();
        }
        finally
        {
            _oidcSyncingControls = false;
        }
    }

    private void UpdateOidcProviderFieldStates()
    {
        if (_oidcProviderOption is null || _oidcIssuerInput is null)
        {
            return;
        }

        bool isCustom = _oidcProviderOption.Selected == 1;
        _oidcIssuerInput.Editable = isCustom;
        if (!isCustom)
        {
            _oidcIssuerInput.Text = OidcProviderConfig.GoogleIssuer;
            if (_oidcClientIdInput is not null)
            {
                _oidcClientIdInput.PlaceholderText = OidcSessionService.OfficialGoogleClientId;
            }
        }
        else
        {
            if (string.Equals(_oidcIssuerInput.Text, OidcProviderConfig.GoogleIssuer, StringComparison.Ordinal))
            {
                _oidcIssuerInput.Text = GameSettings.OidcIssuer;
            }

            if (_oidcClientIdInput is not null)
            {
                _oidcClientIdInput.PlaceholderText = LocalizationService.Tr("oidc.client_id_placeholder");
            }
        }
    }

    private void SaveOidcProviderSettings()
    {
        bool isCustom = _oidcProviderOption.Selected == 1;
        string issuer = isCustom ? _oidcIssuerInput.Text.Trim().TrimEnd('/') : string.Empty;
        string clientId = _oidcClientIdInput.Text.Trim();
        if (isCustom && !OidcSessionService.IsAllowedHttpUri(issuer))
        {
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.invalid_issuer"), isBusy: false);
            return;
        }

        GameSettings.OidcProvider = isCustom ? "custom" : "google";
        GameSettings.OidcIssuer = issuer;
        GameSettings.OidcClientId = clientId;
        if (ReadOption("--launcher-shot") is null)
        {
            GameSettings.Save();
        }

        _oidcProviderToggleButton.ButtonPressed = false;
        SetOidcAuthStatus(LocalizationService.Tr("oidc.status.provider_saved"), isBusy: false);
        RefreshOidcAccountUi();
    }

    private void CommitOidcCallsignSetting()
    {
        if (_oidcSyncingControls || _oidcCallsignInput is null)
        {
            return;
        }

        string sanitized = GameSettings.SanitizeOptionalCallsign(_oidcCallsignInput.Text);
        _oidcSyncingControls = true;
        _oidcCallsignInput.Text = sanitized;
        _oidcSyncingControls = false;
        if (!string.Equals(sanitized, GameSettings.PlayerCallsign, StringComparison.Ordinal))
        {
            GameSettings.PlayerCallsign = sanitized;
        }

        if (ReadOption("--launcher-shot") is null)
        {
            GameSettings.Save();
        }
    }

    private void RefreshOidcAccountUi()
    {
        if (_oidcBadgeLabel is null)
        {
            return;
        }

        bool signedIn = OidcSessionService.IsSignedIn;
        bool busy = IsOidcUiBusy;

        if (signedIn)
        {
            string display = OidcSessionService.GetSignedInDisplayName();
            _oidcBadgeLabel.Text = LocalizationService.Tr("oidc.signed_in_as", display);
            _oidcBadgeLabel.AddThemeColorOverride("font_color", new Color(0.62f, 0.90f, 0.68f));
            _oidcPrimaryButton.Text = LocalizationService.Tr("oidc.sign_out");
        }
        else
        {
            _oidcBadgeLabel.Text = LocalizationService.Tr("oidc.not_signed_in");
            _oidcBadgeLabel.AddThemeColorOverride("font_color", new Color(0.75f, 0.78f, 0.74f));
            bool isCustom = string.Equals(
                GameSettings.NormalizeOidcProvider(GameSettings.OidcProvider), "custom", StringComparison.Ordinal);
            _oidcPrimaryButton.Text = isCustom
                ? LocalizationService.Tr("oidc.sign_in_provider", OidcSessionService.ActiveProviderDisplayName())
                : LocalizationService.Tr("oidc.sign_in_google");
        }

        _oidcPrimaryButton.Disabled = busy;
        _oidcManualToggleButton.Visible = !signedIn;
        _oidcManualToggleButton.Disabled = busy;
        if (signedIn && _oidcManualToggleButton.ButtonPressed)
        {
            _oidcManualToggleButton.ButtonPressed = false;
        }

        _oidcProviderToggleButton.Disabled = busy;
        _oidcDeviceCodeButton.Disabled = busy;
        _oidcManualPrepareButton.Disabled = busy;
        _oidcManualCompleteButton.Disabled = busy;

        _oidcSyncingControls = true;
        _oidcCallsignInput.Text = GameSettings.PlayerCallsign;
        _oidcSyncingControls = false;
    }

    private void ApplyOidcLocalizedTexts()
    {
        if (_oidcCard is null)
        {
            return;
        }

        _oidcManualToggleButton.Text = LocalizationService.Tr("oidc.manual_code");
        _oidcProviderToggleButton.Text = LocalizationService.Tr("oidc.provider_settings");
        _oidcCallsignLabel.Text = LocalizationService.Tr("oidc.callsign");
        _oidcCallsignInput.PlaceholderText = LocalizationService.Tr("oidc.callsign_placeholder");
        _oidcCancelButton.Text = LocalizationService.Tr("oidc.cancel");
        _oidcDeviceCodeButton.Text = LocalizationService.Tr("oidc.device_code_btn");
        _oidcManualPrepareButton.Text = LocalizationService.Tr("oidc.manual_prepare_btn");
        _oidcOpenBrowserButton.Text = LocalizationService.Tr("oidc.open_verification");
        _oidcManualCodeInput.PlaceholderText = LocalizationService.Tr("oidc.manual_code_placeholder");
        _oidcManualCompleteButton.Text = LocalizationService.Tr("oidc.complete_sign_in");
        _oidcProviderLabel.Text = LocalizationService.Tr("oidc.provider_label");
        PopulateOidcProviderOptions();
        _oidcIssuerInput.PlaceholderText = LocalizationService.Tr("oidc.issuer_placeholder");
        _oidcClientIdInput.PlaceholderText = LocalizationService.Tr("oidc.client_id_placeholder");
        _oidcProviderSaveButton.Text = LocalizationService.Tr("oidc.save_provider");
        RefreshOidcAccountUi();
    }

    private void ApplyOidcUiTheme(AccessibilityPalette palette)
    {
        if (_oidcCard is null)
        {
            return;
        }

        _oidcCard.AddThemeStyleboxOverride(
            "panel",
            UiAccessibility.CreateHudBackdropStyle(palette, GameSettings.HudHighContrast, 10.0f, 7.0f));
    }

    private void OnOidcPrimaryButtonPressed()
    {
        if (OidcSessionService.IsSignedIn)
        {
            CancelOidcUiFlow(showCancelledMessage: false);
            OidcSessionService.SignOut(saveSettings: ReadOption("--launcher-shot") is null);
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.signed_out"), isBusy: false);
            RefreshOidcAccountUi();
            return;
        }

        StartInteractiveOidcLogin();
    }

    private void StartInteractiveOidcLogin()
    {
        CancelOidcUiFlow(showCancelledMessage: false);
        OidcClientProviderConfig cfg = OidcSessionService.ResolveActiveProviderConfig();
        if (!TryValidateProviderForUi(cfg))
        {
            return;
        }

        _oidcUiCts = new CancellationTokenSource();
        try
        {
            _oidcLoginTask = OidcSessionService.LoginInteractiveAsync(cfg, _oidcUiCts.Token);
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.waiting_browser"), isBusy: true);
            RefreshOidcAccountUi();
        }
        catch (OidcAuthException ex)
        {
            HandleOidcUiFailure(ex);
        }
    }

    private void StartDeviceCodeLogin()
    {
        CancelOidcUiFlow(showCancelledMessage: false);
        OidcClientProviderConfig cfg = OidcSessionService.ResolveActiveProviderConfig();
        if (!TryValidateProviderForUi(cfg))
        {
            return;
        }

        _oidcPendingDeviceConfig = cfg;
        _oidcUiCts = new CancellationTokenSource();
        try
        {
            _oidcDeviceStartTask = OidcSessionService.StartDeviceAuthorizationAsync(cfg, _oidcUiCts.Token);
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.starting_device"), isBusy: true);
            RefreshOidcAccountUi();
        }
        catch (OidcAuthException ex)
        {
            HandleOidcUiFailure(ex);
        }
    }

    private void StartManualCodePrepare()
    {
        CancelOidcUiFlow(showCancelledMessage: false);
        OidcClientProviderConfig cfg = OidcSessionService.ResolveActiveProviderConfig();
        if (!TryValidateProviderForUi(cfg))
        {
            return;
        }

        _oidcUiCts = new CancellationTokenSource();
        try
        {
            _oidcManualPrepareTask = OidcSessionService.PrepareManualLoginAsync(cfg, _oidcUiCts.Token);
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.preparing_manual"), isBusy: true);
            RefreshOidcAccountUi();
        }
        catch (OidcAuthException ex)
        {
            HandleOidcUiFailure(ex);
        }
    }

    private void CompleteManualCodeLogin()
    {
        if (_oidcManualSession is null || IsOidcUiBusy)
        {
            return;
        }

        string codeOrUrl = _oidcManualCodeInput.Text.Trim();
        if (string.IsNullOrEmpty(codeOrUrl))
        {
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.code_required"), isBusy: false);
            return;
        }

        _oidcUiCts?.Dispose();
        _oidcUiCts = new CancellationTokenSource();
        _oidcLoginTask = OidcSessionService.CompleteManualLoginAsync(_oidcManualSession, codeOrUrl, _oidcUiCts.Token);
        SetOidcAuthStatus(LocalizationService.Tr("oidc.status.exchanging_code"), isBusy: true);
        RefreshOidcAccountUi();
    }

    private void OnOpenPendingVerificationUrlPressed()
    {
        if (string.IsNullOrWhiteSpace(_oidcManualOpenUrl))
        {
            return;
        }

        try
        {
            OidcSessionService.OpenBrowserOnMainThread(_oidcManualOpenUrl);
        }
        catch (OidcAuthException ex)
        {
            HandleOidcUiFailure(ex);
        }
    }

    private void PollOidcUiTasks()
    {
        if (_oidcDeviceStartTask is { IsCompleted: true } deviceStart)
        {
            _oidcDeviceStartTask = null;
            HandleDeviceStartCompleted(deviceStart);
        }

        if (_oidcManualPrepareTask is { IsCompleted: true } manualPrep)
        {
            _oidcManualPrepareTask = null;
            HandleManualPrepareCompleted(manualPrep);
        }

        if (_oidcLoginTask is { IsCompleted: true } loginTask)
        {
            _oidcLoginTask = null;
            HandleOidcLoginCompleted(loginTask);
        }
    }

    private void HandleDeviceStartCompleted(Task<OidcDeviceCodeResponse> task)
    {
        if (task.IsCanceled)
        {
            RefreshOidcAccountUi();
            return;
        }

        if (task.IsFaulted)
        {
            HandleOidcUiException(task.Exception);
            return;
        }

        OidcDeviceCodeResponse response = task.GetAwaiter().GetResult();
        _oidcManualOpenUrl = response.VerificationUriComplete ?? response.VerificationUri;
        _oidcOpenBrowserButton.Visible = true;
        _oidcCopyableInfoInput.Text = $"{response.VerificationUri}  |  {response.UserCode}";
        _oidcCopyableInfoInput.Visible = true;
        _oidcManualPasteRow.Visible = false;
        SetOidcAuthStatus(
            LocalizationService.Tr("oidc.status.device_code_prompt", response.VerificationUri, response.UserCode),
            isBusy: true);

        if (_oidcPendingDeviceConfig is not null && _oidcUiCts is not null && !_oidcUiCts.IsCancellationRequested)
        {
            _oidcLoginTask = OidcSessionService.PollDeviceTokenAsync(
                _oidcPendingDeviceConfig, response, _oidcUiCts.Token);
        }

        RefreshOidcAccountUi();
    }

    private void HandleManualPrepareCompleted(Task<OidcManualLoginSession> task)
    {
        if (task.IsCanceled)
        {
            RefreshOidcAccountUi();
            return;
        }

        if (task.IsFaulted)
        {
            HandleOidcUiException(task.Exception);
            return;
        }

        OidcManualLoginSession session = task.GetAwaiter().GetResult();
        _oidcManualSession = session;
        _oidcManualOpenUrl = session.AuthorizationUrl;
        _oidcOpenBrowserButton.Visible = true;
        _oidcCopyableInfoInput.Text = session.AuthorizationUrl;
        _oidcCopyableInfoInput.Visible = true;
        _oidcManualCodeInput.Text = string.Empty;
        _oidcManualPasteRow.Visible = true;
        SetOidcAuthStatus(LocalizationService.Tr("oidc.status.manual_paste_prompt"), isBusy: false);
        RefreshOidcAccountUi();
    }

    private void HandleOidcLoginCompleted(Task<OidcStoredTokens> task)
    {
        if (task.IsCanceled)
        {
            RefreshOidcAccountUi();
            return;
        }

        if (task.IsFaulted)
        {
            HandleOidcUiException(task.Exception);
            return;
        }

        OidcStoredTokens tokens = task.GetAwaiter().GetResult();
        OidcSessionService.SyncDisplayNameToSettings(tokens, saveSettings: ReadOption("--launcher-shot") is null);
        _oidcManualSession = null;
        _oidcPendingDeviceConfig = null;
        _oidcManualOpenUrl = null;
        _oidcOpenBrowserButton.Visible = false;
        _oidcCopyableInfoInput.Visible = false;
        _oidcManualPasteRow.Visible = false;
        _oidcManualCodeInput.Text = string.Empty;
        SetOidcAuthStatus(string.Empty, isBusy: false);
        RefreshOidcAccountUi();
    }

    private bool TryValidateProviderForUi(OidcClientProviderConfig cfg)
    {
        if (string.IsNullOrWhiteSpace(cfg.Issuer) || !OidcSessionService.IsAllowedHttpUri(cfg.Issuer))
        {
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.invalid_issuer"), isBusy: false);
            _oidcProviderToggleButton.ButtonPressed = true;
            return false;
        }

        if (string.IsNullOrWhiteSpace(cfg.ClientId))
        {
            SetOidcAuthStatus(LocalizationService.Tr("oidc.status.missing_client_id"), isBusy: false);
            _oidcProviderToggleButton.ButtonPressed = true;
            return false;
        }

        return true;
    }

    private void HandleOidcUiException(AggregateException? agg)
    {
        Exception? inner = agg?.Flatten().InnerExceptions.Count > 0
            ? agg.Flatten().InnerExceptions[0]
            : agg;
        if (inner is OperationCanceledException)
        {
            RefreshOidcAccountUi();
            return;
        }

        if (inner is OidcAuthException authEx)
        {
            HandleOidcUiFailure(authEx);
            return;
        }

        GD.PushWarning($"[oidc-client] sign_in_exception type={inner?.GetType().Name ?? "Unknown"}");
        SetOidcAuthStatus(
            LocalizationService.Tr("oidc.status.failed", inner?.GetType().Name ?? "error"),
            isBusy: false);
        RefreshOidcAccountUi();
    }

    private void HandleOidcUiFailure(OidcAuthException ex)
    {
        string detail = string.IsNullOrWhiteSpace(ex.ErrorDescription)
            ? ex.ErrorCode
            : $"{ex.ErrorCode}: {ex.ErrorDescription}";
        GD.PushWarning($"[oidc-client] sign_in_failed {detail}");
        string message = ex.ErrorCode switch
        {
            "missing_client_id" => LocalizationService.Tr("oidc.status.missing_client_id"),
            "invalid_issuer" or "invalid_discovery_url" or "invalid_endpoint" =>
                LocalizationService.Tr("oidc.status.invalid_issuer"),
            "login_timeout" or "expired_token" => LocalizationService.Tr("oidc.status.timeout"),
            "access_denied" => LocalizationService.Tr("oidc.status.cancelled"),
            _ => LocalizationService.Tr("oidc.status.failed", detail),
        };
        SetOidcAuthStatus(message, isBusy: false);
        RefreshOidcAccountUi();
    }

    private void SetOidcAuthStatus(string text, bool isBusy)
    {
        if (_oidcStatusRow is null)
        {
            return;
        }

        _oidcAuthStatusLabel.Text = text;
        _oidcCancelButton.Visible = isBusy;
        _oidcStatusRow.Visible = isBusy || !string.IsNullOrEmpty(text);
    }

    private void CancelOidcUiFlow(bool showCancelledMessage = false)
    {
        _oidcLoginTask = null;
        _oidcDeviceStartTask = null;
        _oidcManualPrepareTask = null;
        _oidcPendingDeviceConfig = null;
        _oidcManualSession = null;
        _oidcManualOpenUrl = null;
        if (_oidcUiCts is not null)
        {
            try { _oidcUiCts.Cancel(); } catch { }
            _oidcUiCts.Dispose();
            _oidcUiCts = null;
        }

        if (_oidcOpenBrowserButton is not null)
        {
            _oidcOpenBrowserButton.Visible = false;
        }

        if (_oidcCopyableInfoInput is not null)
        {
            _oidcCopyableInfoInput.Visible = false;
        }

        if (_oidcManualPasteRow is not null)
        {
            _oidcManualPasteRow.Visible = false;
        }

        if (_oidcStatusRow is not null)
        {
            SetOidcAuthStatus(
                showCancelledMessage ? LocalizationService.Tr("oidc.status.cancelled") : string.Empty,
                isBusy: false);
            RefreshOidcAccountUi();
        }
    }
}
