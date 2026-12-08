using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Active interaction tool in the in-engine M4 map editor.</summary>
public enum MapEditorTool : byte
{
    PlaceObject = 0,
    RemoveObject = 1,
    PaintGround = 2,
}

/// <summary>Placeable procedural 1944 prop/structure archetypes in the map editor.</summary>
public enum EditorPlaceableKind : byte
{
    Revetment = 0,
    FuelDrums = 1,
    Bowser = 2,
    SandbagPit = 3,
    CrateStack = 4,
    MarkerPost = 5,
    TreeCluster = 6,
    Barricade = 7,
}

/// <summary>Terrain-conforming ground paint decal brush categories.</summary>
public enum GroundBrushKind : byte
{
    Dirt = 0,
    Gravel = 1,
    Concrete = 2,
    Scorch = 3,
    Crater = 4,
    Grass = 5,
}

/// <summary>Immutable value record for a placed world object in the map editor.</summary>
public readonly record struct MapEditorPlacedObject(
    ulong Id,
    EditorPlaceableKind Kind,
    double EastMeters,
    double NorthMeters,
    double ElevMeters,
    double YawDeg,
    double Scale);

/// <summary>Immutable value record for a terrain-conforming painted ground patch.</summary>
public readonly record struct MapEditorGroundPatch(
    ulong Id,
    GroundBrushKind BrushKind,
    double EastMeters,
    double NorthMeters,
    double ElevMeters,
    double RadiusMeters,
    double Opacity);

/// <summary>Incremental editor mutation emitted by edit, undo, and redo operations.</summary>
public readonly record struct MapEditorDeltaMutation(
    bool IsValid,
    bool IsGroundPatch,
    bool IsRemoval,
    MapEditorPlacedObject PlacedObject,
    MapEditorGroundPatch GroundPatch);

/// <summary>
/// Engine-free, deterministic map editor core supporting object placement/removal,
/// ground patch painting, bounded-depth undo/redo, zero-allocation spatial queries,
/// zero-allocation binary delta encoding, standalone JSON delta files, and
/// <see cref="SessionWorldStore"/> integration.
/// </summary>
public sealed class MapEditorModel
{
    public const int FormatVersion = 1;
    public const int DefaultMaxHistoryDepth = 128;
    public const ulong EditorIdNamespaceBit = 1UL << 56;
    public const ulong EditorIdSequenceMask = (1UL << 56) - 1UL;

    public const string ObjectKindPrefix = "editor:obj:";
    public const string GroundKindPrefix = "editor:ground:";

    public const double MinScale = 0.25;
    public const double MaxScale = 4.0;
    public const double DefaultScale = 1.0;

    public const double MinBrushRadiusMeters = 1.5;
    public const double MaxBrushRadiusMeters = 80.0;
    public const double DefaultBrushRadiusMeters = 12.0;

    public const double MinBrushOpacity = 0.05;
    public const double MaxBrushOpacity = 1.0;
    public const double DefaultBrushOpacity = 0.88;

    public const int BinaryObjectDeltaSize = 53;      // "MEO1"(4) + Id(8) + Kind(1) + 5*double(40)
    public const int BinaryGroundPatchDeltaSize = 53; // "MEP1"(4) + Id(8) + Brush(1) + 5*double(40)
    public const int BinaryMutationDeltaSize = 58;    // "MED1"(4) + Flags(1) + Payload(53)

    private const uint ObjectMagic = 0x314F454Du; // "MEO1" LE
    private const uint PatchMagic = 0x3150454Du;  // "MEP1" LE
    private const uint MutationMagic = 0x3144454Du; // "MED1" LE

