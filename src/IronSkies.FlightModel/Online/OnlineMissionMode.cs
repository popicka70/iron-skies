using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Online;

/// <summary>
/// Online session player-coalition mode (Spec 0143 / ADR-0063):
/// <see cref="Competitive"/> allows humans on any coalition (PvP + pop-scaled AI);
/// <see cref="Coop"/> unites all human players on one coalition against AI on the opposing side(s).
/// </summary>
public enum OnlinePlayMode : byte
{
    Competitive = 0,
    Coop = 1,
}

/// <summary>
/// Online mission archetype governing pacing, airborne spawn emphasis, AI budgets,
/// bomber wave generation, and air-kill ticket drain (Spec 0143 / ADR-0063).
/// </summary>
public enum OnlineMissionProfile : byte
{
    TheatreOps = 0,
    FastAirCombat = 1,
    LongRangeBomber = 2,
    BomberSwarmDefense = 3,
    BlitzWaveDefense = 4,
}

/// <summary>
/// Player-facing online mission pacing tier (Spec 0147 / Spec 0185 / ADR-0063):
/// <see cref="Blitz"/> (5–6 min continuous airborne wave defense with auto-respawn &amp; assigned aircraft),
/// <see cref="Fast"/> (20–45 min instant airborne combat &amp; scrambles),
/// <see cref="Medium"/> (60–90 min tactical frontline sorties &amp; intercepts),
/// <see cref="LongTerm"/> (2–3+ hr / multi-day strategic campaigns &amp; heavy bomber offensives).
/// </summary>
public enum OnlineMissionPace : byte
{
    Fast = 0,
    Medium = 1,
    LongTerm = 2,
    Blitz = 3,
}

/// <summary>
/// Per-operation AAA density and firing-tempo posture (Spec 0185):
/// <see cref="Off"/> keeps sensors active for GCI with zero gun fire;
/// <see cref="Light"/> omits airfield rings and runs restrained firing tempo (default for Blitz);
/// <see cref="Moderate"/> tones down airfield rings and firing tempo (new default for existing ops);
/// <see cref="Heavy"/> restores dense flak belts when explicitly requested.
/// </summary>
public enum OnlineAaaIntensity : byte
{
    Off = 0,
    Light = 1,
    Moderate = 2,
    Heavy = 3,
}

/// <summary>
/// Pace-calibrated timing and engagement parameters for occasional radio action guidance
/// and AI CAP fighter acquisition (Spec 0147).
/// </summary>
public readonly record struct ActionRadioCadence(
    double WelcomeDelaySeconds,
    double PeriodicIntervalSeconds,
    double CombatSilenceRadiusMeters,
    double ManualRequestCooldownSeconds,
    double AiEngageRadiusMeters);

