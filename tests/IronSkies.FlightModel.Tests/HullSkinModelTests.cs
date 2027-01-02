using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Combat;
using IronSkies.Game;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// The exterior skin is single-sided. A painted part that the cockpit hull liner skips is a hole for the
/// pilot, and `--cockpit-audit` uses the same rule, so it would not show that hole either.
/// </summary>
public class HullSkinModelTests
{
    /// <summary>
    /// Painted parts at the top of a model that move or are hidden in cockpit view. A name that is new
    /// here must be such a part; hull skin belongs in the liner.
    /// </summary>
    private static readonly string[] MovingTopLevelParts =
    {
        "Aileron", "Elevator", "Flap", "Rudder", "DragRudder", "RadiatorFlap",
        "CanopyFrameLegacy", "WindscreenFrame", "RearCanopyFrame",
    };

    /// <summary>Nodes that carry painted parts which move: doors, spinners, hoods.</summary>
    private static readonly string[] MovingParents =
    {
        "Gear", "Aileron", "Elevator", "Flap", "Rudder", "RadiatorFlap", "Propeller", "Canopy",
    };

    [Fact]
    public void EveryPaintedPartOfEveryAircraftIsLinedOrMoves()
    {
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft"));
        Assert.Equal(58, catalog.Length);

        var skipped = new List<string>();
        foreach (AircraftCatalogEntry entry in catalog)
        {
            List<PaintedPart> parts = PaintedParts(entry.Id);
            int lined = 0;
            foreach (PaintedPart part in parts)
            {
                bool atTop = part.TopParent is null;
                if (HullSkinModel.IsHullSkin(part.Name, part.Parent, part.Material))
                {
                    lined++;
                    // MergeStaticSurfaces may name the merged hull mesh after this part.
                    Assert.True(HullSkinModel.IsHullSkin(part.Name + "_merged", part.Parent, part.Material),
                        $"{entry.Id}: {part.Name}_merged");
                }
                else if (!(atTop ? MovingTopLevelParts : MovingParents).Any(
                    known => (part.TopParent ?? part.Name).StartsWith(known, StringComparison.Ordinal)))
                {
                    skipped.Add($"{entry.Id}: {(atTop ? "" : part.TopParent + "/")}{part.Name}");
                }
            }
            Assert.True(lined > 0, $"{entry.Id} has no hull skin");
        }
        Assert.True(skipped.Count == 0, "Hull liner and --cockpit-audit skip: " + string.Join(", ", skipped));
    }

    [Theory]
    [InlineData("FuselageFront")]
    [InlineData("FuselageCenter")]
    [InlineData("FuselageRear")]
    [InlineData("ExteriorSkin")]
    [InlineData("ExteriorStatic")]
    [InlineData("ExteriorGearBay_wheel_well_merged")]
    [InlineData("SomeFutureHullPart")]
    public void HullSkinDoesNotDependOnThePartName(string name)
    {
        Assert.True(HullSkinModel.IsHullSkin(name, parentName: null, "airframe"));
    }

    [Theory]
    [InlineData("glass")]
    [InlineData("frame")]
    [InlineData("cockpit_dark")]
    [InlineData("wheel_well")]
    [InlineData("")]
    [InlineData(null)]
    public void OtherSurfacesOfAMergedHullMeshStayOpen(string? material)
    {
        Assert.False(HullSkinModel.IsHullSkin("FuselageFront_merged", parentName: null, material));
        Assert.False(HullSkinModel.IsHullSkin("FuselageCenter", parentName: null, material));
    }

    /// <summary>From his seat the pilot of the Ju 88 looks down into the gondola and saw the ground through its shell.</summary>
    [Theory]
    [InlineData("ExtBolaVentralShell", "ExteriorHideCap_ventral")]
    [InlineData("BolaFwdBulkhead_merged", "ExteriorHideCap_nose")]
    [InlineData("ExtCap_waist_l_skin", "ExteriorHideCap_waist_l")]
    public void CoversOfCrewStationsAreHull(string name, string parentName)
    {
        Assert.True(HullSkinModel.IsHullSkin(name, parentName, "airframe"));
        Assert.False(HullSkinModel.IsHullSkin(name, parentName, "glass"));
    }

    [Theory]
    [InlineData("AileronL", null)]
    [InlineData("AileronMidL", null)]
    [InlineData("AileronMidR", null)]
    [InlineData("AileronLowerL", null)]
    [InlineData("AileronLowerR", null)]
    [InlineData("CanopyFrameLegacy", null)]
    [InlineData("CanopyHoodFrame", "CanopyHood")]
    [InlineData("GearDoorInL_skin2", "GearDoorInL")]
    [InlineData("SpinnerCone", "Propeller")]
    public void PartsThatMoveAreNotHull(string name, string? parentName)
    {
        Assert.False(HullSkinModel.IsHullSkin(name, parentName, "airframe"));
    }

