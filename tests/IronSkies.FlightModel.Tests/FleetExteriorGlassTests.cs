using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public class FleetExteriorGlassTests
{
    private static readonly string[] NonCanopyMaterials =
    [
        "airframe",
        "frame",
        "frame_ext",
        "tail_lens",
        "port_lens",
        "starboard_lens",
        "prop_blade",
        "interior",
        "cockpit_dark",
        "window",
        "aft_glass",
        "metal_hub",
        "chrome",
        "leather",
        "",
        "   ",
    ];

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

    private static List<(string Name, string AlphaMode)> ParseGlbMaterials(string glbPath)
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
        var result = new List<(string Name, string AlphaMode)>();
        if (doc.RootElement.TryGetProperty("materials", out JsonElement materialsEl)
            && materialsEl.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement mat in materialsEl.EnumerateArray())
            {
                string name = mat.TryGetProperty("name", out JsonElement nameEl)
                    ? nameEl.GetString() ?? string.Empty
                    : string.Empty;
                string alphaMode = mat.TryGetProperty("alphaMode", out JsonElement alphaEl)
                    ? alphaEl.GetString() ?? "OPAQUE"
                    : "OPAQUE";
                result.Add((name, alphaMode));
            }
        }

        return result;
    }

    [Fact]
    public void All26CatalogAircraftMatchRealLod0GlazingMaterialsAndHaveBoundedProfiles()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(aircraftRoot);
        Assert.Equal(44, catalog.Length);

        foreach (AircraftCatalogEntry entry in catalog)
        {
            string id = entry.Id;
            FleetCanopyGlassModel.ExteriorGlassProfile p = FleetCanopyGlassModel.GetExteriorGlassParams(id);

            Assert.True(float.IsFinite(p.BaseOpacity) && p.BaseOpacity is >= 0.02f and <= 0.12f, $"{id} BaseOpacity out of range");
            Assert.True(float.IsFinite(p.FresnelGain) && p.FresnelGain is >= 0.35f and <= 0.85f, $"{id} FresnelGain out of range");
            Assert.True(float.IsFinite(p.EnvReflectionStrength) && p.EnvReflectionStrength is >= 0.45f and <= 0.95f, $"{id} EnvReflectionStrength out of range");
            Assert.True(float.IsFinite(p.GlassRoughness) && p.GlassRoughness is >= 0.015f and <= 0.06f, $"{id} GlassRoughness out of range");
            Assert.True(float.IsFinite(p.EdgeStrength) && p.EdgeStrength is >= 0.0f and <= 0.4f, $"{id} EdgeStrength out of range");
            Assert.True(float.IsFinite(p.GrimeStrength) && p.GrimeStrength is >= 0.0f and <= 0.05f, $"{id} GrimeStrength out of range");
            Assert.True(float.IsFinite(p.LocalReflectionStrength) && p.LocalReflectionStrength is >= 0.0f and <= 1.0f, $"{id} LocalReflectionStrength out of range");
            Assert.True(float.IsFinite(p.OpticalTintR) && p.OpticalTintR is >= 0.0f and <= 0.15f);
            Assert.True(float.IsFinite(p.OpticalTintG) && p.OpticalTintG is >= 0.0f and <= 0.15f);
            Assert.True(float.IsFinite(p.OpticalTintB) && p.OpticalTintB is >= 0.0f and <= 0.15f);

            if (string.Equals(id, "spitfire-mk9", StringComparison.Ordinal))
            {
                Assert.True(p.UseSpitfireLocalReflectionTex);
                Assert.True(p.LocalReflectionStrength > 0.0f);
            }
            else
            {
                Assert.False(p.UseSpitfireLocalReflectionTex, $"{id} must not bind Spitfire local reflection texture");
                Assert.Equal(0.0f, p.LocalReflectionStrength);
            }

            string glbPath = Path.Combine(RepoRoot(), "game", "assets", "aircraft", id, "model", $"{id}_lod0.glb");
            Assert.True(File.Exists(glbPath), $"Missing LOD0 GLB for {id}: {glbPath}");

            List<(string Name, string AlphaMode)> materials = ParseGlbMaterials(glbPath);
            int matchedCount = 0;
            foreach ((string matName, string alphaMode) in materials)
            {
                if (FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(id, matName))
                {
                    matchedCount++;
                    Assert.Equal("BLEND", alphaMode);
                }
            }

            Assert.True(matchedCount >= 1, $"{id} must match at least one transparent glazing material in {id}_lod0.glb");
        }
    }

    [Fact]
    public void SpitfireMk9ProfileMatchesLegacyShowcaseConstantsBitForBit()
    {
        FleetCanopyGlassModel.ExteriorGlassProfile p = FleetCanopyGlassModel.GetExteriorGlassParams("spitfire-mk9");

        Assert.Equal(BitConverter.SingleToInt32Bits(0.055f), BitConverter.SingleToInt32Bits(p.BaseOpacity));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.64f), BitConverter.SingleToInt32Bits(p.FresnelGain));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.72f), BitConverter.SingleToInt32Bits(p.EnvReflectionStrength));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.024f), BitConverter.SingleToInt32Bits(p.GlassRoughness));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.0f), BitConverter.SingleToInt32Bits(p.EdgeStrength));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.012f), BitConverter.SingleToInt32Bits(p.GrimeStrength));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.95f), BitConverter.SingleToInt32Bits(p.LocalReflectionStrength));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.020f), BitConverter.SingleToInt32Bits(p.OpticalTintR));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.045f), BitConverter.SingleToInt32Bits(p.OpticalTintG));
        Assert.Equal(BitConverter.SingleToInt32Bits(0.038f), BitConverter.SingleToInt32Bits(p.OpticalTintB));
        Assert.True(p.UseSpitfireLocalReflectionTex);

        Assert.True(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial("spitfire-mk9", "glass"));
        Assert.True(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial("spitfire-mk9", "  GLASS  "));
        Assert.False(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial("spitfire-mk9", "aft_glass"));
        Assert.False(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial("spitfire-mk9", "perspex"));
        Assert.False(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial("spitfire-mk9", "optical_glass"));
    }

    [Fact]
    public void NonCanopyMaterialsNeverMatchAndReflectorOpticsAreSeparatedFromBomberGlazing()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] catalog = AircraftCatalog.LoadFromDirectory(aircraftRoot);
        Assert.Equal(44, catalog.Length);

        foreach (AircraftCatalogEntry entry in catalog)
        {
            Assert.False(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(entry.Id, null));
            foreach (string bad in NonCanopyMaterials)
            {
                Assert.False(
                    FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(entry.Id, bad),
                    $"{entry.Id} must NOT classify '{bad}' as exterior canopy glass");
            }
        }

        // Bombers/transports where optical_glass is exterior nose/turret/windscreen Perspex:
        foreach (string bomber in new[] { "a20g", "b17g", "b25j", "b26b", "c47", "halifax-b3", "he111-h16", "ju52-3m", "lancaster-b1" })
        {
            Assert.True(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(bomber, "optical_glass"));
            Assert.True(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(bomber, " Optical_Glass "));
        }

        // Fighters/heavy fighters where optical_glass is internal reflector-sight combiner glass:
        foreach (string fighter in new[] { "bf110-g4", "ju88-a4", "p39q", "p47b", "p47d-25", "p51d-25", "hurricane-mk2b", "yak1", "yak9", "spitfire-mk2a", "spitfire-mk9", "bf109-f2", "bf109-g6" })
        {
            Assert.False(FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(fighter, "optical_glass"));
        }
    }

    [Fact]
    public void CanopyNightCouplingIsInvariantAtMiddayAndDuskAndMonotonicIntoNight()
    {
        // Midday & above-horizon golden hour/dawn must keep env_night == 0.0 bit-identically.
        Assert.Equal(0.0f, FleetCanopyGlassModel.ComputeCanopyNightFactor(42.0f));
        Assert.Equal(0.0f, FleetCanopyGlassModel.ComputeCanopyNightFactor(7.5f));
        Assert.Equal(0.0f, FleetCanopyGlassModel.ComputeCanopyNightFactor(4.5f));
        Assert.Equal(0.0f, FleetCanopyGlassModel.ComputeCanopyNightFactor(0.25f));

        float civil = FleetCanopyGlassModel.ComputeCanopyNightFactor(-1.5f);
        float nautical = FleetCanopyGlassModel.ComputeCanopyNightFactor(-3.5f);
        float fullNight = FleetCanopyGlassModel.ComputeCanopyNightFactor(-5.5f);
        float deepNight = FleetCanopyGlassModel.ComputeCanopyNightFactor(-12.0f);

        Assert.InRange(civil, 0.10f, 0.50f);
        Assert.InRange(nautical, 0.55f, 0.95f);
        Assert.True(civil < nautical);
        Assert.Equal(1.0f, fullNight);
        Assert.Equal(1.0f, deepNight);

        // Verify SkyAtmosphereModel.CurrentRevision dirty-check semantics (restore state in finally).
        SkyAtmosphereState savedState = SkyAtmosphereModel.Current;
        (float, float, float) savedSun = SkyAtmosphereModel.CurrentSunDirection;
        (float, float, float) savedMoon = SkyAtmosphereModel.CurrentMoonDirection;
        float savedMoonIllum = SkyAtmosphereModel.CurrentMoonIllumination;
        float savedSimTime = SkyAtmosphereModel.CurrentSimTimeSec;
        try
        {
            SkyAtmosphereModel.Current = SkyAtmosphereModel.Evaluate(42.0f);
            int revMidday = SkyAtmosphereModel.CurrentRevision;

            // Identical assignment & simTime-only ticks must NOT bump revision.
            SkyAtmosphereModel.Current = SkyAtmosphereModel.Evaluate(42.0f);
            SkyAtmosphereModel.CurrentSimTimeSec = savedSimTime + 1.5f;
            Assert.Equal(revMidday, SkyAtmosphereModel.CurrentRevision);

            // Transition to night MUST bump revision.
            SkyAtmosphereModel.Current = SkyAtmosphereModel.Evaluate(-10.0f);
            Assert.True(SkyAtmosphereModel.CurrentRevision > revMidday);
        }
        finally
        {
            SkyAtmosphereModel.Current = savedState;
            SkyAtmosphereModel.CurrentSunDirection = savedSun;
            SkyAtmosphereModel.CurrentMoonDirection = savedMoon;
            SkyAtmosphereModel.CurrentMoonIllumination = savedMoonIllum;
            SkyAtmosphereModel.CurrentSimTimeSec = savedSimTime;
        }
    }

    [Fact]
    public void SteadyStateEvaluationAllocatesZeroBytes()
    {
        string[] ids = FleetExhaustAndPropModel.All26Aircraft;
        string[] materials = ["glass", "perspex", "optical_glass", "window", "airframe", "frame_ext", "tail_lens", " GLASS "];
        float[] elevations = [42.0f, 7.5f, 4.5f, 0.25f, -2.0f, -5.5f, -10.0f];

        // Warm up JIT before probing.
        int sink = 0;
        float fSink = 0.0f;
        void RunPass()
        {
            for (int i = 0; i < ids.Length; i++)
            {
                string id = ids[i];
                var profile = FleetCanopyGlassModel.GetExteriorGlassParams(id);
                fSink += profile.BaseOpacity + profile.FresnelGain;
                for (int m = 0; m < materials.Length; m++)
                {
                    if (FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(id, materials[m]))
                    {
                        sink++;
                    }
                }
            }
            for (int e = 0; e < elevations.Length; e++)
            {
                fSink += FleetCanopyGlassModel.ComputeCanopyNightFactor(elevations[e]);
            }
        }

        RunPass();
        long allocated = AllocationProbe.MinAllocatedBytes(RunPass);
        Assert.Equal(0L, allocated);
        Assert.True(sink > 0 && float.IsFinite(fSink));
    }
}
