using System.Text.Json.Serialization;

namespace IronSkies.Installer.Core;

public enum InstallEdition
{
    Full,
    Starter,
    Server
}

public enum InstallAction
{
    Install,
    Update,
    ManagePacks,
    Repair,
    Uninstall
}

public enum InstallPhase
{
    Checking,
    DownloadingApp,
    VerifyingApp,
    ExtractingApp,
    DownloadingPacks,
    DecompressingPack,
    Integrating,
    Uninstalling,
    Completed
}

public sealed class InstallOptions
{
    public string Repo { get; init; } = InstallerConstants.DefaultRepo;
    public string Platform { get; init; } = InstallerConstants.WindowsPlatform;
    public string? ReleaseTag { get; init; }
    public string TargetDirectory { get; init; } = "";
    public InstallEdition Edition { get; init; } = InstallEdition.Full;
    public InstallAction Action { get; init; } = InstallAction.Install;
    public string? SourceDirectory { get; init; }
    public string? WorldSourceDirectory { get; init; }
    public string? GitHubToken { get; init; }
    public bool CreateDesktopShortcut { get; init; } = true;
    public bool CreateStartMenuShortcuts { get; init; } = true;
    public bool RegisterUninstaller { get; init; } = true;
    public bool RemoveUserDataOnUninstall { get; init; }
    public bool ForceReinstallPacks { get; init; }
}

public static class InstallerConstants
{
    public const string DefaultRepo = "popicka70/iron-skies";
    public const string DefaultFallbackTag = "v1.4.0";
    public const string WindowsPlatform = "windows-x86_64";
    public const string LinuxPlatform = "linux-x86_64";
    public const string ServerPlatform = "server-linux-x86_64";
    public const string ReceiptFileName = ".iron-skies-install.json";
    public const string UserAgent = "IronSkies-Setup/1.0 (open-source flight sim; contact via repo)";
    public const long MinAppDownloadBytesEstimate = 1_232_000_000L;
    public const long AppExtractedOverheadBytes = 1_500_000_000L;
    public const long SafetyDiskHeadroomBytes = 512L * 1024 * 1024;

    public static string EditionToKey(InstallEdition edition) => edition switch
    {
        InstallEdition.Full => "full",
        InstallEdition.Starter => "starter",
        InstallEdition.Server => "server",
        _ => "full"
    };

    public static InstallEdition ParseEdition(string? value) => value?.Trim().ToLowerInvariant() switch
    {
        "starter" or "normandy" or "minimal" => InstallEdition.Starter,
        "server" => InstallEdition.Server,
        _ => InstallEdition.Full
    };

    public static string FormatBytes(long bytes)
    {
        if (bytes < 0) bytes = 0;
        const double GiB = 1024.0 * 1024.0 * 1024.0;
        const double MiB = 1024.0 * 1024.0;
        const double KiB = 1024.0;
        if (bytes >= GiB)
            return $"{bytes / GiB:0.00} GiB";
        if (bytes >= MiB)
            return $"{bytes / MiB:0.1} MiB";
        if (bytes >= KiB)
            return $"{bytes / KiB:0.0} KiB";
        return $"{bytes} B";
    }

    public static string FormatDuration(double? seconds)
    {
        if (seconds is null || double.IsNaN(seconds.Value) || double.IsInfinity(seconds.Value) || seconds.Value < 0)
            return "";
        var total = (long)Math.Ceiling(seconds.Value);
        if (total < 60)
            return $"{total}s";
        if (total < 3600)
            return $"{total / 60}m {total % 60:00}s";
        return $"{total / 3600}h {(total % 3600) / 60:00}m";
    }
}

public sealed class InstallReceipt
{
    [JsonPropertyName("schemaVersion")]
    public int SchemaVersion { get; set; } = 1;

    [JsonPropertyName("version")]
    public string Version { get; set; } = "";

    [JsonPropertyName("tag")]
    public string Tag { get; set; } = "";

    [JsonPropertyName("platform")]
    public string Platform { get; set; } = InstallerConstants.WindowsPlatform;

