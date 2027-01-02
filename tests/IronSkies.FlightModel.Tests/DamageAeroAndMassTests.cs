using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Quantitative verification suite for Spec 0156 (Damage-coupled aerodynamics and mass properties):
/// intact bit-identity, BurnFuel detached-mass closure, 27-aircraft non-fuelTanks CoG moments,
/// wing-engine/store/fuel detachment cascades, 25% wingtip recoverability vs inner-wing departure,
/// asymmetric wing-drop stall, empennage divergence vs twin-fin survival, tailless safety,
/// 1,000-mask 47-aircraft SPD fuzzing, and 0 B/tick damaged Step allocation.
/// </summary>
public sealed class DamageAeroAndMassTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / DeterministicMath.Pi;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static string[] AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(d => File.Exists(Path.Combine(d, "aircraft.json")))
            .Select(Path.GetFileName)
            .Where(id => id is not null)
            .Cast<string>()
            .OrderBy(id => id, StringComparer.Ordinal)
            .ToArray();

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    private static IReadOnlyDictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    private static LoadoutDefinition LoadLoadout(string aircraftId, string loadoutName)
    {
        LoadoutDefinition[] all = LoadoutLoader.LoadFromDirectory(Path.Combine(AircraftRoot, aircraftId));
        return all.Single(l => string.Equals(l.Name, loadoutName, StringComparison.Ordinal));
    }

    private static double ComputeCleanStallSpeedMs(AircraftDefinition d, double altitudeM)
    {
        double clMax = d.Cl0 + d.ClAlphaPerRad * d.AlphaStallRad;
        if (d.Table is { } table)
        {
            double best = 0.5;
            for (int deg = 0; deg <= 25; deg++)
            {
                double cl = table.ClAt(deg * DeterministicMath.DegToRad, 0.0);
                if (cl > best) best = cl;
            }
            clMax = best;
        }
        AtmosphereSample atm = Isa.Sample(altitudeM);
        return DeterministicMath.Sqrt(2.0 * d.MassKg * Isa.Gravity / (atm.DensityKgM3 * d.WingAreaM2 * clMax));
    }

    // ---- 1. Intact bit-identity ---------------------------------------------------------------

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("b17g")]
    [InlineData("b24j")]
    [InlineData("ho229-v3")]
    [InlineData("me163-b1a")]
    public void IntactAircraft_IsDeterministicBitIdentical_AndZeroBattleDrag(string id)
    {
        AircraftDefinition d = Load(id);
        var simA = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 120.0));
        var simB = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 120.0));
        simA.SetGearAndFlaps(0.0, 0.0);
        simB.SetGearAndFlaps(0.0, 0.0);

        var ctrl = new Controls(Elevator: 0.03, Aileron: 0.02, Rudder: -0.01, Throttle: 0.80, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 480; i++)
        {
            simA.Step(ctrl, Dt);
            simB.Step(ctrl, Dt);
        }

        Assert.True(simA.AirframeDamage.IsIntact);
        Assert.Equal(0.0, simA.AirframeDamage.ParasiteDragIncrement());
        Assert.Equal(simA.State.StateHash(), simB.State.StateHash());
        Assert.Equal(simA.State.MassKg, simB.State.MassKg);
    }

    // ---- 2. Mass & CoG bug closure ------------------------------------------------------------

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("b17g")]
    [InlineData("ju88-a4")]
    public void BurnFuelFor30Seconds_AfterWingOuterDetachment_PreservesExactDetachedMass(string id)
    {
        AircraftDefinition d = Load(id);
        double cruiseSpeed = d.VneIasMs > 0.0 ? DeterministicMath.Min(110.0, d.VneIasMs * 0.70) : 110.0;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, cruiseSpeed))
        {
            StructuralEnvelopeEnabled = false,
        };
        sim.SetGearAndFlaps(0.0, 0.0);
        double initialFuel = sim.State.FuelKg;

        sim.AirframeDamage.DetachPart(AirframePartId.WingOuterL);
        var massModel = new AirframeMassProperties(d, sim.HitboxLayout);
        massModel.SyncMask(sim.AirframeDamage.DetachedMask);
        double expectedDetached = massModel.DetachedMassKg;
        Assert.True(expectedDetached > 0.0);

        var ctrl = new Controls(Throttle: 0.85, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 240 * 30; i++)
        {
            sim.Step(ctrl, Dt);
            massModel.SyncMask(sim.AirframeDamage.DetachedMask);
            double expectedMass = DeterministicMath.Max(
                d.EmptyMassKg * 0.30,
                d.ZeroFuelMassKg - massModel.DetachedMassKg + sim.State.FuelKg + sim.Stores.AttachedMassKg);
            Assert.Equal(expectedMass, sim.State.MassKg, 1e-6);
        }

        Assert.True(sim.State.FuelKg < initialFuel - 0.5, $"{id}: expected measurable fuel burn over 30 s");
        Assert.True(sim.State.MassKg < d.MassKg - expectedDetached, $"{id}: detached mass must never be overwritten by BurnFuel");
    }

    [Fact]
    public void All27AircraftWithDeferredIntactFuelShift_ExhibitNonzeroCogShiftMomentsOnDetachment()
    {
        string[] ids = AllAircraftIds();
        Assert.Equal(58, ids.Length);

        // Spec 0158 populated fuelTanks[] on all 47 aircraft; the 27 newly-tanked aircraft carry
        // intactFuelMassShift: false so intact flight keeps CoG at datum while detachment and
        // asymmetric fuel engage full CoG-shift moments immediately.
        int deferredShiftCount = 0;
        foreach (string id in ids)
        {
            AircraftDefinition d = Load(id);
            Assert.NotNull(d.FuelTanks);
            if (d.IntactFuelMassShift)
            {
                continue;
            }

            deferredShiftCount++;
            var simWing = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 110.0));
            simWing.SetGearAndFlaps(0.0, 0.0);
            Assert.Equal(Vec3.Zero, simWing.CenterOfGravityBody);

            simWing.AirframeDamage.DetachPart(AirframePartId.WingOuterL);
            simWing.Step(new Controls(Throttle: 0.70, Mixture: 0.90, GearDown: 0.0), Dt);

            Vec3 wingCg = simWing.CenterOfGravityBody;
            Assert.True(wingCg.Y > 0.02, $"{id}: detaching WingOuterL must shift CoG right (+Y), got {wingCg}");
            // Verify CoG-shift aerodynamic roll moment (-c x F_aero) acts against the detached side
            Assert.True(DeterministicMath.Abs(simWing.LastAeroRollMoment) > 1.0,
                $"{id}: expected nonzero roll moment with shifted CoG");

            // Detaching horizontal tailplane shifts CoG forward (+X) on every aircraft with aft tail volumes
            var simTail = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 110.0));
            simTail.SetGearAndFlaps(0.0, 0.0);
            simTail.AirframeDamage.DetachPart(AirframePartId.TailplaneL);
            simTail.AirframeDamage.DetachPart(AirframePartId.TailplaneR);
            simTail.Step(new Controls(Throttle: 0.70, Mixture: 0.90, GearDown: 0.0), Dt);
            Vec3 tailCg = simTail.CenterOfGravityBody;
            Assert.True(tailCg.X > 0.02, $"{id}: detaching tailplanes must shift CoG forward (+X), got {tailCg}");
        }

        Assert.Equal(30, deferredShiftCount);
    }

    // ---- 3. Wing-detachment cascade (engines, props, stores, wing fuel) -----------------------

    [Theory]
    [InlineData("b17g", new[] { 0, 2 }, new[] { 1, 3 })]
    [InlineData("ju88-a4", new[] { 0 }, new[] { 1 })]
    [InlineData("mosquito-fb6", new[] { 0 }, new[] { 1 })]
    [InlineData("ar234-b2", new[] { 0 }, new[] { 1 })]
    public void WingInnerLDetachment_CascadesPortEnginesPropsStoresAndWingFuel(
        string id, int[] portEngines, int[] stbdEngines)
    {
        AircraftDefinition d = Load(id);
        IReadOnlyDictionary<string, StoreDefinition> catalogue = LoadStores();

        // Build a loadout with port wing, starboard wing, and centerline/internal stores so we verify
        // port wing stores drop without arming while starboard/centerline/internal stores remain attached.
        LoadoutDefinition loadout = id switch
        {
            "ju88-a4" => LoadLoadout(id, "internal-sc50+2xsc250"),
            "mosquito-fb6" => LoadLoadout(id, "2x500lb-bay+2x45gal"),
            "ar234-b2" => LoadLoadout(id, "3xsc500"),
            _ => new LoadoutDefinition
            {
                Name = "test-wing-and-bay",
                Stations =
                [
                    new StoreStation { StoreId = catalogue.Keys.First(k => catalogue[k].Kind == StoreKind.Bomb), Count = 1, PositionBody = new Vec3(0.0, -0.4, 1.4), Internal = true },
                    new StoreStation { StoreId = catalogue.Keys.First(k => catalogue[k].Kind == StoreKind.Bomb), Count = 1, PositionBody = new Vec3(0.0, -4.5, 0.8), Internal = false },
                    new StoreStation { StoreId = catalogue.Keys.First(k => catalogue[k].Kind == StoreKind.Bomb), Count = 1, PositionBody = new Vec3(0.0, +4.5, 0.8), Internal = false },
                ],
            },
        };

        var intact = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 120.0),
            loadout: loadout, storeCatalogue: catalogue);
        var damaged = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 120.0),
            loadout: loadout, storeCatalogue: catalogue);
        intact.SetGearAndFlaps(0.0, 0.0);
        damaged.SetGearAndFlaps(0.0, 0.0);

        double initialFuelKg = damaged.State.FuelKg;
        double initialStoreMassKg = damaged.Stores.AttachedMassKg;
        double initialStoreDrag = damaged.Stores.AttachedDragArea;
        int initialStoreCount = damaged.Stores.RemainingStores;
        double initialDropFuel = damaged.Stores.DropTankFuelKg;

        // Spin engines up briefly before detachment
        var full = new Controls(Throttle: 0.90, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 120; i++)
        {
            intact.Step(full, Dt);
            damaged.Step(full, Dt);
        }

        double fuelBeforeDetach = damaged.State.FuelKg;
        damaged.AirframeDamage.DetachPart(AirframePartId.WingInnerL);

        // Immediately cascaded in AirframeDamageState!
        foreach (int e in portEngines)
        {
            Assert.True(damaged.AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Engine0 + e)),
                $"{id}: Engine{e} must detach with WingInnerL");
            Assert.True(damaged.AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Propeller0 + e)),
                $"{id}: Propeller{e} must detach with WingInnerL");
        }
        foreach (int e in stbdEngines)
        {
            Assert.False(damaged.AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Engine0 + e)),
                $"{id}: starboard Engine{e} must stay attached");
        }

        intact.Step(full, Dt);
        damaged.Step(full, Dt);

        // Thrust drops by ~50% (zero thrust / zero windmill drag from severed port engines)
        Assert.InRange(damaged.Telemetry.ThrustN, intact.Telemetry.ThrustN * 0.42, intact.Telemetry.ThrustN * 0.58);
        foreach (int e in portEngines)
        {
            Assert.True(damaged.EngineFailedAt(e), $"{id}: detached Engine{e} must be marked failed/seized");
        }

        // Port wing stores dropped (reducing attached mass, drag, and drop-tank fuel), starboard/bay retained
        Assert.True(damaged.Stores.RemainingStores < initialStoreCount, $"{id}: port wing stores must drop");
        Assert.True(damaged.Stores.RemainingStores > 0, $"{id}: starboard/internal stores must stay attached");
        Assert.True(damaged.Stores.AttachedMassKg < initialStoreMassKg, $"{id}: store mass must decrease");
        Assert.True(damaged.Stores.AttachedDragArea < initialStoreDrag, $"{id}: external wing store drag must decrease");
        if (initialDropFuel > 0.0)
        {
            Assert.True(damaged.Stores.DropTankFuelKg < initialDropFuel * 0.60,
                $"{id}: port wing drop-tank fuel must shed immediately");
        }

        // Wing-tank fuel mass dropped immediately on wing-tank aircraft; fuselage-only aircraft (ar234-b2)
        // retain their fuselage main fuel when a wing detaches (Spec 0158).
        Assert.Equal(0.0, damaged.AirframeDamage.TankFuelFraction(1));
        if (damaged.AirframeDamage.ZoneCapacityKg(1) > 0.0)
        {
            Assert.True(damaged.State.FuelKg < fuelBeforeDetach * 0.78,
                $"{id}: port wing fuel must drop on WingInnerL detachment (before={fuelBeforeDetach:F1}, after={damaged.State.FuelKg:F1})");
        }
        else
        {
            Assert.True(damaged.State.FuelKg > fuelBeforeDetach * 0.98,
                $"{id}: fuselage-only fuel must stay intact on WingInnerL detachment (before={fuelBeforeDetach:F1}, after={damaged.State.FuelKg:F1})");
        }
        Assert.True(damaged.State.FuelKg < initialFuelKg);

        // Dropped wing ordnance must NOT arm or detonate when hitting the ground
        for (int i = 0; i < 240 * 30 && damaged.Stores.FallingCount > 0; i++)
        {
            damaged.Stores.Step(false, false, damaged.State.Orientation, damaged.State.Position,
                damaged.State.VelocityEnu, FlatGround.Instance, Dt);
            Assert.Equal(0, damaged.Stores.DetonationCount);
        }
    }

    [Fact]
    public void BuriedCenterEngines_OnHo229_AndNoseEngine_OnJu52_DoNotDetachWithWingInnerL()
    {
        AircraftDefinition ho229 = Load("ho229-v3");
        var hoSim = new AircraftSimulator(ho229, AircraftState.CreateAirborne(ho229, 1500.0, 140.0));
        hoSim.AirframeDamage.DetachPart(AirframePartId.WingInnerL);
        Assert.False(hoSim.AirframeDamage.IsDetached(AirframePartId.Engine0));
        Assert.False(hoSim.AirframeDamage.IsDetached(AirframePartId.Engine1));

        AircraftDefinition ju52 = Load("ju52-3m");
        var juSim = new AircraftSimulator(ju52, AircraftState.CreateAirborne(ju52, 1500.0, 65.0));
        juSim.AirframeDamage.DetachPart(AirframePartId.WingInnerL);
        Assert.False(juSim.AirframeDamage.IsDetached(AirframePartId.Engine0)); // nose engine
        Assert.True(juSim.AirframeDamage.IsDetached(AirframePartId.Engine1));  // port wing engine
        Assert.False(juSim.AirframeDamage.IsDetached(AirframePartId.Engine2)); // starboard wing engine
    }

    // ---- 4. 25% wingtip loss recoverability vs inner-wing fatal departure ---------------------

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("p47d-25")]
    [InlineData("b17g")]
    public void WingOuterLDetachment_At15Vs0_IsRecoverable_WhileWingInnerLDepartsWithin2Seconds(string id)
    {
        AircraftDefinition d = Load(id);
        double alt = 1500.0;
        double vs0 = ComputeCleanStallSpeedMs(d, alt);
        double v15 = 1.5 * vs0;

        // A. WingOuterL detached at 1.5 Vs0 -> roll-trimmable and level-flight recoverable with aileron + rudder
        var outerSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, v15));
        outerSim.SetGearAndFlaps(0.0, 0.0);
        outerSim.AirframeDamage.DetachPart(AirframePartId.WingOuterL);

        double maxBankRad = 0.0;
        double rollInt = 0.0;
        double pitchInt = 0.0;
        for (int i = 0; i < 240 * 5; i++)
        {
            Quat q = outerSim.State.Orientation;
            Vec3 rightWorld = q.Rotate(Vec3.UnitY);
            Vec3 fwdWorld = q.Rotate(Vec3.UnitX);
            Vec3 upWorld = -q.Rotate(Vec3.UnitZ);
            double bankRad = DeterministicMath.Atan2(-rightWorld.Z, upWorld.Z);
            double pitchRad = DeterministicMath.Asin(DeterministicMath.Clamp(fwdWorld.Z, -1.0, 1.0));
            double p = outerSim.State.AngularVelocityBody.X;
            double qRate = outerSim.State.AngularVelocityBody.Y;
            double r = outerSim.State.AngularVelocityBody.Z;

            if (DeterministicMath.Abs(bankRad) > maxBankRad)
            {
                maxBankRad = DeterministicMath.Abs(bankRad);
            }

            // Simple pilot PD+I control holding wings level (aileron + coordinated/dihedral rudder) and level flight
            rollInt = DeterministicMath.Clamp(rollInt - bankRad * Dt * 1.8, -0.8, 0.8);
            double rollCmd = DeterministicMath.Clamp(-3.5 * bankRad - 1.2 * p + rollInt, -1.0, 1.0);
            double rudCmd = DeterministicMath.Clamp(0.85 * rollCmd - 0.6 * r, -1.0, 1.0);
            double climbErr = -outerSim.State.VelocityEnu.Z * 0.015;
            double targetPitch = DeterministicMath.Clamp(0.08 + climbErr, -0.10, 0.22);
            pitchInt = DeterministicMath.Clamp(pitchInt + (targetPitch - pitchRad) * Dt * 0.6, -0.5, 0.5);
            double elevCmd = DeterministicMath.Clamp(2.2 * (targetPitch - pitchRad) - 0.8 * qRate + pitchInt, -0.8, 0.8);

            outerSim.Step(new Controls(
                Elevator: elevCmd,
                Aileron: rollCmd,
                Rudder: rudCmd,
                Throttle: 0.90,
                Mixture: 0.90,
                GearDown: 0.0), Dt);

            if (i == 10)
            {
                // Verify Spec 0156 calibration targets on outer-wing loss:
                // Cl_p drops 35-42%, Cl_beta drops 28-42%, stub drag 0.015-0.025
                double clpRatio = outerSim.LastDamageAero.EffectiveClP / d.ClP;
                double clBetaRatio = outerSim.LastDamageAero.EffectiveClBetaPerRad / d.ClBetaPerRad;
                Assert.InRange(clpRatio, 0.58, 0.65); // -35% to -42%
                Assert.InRange(clBetaRatio, 0.58, 0.72); // -28% to -42%
                Assert.InRange(outerSim.AirframeDamage.ParasiteDragIncrement(d.WingAreaM2), 0.015, 0.025);
            }
        }

        double maxBankDeg = maxBankRad * RadToDeg;
        double finalRollRate = DeterministicMath.Abs(outerSim.State.AngularVelocityBody.X);
        Assert.True(maxBankDeg < 30.0, $"{id}: WingOuterL loss at 1.5 Vs0 ({v15:F1} m/s) exceeded bank limit: {maxBankDeg:F1} deg");
        Assert.True(finalRollRate < 0.25, $"{id}: WingOuterL loss failed to damp roll rate: |p|={finalRollRate:F3} rad/s");
        Assert.False(outerSim.Crashed);

        // B. WingInnerL detached at 1.5 Vs0 -> fatal uncontrollable roll departure within 2.0 s
        var innerSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, v15));
        innerSim.SetGearAndFlaps(0.0, 0.0);
        innerSim.AirframeDamage.DetachPart(AirframePartId.WingInnerL);

        double departBankRad = 0.0;
        double peakRollRate = 0.0;
        for (int i = 0; i < 240 * 2; i++)
        {
            // Even with full opposite aileron + rudder while trying to hold 1g flight, inner wing loss departs fatally!
            innerSim.Step(new Controls(
                Elevator: 0.65,
                Aileron: 1.0,
                Rudder: 1.0,
                Throttle: 0.90,
                Mixture: 0.90,
                GearDown: 0.0), Dt);

            Quat q = innerSim.State.Orientation;
            Vec3 rightWorld = q.Rotate(Vec3.UnitY);
            Vec3 upWorld = -q.Rotate(Vec3.UnitZ);
            double bank = DeterministicMath.Abs(DeterministicMath.Atan2(-rightWorld.Z, upWorld.Z));
            if (bank > departBankRad) departBankRad = bank;
            double absP = DeterministicMath.Abs(innerSim.State.AngularVelocityBody.X);
            if (absP > peakRollRate) peakRollRate = absP;
        }

        double departBankDeg = departBankRad * RadToDeg;
        Assert.True(departBankDeg > 55.0 || peakRollRate > 1.0,
            $"{id}: WingInnerL loss must depart uncontrollably within 2.0 s (bank={departBankDeg:F1} deg, peak|p|={peakRollRate:F2} rad/s)");
    }

    // ---- 5. Asymmetric wing-drop stall & skin-hole/petaling/canopy/fuselage/nacelle drag ------

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("p47d-25")]
    public void PerforatedLeftWing_LowersLocalStallBy2To5Deg_AndProducesUncommandedLeftWingDrop(string id)
    {
        AircraftDefinition d = Load(id);
        double alt = 1500.0;
        double vs0 = ComputeCleanStallSpeedMs(d, alt);

        // Start slightly above stall speed and pull into alpha in (alpha_stall_L, alpha_stall_R)
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, vs0 * 1.15));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.45); // integrity = 0.55
        sim.AirframeDamage.DamagePart(AirframePartId.WingOuterL, 0.45); // integrity = 0.55

        // First check exact local stall angle drop on tick 1
        sim.Step(new Controls(Elevator: 0.0, Throttle: 0.4, Mixture: 0.9, GearDown: 0.0), Dt);
        double stallDropDeg = (sim.LastDamageAero.RightWingStallRad - sim.LastDamageAero.LeftWingStallRad)
            * RadToDeg;
        Assert.InRange(stallDropDeg, 2.0, 5.0);

        // Now initialize aircraft directly at alpha = midpoint of (alpha_stall_L, alpha_stall_R)
        // with neutral controls and zero engine torque so we isolate the pure aerodynamic asymmetric stall!
        double midAlphaRad = 0.5 * (sim.LastDamageAero.LeftWingStallRad + sim.LastDamageAero.RightWingStallRad);
        double speed = vs0 * 1.18;
        var stallState = AircraftState.CreateAirborne(d, alt, speed);
        // Pitch velocity downward in body frame (+Z) so alpha = atan2(vz, vx) = midAlphaRad
        stallState.VelocityEnu = stallState.Orientation.Rotate(new Vec3(
            speed * DeterministicMath.Cos(midAlphaRad),
            0.0,
            speed * DeterministicMath.Sin(midAlphaRad)));
        var stallSim = new AircraftSimulator(d, stallState);
        stallSim.SetGearAndFlaps(0.0, 0.0);
        stallSim.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.45);
        stallSim.AirframeDamage.DamagePart(AirframePartId.WingOuterL, 0.45);

        stallSim.Step(new Controls(Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);
        Assert.True(stallSim.LastDamageAero.LeftWingCl < stallSim.LastDamageAero.RightWingCl * 0.75,
            $"{id}: expected left wing stalled (clL={stallSim.LastDamageAero.LeftWingCl:F3}, clR={stallSim.LastDamageAero.RightWingCl:F3})");
        Assert.True(stallSim.LastDamageAero.DeltaClWing < -0.025,
            $"{id}: expected strong uncommanded left roll moment, got DeltaClWing={stallSim.LastDamageAero.DeltaClWing:F4}");

        // Continue stepping briefly: uncommanded roll into the stalled left wing must grow
        for (int i = 0; i < 60; i++)
        {
            stallSim.Step(new Controls(Elevator: 0.35, Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);
        }
        Assert.True(stallSim.State.AngularVelocityBody.X < -0.20,
            $"{id}: expected left wing-drop roll rate, got p={stallSim.State.AngularVelocityBody.X:F3} rad/s");
    }

    [Fact]
    public void SkinHolePetaling_AndFuselageCanopyNacelleDrag_ProducePhysicalBattleDrag()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(spit);
        DamagePartVolume wingL = layout.Volumes.First(v => v.PartId == AirframePartId.WingInnerL);

        // Compare 7.7 mm AP vs 20 mm HE on identical wing panel
        var apState = new AirframeDamageState(1);
        apState.ConfigureAircraftTopology(spit, layout);
        var heState = new AirframeDamageState(1);
        heState.ConfigureAircraftTopology(spit, layout);
        var rngAp = new DeterministicRandom(7UL);
        var rngHe = new DeterministicRandom(7UL);

        var apRound = new Projectile
        {
            Velocity = new Vec3(-745.0, 0.0, 0.0), MuzzleSpeedMs = 745.0, Damage = 2.0, CaliberMm = 7.7,
            Kind = AmmunitionKind.ArmorPiercing, PenetrationMmRha = 10.0,
        };
        var heRound = new Projectile
        {
            Velocity = new Vec3(-785.0, 0.0, 0.0), MuzzleSpeedMs = 785.0, Damage = 10.0, CaliberMm = 20.0,
            Kind = AmmunitionKind.HighExplosive, PenetrationMmRha = 12.0, ExplosiveMassKg = 0.018, BlastRadiusM = 0.9,
        };

        Vec3 segA = wingL.CenterBody + new Vec3(3.0, 0.0, 0.0);
        Vec3 segB = wingL.CenterBody + new Vec3(-3.0, 0.0, 0.0);
        Assert.True(BallisticHitResolver.ResolveProjectileHit(segA, segB, apRound, Vec3.Zero, Quat.Identity, layout, apState, ref rngAp, out _));
        Assert.True(BallisticHitResolver.ResolveProjectileHit(segA, segB, heRound, Vec3.Zero, Quat.Identity, layout, heState, ref rngHe, out _));

        Assert.True(apState.PartHoleAreaM2(AirframePartId.WingInnerL) > 0.0);
        Assert.True(heState.PartHoleAreaM2(AirframePartId.WingInnerL) > apState.PartHoleAreaM2(AirframePartId.WingInnerL) * 10.0);
        Assert.InRange(apState.PartPetalFactor(AirframePartId.WingInnerL), 1.0, 1.3);
        Assert.InRange(heState.PartPetalFactor(AirframePartId.WingInnerL), 1.8, 2.4);
        Assert.True(heState.ParasiteDragIncrement(spit.WingAreaM2) > apState.ParasiteDragIncrement(spit.WingAreaM2) * 5.0);

        // Cockpit (blown canopy), FuselageFront, FuselageCenter, and Engine0 nacelle all contribute > 0 battle drag
        foreach (AirframePartId part in new[]
                 { AirframePartId.Cockpit, AirframePartId.FuselageFront, AirframePartId.FuselageCenter, AirframePartId.Engine0 })
        {
            var s = new AirframeDamageState(1);
            s.ConfigureAircraftTopology(spit, layout);
            s.DamagePart(part, 0.50);
            Assert.True(s.ParasiteDragIncrement(spit.WingAreaM2) > 0.002,
                $"Expected nonzero battle drag on {part}, got {s.ParasiteDragIncrement(spit.WingAreaM2):F5}");
        }
    }

    // ---- 6. Empennage divergence, twin-fin survival, tailless safety & stick-free hook --------

    [Fact]
    public void EmpennageLoss_FlipsPitchAndYawStability_WhileOneTailplaneAndTwinFinSurvive()
    {
        AircraftDefinition spit = Load("spitfire-mk9");

        // A. Losing ONE tailplane shrinks static margin to 1-4% MAC and drops CmQ by 42-46%
        var oneTail = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        oneTail.SetGearAndFlaps(0.0, 0.0);
        oneTail.AirframeDamage.DetachPart(AirframePartId.TailplaneL);
        oneTail.Step(new Controls(Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);

        Assert.True(oneTail.LastDamageAero.EffectiveCmAlphaPerRad < 0.0, "1 tailplane remaining must keep static margin positive");
        double staticMarginMac = -oneTail.LastDamageAero.EffectiveCmAlphaPerRad / spit.ClAlphaPerRad;
        Assert.InRange(staticMarginMac, 0.01, 0.045);
        Assert.InRange(oneTail.LastDamageAero.EffectiveCmQ / spit.CmQ, 0.54, 0.58); // -42% to -46%

        // B. Losing BOTH tailplanes flips Cm_alpha > 0 (pitch divergence) and drops CmQ by 85-90%
        var noTail = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        noTail.SetGearAndFlaps(0.0, 0.0);
        noTail.AirframeDamage.DetachPart(AirframePartId.TailplaneL);
        noTail.AirframeDamage.DetachPart(AirframePartId.TailplaneR);
        noTail.Step(new Controls(Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);

        Assert.True(noTail.LastDamageAero.EffectiveCmAlphaPerRad > 0.30,
            $"Both tailplanes lost must flip Cm_alpha > 0, got {noTail.LastDamageAero.EffectiveCmAlphaPerRad:F3}");
        Assert.InRange(noTail.LastDamageAero.EffectiveCmQ / spit.CmQ, 0.10, 0.15); // -85% to -90%

        // C. Losing single Fin on spitfire-mk9 flips Cn_beta < 0 (yaw divergence) and drops CnR ~82%
        var noFin = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        noFin.SetGearAndFlaps(0.0, 0.0);
        noFin.AirframeDamage.DetachPart(AirframePartId.Fin);
        // Perturb with 4 deg sideslip and verify yaw diverges (Cn_beta * beta < 0 -> nose yaws further into slip)
        Vec3 slipVel = noFin.State.Orientation.Rotate(new Vec3(120.0, 8.4, 0.0));
        noFin.State.VelocityEnu = slipVel;
        noFin.Step(new Controls(Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);

        Assert.True(noFin.LastDamageAero.EffectiveCnBetaPerRad < -0.04,
            $"Single-fin loss must flip Cn_beta < 0, got {noFin.LastDamageAero.EffectiveCnBetaPerRad:F4}");
        Assert.InRange(noFin.LastDamageAero.EffectiveCnR / spit.CnR, 0.16, 0.22); // ~-82%
        Assert.Equal(0.0, noFin.LastRudderDeflection);

        // D. Stick-free hook (Spec 0157 readiness): F_free < 1 works standalone on an intact airframe
        var freeHook = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        freeHook.AirframeDamage.ElevatorStickFreeFactor = 0.78;
        freeHook.AirframeDamage.RudderStickFreeFactor = 0.78;
        Assert.False(freeHook.AirframeDamage.IsIntact);
        Assert.True(freeHook.AirframeDamage.HasAerodynamicOrControlDamage());
        freeHook.Step(new Controls(Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.True(freeHook.LastDamageAero.EffectiveCmAlphaPerRad > spit.CmAlphaPerRad);
        Assert.True(freeHook.LastDamageAero.EffectiveCnBetaPerRad < spit.CnBetaPerRad);

        // E. Asymmetric elevator roll sign: positive elevator (downward +Z tail force) on remaining port tailplane
        // (TailplaneR detached, y < 0) creates negative (left) roll moment M_x = y * F_z < 0.
        var asymElevL = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        var asymElevR = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        asymElevL.SetGearAndFlaps(0.0, 0.0);
        asymElevR.SetGearAndFlaps(0.0, 0.0);
        asymElevL.AirframeDamage.DetachPart(AirframePartId.TailplaneR); // only left elevator remains
        asymElevR.AirframeDamage.DetachPart(AirframePartId.TailplaneL); // only right elevator remains
        asymElevL.Step(new Controls(Elevator: 0.8, Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);
        asymElevR.Step(new Controls(Elevator: 0.8, Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);
        Assert.True(asymElevL.LastAeroRollMoment < asymElevR.LastAeroRollMoment - 100.0,
            $"Port-only +elevator must roll left vs starboard-only: L={asymElevL.LastAeroRollMoment:F1}, R={asymElevR.LastAeroRollMoment:F1}");

        // F. Twin-fin/rudder cascade sync: cross-side rudder + opposite fin destruction detaches Rudder,
        // and EnforceConfiguredCascades zeroes FinHalfIntegrity/RudderHalfIntegrity when FuselageRear detaches.
        AircraftDefinition b24 = Load("b24j");
        var crossLoss = new AircraftSimulator(b24, AircraftState.CreateAirborne(b24, 2000.0, 100.0));
        crossLoss.AirframeDamage.DamageRudderHalf(0, 1.0); // port rudder destroyed
        crossLoss.AirframeDamage.DamageFinHalf(1, 1.0);    // starboard fin+rudder destroyed -> both rudders gone
        Assert.False(crossLoss.AirframeDamage.IsDetached(AirframePartId.Fin));
        Assert.True(crossLoss.AirframeDamage.IsDetached(AirframePartId.Rudder));

        var rearCascade = new AirframeDamageState(b24.EngineCount);
        rearCascade.ConfigureAircraftTopology(b24, AirframeHitboxLayout.FromDefinition(b24));
        rearCascade.ApplyWireState(
            AirframePartHierarchy.Mask(AirframePartId.FuselageRear), 0u, 0u, 0u,
            PilotCondition.Ok, 0.0, new byte[16], new byte[4]);
        rearCascade.EnforceConfiguredCascades();
        Assert.True(rearCascade.IsDetached(AirframePartId.Fin));
        Assert.True(rearCascade.IsDetached(AirframePartId.Rudder));
        Assert.Equal(0.0, rearCascade.FinHalfIntegrity(0));
        Assert.Equal(0.0, rearCascade.FinHalfIntegrity(1));
        Assert.Equal(0.0, rearCascade.RudderHalfIntegrity(0));
        Assert.Equal(0.0, rearCascade.RudderHalfIntegrity(1));
    }

    [Theory]
    [InlineData("b24j")]
    [InlineData("lancaster-b1")]
    [InlineData("halifax-b3")]
    [InlineData("bf110-g4")]
    [InlineData("p38j")]
    [InlineData("pe2")]
    [InlineData("tu2")]
    [InlineData("b25j")]
    public void TwinFinAircraft_LosingOneOfTwoFins_RetainsPositiveDirectionalStabilityAndHalfRudder(string id)
    {
        AircraftDefinition d = Load(id);
        Assert.Equal(2, d.FinCount);

        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 100.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(2, sim.AirframeDamage.FinCount);

        // Destroy port fin via BallisticHitResolver targeting ONLY the port fin volume (y < 0)
        DamagePartVolume portFin = sim.HitboxLayout.Volumes.Single(v => v.PartId == AirframePartId.Fin && v.CenterBody.Y < 0.0);
        var rng = new DeterministicRandom(19UL);
        var heavyHe = new Projectile
        {
            Velocity = new Vec3(-600.0, 0.0, 0.0), MuzzleSpeedMs = 600.0, Damage = 25.0, CaliberMm = 30.0,
            Kind = AmmunitionKind.Minengeschoss, PenetrationMmRha = 15.0, ExplosiveMassKg = 0.085, BlastRadiusM = 1.2,
        };
        for (int shot = 0; shot < 15 && sim.AirframeDamage.FinHalfIntegrity(0) > 0.0; shot++)
        {
            BallisticHitResolver.ResolveProjectileHit(
                portFin.CenterBody + new Vec3(2.0, 0.0, 0.0),
                portFin.CenterBody + new Vec3(-2.0, 0.0, 0.0),
                heavyHe, Vec3.Zero, Quat.Identity, sim.HitboxLayout, sim.AirframeDamage, ref rng, out _);
        }

        Assert.Equal(0.0, sim.AirframeDamage.FinHalfIntegrity(0));
        Assert.Equal(1.0, sim.AirframeDamage.FinHalfIntegrity(1));
        Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.Fin));
        Assert.Equal(0.5, sim.AirframeDamage.EffectiveFinIntegrity(), 1e-6);

        sim.Step(new Controls(Rudder: 1.0, Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.True(sim.LastDamageAero.EffectiveCnBetaPerRad > 0.02,
            $"{id}: losing 1 of 2 fins must keep Cn_beta > 0, got {sim.LastDamageAero.EffectiveCnBetaPerRad:F4}");
        Assert.InRange(sim.LastRudderDeflection, 0.40, 0.55);

        // Losing the second fin detaches Fin and flips Cn_beta < 0
        sim.AirframeDamage.DetachFinHalf(1);
        Assert.True(sim.AirframeDamage.IsDetached(AirframePartId.Fin));
        sim.Step(new Controls(Rudder: 1.0, Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);
        Assert.True(sim.LastDamageAero.EffectiveCnBetaPerRad < -0.04);
        Assert.Equal(0.0, sim.LastRudderDeflection);
    }

    [Theory]
    [InlineData("ho229-v3", true)]
    [InlineData("me163-b1a", false)]
    public void TaillessAircraft_OverridesPreventFalseInstabilityOnMissingTailVolumes(string id, bool alsoFinless)
    {
        AircraftDefinition d = Load(id);
        Assert.Equal(d.CmAlphaPerRad, d.EffectiveCmaWingBody);

        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 150.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.AirframeDamage.DetachPart(AirframePartId.TailplaneL);
        sim.AirframeDamage.DetachPart(AirframePartId.TailplaneR);
        sim.Step(new Controls(Throttle: 0.6, GearDown: 0.0), Dt);

        Assert.True(sim.LastDamageAero.EffectiveCmAlphaPerRad < -0.40,
            $"{id}: tailless aircraft must never flip pitch-unstable, got {sim.LastDamageAero.EffectiveCmAlphaPerRad:F3}");

        if (alsoFinless)
        {
            sim.AirframeDamage.DetachPart(AirframePartId.Fin);
            sim.Step(new Controls(Throttle: 0.6, GearDown: 0.0), Dt);
            Assert.True(sim.LastDamageAero.EffectiveCnBetaPerRad > 0.05,
                $"{id}: finless flying wing must stay yaw-stable, got {sim.LastDamageAero.EffectiveCnBetaPerRad:F3}");
        }
    }

    // ---- 7. 1,000-mask 47-aircraft SPD fuzz + momentum continuity + 0 B/tick allocation -------

    [Fact]
    public void SeededRandomDetachmentMasks_1000CasesAcrossAll47Aircraft_MaintainSpdInertiaFiniteStateAndContinuousMomentum()
    {
        string[] ids = AllAircraftIds();
        Assert.Equal(58, ids.Length);

        var defs = new AircraftDefinition[ids.Length];
        var layouts = new AirframeHitboxLayout[ids.Length];
        var massModels = new AirframeMassProperties[ids.Length];
        var fuelModels = new FuelMassModel?[ids.Length];
        for (int i = 0; i < ids.Length; i++)
        {
            defs[i] = Load(ids[i]);
            layouts[i] = AirframeHitboxLayout.FromDefinition(defs[i]);
            massModels[i] = new AirframeMassProperties(defs[i], layouts[i]);
            fuelModels[i] = defs[i].FuelTanks is null ? null : new FuelMassModel(defs[i]);
        }

        var rng = new DeterministicRandom(0x0156_50D0_BEEF_CAFEUL);
        const int totalCases = 1000;
        for (int trial = 0; trial < totalCases; trial++)
        {
            int idx = trial % ids.Length;
            AircraftDefinition d = defs[idx];
            AirframeMassProperties amp = massModels[idx];

            // Mix single-part detachments, multi-part random masks, and full catastrophic breakup
            uint mask = 0u;
            int mode = trial % 5;
            if (mode == 0)
            {
                int part = (int)(rng.NextDouble() * AirframePartHierarchy.PartCount);
                if (part >= AirframePartHierarchy.PartCount) part = AirframePartHierarchy.PartCount - 1;
                mask = AirframePartHierarchy.DescendantMaskOf((AirframePartId)part);
            }
            else if (mode == 4)
            {
                mask = 0xFFFF_FFFFu;
            }
            else
            {
                int count = 1 + (int)(rng.NextDouble() * 8.0);
                for (int k = 0; k < count; k++)
                {
                    int part = (int)(rng.NextDouble() * AirframePartHierarchy.PartCount);
                    if (part >= AirframePartHierarchy.PartCount) part = AirframePartHierarchy.PartCount - 1;
                    mask |= AirframePartHierarchy.DescendantMaskOf((AirframePartId)part);
                }
            }

            amp.SyncMask(mask);
            double fuelKg = d.FuelMassKg * rng.NextDouble();
            FuelMassProperties baseProps = fuelModels[idx]?.At(fuelKg)
                ?? new FuelMassProperties(
                    Vec3.Zero,
                    new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
            double baseMass = d.ZeroFuelMassKg + fuelKg;
            FuelMassProperties combined = amp.Combine(baseMass, baseProps, out double effMass);

            Assert.True(double.IsFinite(effMass) && effMass >= d.EmptyMassKg * 0.30 - 1e-6,
                $"trial {trial} ({ids[idx]}): bad effectiveMassKg={effMass}");
            Assert.True(combined.CenterBody.IsFinite, $"trial {trial} ({ids[idx]}): non-finite CoG");
            Assert.True(combined.Inertia.IsPositiveDefinite(),
                $"trial {trial} ({ids[idx]}): non-SPD inertia for mask 0x{mask:X8}");
            Assert.True(combined.Inertia.HasCholeskyMargin(1e-4),
                $"trial {trial} ({ids[idx]}): Cholesky margin <= 1e-4 for mask 0x{mask:X8}");
            Assert.True(combined.Inertia.Diagonal.X >= d.IxxKgM2 * 0.25 - 1e-6);
            Assert.True(combined.Inertia.Diagonal.Y >= d.IyyKgM2 * 0.25 - 1e-6);
            Assert.True(combined.Inertia.Diagonal.Z >= d.IzzKgM2 * 0.25 - 1e-6);

            // Every 20th trial (50 cases spanning all 47 aircraft), run live detachment ticks with nonzero omega
            // and verify finite state and continuous momentum without impulse spikes.
            if (trial % 20 == 0)
            {
                var st = AircraftState.CreateAirborne(d, 1500.0, 110.0);
                st.AngularVelocityBody = new Vec3(0.35, 0.15, -0.10);
                var sim = new AircraftSimulator(d, st);
                sim.SetGearAndFlaps(0.0, 0.0);
                var ctrl = new Controls(Throttle: 0.6, Mixture: 0.9, GearDown: 0.0);
                sim.Step(ctrl, Dt);

                Vec3 velBefore = sim.State.VelocityEnu;
                Vec3 omegaBefore = sim.State.AngularVelocityBody;
                // Apply a non-fatal single/multi-part detachment on the next tick
                AirframePartId part = ((trial / 20) % 3) switch
                {
                    0 => AirframePartId.WingOuterL,
                    1 => AirframePartId.TailplaneR,
                    _ => AirframePartId.Fin,
                };
                sim.AirframeDamage.DetachPart(part);
                sim.Step(ctrl, Dt);

                Assert.True(sim.State.IsFinite, $"trial {trial} ({ids[idx]}): non-finite state after detachment");
                double dv = (sim.State.VelocityEnu - velBefore).Length;
                double dOmega = (sim.State.AngularVelocityBody - omegaBefore).Length;
                Assert.True(dv < 5.0, $"trial {trial} ({ids[idx]}): velocity impulse spike dv={dv:F3} m/s");
                Assert.True(dOmega < 2.0, $"trial {trial} ({ids[idx]}): angular velocity spike dOmega={dOmega:F3} rad/s");
            }
        }
    }

    [Fact]
    public void DamagedStep_StripDeltaAeroAndCascade_AllocatesZeroBytes()
    {
        AircraftDefinition b24 = Load("b24j");
        var sim = new AircraftSimulator(b24, AircraftState.CreateAirborne(b24, 1500.0, 95.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.40);
        sim.AirframeDamage.DamagePart(AirframePartId.Cockpit, 0.50);
        sim.AirframeDamage.DetachFinHalf(0);
        sim.AirframeDamage.DetachPart(AirframePartId.WingOuterR);

        var ctrl = new Controls(Elevator: 0.12, Aileron: -0.35, Rudder: -0.25, Throttle: 0.80, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 60; i++)
        {
            sim.Step(ctrl, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++)
            {
                sim.Step(ctrl, Dt);
            }
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void DamagedWing_IncreasesInducedDrag_ProducesDifferentialDragYaw_AndTailLossPreservesWingCmFlaps()
    {
        AircraftDefinition spit = Load("spitfire-mk9");

        // 1. Induced drag denominator (pi * e_eff * AR_eff) drops into +35-70% induced drag band on WingOuterL loss
        var outerLoss = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 95.0));
        outerLoss.SetGearAndFlaps(0.0, 0.0);
        outerLoss.AirframeDamage.DetachPart(AirframePartId.WingOuterL);
        outerLoss.Step(new Controls(Throttle: 0.7, Mixture: 0.9, GearDown: 0.0), Dt);

        double intactDenom = spit.OswaldEfficiency * spit.AspectRatio;
        double damagedDenom = outerLoss.LastDamageAero.EffectiveOswaldEfficiency * outerLoss.LastDamageAero.EffectiveAspectRatio;
        double inducedDragMultiplier = intactDenom / damagedDenom;
        Assert.InRange(inducedDragMultiplier, 1.35, 1.75);

        // 2. Perforated left wing creates full-S differential-drag yawing moment (nose yaws left toward draggy wing);
        // full-S skin drag yaw (-yNormL * cdSkinL, yNormL ~ 0.21) minus right-wing induced drag > 0.16 * cdSkinL.
        var leftDrag = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        leftDrag.SetGearAndFlaps(0.0, 0.0);
        leftDrag.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.45, holeAreaM2: 0.25, petalFactor: 2.2);
        leftDrag.AirframeDamage.DamagePart(AirframePartId.WingOuterL, 0.45, holeAreaM2: 0.20, petalFactor: 2.2);
        leftDrag.Step(new Controls(Throttle: 0.0, Mixture: 0.0, GearDown: 0.0), Dt);
        double expectedMinSkinYaw = 0.16 * leftDrag.AirframeDamage.ParasiteDragIncrement(spit.WingAreaM2);
        Assert.True(leftDrag.LastDamageAero.DeltaCnWing < -expectedMinSkinYaw,
            $"Expected full-S left-pulling differential drag yaw < {-expectedMinSkinYaw:F5}, got DeltaCnWing={leftDrag.LastDamageAero.DeltaCnWing:F5}");

        // 3. Losing both tailplanes preserves wing CmFlaps (not scaled to zero by TailEffectivenessFH == 0)
        AircraftDefinition withFlapCm = new()
        {
            Id = "flap-cm-test",
            DisplayName = "Flap Cm Test",
            CmFlapsPerUnit = -0.15,
            CmGear = -0.05,
        };
        var cleanNoTail = new AircraftSimulator(withFlapCm, AircraftState.CreateAirborne(withFlapCm, 1500.0, 100.0));
        var flapNoTail = new AircraftSimulator(withFlapCm, AircraftState.CreateAirborne(withFlapCm, 1500.0, 100.0));
        cleanNoTail.SetGearAndFlaps(0.0, 0.0);
        flapNoTail.SetGearAndFlaps(0.0, 1.0);
        cleanNoTail.AirframeDamage.DetachPart(AirframePartId.TailplaneL);
        cleanNoTail.AirframeDamage.DetachPart(AirframePartId.TailplaneR);
        flapNoTail.AirframeDamage.DetachPart(AirframePartId.TailplaneL);
        flapNoTail.AirframeDamage.DetachPart(AirframePartId.TailplaneR);

        cleanNoTail.Step(new Controls(Flaps: 0.0, GearDown: 0.0), Dt);
        flapNoTail.Step(new Controls(Flaps: 1.0, GearDown: 0.0), Dt);
        Assert.Equal(0.0, cleanNoTail.LastDamageAero.TailEffectivenessFH);
        Assert.True(flapNoTail.State.AngularVelocityBody.Y < cleanNoTail.State.AngularVelocityBody.Y - 0.005,
            "Wing CmFlaps must stay active even with 100% horizontal tailplane loss.");
    }
}
