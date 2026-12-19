using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Optional hook on <see cref="StoreSystem"/> for direct bomb/rocket structure impacts
/// and blast resolution (spec 0022 D2.2). When null on <see cref="StoreSystem"/>, store
/// simulation remains bit-identical to pre-0022 behaviour.
/// </summary>
public interface IStructureImpactHandler
{
    /// <summary>
    /// Swept segment test against world structure obstacles. Returns true with the earliest
    /// entry parameter <paramref name="t"/> in [0, 1] and the world-space
    /// <paramref name="contactPoint"/> where the store strikes a structure.
    /// </summary>
    bool TrySegmentHit(Vec3 from, Vec3 to, out double t, out Vec3 contactPoint);

    /// <summary>
    /// Resolves blast damage to buildings and landmarks around a bomb or rocket detonation.
    /// </summary>
    void OnDetonation(Vec3 position, double damageRadiusM, double explosiveMassKg);

    /// <summary>
    /// Enriched detonation callback carrying warhead, filler, and surface medium (spec 0057).
    /// Defaults to legacy 3-argument <see cref="OnDetonation(Vec3, double, double)"/>.
    /// </summary>
    void OnDetonation(in DetonationEvent evt) =>
        OnDetonation(evt.Position, evt.Radius, evt.ExplosiveKg);
}

/// <summary>
/// Summary counters from the most recent <see cref="StructureDamageResolver.ResolveDetonation"/>
/// call (value type, zero allocations).
/// </summary>
public readonly struct BlastResolutionSummary
{
    public int BoxesQueried { get; init; }
    public int BuildingsDamaged { get; init; }
    public int LandmarksDamaged { get; init; }
    public int StageTransitions { get; init; }
    public int SkippedDeferred { get; init; }
    public int AlreadyRazed { get; init; }
}

/// <summary>
/// Engine-free, deterministic bomb/rocket blast resolver for destructible buildings and
/// named landmarks (spec 0022 D2.2, research §3.4).
///
/// <para>Contract:</para>
/// <list type="bullet">
///   <item><description>Bombs and rockets only (owner decision 2026-12-07); <c>WeaponSystem</c> is never wired here.</description></item>
///   <item><description>Queries the obstacle index within <c>2 R</c>, computes shortest 3D OBB distance (closest part for multi-part buildings and multi-box landmarks), applies piecewise §3.4 falloff with <c>maxDamage = explosiveKg * StoreSystem.DamagePerKgExplosive</c>, and feeds <see cref="WorldDestructionState"/>.</description></item>
///   <item><description>Bridges and dams (<c>bridge_*</c>, <c>dam</c>, cell bridge lines) are skipped entirely (no damage, no scorch) until Phase 7.</description></item>
///   <item><description>Zero managed heap allocations per detonation after construction and obstacle/state <c>Prewarm</c>.</description></item>
/// </list>
/// </summary>
public sealed partial class StructureDamageResolver : IStructureImpactHandler
{
    public const int DefaultQueryCapacity = 1024;

    private readonly IDestructibleObstacleField _obstacles;
    private readonly WorldDestructionState _state;
    private readonly ObstacleRadiusHit[] _queryBuffer;

    public StructureDamageResolver(
        IDestructibleObstacleField obstacles,
        WorldDestructionState state,
        int queryCapacity = DefaultQueryCapacity)
    {
        ArgumentNullException.ThrowIfNull(obstacles);
        ArgumentNullException.ThrowIfNull(state);
        if (queryCapacity < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(queryCapacity), "Must be >= 1.");
        }

