using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Classification flags on an <see cref="ObstacleBox"/> (spec 0022 D2.1).
/// </summary>
[Flags]
public enum ObstacleBoxFlags : byte
{
    /// <summary>Untagged or non-destructible solid obstacle.</summary>
    None = 0,

    /// <summary>Box belongs to a destructible generic building or landmark.</summary>
    Destructible = 1 << 0,

    /// <summary>Box belongs to a named landmark (<c>landmarks.json</c> key space).</summary>
    Landmark = 1 << 1,

    /// <summary>
    /// Box belongs to a bridge or dam (<c>bridge_*</c>, <c>dam</c>, or cell bridge line),
    /// deferred to Phase 7 and skipped completely by damage resolution in v1.
    /// </summary>
    DeferredBridgeOrDam = 1 << 2,

    /// <summary>
    /// Elevated upper part of a multi-box landmark (church spire slice or upper lattice
    /// tower shaft/mast) whose base sits above ground; disappears when Gutted or Rubble.
    /// </summary>
    UpperPart = 1 << 3,
}

/// <summary>
/// One oriented box obstacle in theatre-local ENU metres (east, north, up). The
/// long axis runs along <see cref="Yaw"/> (radians from east, counter-clockwise);
/// <see cref="BaseZ"/>, <see cref="EaveZ"/> and <see cref="TopZ"/> are absolute heights.
/// Built from the same numbers the renderer uses (spec 0009 step 15, spec 0022 D2.1).
/// </summary>
public readonly struct ObstacleBox
{
    public readonly double CentreEast;
    public readonly double CentreNorth;
    public readonly double Yaw;
    public readonly double HalfLength;
    public readonly double HalfWidth;
    public readonly double BaseZ;
    public readonly double TopZ;
    public readonly double EaveZ;
    public readonly ulong BuildingId;
    public readonly byte Archetype;
    public readonly ObstacleBoxFlags Flags;

    public ObstacleBox(double centreEast, double centreNorth, double yaw, double halfLength,
        double halfWidth, double baseZ, double topZ)
        : this(centreEast, centreNorth, yaw, halfLength, halfWidth, baseZ, topZ,
            0UL, topZ, DestructionConfig.UnknownArchetypeIndex, ObstacleBoxFlags.None)
    {
    }

    public ObstacleBox(double centreEast, double centreNorth, double yaw, double halfLength,
        double halfWidth, double baseZ, double topZ, ulong buildingId, double eaveZ,
        byte archetype, ObstacleBoxFlags flags = ObstacleBoxFlags.Destructible)
    {
        CentreEast = centreEast;
        CentreNorth = centreNorth;
        Yaw = yaw;
        HalfLength = halfLength <= 0.0 ? 0.0 : halfLength;
        HalfWidth = halfWidth <= 0.0 ? 0.0 : halfWidth;
        BaseZ = baseZ;
        TopZ = topZ;
        EaveZ = eaveZ;
        BuildingId = buildingId;
        Archetype = archetype;
        Flags = flags;
    }

    public bool IsDestructible =>
        (Flags & ObstacleBoxFlags.Destructible) != 0
        && (Flags & ObstacleBoxFlags.DeferredBridgeOrDam) == 0;

    public bool IsLandmark => (Flags & ObstacleBoxFlags.Landmark) != 0;

    public bool IsDeferredBridgeOrDam => (Flags & ObstacleBoxFlags.DeferredBridgeOrDam) != 0;

    public bool IsUpperPart => (Flags & ObstacleBoxFlags.UpperPart) != 0;

    public double Cos => DeterministicMath.Cos(Yaw);
    public double Sin => DeterministicMath.Sin(Yaw);

    /// <summary>
    /// Effective solid top elevation for collision queries given the building's current
    /// <see cref="DamageStage"/> and archetype rubble height from <c>destruction.json</c>
    /// (spec 0022 D2.1, research §3.4).
    /// </summary>
    public double EffectiveTopZ(DamageStage stage, double rubbleHeightM)
    {
        if (stage <= DamageStage.Light || IsDeferredBridgeOrDam)
        {
            return TopZ;
        }

        if (IsUpperPart)
        {
            return BaseZ;
        }

        if (stage == DamageStage.Gutted)
        {
            double gutted = BaseZ + (EaveZ - BaseZ) * 0.85;
            if (gutted <= BaseZ)
            {
                return BaseZ;
            }

            return gutted < TopZ ? gutted : TopZ;
        }

        // DamageStage.Rubble
        double rubble = BaseZ + rubbleHeightM;
        if (rubble <= BaseZ)
        {
            return BaseZ;
        }

        return rubble < TopZ ? rubble : TopZ;
    }

    /// <summary>World axis-aligned extent used by the spatial index.</summary>
    public void Bounds(out double minEast, out double minNorth, out double maxEast,
        out double maxNorth)
    {
        double c = DeterministicMath.Abs(Cos);
        double s = DeterministicMath.Abs(Sin);
        double halfEast = HalfLength * c + HalfWidth * s;
        double halfNorth = HalfLength * s + HalfWidth * c;
        minEast = CentreEast - halfEast;
        maxEast = CentreEast + halfEast;
        minNorth = CentreNorth - halfNorth;
        maxNorth = CentreNorth + halfNorth;
    }

    public bool Contains(Vec3 point) => Contains(point, TopZ);

    public bool Contains(Vec3 point, double effectiveTopZ)
    {
        if (!(effectiveTopZ > BaseZ) || point.Z < BaseZ || point.Z > effectiveTopZ)
        {
            return false;
        }

        double de = point.X - CentreEast;
        double dn = point.Y - CentreNorth;
        double along = de * Cos + dn * Sin;
        double across = -de * Sin + dn * Cos;
        return along >= -HalfLength && along <= HalfLength
            && across >= -HalfWidth && across <= HalfWidth;
    }

    /// <summary>
    /// Shortest 3D Euclidean distance from <paramref name="point"/> to this oriented box
    /// (0 when inside or on a face/edge/corner). Uses <see cref="DeterministicMath"/> only.
    /// </summary>
    public double DistanceTo(Vec3 point) => DistanceTo(point, TopZ);

    /// <summary>
    /// Shortest 3D Euclidean distance from <paramref name="point"/> to this oriented box
    /// bounded vertically by <c>[BaseZ, effectiveTopZ]</c>.
    /// </summary>
    public double DistanceTo(Vec3 point, double effectiveTopZ)
    {
        double top = effectiveTopZ > BaseZ ? effectiveTopZ : BaseZ;
        double c = Cos, s = Sin;
        double de = point.X - CentreEast;
        double dn = point.Y - CentreNorth;
        double along = de * c + dn * s;
        double across = -de * s + dn * c;

        double dx = along < -HalfLength
            ? -HalfLength - along
            : (along > HalfLength ? along - HalfLength : 0.0);
        double dy = across < -HalfWidth
            ? -HalfWidth - across
            : (across > HalfWidth ? across - HalfWidth : 0.0);
        double dz = point.Z < BaseZ
            ? BaseZ - point.Z
            : (point.Z > top ? point.Z - top : 0.0);

        if (dx == 0.0 && dy == 0.0 && dz == 0.0)
        {
            return 0.0;
        }

        return DeterministicMath.Sqrt(dx * dx + dy * dy + dz * dz);
    }

    /// <summary>
    /// Shortest physical 3D Euclidean distance from <paramref name="point"/> to this oriented box
    /// when horizontal map coordinates are scaled by <paramref name="horizontalScale"/>
    /// (conformal map units per physical metre) while vertical heights remain in physical metres.
    /// </summary>
    public double DistanceToScaled(Vec3 point, double effectiveTopZ, double horizontalScale)
    {
        if (!(horizontalScale > 0.0) || !double.IsFinite(horizontalScale) || horizontalScale == 1.0)
        {
            return DistanceTo(point, effectiveTopZ);
        }

        double top = effectiveTopZ > BaseZ ? effectiveTopZ : BaseZ;
        double c = Cos, s = Sin;
        double de = point.X - CentreEast;
        double dn = point.Y - CentreNorth;
        double along = de * c + dn * s;
        double across = -de * s + dn * c;

        double invScale = 1.0 / horizontalScale;
        double dx = (along < -HalfLength
            ? -HalfLength - along
            : (along > HalfLength ? along - HalfLength : 0.0)) * invScale;
        double dy = (across < -HalfWidth
            ? -HalfWidth - across
            : (across > HalfWidth ? across - HalfWidth : 0.0)) * invScale;
        double dz = point.Z < BaseZ
            ? BaseZ - point.Z
            : (point.Z > top ? point.Z - top : 0.0);

        if (dx == 0.0 && dy == 0.0 && dz == 0.0)
        {
            return 0.0;
        }

        return DeterministicMath.Sqrt(dx * dx + dy * dy + dz * dz);
    }

    /// <summary>
    /// Slab test in the box's local frame. Returns the smallest segment parameter
    /// in [0, 1] at which the segment enters the box, or false.
    /// </summary>
    public bool SegmentHits(Vec3 from, Vec3 to, out double t) =>
        SegmentHits(from, to, TopZ, out t);

    /// <summary>
    /// Slab test against <c>[BaseZ, effectiveTopZ]</c>. Returns false immediately when
    /// <paramref name="effectiveTopZ"/> is not strictly above <see cref="BaseZ"/>.
    /// </summary>
    public bool SegmentHits(Vec3 from, Vec3 to, double effectiveTopZ, out double t)
    {
        if (!(effectiveTopZ > BaseZ))
        {
            t = 0.0;
            return false;
        }

        double c = Cos, s = Sin;
        double fx = from.X - CentreEast, fy = from.Y - CentreNorth;
        double tx = to.X - CentreEast, ty = to.Y - CentreNorth;

        // Local x (along), y (across), z (up).
        double ax = fx * c + fy * s;
        double ay = -fx * s + fy * c;
        double bx = tx * c + ty * s;
        double by = -tx * s + ty * c;

        double tMin = 0.0, tMax = 1.0;
        if (!Slab(ax, bx, -HalfLength, HalfLength, ref tMin, ref tMax)
            || !Slab(ay, by, -HalfWidth, HalfWidth, ref tMin, ref tMax)
            || !Slab(from.Z, to.Z, BaseZ, effectiveTopZ, ref tMin, ref tMax))
        {
            t = 0.0;
            return false;
        }

        t = tMin;
        return true;
    }

    private static bool Slab(double origin, double end, double min, double max,
        ref double tMin, ref double tMax)
    {
        double d = end - origin;
        if (DeterministicMath.Abs(d) < 1e-12)
        {
            return origin >= min && origin <= max;
        }

        double t0 = (min - origin) / d;
        double t1 = (max - origin) / d;
        if (t0 > t1)
        {
            (t0, t1) = (t1, t0);
        }

        if (t0 > tMin)
        {
            tMin = t0;
        }

        if (t1 < tMax)
        {
            tMax = t1;
        }

        return tMin <= tMax;
    }
}

