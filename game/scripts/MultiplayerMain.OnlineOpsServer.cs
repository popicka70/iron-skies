using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Net;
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

        OnlineCampaignMode campaignMode = OnlineCampaignMode.Rotating;
        if (ReadOption("--campaign-mode") is { } rawCampaignMode)
        {
            string normalizedMode = rawCampaignMode.Trim();
            if (string.Equals(normalizedMode, "rotating", StringComparison.OrdinalIgnoreCase))
            {
                campaignMode = OnlineCampaignMode.Rotating;
            }
            else if (string.Equals(normalizedMode, "dynamic", StringComparison.OrdinalIgnoreCase))
            {
                campaignMode = OnlineCampaignMode.Dynamic;
            }
            else
            {
                GD.PushError($"[online-campaign] Invalid --campaign-mode '{rawCampaignMode}' (expected 'rotating' or 'dynamic').");
                return false;
            }
        }

        string? rawCampaignDb = ReadOption("--campaign-db");
        string? campaignDbPath = string.IsNullOrWhiteSpace(rawCampaignDb)
            ? null
            : Path.GetFullPath(rawCampaignDb.Trim());

        string? rawLogbookDb = ReadOption("--logbook-db");
        string? logbookDbPath = string.IsNullOrWhiteSpace(rawLogbookDb)
            ? null
            : Path.GetFullPath(rawLogbookDb.Trim());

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
        OperationPlaylist playlist;
        try
        {
            if (!string.IsNullOrWhiteSpace(rawPlaylist))
            {
                if (!TryLoadOperationPlaylist(rawPlaylist, overlayDir, out OperationPlaylist? loadedPlaylist, out string plErr)
                    || loadedPlaylist is null)
                {
                    GD.PushError($"[online-ops] {plErr}");
                    return false;
                }

                playlist = loadedPlaylist;
                operations = catalog.ResolvePlaylist(playlist);
                if (_globe && operations.Count > 1)
                {
                    var installedOps = new List<OperationDefinition>(operations.Count);
                    var installedIds = new List<string>(operations.Count);
                    for (int oi = 0; oi < operations.Count; oi++)
                    {
                        string opTheatre = TheatreCatalog.Resolve(operations[oi].Theatre);
                        if (TheatreCatalog.SupportsGlobe(opTheatre))
                        {
                            installedOps.Add(operations[oi]);
                            installedIds.Add(operations[oi].Id);
                        }
                        else
                        {
                            GD.PushWarning($"[online-ops] Skipping playlist operation '{operations[oi].Id}': globe theatre '{opTheatre}' pack is not installed on this host.");
                        }
                    }

                    if (installedOps.Count == 0)
                    {
                        GD.PushError($"[online-ops] None of the operations in playlist '{playlist.Id}' have an installed globe theatre pack.");
                        return false;
                    }

                    if (installedOps.Count < operations.Count)
                    {
                        operations = installedOps;
                        playlist = new OperationPlaylist(
                            playlist.Version, playlist.Id, playlist.Loop, installedIds.ToArray(), playlist.Title);
                    }
                }
                if (!string.IsNullOrWhiteSpace(rawOperation)
                    && !playlist.TrySelectOperation(rawOperation.Trim()))
                {
                    GD.PushError($"[online-ops] --operation '{rawOperation.Trim()}' is not in playlist '{playlist.Id}'.");
                    return false;
                }
            }
            else
            {
                OperationDefinition single = catalog.LoadByIdOrPath(rawOperation!.Trim());
                operations = new[] { single };
                playlist = OperationPlaylist.CreateSingleOperationFallback(single.Id);
            }
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-ops] Failed to resolve operation(s): {ex.Message}");
            return false;
        }

        OperationDefinition initialOp = operations[playlist.CurrentIndex];

        OnlinePlayMode? playModeOverride = null;
        if (ReadOption("--play-mode") is { } rawPlayMode)
        {
            if (!OnlineMissionModeHelpers.TryParsePlayMode(rawPlayMode, out OnlinePlayMode parsedPlayMode))
            {
                GD.PushError($"[online-ops] Invalid --play-mode '{rawPlayMode}' (expected 'pvp' or 'coop').");
                return false;
            }

            playModeOverride = parsedPlayMode;
        }

        string? coopCoalitionOverride = null;
        if (ReadOption("--coop-side") is { } rawCoopSide)
        {
            string trimmedSide = rawCoopSide.Trim();
            if (string.IsNullOrEmpty(trimmedSide))
            {
                GD.PushError("[online-ops] Invalid --coop-side: value must not be empty.");
                return false;
            }

            if (playModeOverride == OnlinePlayMode.Competitive)
            {
                GD.PushError("[online-ops] Invalid --coop-side: cannot be combined with --play-mode pvp.");
                return false;
            }

            int matchedSideIdx = initialOp.FindCoalitionIndex(trimmedSide);
            if (matchedSideIdx < 0)
            {
                GD.PushError($"[online-ops] Invalid --coop-side '{trimmedSide}' for operation '{initialOp.Id}'.");
                return false;
            }

            coopCoalitionOverride = initialOp.Coalitions[matchedSideIdx].Id;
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

        if (campaignMode == OnlineCampaignMode.Dynamic && string.IsNullOrWhiteSpace(campaignDbPath))
        {
            campaignDbPath = Path.GetFullPath(ProjectSettings.GlobalizePath("user://campaign.db"));
        }

        MissionDate? restoredMissionDate = null;
        ulong? restoredWeatherSeed = null;
        if (campaignMode == OnlineCampaignMode.Dynamic
            && !string.IsNullOrWhiteSpace(campaignDbPath)
            && File.Exists(campaignDbPath))
        {
            try
            {
                using var probe = new OnlineCampaignStore(campaignDbPath, startBackgroundWriter: false);
                if (probe.TryLoad(out OnlineCampaignSnapshot? snap, out _)
                    && snap is not null
                    && string.Equals(snap.Meta.OperationId, initialOp.Id, StringComparison.OrdinalIgnoreCase))
                {
                    restoredMissionDate = snap.Meta.MissionDate;
                    restoredWeatherSeed = snap.Meta.WeatherSeed;
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[online-campaign] Could not pre-read campaign DB '{campaignDbPath}': {ex.Message}");
            }
        }

        _pendingOnlineOpsConfig = new OnlineOpsServerConfig
        {
            Operations = operations,
            Playlist = playlist,
            LoopPlaylist = playlist.Loop,
            MaxCoalitionImbalance = maxBalance,
            SideSwitchCooldownSeconds = cooldownSeconds,
            PlayModeOverride = playModeOverride,
            CoopCoalitionOverride = coopCoalitionOverride,
            SimulatedHumanCountOverride = simHumanOverride,
            FastTestTimers = HasFlag("--online-test-fast-timers"),
            TestSeadSiteId = testSeadSiteId,
            CampaignMode = campaignMode,
            CampaignDbPath = campaignDbPath,
            LogbookDbPath = logbookDbPath,
            TestCampaignScenario = HasFlag("--online-test-campaign-scenario"),
            TestPlaylistScenario = HasFlag("--online-test-playlist-scenario"),
            RestoredMissionDate = restoredMissionDate,
            RestoredWeatherSeed = restoredWeatherSeed,
        };

        if (missionDate is null)
        {
            missionDate = restoredMissionDate ?? initialOp.MissionDate;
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
            AirfieldCatalog = Airfield.RegisteredCatalog ?? Airfield.LoadCatalog(),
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
            OperationDefinition op = cfg.InitialOperation;
            MissionDate effectiveDate = cfg.RestoredMissionDate ?? op.MissionDate;
            if (cliTimeOfDay is null)
            {
                serverTimeOfDay = op.UtcStartHour;
            }

            if (cliDayOfYear is null)
            {
                serverDayOfYear = effectiveDate.DayOfYear;
            }

            if (ReadOption("--weather") is null && ReadOption("--weather-situation") is null)
            {
                WeatherPreset opWeather = NetworkServer.ResolveOperationWeather(op, out weatherSeed, cfg.RestoredWeatherSeed);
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
            if (!resFiles[i].EndsWith(".json", StringComparison.OrdinalIgnoreCase)
                || OperationPlaylist.IsPlaylistFileName(resFiles[i]))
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

    private static bool TryLoadOperationPlaylist(
        string rawPlaylist, string? overlayDir, out OperationPlaylist? playlist, out string error)
    {
        playlist = null;
        string trimmed = rawPlaylist.Trim();
        if (File.Exists(trimmed))
        {
            return OperationPlaylist.TryLoadFromFile(trimmed, out playlist, out error);
        }

        bool hasDirSep = trimmed.Contains('/', StringComparison.Ordinal) || trimmed.Contains('\\', StringComparison.Ordinal);
        if (!hasDirSep)
        {
            string withExt = trimmed.EndsWith(".json", StringComparison.OrdinalIgnoreCase) ? trimmed : trimmed + ".json";
            if (!string.IsNullOrWhiteSpace(overlayDir))
            {
                string overlayCandidate = Path.Combine(overlayDir, withExt);
                if (File.Exists(overlayCandidate))
                {
                    return OperationPlaylist.TryLoadFromFile(overlayCandidate, out playlist, out error);
                }
            }

            string builtInDir = ProjectSettings.GlobalizePath(BuiltInOperationsResDir);
            if (!string.IsNullOrWhiteSpace(builtInDir))
            {
                string builtInCandidate = Path.Combine(builtInDir, withExt);
                if (File.Exists(builtInCandidate))
                {
                    return OperationPlaylist.TryLoadFromFile(builtInCandidate, out playlist, out error);
                }
            }

            string resCandidate = $"{BuiltInOperationsResDir}/{withExt}";
            if (Godot.FileAccess.FileExists(resCandidate))
            {
                return OperationPlaylist.TryParseJson(Godot.FileAccess.GetFileAsString(resCandidate), out playlist, out error);
            }
        }

        if (trimmed.Contains(',', StringComparison.Ordinal))
        {
            playlist = OperationPlaylist.FromIds(
                trimmed.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries),
                loop: true);
            error = string.Empty;
            return true;
        }

        error = $"--operation-playlist '{trimmed}' not found.";
        return false;
    }

    private bool ConfigureServerSecurity(NetworkServer server)
    {
        bool enabled = !HasFlag("--security-disabled");
        bool rateLimitLoopback = HasFlag("--rate-limit-loopback");

        int maxConnects10 = 8;
        if (ReadOption("--security-max-connects-10s") is { } rawMaxConn)
        {
            if (!int.TryParse(rawMaxConn, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsed)
                || parsed < 1 || parsed > 1000)
            {
                GD.PushError($"[security] Invalid --security-max-connects-10s '{rawMaxConn}' (expected 1..1000).");
                return false;
            }

            maxConnects10 = parsed;
        }

        int maxAuthFails = 5;
        if (ReadOption("--security-max-auth-fails") is { } rawAuthFails)
        {
            if (!int.TryParse(rawAuthFails, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsed)
                || parsed < 1 || parsed > 100)
            {
                GD.PushError($"[security] Invalid --security-max-auth-fails '{rawAuthFails}' (expected 1..100).");
                return false;
            }

            maxAuthFails = parsed;
        }

        long firstBanSeconds = 900;
        if (ReadOption("--security-ban-seconds") is { } rawBanSec)
        {
            if (!long.TryParse(rawBanSec, NumberStyles.Integer, CultureInfo.InvariantCulture, out long parsed)
                || parsed < 10 || parsed > 604_800)
            {
                GD.PushError($"[security] Invalid --security-ban-seconds '{rawBanSec}' (expected 10..604800).");
                return false;
            }

            firstBanSeconds = parsed;
        }

        List<string> rawTrusted = ReadOptions("--trusted-ip");
        var trustedIps = new List<string>(rawTrusted.Count);
        for (int i = 0; i < rawTrusted.Count; i++)
        {
            string entry = rawTrusted[i].Trim();
            if (entry.Length == 0) continue;
            if (!ServerIngressGuard.TryValidateIpOrCidr(entry))
            {
                GD.PushError($"[security] Invalid --trusted-ip '{entry}' (expected IPv4/IPv6 address or CIDR).");
                return false;
            }

            trustedIps.Add(entry);
        }

        ServerRollingLogConfig? rollingLog = null;
        string? rawLogDir = ReadOption("--log-dir");
        int logMaxMb = ServerRollingLogConfig.DefaultMaxFileSizeMb;
        int logMaxFiles = ServerRollingLogConfig.DefaultMaxFilesPerStream;
        int logMaxDays = ServerRollingLogConfig.DefaultMaxAgeDays;

        if (ReadOption("--log-max-mb") is { } rawMb)
        {
            if (!int.TryParse(rawMb, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsed)
                || parsed < 1 || parsed > 256)
            {
                GD.PushError($"[security] Invalid --log-max-mb '{rawMb}' (expected 1..256).");
                return false;
            }

            logMaxMb = parsed;
        }

        if (ReadOption("--log-max-files") is { } rawFiles)
        {
            if (!int.TryParse(rawFiles, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsed)
                || parsed < 1 || parsed > 100)
            {
                GD.PushError($"[security] Invalid --log-max-files '{rawFiles}' (expected 1..100).");
                return false;
            }

            logMaxFiles = parsed;
        }

        if (ReadOption("--log-max-days") is { } rawDays)
        {
            if (!int.TryParse(rawDays, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsed)
                || parsed < 1 || parsed > 365)
            {
                GD.PushError($"[security] Invalid --log-max-days '{rawDays}' (expected 1..365).");
                return false;
            }

            logMaxDays = parsed;
        }

        if (!string.IsNullOrWhiteSpace(rawLogDir))
        {
            rollingLog = new ServerRollingLogConfig
            {
                LogDirectory = Path.GetFullPath(rawLogDir.Trim()),
                MaxFileSizeMb = logMaxMb,
                MaxFilesPerStream = logMaxFiles,
                MaxAgeDays = logMaxDays,
            };
        }

        server.SecurityConfig = new ServerSecurityConfig
        {
            Ingress = new ServerIngressConfig
            {
                Enabled = enabled,
                RateLimitLoopback = rateLimitLoopback,
                MaxConnectsPer10Seconds = maxConnects10,
                MaxConnectsPer60Seconds = System.Math.Max(24, maxConnects10 * 3),
                MaxAuthFailuresPer60Seconds = maxAuthFails,
                FirstBanSeconds = firstBanSeconds,
                SecondBanSeconds = System.Math.Max(firstBanSeconds * 4, 3_600),
                ThirdBanSeconds = System.Math.Max(firstBanSeconds * 16, 86_400),
                TrustedIps = trustedIps,
            },
            RollingLog = rollingLog,
        };
        return true;
    }
}
