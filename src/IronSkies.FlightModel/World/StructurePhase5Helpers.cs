using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Resident building sample inside an 8 km L2 block, supplied by <c>StructureStreamer</c>
/// when constituent 2 km cells are loaded so the <c>256×256 R8</c> block mask reflects
/// exact building positions even when wire entries lack local sub-sectors.
/// </summary>
public readonly record struct ResidentBlockBuildingDamage(
    float EastInBlockM,
    float NorthInBlockM,
    float RadiusM,
    DamageStage Stage);

/// <summary>
/// Pure, engine-free L2 8 km block <c>256×256 R8</c> damage mask rasterizer and church-tower
/// visibility resolver (spec 0022 D5.1). Zero heap allocations on hot paths.
/// </summary>
public static class StructureBlockDamageMask
{
    public const int MaskSize = 256;
    public const int MaskByteCount = MaskSize * MaskSize;
    public const double BlockSizeMeters = 8000.0;
    public const double TexelSizeMeters = BlockSizeMeters / MaskSize; // 31.25 m
    public const int TexelsPerSubSector = 4; // 125 m / 31.25 m

    /// <summary>
    /// Maps a 2 km cell coordinate <c>(cellX, cellY)</c> to its enclosing 8 km block
    /// <c>(blockX, blockY)</c> and <c>[0..3]</c> constituent offsets using Euclidean floor division.
    /// </summary>
    public static void CellToBlock(
        int cellX,
        int cellY,
        out int blockX,
        out int blockY,
        out int localCellX,
        out int localCellY)
    {
        blockX = FloorDiv4(cellX);
        blockY = FloorDiv4(cellY);
        localCellX = cellX - blockX * 4;
        localCellY = cellY - blockY * 4;
    }

