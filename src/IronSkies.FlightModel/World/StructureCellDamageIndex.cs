using System;
using System.Runtime.InteropServices;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Damaged unit mesh variant emitted into a 2 km cell's lazy <c>DamageOverlay</c>
/// MultiMesh (spec 0022 D4.1 / D4.2).
/// </summary>
public enum DamagedMeshKind : byte
{
    None = 0,
    GuttedShell = 1,
    RubbleMound = 2,
    RuinedTower = 3,
}

/// <summary>
/// Compact 16-byte resident record reference linking one canonical building ID to its
/// GPU <c>MultiMesh</c> <c>(Roof, Slot)</c> and 125 m sub-sector (spec 0022 D4.2).
/// </summary>
[StructLayout(LayoutKind.Sequential, Pack = 1)]
public readonly struct ResidentRecordRef
{
    public const byte FlagSkipped = 1 << 0;
    public const byte FlagChurchTower = 1 << 1;

    public readonly ulong CanonicalId;
    public readonly int Slot;
    public readonly byte Roof;
    public readonly byte SubSector;
    public readonly byte Archetype;
    public readonly byte Flags;

    public ResidentRecordRef(
        ulong canonicalId,
        int slot,
        byte roof,
        byte subSector,
        byte archetype,
        byte flags = 0)
    {
        CanonicalId = canonicalId;
        Slot = slot;
        Roof = roof;
        SubSector = subSector;
        Archetype = archetype;
        Flags = flags;
    }

    public bool IsSkipped => (Flags & FlagSkipped) != 0;
    public bool IsChurchTower => (Flags & FlagChurchTower) != 0;
}

/// <summary>
/// Baked extruded-mesh vertex range and oriented footprint metadata for one extruded
/// building in a 2 km cell (spec 0022 D4.2).
/// </summary>
public readonly struct ResidentExtrudedSlice
{
    public readonly ulong CanonicalId;
    public readonly int SurfaceIndex;
    public readonly int LocalVertexStart;
    public readonly int VertexCount;
    public readonly byte SubSector;
    public readonly byte Archetype;
    public readonly float CentreEastOffset;
    public readonly float CentreNorthOffset;
    public readonly float BaseY;
    public readonly float BodyTop;
    public readonly float Length;
    public readonly float Width;
    public readonly float Yaw;
    public readonly uint PackedColorRgba;

    public ResidentExtrudedSlice(
        ulong canonicalId,
        int surfaceIndex,
        int localVertexStart,
        int vertexCount,
        byte subSector,
        byte archetype,
        float centreEastOffset,
        float centreNorthOffset,
        float baseY,
        float bodyTop,
        float length,
        float width,
        float yaw,
        uint packedColorRgba)
    {
        CanonicalId = canonicalId;
        SurfaceIndex = surfaceIndex;
        LocalVertexStart = localVertexStart;
        VertexCount = vertexCount;
        SubSector = subSector;
        Archetype = archetype;
        CentreEastOffset = centreEastOffset;
        CentreNorthOffset = centreNorthOffset;
        BaseY = baseY;
        BodyTop = bodyTop;
        Length = length;
        Width = width;
        Yaw = yaw;
        PackedColorRgba = packedColorRgba;
    }
}

/// <summary>
/// Engine-free visual damage mapping helpers shared by <c>StructureStreamer</c>
/// and unit tests (spec 0022 D4.1 / D4.2).
/// </summary>
public static class StructureDestructionMapping
{
    /// <summary>
    /// Maps <see cref="BuildingDamageFlags"/> to the normalised <c>[0, 1]</c> scorch factor
    /// consumed by <c>structure.gdshader</c> (<c>INSTANCE_CUSTOM.y</c> / baked <c>UV2.y</c>).
    /// Intact buildings always return <c>0.0f</c>.
    /// </summary>
    public static float ScorchFactor(BuildingDamageFlags flags)
    {
        return flags.Stage switch
        {
            DamageStage.Intact => 0.0f,
            DamageStage.Light => flags.Fire switch
            {
                FireState.ActiveFire => 0.68f,
                FireState.Smouldering => 0.58f,
                FireState.BurnedOut => 0.52f,
                _ => 0.45f,
            },
            DamageStage.Gutted => flags.Fire == FireState.ActiveFire ? 0.88f : 0.82f,
            DamageStage.Rubble => flags.Fire == FireState.ActiveFire ? 0.84f : 0.76f,
            _ => 0.0f,
        };
    }

    /// <summary>Quantises a normalised <c>[0, 1]</c> scorch factor into <c>0..255</c>.</summary>
    public static byte QuantizeScorch(float scorch) =>
        (byte)System.Math.Clamp((int)MathF.Round(scorch * 255.0f), 0, 255);

