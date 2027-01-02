using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>High-level ambient air-traffic mission category (Spec 0072).</summary>
public enum AirTrafficMissionKind : byte
{
    PointToPoint = 0,
    TrainingCircuit = 1,
}

/// <summary>Deterministic lifecycle phase shared between macro progression and 6-DOF <c>AirTrafficPilot</c>.</summary>
public enum AirTrafficPhase : byte
{
    Parked = 0,
    TakeoffRoll = 1,
    InitialClimb = 2,
    Cruise = 3,
    Descent = 4,
    PatternEntry = 5,
    Downwind = 6,
    Base = 7,
    FinalApproach = 8,
    Flare = 9,
    Rollout = 10,
    VacateRunway = 11,
    Turnaround = 12,
}

/// <summary>Identifies a specific runway strip and circuit direction on an active airfield.</summary>
public readonly record struct AirRunwayRef(int AirfieldIndex, int RunwayIndex, bool RightHandPattern);

/// <summary>Static non-fighter/utility/training air-traffic archetype descriptor.</summary>
public readonly record struct AirTrafficArchetype(
    uint ArchetypeId,
    string AircraftId,
    TrafficFaction Faction,
    double CruiseSpeedMs,
    double ApproachSpeedMs,
    double ClimbRateMs,
    double MinRunwayLengthM,
    double CruiseAltMinAglM,
    double CruiseAltMaxAglM,
    bool SuitableForTraining,
    bool SuitableForFerry,
    double WingSpanM,
    double FuselageLengthM);

/// <summary>Density budget for SP 300 km ambient air traffic (Spec 0072).</summary>
public readonly record struct AirTrafficDensityTarget(
    int MaxMacroActors,
    int MaxTier0Air,
    int MaxTier1Silhouettes);

/// <summary>Mutable value-type plan and macro state for one ambient air-traffic aircraft.</summary>
public struct AirTrafficPlanRecord
{
    public ulong ActorId;
    public int DirectorIndex;
    public uint ArchetypeId;
    public TrafficFaction Faction;
    public AirTrafficMissionKind MissionKind;
    public AirTrafficPhase Phase;
    public AirRunwayRef Departure;
    public AirRunwayRef Arrival;
    public double GroundElevationDepM;
    public double GroundElevationArrM;
    public double CruiseAltitudeMsl;
    public double PatternAltitudeMsl;
    public double CruiseSpeedMs;
    public double ApproachSpeedMs;
    public double ClimbRateMs;
    public double LegDistanceM;
    public double LegProgressM;
    public double PhaseTimerSec;
    public double TurnaroundDurationSec;
    public double EastM;
    public double NorthM;
    public double AltitudeM;
    public double HeadingRad;
    public double SpeedMs;
    public bool TouchAndGo;
    public bool IsTier0Controlled;
}

/// <summary>
/// Engine-free, deterministic 300 km singleplayer ambient air-traffic planner, macro stepper,
/// and runway deconfliction coordinator (Spec 0072 / ADR-0036). Strictly <c>double</c> and
/// <see cref="DeterministicMath"/>; <see cref="StepMacro"/> and runway checks allocate <c>0 B/tick</c>.
/// </summary>
public sealed partial class AirTrafficPlanner
{
    public const double PlanningRadiusMeters = 300_000.0;
    public const double MinFerryLegMeters = 25_000.0;
    public const double MaxFerryLegMeters = 260_000.0;
    public const double PatternAbeamOffsetMeters = 1_450.0;
    public const double PatternBaseExtensionMeters = 2_500.0;
    public const double FinalCaptureDistanceMeters = 3_200.0;
    public const double PatternAglMeters = 320.0;
    public const double ClimbReleaseAglMeters = 180.0;
    public const double TouchdownZoneOffsetMeters = 150.0;
    public const double PlayerReservationOwnerId = 1.0;
    public const ulong PlayerOwnerId = 1UL;
    public const ulong BaseAirActorId = 900_000UL;
    public const int MaxPlans = 256;

    private const int MaxRunwayReservations = 64;
    private const double DefaultPlayerRunwayHoldSec = 45.0;
    private const double MacroClimbHorizontalSpeedScale = 0.72;
    private const double MacroPatternSpeedScale = 0.76;

    private struct RunwayReservation
    {
        public int AirfieldIndex;
        public int RunwayIndex;
        public ulong OwnerId;
        public double ExpiresAtSec;
        public bool Active;
    }