/// <summary>
/// One candidate returned by a zero-allocation radius/OBB blast query (spec 0022 D2.1/D2.2).
/// </summary>
public readonly struct ObstacleRadiusHit
{
    public readonly ObstacleBox Box;
    public readonly int CellX;
    public readonly int CellY;
    public readonly double LocalEastM;
    public readonly double LocalNorthM;
    public readonly double DistanceM;

    public ObstacleRadiusHit(
        in ObstacleBox box,
        int cellX,
        int cellY,
        double localEastM,
        double localNorthM,
        double distanceM)
    {
        Box = box;
        CellX = cellX;
        CellY = cellY;
        LocalEastM = localEastM;
        LocalNorthM = localNorthM;
        DistanceM = distanceM;
    }
}

/// <summary>
/// Deterministic obstacle query surface. The authoritative server and the client
/// prediction must be fed the same field for the same crash decision.
/// </summary>
public interface IObstacleField
{
    /// <summary>True when the point lies inside any solid obstacle.</summary>
    bool Intersects(Vec3 point);

    /// <summary>
    /// Swept test: true when the segment crosses an obstacle. <paramref name="t"/>
    /// is the entry parameter in [0, 1] of the earliest hit.
    /// </summary>
    bool SegmentHits(Vec3 from, Vec3 to, out double t);
}

