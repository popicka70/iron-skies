using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Procedural store presentation (spec 0011 S5b goal 3, ADR-0015 / ADR-0030):
/// <list type="bullet">
/// <item>smooth multi-surface procedural PBR <see cref="ArrayMesh"/> silhouettes for all 39 WW2
/// bombs, rockets, and drop tanks via <see cref="OrdnanceMeshBuilder"/>;</item>
/// <item>persistent aircraft-mounted racks, pylons, sway braces, <c>RP-3</c> rails, <c>HVAR</c>
/// stubs, <c>WGr 21</c> tubes, and <c>R4M</c> combs on <c>_persistentRacksRoot</c> so launch
/// hardware never flies away with released projectiles;</item>
/// <item>released stores weathercock cleanly along velocity in a zero-allocation pool;</item>
/// <item>attached stores and racks hide beyond the 160 m LOD0 cutoff.</item>
/// </list>
/// </summary>
public sealed partial class StoreVisual : Node3D
{
    private const float AttachedVisibleEnd = 160.0f;

    private Node3D _attachedRoot = null!;
    private Node3D _persistentRacksRoot = null!;
    private readonly List<Node3D> _released = new();
    private readonly List<MeshInstance3D> _flares = new();
    private readonly List<StoreKind> _releasedKinds = new();
    private readonly List<StoreDefinition> _releasedDefs = new();
    private readonly List<AttachedNode> _attachedNodes = new();
    private IReadOnlyDictionary<string, StoreDefinition>? _catalogue;
    private LoadoutDefinition? _loadout;
    private string _aircraftId = "";
    private StandardMaterial3D _flareMaterial = null!;

    private readonly record struct AttachedNode(Node3D Node, int Station, int Within);

