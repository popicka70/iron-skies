using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0070: road vehicles drive on the road as it is drawn.</summary>
public sealed class RoadRouteTests
{
    private const double Width = 6.0;
    private const double Lift = 0.49;

    private sealed class Hills : IGroundSurface
    {
        public double HeightAt(double east, double north) =>
            40.0 + 5.0 * DeterministicMath.Sin(east * 0.019) * DeterministicMath.Cos(north * 0.015)
            + 0.1 * north;
    }

    private static readonly float[] Road = [0f, 0f, 220f, 30f, 420f, 110f, 640f, 120f];

    private static GroundVehicleCatalog LoadCatalog()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "IronSkies.sln")))
        {
            dir = dir.Parent;
        }

        return GroundVehicleCatalog.LoadFromFile(
            Path.Combine(dir!.FullName, "game", "assets", "vehicles", "ground_vehicles.json"));
    }

    private static GroundVehicleSim BuildSim(Hills ground)
    {
        var route = new List<RoadEdgeSpan>();
        RoadRoute.Append(route, ground, Road, 1_000.0, 2_000.0, Width, Lift, 16.0);
        Assert.True(route.Count > 5);
        return new GroundVehicleSim(LoadCatalog(), route.ToArray());
    }

    private static int Spawn(GroundVehicleSim sim, uint id, double routeM, int leader = -1)
    {
        sim.LocateOnRoute(routeM, out int edge, out double arc);
        return sim.Spawn(id, "opel_blitz_36", edge, arc, 12.0, leader, 20.0, seed: id);
    }

    [Fact]
    public void Truck_FollowsBends_OnTheRoadSurface()
    {
        var ground = new Hills();
        GroundVehicleSim sim = BuildSim(ground);
        int truck = Spawn(sim, 1, 20.0);
        for (int i = 0; i < 400; i++)
        {
            sim.StepFixed(0.1, ground);
            ref readonly GroundVehicleInstance v = ref sim.GetVehicleRef(truck);
            Assert.InRange(v.LateralOffsetM, -2.0, 2.0);
            double above = v.WorldPosition.Z - RoadBed.HeightAt(ground, v.EastM, v.NorthM);
            Assert.InRange(above, Lift - 0.16, Lift + 0.35);
        }

        Assert.True(sim.GetVehicleRef(truck).EdgeIndex > 3);
    }

    [Fact]
    public void Column_KeepsItsSpacing_AcrossShortSpans()
    {
        var ground = new Hills();
        GroundVehicleSim sim = BuildSim(ground);
        int lead = Spawn(sim, 1, 60.0);
        int follow = Spawn(sim, 2, 50.0, lead); // starts too close
        for (int i = 0; i < 200; i++)
        {
            sim.StepFixed(0.1, ground);
        }

        ref readonly GroundVehicleInstance a = ref sim.GetVehicleRef(lead);
        ref readonly GroundVehicleInstance b = ref sim.GetVehicleRef(follow);
        double de = a.EastM - b.EastM, dn = a.NorthM - b.NorthM;
        Assert.InRange(DeterministicMath.Sqrt(de * de + dn * dn), 13.0, 40.0);
    }

    [Fact]
    public void ScatteredTruck_ReachesTheVerge_AndStandsOnTheDrawnTerrain()
    {
        var ground = new Hills();
        GroundVehicleSim sim = BuildSim(ground);
        int truck = Spawn(sim, 7, 200.0);
        sim.AlertAirAttack(truck);
        for (int i = 0; i < 100; i++)
        {
            sim.StepFixed(0.1, ground);
        }

        ref readonly GroundVehicleInstance v = ref sim.GetVehicleRef(truck);
        Assert.InRange(DeterministicMath.Abs(v.LateralOffsetM), 9.0, 38.0);
        double drawn = new DrawnTerrain().HeightAt(ground, v.EastM, v.NorthM) + DrawnTerrain.MeshLiftM;
        Assert.Equal(drawn, v.WorldPosition.Z, 6);
    }

    [Fact]
    public void Step_AllocatesNothing()
    {
        var ground = new Hills();
        GroundVehicleSim sim = BuildSim(ground);
        Spawn(sim, 1, 60.0);
        Assert.Equal(0, AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100; i++)
            {
                sim.StepFixed(0.1, ground);
            }
        }));
    }
}
