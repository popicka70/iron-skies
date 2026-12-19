using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ContentPackDiscoveryTests : IDisposable
{
    private readonly string _tempRoot;

    public ContentPackDiscoveryTests()
    {
        _tempRoot = Path.Combine(Path.GetTempPath(), $"iron-skies-packs-test-{Guid.NewGuid():N}");
        Directory.CreateDirectory(_tempRoot);
    }

    public void Dispose()
    {
        try
        {
            if (Directory.Exists(_tempRoot))
            {
                Directory.Delete(_tempRoot, recursive: true);
            }
        }
        catch (Exception)
        {
            // Best-effort cleanup.
        }
    }

    [Fact]
    public void EditorRunWithoutFlags_MountsNothing()
    {
        string exeDir = Path.Combine(_tempRoot, "exe");
        string exePacks = Path.Combine(exeDir, "packs");
        Directory.CreateDirectory(exePacks);
        File.WriteAllBytes(Path.Combine(exePacks, "world-a.pck"), Array.Empty<byte>());

        IReadOnlyList<string> packs = ContentPackDiscovery.DiscoverPackFiles(
            Array.Empty<string>(),
            isStandalone: false,
            executableDirectory: exeDir,
            userPacksDirectory: Path.Combine(_tempRoot, "user-packs"));

        Assert.Empty(packs);
    }

    [Fact]
    public void StandaloneRun_OrdersExePacksBeforeUserPacks_SortedDeterministically()
    {
        string exeDir = Path.Combine(_tempRoot, "exe");
        string exePacks = Path.Combine(exeDir, "packs");
        string userPacks = Path.Combine(_tempRoot, "user-packs");
        Directory.CreateDirectory(exePacks);
        Directory.CreateDirectory(userPacks);

        File.WriteAllBytes(Path.Combine(exePacks, "world-b.pck"), Array.Empty<byte>());
        File.WriteAllBytes(Path.Combine(exePacks, "world-a.pck"), Array.Empty<byte>());
        File.WriteAllBytes(Path.Combine(exePacks, "ignore.txt"), Array.Empty<byte>());
        File.WriteAllBytes(Path.Combine(userPacks, "world-c.pck"), Array.Empty<byte>());

        IReadOnlyList<string> packs = ContentPackDiscovery.DiscoverPackFiles(
            Array.Empty<string>(),
            isStandalone: true,
            executableDirectory: exeDir,
            userPacksDirectory: userPacks);

        Assert.Equal(3, packs.Count);
        Assert.Equal("world-a.pck", Path.GetFileName(packs[0]));
        Assert.Equal("world-b.pck", Path.GetFileName(packs[1]));
        Assert.Equal("world-c.pck", Path.GetFileName(packs[2]));
    }

    [Fact]
    public void ExplicitPacksDirAndEnvVar_WorkInNonStandaloneAndDeduplicate()
    {
        string cliDir = Path.Combine(_tempRoot, "cli-packs");
        string envDir = Path.Combine(_tempRoot, "env-packs");
        Directory.CreateDirectory(cliDir);
        Directory.CreateDirectory(envDir);

        File.WriteAllBytes(Path.Combine(cliDir, "01.pck"), Array.Empty<byte>());
        File.WriteAllBytes(Path.Combine(envDir, "02.pck"), Array.Empty<byte>());

        string[] args = { "--packs-dir", cliDir, $"--packs-dir={cliDir}" };
        IReadOnlyList<string> packs = ContentPackDiscovery.DiscoverPackFiles(
            args,
            isStandalone: false,
            executableDirectory: null,
            userPacksDirectory: null,
            envPacksDir: $"{envDir}{Path.PathSeparator}{cliDir}");

        Assert.Equal(2, packs.Count);
        Assert.Equal("01.pck", Path.GetFileName(packs[0]));
        Assert.Equal("02.pck", Path.GetFileName(packs[1]));
    }

    [Fact]
    public void NoPacksFlag_DisablesAllDiscovery()
    {
        string cliDir = Path.Combine(_tempRoot, "cli-packs");
        Directory.CreateDirectory(cliDir);
        File.WriteAllBytes(Path.Combine(cliDir, "01.pck"), Array.Empty<byte>());

        IReadOnlyList<string> packs = ContentPackDiscovery.DiscoverPackFiles(
            new[] { "--packs-dir", cliDir, "--no-packs" },
            isStandalone: true,
            executableDirectory: _tempRoot,
            userPacksDirectory: cliDir,
            envPacksDir: cliDir);

        Assert.Empty(packs);
    }
}