    private static readonly AirTrafficArchetype[] Roster =
    {
        // Allies — authentic WW2 transport, utility, ferry, and OTU training types
        new(100u, "c47", TrafficFaction.Allies, 72.0, 44.0, 4.0, 900.0, 750.0, 1800.0, true, true, 29.1, 19.6),
        new(101u, "wellington-bx", TrafficFaction.Allies, 82.0, 52.0, 3.8, 1100.0, 1000.0, 2200.0, false, true, 26.3, 19.7),
        new(102u, "b25j", TrafficFaction.Allies, 94.0, 56.0, 5.0, 1100.0, 950.0, 2200.0, false, true, 20.6, 16.1),
        new(103u, "a20g", TrafficFaction.Allies, 96.0, 56.0, 5.5, 1100.0, 850.0, 2000.0, false, true, 18.7, 14.6),
        new(104u, "hurricane-mk2b", TrafficFaction.Allies, 90.0, 48.0, 6.5, 900.0, 650.0, 1600.0, true, true, 12.2, 9.8),
        new(105u, "spitfire-mk2a", TrafficFaction.Allies, 96.0, 48.0, 7.0, 900.0, 700.0, 1600.0, true, false, 11.2, 9.1),
        new(106u, "p47b", TrafficFaction.Allies, 100.0, 52.0, 6.5, 1000.0, 800.0, 1800.0, true, true, 12.4, 11.0),
        new(107u, "b17g", TrafficFaction.Allies, 82.0, 52.0, 3.5, 1400.0, 1200.0, 2400.0, false, true, 31.6, 22.7),

        // Axis — authentic WW2 transport, courier/utility, ferry, and training types
        new(200u, "ju52-3m", TrafficFaction.Axis, 58.0, 37.0, 3.2, 900.0, 600.0, 1500.0, true, true, 29.2, 18.9),
        new(201u, "he111-h16", TrafficFaction.Axis, 84.0, 50.0, 3.8, 1100.0, 950.0, 2100.0, false, true, 22.6, 16.4),
        new(202u, "ju88-a4", TrafficFaction.Axis, 92.0, 56.0, 4.8, 1100.0, 900.0, 2100.0, true, true, 20.1, 14.4),
        new(203u, "bf109-f2", TrafficFaction.Axis, 98.0, 52.0, 7.0, 900.0, 700.0, 1600.0, true, true, 9.9, 8.9),
        new(204u, "bf110-g4", TrafficFaction.Axis, 92.0, 56.0, 5.2, 1100.0, 850.0, 1900.0, true, true, 16.3, 13.1),
        new(205u, "ju87d", TrafficFaction.Axis, 84.0, 44.0, 5.0, 850.0, 700.0, 1600.0, true, true, 15.0, 11.5),
        new(206u, "hs129", TrafficFaction.Axis, 82.0, 46.0, 5.5, 900.0, 720.0, 1650.0, true, true, 14.2, 9.75),
        new(207u, "he177", TrafficFaction.Axis, 102.0, 56.0, 4.2, 1450.0, 1200.0, 2500.0, false, true, 31.44, 22.0),
        new(208u, "a6m2", TrafficFaction.Axis, 96.0, 42.0, 9.0, 850.0, 620.0, 1600.0, true, false, 12.0, 9.06),
        new(213u, "a6m5", TrafficFaction.Axis, 106.0, 44.0, 9.8, 850.0, 680.0, 1700.0, true, false, 11.0, 9.12),
        new(209u, "d3a1", TrafficFaction.Axis, 82.0, 40.0, 5.5, 850.0, 680.0, 1600.0, true, true, 14.36, 10.20),
        new(210u, "mc202", TrafficFaction.Axis, 102.0, 48.0, 8.5, 900.0, 680.0, 1650.0, true, false, 10.58, 8.85),
        new(211u, "g4m1", TrafficFaction.Axis, 88.0, 44.0, 4.6, 1150.0, 950.0, 2200.0, false, true, 24.89, 19.97),
        new(212u, "sm79", TrafficFaction.Axis, 96.0, 44.0, 5.2, 1050.0, 850.0, 2000.0, true, true, 21.20, 16.20),
        new(213u, "cr42", TrafficFaction.Axis, 84.0, 38.0, 8.0, 750.0, 560.0, 1450.0, true, false, 9.70, 8.27),
        new(215u, "ki43", TrafficFaction.Axis, 98.0, 41.0, 9.5, 820.0, 600.0, 1550.0, true, false, 10.84, 8.92),

        // Soviet — Lend-Lease transport/utility/training types operated historically by VVS
        new(300u, "c47", TrafficFaction.Soviet, 72.0, 44.0, 4.0, 900.0, 750.0, 1750.0, true, true, 29.1, 19.6),
        new(301u, "a20g", TrafficFaction.Soviet, 96.0, 56.0, 5.5, 1100.0, 850.0, 2000.0, false, true, 18.7, 14.6),
        new(302u, "b25j", TrafficFaction.Soviet, 94.0, 56.0, 5.0, 1100.0, 950.0, 2100.0, false, true, 20.6, 16.1),
        new(303u, "hurricane-mk2b", TrafficFaction.Soviet, 90.0, 48.0, 6.5, 900.0, 650.0, 1500.0, true, true, 12.2, 9.8),
        new(304u, "spitfire-mk9", TrafficFaction.Soviet, 102.0, 52.0, 7.5, 900.0, 700.0, 1700.0, true, false, 11.2, 9.5),
        new(305u, "la5fn", TrafficFaction.Soviet, 108.0, 52.0, 8.0, 900.0, 680.0, 1700.0, true, false, 9.8, 8.7),
        new(306u, "p39q", TrafficFaction.Soviet, 102.0, 52.0, 7.5, 950.0, 700.0, 1700.0, true, true, 10.36, 9.19),
        new(307u, "yak9", TrafficFaction.Soviet, 102.0, 50.0, 8.0, 850.0, 650.0, 1750.0, true, true, 9.74, 8.55),
        new(308u, "yak3", TrafficFaction.Soviet, 108.0, 48.0, 8.0, 850.0, 650.0, 1700.0, true, true, 9.2, 8.5),
        new(309u, "il2m3", TrafficFaction.Soviet, 86.0, 48.0, 5.5, 800.0, 450.0, 1400.0, true, true, 14.6, 11.65),
        new(310u, "pe2", TrafficFaction.Soviet, 108.0, 56.0, 6.5, 1100.0, 900.0, 2200.0, false, true, 17.16, 12.66),
        new(311u, "yak1", TrafficFaction.Soviet, 98.0, 48.0, 7.5, 850.0, 650.0, 1700.0, true, true, 10.00, 8.48),
        new(312u, "tu2", TrafficFaction.Soviet, 114.0, 58.0, 7.0, 1150.0, 950.0, 2300.0, false, true, 18.86, 13.80),
        new(313u, "la7", TrafficFaction.Soviet, 112.0, 52.0, 8.2, 900.0, 680.0, 1700.0, true, false, 9.8, 8.7),
        new(314u, "il4", TrafficFaction.Soviet, 92.0, 48.0, 4.5, 1200.0, 1000.0, 2400.0, false, true, 21.44, 14.85),
        new(315u, "i16", TrafficFaction.Soviet, 84.0, 40.0, 6.5, 750.0, 550.0, 1500.0, true, true, 9.0, 6.13),
        new(316u, "po2", TrafficFaction.Soviet, 36.0, 23.0, 2.8, 350.0, 260.0, 650.0, true, true, 11.4, 8.17),

        // Neutral — Swedish, Swiss, Spanish, and Portuguese transport & training types
        new(400u, "c47", TrafficFaction.Neutral, 72.0, 44.0, 4.0, 900.0, 750.0, 1700.0, true, true, 29.1, 19.6),
        new(401u, "ju52-3m", TrafficFaction.Neutral, 58.0, 37.0, 3.2, 900.0, 650.0, 1500.0, true, true, 29.2, 18.9),
        new(402u, "bf109-f2", TrafficFaction.Neutral, 98.0, 52.0, 7.0, 900.0, 700.0, 1600.0, true, false, 9.9, 8.9),
        new(403u, "hurricane-mk2b", TrafficFaction.Neutral, 90.0, 48.0, 6.5, 900.0, 650.0, 1500.0, true, false, 12.2, 9.8),
    };

