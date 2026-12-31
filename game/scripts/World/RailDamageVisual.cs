using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Procedural MultiMeshInstance3D renderer for railway tunnel portals and bomb/rocket
/// track cuts (twisted rails, splintered sleepers, ballast craters), anchored to
/// <see cref="RenderOrigin"/> (Spec 0062, ADR-0032, ADR-0015). Zero external assets.
/// </summary>
public sealed partial class RailDamageVisual : Node3D
{
    public const int MaxPortals = 512;
    public const int MaxCuts = 1024;
    public const int MaxTrackSegments = 8192;
    public const double RailheadHeightM = 0.60;
    private const double CutDebrisLiftM = 0.08;
    private const float PortalHalfWidthM = 3.2f;
    private const float PortalHeightM = 6.2f;
    private const double TrackSegmentLengthM = 10.0;
    private const double TrackVisibleRadiusM = 12000.0;
    private const double TrackPriorityRadiusM = 1500.0;

    /// <summary>
    /// The aircraft is at most 11 km from the render origin, so this shows portals to 19 km, where one is
    /// a pixel wide.
    /// </summary>
    private const double PortalVisibleRadiusM = 30000.0;

    internal GlobeRender? Globe { get; set; }
    public EntityDestructionFx? DestructionFx { get; set; }
    /// <summary>
    /// Procedural 10 m track MultiMesh segments are disabled by default because
    /// <see cref="StructureNetwork"/> already renders seamless PBR ballast, sleepers,
    /// twin steel rails, and embankments at <c>ground + 0.60 m</c> across OSM theatres.
    /// Enable only for synthetic staged showcases (e.g. <c>train-busting</c>).
    /// </summary>
    internal bool RenderProceduralTracks { get; set; }

    private MultiMeshInstance3D? _portalNode;
    private MultiMeshInstance3D? _cutCraterNode;
    private MultiMeshInstance3D? _cutRailNode;
    private MultiMeshInstance3D? _trackNode;
    private MultiMesh? _portalMultiMesh;
    private MultiMesh? _cutCraterMultiMesh;
    private MultiMesh? _cutRailMultiMesh;
    private MultiMesh? _trackMultiMesh;

    private readonly RailCutEntry[] _cutScratch = new RailCutEntry[MaxCuts];
    private readonly ulong[] _seenCutKeys = new ulong[MaxCuts];
    private int _seenCutCount;
    private bool _cutsInitialized;
    private uint _lastRevision = uint.MaxValue;
    private long _lastOriginEpoch = -1;
    private RailNetworkGraph? _lastGraph;
    private RenderOrigin? _lastOrigin;
    private double _lastTrackFocusE;
    private double _lastTrackFocusN;
    private double _lastTrackRadiusM = TrackVisibleRadiusM;
    private bool _hasTrackFocus;
    private bool _portalsBuilt;
    private Portal[] _portals = [];
    private Task<Portal[]>? _portalWork;
    private readonly Dictionary<ulong, double> _cutHeights = new();

    /// <summary>A tunnel mouth: where it is, and the direction of the track into the tunnel.</summary>
    private readonly record struct Portal(double EastM, double NorthM, double HeightM, float YawRad);

    private bool _trackBuilt;

    public void Initialize()
    {
        if (DisplayServer.GetName() == "headless" || _portalNode is not null)
        {
            return;
        }

        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        _portalMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = BuildTunnelPortalMesh(),
            InstanceCount = MaxPortals,
            VisibleInstanceCount = 0,
        };
        _portalNode = CreateInstanceNode("RailTunnelPortals", _portalMultiMesh, CreateMaterial(new Color(0.45f, 0.43f, 0.40f), 0.90f, 0.0f));
        AddChild(_portalNode);

