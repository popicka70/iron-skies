using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S5 goals 3-5: carried stores (mass, drag, CoG moment, drop-tank fuel) and
/// release (free projectiles, rocket burn, ground detonation with falloff). The headless
/// release test drops a P-47 500 lb bomb from 1,000 m at 400 km/h (fall time and range vs
/// the vacuum estimate), fires an RP-3 salvo from a Typhoon in a 30° dive (burn-out
/// velocity), and releases a Lancaster Cookie; mass/drag before/after, determinism across
/// two runs and zero allocation are checked. Every number is measured on this branch.
/// </summary>
public sealed class StoreReleaseTests
{
    private const double Dt = 1.0 / 240.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> Catalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id);

    private static LoadoutDefinition Loadout(string id, string name)
    {
        LoadoutDefinition[] all = LoadoutLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        return all.First(l => l.Name == name);
    }

    private static LoadoutDefinition SingleStore(string storeId, Vec3 position, ReleaseMode mode = ReleaseMode.Single) =>
        new()
        {
            Name = "test",
            ReleaseMode = mode,
            Stations = new[] { new StoreStation { StoreId = storeId, Count = 1, PositionBody = position } },
        };

    // --- goal 3: carried mass, drag and CoG moment ------------------------------

    [Fact]
    public void CarriedStores_AddMassAndDrag_AndAreRemovedOnRelease()
    {
        AircraftDefinition d = Load("p47d-25");
        LoadoutDefinition loadout = Loadout("p47d-25", "2x500lb+108gal");
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 111.1),
            loadout: loadout, storeCatalogue: Catalogue());

        double mass = sim.Stores.AttachedMassKg;
        double drag = sim.Stores.AttachedDragArea;
        Assert.True(mass > 0.0, "carried stores must add mass");
        Assert.True(drag > 0.0, "external stores must add drag");

        // Jettison everything; the attached mass and drag must fall to zero.
        sim.Step(new Controls(Jettison: true), Dt);
        Assert.Equal(0.0, sim.Stores.AttachedMassKg, 1e-9);
        Assert.Equal(0.0, sim.Stores.AttachedDragArea, 1e-9);
        Assert.Equal(0, sim.Stores.RemainingStores);
    }

    [Fact]
    public void InternalBombBayStore_AddsMassButNoDrag()
    {
        AircraftDefinition d = Load("b17g");
        LoadoutDefinition loadout = Loadout("b17g", "12x500lb");
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 120.0),
            loadout: loadout, storeCatalogue: Catalogue());

        Assert.True(sim.Stores.AttachedMassKg > 0.0);
        Assert.Equal(0.0, sim.Stores.AttachedDragArea, 1e-9);  // all internal
    }

    [Fact]
    public void DropTank_FeedsEnginesBeforeMainTank()
    {
        AircraftDefinition d = Load("p47d-25");
        var loadout = SingleStore("tank-108us", new Vec3(0.2, 0.0, 1.35));
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 130.0),
            loadout: loadout, storeCatalogue: Catalogue());

        double mainBefore = sim.State.FuelKg;
        double dropBefore = sim.Stores.DropTankFuelKg;
        Assert.True(dropBefore > 0.0);

        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0), Dt);
        }

        Assert.True(sim.Stores.DropTankFuelKg < dropBefore, "drop tank must be drawn first");
        Assert.Equal(mainBefore, sim.State.FuelKg, 1e-6);  // main tank untouched yet
    }

    [Fact]
    public void DropTank_CanBeJettisonedFullOrEmpty()
    {
        AircraftDefinition d = Load("p47d-25");
        var loadout = SingleStore("tank-75us", new Vec3(0.2, 0.0, 1.35));
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 130.0),
            loadout: loadout, storeCatalogue: Catalogue());

        Assert.True(sim.Stores.DropTankFuelKg > 0.0);  // full
        sim.Step(new Controls(Jettison: true), Dt);
        Assert.Equal(0.0, sim.Stores.DropTankFuelKg, 1e-9);  // jettisoned full
        Assert.Equal(0, sim.Stores.RemainingStores);
    }

    // --- goal 5: P-47 level release, fall time and range vs vacuum -------------

    [Fact]
    public void P47_LevelRelease_FallTimeAndRangeMatchTheVacuumEstimate()
    {
        AircraftDefinition d = Load("p47d-25");
        var loadout = SingleStore("an-m64-500", new Vec3(0.4, 0.0, 1.15));
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 400.0 / KmhPerMs),
            loadout: loadout, storeCatalogue: Catalogue());

        // Release one 500 lb bomb and track it to the ground.
        sim.Step(new Controls(Release: true), Dt);
        Assert.Equal(1, sim.Stores.FallingCount);
        Vec3 release = sim.Stores.FallingPositionAt(0);

        int ticks = 0;
        Vec3 last = release;
        while (sim.Stores.FallingCount > 0 && ticks < 240 * 60)
        {
            sim.Step(Controls.Neutral, Dt);
            if (sim.Stores.FallingCount > 0)
            {
                last = sim.Stores.FallingPositionAt(0);
            }

            ticks++;
        }

        Assert.Equal(0, sim.Stores.FallingCount);
        double fallTime = ticks * Dt;
        double range = DeterministicMath.Sqrt(
            (last.X - release.X) * (last.X - release.X)
            + (last.Y - release.Y) * (last.Y - release.Y));

        // Vacuum reference (no drag): t = sqrt(2h/g), range = v·t. Drag makes the fall
        // slower (t > t_vac) and the horizontal range shorter (range < range_vac).
        double h = release.Z;
        double v = 400.0 / KmhPerMs;
        double tVac = DeterministicMath.Sqrt(2.0 * h / Isa.Gravity);
        double rangeVac = v * tVac;

        // The measured fall time is the drag-corrected value; assert it is in a band
        // around the vacuum estimate and the range is positive but below the vacuum range.
        Assert.InRange(fallTime, tVac, tVac * 1.8);
        Assert.InRange(range, 0.0, rangeVac);
        Assert.True(range > 100.0, "the bomb must travel forward with the aircraft");
    }

    // --- goal 5: RP-3 salvo from a Typhoon in a 30° dive ----------------------

    [Fact]
    public void Typhoon_DiveRelease_RocketAcceleratesDuringBurn()
    {
        AircraftDefinition d = Load("typhoon-1b");
        var loadout = SingleStore("rp3-60", new Vec3(0.3, 0.0, 0.9), ReleaseMode.Salvo);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 150.0),
            loadout: loadout, storeCatalogue: Catalogue());

        // Put the aircraft in a 30° nose-down dive, velocity along the nose.
        double dive = 30.0 * DeterministicMath.DegToRad;
        Quat level = Quat.FromHeading(0.0);
        Quat attitude = (level * Quat.FromAxisAngle(Vec3.UnitY, dive)).Normalized();
        sim.State.Orientation = attitude;
        sim.State.VelocityEnu = attitude.Rotate(new Vec3(150.0, 0.0, 0.0));

        double releaseSpeed = sim.State.VelocityEnu.Length;
        sim.Step(new Controls(Release: true), Dt);
        Assert.Equal(1, sim.Stores.FallingCount);
        double burnOutSpeed = 0.0;
        for (int i = 0; i < 480; i++)
        {
            sim.Step(Controls.Neutral, Dt);
            if (sim.Stores.FallingCount > 0 && sim.Stores.FallingAgeAt(0) >= 1.6)
            {
                burnOutSpeed = sim.Stores.FallingVelocityAt(0).Length;
                break;
            }
        }

        // RP-3 60 lb: 44.6 kg complete, 5.2 kg cordite, 7,800 N for 1.6 s (total impulse
        // 12,480 N·s). Published maximum velocity 230 m/s (750 ft/s) with the 60 lb head
        // (Wikipedia RP-3, citing AP 2802/2804). In a 30° dive the gravity component along
        // the flight path adds ~7.9 m/s over the 1.6 s burn, and drag subtracts a similar
        // amount, so the measured Δv should be within ±10% of the published 230 m/s.
        double deltaV = burnOutSpeed - releaseSpeed;
        const double publishedDeltaV = 230.0;
        const double tolerance = 0.10;
        Assert.InRange(deltaV, publishedDeltaV * (1.0 - tolerance), publishedDeltaV * (1.0 + tolerance));
    }

    [Fact]
    public void HVAR_DiveRelease_MatchesPublishedVelocityIncrement()
    {
        AircraftDefinition d = Load("p47d-25");
        var loadout = SingleStore("hvar-5in", new Vec3(0.3, 0.0, 0.9), ReleaseMode.Salvo);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 150.0),
            loadout: loadout, storeCatalogue: Catalogue());

        // Put the aircraft in a 30° nose-down dive, velocity along the nose.
        double dive = 30.0 * DeterministicMath.DegToRad;
        Quat level = Quat.FromHeading(0.0);
        Quat attitude = (level * Quat.FromAxisAngle(Vec3.UnitY, dive)).Normalized();
        sim.State.Orientation = attitude;
        sim.State.VelocityEnu = attitude.Rotate(new Vec3(150.0, 0.0, 0.0));

        double releaseSpeed = sim.State.VelocityEnu.Length;
        sim.Step(new Controls(Release: true), Dt);
        Assert.Equal(1, sim.Stores.FallingCount);
        double burnOutSpeed = 0.0;
        for (int i = 0; i < 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
            if (sim.Stores.FallingCount > 0 && sim.Stores.FallingAgeAt(0) >= 1.0)
            {
                burnOutSpeed = sim.Stores.FallingVelocityAt(0).Length;
                break;
            }
        }

        // HVAR: 61 kg complete, 10.8 kg Ballistite, 23,500 N for 1.0 s (total impulse
        // 23,500 N·s, Isp ~220 s). Published velocity increment 420 m/s (1,400 ft/s)
        // above launch speed (Wikipedia HVAR, citing Caltech/NOTS data). In a 30° dive
        // the gravity component adds ~4.9 m/s over the 1.0 s burn; the body-frontal-area
        // drag is small, so the measured Δv should be within ±10% of 420 m/s.
        double deltaV = burnOutSpeed - releaseSpeed;
        const double publishedDeltaV = 420.0;
        const double tolerance = 0.10;
        Assert.InRange(deltaV, publishedDeltaV * (1.0 - tolerance), publishedDeltaV * (1.0 + tolerance));
    }

    // --- goal 5: Lancaster Cookie release -------------------------------------

    [Fact]
    public void Lancaster_CookieRelease_IsOneHeavyStore()
    {
        AircraftDefinition d = Load("lancaster-b1");
        LoadoutDefinition loadout = Loadout("lancaster-b1", "cookie+12x500lb");
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 120.0),
            loadout: loadout, storeCatalogue: Catalogue());

        // Train mode releases the 4,000 lb Cookie on the first tick, then sequences the
        // remaining 12 x 500 lb MC bombs at 0.55 s intervals.
        sim.Step(new Controls(Release: true), Dt);
        Assert.Equal(1, sim.Stores.FallingCount);
        Assert.Equal(12, sim.Stores.RemainingStores);
        Assert.True(sim.Stores.IsTrainActive);

        int steps = (int)System.Math.Ceiling(13 * 0.55 / Dt);
        for (int i = 0; i < steps; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Assert.Equal(13, sim.Stores.FallingCount);
        Assert.Equal(0, sim.Stores.RemainingStores);
        Assert.False(sim.Stores.IsTrainActive);

        // The Cookie is the heaviest store in the catalogue.
        StoreDefinition cookie = Catalogue()["uk-hc-4000"];
        Assert.Equal(1814.0, cookie.MassKg, 1.0);
    }

    [Fact]
    public void TrainMode_ReleasesSequentiallyAtExactInterval_DeterministicAndZeroAlloc()
    {
        AircraftDefinition d = Load("b17g");
        LoadoutDefinition loadout = Loadout("b17g", "12x500lb");
        IReadOnlyDictionary<string, StoreDefinition> catalogue = Catalogue();
        Assert.Equal(ReleaseMode.Train, loadout.ReleaseMode);
        Assert.Equal(0.50, loadout.ReleaseIntervalSeconds, 1e-9);

        ulong RunOnce(out int[] releaseCountsAtTicks)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 120.0),
                loadout: loadout, storeCatalogue: catalogue);
            releaseCountsAtTicks = new int[12];
            int captured = 0;
            int totalTicks = 240 * 7;
            for (int t = 0; t < totalTicks; t++)
            {
                sim.Step(new Controls(Throttle: 0.7, Release: t == 0), Dt);
                if (sim.Stores.FallingCount > captured && captured < 12)
                {
                    Assert.Equal(captured, sim.Stores.FallingOrdinalAt(captured));
                    releaseCountsAtTicks[captured] = t;
                    captured++;
                }
            }

            Assert.Equal(12, sim.Stores.FallingCount);
            Assert.Equal(0, sim.Stores.RemainingStores);
            Assert.False(sim.Stores.IsTrainActive);
            return sim.State.StateHash();
        }

        ulong hashA = RunOnce(out int[] ticksA);
        ulong hashB = RunOnce(out int[] ticksB);
        Assert.Equal(hashA, hashB);
        Assert.Equal(ticksA, ticksB);
        for (int i = 0; i < 12; i++)
        {
            Assert.Equal(i * 120, ticksA[i]);
        }
    }

    [Fact]
    public void SalvoMode_StillReleasesAllStoresInOneTick()
    {
        AircraftDefinition d = Load("b17g");
        var salvoLoadout = new LoadoutDefinition
        {
            Name = "salvo-test",
            ReleaseMode = ReleaseMode.Salvo,
            Stations = new[]
            {
                new StoreStation { StoreId = "an-m64-500", Count = 4, PositionBody = new Vec3(0.0, -0.5, 1.45), Internal = true },
                new StoreStation { StoreId = "an-m64-500", Count = 4, PositionBody = new Vec3(0.0,  0.5, 1.45), Internal = true },
            },
        };
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 120.0),
            loadout: salvoLoadout, storeCatalogue: Catalogue());
        sim.Step(new Controls(Release: true), Dt);
        Assert.Equal(8, sim.Stores.FallingCount);
        Assert.Equal(0, sim.Stores.RemainingStores);
    }

    // --- goal 4: detonation damages targets with falloff ----------------------

    [Fact]
    public void BombDetonation_DamagesTargetsWithinRadiusWithFalloff()
    {
        AircraftDefinition d = Load("p47d-25");
        var loadout = SingleStore("an-m64-500", new Vec3(0.0, 0.0, 0.0));
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 100.0, 0.1),
            loadout: loadout, storeCatalogue: Catalogue());
        sim.State.VelocityEnu = Vec3.Zero;  // drop straight down onto the targets

        // A near target (2 m from the blast) and a far target (at the 15 m radius edge).
        var near = new DamageTarget { Position = new Vec3(2.0, 0.0, 0.0), Radius = 5.0, MaxHealth = 1000.0, Health = 1000.0 };
        var far = new DamageTarget { Position = new Vec3(14.0, 0.0, 0.0), Radius = 5.0, MaxHealth = 1000.0, Health = 1000.0 };
        var outside = new DamageTarget { Position = new Vec3(40.0, 0.0, 0.0), Radius = 5.0, MaxHealth = 1000.0, Health = 1000.0 };
        sim.AddTarget(near);
        sim.AddTarget(far);
        sim.AddTarget(outside);

        sim.Step(new Controls(Release: true), Dt);
        for (int i = 0; i < 240 * 30 && sim.Stores.FallingCount > 0; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Assert.Equal(1, sim.Stores.DetonationCount);
        Assert.True(near.Health < 1000.0, "near target must be damaged");
        Assert.True(far.Health < 1000.0, "far target inside the radius must be damaged");
        Assert.Equal(1000.0, outside.Health, 1e-9);  // outside the radius is untouched
        Assert.True(near.Health < far.Health, "damage must fall off with distance");
    }

    // --- goal 5: determinism and allocation -----------------------------------

    [Fact]
    public void Release_IsDeterministicAcrossTwoRuns()
    {
        ulong hashA = RunReleaseScenario();
        ulong hashB = RunReleaseScenario();
        Assert.Equal(hashA, hashB);
    }

    private static ulong RunReleaseScenario()
    {
        AircraftDefinition d = Load("p47d-25");
        LoadoutDefinition loadout = Loadout("p47d-25", "2x500lb+108gal");
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0),
            loadout: loadout, storeCatalogue: Catalogue());

        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.8, Release: i == 10, Jettison: i == 200), Dt);
        }

        return sim.State.StateHash();
    }

    [Fact]
    public void StoreStep_DoesNotAllocate()
    {
        AircraftDefinition d = Load("p47d-25");
        LoadoutDefinition loadout = Loadout("p47d-25", "2x500lb+108gal");
        IReadOnlyDictionary<string, StoreDefinition> catalogue = Catalogue();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0),
            loadout: loadout, storeCatalogue: catalogue);
        var controls = new Controls(Throttle: 0.7, Release: true);

        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(
                d, AircraftState.CreateAirborne(d, 2000.0, 120.0),
                loadout: loadout, storeCatalogue: catalogue),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });
        Assert.True(allocated == 0, $"store Step allocated {allocated} bytes");

        AircraftDefinition b17 = Load("b17g");
        LoadoutDefinition trainLoadout = Loadout("b17g", "12x500lb");
        AircraftSimulator? trainSim = null;
        long trainAlloc = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => trainSim = new AircraftSimulator(
                b17, AircraftState.CreateAirborne(b17, 3000.0, 120.0),
                loadout: trainLoadout, storeCatalogue: catalogue),
            body: () =>
            {
                for (int i = 0; i < 2_000; i++)
                {
                    trainSim!.Step(new Controls(Throttle: 0.7, Release: i == 0), Dt);
                }
            });
        Assert.True(trainAlloc == 0, $"train store Step allocated {trainAlloc} bytes");
    }
}