    /// <summary>
    /// Selects the damaged overlay mesh kind for a collapsed stage (<see cref="DamageStage.Gutted"/>
    /// or <see cref="DamageStage.Rubble"/>), keeping generated church towers distinct from generic
    /// naves until reduced to rubble.
    /// </summary>
    public static DamagedMeshKind SelectDamagedMeshKind(DamageStage stage, ulong canonicalId)
    {
        if (stage == DamageStage.Gutted)
        {
            return StructureIdentity.IsChurchTower(canonicalId)
                ? DamagedMeshKind.RuinedTower
                : DamagedMeshKind.GuttedShell;
        }

        if (stage == DamageStage.Rubble)
        {
            return DamagedMeshKind.RubbleMound;
        }

        return DamagedMeshKind.None;
    }

    /// <summary>
    /// Computes an oriented 2D bounding box (centre relative to cell centre, length, width, yaw
    /// in radians from east counter-clockwise) for an extruded outer footprint ring.
    /// Zero heap allocations.
    /// </summary>
    public static void ComputeOrientedBox2D(
        ReadOnlySpan<float> points,
        int outerCount,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        out float localCentreEast,
        out float localCentreNorth,
        out float length,
        out float width,
        out float yaw)
    {
        if (outerCount < 2 || points.Length < outerCount * 2)
        {
            localCentreEast = 0.0f;
            localCentreNorth = 0.0f;
            length = 4.0f;
            width = 4.0f;
            yaw = 0.0f;
            return;
        }

        // Longest outer edge gives the dominant wall orientation (matching build_structures.py).
        double bestLenSq = 0.0;
        double bestDx = 1.0;
        double bestDn = 0.0;
        for (int i = 0; i < outerCount; i++)
        {
            int j = (i + 1) % outerCount;
            double dx = points[j * 2] - points[i * 2];
            double dn = points[j * 2 + 1] - points[i * 2 + 1];
            double lenSq = dx * dx + dn * dn;
            if (lenSq > bestLenSq)
            {
                bestLenSq = lenSq;
                bestDx = dx;
                bestDn = dn;
            }
        }

        double edgeLen = bestLenSq > 1e-10 ? System.Math.Sqrt(bestLenSq) : 1.0;
        double ux = bestDx / edgeLen;
        double un = bestDn / edgeLen;
        double vx = -un;
        double vn = ux;

        double minU = double.MaxValue, maxU = double.MinValue;
        double minV = double.MaxValue, maxV = double.MinValue;
        for (int i = 0; i < outerCount; i++)
        {
            double e = originEast + points[i * 2] - centreEast;
            double n = originNorth + points[i * 2 + 1] - centreNorth;
            double u = e * ux + n * un;
            double v = e * vx + n * vn;
            if (u < minU) minU = u;
            if (u > maxU) maxU = u;
            if (v < minV) minV = v;
            if (v > maxV) maxV = v;
        }

        double midU = 0.5 * (minU + maxU);
        double midV = 0.5 * (minV + maxV);
        localCentreEast = (float)(midU * ux + midV * vx);
        localCentreNorth = (float)(midU * un + midV * vn);
        length = MathF.Max(1.0f, (float)(maxU - minU));
        width = MathF.Max(1.0f, (float)(maxV - minV));
        yaw = (float)System.Math.Atan2(un, ux);
    }
}

/// <summary>
/// Lazy per-cell canonical-ID and 125 m sub-sector index built only when a resident 2 km
/// cell receives non-default damage (spec 0022 D4.2). Supports O(log N) multi-part canonical
/// building lookup, O(1) sub-sector enumeration, and zero-alloc incremental updates.
/// </summary>
public sealed class StructureCellDamageIndex
{
    private readonly ResidentRecordRef[] _records;
    private readonly int[] _idOrder;
    private readonly int[] _subSectorOrder;
    private readonly int[] _subSectorStart;

    private readonly DamageStage[] _recordStages;
    private readonly byte[] _recordScorch;
    private readonly DamagedMeshKind[] _recordOverlayKind;
    private readonly int[] _recordOverlaySlot;

    private readonly ResidentExtrudedSlice[] _extruded;
    private readonly int[] _extrudedIdOrder;
    private readonly DamageStage[] _extrudedStages;
    private readonly byte[] _extrudedScorch;
    private readonly DamagedMeshKind[] _extrudedOverlayKind;
    private readonly int[] _extrudedOverlaySlot;