        _cutCraterMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = BuildCraterAndSleepersMesh(),
            InstanceCount = MaxCuts,
            VisibleInstanceCount = 0,
        };
        var craterMat = CreateMaterial(Colors.White, 0.96f, 0.0f);
        craterMat.VertexColorIsSrgb = true;
        _cutCraterNode = CreateInstanceNode("RailCutCraters", _cutCraterMultiMesh, craterMat);
        AddChild(_cutCraterNode);

        _cutRailMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = BuildTwistedRailsMesh(),
            InstanceCount = MaxCuts,
            VisibleInstanceCount = 0,
        };
        _cutRailNode = CreateInstanceNode("RailCutTwistedSteel", _cutRailMultiMesh, CreateMaterial(new Color(0.32f, 0.27f, 0.24f), 0.65f, 0.72f));
        AddChild(_cutRailNode);

        _trackMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            Mesh = BuildTrackSegmentMesh(),
            InstanceCount = MaxTrackSegments,
            VisibleInstanceCount = 0,
        };
        var trackMat = CreateMaterial(Colors.White, 0.90f, 0.0f);
        trackMat.CullMode = BaseMaterial3D.CullModeEnum.Back;
        trackMat.VertexColorIsSrgb = true; // the mesh colours are display values
        _trackNode = CreateInstanceNode("RailTrackSegments", _trackMultiMesh, trackMat);
        AddChild(_trackNode);
    }

    public void Sync(
        RailNetworkGraph graph,
        RailNetworkState state,
        IGroundSurface ground,
        RenderOrigin origin)
    {
        if (_portalMultiMesh is null || _cutCraterMultiMesh is null || _cutRailMultiMesh is null || _trackMultiMesh is null)
        {
            return;
        }

        _lastOrigin = origin;
        if (!ReferenceEquals(graph, _lastGraph))
        {
            _lastGraph = graph;
            _portalsBuilt = false;
            _portals = [];
            _cutHeights.Clear();
            _trackBuilt = false;
        }

        double focusE = _hasTrackFocus ? _lastTrackFocusE : origin.East;
        double focusN = _hasTrackFocus ? _lastTrackFocusN : origin.North;
        bool originChanged = origin.Epoch != _lastOriginEpoch;
        if (originChanged || !_portalsBuilt)
        {
            // The known portals move with the origin at once. The new selection asks for the ground height at
            // hundreds of places, each of which may have to come from disk (16 ms here), so a worker does it.
            PlacePortals(origin);
            double east = origin.East, north = origin.North;
            _portalWork = Task.Run(() => FindPortals(graph, ground, east, north));
            _portalsBuilt = true;
        }
        else if (_portalWork is { IsCompleted: true } work)
        {
            _portalWork = null;
            if (work.IsCompletedSuccessfully)
            {
                _portals = work.Result;
                PlacePortals(origin);
            }
            else
            {
                GD.PushError($"[rail] tunnel portals: {work.Exception?.GetBaseException()}");
            }
        }

        if (originChanged || !_trackBuilt)
        {
            RebuildTracks(graph, ground, origin, focusE, focusN, _lastTrackRadiusM);
            _trackBuilt = true;
        }

        if (originChanged || state.Revision != _lastRevision)
        {
            RebuildCuts(graph, state, ground, origin);
            _lastRevision = state.Revision;
        }

        _lastOriginEpoch = origin.Epoch;
    }

    internal void RebuildAroundFocus(
        double focusEastM,
        double focusNorthM,
        RailNetworkGraph graph,
        IGroundSurface ground,
        double radiusM = TrackVisibleRadiusM)
    {
        _lastGraph = graph;
        _lastTrackFocusE = focusEastM;
        _lastTrackFocusN = focusNorthM;
        _lastTrackRadiusM = radiusM;
        _hasTrackFocus = true;

        if (_trackMultiMesh is null || _lastOrigin is null)
        {
            _trackBuilt = false;
            return;
        }

        RebuildTracks(graph, ground, _lastOrigin, focusEastM, focusNorthM, radiusM);
        _trackBuilt = true;
    }

    private void RebuildTracks(
        RailNetworkGraph graph,
        IGroundSurface ground,
        RenderOrigin origin,
        double focusEastM,
        double focusNorthM,
        double radiusM)
    {
        int written = 0;
        if (!RenderProceduralTracks)
        {
            _trackMultiMesh!.VisibleInstanceCount = 0;
            if (_trackNode is not null)
            {
                _trackNode.Visible = false;
            }
            return;
        }
        double maxDistSq = radiusM * radiusM;
        double priorityRadius = Math.Min(TrackPriorityRadiusM, radiusM);
        double priorityDistSq = priorityRadius * priorityRadius;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(origin.East, origin.North).Basis : null;
        double halfSeg = TrackSegmentLengthM * 0.5;

        // Pass 0 emits tracks inside the priority core so dense stations never starve tracks directly under the train.
        for (int pass = 0; pass < 2 && written < MaxTrackSegments; pass++)
        {
            double minSq = pass == 0 ? 0.0 : priorityDistSq;
            double passMaxSq = pass == 0 ? priorityDistSq : maxDistSq;
            if (pass == 1 && radiusM <= priorityRadius + 1.0)
            {
                break;
            }

            for (int e = 0; e < graph.EdgeCount && written < MaxTrackSegments; e++)
            {
                ref readonly RailEdge edge = ref graph.GetEdge(e);
                if (edge.IsTunnel || edge.LengthM < 2.0)
                {
                    continue;
                }

                var bed = new RailBed();
                for (double d = halfSeg; d < edge.LengthM + halfSeg * 0.5 && written < MaxTrackSegments; d += TrackSegmentLengthM)
                {
                    double clampedD = Math.Min(d, edge.LengthM);
                    graph.SampleEdge(e, clampedD, out RailEdgeSample sample);
                    double de = sample.EastM - focusEastM;
                    double dn = sample.NorthM - focusNorthM;
                    double distSq = de * de + dn * dn;
                    if (distSq > passMaxSq || (pass == 1 && distSq <= minSq))
                    {
                        continue;
                    }

                    double hBack = bed.HeightAt(ground, sample.EastM - sample.TangentEast * halfSeg, sample.NorthM - sample.TangentNorth * halfSeg);
                    double hMid = bed.HeightAt(ground, sample.EastM, sample.NorthM);
                    double hFwd = bed.HeightAt(ground, sample.EastM + sample.TangentEast * halfSeg, sample.NorthM + sample.TangentNorth * halfSeg);
                    double y = Math.Max(0.5 * (hBack + hFwd), hMid) + 0.06;
                    float yaw = ComputeTangentYaw(sample.TangentEast, sample.TangentNorth);
                    float pitch = MathF.Atan2((float)(hFwd - hBack), (float)TrackSegmentLengthM);
                    MaritimeVesselRenderer.ComputeLocalFrame(
                        Globe, sample.EastM, sample.NorthM, y,
                        origin.East, origin.North, globeAnchor,
                        out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
                    Basis basis = ComputeTangentBasis(eastAxis, northAxis, upAxis, yaw, pitch);
                    _trackMultiMesh!.SetInstanceTransform(written, new Transform3D(basis, pos));
                    _trackMultiMesh.SetInstanceColor(written, Colors.White);
                    written++;
                }
            }
        }

        _trackMultiMesh!.VisibleInstanceCount = written;
        if (_trackNode is not null)
        {
            _trackNode.Visible = written > 0;
        }
    }

    /// <summary>Collects the tunnel mouths around a point. Reads shared data only; runs on a worker.</summary>
    private static Portal[] FindPortals(RailNetworkGraph graph, IGroundSurface ground, double east, double north)
    {
        // No portal stands in a river, so the water tiles need not be loaded.
        ground = (ground as CarvedTerrain)?.UncarvedBase ?? ground;
        var found = new List<Portal>();
        for (int i = 0; i < graph.NodeCount && found.Count < MaxPortals; i++)
        {
            ref readonly RailNode node = ref graph.GetNode(i);
            if (node.Kind != RailNodeKind.TunnelPortal)
            {
                continue;
            }

            double de = node.EastM - east;
            double dn = node.NorthM - north;
            if (de * de + dn * dn > PortalVisibleRadiusM * PortalVisibleRadiusM)
            {
                continue;
            }

            float yaw = 0.0f;
            ReadOnlySpan<RailCsrEdgeRef> adj = graph.GetAdjacentEdges(i);
            for (int k = 0; k < adj.Length; k++)
            {
                ref readonly RailEdge edge = ref graph.GetEdge((int)adj[k].EdgeIndex);
                if (!edge.IsTunnel) continue;
                bool fromStart = (int)edge.StartNodeIndex == i;
                graph.SampleEdge((int)adj[k].EdgeIndex, fromStart ? 2.0 : edge.LengthM - 2.0, out RailEdgeSample sample);
                float dx = (float)(sample.EastM - node.EastM);
                float dz = (float)(node.NorthM - sample.NorthM);
                // Local +X points along the track tangent into the tunnel (dark recess faces -X).
                // In Godot right-handed space (+X east, +Y up, -Z north), RotY(yaw) maps +X to
                // (cos(yaw), 0, -sin(yaw)), so matching (dx, dz) requires yaw = Atan2(-dz, dx).
                yaw = ComputeTangentYaw(dx, -dz);
                break;
            }

            found.Add(new Portal(node.EastM, node.NorthM, ground.HeightAt(node.EastM, node.NorthM), yaw));
        }

        return found.ToArray();
    }

    private void PlacePortals(RenderOrigin origin)
    {
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(origin.East, origin.North).Basis : null;
        for (int i = 0; i < _portals.Length; i++)
        {
            Portal portal = _portals[i];
            MaritimeVesselRenderer.ComputeLocalFrame(
                Globe, portal.EastM, portal.NorthM, portal.HeightM,
                origin.East, origin.North, globeAnchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
            Basis basis = ComputeTangentBasis(eastAxis, northAxis, upAxis, portal.YawRad);
            _portalMultiMesh!.SetInstanceTransform(i, new Transform3D(basis, pos));
            _portalMultiMesh.SetInstanceColor(i, new Color(0.55f, 0.52f, 0.48f));
        }

        _portalMultiMesh!.VisibleInstanceCount = _portals.Length;
    }

    private void RebuildCuts(RailNetworkGraph graph, RailNetworkState state, IGroundSurface ground, RenderOrigin origin)
    {
        state.CopyActiveCuts(_cutScratch, out int count);
        int written = 0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(origin.East, origin.North).Basis : null;
        bool emitNewCutBursts = _cutsInitialized;
        for (int i = 0; i < count && written < MaxCuts; i++)
        {
            RailCutEntry cut = _cutScratch[i];
            if (!graph.TryFindEdgeIndex(cut.EdgeId, out int edgeIdx))
            {
                continue;
            }

            graph.SampleEdge(edgeIdx, cut.DistanceM, out RailEdgeSample sample);
            // Debris lies on the ballast crown; at raw ground height the drawn terrain hides it.
            ulong cutKey = ((ulong)cut.EdgeId << 32) ^ (uint)Math.Round(cut.DistanceM * 2.0);
            if (!_cutHeights.TryGetValue(cutKey, out double y))
            {
                y = new RailBed().HeightAt(ground, sample.EastM, sample.NorthM) + CutDebrisLiftM;
                _cutHeights[cutKey] = y;
            }
            if (!IsCutSeen(cutKey))
            {
                RecordCutSeen(cutKey);
                if (emitNewCutBursts)
                {
                    DestructionFx?.SpawnRailCutBurst(
                        sample.EastM, sample.NorthM, y,
                        sample.TangentEast, sample.TangentNorth, cut.RadiusM, cutKey);
                }
            }
            MaritimeVesselRenderer.ComputeLocalFrame(
                Globe, sample.EastM, sample.NorthM, y,
                origin.East, origin.North, globeAnchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
            // Matches RebuildPortals: local +X aligns with (TangentEast, 0, -TangentNorth).
            float yaw = ComputeTangentYaw(sample.TangentEast, sample.TangentNorth);
            // Keep crater berm proportional to the 3.6 m ballast crown / 6.8 m embankment base.
            float scale = Math.Clamp((float)(cut.RadiusM / 8.5), 0.72f, 1.30f);
            Basis basis = ComputeTangentBasis(eastAxis, northAxis, upAxis, yaw).ScaledLocal(new Vector3(scale, 1.0f, scale));
            var xf = new Transform3D(basis, pos);

            _cutCraterMultiMesh!.SetInstanceTransform(written, xf);
            _cutCraterMultiMesh.SetInstanceColor(written, Colors.White);

            _cutRailMultiMesh!.SetInstanceTransform(written, xf);
            _cutRailMultiMesh.SetInstanceColor(written, new Color(0.35f, 0.28f, 0.24f));
            written++;
        }

        _cutCraterMultiMesh!.VisibleInstanceCount = written;
        _cutRailMultiMesh!.VisibleInstanceCount = written;
        _cutsInitialized = true;
    }

    private bool IsCutSeen(ulong key)
    {
        for (int i = 0; i < _seenCutCount; i++)
        {
            if (_seenCutKeys[i] == key) return true;
        }

        return false;
    }

    private void RecordCutSeen(ulong key)
    {
        if (_seenCutCount < _seenCutKeys.Length)
        {
            _seenCutKeys[_seenCutCount++] = key;
        }
    }

    internal static Basis ComputeTangentBasis(
        Vector3 eastAxis,
        Vector3 northAxis,
        Vector3 upAxis,
        float yawRad,
        float pitchRad = 0.0f,
        float rollRad = 0.0f) =>
        new Basis(eastAxis, upAxis, -northAxis)
        * Basis.FromEuler(new Vector3(rollRad, yawRad, pitchRad), EulerOrder.Yzx);

    /// <summary>
    /// Returns Y-axis Euler yaw aligning local +X along horizontal world tangent (east, north)
    /// in Godot right-handed space (+X east, +Y up, -Z north).
    /// </summary>
    internal static float ComputeTangentYaw(double tangentEast, double tangentNorth) =>
        MathF.Atan2((float)tangentNorth, (float)tangentEast);

    internal static Vector3 ToRenderPos(double eastM, double northM, double elevM, RenderOrigin origin) =>
        new((float)(eastM - origin.East), (float)elevM, (float)(origin.North - northM));

    private static MultiMeshInstance3D CreateInstanceNode(string name, MultiMesh mm, Material mat) =>
        new()
        {
            Name = name,
            Multimesh = mm,
            MaterialOverride = mat,
            CustomAabb = new Aabb(new Vector3(-80000.0f, -4000.0f, -80000.0f), new Vector3(160000.0f, 8000.0f, 160000.0f)),
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
        };

    private static StandardMaterial3D CreateMaterial(Color albedo, float roughness, float metallic) =>
        new()
        {
            AlbedoColor = albedo,
            Roughness = roughness,
            Metallic = metallic,
            VertexColorUseAsAlbedo = true,
        };

    private static ArrayMesh BuildTunnelPortalMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0.0f, PortalHeightM * 0.5f, -PortalHalfWidthM - 0.9f), new Vector3(2.2f, PortalHeightM, 1.8f));
        AddBox(st, new Vector3(0.0f, PortalHeightM * 0.5f, PortalHalfWidthM + 0.9f), new Vector3(2.2f, PortalHeightM, 1.8f));
        AddBox(st, new Vector3(0.0f, PortalHeightM + 0.9f, 0.0f), new Vector3(2.4f, 1.8f, PortalHalfWidthM * 2.0f + 3.8f));
        AddBox(st, new Vector3(-1.0f, PortalHeightM * 0.45f, 0.0f), new Vector3(0.6f, PortalHeightM * 0.9f, PortalHalfWidthM * 1.9f));
        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildCraterAndSleepersMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        st.SetSmoothGroup(uint.MaxValue);

        // Sculpted irregular 10-sided ballast crater berm + scorched blast pit sized to fit the
        // 3.6 m crown / 6.8 m embankment base (no oversized flat rectangle overhanging the grass).
        const int Sides = 10;
        const float OuterRx = 3.55f;
        const float OuterRz = 2.45f;
        const float RimRx = 2.45f;
        const float RimRz = 1.65f;
        const float PitRx = 1.55f;
        const float PitRz = 1.05f;
        const float SkirtY = -0.35f;
        const float RimY = 0.56f;
        const float PitY = 0.22f;

        Vector3[] outer = new Vector3[Sides];
        Vector3[] rim = new Vector3[Sides];
        Vector3[] pit = new Vector3[Sides];
        for (int i = 0; i < Sides; i++)
        {
            float a = i * (2.0f * MathF.PI / Sides);
            float wobble = 0.90f + 0.16f * MathF.Sin(i * 2.3f + 0.5f);
            float ca = MathF.Cos(a);
            float sa = MathF.Sin(a);
            outer[i] = new Vector3(ca * OuterRx * wobble, SkirtY, sa * OuterRz * wobble);
            rim[i] = new Vector3(ca * RimRx * wobble, RimY + 0.08f * MathF.Cos(i * 1.9f), sa * RimRz * wobble);
            pit[i] = new Vector3(ca * PitRx * wobble, PitY, sa * PitRz * wobble);
        }

        Color bermCol = new(0.29f, 0.25f, 0.20f);
        Color pitCol = new(0.11f, 0.10f, 0.09f);
        Vector3 center = new(0.0f, PitY - 0.05f, 0.0f);
        for (int i = 0; i < Sides; i++)
        {
            int next = (i + 1) % Sides;
            // Godot 4 Vulkan CW front-face winding ((c - a) x (b - a) points outward/upward).
            st.SetColor(bermCol);
            AddQuadCw(st, outer[i], outer[next], rim[next], rim[i]);
            st.SetColor(pitCol);
            AddQuadCw(st, rim[i], rim[next], pit[next], pit[i]);
            st.AddVertex(center);
            st.AddVertex(pit[i]);
            st.AddVertex(pit[next]);
        }

        // Splintered, displaced wooden sleepers tossed around the crater lip.
        st.SetColor(new Color(0.20f, 0.14f, 0.09f));
        AddOrientedBox(st, new Vector3(-2.35f, 0.58f,  0.75f), new Vector3(0.24f, 0.16f, 1.85f), yaw:  0.42f, pitch:  0.14f, roll:  0.08f);
        AddOrientedBox(st, new Vector3(-1.85f, 0.54f, -0.95f), new Vector3(0.22f, 0.15f, 1.45f), yaw: -0.55f, pitch: -0.18f, roll: -0.12f);
        AddOrientedBox(st, new Vector3( 2.25f, 0.57f, -0.65f), new Vector3(0.24f, 0.16f, 1.75f), yaw:  0.35f, pitch: -0.15f, roll:  0.10f);
        AddOrientedBox(st, new Vector3( 1.90f, 0.55f,  0.90f), new Vector3(0.22f, 0.15f, 1.35f), yaw: -0.62f, pitch:  0.20f, roll: -0.09f);
        AddOrientedBox(st, new Vector3( 0.15f, 0.50f,  1.55f), new Vector3(0.20f, 0.14f, 1.20f), yaw:  1.15f, pitch:  0.10f, roll:  0.18f);

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildTrackSegmentMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        st.SetSmoothGroup(uint.MaxValue); // flat faces: smoothed end caps show every 10 m joint

        // Flared gravel ballast embankment (6.8 m base, 3.6 m crown, 0.42 m tall, -1.20 m skirt).
        // All faces use Godot 4 Vulkan CW front-face winding ((c - a) x (b - a) points outward).
        st.SetColor(new Color(0.42f, 0.39f, 0.34f));
        const float hx = 5.05f;
        Vector3[] b =
        {
            new(-hx, -1.20f, -3.40f),
            new( hx, -1.20f, -3.40f),
            new( hx, -1.20f,  3.40f),
            new(-hx, -1.20f,  3.40f),
            new(-hx,  0.42f, -1.80f),
            new( hx,  0.42f, -1.80f),
            new( hx,  0.42f,  1.80f),
            new(-hx,  0.42f,  1.80f),
        };
        int[] bFaces =
        {
            4,5,6, 4,6,7,  // top crown (+Y)
            0,1,5, 0,5,4,  // -Z slope
            2,3,7, 2,7,6,  // +Z slope
            3,0,4, 3,4,7,  // -X end
            1,2,6, 1,6,5,  // +X end
        };
        for (int i = 0; i < bFaces.Length; i++)
        {
            st.AddVertex(b[bFaces[i]]);
        }

        // Weathered wooden sleeper cross-ties every 1.25 m (8 sleepers per 10 m segment).
        st.SetColor(new Color(0.24f, 0.16f, 0.10f));
        for (int s = 0; s < 8; s++)
        {
            float sx = -4.375f + s * 1.25f;
            AddBox(st, new Vector3(sx, 0.44f, 0.0f), new Vector3(0.28f, 0.08f, 2.90f));
        }

        // Twin steel rails at standard gauge (1.435 m spacing), railhead top at y = 0.57 m (RailheadHeightM = 0.56 m).
        st.SetColor(new Color(0.76f, 0.77f, 0.80f));
        AddBox(st, new Vector3(0.0f, 0.52f, -0.7175f), new Vector3(10.1f, 0.10f, 0.16f));
        AddBox(st, new Vector3(0.0f, 0.52f,  0.7175f), new Vector3(10.1f, 0.10f, 0.16f));

        st.GenerateNormals();
        return st.Commit();
    }

    private static ArrayMesh BuildTwistedRailsMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        // Four sheared steel rail stubs bending upward and outward from the cut ends.
        AddOrientedBox(st, new Vector3(-2.35f, 0.80f, -0.78f), new Vector3(2.5f, 0.14f, 0.14f), yaw:  0.18f, pitch:  0.22f, roll: 0.0f);
        AddOrientedBox(st, new Vector3(-2.25f, 0.72f,  0.80f), new Vector3(2.3f, 0.14f, 0.14f), yaw: -0.22f, pitch:  0.15f, roll: 0.0f);
        AddOrientedBox(st, new Vector3( 2.30f, 0.84f, -0.82f), new Vector3(2.4f, 0.14f, 0.14f), yaw: -0.24f, pitch: -0.24f, roll: 0.0f);
        AddOrientedBox(st, new Vector3( 2.20f, 0.74f,  0.76f), new Vector3(2.2f, 0.14f, 0.14f), yaw:  0.19f, pitch: -0.16f, roll: 0.0f);
        st.GenerateNormals();
        return st.Commit();
    }

    private static void AddQuadCw(SurfaceTool st, Vector3 a, Vector3 b, Vector3 c, Vector3 d)
    {
        st.AddVertex(a);
        st.AddVertex(b);
        st.AddVertex(c);
        st.AddVertex(a);
        st.AddVertex(c);
        st.AddVertex(d);
    }

    private static void AddOrientedBox(SurfaceTool st, Vector3 center, Vector3 size, float yaw, float pitch, float roll)
    {
        Basis rot = Basis.FromEuler(new Vector3(roll, yaw, pitch), EulerOrder.Yzx);
        Vector3 h = size * 0.5f;
        Vector3[] c =
        {
            center + rot * new Vector3(-h.X, -h.Y, -h.Z),
            center + rot * new Vector3( h.X, -h.Y, -h.Z),
            center + rot * new Vector3( h.X,  h.Y, -h.Z),
            center + rot * new Vector3(-h.X,  h.Y, -h.Z),
            center + rot * new Vector3(-h.X, -h.Y,  h.Z),
            center + rot * new Vector3( h.X, -h.Y,  h.Z),
            center + rot * new Vector3( h.X,  h.Y,  h.Z),
            center + rot * new Vector3(-h.X,  h.Y,  h.Z),
        };
        int[] faces =
        {
            0,1,2, 0,2,3,  5,4,7, 5,7,6,
            4,0,3, 4,3,7,  1,5,6, 1,6,2,
            3,2,6, 3,6,7,  4,5,1, 4,1,0,
        };
        for (int i = 0; i < faces.Length; i++)
        {
            st.AddVertex(c[faces[i]]);
        }
    }

    private static void AddBox(SurfaceTool st, Vector3 center, Vector3 size)
    {
        Vector3 h = size * 0.5f;
        Vector3[] c =
        {
            center + new Vector3(-h.X, -h.Y, -h.Z),
            center + new Vector3( h.X, -h.Y, -h.Z),
            center + new Vector3( h.X,  h.Y, -h.Z),
            center + new Vector3(-h.X,  h.Y, -h.Z),
            center + new Vector3(-h.X, -h.Y,  h.Z),
            center + new Vector3( h.X, -h.Y,  h.Z),
            center + new Vector3( h.X,  h.Y,  h.Z),
            center + new Vector3(-h.X,  h.Y,  h.Z),
        };
        int[] faces =
        {
            0,1,2, 0,2,3,  5,4,7, 5,7,6,
            4,0,3, 4,3,7,  1,5,6, 1,6,2,
            3,2,6, 3,6,7,  4,5,1, 4,1,0,
        };
        for (int i = 0; i < faces.Length; i++)
        {
            st.AddVertex(c[faces[i]]);
        }
    }
}