        _obstacles = obstacles;
        _state = state;
        _queryBuffer = new ObstacleRadiusHit[queryCapacity];
    }

    /// <summary>
    /// Current deterministic simulation tick passed into <see cref="WorldDestructionState"/>
    /// when invoked via <see cref="IStructureImpactHandler.OnDetonation"/>.
    /// </summary>
    public uint CurrentTick { get; set; }

    /// <summary>Weather inputs used by <see cref="SurfaceFlammabilityModel"/> for secondary fire gating (spec 0057).</summary>
    public double SurfaceWetness01 { get; set; }
    public double RainIntensity01 { get; set; }
    public double SnowCover01 { get; set; }

    /// <summary>
    /// Optional water surface query (e.g. from <c>IWaterSurfaceProvider</c> + active reservoir grids)
    /// used to amplify underwater/upstream blasts against dams via hydrostatic tamping (spec 0040).
    /// </summary>
    public Func<double, double, double?>? WaterLevelSampler { get; set; }

    public int MaxQueryBoxes => _queryBuffer.Length;

    public BlastResolutionSummary LastSummary { get; private set; }

    /// <summary>
    /// Deterministic piecewise blast falloff (research §3.4):
    /// <list type="bullet">
    ///   <item><description><c>d &lt;= R</c>: <c>maxDamage * (1.0 - 0.65 * (d / R))</c></description></item>
    ///   <item><description><c>R &lt; d &lt;= 2R</c>: <c>maxDamage * 0.35 * (1.0 - (d - R) / R)</c></description></item>
    ///   <item><description><c>d &gt; 2R</c>: <c>0.0</c></description></item>
    /// </list>
    /// where <c>maxDamage = explosiveMassKg * StoreSystem.DamagePerKgExplosive</c>.
    /// </summary>
    public static double ComputeBlastDamage(
        double distanceM,
        double damageRadiusM,
        double explosiveMassKg)
    {
        if (!double.IsFinite(distanceM)
            || !double.IsFinite(damageRadiusM)
            || !double.IsFinite(explosiveMassKg)
            || damageRadiusM <= 0.0
            || explosiveMassKg <= 0.0)
        {
            return 0.0;
        }

        double d = distanceM < 0.0 ? 0.0 : distanceM;
        double outerRadius = 2.0 * damageRadiusM;
        if (d > outerRadius)
        {
            return 0.0;
        }

        double maxDamage = explosiveMassKg * StoreSystem.DamagePerKgExplosive;
        if (d <= damageRadiusM)
        {
            return maxDamage * (1.0 - 0.65 * (d / damageRadiusM));
        }

        return maxDamage * 0.35 * (1.0 - (d - damageRadiusM) / damageRadiusM);
    }

    /// <summary>
    /// Deterministic 2-bit breach quadrant (0 = North, 1 = East, 2 = South, 3 = West)
    /// derived from the blast direction relative to the struck building centre.
    /// </summary>
    public static byte ComputeBreachVariant(
        double blastEast,
        double blastNorth,
        double boxEast,
        double boxNorth)
    {
        double dx = blastEast - boxEast;
        double dy = blastNorth - boxNorth;
        double ax = DeterministicMath.Abs(dx);
        double ay = DeterministicMath.Abs(dy);
        if (ay >= ax)
        {
            return dy >= 0.0 ? (byte)0 : (byte)2;
        }

        return dx >= 0.0 ? (byte)1 : (byte)3;
    }

    public bool TrySegmentHit(Vec3 from, Vec3 to, out double t, out Vec3 contactPoint)
    {
        if (!_obstacles.SegmentHitsBox(from, to, out t, out _))
        {
            contactPoint = default;
            return false;
        }

        contactPoint = new Vec3(
            from.X + (to.X - from.X) * t,
            from.Y + (to.Y - from.Y) * t,
            from.Z + (to.Z - from.Z) * t);
        return true;
    }

    public void OnDetonation(Vec3 position, double damageRadiusM, double explosiveMassKg)
    {
        _ = ResolveDetonation(position, damageRadiusM, explosiveMassKg, CurrentTick);
    }

    public void OnDetonation(in DetonationEvent evt)
    {
        SecondaryFireDecision fire = SurfaceFlammabilityModel.Evaluate(
            evt.Warhead, evt.Filler, evt.Medium, SurfaceWetness01, RainIntensity01, SnowCover01, evt.FuelMassKg);
        double prevMult = _state.ActiveFireChanceMultiplier;
        double prevDelay = _state.ActiveKindleDelaySeconds;
        _state.ActiveFireChanceMultiplier = fire.CanIgnite ? fire.IgnitionChanceMultiplier : 0.0;
        _state.ActiveKindleDelaySeconds = fire.CanIgnite ? fire.KindleDelaySeconds : 0.0;
        try
        {
            _ = ResolveDetonation(evt.Position, evt.Radius, evt.ExplosiveKg, CurrentTick);
        }
        finally
        {
            _state.ActiveFireChanceMultiplier = prevMult;
            _state.ActiveKindleDelaySeconds = prevDelay;
        }
    }

    /// <summary>
    /// Resolves one bomb or rocket detonation against all destructible buildings and landmarks
    /// within <c>2 * damageRadiusM</c> in canonical sorted order. Zero heap allocations after warm-up.
    /// </summary>
    public BlastResolutionSummary ResolveDetonation(
        Vec3 position,
        double damageRadiusM,
        double explosiveMassKg,
        uint tick)
    {
        if (!double.IsFinite(damageRadiusM)
            || !double.IsFinite(explosiveMassKg)
            || damageRadiusM <= 0.0
            || explosiveMassKg <= 0.0)
        {
            LastSummary = default;
            return default;
        }

        Vec3 breachPosition = position;
        if (_obstacles is IProjectedObstacleField projected
            && !projected.TryToObstacleSpace(position, out breachPosition, out _))
        {
            LastSummary = default;
            return default;
        }

        double outerRadius = 2.0 * damageRadiusM;
        int rawCount = _obstacles.QueryRadius(position, outerRadius, _queryBuffer);
        if (rawCount == 0)
        {
            LastSummary = default;
            return default;
        }

        // Filter out bridges/dams (deferred to Phase 7) and non-destructible boxes in-place.
        int validCount = 0;
        int skippedDeferred = 0;
        for (int i = 0; i < rawCount; i++)
        {
            ObstacleRadiusHit hit = _queryBuffer[i];
            if (hit.Box.IsDeferredBridgeOrDam)
            {
                skippedDeferred++;
                continue;
            }

            if (!hit.Box.IsDestructible)
            {
                continue;
            }

            if (validCount != i)
            {
                _queryBuffer[validCount] = hit;
            }

            validCount++;
        }

        if (validCount == 0)
        {
            var emptySummary = new BlastResolutionSummary
            {
                BoxesQueried = rawCount,
                SkippedDeferred = skippedDeferred,
            };
            LastSummary = emptySummary;
            return emptySummary;
        }

        // Sort deterministically by (IsLandmark, CellX, CellY, BuildingId, DistanceM, ...).
        // The closest part of every multi-part building or multi-box landmark lands first.
        HeapsortHits(_queryBuffer, validCount);

        int buildingsDamaged = 0;
        int landmarksDamaged = 0;
        int stageTransitions = 0;
        int alreadyRazed = 0;

        bool hasPrev = false;
        bool prevIsLandmark = false;
        int prevCellX = 0;
        int prevCellY = 0;
        ulong prevId = 0UL;
        int prevSectionKey = -1;

        for (int i = 0; i < validCount; i++)
        {
            ref readonly ObstacleRadiusHit hit = ref _queryBuffer[i];
            bool isLandmark = hit.Box.IsLandmark;
            int cellX = isLandmark ? 0 : hit.CellX;
            int cellY = isLandmark ? 0 : hit.CellY;
            ulong id = hit.Box.BuildingId;
            int sectionKey = hit.Box.IsSegmentedStructure
                ? (hit.Box.IsBridgePier ? (0x80 | hit.Box.SectionIndex) : hit.Box.SectionIndex)
                : -1;

            if (hasPrev
                && isLandmark == prevIsLandmark
                && cellX == prevCellX
                && cellY == prevCellY
                && id == prevId
                && sectionKey == prevSectionKey)
            {
                continue;
            }

            hasPrev = true;
            prevIsLandmark = isLandmark;
            prevCellX = cellX;
            prevCellY = cellY;
            prevId = id;
            prevSectionKey = sectionKey;

            double blastDamage = ComputeBlastDamage(hit.DistanceM, damageRadiusM, explosiveMassKg);
            if (blastDamage <= 0.0)
            {
                continue;
            }

            if (hit.Box.IsSegmentedStructure)
            {
                ResolveSegmentedHit(in hit.Box, breachPosition, blastDamage, tick,
                    ref buildingsDamaged, ref landmarksDamaged, ref stageTransitions);
                continue;
            }

            byte breach = ComputeBreachVariant(
                breachPosition.X, breachPosition.Y, hit.Box.CentreEast, hit.Box.CentreNorth);

            if (isLandmark)
            {
                BuildingArchetypeHardness hardness = _state.Config.GetHardness(hit.Box.Archetype);
                DamageApplyResult result = _state.ApplyLandmarkDamage(
                    id, hardness, blastDamage, breach, tick);
                landmarksDamaged++;
                if (result.StageChanged)
                {
                    stageTransitions++;
                }
            }
            else
            {
                DamageApplyResult result = _state.ApplyBuildingDamage(new BuildingDamageRequest
                {
                    CellX = cellX,
                    CellY = cellY,
                    CanonicalId = id,
                    LocalEastM = hit.LocalEastM,
                    LocalNorthM = hit.LocalNorthM,
                    ArchetypeIndex = hit.Box.Archetype,
                    BlastDamage = blastDamage,
                    BreachVariant = breach,
                    Tick = tick,
                });

                if (result.AlreadyRazed)
                {
                    alreadyRazed++;
                }
                else
                {
                    buildingsDamaged++;
                    if (result.StageChanged)
                    {
                        stageTransitions++;
                    }
                }
            }
        }

        var summary = new BlastResolutionSummary
        {
            BoxesQueried = rawCount,
            BuildingsDamaged = buildingsDamaged,
            LandmarksDamaged = landmarksDamaged,
            StageTransitions = stageTransitions,
            SkippedDeferred = skippedDeferred,
            AlreadyRazed = alreadyRazed,
        };
        LastSummary = summary;
        return summary;
    }

    // Allocation-free in-place heapsort for deterministic deduplication & application order.
    private static void HeapsortHits(ObstacleRadiusHit[] items, int count)
    {
        for (int start = (count >> 1) - 1; start >= 0; start--)
        {
            SiftDown(items, start, count);
        }

        for (int end = count - 1; end > 0; end--)
        {
            (items[0], items[end]) = (items[end], items[0]);
            SiftDown(items, 0, end);
        }
    }

    private static void SiftDown(ObstacleRadiusHit[] items, int root, int count)
    {
        while (true)
        {
            int left = (root << 1) + 1;
            if (left >= count)
            {
                break;
            }

            int largest = CompareHits(in items[left], in items[root]) > 0 ? left : root;
            int right = left + 1;
            if (right < count && CompareHits(in items[right], in items[largest]) > 0)
            {
                largest = right;
            }

            if (largest == root)
            {
                break;
            }

            (items[root], items[largest]) = (items[largest], items[root]);
            root = largest;
        }
    }

    private static int CompareHits(in ObstacleRadiusHit a, in ObstacleRadiusHit b)
    {
        bool aLm = a.Box.IsLandmark;
        bool bLm = b.Box.IsLandmark;
        if (aLm != bLm)
        {
            return aLm ? 1 : -1;
        }

        if (!aLm)
        {
            int cmpX = a.CellX.CompareTo(b.CellX);
            if (cmpX != 0) return cmpX;
            int cmpY = a.CellY.CompareTo(b.CellY);
            if (cmpY != 0) return cmpY;
        }

        int cmpId = a.Box.BuildingId.CompareTo(b.Box.BuildingId);
        if (cmpId != 0) return cmpId;

        int aSec = a.Box.IsSegmentedStructure ? (a.Box.IsBridgePier ? (0x80 | a.Box.SectionIndex) : a.Box.SectionIndex) : -1;
        int bSec = b.Box.IsSegmentedStructure ? (b.Box.IsBridgePier ? (0x80 | b.Box.SectionIndex) : b.Box.SectionIndex) : -1;
        int cmpSec = aSec.CompareTo(bSec);
        if (cmpSec != 0) return cmpSec;

        int cmpDist = a.DistanceM.CompareTo(b.DistanceM);
        if (cmpDist != 0) return cmpDist;

        int cmpE = a.Box.CentreEast.CompareTo(b.Box.CentreEast);
        if (cmpE != 0) return cmpE;

        int cmpN = a.Box.CentreNorth.CompareTo(b.Box.CentreNorth);
        if (cmpN != 0) return cmpN;

        return a.Box.BaseZ.CompareTo(b.Box.BaseZ);
    }
}
