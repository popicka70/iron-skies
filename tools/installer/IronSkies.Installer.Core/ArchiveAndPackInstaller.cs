using System.IO.Compression;
using System.Security.Cryptography;

namespace IronSkies.Installer.Core;

public static class ArchiveAndPackInstaller
{
    private const int HashBufferSize = 1024 * 1024;

    public static async Task<string> ComputeSha256Async(string filePath, CancellationToken ct)
    {
        using var sha = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        await using var stream = new FileStream(
            filePath,
            FileMode.Open,
            FileAccess.Read,
            FileShare.Read,
            HashBufferSize,
            useAsync: true);

        var buffer = new byte[HashBufferSize];
        while (true)
        {
            int read = await stream.ReadAsync(buffer.AsMemory(0, buffer.Length), ct);
            if (read == 0)
                break;
            sha.AppendData(buffer, 0, read);
        }
        return Convert.ToHexString(sha.GetHashAndReset()).ToLowerInvariant();
    }

    public static async Task ExtractZipSafelyAsync(
        string zipPath,
        string destinationDir,
        Action<double, string>? onProgress,
        CancellationToken ct)
    {
        Directory.CreateDirectory(destinationDir);
        string canonicalRoot = EnsureTrailingSeparator(Path.GetFullPath(destinationDir));

        using var archive = ZipFile.OpenRead(zipPath);
        string? commonPrefix = DetectSingleTopLevelPrefix(archive.Entries);

        // If archive contains a data_IronSkies.Game_* runtime directory, clear the previous copy
        // first so stale DLLs from older releases never linger, while leaving packs/ intact.
        var runtimeDirs = archive.Entries
            .Select(e => StripPrefix(NormalizeZipPath(e.FullName), commonPrefix))
            .Where(p => !string.IsNullOrEmpty(p))
            .Select(p => p.Split('/')[0])
            .Where(top => top.StartsWith("data_IronSkies.Game_", StringComparison.OrdinalIgnoreCase))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToList();

        foreach (var rtDir in runtimeDirs)
        {
            string existingRt = Path.Combine(destinationDir, rtDir);
            if (Directory.Exists(existingRt))
                Directory.Delete(existingRt, recursive: true);
        }

        long totalBytes = archive.Entries.Sum(e => Math.Max(0L, e.Length));
        long extractedBytes = 0;
        var buffer = new byte[HashBufferSize];
        int entryIndex = 0;
        int entryCount = archive.Entries.Count;

        foreach (var entry in archive.Entries)
        {
            ct.ThrowIfCancellationRequested();
            entryIndex++;

            string rawNormalized = NormalizeZipPath(entry.FullName);
            if (string.IsNullOrEmpty(rawNormalized))
                continue;

            string rel = StripPrefix(rawNormalized, commonPrefix);
            if (string.IsNullOrEmpty(rel))
                continue;

            ValidateRelativeArchivePath(rel);

            bool isDir = entry.FullName.EndsWith('/') || entry.FullName.EndsWith('\\');
            string destFullPath = Path.GetFullPath(Path.Combine(destinationDir, rel.Replace('/', Path.DirectorySeparatorChar)));

            if (!destFullPath.StartsWith(canonicalRoot, OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal))
            {
                throw new InvalidDataException($"Archive entry '{entry.FullName}' escapes the destination directory.");
            }

            if (isDir)
            {
                Directory.CreateDirectory(destFullPath);
                continue;
            }

            Directory.CreateDirectory(Path.GetDirectoryName(destFullPath)!);
            await using (var src = entry.Open())
            await using (var dst = new FileStream(destFullPath, FileMode.Create, FileAccess.Write, FileShare.None, HashBufferSize, useAsync: true))
            {
                while (true)
                {
                    int read = await src.ReadAsync(buffer.AsMemory(0, buffer.Length), ct);
                    if (read == 0)
                        break;
                    await dst.WriteAsync(buffer.AsMemory(0, read), ct);
                    extractedBytes += read;
                }
            }

            double frac = totalBytes > 0
                ? Math.Clamp((double)extractedBytes / totalBytes, 0, 1)
                : Math.Clamp((double)entryIndex / Math.Max(1, entryCount), 0, 1);
            onProgress?.Invoke(frac, rel);
        }
    }

