using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class TacticalFormationTests
{
    private const double Dt = 1.0 / 240.0;

    private static FormationCatalog LoadCatalog() =>
        FormationCatalog.Load(Path.Combine(AppContext.BaseDirectory, "ai", "formations.json"));

    [Theory]
    [InlineData("rotte", 2, FormationRole.Fighter)]
    [InlineData("schwarm", 4, FormationRole.Fighter)]
    [InlineData("staffel", 12, FormationRole.Fighter)]
    [InlineData("finger-four", 4, FormationRole.Fighter)]
    [InlineData("fluid-four", 4, FormationRole.Escort)]
    [InlineData("vic-1940", 3, FormationRole.Fighter)]
    [InlineData("lufbery", 6, FormationRole.Fighter)]
    [InlineData("echelon-left", 4, FormationRole.Fighter)]
    [InlineData("echelon-right", 4, FormationRole.Fighter)]
    [InlineData("trail", 4, FormationRole.Fighter)]
    [InlineData("dive-echelon", 6, FormationRole.DiveBomber)]
    [InlineData("combat-box", 36, FormationRole.HeavyBomber)]
    [InlineData("stream", 36, FormationRole.HeavyBomber)]
    [InlineData("vic", 3, FormationRole.Fighter)]
    [InlineData("echelon", 4, FormationRole.Fighter)]
    public void CatalogV2_LoadsAllDoctrineTemplatesWithValidHierarchy(
        string id,
        int size,
        FormationRole expectedRole)
    {
        FormationCatalog catalog = LoadCatalog();
        FormationGeometry geometry = catalog.CreateGeometry(id, size, 12.0, 42UL);

        Assert.Equal(size, geometry.Slots.Length);
        Assert.Equal(expectedRole, geometry.Role);
        Assert.Equal(default, geometry.Slots[0]);
        Assert.NotNull(geometry.Hierarchy);
        Assert.InRange(geometry.Hierarchy!.MaxObservedDepth, 0, FormationHierarchy.MaxDepth);
        Assert.Equal(-1, geometry.ParentSlot[0]);
    }

    [Fact]
    public void CatalogV2_FiltersMissionDateAvailability()
    {
        FormationCatalog catalog = LoadCatalog();
        Assert.True(catalog.IsActiveOn("vic-1940", new MissionDate(1940, 8, 15)));
        Assert.False(catalog.IsActiveOn("vic-1940", new MissionDate(1944, 6, 6)));
        Assert.False(catalog.IsActiveOn("combat-box", new MissionDate(1940, 7, 1)));
        Assert.True(catalog.IsActiveOn("combat-box", new MissionDate(1944, 6, 6)));
    }

    [Fact]
    public void Catalog_RemainsBackwardCompatibleWithV1Schema()
    {
        const string v1Json = """
            {
              "version": 1,
              "minimumSeparationM": 30.0,
              "formations": [
                {
                  "id": "legacy-vic",
                  "referenceWingSpanM": 11.2,
                  "closeUpGroupSize": 3,
                  "source": { "name": "test v1" },
                  "slots": [[0, 0, 0], [-40, 50, 0], [40, 50, 0]]
                }
              ]
            }
            """;

        FormationCatalog catalog = FormationCatalog.Parse(v1Json);
        FormationGeometry geo = catalog.CreateGeometry("legacy-vic", 3, 11.2, 7UL);
        Assert.Equal(FormationRole.Unspecified, geo.Role);
        Assert.Equal([-1, 0, 0], geo.ParentSlot);
        Assert.Equal(-40.0, geo.Slots[1].RightMeters);
    }

    [Fact]
    public void Hierarchy_RejectsExcessDepthAndCycles()
    {
        Assert.Throws<InvalidDataException>(() => new FormationHierarchy([-1, 0, 1, 2, 3, 4])); // depth 5
        Assert.Throws<InvalidDataException>(() => new FormationHierarchy([-1, 2, 1]));           // forward ref / cycle
        Assert.Throws<InvalidDataException>(() => new FormationHierarchy([0, 0]));               // root != -1
    }

    [Fact]
    public void Hierarchy_AppliesTwoHopCascadeDampedFeedForward()
    {
        var tree = new FormationHierarchy([-1, 0, 1, 2]);
        double[] banks = [0.20, 0.10, 0.05, 0.0];

        // Slot 3: ancestor1=2 (0.05), ancestor2=1 (0.10) => 0.70*0.05 + 0.30*0.10 = 0.065 (ignores root slot 0!)
        double damped = tree.ComputeDampedBankFeedForward(3, banks);
        Assert.Equal(0.065, damped, 10);
    }

    [Fact]
    public void Tactics_CrossOverTacTurnSwapsLateralSidesAndEmitsRadio()
    {
        FormationGeometry geometry = LoadCatalog().CreateGeometry("schwarm", 4, 9.92, 11UL);
        var tactics = new FormationTacticsController(geometry, 11UL);
        var states = CreateStates(geometry);
        bool[] active = [true, true, true, true];
        double[] margins = [1.0, 1.0, 1.0, 1.0];

        double initialRight = tactics.ApplySlotModifier(1, geometry.Slots[1], out _, out _).RightMeters;
        Assert.True(initialRight > 0.0);

        tactics.TriggerTacTurn(DeterministicMath.Pi * 0.5, turnRight: true, durationSeconds: 4.0);
        Assert.Equal(FormationTactic.TacTurn, tactics.CurrentState);
        Assert.True(tactics.TryDequeueRadioEvent(out FormationRadioEvent turnEvt));
        Assert.Equal(RadioMessageId.FlightBreakRight, turnEvt.MessageId);

        for (int i = 0; i < 1000; i++)
        {
            tactics.Tick(Dt, states, active, 0, margins);
        }

        Assert.Equal(FormationTactic.Cruise, tactics.CurrentState);
        double swappedRight = tactics.ApplySlotModifier(1, geometry.Slots[1], out _, out _).RightMeters;
        Assert.Equal(-initialRight, swappedRight, 6);
    }

    [Fact]
    public void Tactics_BombRunStaggersWingmanReleaseAndSuppressesFlakJink()
    {
        FormationGeometry geometry = LoadCatalog().CreateGeometry("combat-box", 7, 21.64, 99UL);
        var tactics = new FormationTacticsController(geometry, 99UL);
        var states = CreateStates(geometry);
        bool[] active = [true, true, true, true, true, true, true];
        double[] margins = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0];

        tactics.TriggerBombRun(openBays: true);
        tactics.SetFlakThreat(true);
        Assert.Equal(FormationTactic.BombRun, tactics.CurrentState);
        Assert.Equal(0.0, tactics.ComputeFlakHeadingJinkRad());

        tactics.TriggerLeadBombCue();
        Assert.True(tactics.GetMemberState(0).BombReleaseReady);
        for (int i = 1; i < 7; i++)
        {
            Assert.False(tactics.GetMemberState(i).BombReleaseReady);
            Assert.InRange(tactics.GetMemberState(i).BombReleaseLagSeconds, 0.30, 0.90);
        }

        // Advance 1.0 s: every wingman must have become ready after its seeded 0.3-0.9 s lag.
        for (int tick = 0; tick < 240; tick++)
        {
            tactics.Tick(Dt, states, active, 0, margins);
        }

        for (int i = 1; i < 7; i++)
        {
            Assert.True(tactics.GetMemberState(i).BombReleaseReady);
        }

        tactics.CompleteBombRun();
        Assert.Equal(FormationTactic.Egress, tactics.CurrentState);
        Assert.False(tactics.LeadBombBayOpen);

        tactics.SetFlakThreat(true);
        Assert.Equal(FormationTactic.EvadingFlak, tactics.CurrentState);
        tactics.Tick(1.2, states, active, 0, margins);
        Assert.NotEqual(0.0, tactics.ComputeFlakHeadingJinkRad());
    }

    [Fact]
    public void Tactics_DetachRejoinLeaseAndStragglerDetachmentWorkCleanly()
    {
        FormationGeometry geometry = LoadCatalog().CreateGeometry("schwarm", 4, 9.92, 55UL);
        var tactics = new FormationTacticsController(geometry, 55UL);
        var states = CreateStates(geometry);
        bool[] active = [true, true, true, true];
        double[] margins = [1.0, 1.0, 1.0, 1.0];

        int elementId = geometry.Hierarchy!.ElementIdOf(2);
        int detached = tactics.TryDetachElement(elementId, leaseDurationSeconds: 5.0, maxRangeMeters: 3000.0, 1.2, active, 0);
        Assert.Equal(2, detached);
        Assert.Equal(FormationTactic.EngagedSplit, tactics.CurrentState);
        Assert.True(tactics.IsMemberDetached(2));
        Assert.True(tactics.IsMemberDetached(3));
        Assert.False(tactics.IsMemberDetached(1));

        // Member 1 suffers battle damage (< 85% cruise thrust-drag margin).
        margins[1] = 0.72;
        tactics.Tick(Dt, states, active, 0, margins);
        Assert.True(tactics.IsMemberStraggler(1));

        // Expire lease cleanly via threat clearance.
        tactics.Tick(Dt, states, active, 0, margins, threatCleared: true);
        Assert.Equal(FormationTactic.Reforming, tactics.CurrentState);
        Assert.False(tactics.IsMemberDetached(2));
        Assert.False(tactics.IsMemberDetached(3));

        bool sawMayday = false;
        bool sawEngaging = false;
        bool sawFormUp = false;
        while (tactics.TryDequeueRadioEvent(out FormationRadioEvent evt))
        {
            if (evt.MessageId == RadioMessageId.PilotMayday && evt.MemberIndex == 1) sawMayday = true;
            if (evt.MessageId == RadioMessageId.FlightEngaging) sawEngaging = true;
            if (evt.MessageId == RadioMessageId.FlightFormUp) sawFormUp = true;
        }

        Assert.True(sawMayday);
        Assert.True(sawEngaging);
        Assert.True(sawFormUp);
    }

    [Fact]
    public void Tactics_EscortWeaveAndBreakToLandModifyOffsets()
    {
        FormationGeometry geometry = LoadCatalog().CreateGeometry("fluid-four", 4, 11.28, 77UL);
        var tactics = new FormationTacticsController(geometry, 77UL);
        tactics.BeginEscortWeave(250.0, 220.0, 20.0);
        FormationSlot woven = tactics.ApplySlotModifier(1, geometry.Slots[1], out _, out _);
        Assert.True(woven.DownMeters < geometry.Slots[1].DownMeters);

        tactics.BeginBreakToLand(1.0, intervalSeconds: 4.0);
        Assert.Equal(FormationTactic.BreakToLand, tactics.CurrentState);
        FormationSlot breakSlot = tactics.ApplySlotModifier(3, geometry.Slots[3], out _, out _);
        Assert.True(breakSlot.BackMeters > geometry.Slots[3].BackMeters);
    }

    [Fact]
    public void HumanVariance_ScalesBySkillAndComputesWakeBias()
    {
        var vet = new FormationHumanVariance(4, 123UL, AiSkillTier.Veteran);
        var nov = new FormationHumanVariance(4, 123UL, AiSkillTier.Novice);

        Assert.InRange(vet.ReactionLagFor(1), 0.15, 0.45);
        Assert.InRange(nov.ReactionLagFor(1), 0.15, 0.45);
        Assert.True(nov.ReactionLagFor(1) > vet.ReactionLagFor(1));
        Assert.True(nov.BreathingAmplitudeFor(1) > vet.BreathingAmplitudeFor(1));
        Assert.InRange(vet.BreathingAmplitudeFor(1), 2.0, 6.0);
        Assert.InRange(nov.BreathingAmplitudeFor(1), 2.0, 6.0);

        FormationSlot[] trail = [new(0, 0, 0), new(0, 80, 0)];
        bool[] active = [true, true];
        FormationSlot wake = FormationHumanVariance.ComputeWakeStepBias(1, trail, active, 11.2);
        Assert.True(wake.DownMeters > 0.0);
    }

    [Fact]
    public void TacticalFormation_IsBitExactDeterministicAndZeroAlloc()
    {
        FormationGeometry geometry = LoadCatalog().CreateGeometry("staffel", 12, 9.92, 314UL);
        FormationRouteWaypoint[] route = [new(new Vec3(0, 15_000, 3_000), 130.0, 6.0)];

        Controls[] RunOnce()
        {
            var f = new Formation(geometry, route);
            var t = new FormationTacticsController(geometry, 314UL);
            var v = new FormationHumanVariance(12, 314UL, AiSkillTier.Average);
            f.AttachTactics(t, v);
            AircraftState[] st = CreateStates(geometry);
            var dest = new bool[12];
            var active = new bool[12];
            Array.Fill(active, true);
            var margins = new double[12];
            Array.Fill(margins, 1.0);
            var ctrl = new Controls[12];
            t.TriggerTacTurn(DeterministicMath.Pi * 0.5, true, 5.0);
            for (int tick = 0; tick < 500; tick++)
            {
                t.Tick(Dt, st, active, f.LeaderIndex, margins);
                f.Compute(st, dest, ctrl, Dt);
            }

            return ctrl;
        }

        Controls[] a = RunOnce();
        Controls[] b = RunOnce();
        Assert.Equal(a, b);

        var formation = new Formation(geometry, route);
        var tactics = new FormationTacticsController(geometry, 314UL);
        var variance = new FormationHumanVariance(12, 314UL, AiSkillTier.Average);
        formation.AttachTactics(tactics, variance);
        AircraftState[] states = CreateStates(geometry);
        var destroyed = new bool[12];
        var activeFlags = new bool[12];
        Array.Fill(activeFlags, true);
        var thrustMargins = new double[12];
        Array.Fill(thrustMargins, 1.0);
        var controls = new Controls[12];

        for (int i = 0; i < 200; i++)
        {
            tactics.Tick(Dt, states, activeFlags, formation.LeaderIndex, thrustMargins);
            formation.Compute(states, destroyed, controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2_000; i++)
            {
                tactics.Tick(Dt, states, activeFlags, formation.LeaderIndex, thrustMargins);
                formation.Compute(states, destroyed, controls, Dt);
            }
        });
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void Tactics_AperiodicFlakEvasion_Holds12To22SecSteps_SpreadsBox_AndCutsHeavyFlakHitsAtLeast4x()
    {
        FormationGeometry geometry = LoadCatalog().CreateGeometry("combat-box", 7, 31.6, 2026UL);
        var tactics = new FormationTacticsController(geometry, 2026UL);
        AircraftState[] states = CreateStates(geometry);
        bool[] active = [true, true, true, true, true, true, true];
        double[] margins = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0];

        // 1. BombRun enforces strict 0.0 deg heading & 0.0 m altitude jink.
        tactics.TriggerBombRun(openBays: true);
        tactics.SetFlakThreat(true, headingAmpDeg: 26.0, altitudeAmpMeters: 220.0);
        Assert.Equal(0.0, tactics.ComputeFlakHeadingJinkRad());
        Assert.Equal(0.0, tactics.ComputeFlakAltitudeOffsetMeters());
        Assert.False(tactics.IsFlakBarrageSpreadActive);
        tactics.CompleteBombRun();

        // 2. EvadingFlak widens box spacing by +35% and uses aperiodic 12-22 s steps.
        tactics.SetFlakThreat(true, headingAmpDeg: 26.0, altitudeAmpMeters: 220.0);
        Assert.True(tactics.IsFlakBarrageSpreadActive);
        Assert.InRange(tactics.ActiveFlakHoldRemainingSeconds, 12.0, 22.0);
        tactics.Tick(4.0, states, active, 0, margins);
        FormationSlot baseSlot = geometry.Slots[1];
        FormationSlot spreadSlot = tactics.ApplySlotModifier(1, baseSlot, out _, out _);
        Assert.Equal(baseSlot.RightMeters * FormationTacticsController.FlakBarrageSpreadMultiplier, spreadSlot.RightMeters, 6);
        Assert.True(DeterministicMath.Abs(tactics.ComputeFlakHeadingJinkRad()) >= 12.0 * DeterministicMath.DegToRad);

        // 3. End-to-end 4-gun radar-directed 8.8 cm Flak 36 battery vs steady vs aperiodically evading B-17G.
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "combat")))
        {
            dir = dir.Parent;
        }
        Assert.NotNull(dir);
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(Path.Combine(dir!.FullName, "game", "assets", "combat"));
        AaaSiteSpec battery = new()
        {
            Id = 1640,
            Slug = "flak-evasion-proof",
            Name = "4-Gun 8.8 cm Radar Battery",
            Theatre = "normandy-1944",
            Faction = AaaFaction.Axis,
            ZoneKind = AaaSiteZoneKind.Land,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg-riese", OffsetEastM = -40, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "kommandogeraet-40", OffsetEastM = 0, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = 20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = -20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = 20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = -20 },
            ],
        };

        int RunSorties(bool evade)
        {
            int hits = 0;
            Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];
            Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
            for (int run = 0; run < 4; run++)
            {
                var model = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: 9001UL + (ulong)run * 31UL);
                var evCtrl = new FormationTacticsController(geometry, 4001UL + (ulong)run * 17UL);
                if (evade)
                {
                    evCtrl.SetFlakThreat(true, headingAmpDeg: 28.0, altitudeAmpMeters: 240.0);
                }

                // Orbit/transit across the 4-gun battery envelope at 5,800 m altitude, 105 m/s.
                Vec3 pos = new(-5500.0, 2200.0, 5800.0);
                double baseHeading = DeterministicMath.HalfPi; // Eastbound
                const double speed = 105.0;
                const double stepDt = 0.25;

                for (int s = 0; s < 480; s++) // 120 s per sortie
                {
                    if (evade)
                    {
                        evCtrl.Tick(stepDt, states, active, 0, margins);
                    }

                    double heading = baseHeading + (evade ? evCtrl.ComputeFlakHeadingJinkRad() : 0.0);
                    double targetZ = 5800.0 + (evade ? evCtrl.ComputeFlakAltitudeOffsetMeters() : 0.0);
                    double vz = DeterministicMath.Clamp((targetZ - pos.Z) * 0.6, -14.0, 14.0);
                    double vh = DeterministicMath.Sqrt(DeterministicMath.Max(100.0, speed * speed - vz * vz));
                    Vec3 vel = new(DeterministicMath.Sin(heading) * vh, DeterministicMath.Cos(heading) * vh, vz);
                    pos += vel * stepDt;

                    // Keep target inside battery engagement ring for fair 120 s exposure comparison.
                    if (pos.X > 5500.0)
                    {
                        pos = new Vec3(-5500.0, 2200.0, pos.Z);
                    }

                    ReadOnlySpan<AaaAircraftTarget> tgt =
                    [
                        new(1u, pos, vel, AaaFaction.Allied, WingspanM: 31.6, IsMultiEngine: true),
                    ];
                    model.Step(stepDt, tgt, sunElevationDeg: 25.0, cloudSight: null, windVelocity: Vec3.Zero);
                    _ = model.DrainFireEvents(fires);
                    int nd = model.DrainDamageEvents(dmgs);
                    hits += nd;
                }
            }
            return hits;
        }

        int steadyHits = RunSorties(evade: false);
        int evadingHits = RunSorties(evade: true);
        Assert.True(steadyHits >= 4, $"Expected radar-directed 4-gun 88 mm battery to score >= 4 hits on steady B-17G, got {steadyHits}.");
        Assert.True(steadyHits >= evadingHits * 4,
            $"Expected aperiodic WW2 flak evasion to cut heavy-flak hit rate >= 4x vs steady flight (steady={steadyHits}, evading={evadingHits}).");
    }

    private static AircraftState[] CreateStates(FormationGeometry geometry)
    {
        var states = new AircraftState[geometry.Slots.Length];
        for (int i = 0; i < states.Length; i++)
        {
            FormationSlot slot = geometry.Slots[i];
            states[i] = new AircraftState
            {
                Position = new Vec3(slot.RightMeters, -slot.BackMeters, 3_000.0 - slot.DownMeters),
                VelocityEnu = new Vec3(0.0, 130.0, 0.0),
                Orientation = Quat.FromHeading(0.0),
                MassKg = 3_500.0,
                FuelKg = 500.0,
            };
        }

        return states;
    }
}
