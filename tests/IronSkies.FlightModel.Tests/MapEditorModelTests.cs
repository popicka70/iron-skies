using System;
using System.IO;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class MapEditorModelTests : IDisposable
{
    private readonly string _tempRoot;

    public MapEditorModelTests()
    {
        _tempRoot = Path.Combine(
            Path.GetTempPath(),
            "iron-skies-map-editor-tests",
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
    public void SourceContainsZeroForbiddenTokens()
    {
        string repoRoot = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
        string modelPath = Path.Combine(repoRoot, "src", "IronSkies.FlightModel", "World", "MapEditorModel.cs");
        Assert.True(File.Exists(modelPath), $"Missing {modelPath}");
        string source = File.ReadAllText(modelPath);

        string[] patterns =
        {
            @"System\.Math\.",
            @"\bMath\.",
            @"\bMathF\.",
            @"\bfloat\b",
            @"\bRandom\b",
            @"\bParallel\b",
            @"\bGodot\b",
        };

        foreach (string pattern in patterns)
        {
            Match match = Regex.Match(source, pattern);
            Assert.False(match.Success, $"Forbidden token '{pattern}' found at index {match.Index}: '{match.Value}'");
        }
    }

    [Fact]
    public void PlaceAndSpatialRemove_FindsNearestAndClampsParameters()
    {
        var model = new MapEditorModel("normandy-1944");
        MapEditorPlacedObject a = model.PlaceObject(
            EditorPlaceableKind.Revetment, 700.0, 5900.0, 42.5, yawDeg: -45.0, scale: 1.5);
        MapEditorPlacedObject b = model.PlaceObject(
            EditorPlaceableKind.FuelDrums, 718.0, 5904.0, 42.5, yawDeg: 405.0, scale: 99.0);
        MapEditorPlacedObject c = model.PlaceObject(
            EditorPlaceableKind.SandbagPit, 750.0, 5950.0, 43.0, yawDeg: 90.0, scale: 0.01);

        Assert.Equal(3, model.ObjectCount);
        Assert.Equal(315.0, a.YawDeg, 9);
        Assert.Equal(45.0, b.YawDeg, 9);
        Assert.Equal(MapEditorModel.MaxScale, b.Scale, 9);
        Assert.Equal(MapEditorModel.MinScale, c.Scale, 9);

        int nearestIdx = model.FindNearestObject(716.0, 5903.0, 10.0, out MapEditorPlacedObject nearest);
        Assert.Equal(1, nearestIdx);
        Assert.Equal(b.Id, nearest.Id);

        int missIdx = model.FindNearestObject(1000.0, 6000.0, 10.0, out _);
        Assert.Equal(-1, missIdx);

        Assert.True(model.TryRemoveNearestObject(716.0, 5903.0, 10.0, out MapEditorPlacedObject removed));
        Assert.Equal(b.Id, removed.Id);
        Assert.Equal(2, model.ObjectCount);
        Assert.Equal(-1, model.FindNearestObject(718.0, 5904.0, 5.0));
    }

    [Fact]
    public void GroundPatchBrushing_ClampsRadiusAndOpacityAndSupportsNearestQuery()
    {
        var model = new MapEditorModel("normandy-1944");
        MapEditorGroundPatch p1 = model.PaintGround(
            GroundBrushKind.Dirt, 680.0, 5880.0, 42.0, radiusMeters: 15.0, opacity: 0.85);
        MapEditorGroundPatch p2 = model.PaintGround(
            GroundBrushKind.Crater, 720.0, 5910.0, 42.2, radiusMeters: 500.0, opacity: 5.0);

        Assert.Equal(2, model.GroundPatchCount);
        Assert.Equal(15.0, p1.RadiusMeters, 9);
        Assert.Equal(0.85, p1.Opacity, 9);
        Assert.Equal(MapEditorModel.MaxBrushRadiusMeters, p2.RadiusMeters, 9);
        Assert.Equal(MapEditorModel.MaxBrushOpacity, p2.Opacity, 9);

        int idx = model.FindNearestGroundPatch(719.0, 5911.0, 8.0, out MapEditorGroundPatch found);
        Assert.Equal(1, idx);
        Assert.Equal(p2.Id, found.Id);
    }

    [Fact]
    public void UndoRedoParity_WorksAcrossPlaceRemoveAndPaintWithBoundedDepth()
    {
        var model = new MapEditorModel("normandy-1944", maxHistoryDepth: 4);

        MapEditorPlacedObject obj1 = model.PlaceObject(EditorPlaceableKind.Bowser, 10.0, 20.0, 5.0, 0.0, 1.0);
        MapEditorPlacedObject obj2 = model.PlaceObject(EditorPlaceableKind.MarkerPost, 30.0, 40.0, 5.0, 90.0, 1.0);
        MapEditorGroundPatch patch1 = model.PaintGround(GroundBrushKind.Scorch, 15.0, 25.0, 5.0, 8.0, 0.9);
        Assert.True(model.TryRemoveObject(obj1.Id, out _));
        MapEditorGroundPatch patch2 = model.PaintGround(GroundBrushKind.Crater, 50.0, 60.0, 5.0, 10.0, 0.95);

        // History depth is 4, so 5th operation evicted the earliest PlaceObject(obj1) from undo ring.
        Assert.Equal(4, model.UndoCount);
        Assert.Equal(1, model.ObjectCount);
        Assert.Equal(2, model.GroundPatchCount);
        ulong fullHash = model.ComputeStateHash();

        // Undo 1: paint2 removed
        Assert.True(model.Undo(out MapEditorDeltaMutation m1));
        Assert.True(m1.IsValid && m1.IsGroundPatch && m1.IsRemoval);
        Assert.Equal(patch2.Id, m1.GroundPatch.Id);
        Assert.Equal(1, model.GroundPatchCount);

        // Undo 2: remove(obj1) restored
        Assert.True(model.Undo(out MapEditorDeltaMutation m2));
        Assert.True(m2.IsValid && !m2.IsGroundPatch && !m2.IsRemoval);
        Assert.Equal(obj1.Id, m2.PlacedObject.Id);
        Assert.Equal(2, model.ObjectCount);

        // Undo 3: paint1 removed
        Assert.True(model.Undo(out MapEditorDeltaMutation m3));
        Assert.True(m3.IsValid && m3.IsGroundPatch && m3.IsRemoval);
        Assert.Equal(patch1.Id, m3.GroundPatch.Id);
        Assert.Equal(0, model.GroundPatchCount);

        // Undo 4: place(obj2) removed
        Assert.True(model.Undo(out MapEditorDeltaMutation m4));
        Assert.True(m4.IsValid && !m4.IsGroundPatch && m4.IsRemoval);
        Assert.Equal(obj2.Id, m4.PlacedObject.Id);
        Assert.Equal(1, model.ObjectCount);

        // Ring exhausted
        Assert.False(model.Undo());
        Assert.Equal(4, model.RedoCount);

        // Redo all 4 restores identical state hash
        while (model.Redo()) { }
        Assert.Equal(0, model.RedoCount);
        Assert.Equal(4, model.UndoCount);
        Assert.Equal(fullHash, model.ComputeStateHash());
    }

    [Fact]
    public void JsonDeltaSerializationAndFileRoundTrip_AreDeterministic()
    {
        var source = new MapEditorModel("normandy-1944");
        source.PlaceObject(EditorPlaceableKind.Revetment, 610.5, 5812.25, 43.125, 90.0, 1.0);
        source.PlaceObject(EditorPlaceableKind.Barricade, 645.0, 5830.0, 43.25, 135.0, 1.25);
        source.PlaceObject(EditorPlaceableKind.TreeCluster, 590.0, 5790.0, 43.5, 18.0, 1.1);
        source.PaintGround(GroundBrushKind.Dirt, 615.0, 5815.0, 43.1, 18.0, 0.88);
        source.PaintGround(GroundBrushKind.Crater, 650.0, 5840.0, 43.2, 9.5, 0.96);

        string jsonA = source.SerializeDeltaJson();
        string jsonB = source.SerializeDeltaJson();
        Assert.Equal(jsonA, jsonB);

        string filePath = Path.Combine(_tempRoot, "map_deltas", "normandy-1944.json");
        source.SaveDeltaFile(filePath);
        Assert.False(source.IsDirty);

        var reloaded = new MapEditorModel();
        Assert.True(reloaded.LoadDeltaFile(filePath, out string? error), error);
        Assert.Equal(source.TheatreId, reloaded.TheatreId);
        Assert.Equal(source.ObjectCount, reloaded.ObjectCount);
        Assert.Equal(source.GroundPatchCount, reloaded.GroundPatchCount);
        Assert.Equal(source.ComputeStateHash(), reloaded.ComputeStateHash());

        // Subsequent placement on reloaded model continues with unique IDs
        MapEditorPlacedObject nextObj = reloaded.PlaceObject(EditorPlaceableKind.CrateStack, 622.0, 5822.0, 43.1, 0.0, 1.0);
        for (int i = 0; i < source.ObjectCount; i++)
        {
            Assert.NotEqual(source.GetObject(i).Id, nextObj.Id);
        }
    }

    [Fact]
    public void SessionWorldStoreRoundTrip_PreservesEditorObjectsPatchesAndRemovalsAcrossColdRestart()
    {
        string dbDir = Path.Combine(_tempRoot, "session-db");
        ulong expectedHash;
        int expectedObjects;
        int expectedPatches;

        using (var store = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot world = store.LoadOrCreateWorld("editor-session", "normandy-1944", out _);
            var editor = new MapEditorModel("normandy-1944");

            MapEditorPlacedObject keepObj = editor.PlaceObject(
                EditorPlaceableKind.SandbagPit, 720.0, 5850.0, 42.8, 45.0, 1.2);
            MapEditorPlacedObject dropObj = editor.PlaceObject(
                EditorPlaceableKind.FuelDrums, 726.0, 5854.0, 42.8, 12.0, 1.0);
            editor.PaintGround(GroundBrushKind.Concrete, 720.0, 5850.0, 42.8, 14.0, 0.90);

            editor.SaveAllToSession(store, world, tick: 100);
            store.SaveCheckpoint(world, tick: 100);

            // Post-checkpoint delta-only edits (remove + add + paint)
            Assert.True(editor.TryRemoveObject(dropObj.Id, out MapEditorPlacedObject removed));
            MapEditorModel.SyncMutationToSession(
                store, world, new MapEditorDeltaMutation(true, false, true, removed, default), tick: 120);

            MapEditorPlacedObject addedPost = editor.PlaceObject(
                EditorPlaceableKind.Bowser, 732.0, 5860.0, 42.9, 180.0, 1.15);
            MapEditorModel.SyncMutationToSession(
                store, world, new MapEditorDeltaMutation(true, false, false, addedPost, default), tick: 121);

            MapEditorGroundPatch patchPost = editor.PaintGround(
                GroundBrushKind.Crater, 740.0, 5870.0, 43.0, 7.5, 0.95);
            MapEditorModel.SyncMutationToSession(
                store, world, new MapEditorDeltaMutation(true, true, false, default, patchPost), tick: 122);

            store.Journal.Flush();
            expectedHash = editor.ComputeStateHash();
            expectedObjects = editor.ObjectCount;
            expectedPatches = editor.GroundPatchCount;

            Assert.Equal(2, expectedObjects);
            Assert.Equal(2, expectedPatches);
            Assert.True(keepObj.Id != addedPost.Id);
        }

        // Cold restart from CAS + WAL
        using (var reopened = new SessionWorldStore(dbDir))
        {
            SessionWorldSnapshot restoredWorld = reopened.LoadOrCreateWorld("editor-session", "normandy-1944", out _);
            var restoredEditor = new MapEditorModel();
            int count = restoredEditor.LoadFromSession(restoredWorld);

            Assert.Equal(expectedObjects + expectedPatches, count);
            Assert.Equal(expectedObjects, restoredEditor.ObjectCount);
            Assert.Equal(expectedPatches, restoredEditor.GroundPatchCount);
            Assert.Equal(expectedHash, restoredEditor.ComputeStateHash());
        }
    }

    [Fact]
    public void SpatialQueryUndoRedoAndBinaryDeltaEncoding_AllocateZeroBytes()
    {
        var model = new MapEditorModel("normandy-1944", maxHistoryDepth: 64, initialCapacity: 64);
        for (int i = 0; i < 16; i++)
        {
            model.PlaceObject((EditorPlaceableKind)(i % 8), 500.0 + i * 10.0, 5500.0 + i * 5.0, 42.0, i * 15.0, 1.0);
            model.PaintGround((GroundBrushKind)(i % 6), 500.0 + i * 10.0, 5500.0 + i * 5.0, 42.0, 8.0, 0.8);
        }

        Span<byte> buf = stackalloc byte[MapEditorModel.BinaryMutationDeltaSize];
        MapEditorPlacedObject sampleObj = model.GetObject(0);
        MapEditorGroundPatch samplePatch = model.GetGroundPatch(0);

        // JIT warmup
        for (int i = 0; i < 8; i++)
        {
            _ = model.FindNearestObject(550.0, 5525.0, 20.0, out _);
            _ = model.FindNearestGroundPatch(550.0, 5525.0, 20.0, out _);
            Assert.True(model.Undo(out MapEditorDeltaMutation mut));
            Assert.True(MapEditorModel.TryEncodeMutationDelta(buf, in mut, out _));
            Assert.True(MapEditorModel.TryDecodeMutationDelta(buf, out _));
            Assert.True(model.Redo(out mut));
            Assert.True(MapEditorModel.TryEncodeObjectDelta(buf, in sampleObj, out _));
            Assert.True(MapEditorModel.TryDecodeObjectDelta(buf, out _));
            Assert.True(MapEditorModel.TryEncodeGroundPatchDelta(buf, in samplePatch, out _));
            Assert.True(MapEditorModel.TryDecodeGroundPatchDelta(buf, out _));
        }

        long queryAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 64; i++)
            {
                _ = model.FindNearestObject(550.0, 5525.0, 20.0, out _);
                _ = model.FindNearestGroundPatch(550.0, 5525.0, 20.0, out _);
            }
        });
        Assert.Equal(0L, queryAlloc);

        long undoRedoAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 8; i++)
            {
                model.Undo(out _);
            }

            for (int i = 0; i < 8; i++)
            {
                model.Redo(out _);
            }
        });
        Assert.Equal(0L, undoRedoAlloc);

        long codecAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<byte> localBuf = stackalloc byte[MapEditorModel.BinaryMutationDeltaSize];
            for (int i = 0; i < 32; i++)
            {
                MapEditorModel.TryEncodeObjectDelta(localBuf, in sampleObj, out _);
                MapEditorModel.TryDecodeObjectDelta(localBuf, out _);
                MapEditorModel.TryEncodeGroundPatchDelta(localBuf, in samplePatch, out _);
                MapEditorModel.TryDecodeGroundPatchDelta(localBuf, out _);
            }
        });
        Assert.Equal(0L, codecAlloc);
    }

    [Fact]
    public void Wave2AirfieldAndAaaPlaceables_RoundTripAcrossTokensBinaryAndJson()
    {
        EditorPlaceableKind[] wave2Kinds =
        {
            EditorPlaceableKind.RafJHangar,
            EditorPlaceableKind.CasemateBunker,
            EditorPlaceableKind.FrenchHouse,
            EditorPlaceableKind.Flak88,
        };

        var model = new MapEditorModel("normandy-1944");
        Span<byte> buf = stackalloc byte[MapEditorModel.BinaryObjectDeltaSize];
        double offset = 0.0;
        foreach (EditorPlaceableKind kind in wave2Kinds)
        {
            Assert.False(string.IsNullOrWhiteSpace(MapEditorModel.DisplayName(kind)));
            Assert.True(MapEditorModel.DefaultFootprintRadius(kind) >= 4.0);
            string token = MapEditorModel.KindToken(kind);
            Assert.True(MapEditorModel.TryParsePlaceableKind(token, out EditorPlaceableKind parsed));
            Assert.Equal(kind, parsed);

            MapEditorPlacedObject placed = model.PlaceObject(kind, 1200.0 + offset, 6400.0 + offset, 45.0, 90.0, 1.0);
            Assert.True(MapEditorModel.TryEncodeObjectDelta(buf, in placed, out int written));
            Assert.Equal(MapEditorModel.BinaryObjectDeltaSize, written);
            Assert.True(MapEditorModel.TryDecodeObjectDelta(buf, out MapEditorPlacedObject decoded));
            Assert.Equal(placed, decoded);
            offset += 80.0;
        }

        string filePath = Path.Combine(_tempRoot, "wave2_placeables.json");
        model.SaveDeltaFile(filePath);
        var reloaded = new MapEditorModel();
        Assert.True(reloaded.LoadDeltaFile(filePath, out string? error), error);
        Assert.Equal(wave2Kinds.Length, reloaded.ObjectCount);
        Assert.Equal(model.ComputeStateHash(), reloaded.ComputeStateHash());
    }
}
