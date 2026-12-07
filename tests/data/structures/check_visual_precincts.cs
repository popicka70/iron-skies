internal static class CheckVisualPrecincts
{
    public static void Main(string[] args)
    {
        var precincts = new LandmarkPrecincts();
        float[] footprint = { -9, -9, 8, -9, 8, 8, -9, 8, 0, 0, 1, 0, 0, 1 };
        byte[] fixture = Convert.FromHexString("00112233445566778899AABBCCDDEEFF");

        byte[] RenderInstances()
        {
            byte[] instances = (byte[])fixture.Clone();
            if (precincts.ContainsFootprintCentre(footprint, 4, -512, 0))
                Array.Clear(instances, 0, 8);
            if (precincts.Contains(-500, 35))
                Array.Clear(instances, 8, 8);
            return instances;
        }

        if (precincts.Contains(0, 0) || !fixture.AsSpan().SequenceEqual(RenderInstances()))
            throw new Exception("Absent precinct changed instance bytes.");

        if (precincts.Add(new[] { (0d, 0d), (1d, 1d), (2d, 2d) }))
            throw new Exception("A zero-area precinct was accepted.");

        if (!precincts.Add(new[]
            {
                (-530d, -12d), (-499d, -12d), (-499d, 10d),
                (-510d, 10d), (-510d, 40d), (-530d, 40d),
            }))
            throw new Exception("The valid concave precinct was rejected.");

        if (!precincts.Contains(-512.1, 26) || !precincts.Contains(-511.9, 26)
            || !precincts.Contains(-502, 0) || precincts.Contains(-502, 26)
            || !Convert.FromHexString("00000000000000008899AABBCCDDEEFF").AsSpan().SequenceEqual(RenderInstances()))
            throw new Exception("Precinct failed to suppress only the contained footprint and tree centres.");

        if (!precincts.Add(new[] { (0d, 0d), (2500d, 0d), (2500d, 45d), (0d, 45d) })
            || !precincts.Contains(1250d, 22d))
            throw new Exception("Multi-kilometre bridge precinct was rejected or missed.");

        if (precincts.Add(new[] { (0d, 0d), (25000d, 0d), (25000d, 100d), (0d, 100d) }))
            throw new Exception("Oversized precinct was accepted.");

        CheckObstacleParity(args[0]);
    }

    private static void CheckObstacleParity(string terrain)
    {
        const double east = 6000, north = -8000;
        var cell = StructureCell.Decode(System.IO.File.ReadAllBytes(
            System.IO.Path.Combine(terrain, "fixture", "structures", "cell.bin")));
        var record = cell.Records[0];
        var mesh = cell.Meshes[0];
        var obbPoint = new IronSkies.FlightModel.Math.Vec3(east + record.East, north + record.North, 4);
        var meshPoint = new IronSkies.FlightModel.Math.Vec3(east + 15, north + 5, 4);
        var bridgePoint = new IronSkies.FlightModel.Math.Vec3(east + 20, north, 0);
        var absent = new LandmarkPrecincts();
        var present = new LandmarkPrecincts();
        if (!present.Add(new[] { (6090d, -7810d), (6110d, -7810d), (6110d, -7790d), (6090d, -7790d) })
            || !present.Add(new[] { (5999d, -8003d), (6031d, -8003d), (6031d, -7989d), (5999d, -7989d) }))
            throw new Exception("Invalid obstacle test precinct.");

        var ground = IronSkies.FlightModel.Aircraft.FlatGround.Instance;
        foreach (var (precincts, expectedVisible) in new[] { (absent, true), (present, false) })
        {
            var field = (expectedVisible
                    ? StructureObstacleField.Discover(terrain, ground)
                    : StructureObstacleField.Discover(terrain, ground, null, precincts))
                ?? throw new Exception("Obstacle fixture failed to load.");
            bool obbVisible = !precincts.Contains(east + record.East, north + record.North);
            bool meshVisible = !precincts.ContainsFootprintCentre(mesh.Points, mesh.RingSizes[0], east, north);
            if (obbVisible != expectedVisible || field.Intersects(obbPoint) != obbVisible
                || meshVisible != expectedVisible || field.Intersects(meshPoint) != meshVisible)
                throw new Exception("Visual and obstacle building exclusions disagree.");
            if (!field.Intersects(bridgePoint))
                throw new Exception("Precinct suppressed a bridge obstacle.");
        }
    }
}
