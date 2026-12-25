using System.Globalization;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0021 frame-aware structure obstacle queries and damage resolution in globe mode:
/// origin offset, UTM grid convergence, Earth curvature, EGM2008 geoid undulation (h = H + N),
/// conformal horizontal scale in <see cref="IDestructibleObstacleField.QueryRadius"/>,
/// <see cref="AircraftSimulator"/> crash detection, <see cref="StructureDamageResolver"/>
/// ordnance hits/blast resolution, zero heap allocations (<see cref="AllocationProbe"/>),
/// and flat-mode bit-identity invariance.
/// </summary>
public sealed class GlobeStructureObstacleTests
{
    private const double OriginEasting = 691506.364;
    private const double OriginNorthing = 5455241.9;
    private const double Dt = 1.0 / 240.0;

    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    private sealed class ConstantGround : IGroundSurface
    {
        private readonly double _heightMsl;

        public ConstantGround(double heightMsl) => _heightMsl = heightMsl;

        public double HeightAt(double eastMeters, double northMeters) => _heightMsl;
    }

    private sealed class ConstantCurvedGround : ICurvedGroundSurface
    {
        private readonly double _heightMsl;
        private readonly GlobeDatum _datum;
        private readonly double _originEasting;
        private readonly double _originNorthing;

        public ConstantCurvedGround(
            double heightMsl,
            GlobeDatum datum,
            double originEasting = OriginEasting,
            double originNorthing = OriginNorthing)
        {
            _heightMsl = heightMsl;
            _datum = datum;
            _originEasting = originEasting;
            _originNorthing = originNorthing;
        }

        public Frame IntegrationFrame { get; set; }

        public GroundContact ContactAt(Vec3 point)
        {
            Vec3 ecef = IntegrationFrame.ToEcef(point);
            Geodetic geo = FromEcef(ecef);
            Geodetic surfaceGeo = _datum.ToEllipsoidal(geo with { Height = _heightMsl });
            Vec3 surfaceEcef = ToEcef(surfaceGeo);
            var (s, c) = SinCos(geo.Latitude);
            var (sl, cl) = SinCos(geo.Longitude);
            Vec3 normalEcef = new(c * cl, c * sl, s);
            return new GroundContact(
                IntegrationFrame.ToLocal(surfaceEcef),
                IntegrationFrame.ToLocalVector(normalEcef));
        }

        public double HeightAt(double eastMeters, double northMeters) =>
            ContactAt(new Vec3(eastMeters, northMeters, 0.0)).Point.Z;
    }

    private sealed class IdentityMapper : IObstacleCoordinateMapper
    {
        public bool TryToObstacleSpace(
            Vec3 callerPoint, out Vec3 obstaclePoint, out double horizontalScale)
        {
            obstaclePoint = callerPoint;
            horizontalScale = 1.0;
            return true;
        }
    }

    private sealed class EcefTestCombatFrame : ICombatFrame
    {
        public Frame Frame { get; set; }

        public Vec3 ToWorldPoint(Vec3 local) => Frame.ToEcef(local);
        public Vec3 ToWorldVector(Vec3 local) => Frame.ToEcefVector(local);
        public Vec3 ToLocalPoint(Vec3 world) => Frame.ToLocal(world);
        public Vec3 ToLocalVector(Vec3 world) => Frame.ToLocalVector(world);

        public Vec3 Acceleration(Vec3 world, Vec3 velocity, out double atmosphereAltitude)
        {
            Geodetic geo = FromEcef(world);
            var (s, c) = SinCos(geo.Latitude);
            var (sl, cl) = SinCos(geo.Longitude);
            Vec3 up = new(c * cl, c * sl, s);
            double undulation = Datum.Undulation(geo.Latitude, geo.Longitude);
            atmosphereAltitude = GlobeDatum.GeopotentialAltitude(
                geo.Latitude, geo.Height - undulation, undulation);
            return -up * GlobeDatum.NormalGravity(geo.Latitude, geo.Height);
        }

        public bool TryGroundContact(Vec3 world, out Vec3 contact)
        {
            contact = world;
            return false;
        }
    }

    private static (double East, double North) TheatreLocalFromDeg(double latDeg, double lonDeg)
    {
        Utm utm = Project(Geodetic.FromDegrees(latDeg, lonDeg));
        return (utm.East - OriginEasting, utm.North - OriginNorthing);
    }

    private static Vec3 EcefFromTheatreLocal(double east, double north, double heightMsl)
    {
        Geodetic geo = Unproject(OriginEasting + east, OriginNorthing + north, heightMsl);
        return ToEcef(Datum.ToEllipsoidal(geo));
    }