    public static async Task<(int Installed, int Skipped)> InstallWorldPacksAsync(
        WorldPacksManifest manifest,
        InstallOptions options,
        string packsDir,
        ResumableDownloader downloader,
        ReleaseMetadataResolver resolver,
        IProgress<InstallProgress>? progress,
        double overallStartFraction,
        double overallSpanFraction,
        CancellationToken ct)
    {
        var selected = manifest.SelectForEdition(options.Edition);
        if (selected.Count == 0)
            return (0, 0);

        Directory.CreateDirectory(packsDir);

        string worldRepo = string.IsNullOrWhiteSpace(manifest.Release.Repo)
            ? options.Repo
            : manifest.Release.Repo;

        // Pre-fetch GitHub API asset URLs per world tag if a token was supplied (needed for private repos).
        var apiAssetsByTag = new Dictionary<string, Dictionary<string, ReleaseAssetInfo>>(StringComparer.Ordinal);
        if (!string.IsNullOrWhiteSpace(options.GitHubToken) && string.IsNullOrWhiteSpace(options.WorldSourceDirectory))
        {
            foreach (var tag in selected.Select(p => p.Tag).Where(t => !string.IsNullOrWhiteSpace(t)).Distinct(StringComparer.Ordinal))
            {
                var map = await resolver.ResolveWorldTagAssetApiUrlsAsync(worldRepo, tag, options.GitHubToken, ct);
                apiAssetsByTag[tag] = map;
            }
        }

        long totalWorkBytes = Math.Max(1L, selected.Sum(p => Math.Max(1L, p.DownloadBytes)));
        long completedWorkBytes = 0;
        int installedCount = 0;
        int skippedCount = 0;

        for (int i = 0; i < selected.Count; i++)
        {
            ct.ThrowIfCancellationRequested();
            var pack = selected[i];
            int idx = i + 1;
            string pckPath = Path.Combine(packsDir, pack.PckFile);

            // Skip packs already installed and SHA-256 verified.
            if (!options.ForceReinstallPacks
                && File.Exists(pckPath)
                && new FileInfo(pckPath).Length == pack.PckBytes)
            {
                string existingHash = await ComputeSha256Async(pckPath, ct);
                if (string.Equals(existingHash, pack.PckSha256, StringComparison.OrdinalIgnoreCase))
                {
                    skippedCount++;
                    completedWorkBytes += Math.Max(1L, pack.DownloadBytes);
                    double doneFrac = overallStartFraction + overallSpanFraction * Math.Clamp((double)completedWorkBytes / totalWorkBytes, 0, 1);
                    progress?.Report(new InstallProgress(
                        InstallPhase.DownloadingPacks,
                        $"World pack {idx} of {selected.Count} already up to date",
                        $"{pack.PckFile} ({InstallerConstants.FormatBytes(pack.PckBytes)})",
                        doneFrac,
                        1.0,
                        CurrentPackIndex: idx,
                        TotalPackCount: selected.Count));
                    continue;
                }
            }

            string compression = string.IsNullOrWhiteSpace(pack.Compression) ? "none" : pack.Compression.Trim().ToLowerInvariant();
            string expectedDownloadSha = pack.DownloadSha256;
            long expectedDownloadBytes = pack.DownloadBytes;
            string partPath = Path.Combine(packsDir, $".{pack.Asset}.part");

            if (!string.IsNullOrWhiteSpace(options.WorldSourceDirectory))
            {
                string srcAsset = Path.Combine(options.WorldSourceDirectory!, pack.Asset);
                string srcPck = Path.Combine(options.WorldSourceDirectory!, pack.PckFile);
                if (File.Exists(srcAsset))
                {
                    await CopyFileWithProgressAsync(srcAsset, partPath, ct);
                }
                else if (File.Exists(srcPck))
                {
                    await CopyFileWithProgressAsync(srcPck, partPath, ct);
                    compression = "none";
                    expectedDownloadSha = pack.PckSha256;
                    expectedDownloadBytes = pack.PckBytes;
                }
                else
                {
                    throw new FileNotFoundException($"World pack asset '{pack.Asset}' not found in '{options.WorldSourceDirectory}'.");
                }
            }
            else
            {
                bool alreadyDownloaded = false;
                if (File.Exists(partPath) && new FileInfo(partPath).Length == expectedDownloadBytes)
                {
                    string partSha = await ComputeSha256Async(partPath, ct);
                    alreadyDownloaded = string.Equals(partSha, expectedDownloadSha, StringComparison.OrdinalIgnoreCase);
                }

                if (!alreadyDownloaded)
                {
                    string? apiAssetUrl = null;
                    if (!string.IsNullOrWhiteSpace(pack.Tag)
                        && apiAssetsByTag.TryGetValue(pack.Tag, out var tagAssets)
                        && tagAssets.TryGetValue(pack.Asset, out var assetInfo))
                    {
                        apiAssetUrl = assetInfo.ApiUrl;
                    }

                    var dlProgress = new Progress<TransferProgress>(tp =>
                    {
                        double itemFrac = tp.TotalBytes > 0 ? Math.Clamp((double)tp.BytesTransferred / tp.TotalBytes, 0, 1) : 0;
                        double packContribution = itemFrac * Math.Max(1L, pack.DownloadBytes);
                        double overallFrac = overallStartFraction + overallSpanFraction * Math.Clamp((completedWorkBytes + packContribution) / totalWorkBytes, 0, 1);

                        // Compute overall ETA across remaining packs using current transfer rate.
                        double? totalEta = null;
                        if (tp.BytesPerSecond > 1024)
                        {
                            long remainingBytes = Math.Max(0L, totalWorkBytes - completedWorkBytes - tp.BytesTransferred);
                            totalEta = remainingBytes / tp.BytesPerSecond;
                        }

                        progress?.Report(new InstallProgress(
                            InstallPhase.DownloadingPacks,
                            $"Downloading world pack {idx} of {selected.Count}",
                            $"{pack.Description} ({InstallerConstants.FormatBytes(tp.BytesTransferred)} / {InstallerConstants.FormatBytes(tp.TotalBytes)})",
                            overallFrac,
                            itemFrac,
                            tp.BytesPerSecond,
                            totalEta,
                            idx,
                            selected.Count));
                    });

                    bool ok = await downloader.DownloadFileAsync(
                        pack.Url,
                        partPath,
                        expectedDownloadBytes,
                        options.GitHubToken,
                        apiAssetUrl,
                        worldRepo,
                        string.IsNullOrWhiteSpace(pack.Tag) ? manifest.Release.Tag : pack.Tag,
                        pack.Asset,
                        dlProgress,
                        ct);

                    if (!ok)
                    {
                        throw new AuthRequiredException(
                            worldRepo,
                            pack.Tag,
                            $"Could not download world pack '{pack.Asset}'. If the repository is private, provide a GitHub token or sign in with `gh auth login`.");
                    }
                }
            }

            // Verify downloaded asset SHA-256.
            string gotDlSha = await ComputeSha256Async(partPath, ct);
            if (!string.Equals(gotDlSha, expectedDownloadSha, StringComparison.OrdinalIgnoreCase))
            {
                TryDeleteFile(partPath);
                throw new InvalidDataException(
                    $"Checksum mismatch for '{pack.Asset}': expected {expectedDownloadSha}, got {gotDlSha}.");
            }

            string tmpPck = Path.Combine(packsDir, $".{pack.PckFile}.tmp");
            try
            {
                string gotPckSha;
                if (compression == "gzip")
                {
                    double overallAtDecomp = overallStartFraction + overallSpanFraction * Math.Clamp((completedWorkBytes + pack.DownloadBytes * 0.92) / totalWorkBytes, 0, 1);
                    progress?.Report(new InstallProgress(
                        InstallPhase.DecompressingPack,
                        $"Unpacking world pack {idx} of {selected.Count}",
                        $"{pack.PckFile} ({InstallerConstants.FormatBytes(pack.PckBytes)})",
                        overallAtDecomp,
                        0.0,
                        CurrentPackIndex: idx,
                        TotalPackCount: selected.Count));

                    gotPckSha = await DecompressGzipAndHashAsync(partPath, tmpPck, pack.PckBytes, frac =>
                    {
                        progress?.Report(new InstallProgress(
                            InstallPhase.DecompressingPack,
                            $"Unpacking world pack {idx} of {selected.Count}",
                            $"{pack.PckFile} ({(int)(frac * 100)}%)",
                            overallAtDecomp,
                            frac,
                            CurrentPackIndex: idx,
                            TotalPackCount: selected.Count));
                    }, ct);

                    TryDeleteFile(partPath);
                }
                else if (compression == "none")
                {
                    File.Move(partPath, tmpPck, overwrite: true);
                    gotPckSha = gotDlSha;
                }
                else
                {
                    throw new NotSupportedException($"Unsupported pack compression '{compression}' for {pack.Asset}.");
                }

                if (!string.Equals(gotPckSha, pack.PckSha256, StringComparison.OrdinalIgnoreCase))
                {
                    throw new InvalidDataException(
                        $"Unpacked checksum mismatch for '{pack.PckFile}': expected {pack.PckSha256}, got {gotPckSha}.");
                }

                File.Move(tmpPck, pckPath, overwrite: true);
                installedCount++;
            }
            finally
            {
                TryDeleteFile(tmpPck);
            }

            completedWorkBytes += Math.Max(1L, pack.DownloadBytes);
            double afterFrac = overallStartFraction + overallSpanFraction * Math.Clamp((double)completedWorkBytes / totalWorkBytes, 0, 1);
            progress?.Report(new InstallProgress(
                InstallPhase.DownloadingPacks,
                $"Installed world pack {idx} of {selected.Count}",
                $"{pack.PckFile} ({InstallerConstants.FormatBytes(pack.PckBytes)})",
                afterFrac,
                1.0,
                CurrentPackIndex: idx,
                TotalPackCount: selected.Count));
        }

        return (installedCount, skippedCount);
    }

