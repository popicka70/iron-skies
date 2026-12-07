namespace IronSkies.Game.World;

using IronSkies.FlightModel.World;

// Exclusions indexed in the unre-based simulation grid.
internal sealed class LandmarkPrecincts : IStructureBuildingFilter
{
    private readonly LandmarkPrecinctIndex _index = new();
    public int Count => _index.Count;

    public bool Add((double E, double N)[] ring) => _index.Add(ring);

    public bool Contains(double east, double north) => _index.Contains(east, north);

    public bool ContainsFootprintCentre(float[] points, int outerCount, double east, double north) =>
        _index.ContainsFootprintCentre(points, outerCount, east, north);
}
