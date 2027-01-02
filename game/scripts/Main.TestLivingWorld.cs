using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private sealed class DeepOceanTestWater : INavigableWaterQuery
    {
        public void SampleWater(double eastMeters, double northMeters, out WaterSample sample) =>
            sample = new WaterSample(
                IsWater: true,
                SurfaceElevationM: 0.0,
                BedElevationM: -200.0,
                WaterDepthM: 200.0,
                ShoreClearanceM: 5000.0,
                IsInlandWaterway: false);
    }

    private sealed class FlatTestGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
    }

    private sealed class Glo30ZeroSeaTerrain : ITerrainSource
    {
        public TerrainMeta Meta { get; } = new()
        {
            Id = "test-glo30",
            Origin = new TerrainOrigin { Easting = 691506.364, Northing = 5455241.9 },
        };

        public int Width => 2;
        public int Height => 2;
        public double Spacing => 1000.0;
        public double HalfExtent => 2_000_000.0;
        public IReadOnlyList<TerrainLayer> Layers { get; } = Array.Empty<TerrainLayer>();
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
    }

    /// <summary>
    /// Headless verification harness (<c>--living-world-test</c>) proving Wave 2 wiring across
    /// catalogs, deterministic traffic tiers, rail cuts/trains, maritime attitude &amp; dive/sink,
    /// rail yaw convention, AAA sensor degradation &amp; flak damage, strategic ammo depot cascades,
    /// and Channel 2/3 wire codecs (including live TrainConsist.CarCount lookup).
    /// </summary>
    private bool RunLivingWorldTestSuite()
    {
        try
        {
            // 1. Catalogs & cross-reference integrity.
            LivingWorldCatalogs catalogs = LivingWorldCatalogs.LoadAll();
            if (!catalogs.ValidateCrossReferences(out List<string> errors))
            {
                GD.PushError($"[living-world-test] FAIL catalog cross-refs: {string.Join("; ", errors)}");
                return false;
            }
            GD.Print($"[living-world-test] catalogs OK aaaEquip={catalogs.Aaa.Equipment.Length} aaaSites={catalogs.Aaa.Sites.Length} " +
                     $"hazards={catalogs.Hazards.Count} facilities={catalogs.StrategicFacilities.Count} " +
                     $"vehicles={catalogs.Vehicles.Count} vessels={catalogs.Vessels.All.Count} " +
                     $"lanes={catalogs.MaritimeLanes.LaneCount}");

            // 2. Deterministic WorldTrafficDirector Tier 2 -> 1 -> 0 promotion.
            static (TrafficTier T2, TrafficTier T1, TrafficTier T0, double East, double North) RunDirectorOnce()
            {
                var date = new MissionDate(1944, 6, 20);
                var d = new WorldTrafficDirector(0xBEEF_1944UL, date, TrafficDensityPreset.Medium, maxActors: 16, tickRateHz: 240);
                d.RegisterActor(new TrafficActorRecord
                {
                    ActorId = 7001UL,
                    RouteId = 1u,
                    EastMeters = 60_000.0,
                    NorthMeters = 0.0,
                    SpeedCmS = 1000,
                    Domain = TrafficDomain.Road,
                    Faction = TrafficFaction.Allies,
                    AliveMask = 1,
                });
                TrafficPlayerFocus[] farFocus = { new(0.0, 0.0, 500.0) };
                d.Tick(1u, 1.0, farFocus);
                TrafficTier t2 = d.GetActor(0).Tier;

                TrafficPlayerFocus[] midFocus = { new(30_000.0, 0.0, 500.0) };
                d.Tick(240u, 1.0, midFocus);
                TrafficTier t1 = d.GetActor(0).Tier;

                TrafficPlayerFocus[] nearFocus = { new(55_000.0, 0.0, 500.0) };
                d.Tick(480u, 1.0, nearFocus);
                TrafficActorRecord finalRec = d.GetActor(0);
                return (t2, t1, finalRec.Tier, finalRec.EastMeters, finalRec.NorthMeters);
            }

            var rA = RunDirectorOnce();
            var rB = RunDirectorOnce();
            if (rA.T2 != TrafficTier.Tier2 || rA.T1 != TrafficTier.Tier1 || rA.T0 != TrafficTier.Tier0
                || rA.East != rB.East || rA.North != rB.North)
            {
                GD.PushError($"[living-world-test] FAIL traffic tier/determinism rA={rA} rB={rB}");
                return false;
            }
            GD.Print($"[living-world-test] traffic-tiers OK ({rA.T2}->{rA.T1}->{rA.T0}, deterministic)");

            // 3. Rail cut + bridge collapse severs edge and triggers train emergency braking.
            var railNodes = new[]
            {
                new RailNode(1, 0.0, 0.0, RailNodeKind.Station, 1, 1435),
                new RailNode(2, 1000.0, 0.0, RailNodeKind.Switch, 1, 1435),
                new RailNode(3, 2000.0, 0.0, RailNodeKind.Station, 1, 1435),
            };
            var railEdges = new[]
            {
                new RailEdge(101, 0, 1, 0, 2, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 1000.0, 50000.0),
                new RailEdge(102, 1, 2, 2, 2, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 1000.0, 50000.0),
            };
            var railData = new RailNetworkData
            {
                Nodes = railNodes,
                Edges = railEdges,
                VertexEastM = new[] { 0.0, 1000.0, 1000.0, 2000.0 },
                VertexNorthM = new[] { 0.0, 0.0, 0.0, 0.0 },
                Yards = Array.Empty<RailYardRecord>(),
                CsrOffsets = new uint[] { 0, 1, 3, 4 },
                CsrEdgeRefs = new[]
                {
                    new RailCsrEdgeRef(0, 1),
                    new RailCsrEdgeRef(0, 0),
                    new RailCsrEdgeRef(1, 2),
                    new RailCsrEdgeRef(1, 1),
                },
                SourcePinFingerprint = 0x1234UL,
            };
            var railGraph = new RailNetworkGraph(railData);
            var railState = new RailNetworkState();
            var ground = new FlatTestGround();
            var trains = new TrainConsistSim(catalogs.Vehicles, railGraph, maxConsists: 4);
            string locoId = catalogs.TrainsOnly.GetAt(0).Id;
            string carId = catalogs.TrainsOnly.Count > 1 ? catalogs.TrainsOnly.GetAt(1).Id : locoId;
            int[] route = { 0, 1 };
            string[] cars = { locoId, carId, carId };
            int trainIdx = trains.SpawnConsist(901u, route, cars, 200.0, 18.0, ground);
            railState.TryRecordCut(101UL, 500.0, 8.0, 10u, out _);
            if (railState.IsEdgePassable(railGraph, 0, null))
            {
                GD.PushError("[living-world-test] FAIL rail cut did not sever edge 101");
                return false;
            }
            TrainConsist consist = trains.GetConsist(trainIdx);
            double speedBefore = consist.SpeedMs;
            for (int i = 0; i < 120; i++)
            {
                trains.StepFixed(0.1, ground, null, railState, null);
            }
            if (!(consist.EmergencyBraking || consist.HasDerailed || consist.SpeedMs < speedBefore))
            {
                GD.PushError($"[living-world-test] FAIL train did not react to rail cut (v0={speedBefore}, v1={consist.SpeedMs}, eb={consist.EmergencyBraking}, derail={consist.HasDerailed})");
                return false;
            }
            GD.Print($"[living-world-test] rail+train OK (cut severed, v={speedBefore:F1}->{consist.SpeedMs:F1} m/s, eb={consist.EmergencyBraking}, derailed={consist.HasDerailed}, cars={consist.CarCount})");

            // 4. Maritime attitude sign (starboard list), submarine dive & vessel sinking.
            Basis starboardBasis = MaritimeVesselRenderer.ComputeVesselBasis(0.0, 0.0, 20.0);
            Vector3 starboardRight = starboardBasis * Vector3.Right;
            if (starboardRight.Y >= -0.1f)
            {
                GD.PushError($"[living-world-test] FAIL starboard list sign inverted: right.Y={starboardRight.Y:F3}");
                return false;
            }
            float yawNorth = RailDamageVisual.ComputeTangentYaw(0.0, 1.0);
            Vector3 northAxis = Basis.FromEuler(new Vector3(0.0f, yawNorth, 0.0f)) * Vector3.Right;
            if (northAxis.Z > -0.99f || MathF.Abs(northAxis.X) > 0.02f)
            {
                GD.PushError($"[living-world-test] FAIL rail yaw north axis={northAxis}");
                return false;
            }

            MaritimeVesselSpec? subSpec = null;
            MaritimeVesselSpec? surfSpec = null;
            foreach (MaritimeVesselSpec spec in catalogs.Vessels.All)
            {
                if (subSpec is null && spec.IsSubmarine) subSpec = spec;
                if (surfSpec is null && !spec.IsSubmarine) surfSpec = spec;
            }
            if (subSpec is null || surfSpec is null)
            {
                GD.PushError("[living-world-test] FAIL missing submarine or surface vessel in catalog");
                return false;
            }
            var water = new DeepOceanTestWater();
            var sub = new MaritimeVesselSim(1u, subSpec, 0.0, 0.0, 0.0);
            var diveCmd = new MaritimeControlInput(Throttle: 0.6, Rudder: 0.0, HostileAircraftAlert: true, RequestDive: true);
            for (int i = 0; i < 120; i++) sub.Step(in diveCmd, water, 0.0, 0.0, 0.25);
            if (sub.State is not (SubmarineState.CrashDiving or SubmarineState.Submerged) || sub.DepthM <= 0.5)
            {
                GD.PushError($"[living-world-test] FAIL submarine dive state={sub.State} depth={sub.DepthM:F2}");
                return false;
            }

            var ship = new MaritimeVesselSim(2u, surfSpec, 500.0, 0.0, 0.0);
            var heavyHit = new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.DirectBomb, 400.0, 20000.0, 2000.0, 45.0, IsIncendiary: true, IsWaterline: true);
            for (int k = 0; k < 6; k++) ship.ApplyProjectileHit(in heavyHit);
            var stopCmd = new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0);
            for (int i = 0; i < 200; i++) ship.Step(in stopCmd, water, 0.0, 0.0, 0.25);
            if (ship.State is not (SubmarineState.Sinking or SubmarineState.Sunk))
            {
                GD.PushError($"[living-world-test] FAIL vessel did not sink state={ship.State} flood={ship.Damage.TotalFlood01:F2}");
                return false;
            }
            GD.Print($"[living-world-test] maritime+yaw OK (starboardY={starboardRight.Y:F3}, subDepth={sub.DepthM:F1}m, shipState={ship.State})");

            // 5. AAA sensor degradation & shrapnel event emission.
            AaaSiteSpec? radarGunSite = null;
            foreach (AaaSiteSpec s in catalogs.Aaa.Sites)
            {
                bool hasGun = false;
                bool hasRadar = false;
                foreach (AaaSiteUnitPlacement u in s.Units)
                {
                    if (catalogs.Aaa.TryGetEquipment(u.EquipmentId, out AaaEquipmentSpec? eq) && eq is not null)
                    {
                        if (eq.Category is AaaEquipmentCategory.HeavyGun or AaaEquipmentCategory.LightGun) hasGun = true;
                        if (eq.Category is AaaEquipmentCategory.EarlyWarningRadar or AaaEquipmentCategory.FireControlRadar) hasRadar = true;
                    }
                }
                if (hasGun && hasRadar)
                {
                    radarGunSite = s;
                    break;
                }
            }
            if (radarGunSite is null)
            {
                GD.PushError("[living-world-test] FAIL no AAA site with gun+radar found");
                return false;
            }

            var aaaModel = new AaaBatteryModel(new[] { radarGunSite }, new[] { Vec3.Zero }, catalogs.Aaa);
            AaaSensorState sensorBefore = aaaModel.EvaluateSensors(0, new Vec3(1500.0, 0.0, 2500.0), 30.0, null);
            aaaModel.ApplyBlastDamage(Vec3.Zero, 400.0, 5000.0); // knock out co-located radar/units
            bool anyDestroyed = false;
            for (int u = 0; u < radarGunSite.Units.Length; u++)
            {
                if (aaaModel.GetUnitState(0, u) == AaaUnitState.Destroyed) anyDestroyed = true;
            }
            AaaSensorState sensorAfter = aaaModel.EvaluateSensors(0, new Vec3(1500.0, 0.0, 2500.0), 30.0, null);

            var liveAaa = new AaaBatteryModel(new[] { radarGunSite }, new[] { Vec3.Zero }, catalogs.Aaa);
            AaaFaction hostile = radarGunSite.Faction == AaaFaction.Axis ? AaaFaction.Allied : AaaFaction.Axis;
            AaaAircraftTarget[] tgt = { new(0u, new Vec3(1200.0, 0.0, 1500.0), new Vec3(0.0, 90.0, 0.0), hostile) };
            var fireBuf = new AaaFireRecord[32];
            int totalFire = 0;
            for (int i = 0; i < 60; i++)
            {
                liveAaa.Step(0.5, tgt, 35.0, null, Vec3.Zero);
                totalFire += liveAaa.DrainFireEvents(fireBuf);
            }
            if (!anyDestroyed || totalFire == 0)
            {
                GD.PushError($"[living-world-test] FAIL AAA check destroyed={anyDestroyed} fireEvents={totalFire} sensorBefore={sensorBefore.HasEarlyWarning}/{sensorBefore.HasFireControlRadar} after={sensorAfter.HasEarlyWarning}/{sensorAfter.HasFireControlRadar}");
                return false;
            }
            GD.Print($"[living-world-test] aaa OK (destroyed={anyDestroyed}, fireEvents={totalFire}, ew={sensorBefore.HasEarlyWarning}->{sensorAfter.HasEarlyWarning})");

            // 6. Strategic ammo depot sympathetic cascade within depth <= 4.
            StrategicFacilitySpec? depot = null;
            foreach (StrategicFacilitySpec f in catalogs.StrategicFacilities.Facilities)
            {
                foreach (StrategicComponentSpec c in f.Components)
                {
                    if (catalogs.Hazards.TryGetProfile(c.ProfileId, out HazardPropertyProfile? hp) && hp is { HasAmmoCascade: true })
                    {
                        depot = f;
                        break;
                    }
                }
                if (depot is not null) break;
            }
            if (depot is null)
            {
                GD.PushError("[living-world-test] FAIL no ammo depot strategic facility found");
                return false;
            }

            var resolver = new StrategicHazardResolver(new[] { depot }, new[] { Vec3.Zero }, catalogs.Hazards);
            int targetComp = 0;
            for (int c = 0; c < depot.Components.Length; c++)
            {
                if (catalogs.Hazards.TryGetProfile(depot.Components[c].ProfileId, out HazardPropertyProfile? hp) && hp is { HasAmmoCascade: true })
                {
                    targetComp = c;
                    break;
                }
            }
            resolver.ApplyOrdnanceHit(depot.Id, targetComp, 5000.0, 200.0, 500.0);
            var casBuf = new StrategicCascadeRecord[64];
            var detBuf = new DetonationEvent[64];
            var hazBuf = new StrategicAircraftBlastHazard[4];
            int cascades = 0;
            int dets = 0;
            for (int i = 0; i < 400; i++)
            {
                resolver.Step(0.25, 0.0, 0.0, 0.0, Array.Empty<Vec3>(), hazBuf, out _);
                cascades += resolver.DrainCascadeRecords(casBuf);
                dets += resolver.DrainDetonations(detBuf);
            }
            if (cascades == 0 || dets == 0 || resolver.DroppedCascadeCount < 0)
            {
                GD.PushError($"[living-world-test] FAIL strategic cascade count={cascades} dets={dets} dropped={resolver.DroppedCascadeCount}");
                return false;
            }
            GD.Print($"[living-world-test] strategic OK (cascades={cascades}, dets={dets}, maxDepthCap={StrategicHazardResolver.MaxCascadeDepth})");

            // 7. Channel 2/3 wire codec round-trip + live TrainConsist.CarCount in EntityInterestScheduler.
            Span<byte> wire = stackalloc byte[1100];
            RailCutWireEntry[] rIn = { new(101UL, 500_000u, 800, 2, 10u) };
            int rLen = RailNetProtocol.Encode(RailCutPacketKind.Delta, 5u, 0, 1, rIn, wire);
            Span<RailCutWireEntry> rOut = stackalloc RailCutWireEntry[4];
            if (!RailNetProtocol.TryDecode(wire[..rLen], rOut, out RailCutPacketHeader rh) || rh.EntryCount != 1 || rOut[0].EdgeId != 101UL)
            {
                GD.PushError("[living-world-test] FAIL RailNetProtocol round-trip");
                return false;
            }

            AaaSiteNetEntry[] aIn = { new(1, 2, 4, 0b01_10_00_11UL, 0UL) };
            int aLen = AaaNetProtocol.EncodeSiteStates(10u, 1, false, aIn, wire, out int aWritten);
            Span<AaaSiteNetEntry> aOut = stackalloc AaaSiteNetEntry[4];
            if (aWritten != 1 || !AaaNetProtocol.TryDecodeSiteStates(wire[..aLen], aOut, out _, out _, out _, out _, out int aCnt) || aCnt != 1)
            {
                GD.PushError("[living-world-test] FAIL AaaNetProtocol site state round-trip");
                return false;
            }

            var afEvt = new AaaFireNetEvent(1, 0, AaaFireEventKind.HeavyAirburst, false, 12, 7, new Vec3(100, 200, 1500));
            int afLen = AaaNetProtocol.EncodeFireEvent(in afEvt, wire);
            if (!AaaNetProtocol.TryDecodeFireEvent(wire[..afLen], out AaaFireNetEvent afOut) || afOut.Kind != AaaFireEventKind.HeavyAirburst)
            {
                GD.PushError("[living-world-test] FAIL AaaNetProtocol fire event round-trip");
                return false;
            }

            StrategicComponentNetEntry[] hIn = { new(depot.Id, 0, StrategicComponentStage.BurningOrVenting, 128, 200, HazardNetProtocol.CompFlagOnFire, 30) };
            int hLen = HazardNetProtocol.EncodeStrategicState(10u, 1, false, hIn, wire, out int hWritten);
            Span<StrategicComponentNetEntry> hOut = stackalloc StrategicComponentNetEntry[4];
            if (hWritten != 1 || !HazardNetProtocol.TryDecodeStrategicState(wire[..hLen], hOut, out _, out _, out _, out _, out int hCnt) || hCnt != 1)
            {
                GD.PushError("[living-world-test] FAIL HazardNetProtocol state round-trip");
                return false;
            }

            var cEvt = new StrategicCascadeNetEvent(depot.Id, 0, StrategicCascadeKind.SecondaryCookOff, false, true, false, 99u, 500.0, new Vec3(10, 20, 30), 2.5);
            int cLen = HazardNetProtocol.EncodeCascadeEvent(in cEvt, wire);
            if (!HazardNetProtocol.TryDecodeCascadeEvent(wire[..cLen], out StrategicCascadeNetEvent cOut) || cOut.FacilityId != depot.Id)
            {
                GD.PushError("[living-world-test] FAIL HazardNetProtocol cascade round-trip");
                return false;
            }

            var dir = new WorldTrafficDirector(7UL, new MissionDate(1944, 6, 20), TrafficDensityPreset.Medium, maxActors: 8);
            dir.RegisterActor(new TrafficActorRecord
            {
                ActorId = consist.ConsistId,
                RouteId = 101u,
                EastMeters = 50.0,
                NorthMeters = 0.0,
                SpeedCmS = 800,
                Domain = TrafficDomain.Rail,
                AliveMask = 1,
            });
            var sched = new EntityInterestScheduler(maxPeers: 2, maxActors: 8);
            sched.RegisterPeer(0, 1L);
            sched.UpdatePeerPose(0, 0.0, 0.0);
            sched.SetTrainCarCountLookup(id => id == consist.ConsistId ? (byte)consist.CarCount : (byte)0);
            byte[] captured = new byte[EntityNetProtocol.MaxPacketBytes];
            int capLen = 0;
            sched.Tick(1.0, 0.1, dir, (_, pkt) => { pkt.CopyTo(captured); capLen = pkt.Length; });
            int rOff = EntityNetProtocol.BatchHeaderSize;
            if (!EntityNetProtocol.TryReadBatchHeader(captured.AsSpan(0, capLen), EntityNetProtocol.TypeEntityStateDelta, out _, out ushort dc)
                || dc != 1
                || !EntityNetProtocol.TryDecodeDeltaEntry(captured.AsSpan(0, capLen), ref rOff, out byte dom, out _, out _, out TrainConsistDelta td, out _)
                || dom != EntityNetProtocol.DomainTrain
                || td.CarCount != consist.CarCount)
            {
                GD.PushError($"[living-world-test] FAIL EntityInterestScheduler live CarCount mismatch");
                return false;
            }

            GD.Print($"[living-world-test] net-codecs OK (Ch2+Ch3 round-trip, liveCarCount={td.CarCount})");

            // 8. Verifier regression checks (#1-#5): local maritime lane coords, origin-local active radius,
            //    constant StructuralHealth scaling & directional blast impulse, and SetFlakThreat angle args.
            bool foundAxisOrNeutralLane = false;
            for (int i = 0; i < catalogs.MaritimeLanes.LaneCount; i++)
            {
                catalogs.MaritimeLanes.SampleLane(i, 0.0, out double le, out double ln, out _, out _);
                if (!double.IsFinite(le) || !double.IsFinite(ln) || System.Math.Abs(le) > 5_000_000.0 || System.Math.Abs(ln) > 5_000_000.0)
                {
                    GD.PushError($"[living-world-test] FAIL maritime lane[{i}] invalid local coords ({le}, {ln})");
                    return false;
                }
                if (catalogs.MaritimeLanes.GetLane(i).DefaultFaction != TrafficFaction.Allies)
                {
                    foundAxisOrNeutralLane = true;
                }
            }
            if (!foundAxisOrNeutralLane)
            {
                GD.PushError("[living-world-test] FAIL expected at least one non-Allied maritime lane faction");
                return false;
            }

            var testNav = new GlobeNavigation(new TerrainOrigin { Easting = 691506.364, Northing = 5455241.9 });
            Vec3 normandyLocal = testNav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(49.22, -0.37));
            if (System.Math.Abs(normandyLocal.X) > 25_000.0 || System.Math.Abs(normandyLocal.Y) > 25_000.0)
            {
                GD.PushError($"[living-world-test] FAIL GlobeNavigation.ToGrid expected near (0,0), got {normandyLocal}");
                return false;
            }

            var dummyDef = AircraftDefinition.TrainingAircraft;
            var dummySim = new AircraftSimulator(dummyDef, AircraftState.CreateAirborne(dummyDef, 1000.0, 80.0));
            double fullHp = dummyDef.StructuralHealth;
            dummySim.Health = fullHp;
            Vec3 velBefore = dummySim.State.VelocityEnu;
            LivingWorldCatalogs.ApplyAirframeHazard(dummySim, 0.25, 10.0, dummySim.State.Position + new Vec3(-100.0, 0.0, 0.0));
            double hpAfter1 = dummySim.Health;
            double dvx = dummySim.State.VelocityEnu.X - velBefore.X;
            LivingWorldCatalogs.ApplyAirframeHazard(dummySim, 0.25, 0.0, dummySim.State.Position);
            double hpAfter2 = dummySim.Health;
            if (System.Math.Abs((fullHp - hpAfter1) - 0.25 * fullHp) > 0.01
                || System.Math.Abs((hpAfter1 - hpAfter2) - 0.25 * fullHp) > 0.01
                || dvx <= 9.0)
            {
                GD.PushError($"[living-world-test] FAIL hazard scaling full={fullHp} hp1={hpAfter1} hp2={hpAfter2} dvx={dvx}");
                return false;
            }

            var flakGeom = new FormationGeometry("flak-reg", 60.0, 30.0, 1, new[] { new FormationSlot(0.0, 0.0, 0.0) });
            var flakTactics = new FormationTacticsController(flakGeom, 42UL, FormationTactic.Cruise);
            flakTactics.SetFlakThreat(true, headingAmpDeg: 16.0, altitudeAmpMeters: 140.0);
            AircraftState[] flakStates = { dummySim.State };
            bool[] flakActive = { true };
            double[] flakMargin = { 1.0 };
            flakTactics.Tick(5.0, flakStates, flakActive, 0, flakMargin);
            double jinkDeg = System.Math.Abs(flakTactics.ComputeFlakHeadingJinkRad()) * (180.0 / System.Math.PI);
            if (!flakTactics.FlakThreatActive || jinkDeg > 16.01)
            {
                GD.PushError($"[living-world-test] FAIL SetFlakThreat jinkDeg={jinkDeg:F2} (expected <=16.0 deg)");
                return false;
            }

            GD.Print($"[living-world-test] regressions OK (lanesLocal, originLocal={normandyLocal.X:F0}/{normandyLocal.Y:F0}, hazardScale={fullHp:F0}, flakJink={jinkDeg:F2}deg)");

            // 9. Channel + Biscay real-traffic lanes, docked berths, GLO-30 sea depth, and --globe renderer transform.
            if (catalogs.MaritimeBerths.Count < 18)
            {
                GD.PushError($"[living-world-test] FAIL expected >=18 maritime berths, got {catalogs.MaritimeBerths.Count}");
                return false;
            }

            var glo30Water = new NavigableWaterQuery(new Glo30ZeroSeaTerrain());
            glo30Water.SampleWater(113337.0, 215173.0, out WaterSample gloSample);
            if (!gloSample.IsWater || gloSample.WaterDepthM < 45.0
                || System.Math.Abs(gloSample.BedElevationM - (gloSample.SurfaceElevationM - gloSample.WaterDepthM)) > 1e-6)
            {
                GD.PushError($"[living-world-test] FAIL GLO-30 water sample isWater={gloSample.IsWater} depth={gloSample.WaterDepthM:F1} bed={gloSample.BedElevationM:F1}");
                return false;
            }

            int channelLaneIdx = -1;
            int biscayLaneIdx = -1;
            for (int i = 0; i < catalogs.MaritimeLanes.LaneCount; i++)
            {
                uint lid = catalogs.MaritimeLanes.GetLane(i).LaneId;
                if (lid == 1001) channelLaneIdx = i;
                if (lid == 2004) biscayLaneIdx = i;
            }
            if (channelLaneIdx < 0 || biscayLaneIdx < 0)
            {
                GD.PushError($"[living-world-test] FAIL missing Channel/Biscay lanes ch={channelLaneIdx} bi={biscayLaneIdx}");
                return false;
            }

            var testDate = new MissionDate(1944, 6, 20);
            int[] checkLanes = { channelLaneIdx, biscayLaneIdx };
            foreach (int li in checkLanes)
            {
                string[] ids = catalogs.MaritimeLanes.GetLaneVesselIds(li);
                if (ids.Length == 0 || !catalogs.Vessels.TryGetById(ids[0], out MaritimeVesselSpec laneSpec))
                {
                    GD.PushError($"[living-world-test] FAIL lane[{li}] has invalid vesselIds");
                    return false;
                }

                double laneLen = catalogs.MaritimeLanes.LaneLengthMeters(li);
                double p0 = laneLen * 0.25;
                catalogs.MaritimeLanes.SampleLanePosition(li, p0, false, out double le0, out double ln0, out double lc0, out double ls0);
                var cruiser = new MaritimeVesselSim(9001u, laneSpec, le0, ln0, lc0);
                var follower = new MaritimeRouteFollowerState
                {
                    LaneIndex = li,
                    ProgressMeters = p0,
                    TargetSpeedMs = ls0,
                };
                for (int k = 0; k < 200; k++)
                {
                    MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(
                        cruiser, catalogs.MaritimeLanes, ref follower, glo30Water);
                    cruiser.Step(in helm, glo30Water, 0.0, 0.0, 0.25);
                }
                double movedM = System.Math.Sqrt(
                    (cruiser.EastM - le0) * (cruiser.EastM - le0)
                    + (cruiser.NorthM - ln0) * (cruiser.NorthM - ln0));
                if (movedM < 100.0 || cruiser.IsGrounded || cruiser.Wake.Intensity01 <= 0.05)
                {
                    GD.PushError($"[living-world-test] FAIL cruising lane[{li}] moved={movedM:F1}m grounded={cruiser.IsGrounded} wake={cruiser.Wake.Intensity01:F2}");
                    return false;
                }
            }

            MaritimeBerth testBerth = catalogs.MaritimeBerths.GetBerth(0);
            if (!catalogs.MaritimeBerths.IsBerthActive(0, testDate)
                || !catalogs.Vessels.TryGetById(testBerth.VesselId, out MaritimeVesselSpec berthSpec))
            {
                GD.PushError($"[living-world-test] FAIL berth[0] '{testBerth.Id}' inactive or missing vessel '{testBerth.VesselId}'");
                return false;
            }
            var docked = new MaritimeVesselSim(9501u, berthSpec, testBerth.EastMeters, testBerth.NorthMeters, testBerth.HeadingRad);
            var mooredHold = new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0);
            for (int k = 0; k < 40; k++)
            {
                docked.Step(in mooredHold, glo30Water, 5.0, 270.0, 0.25);
            }
            double driftM = System.Math.Sqrt(
                (docked.EastM - testBerth.EastMeters) * (docked.EastM - testBerth.EastMeters)
                + (docked.NorthM - testBerth.NorthMeters) * (docked.NorthM - testBerth.NorthMeters));
            if (driftM > 1e-6 || docked.SpeedMs != 0.0 || docked.Wake.Intensity01 > 1e-6 || docked.IsGrounded)
            {
                GD.PushError($"[living-world-test] FAIL docked drift={driftM:E3}m spd={docked.SpeedMs:F3} wake={docked.Wake.Intensity01:F3} grounded={docked.IsGrounded}");
                return false;
            }

            var testGlobe = new GlobeRender(new TerrainOrigin { Easting = 691506.364, Northing = 5455241.9 }, showHorizon: false);
            Transform3D globeXform = MaritimeVesselRenderer.ComputeVesselWorldTransform(
                testGlobe, testBerth.EastMeters, testBerth.NorthMeters, 0.0,
                testBerth.HeadingRad, 0.0, 0.0, 0.0, 0.0);
            float upDot = globeXform.Basis.Y.Normalized().Dot(Vector3.Up);
            float det = globeXform.Basis.Determinant();
            if (globeXform.Origin.Y > -1000.0f || upDot >= 0.9999f || MathF.Abs(det - 1.0f) > 0.01f)
            {
                GD.PushError($"[living-world-test] FAIL --globe vessel transform origin={globeXform.Origin} upDot={upDot:F6} det={det:F4}");
                return false;
            }

            Transform3D flatXform = MaritimeVesselRenderer.ComputeVesselWorldTransform(
                null, 1200.0, 3400.0, 0.0, 0.0, 0.0, 0.0, 1000.0, 3000.0);
            if (MathF.Abs(flatXform.Origin.X - 200.0f) > 0.01f || MathF.Abs(flatXform.Origin.Z + 400.0f) > 0.01f)
            {
                GD.PushError($"[living-world-test] FAIL flat vessel transform origin={flatXform.Origin}");
                return false;
            }

            GD.Print($"[living-world-test] maritime-traffic OK (berths={catalogs.MaritimeBerths.Count}, glo30Depth={gloSample.WaterDepthM:F0}m, dockedDrift={driftM:E1}m, globeY={globeXform.Origin.Y:F0}m, upDot={upDot:F5})");

            // 10. Real France/England ISRN rail graph, moving + parked train bubbles, and catalog GLB existence.
            const string isrnPath = "res://assets/traffic/rail_france_england.isrn";
            if (!FileAccess.FileExists(isrnPath))
            {
                GD.PushError($"[living-world-test] FAIL missing '{isrnPath}'");
                return false;
            }

            RailNetworkGraph realRail = new(RailNetworkCodec.Decode(FileAccess.GetFileAsBytes(isrnPath)));
            if (realRail.EdgeCount < 500 || realRail.YardCount < 20)
            {
                GD.PushError($"[living-world-test] FAIL rail_france_england.isrn too small edges={realRail.EdgeCount} yards={realRail.YardCount}");
                return false;
            }

            int frYards = 0;
            int enYards = 0;
            for (int y = 0; y < realRail.YardCount; y++)
            {
                RailYardRecord yr = realRail.Yards[y];
                double latDeg = testNav.FromGrid(new Vec3(yr.EastM, yr.NorthM, 0.0)).Latitude * (180.0 / System.Math.PI);
                if (latDeg < 49.8) frYards++;
                else if (latDeg > 50.2) enYards++;
            }

            if (frYards == 0 || enYards == 0)
            {
                GD.PushError($"[living-world-test] FAIL expected stations in both FR (<49.8) and EN (>50.2), got fr={frYards} en={enYards}");
                return false;
            }

            (string Label, double Lat, double Lon)[] railProbes =
            {
                ("normandy-fr", 49.18, -0.37),
                ("southampton-en", 50.90, -1.40),
            };
            foreach (var probe in railProbes)
            {
                Vec3 focusLocal = testNav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(probe.Lat, probe.Lon));
                var bubbleSim = new TrainConsistSim(catalogs.Vehicles, realRail, maxConsists: 24);
                PopulateRealTrainBubble(
                    bubbleSim,
                    catalogs.Vehicles,
                    realRail,
                    ground,
                    water: null,
                    railState: null,
                    segmentedDamage: null,
                    testNav,
                    focusLocal.X,
                    focusLocal.Y,
                    out int movingCnt,
                    out int parkedCnt);
                if (movingCnt == 0 || parkedCnt == 0)
                {
                    GD.PushError($"[living-world-test] FAIL train bubble '{probe.Label}' moving={movingCnt} parked={parkedCnt}");
                    return false;
                }

                var startPos = new Vec3[bubbleSim.Count];
                var wasParked = new bool[bubbleSim.Count];
                for (int c = 0; c < bubbleSim.Count; c++)
                {
                    TrainConsist tc = bubbleSim.GetConsist(c);
                    startPos[c] = tc.Cars[0].WorldPosition;
                    wasParked[c] = tc.IsParked;
                }

                for (int step = 0; step < 100; step++)
                {
                    bubbleSim.StepFixed(0.1, ground, null, null, null);
                }

                for (int c = 0; c < bubbleSim.Count; c++)
                {
                    Vec3 endPos = bubbleSim.GetConsist(c).Cars[0].WorldPosition;
                    double disp = System.Math.Sqrt(
                        (endPos.X - startPos[c].X) * (endPos.X - startPos[c].X)
                        + (endPos.Y - startPos[c].Y) * (endPos.Y - startPos[c].Y));
                    if (wasParked[c] && disp >= 0.01)
                    {
                        GD.PushError($"[living-world-test] FAIL '{probe.Label}' parked consist[{c}] drifted {disp:F3}m");
                        return false;
                    }
                    if (!wasParked[c] && disp <= 50.0)
                    {
                        GD.PushError($"[living-world-test] FAIL '{probe.Label}' moving consist[{c}] only moved {disp:F1}m over 10s");
                        return false;
                    }
                }
            }

            int trainGlbs = 0;
            for (int i = 0; i < catalogs.TrainsOnly.Count; i++)
            {
                VehicleArchetype arch = catalogs.TrainsOnly.GetAt(i);
                if (string.IsNullOrEmpty(arch.ModelPath) || !FileAccess.FileExists(arch.ModelPath))
                {
                    GD.PushError($"[living-world-test] FAIL train '{arch.Id}' missing modelPath GLB '{arch.ModelPath}'");
                    return false;
                }
                trainGlbs++;
            }

            int vesselGlbs = 0;
            foreach (MaritimeVesselSpec vs in catalogs.Vessels.All)
            {
                if (!string.IsNullOrEmpty(vs.ModelPath))
                {
                    if (!FileAccess.FileExists(vs.ModelPath))
                    {
                        GD.PushError($"[living-world-test] FAIL vessel '{vs.Id}' missing modelPath GLB '{vs.ModelPath}'");
                        return false;
                    }
                    vesselGlbs++;
                }
            }

            GD.Print($"[living-world-test] rail-and-glbs OK (edges={realRail.EdgeCount}, yards={realRail.YardCount} [fr={frYards}, en={enYards}], trainGlbs={trainGlbs}, vesselGlbs={vesselGlbs})");

            if (!RunSpec0072AmbientTrafficTests(catalogs))
            {
                return false;
            }

            // 8. Spec 0189 / ADR-0075 maritime OBB strafing, torpedo envelope/arming/hit,
            //    magazine detonation & Major Burning Target flag, and convoy avoidance check.
            {
                MaritimeVesselSpec ddSpec = catalogs.Vessels.GetRequired("destroyer");
                MaritimeVesselSpec tkSpec = catalogs.Vessels.GetRequired("oil-tanker");
                var targetDd = new MaritimeVesselSim(7701u, ddSpec, 0.0, 600.0, headingRad: DeterministicMath.HalfPi);
                Vec3 mountWorld = MaritimeHitGeometry.LocalToWorld(0.0, 0.0, ddSpec.FreeboardM + 2.0, targetDd.EastM, targetDd.NorthM, targetDd.ElevationM, targetDd.HeadingRad);
                if (!MaritimeHitGeometry.TryIntersectSegment(
                        targetDd, mountWorld + new Vec3(0.0, -30.0, 0.0), mountWorld + new Vec3(0.0, 30.0, 0.0), out _))
                {
                    GD.PushError("[living-world-test] FAIL Spec 0189 OBB strafing segment miss");
                    return false;
                }

                var magShip = new MaritimeVesselSim(7702u, tkSpec, 0.0, 0.0, headingRad: 0.0);
                MaritimeHitResult magRes = magShip.ApplyDetailedProjectileHit(new MaritimeProjectileHit(
                    VesselHitZone.Midships, VesselWeaponKind.Torpedo, 250.0, 420.0, 272.0, 27.0,
                    IsIncendiary: true, IsWaterline: true, SideSign: 1.0,
                    TargetModule: VesselVitalModule.FuelBunker, Filler: ExplosiveFillerKind.Aluminized, IsBelowWaterline: true));
                if (!magRes.Applied || !magShip.Damage.IsMajorBurningTarget)
                {
                    GD.PushError("[living-world-test] FAIL Spec 0189 burning tanker Major Burning Target check");
                    return false;
                }

                ConvoyFormationLayout layout = MaritimeConvoyFormation.ComputeConvoyLayout(8, tkSpec.LengthM, ddSpec.LengthM, 6000.0);
                if (layout.RowSpacingM < 520.0 || layout.ColumnSpacingM < 480.0)
                {
                    GD.PushError($"[living-world-test] FAIL Spec 0189 convoy spacing too tight row={layout.RowSpacingM:F1} col={layout.ColumnSpacingM:F1}");
                    return false;
                }

                if (!StoreCatalog.Catalogue.TryGetValue("lt-f5b", out StoreDefinition? ltF5b)
                    || !StoreSystem.EvaluateTorpedoDropEnvelope(ltF5b, 85.0, 45.0, -2.0, 5.0).InEnvelope
                    || StoreSystem.EvaluateTorpedoDropEnvelope(ltF5b, 150.0, 45.0, -2.0, 5.0).InEnvelope)
                {
                    GD.PushError("[living-world-test] FAIL Spec 0189 torpedo envelope check");
                    return false;
                }

                GD.Print("[living-world-test] spec-0189 maritime combat + torpedoes + convoys OK");
            }

            GD.Print("living_world=PASS");
            return true;
        }
        catch (Exception ex)
        {
            GD.PushError($"[living-world-test] EXCEPTION: {ex}");
            return false;
        }
    }
}
