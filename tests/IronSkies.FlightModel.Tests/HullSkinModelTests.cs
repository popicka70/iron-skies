using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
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
        Assert.Equal(49, catalog.Length);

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
    [InlineData("CanopyFrameLegacy", null)]
    [InlineData("CanopyHoodFrame", "CanopyHood")]
    [InlineData("GearDoorInL_skin2", "GearDoorInL")]
    [InlineData("SpinnerCone", "Propeller")]
    public void PartsThatMoveAreNotHull(string name, string? parentName)
    {
        Assert.False(HullSkinModel.IsHullSkin(name, parentName, "airframe"));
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