    public void Build(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition> catalogue,
        string aircraftId)
    {
        _loadout = loadout;
        _catalogue = catalogue;
        _aircraftId = aircraftId;
        _flareMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.55f, 0.15f, 0.9f),
            AlbedoTexture = SoftCircle(),
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
        BuildAttached();
        BuildPool();
    }

    private void BuildAttached()
    {
        _attachedNodes.Clear();
        _attachedRoot = new Node3D { Name = "AttachedStores" };
        AddChild(_attachedRoot);

        // Persistent external attachment hardware stays visible after stores drop (0..160 m).
        _persistentRacksRoot = OrdnanceRackBuilder.BuildPersistentRacks(_loadout, _catalogue, _aircraftId);
        ApplyAttachedVisibility(_persistentRacksRoot);
        AddChild(_persistentRacksRoot);

        if (_loadout is not null && _catalogue is not null)
        {
            for (int s = 0; s < _loadout.Stations.Length; s++)
            {
                StoreStation station = _loadout.Stations[s];
                if (OrdnanceRackBuilder.IsInternalStation(station))
                {
                    continue;
                }
                if (!_catalogue.TryGetValue(station.StoreId, out StoreDefinition? store))
                {
                    continue;
                }

                for (int n = 0; n < station.Count; n++)
                {
                    Node3D node = BuildStoreNode(store);
                    float lateral = (float)(n - (station.Count - 1) * 0.5)
                        * ((float)store.EffectiveVisualDiameterM + 0.06f);
                    node.Position = BodyToLocal(station.PositionBody) + new Vector3(lateral, 0.0f, 0.0f);
                    node.Visible = true;
                    ApplyAttachedVisibility(node);
                    _attachedRoot.AddChild(node);
                    _attachedNodes.Add(new AttachedNode(node, s, n));
                }
            }
        }

        BuildInternalAttached();
    }

    /// <summary>
    /// Hides attached store meshes whose station has been emptied. Persistent racks on
    /// <c>_persistentRacksRoot</c> intentionally remain mounted on the aircraft.
    /// </summary>
    public void SetStationRemaining(int[] stationRemaining)
    {
        for (int i = 0; i < _attachedNodes.Count; i++)
        {
            AttachedNode a = _attachedNodes[i];
            bool loaded = a.Station < stationRemaining.Length
                && a.Within < stationRemaining[a.Station];
            if (a.Node.Visible != loaded)
            {
                a.Node.Visible = loaded;
            }
        }
    }

    private static Node3D BuildStoreNode(StoreDefinition store)
    {
        // Clean projectile / tank mesh only — zero launch rails or pylons baked in!
        return new MeshInstance3D
        {
            Name = store.Id,
            Mesh = OrdnanceMeshBuilder.GetOrBuildMesh(store),
        };
    }

    private static void ApplyAttachedVisibility(Node3D node)
    {
        if (node is GeometryInstance3D selfInstance)
        {
            SetVisibilityRange(selfInstance);
        }
        foreach (Node child in node.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (child is GeometryInstance3D instance)
            {
                SetVisibilityRange(instance);
            }
        }
    }

    private static void SetVisibilityRange(GeometryInstance3D instance)
    {
        instance.VisibilityRangeBegin = 0.0f;
        instance.VisibilityRangeEnd = AttachedVisibleEnd;
        instance.VisibilityRangeBeginMargin = 20.0f;
        instance.VisibilityRangeEndMargin = 20.0f;
        instance.VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self;
    }

    private void BuildPool()
    {
        RebuildReleasedKinds();
        for (int i = 0; i < _releasedKinds.Count; i++)
        {
            Node3D node = BuildStoreNode(_releasedDefs[i]);
            node.Visible = false;
            AddChild(node);
            _released.Add(node);

            var flare = new MeshInstance3D
            {
                Mesh = new QuadMesh { Size = new Vector2(1.6f, 1.6f) },
                MaterialOverride = _flareMaterial,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
            };
            AddChild(flare);
            _flares.Add(flare);
        }
    }

    private void RebuildReleasedKinds()
    {
        _releasedKinds.Clear();
        _releasedDefs.Clear();
        if (_loadout is null || _catalogue is null)
        {
            return;
        }

        foreach (StoreStation station in _loadout.Stations)
        {
            if (!_catalogue.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                continue;
            }
            for (int n = 0; n < station.Count; n++)
            {
                _releasedKinds.Add(store.Kind);
                _releasedDefs.Add(store);
            }
        }
    }

    /// <summary>
    /// Spec 0038 L1: render time minus the latest physics tick's time (seconds). Falling
    /// stores are drawn <c>offset</c> seconds along their velocity.
    /// </summary>
    public double RenderTimeOffsetSeconds { get; set; }

    public void Update(
        AircraftSimulator sim, Transform3D aircraftTransform, RenderOrigin origin,
        double delta, int[]? stationRemaining = null)
    {
        if (_attachedRoot is not null)
        {
            _attachedRoot.GlobalTransform = aircraftTransform;
        }
        if (_persistentRacksRoot is not null)
        {
            _persistentRacksRoot.GlobalTransform = aircraftTransform;
        }
        if (_internalAttachedRoot is not null)
        {
            _internalAttachedRoot.GlobalTransform = aircraftTransform;
        }

        if (stationRemaining is not null)
        {
            SetStationRemaining(stationRemaining);
            SetInternalStationRemaining(stationRemaining);
        }

        UpdateReleasedByOrdinal(sim, origin);
    }

    private static GradientTexture2D? _softCircle;
    private static GradientTexture2D? _puff;

    public static GradientTexture2D SoftCircle()
    {
        if (_softCircle is not null)
        {
            return _softCircle;
        }
        _softCircle = new GradientTexture2D
        {
            Gradient = new Gradient
            {
                Colors = new[] { Colors.White, new Color(1.0f, 1.0f, 1.0f, 0.0f) },
                Offsets = new[] { 0.0f, 1.0f },
            },
            Width = 64,
            Height = 64,
            Fill = GradientTexture2D.FillEnum.Radial,
            FillFrom = new Vector2(0.5f, 0.5f),
            FillTo = new Vector2(0.5f, 0.0f),
        };
        return _softCircle;
    }

    public static GradientTexture2D PuffTexture()
    {
        if (_puff is not null)
        {
            return _puff;
        }
        _puff = new GradientTexture2D
        {
            Gradient = new Gradient
            {
                Colors = new[]
                {
                    new Color(1.0f, 1.0f, 1.0f, 0.80f),
                    new Color(1.0f, 1.0f, 1.0f, 0.55f),
                    new Color(1.0f, 1.0f, 1.0f, 0.0f),
                },
                Offsets = new[] { 0.0f, 0.45f, 1.0f },
            },
            Width = 64,
            Height = 64,
            Fill = GradientTexture2D.FillEnum.Radial,
            FillFrom = new Vector2(0.5f, 0.5f),
            FillTo = new Vector2(0.5f, 0.0f),
        };
        return _puff;
    }

    /// <summary>Body-frame offset (+X fwd, +Y right, +Z down) to Godot local (child of the aircraft).</summary>
    private static Vector3 BodyToLocal(Vec3 b) => new((float)b.Y, (float)-b.Z, (float)-b.X);

    private static Basis BasisLooking(Vector3 dir)
    {
        Vector3 z = -dir.Normalized();
        Vector3 x = Vector3.Up.Cross(z);
        x = x.LengthSquared() < 1e-6f ? Vector3.Right : x.Normalized();
        Vector3 y = z.Cross(x).Normalized();
        return new Basis(x, y, z);
    }
}