    [Fact]
    public void EveryControlRigBoundNodeIsInContractNodes()
    {
        // Every node looked up by AircraftVisual.ControlRigs.cs (BindSpitfireExterior,
        // BindFleetControlRig, BindLiberatorBallTurret) must stay in HullSkinModel.ContractNodes
        // so MergeStaticSurfaces() never merges and QueueFree()s a live rig node (which threw
        // ObjectDisposedException on sopwith-triplane AileronMidL/R and broke albatros-dva's
        // pilot camera on frame 1 whenever sopwith-triplane spawned as its default opponent).
        string source = File.ReadAllText(Path.Combine(RepoRoot(), "game", "scripts", "AircraftVisual.ControlRigs.cs"));
        var missing = new List<string>();
        foreach (Match match in Regex.Matches(source, @"FindChild\(""([^""]+)"""))
        {
            string nodeName = match.Groups[1].Value;
            if (!HullSkinModel.ContractNodes.Contains(nodeName) && !missing.Contains(nodeName))
            {
                missing.Add(nodeName);
            }
        }

        Assert.True(
            missing.Count == 0,
            "AircraftVisual.ControlRigs.cs binds node(s) missing from HullSkinModel.ContractNodes "
            + "(MergeStaticSurfaces would QueueFree them and crash UpdateFleetLivingExterior): "
            + string.Join(", ", missing));
    }

    [Fact]
    public void EveryMovingControlSurfaceAcrossAllLodsIsProtectedFromStaticMerge()
    {
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft"));
        Assert.Equal(58, catalog.Length);

        var violations = new List<string>();
        foreach (AircraftCatalogEntry entry in catalog)
        {
            HashSet<string> gearMoverNodes = ReadGearJsonMoverNodes(entry.Id);
            foreach (string lod in new[] { "lod0", "lod1", "lod2" })
            {
                string path = Path.Combine(RepoRoot(), "game", "assets", "aircraft", entry.Id, "model", $"{entry.Id}_{lod}.glb");
                if (!File.Exists(path))
                {
                    continue;
                }

                foreach (GlbMeshNode node in ReadMeshNodes(path))
                {
                    bool isMovingTopLevel = node.Parent is null && IsAnimatedControlSurfaceName(node.Name);
                    bool isGearMoverMesh = gearMoverNodes.Contains(node.Name);
                    if ((isMovingTopLevel || isGearMoverMesh) && !HullSkinModel.ContractNodes.Contains(node.Name))
                    {
                        violations.Add($"{entry.Id}/{lod}: {node.Name} not in HullSkinModel.ContractNodes");
                    }
                    if (isMovingTopLevel && HullSkinModel.IsHullSkin(node.Name, parentName: null, "airframe"))
                    {
                        violations.Add($"{entry.Id}/{lod}: {node.Name} misclassified as static hull skin");
                    }
                }
            }
        }

        Assert.True(violations.Count == 0, "Unprotected moving/rig meshes:\n" + string.Join("\n", violations));
    }

    [Fact]
    public void EveryFlyableAircraftHasValidPilotStationEyeDatumAndHeroCockpitWiring()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(aircraftRoot);
        Assert.Equal(58, catalog.Length);

        string cockpitViewSrc = File.ReadAllText(Path.Combine(RepoRoot(), "game", "scripts", "AircraftVisual.CockpitView.cs"));
        string fighterCockpitSrc = File.ReadAllText(Path.Combine(RepoRoot(), "game", "scripts", "FighterCockpit.cs"));
        var dedicatedShowcaseCockpits = new HashSet<string>(StringComparer.Ordinal)
        {
            "spitfire-mk9", "spitfire-mk2a", "spitfire-mk14", "tempest-v",
        };

