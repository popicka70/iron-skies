using System.Drawing;
using System.Runtime.Versioning;
using System.Windows.Forms;
using IronSkies.Installer.Core;

namespace IronSkies.Installer.Windows;

[SupportedOSPlatform("windows")]
internal sealed class InstallerWizardForm : Form
{
    private enum WizardPage
    {
        Welcome,
        Options,
        UninstallConfirm,
        Progress,
        Finish
    }

    private readonly CliArguments _cli;
    private readonly WindowsIntegration _integration = new();
    private ExistingInstallState _existingState = new();
    private WizardPage _currentPage = WizardPage.Welcome;
    private InstallAction _selectedAction = InstallAction.Install;
    private string? _sessionGitHubToken;
    private CancellationTokenSource? _workCts;
    private bool _isWorking;
    private bool _lastSucceeded;
    private bool _lastWasUninstall;
    private bool _deferredSelfDelete;
    private string _lastInstalledDir = "";
    private string _lastErrorDetail = "";

    public int ExitCode { get; private set; }

    // Chrome controls
    private readonly Panel _contentHost;
    private readonly Button _btnBack;
    private readonly Button _btnNext;
    private readonly Button _btnCancel;

    // Pages
    private readonly Panel _pageWelcome;
    private readonly Panel _pageOptions;
    private readonly Panel _pageUninstall;
    private readonly Panel _pageProgress;
    private readonly Panel _pageFinish;

    // Welcome controls
    private readonly Label _lblWelcomeTitle;
    private readonly Label _lblWelcomeBody;
    private readonly Panel _existingActionPanel;
    private readonly RadioButton _rbActionUpdateOrUpgrade;
    private readonly RadioButton _rbActionManagePacks;
    private readonly RadioButton _rbActionUninstall;

    // Options controls
    private readonly Panel _cardFull;
    private readonly RadioButton _rbEditionFull;
    private readonly Panel _cardStarter;
    private readonly RadioButton _rbEditionStarter;
    private readonly TextBox _txtInstallDir;
    private readonly Label _lblDiskSpace;
    private readonly CheckBox _chkDesktop;
    private readonly CheckBox _chkStartMenu;
    private readonly CheckBox _chkRegister;

    // Uninstall controls
    private readonly Label _lblUninstallTarget;
    private readonly CheckBox _chkRemoveUserData;

    // Progress controls
    private readonly Label _lblProgressHeadline;
    private readonly Label _lblProgressDetail;
    private readonly ProgressBar _barOverall;
    private readonly Label _lblOverallPct;
    private readonly ProgressBar _barItem;
    private readonly Label _lblTransferStats;
    private readonly Button _btnToggleDetails;
    private readonly TextBox _txtLog;

    // Finish controls
    private readonly Label _lblFinishTitle;
    private readonly Label _lblFinishBody;
    private readonly CheckBox _chkLaunchNow;
    private readonly Button _btnCopyError;
    private readonly Button _btnRetry;

