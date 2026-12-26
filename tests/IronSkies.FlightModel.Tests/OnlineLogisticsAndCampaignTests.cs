using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class OnlineLogisticsAndCampaignTests
{
    private const string OperationWithLogisticsJson = """
        {
          "version": 1,
          "id": "normandy-logistics-test",
          "title": "Normandy Logistics Test",
          "titleKey": "online.op.normandy_breakout.title",
          "briefingKey": "online.op.normandy_breakout.briefing",
          "theatre": "europe-1944",
          "missionDate": "1944-06-20",
          "utcStartHour": 9.5,
          "durationSeconds": 10800,
          "debriefSeconds": 60,
          "aoBounds": { "minLat": 48.6, "maxLat": 51.4, "minLon": -2.2, "maxLon": 1.6 },
          "weather": { "preset": "06-normandy-overlord-front", "semiDynamicSeed": 19440620, "evolving": true },
          "coalitions": [
            { "id": "allies", "displayName": "Allies", "initialTickets": 1000, "sectorGoal": 0 },
            { "id": "axis", "displayName": "Axis", "initialTickets": 1000, "sectorGoal": 0 }
          ],
          "airfields": [
            {
              "airfieldId": "alg-a1-saint-pierre-du-mont",
              "coalition": "allies",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "spitfire-mk9", "allowedLoadouts": ["", "1x500lb"], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "p38j", "allowedLoadouts": [""], "maxStock": 4, "replenishSeconds": 100 }
              ]
            },
            {
              "airfieldId": "gb-raf-odiham",
              "coalition": "allies",
              "tier": "strategic",
              "spawnModes": ["apron", "runway", "air_gate"],
              "airSpawnGate": { "lat": 50.25, "lon": -0.75, "altitudeM": 5000.0, "headingDeg": 170.0, "speedMs": 105.0 },
              "planeset": [
                { "aircraftId": "b17g", "allowedLoadouts": [""], "maxStock": 4, "replenishSeconds": 600 },
                { "aircraftId": "c47", "allowedLoadouts": ["", "supply-cargo", "paratroop-stick"], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "caen-carpiquet",
              "coalition": "axis",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "bf109-g6", "allowedLoadouts": [""], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "ju87d", "allowedLoadouts": [""], "maxStock": 4, "replenishSeconds": 100 }
              ]
            },
            {
              "airfieldId": "fr-les-mureaux-airfield",
              "coalition": "axis",
              "tier": "strategic",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "fw190-a8", "allowedLoadouts": [""], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "ju52-3m", "allowedLoadouts": ["", "10xsc50", "supply-cargo", "paratroop-stick"], "maxStock": -1, "replenishSeconds": 0 }
              ]
            }
          ],
          "sectors": [
            { "id": "southern-england", "name": "Southern England", "owner": "allies", "contested": false, "lat": 51.05, "lon": -0.90, "radiusKm": 45.0, "airfieldIds": ["gb-raf-odiham"] },
            { "id": "normandy-beachhead", "name": "Normandy Beachhead", "owner": "allies", "contested": true, "lat": 49.36, "lon": -0.82, "radiusKm": 32.0, "airfieldIds": ["alg-a1-saint-pierre-du-mont"] },
            { "id": "caen-sector", "name": "Caen Sector", "owner": "axis", "contested": true, "lat": 49.17, "lon": -0.40, "radiusKm": 28.0, "airfieldIds": ["caen-carpiquet"] },
            { "id": "saint-lo-sector", "name": "Saint-Lo Sector", "owner": "axis", "contested": true, "lat": 49.11, "lon": -1.09, "radiusKm": 28.0, "airfieldIds": [] },
            { "id": "seine-rear", "name": "Seine Rear", "owner": "axis", "contested": false, "lat": 49.05, "lon": 1.45, "radiusKm": 48.0, "airfieldIds": ["fr-les-mureaux-airfield"] }
          ],
          "staticTargets": [
            { "id": "allied-depot", "name": "Mulberry Depot", "kind": "strategic_facility", "coalition": "allies", "facilityId": 2001, "aaaSiteId": 0, "lat": 49.35, "lon": -0.62, "ticketValue": 100, "sectorId": "normandy-beachhead" },
            { "id": "allied-bridge", "name": "Orne Canal Bridge", "kind": "bridge", "coalition": "allies", "facilityId": 0, "aaaSiteId": 0, "lat": 49.24, "lon": -0.27, "ticketValue": 80, "sectorId": "normandy-beachhead" },
            { "id": "allied-ewr", "name": "Omaha Radar", "kind": "aaa_radar", "coalition": "allies", "facilityId": 0, "aaaSiteId": 1012, "lat": 49.37, "lon": -0.87, "ticketValue": 80, "sectorId": "normandy-beachhead", "airfieldId": "alg-a1-saint-pierre-du-mont" },
            { "id": "axis-railyard", "name": "Evreux Rail Yard", "kind": "rail_yard", "coalition": "axis", "facilityId": 2002, "aaaSiteId": 0, "lat": 49.02, "lon": 1.15, "ticketValue": 120, "sectorId": "seine-rear" },
            { "id": "axis-bridge", "name": "Caen Orne Bridge", "kind": "bridge", "coalition": "axis", "facilityId": 0, "aaaSiteId": 0, "lat": 49.18, "lon": -0.35, "ticketValue": 90, "sectorId": "caen-sector" }
          ],
          "logisticsLinks": [
            {
              "id": "allies-channel-sea",
              "coalition": "allies",
              "corridorKind": "sea",
              "sourceTargetId": "allied-depot",
              "targetAirfieldIds": ["alg-a1-saint-pierre-du-mont"],
              "bridgeTargetId": "allied-bridge",
              "railCuttable": false,
              "nominalRatePerMinute": 4.0,
              "repairSeconds": 300
            },
            {
              "id": "axis-evreux-rail",
              "coalition": "axis",
              "corridorKind": "rail",
              "sourceTargetId": "axis-railyard",
              "targetAirfieldIds": ["caen-carpiquet"],
              "bridgeTargetId": "axis-bridge",
              "railCuttable": true,
              "nominalRatePerMinute": 5.0,
              "repairSeconds": 360
            }
          ]
        }
        """;

    private static OperationDefinition ParseOp() => OperationDefinition.Parse(OperationWithLogisticsJson);

    private static Dictionary<string, StoreDefinition> LoadStoreCatalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    [Fact]
    public void TransportStoresAndLoadouts_CoupleMassWithZeroDrag_AndSuppressExplosiveDetonations()
    {
        Dictionary<string, StoreDefinition> catalogue = LoadStoreCatalogue();
        Assert.Equal(StoreKind.Cargo, catalogue["supply-crate-500kg"].Kind);
        Assert.Equal(StoreKind.Paratroop, catalogue["paratroop-stick"].Kind);
        Assert.Equal(0.0, catalogue["supply-crate-500kg"].ExplosiveMassKg);
        Assert.Equal(0.0, catalogue["paratroop-stick"].ExplosiveMassKg);

        // Verify both c47 and ju52-3m loadouts exist with exact IDs and ju52-3m preserves 10xsc50.
        LoadoutDefinition[] c47Loadouts = LoadoutLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", "c47"));
        LoadoutDefinition[] ju52Loadouts = LoadoutLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", "ju52-3m"));
        Assert.Contains(ju52Loadouts, l => l.Name == "10xsc50");

        foreach (LoadoutDefinition[] set in new[] { c47Loadouts, ju52Loadouts })
        {
            LoadoutDefinition cargo = Assert.Single(set, l => l.Name == "supply-cargo");
            LoadoutDefinition para = Assert.Single(set, l => l.Name == "paratroop-stick");

            var cargoSys = new StoreSystem(cargo, catalogue);
            Assert.Equal(2000.0, cargoSys.AttachedMassKg, 3);
            Assert.Equal(0.0, cargoSys.AttachedDragArea, 6);
            Assert.Equal(Vec3.Zero, cargoSys.AttachedGravityMomentBody());
            Assert.True(cargoSys.HasCargoStores);

            var paraSys = new StoreSystem(para, catalogue);
            // Verify Ju 52/3m vertical bomb-bay interlock does NOT block cabin-door paratroop release.
            paraSys.ConfigureBombBay(hasBay: true);
            paraSys.SetBayOpenFraction(0.0);
            Assert.True(paraSys.IsBayInterlockActive);
            Assert.Equal(1680.0, paraSys.AttachedMassKg, 3);
            Assert.Equal(0.0, paraSys.AttachedDragArea, 6);
            Assert.Equal(Vec3.Zero, paraSys.AttachedGravityMomentBody());
            Assert.True(paraSys.HasParatroopStores);

            var target = new DamageTarget
            {
                Position = new Vec3(0.0, 0.0, 0.0),
                Radius = 15.0,
                MaxHealth = 100.0,
                Health = 100.0,
                Static = true,
            };
            paraSys.AddTarget(target);

            Quat level = Quat.FromHeading(0.0);
            Vec3 pos = new(0.0, 0.0, 400.0);
            Vec3 vel = new(55.0, 0.0, 0.0);

            // Trigger train release of paratroop stick; mass drops, StoreReleaseEvent fires, zero DetonationEvents ever.
            paraSys.Step(release: true, jettison: false, level, pos, vel, FlatGround.Instance, 0.05);
            Assert.Equal(1, paraSys.ReleaseEventCount);
            Assert.Equal(StoreKind.Paratroop, paraSys.ReleaseEventAt(0).Kind);
            Assert.Equal("paratroop-stick", paraSys.ReleaseEventAt(0).StoreId);
            Assert.Equal(1560.0, paraSys.AttachedMassKg, 3);

            int totalDetonations = paraSys.DetonationCount;
            int totalImpactFx = paraSys.ImpactFxCount;
            for (int tick = 0; tick < 600; tick++)
            {
                paraSys.Step(release: false, jettison: false, level, pos, vel, FlatGround.Instance, 0.05);
                totalDetonations += paraSys.DetonationCount;
                totalImpactFx += paraSys.ImpactFxCount;
            }

            Assert.Equal(14, paraSys.TotalReleasedParatroops);
            Assert.Equal(0.0, paraSys.AttachedMassKg, 6);
            Assert.Equal(0, totalDetonations);
            Assert.Equal(0, totalImpactFx);
            Assert.Equal(100.0, target.Health, 6);
        }
    }

    [Fact]
    public void OperationDefinition_ParsesExplicitLinks_AutoSynthesizesWhenOmitted_AndRejectsInvalidLinks()
    {
        OperationDefinition op = ParseOp();
        Assert.NotNull(op.LogisticsLinks);
        Assert.Equal(2, op.LogisticsLinks!.Count);
        Assert.Equal(LogisticsCorridorKind.Sea, op.LogisticsLinks[0].CorridorKind);
        Assert.Equal(LogisticsCorridorKind.Rail, op.LogisticsLinks[1].CorridorKind);
        Assert.True(op.LogisticsLinks[1].RailCuttable);

        // Omitting logisticsLinks auto-synthesizes sensible links per coalition.
        int linksIdx = OperationWithLogisticsJson.IndexOf(",\n  \"logisticsLinks\"", StringComparison.Ordinal);
        string legacyJson = OperationWithLogisticsJson.Substring(0, linksIdx) + "\n}";
        OperationDefinition legacy = OperationDefinition.Parse(legacyJson);
        Assert.NotNull(legacy.LogisticsLinks);
        Assert.Equal(2, legacy.LogisticsLinks!.Count);
        Assert.Contains(legacy.LogisticsLinks, l => l.Coalition == "allies" && l.TargetAirfieldIds.Length >= 1);
        Assert.Contains(legacy.LogisticsLinks, l => l.Coalition == "axis" && l.TargetAirfieldIds.Length >= 1);

        // Invalid variants rejected cleanly.
        string[] invalidMutations =
        {
            OperationWithLogisticsJson.Replace("\"corridorKind\": \"sea\"", "\"corridorKind\": \"teleport\""),
            OperationWithLogisticsJson.Replace("\"sourceTargetId\": \"allied-depot\"", "\"sourceTargetId\": \"ghost-depot\""),
            OperationWithLogisticsJson.Replace("\"bridgeTargetId\": \"allied-bridge\"", "\"bridgeTargetId\": \"ghost-bridge\""),
            OperationWithLogisticsJson.Replace("\"targetAirfieldIds\": [\"alg-a1-saint-pierre-du-mont\"]", "\"targetAirfieldIds\": [\"caen-carpiquet\"]"),
            OperationWithLogisticsJson.Replace("\"nominalRatePerMinute\": 4.0", "\"nominalRatePerMinute\": 0.0"),
            OperationWithLogisticsJson.Replace("\"repairSeconds\": 300", "\"repairSeconds\": 30"),
            OperationWithLogisticsJson.Replace("\"id\": \"axis-evreux-rail\"", "\"id\": \"allies-channel-sea\""),
        };
        foreach (string bad in invalidMutations)
        {
            Assert.False(OperationDefinition.TryParse(bad, out _, out string err), $"Expected rejection for: {err}");
            Assert.NotEmpty(err);
        }
    }

    [Fact]
    public void LogisticsModel_CouplesDepotBridgeRailConvoyPadClosureRearFloorAndScarceReplenishment()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op);
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);
        CoalitionPlaneset planeset = director.Planeset;

        // 1. Depot health scales link throughput proportionally.
        Assert.True(logistics.SetFacilityHealth("allied-depot", 0.5));
        logistics.Tick(0.0, planeset, director);
        Assert.Equal(0.5, logistics.Links[0].Throughput01, 4);
        Assert.Equal(2.0, logistics.Links[0].EffectiveRatePerMinute, 4);
        Assert.Equal(LogisticsLinkStatus.DepotDamaged, logistics.Links[0].Status);

        // 2. Bridge collapse stalls link completely until repairSeconds elapses.
        Assert.Equal(1, logistics.NotifyBridgeCut("allied-bridge", collapsedSpanMask: 0b101UL));
        logistics.Tick(0.0, planeset, director);
        Assert.Equal(0.0, logistics.Links[0].Throughput01, 6);
        Assert.Equal(LogisticsLinkStatus.BridgeCut, logistics.Links[0].Status);
        Assert.Equal(0.0, logistics.Airfields[0].IncomingSupplyRatePerMin, 6);

        // Consume one scarce p38j (maxStock=4, replenish=100s) and verify bridge cut stalls replenishment.
        director.RegisterPeer(1, "Alpha", "id-1");
        Assert.True(director.SelectCoalition(1, "allies", out _, out _));
        Assert.Equal(SortieRejectReason.None, planeset.ValidateSortie(1, "alg-a1-saint-pierre-du-mont", SpawnKind.RunwayThreshold, "p38j", "", out _, out int p38Slot));
        Assert.True(planeset.TryConsumeStock(p38Slot));
        Assert.True(planeset.TryGetAvailableStock("alg-a1-saint-pierre-du-mont", "p38j", out int availAfterTake));
        Assert.Equal(3, availAfterTake);

        // Workhorse spitfire-mk9 (maxStock=-1) remains unlimited even with supply cut & damaged strip!
        Assert.True(logistics.ApplyAirfieldDamage("alg-a1-saint-pierre-du-mont", 80.0, planeset));
        Assert.Equal(20.0, logistics.Airfields[0].ReadinessPercent, 3);
        Assert.True(logistics.Airfields[0].ClosedPadCount >= 1);
        Assert.Equal(logistics.Airfields[0].ClosedPadCount, planeset.GetAirfieldClosedPadCount(0));
        Assert.Equal(SortieRejectReason.None, planeset.ValidateSortie(1, "alg-a1-saint-pierre-du-mont", SpawnKind.RunwayThreshold, "spitfire-mk9", "", out _, out int spitSlot));
        Assert.True(planeset.TryConsumeStock(spitSlot));

        // 150 s while bridge cut -> scarce plane did NOT replenish (0 supply).
        for (int i = 0; i < 150; i++) { logistics.Tick(1.0, planeset, director); planeset.Tick(1.0); }
        Assert.True(planeset.TryGetAvailableStock("alg-a1-saint-pierre-du-mont", "p38j", out int availWhileCut));
        Assert.Equal(3, availWhileCut);

        // Finish remaining 150 s of 300 s repair timer -> bridge reopens!
        for (int i = 0; i < 151; i++) { logistics.Tick(1.0, planeset, director); }
        Assert.Equal(LogisticsCutKind.None, logistics.Links[0].CutKind);
        Assert.True(logistics.Links[0].Throughput01 > 0.49);

        // 3. Rail cut stalls rail-cuttable Axis link until repaired.
        Assert.Equal(1, logistics.NotifyRailCut("axis-evreux-rail"));
        logistics.Tick(0.0, planeset, director);
        Assert.Equal(LogisticsLinkStatus.RailCut, logistics.Links[1].Status);
        Assert.Equal(0.0, logistics.Links[1].Throughput01, 6);
        logistics.Tick(360.0, planeset, director);
        Assert.Equal(LogisticsCutKind.None, logistics.Links[1].CutKind);
        Assert.Equal(1.0, logistics.Links[1].Throughput01, 4);

        // 4. Surviving convoy delivery accelerates repair, reopens pads (>=30%), and adds scarce plane!
        Assert.True(logistics.Airfields[0].ReadinessPercent < 30.0);
        ConvoyDeliveryResult conv = logistics.CreditConvoyDelivery("allies", "alg-a1-saint-pierre-du-mont", 15.0, 1, planeset);
        Assert.True(conv.Succeeded);
        Assert.True(conv.ReadinessAfter >= 30.0);
        Assert.True(conv.PadsReopened >= 1);
        Assert.Equal(0, logistics.Airfields[0].ClosedPadCount);
        Assert.Equal(1, conv.ScarcePlanesReplenished);
        Assert.True(planeset.TryGetAvailableStock("alg-a1-saint-pierre-du-mont", "p38j", out int availAfterConvoy));
        Assert.Equal(4, availAfterConvoy);

        // 5. Rear strategic airfield (gb-raf-odiham) guarantees >= 50% readiness floor and 0 closed pads.
        Assert.True(logistics.ApplyAirfieldDamage("gb-raf-odiham", 95.0, planeset));
        Assert.Equal(50.0, logistics.Airfields[1].ReadinessPercent, 3);
        Assert.Equal(0, logistics.Airfields[1].ClosedPadCount);
        Assert.True(planeset.IsAirfieldOperational(1));

        // 6. Director bridge destruction auto-cuts link once and does not re-cut after engineers finish repair.
        Assert.True(director.ApplyStaticTargetHealth("axis-bridge", 0.0));
        logistics.Tick(0.0, planeset, director);
        Assert.Equal(LogisticsLinkStatus.BridgeCut, logistics.Links[1].Status);
        logistics.Tick(360.0, planeset, director);
        Assert.Equal(LogisticsCutKind.None, logistics.Links[1].CutKind);
        logistics.Tick(1.0, planeset, director);
        Assert.Equal(LogisticsCutKind.None, logistics.Links[1].CutKind);
    }

    [Fact]
    public void TransportModel_ResupplyRestoresReadinessPadsEwrAndScarceStock_AndRejectsInvalidSorties()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op);
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);
        var transport = new OnlineTransportModel();
        CoalitionPlaneset planeset = director.Planeset;

        Assert.True(OnlineTransportModel.IsTransportAircraft("c47"));
        Assert.True(OnlineTransportModel.IsTransportAircraft("ju52-3m"));
        Assert.False(OnlineTransportModel.IsTransportAircraft("spitfire-mk9"));
        Assert.True(OnlineTransportModel.IsCargoLoadout("supply-cargo"));
        Assert.True(OnlineTransportModel.IsParatroopLoadout("paratroop-stick"));

        director.RegisterPeer(10, "Skytrain1", "id-10");
        Assert.True(director.SelectCoalition(10, "allies", out _, out _));

        // Damage forward strip below 30% + damage EWR + drain scarce p38j pool from 4 -> 1.
        Assert.True(logistics.ApplyAirfieldDamage("alg-a1-saint-pierre-du-mont", 80.0, planeset, damageEwr: true));
        Assert.True(planeset.SetPlaneStock("alg-a1-saint-pierre-du-mont", "p38j", 1));
        Assert.Equal(20.0, logistics.Airfields[0].ReadinessPercent, 3);
        Assert.True(logistics.Airfields[0].ClosedPadCount >= 1);
        Assert.True(logistics.Airfields[0].EwrDamaged);

        // Reject invalid attempts cleanly.
        Assert.False(transport.TryCompleteAirfieldResupply("allies", "alg-a1-saint-pierre-du-mont", "spitfire-mk9", "supply-cargo", true, logistics, planeset, director, out AirfieldResupplyResult r1));
        Assert.Equal(TransportResupplyRejectReason.NotTransportAircraft, r1.RejectReason);
        Assert.False(transport.TryCompleteAirfieldResupply("allies", "alg-a1-saint-pierre-du-mont", "c47", "paratroop-stick", true, logistics, planeset, director, out AirfieldResupplyResult r2));
        Assert.Equal(TransportResupplyRejectReason.NotCargoLoadout, r2.RejectReason);
        Assert.False(transport.TryCompleteAirfieldResupply("allies", "alg-a1-saint-pierre-du-mont", "c47", "supply-cargo", false, logistics, planeset, director, out AirfieldResupplyResult r3));
        Assert.Equal(TransportResupplyRejectReason.LandingNotVerified, r3.RejectReason);
        Assert.False(transport.TryCompleteAirfieldResupply("allies", "caen-carpiquet", "c47", "supply-cargo", true, logistics, planeset, director, out AirfieldResupplyResult r4));
        Assert.Equal(TransportResupplyRejectReason.WrongCoalition, r4.RejectReason);

        // Valid C-47 resupply landing -> +25% readiness (20 -> 45%), reopens pads, repairs EWR, +2 scarce p38j (1 -> 3), awards score!
        Assert.True(transport.TryCompleteAirfieldResupply(
            "allies", "alg-a1-saint-pierre-du-mont", "c47", "supply-cargo", true,
            logistics, planeset, director, out AirfieldResupplyResult ok, peerId: 10));
        Assert.True(ok.Succeeded);
        Assert.Equal(20.0, ok.ReadinessBefore, 3);
        Assert.Equal(45.0, ok.ReadinessAfter, 3);
        Assert.True(ok.PadsReopened >= 1);
        Assert.True(ok.EwrRepaired);
        Assert.Equal(2, ok.ScarcePlanesReplenished);
        Assert.Equal(OnlineTransportModel.ResupplyPilotScorePoints, ok.ScoreAwarded);
        Assert.Equal(0, logistics.Airfields[0].ClosedPadCount);
        Assert.False(logistics.Airfields[0].EwrDamaged);
        Assert.True(planeset.TryGetAvailableStock("alg-a1-saint-pierre-du-mont", "p38j", out int p38After));
        Assert.Equal(3, p38After);
        Assert.True(planeset.TryGetAvailableStock("alg-a1-saint-pierre-du-mont", "spitfire-mk9", out int spitAfter));
        Assert.Equal(-1, spitAfter);
        Assert.True(director.Scoreboard.TryGetPeerStats(10, out OnlinePeerStats stats));
        Assert.Equal(OnlineTransportModel.ResupplyPilotScorePoints, stats.Score);

        // Ju 52/3m Axis cargo resupply works identically for Axis airfields.
        Assert.True(logistics.ApplyAirfieldDamage("caen-carpiquet", 40.0, planeset));
        Assert.True(planeset.SetPlaneStock("caen-carpiquet", "ju87d", 1));
        Assert.True(transport.TryCompleteAirfieldResupply(
            "axis", "caen-carpiquet", "ju52-3m", "supply-cargo", true,
            logistics, planeset, director, out AirfieldResupplyResult ju52Res));
        Assert.True(ju52Res.Succeeded);
        Assert.Equal(85.0, ju52Res.ReadinessAfter, 3);
        Assert.Equal(2, ju52Res.ScarcePlanesReplenished);
    }

    [Fact]
    public void ParatroopDrop_ValidatesEnvelopeAndGarrison_FlipsSectorAndCapturesAirfieldOnTouchdown()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op);
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);
        var transport = new OnlineTransportModel(chuteDescentSeconds: 25.0, stickCaptureShiftPercent: 40.0);

        director.RegisterPeer(21, "ScreamingEagle", "id-21");
        Assert.True(director.SelectCoalition(21, "allies", out _, out _));

        const double caenLat = 49.17;
        const double caenLon = -0.40;
        double validIas = 220.0 / 3.6;

        // Garrison starts at 100% -> rejected with GarrisonTooStrong.
        Assert.False(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", caenLat, caenLon, 400.0, validIas, director, logistics, out ParatroopDropResult rejGar));
        Assert.Equal(ParatroopDropRejectReason.GarrisonTooStrong, rejGar.RejectReason);

        // Soften Caen garrison to 35% (boundary allowed).
        Assert.True(director.SetSectorGarrisonStrength("caen-sector", 35.0));

        // Reject altitude < 180 m, > 900 m, IAS > 240 km/h, friendly sector, outside sector.
        Assert.False(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", caenLat, caenLon, 170.0, validIas, director, logistics, out ParatroopDropResult rLow));
        Assert.Equal(ParatroopDropRejectReason.AltitudeTooLow, rLow.RejectReason);
        Assert.False(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", caenLat, caenLon, 950.0, validIas, director, logistics, out ParatroopDropResult rHigh));
        Assert.Equal(ParatroopDropRejectReason.AltitudeTooHigh, rHigh.RejectReason);
        Assert.False(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", caenLat, caenLon, 400.0, 250.0 / 3.6, director, logistics, out ParatroopDropResult rFast));
        Assert.Equal(ParatroopDropRejectReason.AirspeedTooHigh, rFast.RejectReason);
        Assert.False(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", 49.36, -0.82, 400.0, validIas, director, logistics, out ParatroopDropResult rFriend));
        Assert.Equal(ParatroopDropRejectReason.FriendlySector, rFriend.RejectReason);
        Assert.False(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", 40.0, 10.0, 400.0, validIas, director, logistics, out ParatroopDropResult rOut));
        Assert.Equal(ParatroopDropRejectReason.OutsideSector, rOut.RejectReason);

        // Drop 3 sticks (3 x 40% = 120% >= 100%) to flip caen-sector and capture caen-carpiquet!
        for (int stick = 0; stick < 3; stick++)
        {
            Assert.True(transport.TryDropParatroops(21, "allies", "c47", "paratroop-stick", caenLat, caenLon, 350.0, validIas, director, logistics, out ParatroopDropResult drop));
            Assert.True(drop.Accepted);
            Assert.Equal("caen-sector", drop.SectorId);
            Assert.Equal(25.0, drop.DescentRemainingSeconds, 3);
        }

        Assert.Equal(3, transport.GetActiveChuteCount("caen-sector"));

        // After 24 s still descending (not landed yet).
        transport.Tick(24.0, director, logistics);
        Assert.Equal(3, transport.GetActiveChuteCount("caen-sector"));
        Assert.Equal("axis", director.Sectors[director.FindSectorIndex("caen-sector")].OwnerCoalitionId);

        // After +1.5 s all 3 sticks touch down -> Caen flips to Allies & caen-carpiquet flips to Allies!
        transport.Tick(1.5, director, logistics);
        Assert.Equal(0, transport.GetActiveChuteCount("caen-sector"));
        Assert.Equal(3, transport.TouchdownEventCount);
        Assert.Equal("allies", director.Sectors[director.FindSectorIndex("caen-sector")].OwnerCoalitionId);
        Assert.Equal("allies", director.Planeset.GetAirfieldCoalitionId(op.FindAirfieldIndex("caen-carpiquet")));
        Assert.Equal(1, transport.TotalSectorsCapturedByParatroops);

        var events = new ParatroopTouchdownEvent[4];
        int drained = transport.DrainTouchdownEvents(events);
        Assert.Equal(3, drained);
        Assert.True(events[2].SectorFlipped);
        Assert.Equal(1, events[2].FlippedAirfieldCount);

        // Verify Ready Room briefing reflects captured airfield ownership immediately!
        OnlineBriefingPacket briefing = director.BuildBriefingPacket();
        OnlineBriefingAirfield carpiquet = Assert.Single(briefing.Airfields, a => a.AirfieldId == "caen-carpiquet");
        Assert.Equal("allies", carpiquet.Coalition);
    }

    [Fact]
    public void DynamicCycleAdvance_CapsAdjacentShift_GrantsRetreatingElasticity_AndAdvancesDateAcrossRollovers()
    {
        // ISO date rollover checks (month, leap Feb 29, year).
        Assert.Equal(new MissionDate(1944, 7, 1), OnlineMissionDirector.AddDays(new MissionDate(1944, 6, 30), 1));
        Assert.Equal(new MissionDate(1944, 2, 29), OnlineMissionDirector.AddDays(new MissionDate(1944, 2, 28), 1));
        Assert.Equal(new MissionDate(1944, 3, 1), OnlineMissionDirector.AddDays(new MissionDate(1944, 2, 29), 1));
        Assert.Equal(new MissionDate(1945, 1, 1), OnlineMissionDirector.AddDays(new MissionDate(1944, 12, 31), 1));

        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op) { CampaignMode = OnlineCampaignMode.Dynamic };
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);

        // Allies win cycle 1 by draining Axis tickets; soften caen-sector so it is the top contested adjacent candidate.
        director.SetSectorGarrisonStrength("caen-sector", 20.0);
        director.DrainCoalitionTickets(1, 1000.0);
        Assert.True(director.InDebrief);
        Assert.Equal("allies", director.WinnerCoalitionId);

        DynamicCycleAdvanceResult res = director.AdvanceDynamicCycle(maxSectorShiftsPerCycle: 1);
        Assert.Equal(2, res.CycleNumber);
        Assert.Equal(new MissionDate(1944, 6, 21), res.NewMissionDate);
        Assert.Equal("allies", res.WinnerCoalitionId);
        Assert.Single(res.ShiftedSectorIds);
        Assert.Equal("caen-sector", res.ShiftedSectorIds[0]);
        Assert.Equal(1, res.FlippedAirfieldCount);
        Assert.Equal("axis", res.RetreatingCoalitionId);
        Assert.True(res.RetreatingSupplyElasticity >= 1.15);

        // Non-adjacent rear sector (seine-rear) and second contested sector (saint-lo-sector) were NOT shifted.
        Assert.Equal("axis", director.Sectors[director.FindSectorIndex("saint-lo-sector")].OwnerCoalitionId);
        Assert.Equal("axis", director.Sectors[director.FindSectorIndex("seine-rear")].OwnerCoalitionId);

        // Retreating coalition elasticity feeds straight into logistics throughput!
        logistics.Tick(0.0, director.Planeset, director);
        Assert.True(logistics.GetCoalitionSupplyElasticity(1) >= 1.15);
        Assert.True(logistics.Links[1].EffectiveRatePerMinute > logistics.Links[1].NominalRatePerMinute);
        Assert.Equal("1944-06-21", director.BuildBriefingPacket().MissionDate);
    }

    [Fact]
    public void CampaignStore_RoundTrips_RecoversCrashTruncatedWal_SupportsMigration_AndBackgroundEnqueueUnderHalfMs()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"iron-skies-p3-test-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        string dbPath = Path.Combine(tempDir, "campaign.db");
        try
        {
            OperationDefinition op = ParseOp();
            var director = new OnlineMissionDirector(op) { CampaignMode = OnlineCampaignMode.Dynamic };
            var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);

            // Mutate every persisted category: sector owner/garrison, airfield owner/readiness/pads/stock, target masks, link cut, cycle+date.
            director.CaptureSector("caen-sector", "allies", out _);
            director.SetSectorGarrisonStrength("saint-lo-sector", 22.5);
            director.Planeset.SetPlaneStock("alg-a1-saint-pierre-du-mont", "p38j", 2, 42.5);
            logistics.ApplyAirfieldDamage("alg-a1-saint-pierre-du-mont", 75.0, director.Planeset, damageEwr: true);
            logistics.SetTargetDamageMasks("allied-depot", 0b1101UL, 0UL, false, 0.0);
            logistics.NotifyBridgeCut("axis-bridge", 0b11UL);
            logistics.SetFacilityHealth("allied-ewr", 0.35);
            director.DrainCoalitionTickets(1, 250.0);
            director.AdvanceDynamicCycle(maxSectorShiftsPerCycle: 0); // cycle 2, 1944-06-21

            OnlineCampaignSnapshot original = OnlineCampaignStore.CaptureSnapshot(director, logistics);
            using (var store = new OnlineCampaignStore(dbPath, startBackgroundWriter: true))
            {
                // Benchmark enqueue latency on main thread (must be <= 0.5 ms after warm-up).
                store.EnqueueCheckpoint(original);
                Assert.True(store.WaitForIdle(5000));

                var sw = Stopwatch.StartNew();
                const int iterations = 20;
                for (int i = 0; i < iterations; i++) store.EnqueueCheckpoint(original);
                sw.Stop();
                double avgMs = sw.Elapsed.TotalMilliseconds / iterations;
                Assert.True(avgMs <= 0.5, $"Expected EnqueueCheckpoint <= 0.5 ms, measured {avgMs:F4} ms.");

                Assert.True(store.WaitForIdle(5000));
                Assert.Null(store.LastBackgroundError);
                Assert.True(store.CompletedBackgroundWrites >= 1);

                // Append valid WAL deltas (sector, target, airfield, link) then simulate power-loss crash garbage at the tail!
                store.AppendWalSectorDeltaSync(new CampaignSectorRecord("saint-lo-sector", "allies", 88.0, 30.0, true));
                store.AppendWalTargetDeltaSync(new CampaignTargetRecord("axis-railyard", 0.65, false, 0b1010UL, 0UL, true, 0.0));
                store.AppendWalAirfieldDeltaSync(new CampaignAirfieldRecord(
                    "caen-carpiquet", "allies", 45.0, 2, true,
                    new[] { new CampaignPlaneStockRecord("bf109-g6", -1, 0.0), new CampaignPlaneStockRecord("ju87d", 2, 10.0) }));
                store.AppendWalLinkDeltaSync(new CampaignLogisticsLinkRecord("axis-evreux-rail", LogisticsCutKind.BridgeCut, 240.0, 0.0, 0.65));
                using (var corruptFs = new FileStream(store.WalPath, FileMode.Append, FileAccess.Write, FileShare.None))
                {
                    corruptFs.Write(new byte[] { 0x43, 0x57, 0x41, 0x4C, 0x01, 0x00, 0x02, 0x99, 0x00, 0x00, 0x00, 0xDE, 0xAD });
                }

                store.FlushAndDispose();
            }

            // Simulate clean server restart reading from disk & recovering from truncated WAL tail.
            using (var restartStore = new OnlineCampaignStore(dbPath, startBackgroundWriter: false))
            {
                Assert.True(restartStore.TryLoad(out OnlineCampaignSnapshot? restored, out OnlineCampaignLoadReport report));
                Assert.NotNull(restored);
                Assert.True(report.LoadedSnapshot);
                Assert.Equal(OnlineCampaignStore.CurrentSchemaVersion, report.SchemaVersionRead);
                Assert.Equal(4, report.WalFramesApplied);
                Assert.True(report.RecoveredFromCorruptWal);
                Assert.Equal(13, report.TruncatedWalTailBytes);

                var freshDirector = new OnlineMissionDirector(op);
                var freshLogistics = new OnlineLogisticsModel(op, freshDirector.SpawnSlots);
                Assert.True(OnlineCampaignStore.ApplySnapshot(restored!, freshDirector, freshLogistics));
                freshLogistics.Tick(0.0, freshDirector.Planeset, freshDirector);

                Assert.Equal(OnlineCampaignMode.Dynamic, freshDirector.CampaignMode);
                Assert.Equal(2, freshDirector.CycleNumber);
                Assert.Equal(new MissionDate(1944, 6, 21), freshDirector.CurrentMissionDate);
                Assert.Equal("allies", freshDirector.Sectors[freshDirector.FindSectorIndex("caen-sector")].OwnerCoalitionId);
                Assert.Equal("allies", freshDirector.Sectors[freshDirector.FindSectorIndex("saint-lo-sector")].OwnerCoalitionId);
                Assert.Equal(88.0, freshDirector.Sectors[freshDirector.FindSectorIndex("saint-lo-sector")].CaptureProgress, 3);
                Assert.Equal("allies", freshDirector.Planeset.GetAirfieldCoalitionId(op.FindAirfieldIndex("caen-carpiquet")));
                Assert.Equal(25.0, freshLogistics.Airfields[0].ReadinessPercent, 3);
                Assert.True(freshLogistics.Airfields[0].ClosedPadCount >= 1);
                Assert.True(freshLogistics.Airfields[0].EwrDamaged);
                // Restored WAL AirfieldUpdate with readiness 45% + 2 damaged pads survives ApplySnapshot + Tick(0/1) until resupplied!
                int carpIdx = op.FindAirfieldIndex("caen-carpiquet");
                Assert.Equal(45.0, freshLogistics.Airfields[carpIdx].ReadinessPercent, 3);
                Assert.Equal(2, freshLogistics.Airfields[carpIdx].ClosedPadCount);
                Assert.Equal(2, freshDirector.Planeset.GetAirfieldClosedPadCount(carpIdx));
                Assert.True(freshLogistics.Airfields[carpIdx].EwrDamaged);
                freshLogistics.Tick(1.0, freshDirector.Planeset, freshDirector);
                Assert.Equal(2, freshLogistics.Airfields[carpIdx].ClosedPadCount);
                Assert.Equal(2, freshDirector.Planeset.GetAirfieldClosedPadCount(carpIdx));
                var resupplyTransport = new OnlineTransportModel();
                Assert.True(resupplyTransport.TryCompleteAirfieldResupply(
                    "allies", "caen-carpiquet", "c47", "supply-cargo", true,
                    freshLogistics, freshDirector.Planeset, freshDirector, out AirfieldResupplyResult carpResupply));
                Assert.Equal(2, carpResupply.PadsReopened);
                Assert.Equal(0, freshLogistics.Airfields[carpIdx].ClosedPadCount);
                Assert.True(freshDirector.Planeset.TryGetAvailableStock("alg-a1-saint-pierre-du-mont", "p38j", out int restoredP38));
                Assert.Equal(2, restoredP38);
                Assert.Equal(0b1101UL, freshLogistics.Targets[op.FindStaticTargetIndex("allied-depot")].FacilityComponentMask);
                Assert.Equal(0b1010UL, freshLogistics.Targets[op.FindStaticTargetIndex("axis-railyard")].FacilityComponentMask);
                Assert.True(freshLogistics.Targets[op.FindStaticTargetIndex("axis-railyard")].RailCut);
                Assert.Equal(0b11UL, freshLogistics.Targets[op.FindStaticTargetIndex("axis-bridge")].BridgeSpanMask);
                Assert.Equal(0.35, freshLogistics.Targets[op.FindStaticTargetIndex("allied-ewr")].EwrRadarHealth, 4);
                Assert.Equal(LogisticsCutKind.BridgeCut, freshLogistics.Links[1].CutKind);
                Assert.Equal(239.0, freshLogistics.Links[1].RepairRemainingSeconds, 3);

                // Verify WAL was cleanly truncated on disk so a second reload sees zero corruption.
                Assert.True(restartStore.TryLoad(out _, out OnlineCampaignLoadReport secondReport));
                Assert.False(secondReport.RecoveredFromCorruptWal);
                Assert.Equal(0, secondReport.TruncatedWalTailBytes);
            }

            // Verify forward-migration hook for future/legacy schema version.
            string migPath = Path.Combine(tempDir, "migrated.db");
            var legacySnap = original with { SchemaVersion = 2 };
            using (var migStore = new OnlineCampaignStore(migPath, startBackgroundWriter: false))
            {
                migStore.SaveSnapshotSync(legacySnap);
                Assert.False(migStore.TryLoad(out _, out _)); // Rejected without migration hook.

                migStore.ForwardMigrationHook = (ver, _) => ver == 2 ? original : null;
                Assert.True(migStore.TryLoad(out OnlineCampaignSnapshot? migrated, out OnlineCampaignLoadReport migRep));
                Assert.NotNull(migrated);
                Assert.True(migRep.Migrated);
                Assert.Equal(OnlineCampaignStore.CurrentSchemaVersion, migrated!.SchemaVersion);
            }
        }
        finally
        {
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, recursive: true);
        }
    }

    [Fact]
    public void LogisticsNetProtocol_Type53_RoundTripsAndRejectsMalformedOrDosPayloads()
    {
        Assert.Equal((byte)53, OnlineLogisticsNetProtocol.TypeLogisticsState);
        Assert.True(OnlineLogisticsNetProtocol.IsLogisticsPacket(53));
        Assert.False(OnlineLogisticsNetProtocol.IsLogisticsPacket(52));

        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op) { CampaignMode = OnlineCampaignMode.Dynamic };
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);
        var transport = new OnlineTransportModel();

        logistics.ApplyAirfieldDamage("alg-a1-saint-pierre-du-mont", 75.0, director.Planeset);
        logistics.NotifyBridgeCut("axis-bridge");
        director.SetSectorGarrisonStrength("caen-sector", 25.0);
        Assert.True(transport.TryDropParatroops(1, "allies", "c47", "paratroop-stick", 49.17, -0.40, 400.0, 55.0, director, logistics, out _));

        OnlineLogisticsStatePacket packet = logistics.BuildLogisticsPacket(director, transport);
        byte[] wire = OnlineLogisticsNetProtocol.EncodeLogisticsState(packet);
        Assert.Equal((byte)53, wire[0]);
        Assert.True(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(wire, out OnlineLogisticsStatePacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(OnlineCampaignMode.Dynamic, decoded!.CampaignMode);
        Assert.Equal(1, decoded.CycleNumber);
        Assert.Equal("1944-06-20", decoded.MissionDate);
        Assert.Equal(packet.Airfields.Count, decoded.Airfields.Count);
        Assert.Equal(packet.Links.Count, decoded.Links.Count);
        Assert.Equal(packet.Sectors.Count, decoded.Sectors.Count);
        Assert.Equal(LogisticsLinkStatus.BridgeCut, decoded.Links[1].Status);
        Assert.Equal((byte)1, decoded.Sectors[director.FindSectorIndex("caen-sector")].ActiveChuteCount);
        Assert.True(decoded.Sectors[director.FindSectorIndex("caen-sector")].ParatroopDroppable);

        // Truncated, extra trailing byte, wrong packet ID, oversized buffer rejected.
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(wire.AsSpan(0, wire.Length - 1), out _));
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(wire.Concat(new byte[] { 0 }).ToArray(), out _));
        byte[] badType = wire.ToArray(); badType[0] = 52;
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(badType, out _));
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(new byte[OnlineLogisticsNetProtocol.MaxLogisticsPacketBytes + 1], out _));

        // Forged campaign mode, cycle 0, forged airfield count > MaxAirfields, NaN double, invalid UTF-8 rejected.
        byte[] badMode = wire.ToArray(); badMode[1] = 2;
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(badMode, out _));
        byte[] badCycle = wire.ToArray(); BinaryPrimitives.WriteInt32LittleEndian(badCycle.AsSpan(2, 4), 0);
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(badCycle, out _));

        byte[] badUtf8 = wire.ToArray(); badUtf8[8] = 0xFF;
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(badUtf8, out _));

        // Patch first airfield's SupplyRatePerMin to NaN.
        int dateLen = BinaryPrimitives.ReadUInt16LittleEndian(wire.AsSpan(6, 2));
        int af0Off = 6 + 2 + dateLen + 1;
        int af0IdLen = BinaryPrimitives.ReadUInt16LittleEndian(wire.AsSpan(af0Off, 2));
        int rateOff = af0Off + 2 + af0IdLen + 3;
        byte[] nanRate = wire.ToArray();
        BinaryPrimitives.WriteDoubleLittleEndian(nanRate.AsSpan(rateOff, 8), double.NaN);
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(nanRate, out _));

        // ClosedPadCount > TotalPadCount rejected.
        byte[] badPads = wire.ToArray();
        badPads[af0Off + 2 + af0IdLen + 1] = 9; // closed = 9 > total = 6
        Assert.False(OnlineLogisticsNetProtocol.TryDecodeLogisticsState(badPads, out _));
    }

    [Fact]
    public void SteadyStateTicks_LogisticsTransportDirectorAndStores_AllocateZeroBytesPerTick()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op) { CampaignMode = OnlineCampaignMode.Dynamic };
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);
        var transport = new OnlineTransportModel(chuteDescentSeconds: 100.0);

        logistics.NotifyBridgeCut("axis-bridge");
        logistics.NotifyConvoyLaunched("allies-channel-sea", 200.0);
        director.SetSectorGarrisonStrength("caen-sector", 20.0);
        Assert.True(transport.TryDropParatroops(1, "allies", "c47", "paratroop-stick", 49.17, -0.40, 400.0, 55.0, director, logistics, out _));

        // Warm up JIT before probing.
        for (int i = 0; i < 16; i++)
        {
            director.Tick(1.0 / 30.0);
            logistics.Tick(1.0 / 30.0, director.Planeset, director);
            transport.Tick(1.0 / 30.0, director, logistics);
        }

        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 60; i++)
            {
                director.Tick(1.0 / 30.0);
                logistics.Tick(1.0 / 30.0, director.Planeset, director);
                transport.Tick(1.0 / 30.0, director, logistics);
            }
        });
        Assert.Equal(0L, bytes);

        // Also verify StoreSystem.Step with paratroop load allocates strictly 0 B/tick.
        Dictionary<string, StoreDefinition> catalogue = LoadStoreCatalogue();
        LoadoutDefinition paraLoadout = LoadoutLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", "c47"))
            .First(l => l.Name == "paratroop-stick");
        var storeSys = new StoreSystem(paraLoadout, catalogue);
        Quat q = Quat.FromHeading(0.0);
        Vec3 pos = new(0.0, 0.0, 450.0);
        Vec3 vel = new(55.0, 0.0, 0.0);
        storeSys.Step(release: true, jettison: false, q, pos, vel, FlatGround.Instance, 1.0 / 60.0);
        long storeBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 60; i++)
                storeSys.Step(release: false, jettison: false, q, pos, vel, FlatGround.Instance, 1.0 / 60.0);
        });
        Assert.Equal(0L, storeBytes);
    }
}