    public StructureCellDamageIndex(
        ResidentRecordRef[] records,
        ResidentExtrudedSlice[] extruded)
    {
        _records = records ?? Array.Empty<ResidentRecordRef>();
        _extruded = extruded ?? Array.Empty<ResidentExtrudedSlice>();

        int n = _records.Length;
        _idOrder = new int[n];
        _subSectorOrder = new int[n];
        _subSectorStart = new int[RazedSectorMask.SectorCount + 1];

        _recordStages = new DamageStage[n];
        _recordScorch = new byte[n];
        _recordOverlayKind = new DamagedMeshKind[n];
        _recordOverlaySlot = new int[n];

        for (int i = 0; i < n; i++)
        {
            _idOrder[i] = i;
            _recordOverlaySlot[i] = -1;
            _subSectorStart[_records[i].SubSector + 1]++;
        }

        // Prefix sum for counting-sort by SubSector in O(N).
        for (int s = 1; s <= RazedSectorMask.SectorCount; s++)
        {
            _subSectorStart[s] += _subSectorStart[s - 1];
        }

        Span<int> writeOffsets = stackalloc int[RazedSectorMask.SectorCount];
        for (int s = 0; s < RazedSectorMask.SectorCount; s++)
        {
            writeOffsets[s] = _subSectorStart[s];
        }

        for (int i = 0; i < n; i++)
        {
            int s = _records[i].SubSector;
            _subSectorOrder[writeOffsets[s]++] = i;
        }

        // Sort _idOrder by CanonicalId (tie-broken by Roof, Slot) so multi-part
        // buildings sit contiguously for O(log N) binary search.
        Array.Sort(_idOrder, (a, b) =>
        {
            int cmp = _records[a].CanonicalId.CompareTo(_records[b].CanonicalId);
            if (cmp != 0) return cmp;
            cmp = _records[a].Roof.CompareTo(_records[b].Roof);
            return cmp != 0 ? cmp : _records[a].Slot.CompareTo(_records[b].Slot);
        });

        int m = _extruded.Length;
        _extrudedIdOrder = new int[m];
        for (int i = 0; i < m; i++)
        {
            _extrudedIdOrder[i] = i;
        }

        if (m > 1)
        {
            Array.Sort(_extrudedIdOrder, (a, b) =>
            {
                int cmp = _extruded[a].CanonicalId.CompareTo(_extruded[b].CanonicalId);
                if (cmp != 0) return cmp;
                cmp = _extruded[a].SurfaceIndex.CompareTo(_extruded[b].SurfaceIndex);
                return cmp != 0 ? cmp : _extruded[a].LocalVertexStart.CompareTo(_extruded[b].LocalVertexStart);
            });
        }

        _extrudedStages = new DamageStage[m];
        _extrudedScorch = new byte[m];
        _extrudedOverlayKind = new DamagedMeshKind[m];
        _extrudedOverlaySlot = new int[m];
        for (int i = 0; i < m; i++)
        {
            _extrudedOverlaySlot[i] = -1;
        }
    }

    public int RecordCount => _records.Length;
    public int ExtrudedCount => _extruded.Length;

    public uint AppliedRevision { get; set; }
    public RazedSectorMask AppliedRazedMask { get; set; }

    public ref readonly ResidentRecordRef GetRecord(int recordIndex) => ref _records[recordIndex];
    public int GetIdSortedRecordIndex(int sortedPos) => _idOrder[sortedPos];
    public int GetSubSectorRecordIndex(int subSectorPos) => _subSectorOrder[subSectorPos];
    public ref readonly ResidentExtrudedSlice GetExtrudedSlice(int extrudedIndex) => ref _extruded[extrudedIndex];
    public int GetIdSortedExtrudedIndex(int sortedPos) => _extrudedIdOrder[sortedPos];

    public void GetRecordState(
        int recordIndex,
        out DamageStage stage,
        out byte scorch,
        out DamagedMeshKind overlayKind,
        out int overlaySlot)
    {
        stage = _recordStages[recordIndex];
        scorch = _recordScorch[recordIndex];
        overlayKind = _recordOverlayKind[recordIndex];
        overlaySlot = _recordOverlaySlot[recordIndex];
    }

    public void SetRecordState(
        int recordIndex,
        DamageStage stage,
        byte scorch,
        DamagedMeshKind overlayKind,
        int overlaySlot)
    {
        _recordStages[recordIndex] = stage;
        _recordScorch[recordIndex] = scorch;
        _recordOverlayKind[recordIndex] = overlayKind;
        _recordOverlaySlot[recordIndex] = overlaySlot;
    }

