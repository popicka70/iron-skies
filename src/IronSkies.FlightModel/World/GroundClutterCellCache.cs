using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Cached per-tuft/per-rock procedural placement entry stored inside a 16 m cell slice
/// of <see cref="GroundClutterCellCache"/> (ADR-0066 Pillar 3). Independent of camera focus so
/// interior cells reuse their cached items across 16 m boundary crossings with zero re-sampling.
/// </summary>
public struct CachedClutterItem
{
    public byte ItemIndex;
    public ClutterCategory Category;
    public bool IsRock;
    public float OffsetEastM;
    public float OffsetNorthM;
    public float GroundY;
    public float YawRad;
    public float Phase;
    public float HueShift;
    public float ScaleX;
    public float ScaleY;
    public float ScaleZ;
}

/// <summary>Cached 16 m x 16 m clutter cell metadata and globe tangent basis (ADR-0066 Pillar 3).</summary>
public struct CachedClutterCell
{
    public bool Valid;
    public int Gx;
    public int Gy;
    public int Revision;
    public bool InForest;
    public bool InAirfieldClear;
    public bool IsWaterCell;
    public double CellCenterE;
    public double CellCenterN;
    public Vec3 GlobeSurfaceOrigin;
    public Vec3 GlobeEast;
    public Vec3 GlobeUp;
    public Vec3 GlobeNorth;
    public int ItemCount;
}

/// <summary>
/// Engine-free, zero-allocation direct-mapped 32x32 cache of 16 m ground clutter cells
/// covering the full 31x31 <see cref="GroundClutterModel"/> ring with zero slot collisions.
/// Crossing a 16 m boundary generates only the ~31 newly entered rim cells instead of ~750.
/// </summary>
public sealed class GroundClutterCellCache
{
    public const int GridSide = 32; // strictly > 31 (2 * GridRadiusCells + 1), zero ring collisions
    public const int GridMask = GridSide - 1;
    public const int TotalSlots = GridSide * GridSide;
    public const int MaxItemsPerCell = 24;

    private readonly CachedClutterCell[] _cells = new CachedClutterCell[TotalSlots];
    private readonly CachedClutterItem[] _items = new CachedClutterItem[TotalSlots * MaxItemsPerCell];

    public long HitCount { get; private set; }
    public long MissCount { get; private set; }

    public static int SlotIndex(int gx, int gy) => ((gy & GridMask) << 5) | (gx & GridMask);

    public void InvalidateAll()
    {
        for (int i = 0; i < _cells.Length; i++)
        {
            _cells[i].Valid = false;
        }
    }

    public void ResetStats()
    {
        HitCount = 0;
        MissCount = 0;
    }

    public bool TryGetCell(int gx, int gy, int revision, out int slotIndex)
    {
        slotIndex = SlotIndex(gx, gy);
        ref readonly CachedClutterCell cell = ref _cells[slotIndex];
        if (cell.Valid && cell.Gx == gx && cell.Gy == gy && cell.Revision == revision)
        {
            HitCount++;
            return true;
        }

        MissCount++;
        return false;
    }

    public ref CachedClutterCell GetCellRef(int slotIndex) => ref _cells[slotIndex];

    public Span<CachedClutterItem> GetItemsSpan(int slotIndex) =>
        _items.AsSpan(slotIndex * MaxItemsPerCell, MaxItemsPerCell);

    public ReadOnlySpan<CachedClutterItem> GetActiveItems(int slotIndex) =>
        _items.AsSpan(slotIndex * MaxItemsPerCell, _cells[slotIndex].ItemCount);

    public void CommitCell(
        int slotIndex,
        int gx,
        int gy,
        int revision,
        bool isWaterCell,
        bool inForest,
        bool inAirfieldClear,
        double cellCenterE,
        double cellCenterN,
        int itemCount,
        Vec3 globeOrigin = default,
        Vec3 globeEast = default,
        Vec3 globeUp = default,
        Vec3 globeNorth = default)
    {
        int clampedCount = itemCount < 0 ? 0 : (itemCount > MaxItemsPerCell ? MaxItemsPerCell : itemCount);
        _cells[slotIndex] = new CachedClutterCell
        {
            Valid = true,
            Gx = gx,
            Gy = gy,
            Revision = revision,
            IsWaterCell = isWaterCell,
            InForest = inForest,
            InAirfieldClear = inAirfieldClear,
            CellCenterE = cellCenterE,
            CellCenterN = cellCenterN,
            GlobeSurfaceOrigin = globeOrigin,
            GlobeEast = globeEast,
            GlobeUp = globeUp,
            GlobeNorth = globeNorth,
            ItemCount = clampedCount,
        };
    }

    /// <summary>Bilinearly interpolates ground elevation from a 16 m cell's 4 corners (0 B).</summary>
    public static double BilinearHeight(
        double h00, double h10, double h01, double h11, double u01, double v01)
    {
        double u = DeterministicMath.Clamp(u01, 0.0, 1.0);
        double v = DeterministicMath.Clamp(v01, 0.0, 1.0);
        double bottom = h00 + (h10 - h00) * u;
        double top = h01 + (h11 - h01) * u;
        return bottom + (top - bottom) * v;
    }

    /// <summary>Estimates <c>sin(slope)</c> across a 16 m cell from its 4 corner elevations (0 B).</summary>
    public static double EstimateCellSlopeSin(
        double h00, double h10, double h01, double h11, double cellSizeM = GroundClutterModel.GridSizeMeters)
    {
        if (!double.IsFinite(cellSizeM) || cellSizeM <= 1e-6)
        {
            return 0.0;
        }

        double gx = 0.5 * ((h10 - h00) + (h11 - h01)) / cellSizeM;
        double gy = 0.5 * ((h01 - h00) + (h11 - h10)) / cellSizeM;
        double slopeTan = DeterministicMath.Sqrt(gx * gx + gy * gy);
        return slopeTan / DeterministicMath.Sqrt(1.0 + slopeTan * slopeTan);
    }
}
