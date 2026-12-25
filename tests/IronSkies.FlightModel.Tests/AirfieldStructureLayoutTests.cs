using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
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
        AirfieldSurfaceProfile.DesertAlg,
        AirfieldSurfaceProfile.RafFighterSector,
        AirfieldSurfaceProfile.VvsPermanent,
        AirfieldSurfaceProfile.VvsForwardSteppe,
        AirfieldSurfaceProfile.RegiaAeronauticaMed,
        AirfieldSurfaceProfile.NordicForestStrip,
        AirfieldSurfaceProfile.AlpineValleyBase,
        AirfieldSurfaceProfile.WinterSnowStrip,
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
        Assert.Equal(39, AirfieldStructureLayout.Catalog.Count);

        foreach (AirfieldModelSpec spec in AirfieldStructureLayout.Catalog.Values)
        {
            string glb = Path.Combine(modelsDir, $"{spec.ModelId}.glb");
            string importSidecar = Path.Combine(modelsDir, $"{spec.ModelId}.glb.import");
            Assert.True(File.Exists(glb), $"Missing authored GLB: {glb}");
            Assert.True(File.Exists(importSidecar), $"Missing Godot .import sidecar: {importSidecar}");
            Assert.True(new FileInfo(glb).Length > 1000, $"GLB unexpectedly empty: {glb}");
            Assert.InRange(spec.Triangles, 50, 12500);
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
        Assert.Contains("casemate-bunker", algModels);
        Assert.Contains("french-house-ww2", algModels);

        var classAModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.RafBomberClassA)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("raf-t2-hangar", classAModels);
        Assert.Contains("raf-j-hangar", classAModels);
        Assert.Contains("raf-watch-office-12779", classAModels);

        var fliegerhorstModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.LuftwaffeFliegerhorst)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("lw-hangar", fliegerhorstModels);
        Assert.Contains("lw-flak-position", fliegerhorstModels);
        Assert.Contains("lw-control-building", fliegerhorstModels);
        Assert.Contains("casemate-bunker", fliegerhorstModels);

        var feldModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.LuftwaffeFeldflugplatz)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("lw-flak-position", feldModels);
        Assert.Contains("raf-blast-pen-camo", feldModels);
        Assert.Contains("casemate-bunker", feldModels);
        Assert.Contains("french-house-ww2", feldModels);

        var desertModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.DesertAlg)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("desert-sandbag-pen", desertModels);
        Assert.Contains("desert-tent-camp", desertModels);
        Assert.Contains("desert-stone-watchhouse", desertModels);
        Assert.DoesNotContain("raf-blister-hangar", desertModels);
        Assert.DoesNotContain("raf-nissen-hut", desertModels);

        var vvsModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.VvsPermanent)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("vvs-hangar-arch", vvsModels);
        Assert.Contains("vvs-kaponir", vvsModels);
        Assert.Contains("vvs-control-tower", vvsModels);

        var medModels = AirfieldStructureLayout.PlacementsFor(AirfieldSurfaceProfile.RegiaAeronauticaMed)
            .Select(p => p.ModelId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("ita-hangar-nervi", medModels);
        Assert.Contains("ita-palazzina-comando", medModels);
        Assert.Contains("med-stone-blast-pen", medModels);

        foreach (AirfieldSurfaceProfile profile in AllProfiles)
        {
            AirfieldProfileBudget budget = AirfieldStructureLayout.ComputeBudget(profile);
            Assert.InRange(budget.TotalTriangles, 5000, 65000);
            Assert.InRange(budget.BatchedDrawCalls, 15, 72);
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

    [Fact]
    public void PlannedPropsAreDeterministicClearOfRunwayAndNonOverlappingAcrossAllCataloguedAirfields()
    {
        string airfieldsJson = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json"));
        AirfieldCatalog catalog = AirfieldCatalog.Load(airfieldsJson);
        AirfieldProfileLibrary library = AirfieldProfileLibrary.Load(airfieldsJson);

        Assert.True(catalog.Specs.Count >= 950, $"Expected >= 950 airfields, got {catalog.Specs.Count}");

        foreach (AirfieldSpec airfield in catalog.Specs)
        {
            AirfieldSurfaceProfile profile = library.Resolve(theatreId: null, profileOverride: airfield.ProfileId);
            IReadOnlyList<AirfieldPropPlacement> first = AirfieldStructureLayout.PlanProps(
                profile, airfield.LengthMeters, airfield.WidthMeters, airfield.Id);
            IReadOnlyList<AirfieldPropPlacement> second = AirfieldStructureLayout.PlanProps(
                profile, airfield.LengthMeters, airfield.WidthMeters, airfield.Id);

            // Bit-identical determinism.
            Assert.Equal(first.Count, second.Count);
            for (int i = 0; i < first.Count; i++)
            {
                Assert.Equal(first[i], second[i]);
            }

            double halfW = airfield.WidthMeters * 0.5;
            var boxes = new List<(string Tag, double MinE, double MaxE, double MinN, double MaxN)>();

            // Include all GLB placements for overlap validation.
            foreach (AirfieldPlacement g in AirfieldStructureLayout.PlacementsFor(profile))
            {
                AirfieldModelSpec gSpec = AirfieldStructureLayout.Catalog[g.ModelId];
                (double he, double hn) = AirfieldStructureLayout.RotatedHalfExtents(
                    gSpec.HalfWidthMeters, gSpec.HalfLengthMeters, g.YawDeg);
                boxes.Add((g.Tag, g.EastOffset - he, g.EastOffset + he, g.Along - hn, g.Along + hn));
            }

            foreach (AirfieldPropPlacement p in first)
            {
                Assert.True(double.IsFinite(p.EastOffset) && double.IsFinite(p.Along) && double.IsFinite(p.YawDeg),
                    $"Non-finite prop coordinate in {airfield.Id}: {p.Tag}");

                AirfieldPropSpec spec = AirfieldStructureLayout.PropCatalog[p.Kind];
                (double he, double hn) = AirfieldStructureLayout.RotatedHalfExtents(
                    spec.HalfWidthMeters, spec.HalfLengthMeters, p.YawDeg);

                double minEdgeFromCenterline = System.Math.Abs(p.EastOffset) - he;
                Assert.True(
                    minEdgeFromCenterline >= halfW + AirfieldStructureLayout.MinRunwayEdgeClearanceMeters,
                    $"Airfield '{airfield.Id}' prop '{p.Tag}' encroaches on runway clearance ({minEdgeFromCenterline:F2} m < {halfW + AirfieldStructureLayout.MinRunwayEdgeClearanceMeters:F2} m).");

                double maxEdgeFromCenterline = System.Math.Abs(p.EastOffset) + he;
                Assert.True(
                    maxEdgeFromCenterline <= AirfieldStructureLayout.ClearZoneHalfWidthMeters - 2.0,
                    $"Airfield '{airfield.Id}' prop '{p.Tag}' exceeds clear zone ({maxEdgeFromCenterline:F2} m).");

                Assert.True(
                    p.Along - hn >= 0.0 && p.Along + hn <= airfield.LengthMeters,
                    $"Airfield '{airfield.Id}' prop '{p.Tag}' exceeds strip longitudinal bounds [0, {airfield.LengthMeters}].");

                if (!spec.IsGroundPad)
                {
                    boxes.Add((p.Tag, p.EastOffset - he, p.EastOffset + he, p.Along - hn, p.Along + hn));
                }
            }

            // Zero pairwise AABB overlaps across all non-pad props and GLB structures.
            for (int i = 0; i < boxes.Count; i++)
            {
                for (int j = i + 1; j < boxes.Count; j++)
                {
                    var a = boxes[i];
                    var b = boxes[j];
                    bool overlap = a.MinE < b.MaxE && a.MaxE > b.MinE && a.MinN < b.MaxN && a.MaxN > b.MinN;
                    Assert.False(overlap, $"Airfield '{airfield.Id}' overlap between '{a.Tag}' and '{b.Tag}'.");
                }
            }

            AirfieldPropBudget budget = AirfieldStructureLayout.ComputePropBudget(
                profile, airfield.LengthMeters, airfield.WidthMeters, airfield.Id);
            Assert.Equal(7, budget.BatchedDrawCalls);
            Assert.True(budget.RevetmentBays >= 6, $"Expected >= 6 E-pen bays on {airfield.Id}, got {budget.RevetmentBays}");
            Assert.True(budget.HardstandPads >= budget.RevetmentBays);
            Assert.Equal(4, budget.CornerAaPits);
            Assert.True(budget.PerimeterMarkers >= 12);
        }
    }

    [Fact]
    public void PlannedPropsCoverAllCategoriesSymmetryAndSlopedTerrainSeating()
    {
        foreach (AirfieldSurfaceProfile profile in AllProfiles)
        {
            IReadOnlyList<AirfieldPropPlacement> props = AirfieldStructureLayout.PlanProps(profile);
            var kinds = props.Select(p => p.Kind).ToHashSet();
            Assert.Equal(7, kinds.Count);

            // Verify 4 symmetric outer-corner AA pits.
            var aaPits = props.Where(p => p.Kind == AirfieldPropKind.SandbagAaPit).ToList();
            Assert.Equal(4, aaPits.Count);
            Assert.Equal(2, aaPits.Count(p => p.EastOffset < 0.0));
            Assert.Equal(2, aaPits.Count(p => p.EastOffset > 0.0));

            // Verify symmetric threshold markers at both ends.
            var threshMarkers = props
                .Where(p => p.Kind == AirfieldPropKind.PerimeterMarker && p.Tag.Contains("thresh"))
                .ToList();
            Assert.Equal(4, threshMarkers.Count);
            Assert.Equal(threshMarkers[0].EastOffset, -threshMarkers[1].EastOffset, 6);
            Assert.Equal(threshMarkers[2].EastOffset, -threshMarkers[3].EastOffset, 6);
        }

        // Verify sloped terrain seating for ground pads and props produces finite normals and clamped tilt.
        Func<double, double, double> alpineSlope = (e, n) => 420.0 + 0.06 * e - 0.04 * n;
        foreach (AirfieldPropSpec spec in AirfieldStructureLayout.PropCatalog.Values)
        {
            AirfieldSeatingResult seat = AirfieldStructureLayout.ComputePropSeating(
                alpineSlope, east: 100.0, north: 200.0, yawDeg: 35.0, spec);
            Assert.True(double.IsFinite(seat.BaseY));
            Assert.True(double.IsFinite(seat.NormalX) && double.IsFinite(seat.NormalY) && double.IsFinite(seat.NormalZ));
            double normLen = System.Math.Sqrt(
                seat.NormalX * seat.NormalX + seat.NormalY * seat.NormalY + seat.NormalZ * seat.NormalZ);
            Assert.InRange(normLen, 0.9999, 1.0001);
            Assert.InRange(seat.NormalY, 0.98, 1.0);
        }
    }

    [Fact]
    public void SecondaryRunwayClearance_ExcludesCrossingStripEncroachmentFromProps()
    {
        var spec = new AirfieldSpec(
            Id: "test-tri",
            Name: "Test Triangular",
            Country: "GB",
            ProfileId: "raf-bomber-class-a",
            Latitude: 52.8,
            Longitude: 0.4,
            HeadingDeg: 0.0,
            LengthMeters: 1600.0,
            WidthMeters: 45.0,
            Runways: new[]
            {
                new AirfieldRunwaySpec("rwy-00", 52.8, 0.4, 0.0, 1600.0, 45.0),
                new AirfieldRunwaySpec("rwy-06", 52.8, 0.4, 60.0, 1200.0, 45.0),
            });
        AirfieldPlacementSpec placement = AirfieldCatalog.Resolve(spec);

        // Along x = +80, along = 800 + 80 / tan(60 deg) = 846.19 lies directly on secondary strip centreline -> blocked.
        Assert.False(AirfieldStructureLayout.IsClearOfSecondaryRunways(
            in placement, localX: 80.0, localAlong: 846.19, halfWidthX: 2.0, halfLengthY: 2.0, yawDeg: 0.0));
        // Far away in southeast clear quadrant -> clear.
        Assert.True(AirfieldStructureLayout.IsClearOfSecondaryRunways(
            in placement, localX: 120.0, localAlong: 200.0, halfWidthX: 2.0, halfLengthY: 2.0, yawDeg: 0.0));

        IReadOnlyList<AirfieldPropPlacement> planned = AirfieldStructureLayout.PlanProps(
            AirfieldSurfaceProfile.RafBomberClassA,
            placement.LengthMeters,
            placement.WidthMeters,
            placement.Id,
            placement);
        foreach (AirfieldPropPlacement prop in planned)
        {
            AirfieldPropSpec pSpec = AirfieldStructureLayout.PropCatalog[prop.Kind];
            Assert.True(
                AirfieldStructureLayout.IsClearOfSecondaryRunways(
                    in placement, prop.EastOffset, prop.Along, pSpec.HalfWidthMeters, pSpec.HalfLengthMeters, prop.YawDeg),
                $"Prop {prop.Tag} encroaches secondary runway.");
        }
    }
}