/// <summary>
/// Optional per-operation AI, wave, tempo, and spawn-preference tuning (Spec 0143).
/// Pure engine-free immutable value configuration; omitted fields inherit profile defaults.
/// </summary>
public sealed record OperationAiTuning(
    int BomberWaveSize,
    int MaxConcurrentBomberWaves,
    string BomberAttackerCoalition,
    double AirCombatTempoMultiplier,
    int AirKillTicketDrain,
    SpawnKind PreferredDefaultSpawn,
    OnlineAaaIntensity AaaIntensity = OnlineAaaIntensity.Moderate,
    bool AutoRespawn = false,
    double AutoRespawnDelaySeconds = 4.5,
    bool MissionAssignedAircraft = false,
    bool AutoDeployOnJoin = false,
    double MaxSpawnToTargetSeconds = 0.0)
{
    public const int MinBomberWaveSize = 0;
    public const int MaxBomberWaveSize = 16;
    public const int MinConcurrentBomberWaves = 0;
    public const int MaxAllowedConcurrentBomberWaves = 3;
    public const double MinTempoMultiplier = 0.5;
    public const double MaxTempoMultiplier = 3.0;
    public const int MaxAirKillTicketDrain = 100;
    public const double MaxAllowedAutoRespawnDelaySeconds = 30.0;
    public const double MaxAllowedSpawnToTargetSeconds = 300.0;

    /// <summary>Returns canonical defaults for <paramref name="profile"/> (0 B for cached singletons).</summary>
    public static OperationAiTuning DefaultsFor(OnlineMissionProfile profile) => profile switch
    {
        OnlineMissionProfile.FastAirCombat => FastAirCombatDefaults,
        OnlineMissionProfile.LongRangeBomber => LongRangeBomberDefaults,
        OnlineMissionProfile.BomberSwarmDefense => BomberSwarmDefenseDefaults,
        OnlineMissionProfile.BlitzWaveDefense => BlitzWaveDefenseDefaults,
        _ => TheatreOpsDefaults,
    };

    private static readonly OperationAiTuning TheatreOpsDefaults = new(
        BomberWaveSize: 4,
        MaxConcurrentBomberWaves: 1,
        BomberAttackerCoalition: string.Empty,
        AirCombatTempoMultiplier: 1.0,
        AirKillTicketDrain: 0,
        PreferredDefaultSpawn: SpawnKind.RunwayThreshold,
        AaaIntensity: OnlineAaaIntensity.Moderate);

    private static readonly OperationAiTuning FastAirCombatDefaults = new(
        BomberWaveSize: 0,
        MaxConcurrentBomberWaves: 0,
        BomberAttackerCoalition: string.Empty,
        AirCombatTempoMultiplier: 2.0,
        AirKillTicketDrain: 15,
        PreferredDefaultSpawn: SpawnKind.AirSpawnGate,
        AaaIntensity: OnlineAaaIntensity.Moderate);

    private static readonly OperationAiTuning LongRangeBomberDefaults = new(
        BomberWaveSize: 6,
        MaxConcurrentBomberWaves: 1,
        BomberAttackerCoalition: string.Empty,
        AirCombatTempoMultiplier: 1.0,
        AirKillTicketDrain: 5,
        PreferredDefaultSpawn: SpawnKind.AirSpawnGate,
        AaaIntensity: OnlineAaaIntensity.Moderate);

    private static readonly OperationAiTuning BomberSwarmDefenseDefaults = new(
        BomberWaveSize: 8,
        MaxConcurrentBomberWaves: 2,
        BomberAttackerCoalition: string.Empty,
        AirCombatTempoMultiplier: 1.5,
        AirKillTicketDrain: 10,
        PreferredDefaultSpawn: SpawnKind.AirSpawnGate,
        AaaIntensity: OnlineAaaIntensity.Moderate);

    private static readonly OperationAiTuning BlitzWaveDefenseDefaults = new(
        BomberWaveSize: 5,
        MaxConcurrentBomberWaves: 2,
        BomberAttackerCoalition: string.Empty,
        AirCombatTempoMultiplier: 2.5,
        AirKillTicketDrain: 15,
        PreferredDefaultSpawn: SpawnKind.AirSpawnGate,
        AaaIntensity: OnlineAaaIntensity.Light,
        AutoRespawn: true,
        AutoRespawnDelaySeconds: 4.5,
        MissionAssignedAircraft: true,
        AutoDeployOnJoin: true,
        MaxSpawnToTargetSeconds: 40.0);
}

