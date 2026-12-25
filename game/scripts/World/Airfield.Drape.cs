using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

// The meshes that lie on the ground (runways, aprons, track). On the globe a worker bends them onto the
// ellipsoid before they are uploaded: about 11,000 vertices at 1 us each, and reading them back from the GPU
// afterwards would make the frame wait for it.
public sealed partial class Airfield
{
    private sealed record Drape(Godot.Collections.Array Arrays, Vector3[] Positions, Vector3[] Normals)
    {
        public MeshInstance3D? Instance { get; set; }
    }

    private readonly List<Drape> _drapes = new();
    private GlobeRender? _drapeGlobe;

    private void AddMesh(SurfaceTool tool, string name, Material material)
    {
        tool.GenerateNormals();
        ArrayMesh? mesh = null;
        Drape? drape = null;
        if (_drapeGlobe is null)
        {
            mesh = tool.Commit();
        }
        else
        {
            Godot.Collections.Array arrays = tool.CommitToArrays();
            drape = new Drape(
                arrays,
                arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array(),
                arrays[(int)Mesh.ArrayType.Normal].AsVector3Array());
        }

        if (mesh?.GetSurfaceCount() == 0 || drape?.Positions.Length == 0)
        {
            return;
        }

        var instance = new MeshInstance3D
        {
            Name = name,
            Mesh = mesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        };
        if (drape is not null)
        {
            drape.Instance = instance;
            _drapes.Add(drape);
        }

        AddChild(instance);
    }

    /// <summary>Projects the draped meshes on a worker, then uploads one per step.</summary>
    private IEnumerable FinishDrapes()
    {
        if (_drapeGlobe is not { } globe || _drapes.Count == 0)
        {
            yield break;
        }

        yield return ProjectDrapes(globe);
        foreach (Drape drape in _drapes)
        {
            using Godot.Collections.Array arrays = drape.Arrays;
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, drape.Positions);
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, drape.Normals);
            using var projected = new ArrayMesh();
            projected.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            drape.Instance!.Mesh = projected;
            yield return null;
        }

        _drapes.Clear();
    }

    private Task ProjectDrapes(GlobeRender globe)
    {
        double east = _placement.CenterEast;
        double north = _placement.CenterNorth;
        Drape[] drapes = _drapes.ToArray();
        return Task.Run(() =>
        {
            GlobeGeodesy.Frame anchor = globe.UnitAt(east, north).Basis;
            foreach (Drape drape in drapes)
            {
                globe.ProjectMesh(east, north, anchor, drape.Positions, drape.Normals);
            }
        });
    }
}