    /// <summary>
    /// Rasterizes the lazy <c>256×256 R8</c> damage mask for 8 km block <c>(blockX, blockY)</c>
    /// from any combination of:
    /// <list type="bullet">
    ///   <item><description>A synced <see cref="NetStructureBlockSummary"/> (MP 8–24 km tier).</description></item>
    ///   <item><description><see cref="WorldDestructionState"/> constituent 2 km cells (<see cref="RazedSectorMask"/> + local entries).</description></item>
    ///   <item><description>Exact resident building footprints (<paramref name="residentBuildings"/>) from loaded 2 km cells.</description></item>
    /// </list>
    /// Returns <see langword="false"/> when the block is completely intact (caller keeps the shared
    /// intact material with zero texture allocation and bit-identical <c>band_dE</c>).
    /// </summary>
    public static bool RasterizeBlockMask(
        int blockX,
        int blockY,
        WorldDestructionState? state,
        in NetStructureBlockSummary summary,
        bool hasSummary,
        ReadOnlySpan<ResidentBlockBuildingDamage> residentBuildings,
        Span<byte> maskOut,
        Span<CellBuildingDamageSample> sampleScratch)
    {
        if (maskOut.Length < MaskByteCount)
        {
            throw new ArgumentException($"maskOut must be at least {MaskByteCount} bytes.", nameof(maskOut));
        }

        maskOut[..MaskByteCount].Clear();
        bool anyDamage = false;

        // 1. Remote/MP 8 km block summary (8x8 or 16x16 coarse grid), bilinearly upsampled.
        if (hasSummary
            && (summary.GridSize == 8 || summary.GridSize == 16)
            && summary.DamageGrid is { Length: > 0 } grid
            && grid.Length >= summary.GridSize * summary.GridSize)
        {
            int gSize = summary.GridSize;
            bool gridHasNonZero = false;
            for (int i = 0; i < gSize * gSize; i++)
            {
                if (grid[i] != 0)
                {
                    gridHasNonZero = true;
                    break;
                }
            }

            if (gridHasNonZero)
            {
                anyDamage = true;
                UpsampleGridBilinear(grid, gSize, maskOut);
            }
        }

        // 2. Local / SP / client-resident WorldDestructionState constituent cells.
        if (state is not null)
        {
            int baseCellX = blockX * 4;
            int baseCellY = blockY * 4;
            for (int ly = 0; ly < 4; ly++)
            {
                for (int lx = 0; lx < 4; lx++)
                {
                    int cx = baseCellX + lx;
                    int cy = baseCellY + ly;

                    RazedSectorMask razed = state.GetRazedMask(cx, cy);
                    if (!razed.IsEmpty)
                    {
                        anyDamage = true;
                        StampRazedMask(lx, ly, in razed, maskOut);
                    }

                    if (state.GetCellTrackedCount(cx, cy) > 0 && sampleScratch.Length > 0)
                    {
                        int count = state.CopyCellBuildingDamageSamples(cx, cy, sampleScratch);
                        for (int i = 0; i < count; i++)
                        {
                            CellBuildingDamageSample sample = sampleScratch[i];
                            if (!sample.HasLocalSubSector || sample.Flags.Stage == DamageStage.Intact)
                            {
                                continue;
                            }

                            anyDamage = true;
                            byte val = StageMaskValue(sample.Flags.Stage);
                            int sx = sample.SubSector & 0x0F;
                            int sy = (sample.SubSector >> 4) & 0x0F;
                            int tx0 = ((lx << 4) | sx) * TexelsPerSubSector;
                            int ty0 = ((ly << 4) | sy) * TexelsPerSubSector;
                            StampSubSectorAdditive(tx0, ty0, val, maskOut);
                        }
                    }
                }
            }
        }

        // 3. Exact resident building footprints from loaded 2 km cells inside this block.
        for (int i = 0; i < residentBuildings.Length; i++)
        {
            ResidentBlockBuildingDamage b = residentBuildings[i];
            if (b.Stage == DamageStage.Intact)
            {
                continue;
            }

            anyDamage = true;
            byte val = StageMaskValue(b.Stage);
            int cx = (int)DeterministicMath.Floor(b.EastInBlockM / TexelSizeMeters);
            int cy = (int)DeterministicMath.Floor(b.NorthInBlockM / TexelSizeMeters);
            int radTexels = b.RadiusM > 28.0f ? 2 : 1;
            SplatDiskMax(cx, cy, radTexels, val, maskOut);
        }

        return anyDamage;
    }

    /// <summary>
    /// Determines whether an L2 church tower record (<c>| 7UL</c>) inside 8 km block
    /// <c>(blockX, blockY)</c> is gutted or collapsed and should be hidden in the block's
    /// intact tower <c>MultiMesh</c>. Zero allocations.
    /// </summary>
    public static bool IsL2ChurchTowerDestroyed(
        int blockX,
        int blockY,
        ulong canonicalId,
        float eastInBlockM,
        float northInBlockM,
        WorldDestructionState? state,
        in NetStructureBlockSummary summary,
        bool hasSummary)
    {
        if (!StructureIdentity.IsChurchTower(canonicalId))
        {
            return false;
        }

        if (hasSummary && summary.DestroyedTowers is { Length: > 0 } towers)
        {
            for (int i = 0; i < towers.Length; i++)
            {
                if (towers[i].Id == canonicalId && towers[i].Flags.Stage >= DamageStage.Gutted)
                {
                    return true;
                }
            }
        }

        if (state is not null)
        {
            int lx = System.Math.Clamp((int)DeterministicMath.Floor(eastInBlockM / WorldDestructionState.CellSizeMeters), 0, 3);
            int ly = System.Math.Clamp((int)DeterministicMath.Floor(northInBlockM / WorldDestructionState.CellSizeMeters), 0, 3);
            int cellX = blockX * 4 + lx;
            int cellY = blockY * 4 + ly;
            double localE = eastInBlockM - lx * WorldDestructionState.CellSizeMeters;
            double localN = northInBlockM - ly * WorldDestructionState.CellSizeMeters;
            BuildingDamageFlags flags = state.GetBuildingFlags(cellX, cellY, canonicalId, localE, localN);
            if (flags.Stage >= DamageStage.Gutted)
            {
                return true;
            }
        }

        return false;
    }

