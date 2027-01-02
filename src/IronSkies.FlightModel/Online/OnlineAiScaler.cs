using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Combat mission role assigned to an online server-simulated 6-DOF AI flight.</summary>
public enum OnlineAiRole : byte
{
    CapFighter = 1,
    BomberRaid = 2,
    EscortFighter = 3,
    Recon = 4,
    GroundAttack = 5,
}

/// <summary>Historical airframe functional class used to pick planeset-valid AI aircraft.</summary>
public enum OnlineAiAircraftClass : byte
{
    Fighter = 0,
    TwinFighterOrRecon = 1,
    AttackerOrDiveBomber = 2,
    MediumBomber = 3,
    HeavyBomber = 4,
    Transport = 5,
}

/// <summary>Ordered waypoint phase inside an <see cref="OnlineAiFlightPlan"/>.</summary>
public enum OnlineAiWaypointKind : byte
{
    Ingress = 0,
    Patrol = 1,
    Target = 2,
    Egress = 3,
    Rtb = 4,
}

/// <summary>Population-responsive Tier-0 AI combat slot caps returned by <see cref="OnlineAiScaler.ComputeBudget(int)"/>.</summary>
public readonly record struct OnlineAiBudget(
    int MaxCapFighters,
    int MaxBomberRaidAircraft,
    int MaxEscortFighters,
    int MaxReconAircraft,
    int TotalCombatCap);

/// <summary>Current active Tier-0 AI combat slot counts across the operation.</summary>
public readonly record struct OnlineAiSlotCounts(
    int ActiveCapFighters,
    int ActiveBomberRaidAircraft,
    int ActiveEscortFighters,
    int ActiveReconAircraft);

/// <summary>Positive spawn deficits required to reach the target <see cref="OnlineAiBudget"/>.</summary>
public readonly record struct OnlineAiRoleDeficits(
    int CapDeficit,
    int BomberDeficit,
    int EscortDeficit,
    int ReconDeficit);

/// <summary>Single geodetic waypoint in an AI flight route (airfield/gate -> target -> RTB).</summary>
public readonly record struct OnlineAiWaypoint(
    OnlineAiWaypointKind Kind,
    double Lat,
    double Lon,
    double AltitudeM,
    double AirspeedMs,
    double LoiterSeconds);

/// <summary>Zero-allocation flight plan header written alongside a caller-supplied waypoint span.</summary>
public readonly record struct OnlineAiFlightPlanHeader(
    uint PlanId,
    uint TaskId,
    string CoalitionId,
    OnlineAiRole Role,
    string AircraftId,
    string LoadoutName,
    string OriginAirfieldId,
    int FlightSize,
    bool UsesAirSpawnGate,
    double SpawnLat,
    double SpawnLon,
    double SpawnAltitudeM,
    double SpawnHeadingDeg,
    double SpawnAirspeedMs);

/// <summary>Complete deterministic AI sortie flight plan from airfield or air-gate to target and RTB.</summary>
public sealed record OnlineAiFlightPlan(
    uint PlanId,
    uint TaskId,
    string CoalitionId,
    OnlineAiRole Role,
    string AircraftId,
    string LoadoutName,
    string OriginAirfieldId,
    int FlightSize,
    bool UsesAirSpawnGate,
    double SpawnLat,
    double SpawnLon,
    double SpawnAltitudeM,
    double SpawnHeadingDeg,
    double SpawnAirspeedMs,
    IReadOnlyList<OnlineAiWaypoint> Waypoints);

/// <summary>
/// Population-responsive online AI combat slot scaler and deterministic flight-plan builder
/// (Spec 0128 / ADR-0063). Keeps small sessions lively (16–24 Tier-0 AI slots for 1–12 humans),
/// tapers fighter CAP smoothly across 13–23 humans, and prioritizes PvP at 24–64 humans while
/// preserving bomber streams, escorts, and recon within the 12 ms tick budget (0 B/tick).
/// </summary>
public sealed class OnlineAiScaler
{
    public const int LowPopHumanMax = 12;
    public const int TaperHumanMax = 24;
    public const int HighPopHumanMax = 64;
    public const double TargetTickBudgetMs = 12.0;
    public const double SoftThrottleTickMs = 10.0;
    public const double HardOverloadTickMs = 22.0;
    public const double SevereOverloadTickMs = 28.0;
    public const int MaxWaypointsPerPlan = 4;

    private struct AirfieldCacheEntry
    {
        public int AirfieldIndex;
        public int CoalitionIndex;
        public AirfieldTier Tier;
        public double Lat;
        public double Lon;
        public double HeadingDeg;
        public bool HasAirGate;
        public double GateLat;
        public double GateLon;
        public double GateAltM;
        public double GateHeadingDeg;
        public double GateSpeedMs;
    }

    private readonly OperationDefinition _operation;
    private readonly AirfieldCacheEntry[] _airfields;
    private DeterministicRandom _rng;
    private uint _nextPlanId = 1u;
    private double _elapsedSeconds;

