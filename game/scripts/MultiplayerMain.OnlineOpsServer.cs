using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain
{
    private const string BuiltInOperationsResDir = "res://assets/online_operations";

    /// <summary>
    /// Fixed indices 0..3 preserve legacy wire compatibility for M0 free-flight, destruction,
    /// and globe smoke tests; all remaining flyable aircraft follow sorted deterministically by ID.
    /// </summary>
    private static readonly string[] LegacyRosterPrefixIds =
    {
        "spitfire-mk9",
        "bf109-g6",
        "spitfire-mk14",
        "b17g",
    };

    private OnlineOpsServerConfig? _pendingOnlineOpsConfig;

    private static AircraftDefinition[] BuildMultiplayerRoster()
    {
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var definitions = new List<AircraftDefinition>(48);

        for (int i = 0; i < LegacyRosterPrefixIds.Length; i++)
        {
            string id = LegacyRosterPrefixIds[i];
            if (seen.Add(id))
            {
                definitions.Add(LoadAircraft(id));
            }
        }

        IReadOnlyList<AircraftCatalogEntry> catalog = AircraftRegistry.All;
        var extraIds = new List<string>(catalog.Count);
        for (int i = 0; i < catalog.Count; i++)
        {
            string id = catalog[i].Id;
            if (seen.Add(id))
            {
                extraIds.Add(id);
            }
        }

        extraIds.Sort(StringComparer.Ordinal);
        for (int i = 0; i < extraIds.Count && definitions.Count < 256; i++)
        {
            definitions.Add(LoadAircraft(extraIds[i]));
        }

        return definitions.ToArray();
    }

    private static byte ResolveLocalAircraftType(AircraftDefinition[] definitions, string? requested)
    {
        if (definitions.Length == 0 || string.IsNullOrWhiteSpace(requested))
        {
            return 0;
        }

        string normalized = requested.Trim();
        if (string.Equals(normalized, "bf109", StringComparison.OrdinalIgnoreCase))
        {
            normalized = "bf109-g6";
        }

        for (int i = 0; i < definitions.Length && i <= byte.MaxValue; i++)
        {
            if (string.Equals(definitions[i].Id, normalized, StringComparison.OrdinalIgnoreCase))
            {
                return (byte)i;
            }
        }

        return 0;
    }

    private bool TryPrepareServerOnlineOps(ref MissionDate? missionDate)
    {
        _pendingOnlineOpsConfig = null;
        string? rawOperation = ReadOption("--operation");
        string? rawPlaylist = ReadOption("--operation-playlist");
        if (string.IsNullOrWhiteSpace(rawOperation) && string.IsNullOrWhiteSpace(rawPlaylist))
        {
            return true;
        }

        int maxBalance = CoalitionPlaneset.DefaultMaxImbalance;
        if (ReadOption("--coalition-balance") is { } rawBalance)
        {
            if (!int.TryParse(rawBalance, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsedBal)
                || parsedBal < 0 || parsedBal > NetworkServer.MaxPlayers)
            {
                GD.PushError($"[online-ops] Invalid --coalition-balance '{rawBalance}' (expected integer 0..{NetworkServer.MaxPlayers}).");
                return false;
            }

            maxBalance = parsedBal;
        }

        double cooldownSeconds = CoalitionPlaneset.DefaultSideSwitchCooldownSeconds;
        if (ReadOption("--side-switch-cooldown-s") is { } rawCooldown)
        {
            if (!double.TryParse(rawCooldown, NumberStyles.Float, CultureInfo.InvariantCulture, out double parsedCd)
                || !double.IsFinite(parsedCd) || parsedCd < 0.0 || parsedCd > 86_400.0)
            {
                GD.PushError($"[online-ops] Invalid --side-switch-cooldown-s '{rawCooldown}' (expected number 0..86400).");
                return false;
            }

            cooldownSeconds = parsedCd;
        }

        string? rawOpsDir = ReadOption("--operations-dir");
        string? overlayDir = string.IsNullOrWhiteSpace(rawOpsDir) ? null : Path.GetFullPath(rawOpsDir.Trim());
        if (overlayDir is not null && !Directory.Exists(overlayDir))
        {
            GD.PushWarning($"[online-ops] --operations-dir '{overlayDir}' does not exist; using built-in operations only.");
            overlayDir = null;
        }

        OperationCatalog catalog;
        try
        {
            catalog = LoadOperationCatalog(overlayDir);
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-ops] Failed to load operation catalog: {ex.Message}");
            return false;
        }

        IReadOnlyList<OperationDefinition> operations;
        bool loopPlaylist = true;
        try
        {
            if (!string.IsNullOrWhiteSpace(rawPlaylist))
            {
                string trimmedPlaylist = rawPlaylist.Trim();
                OperationPlaylist playlist;
                if (File.Exists(trimmedPlaylist))
                {
                    playlist = OperationPlaylist.Parse(File.ReadAllText(trimmedPlaylist, Encoding.UTF8));
                }
                else if (trimmedPlaylist.Contains(',', StringComparison.Ordinal))
                {
                    playlist = OperationPlaylist.FromIds(
                        trimmedPlaylist.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries),
                        loop: true);
                }
                else
                {
                    GD.PushError($"[online-ops] --operation-playlist '{trimmedPlaylist}' not found.");
                    return false;
                }

                loopPlaylist = playlist.Loop;
                operations = catalog.ResolvePlaylist(playlist);
            }
            else
            {
                OperationDefinition single = catalog.LoadByIdOrPath(rawOperation!.Trim());
                operations = new[] { single };
            }
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-ops] Failed to resolve operation(s): {ex.Message}");
            return false;
        }

        int simHumanOverride = 0;
        if (ReadOption("--sim-human-count") is { } rawSimHumans)
        {
            if (!int.TryParse(rawSimHumans, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsedSim)
                || parsedSim < 0 || parsedSim > NetworkServer.MaxPlayers)
            {
                GD.PushError($"[online-ops] Invalid --sim-human-count '{rawSimHumans}' (expected integer 0..{NetworkServer.MaxPlayers}).");
                return false;
            }

            simHumanOverride = parsedSim;
        }

        int testSeadSiteId = 0;
        if (ReadOption("--online-test-sead-site") is { } rawSeadSite
            && int.TryParse(rawSeadSite, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsedSead)
            && parsedSead > 0)
        {
            testSeadSiteId = parsedSead;
        }

        _pendingOnlineOpsConfig = new OnlineOpsServerConfig
        {
            Operations = operations,
            LoopPlaylist = loopPlaylist,
            MaxCoalitionImbalance = maxBalance,
            SideSwitchCooldownSeconds = cooldownSeconds,
            SimulatedHumanCountOverride = simHumanOverride,
            FastTestTimers = HasFlag("--online-test-fast-timers"),
            TestSeadSiteId = testSeadSiteId,
        };

        if (missionDate is null)
        {
            missionDate = operations[0].MissionDate;
        }

        return true;
    }

    private bool ConfigureServerOnlineOps(NetworkServer server)
    {
        if (_pendingOnlineOpsConfig is null)
        {
            server.OnlineOpsConfig = null;
            return true;
        }

        server.OnlineOpsConfig = _pendingOnlineOpsConfig with
        {
            AirfieldCatalog = Airfield.LoadCatalog(),
        };
        return true;
    }

    private WeatherPreset ResolveServerWeatherForStartup(
        out ulong weatherSeed,
        double? cliTimeOfDay,
        int? cliDayOfYear,
        ref double? serverTimeOfDay,
        ref int serverDayOfYear)
    {
        if (_pendingOnlineOpsConfig is { Operations.Count: > 0 } cfg)
        {
            OperationDefinition op = cfg.Operations[0];
            if (cliTimeOfDay is null)
            {
                serverTimeOfDay = op.UtcStartHour;
            }

            if (cliDayOfYear is null)
            {
                serverDayOfYear = op.MissionDate.DayOfYear;
            }

            if (ReadOption("--weather") is null && ReadOption("--weather-situation") is null)
            {
                WeatherPreset opWeather = NetworkServer.ResolveOperationWeather(op, out weatherSeed);
                return WeatherPresetDiscovery.ApplyCliOverrides(opWeather, ReadOption);
            }
        }

        return LoadWeatherPreset(out weatherSeed);
    }

    private static OperationCatalog LoadOperationCatalog(string? overlayDir)
    {
        string builtInDir = ProjectSettings.GlobalizePath(BuiltInOperationsResDir);
        if (!string.IsNullOrWhiteSpace(builtInDir) && Directory.Exists(builtInDir))
        {
            return OperationCatalog.LoadFromDirectories(builtInDir, overlayDir);
        }

        // Exported .pck builds serve built-in operations through Godot's virtual filesystem.
        var loaded = new List<OperationDefinition>();
        string[] resFiles = DirAccess.GetFilesAt(BuiltInOperationsResDir);
        Array.Sort(resFiles, StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < resFiles.Length; i++)
        {
            if (!resFiles[i].EndsWith(".json", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            string resPath = $"{BuiltInOperationsResDir}/{resFiles[i]}";
            if (!Godot.FileAccess.FileExists(resPath))
            {
                continue;
            }

            loaded.Add(OperationDefinition.Parse(Godot.FileAccess.GetFileAsString(resPath)));
        }

        if (!string.IsNullOrWhiteSpace(overlayDir) && Directory.Exists(overlayDir))
        {
            OperationCatalog overlay = OperationCatalog.LoadFromDirectories(overlayDir);
            for (int i = 0; i < overlay.Operations.Count; i++)
            {
                loaded.Add(overlay.Operations[i]);
            }
        }

        return new OperationCatalog(loaded, allowOverride: true);
    }
}