    private static byte StageMaskValue(DamageStage stage) => stage switch
    {
        DamageStage.Light => 115,
        DamageStage.Gutted => 190,
        DamageStage.Rubble => 250,
        _ => 0,
    };

    private static void UpsampleGridBilinear(byte[] grid, int gSize, Span<byte> maskOut)
    {
        float invStep = (float)gSize / MaskSize;
        for (int ty = 0; ty < MaskSize; ty++)
        {
            float gy = (ty + 0.5f) * invStep - 0.5f;
            int y0 = (int)MathF.Floor(gy);
            float fy = gy - y0;
            int y1 = y0 + 1;
            int cy0 = System.Math.Clamp(y0, 0, gSize - 1);
            int cy1 = System.Math.Clamp(y1, 0, gSize - 1);

            int rowOff = ty * MaskSize;
            for (int tx = 0; tx < MaskSize; tx++)
            {
                float gx = (tx + 0.5f) * invStep - 0.5f;
                int x0 = (int)MathF.Floor(gx);
                float fx = gx - x0;
                int x1 = x0 + 1;
                int cx0 = System.Math.Clamp(x0, 0, gSize - 1);
                int cx1 = System.Math.Clamp(x1, 0, gSize - 1);

                float v00 = grid[cy0 * gSize + cx0];
                float v10 = grid[cy0 * gSize + cx1];
                float v01 = grid[cy1 * gSize + cx0];
                float v11 = grid[cy1 * gSize + cx1];

                float top = v00 + (v10 - v00) * fx;
                float bot = v01 + (v11 - v01) * fx;
                float raw = top + (bot - top) * fy;
                if (raw <= 0.5f)
                {
                    continue;
                }

                // A single razed 125 m sub-sector inside a 500 m coarse texel carries weight ~16;
                // lift low non-zero coarse values cleanly so remote raid damage reads on L2.
                float boosted = MathF.Min(255.0f, MathF.Sqrt(raw / 255.0f) * 255.0f);
                byte b = (byte)MathF.Round(boosted);
                if (b > maskOut[rowOff + tx])
                {
                    maskOut[rowOff + tx] = b;
                }
            }
        }
    }

    private static void StampRazedMask(int lx, int ly, in RazedSectorMask razed, Span<byte> maskOut)
    {
        for (int sy = 0; sy < RazedSectorMask.GridSize; sy++)
        {
            for (int sx = 0; sx < RazedSectorMask.GridSize; sx++)
            {
                if (!razed.IsSet(sx, sy))
                {
                    continue;
                }

                int tx0 = ((lx << 4) | sx) * TexelsPerSubSector;
                int ty0 = ((ly << 4) | sy) * TexelsPerSubSector;

                for (int dy = -1; dy <= TexelsPerSubSector; dy++)
                {
                    int ty = ty0 + dy;
                    if ((uint)ty >= MaskSize) continue;
                    int rowOff = ty * MaskSize;
                    bool yCore = dy >= 0 && dy < TexelsPerSubSector;

                    for (int dx = -1; dx <= TexelsPerSubSector; dx++)
                    {
                        int tx = tx0 + dx;
                        if ((uint)tx >= MaskSize) continue;
                        bool xCore = dx >= 0 && dx < TexelsPerSubSector;
                        byte v = (xCore && yCore) ? (byte)255 : (byte)155;
                        if (v > maskOut[rowOff + tx])
                        {
                            maskOut[rowOff + tx] = v;
                        }
                    }
                }
            }
        }
    }