    [JsonPropertyName("edition")]
    public string Edition { get; set; } = "full";

    [JsonPropertyName("installedUtc")]
    public string InstalledUtc { get; set; } = "";

    [JsonPropertyName("worldPackTag")]
    public string? WorldPackTag { get; set; }

    [JsonPropertyName("installedPacks")]
    public List<string> InstalledPacks { get; set; } = [];

    [JsonPropertyName("desktopShortcut")]
    public bool DesktopShortcut { get; set; } = true;

    [JsonPropertyName("startMenuShortcuts")]
    public bool StartMenuShortcuts { get; set; } = true;
}

public sealed class ExistingInstallState
{
    public bool IsInstalled { get; init; }
    public string InstallDirectory { get; init; } = "";
    public string? InstalledVersion { get; init; }
    public string? InstalledTag { get; init; }
    public InstallEdition? InstalledEdition { get; init; }
    public int ExistingPackCount { get; init; }
    public InstallReceipt? Receipt { get; init; }
    public bool HasExecutable { get; init; }
}

public sealed class ReleaseAssetInfo
{
    public string Name { get; init; } = "";
    public long Size { get; init; }
    public string BrowserDownloadUrl { get; init; } = "";
    public string? ApiUrl { get; init; }
}

public sealed class ReleaseDescriptor
{
    public string Repo { get; init; } = InstallerConstants.DefaultRepo;
    public string Tag { get; init; } = "";
    public string Version { get; init; } = "";
    public string ArchiveAssetName { get; init; } = "";
    public string ArchiveDownloadUrl { get; init; } = "";
    public string? ArchiveApiUrl { get; init; }
    public long ArchiveSize { get; init; }
    public string? ArchiveSha256 { get; init; }
    public string? WorldPacksManifestUrl { get; init; }
    public string? WorldPacksManifestApiUrl { get; init; }
    public string? WorldPacksManifestSha256 { get; init; }
    public string? LocalSourceDirectory { get; init; }
    public Dictionary<string, ReleaseAssetInfo> AssetsByName { get; init; } = new(StringComparer.Ordinal);
}

public sealed class WorldPacksManifest
{
    [JsonPropertyName("version")]
    public int Version { get; set; }

    [JsonPropertyName("generated")]
    public string? Generated { get; set; }

    [JsonPropertyName("engine")]
    public string? Engine { get; set; }

    [JsonPropertyName("release")]
    public WorldPacksReleaseRef Release { get; set; } = new();

    [JsonPropertyName("profiles")]
    public Dictionary<string, WorldPackProfile> Profiles { get; set; } = new(StringComparer.Ordinal);

    [JsonPropertyName("packs")]
    public List<WorldPackEntry> Packs { get; set; } = [];

    public IReadOnlyList<WorldPackEntry> SelectForEdition(InstallEdition edition)
    {
        if (edition == InstallEdition.Starter)
            return [];

        string profileKey = edition == InstallEdition.Server ? "server" : "full";
        if (!Profiles.TryGetValue(profileKey, out var profile) || profile.Roles.Count == 0)
            return [];

        var roles = new HashSet<string>(profile.Roles, StringComparer.OrdinalIgnoreCase);
        return Packs.Where(p => roles.Contains(p.Role)).ToList();
    }
}

public sealed class WorldPacksReleaseRef
{
    [JsonPropertyName("repo")]
    public string Repo { get; set; } = InstallerConstants.DefaultRepo;

    [JsonPropertyName("tag")]
    public string Tag { get; set; } = "";
}

public sealed class WorldPackProfile
{
    [JsonPropertyName("description")]
    public string Description { get; set; } = "";

    [JsonPropertyName("roles")]
    public List<string> Roles { get; set; } = [];
}