/// <summary>
/// Extended obstacle query surface for blast resolution and direct bomb/rocket impact
/// detection (spec 0022 Phase 2). Implemented by both <see cref="ObstacleIndex"/> and
/// <see cref="StructureObstacleField"/>.
/// </summary>
public interface IDestructibleObstacleField : IObstacleField
{
    /// <summary>
    /// Swept test returning both the earliest entry parameter <paramref name="t"/> in [0, 1]
    /// and the struck <paramref name="hitBox"/>.
    /// </summary>
    bool SegmentHitsBox(Vec3 from, Vec3 to, out double t, out ObstacleBox hitBox);

    /// <summary>
    /// Zero-allocation radius query: writes every obstacle box whose shortest 3D OBB distance
    /// to <paramref name="centre"/> is at most <paramref name="maxRadius"/> into
    /// <paramref name="results"/>, returning the count written.
    /// </summary>
    int QueryRadius(Vec3 centre, double maxRadius, Span<ObstacleRadiusHit> results);
}

/// <summary>
/// Destructible obstacle field supporting conformal horizontal map scale adjustment during
/// physical radius queries (spec 0021).
/// </summary>
public interface IScaledDestructibleObstacleField : IDestructibleObstacleField
{
    /// <summary>
    /// Zero-allocation radius query where <paramref name="maxRadius"/> and returned
    /// <see cref="ObstacleRadiusHit.DistanceM"/> values are in physical metres while
    /// <paramref name="centre"/> and stored boxes use horizontal conformal map scale
    /// <paramref name="horizontalScale"/> (map metres per physical metre).
    /// </summary>
    int QueryRadius(Vec3 centre, double maxRadius, double horizontalScale, Span<ObstacleRadiusHit> results);
}

/// <summary>
/// Maps coordinates from a caller's simulation frame (such as globe ECEF or a per-tick
/// local tangent integration frame) into flat theatre-local obstacle space.
/// Implementations must be deterministic and allocation-free.
/// </summary>
public interface IObstacleCoordinateMapper
{
    /// <summary>
    /// Converts <paramref name="callerPoint"/> into theatre-local (east, north, msl) metres
    /// and returns the horizontal conformal map scale <paramref name="horizontalScale"/>
    /// (map metres per physical metre). Returns false outside the supported projection domain.
    /// </summary>
    bool TryToObstacleSpace(Vec3 callerPoint, out Vec3 obstaclePoint, out double horizontalScale);
}

/// <summary>
/// Destructible obstacle field whose caller coordinates live in a different frame from
/// the underlying flat theatre-local boxes (spec 0021).
/// </summary>
public interface IProjectedObstacleField : IDestructibleObstacleField
{
    bool TryToObstacleSpace(Vec3 callerPoint, out Vec3 obstaclePoint, out double horizontalScale);
}

/// <summary>No structures: the default field for tests, training and theatres without bundles.</summary>
public sealed class NoObstacles : IObstacleField
{
    public static readonly NoObstacles Instance = new();

    public bool Intersects(Vec3 point) => false;

    public bool SegmentHits(Vec3 from, Vec3 to, out double t)
    {
        t = 0.0;
        return false;
    }
}

/// <summary>
/// Spatial index over world-space obstacle boxes (uniform grid). One index serves
/// a 2 km cell or the region's landmarks; queries only visit nearby boxes.
/// Mutable query stamps keep <see cref="SegmentHits"/> and <see cref="QueryRadius"/>
/// allocation-free after the index is built. Single-threaded by contract (the simulation tick).
/// </summary>
public sealed class ObstacleIndex : IScaledDestructibleObstacleField
{
    public static readonly ObstacleIndex Empty = new(Array.Empty<ObstacleBox>());

    private readonly ObstacleBox[] _boxes;
    private readonly int[] _start;
    private readonly int[] _items;
    private readonly int[] _stamp;
    private readonly double _cellSize;
    private readonly double _minEast;
    private readonly double _minNorth;
    private readonly double _maxEast;
    private readonly double _maxNorth;
    private readonly int _columns;
    private readonly int _rows;
    private readonly bool _hasExplicitCell;
    private readonly int _cellX;
    private readonly int _cellY;
    private readonly double _originEast;
    private readonly double _originNorth;
    private readonly double _structureCellSizeMeters;
    private int _query;

    public ObstacleIndex(IReadOnlyList<ObstacleBox> boxes, double gridSize = 32.0)
        : this(boxes, gridSize, false, 0, 0, 0.0, 0.0, WorldDestructionState.CellSizeMeters)
    {
    }

    public ObstacleIndex(
        IReadOnlyList<ObstacleBox> boxes,
        double gridSize,
        int cellX,
        int cellY,
        double originEast,
        double originNorth,
        double structureCellSizeMeters = WorldDestructionState.CellSizeMeters)
        : this(boxes, gridSize, true, cellX, cellY, originEast, originNorth, structureCellSizeMeters)
    {
    }

