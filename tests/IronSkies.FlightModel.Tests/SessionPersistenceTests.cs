using System;
using System.IO;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class SessionPersistenceTests : IDisposable
{
    private readonly string _tempRoot;

    public SessionPersistenceTests()
    {
        _tempRoot = Path.Combine(
            Path.GetTempPath(),
            "iron-skies-session-tests",
            Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(_tempRoot);
    }

    public void Dispose()
    {
        if (Directory.Exists(_tempRoot))
        {
            Directory.Delete(_tempRoot, recursive: true);
        }
    }

    [Fact]
    public void CasChunkStore_DeduplicatesAndDetectsTampering()
    {
        var cas = new CasChunkStore(Path.Combine(_tempRoot, "cas"));
        byte[] payloadA = "normandy-sector-payload-alpha"u8.ToArray();
        byte[] payloadB = "normandy-sector-payload-beta"u8.ToArray();

        CasPutResult first = cas.Put(payloadA, kind: "test");
        CasPutResult duplicate = cas.Put(payloadA, kind: "test");
        CasPutResult second = cas.Put(payloadB, kind: "test");

        Assert.False(first.Deduplicated);
        Assert.True(duplicate.Deduplicated);
        Assert.Equal(first.Sha256, duplicate.Sha256);
        Assert.NotEqual(first.Sha256, second.Sha256);
        Assert.Equal(2, cas.IndexedChunkCount);

        Assert.True(cas.TryGet(first.Sha256, out byte[] readBack, out string? error), error);
        Assert.Equal(payloadA, readBack);
        Assert.True(cas.VerifyAll().IsValid);

        // Tamper with one byte inside the stored chunk and verify detection.
        string chunkPath = cas.GetChunkPath(first.Sha256);
        byte[] tampered = File.ReadAllBytes(chunkPath);
        tampered[0] ^= 0xFF;
        File.WriteAllBytes(chunkPath, tampered);

        Assert.False(cas.TryGet(first.Sha256, out _, out string? tamperError));
        Assert.Contains("mismatch", tamperError, StringComparison.OrdinalIgnoreCase);

        CasVerificationResult verify = cas.VerifyAll();
        Assert.False(verify.IsValid);
        Assert.NotEmpty(verify.Errors);
    }

    [Theory]
    [InlineData(1)]
    [InlineData(10)]
    [InlineData(DeltaJournalCodec.FrameHeaderSize + 5)]
    public void DeltaJournal_ToleratesPartialTailTruncationAndReplaysDeterministically(int corruptTailBytes)
    {
        string walPath = Path.Combine(_tempRoot, "journal", "deltas.wal");
        using (var journal = new DeltaJournal(walPath))
        {
            for (int i = 0; i < 5; i++)
            {
                journal.AppendBuildingDamage(
                    tick: (uint)(100 + i),
                    cellX: 2,
                    cellY: -3,
                    canonicalId: (ulong)(500 + i) << 3,
                    hp: (ushort)(800 - i * 100),
                    maxHp: 1000,
                    flags: new BuildingDamageFlags(DamageStage.Light, FireState.None, (byte)(i & 3)),
                    subSector: (byte)(i + 1),
                    revision: (uint)(i + 1),
                    fireStartTick: 0,
                    flushToDisk: true);
            }
        }

        long cleanLength = new FileInfo(walPath).Length;

        // Simulate a mid-write crash appending partial / corrupt tail bytes.
        using (var fs = new FileStream(walPath, FileMode.Append, FileAccess.Write, FileShare.None))
        {
            byte[] garbage = new byte[corruptTailBytes];
            for (int i = 0; i < garbage.Length; i++)
            {
                garbage[i] = (byte)(0xA0 + (i & 0x0F));
            }

            fs.Write(garbage);
            fs.Flush(flushToDisk: true);
        }

        using (var recovered = new DeltaJournal(walPath))
        {
            int replayedCount = 0;
            DeltaJournalReplayResult replay = recovered.Replay(frame =>
            {
                replayedCount++;
                Assert.Equal(DeltaRecordKind.BuildingDamage, frame.Kind);
            }, repairTruncatedTail: true);

            Assert.Equal(5, replayedCount);
            Assert.Equal(5, replay.RecordsReplayed);
            Assert.Equal(5UL, replay.LastSeq);
            Assert.Equal(cleanLength, replay.ValidByteLength);
            Assert.Equal(corruptTailBytes, replay.TruncatedTailBytes);
            Assert.Equal(cleanLength, new FileInfo(walPath).Length);

            ulong nextSeq = recovered.AppendLandmarkDamage(
                tick: 200,
                landmarkKey: StructureIdentity.LandmarkKeyBase | 0x1234UL,
                hp: 400,
                maxHp: 2000,
                flags: new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 1),
                landmarkRevision: 1,
                fireStartTick: 200,
                flushToDisk: true);
            Assert.Equal(6UL, nextSeq);
        }

        using (var verify = new DeltaJournal(walPath))
        {
            DeltaJournalReplayResult finalReplay = verify.Replay(null, repairTruncatedTail: false);
            Assert.Equal(6, finalReplay.RecordsReplayed);
            Assert.Equal(6UL, finalReplay.LastSeq);
            Assert.Equal(0L, finalReplay.TruncatedTailBytes);
        }
    }

    [Fact]
    public void SessionWorldStore_PreservesDestructionWeatherTimeAndItemsAcrossColdRestart()
    {
        string dbDir = Path.Combine(_tempRoot, "session-db");

        var weather = new WeatherPreset(
            name: "stormy",
            surfaceWindSpeedMs: 12.5,
            surfaceWindDirectionDeg: 245.0,
            shearExponent: 0.16,
            gradientHeightM: 350.0,
            surfaceTurbulence: 0.42,
            turbulenceScaleHeightM: 120.0,
            turbulenceFloor: 0.08,
            visibilityKm: 30.0,
            hazeTopM: 1800.0,
            season: "autumn",
            displayName: "Stormy Channel",
            summary: "Squalls",
            surfaceTemperatureOffsetC: -3.0,
            freezingLevelMslM: 2200.0,
            cloudLayers: new[]
            {
                new CloudLayerSpec(900.0, 2200.0, 0.7, isStormCell: false),
            },
            precipitationKind: PrecipitationKind.Rain,
            precipitationIntensity: 0.65,
            thunderstormActivity: 0.25,
            regions: new[]
            {
                new WeatherRegion(
                    name: "cherbourg_front",
                    latDeg: 49.64,
                    lonDeg: -1.62,
                    innerRadiusKm: 45.0,
                    outerRadiusKm: 60.0,
                    surfaceWindSpeedMs: 16.0,
                    surfaceWindDirectionDeg: 260.0,
                    shearExponent: 0.18,
                    gradientHeightM: 400.0,
                    surfaceTurbulence: 0.55,
                    turbulenceScaleHeightM: 140.0,
                    turbulenceFloor: 0.1,
                    visibilityKm: 18.0,
                    fogTopMslM: 1500.0,
                    surfaceTemperatureOffsetC: -4.0,
                    freezingLevelMslM: 1900.0,
                    cloudLayers: Array.Empty<CloudLayerSpec>(),
                    precipitationKind: PrecipitationKind.Rain,
                    precipitationIntensity: 0.85,
                    thunderstormActivity: 0.4),
            });

        ulong expectedStateHash;
        ulong expectedDestructionHash;
        ulong expectedWireHash;

        using (var store = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot world = store.LoadOrCreateWorld("op-overlord", "normandy-1944", out _);

            // Attach live journal hooks to WorldDestructionState just like runtime host does.
            uint simTick = 1200;
            world.Destruction.BuildingMutated += (cx, cy, cid, hp, maxHp, flags, subSector, rev, fireTick) =>
                store.Journal.AppendBuildingDamage(simTick, cx, cy, cid, hp, maxHp, flags, subSector, rev, fireTick);
            world.Destruction.RazedSectorMutated += (cx, cy, rev, in mask) =>
                store.Journal.AppendRazedSector(simTick, cx, cy, rev, in mask);
            world.Destruction.LandmarkMutated += (key, hp, maxHp, flags, rev, fireTick) =>
                store.Journal.AppendLandmarkDamage(simTick, key, hp, maxHp, flags, rev, fireTick);

            // Pre-checkpoint mutations: weather, time-of-day, destruction, item, airfield, sortie.
            store.RecordWeatherAndTime(
                world, weather, weatherSeed: 0x1234_5678_9ABC_DEF0UL,
                hasTimeOfDay: true, utcHours: 18.5, dayOfYear: 172, tick: simTick);

            world.Destruction.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 3,
                CellY = -2,
                CanonicalId = 1001UL << 3,
                LocalEastM = 450.0,
                LocalNorthM = 700.0,
                ArchetypeIndex = 1,
                BlastDamage = 450.0,
                BreachVariant = 2,
                Tick = simTick,
            });
            world.Destruction.ApplyLandmarkDamage(
                StructureIdentity.LandmarkKeyBase | 0xCAFEBABEUL,
                "church",
                blastDamage: 1800.0,
                breachVariant: 1,
                tick: simTick);

            store.RecordPlacedItem(world, new PlacedWorldItem
            {
                ItemId = 42UL,
                Kind = "beacon",
                Label = "Drop Zone Able",
                EastM = 1234.5,
                NorthM = -567.25,
                AltitudeM = 84.0,
                YawDeg = 90.0,
                OwnerId = 1,
                CreatedTick = simTick,
                Flags = 3,
            }, simTick);

            store.RecordPlacedItem(world, new PlacedWorldItem
            {
                ItemId = 99UL,
                Kind = "annotation",
                Label = "Temporary Marker",
                EastM = 10.0,
                NorthM = 20.0,
                AltitudeM = 5.0,
                YawDeg = 0.0,
                OwnerId = 2,
                CreatedTick = simTick,
                Flags = 1,
            }, simTick);

            store.RecordAirfieldState(world, new AirfieldSessionState
            {
                AirfieldId = "carpiquet",
                FuelStockKg = 14500.0,
                MunitionsStockKg = 6200.0,
                ReadinessPercent = 85,
                ActiveSorties = 2,
                CompletedSorties = 7,
            }, simTick);

            store.SaveCheckpoint(world, weather, simTick);

            // Post-checkpoint delta-journal-only mutations (never checkpointed!).
            simTick = 1440;
            world.Destruction.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 3,
                CellY = -2,
                CanonicalId = 2002UL << 3,
                LocalEastM = 800.0,
                LocalNorthM = 900.0,
                ArchetypeIndex = 0,
                BlastDamage = 900.0,
                BreachVariant = 3,
                Tick = simTick,
            });

            store.RemovePlacedItem(world, 99UL, simTick);
            store.RecordSortie(world, new SortieRecord
            {
                SortieId = 777UL,
                PlayerId = 1,
                Callsign = "Red-1",
                AircraftId = "spitfire-mk9",
                AirfieldId = "carpiquet",
                StartTick = 1200,
                EndTick = simTick,
                Status = SortieStatus.Landed,
            }, simTick);

            expectedDestructionHash = world.Destruction.StateHash();
            expectedWireHash = world.Destruction.WireStateHash();
            expectedStateHash = world.ComputeStateHash();
        }

        // Cold restart: reopen from disk (CAS checkpoint + incremental delta journal replay).
        using (var reopened = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot restored = reopened.LoadOrCreateWorld("op-overlord", "normandy-1944", out DeltaJournalReplayResult replay);

            Assert.True(replay.RecordsReplayed >= 3);
            Assert.Equal("op-overlord", restored.Metadata.SessionId);
            Assert.Equal("normandy-1944", restored.Metadata.TheatreId);
            Assert.True(restored.Metadata.HasTimeOfDay);
            Assert.Equal(18.5, restored.Metadata.UtcHours);
            Assert.Equal(172, restored.Metadata.DayOfYear);
            Assert.Equal("stormy", restored.Metadata.WeatherPresetId);
            Assert.Equal(0x1234_5678_9ABC_DEF0UL, restored.Metadata.WeatherSeed);

            Assert.NotNull(restored.RestoredWeatherPreset);
            Assert.Equal("stormy", restored.RestoredWeatherPreset!.Name);
            Assert.Equal(12.5, restored.RestoredWeatherPreset.SurfaceWindSpeedMs);
            Assert.Equal(30.0, restored.RestoredWeatherPreset.VisibilityKm);
            Assert.Single(restored.RestoredWeatherPreset.Regions);
            Assert.Equal("cherbourg_front", restored.RestoredWeatherPreset.Regions[0].Name);

            Assert.Single(restored.PlacedItems);
            Assert.True(restored.PlacedItems.ContainsKey(42UL));
            Assert.False(restored.PlacedItems.ContainsKey(99UL));
            Assert.Equal("Drop Zone Able", restored.PlacedItems[42UL].Label);

            Assert.True(restored.Airfields.TryGetValue("carpiquet", out AirfieldSessionState? af));
            Assert.Equal(85, af!.ReadinessPercent);
            Assert.Equal(7u, af.CompletedSorties);

            Assert.True(restored.Sorties.TryGetValue(777UL, out SortieRecord? sortie));
            Assert.Equal(SortieStatus.Landed, sortie!.Status);
            Assert.Equal("Red-1", sortie.Callsign);

            Assert.Equal(expectedDestructionHash, restored.Destruction.StateHash());
            Assert.Equal(expectedWireHash, restored.Destruction.WireStateHash());
            Assert.Equal(expectedStateHash, restored.ComputeStateHash());
            Assert.True(reopened.VerifyIntegrity().IsValid);
        }
    }

    [Fact]
    public void BackupAndRestore_RoundTripsBitIdenticallyAndDetectsTampering()
    {
        string dbDir = Path.Combine(_tempRoot, "live-db");
        string backupDir = Path.Combine(_tempRoot, "backup-db");

        ulong originalHash;
        using (var store = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot world = store.LoadOrCreateWorld("bak-session", "europe-1944", out _);
            var calm = new WeatherPreset("calm", 0.0, 0.0, 1.0 / 7.0, 200.0, 0.0, 100.0, 0.0);
            store.RecordWeatherAndTime(world, calm, 777UL, hasTimeOfDay: true, utcHours: 6.25, dayOfYear: 180, tick: 10);
            world.Destruction.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = -4,
                CellY = 9,
                CanonicalId = 888UL << 3,
                LocalEastM = 100.0,
                LocalNorthM = 200.0,
                ArchetypeIndex = 0,
                BlastDamage = 650.0,
                BreachVariant = 1,
                Tick = 10,
            });
            store.RecordPlacedItem(world, new PlacedWorldItem
            {
                ItemId = 7UL,
                Kind = "supply_cache",
                Label = "Depot 7",
                EastM = 50.0,
                NorthM = 60.0,
                AltitudeM = 12.0,
                YawDeg = 45.0,
                OwnerId = 1,
                CreatedTick = 10,
            }, 10);
            store.SaveCheckpoint(world, calm, 10);
            originalHash = world.ComputeStateHash();

            BackupManifest backupManifest = store.BackupTo(backupDir);
            Assert.NotEmpty(backupManifest.Files);
        }

        // Wipe the live directory completely.
        Directory.Delete(dbDir, recursive: true);
        Assert.False(Directory.Exists(dbDir));

        // Restore and assert exact bit-identical state hash.
        SessionWorldStore.RestoreFrom(backupDir, dbDir);
        using (var restoredStore = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot restored = restoredStore.LoadOrCreateWorld("bak-session", "europe-1944", out _);
            Assert.Equal(originalHash, restored.ComputeStateHash());
            Assert.Equal(6.25, restored.Metadata.UtcHours);
            Assert.Equal(180, restored.Metadata.DayOfYear);
            Assert.True(restoredStore.VerifyIntegrity().IsValid);
        }

        // Corrupting backup manifest target file must fail restore cleanly.
        string backupManifestFile = Path.Combine(backupDir, "manifest.json");
        File.AppendAllText(backupManifestFile, " ");
        Assert.Throws<InvalidDataException>(() => SessionWorldStore.RestoreFrom(backupDir, dbDir + "-bad"));
    }

    [Fact]
    public void DeltaJournalCodec_ZeroHeapAllocationsOnHotFrameFormatting()
    {
        Span<byte> scratch = stackalloc byte[128];
        RazedSectorMask mask = default;
        mask.Set(3, 5);

        // Warm up JIT.
        DeltaJournalCodec.TryFormatBuildingDamageFrame(
            scratch, 1, 100, 1, 2, 1000UL << 3, 500, 1000, 1, 4, 2, 50, out _);
        DeltaJournalCodec.TryFormatRazedSectorFrame(scratch, 2, 101, 1, 2, 3, in mask, out _);
        DeltaJournalCodec.TryFormatLandmarkDamageFrame(
            scratch, 3, 102, StructureIdentity.LandmarkKeyBase | 1UL, 200, 1000, 3, 1, 60, out _);

        byte[] buffer = new byte[128];
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                DeltaJournalCodec.TryFormatBuildingDamageFrame(
                    buffer, (ulong)(i + 1), (uint)i, 1, 2, 1000UL << 3, 500, 1000, 1, 4, 2, 50, out _);
                DeltaJournalCodec.TryFormatRazedSectorFrame(
                    buffer, (ulong)(i + 2), (uint)i, 1, 2, 3, in mask, out _);
                DeltaJournalCodec.TryFormatLandmarkDamageFrame(
                    buffer, (ulong)(i + 3), (uint)i, StructureIdentity.LandmarkKeyBase | 1UL, 200, 1000, 3, 1, 60, out _);
            }
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void SessionPersistenceModel_HasZeroForbiddenDeterminismOrEngineTokens()
    {
        string repoRoot = FindRepoRoot();
        string modelPath = Path.Combine(repoRoot, "src", "IronSkies.FlightModel", "World", "SessionPersistenceModel.cs");
        string source = File.ReadAllText(modelPath);

        string[] forbiddenPatterns =
        {
            @"\bSystem\.Math\.",
            @"\bMath\.",
            @"\bMathF\.",
            @"\bfloat\b",
            @"\bRandom\b",
            @"\bParallel\b",
            @"\bGodot\b",
        };

        foreach (string pattern in forbiddenPatterns)
        {
            Assert.False(
                Regex.IsMatch(source, pattern),
                $"Forbidden token matching '{pattern}' found in SessionPersistenceModel.cs");
        }
    }

    [Fact]
    public void NetProtocol_SessionTime_RoundTripsAndRejectsMalformed()
    {
        var original = new NetProtocol.NetSessionTime(HasTimeOfDay: true, UtcHours: 18.75, DayOfYear: 172);
        byte[] packet = NetProtocol.EncodeSessionTime(in original);
        Assert.Equal(NetProtocol.TypeSessionTime, packet[0]);

        Assert.True(NetProtocol.TryDecodeSessionTime(packet, out NetProtocol.NetSessionTime decoded));
        Assert.Equal(original, decoded);

        Assert.False(NetProtocol.TryDecodeSessionTime(null, out _));
        Assert.False(NetProtocol.TryDecodeSessionTime(new byte[] { NetProtocol.TypeSessionTime, 1 }, out _));
    }

    [Fact]
    public void AdvanceCelestialTime_WrapsHoursAndAdvancesDayOfYearDeterministically()
    {
        (double h1, int d1) = SessionWorldMetadata.AdvanceCelestialTime(23.5, 172, 3600.0);
        Assert.Equal(0.5, h1, 12);
        Assert.Equal(173, d1);

        (double h2, int d2) = SessionWorldMetadata.AdvanceCelestialTime(23.0, 365, 7200.0);
        Assert.Equal(1.0, h2, 12);
        Assert.Equal(1, d2);
    }

    [Fact]
    public void SessionWorldStore_PreservesRazedSectorsAndFireBurnDownAcrossRestartAndTruncatedWal()
    {
        string dbDir = Path.Combine(_tempRoot, "razed-wal-db");
        var cfg = DestructionConfig.CreateDefault();
        ulong expectedHash;
        ulong expectedWireHash;

        using (var store = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot world = store.LoadOrCreateWorld(
                "razed-session", "normandy-1944", out _,
                destructionMaxTrackedPerCell: 4, destructionConfig: cfg);

            uint tick = 10;
            world.Destruction.BuildingMutated += (cx, cy, cid, hp, maxHp, flags, subSector, rev, fireTick) =>
                store.Journal.AppendBuildingDamage(tick, cx, cy, cid, hp, maxHp, flags, subSector, rev, fireTick);
            world.Destruction.RazedSectorMutated += (cx, cy, rev, in mask) =>
                store.Journal.AppendRazedSector(tick, cx, cy, rev, in mask);

            // Exceed maxTrackedPerCell=4 in sub-sector (1,2) so a razed sector is promoted.
            for (int i = 0; i < 6; i++)
            {
                tick++;
                world.Destruction.ApplyBuildingDamage(new BuildingDamageRequest
                {
                    CellX = 5,
                    CellY = 6,
                    CanonicalId = (ulong)(3000 + i) << 3,
                    LocalEastM = 125.0 * 1.5,
                    LocalNorthM = 125.0 * 2.5,
                    ArchetypeIndex = 4, // Barn (300 HP)
                    BlastDamage = 500.0,
                    BreachVariant = (byte)(i & 3),
                    Tick = tick,
                });
            }

            // Advance fire ticks to exercise StepFire persistence hook.
            tick += 240 * 200;
            world.Destruction.StepFire(tick);

            expectedHash = world.Destruction.StateHash();
            expectedWireHash = world.Destruction.WireStateHash();
            Assert.False(world.Destruction.GetRazedMask(5, 6).IsEmpty);
        }

        // Simulate crash leaving partial bytes at the tail of deltas.wal.
        string walPath = Path.Combine(dbDir, "journal", "deltas.wal");
        using (var fs = new FileStream(walPath, FileMode.Append, FileAccess.Write, FileShare.None))
        {
            fs.Write(new byte[] { 0x49, 0x44, 0x4A, 0x31, 0x01, 0x00, 0x00 });
            fs.Flush(flushToDisk: true);
        }

        using (var reopened = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot restored = reopened.LoadOrCreateWorld(
                "razed-session", "normandy-1944", out DeltaJournalReplayResult replay,
                destructionMaxTrackedPerCell: 4, destructionConfig: cfg);

            Assert.Equal(7L, replay.TruncatedTailBytes);
            Assert.False(restored.Destruction.GetRazedMask(5, 6).IsEmpty);
            Assert.Equal(expectedHash, restored.Destruction.StateHash());
            Assert.Equal(expectedWireHash, restored.Destruction.WireStateHash());
        }
    }

    private static string FindRepoRoot()
    {
        string dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "AGENTS.md")))
            {
                return dir;
            }

            dir = Directory.GetParent(dir)?.FullName ?? "";
        }

        throw new DirectoryNotFoundException("Could not locate repository root from test base directory.");
    }
}
