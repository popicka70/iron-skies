using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Unit tests for Spec 0080 <see cref="AircraftMaterialFinishModel"/>: fleet coverage across all
/// 47 shipped aircraft, finish class separation, deterministic mission-seed wear presets, neutral
/// white-sky reflectance drift budget (&lt; 5%), exterior surface slot classification, and shader
/// contract checks.
/// </summary>
public class AircraftMaterialFinishModelTests
{
    [Fact]
    public void EveryShippedAircraftHasAnExplicitFinishProfileAndSafeBounds()
    {
        AircraftCatalogEntry[] catalog =
            AircraftCatalog.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft"));
        Assert.Equal(61, catalog.Length);

        foreach (AircraftCatalogEntry entry in catalog)
        {
            Assert.True(
                AircraftMaterialFinishModel.HasExplicitProfile(entry.Id),
                $"Shipped aircraft '{entry.Id}' is missing an explicit Spec 0080 finish profile.");

            foreach (SquadronWearPreset preset in new[]
                     {
                         SquadronWearPreset.New,
                         SquadronWearPreset.Used,
                         SquadronWearPreset.Worn,
                     })
            {
                ExteriorMaterialParams p = AircraftMaterialFinishModel.Resolve(entry.Id, preset, missionSeed: 42UL);
                Assert.Equal(preset, p.WearPreset);
                Assert.InRange(p.RoughnessScale, 0.45, 1.08);
                Assert.InRange(p.RoughnessMin, 0.10, 0.70);
                Assert.InRange(p.RoughnessMax, p.RoughnessMin + 0.15, 1.0);
                Assert.InRange(p.BareMetalRoughnessTarget, 0.15, 0.45);
                Assert.InRange(p.ClearcoatStrength, 0.0, 0.55);
                Assert.InRange(p.ClearcoatRoughness, 0.10, 0.50);
                Assert.InRange(p.SpecularStrength, 0.30, 0.75);
                Assert.InRange(p.SkinWavinessStrength, 0.0, 0.45);
                Assert.InRange(p.SkinRibSpacingM, 0.25, 0.85);
                Assert.InRange(p.PanelVariationStrength, 0.0, 0.12);
                Assert.InRange(p.BrushedAnisotropyStrength, 0.0, 1.0);
                Assert.InRange(p.EdgeWearStrength, 0.0, 0.65);
                Assert.InRange(p.ExhaustAndOilStrength, 0.0, 1.0);
                Assert.InRange(p.GrimeStrength, 0.0, 0.70);
                Assert.InRange(p.SkyFresnelBoost, 0.0, 0.25);
                Assert.InRange(p.FabricControlBlend, 0.0, 1.0);
                Assert.InRange(p.WearSeed, 0.0, 100.0);

                // Spec 0080: under a white test sky, paint reflectance stays within 5% of scheme colours.
                double drift = AircraftMaterialFinishModel.EstimateMeanNeutralAlbedoDrift(in p);
                Assert.True(
                    drift < AircraftMaterialFinishModel.MaxNeutralReflectanceDrift,
                    $"{entry.Id} ({preset}): estimated neutral albedo drift {drift:P2} exceeds 5%.");
            }
        }
    }

