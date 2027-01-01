using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal sealed class GlobeRender(TerrainOrigin sourceOrigin, bool showHorizon)
{
    private static readonly System.Lazy<GlobeDatum> EuropeGrid = new(() =>
        new GlobeDatum(FileAccess.GetFileAsBytes("res://assets/geodesy/egm2008-europe.gz")));
    private static readonly System.Lazy<GlobeDatum> SolomonsGrid = new(() =>
        GlobeDatum.LoadSolomons(FileAccess.GetFileAsBytes("res://assets/geodesy/egm2008-solomons.gz")));
    private static string _activeTheatreId = TheatreCatalog.EuropeId;

    internal static void SetActiveTheatre(string? theatreId) =>
        _activeTheatreId = string.Equals(theatreId, TheatreCatalog.SolomonsId, System.StringComparison.OrdinalIgnoreCase)
            ? TheatreCatalog.SolomonsId
            : TheatreCatalog.EuropeId;

    internal static GlobeDatum Datum =>
        string.Equals(_activeTheatreId, TheatreCatalog.SolomonsId, System.StringComparison.OrdinalIgnoreCase)
            ? SolomonsGrid.Value
            : EuropeGrid.Value;

    internal bool ShowHorizon { get; } = showHorizon;
    internal Frame CurrentFrame => _frame;
    private readonly record struct Placement(Unit Unit, double East, double North, double Lift,
        bool GridUv, bool AbsoluteVertices, Basis? ModelBasis);

    private readonly Dictionary<Node3D, Placement> _nodes = new();
    private double _east, _north;
    private Frame _frame = AnchorAt(sourceOrigin.Easting, sourceOrigin.Northing).Basis;

    internal Unit UnitAt(double east, double north) =>
        AnchorAt(sourceOrigin.Easting + east, sourceOrigin.Northing + north);

    internal double ConvergenceAt(double east, double north) =>
        Project(Unproject(sourceOrigin.Easting + east, sourceOrigin.Northing + north)).Convergence;

    private static Unit AnchorAt(double east, double north)
    {
        Unit unit = Anchor(east, north);
        Geodetic p = Unproject(east, north);
        double h = Datum.Undulation(p.Latitude, p.Longitude, renderEdge: true);
        return unit with { Basis = unit.Basis with { Origin = unit.Basis.Origin + unit.Basis.Up * h } };
    }

    internal Frame SurfaceAt(double east, double north) =>
        GridSurface(sourceOrigin.Easting + east, sourceOrigin.Northing + north, Datum);

    internal Frame SurfaceAt(double east, double north, out Vector2 geographicUv)
    {
        var frame = GridSurface(sourceOrigin.Easting + east, sourceOrigin.Northing + north, Datum,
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
        Utm u = Project(p);
        return new(u.East - sourceOrigin.Easting, u.North - sourceOrigin.Northing,
            p.Height - Datum.Undulation(p.Latitude, p.Longitude, renderEdge: true));
    }

    internal bool TryGridAt(Geodetic p, out Vec3 grid)
    {
        if (!TryProject(p, out Utm u))
        {
            grid = default;
            return false;
        }

        grid = new(u.East - sourceOrigin.Easting, u.North - sourceOrigin.Northing,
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

    internal Vec3 GridPosition(Vector3 render) =>
        GridAt(FromEcef(_frame.ToEcef(SimBridge.ToSim(render))));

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

    internal void Place(Node3D node, double east, double north, double lift = 0, bool gridUv = false,
        bool exactMesh = false, bool absoluteVertices = false, Basis? modelBasis = null)
    {
        Unit unit = UnitAt(east, north);
        if (exactMesh) unit = new(unit.Basis, 1);
        var placement = new Placement(unit, east, north, lift, gridUv, absoluteVertices, modelBasis);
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
            mesh.SetInstanceShaderParameter(ParamGlobeGrid,
                new Vector3((float)(p.East - _east), (float)(_north - p.North), 1));
    }

    private Basis ChangeBasis(Frame local, double scale) => new(
        SimBridge.ToGodot(_frame.ToLocalVector(local.East * scale)),
        SimBridge.ToGodot(_frame.ToLocalVector(local.Up)),
        SimBridge.ToGodot(_frame.ToLocalVector(-local.North * scale)));
}