    private ObstacleIndex(
        IReadOnlyList<ObstacleBox> boxes,
        double gridSize,
        bool hasExplicitCell,
        int cellX,
        int cellY,
        double originEast,
        double originNorth,
        double structureCellSizeMeters)
    {
        _hasExplicitCell = hasExplicitCell;
        _cellX = cellX;
        _cellY = cellY;
        _originEast = originEast;
        _originNorth = originNorth;
        _structureCellSizeMeters = structureCellSizeMeters > 0.0
            ? structureCellSizeMeters
            : WorldDestructionState.CellSizeMeters;

        var list = new List<ObstacleBox>(boxes.Count);
        double minEast = double.MaxValue, minNorth = double.MaxValue;
        double maxEast = double.MinValue, maxNorth = double.MinValue;
        double maxTopZ = double.NegativeInfinity;
        for (int i = 0; i < boxes.Count; i++)
        {
            ObstacleBox box = boxes[i];
            if (!(box.TopZ > box.BaseZ))
            {
                continue;
            }

            list.Add(box);
            box.Bounds(out double bMinE, out double bMinN, out double bMaxE, out double bMaxN);
            minEast = DeterministicMath.Min(minEast, bMinE);
            minNorth = DeterministicMath.Min(minNorth, bMinN);
            maxEast = DeterministicMath.Max(maxEast, bMaxE);
            maxNorth = DeterministicMath.Max(maxNorth, bMaxN);
            maxTopZ = DeterministicMath.Max(maxTopZ, box.TopZ);
        }

        _boxes = list.ToArray();
        MaxTopZ = maxTopZ;
        if (_boxes.Length == 0)
        {
            _boxes = Array.Empty<ObstacleBox>();
            _start = new[] { 0 };
            _items = Array.Empty<int>();
            _stamp = Array.Empty<int>();
            return;
        }

        _cellSize = gridSize > 1.0 ? gridSize : 32.0;
        _minEast = minEast;
        _minNorth = minNorth;
        _maxEast = maxEast;
        _maxNorth = maxNorth;
        _columns = System.Math.Max(1, (int)((maxEast - minEast) / _cellSize) + 1);
        _rows = System.Math.Max(1, (int)((maxNorth - minNorth) / _cellSize) + 1);

        var counts = new int[_columns * _rows + 1];
        var bucketOf = new (int X0, int Y0, int X1, int Y1)[_boxes.Length];
        for (int i = 0; i < _boxes.Length; i++)
        {
            ObstacleBox box = _boxes[i];
            box.Bounds(out double bMinE, out double bMinN, out double bMaxE, out double bMaxN);
            int x0 = ClampColumn((int)((bMinE - _minEast) / _cellSize));
            int y0 = ClampRow((int)((bMinN - _minNorth) / _cellSize));
            int x1 = ClampColumn((int)((bMaxE - _minEast) / _cellSize));
            int y1 = ClampRow((int)((bMaxN - _minNorth) / _cellSize));
            bucketOf[i] = (x0, y0, x1, y1);
            for (int y = y0; y <= y1; y++)
            {
                for (int x = x0; x <= x1; x++)
                {
                    counts[y * _columns + x + 1]++;
                }
            }
        }

        for (int i = 0; i < counts.Length - 1; i++)
        {
            counts[i + 1] += counts[i];
        }

        _start = counts;
        _items = new int[_start[^1]];
        var fill = new int[_columns * _rows];
        for (int i = 0; i < _boxes.Length; i++)
        {
            (int x0, int y0, int x1, int y1) = bucketOf[i];
            for (int y = y0; y <= y1; y++)
            {
                for (int x = x0; x <= x1; x++)
                {
                    int bucket = y * _columns + x;
                    _items[_start[bucket] + fill[bucket]++] = i;
                }
            }
        }

        _stamp = new int[_boxes.Length];
    }

    public int Count => _boxes.Length;

    /// <summary>
    /// Highest intact <see cref="ObstacleBox.TopZ"/> in this index (<see cref="double.NegativeInfinity"/>
    /// when empty). Allows O(1) vertical early-out for high-altitude flight and airbursts.
    /// </summary>
    public double MaxTopZ { get; }

    public ReadOnlySpan<ObstacleBox> Boxes => _boxes;

    /// <summary>
    /// Optional damage reader for standalone indices (null keeps all intact heights bit-identical).
    /// </summary>
    public IBuildingDamageReader? DamageReader { get; set; }

    public bool Intersects(Vec3 point) => Intersects(point.X, point.Y, point.Z, DamageReader);

    public bool Intersects(double east, double north, double z) =>
        Intersects(east, north, z, DamageReader);

    public bool Intersects(double east, double north, double z, IBuildingDamageReader? damageReader)
    {
        if (_boxes.Length == 0 || z > MaxTopZ)
        {
            return false;
        }

        int x = (int)((east - _minEast) / _cellSize);
        int y = (int)((north - _minNorth) / _cellSize);
        if (x < 0 || y < 0 || x >= _columns || y >= _rows)
        {
            return false;
        }

        var point = new Vec3(east, north, z);
        int bucket = y * _columns + x;
        if (damageReader is null)
        {
            for (int i = _start[bucket]; i < _start[bucket + 1]; i++)
            {
                if (_boxes[_items[i]].Contains(point))
                {
                    return true;
                }
            }

            return false;
        }

        for (int i = _start[bucket]; i < _start[bucket + 1]; i++)
        {
            ref readonly ObstacleBox box = ref _boxes[_items[i]];
            double effectiveTopZ = ResolveEffectiveTopZ(in box, damageReader);
            if (box.Contains(point, effectiveTopZ))
            {
                return true;
            }
        }

        return false;
    }

    public bool SegmentHits(Vec3 from, Vec3 to, out double t) =>
        SegmentHits(from, to, DamageReader, out t);