        var failures = new List<string>();
        foreach (AircraftCatalogEntry entry in catalog)
        {
            string dir = Path.Combine(aircraftRoot, entry.Id);
            BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(dir);
            GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(dir);
            CrewManifest manifest = CrewManifest.LoadFromDirectory(dir, entry.Id, bombing, gunners);
            if (manifest.PilotStationIndex != 0
                || manifest.StationCount < 1
                || manifest[0].Id != "pilot"
                || manifest[0].Kind != CrewStationKind.Pilot
                || manifest[0].RequiresLeavingPilotSeat
                || !manifest.IsStationAvailable(0, manifest.AllCrewAliveMask))
            {
                failures.Add($"{entry.Id}: invalid CrewManifest pilot station");
            }

            if (!SpitfireCockpitMotionModel.AllFleetAircraftIds.Contains(entry.Id))
            {
                failures.Add($"{entry.Id}: missing from SpitfireCockpitMotionModel.AllFleetAircraftIds");
            }

            (float ex, float ey, float ez) = SpitfireCockpitMotionModel.GetPilotEyeDatum(entry.Id, heroCockpit: true);
            if (!float.IsFinite(ex) || !float.IsFinite(ey) || !float.IsFinite(ez))
            {
                failures.Add($"{entry.Id}: non-finite pilot eye datum ({ex}, {ey}, {ez})");
            }

            string cockpitGlb = Path.Combine(RepoRoot(), "game", "assets", "aircraft", entry.Id, "model", $"{entry.Id}_cockpit.glb");
            if (!File.Exists(cockpitGlb))
            {
                failures.Add($"{entry.Id}: missing {entry.Id}_cockpit.glb");
            }
            else
            {
                (float[] min, float[] max) = ReadGlbVertexBounds(cockpitGlb);
                if (ex < min[0] - 0.30f || ex > max[0] + 0.30f
                    || ey < min[1] - 0.30f || ey > max[1] + 0.30f
                    || ez < min[2] - 0.40f || ez > max[2] + 0.40f)
                {
                    failures.Add(
                        $"{entry.Id}: hero pilot eye ({ex:F3}, {ey:F3}, {ez:F3}) outside cockpit GLB bounds "
                        + $"[{min[0]:F3}..{max[0]:F3}, {min[1]:F3}..{max[1]:F3}, {min[2]:F3}..{max[2]:F3}]");
                }
            }

            if (!cockpitViewSrc.Contains($"\"{entry.Id}\"", StringComparison.Ordinal))
            {
                failures.Add($"{entry.Id}: not wired in AircraftVisual.CockpitView.cs");
            }

            if (!dedicatedShowcaseCockpits.Contains(entry.Id)
                && !fighterCockpitSrc.Contains($"\"{entry.Id}\" =>", StringComparison.Ordinal))
            {
                failures.Add($"{entry.Id}: not wired in FighterCockpit.cs");
            }
        }