public sealed class WorldPackEntry
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = "";

    [JsonPropertyName("group")]
    public string Group { get; set; } = "";

    [JsonPropertyName("role")]
    public string Role { get; set; } = "";

    [JsonPropertyName("description")]
    public string Description { get; set; } = "";

    [JsonPropertyName("pckFile")]
    public string PckFile { get; set; } = "";

    [JsonPropertyName("pckBytes")]
    public long PckBytes { get; set; }

    [JsonPropertyName("pckSha256")]
    public string PckSha256 { get; set; } = "";

    [JsonPropertyName("asset")]
    public string Asset { get; set; } = "";

    [JsonPropertyName("compression")]
    public string Compression { get; set; } = "none";

    [JsonPropertyName("downloadBytes")]
    public long DownloadBytes { get; set; }

    [JsonPropertyName("downloadSha256")]
    public string DownloadSha256 { get; set; } = "";

    [JsonPropertyName("tag")]
    public string Tag { get; set; } = "";

    [JsonPropertyName("url")]
    public string Url { get; set; } = "";
}

public sealed record DiskSpaceAssessment(
    string DriveRoot,
    long AvailableBytes,
    long RequiredBytes,
    long DownloadBytes,
    bool HasEnoughSpace)
{
    public long DeficitBytes => HasEnoughSpace ? 0 : RequiredBytes - AvailableBytes;
}

public sealed record InstallProgress(
    InstallPhase Phase,
    string Headline,
    string Detail,
    double OverallFraction,
    double ItemFraction,
    double? BytesPerSecond = null,
    double? EtaSeconds = null,
    int? CurrentPackIndex = null,
    int? TotalPackCount = null);

public sealed record PackVerificationResult(
    int TotalExpected,
    int VerifiedCount,
    IReadOnlyList<string> MissingPacks,
    IReadOnlyList<string> CorruptPacks)
{
    public bool AllValid => MissingPacks.Count == 0 && CorruptPacks.Count == 0;
}

public sealed record InstallResult(
    string InstallDirectory,
    string Version,
    string Tag,
    InstallEdition Edition,
    int PacksInstalledCount,
    int PacksSkippedCount,
    long TotalInstalledBytes);

public sealed class AuthRequiredException : Exception
{
    public string Repo { get; }
    public string? Tag { get; }

    public AuthRequiredException(string repo, string? tag, string message, Exception? inner = null)
        : base(message, inner)
    {
        Repo = repo;
        Tag = tag;
    }
}

public sealed class InsufficientDiskSpaceException : Exception
{
    public DiskSpaceAssessment Assessment { get; }

    public InsufficientDiskSpaceException(DiskSpaceAssessment assessment)
        : base(
            $"Not enough free disk space on {assessment.DriveRoot}. " +
            $"Required: {InstallerConstants.FormatBytes(assessment.RequiredBytes)}, " +
            $"available: {InstallerConstants.FormatBytes(assessment.AvailableBytes)}.")
    {
        Assessment = assessment;
    }
}

public interface IInstallPlatformIntegration
{
    Task ApplyIntegrationAsync(InstallOptions options, InstallReceipt receipt, CancellationToken ct);
    Task RemoveIntegrationAsync(string installDirectory, bool removeUserData, CancellationToken ct);
    string GetUserDataDirectory();
    string? TryReadRegisteredInstallDirectory();
}

public sealed class NullPlatformIntegration : IInstallPlatformIntegration
{
    private readonly string _userDataDir;

    public NullPlatformIntegration(string? userDataDir = null)
    {
        _userDataDir = userDataDir ?? Path.Combine(Path.GetTempPath(), "iron-skies-null-userdata");
    }

    public Task ApplyIntegrationAsync(InstallOptions options, InstallReceipt receipt, CancellationToken ct)
        => Task.CompletedTask;

    public Task RemoveIntegrationAsync(string installDirectory, bool removeUserData, CancellationToken ct)
    {
        if (removeUserData && Directory.Exists(_userDataDir))
            Directory.Delete(_userDataDir, recursive: true);
        return Task.CompletedTask;
    }

    public string GetUserDataDirectory() => _userDataDir;
    public string? TryReadRegisteredInstallDirectory() => null;
}