    public static async Task<PackVerificationResult> VerifyInstalledPacksAsync(
        WorldPacksManifest manifest,
        InstallEdition edition,
        string packsDir,
        CancellationToken ct)
    {
        var selected = manifest.SelectForEdition(edition);
        var missing = new List<string>();
        var corrupt = new List<string>();
        int verified = 0;

        foreach (var pack in selected)
        {
            ct.ThrowIfCancellationRequested();
            string path = Path.Combine(packsDir, pack.PckFile);
            if (!File.Exists(path))
            {
                missing.Add(pack.PckFile);
                continue;
            }

            if (new FileInfo(path).Length != pack.PckBytes)
            {
                corrupt.Add(pack.PckFile);
                continue;
            }

            string sha = await ComputeSha256Async(path, ct);
            if (!string.Equals(sha, pack.PckSha256, StringComparison.OrdinalIgnoreCase))
                corrupt.Add(pack.PckFile);
            else
                verified++;
        }

        return new PackVerificationResult(selected.Count, verified, missing, corrupt);
    }

    private static async Task<string> DecompressGzipAndHashAsync(
        string gzipPath,
        string destPath,
        long expectedUncompressedBytes,
        Action<double>? onProgress,
        CancellationToken ct)
    {
        using var sha = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        await using var src = new FileStream(gzipPath, FileMode.Open, FileAccess.Read, FileShare.Read, HashBufferSize, useAsync: true);
        await using var gz = new GZipStream(src, CompressionMode.Decompress);
        await using var dst = new FileStream(destPath, FileMode.Create, FileAccess.Write, FileShare.None, HashBufferSize, useAsync: true);

        var buffer = new byte[HashBufferSize];
        long written = 0;
        long nextReportBytes = 0;

        while (true)
        {
            int read = await gz.ReadAsync(buffer.AsMemory(0, buffer.Length), ct);
            if (read == 0)
                break;
            await dst.WriteAsync(buffer.AsMemory(0, read), ct);
            sha.AppendData(buffer, 0, read);
            written += read;

            if (expectedUncompressedBytes > 0 && written >= nextReportBytes)
            {
                onProgress?.Invoke(Math.Clamp((double)written / expectedUncompressedBytes, 0, 1));
                nextReportBytes = written + 16L * 1024 * 1024;
            }
        }

        await dst.FlushAsync(ct);
        onProgress?.Invoke(1.0);
        return Convert.ToHexString(sha.GetHashAndReset()).ToLowerInvariant();
    }

