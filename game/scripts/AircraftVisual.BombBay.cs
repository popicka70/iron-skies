using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? BayCutaway)> _bombBayCutaways = new();
    private BombBayVisual? _bombBayVisual;
    private BombBaySpec _bombBaySpec;
    private bool _supportsBombBay;
    private float _bombBayOpenFraction;
    private bool _bombBayCutawayActive;

    public bool SupportsBombBay => _supportsBombBay;
    public float BombBayOpenFraction => _bombBayOpenFraction;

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
        _supportsBombBay = BombBayVisual.TryGetSpec(_aircraftId, out _bombBaySpec);
        if (!_supportsBombBay || _model is null)
        {
            return;
        }

        foreach (string nodeName in new[] { "ExteriorSkin", "ExteriorFrame" })
        {
            if (_model.FindChild(nodeName, true, false) is MeshInstance3D meshNode
                && meshNode.Mesh is Mesh extMesh)
            {
                _bombBayCutaways.Add((meshNode, extMesh, null));
            }
        }
    }

    /// <summary>
    /// Animates the heavy-bomber bomb bay doors and lazily builds the interior bay
    /// + belly aperture cutaway when the doors first begin opening.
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

        float target = open ? 1.0f : 0.0f;
        if (immediate)
        {
            _bombBayOpenFraction = target;
        }
        else
        {
            float step = (float)Math.Clamp(delta, 0.0, 0.1) / 1.8f;
            _bombBayOpenFraction = _bombBayOpenFraction < target
                ? MathF.Min(target, _bombBayOpenFraction + step)
                : MathF.Max(target, _bombBayOpenFraction - step);
        }

        bool cutawayActive = _bombBayOpenFraction > 0.01f;
        if (cutawayActive && _bombBayVisual is null)
        {
            _bombBayVisual = new BombBayVisual(_bombBaySpec);
            AddChild(_bombBayVisual);
        }

        if (cutawayActive != _bombBayCutawayActive)
        {
            ApplyBombBayCutaways(cutawayActive);
            _bombBayCutawayActive = cutawayActive;
        }

        _bombBayVisual?.SetOpenFraction(_bombBayOpenFraction);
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

    private void ApplyBombBayCutaways(bool active)
    {
        for (int idx = 0; idx < _bombBayCutaways.Count; idx++)
        {
            var entry = _bombBayCutaways[idx];
            if (active && entry.BayCutaway is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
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
                            "ExteriorSkin" => inZ && inY && inX,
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
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _bombBayCutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.BayCutaway : entry.Exterior;
        }
    }
}
