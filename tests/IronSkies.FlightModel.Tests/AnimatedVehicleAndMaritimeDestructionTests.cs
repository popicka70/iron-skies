using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class AnimatedVehicleAndMaritimeDestructionTests
{
    private static string RepoPath(params string[] parts)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "IronSkies.sln")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(new[] { dir!.FullName }.Concat(parts).ToArray());
    }

    private static GroundVehicleCatalog LoadVehicleCatalog() =>
        GroundVehicleCatalog.LoadMergedFiles(
            RepoPath("game", "assets", "vehicles", "ground_vehicles.json"),
            RepoPath("game", "assets", "vehicles", "trains.json"));

    private static MaritimeVesselCatalog LoadMaritimeCatalog() =>
        MaritimeVesselCatalog.LoadFromFile(RepoPath("game", "assets", "vehicles", "vessels.json"));

    private static RailNetworkGraph BuildStraightMainlineGraph(double lengthM = 4000.0)
    {
        var nodes = new[]
        {
            new RailNode(1, 0.0, 0.0, RailNodeKind.Station, 2, 1435),
            new RailNode(2, lengthM, 0.0, RailNodeKind.Station, 2, 1435),
        };
        var edges = new[]
        {
            new RailEdge(100, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, lengthM, 50000.0),
        };
        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = [0.0, lengthM],
            VertexNorthM = [0.0, 0.0],
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = [0u, 1u, 2u],
            CsrEdgeRefs = [new RailCsrEdgeRef(0, 1), new RailCsrEdgeRef(0, 0)],
        });
    }

    [Fact]
    public void AnalyticTumbleSolver_SoftTruckHopsRollsAwayAndTankPopsTurretDeterministically()
    {
        // Blast south of truck (y = -8) pushes truck strictly +North, hops vertically, rolls 90°/180°, and rests.
        VehicleTumbleState truckA = default;
        VehicleTumbleState truckB = default;
        double eastA = 0.0, northA = 0.0, yawA = 0.0;
        double eastB = 0.0, northB = 0.0, yawB = 0.0;

        AnalyticTumbleSolver.ApplyBlastImpulse(
            ref truckA, eastA, northA, yawA, blastEastM: 0.0, blastNorthM: -8.0,
            blastImpulseKg: 140.0, vehicleMassKg: 3500.0, isArmored: false, isTank: false, lethalOrCookoff: true, seed: 777UL);
        AnalyticTumbleSolver.ApplyBlastImpulse(
            ref truckB, eastB, northB, yawB, blastEastM: 0.0, blastNorthM: -8.0,
            blastImpulseKg: 140.0, vehicleMassKg: 3500.0, isArmored: false, isTank: false, lethalOrCookoff: true, seed: 777UL);

        double maxHeight = 0.0;
        double maxAbsRoll = 0.0;
        const double dt = 1.0 / 30.0;
        for (int i = 0; i < 240; i++)
        {
            AnalyticTumbleSolver.Step(ref truckA, dt, ref eastA, ref northA, ref yawA, 0.0, 0.0);
            AnalyticTumbleSolver.Step(ref truckB, dt, ref eastB, ref northB, ref yawB, 0.0, 0.0);
            if (truckA.HeightOffsetM > maxHeight) maxHeight = truckA.HeightOffsetM;
            double ar = DeterministicMath.Abs(truckA.RollOffsetRad);
            if (ar > maxAbsRoll) maxAbsRoll = ar;
        }

        Assert.Equal(eastA, eastB);
        Assert.Equal(northA, northB);
        Assert.Equal(truckA.RollOffsetRad, truckB.RollOffsetRad);
        Assert.True(northA > 1.5, $"Expected blast throw +North away from bomb, got north={northA:F2}");
        Assert.True(maxHeight > 0.4, $"Expected vertical blast hop, got maxHeight={maxHeight:F2}");
        Assert.True(maxAbsRoll >= DeterministicMath.HalfPi - 0.05, $"Expected 90/180 deg rollover, got {maxAbsRoll:F2} rad");
        Assert.True(truckA.Resting);
        Assert.Equal(0.0, truckA.HeightOffsetM);

        // Lethal tank kill pops turret ballistically and lands cleanly on ground.
        VehicleTumbleState tank = default;
        double tE = 0.0, tN = 0.0, tY = 0.0;
        AnalyticTumbleSolver.ApplyBlastImpulse(
            ref tank, tE, tN, tY, blastEastM: -4.0, blastNorthM: 0.0,
            blastImpulseKg: 260.0, vehicleMassKg: 57_000.0, isArmored: true, isTank: true, lethalOrCookoff: true, seed: 901UL);
        Assert.True(tank.TurretPopped);
        double maxTurretUp = 0.0;
        for (int i = 0; i < 240; i++)
        {
            AnalyticTumbleSolver.Step(ref tank, dt, ref tE, ref tN, ref tY, 0.0, 0.0);
            if (tank.TurretOffsetUpM > maxTurretUp) maxTurretUp = tank.TurretOffsetUpM;
        }

        Assert.True(maxTurretUp > 4.0);
        Assert.True(tank.TurretResting);
        Assert.Equal(0.0, tank.TurretOffsetUpM);
        Assert.True(tank.Resting);
    }

    [Fact]
    public void GroundVehicleSim_BlastThrowsParkedAndMovingVehiclesAndAllocatesZeroBytes()
    {
        GroundVehicleCatalog catalog = LoadVehicleCatalog();
        var edges = new[] { new RoadEdgeSpan(1, 0.0, 0.0, 1000.0, 0.0, 18.0) };
        var sim = new GroundVehicleSim(catalog, edges);

        int truck = sim.Spawn(1, "opel_blitz_36", 0, 100.0, 10.0, seed: 31);
        int parkedTank = sim.SpawnParked(2, "panzer_iv_h", eastM: 105.0, northM: 6.0, yawRad: 0.0, FlatGround.Instance, seed: 32);

        // Drop a 500 lb bomb just south of both vehicles (100, -5, 0).
        int hits = sim.ApplyBlast(new Vec3(100.0, -5.0, 0.0), blastRadiusM: 32.0, equivalentTntKg: 140.0);
        Assert.Equal(2, hits);
        Assert.True(sim.GetVehicleRef(truck).IsTumbling);
        Assert.True(sim.GetVehicleRef(parkedTank).TurretPopped);

        // Warm up 1 tick, then verify 0 B heap allocation across 240 Hz stepping while tumbling.
        sim.StepFrom240Hz(FlatGround.Instance);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int t = 0; t < 240; t++)
            {
                sim.StepFrom240Hz(FlatGround.Instance);
            }
        });
        Assert.Equal(0L, alloc);

        for (int i = 0; i < 120; i++)
        {
            sim.StepFixed(1.0 / 30.0, FlatGround.Instance);
        }

        ref readonly GroundVehicleInstance truckAfter = ref sim.GetVehicleRef(truck);
        ref readonly GroundVehicleInstance tankAfter = ref sim.GetVehicleRef(parkedTank);
        Assert.True(truckAfter.NorthM > 1.0, $"Truck should be thrown north away from blast, got N={truckAfter.NorthM:F2}");
        Assert.True(DeterministicMath.Abs(truckAfter.RollRad) >= DeterministicMath.HalfPi - 0.1,
            $"Truck should come to rest rolled over, got roll={truckAfter.RollRad:F2} rad");
        Assert.False(truckAfter.IsTumbling);
        Assert.True(tankAfter.Tumble.TurretResting);
    }

    [Fact]
    public void DerailmentSolverAndTrainConsistSim_PushCarsRadiallyAwayFromBlastIncludingParkedYards()
    {
        // Direct solver test: blast south of eastbound track pushes car strictly +North; blast north pushes strictly -South.
        var rngS = new DeterministicRandom(42UL);
        DerailedCarState pushedNorth = default;
        DerailmentSolver.BeginDerailment(
            ref pushedNorth, worldEastM: 500.0, worldNorthM: 0.0, worldElevM: 0.0,
            headingYawRad: 0.0, pitchRad: 0.0, speedMs: 0.0, carIndexFromSplit: 0,
            bridgeCollapse: false, blastImpulse: 180.0,
            hasBlastOrigin: true, blastEastM: 500.0, blastNorthM: -10.0, ref rngS);

        var rngN = new DeterministicRandom(42UL);
        DerailedCarState pushedSouth = default;
        DerailmentSolver.BeginDerailment(
            ref pushedSouth, worldEastM: 500.0, worldNorthM: 0.0, worldElevM: 0.0,
            headingYawRad: 0.0, pitchRad: 0.0, speedMs: 0.0, carIndexFromSplit: 0,
            bridgeCollapse: false, blastImpulse: 180.0,
            hasBlastOrigin: true, blastEastM: 500.0, blastNorthM: 10.0, ref rngN);

        for (int i = 0; i < 160; i++)
        {
            DerailmentSolver.Step(ref pushedNorth, 0.05, FlatGround.Instance);
            DerailmentSolver.Step(ref pushedSouth, 0.05, FlatGround.Instance);
        }

        Assert.True(pushedNorth.Resting && pushedNorth.OffsetNorthM > 0.5, $"Expected +North offset, got {pushedNorth.OffsetNorthM:F2}");
        Assert.True(pushedSouth.Resting && pushedSouth.OffsetNorthM < -0.5, $"Expected -North offset, got {pushedSouth.OffsetNorthM:F2}");
        Assert.True(DeterministicMath.Abs(pushedNorth.RollRad) > 0.4);

        // Parked yard consist bombed from the south derails & rolls radially north away from the bomb.
        GroundVehicleCatalog catalog = LoadVehicleCatalog();
        RailNetworkGraph straight = BuildStraightMainlineGraph(4000.0);
        var trainSim = new TrainConsistSim(catalog, straight);
        int cIdx = trainSim.SpawnConsist(
            501, [0], ["br52_kriegslok", "boxcar_g10", "boxcar_g10", "boxcar_g10"],
            leadDistanceAlongRouteM: 1000.0, initialSpeedMs: 0.0, FlatGround.Instance, seed: 501);
        trainSim.SetConsistParked(cIdx, true);

        Vec3 car1Pos = trainSim.GetConsist(cIdx).Cars[1].WorldPosition;
        int hitCars = trainSim.ApplyBlast(new Vec3(car1Pos.X, car1Pos.Y - 12.0, 0.0), blastRadiusM: 40.0, equivalentTntKg: 250.0, FlatGround.Instance);
        Assert.True(hitCars >= 1);

        for (int i = 0; i < 180; i++)
        {
            trainSim.StepFixed(0.05, FlatGround.Instance);
        }

        TrainConsist consist = trainSim.GetConsist(cIdx);
        Assert.True(consist.HasDerailed);
        Assert.True(consist.Cars[1].Derailed);
        Assert.True(consist.Cars[1].DerailState.OffsetNorthM > 0.4,
            $"Parked railcar should roll north away from southern blast, got {consist.Cars[1].DerailState.OffsetNorthM:F2}");
    }

    [Fact]
    public void MaritimeVesselSim_CapsizesPast110DegBreaksKeelEmitsFireSmokeAndRoundTripsHullBreakEvent()
    {
        MaritimeVesselCatalog catalog = LoadMaritimeCatalog();
        MaritimeVesselSpec freighterSpec = catalog.GetRequired("freighter");

        // 1. Non-catastrophic fire smoke intensity activates strictly above 0.15 FireIntensity01.
        var smokingShip = new MaritimeVesselSim(801, freighterSpec, 0.0, 0.0, seed: 801UL);
        Assert.Equal(0.0, smokingShip.FireSmokeIntensity01);
        smokingShip.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.Superstructure, VesselWeaponKind.Cannon20mm, 25.0, 20.0, 0.0, 0.0, IsIncendiary: true));
        Assert.True(smokingShip.Damage.FireIntensity01 > 0.15);
        Assert.True(smokingShip.FireSmokeIntensity01 > 0.0);
        Assert.False(smokingShip.IsHullBroken);

        // 2. Heavy midships direct bomb breaks the keel, triggers one-shot replication latch, capsizes ±110..165°, and folds BreakFoldRad.
        var shipA = new MaritimeVesselSim(802, freighterSpec, 0.0, 0.0, seed: 802UL);
        var shipB = new MaritimeVesselSim(802, freighterSpec, 0.0, 0.0, seed: 802UL);
        var lethalMidshipsBomb = new MaritimeProjectileHit(
            VesselHitZone.Midships, VesselWeaponKind.DirectBomb, 60.0, 900.0, 260.0, 26.0, IsIncendiary: true, IsWaterline: true, SideSign: 1.0);

        shipA.ApplyProjectileHit(in lethalMidshipsBomb);
        shipB.ApplyProjectileHit(in lethalMidshipsBomb);

        Assert.True(shipA.IsHullBroken);
        Assert.True(shipA.ConsumeHullBreakTriggered());
        Assert.False(shipA.ConsumeHullBreakTriggered()); // One-shot latch cleared
        Assert.Equal(SubmarineState.Sinking, shipA.State);

        double maxAbsRollDeg = 0.0;
        double maxAbsPitchDeg = 0.0;
        for (int i = 0; i < 300; i++)
        {
            shipA.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            shipB.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            maxAbsRollDeg = DeterministicMath.Max(maxAbsRollDeg, DeterministicMath.Abs(shipA.RollDeg));
            maxAbsPitchDeg = DeterministicMath.Max(maxAbsPitchDeg, DeterministicMath.Abs(shipA.PitchDeg));
        }

        Assert.Equal(shipA.StateHash(), shipB.StateHash());
        Assert.InRange(maxAbsRollDeg, MaritimeVesselSim.MinCapsizeRollDeg, MaritimeVesselSim.MaxCapsizeRollDeg);
        Assert.InRange(maxAbsPitchDeg, 30.0, MaritimeVesselSim.MaxPlungePitchDeg);
        Assert.True(shipA.BreakFoldRad > 0.5, $"Expected keel break fold progress > 0.5 rad, got {shipA.BreakFoldRad:F3}");
        Assert.Equal(SubmarineState.Sunk, shipA.State);

        // 3. EntityEventKind.HullBreak = 6 round-trips in exact 21 B packet and mirrors on client.
        Assert.Equal((byte)6, (byte)EntityEventKind.HullBreak);
        Span<byte> buf = stackalloc byte[EntityNetProtocol.EventPacketSize];
        var netEvt = new EntityEventMessage(Sequence: 42u, ActorId: 802UL, EntityEventKind.HullBreak, Param0: 1u, Param1: 0);
        int written = EntityNetProtocol.WriteEvent(in netEvt, buf);
        Assert.Equal(21, written);
        Assert.True(EntityNetProtocol.TryDecodeEvent(buf, out EntityEventMessage decoded));
        Assert.Equal(netEvt, decoded);

        var clientShip = new MaritimeVesselSim(802, freighterSpec, 0.0, 0.0, seed: 802UL);
        clientShip.ApplyNetHullBreak();
        Assert.True(clientShip.IsHullBroken);
        Assert.Equal(SubmarineState.Sinking, clientShip.State);

        // 4. Zero-allocation sinking & hull-break stepping.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++)
            {
                clientShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            }
        });
        Assert.Equal(0L, alloc);
    }
}