    private static void StampSubSectorAdditive(int tx0, int ty0, byte buildingVal, Span<byte> maskOut)
    {
        int add = buildingVal / 3;
        for (int dy = 0; dy < TexelsPerSubSector; dy++)
        {
            int ty = ty0 + dy;
            if ((uint)ty >= MaskSize) continue;
            int rowOff = ty * MaskSize;
            for (int dx = 0; dx < TexelsPerSubSector; dx++)
            {
                int tx = tx0 + dx;
                if ((uint)tx >= MaskSize) continue;
                int next = System.Math.Min(255, System.Math.Max((int)buildingVal / 2, maskOut[rowOff + tx] + add));
                maskOut[rowOff + tx] = (byte)next;
            }
        }
    }

    private static void SplatDiskMax(int cx, int cy, int radTexels, byte centerVal, Span<byte> maskOut)
    {
        byte edgeVal = (byte)(centerVal * 2 / 3);
        for (int dy = -radTexels; dy <= radTexels; dy++)
        {
            int ty = cy + dy;
            if ((uint)ty >= MaskSize) continue;
            int rowOff = ty * MaskSize;
            for (int dx = -radTexels; dx <= radTexels; dx++)
            {
                int tx = cx + dx;
                if ((uint)tx >= MaskSize) continue;
                int distSq = dx * dx + dy * dy;
                if (distSq > radTexels * radTexels + 1) continue;
                byte v = distSq == 0 ? centerVal : edgeVal;
                if (v > maskOut[rowOff + tx])
                {
                    maskOut[rowOff + tx] = v;
                }
            }
        }
    }

    private static int FloorDiv4(int value) =>
        value >= 0 ? value >> 2 : -(((-value) + 3) >> 2);
}

/// <summary>Visual rendering mode resolved for a named landmark (spec 0022 D5.2).</summary>
public enum LandmarkVisualMode : byte
{
    ProceduralIntact = 0,
    ProceduralLight = 1,
    ProceduralGutted = 2,
    ProceduralRubble = 3,
    AuthoredIntact = 4,
    AuthoredScorched = 5,
    AuthoredRuinGlb = 6,
}

/// <summary>
/// Pure, engine-free landmark damage visual mode selector (spec 0022 D5.2).
/// Deferred bridges and dams (<c>bridge_*</c>, <c>dam</c>) remain intact in v1.
/// </summary>
public static class LandmarkDamageSelector
{
    public static LandmarkVisualMode SelectVisualMode(
        string? kind,
        bool hasAuthoredModel,
        bool hasRuinGlb,
        DamageStage stage)
    {
        if (DestructionConfig.IsDeferredStructureKind(kind) || stage == DamageStage.Intact)
        {
            return hasAuthoredModel ? LandmarkVisualMode.AuthoredIntact : LandmarkVisualMode.ProceduralIntact;
        }

        if (DestructionConfig.IsBridgeOrDamKind(kind))
        {
            // Bridge/dam GLBs stay intact/scorched while spans remain intact, then drop to
            // segmented procedural geometry so collapsed spans/bays show open breach gaps.
            return stage switch
            {
                DamageStage.Light => hasAuthoredModel
                    ? LandmarkVisualMode.AuthoredScorched
                    : LandmarkVisualMode.ProceduralLight,
                _ => LandmarkVisualMode.ProceduralGutted,
            };
        }

        return stage switch
        {
            DamageStage.Light => hasAuthoredModel
                ? LandmarkVisualMode.AuthoredScorched
                : LandmarkVisualMode.ProceduralLight,
            DamageStage.Gutted => hasAuthoredModel && hasRuinGlb
                ? LandmarkVisualMode.AuthoredRuinGlb
                : LandmarkVisualMode.ProceduralGutted,
            DamageStage.Rubble => LandmarkVisualMode.ProceduralRubble,
            _ => hasAuthoredModel ? LandmarkVisualMode.AuthoredIntact : LandmarkVisualMode.ProceduralIntact,
        };
    }
}

/// <summary>Candidate fire/smoke source passed to <see cref="StructureDamageFxPlanner"/>.</summary>
public readonly record struct SmokeCandidate(
    int CellX,
    int CellY,
    byte SubSector,
    double EastM,
    double NorthM,
    double GroundYM,
    float TopHeightM,
    DamageStage Stage,
    FireState Fire,
    ulong CanonicalId,
    bool IsLandmark);

