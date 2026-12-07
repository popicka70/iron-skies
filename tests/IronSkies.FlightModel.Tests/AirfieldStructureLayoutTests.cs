using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class AirfieldStructureLayoutTests
{
    private static readonly AirfieldSurfaceProfile[] AllProfiles =
    {
        AirfieldSurfaceProfile.NormandyAlg,
        AirfieldSurfaceProfile.RafBomberClassA,
        AirfieldSurfaceProfile.LuftwaffeFliegerhorst,
        AirfieldSurfaceProfile.LuftwaffeFeldflugplatz,
    };

    private static string RepoRoot()
    {
        string? dir = AppContext.BaseDirectory;
        while (dir is not null)
        {
            if (Directory.Exists(Path.Combine(dir, "game", "assets", "airfields", "models")))
            {
                return dir;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        throw new InvalidOperationException("Could not locate repository root from test directory.");
    }

    [Fact]
    public void EveryCatalogModelHasShippedGlbAndValidMetrics()
    {
        string modelsDir = Path.Combine(RepoRoot(), "game", "assets", "airfields", "models");
        Assert.Equal(19, AirfieldStructureLayout.Catalog.Count);

        foreach (AirfieldModelSpec spec in AirfieldStructureLayout.Catalog.Values)
        {
            string glb = Path.Combine(modelsDir, $"{spec.ModelId}.glb");
            Assert.True(File.Exists(glb), $"Missing authored GLB: {glb}");
            Assert.True(new FileInfo(glb).Length > 1000, $"GLB unexpectedly empty: {glb}");
            Assert.InRange(spec.Triangles, 50, 3000);
            Assert.InRange(spec.MaterialSurfaces, 1, 6);
            Assert.True(spec.HalfWidthMeters > 0.0 && spec.HalfLengthMeters > 0.0);
        }
    }

    [Fact]
    public void AllProfilesStayClearOfRunwayInsideClearZoneAndNonOverlapping()
    {
        foreach (AirfieldSurfaceProfile profile in AllProfiles)
        {
            IReadOnlyList<AirfieldPlacement> placements = AirfieldStructureLayout.PlacementsFor(profile);
            Assert.NotEmpty(placements);

            var boxes = new List<(string Tag, double MinE, double MaxE, double MinN, double MaxN)>();
            foreach (AirfieldPlacement p in placements)
            {
                Assert.True(
                    AirfieldStructureLayout.Catalog.TryGetValue(p.ModelId, out AirfieldModelSpec? spec),
                    $"Unknown model '{p.ModelId}' in profile '{profile.Id}'");

                (double he, double hn) = AirfieldStructureLayout.RotatedHalfExtents(
                    spec!.HalfWidthMeters, spec.HalfLengthMeters, p.YawDeg);

                double minEdgeFromCenterline = System.Math.Abs(p.EastOffset) - he;
                Assert.True(
                    minEdgeFromCenterline >= AirfieldStructureLayout.RunwayHalfWidthMeters + AirfieldStructureLayout.MinRunwayEdgeClearanceMeters,
                    $"Profile '{profile.Id}' item '{p.Tag}' ({p.ModelId}) intrudes within " +
                    $"{minEdgeFromCenterline - AirfieldStructureLayout.RunwayHalfWidthMeters:F1} m of runway edge.");

                double maxEdgeFromCenterline = System.Math.Abs(p.EastOffset) + he;
                Assert.True(
                    maxEdgeFromCenterline <= AirfieldStructureLayout.ClearZoneHalfWidthMeters - 2.0,
                    $"Profile '{profile.Id}' item '{p.Tag}' reaches {maxEdgeFromCenterline:F1} m outside clear zone.");

                Assert.True(
                    p.Along - hn >= 0.0 && p.Along + hn <= AirfieldStructureLayout.RunwayLengthMeters,
                    $"Profile '{profile.Id}' item '{p.Tag}' extends beyond runway longitudinal span [0, 1200].");

                boxes.Add((p.Tag, p.EastOffset - he, p.EastOffset + he, p.Along - hn, p.Along + hn));
            }

            // Verify zero pairwise AABB overlaps across every placed item in the profile.
            for (int i = 0; i < boxes.Count; i++)
            {
                for (int j = i + 1; j < boxes.Count; j++)
                {
                    var a = boxes[i];
                    var b = boxes[j];
                    bool overlap = a.MinE < b.MaxE && a.MaxE > b.MinE && a.MinN < b.MaxN && a.MaxN > b.MinN;
                    Assert.False(
                        overlap,
                        $"Profile '{profile.Id}' overlap between '{a.Tag}' and '{b.Tag}'.");
                }
            }
        }
    }

    [Fact]
    public void ProfilesContainRequiredHistoricalStructuresAndMeetBudgets()
    {
        var algModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.NormandyAlg)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("raf-blister-hangar", algModels);
        Assert.Contains("raf-nissen-hut", algModels);
        Assert.Contains("raf-bell-tent", algModels);
        Assert.Contains("raf-ridge-tent", algModels);
        Assert.Contains("raf-control-caravan", algModels);
        Assert.Contains("raf-signals-square", algModels);
        Assert.Contains("raf-fuel-bowser", algModels);
        Assert.Contains("raf-service-truck", algModels);
        Assert.Contains("raf-tractor", algModels);
        Assert.Contains("raf-blast-pen", algModels);
        Assert.Contains("raf-blast-pen-camo", algModels);
        Assert.Contains("raf-windsock", algModels);
        Assert.Contains("raf-dispersal-hut", algModels);
        Assert.Contains("raf-supply-stack", algModels);

        var classAModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.RafBomberClassA)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("raf-t2-hangar", classAModels);
        Assert.Contains("raf-watch-office-12779", classAModels);

        var fliegerhorstModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.LuftwaffeFliegerhorst)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("lw-hangar", fliegerhorstModels);
        Assert.Contains("lw-flak-position", fliegerhorstModels);
        Assert.Contains("lw-control-building", fliegerhorstModels);

        var feldModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.LuftwaffeFeldflugplatz)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("lw-flak-position", feldModels);
        Assert.Contains("raf-blast-pen-camo", feldModels);

        foreach (AirfieldSurfaceProfile profile in AllProfiles)
        {
            AirfieldProfileBudget budget = AirfieldStructureLayout.ComputeBudget(profile);
            Assert.InRange(budget.TotalTriangles, 5000, 32000);
            Assert.InRange(budget.BatchedDrawCalls, 15, 60);
        }
    }

    [Fact]
    public void SeatingKeepsBuildingsPlumbWithoutFloatingAndAlignsVehiclesToSlope()
    {
        // 3% east-rising slope: h(e, n) = 50 + 0.03 * e
        Func<double, double, double> gentleSlope = (e, _) => 50.0 + 0.03 * e;

        AirfieldModelSpec blister = AirfieldStructureLayout.Catalog["raf-blister-hangar"];
        AirfieldSeatingResult buildingSeat = AirfieldStructureLayout.ComputeSeating(
            gentleSlope, east: 0.0, north: 0.0, yawDeg: -90.0, blister);

        Assert.Equal(0.0, buildingSeat.NormalX, 6);
        Assert.Equal(1.0, buildingSeat.NormalY, 6);
        Assert.Equal(0.0, buildingSeat.NormalZ, 6);
        // Downhill corner is at e = -7.1 m -> hMin = 49.787 m; footing reaches baseY - 1.0 m < hMin.
        double hMin = 50.0 - 0.03 * 7.1;
        double hMax = 50.0 + 0.03 * 7.1;
        Assert.True(buildingSeat.BaseY - blister.FootingDepthMeters < hMin - 0.1);
        Assert.True(hMax - buildingSeat.BaseY <= 0.15);

        AirfieldModelSpec bowser = AirfieldStructureLayout.Catalog["raf-fuel-bowser"];
        AirfieldSeatingResult vehicleSeat = AirfieldStructureLayout.ComputeSeating(
            gentleSlope, east: 0.0, north: 0.0, yawDeg: 0.0, bowser);
        // On east-rising slope, normal tilts west (NormalX < 0).
        Assert.True(vehicleSeat.NormalX < -0.02);
        Assert.InRange(vehicleSeat.NormalY, 0.99, 1.0);
        Assert.Equal(50.0, vehicleSeat.BaseY, 3);

        // Extreme 40% slope must clamp tilt to <= 8 degrees (sin(8 deg) ~= 0.139).
        Func<double, double, double> steepSlope = (e, _) => 50.0 + 0.40 * e;
        AirfieldSeatingResult clamped = AirfieldStructureLayout.ComputeSeating(
            steepSlope, east: 0.0, north: 0.0, yawDeg: 0.0, bowser);
        double tiltDeg = System.Math.Acos(System.Math.Clamp(clamped.NormalY, -1.0, 1.0)) * (180.0 / System.Math.PI);
        Assert.InRange(tiltDeg, 7.5, 8.1);
    }

    [Fact]
    public void WindsockFollowsLiveWindDirectionAndFillsWithSpeed()
    {
        // Calm wind -> hangs limp (fill = 0) at default rest azimuth.
        var calm = new WeatherPreset("calm", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0);
        Vec3 calmWind = calm.WindAt(AirfieldWindsockModel.MastHeightMeters);
        AirfieldWindsockState calmState = AirfieldWindsockModel.Evaluate(
            calmWind.X, calmWind.Y, calm.TurbulenceAt(AirfieldWindsockModel.MastHeightMeters), 3.0, defaultYawRad: 0.44);
        Assert.Equal(0.0, calmState.Fill, 6);
        Assert.Equal(0.44, calmState.YawRad, 6);

        // Cardinal meteorological FROM directions -> sock points exact DOWNWIND (+X East = 0, -Z North = +pi/2).
        (double fromDeg, double expectedYawRad)[] cardinals =
        {
            (270.0, 0.0),                         // FROM West -> blows East (+X)
            (180.0, System.Math.PI * 0.5),        // FROM South -> blows North (-Z)
            (90.0,  System.Math.PI),              // FROM East -> blows West (-X)
            (0.0,   -System.Math.PI * 0.5),       // FROM North -> blows South (+Z)
        };
        foreach ((double fromDeg, double expectedYaw) in cardinals)
        {
            var preset = new WeatherPreset("test", 8.0, fromDeg, 0.142857, 300.0, 0.0, 150.0, 0.0);
            Vec3 w = preset.WindAt(AirfieldWindsockModel.MastHeightMeters);
            AirfieldWindsockState st = AirfieldWindsockModel.Evaluate(w.X, w.Y, 0.0, 1.0, 0.0);
            double delta = System.Math.Atan2(
                System.Math.Sin(st.YawRad - expectedYaw), System.Math.Cos(st.YawRad - expectedYaw));
            Assert.True(System.Math.Abs(delta) < 1e-4, $"FROM {fromDeg} deg: expected yaw {expectedYaw:F3}, got {st.YawRad:F3}");
        }

        // Fill rises monotonically across breezy (5 m/s) -> gusty (9 m/s) -> stormy (16 m/s).
        double[] speeds = { 0.0, 2.5, 5.0, 9.0, 16.0 };
        double prevFill = -1.0;
        foreach (double sp in speeds)
        {
            var preset = new WeatherPreset("s", sp, 240.0, 0.142857, 300.0, 0.0, 150.0, 0.0);
            Vec3 w = preset.WindAt(AirfieldWindsockModel.MastHeightMeters);
            AirfieldWindsockState st = AirfieldWindsockModel.Evaluate(w.X, w.Y, 0.0, 0.0, 0.0);
            Assert.True(st.Fill > prevFill, $"Expected monotonic fill at {sp} m/s: {st.Fill} <= {prevFill}");
            prevFill = st.Fill;
        }
        Assert.InRange(prevFill, 0.96, 1.0);
    }
}
