using System.Collections.Generic;
using System.Threading;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public sealed partial class StructureObstacleField
{
    // Highest obstacle of every cell decoded so far. Kept after the cell itself is dropped, so aircraft
    // far above the roofs neither decode a cell again nor push out the cells of low aircraft.
    private readonly Dictionary<long, double> _roofZ = new(256);

    /// <summary>
    /// False when nothing at or above <paramref name="lowestZ"/> can touch the cell: it is not in the
    /// catalogue, or it was decoded before and ends lower. The cell itself would give the same answer.
    /// </summary>
    private bool CanReachRoofs(long key, double lowestZ) =>
        _catalog.ContainsKey(key) && !(_roofZ.TryGetValue(key, out double roofZ) && lowestZ > roofZ);

    /// <inheritdoc/>
    public bool MayHitWithin(Vec3 centre, double radius)
    {
        double lowestZ = centre.Z - radius;
        double minEast = centre.X - radius, maxEast = centre.X + radius;
        double minNorth = centre.Y - radius, maxNorth = centre.Y + radius;
        for (int y = CellY(minNorth); y <= CellY(maxNorth); y++)
        {
            for (int x = CellX(minEast); x <= CellX(maxEast); x++)
            {
                if (CanReachRoofs(Key(x, y), lowestZ))
                {
                    return true;
                }
            }
        }

        return _landmarkGrid.Count > 0 && MayHitLandmark(minEast, maxEast, minNorth, maxNorth, lowestZ);
    }

    private bool MayHitLandmark(double minEast, double maxEast, double minNorth, double maxNorth, double lowestZ)
    {
        for (int y = LandmarkGridCoord(minNorth); y <= LandmarkGridCoord(maxNorth); y++)
        {
            for (int x = LandmarkGridCoord(minEast); x <= LandmarkGridCoord(maxEast); x++)
            {
                if (!_landmarkGrid.TryGetValue(Key(x, y), out int[]? indices))
                {
                    continue;
                }

                foreach (int index in indices)
                {
                    LazyLandmarkEntry entry = _lazyLandmarks[index];
                    bool overlaps = entry.MaxEast >= minEast && entry.MinEast <= maxEast
                        && entry.MaxNorth >= minNorth && entry.MinNorth <= maxNorth;
                    if (overlaps && !(Volatile.Read(ref entry.Index) is { } built && lowestZ > built.MaxTopZ))
                    {
                        return true;
                    }
                }
            }
        }

        return false;
    }
}
