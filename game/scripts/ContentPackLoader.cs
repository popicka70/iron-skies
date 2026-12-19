using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game;

/// <summary>
/// First autoload in <c>project.godot</c>: mounts modular external world <c>.pck</c> packs
/// (ADR-0028) in <see cref="_EnterTree"/> before any scene or terrain catalog inspects
/// <c>res://assets/terrain/</c>.
/// </summary>
public sealed partial class ContentPackLoader : Node
{
    public static ContentPackLoader? Instance { get; private set; }

    private readonly List<string> _mountedPacks = new();
    private readonly List<string> _failedPacks = new();
    private bool _initialized;

    public IReadOnlyList<string> MountedPacks => _mountedPacks;

    public IReadOnlyList<string> FailedPacks => _failedPacks;

    public long MountedBytes { get; private set; }

    public override void _EnterTree()
    {
        Instance = this;
        MountDiscoveredPacks();
    }

    public override void _ExitTree()
    {
        if (Instance == this)
        {
            Instance = null;
        }
    }

    private void MountDiscoveredPacks()
    {
        if (_initialized)
        {
            return;
        }

        _initialized = true;

        // Godot 4 uses "template" (not Godot 3's removed "standalone") for exported builds.
        bool isStandalone = OS.HasFeature("template");
        string? exeDir = null;
        try
        {
            string exePath = OS.GetExecutablePath();
            if (!string.IsNullOrWhiteSpace(exePath))
            {
                exeDir = Path.GetDirectoryName(exePath);
            }
        }
        catch (Exception)
        {
            exeDir = null;
        }

        string? userPacksDir = null;
        try
        {
            userPacksDir = ProjectSettings.GlobalizePath("user://packs");
        }
        catch (Exception)
        {
            userPacksDir = null;
        }

        string[] userArgs = OS.GetCmdlineUserArgs();
        string? envPacksDir = System.Environment.GetEnvironmentVariable(ContentPackDiscovery.PacksDirEnvVar);

        IReadOnlyList<string> packFiles = ContentPackDiscovery.DiscoverPackFiles(
            userArgs,
            isStandalone,
            exeDir,
            userPacksDir,
            envPacksDir);

        if (packFiles.Count == 0)
        {
            return;
        }

        long startTs = Stopwatch.GetTimestamp();
        long totalBytes = 0;

        for (int i = 0; i < packFiles.Count; i++)
        {
            string packPath = packFiles[i];
            bool ok = ProjectSettings.LoadResourcePack(packPath, replaceFiles: true);
            if (ok)
            {
                _mountedPacks.Add(packPath);
                try
                {
                    totalBytes += new FileInfo(packPath).Length;
                }
                catch (Exception)
                {
                    // Ignore stat errors after successful mount.
                }
            }
            else
            {
                _failedPacks.Add(packPath);
                GD.PushWarning($"[packs] Failed to mount content pack: {packPath}");
            }
        }

        MountedBytes = totalBytes;
        double elapsedMs = Stopwatch.GetElapsedTime(startTs).TotalMilliseconds;
        double gib = totalBytes / (1024.0 * 1024.0 * 1024.0);
        GD.Print($"[packs] Mounted {_mountedPacks.Count}/{packFiles.Count} content pack(s) ({gib:F2} GiB) in {elapsedMs:F1} ms");
    }
}
