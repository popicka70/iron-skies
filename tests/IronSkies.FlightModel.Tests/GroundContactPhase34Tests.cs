using System.Text.Json;
using System.Text.Json.Nodes;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class GroundContactPhase34Tests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class ConstantSurfaceGround : IGroundSurface, ISurfaceMaterialQuery
    {
        private readonly GroundSurfaceKind _kind;
        private readonly double _wetness;

        public ConstantSurfaceGround(GroundSurfaceKind kind, double wetness = 0.0)
        {
            _kind = kind;
            _wetness = wetness;
        }

        public double HeightAt(double eastMeters, double northMeters) => 0.0;

        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) =>
            new(_kind, _wetness);
    }

    private static AircraftDefinition LoadDefinition(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static AircraftDefinition LoadWithCustomGear(string baseId, Action<JsonArray> editGear)
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", baseId);
        var root = JsonNode.Parse(File.ReadAllText(Path.Combine(dir, "aircraft.json")))!.AsObject();
        var gear = root["gear"]!.AsArray();
        editGear(gear);
        string? aeroFile = root["aeroTable"]?.GetValue<string>();
        root.Remove("aeroTable");
        string? aeroCsv = string.IsNullOrWhiteSpace(aeroFile)
            ? null
            : File.ReadAllText(Path.Combine(dir, aeroFile));
        return AircraftLoader.Parse(root.ToJsonString(), aeroCsv);
    }

    [Fact]
    public void LoaderParsesOleoAndWheelModesDeterministically()
    {
        AircraftDefinition def = LoadWithCustomGear("spitfire-mk9", gear =>
        {
            foreach (JsonNode? n in gear)
            {
                var obj = n!.AsObject();
                if (obj["braked"]?.GetValue<bool>() == true)
                {
                    obj["oleo"] = new JsonObject
                    {
                        ["staticPressureLoadN"] = 7_500.0,
                        ["gasSpringExponent"] = 1.32,
                        ["fullStrokeCompressionRatio"] = 3.4,
                        ["orificeCompressionNs2PerM2"] = 2_200.0,
                        ["orificeReboundNs2PerM2"] = 5_500.0,
                        ["tyreStiffnessNPerM"] = 220_000.0,
                    };
                }
                else
                {
                    obj["wheelMode"] = "lockable";
                    obj["maxSteerDeg"] = 6.0;
                    obj["casterSwivelFriction"] = 0.025;
                }
            }
        });

        Assert.NotNull(def.GearLegs[0].Oleo);
        Assert.Equal(1.32, def.GearLegs[0].Oleo!.GasSpringExponent, 6);
        Assert.Equal(220_000.0, def.GearLegs[0].Oleo!.TyreStiffnessNPerM, 6);
        Assert.Equal(WheelMode.Lockable, def.GearLegs[2].WheelMode);
        Assert.Equal(6.0, def.GearLegs[2].MaxSteerDeg, 6);
        Assert.Equal(0.025, def.GearLegs[2].CasterSwivelFriction, 6);
    }

    [Fact]
    public void NonlinearOleoAbsorbsFirmTouchdownBelowLinearDashpotSpike()
    {
        // Legacy linear Spitfire absorbs ~41% stroke with ~4.19 W peak at 3.0 m/s.
        // Realistic polytropic oleo absorbs ~55–92% of stroke with a much softer peak (< 2.8 W).
        AircraftDefinition oleoDef = LoadWithCustomGear("spitfire-mk9", gear =>
        {
            for (int i = 0; i < gear.Count; i++)
            {
                var obj = gear[i]!.AsObject();
                bool isMain = obj["braked"]?.GetValue<bool>() == true;
                obj["oleo"] = new JsonObject
                {
                    ["staticPressureLoadN"] = isMain ? 11_500.0 : 2_600.0,
                    ["gasSpringExponent"] = 1.30,
                    ["fullStrokeCompressionRatio"] = 3.8,
                    ["orificeCompressionNs2PerM2"] = isMain ? 3_200.0 : 750.0,
                    ["orificeReboundNs2PerM2"] = isMain ? 7_500.0 : 1_800.0,
                    ["tyreStiffnessNPerM"] = isMain ? 360_000.0 : 130_000.0,
                };
            }
        });

        GroundContactScenarios.TouchdownResult td = GroundContactScenarios.RunTouchdownSink(oleoDef, 3.05);
        Assert.False(td.Crashed);
        Assert.False(td.AnyGearCollapsed);
        Assert.InRange(td.PeakStrokePercent, 55.0, 96.0);
        Assert.InRange(td.PeakTotalGearLoadW, 1.0, 2.95);
    }

    [Fact]
    public void CasteringAndLockableWheelModesEliminateRudderGroundLoop()
    {
        AircraftDefinition legacyDef = LoadDefinition("spitfire-mk9");
        AircraftDefinition casterDef = LoadWithCustomGear("spitfire-mk9", gear =>
        {
            var tail = gear[2]!.AsObject();
            tail["wheelMode"] = "castering";
            tail["casterSwivelFriction"] = 0.025;
        });
        AircraftDefinition lockableDef = LoadWithCustomGear("spitfire-mk9", gear =>
        {
            var tail = gear[2]!.AsObject();
            tail["wheelMode"] = "lockable";
            tail["maxSteerDeg"] = 6.0;
            tail["casterSwivelFriction"] = 0.025;
        });

        double RunYawDeltaDeg(AircraftDefinition def, Controls ctrl)
        {
            AircraftState s = AircraftState.CreateOnGround(def, 0.0);
            s.VelocityEnu = new Vec3(0.0, 15.0, 0.0);
            var sim = new AircraftSimulator(def, s, FlatGround.Instance);
            for (int i = 0; i < 240; i++) // 1.0 s
            {
                sim.Step(ctrl, Dt);
            }
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            double headingDeg = DeterministicMath.Atan2(fwd.X, fwd.Y) * 180.0 / DeterministicMath.Pi;
            return DeterministicMath.Abs(headingDeg);
        }

        var fullRudderCtrl = new Controls(Rudder: 1.0, Throttle: 0.0, GearDown: 1.0);
        double legacyYaw = RunYawDeltaDeg(legacyDef, fullRudderCtrl);
        double casterYaw = RunYawDeltaDeg(casterDef, fullRudderCtrl);
        double lockedYaw = RunYawDeltaDeg(lockableDef, new Controls(Rudder: 1.0, Throttle: 0.0, GearDown: 1.0, TailwheelLock: true));

        // Free caster and locked tailwheel avoid violent 0.6 rad tailwheel snap.
        Assert.True(casterYaw < legacyYaw * 0.65, $"casterYaw={casterYaw:F2} legacyYaw={legacyYaw:F2}");
        Assert.True(lockedYaw < casterYaw + 5.0 && lockedYaw < legacyYaw * 0.70,
            $"lockedYaw={lockedYaw:F2} casterYaw={casterYaw:F2} legacyYaw={legacyYaw:F2}");
    }

    [Fact]
    public void DamagedGearHydraulicsPreventDownlockWhenPartiallyRetracted()
    {
        AircraftDefinition def = LoadDefinition("spitfire-mk9");
        AircraftState state = AircraftState.CreateAirborne(def, speedMs: 80.0, altitudeMeters: 500.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance);
        sim.SetGearAndFlaps(0.20, 0.0);
        sim.SetGearHydraulicsIntegrity(0.10);

        Assert.False(sim.IsGearDownlocked);
        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.5, GearDown: 1.0), Dt);
        }

        Assert.False(sim.IsGearDownlocked);
        Assert.True(sim.GearPosition <= 0.73, $"Expected hydraulic stall <= 0.73, got {sim.GearPosition:F3}");
    }

    [Fact]
    public void DefaultSurfaceQueryIsBitIdenticalToFlatGround()
    {
        AircraftDefinition def = LoadDefinition("spitfire-mk9");
        var simFlat = new AircraftSimulator(def, AircraftState.CreateOnGround(def, 0.0), FlatGround.Instance);
        var simDefaultMat = new AircraftSimulator(
            def, AircraftState.CreateOnGround(def, 0.0), new ConstantSurfaceGround(GroundSurfaceKind.Default));

        var rollCtrl = new Controls(Elevator: 0.05, Throttle: 0.9, GearDown: 1.0);
        for (int i = 0; i < 6 * 240; i++)
        {
            simFlat.Step(rollCtrl, Dt);
            simDefaultMat.Step(rollCtrl, Dt);
        }

        Assert.Equal(simFlat.State.Position, simDefaultMat.State.Position);
        Assert.Equal(simFlat.State.VelocityEnu, simDefaultMat.State.VelocityEnu);
        Assert.Equal(simFlat.State.Orientation, simDefaultMat.State.Orientation);
    }

    [Fact]
    public void SurfaceMaterialsOrderRollingAndBrakingResistanceAcrossConcreteGrassMudAndSnow()
    {
        AircraftDefinition def = LoadDefinition("spitfire-mk9");

        double RunBrakingDistance(GroundSurfaceKind kind, double wetness)
        {
            AircraftState state = AircraftState.CreateOnGround(def, 0.0);
            state.VelocityEnu = new Vec3(0.0, 36.0, 0.0);
            var sim = new AircraftSimulator(def, state, new ConstantSurfaceGround(kind, wetness));
            for (int i = 0; i < 20 * 240; i++)
            {
                sim.Step(new Controls(Elevator: -0.4, Throttle: 0.0, Brake: 0.9, GearDown: 1.0), Dt);
                if (sim.State.VelocityEnu.Length < 1.0)
                {
                    break;
                }
            }
            return sim.State.Position.Y;
        }

        double dryConcrete = RunBrakingDistance(GroundSurfaceKind.Concrete, 0.0);
        double wetConcrete = RunBrakingDistance(GroundSurfaceKind.Concrete, 1.0);
        double snow = RunBrakingDistance(GroundSurfaceKind.WinterSnow, 0.0);

        Assert.True(dryConcrete < wetConcrete, $"dryConcrete={dryConcrete:F1} >= wetConcrete={wetConcrete:F1}");
        Assert.True(wetConcrete < snow, $"wetConcrete={wetConcrete:F1} >= snow={snow:F1}");

        double RunCoastEndSpeed(GroundSurfaceKind kind)
        {
            AircraftState state = AircraftState.CreateOnGround(def, 0.0);
            state.VelocityEnu = new Vec3(0.0, 28.0, 0.0);
            var sim = new AircraftSimulator(def, state, new ConstantSurfaceGround(kind, 0.0));
            for (int i = 0; i < 4 * 240; i++)
            {
                sim.Step(new Controls(Elevator: 0.0, Throttle: 0.0, GearDown: 1.0), Dt);
            }
            return sim.State.VelocityEnu.Y;
        }

        double vConcrete = RunCoastEndSpeed(GroundSurfaceKind.Concrete);
        double vGrass = RunCoastEndSpeed(GroundSurfaceKind.Grass);
        double vMud = RunCoastEndSpeed(GroundSurfaceKind.Mud);
        Assert.True(vConcrete > vGrass && vGrass > vMud,
            $"vConcrete={vConcrete:F2} vGrass={vGrass:F2} vMud={vMud:F2}");

        // Deterministic coordinate roughness check.
        double r1 = SurfaceMaterialTable.RoughnessOffsetMeters(123.45, -678.9, 0.015);
        double r2 = SurfaceMaterialTable.RoughnessOffsetMeters(123.45, -678.9, 0.015);
        Assert.Equal(r1, r2);
        Assert.InRange(r1, -0.015, 0.015);
    }

    [Fact]
    public void GradedAirfieldGroundMapsAllRegionalSurfaceProfilesWhenEnabled()
    {
        var profiles = new (string Profile, GroundSurfaceKind Expected)[]
        {
            ("raf-bomber-class-a", GroundSurfaceKind.Concrete),
            ("luftwaffe-fliegerhorst", GroundSurfaceKind.Tarmac),
            ("normandy-alg", GroundSurfaceKind.SommerfeldTrack),
            ("desert-alg", GroundSurfaceKind.DesertSand),
            ("regia-aeronautica-med", GroundSurfaceKind.CrushedLimestone),
            ("vvs-forward-steppe", GroundSurfaceKind.CompactedEarth),
            ("winter-snow-strip", GroundSurfaceKind.WinterSnow),
            ("nordic-forest-strip", GroundSurfaceKind.Grass),
        };

        var placements = new AirfieldPlacementSpec[profiles.Length];
        for (int i = 0; i < profiles.Length; i++)
        {
            double east = i * 5_000.0;
            placements[i] = new AirfieldPlacementSpec(
                Id: $"af-{i}", ProfileId: profiles[i].Profile,
                CenterEast: east, CenterNorth: 0.0, GridHeadingRad: 0.0,
                FwdE: 0.0, FwdN: 1.0, RightE: 1.0, RightN: 0.0,
                LengthMeters: 1200.0, WidthMeters: 45.0, HalfWidthMeters: 22.5,
                ClearBoundingHalfEast: 100.0, ClearBoundingHalfNorth: 700.0,
                StripBoundingHalfEast: 60.0, StripBoundingHalfNorth: 640.0,
                SpawnEast: east, SpawnNorth: 0.0,
                EcefX: 0.0, EcefY: 0.0, EcefZ: 0.0,
                Latitude: 50.0, Longitude: 0.0, TrueHeadingDeg: 0.0, IsDefault: i == 0);
        }

        var groundDisabled = new GradedAirfieldGround(FlatGround.Instance, placements, enableSurfaceMaterials: false);
        Assert.Equal(GroundSurfaceKind.Default, groundDisabled.SurfaceAt(0.0, 0.0).Kind);

        var groundEnabled = new GradedAirfieldGround(
            FlatGround.Instance, placements, enableSurfaceMaterials: true, surfaceWetness: 0.4);
        for (int i = 0; i < profiles.Length; i++)
        {
            SurfaceSample s = groundEnabled.SurfaceAt(i * 5_000.0, 0.0);
            Assert.Equal(profiles[i].Expected, s.Kind);
            Assert.Equal(0.4, s.Wetness, 6);
        }
        SurfaceSample offRunway = groundEnabled.SurfaceAt(2_500.0, 2_500.0);
        Assert.Equal(GroundSurfaceKind.Grass, offRunway.Kind);
    }

    [Fact]
    public void WaterSurfaceSupportsControlledBellyDitchingAndCrashesSteepImpact()
    {
        AircraftDefinition def = LoadDefinition("spitfire-mk9");
        var water = new ConstantSurfaceGround(GroundSurfaceKind.Water);

        // Gentle belly ditch (gear up, level attitude, 45 m/s, 2.0 m/s sink).
        AircraftState ditchState = AircraftState.CreateAirborne(def, speedMs: 45.0, altitudeMeters: 1.5);
        ditchState.VelocityEnu = new Vec3(0.0, 45.0, -2.0);
        var ditchSim = new AircraftSimulator(def, ditchState, water);
        ditchSim.SetGearAndFlaps(0.0, 1.0);
        for (int i = 0; i < 12 * 240; i++)
        {
            ditchSim.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 0.0), Dt);
        }

        Assert.True(ditchSim.IsDitched);
        Assert.False(ditchSim.Crashed);
        Assert.InRange(ditchSim.State.Position.Y, 10.0, 250.0);
        Assert.True(ditchSim.State.VelocityEnu.Length < 4.0,
            $"Expected ditched stop, speed={ditchSim.State.VelocityEnu.Length:F2}");

        // Violent steep dive into water triggers CrashCause.Water.
        AircraftState diveState = AircraftState.CreateAirborne(def, speedMs: 120.0, altitudeMeters: 25.0);
        diveState.Orientation = Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, -35.0 * DeterministicMath.DegToRad);
        diveState.VelocityEnu = diveState.Orientation.Rotate(Vec3.UnitX) * 120.0;
        var diveSim = new AircraftSimulator(def, diveState, water);
        diveSim.SetGearAndFlaps(0.0, 0.0);
        for (int i = 0; i < 3 * 240 && !diveSim.Crashed; i++)
        {
            diveSim.Step(new Controls(GearDown: 0.0), Dt);
        }

        Assert.True(diveSim.Crashed);
        Assert.Equal(CrashCause.Water, diveSim.CrashCause);
    }

    [Fact]
    public void Phase34GroundContactAllocatesZeroBytesInStep()
    {
        AircraftDefinition def = LoadWithCustomGear("spitfire-mk9", gear =>
        {
            for (int i = 0; i < gear.Count; i++)
            {
                var obj = gear[i]!.AsObject();
                bool isMain = obj["braked"]?.GetValue<bool>() == true;
                obj["wheelMode"] = isMain ? "legacy" : "lockable";
                obj["maxSteerDeg"] = 6.0;
                obj["oleo"] = new JsonObject
                {
                    ["staticPressureLoadN"] = isMain ? 6_800.0 : 1_800.0,
                    ["gasSpringExponent"] = 1.3,
                    ["fullStrokeCompressionRatio"] = 3.2,
                    ["orificeCompressionNs2PerM2"] = 1_800.0,
                    ["tyreStiffnessNPerM"] = 240_000.0,
                };
            }
        });

        var af = new AirfieldPlacementSpec(
            Id: "test", ProfileId: "raf-bomber-class-a",
            CenterEast: 0.0, CenterNorth: 500.0, GridHeadingRad: 0.0,
            FwdE: 0.0, FwdN: 1.0, RightE: 1.0, RightN: 0.0,
            LengthMeters: 1200.0, WidthMeters: 45.0, HalfWidthMeters: 22.5,
            ClearBoundingHalfEast: 100.0, ClearBoundingHalfNorth: 700.0,
            StripBoundingHalfEast: 60.0, StripBoundingHalfNorth: 640.0,
            SpawnEast: 0.0, SpawnNorth: 0.0,
            EcefX: 0.0, EcefY: 0.0, EcefZ: 0.0,
            Latitude: 50.0, Longitude: 0.0, TrueHeadingDeg: 0.0, IsDefault: true);
        var graded = new GradedAirfieldGround(
            FlatGround.Instance, new[] { af }, enableSurfaceMaterials: true, surfaceWetness: 0.2);
        graded.WarmAirfield(0);

        AircraftState state = AircraftState.CreateOnGround(def, 0.0);
        state.VelocityEnu = new Vec3(0.0, 22.0, 0.0);
        var sim = new AircraftSimulator(def, state, graded);
        var ctrl = new Controls(Elevator: -0.2, Rudder: 0.2, Throttle: 0.6, GearDown: 1.0, TailwheelLock: false);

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
}