    public bool SegmentHits(Vec3 from, Vec3 to, IBuildingDamageReader? damageReader, out double t)
    {
        if (_boxes.Length == 0 || (from.Z > MaxTopZ && to.Z > MaxTopZ))
        {
            t = 0.0;
            return false;
        }

        NextQuery();
        double minEast = DeterministicMath.Min(from.X, to.X);
        double maxEast = DeterministicMath.Max(from.X, to.X);
        double minNorth = DeterministicMath.Min(from.Y, to.Y);
        double maxNorth = DeterministicMath.Max(from.Y, to.Y);
        int x0 = ClampColumn((int)((minEast - _minEast) / _cellSize));
        int y0 = ClampRow((int)((minNorth - _minNorth) / _cellSize));
        int x1 = ClampColumn((int)((maxEast - _minEast) / _cellSize));
        int y1 = ClampRow((int)((maxNorth - _minNorth) / _cellSize));

        bool hit = false;
        double best = double.MaxValue;
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                int bucket = y * _columns + x;
                for (int i = _start[bucket]; i < _start[bucket + 1]; i++)
                {
                    int index = _items[i];
                    if (_stamp[index] == _query)
                    {
                        continue;
                    }

                    _stamp[index] = _query;
                    ref readonly ObstacleBox box = ref _boxes[index];
                    bool boxHit = damageReader is null
                        ? box.SegmentHits(from, to, out double candidate)
                        : box.SegmentHits(from, to, ResolveEffectiveTopZ(in box, damageReader), out candidate);
                    if (boxHit && candidate < best)
                    {
                        best = candidate;
                        hit = true;
                    }
                }
            }
        }

        t = hit ? best : 0.0;
        return hit;
    }

    public bool SegmentHitsBox(Vec3 from, Vec3 to, out double t, out ObstacleBox hitBox) =>
        SegmentHitsBox(from, to, DamageReader, out t, out hitBox);

    public bool SegmentHitsBox(
        Vec3 from,
        Vec3 to,
        IBuildingDamageReader? damageReader,
        out double t,
        out ObstacleBox hitBox)
    {
        if (_boxes.Length == 0 || (from.Z > MaxTopZ && to.Z > MaxTopZ))
        {
            t = 0.0;
            hitBox = default;
            return false;
        }

        NextQuery();
        double minEast = DeterministicMath.Min(from.X, to.X);
        double maxEast = DeterministicMath.Max(from.X, to.X);
        double minNorth = DeterministicMath.Min(from.Y, to.Y);
        double maxNorth = DeterministicMath.Max(from.Y, to.Y);
        int x0 = ClampColumn((int)((minEast - _minEast) / _cellSize));
        int y0 = ClampRow((int)((minNorth - _minNorth) / _cellSize));
        int x1 = ClampColumn((int)((maxEast - _minEast) / _cellSize));
        int y1 = ClampRow((int)((maxNorth - _minNorth) / _cellSize));

        bool hit = false;
        double best = double.MaxValue;
        int bestIndex = -1;
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                int bucket = y * _columns + x;
                for (int i = _start[bucket]; i < _start[bucket + 1]; i++)
                {
                    int index = _items[i];
                    if (_stamp[index] == _query)
                    {
                        continue;
                    }

                    _stamp[index] = _query;
                    ref readonly ObstacleBox box = ref _boxes[index];
                    bool boxHit = damageReader is null
                        ? box.SegmentHits(from, to, out double candidate)
                        : box.SegmentHits(from, to, ResolveEffectiveTopZ(in box, damageReader), out candidate);
                    if (boxHit && candidate < best)
                    {
                        best = candidate;
                        bestIndex = index;
                        hit = true;
                    }
                }
            }
        }

        t = hit ? best : 0.0;
        hitBox = hit ? _boxes[bestIndex] : default;
        return hit;
    }

    public int QueryRadius(Vec3 centre, double maxRadius, Span<ObstacleRadiusHit> results) =>
        QueryRadius(centre, maxRadius, 1.0, results, DamageReader);

    public int QueryRadius(
        Vec3 centre,
        double maxRadius,
        double horizontalScale,
        Span<ObstacleRadiusHit> results) =>
        QueryRadius(centre, maxRadius, horizontalScale, results, DamageReader);

    /// <summary>
    /// Zero-allocation radius/OBB query: writes every box whose shortest 3D OBB distance to
    /// <paramref name="centre"/> is at most <paramref name="maxRadius"/> into
    /// <paramref name="results"/>, deduplicated per box via internal query stamps.
    /// </summary>
    public int QueryRadius(
        Vec3 centre,
        double maxRadius,
        Span<ObstacleRadiusHit> results,
        IBuildingDamageReader? damageReader) =>
        QueryRadius(centre, maxRadius, 1.0, results, damageReader);

    public int QueryRadius(
        Vec3 centre,
        double maxRadius,
        double horizontalScale,
        Span<ObstacleRadiusHit> results,
        IBuildingDamageReader? damageReader)
    {
        if (_boxes.Length == 0 || results.Length == 0 || !double.IsFinite(maxRadius) || maxRadius < 0.0
            || !double.IsFinite(horizontalScale) || !(horizontalScale > 0.0))
        {
            return 0;
        }

        double searchRadius = horizontalScale > 1.0 ? maxRadius * horizontalScale : maxRadius;
        if (centre.X + searchRadius < _minEast || centre.X - searchRadius > _maxEast
            || centre.Y + searchRadius < _minNorth || centre.Y - searchRadius > _maxNorth
            || centre.Z - maxRadius > MaxTopZ)
        {
            return 0;
        }

        NextQuery();
        int x0 = ClampColumn((int)DeterministicMath.Floor((centre.X - searchRadius - _minEast) / _cellSize));
        int y0 = ClampRow((int)DeterministicMath.Floor((centre.Y - searchRadius - _minNorth) / _cellSize));
        int x1 = ClampColumn((int)DeterministicMath.Floor((centre.X + searchRadius - _minEast) / _cellSize));
        int y1 = ClampRow((int)DeterministicMath.Floor((centre.Y + searchRadius - _minNorth) / _cellSize));

        int written = 0;
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                int bucket = y * _columns + x;
                for (int i = _start[bucket]; i < _start[bucket + 1]; i++)
                {
                    int index = _items[i];
                    if (_stamp[index] == _query)
                    {
                        continue;
                    }

                    _stamp[index] = _query;
                    ref readonly ObstacleBox box = ref _boxes[index];
                    double effectiveTopZ = damageReader is null
                        ? box.TopZ
                        : ResolveEffectiveTopZ(in box, damageReader);
                    if (!(effectiveTopZ > box.BaseZ))
                    {
                        continue;
                    }

                    double dist = horizontalScale == 1.0
                        ? box.DistanceTo(centre, effectiveTopZ)
                        : box.DistanceToScaled(centre, effectiveTopZ, horizontalScale);
                    if (dist <= maxRadius)
                    {
                        ResolveCellCoords(in box, out int cx, out int cy, out double localE, out double localN);
                        results[written++] = new ObstacleRadiusHit(in box, cx, cy, localE, localN, dist);
                        if (written == results.Length)
                        {
                            return written;
                        }
                    }
                }
            }
        }

        return written;
    }

    private double ResolveEffectiveTopZ(in ObstacleBox box, IBuildingDamageReader damageReader)
    {
        if (!box.IsDestructible)
        {
            return box.TopZ;
        }

        BuildingDamageFlags flags;
        if (box.IsLandmark)
        {
            flags = damageReader.GetLandmarkFlags(box.BuildingId);
        }
        else
        {
            ResolveCellCoords(in box, out int cx, out int cy, out double localE, out double localN);
            flags = damageReader.GetBuildingFlags(cx, cy, box.BuildingId, localE, localN);
        }

        if (flags.Stage <= DamageStage.Light)
        {
            return box.TopZ;
        }

        double rubbleHeightM = flags.Stage == DamageStage.Rubble
            ? damageReader.GetRubbleHeightM(box.Archetype)
            : 0.0;
        return box.EffectiveTopZ(flags.Stage, rubbleHeightM);
    }

    private void ResolveCellCoords(
        in ObstacleBox box,
        out int cellX,
        out int cellY,
        out double localEast,
        out double localNorth)
    {
        if (box.IsLandmark)
        {
            cellX = 0;
            cellY = 0;
            localEast = 0.0;
            localNorth = 0.0;
            return;
        }

        if (_hasExplicitCell)
        {
            cellX = _cellX;
            cellY = _cellY;
            localEast = box.CentreEast - _originEast;
            localNorth = box.CentreNorth - _originNorth;
            return;
        }

        cellX = (int)DeterministicMath.Floor(box.CentreEast / _structureCellSizeMeters);
        cellY = (int)DeterministicMath.Floor(box.CentreNorth / _structureCellSizeMeters);
        localEast = box.CentreEast - cellX * _structureCellSizeMeters;
        localNorth = box.CentreNorth - cellY * _structureCellSizeMeters;
    }

    private void NextQuery()
    {
        _query++;
        if (_query != int.MaxValue)
        {
            return;
        }

        Array.Clear(_stamp);
        _query = 1;
    }

    private int ClampColumn(int x) => x < 0 ? 0 : x >= _columns ? _columns - 1 : x;

    private int ClampRow(int y) => y < 0 ? 0 : y >= _rows ? _rows - 1 : y;
}