/// <summary>Planned pooled WWII smoke/fire plume emitter produced by <see cref="StructureDamageFxPlanner"/>.</summary>
public readonly record struct PlannedSmokeEmitter(
    double EastM,
    double NorthM,
    double GroundYM,
    float TopHeightM,
    float Scale,
    FireState Fire,
    int MemberCount,
    bool IsCoalesced,
    bool IsLandmark,
    ulong SeedId);

/// <summary>
/// Pure, deterministic, zero-allocation planner that coalesces burning buildings into
/// block-fire plumes and enforces the <c>&lt;= 24</c> active smoke emitters per 2 km cell
/// and global emitter budgets (spec 0022 D5.2).
/// </summary>
public sealed class StructureDamageFxPlanner
{
    public const int MaxEmittersPerCell = 24;
    public const int DefaultMaxGlobalEmitters = 128;
    public const int CoalesceThreshold = 4;

    private const int MaxCandidates = 4096;
    private const int MaxCells = 256;
    private const int CellHashSize = 512; // power of 2 >= 2 * MaxCells

    private readonly long[] _cellKeys = new long[MaxCells];
    private readonly int[] _cellHeads = new int[MaxCells];
    private readonly int[] _cellHashBuckets = new int[CellHashSize];
    private readonly int[] _nextCandidate = new int[MaxCandidates];
    private readonly int[] _landmarkIndices = new int[256];

    // Per-cell sub-sector aggregation (256 sub-sectors per 2 km cell).
    private readonly int[] _secCount = new int[RazedSectorMask.SectorCount];
    private readonly int[] _secActiveCount = new int[RazedSectorMask.SectorCount];
    private readonly double[] _secSumE = new double[RazedSectorMask.SectorCount];
    private readonly double[] _secSumN = new double[RazedSectorMask.SectorCount];
    private readonly double[] _secSumG = new double[RazedSectorMask.SectorCount];
    private readonly float[] _secMaxTop = new float[RazedSectorMask.SectorCount];
    private readonly ulong[] _secMinId = new ulong[RazedSectorMask.SectorCount];
    private readonly int[] _touchedSectors = new int[RazedSectorMask.SectorCount];

    private readonly PlannedSmokeEmitter[] _cellBuffer = new PlannedSmokeEmitter[MaxCandidates];
    private readonly double[] _cellPriority = new double[MaxCandidates];
    private readonly PlannedSmokeEmitter[] _globalBuffer = new PlannedSmokeEmitter[MaxCandidates];
    private readonly double[] _globalPriority = new double[MaxCandidates];

