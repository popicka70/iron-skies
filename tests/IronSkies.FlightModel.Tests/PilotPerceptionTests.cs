using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0036 step 2: human-like AI senses.</summary>
public class PilotPerceptionTests
{
    private const double Dt = 1.0 / 240.0;

    // Observer flies north (heading 0): body X = north, Y = east, Z = down.
    private static readonly AircraftState Observer = new()
    {
        Position = new Vec3(0.0, 0.0, 3000.0),
        VelocityEnu = new Vec3(0.0, 120.0, 0.0),
        Orientation = Quat.FromHeading(0.0),
        MassKg = 3000.0,
        FuelKg = 300.0,
    };

    private static readonly Vec3 Ahead500 = new(0.0, 500.0, 0.0);

    private static AircraftState Bandit(Vec3 position, Vec3 velocity) => new()
    {
        Position = position,
        VelocityEnu = velocity,
        Orientation = Quat.FromHeading(0.0),
        MassKg = 3000.0,
        FuelKg = 300.0,
    };
    private static readonly Vec3 Behind300 = new(0.0, -300.0, 0.0);

    /// <summary>Runs until the pilot first sees the target; returns seconds or +inf.</summary>
    private static double SecondsToSpot(PilotPerception p, Vec3 displacement, double maxSeconds,
        Vec3? sun = null, ILineOfSightQuery? los = null, double loadFactorG = 1.0)
    {
        for (int i = 1; i <= (int)(maxSeconds / Dt); i++)
        {
            p.Update(Observer, loadFactorG, displacement, Observer.VelocityEnu, Dt, sun, los);
            if (p.Current.Visible)
            {
                return i * Dt;
            }
        }

        return double.PositiveInfinity;
    }

    [Fact]
    public void Physiology_IsBitIdenticalToPlayerVisionModel()
    {
        var player = new PilotGVisionModel();
        var shared = new PilotGPhysiology();
        double[] profile = [1.0, 4.5, 6.0, 7.5, 9.5, 9.5, 5.0, 2.0, -2.0, -3.5, -4.5, 0.0, 1.0, 1.0];
        foreach (double g in profile)
        {
            for (int i = 0; i < 120; i++)
            {
                player.Step(g, Dt, inCockpit: true);
                shared.Step(PilotGPhysiology.SanitizeG(g), PilotGPhysiology.SanitizeStep(Dt));
                Assert.Equal(player.PositiveDeficit, shared.PositiveDeficit);
                Assert.Equal(player.NegativeCongestion, shared.NegativeCongestion);
            }
        }

        Assert.Equal(PilotGVisionModel.PositiveGOnset, PilotGPhysiology.PositiveGOnset);
        Assert.Equal(PilotGVisionModel.PositiveGFull, PilotGPhysiology.PositiveGFull);
        Assert.Equal(PilotGVisionModel.NegativeGOnset, PilotGPhysiology.NegativeGOnset);
        Assert.Equal(PilotGVisionModel.NegativeGFull, PilotGPhysiology.NegativeGFull);
    }

    [Fact]
    public void TargetAhead_IsSpottedWithinSeconds()
    {
        for (ulong seed = 1; seed <= 10; seed++)
        {
            double t = SecondsToSpot(new PilotPerception(seed: seed), Ahead500, 6.0);
            Assert.True(t < 6.0, $"seed {seed}: not spotted");
        }
    }

    [Fact]
    public void TargetDeadAstern_IsNeverSeen()
    {
        var p = new PilotPerception(seed: 7);
        Assert.Equal(double.PositiveInfinity, SecondsToSpot(p, Behind300, 20.0));
        Assert.False(p.Contact.Known);
    }

    [Fact]
    public void TargetUnderTheNose_IsHidden_ButVisibleOverTheSide()
    {
        // 31° below, dead ahead: hidden by the nose (forward limit 10°).
        Vec3 underNose = new(0.0, 500.0, -300.0);
        Assert.Equal(double.PositiveInfinity, SecondsToSpot(new PilotPerception(seed: 3), underNose, 20.0));

        // 25° below, abeam: visible over the side (side limit 30°).
        Vec3 belowAbeam = new(500.0, 0.0, -233.0);
        Assert.True(SecondsToSpot(new PilotPerception(seed: 3), belowAbeam, 20.0) < 20.0);
    }

