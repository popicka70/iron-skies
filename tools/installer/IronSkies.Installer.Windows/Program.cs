using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Windows.Forms;
using IronSkies.Installer.Core;

namespace IronSkies.Installer.Windows;

[SupportedOSPlatform("windows")]
internal sealed class CliArguments
{
    public bool Silent { get; set; }
    public bool ShowHelp { get; set; }
    public bool VerifyOnly { get; set; }
    public InstallAction? RequestedAction { get; set; }
    public InstallEdition Edition { get; set; } = InstallEdition.Full;
    public string? TargetDirectory { get; set; }
    public string? ReleaseTag { get; set; }
    public string Repo { get; set; } = InstallerConstants.DefaultRepo;
    public string? SourceDirectory { get; set; }
    public string? WorldSourceDirectory { get; set; }
    public string? GitHubToken { get; set; }
    public bool CreateDesktopShortcut { get; set; } = true;
    public bool CreateStartMenuShortcuts { get; set; } = true;
    public bool RegisterUninstaller { get; set; } = true;
    public bool RemoveUserData { get; set; }
    public bool ForcePacks { get; set; }
}

[SupportedOSPlatform("windows")]
internal static class Program
{
    [DllImport("kernel32.dll")]
    private static extern bool AttachConsole(int dwProcessId);

    private const int AttachParentProcess = -1;

    [STAThread]
    private static int Main(string[] args)
    {
        var cli = ParseArgs(args);

        if (cli.ShowHelp || cli.Silent || cli.VerifyOnly)
        {
            AttachConsole(AttachParentProcess);
            return RunHeadlessAsync(cli).GetAwaiter().GetResult();
        }

        ApplicationConfiguration.Initialize();
        using var form = new InstallerWizardForm(cli);
        Application.Run(form);
        return form.ExitCode;
    }