    private readonly AirTrafficPlanRecord[] _plans = new AirTrafficPlanRecord[MaxPlans];
    private readonly RunwayReservation[] _reservations = new RunwayReservation[MaxRunwayReservations];
    private AirfieldPlacementSpec[] _airfields = Array.Empty<AirfieldPlacementSpec>();
    private int _planCount;
    private double _simTimeSec;

    public int PlanCount => _planCount;
    public double SimTimeSeconds => _simTimeSec;
    public AirfieldPlacementSpec[] Airfields => _airfields;

    public ref AirTrafficPlanRecord GetPlan(int index) => ref _plans[index];
    public ref readonly AirTrafficPlanRecord GetPlanReadOnly(int index) => ref _plans[index];

    public static ReadOnlySpan<AirTrafficArchetype> AllArchetypes => Roster;

    public static AirTrafficDensityTarget GetDensityTargets(TrafficDensityPreset preset) => preset switch
    {
        TrafficDensityPreset.Off => new AirTrafficDensityTarget(0, 0, 0),
        TrafficDensityPreset.Low => new AirTrafficDensityTarget(55, 8, 24),
        TrafficDensityPreset.High => new AirTrafficDensityTarget(170, 22, 72),
        _ => new AirTrafficDensityTarget(110, 14, 48),
    };

