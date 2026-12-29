using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private const string CockpitAuditProxyName = "CockpitAuditBackfaces";
    private List<MeshInstance3D>? _cockpitAuditProxies;

    /// <summary>
    /// Diagnostic for <c>--cockpit-audit</c>: paints every culled back face of the hull skin
    /// magenta, of other painted exterior parts green and of the cockpit interior cyan. Such a face
    /// is only visible when the pilot looks at the inside of a skin that nothing covers, that is,
    /// into an empty fuselage. The hull liner covers magenta, never green.
    /// Uses the full exterior meshes, so parts hidden or cut away in cockpit view count too.
    /// </summary>
    internal void SetCockpitAuditBackfaces(bool active)
    {
        SetHullLiner(!active && HasActiveHeroCockpit);
        if (active && _cockpitAuditProxies is null)
        {
            _cockpitAuditProxies = new List<MeshInstance3D>();
            if (_model is not null)
            {
                AddCockpitAuditProxies(_model, new Color(1.0f, 0.0f, 1.0f), AuditedSkin.Hull);
                AddCockpitAuditProxies(_model, new Color(0.0f, 1.0f, 0.0f), AuditedSkin.OtherExterior);
            }
            if (ActiveCockpitRoot is { } cockpit)
            {
                AddCockpitAuditProxies(cockpit, new Color(0.0f, 1.0f, 1.0f), AuditedSkin.Interior);
            }
        }
        if (_cockpitAuditProxies is not null)
        {
            foreach (MeshInstance3D proxy in _cockpitAuditProxies)
            {
                proxy.Visible = active;
            }
        }
    }

    private enum AuditedSkin
    {
        Hull,
        OtherExterior,
        Interior,
    }

    /// <summary>
    /// Paths of the painted exterior meshes, split by whether the hull liner covers them. Printed by
    /// the audit, so that a part nobody lines has a name.
    /// </summary>
    internal (List<string> Lined, List<string> Unlined) CockpitHullPartReport()
    {
        var lined = new List<string>();
        var unlined = new List<string>();
        if (_model is null)
        {
            return (lined, unlined);
        }
        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D { Mesh: { } mesh } part)
            {
                continue;
            }
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                Material? surfaceMat = part.GetActiveMaterial(s) ?? mesh.SurfaceGetMaterial(s);
                if (HullSkinModel.IsAirframeMaterial(surfaceMat?.ResourceName))
                {
                    bool covered = _hullLiners?.Exists(entry => entry.Hull == part) ?? false;
                    (covered ? lined : unlined).Add(_model.GetPathTo(part).ToString());
                    break;
                }
            }
        }
        return (lined, unlined);
    }

    private void AddCockpitAuditProxies(Node3D root, Color color, AuditedSkin skin)
    {
        var shader = new Shader
        {
            Code = "shader_type spatial;\n"
                + "render_mode unshaded, cull_front, shadows_disabled, fog_disabled;\n"
                + "uniform vec3 tint;\n"
                // Behind paint in the same plane, like the liner: a two-faced sheet is not a gap.
                + "void vertex() { POSITION = PROJECTION_MATRIX * vec4((MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz * 1.005, 1.0); }\n"
                + "void fragment() { ALBEDO = tint; }\n",
        };
        var paint = new ShaderMaterial { Shader = shader };
        paint.SetShaderParameter("tint", new Vector3(color.R, color.G, color.B));

        foreach (Node node in root.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D source || source.Mesh is null || source.MaterialOverride is not null
                || source.CastShadow == GeometryInstance3D.ShadowCastingSetting.ShadowsOnly
                || (skin == AuditedSkin.OtherExterior && !source.IsVisibleInTree()))
            {
                continue;
            }

            Mesh mesh = skin == AuditedSkin.Interior ? source.Mesh : FullExteriorMesh(source);
            ArrayMesh? culled = null;
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                Material? overrideMat = source.GetSurfaceOverrideMaterialCount() > s
                    ? source.GetSurfaceOverrideMaterial(s)
                    : null;
                Material? activeMat = overrideMat ?? mesh.SurfaceGetMaterial(s);
                bool isUpgradedAirframe = activeMat is ShaderMaterial sm
                    && ReferenceEquals(sm.Shader, s_exteriorPbrShader)
                    && HullSkinModel.IsAirframeMaterial(sm.ResourceName);
                bool isPlainBackCulled = overrideMat is not ShaderMaterial
                    && mesh.SurfaceGetMaterial(s) is BaseMaterial3D baseMat
                    && baseMat.CullMode == BaseMaterial3D.CullModeEnum.Back
                    && baseMat.Transparency == BaseMaterial3D.TransparencyEnum.Disabled;
                if ((!isUpgradedAirframe && !isPlainBackCulled)
                    || (skin != AuditedSkin.Interior
                        && (!HullSkinModel.IsAirframeMaterial(activeMat?.ResourceName)
                            || IsHullSkin(source, mesh, s) != (skin == AuditedSkin.Hull))))
                {
                    continue;
                }

                culled ??= new ArrayMesh();
                var arrays = new Godot.Collections.Array();
                arrays.Resize((int)Mesh.ArrayType.Max);
                var all = mesh.SurfaceGetArrays(s);
                arrays[(int)Mesh.ArrayType.Vertex] = all[(int)Mesh.ArrayType.Vertex];
                arrays[(int)Mesh.ArrayType.Index] = all[(int)Mesh.ArrayType.Index];
                culled.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            }

            if (culled is null)
            {
                continue;
            }

            // Child of the visual, not of the source: a hidden hull section must still count.
            Transform3D xform = TransformBelow(source, this);
            var proxy = new MeshInstance3D
            {
                Name = CockpitAuditProxyName,
                Mesh = culled,
                MaterialOverride = paint,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Transform = xform,
            };
            AddChild(proxy);
            _cockpitAuditProxies!.Add(proxy);
        }
    }

    /// <summary>The uncut exterior mesh of a node whose mesh is swapped in cockpit view.</summary>
    private Mesh FullExteriorMesh(MeshInstance3D node)
    {
        if (node == _twinSkin && _twinExteriorSkin is not null)
        {
            return _twinExteriorSkin;
        }
        foreach (var cutaways in new[]
                 {
                     _he111Cutaways, _c47Cutaways, _b17gCutaways, _b24jCutaways,
                     _lancasterCutaways, _halifaxCutaways, _ju52Cutaways,
                 })
        {
            foreach (var entry in cutaways)
            {
                if (entry.Node == node)
                {
                    return entry.Exterior;
                }
            }
        }
        return node.Mesh;
    }
}
