using IronSkies.FlightModel.Ai;

namespace IronSkies.AiTrainingEnv;

/// <summary>Training reset scenarios covering Spec 0036 flight-envelope &amp; combat skills.</summary>
public enum TrainingScenario : byte
{
    Pursuit = 0,
    NeutralMerge = 1,
    DefensiveBreak = 2,
    EnergyRecovery = 3,
    DamagedFlight = 4,
    LowAltDogfight = 5,
    HighSpeedDiveCap = 6,
    AerobaticTerrainRecovery = 7,
}

/// <summary>Reward shaping variants for training fighter personalities (Spec 0036 Step 6).</summary>
public enum RewardProfile : byte
{
    Balanced = 0,
    TurnFighter = 1,
    BoomAndZoom = 2,
    SurvivalFirst = 3,
}

/// <summary>Curriculum spawn variants for autonomous RL stages (Spec 0036).</summary>
public enum CurriculumMode : byte
{
    Standard = 0,
    Gunnery = 1,
    GunneryDrone = 2,
    Envelope = 3,
}

/// <summary>Immutable configuration for a batched <see cref="BatchRunner"/> session.</summary>
public sealed record TrainingConfig
{
    public const int ObsDim = PolicyObservationBuilder.ObservationDim;
    public const int ActDim = PolicyObservationBuilder.ActionDim;
    public const int ScenarioCount = 8;
    public const double PhysicsDt = 1.0 / 240.0;
    public const int TicksPerDecision = 8; // 30 Hz RL decision rate
    public const double DecisionDt = TicksPerDecision * PhysicsDt;

    public int NumEnvs { get; init; } = 16;
    public int Threads { get; init; } = 1;
    public int MaxDecisionSteps { get; init; } = 30 * 60; // 60 s per episode
    public string AircraftId { get; init; } = "spitfire-mk9";
    public string OpponentId { get; init; } = "bf109-g6";
    public IReadOnlyList<string>? AircraftPool { get; init; }
    public IReadOnlyList<string>? OpponentPool { get; init; }
    public TrainingScenario DefaultScenario { get; init; } = TrainingScenario.NeutralMerge;
    public RewardProfile RewardProfile { get; init; } = RewardProfile.Balanced;
    public CurriculumMode CurriculumMode { get; init; } = CurriculumMode.Standard;
    public bool OpponentPerceives { get; init; } = true;
    public IReadOnlyList<string>? OpponentPolicyPaths { get; init; }
    public double OpponentPolicyProb { get; init; } = 0.0;
    public required string AssetsRoot { get; init; }
}

internal static class EpisodeHashing
{
    public const ulong FnvOffsetBasis = 14695981039346656037UL;
    private const ulong FnvPrime = 1099511628211UL;

    public static ulong MixUInt64(ulong hash, ulong value) =>
        unchecked((hash ^ value) * FnvPrime);

    public static ulong MixDouble(ulong hash, double value) =>
        MixUInt64(hash, (ulong)BitConverter.DoubleToInt64Bits(value));

    public static ulong SplitMix64(ulong x)
    {
        unchecked
        {
            x += 0x9E3779B97F4A7C15UL;
            x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9UL;
            x = (x ^ (x >> 27)) * 0x94D049BB133111EBUL;
            return x ^ (x >> 31);
        }
    }
}
