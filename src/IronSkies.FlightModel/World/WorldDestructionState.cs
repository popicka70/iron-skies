using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Numerics;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Fixed 32-byte (16x16 = 256-bit) razed-sector bitmap for one 2 km structure cell
/// (spec 0022 D1.2). Each bit represents one 125 m x 125 m city sub-sector.
/// Stored inline as four <see cref="ulong"/> words with zero heap allocation.
/// </summary>
public struct RazedSectorMask : IEquatable<RazedSectorMask>
{
    public const int GridSize = 16;
    public const int SectorCount = GridSize * GridSize;
    public const int ByteSize = 32;

    private ulong _w0;
    private ulong _w1;
    private ulong _w2;
    private ulong _w3;

    public bool IsEmpty => (_w0 | _w1 | _w2 | _w3) == 0UL;

    public bool IsSet(int subSectorIndex)
    {
        if ((uint)subSectorIndex >= SectorCount)
        {
            return false;
        }

        ulong mask = 1UL << (subSectorIndex & 63);
        return (subSectorIndex >> 6) switch
        {
            0 => (_w0 & mask) != 0UL,
            1 => (_w1 & mask) != 0UL,
            2 => (_w2 & mask) != 0UL,
            _ => (_w3 & mask) != 0UL,
        };
    }

    public bool IsSet(int sx, int sy) =>
        (uint)sx < GridSize && (uint)sy < GridSize && IsSet((sy << 4) | sx);

    public bool Set(int subSectorIndex)
    {
        if ((uint)subSectorIndex >= SectorCount)
        {
            throw new ArgumentOutOfRangeException(nameof(subSectorIndex));
        }

        ulong mask = 1UL << (subSectorIndex & 63);
        switch (subSectorIndex >> 6)
        {
            case 0:
                if ((_w0 & mask) != 0UL) return false;
                _w0 |= mask;
                return true;
            case 1:
                if ((_w1 & mask) != 0UL) return false;
                _w1 |= mask;
                return true;
            case 2:
                if ((_w2 & mask) != 0UL) return false;
                _w2 |= mask;
                return true;
            default:
                if ((_w3 & mask) != 0UL) return false;
                _w3 |= mask;
                return true;
        }
    }

    public bool Set(int sx, int sy)
    {
        if ((uint)sx >= GridSize) throw new ArgumentOutOfRangeException(nameof(sx));
        if ((uint)sy >= GridSize) throw new ArgumentOutOfRangeException(nameof(sy));
        return Set((sy << 4) | sx);
    }

    public int PopCount() =>
        BitOperations.PopCount(_w0)
        + BitOperations.PopCount(_w1)
        + BitOperations.PopCount(_w2)
        + BitOperations.PopCount(_w3);

    public void WriteTo(Span<byte> destination)
    {
        if (destination.Length < ByteSize)
        {
            throw new ArgumentException($"Destination span must be at least {ByteSize} bytes.", nameof(destination));
        }

        BinaryPrimitives.WriteUInt64LittleEndian(destination, _w0);
        BinaryPrimitives.WriteUInt64LittleEndian(destination[8..], _w1);
        BinaryPrimitives.WriteUInt64LittleEndian(destination[16..], _w2);
        BinaryPrimitives.WriteUInt64LittleEndian(destination[24..], _w3);
    }

    public static RazedSectorMask ReadFrom(ReadOnlySpan<byte> source)
    {
        if (source.Length < ByteSize)
        {
            throw new ArgumentException($"Source span must be at least {ByteSize} bytes.", nameof(source));
        }

        return new RazedSectorMask
        {
            _w0 = BinaryPrimitives.ReadUInt64LittleEndian(source),
            _w1 = BinaryPrimitives.ReadUInt64LittleEndian(source[8..]),
            _w2 = BinaryPrimitives.ReadUInt64LittleEndian(source[16..]),
            _w3 = BinaryPrimitives.ReadUInt64LittleEndian(source[24..]),
        };
    }

    internal ulong Word0 => _w0;
    internal ulong Word1 => _w1;
    internal ulong Word2 => _w2;
    internal ulong Word3 => _w3;

    public bool Equals(RazedSectorMask other) =>
        _w0 == other._w0 && _w1 == other._w1 && _w2 == other._w2 && _w3 == other._w3;

    public override bool Equals(object? obj) => obj is RazedSectorMask other && Equals(other);

    public override int GetHashCode() => HashCode.Combine(_w0, _w1, _w2, _w3);

    public static bool operator ==(RazedSectorMask left, RazedSectorMask right) => left.Equals(right);

    public static bool operator !=(RazedSectorMask left, RazedSectorMask right) => !left.Equals(right);
}

/// <summary>
/// Input descriptor for applying blast damage to one canonical building inside a 2 km cell
/// (spec 0022 D1.2). Combat/OBB blast resolution produces these requests in Phase 2.
/// </summary>
public readonly struct BuildingDamageRequest
{
    public int CellX { get; init; }
    public int CellY { get; init; }
    public ulong CanonicalId { get; init; }
    public double LocalEastM { get; init; }
    public double LocalNorthM { get; init; }
    public byte ArchetypeIndex { get; init; }
    public double BlastDamage { get; init; }
    public byte BreachVariant { get; init; }
    public uint Tick { get; init; }
}

/// <summary>Outcome of a single building or landmark blast-damage application.</summary>
public readonly struct DamageApplyResult
{
    public BuildingDamageFlags PreviousFlags { get; init; }
    public BuildingDamageFlags CurrentFlags { get; init; }
    public ushort RemainingHp { get; init; }
    public uint Revision { get; init; }
    public bool StageChanged { get; init; }
    public bool WireStateChanged { get; init; }
    public bool SectorPromoted { get; init; }
    public int PromotedSubSector { get; init; }
    public bool AlreadyRazed { get; init; }
}

/// <summary>
/// One entry in a 2 km cell's 64-entry delta ring buffer (consumed by Phase 3 sync).
/// Represents either a single building's wire-state change or a 125 m razed-sector promotion.
/// </summary>
public readonly struct CellDeltaEntry : IEquatable<CellDeltaEntry>
{
    public uint Revision { get; }
    public ulong CanonicalId { get; }
    public BuildingDamageFlags Flags { get; }
    public short RazedSubSector { get; }

    public bool IsRazedSector => RazedSubSector >= 0;

    public CellDeltaEntry(uint revision, ulong canonicalId, BuildingDamageFlags flags, short razedSubSector = -1)
    {
        Revision = revision;
        CanonicalId = canonicalId;
        Flags = flags;
        RazedSubSector = razedSubSector;
    }

    public bool Equals(CellDeltaEntry other) =>
        Revision == other.Revision
        && CanonicalId == other.CanonicalId
        && Flags == other.Flags
        && RazedSubSector == other.RazedSubSector;

    public override bool Equals(object? obj) => obj is CellDeltaEntry other && Equals(other);

    public override int GetHashCode() => HashCode.Combine(Revision, CanonicalId, Flags, RazedSubSector);

    public static bool operator ==(CellDeltaEntry left, CellDeltaEntry right) => left.Equals(right);

    public static bool operator !=(CellDeltaEntry left, CellDeltaEntry right) => !left.Equals(right);
}

/// <summary>Compact wire snapshot record for one non-default building or landmark.</summary>
public readonly struct BuildingWireEntry : IEquatable<BuildingWireEntry>
{
    public ulong Id { get; }
    public BuildingDamageFlags Flags { get; }

    public BuildingWireEntry(ulong id, BuildingDamageFlags flags)
    {
        Id = id;
        Flags = flags;
    }

    public bool Equals(BuildingWireEntry other) => Id == other.Id && Flags == other.Flags;

    public override bool Equals(object? obj) => obj is BuildingWireEntry other && Equals(other);

    public override int GetHashCode() => HashCode.Combine(Id, Flags);

    public static bool operator ==(BuildingWireEntry left, BuildingWireEntry right) => left.Equals(right);

    public static bool operator !=(BuildingWireEntry left, BuildingWireEntry right) => !left.Equals(right);
}

/// <summary>
/// Allocation-free Phase 5 sample for one non-default building inside a 2 km cell,
/// indicating whether <see cref="SubSector"/> was resolved locally (<c>MaxHp &gt; 0</c>)
/// rather than arriving as a wire-only entry without coordinates.
/// </summary>
public readonly record struct CellBuildingDamageSample(
    ulong CanonicalId,
    BuildingDamageFlags Flags,
    byte SubSector,
    bool HasLocalSubSector);

/// <summary>Lightweight summary of one active 2 km cell in <see cref="WorldDestructionState"/>.</summary>
public readonly record struct ActiveCellSnapshotInfo(
    int CellX,
    int CellY,
    long CellKey,
    uint Revision,
    int TrackedCount,
    bool HasRazedSectors);

/// <summary>Full persistent record for one tracked building inside a 2 km cell (M4 session persistence).</summary>
public readonly record struct PersistentBuildingEntry(
    ulong CanonicalId,
    ushort Hp,
    ushort MaxHp,
    BuildingDamageFlags Flags,
    byte SubSector,
    uint LastChangedRev,
    uint FireStartTick);

/// <summary>Full persistent record for one tracked named landmark (M4 session persistence).</summary>
public readonly record struct PersistentLandmarkEntry(
    ulong Key,
    ushort Hp,
    ushort MaxHp,
    BuildingDamageFlags Flags,
    uint FireStartTick);

/// <summary>
/// Engine-free, deterministic, session-only authoritative store of destructible building and
/// landmark state across the European theatre (spec 0022 D1.2, research §3.2).
///
/// <para>Key invariants:</para>
/// <list type="bullet">
///   <item><description>Sparse per-2 km-cell storage keyed by canonical whole-building ID (default <c>Intact</c> = 0 B).</description></item>
///   <item><description>Monotonic per-cell revision incremented only when wire-visible state changes, with a 64-entry delta ring.</description></item>
///   <item><description>Per-cell cap of 1,024 individually tracked buildings (owner decision 2026-12-07); saturation evicts oldest sub-threshold/<c>Light</c>-only entries first, then promotes the most-destroyed 125 m sub-sector into the 32 B <see cref="RazedSectorMask"/> — never repairing a <c>Gutted</c> or <c>Rubble</c> ruin.</description></item>
///   <item><description>Server-wide soft cap of 65,536 individually tracked buildings following the same never-repair-a-ruin policy.</description></item>
///   <item><description>Separate uncapped landmark table (keyed by <c>landmarks.json</c> key), never evicted or razed-sector merged.</description></item>
///   <item><description>Deterministic integer-tick fire burn-down (<c>ActiveFire</c> → <c>Smouldering</c> → <c>BurnedOut</c>) and order-independent 64-bit <see cref="StateHash"/>.</description></item>
///   <item><description>Zero managed heap allocations on apply, fire step, query, and hash after warm-up (ADR-0007).</description></item>
/// </list>
/// </summary>
public sealed partial class WorldDestructionState : IBuildingDamageReader, ISegmentedDamageReader
{
    public const int DefaultMaxTrackedPerCell = 1024;
    public const int DefaultMaxTrackedGlobal = 65536;
    public const int DeltaRingCapacity = 64;
    public const int DefaultTicksPerSecond = 240;
    public const double CellSizeMeters = 2000.0;
    public const double SubSectorSizeMeters = CellSizeMeters / RazedSectorMask.GridSize; // 125.0 m

    private const ulong FnvOffsetBasis = 1469598103934665603UL;
    private const ulong FnvPrime = 1099511628211UL;

