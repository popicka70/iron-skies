using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Procedural store presentation (spec 0011 S5b goal 3), no new art files:
/// <list type="bullet">
/// <item>attached stores are drawn at their loadout stations as simple meshes from the
/// catalogue dimensions — bomb (cylinder body + ogive nose + fin cross), rocket (thin
/// cylinder + fins on a rail), drop tank (teardrop) — in an OD/grey nation tint;</item>
/// <item>released bombs/rockets follow their sim projectile (position + velocity) with the
/// render origin handled like <see cref="CombatVisual"/>;</item>
/// <item>a rocket shows an exhaust flare during its motor burn;</item>
/// <item>a rocket shows an exhaust flare during its motor burn.</item>
/// </list>
/// Detonation rendering now lives in the unified <see cref="DetonationFxSystem"/> (spec 0057).
/// Attached stores are hidden at LOD1/LOD2 and the impostor (visibility range 0–160 m,
/// the LOD0 range), so they never float beside a decimated model.
/// </summary>
public sealed partial class StoreVisual : Node3D
{
    private const int MaxReleased = 96;
    private const float AttachedVisibleEnd = 160.0f;

    private Node3D _attachedRoot = null!;
    private readonly List<Node3D> _released = new();
    private readonly List<MeshInstance3D> _flares = new();
    private readonly List<StoreKind> _releasedKinds = new();
    private readonly List<StoreDefinition> _releasedDefs = new();
    private IReadOnlyDictionary<string, StoreDefinition>? _catalogue;
    private LoadoutDefinition? _loadout;
    private StandardMaterial3D _bodyMaterial = null!;
    private StandardMaterial3D _bandMaterial = null!;
    private StandardMaterial3D _flareMaterial = null!;

