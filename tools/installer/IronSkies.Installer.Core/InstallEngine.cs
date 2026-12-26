using System.Text.Json;

namespace IronSkies.Installer.Core;

public sealed class InstallEngine
{
    private readonly ResumableDownloader _downloader;
    private readonly ReleaseMetadataResolver _resolver;

    public InstallEngine(ResumableDownloader downloader)
    {
        _downloader = downloader;
        _resolver = new ReleaseMetadataResolver(downloader);
    }

    public ReleaseMetadataResolver Resolver => _resolver;

    public static ExistingInstallState InspectExistingInstall(string targetDir)
    {
        if (string.IsNullOrWhiteSpace(targetDir))
            return new ExistingInstallState { IsInstalled = false };

        string fullDir = Path.GetFullPath(targetDir);
        string receiptPath = Path.Combine(fullDir, InstallerConstants.ReceiptFileName);
        InstallReceipt? receipt = null;
        if (File.Exists(receiptPath))
        {
            try
            {
                receipt = JsonSerializer.Deserialize<InstallReceipt>(File.ReadAllText(receiptPath), JsonOptions);
            }
            catch
            {
                receipt = null;
            }
        }

        bool hasExe = File.Exists(Path.Combine(fullDir, "iron-skies.exe"))
                      || File.Exists(Path.Combine(fullDir, "iron-skies.x86_64"))
                      || File.Exists(Path.Combine(fullDir, "iron-skies-server.x86_64"));

        string packsDir = Path.Combine(fullDir, "packs");
        int packCount = Directory.Exists(packsDir)
            ? Directory.GetFiles(packsDir, "*.pck").Length
            : 0;

        bool isInstalled = receipt is not null || hasExe;
        return new ExistingInstallState
        {
            IsInstalled = isInstalled,
            InstallDirectory = fullDir,
            InstalledVersion = receipt?.Version,
            InstalledTag = receipt?.Tag,
            InstalledEdition = receipt is not null ? InstallerConstants.ParseEdition(receipt.Edition) : (packCount > 0 ? InstallEdition.Full : (hasExe ? InstallEdition.Starter : null)),
            ExistingPackCount = packCount,
            Receipt = receipt,
            HasExecutable = hasExe
        };
    }

    public static DiskSpaceAssessment AssessDiskSpace(
        string targetDir,
        ReleaseDescriptor? release,
        WorldPacksManifest? manifest,
        InstallEdition edition,
        bool includeBaseApp,
        long safetyHeadroomBytes = InstallerConstants.SafetyDiskHeadroomBytes)
    {
        string driveRoot = ResolveDriveRoot(targetDir);
        long availableBytes = GetAvailableFreeSpace(driveRoot);

        long downloadBytes = 0;
        long requiredBytes = safetyHeadroomBytes;

        if (includeBaseApp)
        {
            long archiveDl = release is { ArchiveSize: > 0 }
                ? release.ArchiveSize
                : InstallerConstants.MinAppDownloadBytesEstimate;
            long extractExtra = release is { ArchiveSize: > 0 }
                ? Math.Max(archiveDl, archiveDl + 64L * 1024 * 1024)
                : InstallerConstants.AppExtractedOverheadBytes;
            downloadBytes += archiveDl;
            requiredBytes += archiveDl + extractExtra;
        }

        if (manifest is not null && edition != InstallEdition.Starter)
        {
            string packsDir = Path.Combine(targetDir, "packs");
            var selected = manifest.SelectForEdition(edition);
            long maxTempPackBytes = 0;
            foreach (var pack in selected)
            {
                string existing = Path.Combine(packsDir, pack.PckFile);
                bool alreadyPresentSizeMatch = File.Exists(existing) && new FileInfo(existing).Length == pack.PckBytes;
                if (alreadyPresentSizeMatch)
                    continue;

                downloadBytes += pack.DownloadBytes;
                requiredBytes += pack.PckBytes;
                if (pack.DownloadBytes > maxTempPackBytes)
                    maxTempPackBytes = pack.DownloadBytes;
            }
            // Temporary room for one downloaded compressed .part while decompressing.
            requiredBytes += maxTempPackBytes;
        }

        return new DiskSpaceAssessment(
            driveRoot,
            availableBytes,
            requiredBytes,
            downloadBytes,
            availableBytes >= requiredBytes);
    }

    public async Task<InstallResult> RunInstallAsync(
        InstallOptions options,
        IInstallPlatformIntegration platform,
        IProgress<InstallProgress>? progress,
        CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(options.TargetDirectory))
            throw new ArgumentException("TargetDirectory must not be empty.", nameof(options));

        string targetDir = Path.GetFullPath(options.TargetDirectory);
        Directory.CreateDirectory(targetDir);