    public InstallerWizardForm(CliArguments cli)
    {
        _cli = cli;
        _sessionGitHubToken = cli.GitHubToken
                              ?? Environment.GetEnvironmentVariable("GITHUB_TOKEN")
                              ?? Environment.GetEnvironmentVariable("GH_TOKEN");

        SuspendLayout();
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        Text = "Iron Skies Setup";
        Size = new Size(680, 540);
        MinimumSize = new Size(680, 540);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = WizardTheme.BgWindow;
        ForeColor = WizardTheme.TextPrimary;
        Icon = WizardTheme.LoadAppIcon();

        // Top banner
        var header = new Panel
        {
            Dock = DockStyle.Top,
            Height = 76,
            BackColor = WizardTheme.BgHeader
        };
        var logoBox = new PictureBox
        {
            Location = new Point(22, 14),
            Size = new Size(48, 48),
            SizeMode = PictureBoxSizeMode.Zoom,
            Image = WizardTheme.LoadAppLogo()
        };
        var headerTitle = new Label
        {
            Text = "IRON SKIES",
            Font = WizardTheme.HeadingFont(15f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(82, 14),
            AutoSize = true
        };
        var headerSub = new Label
        {
            Text = "WW2 Combat Flight Simulator — Automated Setup",
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.TextMuted,
            Location = new Point(84, 42),
            AutoSize = true
        };
        var accentRule = new Panel
        {
            Dock = DockStyle.Bottom,
            Height = 2,
            BackColor = WizardTheme.AccentBrass
        };
        header.Controls.AddRange([logoBox, headerTitle, headerSub, accentRule]);

        // Footer bar
        var footer = new Panel
        {
            Dock = DockStyle.Bottom,
            Height = 60,
            BackColor = WizardTheme.BgHeader
        };
        var footerRule = new Panel
        {
            Dock = DockStyle.Top,
            Height = 1,
            BackColor = WizardTheme.BorderSubtle
        };
        _btnBack = WizardTheme.CreateSecondaryButton("< Back", 96, 36);
        _btnBack.Location = new Point(312, 12);
        _btnBack.Click += (_, _) => OnBackClicked();

        _btnNext = WizardTheme.CreatePrimaryButton("Next >", 132, 36);
        _btnNext.Location = new Point(418, 12);
        _btnNext.Click += (_, _) => OnNextClicked();

        _btnCancel = WizardTheme.CreateSecondaryButton("Cancel", 96, 36);
        _btnCancel.Location = new Point(560, 12);
        _btnCancel.Click += (_, _) => OnCancelClicked();

        footer.Controls.AddRange([footerRule, _btnBack, _btnNext, _btnCancel]);

        // Content area
        _contentHost = new Panel
        {
            Dock = DockStyle.Fill,
            BackColor = WizardTheme.BgWindow
        };

        // --- Welcome page ---
        _pageWelcome = new Panel { Dock = DockStyle.Fill, Visible = false };
        _lblWelcomeTitle = new Label
        {
            Location = new Point(28, 22),
            Size = new Size(608, 32),
            Font = WizardTheme.HeadingFont(14f),
            ForeColor = WizardTheme.TextPrimary
        };
        _lblWelcomeBody = new Label
        {
            Location = new Point(28, 60),
            Size = new Size(608, 110),
            Font = WizardTheme.BodyFont(9.5f),
            ForeColor = WizardTheme.TextMuted
        };

        _existingActionPanel = WizardTheme.CreateCardPanel(28, 178, 608, 165);
        _rbActionUpdateOrUpgrade = new RadioButton
        {
            Location = new Point(16, 18),
            Size = new Size(572, 36),
            Font = WizardTheme.SubheadingFont(9.5f),
            ForeColor = WizardTheme.TextPrimary,
            Checked = true
        };
        _rbActionManagePacks = new RadioButton
        {
            Text = "Verify or add Europe && North Africa world packs (keeps game binaries)",
            Location = new Point(16, 64),
            Size = new Size(572, 36),
            Font = WizardTheme.BodyFont(9.5f),
            ForeColor = WizardTheme.TextPrimary
        };
        _rbActionUninstall = new RadioButton
        {
            Text = "Uninstall Iron Skies from this computer",
            Location = new Point(16, 110),
            Size = new Size(572, 36),
            Font = WizardTheme.BodyFont(9.5f),
            ForeColor = WizardTheme.StatusError
        };
        _existingActionPanel.Controls.AddRange([_rbActionUpdateOrUpgrade, _rbActionManagePacks, _rbActionUninstall]);

        var freshHighlights = WizardTheme.CreateCardPanel(28, 178, 608, 155);
        freshHighlights.Name = "FreshHighlights";
        var lblHighlights = new Label
        {
            Location = new Point(16, 14),
            Size = new Size(576, 128),
            Font = WizardTheme.BodyFont(9.5f),
            ForeColor = WizardTheme.TextPrimary,
            Text =
                "What this installer will set up for you:\n\n" +
                "  • All 26 flyable WW2 aircraft with hero 3D cockpits & procedural sound\n" +
                "  • Choice of Full Europe & North Africa theatre or quick Normandy Starter\n" +
                "  • Automatic resume & SHA-256 verification if your download is interrupted\n" +
                "  • Desktop & Start Menu shortcuts — no administrator password needed"
        };
        freshHighlights.Controls.Add(lblHighlights);
        _pageWelcome.Controls.AddRange([_lblWelcomeTitle, _lblWelcomeBody, _existingActionPanel, freshHighlights]);

        // --- Options page ---
        _pageOptions = new Panel { Dock = DockStyle.Fill, Visible = false };
        var lblEdTitle = new Label
        {
            Text = "Choose edition and installation folder",
            Font = WizardTheme.HeadingFont(13f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(28, 16),
            AutoSize = true
        };

        _cardFull = WizardTheme.CreateCardPanel(28, 52, 608, 78);
        _rbEditionFull = new RadioButton
        {
            Text = "Full Europe && North Africa  (Recommended)",
            Location = new Point(14, 10),
            Size = new Size(580, 24),
            Font = WizardTheme.SubheadingFont(10f),
            ForeColor = WizardTheme.TextPrimary,
            Checked = cli.Edition != InstallEdition.Starter
        };
        var lblFullDesc = new Label
        {
            Text = "Complete 4,000+ km theatre, 49 structure regions, 297 landmarks, round-Earth globe mode.\nDownload: ~32.8 GiB   |   Disk required: ~38.2 GiB   |   Resumable anytime.",
            Location = new Point(32, 36),
            Size = new Size(560, 36),
            Font = WizardTheme.BodyFont(8.5f),
            ForeColor = WizardTheme.TextMuted
        };
        _cardFull.Controls.AddRange([_rbEditionFull, lblFullDesc]);
        _cardFull.Click += (_, _) => _rbEditionFull.Checked = true;
        lblFullDesc.Click += (_, _) => _rbEditionFull.Checked = true;

        _cardStarter = WizardTheme.CreateCardPanel(28, 138, 608, 74);
        _rbEditionStarter = new RadioButton
        {
            Text = "Normandy Starter  (Quick Download)",
            Location = new Point(14, 10),
            Size = new Size(580, 24),
            Font = WizardTheme.SubheadingFont(10f),
            ForeColor = WizardTheme.TextPrimary,
            Checked = cli.Edition == InstallEdition.Starter
        };
        var lblStarterDesc = new Label
        {
            Text = "Play immediately with all 26 aircraft, cockpits, missions & Normandy coast.\nDownload: ~1.2 GiB   |   Disk required: ~2.6 GiB   |   Upgrade to full Europe anytime.",
            Location = new Point(32, 34),
            Size = new Size(560, 34),
            Font = WizardTheme.BodyFont(8.5f),
            ForeColor = WizardTheme.TextMuted
        };
        _cardStarter.Controls.AddRange([_rbEditionStarter, lblStarterDesc]);
        _cardStarter.Click += (_, _) => _rbEditionStarter.Checked = true;
        lblStarterDesc.Click += (_, _) => _rbEditionStarter.Checked = true;

        _rbEditionFull.CheckedChanged += (_, _) => { SyncCardHighlights(); RefreshDiskSpaceBanner(); };
        _rbEditionStarter.CheckedChanged += (_, _) => { SyncCardHighlights(); RefreshDiskSpaceBanner(); };

        var lblDir = new Label
        {
            Text = "Install folder:",
            Font = WizardTheme.SubheadingFont(9f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(28, 224),
            AutoSize = true
        };
        _txtInstallDir = new TextBox
        {
            Location = new Point(28, 246),
            Size = new Size(502, 26),
            BackColor = WizardTheme.BgInput,
            ForeColor = WizardTheme.TextPrimary,
            BorderStyle = BorderStyle.FixedSingle,
            Font = WizardTheme.BodyFont(9.5f)
        };
        _txtInstallDir.TextChanged += (_, _) => RefreshDiskSpaceBanner();

        var btnBrowse = WizardTheme.CreateSecondaryButton("Browse...", 96, 26);
        btnBrowse.Location = new Point(540, 245);
        btnBrowse.Click += (_, _) => BrowseInstallFolder();

        _lblDiskSpace = new Label
        {
            Location = new Point(28, 278),
            Size = new Size(608, 22),
            Font = WizardTheme.BodyFont(8.8f),
            ForeColor = WizardTheme.StatusOk
        };

        _chkDesktop = new CheckBox
        {
            Text = "Create Desktop shortcut",
            Checked = cli.CreateDesktopShortcut,
            Location = new Point(28, 308),
            AutoSize = true,
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.TextPrimary
        };
        _chkStartMenu = new CheckBox
        {
            Text = "Create Start Menu shortcuts (Play, Manage World Packs, Uninstall)",
            Checked = cli.CreateStartMenuShortcuts,
            Location = new Point(28, 332),
            AutoSize = true,
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.TextPrimary
        };
        _chkRegister = new CheckBox
        {
            Text = "Register in Windows Installed Apps (Settings → Apps)",
            Checked = cli.RegisterUninstaller,
            Location = new Point(28, 356),
            AutoSize = true,
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.TextPrimary
        };

        _pageOptions.Controls.AddRange([
            lblEdTitle, _cardFull, _cardStarter, lblDir, _txtInstallDir, btnBrowse,
            _lblDiskSpace, _chkDesktop, _chkStartMenu, _chkRegister
        ]);

        // --- Uninstall confirmation page ---
        _pageUninstall = new Panel { Dock = DockStyle.Fill, Visible = false };
        var lblUnTitle = new Label
        {
            Text = "Uninstall Iron Skies",
            Font = WizardTheme.HeadingFont(14f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(28, 22),
            AutoSize = true
        };
        _lblUninstallTarget = new Label
        {
            Location = new Point(28, 62),
            Size = new Size(608, 100),
            Font = WizardTheme.BodyFont(9.5f),
            ForeColor = WizardTheme.TextMuted
        };
        var unCard = WizardTheme.CreateCardPanel(28, 174, 608, 108);
        var lblKeepNote = new Label
        {
            Text = "Your graphics settings, joystick/HOTAS bindings, and flight replays are stored in your user profile and will be KEPT by default.",
            Location = new Point(16, 14),
            Size = new Size(576, 42),
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.StatusOk
        };
        _chkRemoveUserData = new CheckBox
        {
            Text = "Also permanently delete my saved settings, HOTAS bindings, and replays",
            Checked = cli.RemoveUserData,
            Location = new Point(16, 64),
            Size = new Size(576, 26),
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.StatusWarn
        };
        unCard.Controls.AddRange([lblKeepNote, _chkRemoveUserData]);
        _pageUninstall.Controls.AddRange([lblUnTitle, _lblUninstallTarget, unCard]);

        // --- Progress page ---
        _pageProgress = new Panel { Dock = DockStyle.Fill, Visible = false };
        _lblProgressHeadline = new Label
        {
            Text = "Preparing installation...",
            Font = WizardTheme.HeadingFont(12.5f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(28, 20),
            Size = new Size(540, 28)
        };
        _lblOverallPct = new Label
        {
            Text = "0%",
            Font = WizardTheme.SubheadingFont(11f),
            ForeColor = WizardTheme.AccentBrass,
            Location = new Point(576, 22),
            Size = new Size(60, 24),
            TextAlign = ContentAlignment.MiddleRight
        };
        _barOverall = new ProgressBar
        {
            Location = new Point(28, 54),
            Size = new Size(608, 22),
            Maximum = 1000,
            Style = ProgressBarStyle.Continuous
        };
        _lblProgressDetail = new Label
        {
            Text = "",
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.TextMuted,
            Location = new Point(28, 86),
            Size = new Size(608, 22),
            AutoEllipsis = true
        };
        _barItem = new ProgressBar
        {
            Location = new Point(28, 112),
            Size = new Size(608, 14),
            Maximum = 1000,
            Style = ProgressBarStyle.Continuous
        };
        _lblTransferStats = new Label
        {
            Text = "",
            Font = WizardTheme.BodyFont(8.8f),
            ForeColor = WizardTheme.TextMuted,
            Location = new Point(28, 132),
            Size = new Size(608, 22)
        };
        _txtLog = new TextBox
        {
            Location = new Point(28, 198),
            Size = new Size(608, 178),
            Multiline = true,
            ReadOnly = true,
            ScrollBars = ScrollBars.Vertical,
            BackColor = WizardTheme.BgInput,
            ForeColor = WizardTheme.TextMuted,
            BorderStyle = BorderStyle.FixedSingle,
            Font = WizardTheme.MonoFont(8.2f),
            Visible = false
        };
        _btnToggleDetails = WizardTheme.CreateSecondaryButton("Show details", 120, 28);
        _btnToggleDetails.Location = new Point(28, 162);
        _btnToggleDetails.Click += (_, _) =>
        {
            _txtLog.Visible = !_txtLog.Visible;
            _btnToggleDetails.Text = _txtLog.Visible ? "Hide details" : "Show details";
        };
        _pageProgress.Controls.AddRange([
            _lblProgressHeadline, _lblOverallPct, _barOverall, _lblProgressDetail,
            _barItem, _lblTransferStats, _btnToggleDetails, _txtLog
        ]);

        // --- Finish page ---
        _pageFinish = new Panel { Dock = DockStyle.Fill, Visible = false };
        _lblFinishTitle = new Label
        {
            Location = new Point(28, 28),
            Size = new Size(608, 36),
            Font = WizardTheme.HeadingFont(15f),
            ForeColor = WizardTheme.StatusOk
        };
        _lblFinishBody = new Label
        {
            Location = new Point(28, 74),
            Size = new Size(608, 160),
            Font = WizardTheme.BodyFont(9.5f),
            ForeColor = WizardTheme.TextPrimary
        };
        _chkLaunchNow = new CheckBox
        {
            Text = "Launch Iron Skies now",
            Checked = true,
            Location = new Point(28, 252),
            AutoSize = true,
            Font = WizardTheme.SubheadingFont(10f),
            ForeColor = WizardTheme.TextPrimary
        };
        _btnRetry = WizardTheme.CreatePrimaryButton("Try Again", 120, 34);
        _btnRetry.Location = new Point(28, 250);
        _btnRetry.Visible = false;
        _btnRetry.Click += (_, _) => ShowPage(_lastWasUninstall ? WizardPage.UninstallConfirm : WizardPage.Options);

        _btnCopyError = WizardTheme.CreateSecondaryButton("Copy Error Details", 156, 34);
        _btnCopyError.Location = new Point(160, 250);
        _btnCopyError.Visible = false;
        _btnCopyError.Click += (_, _) =>
        {
            if (!string.IsNullOrWhiteSpace(_lastErrorDetail))
                Clipboard.SetText(_lastErrorDetail);
        };
        _pageFinish.Controls.AddRange([_lblFinishTitle, _lblFinishBody, _chkLaunchNow, _btnRetry, _btnCopyError]);

        _contentHost.Controls.AddRange([_pageWelcome, _pageOptions, _pageUninstall, _pageProgress, _pageFinish]);
        Controls.AddRange([_contentHost, footer, header]);

        ResumeLayout(false);
        PerformLayout();

        FormClosing += OnWizardClosing;

        InitializeInitialState();
    }

    private void InitializeInitialState()
    {
        string targetDir = Program.ResolveTargetDirectory(_cli, _integration);
        _txtInstallDir.Text = targetDir;
        _existingState = InstallEngine.InspectExistingInstall(targetDir);

        var freshPanel = _pageWelcome.Controls["FreshHighlights"];
        if (_existingState.IsInstalled)
        {
            string ver = _existingState.InstalledVersion ?? "installed";
            string edLabel = _existingState.InstalledEdition == InstallEdition.Full
                ? $"Full Europe & North Africa ({_existingState.ExistingPackCount} packs)"
                : "Normandy Starter";

            _lblWelcomeTitle.Text = $"Iron Skies ({ver}) is already installed";
            _lblWelcomeBody.Text =
                $"Found existing installation:\n" +
                $"  Folder:  {_existingState.InstallDirectory}\n" +
                $"  Edition: {edLabel}\n\n" +
                "Choose what you would like to do:";

            _rbActionUpdateOrUpgrade.Text = _existingState.InstalledEdition == InstallEdition.Starter
                ? "Upgrade to Full Europe && North Africa (or check for game updates)"
                : "Update or repair Iron Skies (keeps existing world packs & settings)";
            _existingActionPanel.Visible = true;
            if (freshPanel is not null) freshPanel.Visible = false;
        }
        else
        {
            _lblWelcomeTitle.Text = "Welcome to Iron Skies Setup";
            _lblWelcomeBody.Text =
                "This wizard will download, verify, and install Iron Skies on your PC.\n" +
                "No extra runtimes, launchers, or administrator permissions are required.";
            _existingActionPanel.Visible = false;
            if (freshPanel is not null) freshPanel.Visible = true;
        }

        SyncCardHighlights();

        if (_cli.RequestedAction == InstallAction.Uninstall)
        {
            _selectedAction = InstallAction.Uninstall;
            ShowPage(WizardPage.UninstallConfirm);
        }
        else if (_cli.RequestedAction == InstallAction.ManagePacks)
        {
            _selectedAction = InstallAction.ManagePacks;
            _rbEditionFull.Checked = true;
            ShowPage(WizardPage.Options);
        }
        else
        {
            ShowPage(WizardPage.Welcome);
        }
    }

    private void ShowPage(WizardPage page)
    {
        _currentPage = page;
        _pageWelcome.Visible = page == WizardPage.Welcome;
        _pageOptions.Visible = page == WizardPage.Options;
        _pageUninstall.Visible = page == WizardPage.UninstallConfirm;
        _pageProgress.Visible = page == WizardPage.Progress;
        _pageFinish.Visible = page == WizardPage.Finish;

        switch (page)
        {
            case WizardPage.Welcome:
                _btnBack.Visible = false;
                _btnNext.Visible = true;
                _btnNext.Enabled = true;
                _btnNext.Text = "Next >";
                _btnNext.BackColor = WizardTheme.AccentBrass;
                _btnNext.ForeColor = Color.FromArgb(18, 22, 28);
                _btnCancel.Visible = true;
                _btnCancel.Enabled = true;
                _btnCancel.Text = "Cancel";
                break;

            case WizardPage.Options:
                _btnBack.Visible = true;
                _btnBack.Enabled = true;
                _btnNext.Visible = true;
                _btnNext.Text = _selectedAction == InstallAction.ManagePacks ? "Download Packs" : "Install";
                _btnNext.BackColor = WizardTheme.AccentBrass;
                _btnNext.ForeColor = Color.FromArgb(18, 22, 28);
                _btnCancel.Visible = true;
                _btnCancel.Enabled = true;
                _btnCancel.Text = "Cancel";
                RefreshDiskSpaceBanner();
                break;

            case WizardPage.UninstallConfirm:
                string target = _txtInstallDir.Text.Trim();
                _lblUninstallTarget.Text =
                    $"This will remove Iron Skies from:\n  {target}\n\n" +
                    "Desktop shortcuts, Start Menu shortcuts, and the Windows Installed Apps entry will also be removed.";
                _btnBack.Visible = _cli.RequestedAction != InstallAction.Uninstall;
                _btnBack.Enabled = true;
                _btnNext.Visible = true;
                _btnNext.Enabled = true;
                _btnNext.Text = "Uninstall";
                _btnNext.BackColor = Color.FromArgb(190, 62, 62);
                _btnNext.ForeColor = WizardTheme.TextPrimary;
                _btnCancel.Visible = true;
                _btnCancel.Enabled = true;
                _btnCancel.Text = "Cancel";
                break;

            case WizardPage.Progress:
                _btnBack.Visible = false;
                _btnNext.Visible = false;
                _btnCancel.Visible = true;
                _btnCancel.Enabled = true;
                _btnCancel.Text = "Pause / Cancel";
                break;

            case WizardPage.Finish:
                _btnBack.Visible = false;
                _btnNext.Visible = true;
                _btnNext.Enabled = true;
                _btnNext.Text = "Finish";
                _btnNext.BackColor = WizardTheme.AccentBrass;
                _btnNext.ForeColor = Color.FromArgb(18, 22, 28);
                _btnCancel.Visible = false;
                break;
        }
    }

    private void OnBackClicked()
    {
        if (_isWorking) return;
        if (_currentPage is WizardPage.Options or WizardPage.UninstallConfirm)
            ShowPage(WizardPage.Welcome);
    }

    private void OnNextClicked()
    {
        if (_isWorking) return;

        switch (_currentPage)
        {
            case WizardPage.Welcome:
                if (_existingState.IsInstalled)
                {
                    if (_rbActionUninstall.Checked)
                    {
                        _selectedAction = InstallAction.Uninstall;
                        ShowPage(WizardPage.UninstallConfirm);
                        return;
                    }
                    _selectedAction = _rbActionManagePacks.Checked ? InstallAction.ManagePacks : InstallAction.Update;
                }
                else
                {
                    _selectedAction = InstallAction.Install;
                }
                ShowPage(WizardPage.Options);
                break;

            case WizardPage.Options:
                _ = StartInstallAsync();
                break;

            case WizardPage.UninstallConfirm:
                _ = StartUninstallAsync();
                break;

            case WizardPage.Finish:
                if (_lastSucceeded && !_lastWasUninstall && _chkLaunchNow.Visible && _chkLaunchNow.Checked)
                {
                    try { WindowsIntegration.LaunchGame(_lastInstalledDir); } catch { }
                }
                if (_deferredSelfDelete && !string.IsNullOrWhiteSpace(Environment.ProcessPath))
                {
                    WindowsIntegration.ScheduleSelfDeleteAfterExit(_lastInstalledDir, Environment.ProcessPath);
                }
                ExitCode = _lastSucceeded ? 0 : 1;
                Close();
                break;
        }
    }

    private void OnCancelClicked()
    {
        if (_isWorking)
        {
            var ans = MessageBox.Show(
                this,
                "Pause and cancel setup?\n\nAny files already downloaded are kept on disk — run Iron Skies Setup again later to resume from where you stopped.",
                "Pause Setup",
                MessageBoxButtons.YesNo,
                MessageBoxIcon.Question);
            if (ans == DialogResult.Yes)
            {
                _btnCancel.Enabled = false;
                _lblProgressHeadline.Text = "Stopping safely...";
                _workCts?.Cancel();
            }
            return;
        }

        ExitCode = 1;
        Close();
    }

    private void OnWizardClosing(object? sender, FormClosingEventArgs e)
    {
        if (_isWorking)
        {
            e.Cancel = true;
            OnCancelClicked();
        }
    }

    private void BrowseInstallFolder()
    {
        using var dlg = new FolderBrowserDialog
        {
            Description = "Select installation folder for Iron Skies",
            UseDescriptionForTitle = true,
            SelectedPath = Directory.Exists(_txtInstallDir.Text) ? _txtInstallDir.Text : WindowsIntegration.GetDefaultInstallDirectory()
        };
        if (dlg.ShowDialog(this) == DialogResult.OK && !string.IsNullOrWhiteSpace(dlg.SelectedPath))
        {
            string chosen = dlg.SelectedPath;
            if (!chosen.EndsWith("Iron Skies", StringComparison.OrdinalIgnoreCase)
                && !File.Exists(Path.Combine(chosen, "iron-skies.exe")))
            {
                chosen = Path.Combine(chosen, "Iron Skies");
            }
            _txtInstallDir.Text = chosen;
        }
    }

    private void SyncCardHighlights()
    {
        _cardFull.BackColor = _rbEditionFull.Checked ? WizardTheme.BgCardSelected : WizardTheme.BgCard;
        _cardStarter.BackColor = _rbEditionStarter.Checked ? WizardTheme.BgCardSelected : WizardTheme.BgCard;
    }

    private void RefreshDiskSpaceBanner()
    {
        string dir = _txtInstallDir.Text.Trim();
        if (string.IsNullOrWhiteSpace(dir))
        {
            _lblDiskSpace.Text = "Please choose a valid installation folder.";
            _lblDiskSpace.ForeColor = WizardTheme.StatusError;
            _btnNext.Enabled = false;
            return;
        }

        try
        {
            string root = InstallEngine.ResolveDriveRoot(dir);
            long freeBytes = InstallEngine.GetAvailableFreeSpace(root);
            // Conservative preview estimate before manifest is fetched; exact preflight also runs in InstallEngine.
            long estimatedRequired = _rbEditionFull.Checked
                ? (_selectedAction == InstallAction.ManagePacks ? 39_000_000_000L : 41_500_000_000L)
                : 2_800_000_000L;

            // If user already has packs installed, reduce preview estimate accordingly.
            if (_rbEditionFull.Checked && Directory.Exists(Path.Combine(dir, "packs")))
            {
                long existingPacksBytes = InstallEngine.ComputeDirectorySize(Path.Combine(dir, "packs"));
                estimatedRequired = Math.Max(2_500_000_000L, estimatedRequired - existingPacksBytes);
            }

            if (freeBytes >= estimatedRequired)
            {
                _lblDiskSpace.Text = $"Free space on {root}: {InstallerConstants.FormatBytes(freeBytes)}  (Required: ~{InstallerConstants.FormatBytes(estimatedRequired)}) — OK";
                _lblDiskSpace.ForeColor = WizardTheme.StatusOk;
                _btnNext.Enabled = true;
            }
            else
            {
                _lblDiskSpace.Text = $"Not enough free space on {root}: {InstallerConstants.FormatBytes(freeBytes)} free, need ~{InstallerConstants.FormatBytes(estimatedRequired)}. Choose another drive or Normandy Starter.";
                _lblDiskSpace.ForeColor = WizardTheme.StatusError;
                _btnNext.Enabled = false;
            }
        }
        catch
        {
            _lblDiskSpace.Text = "Invalid folder path.";
            _lblDiskSpace.ForeColor = WizardTheme.StatusError;
            _btnNext.Enabled = false;
        }
    }

    private async Task StartInstallAsync()
    {
        _isWorking = true;
        _lastWasUninstall = false;
        _lastSucceeded = false;
        _lastErrorDetail = "";
        _txtLog.Clear();
        _barOverall.Value = 0;
        _barItem.Value = 0;
        _lblOverallPct.Text = "0%";
        _lblTransferStats.Text = "";
        ShowPage(WizardPage.Progress);

        _workCts = new CancellationTokenSource();
        var ct = _workCts.Token;

        string targetDir = Path.GetFullPath(_txtInstallDir.Text.Trim());
        var edition = _rbEditionFull.Checked ? InstallEdition.Full : InstallEdition.Starter;
        string lastLoggedLine = "";

        var progress = new Progress<InstallProgress>(p =>
        {
            int overallVal = (int)Math.Clamp(Math.Round(p.OverallFraction * 1000), 0, 1000);
            int itemVal = (int)Math.Clamp(Math.Round(p.ItemFraction * 1000), 0, 1000);
            _barOverall.Value = overallVal;
            _barItem.Value = itemVal;
            _lblOverallPct.Text = $"{overallVal / 10}%";
            _lblProgressHeadline.Text = p.Headline;
            _lblProgressDetail.Text = p.Detail;

            if (p.BytesPerSecond is > 1024)
            {
                string speed = $"{InstallerConstants.FormatBytes((long)p.BytesPerSecond.Value)}/s";
                string eta = InstallerConstants.FormatDuration(p.EtaSeconds);
                _lblTransferStats.Text = string.IsNullOrEmpty(eta) ? $"Speed: {speed}" : $"Speed: {speed}   |   Estimated time remaining: {eta}";
            }
            else
            {
                _lblTransferStats.Text = "";
            }

            string logEntry = $"[{overallVal / 10,3}%] {p.Headline}: {p.Detail}";
            if (logEntry != lastLoggedLine)
            {
                _txtLog.AppendText(logEntry + Environment.NewLine);
                lastLoggedLine = logEntry;
            }
        });

        try
        {
            while (true)
            {
                var options = new InstallOptions
                {
                    Repo = _cli.Repo,
                    Platform = InstallerConstants.WindowsPlatform,
                    ReleaseTag = _cli.ReleaseTag,
                    TargetDirectory = targetDir,
                    Edition = edition,
                    Action = _selectedAction,
                    SourceDirectory = _cli.SourceDirectory,
                    WorldSourceDirectory = _cli.WorldSourceDirectory,
                    GitHubToken = _sessionGitHubToken,
                    CreateDesktopShortcut = _chkDesktop.Checked,
                    CreateStartMenuShortcuts = _chkStartMenu.Checked,
                    RegisterUninstaller = _chkRegister.Checked,
                    ForceReinstallPacks = _cli.ForcePacks
                };

                try
                {
                    using var downloader = new ResumableDownloader();
                    var engine = new InstallEngine(downloader);
                    var result = await engine.RunInstallAsync(options, _integration, progress, ct);

                    _lastSucceeded = true;
                    _lastInstalledDir = result.InstallDirectory;
                    ShowFinishSuccess(result);
                    break;
                }
                catch (AuthRequiredException authEx) when (!ct.IsCancellationRequested)
                {
                    using var authDlg = new AuthPromptDialog(authEx.Repo, authEx.Message);
                    if (authDlg.ShowDialog(this) == DialogResult.OK && !string.IsNullOrWhiteSpace(authDlg.EnteredToken))
                    {
                        _sessionGitHubToken = authDlg.EnteredToken;
                        _txtLog.AppendText("Retrying with provided GitHub access token..." + Environment.NewLine);
                        continue;
                    }
                    ShowFinishFailure("Sign-in required", authEx.Message);
                    break;
                }
            }
        }
        catch (OperationCanceledException)
        {
            ShowFinishFailure(
                "Installation paused",
                "Setup was cancelled before finishing.\n\nYour already-downloaded files were saved safely — simply run Iron Skies Setup again whenever you are ready to resume.");
        }
        catch (Exception ex)
        {
            ShowFinishFailure("Setup could not complete", ex.Message, ex.ToString());
        }
        finally
        {
            _isWorking = false;
            _workCts?.Dispose();
            _workCts = null;
        }
    }

    private async Task StartUninstallAsync()
    {
        _isWorking = true;
        _lastWasUninstall = true;
        _lastSucceeded = false;
        _lastErrorDetail = "";
        _txtLog.Clear();
        _barOverall.Value = 0;
        _barItem.Value = 0;
        ShowPage(WizardPage.Progress);
        _btnCancel.Enabled = false;

        string targetDir = Path.GetFullPath(_txtInstallDir.Text.Trim());
        bool removeUserData = _chkRemoveUserData.Checked;

        var progress = new Progress<InstallProgress>(p =>
        {
            int val = (int)Math.Clamp(Math.Round(p.OverallFraction * 1000), 0, 1000);
            _barOverall.Value = val;
            _barItem.Value = val;
            _lblOverallPct.Text = $"{val / 10}%";
            _lblProgressHeadline.Text = p.Headline;
            _lblProgressDetail.Text = p.Detail;
            _txtLog.AppendText($"[{val / 10,3}%] {p.Headline}" + Environment.NewLine);
        });

        try
        {
            using var downloader = new ResumableDownloader();
            var engine = new InstallEngine(downloader);
            _deferredSelfDelete = await engine.RunUninstallAsync(
                targetDir,
                removeUserData,
                Environment.ProcessPath,
                _integration,
                progress,
                CancellationToken.None);

            _lastSucceeded = true;
            _lastInstalledDir = targetDir;
            _lblFinishTitle.Text = "Iron Skies has been uninstalled";
            _lblFinishTitle.ForeColor = WizardTheme.StatusOk;
            _lblFinishBody.Text = removeUserData
                ? "Iron Skies, its shortcuts, and your saved player settings & replays have been removed."
                : "Iron Skies and its shortcuts have been removed.\n\nYour saved settings, HOTAS bindings, and replays were kept intact.";
            _chkLaunchNow.Visible = false;
            _btnRetry.Visible = false;
            _btnCopyError.Visible = false;
            ShowPage(WizardPage.Finish);
        }
        catch (Exception ex)
        {
            ShowFinishFailure("Uninstall encountered an error", ex.Message, ex.ToString());
        }
        finally
        {
            _isWorking = false;
        }
    }

    private void ShowFinishSuccess(InstallResult result)
    {
        string edName = result.Edition == InstallEdition.Full
            ? "Full Europe & North Africa"
            : "Normandy Starter";

        _lblFinishTitle.Text = $"Iron Skies {result.Version} is ready to fly!";
        _lblFinishTitle.ForeColor = WizardTheme.StatusOk;

        string extraHint = result.Edition == InstallEdition.Starter
            ? "\n\nTip: Open 'Manage World Packs' from your Start Menu anytime to add the full Europe & North Africa theatre."
            : "";

        _lblFinishBody.Text =
            $"Edition:   {edName}\n" +
            $"Location:  {result.InstallDirectory}\n" +
            $"World packs: {result.PacksInstalledCount + result.PacksSkippedCount} verified\n" +
            $"Total size: {InstallerConstants.FormatBytes(result.TotalInstalledBytes)}" +
            extraHint;

        _chkLaunchNow.Visible = true;
        _chkLaunchNow.Checked = true;
        _btnRetry.Visible = false;
        _btnCopyError.Visible = false;
        ShowPage(WizardPage.Finish);
    }

    private void ShowFinishFailure(string title, string message, string? fullDetail = null)
    {
        _lastSucceeded = false;
        _lastErrorDetail = fullDetail ?? message;
        _lblFinishTitle.Text = title;
        _lblFinishTitle.ForeColor = WizardTheme.StatusError;
        _lblFinishBody.Text = message;
        _chkLaunchNow.Visible = false;
        _btnRetry.Visible = true;
        _btnCopyError.Visible = !string.IsNullOrWhiteSpace(_lastErrorDetail);
        ShowPage(WizardPage.Finish);
    }
}