    [Fact]
    public void TargetInTheSun_IsNeverSeen()
    {
        Vec3 sun = new Vec3(0.0, 1.0, 0.05).NormalizedOrZero();
        Assert.Equal(double.PositiveInfinity,
            SecondsToSpot(new PilotPerception(seed: 5), Ahead500, 20.0, sun: sun));
    }

    [Fact]
    public void OccludedTarget_IsNeverSeen()
    {
        Assert.Equal(double.PositiveInfinity,
            SecondsToSpot(new PilotPerception(seed: 5), Ahead500, 20.0, los: new Cloud()));
    }

    [Fact]
    public void DistantTargets_TakeLongerToSpot()
    {
        double near = 0.0, far = 0.0;
        const int Seeds = 40;
        for (ulong seed = 1; seed <= Seeds; seed++)
        {
            near += System.Math.Min(60.0, SecondsToSpot(new PilotPerception(seed: seed), new(0.0, 600.0, 0.0), 60.0));
            far += System.Math.Min(60.0, SecondsToSpot(new PilotPerception(seed: seed), new(0.0, 3000.0, 0.0), 60.0));
        }

        Assert.True(far / Seeds > 3.0 * (near / Seeds), $"near {near / Seeds:F2} s, far {far / Seeds:F2} s");
        Assert.Equal(double.PositiveInfinity,
            SecondsToSpot(new PilotPerception(seed: 1), new(0.0, 7000.0, 0.0), 30.0));
    }

    [Fact]
    public void Contact_LagsBeliefByReactionTime()
    {
        var p = new PilotPerception(seed: 2);
        int spottedTick = -1;
        int actedTick = -1;
        for (int i = 1; i <= 240 * 10 && actedTick < 0; i++)
        {
            p.Update(Observer, 1.0, Ahead500, Observer.VelocityEnu, Dt);
            if (spottedTick < 0 && p.Current.Known)
            {
                spottedTick = i;
            }

            if (p.Contact.Known)
            {
                actedTick = i;
            }
        }

        Assert.True(spottedTick > 0);
        Assert.Equal(60, actedTick - spottedTick); // 0.25 s at 240 Hz
    }

    [Fact]
    public void LostTarget_IsDeadReckonedThenForgotten()
    {
        var p = new PilotPerception(seed: 4);
        Vec3 crossing = new(0.0, 60.0, 0.0); // relative velocity: closing on our nose
        Vec3 targetVelocity = Observer.VelocityEnu + crossing;
        for (int i = 0; i < 240 * 6 && !p.Current.Visible; i++)
        {
            p.Update(Observer, 1.0, Ahead500, targetVelocity, Dt);
        }

        Assert.True(p.Current.Visible);
        Vec3 lastSeen = p.Current.RelativePosition;

        // Target slips into the blind cone astern.
        for (int i = 0; i < 240 * 2; i++)
        {
            p.Update(Observer, 1.0, Behind300, targetVelocity, Dt);
        }

        Assert.True(p.Current.Known);
        Assert.False(p.Current.Visible);
        Assert.True(p.Current.SecondsSinceSeen > 1.9);
        Assert.True(p.Current.RelativePosition.Y > lastSeen.Y + 60.0, "estimate did not move with remembered velocity");

        for (int i = 0; i < 240 * 9; i++)
        {
            p.Update(Observer, 1.0, Behind300, targetVelocity, Dt);
        }

        Assert.False(p.Current.Known);
    }

    [Fact]
    public void SustainedHighG_BlacksOutAndBlindsThePilot()
    {
        var p = new PilotPerception(seed: 8);
        for (int i = 0; i < 240 * 6; i++)
        {
            p.Update(Observer, 9.5, Ahead500, Observer.VelocityEnu, Dt);
        }

        Assert.True(p.Vision.Blackout > 0.95);
        Assert.False(p.Current.Visible);
        Assert.Equal(double.PositiveInfinity, SecondsToSpot(p, Ahead500, 0.5, loadFactorG: 9.5));
    }

    [Fact]
    public void GreyOut_NarrowsTheFieldOfView()
    {
        var p = new PilotPerception(seed: 9);
        for (int i = 0; i < 240 * 6; i++)
        {
            p.Update(Observer, 7.0, Ahead500, Observer.VelocityEnu, Dt);
        }

        Assert.InRange(p.Vision.FieldOfViewScale, 0.15, 0.6);
        Assert.Equal(double.PositiveInfinity, SecondsToSpot(p, new(500.0, 0.0, 0.0), 2.0, loadFactorG: 7.0));
    }