    private readonly DestructionConfig _config;
    private readonly int _maxTrackedPerCell;
    private readonly int _maxTrackedGlobal;
    private readonly int _ticksPerSecond;
    private readonly uint _activeFireTicks;
    private readonly uint _totalBurnTicks;

    // Sparse 2 km cells: dense array for deterministic iteration + dictionary for O(1) lookup.
    private readonly Dictionary<long, int> _cellMap;
    private CellState[] _cells;
    private int _cellCount;
    private readonly Stack<CellState> _cellPool = new();

    // Separate uncapped landmark store (never shares key space with procedural fill).
    private readonly Dictionary<ulong, int> _landmarkMap;
    private LandmarkEntry[] _landmarks;
    private int _landmarkCount;
    private int _landmarkActiveFireCount;

    private int _totalTrackedBuildings;
    private int _activeFireCount;
    private ulong _touchCounter;

    // Reusable scratch buffers for allocation-free StateHash().
    private long[] _sortCellKeys = Array.Empty<long>();
    private int[] _sortCellIndices = Array.Empty<int>();
    private ulong[] _sortItemIds = Array.Empty<ulong>();
    private int[] _sortItemIndices = Array.Empty<int>();

    public WorldDestructionState(
        DestructionConfig? config = null,
        int maxTrackedPerCell = DefaultMaxTrackedPerCell,
        int maxTrackedGlobal = DefaultMaxTrackedGlobal,
        int ticksPerSecond = DefaultTicksPerSecond,
        int initialCellCapacity = 32,
        int initialLandmarkCapacity = 32)
    {
        if (maxTrackedPerCell < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxTrackedPerCell), "Must be >= 1.");
        }

        if (maxTrackedGlobal < maxTrackedPerCell)
        {
            throw new ArgumentOutOfRangeException(
                nameof(maxTrackedGlobal),
                "Global soft cap must be >= per-cell cap.");
        }

        if (ticksPerSecond < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(ticksPerSecond), "Must be >= 1.");
        }

        _config = config ?? DestructionConfig.CreateDefault();
        _maxTrackedPerCell = maxTrackedPerCell;
        _maxTrackedGlobal = maxTrackedGlobal;
        _ticksPerSecond = ticksPerSecond;
        _activeFireTicks = (uint)((ulong)_config.ActiveFireSeconds * (ulong)ticksPerSecond);
        _totalBurnTicks = _activeFireTicks + (uint)((ulong)_config.SmoulderingSeconds * (ulong)ticksPerSecond);

        int cellCap = System.Math.Max(4, initialCellCapacity);
        int lmCap = System.Math.Max(4, initialLandmarkCapacity);
        _cellMap = new Dictionary<long, int>(cellCap);
        _cells = new CellState[cellCap];
        _landmarkMap = new Dictionary<ulong, int>(lmCap);
        _landmarks = new LandmarkEntry[lmCap];
    }

    public DestructionConfig Config => _config;
    public int MaxTrackedPerCell => _maxTrackedPerCell;
    public int MaxTrackedGlobal => _maxTrackedGlobal;
    public int TicksPerSecond => _ticksPerSecond;
    public int ActiveCellCount => _cellCount;
    public int TotalTrackedBuildings => _totalTrackedBuildings;
    public int TrackedLandmarkCount => _landmarkCount;
    public int ActiveFireCount => _activeFireCount;
    public uint LandmarkRevision { get; private set; }

    /// <summary>
    /// Optional notification invoked when a 2 km cell's wire-visible revision advances
    /// (server blast/fire or client wire apply). Null by default (0 overhead).
    /// </summary>
    public event Action<int, int, uint>? CellUpdated;

    /// <summary>
    /// Optional notification invoked when <see cref="LandmarkRevision"/> advances.
    /// Null by default (0 overhead).
    /// </summary>
    public event Action<uint>? LandmarksUpdated;

    public delegate void BuildingMutatedHandler(
        int cellX,
        int cellY,
        ulong canonicalId,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        byte subSector,
        uint revision,
        uint fireStartTick);

    public delegate void RazedSectorMutatedHandler(
        int cellX,
        int cellY,
        uint revision,
        in RazedSectorMask razedMask);

    public delegate void LandmarkMutatedHandler(
        ulong landmarkKey,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        uint landmarkRevision,
        uint fireStartTick);

    /// <summary>Optional allocation-free persistence hook for authoritative building changes.</summary>
    public event BuildingMutatedHandler? BuildingMutated;

    /// <summary>Optional allocation-free persistence hook for authoritative razed-sector promotions.</summary>
    public event RazedSectorMutatedHandler? RazedSectorMutated;

    /// <summary>Optional allocation-free persistence hook for authoritative landmark changes.</summary>
    public event LandmarkMutatedHandler? LandmarkMutated;

    /// <summary>
    /// Returns metadata for the <paramref name="index"/>-th active cell (<c>0 &lt;= index &lt; ActiveCellCount</c>),
    /// allocation-free for the Phase 3 interest scheduler.
    /// </summary>
    public ActiveCellSnapshotInfo GetActiveCellInfo(int index)
    {
        CellState cell = _cells[index];
        return new ActiveCellSnapshotInfo(
            cell.CellX,
            cell.CellY,
            cell.CellKey,
            cell.Revision,
            cell.Count,
            !cell.RazedMask.IsEmpty);
    }

    /// <summary>
    /// Pre-allocates cell pool entries and hash scratch arrays so subsequent apply/fire/hash
    /// calls run with zero managed heap allocations.
    /// </summary>
    public void Prewarm(int cellCount, int entriesPerCell = 64, int landmarkCount = 32)
    {
        int minEntries = System.Math.Min(16, _maxTrackedPerCell);
        int clampedEntries = System.Math.Clamp(entriesPerCell, minEntries, _maxTrackedPerCell);
        if (cellCount > _cells.Length)
        {
            Array.Resize(ref _cells, cellCount);
        }

        _cellMap.EnsureCapacity(cellCount);
        while (_cellPool.Count < cellCount)
        {
            _cellPool.Push(new CellState(clampedEntries, _maxTrackedPerCell));
        }

        if (landmarkCount > _landmarks.Length)
        {
            Array.Resize(ref _landmarks, landmarkCount);
        }

        _landmarkMap.EnsureCapacity(landmarkCount);
        EnsureSortCellCapacity(cellCount);
        EnsureSortItemCapacity(System.Math.Max(clampedEntries, landmarkCount));
    }

    /// <summary>
    /// Resets all session state in-place, returning cell containers to the internal pool
    /// (session-only state; no persistence in v1).
    /// </summary>
    public void Reset()
    {
        for (int i = 0; i < _cellCount; i++)
        {
            CellState cell = _cells[i];
            cell.Clear();
            _cellPool.Push(cell);
            _cells[i] = null!;
        }

        _cellMap.Clear();
        _cellCount = 0;

        _landmarkMap.Clear();
        _landmarkCount = 0;
        _landmarkActiveFireCount = 0;
        LandmarkRevision = 0;

        _totalTrackedBuildings = 0;
        _activeFireCount = 0;
        _touchCounter = 0;
        ResetSegmented();
    }
    /// Maps cell-local metres (<c>[0, 2000)</c>, clamped for cell-edge overhangs) to the
    /// 16x16 razed sub-sector index <c>(sy &lt;&lt; 4) | sx</c> in <c>[0, 255]</c>.
    /// </summary>
    public static int ComputeSubSector(double localEastM, double localNorthM)
    {
        int sx = (int)DeterministicMath.Floor(localEastM / SubSectorSizeMeters);
        int sy = (int)DeterministicMath.Floor(localNorthM / SubSectorSizeMeters);
        if (sx < 0) sx = 0;
        else if (sx >= RazedSectorMask.GridSize) sx = RazedSectorMask.GridSize - 1;
        if (sy < 0) sy = 0;
        else if (sy >= RazedSectorMask.GridSize) sy = RazedSectorMask.GridSize - 1;
        return (sy << 4) | sx;
    }

    /// <summary>
    /// Deterministic visual/collision state for any generic building inside a promoted
    /// 125 m razed sub-sector (research §3.2: 85% <see cref="DamageStage.Rubble"/>,
    /// 15% <see cref="DamageStage.Gutted"/> hashed by canonical ID).
    /// </summary>
    public static BuildingDamageFlags RazedBuildingFlags(ulong canonicalId)
    {
        ulong h = SplitMix64(canonicalId ^ 0x5241_5A45_445F_3132UL);
        DamageStage stage = (h % 100UL) < 15UL ? DamageStage.Gutted : DamageStage.Rubble;
        byte breach = (byte)((h >> 8) & 3UL);
        return new BuildingDamageFlags(stage, FireState.BurnedOut, breach);
    }

    // ------------------------------------------------------------------ apply: generic buildings

    /// <summary>
    /// Applies blast damage to one canonical building inside a 2 km cell.
    /// Zero heap allocations after warm-up.
    /// </summary>
    public DamageApplyResult ApplyBuildingDamage(in BuildingDamageRequest request)
    {
        if (!double.IsFinite(request.BlastDamage) || request.BlastDamage <= 0.0)
        {
            BuildingDamageFlags current = GetBuildingFlags(
                request.CellX, request.CellY, request.CanonicalId, request.LocalEastM, request.LocalNorthM);
            return new DamageApplyResult
            {
                PreviousFlags = current,
                CurrentFlags = current,
                RemainingHp = TryGetBuildingHp(request.CellX, request.CellY, request.CanonicalId, out ushort hp, out _)
                    ? hp
                    : _config.GetHardness(request.ArchetypeIndex).MaxHp,
                Revision = GetCellRevision(request.CellX, request.CellY),
                PromotedSubSector = -1,
            };
        }

        int damageInt = ToFixedDamage(request.BlastDamage);
        if (damageInt <= 0)
        {
            BuildingDamageFlags current = GetBuildingFlags(
                request.CellX, request.CellY, request.CanonicalId, request.LocalEastM, request.LocalNorthM);
            return new DamageApplyResult
            {
                PreviousFlags = current,
                CurrentFlags = current,
                RemainingHp = TryGetBuildingHp(request.CellX, request.CellY, request.CanonicalId, out ushort hp, out _)
                    ? hp
                    : _config.GetHardness(request.ArchetypeIndex).MaxHp,
                Revision = GetCellRevision(request.CellX, request.CellY),
                PromotedSubSector = -1,
            };
        }

        int subSector = ComputeSubSector(request.LocalEastM, request.LocalNorthM);
        long cellKey = StructureIdentity.PackCellKey(request.CellX, request.CellY);
        CellState cell = GetOrCreateCell(cellKey, request.CellX, request.CellY);

        if (cell.RazedMask.IsSet(subSector))
        {
            BuildingDamageFlags razedFlags = RazedBuildingFlags(request.CanonicalId);
            return new DamageApplyResult
            {
                PreviousFlags = razedFlags,
                CurrentFlags = razedFlags,
                RemainingHp = 0,
                Revision = cell.Revision,
                PromotedSubSector = -1,
                AlreadyRazed = true,
            };
        }

        BuildingArchetypeHardness hardness = _config.GetHardness(request.ArchetypeIndex);
        ulong seq = ++_touchCounter;
        cell.LastTouchedSeq = seq;

        int existingIdx = cell.FindEntryIndex(request.CanonicalId);
        if (existingIdx >= 0)
        {
            ref BuildingEntry entry = ref cell.EntryRef(existingIdx);
            BuildingDamageFlags prevFlags = entry.Flags;
            ushort newHp = entry.Hp > damageInt ? (ushort)(entry.Hp - damageInt) : (ushort)0;
            DamageStage newStage = _config.StageForHp(newHp, entry.MaxHp);
            if (newStage < prevFlags.Stage)
            {
                // Monotonic: never repair a building.
                newStage = prevFlags.Stage;
            }

            bool stageChanged = newStage != prevFlags.Stage;
            FireState newFire = prevFlags.Fire;
            uint fireStartTick = entry.FireStartTick;
            if (newFire == FireState.None && newStage >= DamageStage.Light && stageChanged)
            {
                if (ShouldIgnite(request.CanonicalId, request.Tick, newStage, hardness.FireChance))
                {
                    newFire = FireState.ActiveFire;
                    fireStartTick = request.Tick;
                    cell.ActiveFireCount++;
                    _activeFireCount++;
                }
            }

            byte breach = stageChanged ? (byte)(request.BreachVariant & 0x03) : prevFlags.BreachVariant;
            var newFlags = new BuildingDamageFlags(newStage, newFire, breach, prevFlags.Reserved);

            entry.Hp = newHp;
            entry.TouchedSeq = seq;
            entry.FireStartTick = fireStartTick;

            bool wireChanged = newFlags.Raw != prevFlags.Raw;
            if (wireChanged)
            {
                uint newRev = ++cell.Revision;
                entry.Flags = newFlags;
                entry.LastChangedRev = newRev;
                cell.PushDelta(new CellDeltaEntry(newRev, request.CanonicalId, newFlags));
                CellUpdated?.Invoke(request.CellX, request.CellY, newRev);
            }

            BuildingMutated?.Invoke(
                request.CellX,
                request.CellY,
                request.CanonicalId,
                newHp,
                entry.MaxHp,
                entry.Flags,
                entry.SubSector,
                cell.Revision,
                fireStartTick);

            return new DamageApplyResult
            {
                PreviousFlags = prevFlags,
                CurrentFlags = newFlags,
                RemainingHp = newHp,
                Revision = cell.Revision,
                StageChanged = stageChanged,
                WireStateChanged = wireChanged,
                PromotedSubSector = -1,
            };
        }

        // Brand-new building in this cell.
        ushort maxHp = hardness.MaxHp;
        ushort initialHp = maxHp > damageInt ? (ushort)(maxHp - damageInt) : (ushort)0;
        DamageStage initialStage = _config.StageForHp(initialHp, maxHp);

        bool sectorPromoted = false;
        int promotedSubSector = -1;

        // Enforce per-cell cap (default 1,024).
        if (cell.Count >= _maxTrackedPerCell)
        {
            if (TryEvictOldestWithStage(cell, DamageStage.Intact, recordDelta: false))
            {
                // Freed a sub-threshold scratch slot cleanly.
            }
            else if (TryEvictOldestWithStage(cell, DamageStage.Light, recordDelta: true))
            {
                // Freed a cosmetic Light-only slot (never repairs Gutted/Rubble).
            }
            else if (initialStage == DamageStage.Intact)
            {
                // Cell is already saturated with Gutted/Rubble ruins; do not promote a block
                // just to record a sub-threshold scratch that leaves the building Intact.
                return new DamageApplyResult
                {
                    PreviousFlags = BuildingDamageFlags.Intact,
                    CurrentFlags = BuildingDamageFlags.Intact,
                    RemainingHp = maxHp,
                    Revision = cell.Revision,
                    PromotedSubSector = -1,
                };
            }
            else
            {
                promotedSubSector = PromoteMostDestroyedSubSector(cell);
                sectorPromoted = promotedSubSector >= 0;
                if (promotedSubSector == subSector)
                {
                    BuildingDamageFlags razedFlags = RazedBuildingFlags(request.CanonicalId);
                    return new DamageApplyResult
                    {
                        PreviousFlags = BuildingDamageFlags.Intact,
                        CurrentFlags = razedFlags,
                        RemainingHp = 0,
                        Revision = cell.Revision,
                        StageChanged = true,
                        WireStateChanged = true,
                        SectorPromoted = true,
                        PromotedSubSector = promotedSubSector,
                    };
                }
            }
        }

        // Enforce server-wide soft cap (default 65,536).
        if (_totalTrackedBuildings >= _maxTrackedGlobal)
        {
            int globalPromoted = EnforceGlobalCap(cell, initialStage, out bool promotedInCurrentCell);
            if (promotedInCurrentCell && globalPromoted >= 0)
            {
                sectorPromoted = true;
                promotedSubSector = globalPromoted;
                if (globalPromoted == subSector)
                {
                    BuildingDamageFlags razedFlags = RazedBuildingFlags(request.CanonicalId);
                    return new DamageApplyResult
                    {
                        PreviousFlags = BuildingDamageFlags.Intact,
                        CurrentFlags = razedFlags,
                        RemainingHp = 0,
                        Revision = cell.Revision,
                        StageChanged = true,
                        WireStateChanged = true,
                        SectorPromoted = true,
                        PromotedSubSector = promotedSubSector,
                    };
                }
            }
            else if (_totalTrackedBuildings >= _maxTrackedGlobal && initialStage == DamageStage.Intact)
            {
                return new DamageApplyResult
                {
                    PreviousFlags = BuildingDamageFlags.Intact,
                    CurrentFlags = BuildingDamageFlags.Intact,
                    RemainingHp = maxHp,
                    Revision = cell.Revision,
                    PromotedSubSector = -1,
                };
            }
        }

        FireState initialFire = FireState.None;
        uint initialFireTick = 0;
        if (initialStage >= DamageStage.Light
            && ShouldIgnite(request.CanonicalId, request.Tick, initialStage, hardness.FireChance))
        {
            initialFire = FireState.ActiveFire;
            initialFireTick = request.Tick;
            cell.ActiveFireCount++;
            _activeFireCount++;
        }

        byte initialBreach = initialStage >= DamageStage.Light ? (byte)(request.BreachVariant & 0x03) : (byte)0;
        var createdFlags = new BuildingDamageFlags(initialStage, initialFire, initialBreach);
        uint createdRev = createdFlags.Raw != 0 ? ++cell.Revision : 0;

        cell.InsertNew(new BuildingEntry
        {
            CanonicalId = request.CanonicalId,
            Hp = initialHp,
            MaxHp = maxHp,
            Flags = createdFlags,
            SubSector = (byte)subSector,
            LastChangedRev = createdRev,
            FireStartTick = initialFireTick,
            TouchedSeq = seq,
        });
        _totalTrackedBuildings++;

        if (createdFlags.Raw != 0)
        {
            cell.PushDelta(new CellDeltaEntry(createdRev, request.CanonicalId, createdFlags));
            CellUpdated?.Invoke(request.CellX, request.CellY, createdRev);
        }

        BuildingMutated?.Invoke(
            request.CellX,
            request.CellY,
            request.CanonicalId,
            initialHp,
            maxHp,
            createdFlags,
            (byte)subSector,
            cell.Revision,
            initialFireTick);

        return new DamageApplyResult
        {
            PreviousFlags = BuildingDamageFlags.Intact,
            CurrentFlags = createdFlags,
            RemainingHp = initialHp,
            Revision = cell.Revision,
            StageChanged = initialStage != DamageStage.Intact,
            WireStateChanged = createdFlags.Raw != 0 || sectorPromoted,
            SectorPromoted = sectorPromoted,
            PromotedSubSector = promotedSubSector,
        };
    }

    // ------------------------------------------------------------------ apply: landmarks (uncapped)

    /// <summary>
    /// Applies blast damage to a named landmark (<c>landmarks.json</c> key space).
    /// Landmarks are exempt from per-cell and global caps and never merge into razed sectors.
    /// </summary>
    public DamageApplyResult ApplyLandmarkDamage(
        ulong landmarkKey,
        string landmarkKind,
        double blastDamage,
        byte breachVariant,
        uint tick) =>
        ApplyLandmarkDamage(landmarkKey, _config.GetHardness(landmarkKind), blastDamage, breachVariant, tick);

    /// <summary>Allocation-free overload taking pre-resolved <see cref="BuildingArchetypeHardness"/>.</summary>
    public DamageApplyResult ApplyLandmarkDamage(
        ulong landmarkKey,
        BuildingArchetypeHardness hardness,
        double blastDamage,
        byte breachVariant,
        uint tick)
    {
        if (!double.IsFinite(blastDamage) || blastDamage <= 0.0)
        {
            BuildingDamageFlags current = GetLandmarkFlags(landmarkKey);
            return new DamageApplyResult
            {
                PreviousFlags = current,
                CurrentFlags = current,
                RemainingHp = TryGetLandmarkHp(landmarkKey, out ushort hp, out _) ? hp : hardness.MaxHp,
                Revision = LandmarkRevision,
                PromotedSubSector = -1,
            };
        }

        int damageInt = ToFixedDamage(blastDamage);
        if (damageInt <= 0)
        {
            BuildingDamageFlags current = GetLandmarkFlags(landmarkKey);
            return new DamageApplyResult
            {
                PreviousFlags = current,
                CurrentFlags = current,
                RemainingHp = TryGetLandmarkHp(landmarkKey, out ushort hp, out _) ? hp : hardness.MaxHp,
                Revision = LandmarkRevision,
                PromotedSubSector = -1,
            };
        }

        if (_landmarkMap.TryGetValue(landmarkKey, out int idx))
        {
            ref LandmarkEntry entry = ref _landmarks[idx];
            BuildingDamageFlags prevFlags = entry.Flags;
            ushort newHp = entry.Hp > damageInt ? (ushort)(entry.Hp - damageInt) : (ushort)0;
            DamageStage newStage = _config.StageForHp(newHp, entry.MaxHp);
            if (newStage < prevFlags.Stage)
            {
                newStage = prevFlags.Stage;
            }

            bool stageChanged = newStage != prevFlags.Stage;
            FireState newFire = prevFlags.Fire;
            uint fireStartTick = entry.FireStartTick;
            if (newFire == FireState.None && newStage >= DamageStage.Light && stageChanged)
            {
                if (ShouldIgnite(landmarkKey, tick, newStage, hardness.FireChance))
                {
                    newFire = FireState.ActiveFire;
                    fireStartTick = tick;
                    _landmarkActiveFireCount++;
                    _activeFireCount++;
                }
            }

            byte breach = stageChanged ? (byte)(breachVariant & 0x03) : prevFlags.BreachVariant;
            var newFlags = new BuildingDamageFlags(newStage, newFire, breach, prevFlags.Reserved);
            entry.Hp = newHp;
            entry.FireStartTick = fireStartTick;

            bool wireChanged = newFlags.Raw != prevFlags.Raw;
            if (wireChanged)
            {
                entry.Flags = newFlags;
                LandmarkRevision++;
                LandmarksUpdated?.Invoke(LandmarkRevision);
            }

            LandmarkMutated?.Invoke(
                landmarkKey,
                newHp,
                entry.MaxHp,
                entry.Flags,
                LandmarkRevision,
                fireStartTick);

            return new DamageApplyResult
            {
                PreviousFlags = prevFlags,
                CurrentFlags = newFlags,
                RemainingHp = newHp,
                Revision = LandmarkRevision,
                StageChanged = stageChanged,
                WireStateChanged = wireChanged,
                PromotedSubSector = -1,
            };
        }

        ushort maxHp = hardness.MaxHp;
        ushort initialHp = maxHp > damageInt ? (ushort)(maxHp - damageInt) : (ushort)0;
        DamageStage initialStage = _config.StageForHp(initialHp, maxHp);

        FireState initialFire = FireState.None;
        uint initialFireTick = 0;
        if (initialStage >= DamageStage.Light
            && ShouldIgnite(landmarkKey, tick, initialStage, hardness.FireChance))
        {
            initialFire = FireState.ActiveFire;
            initialFireTick = tick;
            _landmarkActiveFireCount++;
            _activeFireCount++;
        }

        byte initialBreach = initialStage >= DamageStage.Light ? (byte)(breachVariant & 0x03) : (byte)0;
        var createdFlags = new BuildingDamageFlags(initialStage, initialFire, initialBreach);

        if (_landmarkCount == _landmarks.Length)
        {
            Array.Resize(ref _landmarks, _landmarks.Length * 2);
        }

        int newIndex = _landmarkCount++;
        _landmarks[newIndex] = new LandmarkEntry
        {
            Key = landmarkKey,
            Hp = initialHp,
            MaxHp = maxHp,
            Flags = createdFlags,
            FireStartTick = initialFireTick,
        };
        _landmarkMap.Add(landmarkKey, newIndex);

        bool changed = createdFlags.Raw != 0;
        if (changed)
        {
            LandmarkRevision++;
            LandmarksUpdated?.Invoke(LandmarkRevision);
        }

        LandmarkMutated?.Invoke(
            landmarkKey,
            initialHp,
            maxHp,
            createdFlags,
            LandmarkRevision,
            initialFireTick);

        return new DamageApplyResult
        {
            PreviousFlags = BuildingDamageFlags.Intact,
            CurrentFlags = createdFlags,
            RemainingHp = initialHp,
            Revision = LandmarkRevision,
            StageChanged = initialStage != DamageStage.Intact,
            WireStateChanged = changed,
            PromotedSubSector = -1,
        };
    }

    // ------------------------------------------------------------------ deterministic fire burn-down

    /// <summary>
    /// Advances deterministic fire burn-down (<c>ActiveFire</c> → <c>Smouldering</c> → <c>BurnedOut</c>)
    /// for all burning buildings and landmarks at integer simulation tick <paramref name="currentTick"/>.
    /// O(1) when no fires are active; zero allocations.
    /// </summary>
    public int StepFire(uint currentTick)
    {
        if (_activeFireCount == 0 && _segmentedFireCount == 0)
        {
            return 0;
        }
        int transitions = StepSegmentedFire(currentTick);

        for (int c = 0; c < _cellCount; c++)
        {
            CellState cell = _cells[c];
            if (cell.ActiveFireCount == 0)
            {
                continue;
            }

            int count = cell.Count;
            bool cellChanged = false;
            for (int i = 0; i < count; i++)
            {
                ref BuildingEntry entry = ref cell.EntryRef(i);
                FireState currentFire = entry.Flags.Fire;
                if (currentFire != FireState.ActiveFire && currentFire != FireState.Smouldering)
                {
                    continue;
                }

                if (currentTick < entry.FireStartTick)
                {
                    continue;
                }

                uint elapsed = currentTick - entry.FireStartTick;
                FireState nextFire = NextFireState(currentFire, elapsed);
                if (nextFire == currentFire)
                {
                    continue;
                }

                BuildingDamageFlags updated = entry.Flags.WithFire(nextFire);
                uint newRev = ++cell.Revision;
                entry.Flags = updated;
                entry.LastChangedRev = newRev;
                cell.PushDelta(new CellDeltaEntry(newRev, entry.CanonicalId, updated));
                cellChanged = true;

                if (nextFire == FireState.BurnedOut)
                {
                    cell.ActiveFireCount--;
                    _activeFireCount--;
                }

                BuildingMutated?.Invoke(
                    cell.CellX,
                    cell.CellY,
                    entry.CanonicalId,
                    entry.Hp,
                    entry.MaxHp,
                    updated,
                    entry.SubSector,
                    newRev,
                    entry.FireStartTick);

                transitions++;
            }

            if (cellChanged)
            {
                CellUpdated?.Invoke(cell.CellX, cell.CellY, cell.Revision);
            }
        }

        if (_landmarkActiveFireCount > 0)
        {
            bool landmarksChanged = false;
            for (int i = 0; i < _landmarkCount; i++)
            {
                ref LandmarkEntry entry = ref _landmarks[i];
                FireState currentFire = entry.Flags.Fire;
                if (currentFire != FireState.ActiveFire && currentFire != FireState.Smouldering)
                {
                    continue;
                }

                if (currentTick < entry.FireStartTick)
                {
                    continue;
                }

                uint elapsed = currentTick - entry.FireStartTick;
                FireState nextFire = NextFireState(currentFire, elapsed);
                if (nextFire == currentFire)
                {
                    continue;
                }

                entry.Flags = entry.Flags.WithFire(nextFire);
                LandmarkRevision++;
                landmarksChanged = true;

                if (nextFire == FireState.BurnedOut)
                {
                    _landmarkActiveFireCount--;
                    _activeFireCount--;
                }

                LandmarkMutated?.Invoke(
                    entry.Key,
                    entry.Hp,
                    entry.MaxHp,
                    entry.Flags,
                    LandmarkRevision,
                    entry.FireStartTick);

                transitions++;
            }

            if (landmarksChanged)
            {
                LandmarksUpdated?.Invoke(LandmarkRevision);
            }
        }

        return transitions;
    }

    private FireState NextFireState(FireState current, uint elapsedTicks)
    {
        if (elapsedTicks >= _totalBurnTicks)
        {
            return FireState.BurnedOut;
        }

        if (current == FireState.ActiveFire && elapsedTicks >= _activeFireTicks)
        {
            return FireState.Smouldering;
        }

        return current;
    }

    // ------------------------------------------------------------------ IBuildingDamageReader & queries

    public BuildingDamageFlags GetBuildingFlags(
        int cellX,
        int cellY,
        ulong canonicalId,
        double localEastM,
        double localNorthM)
    {
        long key = StructureIdentity.PackCellKey(cellX, cellY);
        if (!_cellMap.TryGetValue(key, out int cellIndex))
        {
            return BuildingDamageFlags.Intact;
        }

        CellState cell = _cells[cellIndex];
        int subSector = ComputeSubSector(localEastM, localNorthM);
        if (cell.RazedMask.IsSet(subSector))
        {
            return RazedBuildingFlags(canonicalId);
        }

        int entryIdx = cell.FindEntryIndex(canonicalId);
        return entryIdx >= 0 ? cell.EntryRef(entryIdx).Flags : BuildingDamageFlags.Intact;
    }

    public BuildingDamageFlags GetLandmarkFlags(ulong landmarkKey) =>
        _landmarkMap.TryGetValue(landmarkKey, out int idx)
            ? _landmarks[idx].Flags
            : BuildingDamageFlags.Intact;

    public double GetRubbleHeightM(byte archetypeIndex) =>
        _config.GetHardness(archetypeIndex).RubbleHeightM;

    public uint GetCellRevision(int cellX, int cellY) =>
        _cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx)
            ? _cells[idx].Revision
            : 0;

    public RazedSectorMask GetRazedMask(int cellX, int cellY) =>
        _cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx)
            ? _cells[idx].RazedMask
            : default;

    public int GetCellTrackedCount(int cellX, int cellY) =>
        _cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx)
            ? _cells[idx].Count
            : 0;

    public bool TryGetBuildingHp(int cellX, int cellY, ulong canonicalId, out ushort hp, out ushort maxHp)
    {
        if (_cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int cellIdx))
        {
            CellState cell = _cells[cellIdx];
            int entryIdx = cell.FindEntryIndex(canonicalId);
            if (entryIdx >= 0)
            {
                ref BuildingEntry e = ref cell.EntryRef(entryIdx);
                hp = e.Hp;
                maxHp = e.MaxHp;
                return true;
            }
        }

        hp = 0;
        maxHp = 0;
        return false;
    }

    public bool TryGetLandmarkHp(ulong landmarkKey, out ushort hp, out ushort maxHp)
    {
        if (_landmarkMap.TryGetValue(landmarkKey, out int idx))
        {
            ref LandmarkEntry e = ref _landmarks[idx];
            hp = e.Hp;
            maxHp = e.MaxHp;
            return true;
        }

        hp = 0;
        maxHp = 0;
        return false;
    }

    /// <summary>
    /// Reads all delta entries strictly newer than <paramref name="fromRev"/> from a cell's
    /// 64-entry delta ring into <paramref name="destination"/> (allocation-free).
    /// Returns false when the delta ring has wrapped past <paramref name="fromRev"/> (caller
    /// should fall back to a full cell snapshot in Phase 3) or when <paramref name="destination"/>
    /// is too small.
    /// </summary>
    public bool TryGetCellDeltasSince(
        int cellX,
        int cellY,
        uint fromRev,
        Span<CellDeltaEntry> destination,
        out int written)
    {
        if (!_cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx))
        {
            written = 0;
            return fromRev == 0;
        }

        return _cells[idx].TryGetDeltasSince(fromRev, destination, out written);
    }

    /// <summary>
    /// Copies non-default wire entries (<c>Flags.Raw != 0</c>) for a cell into
    /// <paramref name="destination"/>, returning the number written (allocation-free).
    /// </summary>
    public int CopyCellWireEntries(int cellX, int cellY, Span<BuildingWireEntry> destination)
    {
        if (!_cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx))
        {
            return 0;
        }

        CellState cell = _cells[idx];
        int written = 0;
        int count = cell.Count;
        for (int i = 0; i < count && written < destination.Length; i++)
        {
            ref BuildingEntry e = ref cell.EntryRef(i);
            if (e.Flags.Raw != 0)
            {
                destination[written++] = new BuildingWireEntry(e.CanonicalId, e.Flags);
            }
        }

        return written;
    }

    /// <summary>Copies non-default landmark wire entries into <paramref name="destination"/> (allocation-free).</summary>
    public int CopyLandmarkWireEntries(Span<BuildingWireEntry> destination)
    {
        int written = 0;
        for (int i = 0; i < _landmarkCount && written < destination.Length; i++)
        {
            ref LandmarkEntry e = ref _landmarks[i];
            if (e.Flags.Raw != 0)
            {
                destination[written++] = new BuildingWireEntry(e.Key, e.Flags);
            }
        }

        return written;
    }

    /// <summary>
    /// Copies non-default cell entries with their local sub-sector metadata into
    /// <paramref name="destination"/> (allocation-free, consumed by Phase 5 L2 masks and FX).
    /// </summary>
    public int CopyCellBuildingDamageSamples(int cellX, int cellY, Span<CellBuildingDamageSample> destination)
    {
        if (!_cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx))
        {
            return 0;
        }

        CellState cell = _cells[idx];
        int written = 0;
        int count = cell.Count;
        for (int i = 0; i < count && written < destination.Length; i++)
        {
            ref BuildingEntry e = ref cell.EntryRef(i);
            if (e.Flags.Raw != 0)
            {
                destination[written++] = new CellBuildingDamageSample(
                    e.CanonicalId,
                    e.Flags,
                    e.SubSector,
                    e.MaxHp > 0);
            }
        }

        return written;
    }

    /// <summary>
    /// True when any of the 4×4 constituent 2 km cells inside 8 km block
    /// <c>(blockX, blockY)</c> has non-default damage or razed sectors (allocation-free).
    /// </summary>
    public bool HasAnyCellDamageInBlock(int blockX, int blockY)
    {
        int baseCellX = blockX * 4;
        int baseCellY = blockY * 4;
        for (int ly = 0; ly < 4; ly++)
        {
            for (int lx = 0; lx < 4; lx++)
            {
                long key = StructureIdentity.PackCellKey(baseCellX + lx, baseCellY + ly);
                if (!_cellMap.TryGetValue(key, out int idx))
                {
                    continue;
                }

                CellState cell = _cells[idx];
                if (cell.Revision > 0 || !cell.RazedMask.IsEmpty)
                {
                    return true;
                }
            }
        }

        return false;
    }

    // ------------------------------------------------------------------ M4 session persistence export/restore

    /// <summary>
    /// Copies all tracked building entries (including HP, sub-sector, revision, and fire start tick)
    /// for one cell into <paramref name="destination"/> (allocation-free).
    /// </summary>
    public int CopyCellPersistentEntries(int cellX, int cellY, Span<PersistentBuildingEntry> destination)
    {
        if (!_cellMap.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out int idx))
        {
            return 0;
        }

        CellState cell = _cells[idx];
        int count = cell.Count;
        int written = count < destination.Length ? count : destination.Length;
        for (int i = 0; i < written; i++)
        {
            ref BuildingEntry e = ref cell.EntryRef(i);
            destination[i] = new PersistentBuildingEntry(
                e.CanonicalId,
                e.Hp,
                e.MaxHp,
                e.Flags,
                e.SubSector,
                e.LastChangedRev,
                e.FireStartTick);
        }

        return written;
    }

    /// <summary>Copies all tracked landmarks into <paramref name="destination"/> (allocation-free).</summary>
    public int CopyLandmarkPersistentEntries(Span<PersistentLandmarkEntry> destination)
    {
        int written = _landmarkCount < destination.Length ? _landmarkCount : destination.Length;
        for (int i = 0; i < written; i++)
        {
            ref LandmarkEntry e = ref _landmarks[i];
            destination[i] = new PersistentLandmarkEntry(
                e.Key,
                e.Hp,
                e.MaxHp,
                e.Flags,
                e.FireStartTick);
        }

        return written;
    }

    /// <summary>
    /// Restores full cell state from a persisted snapshot without emitting mutation hooks.
    /// </summary>
    public void RestoreCellPersistentState(
        int cellX,
        int cellY,
        uint revision,
        in RazedSectorMask razedMask,
        ReadOnlySpan<PersistentBuildingEntry> entries)
    {
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        CellState cell = GetOrCreateCell(cellKey, cellX, cellY);
        _totalTrackedBuildings -= cell.Count;
        _activeFireCount -= cell.ActiveFireCount;
        cell.Clear();
        cell.Initialize(cellKey, cellX, cellY);
        cell.Revision = revision;
        cell.RazedMask = razedMask;
        ulong seq = ++_touchCounter;
        cell.LastTouchedSeq = seq;

        int limit = entries.Length < _maxTrackedPerCell ? entries.Length : _maxTrackedPerCell;
        for (int i = 0; i < limit; i++)
        {
            PersistentBuildingEntry item = entries[i];
            if (item.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
            {
                cell.ActiveFireCount++;
                _activeFireCount++;
            }

            cell.InsertNew(new BuildingEntry
            {
                CanonicalId = item.CanonicalId,
                Hp = item.Hp,
                MaxHp = item.MaxHp,
                Flags = item.Flags,
                SubSector = item.SubSector,
                LastChangedRev = item.LastChangedRev,
                FireStartTick = item.FireStartTick,
                TouchedSeq = seq,
            });
            _totalTrackedBuildings++;
        }
    }

    /// <summary>
    /// Restores full landmark table from a persisted snapshot without emitting mutation hooks.
    /// </summary>
    public void RestoreLandmarkPersistentState(
        uint landmarkRev,
        ReadOnlySpan<PersistentLandmarkEntry> entries)
    {
        _activeFireCount -= _landmarkActiveFireCount;
        _landmarkActiveFireCount = 0;
        _landmarkMap.Clear();
        _landmarkCount = 0;
        LandmarkRevision = landmarkRev;

        for (int i = 0; i < entries.Length; i++)
        {
            PersistentLandmarkEntry item = entries[i];
            if (_landmarkCount == _landmarks.Length)
            {
                Array.Resize(ref _landmarks, _landmarks.Length * 2);
            }

            if (item.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
            {
                _landmarkActiveFireCount++;
                _activeFireCount++;
            }

            int idx = _landmarkCount++;
            _landmarks[idx] = new LandmarkEntry
            {
                Key = item.Key,
                Hp = item.Hp,
                MaxHp = item.MaxHp,
                Flags = item.Flags,
                FireStartTick = item.FireStartTick,
            };
            _landmarkMap.Add(item.Key, idx);
        }
    }

    /// <summary>
    /// Replays one persisted building delta record during journal recovery without emitting mutation hooks.
    /// </summary>
    public void ApplyPersistentBuildingDelta(
        int cellX,
        int cellY,
        ulong canonicalId,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        byte subSector,
        uint revision,
        uint fireStartTick)
    {
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        CellState cell = GetOrCreateCell(cellKey, cellX, cellY);
        if (revision > cell.Revision)
        {
            cell.Revision = revision;
        }

        ulong seq = ++_touchCounter;
        cell.LastTouchedSeq = seq;
        int existingIdx = cell.FindEntryIndex(canonicalId);
        if (existingIdx >= 0)
        {
            ref BuildingEntry e = ref cell.EntryRef(existingIdx);
            UpdateFireCounts(cell, e.Flags.Fire, flags.Fire);
            e.Hp = hp;
            e.MaxHp = maxHp;
            e.Flags = flags;
            e.SubSector = subSector;
            e.LastChangedRev = revision;
            e.FireStartTick = fireStartTick;
            e.TouchedSeq = seq;
            return;
        }

        if (cell.Count < _maxTrackedPerCell)
        {
            if (flags.Fire is FireState.ActiveFire or FireState.Smouldering)
            {
                cell.ActiveFireCount++;
                _activeFireCount++;
            }

            cell.InsertNew(new BuildingEntry
            {
                CanonicalId = canonicalId,
                Hp = hp,
                MaxHp = maxHp,
                Flags = flags,
                SubSector = subSector,
                LastChangedRev = revision,
                FireStartTick = fireStartTick,
                TouchedSeq = seq,
            });
            _totalTrackedBuildings++;
        }
    }

    /// <summary>
    /// Replays one persisted razed-sector delta record during journal recovery without emitting mutation hooks.
    /// </summary>
    public void ApplyPersistentRazedSector(
        int cellX,
        int cellY,
        uint revision,
        in RazedSectorMask razedMask)
    {
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        CellState cell = GetOrCreateCell(cellKey, cellX, cellY);
        if (revision > cell.Revision)
        {
            cell.Revision = revision;
        }

        for (int s = 0; s < RazedSectorMask.SectorCount; s++)
        {
            if (razedMask.IsSet(s) && cell.RazedMask.Set(s))
            {
                int removed = cell.RemoveSubSector((byte)s, out int removedFires);
                _totalTrackedBuildings -= removed;
                cell.ActiveFireCount -= removedFires;
                _activeFireCount -= removedFires;
            }
        }
    }

    /// <summary>
    /// Replays one persisted landmark delta record during journal recovery without emitting mutation hooks.
    /// </summary>
    public void ApplyPersistentLandmarkDelta(
        ulong landmarkKey,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        uint landmarkRevision,
        uint fireStartTick)
    {
        if (landmarkRevision > LandmarkRevision)
        {
            LandmarkRevision = landmarkRevision;
        }

        if (_landmarkMap.TryGetValue(landmarkKey, out int idx))
        {
            ref LandmarkEntry existing = ref _landmarks[idx];
            UpdateLandmarkFireCounts(existing.Flags.Fire, flags.Fire);
            existing.Hp = hp;
            existing.MaxHp = maxHp;
            existing.Flags = flags;
            existing.FireStartTick = fireStartTick;
            return;
        }

        if (_landmarkCount == _landmarks.Length)
        {
            Array.Resize(ref _landmarks, _landmarks.Length * 2);
        }

        if (flags.Fire is FireState.ActiveFire or FireState.Smouldering)
        {
            _landmarkActiveFireCount++;
            _activeFireCount++;
        }

        int newIdx = _landmarkCount++;
        _landmarks[newIdx] = new LandmarkEntry
        {
            Key = landmarkKey,
            Hp = hp,
            MaxHp = maxHp,
            Flags = flags,
            FireStartTick = fireStartTick,
        };
        _landmarkMap.Add(landmarkKey, newIdx);
    }

    // ------------------------------------------------------------------ Phase 3 wire-sync apply & block summaries

    /// <summary>
    /// Applies an authoritative <c>TypeStructCellDelta</c> received on the client.
    /// Ignores stale revisions (<c>toRev &lt;= localRev</c>) and gaps (<c>fromRev &gt; localRev</c>).
    /// </summary>
    public bool ApplyWireCellDelta(
        int cellX,
        int cellY,
        uint fromRev,
        uint toRev,
        bool hasRazedMask,
        in RazedSectorMask razedMask,
        ReadOnlySpan<BuildingWireEntry> entries)
    {
        if (toRev == 0 || fromRev > toRev)
        {
            return false;
        }

        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        uint currentRev = GetCellRevision(cellX, cellY);
        if (toRev <= currentRev || fromRev > currentRev)
        {
            return false;
        }

        CellState cell = GetOrCreateCell(cellKey, cellX, cellY);
        if (hasRazedMask)
        {
            cell.RazedMask = razedMask;
        }

        ulong seq = ++_touchCounter;
        cell.LastTouchedSeq = seq;

        for (int i = 0; i < entries.Length; i++)
        {
            BuildingWireEntry item = entries[i];
            int existingIdx = cell.FindEntryIndex(item.Id);
            if (item.Flags.Raw == 0)
            {
                if (existingIdx >= 0)
                {
                    RemoveBuildingFromCell(cell, existingIdx, recordDelta: false);
                }

                continue;
            }

            if (existingIdx >= 0)
            {
                ref BuildingEntry e = ref cell.EntryRef(existingIdx);
                UpdateFireCounts(cell, e.Flags.Fire, item.Flags.Fire);
                e.Flags = item.Flags;
                e.LastChangedRev = toRev;
                e.TouchedSeq = seq;
            }
            else if (cell.Count < _maxTrackedPerCell)
            {
                if (item.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
                {
                    cell.ActiveFireCount++;
                    _activeFireCount++;
                }

                cell.InsertNew(new BuildingEntry
                {
                    CanonicalId = item.Id,
                    Hp = 0,
                    MaxHp = 0,
                    Flags = item.Flags,
                    SubSector = 0,
                    LastChangedRev = toRev,
                    FireStartTick = 0,
                    TouchedSeq = seq,
                });
                _totalTrackedBuildings++;
            }
        }

        cell.Revision = toRev;
        CellUpdated?.Invoke(cellX, cellY, toRev);
        return true;
    }

    /// <summary>
    /// Applies an authoritative full cell snapshot (<c>TypeStructCellFull</c>) received on the client,
    /// replacing all tracked entries and the razed-sector bitmap for the cell.
    /// Ignores stale revisions (<c>toRev &lt;= localRev</c>).
    /// </summary>
    public bool ApplyWireCellFull(
        int cellX,
        int cellY,
        uint toRev,
        in RazedSectorMask razedMask,
        ReadOnlySpan<BuildingWireEntry> entries)
    {
        if (toRev == 0)
        {
            return false;
        }

        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        uint currentRev = GetCellRevision(cellX, cellY);
        if (toRev <= currentRev)
        {
            return false;
        }

        CellState cell = GetOrCreateCell(cellKey, cellX, cellY);
        _totalTrackedBuildings -= cell.Count;
        _activeFireCount -= cell.ActiveFireCount;
        cell.Clear();
        cell.Initialize(cellKey, cellX, cellY);
        cell.RazedMask = razedMask;
        cell.Revision = toRev;

        ulong seq = ++_touchCounter;
        cell.LastTouchedSeq = seq;

        for (int i = 0; i < entries.Length; i++)
        {
            BuildingWireEntry item = entries[i];
            if (item.Flags.Raw == 0)
            {
                continue;
            }

            int existingIdx = cell.FindEntryIndex(item.Id);
            if (existingIdx >= 0)
            {
                ref BuildingEntry e = ref cell.EntryRef(existingIdx);
                UpdateFireCounts(cell, e.Flags.Fire, item.Flags.Fire);
                e.Flags = item.Flags;
                e.LastChangedRev = toRev;
                e.TouchedSeq = seq;
            }
            else if (cell.Count < _maxTrackedPerCell)
            {
                if (item.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
                {
                    cell.ActiveFireCount++;
                    _activeFireCount++;
                }

                cell.InsertNew(new BuildingEntry
                {
                    CanonicalId = item.Id,
                    Hp = 0,
                    MaxHp = 0,
                    Flags = item.Flags,
                    SubSector = 0,
                    LastChangedRev = toRev,
                    FireStartTick = 0,
                    TouchedSeq = seq,
                });
                _totalTrackedBuildings++;
            }
        }

        CellUpdated?.Invoke(cellX, cellY, toRev);
        return true;
    }

    /// <summary>
    /// Applies an authoritative landmark update (<c>TypeStructLandmarks</c>) received on the client.
    /// Ignores stale revisions (<c>landmarkRev &lt;= LandmarkRevision</c>).
    /// </summary>
    public bool ApplyWireLandmarks(
        uint landmarkRev,
        bool isFullSnapshot,
        ReadOnlySpan<BuildingWireEntry> entries)
    {
        if (landmarkRev == 0 || landmarkRev <= LandmarkRevision)
        {
            return false;
        }

        if (isFullSnapshot)
        {
            _activeFireCount -= _landmarkActiveFireCount;
            _landmarkActiveFireCount = 0;
            _landmarkMap.Clear();
            _landmarkCount = 0;
        }

        for (int i = 0; i < entries.Length; i++)
        {
            BuildingWireEntry item = entries[i];
            if (_landmarkMap.TryGetValue(item.Id, out int idx))
            {
                ref LandmarkEntry existing = ref _landmarks[idx];
                UpdateLandmarkFireCounts(existing.Flags.Fire, item.Flags.Fire);
                existing.Flags = item.Flags;
            }
            else if (item.Flags.Raw != 0)
            {
                if (_landmarkCount == _landmarks.Length)
                {
                    Array.Resize(ref _landmarks, _landmarks.Length * 2);
                }

                if (item.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
                {
                    _landmarkActiveFireCount++;
                    _activeFireCount++;
                }

                int newIndex = _landmarkCount++;
                _landmarks[newIndex] = new LandmarkEntry
                {
                    Key = item.Id,
                    Hp = 0,
                    MaxHp = 0,
                    Flags = item.Flags,
                    FireStartTick = 0,
                };
                _landmarkMap.Add(item.Id, newIndex);
            }
        }

        LandmarkRevision = landmarkRev;
        LandmarksUpdated?.Invoke(landmarkRev);
        return true;
    }

    /// <summary>
    /// Removes a 2 km cell from local tracking and returns its storage to the pool
    /// (used by clients evicting cells outside the 10 km hysteresis radius so re-entry
    /// cleanly accepts a fresh full-cell sync).
    /// </summary>
    public bool EvictCell(int cellX, int cellY)
    {
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        if (!_cellMap.TryGetValue(cellKey, out int idx))
        {
            return false;
        }

        CellState removed = _cells[idx];
        _totalTrackedBuildings -= removed.Count;
        _activeFireCount -= removed.ActiveFireCount;
        removed.Clear();
        _cellPool.Push(removed);

        int lastIdx = _cellCount - 1;
        if (idx != lastIdx)
        {
            CellState moved = _cells[lastIdx];
            _cells[idx] = moved;
            _cellMap[moved.CellKey] = idx;
        }

        _cells[lastIdx] = null!;
        _cellCount = lastIdx;
        _cellMap.Remove(cellKey);
        return true;
    }

    /// <summary>
    /// Computes the 8 km L2 block damage summary (grid of <paramref name="gridSize"/>×<paramref name="gridSize"/>
    /// bytes in <c>0..255</c> + destroyed church towers) across the 4×4 constituent 2 km cells
    /// <c>[blockX*4 .. blockX*4+3] × [blockY*4 .. blockY*4+3]</c>.
    /// Returns false when all 16 constituent cells are intact (<c>blockRev == 0</c>).
    /// </summary>
    public bool TryComputeBlockSummary(
        int blockX,
        int blockY,
        int gridSize,
        Span<byte> damageGrid,
        Span<BuildingWireEntry> destroyedTowers,
        out int towerCount,
        out uint blockRev)
    {
        if (gridSize != 8 && gridSize != 16)
        {
            throw new ArgumentOutOfRangeException(nameof(gridSize), "GridSize must be 8 or 16.");
        }

        int texels = gridSize * gridSize;
        if (damageGrid.Length < texels)
        {
            throw new ArgumentException($"damageGrid must be at least {texels} bytes.", nameof(damageGrid));
        }

        damageGrid[..texels].Clear();
        towerCount = 0;
        blockRev = 0;

        // 4 cells * 16 sub-sectors = 64 sub-sectors across one 8 km block.
        int subSectorShift = gridSize == 16 ? 2 : 3; // 64/16 = 4 (shift 2); 64/8 = 8 (shift 3)
        int subSectorsPerTexel = 1 << (subSectorShift * 2); // 16 or 64

        int baseCellX = blockX * 4;
        int baseCellY = blockY * 4;

        Span<int> accum = stackalloc int[texels];
        accum.Clear();

        for (int ly = 0; ly < 4; ly++)
        {
            for (int lx = 0; lx < 4; lx++)
            {
                long key = StructureIdentity.PackCellKey(baseCellX + lx, baseCellY + ly);
                if (!_cellMap.TryGetValue(key, out int cellIdx))
                {
                    continue;
                }

                CellState cell = _cells[cellIdx];
                if (cell.Revision == 0)
                {
                    continue;
                }

                blockRev = unchecked(blockRev + cell.Revision);

                if (!cell.RazedMask.IsEmpty)
                {
                    int razedWeight = 255 / subSectorsPerTexel + 1;
                    for (int sy = 0; sy < RazedSectorMask.GridSize; sy++)
                    {
                        for (int sx = 0; sx < RazedSectorMask.GridSize; sx++)
                        {
                            if (!cell.RazedMask.IsSet(sx, sy))
                            {
                                continue;
                            }

                            int gx = ((lx << 4) | sx) >> subSectorShift;
                            int gy = ((ly << 4) | sy) >> subSectorShift;
                            accum[gy * gridSize + gx] += razedWeight;
                        }
                    }
                }

                int count = cell.Count;
                for (int i = 0; i < count; i++)
                {
                    ref BuildingEntry e = ref cell.EntryRef(i);
                    DamageStage stage = e.Flags.Stage;
                    if (stage == DamageStage.Intact)
                    {
                        continue;
                    }

                    int sx = e.SubSector & 0x0F;
                    int sy = (e.SubSector >> 4) & 0x0F;
                    int gx = ((lx << 4) | sx) >> subSectorShift;
                    int gy = ((ly << 4) | sy) >> subSectorShift;
                    int weight = stage switch
                    {
                        DamageStage.Light => 6,
                        DamageStage.Gutted => 16,
                        DamageStage.Rubble => 28,
                        _ => 0,
                    };
                    accum[gy * gridSize + gx] += weight;

                    if (stage >= DamageStage.Gutted
                        && StructureIdentity.IsChurchTower(e.CanonicalId)
                        && towerCount < destroyedTowers.Length)
                    {
                        destroyedTowers[towerCount++] = new BuildingWireEntry(e.CanonicalId, e.Flags);
                    }
                }
            }
        }

        if (blockRev == 0)
        {
            return false;
        }

        for (int i = 0; i < texels; i++)
        {
            int v = accum[i];
            damageGrid[i] = v >= 255 ? (byte)255 : (byte)v;
        }

        return true;
    }

    /// <summary>
    /// Computes an order-independent 64-bit FNV-1a hash of the wire-visible state of one 2 km cell
    /// (revision, razed mask, and sorted non-default <c>(CanonicalId, Flags)</c> entries).
    /// Matches bit-identically between server and synced client.
    /// </summary>
    public ulong CellWireStateHash(int cellX, int cellY)
    {
        ulong hash = FnvOffsetBasis;
        long cellKey = StructureIdentity.PackCellKey(cellX, cellY);
        hash = MixU64(hash, (ulong)cellKey);

        if (!_cellMap.TryGetValue(cellKey, out int idx))
        {
            return hash;
        }

        CellState cell = _cells[idx];
        hash = MixU32(hash, cell.Revision);
        hash = MixU64(hash, cell.RazedMask.Word0);
        hash = MixU64(hash, cell.RazedMask.Word1);
        hash = MixU64(hash, cell.RazedMask.Word2);
        hash = MixU64(hash, cell.RazedMask.Word3);

        int count = cell.Count;
        int wireCount = 0;
        if (count > 0)
        {
            EnsureSortItemCapacity(count);
            for (int i = 0; i < count; i++)
            {
                ref BuildingEntry e = ref cell.EntryRef(i);
                if (e.Flags.Raw != 0)
                {
                    _sortItemIds[wireCount] = e.CanonicalId;
                    _sortItemIndices[wireCount] = i;
                    wireCount++;
                }
            }

            if (wireCount > 1)
            {
                HeapsortUnsigned(_sortItemIds, _sortItemIndices, wireCount);
            }
        }

        hash = MixU32(hash, (uint)wireCount);
        for (int i = 0; i < wireCount; i++)
        {
            ref BuildingEntry e = ref cell.EntryRef(_sortItemIndices[i]);
            hash = MixU64(hash, e.CanonicalId);
            hash = MixU32(hash, e.Flags.Raw);
        }

        return hash;
    }

    /// <summary>
    /// Computes an order-independent 64-bit FNV-1a hash of the wire-visible state across all
    /// synced cells (with <c>Revision &gt; 0</c>) and landmarks. Matches bit-identically between
    /// server and a fully synced client (excluding server-only HP and fire-start ticks).
    /// </summary>
    public ulong WireStateHash()
    {
        ulong hash = FnvOffsetBasis;
        if (_cellCount > 0)
        {
            EnsureSortCellCapacity(_cellCount);
            int active = 0;
            for (int i = 0; i < _cellCount; i++)
            {
                if (_cells[i].Revision > 0)
                {
                    _sortCellKeys[active] = _cells[i].CellKey;
                    _sortCellIndices[active] = i;
                    active++;
                }
            }

            if (active > 1)
            {
                HeapsortSigned(_sortCellKeys, _sortCellIndices, active);
            }

            hash = MixU32(hash, (uint)active);
            for (int c = 0; c < active; c++)
            {
                CellState cell = _cells[_sortCellIndices[c]];
                hash = MixU64(hash, CellWireStateHash(cell.CellX, cell.CellY));
            }
        }
        else
        {
            hash = MixU32(hash, 0U);
        }

        hash = MixU32(hash, LandmarkRevision);
        int wireLm = 0;
        if (_landmarkCount > 0)
        {
            EnsureSortItemCapacity(_landmarkCount);
            for (int i = 0; i < _landmarkCount; i++)
            {
                if (_landmarks[i].Flags.Raw != 0)
                {
                    _sortItemIds[wireLm] = _landmarks[i].Key;
                    _sortItemIndices[wireLm] = i;
                    wireLm++;
                }
            }

            if (wireLm > 1)
            {
                HeapsortUnsigned(_sortItemIds, _sortItemIndices, wireLm);
            }
        }

        hash = MixU32(hash, (uint)wireLm);
        for (int i = 0; i < wireLm; i++)
        {
            ref LandmarkEntry e = ref _landmarks[_sortItemIndices[i]];
            hash = MixU64(hash, e.Key);
            hash = MixU32(hash, e.Flags.Raw);
        }
        return HashSegmentedWireState(hash);
    }

    private void UpdateFireCounts(CellState cell, FireState prev, FireState next)
    {
        bool wasActive = prev is FireState.ActiveFire or FireState.Smouldering;
        bool isActive = next is FireState.ActiveFire or FireState.Smouldering;
        if (wasActive && !isActive)
        {
            cell.ActiveFireCount--;
            _activeFireCount--;
        }
        else if (!wasActive && isActive)
        {
            cell.ActiveFireCount++;
            _activeFireCount++;
        }
    }

    private void UpdateLandmarkFireCounts(FireState prev, FireState next)
    {
        bool wasActive = prev is FireState.ActiveFire or FireState.Smouldering;
        bool isActive = next is FireState.ActiveFire or FireState.Smouldering;
        if (wasActive && !isActive)
        {
            _landmarkActiveFireCount--;
            _activeFireCount--;
        }
        else if (!wasActive && isActive)
        {
            _landmarkActiveFireCount++;
            _activeFireCount++;
        }
    }

    // ------------------------------------------------------------------ stable deterministic StateHash

    /// <summary>
    /// Stable 64-bit FNV-1a hash of the complete destruction state (active cells sorted by
    /// <c>(CellX, CellY)</c>, tracked buildings sorted by <c>CanonicalId</c>, razed masks,
    /// revisions, fire start ticks, and landmarks sorted by key). Allocation-free after warm-up.
    /// </summary>
    public ulong StateHash()
    {
        ulong hash = FnvOffsetBasis;

        if (_cellCount > 0)
        {
            EnsureSortCellCapacity(_cellCount);
            for (int i = 0; i < _cellCount; i++)
            {
                _sortCellKeys[i] = _cells[i].CellKey;
                _sortCellIndices[i] = i;
            }

            HeapsortSigned(_sortCellKeys, _sortCellIndices, _cellCount);

            for (int c = 0; c < _cellCount; c++)
            {
                CellState cell = _cells[_sortCellIndices[c]];
                if (cell.Count == 0 && cell.RazedMask.IsEmpty && cell.Revision == 0)
                {
                    continue;
                }

                hash = MixU64(hash, (ulong)cell.CellKey);
                hash = MixU32(hash, cell.Revision);
                hash = MixU64(hash, cell.RazedMask.Word0);
                hash = MixU64(hash, cell.RazedMask.Word1);
                hash = MixU64(hash, cell.RazedMask.Word2);
                hash = MixU64(hash, cell.RazedMask.Word3);

                int count = cell.Count;
                hash = MixU32(hash, (uint)count);
                if (count > 0)
                {
                    EnsureSortItemCapacity(count);
                    for (int i = 0; i < count; i++)
                    {
                        _sortItemIds[i] = cell.EntryRef(i).CanonicalId;
                        _sortItemIndices[i] = i;
                    }

                    HeapsortUnsigned(_sortItemIds, _sortItemIndices, count);

                    for (int i = 0; i < count; i++)
                    {
                        ref BuildingEntry e = ref cell.EntryRef(_sortItemIndices[i]);
                        hash = MixU64(hash, e.CanonicalId);
                        hash = MixU32(hash, ((uint)e.Hp << 16) | ((uint)e.Flags.Raw << 8) | e.SubSector);
                        hash = MixU32(hash, e.FireStartTick);
                    }
                }
            }
        }

        hash = MixU32(hash, LandmarkRevision);
        hash = MixU32(hash, (uint)_landmarkCount);
        if (_landmarkCount > 0)
        {
            EnsureSortItemCapacity(_landmarkCount);
            for (int i = 0; i < _landmarkCount; i++)
            {
                _sortItemIds[i] = _landmarks[i].Key;
                _sortItemIndices[i] = i;
            }

            HeapsortUnsigned(_sortItemIds, _sortItemIndices, _landmarkCount);

            for (int i = 0; i < _landmarkCount; i++)
            {
                ref LandmarkEntry e = ref _landmarks[_sortItemIndices[i]];
                hash = MixU64(hash, e.Key);
                hash = MixU32(hash, ((uint)e.Hp << 16) | e.Flags.Raw);
                hash = MixU32(hash, e.FireStartTick);
            }
        }
        return HashSegmentedState(hash);
    }

    // ------------------------------------------------------------------ cap enforcement helpers

    private bool TryEvictOldestWithStage(CellState cell, DamageStage stage, bool recordDelta)
    {
        int bestIdx = -1;
        ulong bestSeq = ulong.MaxValue;
        int count = cell.Count;

        for (int i = 0; i < count; i++)
        {
            ref BuildingEntry e = ref cell.EntryRef(i);
            if (e.Flags.Stage == stage && e.TouchedSeq < bestSeq)
            {
                bestSeq = e.TouchedSeq;
                bestIdx = i;
            }
        }

        if (bestIdx < 0)
        {
            return false;
        }

        RemoveBuildingFromCell(cell, bestIdx, recordDelta);
        return true;
    }

    private void RemoveBuildingFromCell(CellState cell, int entryIndex, bool recordDelta)
    {
        BuildingEntry removed = cell.EntryRef(entryIndex);
        if (removed.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
        {
            cell.ActiveFireCount--;
            _activeFireCount--;
        }

        cell.RemoveAt(entryIndex);
        _totalTrackedBuildings--;

        if (recordDelta && removed.Flags.Raw != 0)
        {
            uint newRev = ++cell.Revision;
            cell.PushDelta(new CellDeltaEntry(newRev, removed.CanonicalId, BuildingDamageFlags.Intact));
            CellUpdated?.Invoke(cell.CellX, cell.CellY, newRev);
        }
    }

    private int PromoteMostDestroyedSubSector(CellState cell)
    {
        Span<int> destroyedCounts = stackalloc int[RazedSectorMask.SectorCount];
        Span<int> rubbleCounts = stackalloc int[RazedSectorMask.SectorCount];
        Span<int> totalCounts = stackalloc int[RazedSectorMask.SectorCount];

        int count = cell.Count;
        for (int i = 0; i < count; i++)
        {
            ref BuildingEntry e = ref cell.EntryRef(i);
            int s = e.SubSector;
            totalCounts[s]++;
            DamageStage stage = e.Flags.Stage;
            if (stage >= DamageStage.Gutted)
            {
                destroyedCounts[s]++;
                if (stage == DamageStage.Rubble)
                {
                    rubbleCounts[s]++;
                }
            }
        }

        int bestSector = -1;
        int bestDestroyed = -1;
        int bestRubble = -1;
        int bestTotal = 0;

        for (int s = 0; s < RazedSectorMask.SectorCount; s++)
        {
            if (totalCounts[s] == 0 || cell.RazedMask.IsSet(s))
            {
                continue;
            }

            int d = destroyedCounts[s];
            int r = rubbleCounts[s];
            int t = totalCounts[s];

            if (d > bestDestroyed
                || (d == bestDestroyed && r > bestRubble)
                || (d == bestDestroyed && r == bestRubble && t > bestTotal))
            {
                bestSector = s;
                bestDestroyed = d;
                bestRubble = r;
                bestTotal = t;
            }
        }

        if (bestSector < 0)
        {
            return -1;
        }

        cell.RazedMask.Set(bestSector);
        int removed = cell.RemoveSubSector((byte)bestSector, out int removedFires);
        _totalTrackedBuildings -= removed;
        cell.ActiveFireCount -= removedFires;
        _activeFireCount -= removedFires;

        uint newRev = ++cell.Revision;
        cell.PushDelta(new CellDeltaEntry(newRev, 0UL, BuildingDamageFlags.Intact, (short)bestSector));
        RazedSectorMutated?.Invoke(cell.CellX, cell.CellY, newRev, in cell.RazedMask);
        CellUpdated?.Invoke(cell.CellX, cell.CellY, newRev);
        return bestSector;
    }

    private int EnforceGlobalCap(
        CellState currentCell,
        DamageStage incomingStage,
        out bool promotedInCurrentCell)
    {
        promotedInCurrentCell = false;

        // Pass 1: evict globally oldest sub-threshold Intact scratch.
        if (TryEvictGlobalOldestWithStage(DamageStage.Intact, recordDelta: false))
        {
            return -1;
        }

        // Pass 2: evict globally oldest cosmetic Light-only scorch.
        if (TryEvictGlobalOldestWithStage(DamageStage.Light, recordDelta: true))
        {
            return -1;
        }

        // Pass 3: every tracked building globally is Gutted/Rubble — never repair a ruin!
        if (incomingStage == DamageStage.Intact)
        {
            return -1;
        }

        // Pick densest cell (tie-break: oldest touched, then lowest cell key).
        CellState? target = null;
        for (int i = 0; i < _cellCount; i++)
        {
            CellState candidate = _cells[i];
            if (candidate.Count == 0)
            {
                continue;
            }

            if (target is null
                || candidate.Count > target.Count
                || (candidate.Count == target.Count && candidate.LastTouchedSeq < target.LastTouchedSeq)
                || (candidate.Count == target.Count
                    && candidate.LastTouchedSeq == target.LastTouchedSeq
                    && candidate.CellKey < target.CellKey))
            {
                target = candidate;
            }
        }

        if (target is null)
        {
            return -1;
        }

        int promoted = PromoteMostDestroyedSubSector(target);
        promotedInCurrentCell = ReferenceEquals(target, currentCell);
        return promoted;
    }

    private bool TryEvictGlobalOldestWithStage(DamageStage stage, bool recordDelta)
    {
        CellState? bestCell = null;
        int bestIdx = -1;
        ulong bestSeq = ulong.MaxValue;

        for (int c = 0; c < _cellCount; c++)
        {
            CellState cell = _cells[c];
            int count = cell.Count;
            for (int i = 0; i < count; i++)
            {
                ref BuildingEntry e = ref cell.EntryRef(i);
                if (e.Flags.Stage == stage && e.TouchedSeq < bestSeq)
                {
                    bestSeq = e.TouchedSeq;
                    bestCell = cell;
                    bestIdx = i;
                }
            }
        }

        if (bestCell is null)
        {
            return false;
        }

        RemoveBuildingFromCell(bestCell, bestIdx, recordDelta);
        return true;
    }

    // ------------------------------------------------------------------ cell allocation & pool

    private CellState GetOrCreateCell(long cellKey, int cellX, int cellY)
    {
        if (_cellMap.TryGetValue(cellKey, out int idx))
        {
            return _cells[idx];
        }

        CellState cell = _cellPool.Count > 0
            ? _cellPool.Pop()
            : new CellState(16, _maxTrackedPerCell);
        cell.Initialize(cellKey, cellX, cellY);

        if (_cellCount == _cells.Length)
        {
            Array.Resize(ref _cells, _cells.Length * 2);
        }

        int newIndex = _cellCount++;
        _cells[newIndex] = cell;
        _cellMap.Add(cellKey, newIndex);
        return cell;
    }

    // ------------------------------------------------------------------ deterministic math & hashing

    private static int ToFixedDamage(double blastDamage)
    {
        if (blastDamage >= ushort.MaxValue)
        {
            return ushort.MaxValue;
        }

        return (int)DeterministicMath.Floor(blastDamage + 0.5);
    }

    private static bool ShouldIgnite(ulong id, uint tick, DamageStage stage, double fireChance)
    {
        if (fireChance <= 0.0) return false;
        if (fireChance >= 1.0) return true;
        ulong seed = id ^ ((ulong)tick * 0x9E37_79B9_7F4A_7C15UL) ^ ((ulong)stage << 56);
        double roll = (SplitMix64(seed) >> 11) * (1.0 / (1UL << 53));
        return roll < fireChance;
    }

    private static ulong SplitMix64(ulong x)
    {
        x += 0x9E37_79B9_7F4A_7C15UL;
        x = (x ^ (x >> 30)) * 0xBF58_476D_1CE4_E5B9UL;
        x = (x ^ (x >> 27)) * 0x94D0_49BB_1331_11EBUL;
        return x ^ (x >> 31);
    }

    private static ulong MixU64(ulong hash, ulong value)
    {
        hash ^= value;
        return hash * FnvPrime;
    }

    private static ulong MixU32(ulong hash, uint value)
    {
        hash ^= value;
        return hash * FnvPrime;
    }

    private void EnsureSortCellCapacity(int required)
    {
        if (_sortCellKeys.Length < required)
        {
            int cap = System.Math.Max(required, _sortCellKeys.Length * 2);
            _sortCellKeys = new long[cap];
            _sortCellIndices = new int[cap];
        }
    }

    private void EnsureSortItemCapacity(int required)
    {
        if (_sortItemIds.Length < required)
        {
            int cap = System.Math.Max(required, _sortItemIds.Length * 2);
            _sortItemIds = new ulong[cap];
            _sortItemIndices = new int[cap];
        }
    }

    // Allocation-free in-place heapsort for (long key, int payload).
    private static void HeapsortSigned(long[] keys, int[] indices, int count)
    {
        for (int start = (count >> 1) - 1; start >= 0; start--)
        {
            SiftDownSigned(keys, indices, start, count);
        }

        for (int end = count - 1; end > 0; end--)
        {
            (keys[0], keys[end]) = (keys[end], keys[0]);
            (indices[0], indices[end]) = (indices[end], indices[0]);
            SiftDownSigned(keys, indices, 0, end);
        }
    }

    private static void SiftDownSigned(long[] keys, int[] indices, int root, int count)
    {
        while (true)
        {
            int left = (root << 1) + 1;
            if (left >= count) break;
            int largest = keys[left] > keys[root] ? left : root;
            int right = left + 1;
            if (right < count && keys[right] > keys[largest]) largest = right;
            if (largest == root) break;
            (keys[root], keys[largest]) = (keys[largest], keys[root]);
            (indices[root], indices[largest]) = (indices[largest], indices[root]);
            root = largest;
        }
    }

    // Allocation-free in-place heapsort for (ulong key, int payload).
    private static void HeapsortUnsigned(ulong[] keys, int[] indices, int count)
    {
        for (int start = (count >> 1) - 1; start >= 0; start--)
        {
            SiftDownUnsigned(keys, indices, start, count);
        }

        for (int end = count - 1; end > 0; end--)
        {
            (keys[0], keys[end]) = (keys[end], keys[0]);
            (indices[0], indices[end]) = (indices[end], indices[0]);
            SiftDownUnsigned(keys, indices, 0, end);
        }
    }

    private static void SiftDownUnsigned(ulong[] keys, int[] indices, int root, int count)
    {
        while (true)
        {
            int left = (root << 1) + 1;
            if (left >= count) break;
            int largest = keys[left] > keys[root] ? left : root;
            int right = left + 1;
            if (right < count && keys[right] > keys[largest]) largest = right;
            if (largest == root) break;
            (keys[root], keys[largest]) = (keys[largest], keys[root]);
            (indices[root], indices[largest]) = (indices[largest], indices[root]);
            root = largest;
        }
    }

    // ------------------------------------------------------------------ internal storage structs

    private struct BuildingEntry
    {
        public ulong CanonicalId;
        public ushort Hp;
        public ushort MaxHp;
        public BuildingDamageFlags Flags;
        public byte SubSector;
        public uint LastChangedRev;
        public uint FireStartTick;
        public ulong TouchedSeq;
    }

    private struct LandmarkEntry
    {
        public ulong Key;
        public ushort Hp;
        public ushort MaxHp;
        public BuildingDamageFlags Flags;
        public uint FireStartTick;
    }

    /// <summary>
    /// Per-2 km-cell sparse state with a dense entry array + tombstone-free linear-probing
    /// hash table + fixed 64-entry delta ring. Zero allocations once grown to working capacity.
    /// </summary>
    private sealed class CellState
    {
        private readonly int _maxCapacity;
        private BuildingEntry[] _entries;
        private int[] _buckets;
        private int _count;

        private readonly CellDeltaEntry[] _deltaRing = new CellDeltaEntry[DeltaRingCapacity];
        private int _ringHead;
        private int _ringCount;

        public long CellKey;
        public int CellX;
        public int CellY;
        public uint Revision;
        public RazedSectorMask RazedMask;
        public int ActiveFireCount;
        public ulong LastTouchedSeq;

        public int Count => _count;

        public CellState(int initialCapacity, int maxCapacity)
        {
            _maxCapacity = maxCapacity;
            int cap = System.Math.Min(System.Math.Max(16, initialCapacity), maxCapacity);
            _entries = new BuildingEntry[cap];
            _buckets = new int[NextPowerOfTwo(cap * 2)];
            Array.Fill(_buckets, -1);
        }

        public void Initialize(long cellKey, int cellX, int cellY)
        {
            CellKey = cellKey;
            CellX = cellX;
            CellY = cellY;
            Revision = 0;
            RazedMask = default;
            ActiveFireCount = 0;
            LastTouchedSeq = 0;
            _count = 0;
            _ringHead = 0;
            _ringCount = 0;
            Array.Fill(_buckets, -1);
        }

        public void Clear()
        {
            _count = 0;
            _ringHead = 0;
            _ringCount = 0;
            Revision = 0;
            RazedMask = default;
            ActiveFireCount = 0;
            LastTouchedSeq = 0;
            Array.Fill(_buckets, -1);
        }

        public ref BuildingEntry EntryRef(int index) => ref _entries[index];

        public int FindEntryIndex(ulong canonicalId)
        {
            int mask = _buckets.Length - 1;
            int slot = (int)(SplitMix64(canonicalId) & (uint)mask);
            while (true)
            {
                int idx = _buckets[slot];
                if (idx < 0)
                {
                    return -1;
                }

                if (_entries[idx].CanonicalId == canonicalId)
                {
                    return idx;
                }

                slot = (slot + 1) & mask;
            }
        }

        public void InsertNew(in BuildingEntry entry)
        {
            if (_count == _entries.Length)
            {
                Grow();
            }

            int index = _count++;
            _entries[index] = entry;
            InsertBucket(entry.CanonicalId, index);
        }

        public void RemoveAt(int entryIndex)
        {
            ulong removedId = _entries[entryIndex].CanonicalId;
            RemoveBucket(removedId);

            int lastIndex = _count - 1;
            if (entryIndex != lastIndex)
            {
                BuildingEntry moved = _entries[lastIndex];
                _entries[entryIndex] = moved;
                UpdateBucketTarget(moved.CanonicalId, lastIndex, entryIndex);
            }

            _count = lastIndex;
        }

        public int RemoveSubSector(byte subSector, out int removedActiveFires)
        {
            int write = 0;
            int removed = 0;
            int fires = 0;

            for (int read = 0; read < _count; read++)
            {
                BuildingEntry e = _entries[read];
                if (e.SubSector == subSector)
                {
                    removed++;
                    if (e.Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
                    {
                        fires++;
                    }
                }
                else
                {
                    if (write != read)
                    {
                        _entries[write] = e;
                    }

                    write++;
                }
            }

            _count = write;
            removedActiveFires = fires;

            if (removed > 0)
            {
                RebuildBuckets();
            }

            return removed;
        }

        public void PushDelta(in CellDeltaEntry delta)
        {
            _deltaRing[_ringHead] = delta;
            _ringHead = (_ringHead + 1) % DeltaRingCapacity;
            if (_ringCount < DeltaRingCapacity)
            {
                _ringCount++;
            }
        }

        public bool TryGetDeltasSince(uint fromRev, Span<CellDeltaEntry> destination, out int written)
        {
            if (fromRev == Revision)
            {
                written = 0;
                return true;
            }

            if (fromRev > Revision)
            {
                written = 0;
                return false;
            }

            uint needed = Revision - fromRev;
            if (needed > (uint)_ringCount || needed > (uint)destination.Length)
            {
                written = 0;
                return false;
            }

            int startOffset = (_ringHead - (int)needed + DeltaRingCapacity) % DeltaRingCapacity;
            for (int i = 0; i < (int)needed; i++)
            {
                destination[i] = _deltaRing[(startOffset + i) % DeltaRingCapacity];
            }

            written = (int)needed;
            return true;
        }

        private void Grow()
        {
            int newCap = System.Math.Min(_entries.Length * 2, _maxCapacity);
            if (newCap <= _entries.Length)
            {
                throw new InvalidOperationException($"Cell entry table exceeded max capacity {_maxCapacity}.");
            }

            Array.Resize(ref _entries, newCap);
            int neededBuckets = NextPowerOfTwo(newCap * 2);
            if (neededBuckets > _buckets.Length)
            {
                _buckets = new int[neededBuckets];
            }

            RebuildBuckets();
        }

        private void RebuildBuckets()
        {
            Array.Fill(_buckets, -1);
            for (int i = 0; i < _count; i++)
            {
                InsertBucket(_entries[i].CanonicalId, i);
            }
        }

        private void InsertBucket(ulong canonicalId, int entryIndex)
        {
            int mask = _buckets.Length - 1;
            int slot = (int)(SplitMix64(canonicalId) & (uint)mask);
            while (_buckets[slot] >= 0)
            {
                slot = (slot + 1) & mask;
            }

            _buckets[slot] = entryIndex;
        }

        private void UpdateBucketTarget(ulong canonicalId, int oldEntryIndex, int newEntryIndex)
        {
            int mask = _buckets.Length - 1;
            int slot = (int)(SplitMix64(canonicalId) & (uint)mask);
            while (true)
            {
                int idx = _buckets[slot];
                if (idx < 0)
                {
                    throw new InvalidOperationException("Corrupt open-addressing table during swap-remove.");
                }

                if (idx == oldEntryIndex)
                {
                    _buckets[slot] = newEntryIndex;
                    return;
                }

                slot = (slot + 1) & mask;
            }
        }

        private void RemoveBucket(ulong canonicalId)
        {
            int mask = _buckets.Length - 1;
            int slot = (int)(SplitMix64(canonicalId) & (uint)mask);
            while (true)
            {
                int idx = _buckets[slot];
                if (idx < 0)
                {
                    return;
                }

                if (_entries[idx].CanonicalId == canonicalId)
                {
                    break;
                }

                slot = (slot + 1) & mask;
            }

            // Knuth Algorithm R backward-shift deletion (tombstone-free).
            int hole = slot;
            int curr = (hole + 1) & mask;
            while (_buckets[curr] >= 0)
            {
                int idx = _buckets[curr];
                int home = (int)(SplitMix64(_entries[idx].CanonicalId) & (uint)mask);
                int distCurr = (curr - home) & mask;
                int distHole = (hole - home) & mask;
                if (distHole < distCurr)
                {
                    _buckets[hole] = idx;
                    hole = curr;
                }

                curr = (curr + 1) & mask;
            }

            _buckets[hole] = -1;
        }

        private static int NextPowerOfTwo(int v)
        {
            int p = 32;
            while (p < v)
            {
                p <<= 1;
            }

            return p;
        }
    }
}
