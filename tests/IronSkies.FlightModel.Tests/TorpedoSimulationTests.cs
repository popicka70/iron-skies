using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class TorpedoSimulationTests
{
    private const double Dt = 0.02;

    private sealed class WaterSurface(double surfElevM, bool isWater = true) : IGroundSurface, ISurfaceMaterialQuery
    {
        public double HeightAt(double east, double north) => surfElevM;
        public SurfaceSample SurfaceAt(double east, double north) =>
            new(isWater ? GroundSurfaceKind.Water : GroundSurfaceKind.Grass);
    }

    private sealed class GlobeWaterTestFrame(GroundSurfaceKind kind, Vec3 worldOffset = default) : ICombatFrame
    {
        public Vec3 ToWorldPoint(Vec3 local) => local + worldOffset;
        public Vec3 ToWorldVector(Vec3 local) => local;
        public Vec3 ToLocalPoint(Vec3 world) => world - worldOffset;
        public Vec3 ToLocalVector(Vec3 world) => world;
        public Vec3 Acceleration(Vec3 world, Vec3 velocity, out double atmosphereAltitude)
        {
            atmosphereAltitude = world.Z - worldOffset.Z;
            return new Vec3(0.0, 0.0, -9.80665);
        }

        public bool TryGroundContact(Vec3 world, out Vec3 contact)
        {
            contact = new Vec3(world.X, world.Y, worldOffset.Z);
            return world.Z <= worldOffset.Z;
        }

        public bool TrySampleSurfaceMaterial(in Vec3 worldPos, out GroundSurfaceKind material)
        {
            material = kind;
            return true;
        }

        public bool TryWorldToLocalEnu(in Vec3 worldPos, out Vec3 enuPos)
        {
            enuPos = worldPos - worldOffset;
            return true;
        }

        public bool TryLocalEnuToWorld(in Vec3 enuPos, out Vec3 worldPos)
        {
            worldPos = enuPos + worldOffset;
            return true;
        }
    }

    private sealed class VesselTargetAdapter(
        List<MaritimeVesselSim> vessels,
        double waterDepthM = 40.0,
        bool isWater = true,
        double shoalAfterNorthM = double.PositiveInfinity) : IMaritimeStoreTargetQuery
    {
        public bool TryIntersectVesselSegment(in Vec3 enuP0, in Vec3 enuP1, out uint vesselId, out MaritimeSegmentHit hit)
        {
            vesselId = 0u;
            hit = default;
            double bestT = 2.0;
            bool found = false;
            for (int i = 0; i < vessels.Count; i++)
            {
                if (MaritimeHitGeometry.TryIntersectSegment(vessels[i], enuP0, enuP1, out MaritimeSegmentHit cand)
                    && cand.T < bestT)
                {
                    bestT = cand.T;
                    vesselId = vessels[i].Id;
                    hit = cand;
                    found = true;
                }
            }

            return found;
        }

        public bool TrySampleWaterDepth(double eastM, double northM, out double surfaceElevM, out double depthM, out bool water)
        {
            surfaceElevM = 0.0;
            water = isWater;
            depthM = northM >= shoalAfterNorthM ? 1.5 : waterDepthM;
            return true;
        }
    }

    private static StoreDefinition LoadTorp(string id = "lt-f5b")
    {
        StoreDefinition[] stores = StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"));
        return stores.First(s => s.Id == id);
    }

    private static MaritimeVesselCatalog LoadVesselCatalog()
    {
        string dir = AppContext.BaseDirectory;
        for (int i = 0; i < 8; i++)
        {
            string c = Path.Combine(dir, "game", "assets", "vehicles", "vessels.json");
            if (File.Exists(c)) return MaritimeVesselCatalog.LoadFromFile(c);
            DirectoryInfo? p = Directory.GetParent(dir);
            if (p is null) break;
            dir = p.FullName;
        }

        throw new FileNotFoundException("vessels.json");
    }

    private static StoreSystem CreateSingleStoreSystem(StoreDefinition def, Vec3 posBody = default) =>
        new(
            new LoadoutDefinition
            {
                Name = $"test-{def.Id}",
                ReleaseMode = ReleaseMode.Single,
                Stations = [new StoreStation { StoreId = def.Id, Count = 1, PositionBody = posBody }],
            },
            new Dictionary<string, StoreDefinition>(StringComparer.Ordinal) { [def.Id] = def });

    private static StoreSystem CreateTorpSystem(StoreDefinition def) =>
        CreateSingleStoreSystem(def, new Vec3(0.0, 0.0, -0.5));

    [Fact]
    public void DropEnvelope_RejectsExcessiveSpeedAltitudePitchAndBank()
    {
        StoreDefinition torp = LoadTorp("lt-f5b");
        Assert.Equal((true, TorpedoFailureReason.None), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 45.0, -3.0, 5.0));
        Assert.Equal((false, TorpedoFailureReason.TooFast), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 130.0, 45.0, -3.0, 5.0));
        Assert.Equal((false, TorpedoFailureReason.TooHigh), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 180.0, -3.0, 5.0));
        Assert.Equal((false, TorpedoFailureReason.ExcessivePitch), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 45.0, -30.0, 5.0));
        Assert.Equal((false, TorpedoFailureReason.ExcessiveBank), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 45.0, -3.0, 35.0));
    }

    [Fact]
    public void Torpedo_RunsUnderwater_UnarmedDudTooClose_ArmedHitDetonates_ShoalAndRangeExpire()
    {
        StoreDefinition torp = LoadTorp("lt-f5b");
        MaritimeVesselCatalog vcat = LoadVesselCatalog();
        var water = new WaterSurface(0.0);
        // Heading North (+Y): unitX rotated by yaw=90°? Use Quat.FromAxisAngle(UnitZ, +pi/2) -> +X maps to +Y.
        Quat faceNorth = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);

        // 1. Armed hit against destroyer at 600 m north.
        var dd = new MaritimeVesselSim(101u, vcat.GetRequired("destroyer"), 0.0, 600.0, headingRad: DeterministicMath.HalfPi);
        var vessels = new List<MaritimeVesselSim> { dd };
        StoreSystem sys = CreateTorpSystem(torp);
        sys.MaritimeTargetQuery = new VesselTargetAdapter(vessels, waterDepthM: 40.0);
        Assert.True(sys.HasRemainingTorpedoes);

        bool detonated = false;
        uint hitId = 0u;
        MaritimeSegmentHit hit = default;
        for (int i = 0; i < 2000; i++)
        {
            sys.Step(release: i == 0, jettison: false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
            if (sys.DetonationCount > 0)
            {
                detonated = true;
                Assert.True(sys.TryGetDetonationDirectVesselHit(0, out hitId, out hit));
                break;
            }
        }
        Assert.True(detonated, $"Expected torpedo detonation, lastFail={sys.LastTorpedoFailureReason}");
        Assert.Equal(101u, hitId);
        Assert.True(hit.IsWaterline);

        // 2. Unarmed dud when ship is only 220 m away (hits inside 200 m arming run after splashdown!).
        var closeShip = new MaritimeVesselSim(102u, vcat.GetRequired("destroyer"), 0.0, 300.0, headingRad: DeterministicMath.HalfPi);
        StoreSystem dudSys = CreateTorpSystem(torp);
        dudSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim> { closeShip }, waterDepthM: 40.0);
        bool dudDet = false;
        for (int i = 0; i < 600; i++)
        {
            dudSys.Step(release: i == 0, jettison: false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
            if (dudSys.DetonationCount > 0) dudDet = true;
        }
        Assert.False(dudDet);
        Assert.Equal(TorpedoFailureReason.UnarmedImpact, dudSys.LastTorpedoFailureReason);

        // 3. Shoal grounding expires torpedo cleanly.
        StoreSystem shoalSys = CreateTorpSystem(torp);
        shoalSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim>(), waterDepthM: 40.0, shoalAfterNorthM: 450.0);
        for (int i = 0; i < 2000; i++)
        {
            shoalSys.Step(release: i == 0, jettison: false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
            if (shoalSys.ActiveTorpedoCount == 0 && i > 5) break;
        }
        Assert.Equal(TorpedoFailureReason.ShallowWater, shoalSys.LastTorpedoFailureReason);

        // 4. Range exhaustion.
        StoreSystem rangeSys = CreateTorpSystem(torp);
        rangeSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim>(), waterDepthM: 40.0);
        for (int i = 0; i < 10_000; i++)
        {
            rangeSys.Step(release: i == 0, jettison: false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
            if (rangeSys.ActiveTorpedoCount == 0 && i > 5) break;
        }
        Assert.Equal(TorpedoFailureReason.RangeExhausted, rangeSys.LastTorpedoFailureReason);
    }

    [Fact]
    public void GlobeWaterClassification_And_DirectBombVesselObbHit_WorkZeroAlloc()
    {
        StoreDefinition[] all = StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"));
        StoreDefinition bomb = all.First(s => s.Id == "sc-250");
        // Under --globe ICombatFrame with a non-zero world offset, water classifies cleanly AND
        // torpedo snapshot round-trips world vs ENU coordinates without frame mixing.
        Vec3 frameOffset = new(4_000_000.0, 500_000.0, 3_000_000.0);
        var globeWater = new GlobeWaterTestFrame(GroundSurfaceKind.Water, frameOffset);
        var flatDry = new WaterSurface(0.0, isWater: false);

        StoreSystem globeSys = CreateSingleStoreSystem(bomb);
        bool sawWater = false;
        for (int i = 0; i < 500; i++)
        {
            globeSys.Step(i == 0, false, Quat.Identity, new Vec3(0.0, 0.0, 20.0), new Vec3(80.0, 0.0, 0.0), flatDry, Dt, globeWater);
            if (globeSys.DetonationCount > 0)
            {
                sawWater = globeSys.DetonationAt(0).Medium == ImpactMediumKind.Water;
                break;
            }
        }
        Assert.True(sawWater);

        StoreDefinition globeTorp = LoadTorp("lt-f5b");
        Quat faceNorth = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);
        StoreSystem gTorpSys = CreateTorpSystem(globeTorp);
        gTorpSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim>());
        for (int i = 0; i < 300; i++)
        {
            gTorpSys.Step(i == 0, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), flatDry, Dt, globeWater);
        }
        Assert.True(gTorpSys.TryGetActiveTorpedo(0, out ActiveTorpedoSnapshot gSnap));
        Assert.True(gSnap.InWater);
        Assert.True(DeterministicMath.Abs((gSnap.Position - frameOffset).Y - gSnap.EnuPosition.Y) < 1e-6);

        // Direct bomb hits vessel 3D OBB directly (bow/superstructure) and records DirectVesselId.
        MaritimeVesselCatalog vcat = LoadVesselCatalog();
        var freighter = new MaritimeVesselSim(201u, vcat.GetRequired("freighter"), 0.0, 0.0, headingRad: 0.0);
        StoreSystem bombSys = CreateSingleStoreSystem(bomb);
        bombSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim> { freighter });
        bool hitShip = false;
        for (int i = 0; i < 300; i++)
        {
            bombSys.Step(i == 0, false, Quat.Identity, new Vec3(0.0, 0.0, 40.0), Vec3.Zero, flatDry, Dt);
            if (bombSys.DetonationCount > 0)
            {
                hitShip = bombSys.TryGetDetonationDirectVesselHit(0, out uint vid, out _) && vid == 201u;
                break;
            }
        }
        Assert.True(hitShip);

        // Zero-alloc check while torpedo runs underwater.
        StoreDefinition torp = LoadTorp("lt-f5b");
        var water = new WaterSurface(0.0);
        StoreSystem runSys = CreateTorpSystem(torp);
        runSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim>());
        runSys.Step(true, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
        for (int i = 0; i < 250; i++)
        {
            runSys.Step(false, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
        }
        Assert.Equal(1, runSys.ActiveTorpedoCount);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100; i++)
            {
                runSys.Step(false, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 80.0, 0.0), water, Dt);
                _ = runSys.TryGetActiveTorpedo(0, out _);
            }
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void ItalianSiluroF200_DropEnvelopeArmingRunHitAndZeroAlloc()
    {
        StoreDefinition torp = LoadTorp("it-f200-torp");
        Assert.Equal(900.0, torp.MassKg, 2);
        Assert.Equal(200.0, torp.ExplosiveMassKg, 2);

        // Envelope checks: max 92 m/s, 110 m alt, 18 deg pitch, 20 deg bank.
        Assert.Equal((true, TorpedoFailureReason.None), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 60.0, -5.0, 10.0));
        Assert.Equal((false, TorpedoFailureReason.TooFast), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 98.0, 60.0, -5.0, 10.0));
        Assert.Equal((false, TorpedoFailureReason.TooHigh), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 130.0, -5.0, 10.0));
        Assert.Equal((false, TorpedoFailureReason.ExcessivePitch), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 60.0, -24.0, 10.0));
        Assert.Equal((false, TorpedoFailureReason.ExcessiveBank), StoreSystem.EvaluateTorpedoDropEnvelope(torp, 85.0, 60.0, -5.0, 26.0));

        MaritimeVesselCatalog vcat = LoadVesselCatalog();
        var water = new WaterSurface(0.0);
        Quat faceNorth = Quat.FromAxisAngle(Vec3.UnitZ, DeterministicMath.HalfPi);

        // Armed hit against destroyer at 650 m north (beyond 180 m arming run).
        var dd = new MaritimeVesselSim(301u, vcat.GetRequired("destroyer"), 0.0, 650.0, headingRad: DeterministicMath.HalfPi);
        StoreSystem sys = CreateTorpSystem(torp);
        sys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim> { dd }, waterDepthM: 40.0);
        bool detonated = false;
        uint hitId = 0u;
        MaritimeSegmentHit hit = default;
        for (int i = 0; i < 2000; i++)
        {
            sys.Step(release: i == 0, jettison: false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 82.0, 0.0), water, Dt);
            if (sys.DetonationCount > 0)
            {
                detonated = true;
                Assert.True(sys.TryGetDetonationDirectVesselHit(0, out hitId, out hit));
                break;
            }
        }
        Assert.True(detonated, $"Expected it-f200-torp detonation, lastFail={sys.LastTorpedoFailureReason}");
        Assert.Equal(301u, hitId);
        Assert.True(hit.IsWaterline);

        // Zero-allocation underwater stepping check.
        StoreSystem runSys = CreateTorpSystem(torp);
        runSys.MaritimeTargetQuery = new VesselTargetAdapter(new List<MaritimeVesselSim>(), waterDepthM: 40.0);
        runSys.Step(true, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 82.0, 0.0), water, Dt);
        for (int i = 0; i < 250; i++)
        {
            runSys.Step(false, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 82.0, 0.0), water, Dt);
        }
        Assert.Equal(1, runSys.ActiveTorpedoCount);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100; i++)
            {
                runSys.Step(false, false, faceNorth, new Vec3(0.0, 0.0, 35.0), new Vec3(0.0, 82.0, 0.0), water, Dt);
                _ = runSys.TryGetActiveTorpedo(0, out _);
            }
        });
        Assert.Equal(0L, alloc);
    }
}