    [Fact]
    public void FitterPilots_TolerateMoreG()
    {
        var novice = new PilotPerception(PerceptionProfile.Novice, 1);
        var veteran = new PilotPerception(PerceptionProfile.Veteran, 1);
        for (int i = 0; i < 240 * 5; i++)
        {
            novice.Update(Observer, 6.0, Ahead500, Observer.VelocityEnu, Dt);
            veteran.Update(Observer, 6.0, Ahead500, Observer.VelocityEnu, Dt);
        }

        Assert.True(novice.PositiveDeficit > veteran.PositiveDeficit + 0.1);
    }

    [Fact]
    public void EstimationErrors_WanderAroundTheTruth()
    {
        var p = new PilotPerception(seed: 11);
        double sum = 0.0, sumSq = 0.0;
        int n = 0;
        for (int i = 0; i < 240 * 120; i++)
        {
            p.Update(Observer, 1.0, Ahead500, Observer.VelocityEnu, Dt);
            if (p.Current.Visible)
            {
                double err = p.Current.RelativePosition.Length / 500.0 - 1.0;
                sum += err;
                sumSq += err * err;
                n++;
            }
        }

        double mean = sum / n;
        double sigma = System.Math.Sqrt(sumSq / n - mean * mean);
        Assert.InRange(System.Math.Abs(mean), 0.0, 0.08);
        Assert.InRange(sigma, 0.06, 0.18); // profile: 12 %
    }

    [Fact]
    public void SameSeed_IsDeterministic_DifferentSeed_Differs()
    {
        var a = new PilotPerception(seed: 42);
        var b = new PilotPerception(seed: 42);
        var c = new PilotPerception(seed: 43);
        bool differs = false;
        for (int i = 0; i < 240 * 5; i++)
        {
            Vec3 d = new(30.0 * DeterministicMath.Sin(i * Dt), 500.0 - i * 0.05, 10.0);
            a.Update(Observer, 2.0, d, Observer.VelocityEnu, Dt);
            b.Update(Observer, 2.0, d, Observer.VelocityEnu, Dt);
            c.Update(Observer, 2.0, d, Observer.VelocityEnu, Dt);
            Assert.Equal(a.Contact, b.Contact);
            differs |= a.Current != c.Current;
        }

        Assert.True(differs);

        a.Reset();
        var fresh = new PilotPerception(seed: 42);
        for (int i = 0; i < 240; i++)
        {
            a.Update(Observer, 1.0, Ahead500, Observer.VelocityEnu, Dt);
            fresh.Update(Observer, 1.0, Ahead500, Observer.VelocityEnu, Dt);
            Assert.Equal(fresh.Contact, a.Contact);
        }
    }