    [Fact]
    public void FinishClassesPhysicallySeparatePaintedBareMetalNightFabricWoodAndCorrugated()
    {
        ExteriorMaterialParams spitfire = AircraftMaterialFinishModel.Resolve("spitfire-mk9", SquadronWearPreset.Used);
        ExteriorMaterialParams mustang = AircraftMaterialFinishModel.Resolve("p51d-25", SquadronWearPreset.Used);
        ExteriorMaterialParams liberator = AircraftMaterialFinishModel.Resolve("b24j", SquadronWearPreset.Used);
        ExteriorMaterialParams lancaster = AircraftMaterialFinishModel.Resolve("lancaster-b1", SquadronWearPreset.Used);
        ExteriorMaterialParams po2 = AircraftMaterialFinishModel.Resolve("po2", SquadronWearPreset.Used);
        ExteriorMaterialParams mosquito = AircraftMaterialFinishModel.Resolve("mosquito-fb6", SquadronWearPreset.Used);
        ExteriorMaterialParams ju52 = AircraftMaterialFinishModel.Resolve("ju52-3m", SquadronWearPreset.Used);

        Assert.Equal(AirframeFinishClass.SatinCamoPainted, spitfire.FinishClass);
        Assert.Equal(AirframeFinishClass.NaturalBareMetal, mustang.FinishClass);
        Assert.Equal(AirframeFinishClass.NaturalBareMetal, liberator.FinishClass);
        Assert.Equal(AirframeFinishClass.NightBomberMatte, lancaster.FinishClass);
        Assert.Equal(AirframeFinishClass.DopedFabricAndWood, po2.FinishClass);
        Assert.Equal(AirframeFinishClass.WaxedPlywoodLacquer, mosquito.FinishClass);
        Assert.Equal(AirframeFinishClass.CorrugatedMetal, ju52.FinishClass);

        // Satin Spitfire has stronger resin sheen & smoother roughness scale than dead-matte Lancaster & fabric Po-2.
        Assert.True(spitfire.ClearcoatStrength > lancaster.ClearcoatStrength * 3.0);
        Assert.True(spitfire.RoughnessScale < lancaster.RoughnessScale);
        Assert.True(spitfire.RoughnessScale < po2.RoughnessScale);

        // Bare-metal Mustang & Liberator have anisotropic brushed grain & stronger panel variation than painted camo.
        Assert.True(mustang.BrushedAnisotropyStrength > 0.7);
        Assert.True(mustang.PanelVariationStrength > spitfire.PanelVariationStrength * 2.0);
        Assert.True(mustang.BareMetalRoughnessTarget < 0.28);
        Assert.Equal(0.0, spitfire.BrushedAnisotropyStrength);

        // Plywood Mosquito and corrugated Ju 52 avoid metallic oil-canning distortion.
        Assert.True(mosquito.SkinWavinessStrength < spitfire.SkinWavinessStrength * 0.5);
        Assert.Equal(0.0, ju52.SkinWavinessStrength);

        // Full-fabric Po-2 stays nearly all-fabric with minimal metal edge wear.
        Assert.True(po2.FabricControlBlend > 0.90);
        Assert.True(po2.EdgeWearStrength < spitfire.EdgeWearStrength * 0.5);

        // Spec 0186: WW1 scouts use Ww1DopedFabricScout allowing bare spun-aluminum cowls & wet oil
        // while keeping WW2 Po-2 unchanged.
        ExteriorMaterialParams camel = AircraftMaterialFinishModel.Resolve("sopwith-camel", SquadronWearPreset.Used);
        ExteriorMaterialParams albatros = AircraftMaterialFinishModel.Resolve("albatros-dva", SquadronWearPreset.Used);
        Assert.Equal(AirframeFinishClass.DopedFabricAndWood, camel.FinishClass);
        Assert.Equal(AirframeFinishClass.DopedFabricAndWood, albatros.FinishClass);
        Assert.True(camel.RoughnessMin <= 0.22);
        Assert.True(po2.RoughnessMin >= 0.55);
        Assert.True(camel.BrushedAnisotropyStrength > 0.50);
        Assert.True(camel.ExhaustAndOilStrength > 0.65);
    }

