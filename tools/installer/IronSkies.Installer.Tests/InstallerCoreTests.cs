using System.IO.Compression;
using System.Net;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using IronSkies.Installer.Core;

namespace IronSkies.Installer.Tests;

public sealed class InstallerCoreTests : IDisposable
{
    private readonly string _tempRoot;

    public InstallerCoreTests()
    {
        _tempRoot = Path.Combine(Path.GetTempPath(), $"iron-skies-inst-tests-{Guid.NewGuid():N}");
        Directory.CreateDirectory(_tempRoot);
    }

    public void Dispose()
    {
        try
        {
            if (Directory.Exists(_tempRoot))
                Directory.Delete(_tempRoot, recursive: true);
        }
        catch
        {
            // Best-effort cleanup.
        }
    }

    [Fact]
    public void ParseSha256Sums_HandlesStandardAndBinaryPrefixLines()
    {
        string h1 = new string('a', 64);
        string h2 = new string('B', 64);
        string content = $"# comment\n{h1}  iron-skies-1.0.2-windows-x86_64.zip\n{h2} *world-packs.json\ninvalid-line\n";

        var sums = ReleaseMetadataResolver.ParseSha256Sums(content);

        Assert.Equal(2, sums.Count);
        Assert.Equal(h1, sums["iron-skies-1.0.2-windows-x86_64.zip"]);
        Assert.Equal(h2.ToLowerInvariant(), sums["world-packs.json"]);
    }

    [Theory]
    [InlineData("v1.0.2", true)]
    [InlineData("v2.3.0-rc1", true)]
    [InlineData("world-pck-2026.12.19", false)]
    [InlineData("content-2026.12.03", false)]
    [InlineData("", false)]
    [InlineData(null, false)]
    public void IsAppReleaseTag_DistinguishesAppTagsFromWorldPackTags(string? tag, bool expected)
    {
        Assert.Equal(expected, ReleaseMetadataResolver.IsAppReleaseTag(tag));
    }

    [Fact]
    public void ExtractTagFromReleaseUri_ExtractsTagCleanly()
    {
        var uri = new Uri("https://github.com/popicka70/iron-skies/releases/tag/v1.0.2");
        Assert.Equal("v1.0.2", ReleaseMetadataResolver.ExtractTagFromReleaseUri(uri));
        Assert.Null(ReleaseMetadataResolver.ExtractTagFromReleaseUri(new Uri("https://github.com/popicka70/iron-skies")));
    }

    [Fact]
    public void MatchesPlatformArchive_DoesNotConfuseLinuxClientAndServerArchives()
    {
        Assert.True(ReleaseMetadataResolver.MatchesPlatformArchive("iron-skies-1.0.2-linux-x86_64.tar.gz", InstallerConstants.LinuxPlatform));
        Assert.False(ReleaseMetadataResolver.MatchesPlatformArchive("iron-skies-1.0.2-server-linux-x86_64.tar.gz", InstallerConstants.LinuxPlatform));
        Assert.True(ReleaseMetadataResolver.MatchesPlatformArchive("iron-skies-1.0.2-server-linux-x86_64.tar.gz", InstallerConstants.ServerPlatform));
        Assert.True(ReleaseMetadataResolver.MatchesPlatformArchive("iron-skies-1.0.2-windows-x86_64.zip", InstallerConstants.WindowsPlatform));
    }

    [Fact]
    public async Task ExtractZipSafely_RejectsZipSlipPathTraversal()
    {
        string zipPath = Path.Combine(_tempRoot, "evil.zip");
        using (var zip = ZipFile.Open(zipPath, ZipArchiveMode.Create))
        {
            var entry = zip.CreateEntry("iron-skies-1.0.2-windows-x86_64/../../escape.txt");
            using var writer = new StreamWriter(entry.Open());
            writer.Write("pwned");
        }

        string dest = Path.Combine(_tempRoot, "extract-dest");
        await Assert.ThrowsAsync<InvalidDataException>(
            () => ArchiveAndPackInstaller.ExtractZipSafelyAsync(zipPath, dest, null, CancellationToken.None));
        Assert.False(File.Exists(Path.Combine(_tempRoot, "escape.txt")));
    }

