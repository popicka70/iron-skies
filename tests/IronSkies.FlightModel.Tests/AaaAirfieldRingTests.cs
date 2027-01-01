using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification for Spec 0164 Soviet PVO &amp; USN naval catalog expansion (31 total entries),
/// authentic Kursk PVO battery equipment, and deterministic procedural airfield AAA rings.
/// </summary>
public sealed class AaaAirfieldRingTests
{
    private static string AssetDir(string sub)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", sub)))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", sub);
    }

    [Fact]
    public void Catalog_Has31CalibratedEntries_AndAuthenticSovietKurskSite()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));

        Assert.Equal(31, catalog.Equipment.Length);

        string[] requiredNewIds =
        [
            "rus-2", "son-2", "puazo-3", "85mm-52k", "37mm-61k", "25mm-72k", "dshk-12-7mm", "5in-38",
        ];
        for (int i = 0; i < requiredNewIds.Length; i++)
        {
            Assert.True(catalog.TryGetEquipment(requiredNewIds[i], out AaaEquipmentSpec? eq),
                $"Missing Spec 0164 equipment '{requiredNewIds[i]}'.");
            Assert.NotNull(eq);
        }

        // Verify heavy 85 mm 52-K and USN 5-in/38 precomputed ballistic tables & VT gating.
        Assert.NotNull(catalog.GetBallisticsTable("85mm-52k"));
        Assert.NotNull(catalog.GetBallisticsTable("5in-38"));
        Assert.True(catalog.TryGetEquipment("5in-38", out AaaEquipmentSpec? usn5in));
        Assert.True(usn5in!.MountsOnMobile);
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(usn5in, new MissionDate(1942, 6, 4), AaaSiteZoneKind.Naval));
        Assert.True(AaaFuzePolicy.IsVtFuzeAllowed(usn5in, new MissionDate(1943, 6, 1), AaaSiteZoneKind.Naval));
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(usn5in, new MissionDate(1944, 6, 20), AaaSiteZoneKind.Land));

        // Verify kursk-vvs-pvo-ewr uses authentic Soviet PVO units and zero British placeholders.
        AaaSiteSpec? kursk = null;
        for (int i = 0; i < catalog.Sites.Length; i++)
        {
            if (catalog.Sites[i].Slug == "kursk-vvs-pvo-ewr")
            {
                kursk = catalog.Sites[i];
                break;
            }
        }
        Assert.NotNull(kursk);
        var eqIds = kursk!.Units.Select(u => u.EquipmentId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        Assert.Contains("rus-2", eqIds);
        Assert.Contains("son-2", eqIds);
        Assert.Contains("puazo-3", eqIds);
        Assert.Contains("85mm-52k", eqIds);
        Assert.Contains("37mm-61k", eqIds);
        Assert.Contains("25mm-72k", eqIds);
        Assert.Contains("dshk-12-7mm", eqIds);
        Assert.DoesNotContain("qf-3-7in", eqIds);
        Assert.DoesNotContain("gl-mk2", eqIds);
        Assert.DoesNotContain("kerrison-predictor", eqIds);
        Assert.DoesNotContain("bofors-40mm", eqIds);
    }

    [Fact]
    public void AirfieldRingGenerator_IsDeterministic_Respects4KmExclusion_AndScalesByTierAndFaction()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        FrontlineCatalog frontlines = FrontlineCatalog.Load(Path.Combine(AssetDir("traffic"), "frontlines.json"));
        var date = new MissionDate(1944, 6, 20);

        // Curated site sitting at (10000, 10000).
        AaaSiteSpec curated = catalog.Sites[0];
        Vec3[] curatedPos = [new Vec3(10_000.0, 10_000.0, 0.0)];

        AirfieldPlacementSpec[] airfields =
        [
            MakeAirfield("overlap-field", 11_500.0, 10_200.0, 49.2, -0.4, tier: 1, op: "Luftwaffe"), // 1.5 km from curated -> MUST skip
            MakeAirfield("raf-biggin", -40_000.0, 120_000.0, 51.33, 0.03, tier: 1, op: "RAF"),
            MakeAirfield("lw-caen-strip", 40_000.0, -30_000.0, 49.18, -0.45, tier: 3, op: "Luftwaffe"),
            MakeAirfield("vvs-kursk", 200_000.0, 200_000.0, 51.75, 36.30, tier: 2, op: "VVS"),
        ];

        var runA = new List<AaaSiteSpec>();
        var runB = new List<AaaSiteSpec>();
        int countA = AaaAirfieldRingGenerator.GenerateRings(airfields, [curated], curatedPos, catalog, frontlines, date, runA);
        int countB = AaaAirfieldRingGenerator.GenerateRings(airfields, [curated], curatedPos, catalog, frontlines, date, runB);

        Assert.Equal(3, countA);
        Assert.Equal(countA, countB);
        Assert.DoesNotContain(runA, s => s.Slug.Contains("overlap-field"));

        // Deterministic across runs.
        for (int i = 0; i < countA; i++)
        {
            Assert.Equal(runA[i].Slug, runB[i].Slug);
            Assert.Equal(runA[i].Faction, runB[i].Faction);
            Assert.Equal(runA[i].Units.Length, runB[i].Units.Length);
            for (int u = 0; u < runA[i].Units.Length; u++)
            {
                Assert.Equal(runA[i].Units[u].EquipmentId, runB[i].Units[u].EquipmentId);
                Assert.Equal(runA[i].Units[u].OffsetEastM, runB[i].Units[u].OffsetEastM);
            }
        }

        // RAF Tier 1: 3-4 Allied light/medium guns + 1 searchlight.
        AaaSiteSpec raf = runA.Single(s => s.Slug == "af-aaa-raf-biggin");
        Assert.Equal(AaaFaction.Allied, raf.Faction);
        Assert.InRange(raf.Units.Length, 4, 5);
        Assert.Contains(raf.Units, u => catalog.TryGetEquipment(u.EquipmentId, out AaaEquipmentSpec? eq) && eq!.Category == AaaEquipmentCategory.Searchlight);
        Assert.Contains(raf.Units, u => u.EquipmentId == "bofors-40mm");

        // Luftwaffe Tier 3 strip: 1-2 Axis light guns, 0 searchlights.
        AaaSiteSpec lw = runA.Single(s => s.Slug == "af-aaa-lw-caen-strip");
        Assert.Equal(AaaFaction.Axis, lw.Faction);
        Assert.InRange(lw.Units.Length, 1, 2);
        Assert.DoesNotContain(lw.Units, u => u.EquipmentId == "flakscheinwerfer-150");

        // VVS Eastern Front Tier 2: Soviet light/medium guns.
        AaaSiteSpec vvs = runA.Single(s => s.Slug == "af-aaa-vvs-kursk");
        Assert.Equal(AaaFaction.Allied, vvs.Faction);
        Assert.Contains(vvs.Units, u => u.EquipmentId == "37mm-61k");

        // Spec 0185 density toning: gunDensityScale = 0 skips rings, 0.50 + includeTier3: false drops Tier 3 and trims gun count.
        var zeroOut = new List<AaaSiteSpec>();
        Assert.Equal(0, AaaAirfieldRingGenerator.GenerateRings(
            airfields, [curated], curatedPos, catalog, frontlines, date, zeroOut, gunDensityScale: 0.0));
        Assert.Empty(zeroOut);

        var tonedOut = new List<AaaSiteSpec>();
        int tonedCount = AaaAirfieldRingGenerator.GenerateRings(
            airfields, [curated], curatedPos, catalog, frontlines, date, tonedOut,
            gunDensityScale: 0.50, includeTier3: false);
        Assert.Equal(2, tonedCount);
        Assert.DoesNotContain(tonedOut, s => s.Slug == "af-aaa-lw-caen-strip");
        AaaSiteSpec rafToned = tonedOut.Single(s => s.Slug == "af-aaa-raf-biggin");
        Assert.True(rafToned.Units.Length < raf.Units.Length,
            $"Expected toned Tier 1 RAF ring ({rafToned.Units.Length}) < full ring ({raf.Units.Length}).");
    }

    private static AirfieldPlacementSpec MakeAirfield(
        string id, double eastM, double northM, double lat, double lon, int tier, string op) =>
        new(
            Id: id,
            ProfileId: "raf-paved",
            CenterEast: eastM,
            CenterNorth: northM,
            GridHeadingRad: 0.0,
            FwdE: 0.0,
            FwdN: 1.0,
            RightE: 1.0,
            RightN: 0.0,
            LengthMeters: 1400.0,
            WidthMeters: 45.0,
            HalfWidthMeters: 22.5,
            ClearBoundingHalfEast: 150.0,
            ClearBoundingHalfNorth: 800.0,
            StripBoundingHalfEast: 80.0,
            StripBoundingHalfNorth: 750.0,
            SpawnEast: eastM,
            SpawnNorth: northM - 500.0,
            EcefX: 0.0,
            EcefY: 0.0,
            EcefZ: 0.0,
            Latitude: lat,
            Longitude: lon,
            TrueHeadingDeg: 0.0,
            IsDefault: false,
            SecondaryRunways: null,
            Tier: tier,
            Region: "europe",
            ActiveOperator: op);
}