        progress?.Report(new InstallProgress(
            InstallPhase.Checking,
            "Checking latest Iron Skies release...",
            $"Repository: {options.Repo}",
            0.02,
            0.0));

        var existing = InspectExistingInstall(targetDir);
        bool skipBaseApp = options.Action == InstallAction.ManagePacks
                           && existing.HasExecutable
                           && File.Exists(Path.Combine(targetDir, "world-packs.json"));

        ReleaseDescriptor? release = null;
        if (!skipBaseApp || string.IsNullOrWhiteSpace(options.WorldSourceDirectory))
        {
            release = await _resolver.ResolveReleaseAsync(options, ct);
        }

        WorldPacksManifest? manifest = null;
        string installedManifestPath = Path.Combine(targetDir, "world-packs.json");
        if (!string.IsNullOrWhiteSpace(options.WorldSourceDirectory)
            && File.Exists(Path.Combine(options.WorldSourceDirectory!, "world-packs.json")))
        {
            manifest = ReleaseMetadataResolver.ParseWorldPacksManifest(
                await File.ReadAllTextAsync(Path.Combine(options.WorldSourceDirectory!, "world-packs.json"), ct));
        }
        else if (release is not null)
        {
            manifest = await _resolver.LoadWorldPacksManifestAsync(release, options, installedManifestPath, ct);
        }
        else if (File.Exists(installedManifestPath))
        {
            manifest = ReleaseMetadataResolver.ParseWorldPacksManifest(await File.ReadAllTextAsync(installedManifestPath, ct));
        }

        // Preflight disk space check.
        var diskCheck = AssessDiskSpace(targetDir, release, manifest, options.Edition, includeBaseApp: !skipBaseApp);
        if (!diskCheck.HasEnoughSpace)
            throw new InsufficientDiskSpaceException(diskCheck);

        bool hasPacks = options.Edition != InstallEdition.Starter && manifest is not null && manifest.SelectForEdition(options.Edition).Count > 0;
        double appSpan = skipBaseApp ? 0.0 : (hasPacks ? 0.15 : 0.88);
        double packsStart = 0.04 + appSpan;
        double packsSpan = hasPacks ? (0.93 - packsStart) : 0.0;

        string version = release?.Version ?? existing.InstalledVersion ?? "1.3.2";
        string tag = release?.Tag ?? existing.InstalledTag ?? InstallerConstants.DefaultFallbackTag;

