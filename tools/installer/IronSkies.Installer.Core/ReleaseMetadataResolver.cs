using System.Text.Json;
using System.Text.RegularExpressions;

namespace IronSkies.Installer.Core;

public sealed partial class ReleaseMetadataResolver
{
    private readonly ResumableDownloader _downloader;

    public ReleaseMetadataResolver(ResumableDownloader downloader)
    {
        _downloader = downloader;
    }

    public async Task<ReleaseDescriptor> ResolveReleaseAsync(InstallOptions options, CancellationToken ct)
    {
        if (!string.IsNullOrWhiteSpace(options.SourceDirectory))
            return ResolveFromLocalDirectory(options.SourceDirectory!, options.Platform, options.ReleaseTag, options.Repo);

        var repo = string.IsNullOrWhiteSpace(options.Repo) ? InstallerConstants.DefaultRepo : options.Repo.Trim();
        var token = options.GitHubToken;
        var explicitTag = string.IsNullOrWhiteSpace(options.ReleaseTag) ? null : options.ReleaseTag.Trim();

        // 1. Try authenticated GitHub API first when a token is provided (works for private + public repos).
        if (!string.IsNullOrWhiteSpace(token))
        {
            var apiRelease = await TryResolveViaGitHubApiAsync(repo, explicitTag, options.Platform, token, ct);
            if (apiRelease is not null)
                return await EnrichWithSha256SumsAsync(apiRelease, token, ct);
        }

        // 2. Try zero-auth public GitHub release redirect (no API rate limit!).
        string? resolvedTag = explicitTag;
        if (resolvedTag is null)
        {
            var latestUri = await _downloader.TryResolveRedirectLocationAsync(
                $"https://github.com/{repo}/releases/latest", ct);
            var candidateTag = ExtractTagFromReleaseUri(latestUri);
            if (IsAppReleaseTag(candidateTag))
                resolvedTag = candidateTag;
        }

        if (resolvedTag is not null)
        {
            var directSums = await _downloader.TryDownloadStringAsync(
                $"https://github.com/{repo}/releases/download/{resolvedTag}/SHA256SUMS",
                githubToken: null,
                acceptHeader: null,
                ct);
            if (directSums is not null)
            {
                return BuildDescriptorFromShaSums(repo, resolvedTag, options.Platform, directSums);
            }
        }

        // 3. Try unauthenticated GitHub API list (handles case where /releases/latest was a world-pck-* tag).
        if (string.IsNullOrWhiteSpace(token))
        {
            var apiPublic = await TryResolveViaGitHubApiAsync(repo, explicitTag, options.Platform, null, ct);
            if (apiPublic is not null)
                return await EnrichWithSha256SumsAsync(apiPublic, null, ct);
        }

        // 4. Try `gh` CLI (works seamlessly for private repositories when `gh auth login` is active).
        var ghRelease = await TryResolveViaGhCliAsync(repo, explicitTag, options.Platform, ct);
        if (ghRelease is not null)
            return await EnrichWithSha256SumsAsync(ghRelease, token, ct);

        throw new AuthRequiredException(
            repo,
            explicitTag,
            $"Could not access releases for '{repo}'. If this repository is currently private, " +
            "sign in with a GitHub personal access token (read-only Contents permission) or run `gh auth login`.");
    }