    [Fact]
    public async Task ResumableDownloader_ResumesViaHttpRangeAndStripsAuthOnCrossHostRedirect()
    {
        byte[] payload = new byte[256 * 1024];
        new Random(42).NextBytes(payload);
        string expectedSha = Convert.ToHexString(SHA256.HashData(payload)).ToLowerInvariant();

        bool sawRedirectAuthHeaderOnSecondHost = false;
        bool sawRangeHeader = false;
        int requestCount = 0;

        var handler = new StubHttpMessageHandler((req, _) =>
        {
            requestCount++;
            if (req.RequestUri!.Host == "api.github.com")
            {
                Assert.Equal("Bearer", req.Headers.Authorization?.Scheme);
                Assert.Equal("secret-token", req.Headers.Authorization?.Parameter);
                var redirect = new HttpResponseMessage(HttpStatusCode.Found);
                redirect.Headers.Location = new Uri("https://objects.githubusercontent.com/signed/file.bin?sig=123");
                return Task.FromResult(redirect);
            }

            if (req.RequestUri.Host == "objects.githubusercontent.com")
            {
                if (req.Headers.Authorization is not null)
                    sawRedirectAuthHeaderOnSecondHost = true;

                long start = 0;
                if (req.Headers.Range?.Ranges.FirstOrDefault()?.From is long from)
                {
                    sawRangeHeader = true;
                    start = from;
                }

                // First attempt returns only the first 64 KiB and cuts off with 503 on next or partial write;
                // here we pre-seed 64 KiB on disk before calling DownloadFileAsync so it immediately resumes.
                var slice = payload[(int)start..];
                var resp = new HttpResponseMessage(start > 0 ? HttpStatusCode.PartialContent : HttpStatusCode.OK)
                {
                    Content = new ByteArrayContent(slice)
                };
                resp.Content.Headers.ContentLength = slice.Length;
                if (start > 0)
                    resp.Content.Headers.ContentRange = new ContentRangeHeaderValue(start, payload.Length - 1, payload.Length);
                return Task.FromResult(resp);
            }

            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NotFound));
        });

        using var downloader = new ResumableDownloader(handler);
        string dest = Path.Combine(_tempRoot, "resumed.bin");
        // Seed first 64 KiB as an interrupted prior download.
        await File.WriteAllBytesAsync(dest, payload[..(64 * 1024)]);

        bool ok = await downloader.DownloadFileAsync(
            url: "https://github.com/popicka70/iron-skies/releases/download/v1.0.2/file.bin",
            destinationPath: dest,
            expectedSize: payload.Length,
            githubToken: "secret-token",
            apiAssetUrl: "https://api.github.com/repos/popicka70/iron-skies/releases/assets/999",
            repoForGhFallback: null,
            tagForGhFallback: null,
            assetNameForGhFallback: null,
            progress: null,
            CancellationToken.None);

        Assert.True(ok);
        Assert.True(sawRangeHeader);
        Assert.False(sawRedirectAuthHeaderOnSecondHost);
        Assert.True(requestCount >= 2);
        Assert.Equal(expectedSha, await ArchiveAndPackInstaller.ComputeSha256Async(dest, CancellationToken.None));
    }

    [Fact]
    public async Task ReleaseMetadataResolver_SkipsWorldPckLatestRedirectAndFindsAppRelease()
    {
        var handler = new StubHttpMessageHandler((req, _) =>
        {
            string url = req.RequestUri!.ToString();
            if (url == "https://github.com/popicka70/iron-skies/releases/latest")
            {
                var r = new HttpResponseMessage(HttpStatusCode.Found);
                r.Headers.Location = new Uri("https://github.com/popicka70/iron-skies/releases/tag/world-pck-2026.12.19");
                return Task.FromResult(r);
            }

            if (url.StartsWith("https://api.github.com/repos/popicka70/iron-skies/releases?per_page=", StringComparison.Ordinal))
            {
                string json = """
                [
                  {
                    "tag_name": "world-pck-2026.12.19",
                    "draft": false,
                    "prerelease": false,
                    "assets": []
                  },
                  {
                    "tag_name": "v1.0.2",
                    "draft": false,
                    "prerelease": false,
                    "assets": [
                      {
                        "name": "iron-skies-1.0.2-windows-x86_64.zip",
                        "size": 123456,
                        "browser_download_url": "https://github.com/popicka70/iron-skies/releases/download/v1.0.2/iron-skies-1.0.2-windows-x86_64.zip",
                        "url": "https://api.github.com/repos/popicka70/iron-skies/releases/assets/1"
                      },
                      {
                        "name": "SHA256SUMS",
                        "size": 100,
                        "browser_download_url": "https://github.com/popicka70/iron-skies/releases/download/v1.0.2/SHA256SUMS",
                        "url": "https://api.github.com/repos/popicka70/iron-skies/releases/assets/2"
                      }
                    ]
                  }
                ]
                """;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent(json, Encoding.UTF8, "application/json")
                });
            }

            if (url.EndsWith("/SHA256SUMS", StringComparison.Ordinal))
            {
                string hash = new string('c', 64);
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent($"{hash}  iron-skies-1.0.2-windows-x86_64.zip\n")
                });
            }

            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NotFound));
        });

        using var dl = new ResumableDownloader(handler);
        var resolver = new ReleaseMetadataResolver(dl);
        var desc = await resolver.ResolveReleaseAsync(new InstallOptions
        {
            Repo = "popicka70/iron-skies",
            Platform = InstallerConstants.WindowsPlatform
        }, CancellationToken.None);

        Assert.Equal("v1.0.2", desc.Tag);
        Assert.Equal("1.0.2", desc.Version);
        Assert.Equal("iron-skies-1.0.2-windows-x86_64.zip", desc.ArchiveAssetName);
        Assert.Equal(new string('c', 64), desc.ArchiveSha256);
    }

    [Fact]
    public async Task InstallEngine_FullLifecycle_StarterUpgradeVerifyRepairUpdateAndUninstall()
    {
        string sourceDir = Path.Combine(_tempRoot, "release-src");
        string worldDir = Path.Combine(_tempRoot, "world-src");
        string installDir = Path.Combine(_tempRoot, "install-target");
        string userDataDir = Path.Combine(_tempRoot, "user-data");
        Directory.CreateDirectory(sourceDir);
        Directory.CreateDirectory(worldDir);
        Directory.CreateDirectory(userDataDir);
        await File.WriteAllTextAsync(Path.Combine(userDataDir, "settings.cfg"), "fullscreen=true\n");

        // Build mock world packs (one gzipped sim pack, one uncompressed visual pack).
        byte[] simPckBytes = Encoding.UTF8.GetBytes("GDPC-SIM-PAYLOAD-" + new string('S', 4096));
        string simPckSha = Sha256Hex(simPckBytes);
        string simGzPath = Path.Combine(worldDir, "world-sim-01.pck.gz");
        await using (var fs = File.Create(simGzPath))
        await using (var gz = new GZipStream(fs, CompressionLevel.Optimal))
            await gz.WriteAsync(simPckBytes);
        byte[] simGzBytes = await File.ReadAllBytesAsync(simGzPath);
        string simGzSha = Sha256Hex(simGzBytes);

        byte[] visPckBytes = Encoding.UTF8.GetBytes("GDPC-VIS-PAYLOAD-" + new string('V', 4096));
        string visPckSha = Sha256Hex(visPckBytes);
        string visPath = Path.Combine(worldDir, "world-vis-01.pck");
        await File.WriteAllBytesAsync(visPath, visPckBytes);

        var manifest = new WorldPacksManifest
        {
            Version = 1,
            Engine = "4.7.2",
            Release = new WorldPacksReleaseRef { Repo = "popicka70/iron-skies", Tag = "world-pck-test" },
            Profiles = new Dictionary<string, WorldPackProfile>
            {
                ["full"] = new() { Description = "Full", Roles = ["sim", "visual"] },
                ["server"] = new() { Description = "Server", Roles = ["sim"] }
            },
            Packs =
            [
                new WorldPackEntry
                {
                    Id = "world-sim-01",
                    Group = "sim",
                    Role = "sim",
                    Description = "Sim pack",
                    PckFile = "world-sim-01.pck",
                    PckBytes = simPckBytes.Length,
                    PckSha256 = simPckSha,
                    Asset = "world-sim-01.pck.gz",
                    Compression = "gzip",
                    DownloadBytes = simGzBytes.Length,
                    DownloadSha256 = simGzSha,
                    Tag = "world-pck-test",
                    Url = "https://example.invalid/world-sim-01.pck.gz"
                },
                new WorldPackEntry
                {
                    Id = "world-vis-01",
                    Group = "vis",
                    Role = "visual",
                    Description = "Visual pack",
                    PckFile = "world-vis-01.pck",
                    PckBytes = visPckBytes.Length,
                    PckSha256 = visPckSha,
                    Asset = "world-vis-01.pck",
                    Compression = "none",
                    DownloadBytes = visPckBytes.Length,
                    DownloadSha256 = visPckSha,
                    Tag = "world-pck-test",
                    Url = "https://example.invalid/world-vis-01.pck"
                }
            ]
        };

        string manifestJson = JsonSerializer.Serialize(manifest, new JsonSerializerOptions { WriteIndented = true });
        await File.WriteAllTextAsync(Path.Combine(sourceDir, "world-packs.json"), manifestJson);
        await File.WriteAllTextAsync(Path.Combine(worldDir, "world-packs.json"), manifestJson);

        // Create mock Windows v1.0.2 release zip with top-level wrapper folder.
        string zipPath = Path.Combine(sourceDir, "iron-skies-1.0.2-windows-x86_64.zip");
        using (var zip = ZipFile.Open(zipPath, ZipArchiveMode.Create))
        {
            WriteZipEntry(zip, "iron-skies-1.0.2-windows-x86_64/iron-skies.exe", "FAKE-EXE-1.0.2");
            WriteZipEntry(zip, "iron-skies-1.0.2-windows-x86_64/iron-skies.pck", "FAKE-PCK-1.0.2");
            WriteZipEntry(zip, "iron-skies-1.0.2-windows-x86_64/iron-skies.cmd", "@echo off\r\n");
            WriteZipEntry(zip, "iron-skies-1.0.2-windows-x86_64/world-packs.json", manifestJson);
            WriteZipEntry(zip, "iron-skies-1.0.2-windows-x86_64/packs/README.txt", "packs readme");
            WriteZipEntry(zip, "iron-skies-1.0.2-windows-x86_64/data_IronSkies.Game_windows_x86_64/old-stale.dll", "OLD");
        }
        string zipSha = await ArchiveAndPackInstaller.ComputeSha256Async(zipPath, CancellationToken.None);
        await File.WriteAllTextAsync(
            Path.Combine(sourceDir, "SHA256SUMS"),
            $"{zipSha}  iron-skies-1.0.2-windows-x86_64.zip\n");

        using var downloader = new ResumableDownloader();
        var engine = new InstallEngine(downloader);
        var platform = new NullPlatformIntegration(userDataDir);

        // 1. Starter install
        var starterRes = await engine.RunInstallAsync(new InstallOptions
        {
            TargetDirectory = installDir,
            Edition = InstallEdition.Starter,
            SourceDirectory = sourceDir,
            WorldSourceDirectory = worldDir
        }, platform, progress: null, CancellationToken.None);

        Assert.Equal("1.0.2", starterRes.Version);
        Assert.Equal(InstallEdition.Starter, starterRes.Edition);
        Assert.Equal(0, starterRes.PacksInstalledCount);
        Assert.True(File.Exists(Path.Combine(installDir, "iron-skies.exe")));
        Assert.True(File.Exists(Path.Combine(installDir, "data_IronSkies.Game_windows_x86_64", "old-stale.dll")));

        var state1 = InstallEngine.InspectExistingInstall(installDir);
        Assert.True(state1.IsInstalled);
        Assert.Equal(InstallEdition.Starter, state1.InstalledEdition);
        Assert.Equal("1.0.2", state1.InstalledVersion);

        // 2. Upgrade Normandy Starter -> Full Europe (ManagePacks skips re-extracting base app)
        var upgradeRes = await engine.RunInstallAsync(new InstallOptions
        {
            TargetDirectory = installDir,
            Action = InstallAction.ManagePacks,
            Edition = InstallEdition.Full,
            SourceDirectory = sourceDir,
            WorldSourceDirectory = worldDir
        }, platform, progress: null, CancellationToken.None);

        Assert.Equal(InstallEdition.Full, upgradeRes.Edition);
        Assert.Equal(2, upgradeRes.PacksInstalledCount);
        Assert.Equal(0, upgradeRes.PacksSkippedCount);

        // Verify packs SHA-256
        var verifyOk = await ArchiveAndPackInstaller.VerifyInstalledPacksAsync(
            manifest, InstallEdition.Full, Path.Combine(installDir, "packs"), CancellationToken.None);
        Assert.True(verifyOk.AllValid);
        Assert.Equal(2, verifyOk.VerifiedCount);

        // 3. Corrupt one pack, verify catches it, repair fixes only the corrupted pack
        await File.WriteAllTextAsync(Path.Combine(installDir, "packs", "world-vis-01.pck"), "CORRUPTED!");
        var verifyBad = await ArchiveAndPackInstaller.VerifyInstalledPacksAsync(
            manifest, InstallEdition.Full, Path.Combine(installDir, "packs"), CancellationToken.None);
        Assert.False(verifyBad.AllValid);
        Assert.Single(verifyBad.CorruptPacks);
        Assert.Equal("world-vis-01.pck", verifyBad.CorruptPacks[0]);

        var repairRes = await engine.RunInstallAsync(new InstallOptions
        {
            TargetDirectory = installDir,
            Action = InstallAction.ManagePacks,
            Edition = InstallEdition.Full,
            SourceDirectory = sourceDir,
            WorldSourceDirectory = worldDir
        }, platform, progress: null, CancellationToken.None);
        Assert.Equal(1, repairRes.PacksInstalledCount);
        Assert.Equal(1, repairRes.PacksSkippedCount);

        // 4. Update to v1.0.3 — removes stale DLL in data_IronSkies.Game_windows_x86_64, PRESERVES packs/*.pck!
        string sourceDir103 = Path.Combine(_tempRoot, "release-src-103");
        Directory.CreateDirectory(sourceDir103);
        string zip103 = Path.Combine(sourceDir103, "iron-skies-1.0.3-windows-x86_64.zip");
        using (var zip = ZipFile.Open(zip103, ZipArchiveMode.Create))
        {
            WriteZipEntry(zip, "iron-skies-1.0.3-windows-x86_64/iron-skies.exe", "FAKE-EXE-1.0.3");
            WriteZipEntry(zip, "iron-skies-1.0.3-windows-x86_64/world-packs.json", manifestJson);
            WriteZipEntry(zip, "iron-skies-1.0.3-windows-x86_64/data_IronSkies.Game_windows_x86_64/new.dll", "NEW");
        }
        await File.WriteAllTextAsync(Path.Combine(sourceDir103, "world-packs.json"), manifestJson);

        var updateRes = await engine.RunInstallAsync(new InstallOptions
        {
            TargetDirectory = installDir,
            Action = InstallAction.Update,
            Edition = InstallEdition.Full,
            SourceDirectory = sourceDir103,
            WorldSourceDirectory = worldDir
        }, platform, progress: null, CancellationToken.None);

        Assert.Equal("1.0.3", updateRes.Version);
        Assert.Equal(0, updateRes.PacksInstalledCount);
        Assert.Equal(2, updateRes.PacksSkippedCount); // World packs untouched!
        Assert.False(File.Exists(Path.Combine(installDir, "data_IronSkies.Game_windows_x86_64", "old-stale.dll")));
        Assert.True(File.Exists(Path.Combine(installDir, "data_IronSkies.Game_windows_x86_64", "new.dll")));

        // 5. Uninstall preserving user data (default)
        bool deferred = await engine.RunUninstallAsync(
            installDir,
            removeUserData: false,
            runningSelfExecutablePath: null,
            platform,
            progress: null,
            CancellationToken.None);

        Assert.False(deferred);
        Assert.False(Directory.Exists(installDir));
        Assert.True(File.Exists(Path.Combine(userDataDir, "settings.cfg"))); // Preserved!

        // 6. Uninstall with removeUserData = true deletes user data too
        Directory.CreateDirectory(installDir);
        string selfExe = Path.Combine(installDir, "IronSkies-Setup.exe");
        await File.WriteAllTextAsync(selfExe, "SELF");
        await File.WriteAllTextAsync(Path.Combine(installDir, "other.txt"), "OTHER");

        bool deferredSelf = await engine.RunUninstallAsync(
            installDir,
            removeUserData: true,
            runningSelfExecutablePath: selfExe,
            platform,
            progress: null,
            CancellationToken.None);

        Assert.True(deferredSelf);
        Assert.True(File.Exists(selfExe));
        Assert.False(File.Exists(Path.Combine(installDir, "other.txt")));
        Assert.False(Directory.Exists(userDataDir));
    }

    [Fact]
    public void AssessDiskSpace_AccountsForExistingVerifiedSizedPacks()
    {
        string installDir = Path.Combine(_tempRoot, "space-test");
        string packsDir = Path.Combine(installDir, "packs");
        Directory.CreateDirectory(packsDir);

        var manifest = new WorldPacksManifest
        {
            Profiles = new Dictionary<string, WorldPackProfile>
            {
                ["full"] = new() { Roles = ["sim"] }
            },
            Packs =
            [
                new WorldPackEntry
                {
                    Id = "p1", Role = "sim", PckFile = "p1.pck",
                    PckBytes = 1024, DownloadBytes = 512
                },
                new WorldPackEntry
                {
                    Id = "p2", Role = "sim", PckFile = "p2.pck",
                    PckBytes = 2048, DownloadBytes = 1024
                }
            ]
        };

        var before = InstallEngine.AssessDiskSpace(installDir, null, manifest, InstallEdition.Full, includeBaseApp: false, safetyHeadroomBytes: 0);
        Assert.Equal(1536, before.DownloadBytes);
        Assert.Equal(1024 + 2048 + 1024, before.RequiredBytes);

        // Place p1.pck at exact size — it should no longer count toward download or required disk space.
        File.WriteAllBytes(Path.Combine(packsDir, "p1.pck"), new byte[1024]);
        var after = InstallEngine.AssessDiskSpace(installDir, null, manifest, InstallEdition.Full, includeBaseApp: false, safetyHeadroomBytes: 0);
        Assert.Equal(1024, after.DownloadBytes);
        Assert.Equal(2048 + 1024, after.RequiredBytes);
    }

    private static void WriteZipEntry(ZipArchive zip, string path, string text)
    {
        var entry = zip.CreateEntry(path);
        using var writer = new StreamWriter(entry.Open(), Encoding.UTF8);
        writer.Write(text);
    }

    private static string Sha256Hex(byte[] bytes)
        => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();

    private sealed class StubHttpMessageHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> _handler;

        public StubHttpMessageHandler(Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> handler)
        {
            _handler = handler;
        }

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            => _handler(request, cancellationToken);
    }
}