    [Fact]
    public void WearPresetAndSeedAreDeterministicAndDefaultToUsedWhenUnseeded()
    {
        // Unseeded (Gallery / default captures) always defaults to Spec 0080 "Used".
        Assert.Equal(SquadronWearPreset.Used, AircraftMaterialFinishModel.ResolveWearPreset(0UL, "spitfire-mk9", 0));
        Assert.Equal(SquadronWearPreset.Used, AircraftMaterialFinishModel.ResolveWearPreset(0UL, "p51d-25", 3));

        // Seeded missions produce deterministic repeatable presets and distinct seeds per slot.
        SquadronWearPreset a1 = AircraftMaterialFinishModel.ResolveWearPreset(19440606UL, "spitfire-mk9", 2);
        SquadronWearPreset a2 = AircraftMaterialFinishModel.ResolveWearPreset(19440606UL, "spitfire-mk9", 2);
        Assert.Equal(a1, a2);

        double s0 = AircraftMaterialFinishModel.ComputeWearSeed(19440606UL, "spitfire-mk9", 0);
        double s1 = AircraftMaterialFinishModel.ComputeWearSeed(19440606UL, "spitfire-mk9", 1);
        double s2 = AircraftMaterialFinishModel.ComputeWearSeed(19440606UL, "spitfire-mk9", 2);
        Assert.Equal(s0, AircraftMaterialFinishModel.ComputeWearSeed(19440606UL, "spitfire-mk9", 0));
        Assert.NotEqual(s0, s1);
        Assert.NotEqual(s1, s2);

        // Distribution across many mission seeds hits all three tiers with Used as the majority.
        int countNew = 0, countUsed = 0, countWorn = 0;
        for (ulong seed = 1; seed <= 500; seed++)
        {
            switch (AircraftMaterialFinishModel.ResolveWearPreset(seed, "spitfire-mk9", 0))
            {
                case SquadronWearPreset.New: countNew++; break;
                case SquadronWearPreset.Used: countUsed++; break;
                case SquadronWearPreset.Worn: countWorn++; break;
            }
        }

        Assert.True(countNew > 40, $"Expected meaningful New share, got {countNew}/500.");
        Assert.True(countUsed > 240, $"Expected Used majority, got {countUsed}/500.");
        Assert.True(countWorn > 50, $"Expected meaningful Worn share, got {countWorn}/500.");
    }

    [Fact]
    public void WearPresetsScaleMonotonicallyFromNewToUsedToWorn()
    {
        ExteriorMaterialParams fresh = AircraftMaterialFinishModel.Resolve("spitfire-mk9", SquadronWearPreset.New);
        ExteriorMaterialParams used = AircraftMaterialFinishModel.Resolve("spitfire-mk9", SquadronWearPreset.Used);
        ExteriorMaterialParams worn = AircraftMaterialFinishModel.Resolve("spitfire-mk9", SquadronWearPreset.Worn);

        Assert.True(fresh.WearScale < used.WearScale && used.WearScale < worn.WearScale);
        Assert.True(fresh.RoughnessScale < used.RoughnessScale && used.RoughnessScale < worn.RoughnessScale);
        Assert.True(fresh.ClearcoatStrength > used.ClearcoatStrength && used.ClearcoatStrength > worn.ClearcoatStrength);
    }