    public OnlineAiScaler(
        OperationDefinition operation,
        AirfieldCatalog? airfieldCatalog = null,
        ulong? seedOverride = null)
    {
        _operation = operation ?? throw new ArgumentNullException(nameof(operation));
        OperationDefinition.Validate(operation);

        ulong seed = seedOverride ?? ComputeSeed(operation);
        _rng = new DeterministicRandom(seed);

        var slots = new SpawnSlotManager(operation, airfieldCatalog);
        _airfields = new AirfieldCacheEntry[operation.Airfields.Length];
        for (int a = 0; a < operation.Airfields.Length; a++)
        {
            OperationAirfieldDef af = operation.Airfields[a];
            var (lat, lon, hdg) = slots.GetAirfieldCenter(a);
            AirSpawnGateDef? gate = (af.SpawnModes & SpawnModeFlags.AirGate) != 0 ? af.AirSpawnGate : null;
            _airfields[a] = new AirfieldCacheEntry
            {
                AirfieldIndex = a,
                CoalitionIndex = operation.FindCoalitionIndex(af.Coalition),
                Tier = af.Tier,
                Lat = lat,
                Lon = lon,
                HeadingDeg = hdg,
                HasAirGate = gate is not null,
                GateLat = gate?.Lat ?? lat,
                GateLon = gate?.Lon ?? lon,
                GateAltM = gate?.AltitudeM ?? 0.0,
                GateHeadingDeg = gate?.HeadingDeg ?? hdg,
                GateSpeedMs = gate?.SpeedMs ?? 105.0,
            };
        }

        CurrentBudget = ComputeBudget(1, 0.0, operation.DefaultPlayMode, operation.MissionProfile, operation.EffectiveAiTuning);
    }

    public OperationDefinition Operation => _operation;
    public OnlineAiBudget CurrentBudget { get; private set; }
    public double ElapsedSeconds => _elapsedSeconds;

    /// <summary>
    /// Computes the smooth, monotonic Tier-0 AI combat slot budget for <paramref name="humanPlayers"/> (0 B).
    /// 1–12 humans: 16–24 total (12 CAP + 6 bombers + 4 escorts + 2 recon = 24).
    /// 13–23 humans: linear CAP taper from 12 down toward 4.
    /// 24–64 humans: 4 -> 0 CAP while keeping bomber raid (<= 6), escorts (<= 4), and recon (<= 2) active.
    /// </summary>
    public static OnlineAiBudget ComputeBudget(int humanPlayers)
    {
        if (humanPlayers <= 0)
            return new OnlineAiBudget(0, 0, 0, 0, 0);

        int clampedHumans = humanPlayers > HighPopHumanMax ? HighPopHumanMax : humanPlayers;
        int capFighters;
        int bombers;
        int escorts;
        int recon = 2;

        if (clampedHumans <= LowPopHumanMax)
        {
            capFighters = 12;
            bombers = 6;
            escorts = 4;
        }
        else if (clampedHumans < TaperHumanMax)
        {
            // Smooth linear taper of CAP fighters from 12 at 12 humans down to 4 at 24 humans.
            double t = (double)(clampedHumans - LowPopHumanMax) / (TaperHumanMax - LowPopHumanMax);
            capFighters = (int)DeterministicMath.Floor(12.0 - 8.0 * t + 0.5);
            bombers = 6;
            escorts = 4;
        }
        else
        {
            // 24..64 humans: PvP takes center stage (4 -> 0 CAP), while bomber/escort/recon stay active.
            double t = (double)(clampedHumans - TaperHumanMax) / (HighPopHumanMax - TaperHumanMax);
            capFighters = (int)DeterministicMath.Floor(4.0 * (1.0 - t) + 0.5);
            bombers = clampedHumans <= 40 ? 6 : (clampedHumans <= 52 ? 5 : 4);
            escorts = clampedHumans <= 40 ? 4 : (clampedHumans <= 52 ? 3 : 2);
        }

        int total = capFighters + bombers + escorts + recon;
        return new OnlineAiBudget(capFighters, bombers, escorts, recon, total);
    }

    /// <summary>
    /// Overload applying tick-pressure shedding when <paramref name="serverTickMs"/> approaches
    /// the 12 ms server tick target, trimming CAP fighters first while preserving mission raids,
    /// and aggressively shedding non-CAP flights above <see cref="HardOverloadTickMs"/> (22 ms)
    /// so the server tick never sustains &gt; 33.33 ms (ADR-0066 Pillar 1, 0 B).
    /// </summary>
    public static OnlineAiBudget ComputeBudget(int humanPlayers, double serverTickMs) =>
        ApplyTickThrottling(ComputeBudget(humanPlayers), serverTickMs);