    public async Task<WorldPacksManifest?> LoadWorldPacksManifestAsync(
        ReleaseDescriptor release,
        InstallOptions options,
        string? installedManifestFallbackPath,
        CancellationToken ct)
    {
        if (!string.IsNullOrWhiteSpace(options.WorldSourceDirectory))
        {
            string localWorldManifest = Path.Combine(options.WorldSourceDirectory!, "world-packs.json");
            if (File.Exists(localWorldManifest))
            {
                string json = await File.ReadAllTextAsync(localWorldManifest, ct);
                return ParseWorldPacksManifest(json);
            }
        }

        if (!string.IsNullOrWhiteSpace(release.LocalSourceDirectory))
        {
            string localManifest = Path.Combine(release.LocalSourceDirectory!, "world-packs.json");
            if (File.Exists(localManifest))
            {
                string json = await File.ReadAllTextAsync(localManifest, ct);
                return ParseWorldPacksManifest(json);
            }
        }

        string? remoteJson = null;
        if (!string.IsNullOrWhiteSpace(options.GitHubToken) && !string.IsNullOrWhiteSpace(release.WorldPacksManifestApiUrl))
        {
            remoteJson = await _downloader.TryDownloadStringAsync(
                release.WorldPacksManifestApiUrl!,
                options.GitHubToken,
                "application/octet-stream",
                ct);
        }

        if (remoteJson is null && !string.IsNullOrWhiteSpace(release.WorldPacksManifestUrl))
        {
            remoteJson = await _downloader.TryDownloadStringAsync(
                release.WorldPacksManifestUrl!,
                githubToken: null,
                acceptHeader: null,
                ct);
        }

        if (remoteJson is null && !string.IsNullOrWhiteSpace(release.Tag))
        {
            string tmpDir = Path.Combine(Path.GetTempPath(), $"iron-skies-manifest-{Guid.NewGuid():N}");
            Directory.CreateDirectory(tmpDir);
            try
            {
                var (ok, _) = await ResumableDownloader.TryRunGhCommandAsync(
                    ["release", "download", release.Tag, "--repo", release.Repo, "--pattern", "world-packs.json", "--dir", tmpDir, "--clobber"],
                    ct);
                string file = Path.Combine(tmpDir, "world-packs.json");
                if (ok && File.Exists(file))
                    remoteJson = await File.ReadAllTextAsync(file, ct);
            }
            finally
            {
                try { Directory.Delete(tmpDir, recursive: true); } catch { }
            }
        }

        if (remoteJson is not null)
            return ParseWorldPacksManifest(remoteJson);

        if (!string.IsNullOrWhiteSpace(installedManifestFallbackPath) && File.Exists(installedManifestFallbackPath))
        {
            string json = await File.ReadAllTextAsync(installedManifestFallbackPath, ct);
            return ParseWorldPacksManifest(json);
        }

        return null;
    }

    public async Task<Dictionary<string, ReleaseAssetInfo>> ResolveWorldTagAssetApiUrlsAsync(
        string repo,
        string worldTag,
        string? githubToken,
        CancellationToken ct)
    {
        var result = new Dictionary<string, ReleaseAssetInfo>(StringComparer.Ordinal);
        if (string.IsNullOrWhiteSpace(githubToken) || string.IsNullOrWhiteSpace(worldTag))
            return result;

        string? json = await _downloader.TryDownloadStringAsync(
            $"https://api.github.com/repos/{repo}/releases/tags/{worldTag}",
            githubToken,
            "application/vnd.github+json",
            ct);
        if (string.IsNullOrWhiteSpace(json))
            return result;

        using var doc = JsonDocument.Parse(json);
        if (!doc.RootElement.TryGetProperty("assets", out var assets) || assets.ValueKind != JsonValueKind.Array)
            return result;

        foreach (var asset in assets.EnumerateArray())
        {
            var info = ParseGitHubApiAsset(asset);
            if (info is not null)
                result[info.Name] = info;
        }
        return result;
    }