    [Theory]
    [InlineData("airframe", false, false, false, ExteriorSurfaceRole.AirframeSkin)]
    [InlineData("spitfire_airframe_01", false, false, false, ExteriorSurfaceRole.AirframeSkin)]
    [InlineData("frame", false, false, false, ExteriorSurfaceRole.PaintedHardware)]
    [InlineData("CanopyFrameRLM66", false, false, false, ExteriorSurfaceRole.PaintedHardware)]
    [InlineData("spinner", false, false, false, ExteriorSurfaceRole.PaintedHardware)]
    [InlineData("cowl_flap", false, false, false, ExteriorSurfaceRole.PaintedHardware)]
    [InlineData("metal_strut", false, false, false, ExteriorSurfaceRole.MachinedMetal)]
    [InlineData("chrome", false, false, false, ExteriorSurfaceRole.MachinedMetal)]
    [InlineData("metal_hub", false, false, false, ExteriorSurfaceRole.MachinedMetal)]
    [InlineData("gun_metal", false, false, false, ExteriorSurfaceRole.MachinedMetal)]
    [InlineData("tyre", false, false, false, ExteriorSurfaceRole.RubberTyre)]
    [InlineData("glass", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("perspex", true, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("prop_blade", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("tip_yellow", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("exhaust", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("hot_steel", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("port_lens", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("nav_red", false, false, true, ExteriorSurfaceRole.Excluded)]
    [InlineData("cockpit_dark", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("pilot_skin", false, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("airframe", true, false, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("airframe", false, true, false, ExteriorSurfaceRole.Excluded)]
    [InlineData("airframe", false, false, true, ExteriorSurfaceRole.Excluded)]
    public void ExteriorMaterialClassifierRespectsRoleAndExclusionBoundaries(
        string name, bool transparent, bool unshaded, bool emission, ExteriorSurfaceRole expected)
    {
        Assert.Equal(
            expected,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial(name, transparent, unshaded, emission));
    }

    [Fact]
    public void Ww1ExteriorMaterialClassifierRoutesPropWoodVarnishedWoodLeatherAndWheelCovers()
    {
        // WW1-specific material slots route to dedicated procedural PBR roles (Spec 0186).
        Assert.Equal(
            ExteriorSurfaceRole.LaminatedWoodProp,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("prop_wood", false, false, false, isWw1: true));
        Assert.Equal(
            ExteriorSurfaceRole.VarnishedWood,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("wood_strut", false, false, false, isWw1: true));
        Assert.Equal(
            ExteriorSurfaceRole.VarnishedWood,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("varnished_mahogany", false, false, false, isWw1: true));
        Assert.Equal(
            ExteriorSurfaceRole.WornLeather,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("leather", false, false, false, isWw1: true));
        Assert.Equal(
            ExteriorSurfaceRole.FabricWheelCover,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("wheel_pc10", false, false, false, isWw1: true));
        Assert.Equal(
            ExteriorSurfaceRole.FabricWheelCover,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("wheel_red", false, false, false, isWw1: true));
        // WW2 aircraft retain existing exclusion / classification behavior unchanged.
        Assert.Equal(
            ExteriorSurfaceRole.Excluded,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("prop_wood", false, false, false, isWw1: false));
        Assert.Equal(
            ExteriorSurfaceRole.Excluded,
            AircraftMaterialFinishModel.ClassifyExteriorMaterial("leather", false, false, false, isWw1: false));
    }

    [Fact]
    public void UnknownAircraftFallsBackSafelyWithoutThrowing()
    {
        Assert.False(AircraftMaterialFinishModel.HasExplicitProfile("experimental-proto-99"));
        ExteriorMaterialParams p = AircraftMaterialFinishModel.Resolve("experimental-proto-99");
        Assert.Equal(AirframeFinishClass.SatinCamoPainted, p.FinishClass);
        Assert.Equal(SquadronWearPreset.Used, p.WearPreset);
        Assert.InRange(p.RoughnessScale, 0.50, 1.0);
    }

    [Fact]
    public void ShadersCarryProtectedAdr0015HeaderAndStayWithinLineCap()
    {
        string repoRoot = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
        string shaderDir = Path.Combine(repoRoot, "game", "assets", "shaders");
        string[] requiredShaders =
        {
            "airframe_pbr_core.gdshaderinc",
            "airframe_exterior_pbr.gdshader",
            "airframe_damaged.gdshader",
        };

        foreach (string file in requiredShaders)
        {
            string fullPath = Path.Combine(shaderDir, file);
            Assert.True(File.Exists(fullPath), $"Missing shader file: {fullPath}");
            string text = File.ReadAllText(fullPath);
            Assert.Contains("ADR-0015", text);
            Assert.DoesNotContain("CC BY", text.Replace("never label CC BY", string.Empty, StringComparison.OrdinalIgnoreCase));
            int lineCount = text.Split('\n').Length;
            Assert.True(lineCount <= 1200, $"{file} has {lineCount} lines (> 1200 cap).");
        }
    }
}