    /// <summary>
    /// Selects and coalesces smoke/fire emitters from <paramref name="candidates"/> into
    /// <paramref name="outEmitters"/> with zero managed heap allocations.
    /// </summary>
    public void Plan(
        ReadOnlySpan<SmokeCandidate> candidates,
        double focusEastM,
        double focusNorthM,
        double maxRangeM,
        Span<PlannedSmokeEmitter> outEmitters,
        out int emitterCount)
    {
        emitterCount = 0;
        if (candidates.Length == 0 || outEmitters.Length == 0)
        {
            return;
        }

        double maxRangeSq = maxRangeM * maxRangeM;
        int limit = System.Math.Min(candidates.Length, MaxCandidates);

        Array.Fill(_cellHashBuckets, -1);
        int cellCount = 0;
        int landmarkCount = 0;

        for (int i = 0; i < limit; i++)
        {
            SmokeCandidate c = candidates[i];
            if (c.Fire != FireState.ActiveFire && c.Fire != FireState.Smouldering)
            {
                continue;
            }

            double de = c.EastM - focusEastM;
            double dn = c.NorthM - focusNorthM;
            if (de * de + dn * dn > maxRangeSq)
            {
                continue;
            }

            if (c.IsLandmark)
            {
                if (landmarkCount < _landmarkIndices.Length)
                {
                    _landmarkIndices[landmarkCount++] = i;
                }
                continue;
            }

            long cellKey = StructureIdentity.PackCellKey(c.CellX, c.CellY);
            int slot = FindOrInsertCell(cellKey, ref cellCount);
            if (slot < 0)
            {
                continue;
            }

            _nextCandidate[i] = _cellHeads[slot];
            _cellHeads[slot] = i;
        }

        int globalCount = 0;

        // 1. Coalesce and cap each 2 km cell to <= 24 emitters.
        for (int cs = 0; cs < cellCount; cs++)
        {
            int touchedCount = 0;
            for (int idx = _cellHeads[cs]; idx >= 0; idx = _nextCandidate[idx])
            {
                SmokeCandidate c = candidates[idx];
                int s = c.SubSector;
                if (_secCount[s] == 0)
                {
                    _touchedSectors[touchedCount++] = s;
                    _secMinId[s] = c.CanonicalId;
                    _secMaxTop[s] = c.TopHeightM;
                }
                else
                {
                    if (c.CanonicalId < _secMinId[s]) _secMinId[s] = c.CanonicalId;
                    if (c.TopHeightM > _secMaxTop[s]) _secMaxTop[s] = c.TopHeightM;
                }

                _secCount[s]++;
                if (c.Fire == FireState.ActiveFire) _secActiveCount[s]++;
                _secSumE[s] += c.EastM;
                _secSumN[s] += c.NorthM;
                _secSumG[s] += c.GroundYM;
            }

            int cellOutCount = 0;

            // Emit coalesced sub-sectors (>= 4 fires in one 125 m sub-sector -> 1 block plume).
            for (int t = 0; t < touchedCount; t++)
            {
                int s = _touchedSectors[t];
                int count = _secCount[s];
                if (count < CoalesceThreshold)
                {
                    continue;
                }

                double inv = 1.0 / count;
                double e = _secSumE[s] * inv;
                double n = _secSumN[s] * inv;
                double g = _secSumG[s] * inv;
                FireState fire = _secActiveCount[s] > 0 ? FireState.ActiveFire : FireState.Smouldering;
                float scale = System.Math.Clamp(1.45f + 0.14f * count, 1.45f, 2.80f);
                var emitter = new PlannedSmokeEmitter(
                    e, n, g, _secMaxTop[s], scale, fire, count,
                    IsCoalesced: true, IsLandmark: false, _secMinId[s]);
                AddCellEmitter(emitter, focusEastM, focusNorthM, ref cellOutCount);
            }

            // Emit un-coalesced individual fires (< 4 in sub-sector).
            for (int idx = _cellHeads[cs]; idx >= 0; idx = _nextCandidate[idx])
            {
                SmokeCandidate c = candidates[idx];
                int s = c.SubSector;
                if (_secCount[s] >= CoalesceThreshold)
                {
                    continue;
                }

                float scale = c.Fire == FireState.ActiveFire
                    ? (c.Stage >= DamageStage.Gutted ? 1.15f : 0.95f)
                    : 0.75f;
                var emitter = new PlannedSmokeEmitter(
                    c.EastM, c.NorthM, c.GroundYM, c.TopHeightM, scale, c.Fire, 1,
                    IsCoalesced: false, IsLandmark: false, c.CanonicalId);
                AddCellEmitter(emitter, focusEastM, focusNorthM, ref cellOutCount);
            }

            // Clear touched sub-sector accumulators for next cell.
            for (int t = 0; t < touchedCount; t++)
            {
                int s = _touchedSectors[t];
                _secCount[s] = 0;
                _secActiveCount[s] = 0;
                _secSumE[s] = 0.0;
                _secSumN[s] = 0.0;
                _secSumG[s] = 0.0;
                _secMaxTop[s] = 0.0f;
                _secMinId[s] = 0UL;
            }

            int keep = cellOutCount <= MaxEmittersPerCell
                ? cellOutCount
                : SelectTopN(_cellBuffer, _cellPriority, cellOutCount, MaxEmittersPerCell);

            for (int k = 0; k < keep && globalCount < _globalBuffer.Length; k++)
            {
                PlannedSmokeEmitter em = _cellBuffer[k];
                _globalBuffer[globalCount] = em;
                _globalPriority[globalCount] = ComputePriority(in em, focusEastM, focusNorthM);
                globalCount++;
            }
        }

        // 2. Append landmark emitters (exempt from 24/cell cap).
        for (int i = 0; i < landmarkCount && globalCount < _globalBuffer.Length; i++)
        {
            SmokeCandidate c = candidates[_landmarkIndices[i]];
            float scale = c.Fire == FireState.ActiveFire ? 1.95f : 1.35f;
            var em = new PlannedSmokeEmitter(
                c.EastM, c.NorthM, c.GroundYM, c.TopHeightM, scale, c.Fire, 1,
                IsCoalesced: false, IsLandmark: true, c.CanonicalId);
            _globalBuffer[globalCount] = em;
            _globalPriority[globalCount] = ComputePriority(in em, focusEastM, focusNorthM);
            globalCount++;
        }

        int finalCount = globalCount <= outEmitters.Length
            ? globalCount
            : SelectTopN(_globalBuffer, _globalPriority, globalCount, outEmitters.Length);

        for (int i = 0; i < finalCount; i++)
        {
            outEmitters[i] = _globalBuffer[i];
        }

        emitterCount = finalCount;
    }

