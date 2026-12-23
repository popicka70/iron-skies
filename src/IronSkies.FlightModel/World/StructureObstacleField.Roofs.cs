using System.Collections.Generic;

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
}