    private static async Task CopyFileWithProgressAsync(string srcPath, string dstPath, CancellationToken ct)
    {
        await using var src = new FileStream(srcPath, FileMode.Open, FileAccess.Read, FileShare.Read, HashBufferSize, useAsync: true);
        await using var dst = new FileStream(dstPath, FileMode.Create, FileAccess.Write, FileShare.None, HashBufferSize, useAsync: true);
        await src.CopyToAsync(dst, HashBufferSize, ct);
    }

    private static string? DetectSingleTopLevelPrefix(IReadOnlyCollection<ZipArchiveEntry> entries)
    {
        string? singleTop = null;
        foreach (var entry in entries)
        {
            string norm = NormalizeZipPath(entry.FullName);
            if (string.IsNullOrEmpty(norm))
                continue;
            int slash = norm.IndexOf('/');
            if (slash <= 0)
                return null; // File at root — no shared top-level wrapper folder.
            string top = norm[..slash];
            if (singleTop is null)
                singleTop = top;
            else if (!string.Equals(singleTop, top, StringComparison.Ordinal))
                return null;
        }
        return singleTop is null ? null : singleTop + "/";
    }

    private static string NormalizeZipPath(string fullName)
        => fullName.Replace('\\', '/').TrimStart('/');

    private static string StripPrefix(string normalizedPath, string? prefix)
    {
        if (prefix is not null && normalizedPath.StartsWith(prefix, StringComparison.Ordinal))
            return normalizedPath[prefix.Length..];
        return normalizedPath;
    }

    private static void ValidateRelativeArchivePath(string relativePath)
    {
        if (Path.IsPathRooted(relativePath) || relativePath.Contains(':'))
            throw new InvalidDataException($"Refusing rooted or drive-qualified archive entry: '{relativePath}'.");

        foreach (var seg in relativePath.Split('/'))
        {
            if (seg == "..")
                throw new InvalidDataException($"Refusing path-traversal archive entry: '{relativePath}'.");
        }
    }

    private static string EnsureTrailingSeparator(string path)
        => path.EndsWith(Path.DirectorySeparatorChar) ? path : path + Path.DirectorySeparatorChar;

    private static void TryDeleteFile(string path)
    {
        try
        {
            if (File.Exists(path))
                File.Delete(path);
        }
        catch
        {
            // Best-effort cleanup.
        }
    }
}