    public static bool TryGetArchetype(uint archetypeId, out AirTrafficArchetype archetype)
    {
        for (int i = 0; i < Roster.Length; i++)
        {
            if (Roster[i].ArchetypeId == archetypeId)
            {
                archetype = Roster[i];
                return true;
            }
        }

        archetype = default;
        return false;
    }

    public static TrafficFaction ResolveAirfieldFaction(
        in AirfieldPlacementSpec airfield,
        FrontlineCatalog? frontlines,
        MissionDate date)
    {
        TrafficFaction opFaction = ParseOperatorFaction(airfield.ActiveOperator, date, out bool isExplicitNeutral);
        if (isExplicitNeutral)
        {
            return TrafficFaction.Neutral;
        }

        if (frontlines is not null)
        {
            TrafficFaction flFaction = frontlines.ResolveFaction(date, airfield.Longitude, airfield.Latitude);
            if (flFaction != TrafficFaction.Neutral)
            {
                return flFaction;
            }
        }

        return opFaction;
    }

    public static TrafficFaction ParseOperatorFaction(string? op, MissionDate date, out bool isExplicitNeutral)
    {
        isExplicitNeutral = false;
        if (string.IsNullOrWhiteSpace(op))
        {
            return TrafficFaction.Neutral;
        }

        string trimmed = op.Trim();
        if (string.Equals(trimmed, "Flygvapnet", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Swiss Air Force", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Ejército del Aire", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Portuguese AF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Irish Air Corps", StringComparison.OrdinalIgnoreCase))
        {
            isExplicitNeutral = true;
            return TrafficFaction.Neutral;
        }

        if (string.Equals(trimmed, "Ilmavoimat", StringComparison.OrdinalIgnoreCase))
        {
            var continuationStart = new MissionDate(1941, 6, 25);
            var moscowArmistice = new MissionDate(1944, 9, 19);
            if (date >= continuationStart && date <= moscowArmistice)
            {
                return TrafficFaction.Axis;
            }

            isExplicitNeutral = true;
            return TrafficFaction.Neutral;
        }

        if (string.Equals(trimmed, "VVS", StringComparison.OrdinalIgnoreCase))
        {
            return TrafficFaction.Soviet;
        }

        if (string.Equals(trimmed, "RAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "USAAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Allied", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "FAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "DAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "RCAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "RAAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "RNZAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "SAAF", StringComparison.OrdinalIgnoreCase))
        {
            return TrafficFaction.Allies;
        }

        if (string.Equals(trimmed, "Luftwaffe", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Regia Aeronautica", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "RHAF", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "Vichy France", StringComparison.OrdinalIgnoreCase))
        {
            return TrafficFaction.Axis;
        }

        return TrafficFaction.Neutral;
    }

    public void Reset()
    {
        _planCount = 0;
        _simTimeSec = 0.0;
        Array.Clear(_reservations, 0, _reservations.Length);
    }

    /// <summary>
    /// Seeds deterministic ambient point-to-point ferry/transport flights and local training
    /// circuits across all active airfields within <see cref="PlanningRadiusMeters"/> of the
    /// resolved player spawn, registering each actor in <paramref name="director"/> with
    /// <see cref="TrafficActorFlags.ExternalMacro"/>.
    /// </summary>
    public int SeedAroundSpawn(
        WorldTrafficDirector director,
        AirfieldPlacementSpec[] airfields,
        AirfieldSpatialIndex spatialIndex,
        FrontlineCatalog? frontlines,
        IGroundSurface ground,
        MissionDate date,
        TrafficDensityPreset density,
        ulong sessionSeed,
        double spawnEastM,
        double spawnNorthM,
        bool playerStartedOnGround,
        int playerAirfieldIndex,
        double planningRadiusM = PlanningRadiusMeters,
        bool useGeodeticQuery = false,
        double spawnLatDeg = 0.0,
        double spawnLonDeg = 0.0)
    {
        ArgumentNullException.ThrowIfNull(director);
        ArgumentNullException.ThrowIfNull(airfields);
        ArgumentNullException.ThrowIfNull(spatialIndex);
        ArgumentNullException.ThrowIfNull(ground);

        Reset();
        _airfields = airfields;

        AirTrafficDensityTarget target = GetDensityTargets(density);
        if (target.MaxMacroActors <= 0 || airfields.Length == 0)
        {
            return 0;
        }

        if (playerStartedOnGround && (uint)playerAirfieldIndex < (uint)airfields.Length)
        {
            TryReservePlayerSpawnRunway(playerAirfieldIndex, runwayIndex: 0, _simTimeSec, DefaultPlayerRunwayHoldSec);
        }

        var candidateIndices = new List<int>(160);
        int[] dedup = new int[airfields.Length];
        int epoch = 0;
        if (useGeodeticQuery)
        {
            spatialIndex.QueryGeodeticRadius(spawnLatDeg, spawnLonDeg, planningRadiusM, candidateIndices, dedup, ref epoch);
        }
        else
        {
            spatialIndex.QueryFlatRadius(spawnEastM, spawnNorthM, planningRadiusM, candidateIndices, dedup, ref epoch);
        }

        double maxRadiusSq = planningRadiusM * planningRadiusM;
        var nearby = new List<int>(candidateIndices.Count);
        var nearbyDistSq = new List<double>(candidateIndices.Count);
        var nearbyFactions = new List<TrafficFaction>(candidateIndices.Count);

        for (int i = 0; i < candidateIndices.Count; i++)
        {
            int afIdx = candidateIndices[i];
            if ((uint)afIdx >= (uint)airfields.Length)
            {
                continue;
            }

            ref readonly AirfieldPlacementSpec af = ref airfields[afIdx];
            double dx = af.CenterEast - spawnEastM;
            double dy = af.CenterNorth - spawnNorthM;
            double dSq = dx * dx + dy * dy;
            if (!useGeodeticQuery && dSq > maxRadiusSq)
            {
                continue;
            }

            nearby.Add(afIdx);
            nearbyDistSq.Add(dSq);
            nearbyFactions.Add(ResolveAirfieldFaction(in af, frontlines, date));
        }

        if (nearby.Count == 0)
        {
            return 0;
        }

        // Lazy per-airfield elevation cache so unselected airfields pay zero HeightAt/tile-paging cost (ADR-0044).
        double[] nearbyGroundZ = new double[nearby.Count];
        Array.Fill(nearbyGroundZ, double.NaN);
        double SampleGroundZ(int slot)
        {
            double z = nearbyGroundZ[slot];
            if (double.IsNaN(z))
            {
                ref readonly AirfieldPlacementSpec spec = ref airfields[nearby[slot]];
                z = ground.HeightAt(spec.CenterEast, spec.CenterNorth);
                if (!double.IsFinite(z))
                {
                    z = 0.0;
                }
                nearbyGroundZ[slot] = z;
            }
            return z;
        }

        // Deterministic sort by ascending distance from spawn (tie-break by airfield index).
        int[] order = new int[nearby.Count];
        for (int i = 0; i < order.Length; i++) order[i] = i;
        Array.Sort(order, (a, b) =>
        {
            int cmp = nearbyDistSq[a].CompareTo(nearbyDistSq[b]);
            return cmp != 0 ? cmp : nearby[a].CompareTo(nearby[b]);
        });

        ulong rng = Mix64(sessionSeed ^ ((ulong)(uint)date.Packed << 32) ^ 0xA1F7_300B_0072UL);
        int maxAllowed = System.Math.Min(
            System.Math.Min(target.MaxMacroActors, MaxPlans),
            director.MaxActors - director.ActorCount);
        if (maxAllowed <= 0)
        {
            return 0;
        }

        // 1. Local Training Circuits (~30% of active airfields, guaranteeing 1-2 near 0..45 km).
        int trainingBudget = System.Math.Max(2, (int)(maxAllowed * 0.34));
        int trainingAirfieldsTarget = System.Math.Clamp(
            (int)DeterministicMath.Floor(nearby.Count * 0.32 + 0.5),
            1,
            System.Math.Min(nearby.Count, trainingBudget));

        int spawnedTraining = 0;
        int near45KmTraining = 0;
        double near45Sq = 45_000.0 * 45_000.0;
        var chosenTrainingAf = new bool[nearby.Count];

        // First pass: guarantee 1-2 training airfields within 0..45 km (preferring non-player-spawn or secondary rwy).
        for (int pass = 0; pass < 2 && near45KmTraining < 2 && spawnedTraining < trainingBudget; pass++)
        {
            for (int k = 0; k < order.Length && near45KmTraining < 2 && spawnedTraining < trainingBudget; k++)
            {
                int slot = order[k];
                if (chosenTrainingAf[slot] || nearbyDistSq[slot] > near45Sq)
                {
                    continue;
                }

                int afIdx = nearby[slot];
                if (pass == 0 && playerStartedOnGround && afIdx == playerAirfieldIndex)
                {
                    continue;
                }

                chosenTrainingAf[slot] = true;
                near45KmTraining++;
                spawnedTraining += SpawnTrainingFlightsForAirfield(
                    director, afIdx, nearbyFactions[slot], SampleGroundZ(slot),
                    playerStartedOnGround && afIdx == playerAirfieldIndex,
                    trainingBudget - spawnedTraining, ref rng);
            }
        }

        // Second pass: spread remaining training circuits across Tier 1/2/3 airfields within 300 km.
        int trainingAfCount = near45KmTraining;
        for (int k = 0; k < order.Length && trainingAfCount < trainingAirfieldsTarget && spawnedTraining < trainingBudget; k++)
        {
            int slot = order[k];
            if (chosenTrainingAf[slot])
            {
                continue;
            }

            int afIdx = nearby[slot];
            ref readonly AirfieldPlacementSpec af = ref airfields[afIdx];
            ulong roll = NextRng(ref rng) % 100UL;
            ulong threshold = af.Tier == 1 ? 50UL : (af.Tier == 2 ? 36UL : 24UL);
            if (roll >= threshold && trainingAfCount >= 2)
            {
                continue;
            }

            chosenTrainingAf[slot] = true;
            trainingAfCount++;
            spawnedTraining += SpawnTrainingFlightsForAirfield(
                director, afIdx, nearbyFactions[slot], SampleGroundZ(slot),
                playerStartedOnGround && afIdx == playerAirfieldIndex,
                trainingBudget - spawnedTraining, ref rng);
        }

        // 2. Point-to-Point Ferry / Transport / Utility flights between compatible same-faction airfields.
        int ferryBudget = maxAllowed - _planCount;
        int spawnedFerry = 0;
        if (nearby.Count >= 2 && ferryBudget > 0)
        {
            for (int attempt = 0; attempt < ferryBudget * 4 && spawnedFerry < ferryBudget && _planCount < maxAllowed; attempt++)
            {
                // Bias first ~25% of ferry flights to involve a nearby airfield so the player sees lively regional sky traffic.
                int depSlot;
                if (attempt < ferryBudget / 4 && order.Length > 1)
                {
                    int nearSpan = System.Math.Min(order.Length, 14);
                    depSlot = order[(int)(NextRng(ref rng) % (ulong)nearSpan)];
                }
                else
                {
                    depSlot = order[(int)(NextRng(ref rng) % (ulong)order.Length)];
                }

                int depAfIdx = nearby[depSlot];
                TrafficFaction faction = nearbyFactions[depSlot];
                double depLen = airfields[depAfIdx].LengthMeters;

                int arrSlot = PickCompatibleDestination(
                    nearby, nearbyFactions, airfields, depSlot, faction, ref rng);
                if (arrSlot < 0)
                {
                    continue;
                }

                int arrAfIdx = nearby[arrSlot];
                double minRunway = DeterministicMath.Min(depLen, airfields[arrAfIdx].LengthMeters);
                if (!TryPickArchetype(faction, minRunway, wantTraining: false, ref rng, out AirTrafficArchetype arch))
                {
                    continue;
                }

                bool depIsPlayerGround = playerStartedOnGround && depAfIdx == playerAirfieldIndex;
                bool arrIsPlayerGround = playerStartedOnGround && arrAfIdx == playerAirfieldIndex;
                if (RegisterPointToPointFlight(
                    director,
                    depAfIdx,
                    arrAfIdx,
                    SampleGroundZ(depSlot),
                    SampleGroundZ(arrSlot),
                    in arch,
                    depIsPlayerGround,
                    arrIsPlayerGround,
                    spawnedFerry,
                    ref rng))
                {
                    spawnedFerry++;
                }
            }
        }

        return _planCount;
    }

    /// <summary>
    /// Advances all non-Tier-0 macro air-traffic plans deterministically and pushes updated poses
    /// into <paramref name="director"/> via <see cref="WorldTrafficDirector.TrySetActorPose"/>.
    /// Allocates <c>0 B/tick</c>.
    /// </summary>
    public void StepMacro(double dtSeconds, WorldTrafficDirector director)
    {
        if (dtSeconds <= 0.0 || !double.IsFinite(dtSeconds) || _airfields.Length == 0)
        {
            return;
        }

        _simTimeSec += dtSeconds;
        ExpireReservations(_simTimeSec);

        for (int i = 0; i < _planCount; i++)
        {
            ref AirTrafficPlanRecord plan = ref _plans[i];
            if (plan.DirectorIndex < 0 || plan.DirectorIndex >= director.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref director.GetActor(plan.DirectorIndex);
            if (rec.IsDead || plan.IsTier0Controlled)
            {
                continue;
            }

            AdvanceMacroPlan(ref plan, dtSeconds);
            int altM = (int)DeterministicMath.Floor(plan.AltitudeM + 0.5);
            int speedCmS = (int)DeterministicMath.Clamp(DeterministicMath.Floor(plan.SpeedMs * 100.0 + 0.5), 0.0, 40_000.0);
            director.TrySetActorPose(
                plan.DirectorIndex,
                plan.EastM,
                plan.NorthM,
                altM,
                plan.HeadingRad,
                speedCmS);
        }
    }

    /// <summary>Synchronizes a Tier-0 6-DOF aircraft back into its macro plan record upon demotion.</summary>
    public void WriteBackFromTier0(
        int planIndex,
        AirTrafficPhase phase,
        double eastM,
        double northM,
        double altitudeM,
        double headingRad,
        double speedMs)
    {
        if ((uint)planIndex >= (uint)_planCount)
        {
            return;
        }

        ref AirTrafficPlanRecord p = ref _plans[planIndex];
        p.Phase = phase;
        p.EastM = eastM;
        p.NorthM = northM;
        p.AltitudeM = altitudeM;
        p.HeadingRad = NormalizeAngle(headingRad);
        p.SpeedMs = DeterministicMath.Max(0.0, speedMs);
        p.IsTier0Controlled = false;

        if (p.MissionKind == AirTrafficMissionKind.PointToPoint
            && (uint)p.Departure.AirfieldIndex < (uint)_airfields.Length
            && (uint)p.Arrival.AirfieldIndex < (uint)_airfields.Length)
        {
            ref readonly AirfieldPlacementSpec dep = ref _airfields[p.Departure.AirfieldIndex];
            ref readonly AirfieldPlacementSpec arr = ref _airfields[p.Arrival.AirfieldIndex];
            double legE = arr.CenterEast - dep.CenterEast;
            double legN = arr.CenterNorth - dep.CenterNorth;
            double legLen = DeterministicMath.Sqrt(legE * legE + legN * legN);
            if (legLen > 1.0)
            {
                double proj = ((eastM - dep.CenterEast) * legE + (northM - dep.CenterNorth) * legN) / legLen;
                p.LegDistanceM = legLen;
                p.LegProgressM = DeterministicMath.Clamp(proj, 0.0, legLen);
            }
        }
    }

    public bool TryReservePlayerSpawnRunway(
        int airfieldIndex,
        int runwayIndex,
        double simTimeSec,
        double holdDurationSec = DefaultPlayerRunwayHoldSec) =>
        TryReserveRunway(airfieldIndex, runwayIndex, PlayerOwnerId, simTimeSec, holdDurationSec);

    public bool IsRunwayOccupied(int airfieldIndex, int runwayIndex, ulong requesterId, double simTimeSec)
    {
        for (int i = 0; i < _reservations.Length; i++)
        {
            ref readonly RunwayReservation r = ref _reservations[i];
            if (!r.Active || r.ExpiresAtSec <= simTimeSec)
            {
                continue;
            }

            if (r.AirfieldIndex == airfieldIndex
                && r.RunwayIndex == runwayIndex
                && r.OwnerId != requesterId)
            {
                return true;
            }
        }

        return false;
    }

    public bool TryReserveRunway(
        int airfieldIndex,
        int runwayIndex,
        ulong ownerId,
        double simTimeSec,
        double durationSec)
    {
        if (airfieldIndex < 0 || durationSec <= 0.0)
        {
            return false;
        }

        int freeSlot = -1;
        for (int i = 0; i < _reservations.Length; i++)
        {
            ref RunwayReservation r = ref _reservations[i];
            if (!r.Active || r.ExpiresAtSec <= simTimeSec)
            {
                r.Active = false;
                if (freeSlot < 0)
                {
                    freeSlot = i;
                }
                continue;
            }

            if (r.AirfieldIndex == airfieldIndex && r.RunwayIndex == runwayIndex)
            {
                if (r.OwnerId == ownerId)
                {
                    r.ExpiresAtSec = DeterministicMath.Max(r.ExpiresAtSec, simTimeSec + durationSec);
                    return true;
                }

                return false;
            }
        }

        if (freeSlot < 0)
        {
            return false;
        }

        _reservations[freeSlot] = new RunwayReservation
        {
            AirfieldIndex = airfieldIndex,
            RunwayIndex = runwayIndex,
            OwnerId = ownerId,
            ExpiresAtSec = simTimeSec + durationSec,
            Active = true,
        };
        return true;
    }

    public void ReleaseRunway(int airfieldIndex, int runwayIndex, ulong ownerId)
    {
        for (int i = 0; i < _reservations.Length; i++)
        {
            ref RunwayReservation r = ref _reservations[i];
            if (r.Active
                && r.AirfieldIndex == airfieldIndex
                && r.RunwayIndex == runwayIndex
                && r.OwnerId == ownerId)
            {
                r.Active = false;
            }
        }
    }

    /// <summary>
    /// Returns true if an aircraft at (<paramref name="eastM"/>, <paramref name="northM"/>,
    /// <paramref name="aglM"/>) occupies the runway clear corridor or short final approach cone.
    /// </summary>
    public static bool IsPointInRunwaySafetyZone(
        in AirfieldRunwayPlacement runway,
        double eastM,
        double northM,
        double aglM)
    {
        if (aglM > 250.0)
        {
            return false;
        }

        double de = eastM - runway.CenterEast;
        double dn = northM - runway.CenterNorth;
        double along = de * runway.FwdE + dn * runway.FwdN;
        double across = de * runway.RightE + dn * runway.RightN;
        double halfLen = runway.LengthMeters * 0.5;

        // Runway clear box (±550 m beyond ends, ±130 m laterally).
        if (along >= -(halfLen + 550.0) && along <= halfLen + 550.0
            && DeterministicMath.Abs(across) <= 130.0)
        {
            return true;
        }

        // Final approach cone out to 2.5 km before threshold.
        if (along >= -(halfLen + 2_500.0) && along < -(halfLen + 550.0)
            && DeterministicMath.Abs(across) <= 220.0)
        {
            return true;
        }

        return false;
    }

    /// <summary>Computes a standard rectangular traffic-pattern waypoint in local ENU metres.</summary>
    public static void ComputePatternWaypoint(
        in AirfieldRunwayPlacement runway,
        bool rightHandPattern,
        double groundElevationM,
        AirTrafficPhase phase,
        out double eastM,
        out double northM,
        out double altitudeMsl)
    {
        double side = rightHandPattern ? 1.0 : -1.0;
        double halfLen = runway.LengthMeters * 0.5;
        double along;
        double across;
        double agl;

        switch (phase)
        {
            case AirTrafficPhase.InitialClimb:
                along = halfLen + 900.0;
                across = 0.0;
                agl = 220.0;
                break;
            case AirTrafficPhase.PatternEntry:
                along = halfLen + 1_000.0;
                across = side * PatternAbeamOffsetMeters;
                agl = PatternAglMeters;
                break;
            case AirTrafficPhase.Downwind:
                along = -(halfLen + PatternBaseExtensionMeters);
                across = side * PatternAbeamOffsetMeters;
                agl = PatternAglMeters;
                break;
            case AirTrafficPhase.Base:
                along = -(halfLen + FinalCaptureDistanceMeters);
                across = 0.0;
                agl = 185.0;
                break;
            case AirTrafficPhase.FinalApproach:
                along = -halfLen + TouchdownZoneOffsetMeters;
                across = 0.0;
                agl = 0.0;
                break;
            default:
                along = -halfLen + 120.0;
                across = 0.0;
                agl = 0.0;
                break;
        }

        eastM = runway.CenterEast + runway.FwdE * along + runway.RightE * across;
        northM = runway.CenterNorth + runway.FwdN * along + runway.RightN * across;
        altitudeMsl = groundElevationM + agl;
    }

}