    public static ReleaseDescriptor ResolveFromLocalDirectory(
        string sourceDirectory,
        string platform,
        string? explicitTag,
        string repo)
    {
        string fullDir = Path.GetFullPath(sourceDirectory);
        if (!Directory.Exists(fullDir))
            throw new DirectoryNotFoundException($"Release source directory not found: {fullDir}");

        string ext = platform.Contains("windows", StringComparison.OrdinalIgnoreCase) ? ".zip" : ".tar.gz";
        string suffix = $"-{platform}{ext}";

        string? archivePath = Directory.GetFiles(fullDir, $"iron-skies-*{suffix}")
            .Where(f => MatchesPlatformArchive(Path.GetFileName(f), platform))
            .OrderByDescending(f => f, StringComparer.Ordinal)
            .FirstOrDefault();

        if (archivePath is null)
            throw new FileNotFoundException($"No release archive matching 'iron-skies-*{suffix}' found in {fullDir}.");

        string assetName = Path.GetFileName(archivePath);
        string version = ExtractVersionFromArchiveName(assetName, platform) ?? "1.0.0";
        string tag = string.IsNullOrWhiteSpace(explicitTag) ? $"v{version}" : explicitTag.Trim();

        var sums = new Dictionary<string, string>(StringComparer.Ordinal);
        string sumsPath = Path.Combine(fullDir, "SHA256SUMS");
        if (File.Exists(sumsPath))
            sums = ParseSha256Sums(File.ReadAllText(sumsPath));

        sums.TryGetValue(assetName, out var archiveSha);
        sums.TryGetValue("world-packs.json", out var manifestSha);

        var fi = new FileInfo(archivePath);
        return new ReleaseDescriptor
        {
            Repo = repo,
            Tag = tag,
            Version = version,
            ArchiveAssetName = assetName,
            ArchiveDownloadUrl = new Uri(archivePath).AbsoluteUri,
            ArchiveSize = fi.Length,
            ArchiveSha256 = archiveSha,
            WorldPacksManifestUrl = File.Exists(Path.Combine(fullDir, "world-packs.json"))
                ? new Uri(Path.Combine(fullDir, "world-packs.json")).AbsoluteUri
                : null,
            WorldPacksManifestSha256 = manifestSha,
            LocalSourceDirectory = fullDir
        };
    }

    public static Dictionary<string, string> ParseSha256Sums(string content)
    {
        var map = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var rawLine in content.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
        {
            var line = rawLine.Trim();
            if (line.Length == 0 || line.StartsWith('#'))
                continue;

            int sep = line.IndexOfAny([' ', '\t']);
            if (sep <= 0)
                continue;

            string hash = line[..sep].Trim().ToLowerInvariant();
            string name = line[(sep + 1)..].Trim().TrimStart('*');
            if (hash.Length == 64 && name.Length > 0)
                map[name] = hash;
        }
        return map;
    }

    public static WorldPacksManifest ParseWorldPacksManifest(string json)
    {
        var manifest = JsonSerializer.Deserialize<WorldPacksManifest>(json, JsonOptions);
        if (manifest is null || manifest.Packs is null)
            throw new InvalidDataException("Invalid world-packs.json manifest.");
        return manifest;
    }

    public static bool IsAppReleaseTag(string? tag)
    {
        if (string.IsNullOrWhiteSpace(tag))
            return false;
        return AppTagRegex().IsMatch(tag.Trim());
    }

    public static string? ExtractTagFromReleaseUri(Uri? uri)
    {
        if (uri is null)
            return null;
        var path = uri.AbsolutePath.TrimEnd('/');
        const string marker = "/releases/tag/";
        int idx = path.IndexOf(marker, StringComparison.OrdinalIgnoreCase);
        if (idx < 0)
            return null;
        string tag = path[(idx + marker.Length)..];
        return string.IsNullOrWhiteSpace(tag) ? null : Uri.UnescapeDataString(tag);
    }

    public static bool MatchesPlatformArchive(string archiveName, string platform)
    {
        string ext = platform.Contains("windows", StringComparison.OrdinalIgnoreCase) ? ".zip" : ".tar.gz";
        string prefix = "iron-skies-";
        string suffix = $"-{platform}{ext}";
        if (!archiveName.StartsWith(prefix, StringComparison.Ordinal) || !archiveName.EndsWith(suffix, StringComparison.Ordinal))
            return false;
        if (string.Equals(platform, InstallerConstants.LinuxPlatform, StringComparison.Ordinal)
            && archiveName.EndsWith($"-{InstallerConstants.ServerPlatform}.tar.gz", StringComparison.Ordinal))
            return false;
        return true;
    }