    private static async Task<int> RunHeadlessAsync(CliArguments cli)
    {
        if (cli.ShowHelp)
        {
            PrintUsage();
            return 0;
        }

        var integration = new WindowsIntegration();
        string targetDir = ResolveTargetDirectory(cli, integration);
        string? token = cli.GitHubToken
                        ?? Environment.GetEnvironmentVariable("GITHUB_TOKEN")
                        ?? Environment.GetEnvironmentVariable("GH_TOKEN");

        using var downloader = new ResumableDownloader();
        var engine = new InstallEngine(downloader);

        try
        {
            if (cli.VerifyOnly)
            {
                string manifestPath = Path.Combine(targetDir, "world-packs.json");
                if (!File.Exists(manifestPath))
                {
                    Console.Error.WriteLine($"error: world-packs.json not found in {targetDir}");
                    return 1;
                }
                var manifest = ReleaseMetadataResolver.ParseWorldPacksManifest(await File.ReadAllTextAsync(manifestPath));
                var state = InstallEngine.InspectExistingInstall(targetDir);
                var edition = state.InstalledEdition ?? cli.Edition;
                var check = await ArchiveAndPackInstaller.VerifyInstalledPacksAsync(
                    manifest,
                    edition,
                    Path.Combine(targetDir, "packs"),
                    CancellationToken.None);

                Console.WriteLine($"Install directory: {targetDir}");
                Console.WriteLine($"Executable present: {state.HasExecutable}");
                Console.WriteLine($"Verified world packs: {check.VerifiedCount}/{check.TotalExpected}");
                foreach (var m in check.MissingPacks)
                    Console.WriteLine($"  MISSING: {m}");
                foreach (var c in check.CorruptPacks)
                    Console.WriteLine($"  CORRUPT: {c}");
                return (state.HasExecutable && check.AllValid) ? 0 : 1;
            }

            if (cli.RequestedAction == InstallAction.Uninstall)
            {
                Console.WriteLine($"Uninstalling Iron Skies from {targetDir}...");
                var progress = new Progress<InstallProgress>(p =>
                    Console.WriteLine($"[{(int)(p.OverallFraction * 100),3}%] {p.Headline}"));

                string? selfExe = Environment.ProcessPath;
                bool deferred = await engine.RunUninstallAsync(
                    targetDir,
                    cli.RemoveUserData,
                    selfExe,
                    integration,
                    progress,
                    CancellationToken.None);

                if (deferred && !string.IsNullOrWhiteSpace(selfExe))
                    WindowsIntegration.ScheduleSelfDeleteAfterExit(targetDir, selfExe);

                Console.WriteLine("Uninstall completed.");
                return 0;
            }

            var options = new InstallOptions
            {
                Repo = cli.Repo,
                Platform = InstallerConstants.WindowsPlatform,
                ReleaseTag = cli.ReleaseTag,
                TargetDirectory = targetDir,
                Edition = cli.Edition,
                Action = cli.RequestedAction ?? InstallAction.Install,
                SourceDirectory = cli.SourceDirectory,
                WorldSourceDirectory = cli.WorldSourceDirectory,
                GitHubToken = token,
                CreateDesktopShortcut = cli.CreateDesktopShortcut,
                CreateStartMenuShortcuts = cli.CreateStartMenuShortcuts,
                RegisterUninstaller = cli.RegisterUninstaller,
                ForceReinstallPacks = cli.ForcePacks
            };

            string lastLine = "";
            var installProgress = new Progress<InstallProgress>(p =>
            {
                string line = $"[{(int)(p.OverallFraction * 100),3}%] {p.Headline} - {p.Detail}";
                if (line != lastLine)
                {
                    Console.WriteLine(line);
                    lastLine = line;
                }
            });

            var result = await engine.RunInstallAsync(options, integration, installProgress, CancellationToken.None);
            Console.WriteLine(
                $"SUCCESS: Iron Skies {result.Version} ({InstallerConstants.EditionToKey(result.Edition)}) " +
                $"installed to {result.InstallDirectory} " +
                $"(packs installed: {result.PacksInstalledCount}, already valid: {result.PacksSkippedCount}).");
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"ERROR: {ex.Message}");
            return 1;
        }
    }

    internal static string ResolveTargetDirectory(CliArguments cli, WindowsIntegration integration)
    {
        if (!string.IsNullOrWhiteSpace(cli.TargetDirectory))
            return Path.GetFullPath(cli.TargetDirectory);
        string? registered = integration.TryReadRegisteredInstallDirectory();
        if (!string.IsNullOrWhiteSpace(registered))
            return registered;
        return WindowsIntegration.GetDefaultInstallDirectory();
    }

    private static CliArguments ParseArgs(string[] args)
    {
        var cli = new CliArguments();
        for (int i = 0; i < args.Length; i++)
        {
            string arg = args[i];
            switch (arg)
            {
                case "-h":
                case "--help":
                case "/?":
                    cli.ShowHelp = true;
                    break;
                case "--silent":
                case "--yes":
                case "-y":
                    cli.Silent = true;
                    break;
                case "--verify":
                    cli.VerifyOnly = true;
                    break;
                case "--manage-packs":
                    cli.RequestedAction = InstallAction.ManagePacks;
                    break;
                case "--update":
                    cli.RequestedAction = InstallAction.Update;
                    break;
                case "--repair":
                    cli.RequestedAction = InstallAction.Repair;
                    break;
                case "--uninstall":
                    cli.RequestedAction = InstallAction.Uninstall;
                    break;
                case "--remove-user-data":
                    cli.RemoveUserData = true;
                    break;
                case "--force-packs":
                    cli.ForcePacks = true;
                    break;
                case "--no-shortcuts":
                    cli.CreateDesktopShortcut = false;
                    cli.CreateStartMenuShortcuts = false;
                    break;
                case "--no-desktop":
                    cli.CreateDesktopShortcut = false;
                    break;
                case "--no-startmenu":
                    cli.CreateStartMenuShortcuts = false;
                    break;
                case "--no-register":
                    cli.RegisterUninstaller = false;
                    break;
                case "--edition" when i + 1 < args.Length:
                    cli.Edition = InstallerConstants.ParseEdition(args[++i]);
                    break;
                case "--dir" when i + 1 < args.Length:
                    cli.TargetDirectory = args[++i];
                    break;
                case "--tag" when i + 1 < args.Length:
                    cli.ReleaseTag = args[++i];
                    break;
                case "--repo" when i + 1 < args.Length:
                    cli.Repo = args[++i];
                    break;
                case "--source-dir" when i + 1 < args.Length:
                    cli.SourceDirectory = args[++i];
                    break;
                case "--world-source-dir" when i + 1 < args.Length:
                    cli.WorldSourceDirectory = args[++i];
                    break;
                case "--token" when i + 1 < args.Length:
                    cli.GitHubToken = args[++i];
                    break;
            }
        }
        return cli;
    }

    private static void PrintUsage()
    {
        Console.WriteLine(
            """
            Iron Skies Setup (Windows x86-64)

            Run without arguments to open the graphical Setup Wizard.

            Automated / CLI flags:
              --silent, --yes           Run non-interactively without opening the GUI
              --edition full|starter    Choose Full Europe & North Africa or Normandy Starter (default: full)
              --dir <path>              Target installation folder (default: %LOCALAPPDATA%\Iron Skies)
              --tag <tag>               Install a specific GitHub release tag (e.g. v1.4.0)
              --repo <owner/repo>       GitHub repository (default: popicka70/iron-skies)
              --source-dir <path>       Offline app release archive directory
              --world-source-dir <path> Offline world .pck packs directory
              --token <pat>             GitHub personal access token (or set GITHUB_TOKEN)
              --manage-packs            Install or verify world packs for an existing installation
              --verify                  Verify installed executable and world-pack SHA-256 checksums
              --uninstall               Uninstall Iron Skies (preserves settings/replays by default)
              --remove-user-data        Also delete saved settings and replays during --uninstall
              --no-desktop              Do not create Desktop shortcut
              --no-startmenu            Do not create Start Menu shortcuts
              --no-shortcuts            Skip both Desktop and Start Menu shortcuts
              --no-register             Do not register in Windows Add/Remove Programs
            """);
    }
}