    /// <summary>
    /// Mode- and profile-aware Tier-0 AI budget (Spec 0143, 0 B):
    /// - <see cref="OnlineMissionProfile.TheatreOps"/> + Competitive matches <see cref="ComputeBudget(int, double)"/>.
    /// - <see cref="OnlinePlayMode.Coop"/> scales opposing AI pressure gently UP with human players instead of tapering to 0.
    /// - <see cref="OnlineMissionProfile.FastAirCombat"/> channels budget into CAP dogfight flights (0 bombers/escorts/recon).
    /// - <see cref="OnlineMissionProfile.LongRangeBomber"/> sustains strategic bomber boxes + escort + interceptor screens.
    /// - <see cref="OnlineMissionProfile.BomberSwarmDefense"/> budgets 12–18 multi-wave bombers + escorts + sweep CAP.
    /// </summary>
    public static OnlineAiBudget ComputeBudget(
        int humanPlayers,
        double serverTickMs,
        OnlinePlayMode playMode,
        OnlineMissionProfile profile,
        OperationAiTuning? tuning = null)
    {
        if (humanPlayers <= 0)
            return new OnlineAiBudget(0, 0, 0, 0, 0);

        if (profile == OnlineMissionProfile.TheatreOps && playMode == OnlinePlayMode.Competitive)
            return ApplyTickThrottling(ComputeBudget(humanPlayers), serverTickMs);

        int clampedHumans = humanPlayers > HighPopHumanMax ? HighPopHumanMax : humanPlayers;
        OperationAiTuning eff = tuning ?? OperationAiTuning.DefaultsFor(profile);
        int capFighters;
        int bombers;
        int escorts;
        int recon;

        switch (profile)
        {
            case OnlineMissionProfile.FastAirCombat:
                bombers = 0;
                escorts = 0;
                recon = 0;
                if (playMode == OnlinePlayMode.Coop)
                {
                    int scaled = 12 + clampedHumans * 2;
                    capFighters = scaled < 14 ? 14 : (scaled > 24 ? 24 : scaled);
                }
                else if (clampedHumans <= LowPopHumanMax)
                {
                    capFighters = 16;
                }
                else if (clampedHumans < TaperHumanMax)
                {
                    double t = (double)(clampedHumans - LowPopHumanMax) / (TaperHumanMax - LowPopHumanMax);
                    capFighters = (int)DeterministicMath.Floor(16.0 - 10.0 * t + 0.5);
                }
                else
                {
                    double t = (double)(clampedHumans - TaperHumanMax) / (HighPopHumanMax - TaperHumanMax);
                    capFighters = (int)DeterministicMath.Floor(6.0 * (1.0 - t) + 0.5);
                }
                break;

            case OnlineMissionProfile.LongRangeBomber:
                bombers = eff.BomberWaveSize > 0
                    ? (eff.BomberWaveSize < 6 ? 6 : (eff.BomberWaveSize > 10 ? 10 : eff.BomberWaveSize))
                    : 8;
                escorts = 4;
                recon = 2;
                if (playMode == OnlinePlayMode.Coop)
                {
                    int scaled = 10 + clampedHumans;
                    capFighters = scaled < 11 ? 11 : (scaled > 18 ? 18 : scaled);
                }
                else if (clampedHumans <= LowPopHumanMax)
                {
                    capFighters = 10;
                }
                else if (clampedHumans < TaperHumanMax)
                {
                    double t = (double)(clampedHumans - LowPopHumanMax) / (TaperHumanMax - LowPopHumanMax);
                    capFighters = (int)DeterministicMath.Floor(10.0 - 6.0 * t + 0.5);
                }
                else
                {
                    double t = (double)(clampedHumans - TaperHumanMax) / (HighPopHumanMax - TaperHumanMax);
                    capFighters = (int)DeterministicMath.Floor(4.0 * (1.0 - t) + 0.5);
                }
                break;

            case OnlineMissionProfile.BomberSwarmDefense:
                recon = 0;
                int waveCount = eff.MaxConcurrentBomberWaves > 0 ? eff.MaxConcurrentBomberWaves : 2;
                int waveSize = eff.BomberWaveSize > 0 ? eff.BomberWaveSize : 8;
                int desiredSwarm = waveSize * waveCount;
                if (playMode == OnlinePlayMode.Coop)
                {
                    int targetBombers = clampedHumans <= 2
                        ? (desiredSwarm < 12 ? desiredSwarm : 12)
                        : (clampedHumans <= 6
                            ? (desiredSwarm < 16 ? desiredSwarm : 16)
                            : (desiredSwarm + 2));
                    bombers = targetBombers < 8 ? 8 : (targetBombers > 18 ? 18 : targetBombers);
                    escorts = clampedHumans <= 4 ? 4 : 6;
                    capFighters = clampedHumans <= 2 ? 4 : (clampedHumans <= 8 ? 6 : 8);
                }
                else
                {
                    bombers = desiredSwarm < 10 ? 10 : (desiredSwarm > 16 ? 16 : desiredSwarm);
                    escorts = 4;
                    capFighters = clampedHumans <= LowPopHumanMax ? 6 : (clampedHumans < TaperHumanMax ? 4 : 2);
                }
                break;

            case OnlineMissionProfile.BlitzWaveDefense:
                recon = 0;
                int blitzWaves = eff.MaxConcurrentBomberWaves > 0 ? eff.MaxConcurrentBomberWaves : 2;
                int blitzSize = eff.BomberWaveSize > 0 ? eff.BomberWaveSize : 5;
                int desiredBlitz = blitzSize * blitzWaves;
                if (playMode == OnlinePlayMode.Coop)
                {
                    int targetAttackers = clampedHumans <= 2
                        ? (desiredBlitz < 10 ? desiredBlitz : 10)
                        : (clampedHumans <= 6
                            ? (desiredBlitz < 12 ? desiredBlitz : 12)
                            : (desiredBlitz + 2));
                    bombers = targetAttackers < 8 ? 8 : (targetAttackers > 16 ? 16 : targetAttackers);
                    escorts = clampedHumans <= 4 ? 2 : 4;
                    capFighters = clampedHumans <= 4 ? 2 : 4;
                }
                else
                {
                    bombers = desiredBlitz < 8 ? 8 : (desiredBlitz > 14 ? 14 : desiredBlitz);
                    escorts = 2;
                    capFighters = clampedHumans <= LowPopHumanMax ? 4 : 2;
                }
                break;

            default:
                // TheatreOps + Coop
                int coopCap = 10 + clampedHumans;
                capFighters = coopCap < 11 ? 11 : (coopCap > 18 ? 18 : coopCap);
                bombers = 6;
                escorts = 4;
                recon = 2;
                break;
        }

        var baseBudget = new OnlineAiBudget(capFighters, bombers, escorts, recon, capFighters + bombers + escorts + recon);
        return ApplyTickThrottling(baseBudget, serverTickMs);
    }

