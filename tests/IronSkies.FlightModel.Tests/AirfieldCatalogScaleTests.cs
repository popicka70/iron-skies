using System;
using System.Collections.Generic;
using System.Diagnostics;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class AirfieldCatalogScaleTests
{
    private sealed class SlopedTestTerrain : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) =>
            45.0 + 0.012 * eastMeters - 0.008 * northMeters;
    }

    [Fact]
    public void MissionDate_ParsesBoundsLeapYearsAndPackedRoundTrip()
    {
        Assert.True(MissionDate.TryParse("1944-06-06", out MissionDate dDay));
        Assert.Equal(1944, dDay.Year);
        Assert.Equal(6, dDay.Month);
        Assert.Equal(6, dDay.Day);
        Assert.Equal(19440606, dDay.Packed);
        Assert.Equal("1944-06-06", dDay.ToIsoString());
        Assert.Equal(158, dDay.DayOfYear); // 1944 is a leap year

        Assert.True(MissionDate.TryParse("1940-02-29", out MissionDate leap1940));
        Assert.Equal(60, leap1940.DayOfYear);
        Assert.False(MissionDate.TryParse("1941-02-29", out _));
        Assert.False(MissionDate.TryParse("1944-13-01", out _));
        Assert.False(MissionDate.TryParse("not-a-date", out _));

        Assert.True(MissionDate.TryParseRangeBound("1943", isUpperBound: false, out MissionDate start43));
        Assert.True(MissionDate.TryParseRangeBound("1943", isUpperBound: true, out MissionDate end43));
        Assert.Equal(new MissionDate(1943, 1, 1), start43);
        Assert.Equal(new MissionDate(1943, 12, 31), end43);

        Assert.True(MissionDate.TryParseRangeBound("1944-02", isUpperBound: true, out MissionDate endFeb44));
        Assert.Equal(new MissionDate(1944, 2, 29), endFeb44);

        Assert.True(MissionDate.TryFromPacked(dDay.Packed, out MissionDate unpacked));
        Assert.Equal(dDay, unpacked);
        Assert.False(MissionDate.TryFromPacked(0, out _));

        // NetProtocol.NetSessionTime round-trip with MissionDatePacked and legacy 14-byte decode.
        var netTime = new NetProtocol.NetSessionTime(true, 10.5, dDay.DayOfYear, dDay.Packed);
        byte[] encoded = NetProtocol.EncodeSessionTime(in netTime);
        Assert.True(NetProtocol.TryDecodeSessionTime(encoded, out NetProtocol.NetSessionTime decoded));
        Assert.Equal(netTime, decoded);

        byte[] legacyPacket = new byte[14];
        Array.Copy(encoded, legacyPacket, 14);
        Assert.True(NetProtocol.TryDecodeSessionTime(legacyPacket, out NetProtocol.NetSessionTime legacyDecoded));
        Assert.Equal(0, legacyDecoded.MissionDatePacked);
        Assert.True(legacyDecoded.HasTimeOfDay);
    }

    [Fact]
    public void SchemaV2_ParsesMultiRunwaysAndFiltersByMissionDate()
    {
        const string json = """
        {
          "version": 2,
          "defaultProfile": "normandy-alg",
          "airfields": [
            {
              "id": "raf-class-a-test",
              "name": "RAF Test Class A",
              "country": "United Kingdom",
              "profile": "raf-fighter-sector",
              "lat": 53.0,
              "lon": -0.2,
              "headingDeg": 0.0,
              "lengthMeters": 1829.0,
              "widthMeters": 46.0,
              "activeFrom": "1940-01-01",
              "activeTo": "1945-09-02",
              "tier": 1,
              "region": "england-southeast-1944",
              "operators": ["RAF"],
              "periods": [
                { "from": "1940-01-01", "to": "1942-05-31", "operator": "RAF Fighter Command", "profile": "raf-fighter-sector" },
                { "from": "1942-06-01", "to": "1945-09-02", "operator": "RAF Bomber Command", "profile": "raf-bomber-class-a" }
              ],
              "runways": [
                { "id": "00-18", "lat": 53.0, "lon": -0.2, "headingDeg": 0.0, "lengthMeters": 1829.0, "widthMeters": 46.0 },
                { "id": "06-24", "lat": 53.0, "lon": -0.2, "headingDeg": 60.0, "lengthMeters": 1280.0, "widthMeters": 46.0 },
                { "id": "12-30", "lat": 53.0, "lon": -0.2, "headingDeg": 120.0, "lengthMeters": 1280.0, "widthMeters": 46.0 }
              ]
            },
            {
              "id": "alg-test",
              "name": "ALG Test",
              "country": "France",
              "profile": "normandy-alg",
              "lat": 49.3,
              "lon": -0.5,
              "headingDeg": 90.0,
              "lengthMeters": 1200.0,
              "widthMeters": 44.0,
              "activeFrom": "1944-06-08",
              "activeTo": "1944-09-15",
              "tier": 3,
              "operators": ["USAAF 9th AF"]
            },
            {
              "id": "desert-lg-test",
              "name": "Desert LG Test",
              "country": "Libya",
              "profile": "desert-alg",
              "lat": 31.8,
              "lon": 23.9,
              "headingDeg": 100.0,
              "lengthMeters": 1400.0,
              "widthMeters": 44.0,
              "activeFrom": "1941-04-01",
              "activeTo": "1943-05-15",
              "tier": 3,
              "operators": ["RAF Desert Air Force"]
            }
          ]
        }
        """;

        AirfieldCatalog catalog = AirfieldCatalog.Load(json);
        Assert.Equal(3, catalog.Specs.Count);
        Assert.Equal(3, catalog.FindById("raf-class-a-test")!.Runways!.Length);

        // Sandbox (null) includes all 1940-1945 airfields.
        Assert.Same(catalog, catalog.FilterForDate(null));

        // 1940-08-15: only Class A (as raf-fighter-sector).
        AirfieldCatalog aug1940 = catalog.FilterForDate(new MissionDate(1940, 8, 15));
        Assert.Single(aug1940.Specs);
        Assert.Equal("raf-fighter-sector", aug1940.FindById("raf-class-a-test")!.ProfileId);
        Assert.Equal("RAF Fighter Command", aug1940.FindById("raf-class-a-test")!.Operators![0]);

        // 1942-08-01: Class A (upgraded to raf-bomber-class-a) + Desert LG.
        AirfieldCatalog aug1942 = catalog.FilterForDate(new MissionDate(1942, 8, 1));
        Assert.Equal(2, aug1942.Specs.Count);
        Assert.Equal("raf-bomber-class-a", aug1942.FindById("raf-class-a-test")!.ProfileId);
        Assert.NotNull(aug1942.FindById("desert-lg-test"));
        Assert.Null(aug1942.FindById("alg-test"));

        // 1944-06-15: Class A + Normandy ALG (Desert LG already inactive).
        AirfieldCatalog jun1944 = catalog.FilterForDate(new MissionDate(1944, 6, 15));
        Assert.Equal(2, jun1944.Specs.Count);
        Assert.NotNull(jun1944.FindById("alg-test"));
        Assert.Null(jun1944.FindById("desert-lg-test"));
    }

    [Fact]
    public void MultiRunwayClassATriangle_ClearZoneStripBlendAndIntersectionContinuity()
    {
        // Build a 3-runway triangular station at local (50000, 50000) with offset crossing centres.
        var spec = new AirfieldSpec(
            Id: "tri-class-a",
            Name: "Triangular Class A",
            Country: "United Kingdom",
            ProfileId: "raf-bomber-class-a",
            Latitude: 52.5,
            Longitude: 0.2,
            HeadingDeg: 0.0,
            LengthMeters: 1800.0,
            WidthMeters: 46.0,
            Runways: new[]
            {
                new AirfieldRunwaySpec("00-18", 52.5, 0.2, 0.0, 1800.0, 46.0, null, 50_000.0, 50_000.0, 0.0),
                new AirfieldRunwaySpec("06-24", 52.5, 0.2, 60.0, 1280.0, 46.0, null, 50_220.0, 50_150.0, 60.0),
                new AirfieldRunwaySpec("12-30", 52.5, 0.2, 120.0, 1280.0, 46.0, null, 50_180.0, 49_820.0, 120.0),
            });

        AirfieldPlacementSpec[] resolved = { AirfieldCatalog.Resolve(spec) };
        Assert.Equal(3, resolved[0].RunwayCount);

        var terrain = new SlopedTestTerrain();
        var ground = new GradedAirfieldGround(terrain, resolved);
        Assert.Equal(0, ground.BuiltProfileCount);

        // Warm lazily and confirm all 3 runway profiles are built.
        ground.WarmAirfield(0);
        Assert.Equal(3, ground.BuiltProfileCount);

        // StripBlendAt identifies primary (0) and secondary runways (1, 2).
        double b0 = ground.SpatialIndex.StripBlendAt(50_000.0, 50_750.0, AirfieldCatalog.ShoulderMeters, out int af0, out int rwy0, out _);
        double b1 = ground.SpatialIndex.StripBlendAt(50_600.0, 50_369.0, AirfieldCatalog.ShoulderMeters, out int af1, out int rwy1, out _);
        double b2 = ground.SpatialIndex.StripBlendAt(50_600.0, 49_577.5, AirfieldCatalog.ShoulderMeters, out int af2, out int rwy2, out _);
        Assert.Equal(1.0, b0, 6);
        Assert.Equal(0, af0);
        Assert.Equal(0, rwy0);
        Assert.True(b1 > 0.99 && af1 == 0 && rwy1 == 1);
        Assert.True(b2 > 0.99 && af2 == 0 && rwy2 == 2);

        // Clear zones cover all three runways and far outside returns false.
        Assert.True(ground.SpatialIndex.IsInAnyClearZone(50_000.0, 51_200.0));
        Assert.True(ground.SpatialIndex.IsInAnyClearZone(50_750.0, 50_456.0));
        Assert.False(ground.SpatialIndex.IsInAnyClearZone(53_000.0, 53_000.0));

        // Verify crossing intersection between Runway 0 (x = 50000) and Runway 1 (heading 60° from (50220, 50150)):
        // Intersection occurs at s1 = -220 / sin(60°) => north = 50150 - 220 / tan(60°) = 50022.983 m.
        double intersectEast = 50_000.0;
        double intersectNorth = 50_150.0 - 220.0 / System.Math.Tan(60.0 * System.Math.PI / 180.0);
        double sPri = intersectNorth - 50_000.0;
        double sSec = -220.0 / System.Math.Sin(60.0 * System.Math.PI / 180.0);
        double hPri = ground.GradeFor(0, 0).DeckAt(sPri);
        double hSec = ground.GradeFor(0, 1).DeckAt(sSec);
        Assert.True(System.Math.Abs(hPri - hSec) < 1e-4,
            $"Intersection height mismatch: primary={hPri:F6} vs secondary={hSec:F6}");
        _ = ground.HeightAt(intersectEast, intersectNorth);
    }

    [Fact]
    public void SpatialIndexAndLazyGrading_ScaleTo2000AirfieldsWithZeroAllocationsAndFastInit()
    {
        const int count = 2_000;
        var specs = new AirfieldSpec[count];
        for (int i = 0; i < count; i++)
        {
            int row = i / 50;
            int col = i % 50;
            double lat = 28.0 + row * 0.85;
            double lon = -10.0 + col * 0.95;
            double east = -500_000.0 + col * 42_000.0;
            double north = -1_500_000.0 + row * 75_000.0;
            specs[i] = new AirfieldSpec(
                Id: $"af-{i:D4}",
                Name: $"Synthetic Airfield {i}",
                Country: "France",
                ProfileId: "normandy-alg",
                Latitude: lat,
                Longitude: lon,
                HeadingDeg: (i * 37) % 360,
                LengthMeters: 1400.0,
                WidthMeters: 44.0,
                IsDefault: false,
                ExactLocalEast: east,
                ExactLocalNorth: north,
                ExactGridHeadingDeg: (i * 37) % 360,
                Runways: new[]
                {
                    new AirfieldRunwaySpec("r0", lat, lon, (i * 37) % 360, 1400.0, 44.0, null, east, north, (i * 37) % 360),
                    new AirfieldRunwaySpec("r1", lat, lon, ((i * 37) + 60) % 360, 1100.0, 44.0, null, east + 150.0, north + 100.0, ((i * 37) + 60) % 360),
                });
        }

        AirfieldPlacementSpec[] resolved = new AirfieldCatalog(specs).ResolveAll();
        var terrain = new SlopedTestTerrain();

        // Warm JIT before timing index + lazy ground creation.
        _ = new GradedAirfieldGround(terrain, new[] { resolved[0] });

        var sw = Stopwatch.StartNew();
        var spatialIndex = new AirfieldSpatialIndex(resolved);
        var ground = new GradedAirfieldGround(terrain, resolved, spatialIndex: spatialIndex);
        sw.Stop();

        Assert.Equal(0, ground.BuiltProfileCount);
        Assert.True(sw.ElapsedMilliseconds < 150,
            $"2,000-airfield index + lazy ground init took {sw.ElapsedMilliseconds} ms (expected fast O(N) init without DEM sampling).");

        // Compare spatial index vs brute-force AirfieldCatalog across 200 deterministic probes.
        for (int p = 0; p < 200; p++)
        {
            int idx = (p * 9) % count;
            ref readonly AirfieldPlacementSpec af = ref resolved[idx];
            double qE = af.CenterEast + ((p % 5) - 2) * 280.0;
            double qN = af.CenterNorth + (((p / 5) % 5) - 2) * 320.0;

            bool expectedClear = AirfieldCatalog.IsInAnyClearZone(resolved, qE, qN);
            bool actualClear = spatialIndex.IsInAnyClearZone(qE, qN);
            Assert.Equal(expectedClear, actualClear);

            double expectedBlend = AirfieldCatalog.StripBlendAt(
                resolved, qE, qN, AirfieldCatalog.ShoulderMeters,
                out int expAf, out int expRwy, out double expAlong);
            double actualBlend = spatialIndex.StripBlendAt(
                qE, qN, AirfieldCatalog.ShoulderMeters,
                out int actAf, out int actRwy, out double actAlong);
            Assert.Equal(expectedBlend, actualBlend, 12);
            Assert.Equal(expAf, actAf);
            Assert.Equal(expRwy, actRwy);
            Assert.Equal(expAlong, actAlong, 12);
        }

        // Probe ClosestAirfieldIndexFlat parity.
        var selector = new AirfieldPlacementSelector(resolved, spatialIndex: spatialIndex);
        for (int p = 0; p < 50; p++)
        {
            double qE = -480_000.0 + p * 39_000.0;
            double qN = -1_480_000.0 + ((p * 7) % 40) * 74_000.0;
            int actualClosest = selector.ClosestAirfieldIndexFlat(qE, qN);

            int expectedClosest = -1;
            double bestDistSq = double.PositiveInfinity;
            for (int i = 0; i < resolved.Length; i++)
            {
                double dSq = AirfieldCatalog.DistanceSquaredFlat(in resolved[i], qE, qN);
                if (dSq < bestDistSq)
                {
                    bestDistSq = dSq;
                    expectedClosest = i;
                }
            }

            Assert.Equal(expectedClosest, actualClosest);
        }

        // Warm one airfield and verify 0 B heap allocation across hot queries.
        ground.WarmAirfield(42);
        Assert.Equal(2, ground.BuiltProfileCount);

        AirfieldPlacementSpec probeAf = resolved[42];
        var toActivate = new List<int>(8);
        var toDeactivate = new List<int>(8);
        var (px, py, pz) = AirfieldCatalog.GeodeticDegreesToEcef(probeAf.Latitude, probeAf.Longitude);
        var missionDate = new MissionDate(1944, 6, 6);

        // Warm JIT.
        _ = spatialIndex.IsInAnyClearZone(probeAf.CenterEast, probeAf.CenterNorth);
        _ = ground.HeightAt(probeAf.CenterEast, probeAf.CenterNorth);
        selector.Update(probeAf.CenterEast, probeAf.CenterNorth, toActivate, toDeactivate, force: true);
        selector.UpdateEcef(px, py, pz, toActivate, toDeactivate, force: true);
        _ = selector.ClosestAirfieldIndexFlat(probeAf.CenterEast, probeAf.CenterNorth);
        _ = AirfieldAvailability.IsActiveOn(specs[42], missionDate, out _, out _);

        long queryBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = spatialIndex.IsInAnyClearZone(probeAf.CenterEast, probeAf.CenterNorth);
            _ = ground.HeightAt(probeAf.CenterEast, probeAf.CenterNorth);
            selector.Update(probeAf.CenterEast, probeAf.CenterNorth, toActivate, toDeactivate, force: true);
            selector.UpdateEcef(px, py, pz, toActivate, toDeactivate, force: true);
            _ = selector.ClosestAirfieldIndexFlat(probeAf.CenterEast, probeAf.CenterNorth);
            _ = AirfieldAvailability.IsActiveOn(specs[42], missionDate, out _, out _);
        });
        Assert.Equal(0L, queryBytes);
    }
}
