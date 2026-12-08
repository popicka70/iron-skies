using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Deterministic forest-canopy collision and tree-clipping tests (spec 0017 remaining work #2):
/// clear sky, deep plunge fatal crash, shallow skim damage + drag, wingtip snag,
/// airfield/clearing/low-speed safety, null query bit-identity, and 0 B Step allocation.
/// </summary>
public sealed class ForestCanopyCrashTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class TestGround : IGroundSurface
    {
        private readonly Func<double, double, double> _height;

        public TestGround(Func<double, double, double> height) => _height = height;

        public double HeightAt(double eastMeters, double northMeters) =>
            _height(eastMeters, northMeters);
    }

    private sealed class TestForestCanopy : IForestCanopyQuery
    {
        private readonly Func<double, double, double> _canopyHeight;

        public TestForestCanopy(Func<double, double, double> canopyHeight) =>
            _canopyHeight = canopyHeight;

        public double CanopyHeightAt(double eastMeters, double northMeters) =>
            _canopyHeight(eastMeters, northMeters);
    }

    [Fact]
    public void ClearSkyAboveCanopy_DoesNotDamageOrCrash()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var ground = new TestGround((_, _) => 100.0);
        var canopy = new TestForestCanopy((_, _) => 28.0);
        AircraftState state = AircraftState.CreateAirborne(d, altitudeMeters: 135.0, speedMs: 120.0);
        var sim = new AircraftSimulator(d, state, ground, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);
        double initialHealth = sim.Health;

        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);
        for (int i = 0; i < 60; i++)
        {
            sim.Step(controls, Dt);
        }

        Assert.False(sim.Crashed);
        Assert.False(sim.CrashedIntoCanopy);
        Assert.False(sim.Destroyed);
        Assert.Equal(initialHealth, sim.Health);
        Assert.Equal(0.0, sim.LastCanopyPenetrationMeters);
    }

    [Fact]
    public void DeepPlungeBelowCanopy_TriggersFatalCanopyCrash()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var ground = new TestGround((_, _) => 50.0);
        var canopy = new TestForestCanopy((_, _) => 30.0);
        // Canopy top is 80 m; place aircraft at 74 m (6.0 m penetration > 3.0 m skim threshold).
        AircraftState state = AircraftState.CreateAirborne(d, altitudeMeters: 74.0, speedMs: 120.0);
        var sim = new AircraftSimulator(d, state, ground, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0), Dt);

        Assert.True(sim.Crashed);
        Assert.True(sim.CrashedIntoCanopy);
        Assert.True(sim.Destroyed);
        Assert.Equal(0.0, sim.Health);
        Assert.Equal(0.0, sim.Damage.StructuralFraction);
        Assert.Equal(Vec3.Zero, sim.State.VelocityEnu);
        Assert.Equal(Vec3.Zero, sim.State.AngularVelocityBody);
        Assert.True(sim.LastCanopyPenetrationMeters > AircraftSimulator.CanopySkimThresholdMeters);
    }

    [Fact]
    public void DiveFromAboveCanopyIntoDeepForest_CrashesDeterministically()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var canopy = new TestForestCanopy((east, _) => east >= 50.0 ? 30.0 : 0.0);
        // Start in clearing at 24 m (below 30 m forest ahead), flying east at 140 m/s.
        AircraftState state = AircraftState.CreateAirborne(
            d, altitudeMeters: 24.0, speedMs: 140.0, headingRad: DeterministicMath.Pi * 0.5);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);
        for (int i = 0; i < 240 && !sim.Crashed; i++)
        {
            sim.Step(controls, Dt);
        }

        Assert.True(sim.Crashed);
        Assert.True(sim.CrashedIntoCanopy);
        Assert.Equal(0.0, sim.Health);
        Assert.Equal(Vec3.Zero, sim.State.VelocityEnu);
        Assert.True(sim.State.Position.X >= 40.0);
    }

    [Fact]
    public void ShallowCanopySkim_CausesProgressiveDamageAndDragWithoutInstantCrash()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var ground = new TestGround((_, _) => 100.0);
        var canopy = new TestForestCanopy((_, _) => 30.0);
        // Canopy top is 130 m; place aircraft at 128.5 m (1.5 m penetration <= 3.0 m skim threshold).
        AircraftState state = AircraftState.CreateAirborne(d, altitudeMeters: 128.5, speedMs: 120.0);
        var sim = new AircraftSimulator(d, state, ground, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        double initialHealth = sim.Health;
        double initialSpeed = sim.State.VelocityEnu.Length;

        // Compare against identical flight over zero canopy to isolate drag impulse + damage.
        AircraftState clearState = AircraftState.CreateAirborne(d, altitudeMeters: 128.5, speedMs: 120.0);
        var clearSim = new AircraftSimulator(d, clearState, ground, forestCanopy: NoForestCanopy.Instance);
        clearSim.SetGearAndFlaps(0.0, 0.0);

        var controls = new Controls(Throttle: 0.5, GearDown: 0.0);
        for (int i = 0; i < 12; i++)
        {
            sim.Step(controls, Dt);
            clearSim.Step(controls, Dt);
        }

        Assert.False(sim.Crashed);
        Assert.False(sim.CrashedIntoCanopy);
        Assert.InRange(sim.Health, 1.0, initialHealth - 1.0);
        Assert.True(sim.Damage.StructuralFraction < 1.0);
        Assert.True(sim.Damage.Smoke > 0.0);
        Assert.True(sim.LastCanopyPenetrationMeters > 0.0);
        Assert.True(sim.LastCanopyPenetrationMeters <= AircraftSimulator.CanopySkimThresholdMeters);
        Assert.True(sim.State.VelocityEnu.Length < clearSim.State.VelocityEnu.Length);
        Assert.True(sim.State.VelocityEnu.Length < initialSpeed);
    }

    [Fact]
    public void SustainedShallowSkim_EventuallyDestroysAndCrashesAircraft()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var canopy = new TestForestCanopy((_, _) => 30.0);
        // Hold just inside upper canopy (1.5 m below treetops) with slight climb input so it keeps skimming.
        AircraftState state = AircraftState.CreateAirborne(d, altitudeMeters: 28.5, speedMs: 120.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        var controls = new Controls(Elevator: 0.05, Throttle: 0.8, GearDown: 0.0);
        for (int i = 0; i < 240 * 4 && !sim.Crashed; i++)
        {
            if (sim.State.Position.Z > 29.0)
            {
                sim.State.Position = new Vec3(sim.State.Position.X, sim.State.Position.Y, 28.0);
            }
            sim.Step(controls, Dt);
        }

        Assert.True(sim.Crashed);
        Assert.True(sim.CrashedIntoCanopy);
        Assert.True(sim.Destroyed);
        Assert.Equal(0.0, sim.Health);
    }

    [Fact]
    public void AsymmetricWingtipClip_InducesRollAndYawTowardSnaggingWing()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        // Forest strictly on the east (+X) side of east=0; aircraft flies north (+Y) along east=-1.0
        // so its right wingtip (+Y body -> +X world) clips the canopy while left wingtip is clear.
        var canopy = new TestForestCanopy((east, _) => east >= 0.0 ? 28.0 : 0.0);
        AircraftState state = AircraftState.CreateAirborne(
            d, altitudeMeters: 26.5, speedMs: 120.0, headingRad: 0.0, eastMeters: -1.0, northMeters: 0.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        sim.Step(new Controls(Throttle: 0.6, GearDown: 0.0), Dt);

        Assert.False(sim.Crashed);
        Assert.True(sim.LastCanopyPenetrationMeters > 0.0);
        Assert.True(sim.State.AngularVelocityBody.X > 0.0, "Right wing snag must roll right (+X).");
        Assert.True(sim.State.AngularVelocityBody.Z > 0.0, "Right wing snag must yaw right (+Z).");
    }

    [Fact]
    public void ClearingAndAirfieldSafety_ZeroCanopyAllowsSafeLowFlight()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        // Airfield/clearing returns 0 m canopy height even when adjacent forest is 30 m.
        var canopy = new TestForestCanopy((_, north) => north > 500.0 ? 30.0 : 0.0);
        AircraftState state = AircraftState.CreateAirborne(
            d, altitudeMeters: 5.0, speedMs: 90.0, headingRad: 0.0, eastMeters: 0.0, northMeters: 0.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);
        double initialHealth = sim.Health;

        var controls = new Controls(Throttle: 0.8, GearDown: 0.0);
        for (int i = 0; i < 240; i++) // ~90 m north, still inside clearing (< 500 m)
        {
            sim.Step(controls, Dt);
        }

        Assert.False(sim.Crashed);
        Assert.False(sim.CrashedIntoCanopy);
        Assert.Equal(initialHealth, sim.Health);
        Assert.Equal(0.0, sim.LastCanopyPenetrationMeters);
    }

    [Fact]
    public void OnGroundAndBelowTakeoffSpeed_NeverTriggerFalseTreeStrikes()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        // Adversarial non-zero canopy query: even if canopy were non-zero under the runway,
        // on-ground and below-takeoff-speed guards must prevent any strike.
        var canopy = new TestForestCanopy((_, _) => 30.0);

        // 1. On the ground at full takeoff roll speed.
        AircraftState onGroundState = AircraftState.CreateOnGround(d, groundHeightMeters: 0.0);
        var groundSim = new AircraftSimulator(d, onGroundState, FlatGround.Instance, forestCanopy: canopy);
        double groundHealth = groundSim.Health;
        for (int i = 0; i < 240; i++)
        {
            groundSim.Step(new Controls(Throttle: 0.8, GearDown: 1.0), Dt);
        }
        Assert.False(groundSim.Crashed);
        Assert.Equal(groundHealth, groundSim.Health);
        Assert.Equal(0.0, groundSim.LastCanopyPenetrationMeters);

        // 2. Just lifted off / bouncing below takeoff speed threshold.
        double belowTakeoffSpeed = AircraftSimulator.MinCanopyStrikeSpeedMs(d) * 0.6;
        AircraftState slowState = AircraftState.CreateAirborne(d, altitudeMeters: 5.0, speedMs: belowTakeoffSpeed);
        var slowSim = new AircraftSimulator(d, slowState, FlatGround.Instance, forestCanopy: canopy);
        double slowHealth = slowSim.Health;
        slowSim.Step(new Controls(Throttle: 0.0, GearDown: 1.0), Dt);
        Assert.False(slowSim.Crashed);
        Assert.Equal(slowHealth, slowSim.Health);
        Assert.Equal(0.0, slowSim.LastCanopyPenetrationMeters);
    }

    [Fact]
    public void NullForestCanopy_IsBitIdenticalToLegacyConstructor()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var legacy = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 35.0, 110.0), FlatGround.Instance);
        var explicitNull = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 35.0, 110.0), FlatGround.Instance, forestCanopy: null);

        var controls = new Controls(Elevator: -0.02, Aileron: 0.01, Throttle: 0.75, GearDown: 0.0);
        for (int i = 0; i < 2_000; i++)
        {
            legacy.Step(controls, Dt);
            explicitNull.Step(controls, Dt);
        }

        Assert.Equal(legacy.State.StateHash(), explicitNull.State.StateHash());
        Assert.Equal(legacy.Health, explicitNull.Health);
        Assert.Equal(legacy.Crashed, explicitNull.Crashed);
    }

    [Fact]
    public void ForestCanopyHeights_ComputesDeterministicUplandAndSwampHeights()
    {
        // Pure spruce/fir weights (indices 2 and 4 -> 33 m and 34 m) vs birch (index 5 -> 19 m).
        long[] coniferWeights = { 0, 0, 50, 0, 50, 0 };
        double coniferUpland = ForestCanopyHeights.ForLeafClass(1, coniferWeights, isSwamp: false);
        double coniferSwamp = ForestCanopyHeights.ForLeafClass(1, coniferWeights, isSwamp: true);

        Assert.Equal(33.5 * ForestCanopyHeights.MeanTreeScale, coniferUpland, precision: 6);
        Assert.Equal(coniferUpland * ForestCanopyHeights.SwampScale, coniferSwamp, precision: 6);

        // Empty weights fall back cleanly per leaf class.
        double fallbackBroadleaf = ForestCanopyHeights.ForLeafClass(0, ReadOnlySpan<long>.Empty, isSwamp: false);
        double fallbackNeedle = ForestCanopyHeights.ForLeafClass(1, ReadOnlySpan<long>.Empty, isSwamp: false);
        Assert.True(fallbackNeedle > fallbackBroadleaf);
        Assert.True(fallbackBroadleaf > 20.0);

        // 2D tile weight table overload matches span overload.
        var table = new long[3, 6];
        table[0, 0] = 60; // beech 28
        table[0, 1] = 40; // oak 24
        double fromTable = ForestCanopyHeights.ForLeafClass(0, table, 6, isSwamp: false);
        double fromSpan = ForestCanopyHeights.ForLeafClass(0, new long[] { 60, 40, 0, 0, 0, 0 }, isSwamp: false);
        Assert.Equal(fromSpan, fromTable, precision: 10);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Step_WithForestCanopy_AllocatesZeroBytes(bool skimmingCanopy)
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var canopy = new TestForestCanopy((_, _) => 30.0);
        double startAlt = skimmingCanopy ? 28.5 : 150.0;
        AircraftState state = AircraftState.CreateAirborne(d, altitudeMeters: startAlt, speedMs: 120.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);
        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);

        // Warm up JIT before probing allocations.
        for (int i = 0; i < 2_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                AircraftState resetState = AircraftState.CreateAirborne(
                    d, altitudeMeters: startAlt, speedMs: 120.0);
                sim = new AircraftSimulator(d, resetState, FlatGround.Instance, forestCanopy: canopy);
                sim.SetGearAndFlaps(0.0, 0.0);
            },
            body: () =>
            {
                for (int i = 0; i < 2_000; i++)
                {
                    if (skimmingCanopy && sim.State.Position.Z > 29.0)
                    {
                        sim.State.Position = new Vec3(sim.State.Position.X, sim.State.Position.Y, 28.0);
                    }
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