    private static OnlineAiBudget ApplyTickThrottling(OnlineAiBudget baseBudget, double serverTickMs)
    {
        if (!double.IsFinite(serverTickMs) || serverTickMs <= SoftThrottleTickMs || baseBudget.TotalCombatCap == 0)
            return baseBudget;

        if (serverTickMs > HardOverloadTickMs)
        {
            int hardBombers = serverTickMs > SevereOverloadTickMs
                ? 0
                : (baseBudget.MaxBomberRaidAircraft > 2 ? 2 : baseBudget.MaxBomberRaidAircraft);
            int hardRecon = serverTickMs > SevereOverloadTickMs
                ? 0
                : (baseBudget.MaxReconAircraft > 1 ? 1 : baseBudget.MaxReconAircraft);
            return new OnlineAiBudget(0, hardBombers, 0, hardRecon, hardBombers + hardRecon);
        }

        double overload = DeterministicMath.Clamp(
            (serverTickMs - SoftThrottleTickMs) / (TargetTickBudgetMs - SoftThrottleTickMs), 0.0, 1.0);
        int cap = (int)DeterministicMath.Floor(baseBudget.MaxCapFighters * (1.0 - overload) + 0.5);
        int escorts = baseBudget.MaxEscortFighters <= 0
            ? 0
            : (serverTickMs > TargetTickBudgetMs
                ? (baseBudget.MaxEscortFighters - 2 > 2 ? baseBudget.MaxEscortFighters - 2 : 2)
                : baseBudget.MaxEscortFighters);
        int bombers = baseBudget.MaxBomberRaidAircraft <= 0
            ? 0
            : (serverTickMs > TargetTickBudgetMs + 2.0
                ? (baseBudget.MaxBomberRaidAircraft - 2 > 2 ? baseBudget.MaxBomberRaidAircraft - 2 : 2)
                : baseBudget.MaxBomberRaidAircraft);
        int recon = baseBudget.MaxReconAircraft;
        return new OnlineAiBudget(cap, bombers, escorts, recon, cap + bombers + escorts + recon);
    }

    /// <summary>Splits CAP fighter budget across coalitions, optionally reinforcing an outnumbered side (0 B).</summary>
    public static int GetCoalitionCapQuota(
        in OnlineAiBudget budget, int coalitionIndex, int coalitionCount, int coalitionHumans = 0, int totalHumans = 0)
    {
        if (budget.MaxCapFighters <= 0 || coalitionCount <= 0 || coalitionIndex < 0 || coalitionIndex >= coalitionCount)
            return 0;

        int baseShare = budget.MaxCapFighters / coalitionCount;
        int remainder = budget.MaxCapFighters % coalitionCount;
        int quota = baseShare + (coalitionIndex < remainder ? 1 : 0);

        if (totalHumans > 0 && coalitionCount == 2 && budget.MaxCapFighters >= 2)
        {
            int enemyHumans = totalHumans - coalitionHumans;
            int deficit = enemyHumans - coalitionHumans;
            if (deficit >= 2 && quota < budget.MaxCapFighters) quota++;
            else if (deficit <= -2 && quota > 0) quota--;
        }

        return quota;
    }

    /// <summary>
    /// Mode-aware CAP fighter coalition quota (Spec 0143, 0 B). In <see cref="OnlinePlayMode.Coop"/>,
    /// allocates 0 CAP fighters to the human coalition and 100% of the CAP budget to the opposing AI side(s).
    /// </summary>
    public static int GetCoalitionCapQuota(
        in OnlineAiBudget budget,
        int coalitionIndex,
        int coalitionCount,
        int coalitionHumans,
        int totalHumans,
        OnlinePlayMode playMode,
        int coopPlayerCoalitionIndex)
    {
        if (playMode != OnlinePlayMode.Coop || coopPlayerCoalitionIndex < 0 || coalitionCount < 2)
            return GetCoalitionCapQuota(in budget, coalitionIndex, coalitionCount, coalitionHumans, totalHumans);

        if (budget.MaxCapFighters <= 0 || coalitionIndex < 0 || coalitionIndex >= coalitionCount)
            return 0;
        if (coalitionIndex == coopPlayerCoalitionIndex)
            return 0;

        int aiCoalitions = coalitionCount - 1;
        int aiRank = coalitionIndex < coopPlayerCoalitionIndex ? coalitionIndex : coalitionIndex - 1;
        int baseShare = budget.MaxCapFighters / aiCoalitions;
        int remainder = budget.MaxCapFighters % aiCoalitions;
        return baseShare + (aiRank < remainder ? 1 : 0);
    }

    /// <summary>Computes non-negative AI spawn deficits against a target budget (0 B).</summary>
    public static OnlineAiRoleDeficits ComputeDeficits(in OnlineAiBudget budget, in OnlineAiSlotCounts active)
    {
        int cap = budget.MaxCapFighters - active.ActiveCapFighters;
        int bomber = budget.MaxBomberRaidAircraft - active.ActiveBomberRaidAircraft;
        int escort = budget.MaxEscortFighters - active.ActiveEscortFighters;
        int recon = budget.MaxReconAircraft - active.ActiveReconAircraft;
        return new OnlineAiRoleDeficits(
            cap > 0 ? cap : 0,
            bomber > 0 ? bomber : 0,
            escort > 0 ? escort : 0,
            recon > 0 ? recon : 0);
    }

    /// <summary>Advances the scaler clock and refreshes <see cref="CurrentBudget"/> with strictly zero allocations.</summary>
    public OnlineAiBudget Tick(double dt, int humanPlayers, double serverTickMs = 0.0)
    {
        if (double.IsFinite(dt) && dt > 0.0) _elapsedSeconds += dt;
        CurrentBudget = ComputeBudget(humanPlayers, serverTickMs, _operation.DefaultPlayMode, _operation.MissionProfile, _operation.EffectiveAiTuning);
        return CurrentBudget;
    }

