internal static class CheckVisualPrecincts
{
    public static void Main()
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
    }
}