    private const ulong FnvOffsetBasis = 1469598103934665603UL;
    private const ulong FnvPrime = 1099511628211UL;

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    };

    private enum HistoryOpKind : byte
    {
        PlaceObject = 0,
        RemoveObject = 1,
        PaintGround = 2,
        RemoveGroundPatch = 3,
    }

    private readonly struct HistoryEntry
    {
        public readonly HistoryOpKind Op;
        public readonly MapEditorPlacedObject Obj;
        public readonly MapEditorGroundPatch Patch;

        public HistoryEntry(HistoryOpKind op, in MapEditorPlacedObject obj, in MapEditorGroundPatch patch)
        {
            Op = op;
            Obj = obj;
            Patch = patch;
        }
    }

    private sealed class DeltaDocumentDto
    {
        public int FormatVersion { get; set; } = MapEditorModel.FormatVersion;
        public string TheatreId { get; set; } = "normandy-1944";
        public List<PlacedObjectDto> Objects { get; set; } = new();
        public List<GroundPatchDto> GroundPatches { get; set; } = new();
    }

    private sealed class PlacedObjectDto
    {
        public ulong Id { get; set; }
        public string Kind { get; set; } = "";
        public double EastMeters { get; set; }
        public double NorthMeters { get; set; }
        public double ElevMeters { get; set; }
        public double YawDeg { get; set; }
        public double Scale { get; set; }
    }

    private sealed class GroundPatchDto
    {
        public ulong Id { get; set; }
        public string BrushKind { get; set; } = "";
        public double EastMeters { get; set; }
        public double NorthMeters { get; set; }
        public double ElevMeters { get; set; }
        public double RadiusMeters { get; set; }
        public double Opacity { get; set; }
    }

    private readonly List<MapEditorPlacedObject> _objects;
    private readonly List<MapEditorGroundPatch> _groundPatches;
    private readonly HistoryEntry[] _undoRing;
    private readonly HistoryEntry[] _redoStack;
    private readonly int _maxHistoryDepth;

    private int _undoHead;
    private int _undoCount;
    private int _redoCount;
    private ulong _nextSeq = 1UL;

    public MapEditorModel(
        string theatreId = "normandy-1944",
        int maxHistoryDepth = DefaultMaxHistoryDepth,
        int initialCapacity = 256)
    {
        if (maxHistoryDepth <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(maxHistoryDepth), "History depth must be positive.");
        }

        if (initialCapacity < 16)
        {
            initialCapacity = 16;
        }

        TheatreId = string.IsNullOrWhiteSpace(theatreId) ? "normandy-1944" : theatreId.Trim();
        _maxHistoryDepth = maxHistoryDepth;
        _objects = new List<MapEditorPlacedObject>(initialCapacity);
        _groundPatches = new List<MapEditorGroundPatch>(initialCapacity);
        _undoRing = new HistoryEntry[maxHistoryDepth];
        _redoStack = new HistoryEntry[maxHistoryDepth];
    }

    public string TheatreId { get; set; }
    public MapEditorTool ActiveTool { get; set; } = MapEditorTool.PlaceObject;
    public EditorPlaceableKind SelectedKind { get; set; } = EditorPlaceableKind.Revetment;
    public GroundBrushKind SelectedBrush { get; set; } = GroundBrushKind.Dirt;
    public double BrushYawDeg { get; set; }
    public double BrushScale { get; set; } = DefaultScale;
    public double BrushRadiusMeters { get; set; } = DefaultBrushRadiusMeters;
    public double BrushOpacity { get; set; } = DefaultBrushOpacity;

    public int MaxHistoryDepth => _maxHistoryDepth;
    public int ObjectCount => _objects.Count;
    public int GroundPatchCount => _groundPatches.Count;
    public int UndoCount => _undoCount;
    public int RedoCount => _redoCount;
    public bool CanUndo => _undoCount > 0;
    public bool CanRedo => _redoCount > 0;
    public bool IsDirty { get; private set; }

    public MapEditorPlacedObject GetObject(int index) => _objects[index];
    public MapEditorGroundPatch GetGroundPatch(int index) => _groundPatches[index];

    public static double SanitizeFinite(double value, double fallback) =>
        double.IsFinite(value) ? value : fallback;

    public static double NormalizeYawDeg(double yawDeg)
    {
        if (!double.IsFinite(yawDeg))
        {
            return 0.0;
        }

        double wrapped = yawDeg - 360.0 * DeterministicMath.Floor(yawDeg / 360.0);
        return wrapped >= 360.0 ? 0.0 : wrapped;
    }

    public static double ClampScale(double scale) =>
        DeterministicMath.Clamp(SanitizeFinite(scale, DefaultScale), MinScale, MaxScale);

    public static double ClampBrushRadius(double radiusMeters) =>
        DeterministicMath.Clamp(SanitizeFinite(radiusMeters, DefaultBrushRadiusMeters), MinBrushRadiusMeters, MaxBrushRadiusMeters);

    public static double ClampBrushOpacity(double opacity) =>
        DeterministicMath.Clamp(SanitizeFinite(opacity, DefaultBrushOpacity), MinBrushOpacity, MaxBrushOpacity);

    public static double DefaultFootprintRadius(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => 22.0,
        EditorPlaceableKind.SandbagPit => 5.0,
        EditorPlaceableKind.TreeCluster => 7.5,
        EditorPlaceableKind.Barricade => 4.5,
        EditorPlaceableKind.CrateStack => 3.5,
        EditorPlaceableKind.Bowser => 3.0,
        EditorPlaceableKind.FuelDrums => 3.0,
        EditorPlaceableKind.MarkerPost => 2.5,
        _ => 4.0,
    };

    public static string DisplayName(MapEditorTool tool) => tool switch
    {
        MapEditorTool.PlaceObject => "Place Object",
        MapEditorTool.RemoveObject => "Remove Object",
        MapEditorTool.PaintGround => "Paint Ground",
        _ => "Unknown",
    };

    public static string DisplayName(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => "E-Pen Revetment",
        EditorPlaceableKind.FuelDrums => "Fuel Drum Stack",
        EditorPlaceableKind.Bowser => "Refuel Bowser",
        EditorPlaceableKind.SandbagPit => "Sandbag AA Pit",
        EditorPlaceableKind.CrateStack => "Supply Crates",
        EditorPlaceableKind.MarkerPost => "Perimeter Marker",
        EditorPlaceableKind.TreeCluster => "Tree Cluster",
        EditorPlaceableKind.Barricade => "Road Barricade",
        _ => "Prop",
    };

    public static string DisplayName(GroundBrushKind brush) => brush switch
    {
        GroundBrushKind.Dirt => "Dirt",
        GroundBrushKind.Gravel => "Gravel",
        GroundBrushKind.Concrete => "Concrete",
        GroundBrushKind.Scorch => "Scorch",
        GroundBrushKind.Crater => "Crater",
        GroundBrushKind.Grass => "Grass",
        _ => "Ground",
    };

    public static string KindToken(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => "revetment",
        EditorPlaceableKind.FuelDrums => "fuel_drums",
        EditorPlaceableKind.Bowser => "bowser",
        EditorPlaceableKind.SandbagPit => "sandbag_pit",
        EditorPlaceableKind.CrateStack => "crate_stack",
        EditorPlaceableKind.MarkerPost => "marker_post",
        EditorPlaceableKind.TreeCluster => "tree_cluster",
        EditorPlaceableKind.Barricade => "barricade",
        _ => "revetment",
    };

    public static bool TryParsePlaceableKind(string? token, out EditorPlaceableKind kind)
    {
        kind = EditorPlaceableKind.Revetment;
        if (string.IsNullOrWhiteSpace(token))
        {
            return false;
        }

        string normalized = token.Trim();
        if (string.Equals(normalized, "revetment", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Revetment;
            return true;
        }
        if (string.Equals(normalized, "fuel_drums", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "fueldrums", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.FuelDrums;
            return true;
        }
        if (string.Equals(normalized, "bowser", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Bowser;
            return true;
        }
        if (string.Equals(normalized, "sandbag_pit", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "sandbagpit", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.SandbagPit;
            return true;
        }
        if (string.Equals(normalized, "crate_stack", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "cratestack", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.CrateStack;
            return true;
        }
        if (string.Equals(normalized, "marker_post", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "markerpost", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.MarkerPost;
            return true;
        }
        if (string.Equals(normalized, "tree_cluster", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "treecluster", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.TreeCluster;
            return true;
        }
        if (string.Equals(normalized, "barricade", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Barricade;
            return true;
        }

        return false;
    }

    public static string BrushToken(GroundBrushKind brush) => brush switch
    {
        GroundBrushKind.Dirt => "dirt",
        GroundBrushKind.Gravel => "gravel",
        GroundBrushKind.Concrete => "concrete",
        GroundBrushKind.Scorch => "scorch",
        GroundBrushKind.Crater => "crater",
        GroundBrushKind.Grass => "grass",
        _ => "dirt",
    };

    public static bool TryParseGroundBrush(string? token, out GroundBrushKind brush)
    {
        brush = GroundBrushKind.Dirt;
        if (string.IsNullOrWhiteSpace(token))
        {
            return false;
        }

        string normalized = token.Trim();
        if (string.Equals(normalized, "dirt", StringComparison.OrdinalIgnoreCase))
        {
            brush = GroundBrushKind.Dirt;
            return true;
        }
        if (string.Equals(normalized, "gravel", StringComparison.OrdinalIgnoreCase))
        {
            brush = GroundBrushKind.Gravel;
            return true;
        }
        if (string.Equals(normalized, "concrete", StringComparison.OrdinalIgnoreCase))
        {
            brush = GroundBrushKind.Concrete;
            return true;
        }
        if (string.Equals(normalized, "scorch", StringComparison.OrdinalIgnoreCase))
        {
            brush = GroundBrushKind.Scorch;
            return true;
        }
        if (string.Equals(normalized, "crater", StringComparison.OrdinalIgnoreCase))
        {
            brush = GroundBrushKind.Crater;
            return true;
        }
        if (string.Equals(normalized, "grass", StringComparison.OrdinalIgnoreCase))
        {
            brush = GroundBrushKind.Grass;
            return true;
        }

        return false;
    }

    public MapEditorPlacedObject PlaceObject(
        EditorPlaceableKind kind,
        double eastMeters,
        double northMeters,
        double elevMeters,
        double yawDeg = 0.0,
        double scale = DefaultScale)
    {
        var placed = new MapEditorPlacedObject(
            Id: AllocateNextId(),
            Kind: kind,
            EastMeters: SanitizeFinite(eastMeters, 0.0),
            NorthMeters: SanitizeFinite(northMeters, 0.0),
            ElevMeters: SanitizeFinite(elevMeters, 0.0),
            YawDeg: NormalizeYawDeg(yawDeg),
            Scale: ClampScale(scale));

        _objects.Add(placed);
        PushUndo(new HistoryEntry(HistoryOpKind.PlaceObject, in placed, default));
        _redoCount = 0;
        IsDirty = true;
        return placed;
    }

    public MapEditorGroundPatch PaintGround(
        GroundBrushKind brushKind,
        double eastMeters,
        double northMeters,
        double elevMeters,
        double radiusMeters = DefaultBrushRadiusMeters,
        double opacity = DefaultBrushOpacity)
    {
        var patch = new MapEditorGroundPatch(
            Id: AllocateNextId(),
            BrushKind: brushKind,
            EastMeters: SanitizeFinite(eastMeters, 0.0),
            NorthMeters: SanitizeFinite(northMeters, 0.0),
            ElevMeters: SanitizeFinite(elevMeters, 0.0),
            RadiusMeters: ClampBrushRadius(radiusMeters),
            Opacity: ClampBrushOpacity(opacity));

        _groundPatches.Add(patch);
        PushUndo(new HistoryEntry(HistoryOpKind.PaintGround, default, in patch));
        _redoCount = 0;
        IsDirty = true;
        return patch;
    }

    public int FindNearestObject(double eastMeters, double northMeters, double maxRadiusMeters) =>
        FindNearestObject(eastMeters, northMeters, maxRadiusMeters, out _);

    public int FindNearestObject(
        double eastMeters,
        double northMeters,
        double maxRadiusMeters,
        out MapEditorPlacedObject nearest)
    {
        nearest = default;
        if (!double.IsFinite(eastMeters) || !double.IsFinite(northMeters)
            || !double.IsFinite(maxRadiusMeters) || maxRadiusMeters < 0.0)
        {
            return -1;
        }

        double maxDistSq = maxRadiusMeters * maxRadiusMeters;
        double bestDistSq = maxDistSq;
        ulong bestId = ulong.MaxValue;
        int bestIndex = -1;

        for (int i = 0; i < _objects.Count; i++)
        {
            MapEditorPlacedObject candidate = _objects[i];
            double de = candidate.EastMeters - eastMeters;
            double dn = candidate.NorthMeters - northMeters;
            double distSq = de * de + dn * dn;
            if (distSq < bestDistSq || (distSq == bestDistSq && candidate.Id < bestId && bestIndex >= 0))
            {
                bestDistSq = distSq;
                bestId = candidate.Id;
                bestIndex = i;
            }
            else if (bestIndex < 0 && distSq <= maxDistSq)
            {
                bestDistSq = distSq;
                bestId = candidate.Id;
                bestIndex = i;
            }
        }

        if (bestIndex >= 0)
        {
            nearest = _objects[bestIndex];
        }

        return bestIndex;
    }

    public int FindNearestGroundPatch(double eastMeters, double northMeters, double maxRadiusMeters) =>
        FindNearestGroundPatch(eastMeters, northMeters, maxRadiusMeters, out _);

    public int FindNearestGroundPatch(
        double eastMeters,
        double northMeters,
        double maxRadiusMeters,
        out MapEditorGroundPatch nearest)
    {
        nearest = default;
        if (!double.IsFinite(eastMeters) || !double.IsFinite(northMeters)
            || !double.IsFinite(maxRadiusMeters) || maxRadiusMeters < 0.0)
        {
            return -1;
        }

        double maxDistSq = maxRadiusMeters * maxRadiusMeters;
        double bestDistSq = maxDistSq;
        ulong bestId = ulong.MaxValue;
        int bestIndex = -1;

        for (int i = 0; i < _groundPatches.Count; i++)
        {
            MapEditorGroundPatch candidate = _groundPatches[i];
            double de = candidate.EastMeters - eastMeters;
            double dn = candidate.NorthMeters - northMeters;
            double distSq = de * de + dn * dn;
            if (distSq < bestDistSq || (distSq == bestDistSq && candidate.Id < bestId && bestIndex >= 0))
            {
                bestDistSq = distSq;
                bestId = candidate.Id;
                bestIndex = i;
            }
            else if (bestIndex < 0 && distSq <= maxDistSq)
            {
                bestDistSq = distSq;
                bestId = candidate.Id;
                bestIndex = i;
            }
        }

        if (bestIndex >= 0)
        {
            nearest = _groundPatches[bestIndex];
        }

        return bestIndex;
    }

    public bool TryRemoveObject(ulong id, out MapEditorPlacedObject removed)
    {
        int index = FindObjectIndexById(id);
        if (index < 0)
        {
            removed = default;
            return false;
        }

        removed = _objects[index];
        _objects.RemoveAt(index);
        PushUndo(new HistoryEntry(HistoryOpKind.RemoveObject, in removed, default));
        _redoCount = 0;
        IsDirty = true;
        return true;
    }

    public bool TryRemoveNearestObject(
        double eastMeters,
        double northMeters,
        double maxRadiusMeters,
        out MapEditorPlacedObject removed)
    {
        int index = FindNearestObject(eastMeters, northMeters, maxRadiusMeters, out removed);
        if (index < 0)
        {
            return false;
        }

        _objects.RemoveAt(index);
        PushUndo(new HistoryEntry(HistoryOpKind.RemoveObject, in removed, default));
        _redoCount = 0;
        IsDirty = true;
        return true;
    }

    public bool TryRemoveGroundPatch(ulong id, out MapEditorGroundPatch removed)
    {
        int index = FindGroundPatchIndexById(id);
        if (index < 0)
        {
            removed = default;
            return false;
        }

        removed = _groundPatches[index];
        _groundPatches.RemoveAt(index);
        PushUndo(new HistoryEntry(HistoryOpKind.RemoveGroundPatch, default, in removed));
        _redoCount = 0;
        IsDirty = true;
        return true;
    }

    public bool TryRemoveNearestGroundPatch(
        double eastMeters,
        double northMeters,
        double maxRadiusMeters,
        out MapEditorGroundPatch removed)
    {
        int index = FindNearestGroundPatch(eastMeters, northMeters, maxRadiusMeters, out removed);
        if (index < 0)
        {
            return false;
        }

        _groundPatches.RemoveAt(index);
        PushUndo(new HistoryEntry(HistoryOpKind.RemoveGroundPatch, default, in removed));
        _redoCount = 0;
        IsDirty = true;
        return true;
    }

    public bool Undo() => Undo(out _);

    public bool Undo(out MapEditorDeltaMutation mutation)
    {
        mutation = default;
        if (_undoCount <= 0)
        {
            return false;
        }

        HistoryEntry entry = PopUndo();
        if (!ApplyUndoEntry(in entry, out mutation))
        {
            return false;
        }

        PushRedo(in entry);
        IsDirty = true;
        return true;
    }

    public bool Redo() => Redo(out _);

    public bool Redo(out MapEditorDeltaMutation mutation)
    {
        mutation = default;
        if (_redoCount <= 0)
        {
            return false;
        }

        HistoryEntry entry = PopRedo();
        if (!ApplyRedoEntry(in entry, out mutation))
        {
            return false;
        }

        PushUndo(in entry);
        IsDirty = true;
        return true;
    }

    public void Clear()
    {
        bool hadAny = _objects.Count > 0 || _groundPatches.Count > 0;
        _objects.Clear();
        _groundPatches.Clear();
        _undoHead = 0;
        _undoCount = 0;
        _redoCount = 0;
        if (hadAny)
        {
            IsDirty = true;
        }
    }

    public void MarkSaved()
    {
        IsDirty = false;
    }

    public static bool TryEncodeObjectDelta(
        Span<byte> destination,
        in MapEditorPlacedObject obj,
        out int bytesWritten)
    {
        if (destination.Length < BinaryObjectDeltaSize)
        {
            bytesWritten = 0;
            return false;
        }

        BinaryPrimitives.WriteUInt32LittleEndian(destination[0..], ObjectMagic);
        BinaryPrimitives.WriteUInt64LittleEndian(destination[4..], obj.Id);
        destination[12] = (byte)obj.Kind;
        WriteDouble(destination[13..], obj.EastMeters);
        WriteDouble(destination[21..], obj.NorthMeters);
        WriteDouble(destination[29..], obj.ElevMeters);
        WriteDouble(destination[37..], obj.YawDeg);
        WriteDouble(destination[45..], obj.Scale);
        bytesWritten = BinaryObjectDeltaSize;
        return true;
    }

    public static bool TryDecodeObjectDelta(
        ReadOnlySpan<byte> source,
        out MapEditorPlacedObject obj)
    {
        obj = default;
        if (source.Length < BinaryObjectDeltaSize)
        {
            return false;
        }

        if (BinaryPrimitives.ReadUInt32LittleEndian(source[0..]) != ObjectMagic)
        {
            return false;
        }

        byte kindRaw = source[12];
        if (kindRaw > (byte)EditorPlaceableKind.Barricade)
        {
            return false;
        }

        ulong id = BinaryPrimitives.ReadUInt64LittleEndian(source[4..]);
        double east = ReadDouble(source[13..]);
        double north = ReadDouble(source[21..]);
        double elev = ReadDouble(source[29..]);
        double yaw = ReadDouble(source[37..]);
        double scale = ReadDouble(source[45..]);

        if (!double.IsFinite(east) || !double.IsFinite(north) || !double.IsFinite(elev)
            || !double.IsFinite(yaw) || !double.IsFinite(scale))
        {
            return false;
        }

        obj = new MapEditorPlacedObject(
            id,
            (EditorPlaceableKind)kindRaw,
            east,
            north,
            elev,
            NormalizeYawDeg(yaw),
            ClampScale(scale));
        return true;
    }

    public static bool TryEncodeGroundPatchDelta(
        Span<byte> destination,
        in MapEditorGroundPatch patch,
        out int bytesWritten)
    {
        if (destination.Length < BinaryGroundPatchDeltaSize)
        {
            bytesWritten = 0;
            return false;
        }

        BinaryPrimitives.WriteUInt32LittleEndian(destination[0..], PatchMagic);
        BinaryPrimitives.WriteUInt64LittleEndian(destination[4..], patch.Id);
        destination[12] = (byte)patch.BrushKind;
        WriteDouble(destination[13..], patch.EastMeters);
        WriteDouble(destination[21..], patch.NorthMeters);
        WriteDouble(destination[29..], patch.ElevMeters);
        WriteDouble(destination[37..], patch.RadiusMeters);
        WriteDouble(destination[45..], patch.Opacity);
        bytesWritten = BinaryGroundPatchDeltaSize;
        return true;
    }

    public static bool TryDecodeGroundPatchDelta(
        ReadOnlySpan<byte> source,
        out MapEditorGroundPatch patch)
    {
        patch = default;
        if (source.Length < BinaryGroundPatchDeltaSize)
        {
            return false;
        }

        if (BinaryPrimitives.ReadUInt32LittleEndian(source[0..]) != PatchMagic)
        {
            return false;
        }

        byte brushRaw = source[12];
        if (brushRaw > (byte)GroundBrushKind.Grass)
        {
            return false;
        }

        ulong id = BinaryPrimitives.ReadUInt64LittleEndian(source[4..]);
        double east = ReadDouble(source[13..]);
        double north = ReadDouble(source[21..]);
        double elev = ReadDouble(source[29..]);
        double radius = ReadDouble(source[37..]);
        double opacity = ReadDouble(source[45..]);

        if (!double.IsFinite(east) || !double.IsFinite(north) || !double.IsFinite(elev)
            || !double.IsFinite(radius) || !double.IsFinite(opacity))
        {
            return false;
        }

        patch = new MapEditorGroundPatch(
            id,
            (GroundBrushKind)brushRaw,
            east,
            north,
            elev,
            ClampBrushRadius(radius),
            ClampBrushOpacity(opacity));
        return true;
    }

    public static bool TryEncodeMutationDelta(
        Span<byte> destination,
        in MapEditorDeltaMutation mutation,
        out int bytesWritten)
    {
        if (!mutation.IsValid || destination.Length < BinaryMutationDeltaSize)
        {
            bytesWritten = 0;
            return false;
        }

        BinaryPrimitives.WriteUInt32LittleEndian(destination[0..], MutationMagic);
        byte flags = (byte)((mutation.IsGroundPatch ? 1 : 0) | (mutation.IsRemoval ? 2 : 0));
        destination[4] = flags;

        int inner;
        bool ok;
        if (mutation.IsGroundPatch)
        {
            MapEditorGroundPatch patch = mutation.GroundPatch;
            ok = TryEncodeGroundPatchDelta(destination[5..], in patch, out inner);
        }
        else
        {
            MapEditorPlacedObject obj = mutation.PlacedObject;
            ok = TryEncodeObjectDelta(destination[5..], in obj, out inner);
        }

        if (!ok)
        {
            bytesWritten = 0;
            return false;
        }

        bytesWritten = 5 + inner;
        return true;
    }

    public static bool TryDecodeMutationDelta(
        ReadOnlySpan<byte> source,
        out MapEditorDeltaMutation mutation)
    {
        mutation = default;
        if (source.Length < BinaryMutationDeltaSize)
        {
            return false;
        }

        if (BinaryPrimitives.ReadUInt32LittleEndian(source[0..]) != MutationMagic)
        {
            return false;
        }

        byte flags = source[4];
        bool isGround = (flags & 1) != 0;
        bool isRemoval = (flags & 2) != 0;
        if (isGround)
        {
            if (!TryDecodeGroundPatchDelta(source[5..], out MapEditorGroundPatch patch))
            {
                return false;
            }

            mutation = new MapEditorDeltaMutation(true, true, isRemoval, default, patch);
            return true;
        }

        if (!TryDecodeObjectDelta(source[5..], out MapEditorPlacedObject obj))
        {
            return false;
        }

        mutation = new MapEditorDeltaMutation(true, false, isRemoval, obj, default);
        return true;
    }

    public ulong ComputeStateHash()
    {
        ulong hash = FnvOffsetBasis;
        hash = MixString(hash, TheatreId);
        hash = MixU32(hash, (uint)_objects.Count);

        if (_objects.Count > 0)
        {
            var sortedObjs = new MapEditorPlacedObject[_objects.Count];
            _objects.CopyTo(sortedObjs);
            Array.Sort(sortedObjs, static (a, b) => a.Id.CompareTo(b.Id));
            for (int i = 0; i < sortedObjs.Length; i++)
            {
                MapEditorPlacedObject o = sortedObjs[i];
                hash = MixU64(hash, o.Id);
                hash = MixU32(hash, (uint)o.Kind);
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(o.EastMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(o.NorthMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(o.ElevMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(o.YawDeg));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(o.Scale));
            }
        }

        hash = MixU32(hash, (uint)_groundPatches.Count);
        if (_groundPatches.Count > 0)
        {
            var sortedPatches = new MapEditorGroundPatch[_groundPatches.Count];
            _groundPatches.CopyTo(sortedPatches);
            Array.Sort(sortedPatches, static (a, b) => a.Id.CompareTo(b.Id));
            for (int i = 0; i < sortedPatches.Length; i++)
            {
                MapEditorGroundPatch p = sortedPatches[i];
                hash = MixU64(hash, p.Id);
                hash = MixU32(hash, (uint)p.BrushKind);
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(p.EastMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(p.NorthMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(p.ElevMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(p.RadiusMeters));
                hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(p.Opacity));
            }
        }

        return hash;
    }

    public string SerializeDeltaJson()
    {
        var doc = new DeltaDocumentDto
        {
            FormatVersion = FormatVersion,
            TheatreId = TheatreId,
        };

        if (_objects.Count > 0)
        {
            var sortedObjs = new MapEditorPlacedObject[_objects.Count];
            _objects.CopyTo(sortedObjs);
            Array.Sort(sortedObjs, static (a, b) => a.Id.CompareTo(b.Id));
            for (int i = 0; i < sortedObjs.Length; i++)
            {
                MapEditorPlacedObject o = sortedObjs[i];
                doc.Objects.Add(new PlacedObjectDto
                {
                    Id = o.Id,
                    Kind = KindToken(o.Kind),
                    EastMeters = o.EastMeters,
                    NorthMeters = o.NorthMeters,
                    ElevMeters = o.ElevMeters,
                    YawDeg = o.YawDeg,
                    Scale = o.Scale,
                });
            }
        }

        if (_groundPatches.Count > 0)
        {
            var sortedPatches = new MapEditorGroundPatch[_groundPatches.Count];
            _groundPatches.CopyTo(sortedPatches);
            Array.Sort(sortedPatches, static (a, b) => a.Id.CompareTo(b.Id));
            for (int i = 0; i < sortedPatches.Length; i++)
            {
                MapEditorGroundPatch p = sortedPatches[i];
                doc.GroundPatches.Add(new GroundPatchDto
                {
                    Id = p.Id,
                    BrushKind = BrushToken(p.BrushKind),
                    EastMeters = p.EastMeters,
                    NorthMeters = p.NorthMeters,
                    ElevMeters = p.ElevMeters,
                    RadiusMeters = p.RadiusMeters,
                    Opacity = p.Opacity,
                });
            }
        }

        return JsonSerializer.Serialize(doc, JsonOptions);
    }

    public static bool TryDeserializeDeltaJson(
        string json,
        MapEditorModel target,
        out string? error)
    {
        ArgumentNullException.ThrowIfNull(target);
        error = null;
        if (string.IsNullOrWhiteSpace(json))
        {
            error = "Map editor delta JSON is empty.";
            return false;
        }

        DeltaDocumentDto? doc;
        try
        {
            doc = JsonSerializer.Deserialize<DeltaDocumentDto>(json, JsonOptions);
        }
        catch (JsonException ex)
        {
            error = $"Invalid map editor delta JSON: {ex.Message}";
            return false;
        }

        if (doc is null || doc.FormatVersion != FormatVersion)
        {
            error = $"Unsupported map editor delta format version '{doc?.FormatVersion}'.";
            return false;
        }

        var loadedObjects = new List<MapEditorPlacedObject>(doc.Objects?.Count ?? 0);
        ulong maxSeq = 0;

        if (doc.Objects is not null)
        {
            for (int i = 0; i < doc.Objects.Count; i++)
            {
                PlacedObjectDto dto = doc.Objects[i];
                if (!TryParsePlaceableKind(dto.Kind, out EditorPlaceableKind kind))
                {
                    error = $"Unknown placeable kind '{dto.Kind}'.";
                    return false;
                }

                if (!double.IsFinite(dto.EastMeters) || !double.IsFinite(dto.NorthMeters)
                    || !double.IsFinite(dto.ElevMeters) || !double.IsFinite(dto.YawDeg)
                    || !double.IsFinite(dto.Scale))
                {
                    error = $"Non-finite coordinates on object {dto.Id}.";
                    return false;
                }

                ulong id = dto.Id == 0 ? target.AllocateNextId() : dto.Id;
                ulong seq = ExtractSequence(id);
                if (seq > maxSeq)
                {
                    maxSeq = seq;
                }

                loadedObjects.Add(new MapEditorPlacedObject(
                    id,
                    kind,
                    dto.EastMeters,
                    dto.NorthMeters,
                    dto.ElevMeters,
                    NormalizeYawDeg(dto.YawDeg),
                    ClampScale(dto.Scale)));
            }
        }

        var loadedPatches = new List<MapEditorGroundPatch>(doc.GroundPatches?.Count ?? 0);
        if (doc.GroundPatches is not null)
        {
            for (int i = 0; i < doc.GroundPatches.Count; i++)
            {
                GroundPatchDto dto = doc.GroundPatches[i];
                if (!TryParseGroundBrush(dto.BrushKind, out GroundBrushKind brush))
                {
                    error = $"Unknown ground brush '{dto.BrushKind}'.";
                    return false;
                }

                if (!double.IsFinite(dto.EastMeters) || !double.IsFinite(dto.NorthMeters)
                    || !double.IsFinite(dto.ElevMeters) || !double.IsFinite(dto.RadiusMeters)
                    || !double.IsFinite(dto.Opacity))
                {
                    error = $"Non-finite coordinates on ground patch {dto.Id}.";
                    return false;
                }

                ulong id = dto.Id == 0 ? target.AllocateNextId() : dto.Id;
                ulong seq = ExtractSequence(id);
                if (seq > maxSeq)
                {
                    maxSeq = seq;
                }

                loadedPatches.Add(new MapEditorGroundPatch(
                    id,
                    brush,
                    dto.EastMeters,
                    dto.NorthMeters,
                    dto.ElevMeters,
                    ClampBrushRadius(dto.RadiusMeters),
                    ClampBrushOpacity(dto.Opacity)));
            }
        }

        loadedObjects.Sort(static (a, b) => a.Id.CompareTo(b.Id));
        loadedPatches.Sort(static (a, b) => a.Id.CompareTo(b.Id));

        target.Clear();
        if (!string.IsNullOrWhiteSpace(doc.TheatreId))
        {
            target.TheatreId = doc.TheatreId.Trim();
        }

        target._objects.AddRange(loadedObjects);
        target._groundPatches.AddRange(loadedPatches);
        if (maxSeq >= target._nextSeq)
        {
            target._nextSeq = maxSeq + 1UL;
        }

        target.IsDirty = false;
        return true;
    }

    public void SaveDeltaFile(string path)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            throw new ArgumentException("Delta file path must be non-empty.", nameof(path));
        }

        string json = SerializeDeltaJson();
        SessionFileIo.WriteTextAtomic(path, json);
        IsDirty = false;
    }

    public bool LoadDeltaFile(string path, out string? error)
    {
        error = null;
        if (string.IsNullOrWhiteSpace(path))
        {
            error = "Delta file path must be non-empty.";
            return false;
        }

        if (!File.Exists(path))
        {
            error = $"Delta file does not exist: '{path}'.";
            return false;
        }

        string json = File.ReadAllText(path, Encoding.UTF8);
        return TryDeserializeDeltaJson(json, this, out error);
    }

    public static PlacedWorldItem ToPlacedWorldItem(in MapEditorPlacedObject obj, uint tick)
    {
        uint scaleMillis = (uint)DeterministicMath.Floor(ClampScale(obj.Scale) * 1000.0 + 0.5);
        return new PlacedWorldItem
        {
            ItemId = obj.Id,
            Kind = ObjectKindPrefix + KindToken(obj.Kind),
            Label = string.Format(CultureInfo.InvariantCulture, "s={0:R}", obj.Scale),
            EastM = obj.EastMeters,
            NorthM = obj.NorthMeters,
            AltitudeM = obj.ElevMeters,
            YawDeg = obj.YawDeg,
            OwnerId = 1,
            CreatedTick = tick,
            Flags = scaleMillis,
        };
    }

    public static PlacedWorldItem ToPlacedWorldItem(in MapEditorGroundPatch patch, uint tick)
    {
        uint opacityBps = (uint)DeterministicMath.Floor(ClampBrushOpacity(patch.Opacity) * 10000.0 + 0.5);
        return new PlacedWorldItem
        {
            ItemId = patch.Id,
            Kind = GroundKindPrefix + BrushToken(patch.BrushKind),
            Label = string.Format(CultureInfo.InvariantCulture, "r={0:R};o={1:R}", patch.RadiusMeters, patch.Opacity),
            EastM = patch.EastMeters,
            NorthM = patch.NorthMeters,
            AltitudeM = patch.ElevMeters,
            YawDeg = patch.RadiusMeters,
            OwnerId = 1,
            CreatedTick = tick,
            Flags = opacityBps,
        };
    }

    public static bool TryFromPlacedWorldItem(
        PlacedWorldItem item,
        out bool isGroundPatch,
        out MapEditorPlacedObject obj,
        out MapEditorGroundPatch patch)
    {
        ArgumentNullException.ThrowIfNull(item);
        isGroundPatch = false;
        obj = default;
        patch = default;

        if (item.Kind.StartsWith(ObjectKindPrefix, StringComparison.Ordinal))
        {
            string token = item.Kind.Substring(ObjectKindPrefix.Length);
            if (!TryParsePlaceableKind(token, out EditorPlaceableKind kind))
            {
                return false;
            }

            double scale = item.Flags > 0
                ? ClampScale(item.Flags / 1000.0)
                : DefaultScale;
            if (TryParseLabeledDouble(item.Label, "s=", out double exactScale))
            {
                scale = ClampScale(exactScale);
            }

            obj = new MapEditorPlacedObject(
                item.ItemId,
                kind,
                SanitizeFinite(item.EastM, 0.0),
                SanitizeFinite(item.NorthM, 0.0),
                SanitizeFinite(item.AltitudeM, 0.0),
                NormalizeYawDeg(item.YawDeg),
                scale);
            return true;
        }

        if (item.Kind.StartsWith(GroundKindPrefix, StringComparison.Ordinal))
        {
            string token = item.Kind.Substring(GroundKindPrefix.Length);
            if (!TryParseGroundBrush(token, out GroundBrushKind brush))
            {
                return false;
            }

            double radius = ClampBrushRadius(item.YawDeg);
            double opacity = item.Flags > 0
                ? ClampBrushOpacity(item.Flags / 10000.0)
                : DefaultBrushOpacity;

            if (TryParseLabeledDouble(item.Label, "r=", out double exactRadius))
            {
                radius = ClampBrushRadius(exactRadius);
            }

            if (TryParseLabeledDouble(item.Label, "o=", out double exactOpacity))
            {
                opacity = ClampBrushOpacity(exactOpacity);
            }

            isGroundPatch = true;
            patch = new MapEditorGroundPatch(
                item.ItemId,
                brush,
                SanitizeFinite(item.EastM, 0.0),
                SanitizeFinite(item.NorthM, 0.0),
                SanitizeFinite(item.AltitudeM, 0.0),
                radius,
                opacity);
            return true;
        }

        return false;
    }

    public static void SyncMutationToSession(
        SessionWorldStore store,
        SessionWorldSnapshot snapshot,
        in MapEditorDeltaMutation mutation,
        uint tick)
    {
        ArgumentNullException.ThrowIfNull(store);
        ArgumentNullException.ThrowIfNull(snapshot);
        if (!mutation.IsValid)
        {
            return;
        }

        if (mutation.IsGroundPatch)
        {
            if (mutation.IsRemoval)
            {
                store.RemovePlacedItem(snapshot, mutation.GroundPatch.Id, tick);
            }
            else
            {
                MapEditorGroundPatch patch = mutation.GroundPatch;
                store.RecordPlacedItem(snapshot, ToPlacedWorldItem(in patch, tick), tick);
            }
        }
        else
        {
            if (mutation.IsRemoval)
            {
                store.RemovePlacedItem(snapshot, mutation.PlacedObject.Id, tick);
            }
            else
            {
                MapEditorPlacedObject obj = mutation.PlacedObject;
                store.RecordPlacedItem(snapshot, ToPlacedWorldItem(in obj, tick), tick);
            }
        }
    }

    public void SaveAllToSession(
        SessionWorldStore store,
        SessionWorldSnapshot snapshot,
        uint tick)
    {
        ArgumentNullException.ThrowIfNull(store);
        ArgumentNullException.ThrowIfNull(snapshot);

        var staleIds = new List<ulong>();
        foreach (KeyValuePair<ulong, PlacedWorldItem> pair in snapshot.PlacedItems)
        {
            string kind = pair.Value.Kind;
            if (!kind.StartsWith(ObjectKindPrefix, StringComparison.Ordinal)
                && !kind.StartsWith(GroundKindPrefix, StringComparison.Ordinal))
            {
                continue;
            }

            ulong id = pair.Key;
            if (FindObjectIndexById(id) < 0 && FindGroundPatchIndexById(id) < 0)
            {
                staleIds.Add(id);
            }
        }

        for (int i = 0; i < staleIds.Count; i++)
        {
            store.RemovePlacedItem(snapshot, staleIds[i], tick);
        }

        for (int i = 0; i < _objects.Count; i++)
        {
            MapEditorPlacedObject obj = _objects[i];
            store.RecordPlacedItem(snapshot, ToPlacedWorldItem(in obj, tick), tick);
        }

        for (int i = 0; i < _groundPatches.Count; i++)
        {
            MapEditorGroundPatch patch = _groundPatches[i];
            store.RecordPlacedItem(snapshot, ToPlacedWorldItem(in patch, tick), tick);
        }

        IsDirty = false;
    }

    public int LoadFromSession(SessionWorldSnapshot snapshot)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        Clear();
        if (!string.IsNullOrWhiteSpace(snapshot.Metadata.TheatreId))
        {
            TheatreId = snapshot.Metadata.TheatreId;
        }

        ulong maxSeq = 0;
        int restored = 0;
        foreach (PlacedWorldItem item in snapshot.PlacedItems.Values)
        {
            if (!TryFromPlacedWorldItem(item, out bool isGroundPatch, out MapEditorPlacedObject obj, out MapEditorGroundPatch patch))
            {
                continue;
            }

            ulong seq = ExtractSequence(item.ItemId);
            if (seq > maxSeq)
            {
                maxSeq = seq;
            }

            if (isGroundPatch)
            {
                _groundPatches.Add(patch);
            }
            else
            {
                _objects.Add(obj);
            }

            restored++;
        }

        if (maxSeq >= _nextSeq)
        {
            _nextSeq = maxSeq + 1UL;
        }

        IsDirty = false;
        return restored;
    }

    private ulong AllocateNextId()
    {
        ulong id = EditorIdNamespaceBit | (_nextSeq & EditorIdSequenceMask);
        _nextSeq++;
        return id;
    }

    private static ulong ExtractSequence(ulong id)
    {
        if ((id & EditorIdNamespaceBit) == EditorIdNamespaceBit)
        {
            return id & EditorIdSequenceMask;
        }

        return id & EditorIdSequenceMask;
    }

    private int FindObjectIndexById(ulong id)
    {
        for (int i = 0; i < _objects.Count; i++)
        {
            if (_objects[i].Id == id)
            {
                return i;
            }
        }

        return -1;
    }

    private int FindGroundPatchIndexById(ulong id)
    {
        for (int i = 0; i < _groundPatches.Count; i++)
        {
            if (_groundPatches[i].Id == id)
            {
                return i;
            }
        }

        return -1;
    }

    private void PushUndo(in HistoryEntry entry)
    {
        int slot = (_undoHead + _undoCount) % _maxHistoryDepth;
        _undoRing[slot] = entry;
        if (_undoCount < _maxHistoryDepth)
        {
            _undoCount++;
        }
        else
        {
            _undoHead = (_undoHead + 1) % _maxHistoryDepth;
        }
    }

    private HistoryEntry PopUndo()
    {
        _undoCount--;
        int slot = (_undoHead + _undoCount) % _maxHistoryDepth;
        return _undoRing[slot];
    }

    private void PushRedo(in HistoryEntry entry)
    {
        if (_redoCount < _maxHistoryDepth)
        {
            _redoStack[_redoCount++] = entry;
        }
        else
        {
            for (int i = 1; i < _maxHistoryDepth; i++)
            {
                _redoStack[i - 1] = _redoStack[i];
            }

            _redoStack[_maxHistoryDepth - 1] = entry;
        }
    }

    private HistoryEntry PopRedo() => _redoStack[--_redoCount];

    private bool ApplyUndoEntry(in HistoryEntry entry, out MapEditorDeltaMutation mutation)
    {
        switch (entry.Op)
        {
            case HistoryOpKind.PlaceObject:
            {
                int idx = FindObjectIndexById(entry.Obj.Id);
                if (idx >= 0)
                {
                    _objects.RemoveAt(idx);
                }

                mutation = new MapEditorDeltaMutation(true, false, true, entry.Obj, default);
                return true;
            }

            case HistoryOpKind.RemoveObject:
            {
                if (FindObjectIndexById(entry.Obj.Id) < 0)
                {
                    _objects.Add(entry.Obj);
                }

                mutation = new MapEditorDeltaMutation(true, false, false, entry.Obj, default);
                return true;
            }

            case HistoryOpKind.PaintGround:
            {
                int idx = FindGroundPatchIndexById(entry.Patch.Id);
                if (idx >= 0)
                {
                    _groundPatches.RemoveAt(idx);
                }

                mutation = new MapEditorDeltaMutation(true, true, true, default, entry.Patch);
                return true;
            }

            case HistoryOpKind.RemoveGroundPatch:
            {
                if (FindGroundPatchIndexById(entry.Patch.Id) < 0)
                {
                    _groundPatches.Add(entry.Patch);
                }

                mutation = new MapEditorDeltaMutation(true, true, false, default, entry.Patch);
                return true;
            }

            default:
                mutation = default;
                return false;
        }
    }

    private bool ApplyRedoEntry(in HistoryEntry entry, out MapEditorDeltaMutation mutation)
    {
        switch (entry.Op)
        {
            case HistoryOpKind.PlaceObject:
            {
                if (FindObjectIndexById(entry.Obj.Id) < 0)
                {
                    _objects.Add(entry.Obj);
                }

                mutation = new MapEditorDeltaMutation(true, false, false, entry.Obj, default);
                return true;
            }

            case HistoryOpKind.RemoveObject:
            {
                int idx = FindObjectIndexById(entry.Obj.Id);
                if (idx >= 0)
                {
                    _objects.RemoveAt(idx);
                }

                mutation = new MapEditorDeltaMutation(true, false, true, entry.Obj, default);
                return true;
            }

            case HistoryOpKind.PaintGround:
            {
                if (FindGroundPatchIndexById(entry.Patch.Id) < 0)
                {
                    _groundPatches.Add(entry.Patch);
                }

                mutation = new MapEditorDeltaMutation(true, true, false, default, entry.Patch);
                return true;
            }

            case HistoryOpKind.RemoveGroundPatch:
            {
                int idx = FindGroundPatchIndexById(entry.Patch.Id);
                if (idx >= 0)
                {
                    _groundPatches.RemoveAt(idx);
                }

                mutation = new MapEditorDeltaMutation(true, true, true, default, entry.Patch);
                return true;
            }

            default:
                mutation = default;
                return false;
        }
    }

    private static bool TryParseLabeledDouble(string label, string key, out double value)
    {
        value = 0.0;
        if (string.IsNullOrEmpty(label))
        {
            return false;
        }

        int start = label.IndexOf(key, StringComparison.Ordinal);
        if (start < 0)
        {
            return false;
        }

        start += key.Length;
        int end = label.IndexOf(';', start);
        ReadOnlySpan<char> slice = end < 0
            ? label.AsSpan(start)
            : label.AsSpan(start, end - start);

        return double.TryParse(slice, NumberStyles.Float, CultureInfo.InvariantCulture, out value)
            && double.IsFinite(value);
    }

    private static void WriteDouble(Span<byte> dest, double value)
    {
        BinaryPrimitives.WriteInt64LittleEndian(dest, BitConverter.DoubleToInt64Bits(value));
    }

    private static double ReadDouble(ReadOnlySpan<byte> src)
    {
        return BitConverter.Int64BitsToDouble(BinaryPrimitives.ReadInt64LittleEndian(src));
    }

    private static ulong MixU32(ulong hash, uint value)
    {
        hash ^= value;
        return hash * FnvPrime;
    }

    private static ulong MixU64(ulong hash, ulong value)
    {
        hash ^= value;
        return hash * FnvPrime;
    }

    private static ulong MixString(ulong hash, string? text)
    {
        if (string.IsNullOrEmpty(text))
        {
            return MixU32(hash, 0u);
        }

        hash = MixU32(hash, (uint)text.Length);
        for (int i = 0; i < text.Length; i++)
        {
            hash = MixU32(hash, text[i]);
        }

        return hash;
    }
}
