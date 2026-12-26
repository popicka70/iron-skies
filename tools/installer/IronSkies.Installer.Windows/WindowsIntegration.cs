using System.Diagnostics;
using System.Reflection;
using System.Runtime.Versioning;
using IronSkies.Installer.Core;
using Microsoft.Win32;

namespace IronSkies.Installer.Windows;

[SupportedOSPlatform("windows")]
public sealed class WindowsIntegration : IInstallPlatformIntegration
{
    private const string UninstallSubKeyPath = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\IronSkies";
    private const string IconResourceName = "IronSkies.Installer.Windows.Resources.iron-skies.ico";
    private const string LogoResourceName = "IronSkies.Installer.Windows.Resources.iron-skies-128.png";

    public static string GetDefaultInstallDirectory()
    {
        string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        if (string.IsNullOrWhiteSpace(localAppData))
            localAppData = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "AppData", "Local");
        return Path.Combine(localAppData, "Iron Skies");
    }

    public static Stream? OpenEmbeddedIconStream()
        => Assembly.GetExecutingAssembly().GetManifestResourceStream(IconResourceName);

    public static Stream? OpenEmbeddedLogoStream()
        => Assembly.GetExecutingAssembly().GetManifestResourceStream(LogoResourceName);

    public string GetUserDataDirectory()
    {
        string appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        if (string.IsNullOrWhiteSpace(appData))
            appData = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "AppData", "Roaming");
        return Path.Combine(appData, "Godot", "app_userdata", "Iron Skies");
    }

    public string? TryReadRegisteredInstallDirectory()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(UninstallSubKeyPath);
            string? loc = key?.GetValue("InstallLocation") as string;
            return string.IsNullOrWhiteSpace(loc) ? null : loc;
        }
        catch
        {
            return null;
        }
    }

    public Task ApplyIntegrationAsync(InstallOptions options, InstallReceipt receipt, CancellationToken ct)
    {
        ct.ThrowIfCancellationRequested();
        string installDir = Path.GetFullPath(options.TargetDirectory);

        // Extract official app icon for shortcuts and Add/Remove Programs.
        string iconsDir = Path.Combine(installDir, "icons");
        Directory.CreateDirectory(iconsDir);
        string iconPath = Path.Combine(iconsDir, "iron-skies.ico");
        ExtractEmbeddedIcon(iconPath);

        // Copy this setup executable into the install dir so Manage World Packs & Uninstall work offline.
        string installedSetupExe = Path.Combine(installDir, "IronSkies-Setup.exe");
        string? currentExe = Environment.ProcessPath;
        if (!string.IsNullOrWhiteSpace(currentExe)
            && File.Exists(currentExe)
            && !string.Equals(Path.GetFullPath(currentExe), Path.GetFullPath(installedSetupExe), StringComparison.OrdinalIgnoreCase))
        {
            try
            {
                File.Copy(currentExe, installedSetupExe, overwrite: true);
            }
            catch
            {
                // Non-fatal if currently locked by another process.
            }
        }

        string gameLauncher = File.Exists(Path.Combine(installDir, "iron-skies.cmd"))
            ? Path.Combine(installDir, "iron-skies.cmd")
            : Path.Combine(installDir, "iron-skies.exe");
        bool isCmdLauncher = gameLauncher.EndsWith(".cmd", StringComparison.OrdinalIgnoreCase);

        if (options.CreateStartMenuShortcuts)
        {
            string startDir = GetStartMenuFolder();
            Directory.CreateDirectory(startDir);

            CreateWindowsShortcut(
                Path.Combine(startDir, "Iron Skies.lnk"),
                targetPath: gameLauncher,
                arguments: "",
                workingDirectory: installDir,
                description: "Launch Iron Skies WW2 Combat Flight Simulator",
                iconPath: iconPath,
                minimized: isCmdLauncher);

            CreateWindowsShortcut(
                Path.Combine(startDir, "Manage World Packs.lnk"),
                targetPath: installedSetupExe,
                arguments: $"--manage-packs --dir \"{installDir}\"",
                workingDirectory: installDir,
                description: "Download, verify, or upgrade Iron Skies world packs",
                iconPath: iconPath,
                minimized: false);

            CreateWindowsShortcut(
                Path.Combine(startDir, "Uninstall Iron Skies.lnk"),
                targetPath: installedSetupExe,
                arguments: $"--uninstall --dir \"{installDir}\"",
                workingDirectory: installDir,
                description: "Uninstall Iron Skies",
                iconPath: iconPath,
                minimized: false);
        }

        if (options.CreateDesktopShortcut)
        {
            string desktopDir = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            if (!string.IsNullOrWhiteSpace(desktopDir) && Directory.Exists(desktopDir))
            {
                CreateWindowsShortcut(
                    Path.Combine(desktopDir, "Iron Skies.lnk"),
                    targetPath: gameLauncher,
                    arguments: "",
                    workingDirectory: installDir,
                    description: "Launch Iron Skies WW2 Combat Flight Simulator",
                    iconPath: iconPath,
                    minimized: isCmdLauncher);
            }
        }

        if (options.RegisterUninstaller)
        {
            RegisterUninstallEntry(installDir, receipt.Version, installedSetupExe, iconPath);
        }

        return Task.CompletedTask;
    }

    public Task RemoveIntegrationAsync(string installDirectory, bool removeUserData, CancellationToken ct)
    {
        ct.ThrowIfCancellationRequested();

        // Remove Start Menu folder.
        try
        {
            string startDir = GetStartMenuFolder();
            if (Directory.Exists(startDir))
                Directory.Delete(startDir, recursive: true);
        }
        catch { }

        // Remove Desktop shortcut.
        try
        {
            string desktopDir = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            if (!string.IsNullOrWhiteSpace(desktopDir))
            {
                string link = Path.Combine(desktopDir, "Iron Skies.lnk");
                if (File.Exists(link))
                    File.Delete(link);
            }
        }
        catch { }

        // Remove HKCU Add/Remove Programs registration.
        try
        {
            Registry.CurrentUser.DeleteSubKeyTree(UninstallSubKeyPath, throwOnMissingSubKey: false);
        }
        catch { }

        // Only remove player settings & replays when explicitly requested.
        if (removeUserData)
        {
            string userData = GetUserDataDirectory();
            if (Directory.Exists(userData))
            {
                try { Directory.Delete(userData, recursive: true); } catch { }
            }
        }

        return Task.CompletedTask;
    }

    public static void LaunchGame(string installDir)
    {
        string exe = Path.Combine(installDir, "iron-skies.exe");
        string cmd = Path.Combine(installDir, "iron-skies.cmd");
        if (File.Exists(exe))
        {
            var psi = new ProcessStartInfo
            {
                FileName = exe,
                WorkingDirectory = installDir,
                UseShellExecute = false
            };
            psi.Environment["DOTNET_GCgen0size"] = "0x400000";
            Process.Start(psi);
        }
        else if (File.Exists(cmd))
        {
            Process.Start(new ProcessStartInfo
            {
                FileName = cmd,
                WorkingDirectory = installDir,
                UseShellExecute = true,
                WindowStyle = ProcessWindowStyle.Minimized
            });
        }
    }

    public static void ScheduleSelfDeleteAfterExit(string installDir, string selfExePath)
    {
        try
        {
            string cleanExe = Path.GetFullPath(selfExePath);
            string cleanDir = Path.GetFullPath(installDir);
            string cmdArgs = $"/C ping 127.0.0.1 -n 3 >NUL & del /F /Q \"{cleanExe}\" >NUL 2>&1 & rmdir /S /Q \"{cleanDir}\" >NUL 2>&1";
            Process.Start(new ProcessStartInfo
            {
                FileName = "cmd.exe",
                Arguments = cmdArgs,
                CreateNoWindow = true,
                UseShellExecute = false,
                WindowStyle = ProcessWindowStyle.Hidden
            });
        }
        catch
        {
            // Best-effort cleanup after process exits.
        }
    }

    private static string GetStartMenuFolder()
    {
        string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
        if (string.IsNullOrWhiteSpace(programs))
            programs = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Microsoft", "Windows", "Start Menu", "Programs");
        return Path.Combine(programs, "Iron Skies");
    }

    private static void ExtractEmbeddedIcon(string destPath)
    {
        using var stream = OpenEmbeddedIconStream();
        if (stream is null)
            return;
        using var fs = File.Create(destPath);
        stream.CopyTo(fs);
    }

    private static void RegisterUninstallEntry(string installDir, string version, string setupExe, string iconPath)
    {
        long totalBytes = InstallEngine.ComputeDirectorySize(installDir);
        int estimatedKb = (int)Math.Clamp(totalBytes / 1024L, 1, int.MaxValue);

        using var key = Registry.CurrentUser.CreateSubKey(UninstallSubKeyPath);
        key.SetValue("DisplayName", "Iron Skies", RegistryValueKind.String);
        key.SetValue("DisplayVersion", string.IsNullOrWhiteSpace(version) ? "1.4.0" : version, RegistryValueKind.String);
        key.SetValue("Publisher", "Iron Skies Project", RegistryValueKind.String);
        key.SetValue("URLInfoAbout", "https://github.com/popicka70/iron-skies", RegistryValueKind.String);
        key.SetValue("DisplayIcon", iconPath, RegistryValueKind.String);
        key.SetValue("InstallLocation", installDir, RegistryValueKind.String);
        key.SetValue("UninstallString", $"\"{setupExe}\" --uninstall --dir \"{installDir}\"", RegistryValueKind.String);
        key.SetValue("QuietUninstallString", $"\"{setupExe}\" --uninstall --silent --dir \"{installDir}\"", RegistryValueKind.String);
        key.SetValue("ModifyPath", $"\"{setupExe}\" --manage-packs --dir \"{installDir}\"", RegistryValueKind.String);
        key.SetValue("EstimatedSize", estimatedKb, RegistryValueKind.DWord);
        key.SetValue("NoModify", 0, RegistryValueKind.DWord);
        key.SetValue("NoRepair", 0, RegistryValueKind.DWord);
    }

    private static void CreateWindowsShortcut(
        string shortcutPath,
        string targetPath,
        string arguments,
        string workingDirectory,
        string description,
        string iconPath,
        bool minimized)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(shortcutPath))!);

        // Primary path: Windows Script Host COM automation (in-process, zero subprocess overhead).
        if (TryCreateShortcutViaWsh(shortcutPath, targetPath, arguments, workingDirectory, description, iconPath, minimized))
            return;

        // Fallback: PowerShell WScript.Shell one-liner if COM ProgID lookup fails in minimal environments.
        TryCreateShortcutViaPowerShell(shortcutPath, targetPath, arguments, workingDirectory, description, iconPath, minimized);
    }

    private static bool TryCreateShortcutViaWsh(
        string shortcutPath,
        string targetPath,
        string arguments,
        string workingDirectory,
        string description,
        string iconPath,
        bool minimized)
    {
        try
        {
            var shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType is null)
                return false;

            object? shell = Activator.CreateInstance(shellType);
            if (shell is null)
                return false;

            object? link = shellType.InvokeMember(
                "CreateShortcut",
                BindingFlags.InvokeMethod,
                binder: null,
                target: shell,
                args: [shortcutPath]);
            if (link is null)
                return false;

            var linkType = link.GetType();
            SetComProp(linkType, link, "TargetPath", targetPath);
            SetComProp(linkType, link, "Arguments", arguments);
            SetComProp(linkType, link, "WorkingDirectory", workingDirectory);
            SetComProp(linkType, link, "Description", description);
            if (File.Exists(iconPath))
                SetComProp(linkType, link, "IconLocation", $"{iconPath},0");
            // 7 = Minimized (hides brief cmd.exe flash when launching iron-skies.cmd), 1 = Normal.
            SetComProp(linkType, link, "WindowStyle", minimized ? 7 : 1);

            linkType.InvokeMember("Save", BindingFlags.InvokeMethod, null, link, null);
            return File.Exists(shortcutPath);
        }
        catch
        {
            return false;
        }
    }

    private static void SetComProp(Type t, object target, string name, object value)
    {
        t.InvokeMember(name, BindingFlags.SetProperty, null, target, [value]);
    }

    private static void TryCreateShortcutViaPowerShell(
        string shortcutPath,
        string targetPath,
        string arguments,
        string workingDirectory,
        string description,
        string iconPath,
        bool minimized)
    {
        try
        {
            static string Esc(string s) => s.Replace("'", "''");
            int style = minimized ? 7 : 1;
            string script =
                $"$ws = New-Object -ComObject WScript.Shell; " +
                $"$s = $ws.CreateShortcut('{Esc(shortcutPath)}'); " +
                $"$s.TargetPath = '{Esc(targetPath)}'; " +
                $"$s.Arguments = '{Esc(arguments)}'; " +
                $"$s.WorkingDirectory = '{Esc(workingDirectory)}'; " +
                $"$s.Description = '{Esc(description)}'; " +
                $"$s.IconLocation = '{Esc(iconPath)},0'; " +
                $"$s.WindowStyle = {style}; " +
                $"$s.Save();";

            using var proc = Process.Start(new ProcessStartInfo
            {
                FileName = "powershell.exe",
                Arguments = $"-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command \"{script}\"",
                CreateNoWindow = true,
                UseShellExecute = false
            });
            proc?.WaitForExit(10000);
        }
        catch
        {
            // Non-fatal if shell shortcut creation is unavailable.
        }
    }
}
