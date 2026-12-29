using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private bool IsHe111Cutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _he111Cutaways.Count; i++)
        {
            if (_he111Cutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for He 111 H-16 stepless Bugkanzel exterior glazing, framing,
    /// and flight-deck placeholder hardware. Leaves chase/external views and all other aircraft untouched.</summary>
    private void SetHe111Cutaways(bool active)
    {
        for (int idx = 0; idx < _he111Cutaways.Count; idx++)
        {
            var entry = _he111Cutaways[idx];
            if (active && entry.Cockpit is null)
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
                        float span = Mathf.Max(Mathf.Abs(a.X), Mathf.Max(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                        bool drop = nodeName switch
                        {
                            "ExteriorGlass" => mid.Z <= -0.68f,
                            "ExteriorFrame" => mid.Z >= -4.34f && mid.Z <= -0.68f,
                            "ExteriorCockpitDark" => mid.Z <= -0.65f,
                            "ExteriorLeather" => mid.Z <= -0.65f,
                            "ExteriorExhaustBore" => mid.Z <= -0.65f && span < 1.20f,
                            "ExteriorMetalHub" => mid.Z <= -0.65f && span < 1.20f,
                            "ExteriorMetalStrut" => mid.Z >= -4.15f && mid.Z <= -0.65f && span < 1.20f,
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
                _he111Cutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

    private bool IsC47Cutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _c47Cutaways.Count; i++)
        {
            if (_c47Cutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Douglas C-47A Skytrain flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y >= 3.85 / Godot Z <= -3.85). Leaves all aft cabin
    /// windows, astrodome, cargo door, chase/external views, and all other aircraft 100% untouched.</summary>
    private void SetC47Cutaways(bool active)
    {
        for (int idx = 0; idx < _c47Cutaways.Count; idx++)
        {
            var entry = _c47Cutaways[idx];
            if (active && entry.Cockpit is null)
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
                        bool drop = nodeName switch
                        {
                            "ExteriorGlass" => mid.Z <= -3.85f,
                            "ExteriorFrame" => mid.Z <= -3.85f,
                            "ExteriorCockpitDark" => mid.Z <= -3.85f,
                            "ExteriorDark" => mid.Z <= -3.85f && mid.Y >= 1.00f,
                            "ExteriorMetalHub" => mid.Z <= -3.85f && mid.Y >= 0.45f,
                            "ExteriorMetalStrut" => mid.Z <= -3.85f && mid.Y >= 0.45f,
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
                _c47Cutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

    private bool IsB17gCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _b17gCutaways.Count; i++)
        {
            if (_b17gCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Boeing B-17G Flying Fortress flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y in [1.80, 3.60] / Godot Z in [-3.60, -1.80], |X| <= 1.16).
    /// Leaves the blown bombardier nose/Norden bombsight, all 4 Wright Cyclone engine nacelles/hubs/pushrods,
    /// chin/dorsal/ball/waist/tail turrets, cabin windows, chase/external views, and all other aircraft 100% untouched.</summary>
    private void SetB17gCutaways(bool active)
    {
        for (int idx = 0; idx < _b17gCutaways.Count; idx++)
        {
            var entry = _b17gCutaways[idx];
            if (active && entry.Cockpit is null)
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
                        bool inDeckBand = mid.Z >= -3.60f && mid.Z <= -1.80f && Mathf.Abs(mid.X) <= 1.16f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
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
                _b17gCutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

    private bool IsB24jCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _b24jCutaways.Count; i++)
        {
            if (_b24jCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Consolidated B-24J Liberator flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y in [2.62, 4.36] / Godot Z in [-4.36, -2.62], |X| <= 1.15,
    /// Blender Z / Godot Y >= 0.45). Leaves the Emerson nose turret, Martin dorsal turret, ball/waist/tail turrets,
    /// all 4 Pratt & Whitney R-1830-65 Twin Wasps, nose wheel well, chase/external views, and all other aircraft
    /// 100% untouched.</summary>
    private void SetB24jCutaways(bool active)
    {
        for (int idx = 0; idx < _b24jCutaways.Count; idx++)
        {
            var entry = _b24jCutaways[idx];
            if (active && entry.Cockpit is null)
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
                        bool inDeckBand = mid.Z >= -4.36f && mid.Z <= -2.62f && Mathf.Abs(mid.X) <= 1.15f && mid.Y >= 0.45f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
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
                _b24jCutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

    private bool IsLancasterCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _lancasterCutaways.Count; i++)
        {
            if (_lancasterCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Avro Lancaster B Mk I flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y in [1.24, 4.95] / Godot Z in [-4.95, -1.24],
    /// |X| <= 1.05, Blender Z / Godot Y >= 0.72). Leaves the FN.5 nose turret, bomb-aimer nose blister,
    /// astrodome, H2S radome, FN.50 dorsal turret, FN.20 tail turret, fuselage side windows, all 4 Merlin
    /// engines/props, chase/external views, and all other aircraft 100% untouched.</summary>
    private void SetLancasterCutaways(bool active)
    {
        for (int idx = 0; idx < _lancasterCutaways.Count; idx++)
        {
            var entry = _lancasterCutaways[idx];
            if (active && entry.Cockpit is null)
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
                        bool inDeckBand = mid.Z >= -4.95f && mid.Z <= -1.24f && Mathf.Abs(mid.X) <= 1.05f && mid.Y >= 0.72f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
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
                _lancasterCutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

    private bool IsHalifaxCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _halifaxCutaways.Count; i++)
        {
            if (_halifaxCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Handley Page Halifax B Mk III flight-deck exterior glazing,
    /// framing, and flight-deck placeholder hardware (Blender Y in [3.52, 5.15] / Godot Z in [-5.15, -3.52],
    /// |X| <= 0.86, Blender Z / Godot Y >= 0.44, excluding the aft astrodome above Z = 1.30 for Y <= 3.76).
    /// Leaves the frameless Perspex nose, astrodome, H2S Mk III radome, Boulton Paul dorsal &amp; tail turrets,
    /// fuselage windows, all 4 Bristol Hercules radials/props, chase/external views, and all other aircraft
    /// 100% untouched.</summary>
    private void SetHalifaxCutaways(bool active)
    {
        for (int idx = 0; idx < _halifaxCutaways.Count; idx++)
        {
            var entry = _halifaxCutaways[idx];
            if (active && entry.Cockpit is null)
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
                        bool inDeckBand = mid.Z >= -5.15f && mid.Z <= -3.52f
                            && Mathf.Abs(mid.X) <= 0.86f && mid.Y >= 0.44f
                            && (mid.Z <= -3.76f || mid.Y <= 1.30f);
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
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
                _halifaxCutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

    private bool IsJu52Cutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _ju52Cutaways.Count; i++)
        {
            if (_ju52Cutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Junkers Ju 52/3m stepped flight-deck exterior glazing,
    /// framing, and flight-deck placeholder hardware (Blender Y in [1.55, 2.92] / Godot Z in [-2.92, -1.55],
    /// |X| <= 0.78, Blender Z / Godot Y in [0.54, 1.72], with ExteriorDark capped at Y <= 1.56 so roof aerials
    /// remain intact). Leaves the nose BMW 132A-3 radial engine &amp; cowling, wing radials, cabin windows,
    /// cargo/crew doors, dorsal B-Stand MG 15 gunner ring &amp; windscreen, chase/external views, and all other
    /// aircraft 100% untouched.</summary>
    private void SetJu52Cutaways(bool active)
    {
        for (int idx = 0; idx < _ju52Cutaways.Count; idx++)
        {
            var entry = _ju52Cutaways[idx];
            if (active && entry.Cockpit is null)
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
                        bool inDeckBand = mid.Z >= -2.92f && mid.Z <= -1.55f
                            && Mathf.Abs(mid.X) <= 0.78f
                            && mid.Y >= 0.54f && mid.Y <= 1.72f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorOpticalGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => mid.Y <= 1.56f,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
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
                _ju52Cutaways[idx] = entry;
            }
            SwapMeshPreservingOverrides(entry.Node, active ? entry.Cockpit! : entry.Exterior, active);
        }
    }

}
