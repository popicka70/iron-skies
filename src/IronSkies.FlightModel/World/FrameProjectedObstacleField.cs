using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Frame-aware <see cref="IDestructibleObstacleField"/> adapter that projects caller
/// coordinates (e.g., WGS84 ECEF or a per-tick local tangent integration frame) into the
/// underlying flat theatre-local UTM + orthometric MSL obstacle field using
/// <see cref="IObstacleCoordinateMapper"/> (spec 0021).
/// </summary>
public sealed class FrameProjectedObstacleField : IProjectedObstacleField
{
    private readonly IDestructibleObstacleField _inner;
    private readonly IObstacleCoordinateMapper _mapper;

    public FrameProjectedObstacleField(
        IDestructibleObstacleField inner,
        IObstacleCoordinateMapper mapper)
    {
        ArgumentNullException.ThrowIfNull(inner);
        ArgumentNullException.ThrowIfNull(mapper);
        _inner = inner;
        _mapper = mapper;
    }

    public IDestructibleObstacleField Inner => _inner;

    /// <summary>Total synchronous obstacle-cell decodes executed on cache misses by the wrapped field.</summary>
    public long SyncCellLoadCount => _inner is StructureObstacleField obstacleField
        ? obstacleField.SyncCellLoadCount
        : 0;

    /// <summary>Cumulative milliseconds spent inside synchronous cell decodes by the wrapped field.</summary>
    public double SyncCellLoadTotalMs => _inner is StructureObstacleField obstacleField
        ? obstacleField.SyncCellLoadTotalMs
        : 0.0;

    public bool TryToObstacleSpace(
        Vec3 callerPoint,
        out Vec3 obstaclePoint,
        out double horizontalScale) =>
        _mapper.TryToObstacleSpace(callerPoint, out obstaclePoint, out horizontalScale);

    /// <summary>
    /// Prewarms structure cells around <paramref name="callerPoint"/> in the caller's frame
    /// when the underlying field is a <see cref="StructureObstacleField"/>, scaling the
    /// horizontal search radius by the local conformal map scale.
    /// </summary>
    public void Prewarm(Vec3 callerPoint, double radiusMeters)
    {
        if (!double.IsFinite(radiusMeters) || radiusMeters < 0.0
            || _inner is not StructureObstacleField field
            || !_mapper.TryToObstacleSpace(callerPoint, out Vec3 obstaclePoint, out double scale)
            || !double.IsFinite(scale)
            || !(scale > 0.0))
        {
            return;
        }

        double scaledRadius = scale > 1.0 ? radiusMeters * scale : radiusMeters;
        field.Prewarm(obstaclePoint.X, obstaclePoint.Y, scaledRadius);
    }

    /// <summary>
    /// Enqueues background prewarm of structure cells around <paramref name="callerPoint"/>
    /// in the caller's frame when the underlying field is a <see cref="StructureObstacleField"/>.
    /// Cells whose rooftops end below <paramref name="lowestZ"/> (metres MSL in obstacle space)
    /// are skipped without I/O (ADR-0066 Pillar 1).
    /// </summary>
    public void QueuePrewarm(Vec3 callerPoint, double radiusMeters, double lowestZ = double.MinValue)
    {
        if (!double.IsFinite(radiusMeters) || radiusMeters < 0.0
            || _inner is not StructureObstacleField field
            || !_mapper.TryToObstacleSpace(callerPoint, out Vec3 obstaclePoint, out double scale)
            || !double.IsFinite(scale)
            || !(scale > 0.0))
        {
            return;
        }

        double scaledRadius = scale > 1.0
            ? System.Math.Min(radiusMeters * scale, System.Math.Max(5000.0, radiusMeters))
            : radiusMeters;
        field.QueuePrewarm(obstaclePoint.X, obstaclePoint.Y, scaledRadius, lowestZ);
    }

