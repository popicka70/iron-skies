using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class StrategicHazardTests
{
    private static string StructuresAssetDir()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "structures")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", "structures");
    }

    private static (HazardPropertyCatalog Hazards, StrategicFacilityCatalog Facilities) LoadCatalogs()
    {
        string dir = StructuresAssetDir();
        HazardPropertyCatalog hazards = HazardPropertyCatalog.LoadFromFile(Path.Combine(dir, "hazard_properties.json"));
        StrategicFacilityCatalog facilities = StrategicFacilityCatalog.LoadFromFile(Path.Combine(dir, "strategic_facilities.json"), hazards);
        return (hazards, facilities);
    }

    [Fact]
    public void Catalogs_LoadKebabCaseProfilesAndCuratedMultiComponentComplexes()
    {
        var (hazards, facilities) = LoadCatalogs();
        Assert.Equal(12, hazards.Count);
        Assert.True(hazards.TryGetProfile("ammo-depot", out _));
        Assert.True(hazards.TryGetProfile("oil-refinery", out _));
        Assert.True(hazards.TryGetProfile("fuel-depot", out _));
        Assert.True(hazards.TryGetProfile("airfield-pol-dump", out _));
        Assert.True(hazards.TryGetProfile("u-boat-pen", out _));
        Assert.True(hazards.TryGetProfile("flak-tower", out _));
        Assert.True(hazards.TryGetProfile("reinforced-bunker", out _));
        Assert.True(hazards.TryGetProfile("industrial-warehouse", out _));

        Assert.True(facilities.Count >= 7);
        var active = new List<StrategicFacilitySpec>();
        facilities.GetActiveFacilities(new MissionDate(1944, 6, 10), active);
        Assert.Contains(active, f => f.Slug == "gelsenkirchen-refinery" && f.Components.Length == 13);
    }

    [Fact]
    public void WeaponExceptions_CannonIgnitesPolButNotBunkersAndLightGpResisted()
    {
        var (hazards, facilities) = LoadCatalogs();
        var resolver = new StrategicHazardResolver(
            [facilities.Facilities[0], facilities.Facilities[4]], // Caen POL dump + Bremen U-boat pen
            [Vec3.Zero, new Vec3(5000.0, 0.0, 0.0)],
            hazards);

        // .303 (7.7 mm) rejected even on fuel dump; 12.7 mm API ignites POL tank.
        Assert.False(resolver.ApplyCannonHit(2001, 0, caliberMm: 7.7, isIncendiary: true, 40.0, 8.0));
        Assert.False(resolver.ApplyCannonHit(2001, 0, caliberMm: 20.0, isIncendiary: false, 80.0, 12.0));
        Assert.True(resolver.ApplyCannonHit(2001, 0, caliberMm: 12.7, isIncendiary: true, 160.0, 18.0));
        Assert.Equal(StrategicComponentStage.BurningOrVenting, resolver.GetComponentStage(0, 0));

        // U-boat pen rejects cannon fire completely and shrugs off light GP bombs (<= 0.06x).
        Assert.False(resolver.ApplyCannonHit(2005, 0, caliberMm: 20.0, isIncendiary: true, 500.0, 20.0));
        Assert.True(resolver.ApplyOrdnanceHit(2005, 0, rawDamage: 1000.0, penetrationMmRha: 20.0, effectiveExplosiveKg: 120.0));
        Assert.True(resolver.GetComponentIntegrity(1, 0) > 0.99);

        // Heavy AP / earthquake-class bomb breaches U-boat pen normally.
        Assert.True(resolver.ApplyOrdnanceHit(2005, 0, rawDamage: 10000.0, penetrationMmRha: 180.0, effectiveExplosiveKg: 2500.0));
        Assert.True(resolver.GetComponentIntegrity(1, 0) < 0.70);
    }

    [Fact]
    public void AmmoSympatheticCascade_EmitsPrimarySecondaryAndAircraftHazardAndDropsDepthOver4()
    {
        var (hazards, facilities) = LoadCatalogs();
        StrategicFacilitySpec ammoDepot = facilities.Facilities[1]; // Cherbourg ammo depot (2002)
        var resolver = new StrategicHazardResolver([ammoDepot], [Vec3.Zero], hazards, seed: 99UL);

        // Enqueue depth > MaxCascadeDepth must be dropped.
        Assert.False(resolver.TryEnqueueCascade(2002, 0, StrategicCascadeKind.PrimarySympathetic, 0.5, 500.0, StrategicHazardResolver.MaxCascadeDepth + 1, true));
        Assert.Equal(1, resolver.DroppedCascadeCount);

        // Destroy Magazine_01 -> schedules primary + 6..24 secondaries.
        Assert.True(resolver.ApplyOrdnanceHit(2002, 0, 1500.0, 50.0, 300.0));
        Assert.Equal(StrategicComponentStage.CookOffPending, resolver.GetComponentStage(0, 0));
        Assert.InRange(resolver.PendingCascadeCount, 7, 25);

        ReadOnlySpan<Vec3> lowAircraft = [new Vec3(-40.0, -24.0, 60.0)];
        Span<StrategicAircraftBlastHazard> hazardsOut = stackalloc StrategicAircraftBlastHazard[4];
        resolver.Step(0.5, 0.0, 0.0, 0.0, lowAircraft, hazardsOut, out int hCount);

        Assert.True(hCount > 0);
        Assert.True(hazardsOut[0].OverpressureKpa > 10.0);
        Assert.True(hazardsOut[0].NormalizedAirframeDamage > 0.0);
        Assert.True(resolver.GetFacilityOutputMultiplier(0) < 1.0);

        Span<DetonationEvent> dets = stackalloc DetonationEvent[64];
        Span<StrategicBlastImpulse> impulses = stackalloc StrategicBlastImpulse[64];
        int detCount = resolver.DrainDetonations(dets);
        int impCount = resolver.DrainBlastImpulses(impulses);
        Assert.True(detCount >= 1);
        Assert.True(impCount >= 1);
        Assert.True(resolver.ActivePlumeCount >= 1);
    }

    [Fact]
    public void QueueCap_StrictlyBoundedAt256PendingCascades()
    {
        var (hazards, facilities) = LoadCatalogs();
        var resolver = new StrategicHazardResolver([facilities.Facilities[1]], [Vec3.Zero], hazards);

        int accepted = 0;
        for (int i = 0; i < 300; i++)
        {
            if (resolver.TryEnqueueCascade(2002, 0, StrategicCascadeKind.SecondaryCookOff, 5.0, 50.0, 1, false))
            {
                accepted++;
            }
        }

        Assert.Equal(StrategicHazardResolver.MaxPendingCascades, accepted);
        Assert.Equal(StrategicHazardResolver.MaxPendingCascades, resolver.PendingCascadeCount);
        Assert.Equal(44, resolver.DroppedCascadeCount);
    }

    [Fact]
    public void ThermalRadiationSpread_SchedulesBleveAndWeatherAttenuatesHeating()
    {
        var (hazards, facilities) = LoadCatalogs();
        StrategicFacilitySpec refinery = facilities.Facilities[3]; // Gelsenkirchen (2004)
        var dry = new StrategicHazardResolver([refinery], [Vec3.Zero], hazards, seed: 7UL);
        var wet = new StrategicHazardResolver([refinery], [Vec3.Zero], hazards, seed: 7UL);

        // Ignite Tank_01 (index 1, neighbour Tank_02 is 30 m away inside 2.5 * 14 m = 35 m).
        dry.ApplyCannonHit(2004, 1, 20.0, true, 500.0, 15.0);
        wet.ApplyCannonHit(2004, 1, 20.0, true, 500.0, 15.0);
        Assert.True(dry.IsComponentBlevePending(0, 1));

        Span<StrategicAircraftBlastHazard> ah = stackalloc StrategicAircraftBlastHazard[1];
        // Sample at t = 15 s (before the 20-90 s BLEVE rupture) to isolate weather-attenuated thermal radiation.
        for (int i = 0; i < 15; i++)
        {
            dry.Step(1.0, 0.0, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
            wet.Step(1.0, 0.9, 0.9, 0.5, ReadOnlySpan<Vec3>.Empty, ah, out _);
        }

        Assert.True(dry.GetComponentThermalHeat(0, 2) > 0.0);
        Assert.True(dry.GetComponentThermalHeat(0, 2) > wet.GetComponentThermalHeat(0, 2));

        // Continue to t = 100 s: BLEVE executes within the 20-90 s window.
        for (int i = 15; i < 100; i++)
        {
            dry.Step(1.0, 0.0, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
            wet.Step(1.0, 0.9, 0.9, 0.5, ReadOnlySpan<Vec3>.Empty, ah, out _);
        }

        Assert.Equal(StrategicComponentStage.CatastrophicDestroyed, dry.GetComponentStage(0, 1));
    }

    [Fact]
    public void IsspV1Sidecar_RoundTripsSortedAndRejectsCorruptCrc()
    {
        StrategicSidecarEntry[] input =
        [
            new(300UL << 3, 2, 1),
            new(100UL << 3, 0, 0),
            new(200UL << 3, 4, 3),
        ];
        Span<byte> bytes = stackalloc byte[StrategicSidecarCodec.GetEncodedSize(input.Length)];
        int len = StrategicSidecarCodec.Encode(0x1234_5678u, 0, input, bytes);
        Assert.Equal(StrategicSidecarCodec.HeaderSize + 3 * StrategicSidecarCodec.EntrySize, len);

        Assert.True(StrategicSidecarCodec.TryDecode(bytes[..len], out StrategicSidecarTable? table));
        Assert.NotNull(table);
        Assert.Equal(3, table!.Count);
        Assert.True(table.TryLookup(200UL << 3, out ushort profileIdx, out ushort flags));
        Assert.Equal((ushort)4, profileIdx);
        Assert.Equal((ushort)3, flags);
        Assert.False(table.TryLookup(999UL << 3, out _, out _));

        // Corrupt a payload byte -> CRC rejection.
        bytes[bytes.Length - 1] ^= 0xFF;
        Assert.False(StrategicSidecarCodec.TryDecode(bytes[..len], out _));
    }

    [Fact]
    public void HazardNetProtocol_RoundTripsStateAckAnd48ByteCascadeEvent()
    {
        StrategicComponentNetEntry[] entries =
        [
            new(2004, 1, StrategicComponentStage.BurningOrVenting, HazardNetProtocol.QuantizeUnit01(0.45), HazardNetProtocol.QuantizeUnit01(1.0), HazardNetProtocol.CompFlagOnFire | HazardNetProtocol.CompFlagBlevePending, 420),
        ];
        Span<byte> sbuf = stackalloc byte[HazardNetProtocol.MaxStatePacketSize];
        int sLen = HazardNetProtocol.EncodeStrategicState(777u, 3, isEcef: true, entries, sbuf, out int written);
        Assert.Equal(1, written);
        Assert.True(sLen <= HazardNetProtocol.MaxStatePacketSize);

        Span<StrategicComponentNetEntry> outEntries = stackalloc StrategicComponentNetEntry[4];
        Assert.True(HazardNetProtocol.TryDecodeStrategicState(sbuf[..sLen], outEntries, out uint tick, out ushort rev, out bool isAck, out bool isEcef, out int count));
        Assert.Equal(777u, tick);
        Assert.Equal((ushort)3, rev);
        Assert.False(isAck);
        Assert.True(isEcef);
        Assert.Equal(1, count);
        Assert.Equal(entries[0], outEntries[0]);

        var cascade = new StrategicCascadeNetEvent(
            2004, 1, StrategicCascadeKind.BleveFireball, IsEcef: true, IsPrimary: true, TriggersBleve: true,
            Seed: 0xDEAD_BEEFu, EquivalentTntKg: 2200.0, new Vec3(4001234.5, 495123.25, 4976543.0), DurationSec: 720.0);
        Span<byte> cbuf = stackalloc byte[HazardNetProtocol.CascadeEventPacketSize];
        int cLen = HazardNetProtocol.EncodeCascadeEvent(in cascade, cbuf);
        Assert.Equal(48, cLen);
        Assert.True(HazardNetProtocol.TryDecodeCascadeEvent(cbuf, out StrategicCascadeNetEvent decoded));
        Assert.Equal(cascade, decoded);
    }

    [Fact]
    public void Resolver_IsDeterministicAndAllocatesZeroBytesPerTick()
    {
        var (hazards, facilities) = LoadCatalogs();
        StrategicFacilitySpec refinery = facilities.Facilities[3];
        var a = new StrategicHazardResolver([refinery], [Vec3.Zero], hazards, seed: 12345UL);
        var b = new StrategicHazardResolver([refinery], [Vec3.Zero], hazards, seed: 12345UL);

        a.ApplyCannonHit(2004, 1, 20.0, true, 500.0, 15.0);
        b.ApplyCannonHit(2004, 1, 20.0, true, 500.0, 15.0);

        Span<StrategicAircraftBlastHazard> ah = stackalloc StrategicAircraftBlastHazard[2];
        a.Step(0.5, 0.1, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
        b.Step(0.5, 0.1, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 60; i++)
        {
            a.Step(0.5, 0.1, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, after - before);

        for (int i = 0; i < 60; i++)
        {
            b.Step(0.5, 0.1, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
        }

        Assert.Equal(a.GetFacilityOutputMultiplier(0), b.GetFacilityOutputMultiplier(0));
        for (int c = 0; c < refinery.Components.Length; c++)
        {
            Assert.Equal(a.GetComponentStage(0, c), b.GetComponentStage(0, c));
            Assert.Equal(a.GetComponentThermalHeat(0, c), b.GetComponentThermalHeat(0, c));
        }
    }

    [Fact]
    public void ExpandedFacilitiesIncludeAllTheatreAmmoDepotsAndPloiestiRefineries()
    {
        var (_, facilities) = LoadCatalogs();
        Assert.True(facilities.Count >= 28, $"Expected >= 28 strategic complexes (2001..2028), got {facilities.Count}");

        var all = facilities.Facilities;
        int ammoDepotCount = 0;
        bool hasAstraRomana = false;
        bool hasConcordiaVega = false;
        for (int i = 0; i < all.Length; i++)
        {
            if (all[i].Slug.Contains("ammo-depot", StringComparison.Ordinal)
                || all[i].Slug.Contains("bomb-depot", StringComparison.Ordinal))
            {
                ammoDepotCount++;
            }
            if (all[i].Slug == "ploiesti-astra-romana-refinery")
            {
                hasAstraRomana = true;
                Assert.All(all[i].Components, c => Assert.Equal("landmark_zone", c.ShapeKind));
            }
            if (all[i].Slug == "ploiesti-concordia-vega-refinery")
            {
                hasConcordiaVega = true;
                Assert.All(all[i].Components, c => Assert.Equal("landmark_zone", c.ShapeKind));
            }
        }

        Assert.True(ammoDepotCount >= 13, $"Expected >= 13 theatre ammo depots across European operations, got {ammoDepotCount}");
        Assert.True(hasAstraRomana);
        Assert.True(hasConcordiaVega);
    }

    [Fact]
    public void WeaponSegmentHit_IgnitesRefineryTankTracksElapsedAndAllocatesZeroBytes()
    {
        var (hazards, facilities) = LoadCatalogs();
        StrategicFacilitySpec refinery = facilities.Facilities[3]; // Gelsenkirchen (2004)
        var resolver = new StrategicHazardResolver([refinery], [Vec3.Zero], hazards, seed: 55UL);

        // Tank_01 sits at (-75, -28, 0), radius 14 m, height 12 m.
        var segStart = new Vec3(-110.0, -28.0, 22.0);
        var segEnd = new Vec3(-65.0, -28.0, 2.0);
        bool hit = resolver.TryApplyWeaponSegmentHit(
            segStart, segEnd, caliberMm: 20.0, isIncendiary: true,
            rawDamage: 500.0, penetrationMmRha: 22.0, out uint hitFac, out int hitComp);
        Assert.True(hit);
        Assert.Equal(2004u, hitFac);
        Assert.Equal(1, hitComp);
        Assert.Equal(StrategicComponentStage.BurningOrVenting, resolver.GetComponentStage(0, 1));

        Span<StrategicAircraftBlastHazard> ah = stackalloc StrategicAircraftBlastHazard[1];
        for (int i = 0; i < 10; i++)
        {
            resolver.Step(1.0, 0.0, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
        }

        Assert.True(resolver.ActivePlumeCount >= 1);
        Assert.True(resolver.ActivePlumes[0].ElapsedSeconds >= 9.5);
        Assert.True(resolver.ActivePlumes[0].FireRadiusM >= 10.0);

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            resolver.TryApplyWeaponSegmentHit(
                segStart, segEnd, caliberMm: 20.0, isIncendiary: true,
                rawDamage: 120.0, penetrationMmRha: 22.0, out _, out _);
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void FuelTrainConsistTemplate_ProducesMultiTankerConsist()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "game", "assets", "vehicles", "ground_vehicles.json")))
        {
            dir = dir.Parent;
        }
        Assert.NotNull(dir);
        var catalog = IronSkies.FlightModel.Vehicles.GroundVehicleCatalog.LoadFromFile(
            Path.Combine(dir!.FullName, "game", "assets", "vehicles", "trains.json"));

        string[] cars = IronSkies.FlightModel.Traffic.RailConsistTemplates.BuildFuelTrainConsistCars(
            catalog, isAllied: false);

        Assert.True(cars.Length >= 8);
        int tankerCount = 0;
        for (int i = 0; i < cars.Length; i++)
        {
            if (cars[i] == "tanker_zas")
            {
                tankerCount++;
            }
        }
        Assert.True(tankerCount >= 6, $"Expected >= 6 tanker_zas cars in fuel train consist, got {tankerCount}");
    }
}