    private void AddCellEmitter(in PlannedSmokeEmitter emitter, double focusE, double focusN, ref int cellOutCount)
    {
        if (cellOutCount >= _cellBuffer.Length)
        {
            return;
        }

        _cellBuffer[cellOutCount] = emitter;
        _cellPriority[cellOutCount] = ComputePriority(in emitter, focusE, focusN);
        cellOutCount++;
    }

    private int FindOrInsertCell(long cellKey, ref int cellCount)
    {
        const int mask = CellHashSize - 1;
        int bucket = (int)(((ulong)cellKey * 11400714819323198485UL) >> 55) & mask;
        while (true)
        {
            int slot = _cellHashBuckets[bucket];
            if (slot < 0)
            {
                if (cellCount >= MaxCells)
                {
                    return -1;
                }

                int newSlot = cellCount++;
                _cellKeys[newSlot] = cellKey;
                _cellHeads[newSlot] = -1;
                _cellHashBuckets[bucket] = newSlot;
                return newSlot;
            }

            if (_cellKeys[slot] == cellKey)
            {
                return slot;
            }

            bucket = (bucket + 1) & mask;
        }
    }

    private static double ComputePriority(in PlannedSmokeEmitter em, double focusE, double focusN)
    {
        double de = em.EastM - focusE;
        double dn = em.NorthM - focusN;
        double distKm = System.Math.Sqrt(de * de + dn * dn) * 0.001;
        double score = 0.0;
        if (em.IsLandmark) score += 100.0;
        if (em.Fire == FireState.ActiveFire) score += 50.0;
        else if (em.Fire == FireState.Smouldering) score += 15.0;
        if (em.IsCoalesced) score += 25.0 + System.Math.Min(em.MemberCount, 20);
        score -= distKm * 1.5;
        return score;
    }

    // In-place selection of the top `keep` items by priority (deterministic tie-break on SeedId).
    private static int SelectTopN(
        PlannedSmokeEmitter[] items,
        double[] priorities,
        int count,
        int keep)
    {
        for (int i = 0; i < keep; i++)
        {
            int best = i;
            for (int j = i + 1; j < count; j++)
            {
                if (priorities[j] > priorities[best]
                    || (priorities[j] == priorities[best] && items[j].SeedId < items[best].SeedId))
                {
                    best = j;
                }
            }

            if (best != i)
            {
                (items[i], items[best]) = (items[best], items[i]);
                (priorities[i], priorities[best]) = (priorities[best], priorities[i]);
            }
        }

        return keep;
    }
}