    public static string? ExtractVersionFromArchiveName(string archiveName, string platform)
    {
        if (!MatchesPlatformArchive(archiveName, platform))
            return null;
        string ext = platform.Contains("windows", StringComparison.OrdinalIgnoreCase) ? ".zip" : ".tar.gz";
        string prefix = "iron-skies-";
        string suffix = $"-{platform}{ext}";
        string mid = archiveName[prefix.Length..^suffix.Length];
        return string.IsNullOrWhiteSpace(mid) ? null : mid;
    }

    private async Task<ReleaseDescriptor?> TryResolveViaGitHubApiAsync(
        string repo,
        string? explicitTag,
        string platform,
        string? token,
        CancellationToken ct)
    {
        if (explicitTag is not null)
        {
            string? json = await _downloader.TryDownloadStringAsync(
                $"https://api.github.com/repos/{repo}/releases/tags/{explicitTag}",
                token,
                "application/vnd.github+json",
                ct);
            if (json is null)
                return null;
            using var doc = JsonDocument.Parse(json);
            return BuildDescriptorFromGitHubJson(repo, platform, doc.RootElement);
        }

        // List recent releases so world-pck-* tags are never mistaken for the game app release.
        string? listJson = await _downloader.TryDownloadStringAsync(
            $"https://api.github.com/repos/{repo}/releases?per_page=20",
            token,
            "application/vnd.github+json",
            ct);
        if (listJson is null)
            return null;

        using var listDoc = JsonDocument.Parse(listJson);
        if (listDoc.RootElement.ValueKind != JsonValueKind.Array)
            return null;

        foreach (var rel in listDoc.RootElement.EnumerateArray())
        {
            bool draft = rel.TryGetProperty("draft", out var d) && d.GetBoolean();
            bool pre = rel.TryGetProperty("prerelease", out var p) && p.GetBoolean();
            string? tag = rel.TryGetProperty("tag_name", out var t) ? t.GetString() : null;
            if (draft || pre || !IsAppReleaseTag(tag))
                continue;

            var descriptor = BuildDescriptorFromGitHubJson(repo, platform, rel);
            if (descriptor is not null)
                return descriptor;
        }
        return null;
    }

    private async Task<ReleaseDescriptor?> TryResolveViaGhCliAsync(
        string repo,
        string? explicitTag,
        string platform,
        CancellationToken ct)
    {
        string? tag = explicitTag;
        if (tag is null)
        {
            var (okList, listOut) = await ResumableDownloader.TryRunGhCommandAsync(
                ["release", "list", "--repo", repo, "--limit", "20", "--json", "tagName,isDraft,isPrerelease"],
                ct);
            if (!okList || string.IsNullOrWhiteSpace(listOut))
                return null;

            using var doc = JsonDocument.Parse(listOut);
            foreach (var item in doc.RootElement.EnumerateArray())
            {
                bool isDraft = item.TryGetProperty("isDraft", out var d) && d.GetBoolean();
                bool isPre = item.TryGetProperty("isPrerelease", out var p) && p.GetBoolean();
                string? candidate = item.TryGetProperty("tagName", out var t) ? t.GetString() : null;
                if (!isDraft && !isPre && IsAppReleaseTag(candidate))
                {
                    tag = candidate;
                    break;
                }
            }
        }

        if (tag is null)
            return null;

        var (okView, viewOut) = await ResumableDownloader.TryRunGhCommandAsync(
            ["release", "view", tag, "--repo", repo, "--json", "tagName,assets"],
            ct);
        if (!okView || string.IsNullOrWhiteSpace(viewOut))
            return null;

        using var viewDoc = JsonDocument.Parse(viewOut);
        return BuildDescriptorFromGhViewJson(repo, platform, viewDoc.RootElement);
    }