/// <summary>
/// Optional building exclusions shared with the renderer; does not affect bridges or landmark recipes.
/// </summary>
public interface IStructureBuildingFilter
{
    bool Contains(double east, double north);
    bool ContainsFootprintCentre(float[] points, int outerCount, double east, double north);
}

/// <summary>
/// Builds obstacle boxes from decoded cell data and landmark recipes, using the
/// renderer's numbers (spec 0009 step 15, architecture "Gameplay hooks").
/// </summary>
public static class StructureObstacles
{
    /// <summary>Roof apex above the eave, matching StructureKit.RoofHeight.</summary>
    public static double RoofApex(StructureCell.Roof roof, double length, double width,
        int pitchDegrees)
    {
        double angle = DeterministicMath.Clamp(pitchDegrees, 0.0, 80.0)
            * DeterministicMath.DegToRad;
        double tan = DeterministicMath.Sin(angle) / DeterministicMath.Cos(angle);
        return roof switch
        {
            StructureCell.Roof.Flat => 0.0,
            StructureCell.Roof.Gable or StructureCell.Roof.Hip or StructureCell.Roof.HalfHip =>
                DeterministicMath.Min(width * 0.5 * tan,
                    DeterministicMath.Min(width * 0.9, 14.0)),
            StructureCell.Roof.Mansard =>
                DeterministicMath.Min(width * 0.5 * tan * 0.85, 9.0),
            StructureCell.Roof.Pyramid =>
                DeterministicMath.Min(DeterministicMath.Min(length, width) * 0.5 * tan, 12.0),
            StructureCell.Roof.Spire =>
                DeterministicMath.Clamp(DeterministicMath.Max(length, width) * 2.4,
                    6.0, 60.0),
            StructureCell.Roof.Shed => DeterministicMath.Min(width * tan, width * 0.4),
            StructureCell.Roof.Sawtooth =>
                DeterministicMath.Min(length * 0.25 * tan, 4.0),
            StructureCell.Roof.Barrel => DeterministicMath.Min(width * 0.32, 14.0),
            _ => 0.0,
        };
    }

    /// <summary>
    /// All solids for one decoded cell in world coordinates. Ground is sampled from
    /// the same surface the renderer drapes with; <paramref name="excluded"/> mirrors
    /// the streamer's airfield clear-zone filter.
    /// </summary>
    public static ObstacleBox[] FromCell(StructureCell.Data data, double originEast,
        double originNorth, IGroundSurface ground, Func<double, double, bool>? excluded = null) =>
        FromCell(data, originEast, originNorth, ground, excluded, null);

    internal static ObstacleBox[] FromCell(StructureCell.Data data, double originEast,
        double originNorth, IGroundSurface ground, Func<double, double, bool>? excluded,
        IStructureBuildingFilter? buildingFilter)
    {
        var boxes = new List<ObstacleBox>(data.Records.Length + data.Meshes.Length + 64);
        foreach (StructureCell.Record record in data.Records)
        {
            AddRecord(boxes, record, originEast, originNorth, ground, excluded, buildingFilter);
        }

        foreach (StructureCell.Mesh mesh in data.Meshes)
        {
            AddMesh(boxes, mesh, originEast, originNorth, ground, excluded, buildingFilter);
        }

        foreach (StructureCell.Line line in data.Lines)
        {
            AddLine(boxes, line, originEast, originNorth, ground, excluded);
        }

        return boxes.ToArray();
    }

    private static void AddRecord(List<ObstacleBox> boxes, in StructureCell.Record record,
        double originEast, double originNorth, IGroundSurface ground,
        Func<double, double, bool>? excluded, IStructureBuildingFilter? buildingFilter)
    {
        if (!(record.Length > 0.1) || !(record.Width > 0.1) || record.Eave <= 0.0)
        {
            return;
        }

        double east = originEast + record.East;
        double north = originNorth + record.North;
        if (excluded?.Invoke(east, north) == true || buildingFilter?.Contains(east, north) == true)
        {
            return;
        }

        double c = DeterministicMath.Cos(record.Yaw);
        double s = DeterministicMath.Sin(record.Yaw);
        double hl = record.Length * 0.5, hw = record.Width * 0.5;
        double minGround = double.MaxValue, maxGround = double.MinValue;
        for (int k = 0; k < 4; k++)
        {
            double dl = (k & 1) == 0 ? -hl : hl;
            double dw = (k & 2) == 0 ? -hw : hw;
            double h = ground.HeightAt(east + dl * c - dw * s, north + dl * s + dw * c);
            minGround = DeterministicMath.Min(minGround, h);
            maxGround = DeterministicMath.Max(maxGround, h);
        }

        double eaveZ = maxGround + record.Eave;
        double top = eaveZ + RoofApex(record.Roof, record.Length, record.Width, record.Pitch);
        ulong buildingId = StructureIdentity.CanonicalId(in record);
        boxes.Add(new ObstacleBox(east, north, record.Yaw, hl, hw, minGround - 0.4, top,
            buildingId, eaveZ, record.Archetype, ObstacleBoxFlags.Destructible));
    }

