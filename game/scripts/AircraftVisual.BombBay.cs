using System;
using System.Collections.Generic;
using Godot;
using CombatBombingSpec = IronSkies.FlightModel.Combat.BombingSpec;
using CombatWingCellSpec = IronSkies.FlightModel.Combat.WingCellSpec;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? BayCutaway)> _bombBayCutaways = new();
    private BombBayVisual? _bombBayVisual;
    private BombBaySpec _bombBaySpec;
    private CombatBombingSpec? _combatBombingSpec;
    private bool _supportsBombBay;
    private float _bombBayOpenFraction;
    private bool _bombBayCutawayActive;
    private Node3D? _diveBrakeRoot;
    private Node3D? _diveBrakeLeftPivot;
    private Node3D? _diveBrakeRightPivot;
    private float _diveBrakeFraction;

    public bool SupportsBombBay => _supportsBombBay;
    public float BombBayOpenFraction => _bombBayOpenFraction;

    /// <summary>
    /// Configures bomb-bay geometry/colors and optional underwing dive brakes from
    /// <c>bombing.json</c> (ADR-0030). Passing <see langword="null"/> falls back to
    /// the legacy built-in bomber table.
    /// </summary>
    public void ConfigureBombing(CombatBombingSpec? spec)
    {
        _combatBombingSpec = spec;
        if (_bombBayCutawayActive)
        {
            ApplyBombBayCutaways(false);
            _bombBayCutawayActive = false;
        }
        if (_bombBayVisual is not null)
        {
            _bombBayVisual.QueueFree();
            _bombBayVisual = null;
        }
        for (int i = 0; i < _bombBayCutaways.Count; i++)
        {
            var e = _bombBayCutaways[i];
            _bombBayCutaways[i] = (e.Node, e.Exterior, null);
        }

        if (spec?.BombBay is { HasBay: true } bay)
        {
            _bombBaySpec = ResolveGroundedBaySpec(BombBayVisual.FromCombatSpec(bay));
            _supportsBombBay = true;
        }
        else if (spec is null && BombBayVisual.TryGetSpec(_aircraftId, out BombBaySpec legacy))
        {
            _bombBaySpec = ResolveGroundedBaySpec(legacy);
            _supportsBombBay = true;
        }
        else
        {
            _supportsBombBay = false;
            _bombBaySpec = default;
        }

        if (spec?.DiveBrakes is not null)
        {
            EnsureDiveBrakesBuilt();
        }
    }

    private bool IsBombBayCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _bombBayCutaways.Count; i++)
        {
            if (_bombBayCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    private void RegisterBombBayCutaways()
    {
        _bombBayCutaways.Clear();
        if (_combatBombingSpec?.BombBay is { HasBay: true } bay)
        {
            _bombBaySpec = ResolveGroundedBaySpec(BombBayVisual.FromCombatSpec(bay));
            _supportsBombBay = true;
        }
        else if (_combatBombingSpec is null && BombBayVisual.TryGetSpec(_aircraftId, out BombBaySpec legacy))
        {
            _bombBaySpec = ResolveGroundedBaySpec(legacy);
            _supportsBombBay = true;
        }
        else
        {
            _supportsBombBay = false;
        }

        if (!_supportsBombBay || _model is null)
        {
            return;
        }

        foreach (string nodeName in new[] { "ExteriorSkin", "ExteriorStatic", "ExteriorFrame", "FuselageCenter", "FuselageRear" })
        {
            if (_model.FindChild(nodeName, true, false) is MeshInstance3D meshNode
                && meshNode.Mesh is Mesh extMesh)
            {
                _bombBayCutaways.Add((meshNode, extMesh, null));
            }
        }

        if (_combatBombingSpec?.DiveBrakes is not null)
        {
            EnsureDiveBrakesBuilt();
        }
    }

    /// <summary>
    /// Animates bomb-bay doors smoothly and lazily builds the interior bay + belly aperture
    /// cutaway when the doors first begin opening.
    /// </summary>
    public void SetBombBayOpen(bool open, double delta, bool immediate = false)
    {
        if (!_supportsBombBay || _cockpitView)
        {
            if (_bombBayVisual is not null)
            {
                _bombBayVisual.Visible = false;
            }
            return;
        }

        float transit = (float)(_combatBombingSpec?.BombBay?.TransitSeconds ?? 1.8);
        if (transit < 0.1f)
        {
            transit = 1.8f;
        }
        float target = open ? 1.0f : 0.0f;
        if (immediate)
        {
            _bombBayOpenFraction = target;
        }
        else
        {
            float step = (float)Math.Clamp(delta, 0.0, 0.1) / transit;
            _bombBayOpenFraction = _bombBayOpenFraction < target
                ? MathF.Min(target, _bombBayOpenFraction + step)
                : MathF.Max(target, _bombBayOpenFraction - step);
        }

        SetBombBayOpenFraction(_bombBayOpenFraction);
    }

    /// <summary>
    /// Directly synchronises bomb-bay door opening fraction <c>[0, 1]</c> from the simulation
    /// state (<c>AircraftSimulator.BombBay.OpenFraction</c>).
    /// </summary>
    public void SetBombBayOpenFraction(float fraction)
    {
        _bombBayOpenFraction = Mathf.Clamp(fraction, 0.0f, 1.0f);
        if (!_supportsBombBay || _cockpitView)
        {
            if (_bombBayVisual is not null)
            {
                _bombBayVisual.Visible = false;
            }
            return;
        }

        bool cutawayActive = _bombBayOpenFraction > 0.01f;
        if (cutawayActive && _bombBayVisual is null)
        {
            bool corrugated = string.Equals(_aircraftId, "ju52-3m", StringComparison.Ordinal);
            _bombBayVisual = new BombBayVisual(_bombBaySpec, corrugated);
            AddChild(_bombBayVisual);
        }

        if (cutawayActive != _bombBayCutawayActive)
        {
            ApplyBombBayCutaways(cutawayActive);
            _bombBayCutawayActive = cutawayActive;
        }

        _bombBayVisual?.SetOpenFraction(_bombBayOpenFraction);
    }

    /// <summary>
    /// Animates perforated underwing dive-brake flaps (e.g. Ju 88 A-4) from flush stowed
    /// (<c>0</c>) to nearly perpendicular (<c>1</c>, ~88° downward).
    /// </summary>
    public void SetDiveBrakeFraction(float fraction)
    {
        float f = Mathf.Clamp(fraction, 0.0f, 1.0f);
        _diveBrakeFraction = f;
        if (_diveBrakeRoot is null && f > 0.005f && _combatBombingSpec?.DiveBrakes is not null)
        {
            EnsureDiveBrakesBuilt();
        }
        if (_diveBrakeRoot is null)
        {
            return;
        }
        _diveBrakeRoot.Visible = !_cockpitView;
        // Positive X rotation (right-hand rule around starboard +X) swings aft (+Z) downward (-Y).
        float deployAngle = f * Mathf.DegToRad(88.0f);
        if (_diveBrakeLeftPivot is not null)
        {
            _diveBrakeLeftPivot.Rotation = new Vector3(deployAngle, 0.0f, 0.0f);
        }
        if (_diveBrakeRightPivot is not null)
        {
            _diveBrakeRightPivot.Rotation = new Vector3(deployAngle, 0.0f, 0.0f);
        }
    }

    public bool TryGetBombBayCameraPose(out Vector3 posLocal, out Vector3 lookLocal, out float fovDeg)
    {
        if (!_supportsBombBay)
        {
            posLocal = Vector3.Zero;
            lookLocal = Vector3.Back;
            fovDeg = 58.0f;
            return false;
        }

        posLocal = _bombBaySpec.CameraPosLocal;
        lookLocal = _bombBaySpec.CameraLookLocal;
        fovDeg = _bombBaySpec.CameraFovDeg;
        return true;
    }

    private static readonly string[] BombBayHullNodes =
    {
        "ExteriorSkin",
        "FuselageCenter",
        "FuselageRear",
        "ExteriorStatic",
    };

    private static Transform3D GetTransformRelativeTo(Node3D ancestor, Node3D descendant)
    {
        Transform3D xform = descendant.Transform;
        Node? parent = descendant.GetParent();
        while (parent is Node3D p3d && p3d != ancestor)
        {
            xform = p3d.Transform * xform;
            parent = p3d.GetParent();
        }
        return xform;
    }

    private static readonly Dictionary<(string Aircraft, float ZMin, float ZMax, float HalfWidth),
        (float MinY, float MaxY, int Hits)> s_bayHullCache = new();

    /// <summary>Lowest and highest hull vertex inside the bay footprint, and how many there are.</summary>
    private static (float MinY, float MaxY, int Hits) MeasureBayHull(Node3D model, BombBaySpec raw)
    {
        float minY = float.PositiveInfinity;
        float maxY = float.NegativeInfinity;
        int hits = 0;
        for (int n = 0; n < BombBayHullNodes.Length; n++)
        {
            if (model.FindChild(BombBayHullNodes[n], true, false) is not MeshInstance3D hull
                || hull.Mesh is not Mesh mesh)
            {
                continue;
            }

            Transform3D xform = GetTransformRelativeTo(model, hull);
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                Vector3[] verts = MeshReadback.ReadVertices(mesh, s);
                for (int i = 0; i < verts.Length; i++)
                {
                    Vector3 p = xform * verts[i];
                    if (p.Z >= raw.ZMin && p.Z <= raw.ZMax && MathF.Abs(p.X) <= raw.HalfWidth)
                    {
                        if (p.Y < minY) minY = p.Y;
                        if (p.Y > maxY) maxY = p.Y;
                        hits++;
                    }
                }
            }
        }

        return (minY, maxY, hits);
    }

    /// <summary>
    /// Grounds bay door heights against the actual GLB hull vertices when a data-authored
    /// <c>bottomY</c> diverges from the exterior skin by more than 0.15 m, preventing floating
    /// doors on bombers whose GLB origin sits differently from body CoG (including split-fuselage
    /// hulls such as Wellington where belly skin lives in <c>FuselageCenter</c>/<c>FuselageRear</c>).
    /// </summary>
    private BombBaySpec ResolveGroundedBaySpec(BombBaySpec raw)
    {
        if (_model is null)
        {
            return raw;
        }

        // Every aircraft of a type has the same hull, and reading it back from the GPU is slow.
        var key = (_aircraftId, raw.ZMin, raw.ZMax, raw.HalfWidth);
        if (!s_bayHullCache.TryGetValue(key, out (float MinY, float MaxY, int Hits) hull))
        {
            hull = MeasureBayHull(_model, raw);
            s_bayHullCache[key] = hull;
        }

        (float minY, float maxY, int hits) = hull;
        if (hits < 8 || !float.IsFinite(minY))
        {
            return raw;
        }

        float diff = minY - raw.BottomY;
        if (MathF.Abs(diff) <= 0.15f)
        {
            return raw;
        }

        float newBottom = minY + 0.02f;
        float rawHeight = MathF.Max(0.55f, raw.TopY - raw.BottomY);
        float maxAllowedTop = float.IsFinite(maxY) ? maxY - 0.10f : newBottom + rawHeight;
        float newTop = MathF.Max(newBottom + 0.55f, MathF.Min(newBottom + rawHeight, maxAllowedTop));
        float camShift = newBottom - raw.BottomY;
        return raw with
        {
            BottomY = newBottom,
            TopY = newTop,
            CameraPosLocal = raw.CameraPosLocal + new Vector3(0.0f, camShift, 0.0f),
            CameraLookLocal = raw.CameraLookLocal + new Vector3(0.0f, camShift, 0.0f),
        };
    }

    private void EnsureDiveBrakesBuilt()
    {
        if (_diveBrakeRoot is not null || _model is null)
        {
            return;
        }

        // Ground panels directly against the lower wing skin outboard of nacelles (Ju 88 / Pe-2) or gear/cannons (Ju 87).
        (float xIn, float xOut, float zHinge, float fbIn, float fbOut, float chord) = _aircraftId switch
        {
            "ju87d" => (2.25f, 3.85f, -0.35f, -0.47f, -0.24f, 0.34f),
            "d3a1" => (2.46f, 4.19f, 0.11f, -0.58f, -0.38f, 0.36f),
            "pe2" => (3.05f, 4.70f, -0.35f, -0.27f, -0.03f, 0.36f),
            _ => (3.95f, 5.60f, -0.32f, 1.11f, 1.24f, 0.42f),
        };
        float yIn = SampleWingLowerY(xIn, zHinge, fallbackY: fbIn);
        float yOut = SampleWingLowerY(xOut, zHinge, fallbackY: fbOut);
        float span = MathF.Sqrt((xOut - xIn) * (xOut - xIn) + (yOut - yIn) * (yOut - yIn));
        float dihedral = MathF.Atan2(yOut - yIn, xOut - xIn);
        float xMid = 0.5f * (xIn + xOut);
        float yMid = 0.5f * (yIn + yOut) - 0.022f;

        _diveBrakeRoot = new Node3D { Name = "DiveBrakes" };
        AddChild(_diveBrakeRoot);

        Material slatMat = OrdnanceTextureFactory.DiveBrakeMaterial;
        Material steelMat = OrdnanceTextureFactory.DarkSteel;

        (_diveBrakeLeftPivot, _) = BuildDiveBrakePanel(_diveBrakeRoot, "DiveBrakeL", -xMid, yMid, zHinge, -dihedral, span, chord, slatMat, steelMat);
        (_diveBrakeRightPivot, _) = BuildDiveBrakePanel(_diveBrakeRoot, "DiveBrakeR", xMid, yMid, zHinge, dihedral, span, chord, slatMat, steelMat);
        SetDiveBrakeFraction(_diveBrakeFraction);
    }

    private static (Node3D Pivot, Node3D Mount) BuildDiveBrakePanel(
        Node3D parent, string name, float xMid, float yMid, float zHinge,
        float dihedralZ, float span, float chord, Material slatMat, Material steelMat)
    {
        var mount = new Node3D
        {
            Name = name + "Mount",
            Position = new Vector3(xMid, yMid, zHinge),
            Rotation = new Vector3(0.0f, 0.0f, dihedralZ),
        };
        parent.AddChild(mount);

        // Twin fixed wing hinge brackets beneath the main spar.
        for (int s = -1; s <= 1; s += 2)
        {
            mount.AddChild(new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(0.045f, 0.055f, 0.075f) },
                MaterialOverride = steelMat,
                Position = new Vector3(s * span * 0.34f, 0.015f, 0.0f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });
        }

        var pivot = new Node3D { Name = name + "Pivot" };
        mount.AddChild(pivot);

        // Perforated slatted panel extending aft from the hinge line (+Z when stowed).
        pivot.AddChild(new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(span, 0.016f, chord) },
            MaterialOverride = slatMat,
            Position = new Vector3(0.0f, -0.010f, chord * 0.5f),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
        // Steel perimeter spar edge bars framing the perforated slats.
        pivot.AddChild(new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(span, 0.022f, 0.032f) },
            MaterialOverride = steelMat,
            Position = new Vector3(0.0f, -0.010f, 0.016f),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
        pivot.AddChild(new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = new Vector3(span, 0.022f, 0.028f) },
            MaterialOverride = steelMat,
            Position = new Vector3(0.0f, -0.010f, chord - 0.014f),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
        return (pivot, mount);
    }

    private float SampleWingLowerY(float absX, float targetZ, float fallbackY)
    {
        MeshInstance3D? skin = _model?.FindChild("ExteriorSkin", true, false) as MeshInstance3D
            ?? _model?.FindChild("ExteriorStatic", true, false) as MeshInstance3D;
        if (skin is null || skin.Mesh is not Mesh mesh)
        {
            return fallbackY;
        }
        Transform3D xform = _model is not null ? GetTransformRelativeTo(_model, skin) : skin.Transform;
        float minY = float.PositiveInfinity;
        for (int s = 0; s < mesh.GetSurfaceCount(); s++)
        {
            Vector3[] verts = MeshReadback.ReadVertices(mesh, s);
            for (int i = 0; i < verts.Length; i++)
            {
                Vector3 p = xform * verts[i];
                if (MathF.Abs(MathF.Abs(p.X) - absX) <= 0.25f && MathF.Abs(p.Z - targetZ) <= 0.35f)
                {
                    if (p.Y < minY) minY = p.Y;
                }
            }
        }
        return float.IsFinite(minY) ? minY : fallbackY;
    }

    private void ApplyBombBayCutaways(bool active)
    {
        CombatWingCellSpec[]? wingCells = _bombBaySpec.WingCells;
        for (int idx = 0; idx < _bombBayCutaways.Count; idx++)
        {
            var entry = _bombBayCutaways[idx];
            if (active && entry.BayCutaway is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = _model is not null
                    ? GetTransformRelativeTo(_model, entry.Node)
                    : entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        float maxAbsX = Mathf.Max(Mathf.Abs(a.X), Mathf.Max(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                        bool inZ = mid.Z >= _bombBaySpec.ZMin - 0.10f && mid.Z <= _bombBaySpec.ZMax + 0.10f;
                        bool inY = mid.Y <= _bombBaySpec.BottomY + 0.20f;
                        bool inX = Mathf.Abs(mid.X) <= _bombBaySpec.HalfWidth + 0.04f
                            && maxAbsX <= _bombBaySpec.HalfWidth + 0.24f;
                        bool drop = nodeName switch
                        {
                            "ExteriorSkin" or "ExteriorStatic" or "FuselageCenter" or "FuselageRear" =>
                                (inZ && inY && inX) || IsInsideWingCellCutaway(mid, wingCells),
                            "ExteriorFrame" => inZ && mid.Y <= _bombBaySpec.BottomY + 0.12f
                                && Mathf.Abs(mid.X) <= _bombBaySpec.HalfWidth + 0.10f,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, entry.Node.GetActiveMaterial(surface) ?? source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _bombBayCutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.BayCutaway! : entry.Exterior, active);
        }
    }

    private static bool IsInsideWingCellCutaway(Vector3 mid, CombatWingCellSpec[]? wingCells)
    {
        if (wingCells is null || wingCells.Length == 0)
        {
            return false;
        }
        for (int i = 0; i < wingCells.Length; i++)
        {
            CombatWingCellSpec wc = wingCells[i];
            if (MathF.Abs(mid.X - (float)wc.XLocal) <= (float)wc.Width * 0.55f
                && MathF.Abs(mid.Z - (float)wc.ZLocal) <= (float)wc.Length * 0.55f
                && mid.Y <= (float)wc.YLocal + 0.16f)
            {
                return true;
            }
        }
        return false;
    }
}