    /// <summary>Mode- and profile-aware tick overload refreshing <see cref="CurrentBudget"/> with zero allocations.</summary>
    public OnlineAiBudget Tick(
        double dt,
        int humanPlayers,
        double serverTickMs,
        OnlinePlayMode playMode,
        OnlineMissionProfile profile,
        OperationAiTuning? tuning = null)
    {
        if (double.IsFinite(dt) && dt > 0.0) _elapsedSeconds += dt;
        CurrentBudget = ComputeBudget(humanPlayers, serverTickMs, playMode, profile, tuning ?? _operation.EffectiveAiTuning);
        return CurrentBudget;
    }

    /// <summary>Classifies any Iron Skies aircraft ID into its historical combat role class (0 B).</summary>
    public static OnlineAiAircraftClass ClassifyAircraft(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId)) return OnlineAiAircraftClass.Fighter;
        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();

        if (id.Equals("b17g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b24j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("lancaster-b1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("halifax-b3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he177", StringComparison.OrdinalIgnoreCase))
            return OnlineAiAircraftClass.HeavyBomber;

        if (id.Equals("b25j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b26b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju88-a4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he111-h16", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wellington-bx", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("g4m1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("pe2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("tu2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("a20g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ar234-b2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sm79", StringComparison.OrdinalIgnoreCase))
            return OnlineAiAircraftClass.MediumBomber;

        if (id.Equals("mosquito-fb6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p38j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf110-g4", StringComparison.OrdinalIgnoreCase))
            return OnlineAiAircraftClass.TwinFighterOrRecon;

        if (id.Equals("ju87d", StringComparison.OrdinalIgnoreCase)
            || id.Equals("d3a1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il2m3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("hs129", StringComparison.OrdinalIgnoreCase))
            return OnlineAiAircraftClass.AttackerOrDiveBomber;

        if (id.Equals("c47", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju52-3m", StringComparison.OrdinalIgnoreCase)
            || id.Equals("po2", StringComparison.OrdinalIgnoreCase))
            return OnlineAiAircraftClass.Transport;

        return OnlineAiAircraftClass.Fighter;
    }

    /// <summary>
    /// Deterministically selects an airfield, aircraft ID, and valid loadout from the operation's
    /// planeset for <paramref name="role"/> and <paramref name="coalitionId"/>. Zero allocations.
    /// </summary>
    public bool TrySelectAircraft(
        string? coalitionId,
        OnlineAiRole role,
        out int airfieldIndex,
        out string airfieldId,
        out string aircraftId,
        out string loadoutName,
        CoalitionPlaneset? planeset = null)
    {
        airfieldIndex = -1;
        airfieldId = string.Empty;
        aircraftId = string.Empty;
        loadoutName = string.Empty;

        int colIdx = _operation.FindCoalitionIndex(coalitionId);
        if (colIdx < 0) return false;

        int bestScore = int.MinValue;
        int tieCount = 0;
        int chosenAf = -1;
        int chosenPlane = -1;

        for (int a = 0; a < _operation.Airfields.Length; a++)
        {
            if (_airfields[a].CoalitionIndex != colIdx) continue;
            if (planeset is not null && !planeset.IsAirfieldOperational(a)) continue;

            OperationAirfieldDef af = _operation.Airfields[a];
            for (int p = 0; p < af.Planeset.Length; p++)
            {
                OperationPlaneEntry plane = af.Planeset[p];
                if (planeset is not null)
                {
                    PlaneStockSnapshot snap = planeset.GetPlaneStock(a, p);
                    if (snap.MaxStock > 0 && snap.AvailableStock <= 0) continue;
                }

                int score = ScoreCandidate(af, plane, role, _operation.MissionProfile);
                if (score > bestScore)
                {
                    bestScore = score;
                    tieCount = 1;
                    chosenAf = a;
                    chosenPlane = p;
                }
                else if (score == bestScore)
                {
                    tieCount++;
                    if ((int)(_rng.NextUInt64() % (ulong)tieCount) == 0)
                    {
                        chosenAf = a;
                        chosenPlane = p;
                    }
                }
            }
        }

        if (chosenAf < 0 || chosenPlane < 0) return false;

        OperationAirfieldDef selectedAf = _operation.Airfields[chosenAf];
        OperationPlaneEntry selectedPlane = selectedAf.Planeset[chosenPlane];
        airfieldIndex = chosenAf;
        airfieldId = selectedAf.AirfieldId;
        aircraftId = selectedPlane.AircraftId;
        loadoutName = SelectLoadout(selectedPlane, role);
        return true;
    }

    /// <summary>Builds a complete deterministic <see cref="OnlineAiFlightPlan"/> (airfield -> target -> RTB).</summary>
    public bool TryBuildFlightPlan(
        OnlineAiRole role,
        string? coalitionId,
        double targetLat,
        double targetLon,
        int requestedFlightSize,
        uint taskId,
        out OnlineAiFlightPlan? plan,
        CoalitionPlaneset? planeset = null)
    {
        Span<OnlineAiWaypoint> wps = stackalloc OnlineAiWaypoint[MaxWaypointsPerPlan];
        if (!TryBuildFlightPlanInto(role, coalitionId, targetLat, targetLon, requestedFlightSize, taskId, wps, out OnlineAiFlightPlanHeader hdr, out int wpCount, planeset))
        {
            plan = null;
            return false;
        }

        var copy = new OnlineAiWaypoint[wpCount];
        for (int i = 0; i < wpCount; i++) copy[i] = wps[i];
        plan = new OnlineAiFlightPlan(
            hdr.PlanId, hdr.TaskId, hdr.CoalitionId, hdr.Role, hdr.AircraftId, hdr.LoadoutName,
            hdr.OriginAirfieldId, hdr.FlightSize, hdr.UsesAirSpawnGate,
            hdr.SpawnLat, hdr.SpawnLon, hdr.SpawnAltitudeM, hdr.SpawnHeadingDeg, hdr.SpawnAirspeedMs, copy);
        return true;
    }

    /// <summary>
    /// Zero-allocation flight-plan builder writing ordered waypoints (Ingress -> Target/Patrol -> Egress -> RTB)
    /// into <paramref name="waypointBuffer"/>.
    /// </summary>
    public bool TryBuildFlightPlanInto(
        OnlineAiRole role,
        string? coalitionId,
        double targetLat,
        double targetLon,
        int requestedFlightSize,
        uint taskId,
        Span<OnlineAiWaypoint> waypointBuffer,
        out OnlineAiFlightPlanHeader header,
        out int waypointCount,
        CoalitionPlaneset? planeset = null)
    {
        header = default;
        waypointCount = 0;
        if (waypointBuffer.Length < MaxWaypointsPerPlan || !double.IsFinite(targetLat) || !double.IsFinite(targetLon))
            return false;

        int colIdx = _operation.FindCoalitionIndex(coalitionId);
        if (colIdx < 0) return false;

        if (!TrySelectAircraft(coalitionId, role, out int afIdx, out string afId, out string acId, out string loadout, planeset))
            return false;

        ref readonly AirfieldCacheEntry af = ref _airfields[afIdx];
        OnlineAiAircraftClass acClass = ClassifyAircraft(acId);

        int maxAllowedSize = role switch
        {
            OnlineAiRole.BomberRaid or OnlineAiRole.GroundAttack => CurrentBudget.MaxBomberRaidAircraft > 0
                ? CurrentBudget.MaxBomberRaidAircraft
                : (_operation.EffectiveAiTuning.BomberWaveSize > 6 ? _operation.EffectiveAiTuning.BomberWaveSize : 6),
            OnlineAiRole.EscortFighter => CurrentBudget.MaxEscortFighters > 0 ? CurrentBudget.MaxEscortFighters : 4,
            OnlineAiRole.Recon => CurrentBudget.MaxReconAircraft > 0 ? CurrentBudget.MaxReconAircraft : 2,
            _ => 4,
        };
        int flightSize = requestedFlightSize < 1 ? 1 : (requestedFlightSize > maxAllowedSize ? maxAllowedSize : requestedFlightSize);

        bool isBlitz = _operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense;
        bool fastOrSwarmProfile = _operation.MissionProfile is OnlineMissionProfile.FastAirCombat
            or OnlineMissionProfile.BomberSwarmDefense
            or OnlineMissionProfile.BlitzWaveDefense;
        bool useGate = af.HasAirGate && (
            role == OnlineAiRole.BomberRaid
            || role == OnlineAiRole.GroundAttack
            || role == OnlineAiRole.EscortFighter
            || (fastOrSwarmProfile && role == OnlineAiRole.CapFighter));
        double cruiseAltM = ResolveCruiseAltitudeM(role, acClass, useGate ? af.GateAltM : 0.0, _operation.MissionProfile);
        double cruiseSpeedMs = ResolveCruiseSpeedMs(role, acClass);

        double spawnLat = useGate ? af.GateLat : af.Lat;
        double spawnLon = useGate ? af.GateLon : af.Lon;
        double spawnAltM = isBlitz
            ? cruiseAltM
            : (useGate ? af.GateAltM : DeterministicMath.Min(cruiseAltM, 1200.0));
        if (isBlitz && (role == OnlineAiRole.BomberRaid || role == OnlineAiRole.GroundAttack || role == OnlineAiRole.EscortFighter))
        {
            // Keep Blitz strike waves close (~9-11 km from target) so Wave 1 & follow-on waves
            // deliver continuous low-to-middle altitude action throughout a 5-6 minute round.
            OnlineGciDirector.ComputeBearingAndDistanceMeters(targetLat, targetLon, spawnLat, spawnLon, out _, out double distToTgtM);
            double maxIngressM = role == OnlineAiRole.GroundAttack ? 9_500.0 : 11_000.0;
            if (distToTgtM > maxIngressM && distToTgtM > 100.0)
            {
                double t = maxIngressM / distToTgtM;
                spawnLat = DeterministicMath.Lerp(targetLat, spawnLat, t);
                spawnLon = DeterministicMath.Lerp(targetLon, spawnLon, t);
            }
        }
        OnlineGciDirector.ComputeBearingAndDistanceMeters(spawnLat, spawnLon, targetLat, targetLon, out double toTargetBearing, out _);
        double spawnHdg = isBlitz ? toTargetBearing : (useGate ? af.GateHeadingDeg : toTargetBearing);
        double spawnSpeed = useGate && !isBlitz ? af.GateSpeedMs : cruiseSpeedMs * 0.92;

        // Build deterministic 4-leg route: Ingress (35%) -> Target/Patrol -> Egress (lateral offset) -> RTB (origin airfield).
        double ingressLat = DeterministicMath.Lerp(spawnLat, targetLat, 0.35);
        double ingressLon = DeterministicMath.Lerp(spawnLon, targetLon, 0.35);
        double egressLat = DeterministicMath.Lerp(targetLat, af.Lat, 0.45);
        double egressLon = DeterministicMath.Lerp(targetLat, af.Lon, 0.45);
        double latShift = (targetLon - af.Lon) * 0.12;
        double lonShift = -(targetLat - af.Lat) * 0.12;
        egressLat = DeterministicMath.Clamp(egressLat + latShift, _operation.AoBounds.MinLat, _operation.AoBounds.MaxLat);
        egressLon = DeterministicMath.Clamp(egressLon + lonShift, _operation.AoBounds.MinLon, _operation.AoBounds.MaxLon);

        OnlineAiWaypointKind missionWpKind = role == OnlineAiRole.CapFighter
            ? OnlineAiWaypointKind.Patrol
            : OnlineAiWaypointKind.Target;
        double loiterS = role == OnlineAiRole.CapFighter ? 300.0 : (role == OnlineAiRole.EscortFighter ? 120.0 : 0.0);

        waypointBuffer[0] = new OnlineAiWaypoint(OnlineAiWaypointKind.Ingress, ingressLat, ingressLon, cruiseAltM, cruiseSpeedMs, 0.0);
        waypointBuffer[1] = new OnlineAiWaypoint(missionWpKind, targetLat, targetLon, cruiseAltM, cruiseSpeedMs, loiterS);
        waypointBuffer[2] = new OnlineAiWaypoint(OnlineAiWaypointKind.Egress, egressLat, egressLon, cruiseAltM * 0.90, cruiseSpeedMs, 0.0);
        waypointBuffer[3] = new OnlineAiWaypoint(OnlineAiWaypointKind.Rtb, af.Lat, af.Lon, 600.0, cruiseSpeedMs * 0.80, 0.0);
        waypointCount = 4;

        header = new OnlineAiFlightPlanHeader(
            _nextPlanId++, taskId, _operation.Coalitions[colIdx].Id, role, acId, loadout, afId,
            flightSize, useGate, spawnLat, spawnLon, spawnAltM, spawnHdg, spawnSpeed);
        return true;
    }

    private static int ScoreCandidate(
        OperationAirfieldDef af,
        OperationPlaneEntry plane,
        OnlineAiRole role,
        OnlineMissionProfile profile = OnlineMissionProfile.TheatreOps)
    {
        OnlineAiAircraftClass cls = ClassifyAircraft(plane.AircraftId);
        int score = 0;

        switch (role)
        {
            case OnlineAiRole.CapFighter:
                score = cls switch
                {
                    OnlineAiAircraftClass.Fighter => 100,
                    OnlineAiAircraftClass.TwinFighterOrRecon => 70,
                    OnlineAiAircraftClass.AttackerOrDiveBomber => 40,
                    OnlineAiAircraftClass.MediumBomber => 10,
                    OnlineAiAircraftClass.HeavyBomber => 5,
                    _ => -50,
                };
                if (plane.IsUnlimited) score += 15;
                if (af.Tier == AirfieldTier.Forward) score += 10;
                else if (af.Tier == AirfieldTier.Tactical) score += 6;
                break;

            case OnlineAiRole.EscortFighter:
                score = cls switch
                {
                    OnlineAiAircraftClass.Fighter => 95,
                    OnlineAiAircraftClass.TwinFighterOrRecon => 85,
                    OnlineAiAircraftClass.AttackerOrDiveBomber => 35,
                    OnlineAiAircraftClass.MediumBomber => 10,
                    OnlineAiAircraftClass.HeavyBomber => 5,
                    _ => -50,
                };
                if (IsPreferredEscortFighter(plane.AircraftId))
                    score += 12;
                if (plane.IsUnlimited) score += 10;
                if (af.Tier == AirfieldTier.Tactical) score += 8;
                break;

            case OnlineAiRole.GroundAttack:
                bool dedicatedAttacker = cls == OnlineAiAircraftClass.AttackerOrDiveBomber
                    || IsPreferredGroundAttacker(plane.AircraftId);
                bool hasOrdnance = HasBombOrRocketLoadout(plane);
                if (dedicatedAttacker) score = 120;
                else if (cls == OnlineAiAircraftClass.MediumBomber) score = 82;
                else if ((cls == OnlineAiAircraftClass.Fighter || cls == OnlineAiAircraftClass.TwinFighterOrRecon) && hasOrdnance) score = 78;
                else if (cls == OnlineAiAircraftClass.HeavyBomber) score = 35;
                else score = -50;
                if (hasOrdnance) score += 15;
                if ((af.SpawnModes & SpawnModeFlags.AirGate) != 0 && af.AirSpawnGate is not null) score += 8;
                break;

            case OnlineAiRole.BomberRaid:
                bool blitzProfile = profile == OnlineMissionProfile.BlitzWaveDefense;
                score = cls switch
                {
                    OnlineAiAircraftClass.HeavyBomber => blitzProfile ? 92 : 110,
                    OnlineAiAircraftClass.MediumBomber => blitzProfile && IsPreferredGroundAttacker(plane.AircraftId) ? 75 : (blitzProfile ? 115 : 100),
                    OnlineAiAircraftClass.AttackerOrDiveBomber => 60,
                    OnlineAiAircraftClass.TwinFighterOrRecon => 45,
                    OnlineAiAircraftClass.Fighter => HasBombOrRocketLoadout(plane) ? 50 : 20,
                    _ => -50,
                };
                if (af.Tier == AirfieldTier.Strategic) score += 15;
                else if (af.Tier == AirfieldTier.Tactical) score += 10;
                if ((af.SpawnModes & SpawnModeFlags.AirGate) != 0 && af.AirSpawnGate is not null) score += 8;
                break;

            case OnlineAiRole.Recon:
                score = cls switch
                {
                    OnlineAiAircraftClass.TwinFighterOrRecon => 110,
                    OnlineAiAircraftClass.Fighter => 90,
                    OnlineAiAircraftClass.MediumBomber => 55,
                    OnlineAiAircraftClass.AttackerOrDiveBomber => 30,
                    OnlineAiAircraftClass.HeavyBomber => 10,
                    _ => -50,
                };
                if (IsPreferredReconAircraft(plane.AircraftId))
                    score += 15;
                break;
        }

        return score;
    }

    private static string SelectLoadout(OperationPlaneEntry plane, OnlineAiRole role)
    {
        if (plane.AllowedLoadouts.Length == 0) return string.Empty;
        if (role != OnlineAiRole.BomberRaid && role != OnlineAiRole.GroundAttack)
            return plane.IsLoadoutAllowed(string.Empty) ? string.Empty : plane.AllowedLoadouts[0];

        // Prefer a non-empty bomb/rocket ordnance loadout for bomber & ground-attack waves when permitted.
        for (int i = 0; i < plane.AllowedLoadouts.Length; i++)
        {
            string lo = plane.AllowedLoadouts[i];
            if (lo.Length == 0) continue;
            if (IsOrdnanceLoadoutName(lo))
            {
                return lo;
            }
        }

        return plane.AllowedLoadouts[0];
    }

    private static bool HasBombOrRocketLoadout(OperationPlaneEntry plane)
    {
        for (int i = 0; i < plane.AllowedLoadouts.Length; i++)
            if (IsOrdnanceLoadoutName(plane.AllowedLoadouts[i])) return true;
        return false;
    }

    private static bool IsOrdnanceLoadoutName(string lo) =>
        lo.Length > 0 && (
            ContainsOrdinalIgnoreCase(lo, "lb")
            || ContainsOrdinalIgnoreCase(lo, "kg")
            || ContainsOrdinalIgnoreCase(lo, "sc")
            || ContainsOrdinalIgnoreCase(lo, "pc")
            || ContainsOrdinalIgnoreCase(lo, "sd")
            || ContainsOrdinalIgnoreCase(lo, "ab")
            || ContainsOrdinalIgnoreCase(lo, "cookie")
            || ContainsOrdinalIgnoreCase(lo, "fab")
            || ContainsOrdinalIgnoreCase(lo, "rp3")
            || ContainsOrdinalIgnoreCase(lo, "hvar"));

    private static bool IsPreferredGroundAttacker(string aircraftId)
    {
        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();
        return id.Equals("a20g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju87d", StringComparison.OrdinalIgnoreCase)
            || id.Equals("d3a1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il2m3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("hs129", StringComparison.OrdinalIgnoreCase)
            || id.Equals("typhoon-1b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("mosquito-fb6", StringComparison.OrdinalIgnoreCase);
    }

    private static double ResolveCruiseAltitudeM(
        OnlineAiRole role,
        OnlineAiAircraftClass cls,
        double gateAltM,
        OnlineMissionProfile profile = OnlineMissionProfile.TheatreOps)
    {
        if (profile == OnlineMissionProfile.BlitzWaveDefense)
        {
            return role switch
            {
                OnlineAiRole.GroundAttack => DeterministicMath.Clamp(gateAltM > 400.0 ? gateAltM * 0.65 : 900.0, 700.0, 1250.0),
                OnlineAiRole.BomberRaid => DeterministicMath.Clamp(gateAltM > 400.0 ? gateAltM : 1650.0, 1200.0, 2000.0),
                OnlineAiRole.EscortFighter => DeterministicMath.Clamp(gateAltM > 400.0 ? gateAltM + 350.0 : 1950.0, 1500.0, 2350.0),
                _ => DeterministicMath.Clamp(gateAltM > 400.0 ? gateAltM : 1750.0, 1400.0, 2200.0),
            };
        }

        if (gateAltM > 500.0 && (role == OnlineAiRole.BomberRaid || role == OnlineAiRole.GroundAttack || role == OnlineAiRole.CapFighter))
            return gateAltM;
        return role switch
        {
            OnlineAiRole.GroundAttack => 1100.0,
            OnlineAiRole.BomberRaid => cls == OnlineAiAircraftClass.HeavyBomber ? 5200.0 : 3800.0,
            OnlineAiRole.EscortFighter => gateAltM > 500.0 ? gateAltM + 400.0 : 4500.0,
            OnlineAiRole.Recon => 3200.0, // squarely inside [800, 6500] m AGL recon camera window
            _ => 3600.0,
        };
    }

    private static double ResolveCruiseSpeedMs(OnlineAiRole role, OnlineAiAircraftClass cls) => role switch
    {
        OnlineAiRole.GroundAttack => cls == OnlineAiAircraftClass.AttackerOrDiveBomber ? 92.0 : 114.0,
        OnlineAiRole.BomberRaid => cls == OnlineAiAircraftClass.HeavyBomber ? 96.0 : 112.0,
        OnlineAiRole.Recon => 142.0,
        OnlineAiRole.EscortFighter => 132.0,
        _ => 135.0,
    };

    private static bool IsPreferredEscortFighter(string aircraftId)
    {
        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();
        return id.Equals("p51d-25", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p47d-25", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p38j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf110-g4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-a8", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-d9", StringComparison.OrdinalIgnoreCase);
    }

    private static bool IsPreferredReconAircraft(string aircraftId)
    {
        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();
        return id.Equals("mosquito-fb6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ar234-b2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p38j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p51d-25", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk14", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf110-g4", StringComparison.OrdinalIgnoreCase);
    }

    private static bool ContainsOrdinalIgnoreCase(string haystack, string needle) =>
        haystack.IndexOf(needle, StringComparison.OrdinalIgnoreCase) >= 0;

    private static ulong ComputeSeed(OperationDefinition op)
    {
        ulong hash = 14695981039346656037UL ^ op.Weather.SemiDynamicSeed ^ 0xA1_5CA1EUL;
        for (int i = 0; i < op.Id.Length; i++)
        {
            hash ^= op.Id[i];
            hash *= 1099511628211UL;
        }

        return hash == 0UL ? 0x0128_A15CUL : hash;
    }
}