    /// <summary>Extruded footprints become their 2D hull's minimum-area rectangle × height.</summary>
    private static void AddMesh(List<ObstacleBox> boxes, StructureCell.Mesh mesh,
        double originEast, double originNorth, IGroundSurface ground,
        Func<double, double, bool>? excluded, IStructureBuildingFilter? buildingFilter)
    {
        int outer = mesh.RingSizes.Length > 0 ? mesh.RingSizes[0] : mesh.Points.Length / 2;
        if (outer < 3
            || buildingFilter?.ContainsFootprintCentre(mesh.Points, outer, originEast, originNorth) == true)
        {
            return;
        }

        var points = new (double East, double North)[outer];
        double minGround = double.MaxValue, maxGround = double.MinValue;
        double sumEast = 0.0, sumNorth = 0.0;
        for (int i = 0; i < outer; i++)
        {
            double east = originEast + mesh.Points[i * 2];
            double north = originNorth + mesh.Points[i * 2 + 1];
            points[i] = (east, north);
            sumEast += east;
            sumNorth += north;
            double h = ground.HeightAt(east, north);
            minGround = DeterministicMath.Min(minGround, h);
            maxGround = DeterministicMath.Max(maxGround, h);
        }

        if (excluded is not null && excluded(sumEast / outer, sumNorth / outer))
        {
            return;
        }

        if (!MinAreaRectangle(points, out double centreEast, out double centreNorth,
                out double ux, out double uy, out double length, out double width))
        {
            return;
        }

        double yaw = DeterministicMath.Atan2(uy, ux);
        double top = maxGround + mesh.Eave;
        ulong buildingId = StructureIdentity.CanonicalId(mesh);
        boxes.Add(new ObstacleBox(centreEast, centreNorth, yaw, length * 0.5,
            width * 0.5, minGround - 0.4, top,
            buildingId, top, mesh.Archetype, ObstacleBoxFlags.Destructible));
    }

    private static void AddLine(List<ObstacleBox> boxes, StructureCell.Line line,
        double originEast, double originNorth, IGroundSurface ground,
        Func<double, double, bool>? excluded)
    {
        if ((line.Flags & StructureCell.LineBridge) == 0
            || line.Bridge == StructureCell.Bridge.None || line.Points.Length < 4)
        {
            return;
        }

        if (excluded is not null)
        {
            for (int i = 0; i < line.Points.Length; i += 2)
            {
                if (excluded(originEast + line.Points[i], originNorth + line.Points[i + 1]))
                {
                    return;
                }
            }
        }

        var samples = Densify(line, originEast, originNorth, 8.0);
        if (samples.Count < 2)
        {
            return;
        }

        double length = samples[^1].Along;
        if (length < 0.1)
        {
            return;
        }

        double lift = NetworkLift(line.Kind);
        double startY = ground.HeightAt(samples[0].East, samples[0].North) + lift;
        double endY = ground.HeightAt(samples[^1].East, samples[^1].North) + lift;
        var groundAt = new double[samples.Count];
        double raise = 0.0;
        for (int i = 0; i < samples.Count; i++)
        {
            groundAt[i] = ground.HeightAt(samples[i].East, samples[i].North);
            double deck = startY + (endY - startY) * samples[i].Along / length;
            raise = DeterministicMath.Max(raise, groundAt[i] + 1.0 - deck);
        }

        for (int i = 0; i < samples.Count; i++)
        {
            Sample sample = samples[i];
            sample.Y = startY + (endY - startY) * sample.Along / length
                + raise * DeterministicMath.Sin(DeterministicMath.Pi * sample.Along / length);
            samples[i] = sample;
        }

        bool masonry = line.Bridge is StructureCell.Bridge.StoneArch
            or StructureCell.Bridge.Viaduct;
        double half = line.Width * 0.5 + (line.IsRail ? 0.8 : 0.7);
        double rendererThickness = line.Bridge switch
        {
            StructureCell.Bridge.StoneArch => 0.9,
            StructureCell.Bridge.Viaduct => 1.0,
            StructureCell.Bridge.Truss => 1.0,
            _ => 1.7,
        };
        double obstacleThickness = DeterministicMath.Max(1.5, rendererThickness);

        for (int i = 0; i < samples.Count - 1; i++)
        {
            Sample a = samples[i], b = samples[i + 1];
            double dx = b.East - a.East, dy = b.North - a.North;
            double segment = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (segment < 0.05)
            {
                continue;
            }

            double yaw = DeterministicMath.Atan2(dy, dx);
            double top = DeterministicMath.Max(a.Y, b.Y);
            boxes.Add(new ObstacleBox((a.East + b.East) * 0.5, (a.North + b.North) * 0.5,
                yaw, segment * 0.5, half, top - obstacleThickness, top,
                0UL, top, DestructionConfig.UnknownArchetypeIndex, ObstacleBoxFlags.DeferredBridgeOrDam));
        }

        // Piers the renderer actually draws (top at least 0.4 m above the ground).
        double spanTarget = line.Bridge switch
        {
            StructureCell.Bridge.StoneArch => 14.0,
            StructureCell.Bridge.Viaduct => 20.0,
            StructureCell.Bridge.Truss => 50.0,
            StructureCell.Bridge.Bascule => 30.0,
            _ => 25.0,
        };
        int spans = System.Math.Max(1, (int)System.Math.Round(length / spanTarget));
        double pierAlong = line.Bridge switch
        {
            StructureCell.Bridge.Viaduct => 3.0,
            StructureCell.Bridge.StoneArch => 2.4,
            _ => 2.2,
        };
        for (int j = 0; j <= spans; j++)
        {
            double at = DeterministicMath.Clamp(length * j / spans, 1.5, length - 1.5);
            Sample p = At(samples, at);
            double groundY = ground.HeightAt(p.East, p.North);
            double top = p.Y - rendererThickness;
            if (top - groundY < 0.4)
            {
                continue;
            }

            (double dx, double dy) = Direction(samples, at);
            double alongSize = j == 0 || j == spans ? 3.0 : pierAlong;
            boxes.Add(new ObstacleBox(p.East, p.North, DeterministicMath.Atan2(dy, dx),
                alongSize * 0.5, half + 0.4, groundY - 2.0, top,
                0UL, top, DestructionConfig.UnknownArchetypeIndex, ObstacleBoxFlags.DeferredBridgeOrDam));
        }
    }

