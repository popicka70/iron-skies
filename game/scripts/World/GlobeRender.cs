using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal sealed class GlobeRender
{
    private static readonly System.Lazy<GlobeDatum> EuropeGrid = new(() =>
        new GlobeDatum(FileAccess.GetFileAsBytes("res://assets/geodesy/egm2008-europe.gz")));
    private static readonly System.Lazy<GlobeDatum> SolomonsGrid = new(() =>
        GlobeDatum.LoadSolomons(FileAccess.GetFileAsBytes("res://assets/geodesy/egm2008-solomons.gz")));
    private static readonly System.Lazy<GlobeDatum> GlobalGrid = new(() =>
        GlobeDatum.LoadGlobal(FileAccess.GetFileAsBytes("res://assets/geodesy/egm2008-global.gz")));
    private static string _activeTheatreId = TheatreCatalog.EuropeId;
    private static GlobeCoordinateMode _activeCoordinateMode = GlobeCoordinateMode.RegionalUtm;

    internal static void SetCoordinateMode(GlobeCoordinateMode mode)
    {
        _activeCoordinateMode = mode;
        GlobeGeodesy.SetCoordinateMode(mode);
    }

    internal static void SetActiveTheatre(string? theatreId)
    {
        if (string.Equals(theatreId, TheatreCatalog.EarthGlobeId, System.StringComparison.OrdinalIgnoreCase))
        {
            _activeTheatreId = TheatreCatalog.EarthGlobeId;
            SetCoordinateMode(GlobeCoordinateMode.UniversalTangent);
            return;
        }

        _activeTheatreId = string.Equals(theatreId, TheatreCatalog.SolomonsId, System.StringComparison.OrdinalIgnoreCase)
            ? TheatreCatalog.SolomonsId
            : TheatreCatalog.EuropeId;
        SetCoordinateMode(GlobeCoordinateMode.RegionalUtm);
    }

    internal static GlobeDatum Datum =>
        _activeCoordinateMode == GlobeCoordinateMode.UniversalTangent
            ? GlobalGrid.Value
            : string.Equals(_activeTheatreId, TheatreCatalog.SolomonsId, System.StringComparison.OrdinalIgnoreCase)
                ? SolomonsGrid.Value
                : EuropeGrid.Value;

    private readonly TerrainOrigin _sourceOrigin;
    internal GlobeCoordinateMode Mode { get; }
    internal bool ShowHorizon { get; }
    internal Frame CurrentFrame => _frame;
    internal GlobeTangentAnchor Anchor { get; private set; }
    internal double AnchorLatitudeDeg => Anchor.LatitudeDeg;
    internal double AnchorLongitudeDeg => Anchor.LongitudeDeg;
    internal long AnchorEpoch { get; private set; }
    internal GlobeDatum ActiveDatum => Mode == GlobeCoordinateMode.UniversalTangent ? GlobalGrid.Value : Datum;

    private readonly record struct Placement(Unit Unit, double East, double North, double Lift,
        bool GridUv, bool AbsoluteVertices, Basis? ModelBasis, long PlacedAnchorEpoch);

    private readonly Dictionary<Node3D, Placement> _nodes = new();
    private double _east, _north;
    private Frame _frame;

    internal GlobeRender(TerrainOrigin sourceOrigin, bool showHorizon)
    {
        _sourceOrigin = sourceOrigin;
        Mode = GlobeCoordinateMode.RegionalUtm;
        ShowHorizon = showHorizon;
        _frame = AnchorAt(sourceOrigin.Easting, sourceOrigin.Northing).Basis;
    }

    private GlobeRender(GlobeTangentAnchor initialAnchor, bool showHorizon)
    {
        _sourceOrigin = new TerrainOrigin();
        Mode = GlobeCoordinateMode.UniversalTangent;
        ShowHorizon = showHorizon;
        Anchor = initialAnchor;
        _frame = UniversalUnitAt(0.0, 0.0).Basis;
    }

    internal static GlobeRender CreateUniversal(double latitudeDeg, double longitudeDeg, bool showHorizon = true) =>
        new(GlobeTangentAnchor.FromDegrees(latitudeDeg, longitudeDeg), showHorizon);

    internal static GlobeRender CreateUniversal(GlobeTangentAnchor initialAnchor, bool showHorizon = true) =>
        new(initialAnchor, showHorizon);

    internal bool ShouldRecenterAnchor(double x, double y, double hysteresisMeters = GlobeTangentAnchor.DefaultRecenterHysteresisMeters) =>
        Mode == GlobeCoordinateMode.UniversalTangent && Anchor.ShouldRecenter(x, y, hysteresisMeters);

    internal void RebaseAnchor(double latitudeRad, double longitudeRad, double localX = 0.0, double localY = 0.0)
    {
        if (Mode != GlobeCoordinateMode.UniversalTangent)
        {
            throw new System.InvalidOperationException("RebaseAnchor requires UniversalTangent mode.");
        }

        Anchor = GlobeTangentAnchor.FromGeodetic(latitudeRad, longitudeRad);
        AnchorEpoch++;
        _east = localX;
        _north = localY;
        _frame = UniversalUnitAt(localX, localY).Basis;
        foreach ((Node3D node, Placement placement) in _nodes)
        {
            Apply(node, placement);
        }
    }

    internal void RebaseAnchor(GlobeTangentAnchor newAnchor, double localX = 0.0, double localY = 0.0)
    {
        if (Mode != GlobeCoordinateMode.UniversalTangent)
        {
            throw new System.InvalidOperationException("RebaseAnchor requires UniversalTangent mode.");
        }

        Anchor = newAnchor;
        AnchorEpoch++;
        _east = localX;
        _north = localY;
        _frame = UniversalUnitAt(localX, localY).Basis;
        foreach ((Node3D node, Placement placement) in _nodes)
        {
            Apply(node, placement);
        }
    }

    internal Unit UnitAt(double east, double north) =>
        Mode == GlobeCoordinateMode.UniversalTangent
            ? UniversalUnitAt(east, north)
            : AnchorAt(_sourceOrigin.Easting + east, _sourceOrigin.Northing + north);

    internal double ConvergenceAt(double east, double north) =>
        Mode == GlobeCoordinateMode.UniversalTangent
            ? 0.0
            : Project(Unproject(_sourceOrigin.Easting + east, _sourceOrigin.Northing + north)).Convergence;

    private Unit UniversalUnitAt(double x, double y)
    {
        Anchor.TryUnproject(x, y, out _, out double latRad, out double lonRad);
        double h = GlobalGrid.Value.Undulation(latRad, lonRad, renderEdge: true);
        GlobeTangentAnchor.TrueEnuFrame(
            latRad, lonRad, h,
            out Vec3 origin, out Vec3 east, out Vec3 north, out Vec3 up, out _);
        return new Unit(new Frame(origin, east, north, up), 1.0);
    }

    private static Unit AnchorAt(double east, double north)
    {
        Unit unit = Anchor(east, north);
        Geodetic p = Unproject(east, north);
        double h = Datum.Undulation(p.Latitude, p.Longitude, renderEdge: true);
        return unit with { Basis = unit.Basis with { Origin = unit.Basis.Origin + unit.Basis.Up * h } };
    }

    internal Frame SurfaceAt(double east, double north) =>
        Mode == GlobeCoordinateMode.UniversalTangent
            ? UniversalUnitAt(east, north).Basis
            : GridSurface(_sourceOrigin.Easting + east, _sourceOrigin.Northing + north, Datum);

    internal Frame SurfaceAt(double east, double north, out Vector2 geographicUv)
    {
        if (Mode == GlobeCoordinateMode.UniversalTangent)
        {
            Anchor.TryUnproject(east, north, out _, out double latRad, out double lonRad);
            double h = GlobalGrid.Value.Undulation(latRad, lonRad, renderEdge: true);
            GlobeTangentAnchor.TrueEnuFrame(
                latRad, lonRad, h,
                out Vec3 origin, out Vec3 eVec, out Vec3 nVec, out Vec3 uVec, out _);
            double unwrappedLonDeg = Anchor.UnwrapLonDeg(lonRad * GlobeTangentAnchor.RadToDeg);
            geographicUv = new((float)unwrappedLonDeg, (float)(-latRad * GlobeTangentAnchor.RadToDeg));
            return new Frame(origin, eVec, nVec, uVec);
        }

        var frame = GridSurface(_sourceOrigin.Easting + east, _sourceOrigin.Northing + north, Datum,
            out double latitude, out double longitude);
        geographicUv = new((float)(longitude / Degrees), (float)(-latitude / Degrees));
        return frame;
    }

    internal static Vector3 MeshPosition(Frame anchor, Frame surface, double height) =>
        SimBridge.ToGodot(anchor.ToLocalVector(surface.Origin - anchor.Origin + surface.Up * height));

    internal static Vector3 MeshNormal(Frame anchor, Frame surface, Vector3 gridNormal) =>
        SimBridge.ToGodot(anchor.ToLocalVector(surface.ToEcefVector(SimBridge.ToSim(gridNormal))));

    internal Transform3D MeshTransform(Frame anchor, double scale = 1) =>
        new(ChangeBasis(anchor, scale), SimBridge.ToGodot(_frame.ToLocal(anchor.Origin)));

    internal void ProjectMesh(double east, double north, Frame anchor,
        System.Span<Vector3> vertices, System.Span<Vector3> normals = default, double scale = 1)
    {
        for (int i = 0; i < vertices.Length; i++)
        {
            Vector3 p = vertices[i];
            Frame surface = SurfaceAt(east + p.X, north - p.Z);
            Vector3 projected = MeshPosition(anchor, surface, p.Y);
            vertices[i] = scale == 1 ? projected :
                new Vector3((float)(projected.X / scale), projected.Y, (float)(projected.Z / scale));
            if (!normals.IsEmpty)
                normals[i] = MeshNormal(anchor, surface, normals[i]);
        }
    }

    internal Vec3 GridAt(Geodetic p)
    {
        if (Mode == GlobeCoordinateMode.UniversalTangent)
        {
            if (!Anchor.TryProjectGeodetic(p.Latitude, p.Longitude, out double x, out double y))
            {
                throw new System.ArgumentOutOfRangeException(nameof(p), "Point is on the back hemisphere of the active tangent anchor.");
            }

            return new(x, y, p.Height - GlobalGrid.Value.Undulation(p.Latitude, p.Longitude, renderEdge: true));
        }

        Utm u = Project(p);
        return new(u.East - _sourceOrigin.Easting, u.North - _sourceOrigin.Northing,
            p.Height - Datum.Undulation(p.Latitude, p.Longitude, renderEdge: true));
    }

    internal bool TryGridAt(Geodetic p, out Vec3 grid)
    {
        if (Mode == GlobeCoordinateMode.UniversalTangent)
        {
            if (!Anchor.TryProjectGeodetic(p.Latitude, p.Longitude, out double x, out double y))
            {
                grid = default;
                return false;
            }

            grid = new(x, y, p.Height - GlobalGrid.Value.Undulation(p.Latitude, p.Longitude, renderEdge: true));
            return true;
        }

        if (!TryProject(p, out Utm u))
        {
            grid = default;
            return false;
        }

        grid = new(u.East - _sourceOrigin.Easting, u.North - _sourceOrigin.Northing,
            p.Height - Datum.Undulation(p.Latitude, p.Longitude, renderEdge: true));
        return true;
    }

    internal Vector3 Position(Vec3 grid) =>
        SimBridge.ToGodot(_frame.ToLocal(SurfaceAt(grid.X, grid.Y).ToEcef(new Vec3(0, 0, grid.Z))));

    internal Vector3 EcefPosition(Vec3 position) => SimBridge.ToGodot(_frame.ToLocal(position));
    internal Vector3 EcefVector(Vec3 vector) => SimBridge.ToGodot(_frame.ToLocalVector(vector));
    internal Transform3D EcefTransform(Quat orientation, Vec3 position) => new(
        new Basis(EcefVector(orientation.Rotate(Vec3.UnitY)), EcefVector(-orientation.Rotate(Vec3.UnitZ)),
            EcefVector(-orientation.Rotate(Vec3.UnitX))), EcefPosition(position));

    internal bool TryGridAtEcef(Vec3 ecef, out Vec3 grid)
    {
        if (Mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor.FromEcefGeodetic(ecef, out double latRad, out double lonRad, out double height);
            return TryGridAt(new Geodetic(latRad, lonRad, height), out grid);
        }

        return TryGridAt(FromEcef(ecef), out grid);
    }

    internal Vec3 GridPosition(Vector3 render)
    {
        Vec3 ecef = _frame.ToEcef(SimBridge.ToSim(render));
        if (Mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor.FromEcefGeodetic(ecef, out double latRad, out double lonRad, out double height);
            return GridAt(new Geodetic(latRad, lonRad, height));
        }

        return GridAt(FromEcef(ecef));
    }

    internal Basis Orientation(Vec3 grid, Basis orientation)
    {
        Frame local = UnitAt(grid.X, grid.Y).Basis;
        return ChangeBasis(local, 1) * orientation;
    }

    internal void Rebase(double east, double north)
    {
        _east = east;
        _north = north;
        _frame = UnitAt(east, north).Basis;
        foreach ((Node3D node, Placement placement) in _nodes)
            Apply(node, placement);
    }

    internal Unit ZoneUnitAt(RegionalZoneDescriptor zone, double localEast, double localNorth) =>
        GlobeGeodesy.AnchorRegionalZone(
            zone.OriginEasting + localEast,
            zone.OriginNorthing + localNorth,
            GlobeGeodesy.ProjectionForCrs(zone.Crs),
            ActiveDatum);

    internal Frame ZoneSurfaceAt(RegionalZoneDescriptor zone, double localEast, double localNorth) =>
        ZoneUnitAt(zone, localEast, localNorth).Basis;

    internal Frame ZoneSurfaceAt(RegionalZoneDescriptor zone, double localEast, double localNorth, out Vector2 geographicUv)
    {
        Unit unit = GlobeGeodesy.AnchorRegionalZone(
            zone.OriginEasting + localEast,
            zone.OriginNorthing + localNorth,
            GlobeGeodesy.ProjectionForCrs(zone.Crs),
            ActiveDatum,
            out double latRad,
            out double lonRad);
        double lonDeg = Mode == GlobeCoordinateMode.UniversalTangent
            ? Anchor.UnwrapLonDeg(lonRad * GlobeTangentAnchor.RadToDeg)
            : lonRad * GlobeTangentAnchor.RadToDeg;
        geographicUv = new((float)lonDeg, (float)(-latRad * GlobeTangentAnchor.RadToDeg));
        return unit.Basis;
    }

    internal Vector3 ZonePosition(RegionalZoneDescriptor zone, Vec3 zoneLocal) =>
        SimBridge.ToGodot(_frame.ToLocal(ZoneSurfaceAt(zone, zoneLocal.X, zoneLocal.Y).ToEcef(new Vec3(0, 0, zoneLocal.Z))));

    internal Vec3 ZoneGridPosition(RegionalZoneDescriptor zone, Vector3 render)
    {
        Vec3 ecef = _frame.ToEcef(SimBridge.ToSim(render));
        GlobeTangentAnchor.FromEcefGeodetic(ecef, out double latRad, out double lonRad, out double height);
        var proj = GlobeGeodesy.ProjectionForCrs(zone.Crs);
        if (!GlobeGeodesy.TryProjectRegionalZone(new Geodetic(latRad, lonRad, height), proj, out Utm u))
        {
            return new(double.NaN, double.NaN, height);
        }

        return new(
            u.East - zone.OriginEasting,
            u.North - zone.OriginNorthing,
            height - ActiveDatum.Undulation(latRad, lonRad, renderEdge: true));
    }

    internal void ProjectZoneMesh(RegionalZoneDescriptor zone, double east, double north, Frame anchor,
        System.Span<Vector3> vertices, System.Span<Vector3> normals = default, double scale = 1)
    {
        for (int i = 0; i < vertices.Length; i++)
        {
            Vector3 p = vertices[i];
            Frame surface = ZoneSurfaceAt(zone, east + p.X, north - p.Z);
            Vector3 projected = MeshPosition(anchor, surface, p.Y);
            vertices[i] = scale == 1 ? projected :
                new Vector3((float)(projected.X / scale), projected.Y, (float)(projected.Z / scale));
            if (!normals.IsEmpty)
                normals[i] = MeshNormal(anchor, surface, normals[i]);
        }
    }

    internal void Place(Node3D node, double east, double north, double lift = 0, bool gridUv = false,
        bool exactMesh = false, bool absoluteVertices = false, Basis? modelBasis = null) =>
        PlaceAtUnit(node, UnitAt(east, north), east, north, lift, gridUv, exactMesh, absoluteVertices, modelBasis);

    internal void PlaceAtUnit(Node3D node, Unit unit, double east, double north, double lift = 0, bool gridUv = false,
        bool exactMesh = false, bool absoluteVertices = false, Basis? modelBasis = null)
    {
        if (exactMesh) unit = new(unit.Basis, 1);
        var placement = new Placement(unit, east, north, lift, gridUv, absoluteVertices, modelBasis, AnchorEpoch);
        if (!_nodes.ContainsKey(node))
        {
            node.TopLevel = true;
            node.TreeExiting += () => _nodes.Remove(node);
        }
        _nodes[node] = placement;
        Apply(node, placement);
    }

    private static readonly StringName ParamGlobeGrid = new("globe_grid");

    private void Apply(Node3D node, Placement p)
    {
        Frame local = p.Unit.Basis;
        Basis basis = ChangeBasis(local, p.Unit.MetresPerGridMetre);
        Vector3 position = SimBridge.ToGodot(_frame.ToLocal(local.Origin + local.Up * p.Lift));
        if (p.AbsoluteVertices)
            position -= basis * new Vector3((float)p.East, 0, (float)-p.North);
        node.GlobalTransform = new Transform3D(p.ModelBasis is { } model ? basis * model : basis, position);
        if (p.GridUv && node is MeshInstance3D mesh)
        {
            double gridEast = p.East;
            double gridNorth = p.North;
            if (Mode == GlobeCoordinateMode.UniversalTangent && p.PlacedAnchorEpoch != AnchorEpoch)
            {
                if (Anchor.TryProject(local.Origin, out double px, out double py))
                {
                    gridEast = px;
                    gridNorth = py;
                }
            }

            mesh.SetInstanceShaderParameter(ParamGlobeGrid,
                new Vector3((float)(gridEast - _east), (float)(_north - gridNorth), 1));
        }
    }

    private Basis ChangeBasis(Frame local, double scale) => new(
        SimBridge.ToGodot(_frame.ToLocalVector(local.East * scale)),
        SimBridge.ToGodot(_frame.ToLocalVector(local.Up)),
        SimBridge.ToGodot(_frame.ToLocalVector(-local.North * scale)));
}