    public void SetRecordOverlaySlot(int recordIndex, int overlaySlot) =>
        _recordOverlaySlot[recordIndex] = overlaySlot;

    public void GetExtrudedState(
        int extrudedIndex,
        out DamageStage stage,
        out byte scorch,
        out DamagedMeshKind overlayKind,
        out int overlaySlot)
    {
        stage = _extrudedStages[extrudedIndex];
        scorch = _extrudedScorch[extrudedIndex];
        overlayKind = _extrudedOverlayKind[extrudedIndex];
        overlaySlot = _extrudedOverlaySlot[extrudedIndex];
    }

    public void SetExtrudedState(
        int extrudedIndex,
        DamageStage stage,
        byte scorch,
        DamagedMeshKind overlayKind,
        int overlaySlot)
    {
        _extrudedStages[extrudedIndex] = stage;
        _extrudedScorch[extrudedIndex] = scorch;
        _extrudedOverlayKind[extrudedIndex] = overlayKind;
        _extrudedOverlaySlot[extrudedIndex] = overlaySlot;
    }

    public void SetExtrudedOverlaySlot(int extrudedIndex, int overlaySlot) =>
        _extrudedOverlaySlot[extrudedIndex] = overlaySlot;

    /// <summary>
    /// Binary-searches the sorted canonical-ID table for all instanced parts belonging to
    /// <paramref name="canonicalId"/>. Zero allocations.
    /// </summary>
    public bool FindRecordRange(ulong canonicalId, out int start, out int count)
    {
        int lo = 0;
        int hi = _idOrder.Length - 1;
        int first = -1;
        while (lo <= hi)
        {
            int mid = lo + ((hi - lo) >> 1);
            ulong id = _records[_idOrder[mid]].CanonicalId;
            if (id < canonicalId)
            {
                lo = mid + 1;
            }
            else if (id > canonicalId)
            {
                hi = mid - 1;
            }
            else
            {
                first = mid;
                hi = mid - 1;
            }
        }

        if (first < 0)
        {
            start = 0;
            count = 0;
            return false;
        }

        int end = first + 1;
        while (end < _idOrder.Length && _records[_idOrder[end]].CanonicalId == canonicalId)
        {
            end++;
        }

        start = first;
        count = end - first;
        return true;
    }

    /// <summary>
    /// Returns the contiguous slice in <see cref="GetSubSectorRecordIndex"/> for a 125 m
    /// sub-sector (<c>0..255</c>). Zero allocations.
    /// </summary>
    public void GetSubSectorRange(int subSector, out int start, out int count)
    {
        if ((uint)subSector >= RazedSectorMask.SectorCount)
        {
            start = 0;
            count = 0;
            return;
        }

        start = _subSectorStart[subSector];
        count = _subSectorStart[subSector + 1] - start;
    }

    /// <summary>
    /// Binary-searches extruded mesh slices belonging to <paramref name="canonicalId"/>.
    /// Zero allocations.
    /// </summary>
    public bool FindExtrudedRange(ulong canonicalId, out int start, out int count)
    {
        int lo = 0;
        int hi = _extrudedIdOrder.Length - 1;
        int first = -1;
        while (lo <= hi)
        {
            int mid = lo + ((hi - lo) >> 1);
            ulong id = _extruded[_extrudedIdOrder[mid]].CanonicalId;
            if (id < canonicalId)
            {
                lo = mid + 1;
            }
            else if (id > canonicalId)
            {
                hi = mid - 1;
            }
            else
            {
                first = mid;
                hi = mid - 1;
            }
        }

        if (first < 0)
        {
            start = 0;
            count = 0;
            return false;
        }

        int end = first + 1;
        while (end < _extrudedIdOrder.Length
            && _extruded[_extrudedIdOrder[end]].CanonicalId == canonicalId)
        {
            end++;
        }

        start = first;
        count = end - first;
        return true;
    }

    /// <summary>
    /// Writes any 125 m sub-sector indices (<c>0..255</c>) set in <paramref name="targetMask"/>
    /// that are not yet set in <see cref="AppliedRazedMask"/> into <paramref name="destination"/>.
    /// Zero allocations.
    /// </summary>
    public int CollectNewlyRazedSubSectors(in RazedSectorMask targetMask, Span<int> destination)
    {
        if (targetMask.Equals(AppliedRazedMask))
        {
            return 0;
        }

        int written = 0;
        for (int s = 0; s < RazedSectorMask.SectorCount && written < destination.Length; s++)
        {
            if (targetMask.IsSet(s) && !AppliedRazedMask.IsSet(s))
            {
                destination[written++] = s;
            }
        }

        return written;
    }
}