        if (!skipBaseApp && release is not null)
        {
            string stagingDir = Path.Combine(targetDir, ".installer-cache");
            Directory.CreateDirectory(stagingDir);
            string archivePartPath = Path.Combine(stagingDir, release.ArchiveAssetName + ".part");

            try
            {
                if (!string.IsNullOrWhiteSpace(release.LocalSourceDirectory))
                {
                    string localArchive = Path.Combine(release.LocalSourceDirectory!, release.ArchiveAssetName);
                    progress?.Report(new InstallProgress(
                        InstallPhase.DownloadingApp,
                        $"Reading {release.ArchiveAssetName}...",
                        localArchive,
                        0.06,
                        0.5));
                    File.Copy(localArchive, archivePartPath, overwrite: true);
                }
                else
                {
                    var dlProgress = new Progress<TransferProgress>(tp =>
                    {
                        double itemFrac = tp.TotalBytes > 0 ? Math.Clamp((double)tp.BytesTransferred / tp.TotalBytes, 0, 1) : 0;
                        double overallFrac = 0.04 + appSpan * 0.65 * itemFrac;
                        progress?.Report(new InstallProgress(
                            InstallPhase.DownloadingApp,
                            $"Downloading Iron Skies {release.Version}...",
                            $"{release.ArchiveAssetName} ({InstallerConstants.FormatBytes(tp.BytesTransferred)} / {InstallerConstants.FormatBytes(tp.TotalBytes)})",
                            overallFrac,
                            itemFrac,
                            tp.BytesPerSecond,
                            tp.EtaSeconds));
                    });

                    bool ok = await _downloader.DownloadFileAsync(
                        release.ArchiveDownloadUrl,
                        archivePartPath,
                        release.ArchiveSize,
                        options.GitHubToken,
                        release.ArchiveApiUrl,
                        release.Repo,
                        release.Tag,
                        release.ArchiveAssetName,
                        dlProgress,
                        ct);

                    if (!ok)
                    {
                        throw new AuthRequiredException(
                            release.Repo,
                            release.Tag,
                            $"Could not download '{release.ArchiveAssetName}'. If the repository is private, provide a GitHub token or sign in with `gh auth login`.");
                    }
                }

                // Verify SHA-256 of app archive when SHA256SUMS was available.
                if (!string.IsNullOrWhiteSpace(release.ArchiveSha256))
                {
                    progress?.Report(new InstallProgress(
                        InstallPhase.VerifyingApp,
                        "Verifying download integrity (SHA-256)...",
                        release.ArchiveAssetName,
                        0.04 + appSpan * 0.72,
                        0.5));

                    string gotSha = await ArchiveAndPackInstaller.ComputeSha256Async(archivePartPath, ct);
                    if (!string.Equals(gotSha, release.ArchiveSha256, StringComparison.OrdinalIgnoreCase))
                    {
                        File.Delete(archivePartPath);
                        throw new InvalidDataException(
                            $"SHA-256 mismatch for '{release.ArchiveAssetName}': expected {release.ArchiveSha256}, got {gotSha}.");
                    }
                }

                // Extract base application archive.
                progress?.Report(new InstallProgress(
                    InstallPhase.ExtractingApp,
                    $"Extracting Iron Skies {release.Version}...",
                    targetDir,
                    0.04 + appSpan * 0.78,
                    0.0));

                await ArchiveAndPackInstaller.ExtractZipSafelyAsync(
                    archivePartPath,
                    targetDir,
                    (frac, relFile) =>
                    {
                        progress?.Report(new InstallProgress(
                            InstallPhase.ExtractingApp,
                            $"Extracting Iron Skies {release.Version}...",
                            relFile,
                            0.04 + appSpan * (0.78 + 0.22 * frac),
                            frac));
                    },
                    ct);

                // Refresh manifest from newly extracted directory if we didn't have one yet.
                if (manifest is null && File.Exists(installedManifestPath))
                {
                    manifest = ReleaseMetadataResolver.ParseWorldPacksManifest(
                        await File.ReadAllTextAsync(installedManifestPath, ct));
                }

                if (File.Exists(archivePartPath))
                    File.Delete(archivePartPath);
            }
            finally
            {
                try
                {
                    if (Directory.Exists(stagingDir) && !Directory.EnumerateFileSystemEntries(stagingDir).Any())
                        Directory.Delete(stagingDir);
                }
                catch
                {
                    // Keep .part inside .installer-cache on failure/cancel so next run resumes!
                }
            }
        }

        // Recompute pack span if manifest just became available after extraction.
        int packsInstalled = 0;
        int packsSkipped = 0;
        var installedPackFiles = new List<string>();
        string? worldPackTag = manifest?.Release.Tag;

        if (options.Edition != InstallEdition.Starter && manifest is not null)
        {
            string packsDir = Path.Combine(targetDir, "packs");
            (packsInstalled, packsSkipped) = await ArchiveAndPackInstaller.InstallWorldPacksAsync(
                manifest,
                options,
                packsDir,
                _downloader,
                _resolver,
                progress,
                packsStart,
                packsSpan > 0 ? packsSpan : 0.75,
                ct);

            installedPackFiles = manifest.SelectForEdition(options.Edition).Select(p => p.PckFile).ToList();
        }
        else if (Directory.Exists(Path.Combine(targetDir, "packs")))
        {
            installedPackFiles = Directory.GetFiles(Path.Combine(targetDir, "packs"), "*.pck")
                .Select(Path.GetFileName)
                .Where(n => !string.IsNullOrWhiteSpace(n))
                .Cast<string>()
                .OrderBy(n => n, StringComparer.Ordinal)
                .ToList();
        }

        // Write installation receipt.
        var effectiveEdition = installedPackFiles.Count > 0 && manifest is not null &&
                               installedPackFiles.Count >= manifest.SelectForEdition(InstallEdition.Full).Count
            ? InstallEdition.Full
            : options.Edition;

        var receipt = new InstallReceipt
        {
            SchemaVersion = 1,
            Version = version,
            Tag = tag,
            Platform = options.Platform,
            Edition = InstallerConstants.EditionToKey(effectiveEdition),
            InstalledUtc = DateTime.UtcNow.ToString("O"),
            WorldPackTag = worldPackTag,
            InstalledPacks = installedPackFiles,
            DesktopShortcut = options.CreateDesktopShortcut,
            StartMenuShortcuts = options.CreateStartMenuShortcuts
        };

        await WriteReceiptAsync(targetDir, receipt, ct);

        progress?.Report(new InstallProgress(
            InstallPhase.Integrating,
            "Creating shortcuts and finishing setup...",
            targetDir,
            0.96,
            0.5));

        await platform.ApplyIntegrationAsync(options, receipt, ct);

        long totalInstalledBytes = ComputeDirectorySize(targetDir);

