using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 landing physics (ADR-0018): gentle landings on realistic airfield surfaces are
/// undamaged, settle smoothly and never burn; firm → hard → crash landings degrade
/// progressively; survivable ground-contact damage does not ignite the fuel.
/// Surfaces come from <see cref="LandingScenarioHarness"/>: the ideal plane, the production
/// <see cref="GradedAirfieldGround"/> over a whole-metre 25 m DEM (the <c>AirfieldSurface</c>
/// path), and the same source through the game's 1 m <c>GlobeContactSurface</c> patches with a
/// per-tick re-anchored tangent frame (the <c>GlobeFlight</c> path).
/// </summary>
public sealed class LandingPhysicsTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public LandingPhysicsTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    public static IEnumerable<object[]> AllAircraft() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(dir => new object[] { Path.GetFileName(dir) })
            .OrderBy(row => (string)row[0], StringComparer.Ordinal);

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    // ---------------------------------------------------------------------------------------
    // Rigid-body translational integration (ADR-0018)
    // ---------------------------------------------------------------------------------------

    [Theory]
    [InlineData(1, 0.3)] // pitch rate
    [InlineData(2, 0.3)] // yaw rate
    [InlineData(1, -0.3)]
    public void BodyRates_DoNotAddSpuriousTranslationalAcceleration(int axis, double rateRadS)
    {
        // Newton: dv/dt = R(q) F / m. An angular rate changes the world acceleration only through
        // the small aerodynamic rate derivatives, never by the kinematic omega x v (the old
        // body-frame form rotated back with the pre-step q added V * rate = 30 m/s^2 here).
        AircraftDefinition d = Load("spitfire-mk9");
        Vec3 Accel(Vec3 omega)
        {
            AircraftState state = AircraftState.CreateAirborne(d, 3000.0, 100.0);
            state.AngularVelocityBody = omega;
            var sim = new AircraftSimulator(d, state);
            sim.SetGearAndFlaps(0.0, 0.0);
            Vec3 v0 = sim.State.VelocityEnu;
            sim.Step(new Controls(Throttle: 0.7, Mixture: 0.85), Dt);
            return (sim.State.VelocityEnu - v0) / Dt;
        }

        Vec3 rate = axis == 1 ? new Vec3(0.0, rateRadS, 0.0) : new Vec3(0.0, 0.0, rateRadS);
        double spurious = (Accel(rate) - Accel(Vec3.Zero)).Length;
        _output.WriteLine($"axis={axis} rate={rateRadS} |delta a|={spurious:F3} m/s^2 (kinematic V*rate={100.0 * System.Math.Abs(rateRadS):F1})");
        Assert.True(spurious < 2.0, $"rate {rateRadS} rad/s changed the world acceleration by {spurious:F2} m/s^2");
    }

    [Fact]
    public void GentleWheelLanding_OldRotatingFrameCatapult_IsGone()
    {
        // Pre-fix the springback pitch-down after a wheel landing turned -omega x v into ~1 g of
        // upward acceleration: 3–6 m rebounds, gear damage and (Fw 190) fire at 0.4 m/s sink.
        foreach (string id in new[] { "spitfire-mk9", "bf109-g6", "fw190-a8", "p51d-25" })
        {
            LandingOutcome r = LandingScenarioHarness.Run(Load(id), LandingSurfaceKind.Flat, LandingStyle.Wheel, 0.4);
            _output.WriteLine($"{id}: {r}");
            Assert.Equal(1.0, r.HealthFraction, 12);
            Assert.True(r.MaxReboundM < 0.35, $"{id}: wheel landing rebounded {r.MaxReboundM:F2} m");
            Assert.Equal(0.0, r.FinalFire);
        }
    }

    // ---------------------------------------------------------------------------------------
    // Gentle landings on flat, airfield-DEM and globe surfaces (whole fleet)
    // ---------------------------------------------------------------------------------------

    [Theory]
    [MemberData(nameof(AllAircraft))]
    public void GentleLanding_AllSurfaces_IsUndamagedSmoothAndNeverBurns(string id)
    {
        AircraftDefinition d = Load(id);
        foreach ((LandingSurfaceKind surface, double sink) in new[]
        {
            (LandingSurfaceKind.Flat, 1.0),
            (LandingSurfaceKind.AirfieldDem, 0.5),
            (LandingSurfaceKind.GlobeAirfieldDem, 0.8),
        })
        {
            LandingOutcome r = LandingScenarioHarness.Run(d, surface, LandingStyle.ThreePoint, sink, rolloutSeconds: 14.0);
            _output.WriteLine($"{id,-14} {surface,-16} sink={sink:F1}: {r}");
            string label = $"{id} {surface} sink={sink}";
            Assert.True(r.Touched, $"{label}: never touched down");
            Assert.False(r.Crashed, $"{label}: crashed ({r.Cause})");
            Assert.False(r.AnyGearCollapsed, $"{label}: gear collapsed");
            Assert.False(r.PropellerStruck, $"{label}: propeller strike");
            Assert.False(r.WingtipStruck, $"{label}: wingtip strike");
            Assert.Equal(1.0, r.HealthFraction, 12);
            Assert.Equal(0.0, r.FinalFire);
            Assert.True(r.MaxReboundM < 0.15, $"{label}: bounced {r.MaxReboundM:F3} m");
            Assert.True(r.RolloutPitchRateRmsDegS < 1.0, $"{label}: rollout pitch-rate RMS {r.RolloutPitchRateRmsDegS:F2} deg/s");
            Assert.True(r.RolloutVerticalAccelRmsMs2 < 0.5, $"{label}: rollout vertical-accel RMS {r.RolloutVerticalAccelRmsMs2:F2} m/s^2");
            Assert.True(r.RolloutPeakVerticalAccelMs2 < 3.0, $"{label}: rollout vertical-accel peak {r.RolloutPeakVerticalAccelMs2:F2} m/s^2");
        }
    }

    [Theory]
    [MemberData(nameof(AllAircraft))]
    public void GentleWheelLanding_GlobeAirfield_IsUndamagedAndNeverBurns(string id)
    {
        AircraftDefinition d = Load(id);
        if (LandingScenarioHarness.IsTricycle(d))
        {
            return;
        }

        LandingOutcome r = LandingScenarioHarness.Run(d, LandingSurfaceKind.GlobeAirfieldDem, LandingStyle.Wheel, 0.8, rolloutSeconds: 14.0);
        _output.WriteLine($"{id,-14} wheel globe: {r}");
        Assert.True(r.Touched);
        Assert.False(r.Crashed, $"{id}: crashed ({r.Cause})");
        Assert.False(r.AnyGearCollapsed);
        Assert.False(r.PropellerStruck);
        Assert.Equal(1.0, r.HealthFraction, 12);
        Assert.Equal(0.0, r.FinalFire);
        Assert.True(r.MaxReboundM < 0.35, $"{id}: wheel landing rebounded {r.MaxReboundM:F3} m");
    }

    [Fact]
    public void QuantisedDemRunway_IsWhatShookTheAircraft_GradedDeckRemovesIt()
    {
        // The legacy surface (DEM + constant 1 m strip lift) inherits the whole-metre DEM's
        // 0 %/4 % slope kinks; the graded deck removes the repeated wheel impacts.
        AircraftDefinition d = Load("spitfire-mk9");
        LandingOutcome legacy = LandingScenarioHarness.Run(d, LandingSurfaceKind.LegacyLiftedDem, LandingStyle.ThreePoint, 0.5);
        LandingOutcome graded = LandingScenarioHarness.Run(d, LandingSurfaceKind.AirfieldDem, LandingStyle.ThreePoint, 0.5);
        _output.WriteLine($"legacy: {legacy}");
        _output.WriteLine($"graded: {graded}");
        Assert.True(legacy.Bounces >= 2 && legacy.RolloutPeakVerticalAccelMs2 > 10.0,
            "the quantised-DEM runway should reproduce the shaking it caused");
        Assert.Equal(0, graded.Bounces);
        Assert.True(graded.RolloutPeakVerticalAccelMs2 * 20.0 < legacy.RolloutPeakVerticalAccelMs2);
    }

    // ---------------------------------------------------------------------------------------
    // Progressive severity and fire coupling
    // ---------------------------------------------------------------------------------------

    [Fact]
    public void LandingSeverity_FirmHardCollapseCrash_IsProgressive_AndOnlyACrashBurns()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        LandingOutcome Run(double sink) =>
            LandingScenarioHarness.Run(d, LandingSurfaceKind.GlobeAirfieldDem, LandingStyle.ThreePoint, sink, rolloutSeconds: 20.0);

        LandingOutcome firm = Run(2.5);
        LandingOutcome hard = Run(4.6);
        LandingOutcome collapse = Run(6.8);
        LandingOutcome crash = Run(11.0);
        foreach ((string name, LandingOutcome r) in new[] { ("firm", firm), ("hard", hard), ("collapse", collapse), ("crash", crash) })
        {
            _output.WriteLine($"{name,-8}: {r}");
        }

        Assert.Equal(1.0, firm.HealthFraction, 12);
        Assert.False(firm.AnyGearCollapsed);

        Assert.True(hard.HealthFraction < 1.0 && hard.HealthFraction > 0.6, $"hard landing health {hard.HealthFraction:F3}");
        Assert.False(hard.AnyGearCollapsed);
        Assert.False(hard.Crashed);

        Assert.True(collapse.AnyGearCollapsed, "a 6.8 m/s slam should collapse the gear");
        Assert.False(collapse.Crashed, "a gear collapse is survivable");
        Assert.True(collapse.HealthFraction < hard.HealthFraction);

        // Survivable ground-contact damage never lights the fuel: no fire, no burn-down after 20 s.
        Assert.Equal(0.0, hard.FinalFire);
        Assert.Equal(0.0, collapse.FinalFire);

        Assert.True(crash.Crashed, "an 11 m/s slam is a fatal crash");
        Assert.True(crash.FinalFire > 0.0, "a genuine crash still burns");
    }

    [Fact]
    public void DamageModel_GroundContactLoss_DoesNotIgnite_ButTheSameStructuralLossFromCombatDoes()
    {
        var contact = new DamageModel();
        var combat = new DamageModel();
        for (int i = 0; i < 20 * 240; i++)
        {
            // 70 % of the airframe lost: as ground contact vs as battle damage.
            contact.Update(300.0, 1000.0, groundContactLoss: 700.0);
            contact.Tick(Dt, extinguish: false);
            combat.Update(300.0, 1000.0);
            combat.Tick(Dt, extinguish: false);
        }

        Assert.Equal(0.0, contact.Fire);
        Assert.Equal(0.0, contact.FuelDamage);
        Assert.Equal(0.0, contact.EngineDamage);
        Assert.Equal(0.3, contact.StructuralFraction, 12);
        Assert.True(contact.Smoke > 0.5, "a wrecked airframe still smokes");
        Assert.True(combat.Fire > 0.0, "the legacy structural blend still ignites battle damage");

        // Combat damage on top of contact damage blends normally: 300 HP of contact plus 400 HP
        // of hits leaves the systems blend at 40 % structural -> fuel damage.
        var mixed = new DamageModel();
        mixed.Update(300.0, 1000.0, groundContactLoss: 300.0);
        Assert.Equal(0.12, mixed.FuelDamage, 9);
    }

    [Fact]
    public void GearCollapseOnTheRunway_LeavesHealthStable_NoBurnDown()
    {
        AircraftDefinition d = Load("p51d-25");
        double healthAtRest = double.NaN;
        LandingOutcome r = LandingScenarioHarness.Run(d, LandingSurfaceKind.GlobeAirfieldDem, LandingStyle.ThreePoint, 6.8,
            rolloutSeconds: 30.0,
            observer: (t, sim, _) =>
            {
                if (t >= 8.0 && double.IsNaN(healthAtRest))
                {
                    healthAtRest = sim.Health;
                }
            });
        _output.WriteLine($"{r} healthAt8s={healthAtRest:F1}");
        Assert.True(r.AnyGearCollapsed);
        Assert.False(r.Crashed);
        Assert.Equal(0.0, r.FinalFire);
        // Only the last metres of the slide scrape; a fire would burn 12 HP/s.
        Assert.True(healthAtRest - r.HealthFraction * d.StructuralHealth < 0.01 * d.StructuralHealth,
            $"health kept falling after the slide: {healthAtRest:F1} -> {r.HealthFraction * d.StructuralHealth:F1}");
        Assert.True(r.HealthFraction > 0.2, "a gear collapse on the runway is survivable");
    }

    // ---------------------------------------------------------------------------------------
    // Graded runway surface
    // ---------------------------------------------------------------------------------------

    [Fact]
    public void RunwayGradeProfile_IsSmooth_ClearsTheDem_AndFollowsItsTrend()
    {
        AirfieldPlacementSpec runway = AirfieldCatalog.DefaultNormandyPlacement;
        var dem = new QuantizedDem();
        RunwayGradeProfile grade = RunwayGradeProfile.Build(runway, dem);
        double halfLength = runway.LengthMeters * 0.5;
        double maxSlopeChangePerMetre = 0.0;
        double maxDeviation = 0.0;
        double prevSlope = double.NaN;
        for (double s = -halfLength; s <= halfLength; s += 1.0)
        {
            double slope = grade.DeckAt(s + 0.5) - grade.DeckAt(s - 0.5);
            if (!double.IsNaN(prevSlope))
            {
                maxSlopeChangePerMetre = System.Math.Max(maxSlopeChangePerMetre, System.Math.Abs(slope - prevSlope));
            }
            prevSlope = slope;

            double deck = grade.DeckAt(s) + AirfieldCatalog.GroundOffset;
            for (double lateral = -runway.HalfWidthMeters; lateral <= runway.HalfWidthMeters; lateral += 2.0)
            {
                double e = runway.CenterEast + s * runway.FwdE + lateral * runway.RightE;
                double n = runway.CenterNorth + s * runway.FwdN + lateral * runway.RightN;
                double terrain = dem.HeightAt(e, n);
                Assert.True(deck >= terrain + 0.15, $"deck {deck:F2} m under DEM {terrain:F2} m at s={s}");
                maxDeviation = System.Math.Max(maxDeviation, System.Math.Abs(deck - AirfieldCatalog.GroundOffset - terrain));
            }
        }

        _output.WriteLine($"max slope change {maxSlopeChangePerMetre * 100:F4} %/m, max |deck-DEM| {maxDeviation:F2} m, shift {grade.ClearanceShiftMeters:F2} m");
        // The DEM kinks are 4 % per 25 m cell (a step of 4 %/m at the node); the deck bends < 0.05 %/m.
        Assert.True(maxSlopeChangePerMetre < 0.0005, $"deck slope changes {maxSlopeChangePerMetre * 100:F3} %/m");
        Assert.True(maxDeviation < 1.5, $"deck departs {maxDeviation:F2} m from the DEM");
    }

    [Fact]
    public void GradedAirfieldGround_IsTerrainOutsideTheStrip_AndDeckOnTheRunway()
    {
        var dem = new QuantizedDem();
        AirfieldPlacementSpec runway = AirfieldCatalog.DefaultNormandyPlacement;
        var ground = new GradedAirfieldGround(dem, new[] { runway });
        Assert.Equal(dem.HeightAt(0.0, 0.0), ground.HeightAt(0.0, 0.0));
        Assert.Equal(dem.HeightAt(runway.CenterEast + 200.0, runway.CenterNorth), ground.HeightAt(runway.CenterEast + 200.0, runway.CenterNorth));
        double deck = ground.GradeFor(0).DeckAt(0.0) + AirfieldCatalog.GroundOffset;
        Assert.Equal(deck, ground.HeightAt(runway.CenterEast, runway.CenterNorth), 9);
        // No crossfall on the paved strip.
        Assert.Equal(deck, ground.HeightAt(runway.CenterEast + runway.HalfWidthMeters * 0.9, runway.CenterNorth), 9);
    }

    [Fact]
    public void RollingOnGradedAirfieldGround_StepAllocatesNothing()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        var ground = new GradedAirfieldGround(new QuantizedDem(), new[] { AirfieldCatalog.DefaultNormandyPlacement });
        AirfieldPlacementSpec runway = AirfieldCatalog.DefaultNormandyPlacement;
        AircraftState state = AircraftState.CreateOnGround(d, 0.0);
        state.Position = new Vec3(runway.SpawnEast, runway.SpawnNorth,
            ground.HeightAt(runway.SpawnEast, runway.SpawnNorth) + state.Position.Z);
        var sim = new AircraftSimulator(d, state, ground);
        var controls = new Controls(Throttle: 0.6, GearDown: 1.0, Mixture: 0.85);
        for (int i = 0; i < 480; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 480; i++)
            {
                sim.Step(controls, Dt);
            }
        });
        Assert.Equal(0L, allocated);
        Assert.True(sim.Telemetry.OnGround);
    }
}