    private async Task<ReleaseDescriptor> EnrichWithSha256SumsAsync(
        ReleaseDescriptor desc,
        string? token,
        CancellationToken ct)
    {
        if (!string.IsNullOrWhiteSpace(desc.ArchiveSha256))
            return desc;

        string? sumsText = null;
        if (desc.AssetsByName.TryGetValue("SHA256SUMS", out var sumsAsset))
        {
            if (!string.IsNullOrWhiteSpace(token) && !string.IsNullOrWhiteSpace(sumsAsset.ApiUrl))
                sumsText = await _downloader.TryDownloadStringAsync(sumsAsset.ApiUrl!, token, "application/octet-stream", ct);
            if (sumsText is null && !string.IsNullOrWhiteSpace(sumsAsset.BrowserDownloadUrl))
                sumsText = await _downloader.TryDownloadStringAsync(sumsAsset.BrowserDownloadUrl, null, null, ct);
        }

        if (sumsText is null)
        {
            string tmpDir = Path.Combine(Path.GetTempPath(), $"iron-skies-sums-{Guid.NewGuid():N}");
            Directory.CreateDirectory(tmpDir);
            try
            {
                var (ok, _) = await ResumableDownloader.TryRunGhCommandAsync(
                    ["release", "download", desc.Tag, "--repo", desc.Repo, "--pattern", "SHA256SUMS", "--dir", tmpDir, "--clobber"],
                    ct);
                string file = Path.Combine(tmpDir, "SHA256SUMS");
                if (ok && File.Exists(file))
                    sumsText = await File.ReadAllTextAsync(file, ct);
            }
            finally
            {
                try { Directory.Delete(tmpDir, recursive: true); } catch { }
            }
        }

        if (string.IsNullOrWhiteSpace(sumsText))
            return desc;

        var parsed = ParseSha256Sums(sumsText);
        parsed.TryGetValue(desc.ArchiveAssetName, out var archiveSha);
        parsed.TryGetValue("world-packs.json", out var manifestSha);

        return new ReleaseDescriptor
        {
            Repo = desc.Repo,
            Tag = desc.Tag,
            Version = desc.Version,
            ArchiveAssetName = desc.ArchiveAssetName,
            ArchiveDownloadUrl = desc.ArchiveDownloadUrl,
            ArchiveApiUrl = desc.ArchiveApiUrl,
            ArchiveSize = desc.ArchiveSize,
            ArchiveSha256 = archiveSha ?? desc.ArchiveSha256,
            WorldPacksManifestUrl = desc.WorldPacksManifestUrl,
            WorldPacksManifestApiUrl = desc.WorldPacksManifestApiUrl,
            WorldPacksManifestSha256 = manifestSha ?? desc.WorldPacksManifestSha256,
            LocalSourceDirectory = desc.LocalSourceDirectory,
            AssetsByName = desc.AssetsByName
        };
    }

    private static ReleaseDescriptor BuildDescriptorFromShaSums(
        string repo,
        string tag,
        string platform,
        string shaSumsContent)
    {
        var sums = ParseSha256Sums(shaSumsContent);
        string ext = platform.Contains("windows", StringComparison.OrdinalIgnoreCase) ? ".zip" : ".tar.gz";
        string suffix = $"-{platform}{ext}";

        string? assetName = sums.Keys.FirstOrDefault(k => MatchesPlatformArchive(k, platform));
        string version = tag.TrimStart('v', 'V');
        assetName ??= $"iron-skies-{version}-{platform}{ext}";
        version = ExtractVersionFromArchiveName(assetName, platform) ?? version;

        sums.TryGetValue(assetName, out var archiveSha);
        sums.TryGetValue("world-packs.json", out var manifestSha);

        return new ReleaseDescriptor
        {
            Repo = repo,
            Tag = tag,
            Version = version,
            ArchiveAssetName = assetName,
            ArchiveDownloadUrl = $"https://github.com/{repo}/releases/download/{tag}/{assetName}",
            ArchiveSize = 0,
            ArchiveSha256 = archiveSha,
            WorldPacksManifestUrl = $"https://github.com/{repo}/releases/download/{tag}/world-packs.json",
            WorldPacksManifestSha256 = manifestSha
        };
    }