        progress?.Report(new InstallProgress(
            InstallPhase.Completed,
            $"Iron Skies {version} is ready to fly!",
            targetDir,
            1.0,
            1.0));

        return new InstallResult(
            targetDir,
            version,
            tag,
            effectiveEdition,
            packsInstalled,
            packsSkipped,
            totalInstalledBytes);
    }

    public async Task<bool> RunUninstallAsync(
        string targetDir,
        bool removeUserData,
        string? runningSelfExecutablePath,
        IInstallPlatformIntegration platform,
        IProgress<InstallProgress>? progress,
        CancellationToken ct)
    {
        string fullDir = Path.GetFullPath(targetDir);
        progress?.Report(new InstallProgress(
            InstallPhase.Uninstalling,
            "Removing shortcuts and registration...",
            fullDir,
            0.2,
            0.2));

        await platform.RemoveIntegrationAsync(fullDir, removeUserData, ct);

        progress?.Report(new InstallProgress(
            InstallPhase.Uninstalling,
            "Removing game files...",
            fullDir,
            0.5,
            0.5));

        bool deferredSelfDelete = false;
        string? canonicalSelf = string.IsNullOrWhiteSpace(runningSelfExecutablePath)
            ? null
            : Path.GetFullPath(runningSelfExecutablePath);

        if (Directory.Exists(fullDir))
        {
            var comparison = OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;
            bool selfInsideTarget = canonicalSelf is not null
                                    && canonicalSelf.StartsWith(fullDir + Path.DirectorySeparatorChar, comparison);

            if (!selfInsideTarget)
            {
                Directory.Delete(fullDir, recursive: true);
            }
            else
            {
                deferredSelfDelete = true;
                DeleteDirectoryContentsExcept(fullDir, canonicalSelf!, comparison, ct);
            }
        }

        progress?.Report(new InstallProgress(
            InstallPhase.Completed,
            removeUserData
                ? "Iron Skies and saved player data have been uninstalled."
                : "Iron Skies has been uninstalled (your settings and replays were kept).",
            fullDir,
            1.0,
            1.0));

        return deferredSelfDelete;
    }

    public static async Task WriteReceiptAsync(string targetDir, InstallReceipt receipt, CancellationToken ct)
    {
        string receiptPath = Path.Combine(targetDir, InstallerConstants.ReceiptFileName);
        string tmpPath = receiptPath + ".tmp";
        string json = JsonSerializer.Serialize(receipt, PrettyJsonOptions);
        await File.WriteAllTextAsync(tmpPath, json, ct);
        File.Move(tmpPath, receiptPath, overwrite: true);
    }

    public static long ComputeDirectorySize(string directory)
    {
        if (!Directory.Exists(directory))
            return 0;
        long total = 0;
        foreach (var file in Directory.EnumerateFiles(directory, "*", SearchOption.AllDirectories))
        {
            try { total += new FileInfo(file).Length; } catch { }
        }
        return total;
    }

    public static string ResolveDriveRoot(string path)
    {
        string cur = Path.GetFullPath(path);
        while (!string.IsNullOrEmpty(cur) && !Directory.Exists(cur))
        {
            string? parent = Path.GetDirectoryName(cur);
            if (string.IsNullOrEmpty(parent) || parent == cur)
                break;
            cur = parent;
        }
        string? root = Path.GetPathRoot(cur);
        return string.IsNullOrEmpty(root) ? cur : root;
    }

    public static long GetAvailableFreeSpace(string driveRoot)
    {
        try
        {
            var drive = new DriveInfo(driveRoot);
            return drive.AvailableFreeSpace;
        }
        catch
        {
            return long.MaxValue;
        }
    }

    private static void DeleteDirectoryContentsExcept(
        string directory,
        string keepFileFullPath,
        StringComparison comparison,
        CancellationToken ct)
    {
        foreach (var file in Directory.EnumerateFiles(directory))
        {
            ct.ThrowIfCancellationRequested();
            if (string.Equals(Path.GetFullPath(file), keepFileFullPath, comparison))
                continue;
            try { File.Delete(file); } catch { }
        }

        foreach (var sub in Directory.EnumerateDirectories(directory))
        {
            ct.ThrowIfCancellationRequested();
            string subFull = Path.GetFullPath(sub);
            if (keepFileFullPath.StartsWith(subFull + Path.DirectorySeparatorChar, comparison))
            {
                DeleteDirectoryContentsExcept(subFull, keepFileFullPath, comparison, ct);
            }
            else
            {
                try { Directory.Delete(subFull, recursive: true); } catch { }
            }
        }
    }

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true
    };

    private static readonly JsonSerializerOptions PrettyJsonOptions = new()
    {
        WriteIndented = true
    };
}
