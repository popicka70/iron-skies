using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class MultiAirfieldPlacementTests
{
    private static string LoadAirfieldsJson() =>
        File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json"));

    private static StartLocationEntry[] LoadStartLocations() =>
        StartLocationCatalog.Merge(
            StartLocationCatalog.FromAirfieldCatalog(AirfieldCatalog.Load(LoadAirfieldsJson())),
            StartLocationCatalog.ParseFile(
                File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "starts", "start_locations.json"))));

    private static double LegacyNormandyLift(double east, double north)
    {
        const double airfieldEast = 700.0;
        const double airfieldNorth = 5900.0;
        const double length = 1200.0;
        const double width = 44.0;
        const double shoulder = 22.0;
        const double groundOffset = 1.0;

        double halfWidth = width * 0.5;
        double south = airfieldNorth - length * 0.5;
        double northLimit = south + length;

        double lateral = System.Math.Abs(east - airfieldEast);
        double longitudinal = north < south
            ? south - north
            : north > northLimit ? north - northLimit : 0.0;
        double lateralBlend = 1.0 - System.Math.Clamp((lateral - halfWidth) / shoulder, 0.0, 1.0);
        double longitudinalBlend = 1.0 - System.Math.Clamp(longitudinal / shoulder, 0.0, 1.0);
        double blend = System.Math.Min(lateralBlend, longitudinalBlend);
        return groundOffset * blend;
    }

    [Fact]
    public void ShippedRosterLoadsAllAirfieldsAcrossAllProfilesAndCountries()
    {
        string json = LoadAirfieldsJson();
        AirfieldProfileLibrary profiles = AirfieldProfileLibrary.Load(json);
        AirfieldCatalog fullCatalog = AirfieldCatalog.Load(json);
        AirfieldCatalog catalog = fullCatalog.FilterForTheatre("europe-1944");
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();

        Assert.True(catalog.Specs.Count >= 950, $"Expected >= 950 Europe airfields, got {catalog.Specs.Count}");
        Assert.Equal(catalog.Specs.Count, resolved.Length);

        var profileCounts = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        var profileIds = profiles.Profiles.Select(p => p.Id).ToHashSet(StringComparer.OrdinalIgnoreCase);

        foreach (AirfieldSpec spec in fullCatalog.Specs)
        {
            Assert.Contains(spec.ProfileId, profileIds);
            if (AirfieldCatalog.IsSolomonsRegion(spec.Region))
            {
                Assert.InRange(spec.Latitude, -12.0, -5.0);
                Assert.InRange(spec.Longitude, 154.0, 163.0);
            }
            else if (AirfieldCatalog.IsPacificRegion(spec.Region))
            {
                Assert.InRange(spec.Latitude, -14.0, 29.0);
                Assert.True(spec.Longitude >= 99.0 || spec.Longitude <= -153.0,
                    $"Pacific airfield '{spec.Id}' lon {spec.Longitude} outside Pacific envelope.");
            }
            else
            {
                Assert.InRange(spec.Latitude, 25.0, 72.0);
                Assert.InRange(spec.Longitude, -50.0, 50.0);
            }
            Assert.InRange(spec.HeadingDeg, 0.0, 359.999);
            Assert.InRange(spec.LengthMeters, 600.0, 3200.0);
            Assert.InRange(spec.WidthMeters, 20.0, 120.0);
            Assert.False(string.IsNullOrWhiteSpace(spec.Source));
            profileCounts[spec.ProfileId] = profileCounts.GetValueOrDefault(spec.ProfileId) + 1;
        }

        Assert.Equal(14, profileCounts.Count);
        Assert.True(profileCounts["pacific-coral"] >= 8);
        Assert.True(profileCounts["pacific-psp"] >= 2);
        Assert.True(profileCounts["normandy-alg"] >= 4);
        Assert.True(profileCounts["raf-bomber-class-a"] >= 4);
        Assert.True(profileCounts["luftwaffe-fliegerhorst"] >= 4);
        Assert.True(profileCounts["luftwaffe-feldflugplatz"] >= 4);
        Assert.True(profileCounts["desert-alg"] >= 5);

        // Ensure no two airfields overlap or crowd each other (< 2.5 km general, < 1.5 km within cluster).
        for (int i = 0; i < resolved.Length; i++)
        {
            string? clI = catalog.Specs[i].ClusterId;
            for (int j = i + 1; j < resolved.Length; j++)
            {
                bool sameCluster = !string.IsNullOrEmpty(clI)
                    && string.Equals(clI, catalog.Specs[j].ClusterId, StringComparison.OrdinalIgnoreCase);
                double minSepM = sameCluster ? 1_500.0 : 2_500.0;
                double distSq = AirfieldCatalog.DistanceSquaredFlat(
                    in resolved[i], resolved[j].CenterEast, resolved[j].CenterNorth);
                Assert.True(distSq >= minSepM * minSepM,
                    $"Airfields '{resolved[i].Id}' and '{resolved[j].Id}' are closer than {minSepM:F0} m ({System.Math.Sqrt(distSq):F0} m).");
            }
        }
    }

    [Fact]
    public void DefaultNormandyAlgIsBitIdenticalToLegacyConstants()
    {
        AirfieldCatalog catalog = AirfieldCatalog.Load(LoadAirfieldsJson());
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();

        AirfieldSpec? defSpec = catalog.FindById("airfield");
        Assert.NotNull(defSpec);
        Assert.True(defSpec!.IsDefault);
        Assert.Equal("normandy-alg", defSpec.ProfileId);

        AirfieldPlacementSpec def = resolved.Single(a => a.IsDefault);
        Assert.Equal(700.0, def.CenterEast);
        Assert.Equal(5900.0, def.CenterNorth);
        Assert.Equal(0.0, def.GridHeadingRad);
        Assert.Equal(1200.0, def.LengthMeters);
        Assert.Equal(44.0, def.WidthMeters);
        Assert.Equal(700.0, def.SpawnEast);
        Assert.Equal(5420.0, def.SpawnNorth);

        // Verify bit-for-bit equality of SurfaceLiftAt vs legacy Normandy formula across strip & shoulders.
        double[] easts = { 650.0, 656.0, 678.0, 690.0, 700.0, 710.0, 722.0, 744.0, 750.0 };
        double[] norths = { 5270.0, 5278.0, 5290.0, 5300.0, 5420.0, 5900.0, 6500.0, 6511.0, 6522.0, 6530.0 };
        foreach (double e in easts)
        {
            foreach (double n in norths)
            {
                double expected = LegacyNormandyLift(e, n);
                double actual = AirfieldCatalog.SurfaceLiftAt(resolved, e, n);
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(expected),
                    BitConverter.DoubleToInt64Bits(actual));
            }
        }
    }

    [Fact]
    public void CatalogProjectionMatchesGlobeGeodesySubMillimetre()
    {
        AirfieldCatalog catalog = AirfieldCatalog.Load(LoadAirfieldsJson()).FilterForTheatre("europe-1944");
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();

        for (int i = 0; i < catalog.Specs.Count; i++)
        {
            AirfieldSpec spec = catalog.Specs[i];
            if (spec.IsDefault)
            {
                continue;
            }

            AirfieldPlacementSpec p = resolved[i];
            GlobeGeodesy.Geodetic geo = GlobeGeodesy.Geodetic.FromDegrees(spec.Latitude, spec.Longitude, 0.0);
            GlobeGeodesy.Utm utm = GlobeGeodesy.Project(geo);
            Vec3 ecef = GlobeGeodesy.ToEcef(geo);

            double expectedEast = utm.East - AirfieldCatalog.DefaultEuropeOriginEasting;
            double expectedNorth = utm.North - AirfieldCatalog.DefaultEuropeOriginNorthing;
            double gridErr = System.Math.Sqrt(
                (p.CenterEast - expectedEast) * (p.CenterEast - expectedEast) +
                (p.CenterNorth - expectedNorth) * (p.CenterNorth - expectedNorth));
            Assert.True(gridErr < 1e-3, $"{spec.Id}: UTM grid error {gridErr:E3} m");

            double ecefErr = System.Math.Sqrt(
                (p.EcefX - ecef.X) * (p.EcefX - ecef.X) +
                (p.EcefY - ecef.Y) * (p.EcefY - ecef.Y) +
                (p.EcefZ - ecef.Z) * (p.EcefZ - ecef.Z));
            Assert.True(ecefErr < 1e-3, $"{spec.Id}: ECEF error {ecefErr:E3} m");

            double expectedGridHdg = spec.HeadingDeg * GlobeGeodesy.Degrees - utm.Convergence;
            double hdgErr = System.Math.Abs(System.Math.Atan2(
                System.Math.Sin(p.GridHeadingRad - expectedGridHdg),
                System.Math.Cos(p.GridHeadingRad - expectedGridHdg)));
            Assert.True(hdgErr < 1e-8, $"{spec.Id}: heading convergence error {hdgErr:E3} rad");
        }
    }

    [Fact]
    public void StartLocationsMatchAirfieldCatalogRunwaySpawns()
    {
        AirfieldCatalog catalog = AirfieldCatalog.Load(LoadAirfieldsJson()).FilterForTheatre("europe-1944");
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();
        StartLocationEntry[] starts = LoadStartLocations();

        var startsById = starts.ToDictionary(s => s.Id, StringComparer.OrdinalIgnoreCase);
        foreach (AirfieldPlacementSpec airfield in resolved)
        {
            Assert.True(startsById.TryGetValue(airfield.Id, out StartLocationEntry? entry),
                $"Airfield '{airfield.Id}' missing from StartLocationCatalog.FromAirfieldCatalog.");
            Assert.Equal(StartLocationKind.Airfield, entry!.Kind);
            Assert.False(entry.Airborne);
            Assert.Equal(0.0, entry.AltitudeMeters);
            Assert.Equal(airfield.TrueHeadingDeg, entry.HeadingDegrees, 3);

            (double startEast, double startNorth) = entry.ToLocalMeters();
            double err = System.Math.Sqrt(
                (startEast - airfield.SpawnEast) * (startEast - airfield.SpawnEast) +
                (startNorth - airfield.SpawnNorth) * (startNorth - airfield.SpawnNorth));
            Assert.True(err < 0.5,
                $"Start location '{entry.Id}' is {err:F3} m away from AirfieldCatalog spawn point.");

            // Spawn point must sit on the raised airfield deck (full GroundOffset = 1.0 m).
            double liftAtSpawn = AirfieldCatalog.SurfaceLiftAt(resolved, startEast, startNorth);
            Assert.Equal(AirfieldCatalog.GroundOffset, liftAtSpawn, 6);
            Assert.True(AirfieldCatalog.IsInAnyClearZone(resolved, startEast, startNorth));
        }
    }

    [Fact]
    public void RotatedClearZoneAndSurfaceLiftTrackRunwayOrientation()
    {
        // Construct a single East-West (heading 90 deg) airfield near (100000, 100000).
        var spec = new AirfieldSpec(
            "test-ew", "Test E-W", "France", "raf-bomber-class-a",
            50.0, 0.0, HeadingDeg: 90.0, LengthMeters: 1600.0, WidthMeters: 46.0,
            IsDefault: false, ExactLocalEast: 100_000.0, ExactLocalNorth: 100_000.0, ExactGridHeadingDeg: 90.0);
        AirfieldPlacementSpec[] airfields = { AirfieldCatalog.Resolve(spec) };

        // Along runway (east-west, +-800 m from centre) -> full 1.0 m deck lift.
        Assert.Equal(1.0, AirfieldCatalog.SurfaceLiftAt(airfields, 100_000.0, 100_000.0), 6);
        Assert.Equal(1.0, AirfieldCatalog.SurfaceLiftAt(airfields, 100_750.0, 100_015.0), 6);
        Assert.Equal(1.0, AirfieldCatalog.SurfaceLiftAt(airfields, 99_250.0, 99_985.0), 6);

        // Outside lateral shoulder (+-23 + 22 = +-45 m north-south) -> 0.0 m lift.
        Assert.Equal(0.0, AirfieldCatalog.SurfaceLiftAt(airfields, 100_000.0, 100_050.0), 6);
        Assert.Equal(0.0, AirfieldCatalog.SurfaceLiftAt(airfields, 100_000.0, 99_950.0), 6);

        // Clear zone extends +-1350 m along runway (800 + 550) east-west, +-153 m north-south.
        Assert.True(AirfieldCatalog.IsInAnyClearZone(airfields, 101_200.0, 100_000.0));
        Assert.True(AirfieldCatalog.IsInAnyClearZone(airfields, 98_800.0, 100_000.0));
        Assert.False(AirfieldCatalog.IsInAnyClearZone(airfields, 100_000.0, 100_200.0));
    }

    [Fact]
    public void PlacementSelectorHysteresisPreventsBoundaryThrashingAndSupportsGlobeEcef()
    {
        AirfieldCatalog catalog = AirfieldCatalog.Load(LoadAirfieldsJson());
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();
        int bigginIdx = Array.FindIndex(resolved, a => a.Id == "raf-biggin-hill");
        Assert.True(bigginIdx >= 0);
        AirfieldPlacementSpec biggin = resolved[bigginIdx];

        var selector = new AirfieldPlacementSelector(
            resolved,
            loadRadiusMeters: 28_000.0,
            unloadRadiusMeters: 34_000.0,
            refocusDistanceMeters: 100.0);
        var toActivate = new List<int>(4);
        var toDeactivate = new List<int>(4);

        // Far outside (> 40 km east of Biggin Hill): inactive.
        selector.Update(biggin.CenterEast + 45_000.0, biggin.CenterNorth, toActivate, toDeactivate, force: true);
        Assert.False(selector.IsActive(bigginIdx));

        // Cross inside 28 km load radius -> activates once.
        selector.Update(biggin.CenterEast + 27_500.0, biggin.CenterNorth, toActivate, toDeactivate);
        Assert.True(selector.IsActive(bigginIdx));
        Assert.Contains(bigginIdx, toActivate);

        // Oscillate inside hysteresis band [28 km, 34 km] -> remains active, no churn!
        selector.Update(biggin.CenterEast + 29_500.0, biggin.CenterNorth, toActivate, toDeactivate);
        Assert.True(selector.IsActive(bigginIdx));
        Assert.Empty(toDeactivate);
        Assert.Empty(toActivate);

        selector.Update(biggin.CenterEast + 33_500.0, biggin.CenterNorth, toActivate, toDeactivate);
        Assert.True(selector.IsActive(bigginIdx));
        Assert.Empty(toDeactivate);

        selector.Update(biggin.CenterEast + 28_200.0, biggin.CenterNorth, toActivate, toDeactivate);
        Assert.True(selector.IsActive(bigginIdx));
        Assert.Empty(toActivate);
        Assert.Empty(toDeactivate);

        // Cross beyond 34 km unload radius -> deactivates.
        selector.Update(biggin.CenterEast + 34_500.0, biggin.CenterNorth, toActivate, toDeactivate);
        Assert.False(selector.IsActive(bigginIdx));
        Assert.Contains(bigginIdx, toDeactivate);

        // Verify --globe ECEF activation around Vienna-Aspern.
        int viennaIdx = Array.FindIndex(resolved, a => a.Id == "vienna-aspern");
        Assert.True(viennaIdx >= 0);
        AirfieldPlacementSpec vienna = resolved[viennaIdx];
        selector.Reset();
        var (vx, vy, vz) = AirfieldCatalog.GeodeticDegreesToEcef(vienna.Latitude, vienna.Longitude, 0.0);
        selector.UpdateEcef(vx, vy, vz, toActivate, toDeactivate, force: true);
        Assert.True(selector.IsActive(viennaIdx));
        Assert.Contains(viennaIdx, toActivate);
    }

    [Fact]
    public void PlacementSelectorEnforcesMaxActiveCapByClosestDistance()
    {
        var specs = new AirfieldSpec[4];
        for (int i = 0; i < 4; i++)
        {
            specs[i] = new AirfieldSpec(
                $"af-{i}", $"AF {i}", "France", "normandy-alg",
                49.0, 0.0, 0.0, IsDefault: false,
                ExactLocalEast: (i + 1) * 5_000.0, ExactLocalNorth: 0.0, ExactGridHeadingDeg: 0.0);
        }

        AirfieldPlacementSpec[] resolved = new AirfieldCatalog(specs).ResolveAll();
        var selector = new AirfieldPlacementSelector(
            resolved, loadRadiusMeters: 30_000.0, unloadRadiusMeters: 35_000.0, maxActiveAirfields: 2);
        var toActivate = new List<int>(4);
        var toDeactivate = new List<int>(4);

        // At east = 0: distances are 5 km, 10 km, 15 km, 20 km -> cap=2 keeps indices 0 and 1.
        selector.Update(0.0, 0.0, toActivate, toDeactivate, force: true);
        Assert.Equal(2, selector.ActiveCount);
        Assert.True(selector.IsActive(0));
        Assert.True(selector.IsActive(1));
        Assert.False(selector.IsActive(2));
        Assert.False(selector.IsActive(3));
    }

    [Fact]
    public void ZeroAllocationsInPhysicsAndStreamingQueries()
    {
        AirfieldPlacementSpec[] resolved = AirfieldCatalog.Load(LoadAirfieldsJson()).ResolveAll();
        var selector = new AirfieldPlacementSelector(resolved);
        var toActivate = new List<int>(8);
        var toDeactivate = new List<int>(8);
        AirfieldPlacementSpec biggin = resolved.First(a => a.Id == "raf-biggin-hill");
        var (bx, by, bz) = AirfieldCatalog.GeodeticDegreesToEcef(biggin.Latitude, biggin.Longitude);

        // Warm JIT before probing allocations.
        _ = AirfieldCatalog.IsInAnyClearZone(resolved, 700.0, 5420.0);
        _ = AirfieldCatalog.SurfaceLiftAt(resolved, 700.0, 5420.0);
        _ = AirfieldCatalog.DistanceSquaredFlat(in biggin, 700.0, 5420.0);
        _ = AirfieldCatalog.DistanceSquaredEcef(in biggin, bx, by, bz);
        selector.Update(700.0, 5420.0, toActivate, toDeactivate, force: true);
        selector.UpdateEcef(bx, by, bz, toActivate, toDeactivate, force: true);

        long clearBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = AirfieldCatalog.IsInAnyClearZone(resolved, 700.0, 5420.0);
            _ = AirfieldCatalog.IsInAnyClearZone(resolved, biggin.SpawnEast, biggin.SpawnNorth);
        });
        Assert.Equal(0L, clearBytes);

        long surfaceBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = AirfieldCatalog.SurfaceLiftAt(resolved, 700.0, 5420.0);
            _ = AirfieldCatalog.SurfaceLiftAt(resolved, biggin.SpawnEast, biggin.SpawnNorth);
        });
        Assert.Equal(0L, surfaceBytes);

        long selectorBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            selector.Update(700.0, 5420.0, toActivate, toDeactivate, force: true);
            selector.UpdateEcef(bx, by, bz, toActivate, toDeactivate, force: true);
            _ = selector.ClosestAirfieldIndexFlat(700.0, 5420.0);
        });
        Assert.Equal(0L, selectorBytes);
    }
}
