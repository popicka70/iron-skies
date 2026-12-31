using System;
using System.IO;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineSortieFixesTests
{
    private const double ServerTick = 1.0 / 30.0;
    private const double PhysicsTick = 1.0 / 240.0;

    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return dir!.FullName;
    }

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(RepoRoot(), "game", "assets", "aircraft", id));

    [Fact]
    public void NetStepClock_SteadyCadence_StepsAtExactRate()
    {
        double accum = 0.0;
        int totalTicks = 0;
        for (int frame = 0; frame < 60; frame++)
        {
            totalTicks += NetStepClock.ConsumeStepBudget(ref accum, 1.0 / 60.0, ServerTick, maxStepsPerFrame: 4);
        }

        Assert.InRange(totalTicks, 29, 30);
        Assert.InRange(accum, 0.0, ServerTick);
    }

    [Fact]
    public void NetStepClock_MultiSecondStall_NeverBuildsFastForwardDebt()
    {
        double accum = 0.0;

        // Simulate a 48-second stall (e.g., server pause or transient exception storm).
        int stallSteps = NetStepClock.ConsumeStepBudget(ref accum, 48.0, ServerTick, maxStepsPerFrame: 4);
        Assert.Equal(4, stallSteps);
        Assert.InRange(accum, 0.0, ServerTick);

        // The very next normal frame must step at normal real-time cadence (0 or 1 tick, never 4x/9x).
        int nextSteps = NetStepClock.ConsumeStepBudget(ref accum, 1.0 / 60.0, ServerTick, maxStepsPerFrame: 4);
        Assert.InRange(nextSteps, 0, 1);

        int oneSecondTicks = 0;
        for (int frame = 0; frame < 60; frame++)
        {
            oneSecondTicks += NetStepClock.ConsumeStepBudget(ref accum, 1.0 / 60.0, ServerTick, maxStepsPerFrame: 4);
        }
        Assert.InRange(oneSecondTicks, 29, 30);
    }

    [Fact]
    public void NetStepClock_StepException_DoesNotLeakAccumulatorDebt()
    {
        double accum = 0.0;
        for (int frame = 0; frame < 180; frame++)
        {
            int budget = NetStepClock.ConsumeStepBudget(ref accum, 1.0 / 60.0, ServerTick, maxStepsPerFrame: 4);
            // Even if every tick callback throws before completing, accumulator stays strictly bounded.
            Assert.InRange(budget, 0, 1);
            Assert.InRange(accum, 0.0, ServerTick);
        }
    }

    [Fact]
    public void NetStepClock_NonFiniteInputs_SanitizeWithoutThrowing()
    {
        double accum = double.NaN;
        Assert.Equal(0, NetStepClock.ConsumeStepBudget(ref accum, double.PositiveInfinity, PhysicsTick, 8));
        Assert.Equal(0.0, accum);

        accum = -5.0;
        Assert.Equal(0, NetStepClock.ConsumeStepBudget(ref accum, -1.0, PhysicsTick, 8));
        Assert.Equal(0.0, accum);
    }

    [Fact]
    public void NetStepClock_ZeroAllocation()
    {
        double accum = 0.0;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                NetStepClock.ConsumeStepBudget(ref accum, 1.0 / 60.0, ServerTick, maxStepsPerFrame: 4);
            }
        });
        Assert.Equal(0L, bytes);
    }

    private sealed class GridAwareCurvedGround : ICurvedGroundSurface
    {
        public double ElevationMsl { get; init; } = 185.0;
        public int HeightAtCalls { get; private set; }
        public double LastEast { get; private set; }
        public double LastNorth { get; private set; }

        public double HeightAt(double eastMeters, double northMeters)
        {
            HeightAtCalls++;
            LastEast = eastMeters;
            LastNorth = northMeters;
            return ElevationMsl;
        }

        public GroundContact ContactAt(Vec3 point) =>
            new(new Vec3(point.X, point.Y, -3000.0), Vec3.UnitZ);
    }

    [Fact]
    public void PolicyObservationAndDamageResponse_QueryGridMslAtEasternFrontCoordinates()
    {
        // Kursk grid coordinates (~2,550 km east, ~925 km north of UTM zone-30 origin).
        const double kurskEast = 2_552_000.0;
        const double kurskNorth = 925_000.0;
        const double groundMsl = 185.0;
        const double aircraftMsl = 2_185.0; // exact 2,000 m AGL

        var ground = new GridAwareCurvedGround { ElevationMsl = groundMsl };
        AircraftDefinition def = LoadAircraft("bf109-g6");
        AircraftState state = AircraftState.CreateAirborne(
            def, altitudeMeters: aircraftMsl, speedMs: 125.0, headingRad: 0.0,
            eastMeters: kurskEast, northMeters: kurskNorth);
        var sim = new AircraftSimulator(def, state, ground);

        // PolicyObservationBuilder calls sim.GroundHeightAt(state.Position.X, state.Position.Y)
        // plus 2.5 s / 5.0 s lookahead and expects MSL elevation (not local integration Z).
        Span<double> obs = stackalloc double[PolicyObservationBuilder.ObservationDim];
        PolicyObservationBuilder.WriteFromSimulator(
            obs, sim, perception: null, lastThrottle: 0.75, initialAmmo: 1000.0,
            directToTarget: new Vec3(0.0, 800.0, 0.0), directTargetVelocityEnu: new Vec3(0.0, 110.0, 0.0));

        Assert.Equal(3, ground.HeightAtCalls);
        Assert.True(ground.LastEast >= kurskEast - 1.0 && ground.LastEast <= kurskEast + 1000.0);
        Assert.True(ground.LastNorth >= kurskNorth - 1.0 && ground.LastNorth <= kurskNorth + 1000.0);
        for (int i = 0; i < obs.Length; i++)
        {
            Assert.True(double.IsFinite(obs[i]), $"obs[{i}] must be finite");
        }

        // AiDamageResponse also queries sim.GroundHeightAt at Kursk grid coordinates.
        AiDamageAssessment assessment = AiDamageResponse.Assess(sim);
        var dmgState = default(AiDamageResponseState);
        Controls dmgControls = AiDamageResponse.ComputeDamagedFlightControls(
            sim, in assessment, ref dmgState, new Vec3(0.0, -1.0, 0.0));
        Assert.True(double.IsFinite(dmgControls.Elevator));
        Assert.True(double.IsFinite(dmgControls.Throttle));
        Assert.True(ground.HeightAtCalls >= 4);
    }

    [Fact]
    public void TrafficWorld_KurskSeededAirActors_AllResolveToRealAirTrafficArchetypes()
    {
        string opPath = Path.Combine(RepoRoot(), "game", "assets", "online_operations", "kursk-air-supremacy-1943.json");
        string afPath = Path.Combine(RepoRoot(), "game", "assets", "airfields", "airfields.json");
        OperationDefinition op = OperationDefinition.Parse(File.ReadAllText(opPath));
        AirfieldCatalog airfields = AirfieldCatalog.Load(File.ReadAllText(afPath));

        var world = new TrafficWorld(maxActors: 4096);
        int seeded = world.SeedOperationAo(op, airfields, TrafficDensityPreset.High, seed: 19430712UL);
        Assert.True(seeded > 0);

        int airCount = 0;
        bool sawSoviet = false;
        bool sawAxis = false;
        for (int i = 0; i < world.ActorCount; i++)
        {
            ref readonly TrafficActorRecord actor = ref world.GetActor(i);
            if (actor.Domain != TrafficDomain.Air) continue;
            airCount++;

            Assert.True(
                AirTrafficPlanner.TryGetArchetype(actor.ArchetypeId, out AirTrafficArchetype arch),
                $"Unknown air archetype {actor.ArchetypeId} for faction {actor.Faction}");
            Assert.False(string.IsNullOrWhiteSpace(arch.AircraftId));
            Assert.True(arch.WingSpanM > 5.0);
            Assert.True(arch.FuselageLengthM > 4.0);

            if (actor.Faction == TrafficFaction.Soviet)
            {
                sawSoviet = true;
                Assert.True(arch.AircraftId is "il4" or "pe2",
                    $"Expected authentic Soviet air traffic aircraft (il4/pe2), got {arch.AircraftId}");
            }
            if (actor.Faction == TrafficFaction.Axis)
            {
                sawAxis = true;
                Assert.True(arch.AircraftId is "ju52-3m" or "he111-h16",
                    $"Expected authentic Axis air traffic aircraft, got {arch.AircraftId}");
            }
        }

        Assert.True(airCount > 0);
        Assert.True(sawSoviet);
        Assert.True(sawAxis);
    }
}