    /// <summary>
    /// Enqueues background prewarm around <paramref name="callerPoint"/>, automatically deriving
    /// <c>lowestZ</c> from the projected obstacle-space elevation minus <paramref name="verticalMarginMeters"/>
    /// so high-altitude aircraft never queue rooftop obstacle cells.
    /// </summary>
    public void QueuePrewarmAtCallerAltitude(
        Vec3 callerPoint, double radiusMeters, double verticalMarginMeters = 50.0)
    {
        if (!double.IsFinite(radiusMeters) || radiusMeters < 0.0
            || _inner is not StructureObstacleField field
            || !_mapper.TryToObstacleSpace(callerPoint, out Vec3 obstaclePoint, out double scale)
            || !double.IsFinite(scale)
            || !(scale > 0.0))
        {
            return;
        }

        double scaledRadius = scale > 1.0
            ? System.Math.Min(radiusMeters * scale, System.Math.Max(5000.0, radiusMeters))
            : radiusMeters;
        double lowestZ = double.IsFinite(obstaclePoint.Z) && double.IsFinite(verticalMarginMeters)
            ? obstaclePoint.Z - DeterministicMath.Max(0.0, verticalMarginMeters)
            : double.MinValue;
        field.QueuePrewarm(obstaclePoint.X, obstaclePoint.Y, scaledRadius, lowestZ);
    }

    /// <summary>
    /// Adopts any completed background-prewarmed cells into the underlying
    /// <see cref="StructureObstacleField"/> LRU.
    /// </summary>
    public void DrainPrewarmed()
    {
        if (_inner is StructureObstacleField field)
        {
            field.DrainPrewarmed();
        }
    }

    public bool Intersects(Vec3 point)
    {
        if (!_mapper.TryToObstacleSpace(point, out Vec3 obstaclePoint, out _))
        {
            return false;
        }

        return _inner.Intersects(obstaclePoint);
    }

    public bool SegmentHits(Vec3 from, Vec3 to, out double t)
    {
        if (!_mapper.TryToObstacleSpace(from, out Vec3 fromObs, out _)
            || !_mapper.TryToObstacleSpace(to, out Vec3 toObs, out _))
        {
            t = 0.0;
            return false;
        }

        return _inner.SegmentHits(fromObs, toObs, out t);
    }

    public bool MayHitWithin(Vec3 centre, double radius)
    {
        // One conversion instead of two per segment. The margins cover the change of map scale, geoid and
        // earth curvature across an airframe, which are far smaller.
        return !_mapper.TryToObstacleSpace(centre, out Vec3 centreObs, out double scale)
            || !double.IsFinite(scale)
            || _inner.MayHitWithin(centreObs, radius * DeterministicMath.Max(scale, 1.0) * 1.01 + 1.0);
    }

    public bool SegmentHitsBox(Vec3 from, Vec3 to, out double t, out ObstacleBox hitBox)
    {
        if (!_mapper.TryToObstacleSpace(from, out Vec3 fromObs, out _)
            || !_mapper.TryToObstacleSpace(to, out Vec3 toObs, out _))
        {
            t = 0.0;
            hitBox = default;
            return false;
        }

        return _inner.SegmentHitsBox(fromObs, toObs, out t, out hitBox);
    }

    public int QueryRadius(Vec3 centre, double maxRadius, Span<ObstacleRadiusHit> results)
    {
        if (results.Length == 0 || !double.IsFinite(maxRadius) || maxRadius < 0.0)
        {
            return 0;
        }

        if (!_mapper.TryToObstacleSpace(centre, out Vec3 centreObs, out double scale)
            || !double.IsFinite(scale)
            || !(scale > 0.0))
        {
            return 0;
        }

        if (_inner is IScaledDestructibleObstacleField scaled)
        {
            return scaled.QueryRadius(centreObs, maxRadius, scale, results);
        }

        double searchRadius = scale > 1.0 ? maxRadius * scale : maxRadius;
        int rawCount = _inner.QueryRadius(centreObs, searchRadius, results);
        if (scale == 1.0)
        {
            return rawCount;
        }

        int kept = 0;
        for (int i = 0; i < rawCount; i++)
        {
            ObstacleRadiusHit hit = results[i];
            double dist = hit.Box.DistanceToScaled(centreObs, hit.Box.TopZ, scale);
            if (dist <= maxRadius)
            {
                results[kept++] = new ObstacleRadiusHit(
                    in hit.Box,
                    hit.CellX,
                    hit.CellY,
                    hit.LocalEastM,
                    hit.LocalNorthM,
                    dist);
            }
        }

        return kept;
    }
}