    private static string CreateTestBundle(
        int cellX,
        int cellY,
        double landmarkEast,
        double landmarkNorth,
        ulong landmarkKey,
        double landmarkHeightM = 60.0)
    {
        string tempRoot = Path.Combine(
            Path.GetTempPath(), $"iron-skies-0021-obs-{Guid.NewGuid():N}");
        string bundleDir = Path.Combine(tempRoot, "test-globe", "structures");
        Directory.CreateDirectory(bundleDir);

        string fixtureBin = Path.Combine(
            AppContext.BaseDirectory, "structures", "obstacle-fixture.bin");
        string cellFile = string.Create(CultureInfo.InvariantCulture, $"c_{cellX}_{cellY}.bin");
        File.Copy(fixtureBin, Path.Combine(bundleDir, cellFile));

        File.WriteAllText(Path.Combine(bundleDir, "manifest.json"), $$"""
            {
              "version": 2,
              "cellSizeMeters": 2000.0,
              "registry": ["test-globe"],
              "cells": [
                { "x": {{cellX}}, "y": {{cellY}}, "file": "{{cellFile}}" }
              ]
            }
            """);

        string lmEastStr = landmarkEast.ToString("R", CultureInfo.InvariantCulture);
        string lmNorthStr = landmarkNorth.ToString("R", CultureInfo.InvariantCulture);
        string lmHeightStr = landmarkHeightM.ToString("R", CultureInfo.InvariantCulture);
        string r0E = (landmarkEast - 5.0).ToString("R", CultureInfo.InvariantCulture);
        string r1E = (landmarkEast + 5.0).ToString("R", CultureInfo.InvariantCulture);
        string r0N = (landmarkNorth - 5.0).ToString("R", CultureInfo.InvariantCulture);
        string r1N = (landmarkNorth + 5.0).ToString("R", CultureInfo.InvariantCulture);

        File.WriteAllText(Path.Combine(bundleDir, "landmarks.json"), $$"""
            {
              "version": 1,
              "landmarks": [
                {
                  "key": {{landmarkKey}},
                  "id": "test-globe-belfry",
                  "kind": "belfry",
                  "style": "",
                  "height_m": {{lmHeightStr}},
                  "width_m": 10.0,
                  "shaft_m": 40.0,
                  "centre": [{{lmEastStr}}, {{lmNorthStr}}],
                  "ring": [
                    [{{r0E}}, {{r0N}}],
                    [{{r1E}}, {{r0N}}],
                    [{{r1E}}, {{r1N}}],
                    [{{r0E}}, {{r1N}}]
                  ]
                }
              ]
            }
            """);

        return tempRoot;
    }

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id);

    // ------------------------------------------------------------------ 1. Geodetic / Convergence / Curvature / Geoid

    /// <summary>
    /// <see cref="IObstacleField.MayHitWithin"/> lets the simulator skip the airframe's segments: it must
    /// say "maybe" for every sphere that holds a segment with a hit, and "no" well above the roofs.
    /// </summary>
    private static void AssertEarlyOutNeverHidesAHit(IObstacleField field, Func<double, double, double, Vec3> at)
    {
        var random = new Random(109);
        int hits = 0;
        for (int i = 0; i < 4000; i++)
        {
            (double east, double north) = i % 2 == 0 ? (100.0, 200.0) : (500.0, 500.0);
            east += (random.NextDouble() - 0.5) * 60.0;
            north += (random.NextDouble() - 0.5) * 60.0;
            double height = random.NextDouble() * 90.0;
            Vec3 centre = at(east, north, height);
            double radius = 2.0 + random.NextDouble() * 20.0;
            Vec3 direction = new Vec3(
                random.NextDouble() - 0.5, random.NextDouble() - 0.5, random.NextDouble() - 0.5).NormalizedOrZero();
            bool hit = field.SegmentHits(centre - direction * radius, centre + direction * radius, out _);
            Assert.False(hit && !field.MayHitWithin(centre, radius), $"hidden hit at {east}, {north}, {height}");
            hits += hit ? 1 : 0;
        }

        Assert.True(hits > 100, $"only {hits} hits");
        Assert.False(field.MayHitWithin(at(300.0, 300.0, 400.0), 15.0));
        Assert.True(field.MayHitWithin(at(100.0, 200.0, 5.0), 15.0));
    }

    [Theory]
    [InlineData("Normandy", 49.18, -0.37)]
    [InlineData("Milan", 45.46, 9.19)]
    [InlineData("Rhine", 50.11, 8.68)]
    [InlineData("Prague", 50.09, 14.40)]
    public void GlobeObstacleField_BuildingAndLandmarkHitAndMiss_AcrossEurope(
        string siteName, double latDeg, double lonDeg)
    {
        _ = siteName;
        const double groundMsl = 220.0;
        (double siteEast, double siteNorth) = TheatreLocalFromDeg(latDeg, lonDeg);
        int cellX = (int)DeterministicMath.Floor(siteEast / 2000.0);
        int cellY = (int)DeterministicMath.Floor(siteNorth / 2000.0);

        // fixture record sits at local (100, 200) inside the cell, height 8 + gable 5 = 13 m above ground.
        double buildingEast = cellX * 2000.0 + 100.0;
        double buildingNorth = cellY * 2000.0 + 200.0;
        double landmarkEast = cellX * 2000.0 + 500.0;
        double landmarkNorth = cellY * 2000.0 + 500.0;
        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0x0000_BEEFUL;

        string root = CreateTestBundle(cellX, cellY, landmarkEast, landmarkNorth, lmKey, landmarkHeightM: 60.0);
        try
        {
            StructureObstacleField field = StructureObstacleField.Discover(
                root, new ConstantGround(groundMsl))!;
            Assert.NotNull(field);

            var ecefField = new FrameProjectedObstacleField(
                field, new GlobeEcefObstacleMapper(OriginEasting, OriginNorthing, Datum));

            // Prewarm via ECEF around the cell centre.
            Vec3 cellCentreEcef = EcefFromTheatreLocal(
                cellX * 2000.0 + 300.0, cellY * 2000.0 + 300.0, groundMsl + 10.0);
            ecefField.Prewarm(cellCentreEcef, 1000.0);
            Assert.True(field.LoadedCells >= 1);

            // 1) Building hit in ECEF (geoid N != 0, curvature != 0, origin offset != 0).
            Vec3 bldInsideEcef = EcefFromTheatreLocal(buildingEast, buildingNorth, groundMsl + 8.0);
            Vec3 bldAboveRoofEcef = EcefFromTheatreLocal(buildingEast, buildingNorth, groundMsl + 16.0);
            Assert.True(ecefField.Intersects(bldInsideEcef));
            Assert.False(ecefField.Intersects(bldAboveRoofEcef));

            // Check that ignoring geoid undulation N (passing raw H without +N, i.e. querying at H - N)
            // would wrongly miss/fail: verify that H + 8 + N hits while H + 8 (ellipsoidal = H, so MSL = H - N) misses!
            Geodetic rawNoGeoid = Unproject(OriginEasting + buildingEast, OriginNorthing + buildingNorth, groundMsl + 8.0);
            Assert.False(ecefField.Intersects(ToEcef(rawNoGeoid)));

            AssertEarlyOutNeverHidesAHit(
                ecefField,
                (east, north, height) => EcefFromTheatreLocal(
                    cellX * 2000.0 + east, cellY * 2000.0 + north, groundMsl + height));

            // 2) Landmark hit & miss at 55 m AGL vs 63 m AGL.
            Vec3 lmInsideEcef = EcefFromTheatreLocal(landmarkEast, landmarkNorth, groundMsl + 55.0);
            Vec3 lmAboveEcef = EcefFromTheatreLocal(landmarkEast, landmarkNorth, groundMsl + 63.0);
            Assert.True(ecefField.Intersects(lmInsideEcef));
            Assert.False(ecefField.Intersects(lmAboveEcef));

            // 3) Swept segment in local tangent frame rotated by convergence (gamma != 0 at Milan/Rhine/Prague).
            Geodetic lmGeo = Datum.ToEllipsoidal(
                Unproject(OriginEasting + landmarkEast, OriginNorthing + landmarkNorth, groundMsl + 30.0));
            Utm lmUtm = Project(lmGeo);
            Frame localFrame = Tangent(lmGeo, lmUtm.Convergence);
            var tangentField = new FrameProjectedObstacleField(
                field,
                new GlobeTangentObstacleMapper(localFrame, OriginEasting, OriginNorthing, Datum));

            // Fly along grid-east in localFrame (which is rotated by convergence relative to true east).
            // The landmark footprint is 10 m wide (±5 m in UTM), so physical half-width is 5 / k.
            double halfPhys = 5.0 / lmUtm.Scale;
            Assert.True(tangentField.SegmentHits(
                new Vec3(-20.0, 0.0, 0.0),
                new Vec3(20.0, 0.0, 0.0),
                out double hitT));
            Assert.InRange(hitT, 0.0, 1.0);

            // Offset north by halfPhys + 2 m -> clean miss.
            Assert.False(tangentField.SegmentHits(
                new Vec3(-20.0, halfPhys + 2.0, 0.0),
                new Vec3(20.0, halfPhys + 2.0, 0.0),
                out _));

            // Verify convergence rotation itself matters: moving in TRUE east (unrotated tangent)
            // by 50 m along a narrow 10 m corridor misses the rotated corridor at Prague/Milan/Rhine!
            if (DeterministicMath.Abs(lmUtm.Convergence) > 0.05)
            {
                Frame unrotatedFrame = Tangent(lmGeo, 0.0);
                var unrotatedField = new FrameProjectedObstacleField(
                    field,
                    new GlobeTangentObstacleMapper(unrotatedFrame, OriginEasting, OriginNorthing, Datum));
                // At 50 m east in true-east frame, UTM north shifts by ~50 * sin(gamma) ≈ 11 m (> 5 m half-width).
                Assert.False(unrotatedField.Intersects(new Vec3(50.0, 0.0, 0.0)));
                // Whereas in convergence-aligned localFrame, (50, 0, 0) stays on the UTM east line;
                // verify a 50 m long corridor box oriented along UTM east is hit by localFrame and missed by unrotatedFrame.
                var corridorIndex = new ObstacleIndex(new[]
                {
                    new ObstacleBox(landmarkEast, landmarkNorth, 0.0, 60.0, 2.0, groundMsl, groundMsl + 40.0),
                });
                var corridorAligned = new FrameProjectedObstacleField(
                    corridorIndex,
                    new GlobeTangentObstacleMapper(localFrame, OriginEasting, OriginNorthing, Datum));
                var corridorUnrotated = new FrameProjectedObstacleField(
                    corridorIndex,
                    new GlobeTangentObstacleMapper(unrotatedFrame, OriginEasting, OriginNorthing, Datum));
                Assert.True(corridorAligned.Intersects(new Vec3(50.0, 0.0, 0.0)));
                Assert.False(corridorUnrotated.Intersects(new Vec3(50.0, 0.0, 0.0)));
            }
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void GlobeObstacleField_EarthCurvatureDrop_HandledOverFiveKilometreTangentStep()
    {
        // At 5 km horizontally along a tangent frame at Prague, Earth curvature drops the
        // ellipsoid by d^2 / (2R) ≈ 5000^2 / (2 * 6371000) ≈ 1.96 m.
        // A point at tangent z = 0 is ~1.96 m ABOVE the curved surface (h ≈ ground + N + 1.96),
        // so a building whose roof ends at ground + 1.0 m MUST be missed at z = 0,
        // whereas a point at z = -1.5 m (still 0.46 m above ground) MUST hit a 1.0 m tall box.
        const double groundMsl = 200.0;
        (double siteEast, double siteNorth) = TheatreLocalFromDeg(50.09, 14.40);
        Geodetic originGeo = Datum.ToEllipsoidal(
            Unproject(OriginEasting + siteEast, OriginNorthing + siteNorth, groundMsl));
        Utm originUtm = Project(originGeo);
        Frame tangentOrigin = Tangent(originGeo, originUtm.Convergence);

        // Place box 5000 physical metres grid-east of tangentOrigin.
        Vec3 targetEcef = tangentOrigin.ToEcef(new Vec3(5000.0, 0.0, 0.0));
        Geodetic targetGeo = FromEcef(targetEcef);
        Utm targetUtm = Project(targetGeo);
        double targetEast = targetUtm.East - OriginEasting;
        double targetNorth = targetUtm.North - OriginNorthing;

        // Box extends from groundMsl to groundMsl + 1.0 m (below the ~1.96 m curvature rise of z=0).
        var index = new ObstacleIndex(new[]
        {
            new ObstacleBox(targetEast, targetNorth, 0.0, 50.0, 50.0, groundMsl - 1.0, groundMsl + 1.0),
        });
        var projected = new FrameProjectedObstacleField(
            index,
            new GlobeTangentObstacleMapper(tangentOrigin, OriginEasting, OriginNorthing, Datum));

        // Tangent z = 0 is ~1.96 m MSL above groundMsl -> above the 1.0 m roof -> miss!
        Assert.False(projected.Intersects(new Vec3(5000.0, 0.0, 0.0)));
        // Tangent z = -1.5 is ~0.46 m above groundMsl -> inside [groundMsl - 1, groundMsl + 1] -> hit!
        Assert.True(projected.Intersects(new Vec3(5000.0, 0.0, -1.5)));
    }

    [Fact]
    public void AircraftSimulator_InGlobeTangentFrame_CrashesIntoBuildingAtPrague_AndFliesCleanlyAbove()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk9");
        const double groundMsl = 220.0;
        (double siteEast, double siteNorth) = TheatreLocalFromDeg(50.09, 14.40);
        int cellX = (int)DeterministicMath.Floor(siteEast / 2000.0);
        int cellY = (int)DeterministicMath.Floor(siteNorth / 2000.0);
        double buildingEast = cellX * 2000.0 + 100.0;
        double buildingNorth = cellY * 2000.0 + 200.0;

        string root = CreateTestBundle(
            cellX, cellY, buildingEast + 400.0, buildingNorth + 400.0,
            StructureIdentity.LandmarkKeyBase | 0xA1B2UL);
        try
        {
            StructureObstacleField field = StructureObstacleField.Discover(
                root, new ConstantGround(groundMsl))!;
            field.Prewarm(buildingEast, buildingNorth, 1000.0);

            bool RunPass(double altitudeAgl)
            {
                // Spawn 30 m grid-west of building at (buildingEast - 30, buildingNorth), flying grid-east (heading pi/2).
                Geodetic startGeo = Datum.ToEllipsoidal(
                    Unproject(OriginEasting + buildingEast - 30.0, OriginNorthing + buildingNorth,
                        groundMsl + altitudeAgl));
                Utm startUtm = Project(startGeo);
                Frame frame = Tangent(startGeo, startUtm.Convergence);

                var mapper = new GlobeTangentObstacleMapper(frame, OriginEasting, OriginNorthing, Datum);
                var ground = new ConstantCurvedGround(groundMsl, Datum) { IntegrationFrame = frame };
                var state = AircraftState.CreateAirborne(
                    def, altitudeMeters: 0.0, speedMs: 140.0, headingRad: DeterministicMath.HalfPi,
                    eastMeters: 0.0, northMeters: 0.0);
                var obstacles = new FrameProjectedObstacleField(field, mapper);
                var sim = new AircraftSimulator(def, state, ground, obstacles: obstacles);

                Vec3 ecefPos = frame.Origin;
                Vec3 ecefVel = frame.ToEcefVector(sim.State.VelocityEnu);
                Vec3 fwd = frame.ToEcefVector(sim.State.Orientation.Rotate(Vec3.UnitX));
                Vec3 right = frame.ToEcefVector(sim.State.Orientation.Rotate(Vec3.UnitY));
                Vec3 down = frame.ToEcefVector(sim.State.Orientation.Rotate(Vec3.UnitZ));

                var controls = new Controls(Throttle: 0.7, GearDown: 0.0, Mixture: 0.9);
                for (int tick = 0; tick < 120 && !sim.Crashed; tick++)
                {
                    Geodetic g = FromEcef(ecefPos);
                    Utm u = Project(g);
                    Frame stepFrame = Tangent(g, u.Convergence) with { Origin = ecefPos };
                    mapper.Frame = stepFrame;
                    ground.IntegrationFrame = stepFrame;

                    Vec3 localVel = stepFrame.ToLocalVector(ecefVel);
                    Quat localQuat = OrientationFromAxes(
                        stepFrame.ToLocalVector(fwd),
                        stepFrame.ToLocalVector(right),
                        stepFrame.ToLocalVector(down));
                    sim.ReframePose(Vec3.Zero, localVel, localQuat);
                    sim.Step(controls, Dt);

                    ecefPos = stepFrame.ToEcef(sim.State.Position);
                    ecefVel = stepFrame.ToEcefVector(sim.State.VelocityEnu);
                    fwd = stepFrame.ToEcefVector(sim.State.Orientation.Rotate(Vec3.UnitX));
                    right = stepFrame.ToEcefVector(sim.State.Orientation.Rotate(Vec3.UnitY));
                    down = stepFrame.ToEcefVector(sim.State.Orientation.Rotate(Vec3.UnitZ));
                }

                return sim.Crashed;
            }

            // Building roof top is groundMsl + 13 m -> 6 m AGL crashes, 35 m AGL clears cleanly.
            Assert.True(RunPass(6.0));
            Assert.False(RunPass(35.0));
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }

    private static Quat OrientationFromAxes(Vec3 x, Vec3 y, Vec3 z)
    {
        double trace = x.X + y.Y + z.Z;
        if (trace > 0.0)
        {
            double s = 2.0 * DeterministicMath.Sqrt(1.0 + trace);
            return new Quat((y.Z - z.Y) / s, (z.X - x.Z) / s, (x.Y - y.X) / s, s / 4.0).Normalized();
        }
        if (x.X >= y.Y && x.X >= z.Z)
        {
            double s = 2.0 * DeterministicMath.Sqrt(1.0 + x.X - y.Y - z.Z);
            return new Quat(s / 4.0, (x.Y + y.X) / s, (x.Z + z.X) / s, (y.Z - z.Y) / s).Normalized();
        }
        if (y.Y >= z.Z)
        {
            double s = 2.0 * DeterministicMath.Sqrt(1.0 + y.Y - x.X - z.Z);
            return new Quat((x.Y + y.X) / s, s / 4.0, (y.Z + z.Y) / s, (z.X - x.Z) / s).Normalized();
        }
        else
        {
            double s = 2.0 * DeterministicMath.Sqrt(1.0 + z.Z - x.X - y.Y);
            return new Quat((x.Z + z.X) / s, (y.Z + z.Y) / s, s / 4.0, (x.Y - y.X) / s).Normalized();
        }
    }

    // ------------------------------------------------------------------ 2. Ordnance & StructureDamageResolver in Globe Mode

    [Fact]
    public void StructureDamageResolver_GlobeMode_AccountsForConformalScaleAndBreachQuadrant()
    {
        // Use eastern point (44° N, 35° E) where UTM30 scale k ≈ 1.11515 (11.5% horizontal stretch).
        // A bomb detonating 18.5 physical metres west of a building with damageRadiusM = 10.0 m
        // (outerRadius 2R = 20.0 m) has UTM distance 18.5 * 1.11515 ≈ 20.63 m > 20.0 m.
        // Without scale correction, QueryRadius would miss it completely; with conformal scale,
        // DistanceM ≈ 18.5 m <= 20.0 m and the building takes blast damage with West breach (3).
        const double groundMsl = 100.0;
        (double siteEast, double siteNorth) = TheatreLocalFromDeg(44.0, 35.0);
        int cellX = (int)DeterministicMath.Floor(siteEast / 2000.0);
        int cellY = (int)DeterministicMath.Floor(siteNorth / 2000.0);
        double buildingEast = cellX * 2000.0 + 100.0;
        double buildingNorth = cellY * 2000.0 + 200.0;

        // fixture record: halfLength = 10 m? Let's verify exact half-extent by decoding obstacle-fixture.bin.
        byte[] fixtureBytes = File.ReadAllBytes(
            Path.Combine(AppContext.BaseDirectory, "structures", "obstacle-fixture.bin"));
        ObstacleBox[] decoded = StructureObstacles.FromCell(
            StructureCell.Decode(fixtureBytes), cellX * 2000.0, cellY * 2000.0,
            new ConstantGround(groundMsl));
        ObstacleBox bldBox = decoded[0];

        Geodetic bldGeo = Unproject(OriginEasting + bldBox.CentreEast, OriginNorthing + bldBox.CentreNorth, groundMsl);
        Utm bldUtm = Project(bldGeo);
        double k = bldUtm.Scale;
        Assert.InRange(k, 1.10, 1.13);

        string root = CreateTestBundle(
            cellX, cellY, buildingEast + 400.0, buildingNorth + 400.0,
            StructureIdentity.LandmarkKeyBase | 0xD00DUL);
        try
        {
            StructureObstacleField field = StructureObstacleField.Discover(
                root, new ConstantGround(groundMsl))!;
            var destruction = new WorldDestructionState();
            field.DamageReader = destruction;

            var ecefField = new FrameProjectedObstacleField(
                field, new GlobeEcefObstacleMapper(OriginEasting, OriginNorthing, Datum));
            var resolver = new StructureDamageResolver(ecefField, destruction);

            // Place detonation 18.5 physical metres outward along the building's west-facing long axis (-Cos, -Sin).
            double alongOffsetUtm = bldBox.HalfLength + 18.5 * k;
            Vec3 detEcef = EcefFromTheatreLocal(
                bldBox.CentreEast - bldBox.Cos * alongOffsetUtm,
                bldBox.CentreNorth - bldBox.Sin * alongOffsetUtm,
                groundMsl + 5.0);

            ecefField.Prewarm(detEcef, 1000.0);

            Span<ObstacleRadiusHit> hits = stackalloc ObstacleRadiusHit[16];
            int count = ecefField.QueryRadius(detEcef, 20.0, hits);
            Assert.Equal(1, count);
            Assert.InRange(hits[0].DistanceM, 18.0, 19.0);

            // Detonation at 20.5 physical metres away must miss.
            double missOffsetUtm = bldBox.HalfLength + 20.5 * k;
            Vec3 missEcef = EcefFromTheatreLocal(
                bldBox.CentreEast - bldBox.Cos * missOffsetUtm,
                bldBox.CentreNorth - bldBox.Sin * missOffsetUtm,
                groundMsl + 5.0);
            Assert.Equal(0, ecefField.QueryRadius(missEcef, 20.0, hits));

            // ResolveDetonation in ECEF damages the building and picks West breach (3).
            BlastResolutionSummary summary = resolver.ResolveDetonation(detEcef, 10.0, 500.0, tick: 1);
            Assert.Equal(1, summary.BuildingsDamaged);
            Assert.Equal(1, summary.StageTransitions);

            BuildingDamageFlags flags = destruction.GetBuildingFlags(
                cellX, cellY, bldBox.BuildingId,
                bldBox.CentreEast - cellX * 2000.0,
                bldBox.CentreNorth - cellY * 2000.0);
            Assert.True(flags.Stage >= DamageStage.Light);
            Assert.Equal((byte)3, flags.BreachVariant);
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void StoreSystem_InEcefCombatFrame_HitsAndDestroysGlobeLandmarkAndBuilding()
    {
        const double groundMsl = 150.0;
        (double siteEast, double siteNorth) = TheatreLocalFromDeg(45.46, 9.19); // Milan
        int cellX = (int)DeterministicMath.Floor(siteEast / 2000.0);
        int cellY = (int)DeterministicMath.Floor(siteNorth / 2000.0);
        double lmEast = cellX * 2000.0 + 500.0;
        double lmNorth = cellY * 2000.0 + 500.0;
        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0xCAFEUL;

        string root = CreateTestBundle(cellX, cellY, lmEast, lmNorth, lmKey, landmarkHeightM: 60.0);
        try
        {
            StructureObstacleField field = StructureObstacleField.Discover(
                root, new ConstantGround(groundMsl))!;
            var destruction = new WorldDestructionState();
            field.DamageReader = destruction;

            var ecefField = new FrameProjectedObstacleField(
                field, new GlobeEcefObstacleMapper(OriginEasting, OriginNorthing, Datum));
            var resolver = new StructureDamageResolver(ecefField, destruction);

            Vec3 lmCentreEcef = EcefFromTheatreLocal(lmEast, lmNorth, groundMsl + 30.0);
            ecefField.Prewarm(lmCentreEcef, 1000.0);

            // Direct segment hit in ECEF through the landmark returns ECEF contact point.
            Vec3 fromEcef = EcefFromTheatreLocal(lmEast - 30.0, lmNorth, groundMsl + 30.0);
            Vec3 toEcef = EcefFromTheatreLocal(lmEast + 30.0, lmNorth, groundMsl + 30.0);
            Assert.True(resolver.TrySegmentHit(fromEcef, toEcef, out double hitT, out Vec3 contactEcef));
            Assert.InRange(hitT, 0.3, 0.55);
            Assert.True((contactEcef - lmCentreEcef).Length < 10.0);

            // Drop a real 500 lb bomb via StoreSystem directly over the landmark in ECEF.
            Dictionary<string, StoreDefinition> stores = LoadStores();
            var loadout = new LoadoutDefinition
            {
                Name = "test-500lb",
                ReleaseMode = ReleaseMode.Single,
                Stations = new[]
                {
                    new StoreStation { StoreId = "an-m64-500", Count = 1, PositionBody = Vec3.Zero },
                },
            };
            var storeSys = new StoreSystem(loadout, stores, resolver);

            Geodetic dropGeo = Datum.ToEllipsoidal(
                Unproject(OriginEasting + lmEast, OriginNorthing + lmNorth, groundMsl + 120.0));
            Utm dropUtm = Project(dropGeo);
            Frame dropFrame = Tangent(dropGeo, dropUtm.Convergence);
            var combatFrame = new EcefTestCombatFrame { Frame = dropFrame };

            // Release stationary bomb right above the 60 m landmark (falls straight down into roof).
            storeSys.Step(release: true, jettison: false,
                Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt, combatFrame);

            int detonations = 0;
            for (int tick = 0; tick < 2400; tick++)
            {
                resolver.CurrentTick = (uint)tick;
                storeSys.Step(release: false, jettison: false,
                    Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt, combatFrame);
                detonations += storeSys.DetonationCount;
                if (detonations > 0)
                {
                    break;
                }
            }

            Assert.Equal(1, detonations);
            Assert.True(destruction.GetLandmarkFlags(lmKey).Stage >= DamageStage.Light);
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }

    // ------------------------------------------------------------------ 3. Zero Allocations

    [Fact]
    public void GlobeObstacleQueriesAndResolver_AllocateZeroBytesAfterWarmup()
    {
        const double groundMsl = 120.0;
        (double siteEast, double siteNorth) = TheatreLocalFromDeg(50.09, 14.40);
        int cellX = (int)DeterministicMath.Floor(siteEast / 2000.0);
        int cellY = (int)DeterministicMath.Floor(siteNorth / 2000.0);
        double bldEast = cellX * 2000.0 + 100.0;
        double bldNorth = cellY * 2000.0 + 200.0;

        string root = CreateTestBundle(
            cellX, cellY, bldEast + 400.0, bldNorth + 400.0,
            StructureIdentity.LandmarkKeyBase | 0xFACEUL);
        try
        {
            StructureObstacleField field = StructureObstacleField.Discover(
                root, new ConstantGround(groundMsl))!;
            var destruction = new WorldDestructionState();
            destruction.Prewarm(8, 32, 4);
            field.DamageReader = destruction;

            var ecefField = new FrameProjectedObstacleField(
                field, new GlobeEcefObstacleMapper(OriginEasting, OriginNorthing, Datum));
            var resolver = new StructureDamageResolver(ecefField, destruction);

            Vec3 bldInside = EcefFromTheatreLocal(bldEast, bldNorth, groundMsl + 8.0);
            Vec3 segFrom = EcefFromTheatreLocal(bldEast - 30.0, bldNorth, groundMsl + 8.0);
            Vec3 segTo = EcefFromTheatreLocal(bldEast + 30.0, bldNorth, groundMsl + 8.0);
            Vec3 detPos = EcefFromTheatreLocal(bldEast - 5.0, bldNorth, groundMsl + 4.0);

            ecefField.Prewarm(bldInside, 1000.0);

            // Warmup JIT & caches.
            var buffer = new ObstacleRadiusHit[32];
            _ = ecefField.Intersects(bldInside);
            _ = ecefField.SegmentHits(segFrom, segTo, out _);
            _ = ecefField.SegmentHitsBox(segFrom, segTo, out _, out _);
            _ = ecefField.QueryRadius(detPos, 30.0, buffer);
            _ = resolver.TrySegmentHit(segFrom, segTo, out _, out _);
            _ = resolver.ResolveDetonation(detPos, 15.0, 68.0, 1);

            long intersectsBytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                _ = ecefField.Intersects(bldInside);
            });
            long segmentBytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                _ = ecefField.SegmentHits(segFrom, segTo, out _);
            });
            long segmentBoxBytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                _ = ecefField.SegmentHitsBox(segFrom, segTo, out _, out _);
            });
            long queryRadiusBytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                _ = ecefField.QueryRadius(detPos, 30.0, buffer);
            });
            long resolverBytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                _ = resolver.TrySegmentHit(segFrom, segTo, out _, out _);
                _ = resolver.ResolveDetonation(detPos, 15.0, 68.0, 2);
            });

            Assert.Equal(0L, intersectsBytes);
            Assert.Equal(0L, segmentBytes);
            Assert.Equal(0L, segmentBoxBytes);
            Assert.Equal(0L, queryRadiusBytes);
            Assert.Equal(0L, resolverBytes);
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }

    // ------------------------------------------------------------------ 4. Flat-Mode Bit-Identity Invariance

    [Fact]
    public void FlatMode_ScaleOneAndIdentityProjection_AreBitIdentical()
    {
        string root = CreateTestBundle(0, 0, 500.0, 500.0, StructureIdentity.LandmarkKeyBase | 0x1111UL);
        try
        {
            StructureObstacleField flatField = StructureObstacleField.Discover(
                root, FlatGround.Instance)!;
            flatField.Prewarm(100.0, 200.0, 1000.0);

            var identityProjected = new FrameProjectedObstacleField(flatField, new IdentityMapper());

            var segFrom = new Vec3(70.0, 200.0, 6.0);
            var segTo = new Vec3(130.0, 200.0, 6.0);
            var queryPos = new Vec3(85.0, 200.0, 5.0);

            Assert.Equal(
                flatField.Intersects(new Vec3(100.0, 200.0, 6.0)),
                identityProjected.Intersects(new Vec3(100.0, 200.0, 6.0)));

            Assert.True(flatField.SegmentHits(segFrom, segTo, out double flatT));
            Assert.True(identityProjected.SegmentHits(segFrom, segTo, out double projT));
            Assert.Equal(BitConverter.DoubleToInt64Bits(flatT), BitConverter.DoubleToInt64Bits(projT));

            Assert.True(flatField.SegmentHitsBox(segFrom, segTo, out double flatBoxT, out ObstacleBox flatBox));
            Assert.True(identityProjected.SegmentHitsBox(segFrom, segTo, out double projBoxT, out ObstacleBox projBox));
            Assert.Equal(BitConverter.DoubleToInt64Bits(flatBoxT), BitConverter.DoubleToInt64Bits(projBoxT));
            Assert.Equal(flatBox.BuildingId, projBox.BuildingId);

            var flatHits = new ObstacleRadiusHit[16];
            var scaledOneHits = new ObstacleRadiusHit[16];
            var projHits = new ObstacleRadiusHit[16];

            int nFlat = flatField.QueryRadius(queryPos, 30.0, flatHits);
            int nScaledOne = flatField.QueryRadius(queryPos, 30.0, 1.0, scaledOneHits);
            int nProj = identityProjected.QueryRadius(queryPos, 30.0, projHits);

            Assert.Equal(nFlat, nScaledOne);
            Assert.Equal(nFlat, nProj);
            Assert.True(nFlat > 0);
            for (int i = 0; i < nFlat; i++)
            {
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(flatHits[i].DistanceM),
                    BitConverter.DoubleToInt64Bits(scaledOneHits[i].DistanceM));
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(flatHits[i].DistanceM),
                    BitConverter.DoubleToInt64Bits(projHits[i].DistanceM));
            }

            var flatState = new WorldDestructionState();
            var projState = new WorldDestructionState();
            var flatResolver = new StructureDamageResolver(flatField, flatState);
            var projResolver = new StructureDamageResolver(identityProjected, projState);

            flatResolver.ResolveDetonation(queryPos, 15.0, 68.0, 1);
            projResolver.ResolveDetonation(queryPos, 15.0, 68.0, 1);
            Assert.Equal(flatState.StateHash(), projState.StateHash());
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }
}