    private static ReleaseDescriptor? BuildDescriptorFromGitHubJson(string repo, string platform, JsonElement rel)
    {
        string? tag = rel.TryGetProperty("tag_name", out var t) ? t.GetString() : null;
        if (string.IsNullOrWhiteSpace(tag))
            return null;

        var assets = new Dictionary<string, ReleaseAssetInfo>(StringComparer.Ordinal);
        if (rel.TryGetProperty("assets", out var arr) && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (var a in arr.EnumerateArray())
            {
                var info = ParseGitHubApiAsset(a);
                if (info is not null)
                    assets[info.Name] = info;
            }
        }

        return BuildDescriptorFromAssetMap(repo, tag!, platform, assets);
    }

    private static ReleaseDescriptor? BuildDescriptorFromGhViewJson(string repo, string platform, JsonElement rel)
    {
        string? tag = rel.TryGetProperty("tagName", out var t) ? t.GetString() : null;
        if (string.IsNullOrWhiteSpace(tag))
            return null;

        var assets = new Dictionary<string, ReleaseAssetInfo>(StringComparer.Ordinal);
        if (rel.TryGetProperty("assets", out var arr) && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (var a in arr.EnumerateArray())
            {
                string? name = a.TryGetProperty("name", out var n) ? n.GetString() : null;
                long size = a.TryGetProperty("size", out var s) ? s.GetInt64() : 0;
                string? url = a.TryGetProperty("url", out var u) ? u.GetString() : null;
                string? apiUrl = a.TryGetProperty("apiUrl", out var au) ? au.GetString() : null;
                if (!string.IsNullOrWhiteSpace(name))
                {
                    assets[name!] = new ReleaseAssetInfo
                    {
                        Name = name!,
                        Size = size,
                        BrowserDownloadUrl = url ?? $"https://github.com/{repo}/releases/download/{tag}/{name}",
                        ApiUrl = apiUrl
                    };
                }
            }
        }

        return BuildDescriptorFromAssetMap(repo, tag!, platform, assets);
    }

    private static ReleaseDescriptor? BuildDescriptorFromAssetMap(
        string repo,
        string tag,
        string platform,
        Dictionary<string, ReleaseAssetInfo> assets)
    {
        string ext = platform.Contains("windows", StringComparison.OrdinalIgnoreCase) ? ".zip" : ".tar.gz";
        string suffix = $"-{platform}{ext}";
        var archive = assets.Values.FirstOrDefault(a => MatchesPlatformArchive(a.Name, platform));
        if (archive is null)
            return null;

        assets.TryGetValue("world-packs.json", out var manifestAsset);
        string version = ExtractVersionFromArchiveName(archive.Name, platform) ?? tag.TrimStart('v', 'V');

        return new ReleaseDescriptor
        {
            Repo = repo,
            Tag = tag,
            Version = version,
            ArchiveAssetName = archive.Name,
            ArchiveDownloadUrl = archive.BrowserDownloadUrl,
            ArchiveApiUrl = archive.ApiUrl,
            ArchiveSize = archive.Size,
            WorldPacksManifestUrl = manifestAsset?.BrowserDownloadUrl,
            WorldPacksManifestApiUrl = manifestAsset?.ApiUrl,
            AssetsByName = assets
        };
    }

    private static ReleaseAssetInfo? ParseGitHubApiAsset(JsonElement asset)
    {
        string? name = asset.TryGetProperty("name", out var n) ? n.GetString() : null;
        if (string.IsNullOrWhiteSpace(name))
            return null;
        long size = asset.TryGetProperty("size", out var s) ? s.GetInt64() : 0;
        string? dlUrl = asset.TryGetProperty("browser_download_url", out var u) ? u.GetString() : null;
        string? apiUrl = asset.TryGetProperty("url", out var au) ? au.GetString() : null;
        return new ReleaseAssetInfo
        {
            Name = name!,
            Size = size,
            BrowserDownloadUrl = dlUrl ?? "",
            ApiUrl = apiUrl
        };
    }

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true
    };

    [GeneratedRegex(@"^v\d+\.\d+(\.\d+)?([-+][0-9A-Za-z.-]+)?$")]
    private static partial Regex AppTagRegex();
}
