using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.World;

// All solids of one decoded structure cell.
public static partial class StructureObstacles
{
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
        var boxes = new List<ObstacleBox>();
        AppendCell(boxes, data, originEast, originNorth, ground, excluded, buildingFilter);
        return boxes.ToArray();
    }

    /// <summary>Adds the solids of one decoded cell to <paramref name="boxes"/> without an array of its own.</summary>
    internal static void AppendCell(List<ObstacleBox> boxes, StructureCell.Data data, double originEast,
        double originNorth, IGroundSurface ground, Func<double, double, bool>? excluded,
        IStructureBuildingFilter? buildingFilter)
    {
        boxes.EnsureCapacity(boxes.Count + data.Records.Length + data.Meshes.Length + 64);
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
            BridgeObstacles.AddCellBridge(boxes, data.X, data.Y, line, originEast, originNorth, ground, excluded);
        }
    }
}
