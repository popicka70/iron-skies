using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class FleetExteriorKinematicsTests
{
    private readonly record struct GlbNodeInfo(string Name, bool HasMesh, string[] ChildNames);

    private static string RepoRoot()
    {
        string? dir = AppContext.BaseDirectory;
        while (dir is not null)
        {
            if (Directory.Exists(Path.Combine(dir, "game", "assets", "aircraft")))
            {
                return dir;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        throw new InvalidOperationException("Could not locate repository root from test directory.");
    }

    private static Dictionary<string, GlbNodeInfo> ParseGlbNodes(string glbPath)
    {
        byte[] bytes = File.ReadAllBytes(glbPath);
        Assert.True(bytes.Length >= 20, $"GLB too short: {glbPath}");
        Assert.Equal((byte)'g', bytes[0]);
        Assert.Equal((byte)'l', bytes[1]);
        Assert.Equal((byte)'T', bytes[2]);
        Assert.Equal((byte)'F', bytes[3]);

        uint jsonChunkLength = BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(12, 4));
        uint jsonChunkType = BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(16, 4));
        Assert.Equal(0x4E4F534Au, jsonChunkType); // "JSON"

        using JsonDocument doc = JsonDocument.Parse(bytes.AsMemory(20, (int)jsonChunkLength));
        var namesByIndex = new List<string>();
        var rawNodes = new List<(string Name, bool HasMesh, int[] Children)>();
        if (doc.RootElement.TryGetProperty("nodes", out JsonElement nodesEl)
            && nodesEl.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement node in nodesEl.EnumerateArray())
            {
                string name = node.TryGetProperty("name", out JsonElement nameEl)
                    ? nameEl.GetString() ?? string.Empty
                    : string.Empty;
                bool hasMesh = node.TryGetProperty("mesh", out _);
                int[] children = [];
                if (node.TryGetProperty("children", out JsonElement chEl)
                    && chEl.ValueKind == JsonValueKind.Array)
                {
                    var list = new List<int>();
                    foreach (JsonElement c in chEl.EnumerateArray())
                    {
                        list.Add(c.GetInt32());
                    }
                    children = list.ToArray();
                }

                namesByIndex.Add(name);
                rawNodes.Add((name, hasMesh, children));
            }
        }

        var map = new Dictionary<string, GlbNodeInfo>(StringComparer.Ordinal);
        foreach ((string name, bool hasMesh, int[] children) in rawNodes)
        {
            if (string.IsNullOrEmpty(name))
            {
                continue;
            }

            string[] childNames = new string[children.Length];
            for (int i = 0; i < children.Length; i++)
            {
                childNames[i] = children[i] >= 0 && children[i] < namesByIndex.Count
                    ? namesByIndex[children[i]]
                    : string.Empty;
            }

            map[name] = new GlbNodeInfo(name, hasMesh, childNames);
        }

        return map;
    }

    private static void AssertUnitAxis(FleetExteriorKinematicsModel.Vec3F axis, string label)
    {
        Assert.True(float.IsFinite(axis.X) && float.IsFinite(axis.Y) && float.IsFinite(axis.Z), $"{label} non-finite");
        float len = MathF.Sqrt(axis.X * axis.X + axis.Y * axis.Y + axis.Z * axis.Z);
        Assert.InRange(len, 0.999f, 1.001f);
    }

    private static void AssertFiniteVec(FleetExteriorKinematicsModel.Vec3F v, string label)
    {
        Assert.True(float.IsFinite(v.X) && float.IsFinite(v.Y) && float.IsFinite(v.Z), $"{label} non-finite");
    }

    [Fact]
    public void SpitfireMk9InvarianceAndAll25OtherAircraftOptIn()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(aircraftRoot);
        Assert.Equal(47, catalog.Length);

        Assert.False(FleetExteriorKinematicsModel.UsesFleetLivingExterior("spitfire-mk9"));
        Assert.False(FleetExteriorKinematicsModel.UsesFleetLivingExterior(""));
        Assert.False(FleetExteriorKinematicsModel.UsesFleetLivingExterior(null));
        Assert.False(FleetExteriorKinematicsModel.UsesFleetLivingExterior("unknown-type"));

        // Verify AircraftVisual keeps Spitfire Mk IX showcase exterior opt-in strictly separate.
        string visualPath = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "game", "scripts", "AircraftVisual.cs"));
        Assert.True(File.Exists(visualPath), $"Missing AircraftVisual.cs at {visualPath}");
        string visualSource = File.ReadAllText(visualPath);
        Assert.Contains("\"spitfire-mk9\"", visualSource);
        Assert.Contains("UsesShowcaseExterior(string aircraftId)", visualSource);
        Assert.Contains("UsesFleetLivingExterior(string aircraftId)", visualSource);

        int fleetCount = 0;
        foreach (AircraftCatalogEntry entry in catalog)
        {
            if (string.Equals(entry.Id, "spitfire-mk9", StringComparison.Ordinal))
            {
                Assert.False(FleetExteriorKinematicsModel.UsesFleetLivingExterior(entry.Id));
            }
            else
            {
                Assert.True(FleetExteriorKinematicsModel.UsesFleetLivingExterior(entry.Id), $"{entry.Id} must opt into fleet living exterior");
                fleetCount++;
            }
        }

        Assert.Equal(46, fleetCount);
    }

    [Fact]
    public void All26Lod0GlbsHaveBoundableControlSurfacesAndTwinRudderSafety()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(aircraftRoot);
        Assert.Equal(47, catalog.Length);

        var expectedTwinTail = new HashSet<string>(StringComparer.Ordinal)
        {
            "b24j", "b25j", "bf110-g4", "halifax-b3", "lancaster-b1", "p38j", "pe2", "tu2",
        };

        foreach (AircraftCatalogEntry entry in catalog)
        {
            string id = entry.Id;
            string glbPath = Path.Combine(RepoRoot(), "game", "assets", "aircraft", id, "model", $"{id}_lod0.glb");
            Assert.True(File.Exists(glbPath), $"Missing LOD0 GLB for {id}: {glbPath}");

            Dictionary<string, GlbNodeInfo> nodes = ParseGlbNodes(glbPath);

            // Every flyable aircraft must have AileronL/R and ElevatorL/R.
            Assert.True(nodes.ContainsKey("AileronL"), $"{id} missing AileronL");
            Assert.True(nodes.ContainsKey("AileronR"), $"{id} missing AileronR");
            Assert.True(nodes.ContainsKey("ElevatorL"), $"{id} missing ElevatorL");
            Assert.True(nodes.ContainsKey("ElevatorR"), $"{id} missing ElevatorR");

            bool glbHasTwinRudders = nodes.ContainsKey("RudderL") && nodes.ContainsKey("RudderR");
            if (expectedTwinTail.Contains(id))
            {
                Assert.True(glbHasTwinRudders, $"{id} expected twin rudders RudderL/RudderR in GLB");
                Assert.True(nodes.TryGetValue("Rudder", out GlbNodeInfo parentRudder), $"{id} expected parent Rudder");
                Assert.False(parentRudder.HasMesh, $"{id} parent Rudder must be mesh-less container above RudderL/RudderR");
                Assert.Contains("RudderL", parentRudder.ChildNames);
                Assert.Contains("RudderR", parentRudder.ChildNames);
            }
            else
            {
                Assert.False(glbHasTwinRudders, $"{id} unexpectedly has twin rudders");
                Assert.True(nodes.ContainsKey("Rudder"), $"{id} missing single Rudder");
            }

            if (string.Equals(id, "spitfire-mk9", StringComparison.Ordinal))
            {
                continue;
            }

            FleetExteriorKinematicsModel.KinematicsProfile profile = FleetExteriorKinematicsModel.ResolveProfile(id);
            Assert.Equal(expectedTwinTail.Contains(id), profile.HasTwinRudder);

            // Validate bounds and normalized axes.
            Assert.InRange(profile.AileronUpDeg, 15.0f, 30.0f);
            Assert.InRange(profile.AileronDownDeg, 10.0f, 26.0f);
            Assert.InRange(profile.ElevatorUpDeg, 10.0f, 32.0f);
            Assert.InRange(profile.ElevatorDownDeg, 10.0f, 28.0f);
            if (profile.DragRudders.HasDragRudders)
            {
                Assert.Equal(0.0f, profile.RudderMaxDeg);
                Assert.InRange(profile.DragRudders.MaxDeg, 40.0f, 65.0f);
                AssertUnitAxis(profile.DragRudders.UpperLeft.Axis, $"{id}.DragRudderUpperL.Axis");
                AssertUnitAxis(profile.DragRudders.LowerLeft.Axis, $"{id}.DragRudderLowerL.Axis");
                AssertUnitAxis(profile.DragRudders.UpperRight.Axis, $"{id}.DragRudderUpperR.Axis");
                AssertUnitAxis(profile.DragRudders.LowerRight.Axis, $"{id}.DragRudderLowerR.Axis");
                Assert.True(nodes.ContainsKey("DragRudderUpperL"), $"{id} missing DragRudderUpperL in GLB");
                Assert.True(nodes.ContainsKey("DragRudderLowerL"), $"{id} missing DragRudderLowerL in GLB");
                Assert.True(nodes.ContainsKey("DragRudderUpperR"), $"{id} missing DragRudderUpperR in GLB");
                Assert.True(nodes.ContainsKey("DragRudderLowerR"), $"{id} missing DragRudderLowerR in GLB");
            }
            else
            {
                Assert.InRange(profile.RudderMaxDeg, 20.0f, 32.0f);
            }
            Assert.True(profile.FlapMaxDeg == 0.0f || (profile.FlapMaxDeg >= 30.0f && profile.FlapMaxDeg <= 90.0f),
                $"{id}: unexpected FlapMaxDeg {profile.FlapMaxDeg}");

            AssertUnitAxis(profile.AileronLeft.Axis, $"{id}.AileronLeft.Axis");
            AssertUnitAxis(profile.AileronRight.Axis, $"{id}.AileronRight.Axis");
            AssertUnitAxis(profile.ElevatorLeft.Axis, $"{id}.ElevatorLeft.Axis");
            AssertUnitAxis(profile.ElevatorRight.Axis, $"{id}.ElevatorRight.Axis");
            AssertUnitAxis(profile.FlapLeft.Axis, $"{id}.FlapLeft.Axis");
            AssertUnitAxis(profile.FlapRight.Axis, $"{id}.FlapRight.Axis");
            AssertUnitAxis(profile.RudderLeftOrSingle.Axis, $"{id}.RudderLeftOrSingle.Axis");
            AssertUnitAxis(profile.RudderRight.Axis, $"{id}.RudderRight.Axis");
            Assert.True(profile.AileronLeft.Axis.X > 0.85f, $"{id} AileronLeft axis must point +X");
            Assert.True(profile.AileronRight.Axis.X > 0.85f, $"{id} AileronRight axis must point +X");
            Assert.True(profile.ElevatorLeft.Axis.X > 0.85f, $"{id} ElevatorLeft axis must point +X");
            Assert.True(profile.ElevatorRight.Axis.X > 0.85f, $"{id} ElevatorRight axis must point +X");
            Assert.True(profile.FlapLeft.Axis.X > 0.85f, $"{id} FlapLeft axis must point +X");
            Assert.True(profile.FlapRight.Axis.X > 0.85f, $"{id} FlapRight axis must point +X");
            Assert.True(profile.RudderLeftOrSingle.Axis.Y > 0.90f, $"{id} Rudder axis must point +Y");
            Assert.True(profile.RudderRight.Axis.Y > 0.90f, $"{id} RudderR axis must point +Y");

            AssertFiniteVec(profile.AileronLeft.Pivot, $"{id}.AileronLeft.Pivot");
            AssertFiniteVec(profile.ElevatorLeft.Pivot, $"{id}.ElevatorLeft.Pivot");
            AssertFiniteVec(profile.RudderLeftOrSingle.Pivot, $"{id}.RudderLeftOrSingle.Pivot");
            AssertFiniteVec(profile.RudderRight.Pivot, $"{id}.RudderRight.Pivot");

            // Radiator flap binding parity against GLB.
            if (profile.Radiator.HasRadiator)
            {
                AssertUnitAxis(profile.Radiator.Hinge.Axis, $"{id}.Radiator.Axis");
                Assert.InRange(profile.Radiator.MaxDeg, 15.0f, 35.0f);
                if (profile.Radiator.IsSingleCenter)
                {
                    Assert.True(nodes.ContainsKey("RadiatorFlap"), $"{id} missing RadiatorFlap in GLB");
                }
                else
                {
                    Assert.True(nodes.ContainsKey("RadiatorFlapL"), $"{id} missing RadiatorFlapL in GLB");
                    Assert.True(nodes.ContainsKey("RadiatorFlapR"), $"{id} missing RadiatorFlapR in GLB");
                }
            }

            // Dedicated wheel binding parity against GLB.
            if (profile.MainWheelLeft.Enabled)
            {
                AssertUnitAxis(profile.MainWheelLeft.AxleAxis, $"{id}.MainWheelLeft.AxleAxis");
                AssertUnitAxis(profile.MainWheelRight.AxleAxis, $"{id}.MainWheelRight.AxleAxis");
                Assert.InRange(profile.MainWheelLeft.RadiusM, 0.20f, 0.90f);
                Assert.True(
                    nodes.ContainsKey("GearWheelL") || nodes.ContainsKey("GearTyreMainL"),
                    $"{id} enabled MainWheelLeft but GLB has neither GearWheelL nor GearTyreMainL");
                Assert.True(
                    nodes.ContainsKey("GearWheelR") || nodes.ContainsKey("GearTyreMainR"),
                    $"{id} enabled MainWheelRight but GLB has neither GearWheelR nor GearTyreMainR");
            }

            if (profile.ThirdWheel.Enabled)
            {
                AssertUnitAxis(profile.ThirdWheel.AxleAxis, $"{id}.ThirdWheel.AxleAxis");
                Assert.InRange(profile.ThirdWheel.RadiusM, 0.06f, 0.60f);
                Assert.True(
                    nodes.ContainsKey("GearWheelTail") || nodes.ContainsKey("GearTailWheel")
                    || nodes.ContainsKey("GearNoseWheel") || nodes.ContainsKey("GearTyreTail"),
                    $"{id} enabled ThirdWheel but GLB has no dedicated third wheel node");
            }

            // Verified sliding canopy parity against GLB.
            if (profile.SlidingCanopyTravelM > 0.0f)
            {
                Assert.InRange(profile.SlidingCanopyTravelM, 0.35f, 0.65f);
                Assert.True(nodes.ContainsKey("CanopyHood"), $"{id} sliding canopy enabled without CanopyHood in GLB");
            }
        }
    }

    [Fact]
    public void SideHingedAndFixedCanopiesNeverSlideWhileVerifiedRearSlidingCanopiesAreBounded()
    {
        string[] neverSlide =
        [
            "bf109-f2", "bf109-g6", "bf109-k4", "me262-a1a", "fw190-a8", "fw190-d9", "mosquito-fb6",
            "b17g", "b24j", "b25j", "b26b", "a20g", "ar234-b2", "bf110-g4",
            "c47", "halifax-b3", "he111-h16", "ju52-3m", "ju88-a4", "lancaster-b1",
            "p38j", "p39q", "p47b", "wellington-bx", "ho229-v3", "me163-b1a", "pe2", "il4", "tu2",
        ];

        foreach (string id in neverSlide)
        {
            var profile = FleetExteriorKinematicsModel.ResolveProfile(id);
            Assert.Equal(0.0f, profile.SlidingCanopyTravelM);

            var state = default(SpitfireExteriorMotionModel.CanopyState);
            float offset = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
                in profile, ref state, 0.5, onGround: true, speedMs: 0.0, engineRpm: 0.0,
                SpitfireExteriorMotionModel.CanopyOverrideMode.ForceOpen);
            Assert.Equal(0.0f, offset);
            Assert.Equal(0.0f, state.OpenFraction);
        }

        string[] verifiedSliding = ["hurricane-mk2b", "il2m3", "la5fn", "la7", "yak1", "yak9", "yak3", "p47d-25", "p51d-25", "spitfire-mk2a", "spitfire-mk14", "tempest-v", "typhoon-1b"];
        foreach (string id in verifiedSliding)
        {
            var profile = FleetExteriorKinematicsModel.ResolveProfile(id);
            Assert.InRange(profile.SlidingCanopyTravelM, 0.45f, 0.60f);

            var state = default(SpitfireExteriorMotionModel.CanopyState);
            // Parked on ground -> opens to full rail travel.
            float openOffset = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
                in profile, ref state, 0.0, onGround: true, speedMs: 0.0, engineRpm: 0.0);
            Assert.Equal(profile.SlidingCanopyTravelM, openOffset, precision: 5);

            // Accelerating airborne -> smoothly closes over ~1.25 s.
            float midOffset = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
                in profile, ref state, 0.25, onGround: false, speedMs: 80.0, engineRpm: 2400.0);
            Assert.True(midOffset > 0.0f && midOffset < openOffset, $"{id} should slide smoothly");

            for (int step = 0; step < 10; step++)
            {
                midOffset = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
                    in profile, ref state, 0.25, onGround: false, speedMs: 80.0, engineRpm: 2400.0);
            }
            Assert.Equal(0.0f, midOffset, precision: 5);
        }
    }

    [Fact]
    public void ControlSurfaceSignConventionsDifferentialAndSanitization()
    {
        var p51 = FleetExteriorKinematicsModel.ResolveProfile("p51d-25");

        // Roll right (+1): port aileron TE DOWN (+DownDeg), starboard TE UP (-UpDeg), differential |R| > |L|.
        var rollRight = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in p51, 0.0, +1.0, 0.0);
        Assert.Equal(+p51.AileronDownDeg, rollRight.AileronLeftDeg, precision: 4);
        Assert.Equal(-p51.AileronUpDeg, rollRight.AileronRightDeg, precision: 4);
        Assert.True(MathF.Abs(rollRight.AileronRightDeg) > MathF.Abs(rollRight.AileronLeftDeg));

        // Roll left (-1): port aileron TE UP (-UpDeg), starboard TE DOWN (+DownDeg).
        var rollLeft = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in p51, 0.0, -1.0, 0.0);
        Assert.Equal(-p51.AileronUpDeg, rollLeft.AileronLeftDeg, precision: 4);
        Assert.Equal(+p51.AileronDownDeg, rollLeft.AileronRightDeg, precision: 4);

        // Pitch up (+1): both elevators TE UP (-UpDeg).
        var pitchUp = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in p51, +1.0, 0.0, 0.0);
        Assert.Equal(-p51.ElevatorUpDeg, pitchUp.ElevatorLeftDeg, precision: 4);
        Assert.Equal(-p51.ElevatorUpDeg, pitchUp.ElevatorRightDeg, precision: 4);

        // Pitch down (-1): both elevators TE DOWN (+DownDeg).
        var pitchDown = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in p51, -1.0, 0.0, 0.0);
        Assert.Equal(+p51.ElevatorDownDeg, pitchDown.ElevatorLeftDeg, precision: 4);
        Assert.Equal(+p51.ElevatorDownDeg, pitchDown.ElevatorRightDeg, precision: 4);

        // Yaw right (+1): rudder TE RIGHT (+RudderMaxDeg about +Y).
        var yawRight = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in p51, 0.0, 0.0, +1.0);
        Assert.Equal(+p51.RudderMaxDeg, yawRight.RudderDeg, precision: 4);

        // NaN / Infinity inputs sanitize cleanly to 0; out-of-range clamps cleanly.
        var nonFinite = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(
            in p51, double.NaN, double.PositiveInfinity, double.NegativeInfinity);
        Assert.Equal(0.0f, nonFinite.AileronLeftDeg);
        Assert.Equal(0.0f, nonFinite.AileronRightDeg);
        Assert.Equal(0.0f, nonFinite.ElevatorLeftDeg);
        Assert.Equal(0.0f, nonFinite.ElevatorRightDeg);
        Assert.Equal(0.0f, nonFinite.RudderDeg);

        var clamped = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in p51, 5.0, -5.0, 5.0);
        Assert.Equal(-p51.ElevatorUpDeg, clamped.ElevatorLeftDeg, precision: 4);
        Assert.Equal(-p51.AileronUpDeg, clamped.AileronLeftDeg, precision: 4);
        Assert.Equal(+p51.RudderMaxDeg, clamped.RudderDeg, precision: 4);
    }

    [Fact]
    public void PivotCompensationKeepsTwinRudderAndHornBalanceHingeLinesFixed()
    {
        string[] pivotedTypes = ["lancaster-b1", "b24j", "halifax-b3", "bf110-g4", "p38j"];
        foreach (string id in pivotedTypes)
        {
            var profile = FleetExteriorKinematicsModel.ResolveProfile(id);
            float rad = 24.0f * (MathF.PI / 180.0f);

            var pL = profile.RudderLeftOrSingle.Pivot;
            var axL = profile.RudderLeftOrSingle.Axis;
            var compL = FleetExteriorKinematicsModel.ComputePivotCompensationLocal(pL, axL, rad);
            var movedL = FleetExteriorKinematicsModel.RotateVector(pL, axL, rad);
            Assert.Equal(pL.X, movedL.X + compL.X, precision: 4);
            Assert.Equal(pL.Y, movedL.Y + compL.Y, precision: 4);
            Assert.Equal(pL.Z, movedL.Z + compL.Z, precision: 4);

            var pR = profile.RudderRight.Pivot;
            var axR = profile.RudderRight.Axis;
            var compR = FleetExteriorKinematicsModel.ComputePivotCompensationLocal(pR, axR, rad);
            var movedR = FleetExteriorKinematicsModel.RotateVector(pR, axR, rad);
            Assert.Equal(pR.X, movedR.X + compR.X, precision: 4);
            Assert.Equal(pR.Y, movedR.Y + compR.Y, precision: 4);
            Assert.Equal(pR.Z, movedR.Z + compR.Z, precision: 4);
        }
    }

    [Fact]
    public void RadiatorFlapsAndRollingWheelsRespondPhysically()
    {
        var k4 = FleetExteriorKinematicsModel.ResolveProfile("bf109-k4");
        var mk14 = FleetExteriorKinematicsModel.ResolveProfile("spitfire-mk14");
        var typhoon = FleetExteriorKinematicsModel.ResolveProfile("typhoon-1b");
        var b17 = FleetExteriorKinematicsModel.ResolveProfile("b17g");

        Assert.Equal(0.0f, FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(in b17, 115.0, true, 0.0, 1.0));
        Assert.Equal(0.0f, FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(in k4, 70.0, false, 120.0, 0.5));
        float k4Hot = FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(in k4, 115.0, false, 120.0, 0.5);
        Assert.Equal(k4.Radiator.MaxDeg, k4Hot, precision: 4);
        float mk14Ground = FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(in mk14, 70.0, true, 5.0, 0.5);
        Assert.InRange(mk14Ground, 20.0f, mk14.Radiator.MaxDeg);
        float tyManual = FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(in typhoon, 70.0, false, 120.0, 1.0);
        Assert.Equal(typhoon.Radiator.MaxDeg, tyManual, precision: 4);

        // Rolling wheel spins negative for forward ground speed and spins down airborne.
        var wheelState = default(SpitfireExteriorMotionModel.WheelSpinState);
        float angle1 = FleetExteriorKinematicsModel.StepWheelSpinRad(
            b17.MainWheelLeft, ref wheelState, 0.1, forwardSpeedMs: 30.0,
            wheelInContact: true, brake: 0.0, gearPosition: 1.0);
        Assert.True(angle1 < 0.0f && wheelState.AngularVelocityRadPerSec < -40.0f);

        float omegaBeforeAir = MathF.Abs(wheelState.AngularVelocityRadPerSec);
        _ = FleetExteriorKinematicsModel.StepWheelSpinRad(
            b17.MainWheelLeft, ref wheelState, 0.25, forwardSpeedMs: 50.0,
            wheelInContact: false, brake: 0.0, gearPosition: 1.0);
        Assert.True(MathF.Abs(wheelState.AngularVelocityRadPerSec) < omegaBeforeAir);
    }

    [Fact]
    public void Wave3bKinematicsSweptFlapsElevonsAndHo229DragRudders()
    {
        (string Id, float FlapMaxDeg, float MainWheelM, float ThirdWheelM)[] wave3b =
        [
            ("hurricane-mk2b", 80.0f, 0.340f, 0.142f),
            ("spitfire-mk2a", 85.0f, 0.302f, 0.128f),
            ("bf109-f2", 40.0f, 0.340f, 0.140f),
            ("wellington-bx", 70.0f, 0.650f, 0.260f),
            ("pe2", 45.0f, 0.450f, 0.230f),
            ("il4", 45.0f, 0.500f, 0.240f),
            ("tu2", 45.0f, 0.500f, 0.210f),
            ("me163-b1a", 55.0f, 0.280f, 0.140f),
            ("ho229-v3", 50.0f, 0.377f, 0.488f),
        ];

        foreach ((string id, float flapMaxDeg, float mainWheelM, float thirdWheelM) in wave3b)
        {
            var p = FleetExteriorKinematicsModel.ResolveProfile(id);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.AileronLeft.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.AileronRight.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.ElevatorLeft.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.ElevatorRight.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.FlapLeft.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.FlapRight.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.RudderLeftOrSingle.Pivot);
            Assert.Equal(flapMaxDeg, FleetExteriorKinematicsModel.ComputeFlapDeg(in p, 1.0), precision: 3);
            Assert.Equal(0.0f, FleetExteriorKinematicsModel.ComputeFlapDeg(in p, 0.0), precision: 3);
            Assert.Equal(mainWheelM, p.MainWheelLeft.RadiusM, precision: 3);
            Assert.Equal(thirdWheelM, p.ThirdWheel.RadiusM, precision: 3);
        }

        // Bf 109 F-2 must have its own dedicated profile, not alias Bf 109 G-6.
        var f2 = FleetExteriorKinematicsModel.ResolveProfile("bf109-f2");
        var g6 = FleetExteriorKinematicsModel.ResolveProfile("bf109-g6");
        Assert.NotEqual(g6, f2);
        Assert.Equal(22.7f, f2.AileronUpDeg, precision: 3);
        Assert.Equal(11.3f, f2.AileronDownDeg, precision: 3);

        // Ho 229 V3: inert center Rudder + wingtip clamshell drag rudders opening on yaw-inside wingtip.
        var ho = FleetExteriorKinematicsModel.ResolveProfile("ho229-v3");
        Assert.True(ho.DragRudders.HasDragRudders);
        Assert.Equal(0.0f, FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in ho, 0.0, 0.0, 1.0).RudderDeg);

        var dragZero = FleetExteriorKinematicsModel.ComputeDragRuddersDeg(in ho, 0.0);
        Assert.Equal(0.0f, dragZero.UpperLeftDeg);
        Assert.Equal(0.0f, dragZero.LowerLeftDeg);
        Assert.Equal(0.0f, dragZero.UpperRightDeg);
        Assert.Equal(0.0f, dragZero.LowerRightDeg);

        // Yaw left (-1): port upper opens UP (-60 deg), port lower opens DOWN (+60 deg), starboard flush.
        var dragLeft = FleetExteriorKinematicsModel.ComputeDragRuddersDeg(in ho, -1.0);
        Assert.Equal(-60.0f, dragLeft.UpperLeftDeg, precision: 3);
        Assert.Equal(+60.0f, dragLeft.LowerLeftDeg, precision: 3);
        Assert.Equal(0.0f, dragLeft.UpperRightDeg);
        Assert.Equal(0.0f, dragLeft.LowerRightDeg);

        // Yaw right (+1): starboard upper opens UP (-60 deg), starboard lower opens DOWN (+60 deg), port flush.
        var dragRight = FleetExteriorKinematicsModel.ComputeDragRuddersDeg(in ho, +1.0);
        Assert.Equal(0.0f, dragRight.UpperLeftDeg);
        Assert.Equal(0.0f, dragRight.LowerLeftDeg);
        Assert.Equal(-60.0f, dragRight.UpperRightDeg, precision: 3);
        Assert.Equal(+60.0f, dragRight.LowerRightDeg, precision: 3);

        // Ho 229 & Me 163 elevons mix roll + pitch cleanly and clamp to mechanical stops.
        var hoRoll = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in ho, 0.0, +1.0, 0.0);
        Assert.Equal(+16.0f, hoRoll.AileronLeftDeg, precision: 3);
        Assert.Equal(-20.0f, hoRoll.AileronRightDeg, precision: 3);
        var hoPitchUp = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in ho, +1.0, 0.0, 0.0);
        Assert.Equal(-20.0f, hoPitchUp.AileronLeftDeg, precision: 3);
        Assert.Equal(-20.0f, hoPitchUp.AileronRightDeg, precision: 3);
        Assert.Equal(-22.0f, hoPitchUp.ElevatorLeftDeg, precision: 3);
        var hoCombined = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in ho, +1.0, +1.0, 0.0);
        Assert.Equal(-24.0f, hoCombined.AileronRightDeg, precision: 3);

        var komet = FleetExteriorKinematicsModel.ResolveProfile("me163-b1a");
        var kometRoll = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in komet, 0.0, +1.0, 0.0);
        Assert.Equal(+14.0f, kometRoll.AileronLeftDeg, precision: 3);
        Assert.Equal(-18.0f, kometRoll.AileronRightDeg, precision: 3);
        Assert.Equal(0.0f, kometRoll.ElevatorLeftDeg, precision: 3);
        var kometPitchUp = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in komet, +1.0, 0.0, 0.0);
        Assert.Equal(-20.0f, kometPitchUp.AileronLeftDeg, precision: 3);
        Assert.Equal(-20.0f, kometPitchUp.AileronRightDeg, precision: 3);
        Assert.Equal(-12.0f, kometPitchUp.ElevatorLeftDeg, precision: 3);
    }

    [Fact]
    public void SteadyStateEvaluationAllocatesZeroBytes()
    {
        string[] ids = FleetExhaustAndPropModel.All26Aircraft;
        var canopyState = default(SpitfireExteriorMotionModel.CanopyState);
        var wheelState = default(SpitfireExteriorMotionModel.WheelSpinState);
        float sink = 0.0f;

        void RunPass()
        {
            for (int i = 0; i < ids.Length; i++)
            {
                string id = ids[i];
                if (!FleetExteriorKinematicsModel.UsesFleetLivingExterior(id))
                {
                    continue;
                }

                var profile = FleetExteriorKinematicsModel.ResolveProfile(id);
                var cs = FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(in profile, 0.45, -0.65, 0.35);
                float flp = FleetExteriorKinematicsModel.ComputeFlapDeg(in profile, 0.5);
                var dr = FleetExteriorKinematicsModel.ComputeDragRuddersDeg(in profile, 0.35);
                float rad = FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(in profile, 102.0, false, 95.0, 0.5);
                float can = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
                    in profile, ref canopyState, 0.016, onGround: false, speedMs: 95.0, engineRpm: 2400.0);
                float whl = FleetExteriorKinematicsModel.StepWheelSpinRad(
                    profile.MainWheelLeft, ref wheelState, 0.016, 25.0, true, 0.0, 1.0);
                var comp = FleetExteriorKinematicsModel.ComputePivotCompensationLocal(
                    profile.RudderLeftOrSingle.Pivot, profile.RudderLeftOrSingle.Axis, 0.3f);
                var gearSpec = FleetExteriorKinematicsModel.ResolveGearKinematics(id);
                var gL = FleetExteriorKinematicsModel.ComputeMainGearPose(in gearSpec, 0.4, false, true, false, true);
                var gT = FleetExteriorKinematicsModel.ComputeTailGearPose(in gearSpec, 0.4, false, true, true);
                sink += cs.AileronLeftDeg + cs.AileronRightDeg + cs.ElevatorLeftDeg + cs.RudderDeg
                    + flp + dr.UpperLeftDeg + dr.LowerRightDeg
                    + rad + can + whl + comp.X + comp.Y + comp.Z
                    + gL.RotationDeg + gL.ScaleY + gT.RotationDeg + gT.OffsetY;
            }
        }

        // Warm up JIT.
        RunPass();
        long allocated = AllocationProbe.MinAllocatedBytes(RunPass);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }

    [Fact]
    public void P47bWheelSpinCentersAreZeroLocalAndP47dAileronHingeIsCalibratedAndSymmetric()
    {
        // P-47B GearWheelL/R/Tail meshes are repivoted at local [0, 0, 0] under wheel-center
        // empties; world-coordinate LocalCenter offsets would make wheels orbit metres off-axle.
        var p47b = FleetExteriorKinematicsModel.ResolveProfile("p47b");
        Assert.True(p47b.MainWheelLeft.Enabled);
        Assert.True(p47b.MainWheelRight.Enabled);
        Assert.True(p47b.ThirdWheel.Enabled);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p47b.MainWheelLeft.LocalCenter);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p47b.MainWheelRight.LocalCenter);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p47b.ThirdWheel.LocalCenter);
        Assert.Equal(0.425f, p47b.MainWheelLeft.RadiusM, precision: 3);
        Assert.Equal(0.425f, p47b.MainWheelRight.RadiusM, precision: 3);
        Assert.Equal(0.172f, p47b.ThirdWheel.RadiusM, precision: 3);

        // Zero local pivot means zero translation compensation when rolling.
        var compMain = FleetExteriorKinematicsModel.ComputePivotCompensationLocal(
            p47b.MainWheelLeft.LocalCenter, p47b.MainWheelLeft.AxleAxis, -1.25f);
        var compTail = FleetExteriorKinematicsModel.ComputePivotCompensationLocal(
            p47b.ThirdWheel.LocalCenter, p47b.ThirdWheel.AxleAxis, -2.50f);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, compMain);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, compTail);

        // P-47D-25 aileron hinge matches calibrated swept axis (no 2.41 deg skew) and mirrors L->R cleanly.
        var p47d = FleetExteriorKinematicsModel.ResolveProfile("p47d-25");
        Assert.InRange(p47d.AileronLeft.Axis.X, 0.945f, 0.955f);
        Assert.InRange(p47d.AileronLeft.Axis.Y, -0.105f, -0.092f);
        Assert.InRange(p47d.AileronLeft.Axis.Z, 0.290f, 0.305f);
        Assert.Equal(p47d.AileronLeft.Axis.X, p47d.AileronRight.Axis.X, precision: 5);
        Assert.Equal(-p47d.AileronLeft.Axis.Y, p47d.AileronRight.Axis.Y, precision: 5);
        Assert.Equal(-p47d.AileronLeft.Axis.Z, p47d.AileronRight.Axis.Z, precision: 5);
        Assert.Equal(-p47d.AileronLeft.Pivot.X, p47d.AileronRight.Pivot.X, precision: 5);
        Assert.Equal(p47d.AileronLeft.Pivot.Y, p47d.AileronRight.Pivot.Y, precision: 5);
        Assert.Equal(p47d.AileronLeft.Pivot.Z, p47d.AileronRight.Pivot.Z, precision: 5);
        Assert.Equal(0.50f, p47d.SlidingCanopyTravelM, precision: 3);

        // P-38J rebuilt ElevatorL/R & FlapL/R hinge axes (zero pivot, mirrored L->R).
        var p38j = FleetExteriorKinematicsModel.ResolveProfile("p38j");
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.UnitX, p38j.ElevatorLeft.Axis);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p38j.ElevatorLeft.Pivot);
        Assert.InRange(p38j.FlapLeft.Axis.X, 0.985f, 0.990f);
        Assert.InRange(p38j.FlapLeft.Axis.Y, -0.097f, -0.090f);
        Assert.InRange(p38j.FlapLeft.Axis.Z, 0.120f, 0.128f);
        Assert.Equal(p38j.FlapLeft.Axis.X, p38j.FlapRight.Axis.X, precision: 5);
        Assert.Equal(-p38j.FlapLeft.Axis.Y, p38j.FlapRight.Axis.Y, precision: 5);
        Assert.Equal(-p38j.FlapLeft.Axis.Z, p38j.FlapRight.Axis.Z, precision: 5);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p38j.FlapLeft.Pivot);
    }

    [Fact]
    public void FixedGearLegsNeverHideOnGearUpAndDetachedLegsAlwaysHide()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftDefinition ju52 = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "ju52-3m"));
        AircraftDefinition c47 = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "c47"));
        AircraftDefinition p51 = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "p51d-25"));

        var ju52Mask = GalleryShowcaseModel.ResolveGearRetractableMask(ju52);
        Assert.False(ju52Mask.MainLeft);
        Assert.False(ju52Mask.MainRight);
        Assert.False(ju52Mask.Third);
        Assert.False(ju52Mask.AnyRetractable);

        // Even when Gallery Gear-Up (G) commands gearPosition = 0.0, all 3 Ju 52 legs stay extended & visible.
        foreach (bool ret in new[] { ju52Mask.MainLeft, ju52Mask.MainRight, ju52Mask.Third })
        {
            var gearUp = FleetExteriorKinematicsModel.ResolveGearLegVisualState(0.0, detached: false, retractable: ret);
            Assert.True(gearUp.Visible);
            Assert.Equal(1.0f, gearUp.Extension, precision: 5);
            Assert.Equal(1.0f, gearUp.ScaleY, precision: 5);

            // Battle-damage detachment still hides a fixed leg.
            var detached = FleetExteriorKinematicsModel.ResolveGearLegVisualState(1.0, detached: true, retractable: ret);
            Assert.False(detached.Visible);
        }

        // C-47 main gear retracts while its fixed castoring tailwheel stays extended.
        var c47Mask = GalleryShowcaseModel.ResolveGearRetractableMask(c47);
        Assert.True(c47Mask.MainLeft);
        Assert.True(c47Mask.MainRight);
        Assert.False(c47Mask.Third);
        Assert.False(FleetExteriorKinematicsModel.ResolveGearLegVisualState(0.0, false, c47Mask.MainLeft).Visible);
        var c47TailUp = FleetExteriorKinematicsModel.ResolveGearLegVisualState(0.0, false, c47Mask.Third);
        Assert.True(c47TailUp.Visible);
        Assert.Equal(1.0f, c47TailUp.ScaleY, precision: 5);

        // Retractable fighter (P-51D-25) retracts all 3 legs cleanly.
        var p51Mask = GalleryShowcaseModel.ResolveGearRetractableMask(p51);
        Assert.True(p51Mask.MainLeft && p51Mask.MainRight && p51Mask.Third);
        Assert.False(FleetExteriorKinematicsModel.ResolveGearLegVisualState(0.0, false, p51Mask.MainLeft).Visible);
        Assert.True(FleetExteriorKinematicsModel.ResolveGearLegVisualState(1.0, false, p51Mask.MainLeft).Visible);
    }

    [Fact]
    public void WellingtonBombBayUsesSplitFuselage()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(aircraftRoot);
        Assert.Equal(47, catalog.Length);

        // Verify Wellington bomb-bay runtime wiring scans and cuts FuselageCenter/FuselageRear.
        string bombBayPath = Path.Combine(RepoRoot(), "game", "scripts", "AircraftVisual.BombBay.cs");
        string bombBaySrc = File.ReadAllText(bombBayPath);
        Assert.Contains("\"FuselageCenter\"", bombBaySrc);
        Assert.Contains("\"FuselageRear\"", bombBaySrc);

        string bombBayVisualPath = Path.Combine(RepoRoot(), "game", "scripts", "BombBayVisual.cs");
        string bombBayVisualSrc = File.ReadAllText(bombBayVisualPath);
        Assert.Contains("[\"wellington-bx\"] = new(", bombBayVisualSrc);
        Assert.Contains("[\"pe2\"] = new(", bombBayVisualSrc);
        Assert.Contains("[\"il4\"] = new(", bombBayVisualSrc);
        Assert.Contains("[\"tu2\"] = new(", bombBayVisualSrc);
        Assert.Contains("BottomY: -1.76f", bombBayVisualSrc);
    }

    [Theory]
    [InlineData("yak1", 84.0f, -0.105f, 0.0f)]
    [InlineData("yak9", 77.0f, 0.0f, 16.0f)]
    [InlineData("la5fn", 83.0f, 0.0f, -2.0f)]
    [InlineData("la7", 83.4f, 0.0f, 6.0f)]
    public void LegWithFoldingDoorsShutsItsWellAndNeverLeavesAnOpenHole(string id, float deg, float pin, float yaw)
    {
        var spec = FleetExteriorKinematicsModel.ResolveGearKinematics(id);
        var doors = Assert.NotNull(spec.Doors);

        var down = FleetExteriorKinematicsModel.ComputeFoldingDoorPose(in doors, 1.0, false, true, isRight: true);
        Assert.Equal(new FleetExteriorKinematicsModel.FoldingDoorPose(true, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f), down);

        foreach (bool right in new[] { false, true })
        {
            float side = right ? 1.0f : -1.0f;
            var leg = FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 0.0, false, true, right, false);
            var pose = FleetExteriorKinematicsModel.ComputeFoldingDoorPose(in doors, 0.0, false, true, right);
            Assert.True(leg.ExtendedVisible); // the leg node holds the outer door
            Assert.Equal(-side * deg, leg.RotationDeg, 3);
            Assert.False(pose.LegVisible);
            Assert.Equal(side * 80.0f, pose.InnerDoorDeg, 3);
            Assert.Equal(pin, pose.PinOffsetY, 3);
            Assert.Equal(side * yaw, pose.LegYawDeg, 3);
            Assert.Equal(side * doors.ShiftOutM, pose.LegOffsetX, 3);
            Assert.Equal(doors.ShiftUpM, pose.LegOffsetY, 3);
        }

        // The leg may vanish only behind a shut inner door, and a lost leg takes its brace with it.
        for (double g = 1.0; g >= 0.0; g -= 0.01)
        {
            var pose = FleetExteriorKinematicsModel.ComputeFoldingDoorPose(in doors, g, false, true, true);
            Assert.True(pose.LegVisible || pose.InnerDoorDeg > 79.0f, $"open hole at gear {g:0.00}");
        }

        Assert.False(FleetExteriorKinematicsModel.ComputeFoldingDoorPose(in doors, 1.0, true, true, true).LegVisible);
        Assert.False(FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 1.0, true, true, true, false).ExtendedVisible);
    }

    /// <summary>The builders press the doors flat with the same numbers; a change on one side opens a step.</summary>
    [Theory]
    [InlineData("yak9", "refine_yak9.py")]
    [InlineData("la5fn", "la5fn_refine.py")]
    [InlineData("la7", "refine_la7.py")]
    public void FoldingDoorNumbersMatchTheBuilder(string id, string script)
    {
        var spec = FleetExteriorKinematicsModel.ResolveGearKinematics(id);
        var doors = Assert.NotNull(spec.Doors);
        string line = File.ReadLines(Path.Combine(RepoRoot(), "tools", "blender", script))
            .Single(l => l.StartsWith("FOLD = Fold(", StringComparison.Ordinal));
        float Number(string key) => float.Parse(
            System.Text.RegularExpressions.Regex.Match(line, key + @"=(-?[\d.]+)").Groups[1].Value,
            System.Globalization.CultureInfo.InvariantCulture);

        Assert.Equal(Number("deg"), spec.MainTransitMaxDeg, 3);
        Assert.Equal(Number("yaw_aft"), doors.YawAftDeg, 3);
        Assert.Equal(Number("out"), doors.ShiftOutM, 3);
        Assert.Equal(Number("up"), doors.ShiftUpM, 3);
        Assert.Equal(Number("inner_deg"), doors.InnerDoorDeg, 3);
        Assert.Equal(FleetExteriorKinematicsModel.TailGearRetractMode.ScaleAndHide, spec.TailMode);
    }

    [Fact]
    public void GermanFightersGearKinematicsPreserveFixedTailwheelsSemiRetractFw190AndBindGearStowed()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");

        // Bf 109 F-2, Bf 109 G-6, and Bf 110 G-4 have non-retractable tailwheels that must remain
        // extended & visible in flight (gearPosition = 0.0).
        foreach (string fixedTailId in new[] { "bf109-f2", "bf109-g6", "bf110-g4", "yak1" })
        {
            AircraftDefinition def = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, fixedTailId));
            var mask = GalleryShowcaseModel.ResolveGearRetractableMask(def);
            Assert.True(mask.MainLeft && mask.MainRight, $"{fixedTailId} main gear must retract");
            Assert.False(mask.Third, $"{fixedTailId} tailwheel must be fixed");

            var spec = FleetExteriorKinematicsModel.ResolveGearKinematics(fixedTailId);
            Assert.Equal(FleetExteriorKinematicsModel.TailGearRetractMode.Fixed, spec.TailMode);
            var tailInFlight = FleetExteriorKinematicsModel.ComputeTailGearPose(
                in spec, gearPosition: 0.0, detached: false, retractable: mask.Third, hasStowedMesh: false);
            Assert.True(tailInFlight.ExtendedVisible, $"{fixedTailId} fixed tailwheel must stay visible in flight");
            Assert.False(tailInFlight.StowedVisible);
            Assert.Equal(0.0f, tailInFlight.OffsetY);
            Assert.Equal(1.0f, tailInFlight.ScaleY);
        }

        // Bf 109 main gear swings outward-up (port = -Z, starboard = +Z); Fw 190 / Me 262 / Ho 229
        // swing inward-up (port = +Z, starboard = -Z); Bf 110 swings aft (-X); Me 163 jettisons dolly.
        foreach (string bf109Id in new[] { "bf109-f2", "bf109-g6", "bf109-k4" })
        {
            var spec = FleetExteriorKinematicsModel.ResolveGearKinematics(bf109Id);
            Assert.Equal(FleetExteriorKinematicsModel.MainGearRetractMode.SwingOutwardUp, spec.MainMode);
            var midL = FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 0.5, false, true, isRight: false, hasStowedMesh: true);
            var midR = FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 0.5, false, true, isRight: true, hasStowedMesh: true);
            Assert.True(midL.ExtendedVisible && !midL.StowedVisible);
            Assert.True(midL.RotationDeg < -20.0f, $"{bf109Id} port leg must swing outward (-Z)");
            Assert.True(midR.RotationDeg > 20.0f, $"{bf109Id} starboard leg must swing outward (+Z)");

            var stowedL = FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 0.0, false, true, isRight: false, hasStowedMesh: true);
            Assert.False(stowedL.ExtendedVisible);
            Assert.True(stowedL.StowedVisible);

            // Battle-damage detachment hides both extended and stowed meshes.
            var detachedL = FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 0.0, detached: true, true, isRight: false, hasStowedMesh: true);
            Assert.False(detachedL.ExtendedVisible);
            Assert.False(detachedL.StowedVisible);
        }

        // Bf 109 K-4, Me 262 A-1a, and Ho 229 V3 swing tail/nose gear aft and show GearStowedTail when stowed.
        foreach (string aftTailId in new[] { "bf109-k4", "me262-a1a", "ho229-v3" })
        {
            var spec = FleetExteriorKinematicsModel.ResolveGearKinematics(aftTailId);
            Assert.Equal(FleetExteriorKinematicsModel.TailGearRetractMode.SwingAft, spec.TailMode);
            var midTail = FleetExteriorKinematicsModel.ComputeTailGearPose(in spec, 0.5, false, true, hasStowedMesh: true);
            Assert.True(midTail.ExtendedVisible && !midTail.StowedVisible);
            Assert.True(midTail.RotationDeg < -30.0f, $"{aftTailId} third gear must swing aft (-X)");

            var stowedTail = FleetExteriorKinematicsModel.ComputeTailGearPose(in spec, 0.0, false, true, hasStowedMesh: true);
            Assert.False(stowedTail.ExtendedVisible);
            Assert.True(stowedTail.StowedVisible);
        }

        // Fw 190 A-8 & D-9: inward-up main gear + cable-linked semi-retractable tailwheel staying visible.
        foreach ((string id, float expectedLiftM) in new[] { ("fw190-a8", 0.16f), ("fw190-d9", 0.50f) })
        {
            var spec = FleetExteriorKinematicsModel.ResolveGearKinematics(id);
            Assert.Equal(FleetExteriorKinematicsModel.MainGearRetractMode.SwingInwardUp, spec.MainMode);
            Assert.Equal(FleetExteriorKinematicsModel.TailGearRetractMode.SemiRetractUp, spec.TailMode);
            var midL = FleetExteriorKinematicsModel.ComputeMainGearPose(in spec, 0.5, false, true, isRight: false, hasStowedMesh: true);
            Assert.True(midL.RotationDeg > 30.0f, $"{id} port main gear must swing inward (+Z)");

            var tailInFlight = FleetExteriorKinematicsModel.ComputeTailGearPose(in spec, 0.0, false, true, hasStowedMesh: false);
            Assert.True(tailInFlight.ExtendedVisible, $"{id} semi-retractable tailwheel must stay visible in flight");
            Assert.Equal(expectedLiftM, tailInFlight.OffsetY, precision: 4);

            var tailOnGround = FleetExteriorKinematicsModel.ComputeTailGearPose(in spec, 1.0, false, true, hasStowedMesh: false);
            Assert.True(tailOnGround.ExtendedVisible);
            Assert.Equal(0.0f, tailOnGround.OffsetY, precision: 4);
        }

        // Bf 110 G-4 main gear swings aft (-X); Me 163 B-1a jettisons takeoff dolly cleanly.
        var bf110Spec = FleetExteriorKinematicsModel.ResolveGearKinematics("bf110-g4");
        Assert.Equal(FleetExteriorKinematicsModel.MainGearRetractMode.SwingAft, bf110Spec.MainMode);
        var bf110Mid = FleetExteriorKinematicsModel.ComputeMainGearPose(in bf110Spec, 0.5, false, true, false, true);
        Assert.True(bf110Mid.RotationDeg < -30.0f);

        var kometSpec = FleetExteriorKinematicsModel.ResolveGearKinematics("me163-b1a");
        Assert.Equal(FleetExteriorKinematicsModel.MainGearRetractMode.JettisonDolly, kometSpec.MainMode);
        var kometAir = FleetExteriorKinematicsModel.ComputeMainGearPose(in kometSpec, 0.0, false, true, false, false);
        Assert.False(kometAir.ExtendedVisible);
        Assert.False(kometAir.StowedVisible);
        var kometGround = FleetExteriorKinematicsModel.ComputeMainGearPose(in kometSpec, 1.0, false, true, false, false);
        Assert.True(kometGround.ExtendedVisible);
        Assert.Equal(0.0f, kometGround.RotationDeg);
    }

    [Fact]
    public void GermanFightersCalibratedHingesHaveVerticalBf109G6RudderAndSweptFlaps()
    {
        // Bf 109 G-6 rudder post is vertical (local Z = 0), not tilted 7.5 deg forward by horn balance.
        var g6 = FleetExteriorKinematicsModel.ResolveProfile("bf109-g6");
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.UnitY, g6.RudderLeftOrSingle.Axis);
        Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, g6.RudderLeftOrSingle.Pivot);

        // Calibrated swept flap hinges across Bf 109 G-6/K-4, Fw 190 A-8/D-9, Bf 110 G-4, and Me 262 A-1a.
        foreach (string id in new[] { "bf109-g6", "bf109-k4", "fw190-a8", "fw190-d9", "bf110-g4", "me262-a1a" })
        {
            var p = FleetExteriorKinematicsModel.ResolveProfile(id);
            Assert.True(MathF.Abs(p.FlapLeft.Axis.Y) > 0.05f || MathF.Abs(p.FlapLeft.Axis.Z) > 0.05f,
                $"{id} FlapLeft should use calibrated dihedral/sweep hinge axis, not bare +X");
            Assert.Equal(p.FlapLeft.Axis.X, p.FlapRight.Axis.X, precision: 5);
            Assert.Equal(-p.FlapLeft.Axis.Y, p.FlapRight.Axis.Y, precision: 5);
            Assert.Equal(-p.FlapLeft.Axis.Z, p.FlapRight.Axis.Z, precision: 5);
        }

        // Bf 109 F-2, G-6, and K-4 all use zero-pivot rebuilt surfaces and dihedralled twin RadiatorFlapL/R.
        foreach (string bf109Id in new[] { "bf109-f2", "bf109-g6", "bf109-k4" })
        {
            var p = FleetExteriorKinematicsModel.ResolveProfile(bf109Id);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.AileronLeft.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.FlapLeft.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.ElevatorLeft.Pivot);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.RudderLeftOrSingle.Pivot);
            Assert.True(p.Radiator.HasRadiator && !p.Radiator.IsSingleCenter);
            Assert.Equal(FleetExteriorKinematicsModel.Vec3F.Zero, p.Radiator.Hinge.Pivot);
            Assert.Equal(p.Radiator.Hinge.Axis.X, p.Radiator.RightHinge.Axis.X, precision: 5);
            Assert.Equal(-p.Radiator.Hinge.Axis.Y, p.Radiator.RightHinge.Axis.Y, precision: 5);
        }

        // Contract nodes in AircraftVisual.LoadingAndLods.cs must protect GearStowedL/R/Tail from static merge.
        string loadingSrc = File.ReadAllText(
            Path.Combine(RepoRoot(), "game", "scripts", "AircraftVisual.LoadingAndLods.cs"));
        Assert.Contains("\"GearStowedL\"", loadingSrc);
        Assert.Contains("\"GearStowedR\"", loadingSrc);
        Assert.Contains("\"GearStowedTail\"", loadingSrc);
    }
}