    internal struct Sample
    {
        public readonly double East;
        public readonly double North;
        public readonly double Along;
        public double Y;

        public Sample(double east, double north, double along, double y = 0.0)
        {
            East = east;
            North = north;
            Along = along;
            Y = y;
        }
    }

    internal static List<Sample> Densify(StructureCell.Line line, double originEast,
        double originNorth, double step)
    {
        var samples = new List<Sample>();
        int count = line.Points.Length / 2;
        double along = 0.0;
        for (int i = 0; i < count - 1; i++)
        {
            double e0 = originEast + line.Points[i * 2];
            double n0 = originNorth + line.Points[i * 2 + 1];
            double e1 = originEast + line.Points[i * 2 + 2];
            double n1 = originNorth + line.Points[i * 2 + 3];
            double dx = e1 - e0, dy = n1 - n0;
            double length = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (length < 0.05)
            {
                continue;
            }

            int steps = System.Math.Clamp((int)System.Math.Ceiling(length / step), 1, 200);
            for (int k = samples.Count == 0 ? 0 : 1; k <= steps; k++)
            {
                double t = (double)k / steps;
                samples.Add(new Sample(e0 + dx * t, n0 + dy * t, along + length * t));
            }

            along += length;
        }

        return samples;
    }

    internal static Sample At(List<Sample> samples, double along)
    {
        for (int i = 0; i < samples.Count - 1; i++)
        {
            if (along <= samples[i + 1].Along)
            {
                double span = DeterministicMath.Max(samples[i + 1].Along - samples[i].Along, 1e-6);
                double t = DeterministicMath.Clamp(
                    (along - samples[i].Along) / span, 0.0, 1.0);
                return new Sample(
                    samples[i].East + (samples[i + 1].East - samples[i].East) * t,
                    samples[i].North + (samples[i + 1].North - samples[i].North) * t,
                    along,
                    samples[i].Y + (samples[i + 1].Y - samples[i].Y) * t);
            }
        }

        return samples[^1];
    }

    internal static (double X, double Y) Direction(List<Sample> samples, double along)
    {
        Sample a = At(samples, DeterministicMath.Max(along - 1.0, 0.0));
        Sample b = At(samples, DeterministicMath.Min(along + 1.0, samples[^1].Along));
        double x = b.East - a.East, y = b.North - a.North;
        double length = DeterministicMath.Sqrt(x * x + y * y);
        return length < 1e-6 ? (1.0, 0.0) : (x / length, y / length);
    }

    private static double NetworkLift(StructureCell.LineKind kind) => kind switch
    {
        StructureCell.LineKind.Primary => 0.55,
        StructureCell.LineKind.Secondary => 0.52,
        StructureCell.LineKind.Tertiary => 0.49,
        StructureCell.LineKind.Minor => 0.46,
        StructureCell.LineKind.Lane => 0.43,
        StructureCell.LineKind.Rail => 0.60,
        _ => 0.57,
    };

    /// <summary>Minimum-area rectangle over all edge directions of the point set.</summary>
    internal static bool MinAreaRectangle((double East, double North)[] points,
        out double centreEast, out double centreNorth, out double ux, out double uy,
        out double length, out double width)
    {
        centreEast = 0.0;
        centreNorth = 0.0;
        ux = 1.0;
        uy = 0.0;
        length = 0.0;
        width = 0.0;
        if (points.Length < 3)
        {
            return false;
        }

        double sumEast = 0.0, sumNorth = 0.0;
        for (int i = 0; i < points.Length; i++)
        {
            sumEast += points[i].East;
            sumNorth += points[i].North;
        }

        centreEast = sumEast / points.Length;
        centreNorth = sumNorth / points.Length;
        double bestArea = double.MaxValue;
        bool found = false;
        for (int i = 0; i < points.Length; i++)
        {
            double ex = points[(i + 1) % points.Length].East - points[i].East;
            double ey = points[(i + 1) % points.Length].North - points[i].North;
            double edge = DeterministicMath.Sqrt(ex * ex + ey * ey);
            if (edge < 1e-6)
            {
                continue;
            }

            double vx = ex / edge, vy = ey / edge;
            double nx = -vy, ny = vx;
            double minU = double.MaxValue, maxU = double.MinValue;
            double minV = double.MaxValue, maxV = double.MinValue;
            for (int k = 0; k < points.Length; k++)
            {
                double du = points[k].East * vx + points[k].North * vy;
                double dv = points[k].East * nx + points[k].North * ny;
                minU = DeterministicMath.Min(minU, du);
                maxU = DeterministicMath.Max(maxU, du);
                minV = DeterministicMath.Min(minV, dv);
                maxV = DeterministicMath.Max(maxV, dv);
            }

            double candidateLength = maxU - minU;
            double candidateWidth = maxV - minV;
            double area = candidateLength * candidateWidth;
            if (area >= bestArea)
            {
                continue;
            }

            bestArea = area;
            ux = vx;
            uy = vy;
            length = candidateLength;
            width = candidateWidth;
            double cu = (minU + maxU) * 0.5;
            double cv = (minV + maxV) * 0.5;
            centreEast = vx * cu + nx * cv;
            centreNorth = vy * cu + ny * cv;
            found = true;
        }

        if (!found)
        {
            return false;
        }

        if (width > length)
        {
            (ux, uy) = (-uy, ux);
            (length, width) = (width, length);
        }

        return true;
    }
}