/// <summary>
/// Parsing, formatting, and ISA-density-aware airborne Air-Gate spawn speed helpers (Spec 0143).
/// </summary>
public static class OnlineMissionModeHelpers
{
    public static bool TryParsePlayMode(string? raw, out OnlinePlayMode mode)
    {
        mode = OnlinePlayMode.Competitive;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "pvp":
            case "competitive":
            case "versus":
                mode = OnlinePlayMode.Competitive;
                return true;
            case "coop":
            case "co-op":
            case "pve":
                mode = OnlinePlayMode.Coop;
                return true;
            default:
                return false;
        }
    }

    public static string FormatPlayMode(OnlinePlayMode mode) => mode switch
    {
        OnlinePlayMode.Coop => "coop",
        _ => "pvp",
    };

    public static bool TryParseMissionProfile(string? raw, out OnlineMissionProfile profile)
    {
        profile = OnlineMissionProfile.TheatreOps;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "theatre_ops":
            case "theatre-ops":
            case "operations":
                profile = OnlineMissionProfile.TheatreOps;
                return true;
            case "fast_air_combat":
            case "fast-air-combat":
            case "air_combat":
            case "dogfight":
                profile = OnlineMissionProfile.FastAirCombat;
                return true;
            case "long_range_bomber":
            case "long-range-bomber":
            case "strategic_bomber":
                profile = OnlineMissionProfile.LongRangeBomber;
                return true;
            case "bomber_swarm_defense":
            case "bomber-swarm-defense":
            case "bomber_defense":
            case "swarm_defense":
                profile = OnlineMissionProfile.BomberSwarmDefense;
                return true;
            case "blitz_wave_defense":
            case "blitz-wave-defense":
            case "blitz_defense":
            case "blitz":
                profile = OnlineMissionProfile.BlitzWaveDefense;
                return true;
            default:
                return false;
        }
    }

    public static string FormatMissionProfile(OnlineMissionProfile profile) => profile switch
    {
        OnlineMissionProfile.FastAirCombat => "fast_air_combat",
        OnlineMissionProfile.LongRangeBomber => "long_range_bomber",
        OnlineMissionProfile.BomberSwarmDefense => "bomber_swarm_defense",
        OnlineMissionProfile.BlitzWaveDefense => "blitz_wave_defense",
        _ => "theatre_ops",
    };

    public static bool TryParseMissionPace(string? raw, out OnlineMissionPace pace)
    {
        pace = OnlineMissionPace.LongTerm;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "blitz":
            case "blitz_action":
            case "blitz-action":
            case "instant":
                pace = OnlineMissionPace.Blitz;
                return true;
            case "fast":
            case "fast_paced":
            case "fast-paced":
            case "short":
            case "quick":
                pace = OnlineMissionPace.Fast;
                return true;
            case "medium":
            case "medium_paced":
            case "medium-paced":
            case "mid":
            case "middle":
            case "tactical":
                pace = OnlineMissionPace.Medium;
                return true;
            case "long":
            case "long_term":
            case "long-term":
            case "campaign":
            case "strategic":
                pace = OnlineMissionPace.LongTerm;
                return true;
            default:
                return false;
        }
    }

    public static string FormatMissionPace(OnlineMissionPace pace) => pace switch
    {
        OnlineMissionPace.Blitz => "blitz",
        OnlineMissionPace.Fast => "fast",
        OnlineMissionPace.Medium => "medium",
        _ => "long_term",
    };

    public static bool TryParseAaaIntensity(string? raw, out OnlineAaaIntensity intensity)
    {
        intensity = OnlineAaaIntensity.Moderate;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "off":
            case "none":
            case "disabled":
                intensity = OnlineAaaIntensity.Off;
                return true;
            case "light":
            case "low":
            case "minimal":
                intensity = OnlineAaaIntensity.Light;
                return true;
            case "moderate":
            case "medium":
            case "normal":
            case "balanced":
                intensity = OnlineAaaIntensity.Moderate;
                return true;
            case "heavy":
            case "high":
            case "dense":
                intensity = OnlineAaaIntensity.Heavy;
                return true;
            default:
                return false;
        }
    }

    public static string FormatAaaIntensity(OnlineAaaIntensity intensity) => intensity switch
    {
        OnlineAaaIntensity.Off => "off",
        OnlineAaaIntensity.Light => "light",
        OnlineAaaIntensity.Heavy => "heavy",
        _ => "moderate",
    };

    /// <summary>
    /// Derives the canonical <see cref="OnlineMissionPace"/> tier when an operation JSON omits
    /// an explicit <c>missionPace</c> field (0 B, deterministic).
    /// </summary>
    public static OnlineMissionPace DefaultPaceFor(OnlineMissionProfile profile, double durationSeconds)
    {
        if (profile == OnlineMissionProfile.BlitzWaveDefense) return OnlineMissionPace.Blitz;
        if (durationSeconds > 0.0 && durationSeconds <= 420.0) return OnlineMissionPace.Blitz;
        if (profile == OnlineMissionProfile.FastAirCombat) return OnlineMissionPace.Fast;
        if (profile == OnlineMissionProfile.LongRangeBomber) return OnlineMissionPace.LongTerm;
        if (profile == OnlineMissionProfile.BomberSwarmDefense)
            return durationSeconds > 0.0 && durationSeconds <= 3000.0
                ? OnlineMissionPace.Fast
                : OnlineMissionPace.Medium;

        if (durationSeconds > 0.0 && durationSeconds <= 3000.0) return OnlineMissionPace.Fast;
        if (durationSeconds > 0.0 && durationSeconds <= 6300.0) return OnlineMissionPace.Medium;
        return OnlineMissionPace.LongTerm;
    }

    /// <summary>
    /// Returns pace-calibrated occasional radio guidance intervals and AI fighter engagement range
    /// (Spec 0147 / Spec 0185, 0 B): faster missions vector slightly more frequently and merge sooner;
    /// long-term campaigns keep radio chatter calm and atmospheric.
    /// </summary>
    public static ActionRadioCadence GetActionRadioCadence(OnlineMissionPace pace) => pace switch
    {
        OnlineMissionPace.Blitz => new ActionRadioCadence(
            WelcomeDelaySeconds: 2.5,
            PeriodicIntervalSeconds: 20.0,
            CombatSilenceRadiusMeters: 3500.0,
            ManualRequestCooldownSeconds: 5.0,
            AiEngageRadiusMeters: 22_000.0),
        OnlineMissionPace.Fast => new ActionRadioCadence(
            WelcomeDelaySeconds: 5.5,
            PeriodicIntervalSeconds: 38.0,
            CombatSilenceRadiusMeters: 4500.0,
            ManualRequestCooldownSeconds: 8.0,
            AiEngageRadiusMeters: 18_000.0),
        OnlineMissionPace.Medium => new ActionRadioCadence(
            WelcomeDelaySeconds: 7.0,
            PeriodicIntervalSeconds: 58.0,
            CombatSilenceRadiusMeters: 4500.0,
            ManualRequestCooldownSeconds: 8.0,
            AiEngageRadiusMeters: 15_000.0),
        _ => new ActionRadioCadence(
            WelcomeDelaySeconds: 8.5,
            PeriodicIntervalSeconds: 80.0,
            CombatSilenceRadiusMeters: 4500.0,
            ManualRequestCooldownSeconds: 8.0,
            AiEngageRadiusMeters: 12_000.0),
    };

    public static bool TryParseSpawnKind(string? raw, out SpawnKind kind)
    {
        kind = SpawnKind.RunwayThreshold;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "apron":
            case "apron_pad":
                kind = SpawnKind.ApronPad;
                return true;
            case "runway":
            case "runway_threshold":
                kind = SpawnKind.RunwayThreshold;
                return true;
            case "air_gate":
            case "air_spawn_gate":
            case "air":
                kind = SpawnKind.AirSpawnGate;
                return true;
            default:
                return false;
        }
    }

    public static string FormatSpawnKind(SpawnKind kind) => kind switch
    {
        SpawnKind.ApronPad => "apron",
        SpawnKind.AirSpawnGate => "air_gate",
        _ => "runway",
    };

    /// <summary>
    /// Clamps an airborne Air-Gate spawn speed into the airframe's safe ISA-density-adjusted
    /// true airspeed envelope so heavy bombers, biplanes, fighters, and jets all spawn trimmed,
    /// above stall, and safely below structural V_NE flutter (zero heap allocations).
    /// </summary>
    public static double ResolveSafeAirborneSpeedMs(
        AircraftDefinition definition,
        double requestedSpeedMs,
        double altitudeMeters)
    {
        ArgumentNullException.ThrowIfNull(definition);
        double alt = double.IsFinite(altitudeMeters) ? DeterministicMath.Clamp(altitudeMeters, 0.0, 20_000.0) : 1000.0;
        AtmosphereSample atmo = Isa.Sample(alt);
        double rho = atmo.DensityKgM3;
        double sqrtRhoRatio = rho > 1e-4
            ? DeterministicMath.Sqrt(Isa.SeaLevelDensityKgM3 / rho)
            : 1.0;

        double rotIas = definition.Takeoff.RotateSpeedMs > 15.0 ? definition.Takeoff.RotateSpeedMs : 45.0;
        double minSafeTas = DeterministicMath.Max(55.0, rotIas * 1.45 * sqrtRhoRatio);

        double maxSafeTas;
        if (definition.VneIasMs > 40.0)
        {
            maxSafeTas = definition.VneIasMs * 0.72 * sqrtRhoRatio;
        }
        else
        {
            maxSafeTas = 210.0 * sqrtRhoRatio;
        }

        if (definition.CriticalMachLimit > 0.4)
        {
            double soundSpeed = atmo.SpeedOfSoundMs;
            double machCap = definition.CriticalMachLimit * 0.80 * soundSpeed;
            if (machCap < maxSafeTas) maxSafeTas = machCap;
        }

        if (maxSafeTas < minSafeTas + 10.0)
        {
            maxSafeTas = minSafeTas + 10.0;
        }

        double target = double.IsFinite(requestedSpeedMs) && requestedSpeedMs > 20.0
            ? requestedSpeedMs
            : 0.5 * (minSafeTas + maxSafeTas);
        return DeterministicMath.Clamp(target, minSafeTas, maxSafeTas);
    }
}
