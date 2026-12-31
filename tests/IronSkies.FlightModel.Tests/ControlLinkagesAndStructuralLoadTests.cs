using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Quantitative verification suite for Spec 0157 (ADR-0068 Pillar 2):
/// per-axis &amp; redundant control linkages, ballistic jamming, stick-free hinge-moment
/// equilibrium &amp; fly-by-tab, wounded pilot force/G physiology, 7 WW2 structural archetypes,
/// coupled half-wing bending-relief + torsion, irreversible fatigue, weakest-side snap,
/// mass-balance-coupled flutter, k_GJ aileron reversal, and 0 B/tick allocation lock.
/// </summary>
public sealed class ControlLinkagesAndStructuralLoadTests(ITestOutputHelper output)
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    // ---- 1. Per-axis linkages, dual-redundant bomber cables & per-engine isolation -------------

    [Fact]
    public void PerAxisLinkages_SeveringAileronL_LeavesAileronRElevatorAndRudderFunctional()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        var sim = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 125.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        sim.AirframeDamage.SeverControlRun(ControlRunAxis.AileronL);
        Assert.Equal(ControlLinkageState.Severed, sim.AirframeDamage.GetControlRunState(ControlRunAxis.AileronL));
        Assert.Equal(ControlLinkageState.Intact, sim.AirframeDamage.GetControlRunState(ControlRunAxis.AileronR));
        Assert.Equal(ControlLinkageState.Intact, sim.AirframeDamage.GetControlRunState(ControlRunAxis.Elevator));
        Assert.Equal(ControlLinkageState.Intact, sim.AirframeDamage.GetControlRunState(ControlRunAxis.Rudder));
        Assert.True(sim.AirframeDamage.HasEvent(AirframeDamageEventFlags.CableSnapped));

        sim.Step(new Controls(Aileron: 0.9, Elevator: 0.6, Rudder: 0.7, Throttle: 0.75, Mixture: 0.9, GearDown: 0.0), Dt);

        Assert.True(sim.LastAileronRightDeflection > 0.65, $"AileronR should stay responsive: {sim.LastAileronRightDeflection:F3}");
        Assert.True(sim.LastElevatorDeflection > 0.50, $"Elevator should stay responsive: {sim.LastElevatorDeflection:F3}");
        Assert.True(sim.LastRudderDeflection > 0.55, $"Rudder should stay responsive: {sim.LastRudderDeflection:F3}");
    }

    [Fact]
    public void B17G_DualRedundantCables_FirstHitDropsTwoToOneWithFullAuthority_SecondHitSevers()
    {
        AircraftDefinition b17 = Load("b17g");
        Assert.NotNull(b17.CableRedundancy);
        Assert.Equal(new[] { 2, 2, 1 }, b17.CableRedundancy);

        var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 3000.0, 90.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(2, sim.AirframeDamage.GetCableRedundancy(0)); // elevator
        Assert.Equal(2, sim.AirframeDamage.GetCableRedundancy(1)); // rudder

        var pull = new Controls(Elevator: 0.80, Throttle: 0.75, Mixture: 0.9, GearDown: 0.0);
        sim.Step(pull, Dt);
        double intactElev = sim.LastElevatorDeflection;

        // First severing hit on B-17G elevator cable drops redundancy 2 -> 1 while retaining 100% authority.
        sim.AirframeDamage.HitControlRun(ControlRunAxis.Elevator, ControlLinkageState.Severed);
        Assert.Equal(1, sim.AirframeDamage.GetCableRedundancy(0));
        Assert.Equal(ControlLinkageState.Intact, sim.AirframeDamage.GetControlRunState(ControlRunAxis.Elevator));
        Assert.False(sim.AirframeDamage.IsFreeFloating(AirframePartId.ElevatorL));
        Assert.True(sim.AirframeDamage.HasEvent(AirframeDamageEventFlags.CableSnapped));

        sim.Step(pull, Dt);
        Assert.InRange(sim.LastElevatorDeflection / intactElev, 0.98, 1.02);

        // Second distinct hit drops redundancy 1 -> 0 and severs the elevator axis.
        sim.AirframeDamage.HitControlRun(ControlRunAxis.Elevator, ControlLinkageState.Severed);
        Assert.Equal(0, sim.AirframeDamage.GetCableRedundancy(0));
        Assert.Equal(ControlLinkageState.Severed, sim.AirframeDamage.GetControlRunState(ControlRunAxis.Elevator));
        Assert.True(sim.AirframeDamage.IsFreeFloating(AirframePartId.ElevatorL));
        Assert.True(sim.AirframeDamage.IsFreeFloating(AirframePartId.ElevatorR));
        Assert.Equal(ControlLinkageState.Intact, sim.AirframeDamage.GetControlRunState(ControlRunAxis.Rudder));

        // Verify via BallisticHitResolver that one fuselage shot decrements redundancy by at most 1 (never 2->0 in 1 shot).
        var ballisticState = new AirframeDamageState(b17.EngineCount);
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(b17);
        ballisticState.ConfigureAircraftTopology(b17, layout);
        DamagePartVolume rearFuse = layout.Volumes.First(v => v.PartId == AirframePartId.FuselageRear);
        var rng = new DeterministicRandom(42UL);
        var heavyHe = new Projectile
        {
            Velocity = new Vec3(-600.0, 0.0, 0.0), MuzzleSpeedMs = 600.0,
            Damage = 60.0, CaliberMm = 30.0, Kind = AmmunitionKind.Minengeschoss,
            PenetrationMmRha = 25.0, ExplosiveMassKg = 0.14, BlastRadiusM = 1.4,
        };
        // Aim into lower rear fuselage to bias elevator cables.
        Vec3 aim = rearFuse.CenterBody + new Vec3(0.0, 0.0, 0.35 * rearFuse.HalfExtentsBody.Z);
        BallisticHitResolver.ResolveProjectileHit(
            aim + new Vec3(3.0, 0.0, 0.0), aim - new Vec3(3.0, 0.0, 0.0),
            heavyHe, Vec3.Zero, Quat.Identity, layout, ballisticState, ref rng, out _);
        Assert.True(ballisticState.GetControlRunRedundancy(ControlRunAxis.Elevator) >= 1,
            "One single projectile must never consume both dual-redundant B-17G elevator cables at once.");
    }

    [Fact]
    public void B17G_Engine0Hit_LocksOnlyEngine0LeavingEngines1To3Responsive()
    {
        AircraftDefinition b17 = Load("b17g");
        var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 2500.0, 85.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        // Run all 4 engines at 90% throttle so latches settle cleanly.
        var high = new Controls(Throttle: 0.90, Mixture: 0.90, Radiator: 0.50, GearDown: 0.0);
        for (int i = 0; i < 240; i++)
        {
            sim.Step(high, Dt);
        }

        // Hit Engine0 via BallisticHitResolver with heavy HE until Engine0 controls latch stuck.
        DamagePartVolume eng0 = sim.HitboxLayout.Volumes.First(v => v.PartId == AirframePartId.Engine0);
        var rng = new DeterministicRandom(71UL);
        var heavy = new Projectile
        {
            Velocity = new Vec3(-700.0, 0.0, 0.0), MuzzleSpeedMs = 700.0,
            Damage = 40.0, CaliberMm = 30.0, Kind = AmmunitionKind.Minengeschoss,
            PenetrationMmRha = 25.0, ExplosiveMassKg = 0.09, BlastRadiusM = 0.55,
        };
        for (int s = 0; s < 4 && !sim.AirframeDamage.IsEngineControlsStuck(0); s++)
        {
            BallisticHitResolver.ResolveProjectileHit(
                eng0.CenterBody + new Vec3(2.0, 0.0, 0.0),
                eng0.CenterBody - new Vec3(2.0, 0.0, 0.0),
                heavy, Vec3.Zero, Quat.Identity, sim.HitboxLayout, sim.AirframeDamage, ref rng, out _);
        }

        Assert.True(sim.AirframeDamage.IsEngineControlsStuck(0));
        Assert.Equal((byte)1, sim.AirframeDamage.EngineControlsStuckMask);
        Assert.True(sim.AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.EngineControls));
        Assert.False(sim.AirframeDamage.IsEngineControlsStuck(1));
        Assert.False(sim.AirframeDamage.IsEngineControlsStuck(2));
        Assert.False(sim.AirframeDamage.IsEngineControlsStuck(3));

        // Now pull pilot throttle back to idle (0.05) for 2 seconds.
        var idle = new Controls(Throttle: 0.05, Mixture: 0.90, Radiator: 0.50, GearDown: 0.0);
        for (int i = 0; i < 480; i++)
        {
            sim.Step(idle, Dt);
        }

        // Engine0 stays stuck at high MAP/RPM; engines 1-3 throttle down to idle.
        double map0 = sim.EngineManifoldPressureAt(0);
        double map1 = sim.EngineManifoldPressureAt(1);
        double map2 = sim.EngineManifoldPressureAt(2);
        double map3 = sim.EngineManifoldPressureAt(3);
        Assert.True(map0 > map1 + 10.0, $"Engine0 should stay stuck high ({map0:F1}) vs Engine1 ({map1:F1})");
        Assert.True(map0 > map2 + 10.0, $"Engine0 should stay stuck high ({map0:F1}) vs Engine2 ({map2:F1})");
        Assert.True(map0 > map3 + 10.0, $"Engine0 should stay stuck high ({map0:F1}) vs Engine3 ({map3:F1})");
        output.WriteLine($"B-17G Engine0 stuck MAP={map0:F1} inHg vs E1={map1:F1}, E2={map2:F1}, E3={map3:F1}");
    }

    // ---- 2. Ballistic jamming across all 7 surfaces & fly-by-tab survival ----------------------

    [Theory]
    [InlineData(AirframePartId.AileronL, 0.55)]
    [InlineData(AirframePartId.AileronR, -0.45)]
    [InlineData(AirframePartId.FlapL, 0.65)]
    [InlineData(AirframePartId.FlapR, 0.50)]
    [InlineData(AirframePartId.ElevatorL, 0.40)]
    [InlineData(AirframePartId.ElevatorR, -0.35)]
    [InlineData(AirframePartId.Rudder, 0.60)]
    public void BallisticHit_CanJamAllSevenMovableSurfacesAtImpactDeflection(
        AirframePartId surface, double impactDeflection)
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(spit);
        DamagePartVolume vol = layout.Volumes.First(v => v.PartId == surface);

        bool jammed = false;
        double recordedDeflection = 0.0;
        var round = new Projectile
        {
            Velocity = new Vec3(-800.0, 0.0, 0.0), MuzzleSpeedMs = 800.0,
            Damage = 6.0, CaliberMm = 12.7, Kind = AmmunitionKind.ArmorPiercing,
            PenetrationMmRha = 18.0,
        };

        // Sweep deterministic seeds to verify gunfire deterministically jams this surface at its exact impact deflection.
        for (ulong seed = 1; seed <= 25 && !jammed; seed++)
        {
            var state = new AirframeDamageState(spit.EngineCount);
            state.ConfigureAircraftTopology(spit, layout);
            state.RecordSurfaceDeflection(surface, impactDeflection);
            var rng = new DeterministicRandom(seed);

            bool hit = BallisticHitResolver.ResolveProjectileHit(
                vol.CenterBody + new Vec3(0.9, 0.0, 0.0),
                vol.CenterBody - new Vec3(0.9, 0.0, 0.0),
                round, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _);
            if (hit && state.IsJammed(surface))
            {
                jammed = true;
                recordedDeflection = state.JammedDeflection(surface);
            }
        }

        Assert.True(jammed, $"Expected ballistic hit to jam {surface}");
        Assert.Equal(impactDeflection, recordedDeflection, 6);
    }

    [Fact]
    public void SeveredPrimaryElevator_StickFreeStabilityDrop15To28Percent_AndFlyByTabPitchesPlusMinus3Deg()
    {
        AircraftDefinition spit = Load("spitfire-mk9");

        // Compare Cm_alpha with intact vs severed elevator cables.
        var simFree = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 125.0));
        simFree.SetGearAndFlaps(0.0, 0.0);
        simFree.AirframeDamage.SeverControlRun(ControlRunAxis.Elevator);
        Assert.Equal(1.0, simFree.AirframeDamage.GetTrimTabIntegrity(0));

        simFree.Step(new Controls(Elevator: 0.0, TrimElevator: 0.0, Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);
        double fFreeE = simFree.AirframeDamage.ElevatorStickFreeFactor;
        double cmAlphaDropFrac = 1.0 - (simFree.LastDamageAero.EffectiveCmAlphaPerRad / spit.CmAlphaPerRad);
        Assert.InRange(fFreeE, 0.72, 0.85);
        Assert.InRange(cmAlphaDropFrac, 0.15, 0.28);

        // Also verify rudder stick-free Cn_beta reduction is 15-28%.
        var simFreeRud = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 125.0));
        simFreeRud.SetGearAndFlaps(0.0, 0.0);
        simFreeRud.AirframeDamage.SeverControlRun(ControlRunAxis.Rudder);
        simFreeRud.Step(new Controls(Rudder: 1.0, TrimRudder: 0.0, Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);
        double cnBetaDropFrac = 1.0 - (simFreeRud.LastDamageAero.EffectiveCnBetaPerRad / spit.CnBetaPerRad);
        Assert.InRange(simFreeRud.AirframeDamage.RudderStickFreeFactor, 0.72, 0.85);
        Assert.InRange(cnBetaDropFrac, 0.15, 0.28);

        // Fly-by-tab pitch test: primary stick Elevator = -1.0 is ignored, TrimElevator = +1.0 vs -1.0 sweeps AoA >= +-3 deg!
        double alphaNoseUpDeg = MeasureTrimSettledAlphaDeg(spit, trimElevator: 1.0, trimTabIntact: true);
        double alphaNeutralDeg = MeasureTrimSettledAlphaDeg(spit, trimElevator: 0.0, trimTabIntact: true);
        double alphaNoseDownDeg = MeasureTrimSettledAlphaDeg(spit, trimElevator: -1.0, trimTabIntact: true);

        Assert.True(alphaNoseUpDeg - alphaNeutralDeg >= 3.0,
            $"Fly-by-tab nose-up AoA delta must be >= +3 deg: neutral={alphaNeutralDeg:F2} up={alphaNoseUpDeg:F2}");
        Assert.True(alphaNeutralDeg - alphaNoseDownDeg >= 3.0,
            $"Fly-by-tab nose-down AoA delta must be >= -3 deg: neutral={alphaNeutralDeg:F2} down={alphaNoseDownDeg:F2}");
        output.WriteLine($"Stick-free F_free_e={fFreeE:F3} (CmAlpha drop={cmAlphaDropFrac:P1}), F_free_r={simFreeRud.AirframeDamage.RudderStickFreeFactor:F3} (CnBeta drop={cnBetaDropFrac:P1}), fly-by-tab AoA: +{alphaNoseUpDeg - alphaNeutralDeg:F2} / -{alphaNeutralDeg - alphaNoseDownDeg:F2} deg");

        // Losing trim tab zeroes delta_tab relief (TrimElevator = +1.0 matches TrimElevator = 0.0).
        double alphaNoTabDeg = MeasureTrimSettledAlphaDeg(spit, trimElevator: 1.0, trimTabIntact: false);
        Assert.InRange(DeterministicMath.Abs(alphaNoTabDeg - alphaNeutralDeg), 0.0, 0.15);

        // Gravity droop at near-zero qbar vs aerodynamic streamline at high qbar (no Sin(19*t) oscillation!).
        var lowQ = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 2.0));
        lowQ.AirframeDamage.SeverControlRun(ControlRunAxis.Elevator);
        lowQ.Step(new Controls(Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);
        double droopDefl = lowQ.LastElevatorDeflection;
        Assert.True(droopDefl < -0.25, $"Expected gravity droop TE-down at low qbar, got {droopDefl:F3}");

        static double MeasureTrimSettledAlphaDeg(AircraftDefinition d, double trimElevator, bool trimTabIntact)
        {
            var s = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
            s.SetGearAndFlaps(0.0, 0.0);
            s.AirframeDamage.SeverControlRun(ControlRunAxis.Elevator);
            if (!trimTabIntact)
            {
                s.AirframeDamage.DamageTrimTab(0, 1.0);
            }
            // Hold opposite primary stick to prove primary linkage is truly dead and only trim tab drives the surface.
            var ctrl = new Controls(
                Elevator: -trimElevator, TrimElevator: trimElevator,
                Throttle: 0.72, Mixture: 0.90, GearDown: 0.0);
            for (int i = 0; i < 360; i++)
            {
                s.Step(ctrl, Dt);
            }
            return s.Telemetry.AlphaRad * (180.0 / DeterministicMath.Pi);
        }
    }

    // ---- 3. Wounded pilot control blowback, slew limit & G physiology --------------------------

    [Fact]
    public void WoundedPilot_AttenuatesHighQDeflection_SlowsSlew_AndLowersGOnsetFrom38To28G()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        double highSpeed = 165.0; // high qbar (~14.5 kPa at 1000 m)

        var healthy = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1000.0, highSpeed));
        var wounded = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1000.0, highSpeed));
        healthy.SetGearAndFlaps(0.0, 0.0);
        wounded.SetGearAndFlaps(0.0, 0.0);
        wounded.AirframeDamage.DamagePilot(severe: false);
        Assert.Equal(PilotCondition.Wounded, wounded.AirframeDamage.Pilot);

        // First tick slew-rate check (0 -> 1.0 step input): wounded slew is strictly capped (3.0 /s * dt = 0.0125).
        var fullPull = new Controls(Elevator: 1.0, Aileron: 1.0, Rudder: 1.0, Throttle: 0.8, Mixture: 0.9, GearDown: 0.0);
        healthy.Step(fullPull, Dt);
        wounded.Step(fullPull, Dt);
        Assert.True(wounded.LastElevatorDeflection < healthy.LastElevatorDeflection * 0.15,
            $"Wounded first-tick slew should be rate-limited: healthy={healthy.LastElevatorDeflection:F3} wounded={wounded.LastElevatorDeflection:F3}");

        // After 0.5 s (> 0.333 s slew time), wounded pilot hits the high-qbar blowback cap (< healthy stiffening).
        for (int i = 0; i < 120; i++)
        {
            healthy.Step(fullPull, Dt);
            wounded.Step(fullPull, Dt);
        }
        Assert.True(wounded.LastElevatorDeflection < healthy.LastElevatorDeflection * 0.70,
            $"Expected strong wounded high-qbar blowback: healthy={healthy.LastElevatorDeflection:F3} wounded={wounded.LastElevatorDeflection:F3}");
        output.WriteLine($"Wounded high-qbar elev: healthy={healthy.LastElevatorDeflection:F3}, wounded={wounded.LastElevatorDeflection:F3} ({wounded.LastElevatorDeflection / healthy.LastElevatorDeflection:P1})");

        // PilotGPhysiology: Ok path is bit-identical to legacy 2-arg overload; Wounded triggers grey-out at +2.8 g vs +3.8 g.
        var gLegacy = new PilotGPhysiology();
        var gOk = new PilotGPhysiology();
        var gWounded = new PilotGPhysiology();

        for (int i = 0; i < 120; i++)
        {
            gLegacy.Step(3.3, 1.0 / 60.0);
            gOk.Step(3.3, 1.0 / 60.0, wounded: false);
            gWounded.Step(3.3, 1.0 / 60.0, wounded: true);
        }
        Assert.Equal(gLegacy.PositiveDeficit, gOk.PositiveDeficit);
        Assert.Equal(0.0, gOk.PositiveDeficit);
        Assert.True(gWounded.PositiveDeficit > 0.10,
            $"Wounded pilot at +3.3 g (> 2.8 g onset) must grey out; got deficit={gWounded.PositiveDeficit:F4}");

        // Verify exact onset boundaries (2.8 g wounded vs 3.8 g healthy) and halved recovery rate.
        Assert.Equal(0.0, PilotGPhysiology.PositiveTarget(2.8, wounded: true));
        Assert.True(PilotGPhysiology.PositiveTarget(2.9, wounded: true) > 0.0);
        Assert.Equal(0.0, PilotGPhysiology.PositiveTarget(3.8, wounded: false));
        Assert.True(PilotGPhysiology.PositiveTarget(3.9, wounded: false) > 0.0);

        var recHealthy = new PilotGPhysiology();
        var recWounded = new PilotGPhysiology();
        for (int i = 0; i < 180; i++)
        {
            recHealthy.Step(7.5, 1.0 / 60.0, wounded: false);
            recWounded.Step(5.8, 1.0 / 60.0, wounded: true);
        }
        double peakH = recHealthy.PositiveDeficit;
        double peakW = recWounded.PositiveDeficit;
        for (int i = 0; i < 60; i++)
        {
            recHealthy.Step(1.0, 1.0 / 60.0, wounded: false);
            recWounded.Step(1.0, 1.0 / 60.0, wounded: true);
        }
        double recoveredFracH = (peakH - recHealthy.PositiveDeficit) / peakH;
        double recoveredFracW = (peakW - recWounded.PositiveDeficit) / peakW;
        Assert.True(recoveredFracW < recoveredFracH * 0.72,
            $"Wounded arterial recovery must be slower (halved rate): healthy={recoveredFracH:F3} wounded={recoveredFracW:F3}");
        output.WriteLine($"PilotGPhysiology @3.3g: ok={gOk.PositiveDeficit:F3}, wounded={gWounded.PositiveDeficit:F3}; 1s recovery: ok={recoveredFracH:P1}, wounded={recoveredFracW:P1}");

        // Verify PilotGVisionModel (player overlay) and PilotPerception (AI) both propagate wounded onset at +3.3 g.
        var visionOk = new PilotGVisionModel();
        var visionWounded = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample sOk = default;
        PilotGVisionModel.PilotGVisionSample sWounded = default;
        for (int i = 0; i < 120; i++)
        {
            sOk = visionOk.Step(3.3, 1.0 / 60.0, inCockpit: true, pilotWounded: false);
            sWounded = visionWounded.Step(3.3, 1.0 / 60.0, inCockpit: true, pilotWounded: true);
        }
        Assert.False(sOk.Active);
        Assert.True(sWounded.Active && sWounded.GreyOut > 0.1f);

        var aiOk = new PilotPerception(PerceptionProfile.Average, seed: 11UL);
        var aiWounded = new PilotPerception(PerceptionProfile.Average, seed: 11UL);
        AircraftState dummy = AircraftState.CreateAirborne(spit, 1500.0, 120.0);
        for (int i = 0; i < 180; i++)
        {
            aiOk.Update(dummy, 3.4, new Vec3(400.0, 0.0, 0.0), Vec3.Zero, 1.0 / 60.0, pilotWounded: false);
            aiWounded.Update(dummy, 3.4, new Vec3(400.0, 0.0, 0.0), Vec3.Zero, 1.0 / 60.0, pilotWounded: true);
        }
        Assert.Equal(0.0, aiOk.PositiveDeficit);
        Assert.True(aiWounded.PositiveDeficit > 0.10);
    }

    // ---- 4. Seven structural archetypes & wing-fuel/store bending relief -----------------------

    [Fact]
    public void StructuralArchetypes_FleetCatalogValid_AndResidualBendingDifferentiatesAtQuarterIntegrity()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        string[] dirs = Directory.GetDirectories(aircraftRoot);
        Assert.Equal(49, dirs.Length);

        var spit = Load("spitfire-mk9");
        var p47 = Load("p47d-25");
        var b17 = Load("b17g");
        var b24 = Load("b24j");
        var wellington = Load("wellington-bx");
        var ho229 = Load("ho229-v3");
        var me163 = Load("me163-b1a");
        var ar234 = Load("ar234-b2");
        var me262 = Load("me262-a1a");

        Assert.Equal(StructuralArchetype.SingleSparMetal, spit.StructuralArchetype);
        Assert.Equal(StructuralArchetype.MultiSparMetal, p47.StructuralArchetype);
        Assert.Equal(StructuralArchetype.HeavyTrussBomber, b17.StructuralArchetype);
        Assert.Equal(StructuralArchetype.HeavyTrussBomber, b24.StructuralArchetype);
        Assert.True(b24.DavisWingOverride);
        Assert.Equal(StructuralArchetype.GeodeticFabric, wellington.StructuralArchetype);
        Assert.Equal(StructuralArchetype.WoodMonocoque, ho229.StructuralArchetype);
        Assert.Equal(StructuralArchetype.WoodMonocoque, me163.StructuralArchetype);
        Assert.Equal(StructuralArchetype.EarlyJet, ar234.StructuralArchetype);
        Assert.Equal(StructuralArchetype.EarlyJet, me262.StructuralArchetype);

        // Residual bending strength at I = 0.25:
        // SingleSparMetal < 38% (vs old 71% bug!), MultiSparMetal & GeodeticFabric retain significantly more.
        double kSpit = StructuralArchetypeCurves.ResidualBendingFactor(spit.StructuralArchetype, 0.25);
        double kP47 = StructuralArchetypeCurves.ResidualBendingFactor(p47.StructuralArchetype, 0.25);
        double kB17 = StructuralArchetypeCurves.ResidualBendingFactor(b17.StructuralArchetype, 0.25);
        double kB24 = StructuralArchetypeCurves.ResidualBendingFactor(b24.StructuralArchetype, 0.25, b24.DavisWingOverride);
        double kWelly = StructuralArchetypeCurves.ResidualBendingFactor(wellington.StructuralArchetype, 0.25);
        double kWood = StructuralArchetypeCurves.ResidualBendingFactor(ho229.StructuralArchetype, 0.25);
        double kLight = StructuralArchetypeCurves.ResidualBendingFactor(StructuralArchetype.LightAlloy, 0.25);
        double kJet = StructuralArchetypeCurves.ResidualBendingFactor(me262.StructuralArchetype, 0.25);

        Assert.True(kSpit < 0.38, $"SingleSparMetal k_arch(0.25) must be < 38%, got {kSpit:P1}");
        Assert.True(kP47 > kSpit + 0.20, $"MultiSparMetal ({kP47:P1}) must significantly exceed SingleSparMetal ({kSpit:P1})");
        Assert.True(kWelly > kP47 + 0.10, $"GeodeticFabric ({kWelly:P1}) must exceed MultiSparMetal ({kP47:P1})");
        Assert.True(kB24 < kB17 - 0.10, $"B-24J Davis wing ({kB24:P1}) must be lower than B-17G truss ({kB17:P1})");
        Assert.True(kLight < kSpit && kWood > kSpit && kJet > kSpit);
        output.WriteLine($"k_arch(0.25): SingleSpar={kSpit:P1}, MultiSpar={kP47:P1}, HeavyTruss={kB17:P1}, B24Davis={kB24:P1}, Geodetic={kWelly:P1}, Wood={kWood:P1}, EarlyJet={kJet:P1}, LightAlloy={kLight:P1}");
    }

    [Fact]
    public void WingFuelAndStores_RelieveRootBendingBy15To30PercentAtEqualGrossWeight()
    {
        // A. B-17G wing fuel (8,600 kg internal) vs identical gross weight carried purely in fuselage payload (0 wing fuel).
        AircraftDefinition b17WingFuel = Load("b17g");
        AircraftDefinition b17FuseLoad = CloneWithFuselageOnlyFuel(b17WingFuel);

        var simWingFuel = new AircraftSimulator(b17WingFuel, AircraftState.CreateAirborne(b17WingFuel, 3000.0, 95.0));
        var simFuseLoad = new AircraftSimulator(b17FuseLoad, AircraftState.CreateAirborne(b17FuseLoad, 3000.0, 95.0));
        simWingFuel.SetGearAndFlaps(0.0, 0.0);
        simFuseLoad.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(simWingFuel.State.MassKg, simFuseLoad.State.MassKg, 3);

        var pull = new Controls(Elevator: 0.45, Throttle: 0.70, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 30; i++)
        {
            simWingFuel.Step(pull, Dt);
            simFuseLoad.Step(pull, Dt);
        }

        double mbWing = 0.5 * (simWingFuel.LastStructuralLoad.LeftRootBendingNm + simWingFuel.LastStructuralLoad.RightRootBendingNm);
        double mbFuse = 0.5 * (simFuseLoad.LastStructuralLoad.LeftRootBendingNm + simFuseLoad.LastStructuralLoad.RightRootBendingNm);
        double reliefFracB17 = 1.0 - (mbWing / mbFuse);
        Assert.InRange(reliefFracB17, 0.15, 0.30);

        // B. Yak-9 explicit wing fuelTanks[] (480 kg in wings) vs equal gross weight in fuselage.
        AircraftDefinition yakWing = Load("yak9");
        AircraftDefinition yakFuse = CloneWithFuselageOnlyFuel(yakWing);
        var simYakW = new AircraftSimulator(yakWing, AircraftState.CreateAirborne(yakWing, 1500.0, 125.0));
        var simYakF = new AircraftSimulator(yakFuse, AircraftState.CreateAirborne(yakFuse, 1500.0, 125.0));
        simYakW.SetGearAndFlaps(0.0, 0.0);
        simYakF.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(simYakW.State.MassKg, simYakF.State.MassKg, 3);
        for (int i = 0; i < 30; i++)
        {
            simYakW.Step(pull, Dt);
            simYakF.Step(pull, Dt);
        }
        double mbYakW = 0.5 * (simYakW.LastStructuralLoad.LeftRootBendingNm + simYakW.LastStructuralLoad.RightRootBendingNm);
        double mbYakF = 0.5 * (simYakF.LastStructuralLoad.LeftRootBendingNm + simYakF.LastStructuralLoad.RightRootBendingNm);
        double reliefFracYak = 1.0 - (mbYakW / mbYakF);
        Assert.InRange(reliefFracYak, 0.15, 0.30);

        // C. External wing stores relief on Spitfire Mk IX (historical 2x 250 lb underwing bombs vs identical fuselage payload).
        AircraftDefinition spitBase = Load("spitfire-mk9");
        Dictionary<string, StoreDefinition> catalogue = LoadStores();
        StoreDefinition bomb = catalogue.Values.First(s => s.Kind == StoreKind.Bomb && s.MassKg is >= 100.0 and <= 150.0);
        var wingLoadout = new LoadoutDefinition
        {
            Name = "test-wing-bombs",
            Stations =
            [
                new StoreStation { StoreId = bomb.Id, Count = 1, PositionBody = new Vec3(0.0, -3.1, 0.25), Internal = false },
                new StoreStation { StoreId = bomb.Id, Count = 1, PositionBody = new Vec3(0.0, 3.1, 0.25), Internal = false },
            ],
        };
        var simWingStores = new AircraftSimulator(
            spitBase, AircraftState.CreateAirborne(spitBase, 1500.0, 125.0), loadout: wingLoadout, storeCatalogue: catalogue);
        double extraKg = 2.0 * bomb.MassKg;
        AircraftDefinition spitFuseHeavy = CloneWithExtraFuselageMass(spitBase, extraKg);
        var simFuseHeavy = new AircraftSimulator(spitFuseHeavy, AircraftState.CreateAirborne(spitFuseHeavy, 1500.0, 125.0));
        simWingStores.SetGearAndFlaps(0.0, 0.0);
        simFuseHeavy.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(simWingStores.State.MassKg, simFuseHeavy.State.MassKg, 3);
        for (int i = 0; i < 30; i++)
        {
            simWingStores.Step(pull, Dt);
            simFuseHeavy.Step(pull, Dt);
        }
        double mbStoreW = 0.5 * (simWingStores.LastStructuralLoad.LeftRootBendingNm + simWingStores.LastStructuralLoad.RightRootBendingNm);
        double mbStoreF = 0.5 * (simFuseHeavy.LastStructuralLoad.LeftRootBendingNm + simFuseHeavy.LastStructuralLoad.RightRootBendingNm);
        double reliefFracStores = 1.0 - (mbStoreW / mbStoreF);
        Assert.InRange(reliefFracStores, 0.15, 0.30);
        output.WriteLine($"Root M_b relief: B-17G wing fuel={reliefFracB17:P1}, Yak-9 wing fuel={reliefFracYak:P1}, Spitfire 2x250lb stores={reliefFracStores:P1}");
    }

    // ---- 5. Irreversible crack-growth fatigue & weakest-side (R/L) snap ------------------------

    [Fact]
    public void RepeatedModeratePulls_OnHalfIntegrityRightSpar_AccumulateIrreversibleFatigueAndSnapRightWing()
    {
        AircraftDefinition bf109 = Load("bf109-g6");
        var sim = new AircraftSimulator(bf109, AircraftState.CreateAirborne(bf109, 2500.0, 155.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        // Damage ONLY the RIGHT inner wing spar to 0.50 integrity; leave LEFT wing 100% intact!
        sim.AirframeDamage.DamagePart(AirframePartId.WingInnerR, 0.50);
        Assert.Equal(0.50, sim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerR), 6);
        Assert.Equal(1.0, sim.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL), 6);

        double prevFatigueR = 0.0;
        bool sawYieldWarning = false;
        bool sawMonotonicGrowth = false;
        bool sawZeroDecayDuringUnload = false;
        bool rightSnapped = false;

        // Alternate moderate 5-6 g pulls with 1 g level-flight unload intervals.
        for (int cycle = 0; cycle < 18 && !rightSnapped; cycle++)
        {
            // Keep airspeed in the 5-6 g maneuvering band for each cycle.
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            sim.State.VelocityEnu = fwd * 142.0;

            var modPull = new Controls(Elevator: 0.42, Throttle: 0.85, Mixture: 0.90, GearDown: 0.0);
            for (int i = 0; i < 180; i++) // 0.75 s pull
            {
                sim.Step(modPull, Dt);
                double fatR = sim.AirframeDamage.WingFatigue(1);
                Assert.True(fatR >= prevFatigueR, $"Fatigue must NEVER decay: {fatR} < {prevFatigueR}");
                if (fatR > prevFatigueR + 1e-6)
                {
                    sawMonotonicGrowth = true;
                }
                prevFatigueR = fatR;
                if (sim.LastStructuralLoad.StructuralWarningIntensity > 0.0
                    && sim.AirframeDamage.HasEvent(AirframeDamageEventFlags.SparYieldCrack))
                {
                    sawYieldWarning = true;
                }
                if (sim.AirframeDamage.IsDetached(AirframePartId.WingInnerR))
                {
                    rightSnapped = true;
                    break;
                }
            }

            if (rightSnapped)
            {
                break;
            }

            // Unload to ~1 g for 0.5 s: verify irreversible fatigue does NOT decay at all!
            double fatBeforeUnload = sim.AirframeDamage.WingFatigue(1);
            var unload = new Controls(Elevator: 0.0, Throttle: 0.80, Mixture: 0.90, GearDown: 0.0);
            for (int i = 0; i < 120; i++)
            {
                sim.Step(unload, Dt);
                Assert.True(sim.AirframeDamage.WingFatigue(1) >= fatBeforeUnload,
                    "Irreversible wing crack fatigue must never decay between pulls.");
            }
            if (fatBeforeUnload > 0.01)
            {
                sawZeroDecayDuringUnload = true;
            }
        }

        Assert.True(sawMonotonicGrowth, "Repeated 5-6 g pulls must monotonically grow irreversible _wingFatigue[1].");
        Assert.True(sawZeroDecayDuringUnload, "Fatigue must persist without decay across 1 g unload windows.");
        Assert.True(sawYieldWarning, "Expected progressive warning band & SparYieldCrack above R_comb > 0.75.");
        Assert.True(rightSnapped, $"Weaker RIGHT wing must snap after cumulative fatigue (final fatR={prevFatigueR:F3}).");
        Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingInnerL),
            "Intact LEFT wing must NOT snap when RIGHT wing is weaker (no hardcoded left breakup!).");
        Assert.True(sim.AirframeDamage.OverstressFraction > 0.0,
            "OverstressFraction must retain permanent structural fatigue rather than resetting to 0.");
        output.WriteLine($"Bf 109G-6 0.50-integrity right spar snapped with final _wingFatigue[1]={prevFatigueR:F3}, left attached={!sim.AirframeDamage.IsDetached(AirframePartId.WingInnerL)}");

        // Also verify Spec 0159 thermal spar softening hook k_T(T_spar,s) lowers bending margin and snaps heated right wing.
        var thermalSim = new AircraftSimulator(bf109, AircraftState.CreateAirborne(bf109, 2000.0, 145.0));
        thermalSim.SetGearAndFlaps(0.0, 0.0);
        thermalSim.AirframeDamage.SetSparThermalStrengthFactor(side: 1, factor: 0.30);
        var mildPull = new Controls(Elevator: 0.45, Throttle: 0.80, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 240 && !thermalSim.AirframeDamage.IsDetached(AirframePartId.WingInnerR); i++)
        {
            thermalSim.Step(mildPull, Dt);
        }
        Assert.True(thermalSim.AirframeDamage.IsDetached(AirframePartId.WingInnerR));
        Assert.False(thermalSim.AirframeDamage.IsDetached(AirframePartId.WingInnerL));
    }

    [Fact]
    public void RollingGAsymmetryAndOuterWingWeakestStation_LoadDowngoingWingHigherAndSnapOuterWing()
    {
        // 1. Positive roll rate (rolling right: right wing moves down -> higher local AoA -> higher root bending).
        AircraftDefinition spit = Load("spitfire-mk9");
        var simRoll = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2000.0, 145.0));
        simRoll.SetGearAndFlaps(0.0, 0.0);
        simRoll.State.AngularVelocityBody = new Vec3(2.2, 0.0, 0.0);
        simRoll.Step(new Controls(Elevator: 0.55, Aileron: 0.0, Throttle: 0.8, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.True(simRoll.LastStructuralLoad.RightRootBendingNm > simRoll.LastStructuralLoad.LeftRootBendingNm * 1.05,
            $"Rolling right must load downgoing right wing higher: L={simRoll.LastStructuralLoad.LeftRootBendingNm:F0}, R={simRoll.LastStructuralLoad.RightRootBendingNm:F0}");

        // 2. Right roll (+aileron -> left aileron TE down, right aileron TE up) adds nose-down torsion
        //    (reinforcing negative CmAc) on the LEFT wing; left roll (-aileron) mirrors onto the RIGHT wing.
        var simTorsionR = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2000.0, 150.0));
        var simTorsionL = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2000.0, 150.0));
        simTorsionR.SetGearAndFlaps(0.0, 0.0);
        simTorsionL.SetGearAndFlaps(0.0, 0.0);
        simTorsionR.Step(new Controls(Elevator: 0.0, Aileron: 1.0, Throttle: 0.75, Mixture: 0.9, GearDown: 0.0), Dt);
        simTorsionL.Step(new Controls(Elevator: 0.0, Aileron: -1.0, Throttle: 0.75, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.True(simTorsionR.LastStructuralLoad.LeftTorsionNm > simTorsionR.LastStructuralLoad.RightTorsionNm * 1.08,
            $"Positive roll (+aileron = L TE down) must load LEFT wing torsion higher: L={simTorsionR.LastStructuralLoad.LeftTorsionNm:F0}, R={simTorsionR.LastStructuralLoad.RightTorsionNm:F0}");
        Assert.True(simTorsionL.LastStructuralLoad.RightTorsionNm > simTorsionL.LastStructuralLoad.LeftTorsionNm * 1.08,
            $"Negative roll (-aileron = R TE down) must load RIGHT wing torsion higher: L={simTorsionL.LastStructuralLoad.LeftTorsionNm:F0}, R={simTorsionL.LastStructuralLoad.RightTorsionNm:F0}");

        // 3. Weakened WingOuterR snaps WingOuterR without snapping intact WingInnerR or left wing.
        var simOuter = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2000.0, 165.0));
        simOuter.SetGearAndFlaps(0.0, 0.0);
        simOuter.AirframeDamage.DamagePart(AirframePartId.WingOuterR, 0.72); // integrity 0.28 on outer right only
        var hardPull = new Controls(Elevator: 0.85, Throttle: 0.85, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 180 && !simOuter.AirframeDamage.IsDetached(AirframePartId.WingOuterR); i++)
        {
            simOuter.Step(hardPull, Dt);
        }
        Assert.True(simOuter.AirframeDamage.IsDetached(AirframePartId.WingOuterR),
            "Severely weakened outer right wing must snap at mid-span station.");
        Assert.False(simOuter.AirframeDamage.IsDetached(AirframePartId.WingInnerR),
            "Intact inner right spar should remain attached when outer wing snaps first.");
        Assert.False(simOuter.AirframeDamage.IsDetached(AirframePartId.WingOuterL),
            "Intact left outer wing must stay attached.");
    }

    // ---- 6. Mass-balance-coupled flutter, surface save on slowdown & k_GJ reversal -------------

    [Fact]
    public void MassBalanceLoss_DropsVfCtrl40To52Percent_TearsOffAileronRIn2To6s_AndSlowdownSavesIt()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        double cleanVf = spit.VneIasMs;

        // 1. Knocking out AileronR mass balance drops V_f_ctrl by 40-52%.
        var simTear = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 500.0, 120.0));
        simTear.SetGearAndFlaps(0.0, 0.0);
        simTear.AirframeDamage.DamageMassBalance(AirframePartId.AileronR, 1.0);
        Assert.Equal(0.0, simTear.AirframeDamage.GetMassBalanceIntegrity(AirframePartId.AileronR));

        double vfCtrlR = simTear.ComputeControlSurfaceFlutterSpeedMs(AirframePartId.AileronR);
        double vfCtrlL = simTear.ComputeControlSurfaceFlutterSpeedMs(AirframePartId.AileronL);
        double dropFrac = 1.0 - (vfCtrlR / cleanVf);
        Assert.Equal(cleanVf, vfCtrlL, 6);
        Assert.InRange(dropFrac, 0.40, 0.52);

        // 2. Hold EAS at 1.15 * V_f_ctrl_R: AileronR tears off within 2-6 s while AileronL stays attached!
        double densityAt500 = Isa.Sample(500.0).DensityKgM3;
        double tas115 = 1.15 * vfCtrlR * DeterministicMath.Sqrt(Isa.SeaLevelDensityKgM3 / densityAt500);
        double tearTimeS = -1.0;
        var level = new Controls(Throttle: 0.75, Mixture: 0.90, GearDown: 0.0);
        for (int tick = 1; tick <= 240 * 8; tick++)
        {
            simTear.State.VelocityEnu = simTear.State.Orientation.Rotate(Vec3.UnitX) * tas115;
            simTear.Step(level, Dt);
            if (simTear.AirframeDamage.IsDetached(AirframePartId.AileronR))
            {
                tearTimeS = tick * Dt;
                break;
            }
        }
        Assert.InRange(tearTimeS, 2.0, 6.0);
        Assert.True(simTear.AirframeDamage.HasEvent(AirframeDamageEventFlags.FlutterOnset));
        Assert.False(simTear.AirframeDamage.IsDetached(AirframePartId.AileronL));

        // 3. Slowing below 0.95 * V_f_ctrl stops flutter escalation and SAVES AileronR!
        var simSave = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 500.0, 120.0));
        simSave.SetGearAndFlaps(0.0, 0.0);
        simSave.AirframeDamage.DamageMassBalance(AirframePartId.AileronR, 1.0);

        // Dive at 1.15 V_f for 1.5 s (builds partial flutter fatigue, not yet torn off), then slow to 0.90 V_f for 6 s.
        for (int tick = 0; tick < 360; tick++)
        {
            simSave.State.VelocityEnu = simSave.State.Orientation.Rotate(Vec3.UnitX) * tas115;
            simSave.Step(level, Dt);
        }
        Assert.False(simSave.AirframeDamage.IsDetached(AirframePartId.AileronR));
        double fatigueBeforeSlowdown = simSave.AirframeDamage.PartFlutterFatigue(AirframePartId.AileronR);
        Assert.InRange(fatigueBeforeSlowdown, 0.25, 0.70);

        double tas090 = 0.90 * vfCtrlR * DeterministicMath.Sqrt(Isa.SeaLevelDensityKgM3 / densityAt500);
        for (int tick = 0; tick < 240 * 6; tick++)
        {
            simSave.State.VelocityEnu = simSave.State.Orientation.Rotate(Vec3.UnitX) * tas090;
            simSave.Step(level, Dt);
        }
        Assert.False(simSave.AirframeDamage.IsDetached(AirframePartId.AileronR),
            "Slowing below 0.95 * V_f must save the compromised surface.");
        Assert.Equal(fatigueBeforeSlowdown, simSave.AirframeDamage.PartFlutterFatigue(AirframePartId.AileronR), 6);

        // 4. Right-wing spar damage lowers V_f_wing_R and detaches WingOuterR (NOT hardcoded left) in 4-10 s at 1.15 V_f_wing_R.
        var simWingFlutter = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 3000.0, 150.0));
        simWingFlutter.SetGearAndFlaps(0.0, 0.0);
        simWingFlutter.AirframeDamage.DamagePart(AirframePartId.WingInnerR, 0.60);
        double vfWingR = simWingFlutter.ComputeWingFlutterSpeedMs(1);
        double vfWingL = simWingFlutter.ComputeWingFlutterSpeedMs(0);
        Assert.True(vfWingR < vfWingL * 0.85);
        double wingTearS = -1.0;
        for (int tick = 1; tick <= 240 * 12; tick++)
        {
            double rhoLocal = Isa.Sample(simWingFlutter.State.AltitudeMeters).DensityKgM3;
            double tasWing115 = 1.15 * vfWingR * DeterministicMath.Sqrt(Isa.SeaLevelDensityKgM3 / rhoLocal);
            simWingFlutter.State.VelocityEnu = simWingFlutter.State.Orientation.Rotate(Vec3.UnitX) * tasWing115;
            simWingFlutter.Step(level, Dt);
            if (simWingFlutter.AirframeDamage.IsDetached(AirframePartId.WingOuterR))
            {
                wingTearS = tick * Dt;
                break;
            }
        }
        Assert.InRange(wingTearS, 4.0, 10.0);
        Assert.False(simWingFlutter.AirframeDamage.IsDetached(AirframePartId.WingOuterL),
            "Flutter must tear off weaker right outer wing, never hardcoded left.");

        // 5. Torsional stiffness k_GJ(I) couples into high-speed aileron reversal: damaged right wing reverses earlier!
        var simRev = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 500.0, 180.0));
        simRev.SetGearAndFlaps(0.0, 0.0);
        simRev.AirframeDamage.DamagePart(AirframePartId.WingInnerR, 0.70); // k_GJ(0.30) = 0.545 -> sqrt = 0.738 -> rev onset ~156 m/s EAS
        double easRevTest = 195.0; // below intact 1.05*Vne (211 m/s), well past damaged right wing reversal!
        double tasRev = easRevTest * DeterministicMath.Sqrt(Isa.SeaLevelDensityKgM3 / densityAt500);
        simRev.State.VelocityEnu = simRev.State.Orientation.Rotate(Vec3.UnitX) * tasRev;
        simRev.Step(new Controls(Aileron: 1.0, Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.True(simRev.LastAileronLeftDeflection > 0.25, $"Intact left aileron stays positive: {simRev.LastAileronLeftDeflection:F3}");
        Assert.True(simRev.LastAileronRightDeflection < 0.0, $"Torsionally weakened right wing must experience aileron reversal: {simRev.LastAileronRightDeflection:F3}");

        // 6. Damaged tailplane below V_ne triggers flutter warning oscillation & buffet before snapping.
        var simTailFlut = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2000.0, 175.0));
        simTailFlut.SetGearAndFlaps(0.0, 0.0);
        simTailFlut.AirframeDamage.DamagePart(AirframePartId.TailplaneR, 0.75); // k_GJ(0.25) -> V_f_tail_R < V_ne
        double vfTailR = simTailFlut.ComputeTailplaneFlutterSpeedMs(1);
        Assert.True(vfTailR < cleanVf, $"Damaged TailplaneR flutter speed ({vfTailR:F1}) must drop below V_ne ({cleanVf:F1}).");
        double rho2k = Isa.Sample(2000.0).DensityKgM3;
        double tasTail108 = 1.08 * vfTailR * DeterministicMath.Sqrt(Isa.SeaLevelDensityKgM3 / rho2k);
        simTailFlut.State.VelocityEnu = simTailFlut.State.Orientation.Rotate(Vec3.UnitX) * tasTail108;
        simTailFlut.Step(level, Dt);
        Assert.True(simTailFlut.AirframeDamage.HasEvent(AirframeDamageEventFlags.FlutterOnset));
        Assert.True(simTailFlut.Telemetry.BuffetIntensity > 0.01,
            $"Damaged tailplane above V_f_tail_R must emit flutter oscillation/buffet warning, got {simTailFlut.Telemetry.BuffetIntensity:F4}");

        // 7. Twin-fin aircraft (b24j) with 1 lost fin + Restricted rudder run is NOT double-penalized (cap * 0.5, not cap * 0.25).
        AircraftDefinition b24 = Load("b24j");
        var simTwin = new AircraftSimulator(b24, AircraftState.CreateAirborne(b24, 2500.0, 95.0));
        simTwin.SetGearAndFlaps(0.0, 0.0);
        simTwin.AirframeDamage.DamageFinHalf(0, 1.0);
        simTwin.AirframeDamage.DamageRudderHalf(0, 1.0);
        simTwin.AirframeDamage.HitControlRun(ControlRunAxis.Rudder, ControlLinkageState.Restricted, restrictedCap: 0.60);
        simTwin.Step(new Controls(Rudder: 1.0, Throttle: 0.75, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.InRange(simTwin.LastRudderDeflection, 0.26, 0.34); // ~0.60 * 0.50 = 0.30 (not 0.15 double-penalty)

        output.WriteLine($"Flutter: AileronR V_f drop={dropFrac:P1} ({vfCtrlR:F1}/{cleanVf:F1} m/s), tear={tearTimeS:F2}s, saveFat={fatigueBeforeSlowdown:F3}; WingOuterR tear={wingTearS:F2}s (V_f_R={vfWingR:F1} vs V_f_L={vfWingL:F1}); reversal L={simRev.LastAileronLeftDeflection:F3}, R={simRev.LastAileronRightDeflection:F3}");
    }

    // ---- 7. Zero allocation lock across every Spec 0157 code path ------------------------------

    [Fact]
    public void Spec0157Paths_AllocateZeroBytesPerTick()
    {
        AircraftDefinition b17 = Load("b17g");
        var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 1500.0, 120.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.AirframeDamage.DamagePilot(severe: false);
        sim.AirframeDamage.StickEngineControls(0);
        sim.AirframeDamage.SeverControlRun(ControlRunAxis.Elevator, bypassRedundancy: true);
        sim.AirframeDamage.DamageMassBalance(AirframePartId.AileronR, 1.0);
        sim.AirframeDamage.DamagePart(AirframePartId.WingInnerR, 0.45);
        sim.AirframeDamage.FailEquipment(EquipmentFailureFlags.Hydraulics);
        sim.AllowIrreversibleStructuralFailure = false; // keep all subsystems active during probe

        var ctrl = new Controls(
            Elevator: 0.5, Aileron: 0.4, Rudder: 0.2,
            TrimElevator: 0.6, Throttle: 0.8, Mixture: 0.9, GearDown: 0.0);
        for (int i = 0; i < 60; i++)
        {
            sim.Step(ctrl, Dt);
        }

        long simAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++)
            {
                sim.Step(ctrl, Dt);
            }
        });
        Assert.Equal(0L, simAlloc);

        var gPhys = new PilotGPhysiology();
        gPhys.Step(4.5, 1.0 / 60.0, wounded: true);
        long gAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++)
            {
                gPhys.Step(4.5, 1.0 / 60.0, wounded: true);
            }
        });
        Assert.Equal(0L, gAlloc);

        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(b17);
        var hitState = new AirframeDamageState(b17.EngineCount);
        hitState.ConfigureAircraftTopology(b17, layout);
        DamagePartVolume aileronVol = layout.Volumes.First(v => v.PartId == AirframePartId.AileronR);
        DamagePartVolume fuseVol = layout.Volumes.First(v => v.PartId == AirframePartId.FuselageRear);
        var round = new Projectile
        {
            Velocity = new Vec3(-700.0, 0.0, 0.0), MuzzleSpeedMs = 700.0,
            Damage = 25.0, CaliberMm = 20.0, Kind = AmmunitionKind.HighExplosive,
            PenetrationMmRha = 16.0, ExplosiveMassKg = 0.025, BlastRadiusM = 0.85,
        };
        var hitRng = new DeterministicRandom(777UL);
        BallisticHitResolver.ResolveProjectileHit(
            aileronVol.CenterBody + new Vec3(2.0, 0.0, 0.0), aileronVol.CenterBody - new Vec3(2.0, 0.0, 0.0),
            round, Vec3.Zero, Quat.Identity, layout, hitState, ref hitRng, out _);
        long hitAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            hitState.Reset();
            BallisticHitResolver.ResolveProjectileHit(
                aileronVol.CenterBody + new Vec3(2.0, 0.0, 0.0), aileronVol.CenterBody - new Vec3(2.0, 0.0, 0.0),
                round, Vec3.Zero, Quat.Identity, layout, hitState, ref hitRng, out _);
            BallisticHitResolver.ResolveProjectileHit(
                fuseVol.CenterBody + new Vec3(2.0, 0.0, 0.0), fuseVol.CenterBody - new Vec3(2.0, 0.0, 0.0),
                round, Vec3.Zero, Quat.Identity, layout, hitState, ref hitRng, out _);
        });
        Assert.Equal(0L, hitAlloc);
    }

    // ---- Helpers -------------------------------------------------------------------------------

    private static AircraftDefinition CloneWithFuselageOnlyFuel(AircraftDefinition src)
    {
        // Same gross weight, identical aero/mass/inertia, with fuel relocated into center fuselage (y = 0)
        // so wing fuel bending relief is exactly 0.
        return new AircraftDefinition
        {
            Id = src.Id + "-fuse-ref",
            DisplayName = src.DisplayName,
            EmptyMassKg = src.EmptyMassKg,
            FuelMassKg = src.FuelMassKg,
            FixedPayloadKg = src.FixedPayloadKg,
            FuelTanks = new[] { new FuelTank("CenterRef", Vec3.Zero, src.FuelMassKg, src.FuelMassKg, 0) },
            DamageVolumes = src.DamageVolumes,
            StructuralArchetype = src.StructuralArchetype,
            DavisWingOverride = src.DavisWingOverride,
            CableRedundancy = src.CableRedundancy,
            ControlLinkageType = src.ControlLinkageType,
            WingAreaM2 = src.WingAreaM2,
            WingSpanM = src.WingSpanM,
            MeanChordM = src.MeanChordM,
            FuselageLengthM = src.FuselageLengthM,
            Cl0 = src.Cl0,
            ClAlphaPerRad = src.ClAlphaPerRad,
            ClElevatorPerRad = src.ClElevatorPerRad,
            ClFlapsPerUnit = src.ClFlapsPerUnit,
            AlphaStallRad = src.AlphaStallRad,
            StallBlendRad = src.StallBlendRad,
            Cd0 = src.Cd0,
            OswaldEfficiency = src.OswaldEfficiency,
            CdGear = src.CdGear,
            CdFlapsPerUnit = src.CdFlapsPerUnit,
            CdRadiator = src.CdRadiator,
            CyBetaPerRad = src.CyBetaPerRad,
            Cm0 = src.Cm0,
            CmAlphaPerRad = src.CmAlphaPerRad,
            CmElevatorPerRad = src.CmElevatorPerRad,
            CmQ = src.CmQ,
            ClBetaPerRad = src.ClBetaPerRad,
            ClAileronPerRad = src.ClAileronPerRad,
            ClP = src.ClP,
            CnBetaPerRad = src.CnBetaPerRad,
            CnRudderPerRad = src.CnRudderPerRad,
            CnR = src.CnR,
            IxxKgM2 = src.IxxKgM2,
            IyyKgM2 = src.IyyKgM2,
            IzzKgM2 = src.IzzKgM2,
            VneIasMs = src.VneIasMs,
            CriticalMachLimit = src.CriticalMachLimit,
            LimitLoadPositiveG = src.LimitLoadPositiveG,
            LimitLoadNegativeG = src.LimitLoadNegativeG,
            VfeFlapsMs = src.VfeFlapsMs,
            VleGearMs = src.VleGearMs,
            MaxStaticThrustN = src.MaxStaticThrustN,
            FuelBurnKgPerSecondAtFullThrottle = src.FuelBurnKgPerSecondAtFullThrottle,
            PropellerEfficiency = src.PropellerEfficiency,
            Table = src.Table,
            EnginePower = src.EnginePower,
            GearLegs = src.GearLegs,
            Engines = src.Engines,
        };
    }

    private static AircraftDefinition CloneWithExtraFuselageMass(AircraftDefinition src, double extraFixedPayloadKg)
    {
        return new AircraftDefinition
        {
            Id = src.Id + "-fuse-heavy",
            DisplayName = src.DisplayName,
            EmptyMassKg = src.EmptyMassKg,
            FuelMassKg = src.FuelMassKg,
            FixedPayloadKg = src.FixedPayloadKg + extraFixedPayloadKg,
            FuelTanks = src.FuelTanks,
            DamageVolumes = src.DamageVolumes,
            StructuralArchetype = src.StructuralArchetype,
            DavisWingOverride = src.DavisWingOverride,
            CableRedundancy = src.CableRedundancy,
            ControlLinkageType = src.ControlLinkageType,
            WingAreaM2 = src.WingAreaM2,
            WingSpanM = src.WingSpanM,
            MeanChordM = src.MeanChordM,
            FuselageLengthM = src.FuselageLengthM,
            Cl0 = src.Cl0,
            ClAlphaPerRad = src.ClAlphaPerRad,
            ClElevatorPerRad = src.ClElevatorPerRad,
            ClFlapsPerUnit = src.ClFlapsPerUnit,
            AlphaStallRad = src.AlphaStallRad,
            StallBlendRad = src.StallBlendRad,
            Cd0 = src.Cd0,
            OswaldEfficiency = src.OswaldEfficiency,
            CdGear = src.CdGear,
            CdFlapsPerUnit = src.CdFlapsPerUnit,
            CdRadiator = src.CdRadiator,
            CyBetaPerRad = src.CyBetaPerRad,
            Cm0 = src.Cm0,
            CmAlphaPerRad = src.CmAlphaPerRad,
            CmElevatorPerRad = src.CmElevatorPerRad,
            CmQ = src.CmQ,
            ClBetaPerRad = src.ClBetaPerRad,
            ClAileronPerRad = src.ClAileronPerRad,
            ClP = src.ClP,
            CnBetaPerRad = src.CnBetaPerRad,
            CnRudderPerRad = src.CnRudderPerRad,
            CnR = src.CnR,
            IxxKgM2 = src.IxxKgM2,
            IyyKgM2 = src.IyyKgM2,
            IzzKgM2 = src.IzzKgM2,
            VneIasMs = src.VneIasMs,
            CriticalMachLimit = src.CriticalMachLimit,
            LimitLoadPositiveG = src.LimitLoadPositiveG,
            LimitLoadNegativeG = src.LimitLoadNegativeG,
            VfeFlapsMs = src.VfeFlapsMs,
            VleGearMs = src.VleGearMs,
            MaxStaticThrustN = src.MaxStaticThrustN,
            FuelBurnKgPerSecondAtFullThrottle = src.FuelBurnKgPerSecondAtFullThrottle,
            PropellerEfficiency = src.PropellerEfficiency,
            Table = src.Table,
            EnginePower = src.EnginePower,
            GearLegs = src.GearLegs,
            Engines = src.Engines,
        };
    }
}
