using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class GlobeTangentAnchorTests
{
    [Fact]
    public void CoordinateMode_DefaultsToRegionalUtm()
    {
        Assert.Equal(0, (int)GlobeCoordinateMode.RegionalUtm);
        Assert.Equal(1, (int)GlobeCoordinateMode.UniversalTangent);
    }

    [Theory]
    [InlineData(51.50, -0.12)]    // London
    [InlineData(55.75, 37.62)]    // Moscow
    [InlineData(45.00, 85.00)]    // Central Asia
    [InlineData(0.00, 125.00)]    // Equator
    [InlineData(-9.43, 160.05)]   // Guadalcanal
    [InlineData(0.00, 179.90)]    // Date Line West
    [InlineData(0.00, -179.90)]   // Date Line East
    [InlineData(21.35, -157.95)]  // Pearl Harbor
    [InlineData(89.50, 0.00)]     // Near North Pole
    [InlineData(89.995, 137.00)]  // Inside North Pole cap
    [InlineData(90.00, 0.00)]     // Exact North Pole
    [InlineData(-90.00, 45.00)]   // Exact South Pole
    public void RoundTrip_Within512Km_AtIeeeDoubleEarthRadiusUlp(double latDeg, double lonDeg)
    {
        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(latDeg, lonDeg);
        AssertOrthonormalRightHanded(anchor);

        double[] offsets = [-512_000.0, -320_000.0, -10_000.0, 0.0, 10_000.0, 320_000.0, 512_000.0];
        double worstXy = 0.0;
        double worstEcef = 0.0;
        foreach (double x in offsets)
        {
            foreach (double y in offsets)
            {
                Assert.True(anchor.TryUnproject(x, y, out Vec3 p0, out double latRad, out double lonRad));
                Assert.True(double.IsFinite(latRad) && double.IsFinite(lonRad));
                Assert.True(anchor.TryProject(p0, out double rx, out double ry));

                double xyErr = DeterministicMath.Sqrt((rx - x) * (rx - x) + (ry - y) * (ry - y));
                if (xyErr > worstXy) worstXy = xyErr;

                Vec3 pFromGeo = GlobeTangentAnchor.ToEcef(latRad, lonRad, 0.0);
                double ecefErr = (pFromGeo - p0).Length;
                if (ecefErr > worstEcef) worstEcef = ecefErr;
            }
        }

        // IEEE-754 double 1 ULP at R_WGS84 = 6,378,137 m is 2^-30 ≈ 9.31e-10 m.
        Assert.True(worstXy < 2.0e-9, $"Worst xy round-trip error {worstXy:E3} m at ({latDeg}, {lonDeg})");
        Assert.True(worstEcef < 1.0e-6, $"Worst geodetic round-trip error {ecefErrLabel(worstEcef)} m at ({latDeg}, {lonDeg})");
    }

    private static string ecefErrLabel(double err) => $"{err:E3}";

    [Fact]
    public void ScaleDistortion_Within320KmHysteresis_And512KmTangential()
    {
        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(51.50, -0.12);

        // Inside the 320 km active recenter boundary, both radial and tangential scale stay < 0.32%.
        Assert.True(anchor.TryUnprojectSurface(320_000.0, 0.0, out Vec3 p0));
        Assert.True(anchor.TryUnprojectSurface(320_001.0, 0.0, out Vec3 pr));
        Assert.True(anchor.TryUnprojectSurface(320_000.0, 1.0, out Vec3 pt));
        double radialDist320 = DeterministicMath.Abs(1.0 - (pr - p0).Length);
        double tangentDist320 = DeterministicMath.Abs(1.0 - (pt - p0).Length);
        Assert.True(radialDist320 < 0.0032, $"Radial distortion @ 320 km: {radialDist320 * 100.0:F4}%");
        Assert.True(tangentDist320 < 0.0032, $"Tangential distortion @ 320 km: {tangentDist320 * 100.0:F4}%");

        // At 512 km radius, tangential scale matches 1 - cos(512/6378) ≈ 0.32%.
        Assert.True(anchor.TryUnprojectSurface(512_000.0, 0.0, out Vec3 p512));
        Assert.True(anchor.TryUnprojectSurface(512_000.0, 1.0, out Vec3 p512t));
        double tangentDist512 = DeterministicMath.Abs(1.0 - (p512t - p512).Length);
        Assert.True(tangentDist512 < 0.0033, $"Tangential distortion @ 512 km: {tangentDist512 * 100.0:F4}%");
    }

    [Fact]
    public void PoleCap_UsesDeterministicOrthonormalBasis()
    {
        GlobeTangentAnchor northCapA = GlobeTangentAnchor.FromDegrees(89.995, 10.0);
        GlobeTangentAnchor northCapB = GlobeTangentAnchor.FromDegrees(89.995, -170.0);
        GlobeTangentAnchor northExact = GlobeTangentAnchor.FromDegrees(90.0, 42.0);
        GlobeTangentAnchor southExact = GlobeTangentAnchor.FromDegrees(-90.0, -99.0);

        Assert.True(northCapA.IsPolarCap);
        Assert.True(northCapB.IsPolarCap);
        Assert.True(northExact.IsPolarCap);
        Assert.True(southExact.IsPolarCap);

        // Deterministic identical basis inside each pole cap regardless of longitude.
        Assert.Equal(northCapA.East, northCapB.East);
        Assert.Equal(northCapA.North, northCapB.North);
        Assert.Equal(northCapA.Up, northExact.Up);
        Assert.Equal(new Vec3(0.0, 0.0, 1.0), northExact.Up);
        Assert.Equal(new Vec3(0.0, 0.0, -1.0), southExact.Up);

        AssertOrthonormalRightHanded(northCapA);
        AssertOrthonormalRightHanded(northExact);
        AssertOrthonormalRightHanded(southExact);
    }

    [Fact]
    public void Antimeridian_UnwrapLonDeg_IsContinuous()
    {
        GlobeTangentAnchor west = GlobeTangentAnchor.FromDegrees(0.0, 179.9);
        Assert.Equal(179.9, west.UnwrapLonDeg(179.9), precision: 9);
        Assert.Equal(180.1, west.UnwrapLonDeg(-179.9), precision: 9);

        GlobeTangentAnchor east = GlobeTangentAnchor.FromDegrees(0.0, -179.9);
        Assert.Equal(-179.9, east.UnwrapLonDeg(-179.9), precision: 9);
        Assert.Equal(-180.1, east.UnwrapLonDeg(179.9), precision: 9);
    }

    [Fact]
    public void BackHemisphereAndNonFinite_AreRejected()
    {
        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(51.50, -0.12);
        Assert.False(anchor.TryProject(-anchor.Origin, out _, out _));
        Assert.False(anchor.TryProject(anchor.East * GlobeTangentAnchor.SemiMajorAxisMeters, out _, out _));
        Assert.False(anchor.TryProject(new Vec3(double.NaN, 0.0, 0.0), out _, out _));
        Assert.False(anchor.TryUnproject(double.PositiveInfinity, 0.0, out _, out _, out _));
        Assert.False(anchor.TryUnproject(0.0, double.NaN, out _, out _, out _));
    }

    [Fact]
    public void RecenterHysteresis_Respects320KmBoundary()
    {
        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(0.0, 0.0);
        Assert.False(anchor.ShouldRecenter(0.0, 0.0));
        Assert.False(anchor.ShouldRecenter(319_999.9, -319_999.9));
        Assert.True(anchor.ShouldRecenter(320_000.0, 0.0));
        Assert.True(anchor.ShouldRecenter(0.0, -320_000.0));
        Assert.True(anchor.ShouldRecenter(100_000.0, 50_000.0, hysteresisMeters: 75_000.0));
    }

    [Fact]
    public void ZeroAllocation_HotPath()
    {
        GlobeTangentAnchor anchor = GlobeTangentAnchor.FromDegrees(51.50, -0.12);
        double sink = 0.0;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 500; i++)
            {
                double x = (i - 250) * 1_000.0;
                double y = (250 - i) * 900.0;
                if (anchor.TryUnproject(x, y, out Vec3 p0, out double lat, out double lon)
                    && anchor.TryProject(p0, out double rx, out double ry))
                {
                    sink += rx + ry + lat + lon + anchor.UnwrapLonDeg(179.9);
                    if (anchor.ShouldRecenter(rx, ry))
                    {
                        sink += 1.0;
                    }
                }
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(double.IsFinite(sink));
    }

    [Fact]
    public void ProjectAllForUniversalAnchor_ProjectsSingaporeAndParksDistantAirfields()
    {
        AirfieldSpec kallang = new(
            Id: "airfield-kallang-singapore",
            Name: "RAF Kallang",
            Country: "Singapore",
            ProfileId: "pacific-psp",
            Latitude: 1.3070,
            Longitude: 103.8730,
            HeadingDeg: 60.0,
            LengthMeters: 1000.0,
            WidthMeters: 44.0,
            Region: "pacific-west");
        AirfieldSpec london = new(
            Id: "airfield-croydon",
            Name: "RAF Croydon",
            Country: "United Kingdom",
            ProfileId: "raf-fighter",
            Latitude: 51.3560,
            Longitude: -0.1170,
            HeadingDeg: 90.0,
            LengthMeters: 1200.0,
            WidthMeters: 44.0,
            Region: "uk");
        AirfieldSpec midway = new(
            Id: "airfield-midway-eastern",
            Name: "NAS Midway",
            Country: "United States",
            ProfileId: "pacific-coral",
            Latitude: 28.2090,
            Longitude: -177.3310,
            HeadingDeg: 65.0,
            LengthMeters: 1500.0,
            WidthMeters: 46.0,
            Region: "pacific-central");

        var catalog = new AirfieldCatalog([kallang, london, midway]);
        AirfieldPlacementSpec[] global = catalog.ResolveAllGlobal();
        GlobeTangentAnchor singaporeAnchor = GlobeTangentAnchor.FromDegrees(1.2650, 103.8500);

        AirfieldCatalog.ProjectAllForUniversalAnchor(
            global, catalog, singaporeAnchor,
            out AirfieldPlacementSpec[] registered,
            out AirfieldPlacementSpec[] localGraded);

        Assert.Equal(3, registered.Length);
        Assert.Single(localGraded);
        Assert.Equal("airfield-kallang-singapore", localGraded[0].Id);
        // Kallang lies ~2.56 km E, ~4.64 km N of Singapore Harbour (1.265, 103.850).
        Assert.InRange(localGraded[0].CenterEast, 2_000.0, 3_200.0);
        Assert.InRange(localGraded[0].CenterNorth, 4_000.0, 5_200.0);
        Assert.InRange(DeterministicMath.Abs(localGraded[0].GridHeadingRad - 60.0 * DeterministicMath.DegToRad), 0.0, 0.01);

        // Distant airfields stay registered globally (valid lat/lon/ECEF) but parked far outside ±512 km.
        AirfieldPlacementSpec regLondon = registered[1];
        Assert.Equal(51.3560, regLondon.Latitude, precision: 4);
        Assert.True(DeterministicMath.Abs(regLondon.CenterEast) > GlobeTangentAnchor.WindowHalfExtentMeters * 100.0);

        var idx = new AirfieldSpatialIndex(registered);
        Assert.False(idx.IsInAnyClearZone(0.0, 0.0));
        Assert.True(idx.IsInAnyClearZone(localGraded[0].CenterEast, localGraded[0].CenterNorth));
    }

    [Fact]
    public void AirfieldSpatialIndex_QueryGeodeticRadius_WrapsAcrossAntimeridian()
    {
        AirfieldSpec westOfDateLine = new(
            Id: "airfield-fiji-east",
            Name: "Fiji East",
            Country: "Fiji",
            ProfileId: "pacific-coral",
            Latitude: -16.5,
            Longitude: 179.92,
            HeadingDeg: 90.0,
            Region: "pacific-central");
        AirfieldSpec eastOfDateLine = new(
            Id: "airfield-date-line-east",
            Name: "Date Line East",
            Country: "Fiji",
            ProfileId: "pacific-coral",
            Latitude: -16.5,
            Longitude: -179.92,
            HeadingDeg: 90.0,
            Region: "pacific-central");

        var catalog = new AirfieldCatalog([westOfDateLine, eastOfDateLine]);
        AirfieldPlacementSpec[] specs = catalog.ResolveAllGlobal();
        var index = new AirfieldSpatialIndex(specs);
        var results = new System.Collections.Generic.List<int>();
        var dedup = new int[specs.Length];
        int epoch = 0;

        index.QueryGeodeticRadius(-16.5, 179.95, 35_000.0, results, dedup, ref epoch);
        Assert.Contains(0, results);
        Assert.Contains(1, results);

        index.QueryGeodeticRadius(-16.5, -179.95, 35_000.0, results, dedup, ref epoch);
        Assert.Contains(0, results);
        Assert.Contains(1, results);
    }

    private static void AssertOrthonormalRightHanded(GlobeTangentAnchor anchor)
    {
        Assert.InRange(DeterministicMath.Abs(anchor.East.Length - 1.0), 0.0, 1e-12);
        Assert.InRange(DeterministicMath.Abs(anchor.North.Length - 1.0), 0.0, 1e-12);
        Assert.InRange(DeterministicMath.Abs(anchor.Up.Length - 1.0), 0.0, 1e-12);
        Assert.InRange(DeterministicMath.Abs(anchor.East.Dot(anchor.North)), 0.0, 1e-12);
        Assert.InRange(DeterministicMath.Abs(anchor.East.Dot(anchor.Up)), 0.0, 1e-12);
        Assert.InRange(DeterministicMath.Abs(anchor.North.Dot(anchor.Up)), 0.0, 1e-12);
        Assert.InRange((Vec3.Cross(anchor.East, anchor.North) - anchor.Up).Length, 0.0, 1e-12);
    }
}