    public void Build(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition> catalogue,
        string aircraftId)
    {
        _loadout = loadout;
        _catalogue = catalogue;
        Color tint = IsAxis(aircraftId)
            ? new Color(0.26f, 0.29f, 0.24f)
            : new Color(0.24f, 0.30f, 0.19f);
        _bodyMaterial = new StandardMaterial3D
        {
            AlbedoColor = tint,
            Roughness = 0.7f,
            Metallic = 0.15f,
        };
        // US/British GP bombs carried a yellow band near the nose; it also makes the
        // released pair readable against the terrain at the release camera range.
        _bandMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.82f, 0.66f, 0.12f),
            Roughness = 0.55f,
            Metallic = 0.10f,
        };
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

    private static bool IsAxis(string id) =>
        id.StartsWith("bf109", StringComparison.Ordinal)
        || id.StartsWith("bf110", StringComparison.Ordinal)
        || id.StartsWith("fw190", StringComparison.Ordinal)
        || id.StartsWith("me262", StringComparison.Ordinal)
        || id.StartsWith("ar234", StringComparison.Ordinal)
        || id.StartsWith("ju88", StringComparison.Ordinal)
        || id.StartsWith("he111", StringComparison.Ordinal)
        || id.StartsWith("ju52", StringComparison.Ordinal);

    // --- attached stores ------------------------------------------------------

    private void BuildAttached()
    {
        _attachedRoot = new Node3D { Name = "AttachedStores" };
        AddChild(_attachedRoot);
        if (_loadout is null)
        {
            return;
        }

        for (int s = 0; s < _loadout.Stations.Length; s++)
        {
            StoreStation station = _loadout.Stations[s];
            if (station.Internal)
            {
                // Bomb-bay stores are not drawn (no bay doors yet — stated).
                continue;
            }

            if (!_catalogue!.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                continue;
            }

            for (int n = 0; n < station.Count; n++)
            {
                Node3D node = BuildStoreNode(store);
                // Side-by-side for multi-store stations (small lateral spacing).
                float lateral = (float)(n - (station.Count - 1) * 0.5)
                    * ((float)store.DiameterM + 0.06f);
                Vector3 local = BodyToLocal(station.PositionBody)
                    + new Vector3(lateral, 0.0f, 0.0f);
                node.Position = local;
                node.Visible = true;
                ApplyAttachedVisibility(node);
                _attachedRoot.AddChild(node);
                _attachedNodes.Add(new AttachedNode(node, s, n));
            }
        }
        BuildInternalAttached();
    }

    private readonly List<AttachedNode> _attachedNodes = new();

    private readonly record struct AttachedNode(Node3D Node, int Station, int Within);

    /// <summary>
    /// Hides the attached store meshes whose station has been emptied (the released
    /// count per station is supplied by the HUD state). The LOD visibility range still
    /// hides the whole attached root at distance, so this only affects the near view.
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

    private Node3D BuildStoreNode(StoreDefinition store)
    {
        var root = new Node3D();
        float r = (float)store.DiameterM * 0.5f;
        float len = (float)store.LengthM;
        switch (store.Kind)
        {
            case StoreKind.Rocket:
                BuildRocket(root, r, len);
                break;
            case StoreKind.DropTank:
                BuildTank(root, r, len);
                break;
            default:
                BuildBomb(root, r, len);
                break;
        }

        return root;
    }

    private void BuildBomb(Node3D root, float r, float len)
    {
        float bodyLen = len * 0.68f;
        var body = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = r, BottomRadius = r, Height = bodyLen, RadialSegments = 12,
            },
            MaterialOverride = _bodyMaterial,
        };
        body.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);  // axis along local Z
        root.AddChild(body);

        // Ogive nose: a cone at the forward (-Z) end.
        var nose = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 0.0f, BottomRadius = r, Height = len * 0.32f, RadialSegments = 12,
            },
            MaterialOverride = _bodyMaterial,
        };
        nose.RotationDegrees = new Vector3(-90.0f, 0.0f, 0.0f);
        nose.Position = new Vector3(0.0f, 0.0f, -(bodyLen * 0.5f + len * 0.16f));
        root.AddChild(nose);

        // Yellow HE band just behind the nose (authentic US/UK GP marking).
        var band = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = r * 1.04f, BottomRadius = r * 1.04f,
                Height = Mathf.Max(0.06f, len * 0.07f), RadialSegments = 12,
            },
            MaterialOverride = _bandMaterial,
        };
        band.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);
        band.Position = new Vector3(0.0f, 0.0f, -bodyLen * 0.5f + len * 0.16f);
        root.AddChild(band);

        // Fin cross at the aft (+Z) end.
        float finLen = len * 0.22f;
        float finSpan = r * 2.6f;
        for (int i = 0; i < 4; i++)
        {
            var fin = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(finSpan, 0.012f, finLen) },
                MaterialOverride = _bodyMaterial,
            };
            fin.RotationDegrees = new Vector3(0.0f, 0.0f, i * 45.0f);
            fin.Position = new Vector3(0.0f, 0.0f, bodyLen * 0.5f - finLen * 0.3f);
            root.AddChild(fin);
        }
    }

    private void BuildRocket(Node3D root, float r, float len)
    {
        var body = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = r, BottomRadius = r, Height = len * 0.9f, RadialSegments = 10,
            },
            MaterialOverride = _bodyMaterial,
        };
        body.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);
        root.AddChild(body);

        var nose = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 0.0f, BottomRadius = r, Height = len * 0.12f, RadialSegments = 10,
            },
            MaterialOverride = _bodyMaterial,
        };
        nose.RotationDegrees = new Vector3(-90.0f, 0.0f, 0.0f);
        nose.Position = new Vector3(0.0f, 0.0f, -(len * 0.45f + len * 0.06f));
        root.AddChild(nose);

        // Four fins at the aft end.
        float finLen = len * 0.18f;
        float finSpan = r * 3.0f;
        for (int i = 0; i < 4; i++)
        {
            var fin = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(finSpan, 0.01f, finLen) },
                MaterialOverride = _bodyMaterial,
            };
            fin.RotationDegrees = new Vector3(0.0f, 0.0f, i * 45.0f);
            fin.Position = new Vector3(0.0f, 0.0f, len * 0.36f);
            root.AddChild(fin);
        }

        // Launch rail: a thin box under the rocket.
        var rail = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(0.05f, 0.05f, len * 0.8f) },
            MaterialOverride = _bodyMaterial,
        };
        rail.Position = new Vector3(0.0f, r + 0.03f, 0.0f);
        root.AddChild(rail);
    }

    private void BuildTank(Node3D root, float r, float len)
    {
        // Teardrop: a stretched sphere.
        var body = new MeshInstance3D
        {
            Mesh = new SphereMesh
            {
                Radius = r, Height = r * 2.0f, RadialSegments = 12, Rings = 6,
            },
            MaterialOverride = _bodyMaterial,
        };
        body.Scale = new Vector3(1.0f, 1.0f, len / (r * 2.0f));
        root.AddChild(body);

        // Pylon.
        var pylon = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(0.06f, 0.12f, len * 0.4f) },
            MaterialOverride = _bodyMaterial,
        };
        pylon.Position = new Vector3(0.0f, r + 0.06f, 0.0f);
        root.AddChild(pylon);
    }

    private static void ApplyAttachedVisibility(Node3D node)
    {
        foreach (Node child in node.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (child is GeometryInstance3D instance)
            {
                instance.VisibilityRangeBegin = 0.0f;
                instance.VisibilityRangeEnd = AttachedVisibleEnd;
                instance.VisibilityRangeBeginMargin = 20.0f;
                instance.VisibilityRangeEndMargin = 20.0f;
                instance.VisibilityRangeFadeMode =
                    GeometryInstance3D.VisibilityRangeFadeModeEnum.Self;
            }
        }
    }

    // --- released stores ------------------------------------------------------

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

    /// <summary>Builds the release-order kind and definition lists (station order).</summary>
    private void RebuildReleasedKinds()
    {
        _releasedKinds.Clear();
        _releasedDefs.Clear();
        if (_loadout is null)
        {
            return;
        }

        foreach (StoreStation station in _loadout.Stations)
        {
            StoreDefinition? store = _catalogue != null
                && _catalogue.TryGetValue(station.StoreId, out StoreDefinition? found)
                ? found
                : null;
            if (store is null)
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

    // --- per-frame update -----------------------------------------------------

    /// <summary>
    /// Spec 0038 L1: render time minus the latest physics tick's time (seconds). Falling
    /// stores are drawn <c>offset</c> seconds along their velocity (never before their release
    /// point), matching aircraft drawn at render time. 0 draws the latest tick.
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

    /// <summary>
    /// Softer puff gradient for dust/smoke: a broad core with a long soft edge, so
    /// overlapping billboards merge into a cloud instead of reading as separate discs.
    /// </summary>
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
    private static Vector3 BodyToLocal(Vec3 b) =>
        new((float)b.Y, (float)-b.Z, (float)-b.X);

    /// <summary>
    /// A basis whose local -Z (forward) points along <paramref name="dir"/> with local
    /// +Y as close to world up as possible (the released store noses along its velocity).
    /// </summary>
    private static Basis BasisLooking(Vector3 dir)
    {
        Vector3 z = -dir.Normalized();
        Vector3 x = Vector3.Up.Cross(z);
        if (x.LengthSquared() < 1e-6f)
        {
            x = Vector3.Right;
        }
        else
        {
            x = x.Normalized();
        }

        Vector3 y = z.Cross(x).Normalized();
        return new Basis(x, y, z);
    }
}