        Assert.True(failures.Count == 0, "Pilot position / cockpit wiring failures:\n" + string.Join("\n", failures));
    }

    [Fact]
    public void LinerAndAuditUseThisRule()
    {
        foreach (string file in new[] { "AircraftVisual.HullLiner.cs", "AircraftVisual.CockpitAudit.cs" })
        {
            string source = File.ReadAllText(Path.Combine(RepoRoot(), "game", "scripts", file));
            Assert.Contains("HullSkinModel.", source);
            Assert.DoesNotContain("\"FuselageFront\"", source);
            Assert.DoesNotContain("\"ExteriorStatic\"", source);
        }
    }

    private readonly record struct PaintedPart(string Name, string? Parent, string? TopParent, string Material);
    private readonly record struct GlbMeshNode(string Name, string? Parent);

    private static bool IsAnimatedControlSurfaceName(string name) =>
        name is "FlapL" or "FlapR"
        || name.StartsWith("Aileron", StringComparison.Ordinal)
        || name.StartsWith("Elevator", StringComparison.Ordinal)
        || name.StartsWith("Rudder", StringComparison.Ordinal)
        || name.StartsWith("DragRudder", StringComparison.Ordinal)
        || name.StartsWith("RadiatorFlap", StringComparison.Ordinal)
        || name is "CanopyFrameLegacy" or "WindscreenFrame" or "RearCanopyFrame";

    private static HashSet<string> ReadGearJsonMoverNodes(string id)
    {
        var result = new HashSet<string>(StringComparer.Ordinal);
        string path = Path.Combine(RepoRoot(), "game", "assets", "aircraft", id, "gear.json");
        if (!File.Exists(path))
        {
            return result;
        }
        using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path));
        if (!doc.RootElement.TryGetProperty("legs", out JsonElement legs))
        {
            return result;
        }
        foreach (JsonElement leg in legs.EnumerateArray())
        {
            if (leg.TryGetProperty("wheelNode", out JsonElement wn) && wn.GetString() is { Length: > 0 } wname)
            {
                result.Add(wname);
            }
            if (leg.TryGetProperty("movers", out JsonElement movers))
            {
                foreach (JsonElement mover in movers.EnumerateArray())
                {
                    if (mover.TryGetProperty("node", out JsonElement nm) && nm.GetString() is { Length: > 0 } mname)
                    {
                        result.Add(mname);
                    }
                }
            }
        }
        return result;
    }

    private static List<GlbMeshNode> ReadMeshNodes(string path)
    {
        byte[] glb = File.ReadAllBytes(path);
        Assert.True(glb.Length > 20 && BitConverter.ToUInt32(glb, 0) == 0x46546C67, $"{path} is not a GLB (git lfs pull?)");
        using JsonDocument gltf = JsonDocument.Parse(Encoding.UTF8.GetString(glb, 20, BitConverter.ToInt32(glb, 12)));
        JsonElement[] nodes = gltf.RootElement.GetProperty("nodes").EnumerateArray().ToArray();
        var parent = new Dictionary<int, int>();
        for (int i = 0; i < nodes.Length; i++)
        {
            if (nodes[i].TryGetProperty("children", out JsonElement children))
            {
                foreach (JsonElement child in children.EnumerateArray())
                {
                    parent[child.GetInt32()] = i;
                }
            }
        }

        var result = new List<GlbMeshNode>();
        for (int i = 0; i < nodes.Length; i++)
        {
            if (!nodes[i].TryGetProperty("mesh", out _))
            {
                continue;
            }
            string name = nodes[i].GetProperty("name").GetString() ?? "";
            string? parentName = parent.TryGetValue(i, out int p) ? nodes[p].GetProperty("name").GetString() : null;
            result.Add(new GlbMeshNode(name, parentName));
        }
        return result;
    }

    private static (float[] Min, float[] Max) ReadGlbVertexBounds(string path)
    {
        byte[] glb = File.ReadAllBytes(path);
        Assert.True(glb.Length > 20 && BitConverter.ToUInt32(glb, 0) == 0x46546C67, $"{path} is not a GLB (git lfs pull?)");
        using JsonDocument gltf = JsonDocument.Parse(Encoding.UTF8.GetString(glb, 20, BitConverter.ToInt32(glb, 12)));
        float[] min = [float.PositiveInfinity, float.PositiveInfinity, float.PositiveInfinity];
        float[] max = [float.NegativeInfinity, float.NegativeInfinity, float.NegativeInfinity];
        foreach (JsonElement acc in gltf.RootElement.GetProperty("accessors").EnumerateArray())
        {
            if (acc.TryGetProperty("type", out JsonElement t) && t.GetString() == "VEC3"
                && acc.TryGetProperty("min", out JsonElement mn)
                && acc.TryGetProperty("max", out JsonElement mx))
            {
                int k = 0;
                foreach (JsonElement v in mn.EnumerateArray())
                {
                    if (k < 3) min[k] = MathF.Min(min[k], v.GetSingle());
                    k++;
                }
                k = 0;
                foreach (JsonElement v in mx.EnumerateArray())
                {
                    if (k < 3) max[k] = MathF.Max(max[k], v.GetSingle());
                    k++;
                }
            }
        }
        return (min, max);
    }

    private static List<PaintedPart> PaintedParts(string id)
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "aircraft", id, "model", $"{id}_lod0.glb");
        byte[] glb = File.ReadAllBytes(path);
        Assert.True(glb.Length > 20 && BitConverter.ToUInt32(glb, 0) == 0x46546C67, $"{path} is not a GLB (git lfs pull?)");
        using JsonDocument gltf = JsonDocument.Parse(Encoding.UTF8.GetString(glb, 20, BitConverter.ToInt32(glb, 12)));
        JsonElement root = gltf.RootElement;
        JsonElement[] nodes = root.GetProperty("nodes").EnumerateArray().ToArray();
        JsonElement[] materials = root.GetProperty("materials").EnumerateArray().ToArray();
        JsonElement[] meshes = root.GetProperty("meshes").EnumerateArray().ToArray();
        var parent = new Dictionary<int, int>();
        for (int i = 0; i < nodes.Length; i++)
        {
            if (nodes[i].TryGetProperty("children", out JsonElement children))
            {
                foreach (JsonElement child in children.EnumerateArray())
                {
                    parent[child.GetInt32()] = i;
                }
            }
        }

        var parts = new List<PaintedPart>();
        for (int i = 0; i < nodes.Length; i++)
        {
            if (!nodes[i].TryGetProperty("mesh", out JsonElement mesh))
            {
                continue;
            }
            int top = i;
            while (parent.TryGetValue(top, out int above))
            {
                top = above;
            }
            foreach (JsonElement primitive in meshes[mesh.GetInt32()].GetProperty("primitives").EnumerateArray())
            {
                if (primitive.TryGetProperty("material", out JsonElement index)
                    && materials[index.GetInt32()].GetProperty("name").GetString() is { } material
                    && HullSkinModel.IsAirframeMaterial(material))
                {
                    parts.Add(new PaintedPart(Name(i), top == i ? null : Name(parent[i]), top == i ? null : Name(top), material));
                }
            }
        }
        return parts;

        string Name(int node) => nodes[node].GetProperty("name").GetString() ?? "";
    }

    private static string RepoRoot() =>
        Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
}
