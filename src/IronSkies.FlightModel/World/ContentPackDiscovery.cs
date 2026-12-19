using System;
using System.Collections.Generic;
using System.IO;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Deterministic, engine-free discovery of external Godot <c>.pck</c> world-content packs
/// (ADR-0028). Search order:
/// <list type="number">
///   <item>Explicit <c>--packs-dir &lt;path&gt;</c> CLI option(s) (repeatable).</item>
///   <item><c>IRON_SKIES_PACKS_DIR</c> environment variable (path-separator delimited).</item>
///   <item>Standalone defaults: <c>&lt;executable-dir&gt;/packs</c>, then <c>user://packs</c>.</item>
/// </list>
/// Passing <c>--no-packs</c> disables all external pack discovery.
/// </summary>
public static class ContentPackDiscovery
{
    public const string PacksDirFlag = "--packs-dir";
    public const string NoPacksFlag = "--no-packs";
    public const string PacksDirEnvVar = "IRON_SKIES_PACKS_DIR";

    public static IReadOnlyList<string> ResolveSearchDirectories(
        IReadOnlyList<string> userArgs,
        bool isStandalone,
        string? executableDirectory,
        string? userPacksDirectory,
        string? envPacksDir = null)
    {
        if (HasFlag(userArgs, NoPacksFlag))
        {
            return Array.Empty<string>();
        }

        var result = new List<string>();
        StringComparer pathComparer = OperatingSystem.IsWindows()
            ? StringComparer.OrdinalIgnoreCase
            : StringComparer.Ordinal;
        var seen = new HashSet<string>(pathComparer);

        void TryAdd(string? raw)
        {
            if (string.IsNullOrWhiteSpace(raw))
            {
                return;
            }

            string trimmed = raw.Trim();
            string full;
            try
            {
                full = Path.GetFullPath(trimmed);
            }
            catch (Exception)
            {
                return;
            }

            if (seen.Add(full))
            {
                result.Add(full);
            }
        }

        for (int i = 0; i < userArgs.Count; i++)
        {
            string arg = userArgs[i];
            if (string.Equals(arg, PacksDirFlag, StringComparison.Ordinal) && i + 1 < userArgs.Count)
            {
                TryAdd(userArgs[++i]);
            }
            else if (arg.StartsWith(PacksDirFlag + "=", StringComparison.Ordinal))
            {
                TryAdd(arg[(PacksDirFlag.Length + 1)..]);
            }
        }

        if (!string.IsNullOrWhiteSpace(envPacksDir))
        {
            foreach (string part in envPacksDir.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
            {
                TryAdd(part);
            }
        }

        if (isStandalone)
        {
            if (!string.IsNullOrWhiteSpace(executableDirectory))
            {
                TryAdd(Path.Combine(executableDirectory, "packs"));
            }

            TryAdd(userPacksDirectory);
        }

        return result;
    }

    public static IReadOnlyList<string> DiscoverPackFiles(
        IReadOnlyList<string> userArgs,
        bool isStandalone,
        string? executableDirectory,
        string? userPacksDirectory,
        string? envPacksDir = null)
    {
        IReadOnlyList<string> dirs = ResolveSearchDirectories(
            userArgs, isStandalone, executableDirectory, userPacksDirectory, envPacksDir);
        if (dirs.Count == 0)
        {
            return Array.Empty<string>();
        }

        StringComparer pathComparer = OperatingSystem.IsWindows()
            ? StringComparer.OrdinalIgnoreCase
            : StringComparer.Ordinal;
        var seenFiles = new HashSet<string>(pathComparer);
        var packs = new List<string>();

        for (int d = 0; d < dirs.Count; d++)
        {
            string dir = dirs[d];
            if (!Directory.Exists(dir))
            {
                continue;
            }

            string[] entries;
            try
            {
                entries = Directory.GetFiles(dir, "*.pck", SearchOption.TopDirectoryOnly);
            }
            catch (Exception)
            {
                continue;
            }

            Array.Sort(entries, (a, b) =>
                StringComparer.Ordinal.Compare(Path.GetFileName(a), Path.GetFileName(b)));

            for (int i = 0; i < entries.Length; i++)
            {
                string full;
                try
                {
                    full = Path.GetFullPath(entries[i]);
                }
                catch (Exception)
                {
                    continue;
                }

                if (seenFiles.Add(full))
                {
                    packs.Add(full);
                }
            }
        }

        return packs;
    }

    private static bool HasFlag(IReadOnlyList<string> args, string flag)
    {
        for (int i = 0; i < args.Count; i++)
        {
            if (string.Equals(args[i], flag, StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }
}
