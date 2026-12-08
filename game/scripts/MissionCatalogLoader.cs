using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Mission;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed record ScriptedMissionEntry(
    ScriptedMissionDefinition Definition,
    bool IsCustom,
    string SourcePath);

/// <summary>
/// Godot-side discovery, validation and persistence for built-in historical sorties
/// (<c>res://assets/missions/*.json</c>), user-authored custom missions
/// (<c>user://missions/*.json</c>), and solo campaign progress (<c>user://campaign.json</c>).
/// </summary>
public static class MissionCatalogLoader
{
    public const string BuiltInResDir = "res://assets/missions";
    public const string UserMissionsResDir = "user://missions";
    public const string CampaignProgressResPath = "user://campaign.json";

    public static HashSet<string> GetValidAircraftIds()
    {
        var ids = new HashSet<string>(StringComparer.Ordinal);
        IReadOnlyList<AircraftCatalogEntry> all = AircraftRegistry.All;
        for (int i = 0; i < all.Count; i++)
        {
            ids.Add(all[i].Id);
        }

        return ids;
    }

    public static HashSet<string> GetValidWeatherIds()
    {
        var ids = new HashSet<string>(StringComparer.Ordinal);
        WeatherLoadResult wx = WeatherPresetDiscovery.Load(logDiagnostics: false);
        IReadOnlyList<WeatherPreset> presets = wx.Library.Presets;
        for (int i = 0; i < presets.Count; i++)
        {
            ids.Add(presets[i].Name);
        }

        return ids;
    }

    public static List<ScriptedMissionEntry> LoadAll(bool includeCustom = true)
    {
        HashSet<string> validAircraft = GetValidAircraftIds();
        HashSet<string> validWeather = GetValidWeatherIds();

        var entries = new List<ScriptedMissionEntry>();
        LoadDirectory(BuiltInResDir, isCustom: false, validAircraft, validWeather, entries);
        if (includeCustom)
        {
            LoadDirectory(UserMissionsResDir, isCustom: true, validAircraft, validWeather, entries);
        }

        return entries;
    }

    public static ScriptedMissionEntry? FindById(string? id)
    {
        if (string.IsNullOrWhiteSpace(id))
        {
            return null;
        }

        List<ScriptedMissionEntry> all = LoadAll(includeCustom: true);
        // Prefer user-authored missions when matching id, then built-in sorties.
        for (int i = all.Count - 1; i >= 0; i--)
        {
            if (string.Equals(all[i].Definition.Id, id, StringComparison.Ordinal))
            {
                return all[i];
            }
        }

        return null;
    }

    public static bool SaveCustomMission(
        ScriptedMissionDefinition raw,
        out ScriptedMissionDefinition saved,
        out string error)
    {
        saved = ScriptedMissionCatalog.Clamp(raw);
        MissionValidationResult validation = ScriptedMissionCatalog.Validate(
            saved, GetValidAircraftIds(), GetValidWeatherIds());
        if (!validation.IsValid)
        {
            error = string.Join(" ", validation.Errors);
            return false;
        }

        string globalDir = ProjectSettings.GlobalizePath(UserMissionsResDir);
        Error mkdirErr = DirAccess.MakeDirRecursiveAbsolute(globalDir);
        if (mkdirErr != Error.Ok && mkdirErr != Error.AlreadyExists)
        {
            error = $"Could not create {UserMissionsResDir} ({mkdirErr}).";
            return false;
        }

        string path = $"{UserMissionsResDir}/{saved.Id}.json";
        using FileAccess? file = FileAccess.Open(path, FileAccess.ModeFlags.Write);
        if (file is null)
        {
            error = $"Could not open {path} for writing ({FileAccess.GetOpenError()}).";
            return false;
        }

        file.StoreString(ScriptedMissionCatalog.Serialize(saved));
        file.StoreString("\n");
        error = "";
        return true;
    }

    public static bool DeleteCustomMission(string id)
    {
        if (!ScriptedMissionCatalog.IsValidId(id))
        {
            return false;
        }

        string path = $"{UserMissionsResDir}/{id}.json";
        if (!FileAccess.FileExists(path))
        {
            return false;
        }

        string globalPath = ProjectSettings.GlobalizePath(path);
        return DirAccess.RemoveAbsolute(globalPath) == Error.Ok;
    }

    public static CampaignProgressModel LoadCampaignProgress()
    {
        if (!FileAccess.FileExists(CampaignProgressResPath))
        {
            return new CampaignProgressModel();
        }

        try
        {
            string json = FileAccess.GetFileAsString(CampaignProgressResPath);
            return CampaignProgressModel.FromJson(json);
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[campaign] Could not load {CampaignProgressResPath}: {ex.Message}");
            return new CampaignProgressModel();
        }
    }

    public static bool SaveCampaignProgress(CampaignProgressModel model)
    {
        ArgumentNullException.ThrowIfNull(model);
        string globalParent = ProjectSettings.GlobalizePath("user://");
        DirAccess.MakeDirRecursiveAbsolute(globalParent);
        using FileAccess? file = FileAccess.Open(CampaignProgressResPath, FileAccess.ModeFlags.Write);
        if (file is null)
        {
            GD.PushWarning($"[campaign] Could not save {CampaignProgressResPath}: {FileAccess.GetOpenError()}");
            return false;
        }

        file.StoreString(model.ToJson());
        file.StoreString("\n");
        return true;
    }

    public static CampaignAttemptOutcome RecordCampaignResult(
        ScriptedMissionDefinition mission,
        bool completed,
        double elapsedSeconds,
        double playerHealthFraction,
        int banditsDown,
        int bombersDown,
        int targetsDestroyed)
    {
        CampaignProgressModel model = LoadCampaignProgress();
        CampaignAttemptOutcome outcome = model.RecordAttempt(
            mission,
            completed,
            elapsedSeconds,
            playerHealthFraction,
            banditsDown,
            bombersDown,
            targetsDestroyed);
        SaveCampaignProgress(model);
        return outcome;
    }

    private static void LoadDirectory(
        string resDir,
        bool isCustom,
        HashSet<string> validAircraft,
        HashSet<string> validWeather,
        List<ScriptedMissionEntry> output)
    {
        if (!DirAccess.DirExistsAbsolute(resDir)
            && !DirAccess.DirExistsAbsolute(ProjectSettings.GlobalizePath(resDir)))
        {
            return;
        }

        string[] files = DirAccess.GetFilesAt(resDir);
        Array.Sort(files, StringComparer.Ordinal);
        for (int i = 0; i < files.Length; i++)
        {
            string fileName = files[i];
            if (!fileName.EndsWith(".json", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            string path = $"{resDir}/{fileName}";
            string json = FileAccess.GetFileAsString(path);
            if (!ScriptedMissionCatalog.TryParse(json, out ScriptedMissionDefinition? mission, out string? parseError)
                || mission is null)
            {
                GD.PushWarning($"[missions] Skipping {path}: {parseError}");
                continue;
            }

            MissionValidationResult validation = ScriptedMissionCatalog.Validate(
                mission, validAircraft, validWeather);
            if (!validation.IsValid)
            {
                GD.PushWarning($"[missions] Skipping invalid mission {path}: {string.Join("; ", validation.Errors)}");
                continue;
            }

            output.Add(new ScriptedMissionEntry(mission, isCustom, path));
        }
    }
}