    [Fact]
    public void Update_DoesNotAllocate()
    {
        var p = new PilotPerception(seed: 1);
        var sun = new Vec3(0.3, 0.3, 0.9);
        var los = new Cloud(clear: true);
        for (int i = 0; i < 2_000; i++)
        {
            p.Update(Observer, 3.0, Ahead500, Observer.VelocityEnu, Dt, sun, los);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                p.Update(Observer, 3.0 + (i % 7), Ahead500, Observer.VelocityEnu, Dt, sun, los);
            }
        });
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void InvalidProfileOrTick_Throws()
    {
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new PilotPerception(new PerceptionProfile(ReactionSeconds: 2.0)));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new PilotPerception(new PerceptionProfile(MaxDetectionRangeM: 100.0)));
        Assert.Throws<ArgumentOutOfRangeException>(() => new PilotPerception(tickSeconds: 0.0));
        var p = new PilotPerception();
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            p.Update(Observer, 1.0, Ahead500, Vec3.Zero, 0.0));
    }

    [Fact]
    public void PerceivingPursuitPilot_SearchesForUnseenTarget_AndHoldsFire()
    {
        var pilot = new PursuitPilot(new PilotPerception(seed: 1));
        AircraftState target = Bandit(Observer.Position + Behind300, Observer.VelocityEnu);
        for (int i = 0; i < 240 * 5; i++)
        {
            Controls c = pilot.Compute(Observer, target, Dt);
            Assert.False(c.Fire);
        }

        Assert.True(pilot.Searching);
        Assert.Equal(double.PositiveInfinity, pilot.DistanceMeters);
    }

    [Fact]
    public void PerceivingPursuitPilot_FiresOnlyAfterSpottingAndReacting()
    {
        var legacy = new PursuitPilot();
        var human = new PursuitPilot(new PilotPerception(seed: 1));
        AircraftState target = Bandit(Observer.Position + Ahead500, Observer.VelocityEnu);

        Assert.True(legacy.Compute(Observer, target, Dt).Fire);
        Assert.False(human.Compute(Observer, target, Dt).Fire);

        bool fired = false;
        for (int i = 0; i < 240 * 6 && !fired; i++)
        {
            fired = human.Compute(Observer, target, Dt).Fire;
        }

        Assert.True(fired);
        Assert.False(human.Searching);
    }

    [Fact]
    public void PerceivingPursuitPilot_ClosesOnTargetInFlight()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 120.0));
        var pilot = new PursuitPilot(new PilotPerception(PerceptionProfile.Average, 17));
        AircraftState target = Bandit(new Vec3(400.0, 900.0, 1150.0), Vec3.Zero);
        double initial = (target.Position - sim.State.Position).Length;

        for (int i = 0; i < 10 * 240; i++)
        {
            sim.Step(pilot.Compute(sim.State, target, Dt, null, sim.Telemetry.LoadFactorG), Dt);
        }

        double final = (target.Position - sim.State.Position).Length;
        Assert.True(sim.State.IsFinite);
        Assert.True(final < initial, $"distance {initial:F0} -> {final:F0} m");
    }

    [Fact]
    public void PerceivingPursuitPilot_DoesNotAllocate()
    {
        var pilot = new PursuitPilot(new PilotPerception(seed: 1));
        AircraftState target = Bandit(Observer.Position + Ahead500, Observer.VelocityEnu);
        for (int i = 0; i < 2_000; i++)
        {
            pilot.Compute(Observer, target, Dt, null, 2.0);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                pilot.Compute(Observer, target, Dt, null, 2.0);
            }
        });
        Assert.Equal(0, allocated);
    }

    private static string MinimalAircraftJson(string extra = "") =>
        "{ \"id\": \"test\", \"displayName\": \"Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"maxStaticThrustN\": 8000, \"propellerEfficiency\": 0.85, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
        "\"idleRpm\": 600, \"maxRpm\": 2800, \"rpmLagSeconds\": 1, " +
        "\"maxManifoldPressureInHg\": 36, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95" +
        (string.IsNullOrEmpty(extra) ? "" : ", " + extra) + " }";

    [Fact]
    public void CanopyPerception_OmittedLeavesNullAndProfileUnchanged()
    {
        AircraftDefinition def = AircraftLoader.Parse(MinimalAircraftJson());
        Assert.Null(def.Perception);
        Assert.Same(PerceptionProfile.Average, PerceptionProfile.Average.ApplyCanopy(def.Perception));
    }

    [Fact]
    public void CanopyPerception_PartialOverrideAndValidation()
    {
        AircraftDefinition partial = AircraftLoader.Parse(
            MinimalAircraftJson("\"perception\": { \"rearBlindHalfAngleDeg\": 14.0 }"));
        Assert.NotNull(partial.Perception);
        PerceptionProfile profile = PerceptionProfile.Average.ApplyCanopy(partial.Perception);
        Assert.Equal(14.0 * DeterministicMath.DegToRad, profile.RearBlindHalfAngleRad, 12);
        Assert.Equal(PerceptionProfile.Average.DownwardLimitForwardRad, profile.DownwardLimitForwardRad, 12);
        Assert.Equal(PerceptionProfile.Average.DownwardLimitSideRad, profile.DownwardLimitSideRad, 12);

        Assert.Throws<InvalidDataException>(() => AircraftLoader.Parse(
            MinimalAircraftJson("\"perception\": { \"rearBlindHalfAngleDeg\": 95.0 }")));
        Assert.Throws<InvalidDataException>(() => AircraftLoader.Parse(
            MinimalAircraftJson("\"perception\": { \"downwardLimitForwardDeg\": -1.0 }")));
        Assert.Throws<System.Text.Json.JsonException>(() => AircraftLoader.Parse(
            MinimalAircraftJson("\"perception\": { \"unknownKey\": 1.0 }")));
    }

    [Fact]
    public void CanopyPerception_AllFleetAircraftLoadAndBubbleSeesCloserToSix()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        foreach (string dir in Directory.GetDirectories(aircraftRoot))
        {
            if (!File.Exists(Path.Combine(dir, "aircraft.json")))
            {
                continue;
            }

            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            PerceptionProfile profile = PerceptionProfile.Average.ApplyCanopy(def.Perception);
            profile.Validate();
        }

        AircraftDefinition spit = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "spitfire-mk9"));
        AircraftDefinition mustang = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "p51d-25"));
        Assert.NotNull(spit.Perception);
        Assert.NotNull(mustang.Perception);

        // 17° off dead-six: inside Spitfire IX 24° rear blind cone, outside P-51D 14° cone.
        double angleFromTail = 17.0 * DeterministicMath.DegToRad;
        Vec3 offSix = new(
            400.0 * DeterministicMath.Sin(angleFromTail),
            -400.0 * DeterministicMath.Cos(angleFromTail),
            0.0);

        Assert.Equal(double.PositiveInfinity,
            SecondsToSpot(new PilotPerception(PerceptionProfile.Average.ApplyCanopy(spit.Perception), seed: 11),
                offSix, 15.0));
        Assert.True(
            SecondsToSpot(new PilotPerception(PerceptionProfile.Average.ApplyCanopy(mustang.Perception), seed: 11),
                offSix, 15.0) < 15.0);
    }

    [Fact]
    public void CloudSlabLineOfSight_BlocksAcrossOvercastDeckAndAllowsClearOrClose()
    {
        var overcast = new CloudLayerSpec(1_500.0, 2_500.0, 0.95);
        var broken = new CloudLayerSpec(1_500.0, 2_500.0, 0.30);
        var los = new CloudSlabLineOfSight();

        // Clear sky.
        los.UpdateLayers(default, default, default, false);
        Assert.True(los.IsClear(new Vec3(0.0, 0.0, 1_000.0), new Vec3(0.0, 2_000.0, 2_000.0)));

        // Both below base or both above top.
        los.UpdateLayers(in overcast, default, default, false);
        Assert.True(los.IsClear(new Vec3(0.0, 0.0, 1_200.0), new Vec3(0.0, 3_000.0, 0.0)));
        Assert.True(los.IsClear(new Vec3(0.0, 0.0, 2_800.0), new Vec3(0.0, 3_000.0, 0.0)));

        // Crossing an overcast slab blocks sight and prevents spotting.
        Assert.False(los.IsClear(new Vec3(0.0, 0.0, 1_200.0), new Vec3(0.0, 2_000.0, 1_800.0)));
        var belowObserver = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 1_200.0),
            VelocityEnu = new Vec3(0.0, 120.0, 0.0),
            Orientation = Quat.FromHeading(0.0),
            MassKg = 3000.0,
            FuelKg = 300.0,
        };
        var p = new PilotPerception(seed: 5);
        for (int i = 0; i < 240 * 10; i++)
        {
            p.Update(belowObserver, 1.0, new Vec3(0.0, 1_500.0, 1_800.0), belowObserver.VelocityEnu, Dt, null, los);
            Assert.False(p.Current.Visible);
        }

        // Inside cloud: short 150 m visual range is clear; 1000 m is occluded.
        Assert.True(los.IsClear(new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 150.0, 0.0)));
        Assert.False(los.IsClear(new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 1_000.0, 0.0)));

        // Broken cumulus (0.30 coverage) leaves 1000 m clear.
        los.UpdateLayers(in broken, default, default, false);
        Assert.True(los.IsClear(new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 1_000.0, 0.0)));

        // Storm gain amplifies extinction.
        var medium = new CloudLayerSpec(1_500.0, 2_500.0, 0.75);
        los.UpdateLayers(in medium, default, default, hasStormCell: false);
        Assert.True(los.IsClear(new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 450.0, 0.0)));
        los.UpdateLayers(in medium, default, default, hasStormCell: true);
        Assert.False(los.IsClear(new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 450.0, 0.0)));
    }

    [Fact]
    public void CloudSlabLineOfSight_DoesNotAllocate()
    {
        var los = new CloudSlabLineOfSight();
        los.UpdateLayers(new CloudLayerSpec(1_500.0, 2_500.0, 0.8), default, default, true);
        var p = new PilotPerception(seed: 1);
        var sun = new Vec3(0.3, 0.3, 0.9);
        for (int i = 0; i < 1_000; i++)
        {
            p.Update(Observer, 2.0, Ahead500, Observer.VelocityEnu, Dt, sun, los);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                p.Update(Observer, 2.0 + (i % 5), Ahead500, Observer.VelocityEnu, Dt, sun, los);
            }
        });
        Assert.Equal(0, allocated);
    }

    private sealed class Cloud(bool clear = false) : ILineOfSightQuery
    {
        public bool IsClear(Vec3 observerPosition, Vec3 displacement) => clear;
    }
}
