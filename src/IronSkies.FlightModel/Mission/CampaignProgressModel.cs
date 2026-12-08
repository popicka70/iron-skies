using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Mission;

/// <summary>Grade assigned to a completed or failed scripted sortie.</summary>
public enum CampaignGrade
{
    None = 0,
    F = 1,
    C = 2,
    B = 3,
    A = 4,
    S = 5,
}

/// <summary>Result of evaluating one sortie attempt.</summary>
public readonly record struct CampaignAttemptOutcome(
    string MissionId,
    bool Completed,
    double ElapsedSeconds,
    int Score,
    CampaignGrade Grade);

/// <summary>Persisted progress record for a single scripted mission id.</summary>
public sealed class MissionCompletionRecord
{
    [JsonPropertyName("mission_id")]
    public string MissionId { get; set; } = "";

    [JsonPropertyName("completed")]
    public bool Completed { get; set; }

    [JsonPropertyName("best_time_s")]
    public double BestTimeSeconds { get; set; }

    [JsonPropertyName("best_score")]
    public int BestScore { get; set; }

    [JsonPropertyName("best_grade")]
    public CampaignGrade BestGrade { get; set; } = CampaignGrade.None;

    [JsonPropertyName("attempts")]
    public int Attempts { get; set; }

    [JsonPropertyName("completions")]
    public int Completions { get; set; }

    public MissionCompletionRecord Clone() => new()
    {
        MissionId = MissionId,
        Completed = Completed,
        BestTimeSeconds = BestTimeSeconds,
        BestScore = BestScore,
        BestGrade = BestGrade,
        Attempts = Attempts,
        Completions = Completions,
    };
}

/// <summary>
/// Engine-free deterministic campaign progress tracker storing per-mission completion,
/// best sortie time, best score and grade.
/// </summary>
public sealed class CampaignProgressModel
{
    private readonly Dictionary<string, MissionCompletionRecord> _records = new(StringComparer.Ordinal);

    public int RecordCount => _records.Count;

    public bool IsCompleted(string missionId) =>
        !string.IsNullOrWhiteSpace(missionId)
        && _records.TryGetValue(missionId, out MissionCompletionRecord? record)
        && record.Completed;

    public bool TryGetRecord(string missionId, out MissionCompletionRecord record)
    {
        if (!string.IsNullOrWhiteSpace(missionId)
            && _records.TryGetValue(missionId, out MissionCompletionRecord? stored))
        {
            record = stored.Clone();
            return true;
        }

        record = new MissionCompletionRecord();
        return false;
    }

    public int CompletedCount(IReadOnlyList<ScriptedMissionDefinition> catalog)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        int count = 0;
        for (int i = 0; i < catalog.Count; i++)
        {
            if (IsCompleted(catalog[i].Id))
            {
                count++;
            }
        }

        return count;
    }

    public int TotalScore()
    {
        int sum = 0;
        foreach (MissionCompletionRecord record in _records.Values)
        {
            sum += record.BestScore;
        }

        return sum;
    }

    public MissionCompletionRecord[] GetSortedRecords()
    {
        var list = new List<MissionCompletionRecord>(_records.Count);
        foreach (MissionCompletionRecord record in _records.Values)
        {
            list.Add(record.Clone());
        }

        list.Sort(static (a, b) => StringComparer.Ordinal.Compare(a.MissionId, b.MissionId));
        return list.ToArray();
    }

    public static (int Score, CampaignGrade Grade) EvaluateSortie(
        ScriptedMissionDefinition mission,
        bool completed,
        double elapsedSeconds,
        double playerHealthFraction,
        int banditsDown,
        int bombersDown,
        int targetsDestroyed)
    {
        ArgumentNullException.ThrowIfNull(mission);
        double clampedElapsed = double.IsFinite(elapsedSeconds) && elapsedSeconds > 0.0 ? elapsedSeconds : 0.0;
        double clampedHealth = double.IsFinite(playerHealthFraction)
            ? DeterministicMath.Clamp(playerHealthFraction, 0.0, 1.0)
            : 0.0;
        int bandits = ScriptedMissionCatalog.ClampInt(banditsDown, 0, ScriptedMissionCatalog.MaxBandits);
        int bombers = ScriptedMissionCatalog.ClampInt(bombersDown, 0, ScriptedMissionCatalog.MaxBombers);
        int targets = ScriptedMissionCatalog.ClampInt(targetsDestroyed, 0, ScriptedMissionCatalog.MaxStrikeTargets);

        int combatPoints = bandits * 250 + bombers * 400 + targets * 200;
        if (!completed)
        {
            return (combatPoints / 2, CampaignGrade.F);
        }

        int healthBonus = (int)DeterministicMath.Floor(clampedHealth * 500.0 + 0.5);
        int timeBonus = 0;
        if (mission.TimeLimitS > 0.0)
        {
            double remainingRatio = DeterministicMath.Clamp(
                (mission.TimeLimitS - clampedElapsed) / mission.TimeLimitS, 0.0, 1.0);
            timeBonus = (int)DeterministicMath.Floor(remainingRatio * 500.0 + 0.5);
        }
        else
        {
            double parSeconds = 600.0;
            double ratio = DeterministicMath.Clamp((parSeconds - clampedElapsed) / parSeconds, 0.0, 1.0);
            timeBonus = (int)DeterministicMath.Floor(ratio * 500.0 + 0.5);
        }

        int score = 1000 + combatPoints + healthBonus + timeBonus;
        int maxPossible = 1000
            + mission.Bandits * 250
            + mission.BomberCount * 400
            + mission.StrikeTargets * 200
            + 500
            + 500;
        double scoreRatio = maxPossible > 0 ? (double)score / maxPossible : 1.0;

        CampaignGrade grade = scoreRatio >= 0.88 && clampedHealth >= 0.80
            ? CampaignGrade.S
            : scoreRatio >= 0.74
                ? CampaignGrade.A
                : scoreRatio >= 0.58
                    ? CampaignGrade.B
                    : CampaignGrade.C;

        return (score, grade);
    }

    public CampaignAttemptOutcome RecordAttempt(
        ScriptedMissionDefinition mission,
        bool completed,
        double elapsedSeconds,
        double playerHealthFraction,
        int banditsDown,
        int bombersDown,
        int targetsDestroyed)
    {
        ArgumentNullException.ThrowIfNull(mission);
        if (string.IsNullOrWhiteSpace(mission.Id))
        {
            throw new ArgumentException("Mission id must not be empty.", nameof(mission));
        }

        double cleanElapsed = double.IsFinite(elapsedSeconds) && elapsedSeconds >= 0.0
            ? elapsedSeconds
            : 0.0;

        (int score, CampaignGrade grade) = EvaluateSortie(
            mission,
            completed,
            cleanElapsed,
            playerHealthFraction,
            banditsDown,
            bombersDown,
            targetsDestroyed);

        if (!_records.TryGetValue(mission.Id, out MissionCompletionRecord? record))
        {
            record = new MissionCompletionRecord { MissionId = mission.Id };
            _records[mission.Id] = record;
        }

        record.Attempts++;
        if (completed)
        {
            record.Completions++;
            if (!record.Completed || cleanElapsed < record.BestTimeSeconds)
            {
                record.BestTimeSeconds = cleanElapsed;
            }

            record.Completed = true;
        }

        if (score > record.BestScore)
        {
            record.BestScore = score;
        }

        if (grade > record.BestGrade)
        {
            record.BestGrade = grade;
        }

        return new CampaignAttemptOutcome(mission.Id, completed, cleanElapsed, score, grade);
    }

    public string ToJson()
    {
        var dto = new CampaignProgressFileDto
        {
            Version = 1,
            Records = GetSortedRecords(),
        };
        return JsonSerializer.Serialize(dto, CampaignProgressJsonContext.Default.CampaignProgressFileDto);
    }

    public static CampaignProgressModel FromJson(string json)
    {
        var model = new CampaignProgressModel();
        if (string.IsNullOrWhiteSpace(json))
        {
            return model;
        }

        CampaignProgressFileDto? dto = JsonSerializer.Deserialize(
            json,
            CampaignProgressJsonContext.Default.CampaignProgressFileDto);
        if (dto?.Records is null)
        {
            return model;
        }

        for (int i = 0; i < dto.Records.Length; i++)
        {
            MissionCompletionRecord raw = dto.Records[i];
            if (raw is null || !ScriptedMissionCatalog.IsValidId(raw.MissionId))
            {
                continue;
            }

            MissionCompletionRecord clean = new()
            {
                MissionId = raw.MissionId,
                Completed = raw.Completed,
                BestTimeSeconds = double.IsFinite(raw.BestTimeSeconds) && raw.BestTimeSeconds >= 0.0
                    ? raw.BestTimeSeconds
                    : 0.0,
                BestScore = raw.BestScore >= 0 ? raw.BestScore : 0,
                BestGrade = Enum.IsDefined(raw.BestGrade) ? raw.BestGrade : CampaignGrade.None,
                Attempts = raw.Attempts >= 0 ? raw.Attempts : 0,
                Completions = raw.Completions >= 0 ? raw.Completions : 0,
            };
            model._records[clean.MissionId] = clean;
        }

        return model;
    }

    public static string FormatElapsed(double seconds)
    {
        if (!double.IsFinite(seconds) || seconds < 0.0)
        {
            return "--:--";
        }

        int total = (int)DeterministicMath.Floor(seconds);
        return $"{total / 60:00}:{total % 60:00}";
    }
}

internal sealed class CampaignProgressFileDto
{
    [JsonPropertyName("version")]
    public int Version { get; set; } = 1;

    [JsonPropertyName("records")]
    public MissionCompletionRecord[] Records { get; set; } = Array.Empty<MissionCompletionRecord>();
}

[JsonSerializable(typeof(CampaignProgressFileDto))]
[JsonSerializable(typeof(MissionCompletionRecord))]
[JsonSourceGenerationOptions(
    WriteIndented = true,
    PropertyNameCaseInsensitive = true,
    UseStringEnumConverter = true)]
internal partial class CampaignProgressJsonContext : JsonSerializerContext;
