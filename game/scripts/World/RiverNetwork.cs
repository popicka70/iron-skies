using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Builds river ribbon meshes from the shared river data. The terrain has already been
/// carved along the same lines, so the water sits a little above the channel bottom and
/// the depth test keeps the banks in front naturally. UV carries the local width and
/// flow speed, UV2 the downstream velocity (spec 0014 shading pass).
/// </summary>
public sealed partial class RiverNetwork : Node3D
{
    internal GlobeRender? Globe { get; init; }

    public void Build(ITerrainSource map, RiverData data, Material? material = null)
    {
        if (data.Lines.Count == 0)
        {
            return;
        }

        ITerrainSource uncarved = map;
        while (true)
        {
            if (uncarved is CarvedTerrain carved)
            {
                uncarved = carved.UncarvedBase;
                continue;
            }

            if (uncarved is MountainPatchManager patches)
            {
                uncarved = patches.BaseSource;
                continue;
            }

            break;
        }

        Func<double, double, double> sampleHeight = uncarved is GeodeticTerrain geo
            ? (e, n) => geo.HeightAt(e, n, GeodeticTerrain.Coarse, includeInset30: false)
            : map.HeightAt;

        var vertices = new List<Vector3>();
        var normals = new List<Vector3>();
        var uvs = new List<Vector2>();
        var uvs2 = new List<Vector2>();
        var indices = new List<int>();
        int lines = 0;

        foreach (RiverData.Line river in data.Lines)
        {
            if (river.Points.Length < 2)
            {
                continue;
            }

            float halfWidth = Mathf.Max(2.0f, river.Width * 0.5f);
            for (int i = 0; i < river.Points.Length - 1; i++)
            {
                Vector2 p0 = river.Points[i];
                Vector2 p1 = river.Points[i + 1];
                double de = p1.X - p0.X;
                double dn = p1.Y - p0.Y;
                double length = Math.Sqrt(de * de + dn * dn);
                if (length < 1.0)
                {
                    continue;
                }

                double centerE = (p0.X + p1.X) * 0.5;
                double centerN = (p0.Y + p1.Y) * 0.5;
                if (Airfield.IsInClearZone(centerE, centerN, 40.0))
                {
                    continue;
                }

                double ue = de / length;
                double un = dn / length;
                double pe = -un;
                double pn = ue;
                var flow = new Vector2((float)ue, (float)-un);
                float width = (float)river.Width;
                if (data.Waterways is { } waterways)
                {
                    foreach ((double start, double end) in waterways.LegacyIntervals(
                        p0.X, p0.Y, de, dn))
                        AddSegment(start, end);
                }
                else
                {
                    AddSegment(0, 1);
                }

                void AddSegment(double start, double end)
                {
                    double t = (start + end) / 2;
                    double height = sampleHeight(p0.X + t * de, p0.Y + t * dn);
                    if (!double.IsFinite(height))
                        return;
                    float y = (float)height + 1.2f;
                    Vector3 a = Edge(start, y, 1), b = Edge(start, y, -1);
                    Vector3 c = Edge(end, y, 1), d = Edge(end, y, -1);
                    if (data.Waterways?.ClipLegacyRibbon(a, b, c, d, AddClipped) == true)
                        return;
                    int baseIndex = vertices.Count;
                    Add(a);
                    Add(b);
                    Add(c);
                    Add(d);
                    indices.Add(baseIndex);
                    indices.Add(baseIndex + 1);
                    indices.Add(baseIndex + 2);
                    indices.Add(baseIndex + 1);
                    indices.Add(baseIndex + 3);
                    indices.Add(baseIndex + 2);
                }

                Vector3 Edge(double t, float y, int side)
                {
                    double e = p0.X + t * de, n = p0.Y + t * dn;
                    return new Vector3((float)(e + side * pe * halfWidth), y,
                        (float)-(n + side * pn * halfWidth));
                }

                void Add(Vector3 position) =>
                    AddVertex(vertices, normals, uvs, uvs2, position, width, flow);

                void AddClipped(Vector3 a, Vector3 b, Vector3 c)
                {
                    indices.Add(vertices.Count);
                    indices.Add(vertices.Count + 1);
                    indices.Add(vertices.Count + 2);
                    Add(a);
                    Add(b);
                    Add(c);
                }
            }

            lines++;
        }

        if (vertices.Count == 0)
        {
            return;
        }

        if (Globe is { } globe)
        {
            BuildGlobeMeshes(globe, material, vertices, normals, uvs, uvs2, indices);
            GD.Print($"Rivers: {lines} lines, {indices.Count / 3} reprojected legacy ribbon triangles");
            return;
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = vertices.ToArray();
        arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV] = uvs.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV2] = uvs2.ToArray();
        arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);

        if (material is null)
        {
            material = new ShaderMaterial
            {
                Shader = GD.Load<Shader>("res://assets/shaders/river.gdshader"),
            };
        }
        AddChild(new MeshInstance3D
        {
            Name = "RiverSurfaces",
            Mesh = mesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 4_000_000.0f,
        });
        GD.Print($"Rivers: {lines} lines, {indices.Count / 3} legacy ribbon triangles");
    }

    private void BuildGlobeMeshes(GlobeRender globe, Material? material, List<Vector3> vertices,
        List<Vector3> normals, List<Vector2> uv, List<Vector2> flow, List<int> indices)
    {
        const int tileSize = 32000;
        var tiles = new Dictionary<Vector2I, List<int>>();
        for (int i = 0; i < indices.Count; i += 3)
        {
            Vector3 p = vertices[indices[i]];
            var key = new Vector2I(Mathf.FloorToInt(p.X / tileSize), Mathf.FloorToInt(-p.Z / tileSize));
            if (!tiles.TryGetValue(key, out var tile))
                tiles.Add(key, tile = new List<int>());
            tile.Add(indices[i]);
            tile.Add(indices[i + 1]);
            tile.Add(indices[i + 2]);
        }

        if (material is null)
        {
            var shader = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/river.gdshader") };
            shader.SetShaderParameter("globe_source", true);
            material = shader;
        }
        foreach ((Vector2I key, List<int> tile) in tiles)
        {
            double east = key.X * tileSize, north = key.Y * tileSize;
            var positions = new Vector3[tile.Count];
            var localNormals = new Vector3[tile.Count];
            var localUv = new Vector2[tile.Count];
            var localFlow = new Vector2[tile.Count];
            var grid = new float[tile.Count * 3];
            for (int i = 0; i < tile.Count; i++)
            {
                int j = tile[i];
                Vector3 p = vertices[j];
                positions[i] = new Vector3((float)(p.X - east), p.Y, (float)(p.Z + north));
                localNormals[i] = normals[j];
                localUv[i] = uv[j];
                localFlow[i] = flow[j];
                grid[i * 3] = p.X;
                grid[i * 3 + 1] = p.Z;
            }
            globe.ProjectMesh(east, north, globe.UnitAt(east, north).Basis, positions, localNormals);

            using var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = positions;
            arrays[(int)Mesh.ArrayType.Normal] = localNormals;
            arrays[(int)Mesh.ArrayType.TexUV] = localUv;
            arrays[(int)Mesh.ArrayType.TexUV2] = localFlow;
            arrays[(int)Mesh.ArrayType.Custom1] = grid;
            var mesh = new ArrayMesh();
            var format = (Mesh.ArrayFormat)((ulong)Mesh.ArrayCustomFormat.RgbFloat
                << (int)Mesh.ArrayFormat.FormatCustom1Shift);
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, flags: format);
            var node = new MeshInstance3D
            {
                Name = $"River_{key.X}_{key.Y}", Mesh = mesh, MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            };
            AddChild(node);
            globe.Place(node, east, north, exactMesh: true);
        }
    }

    private static void AddVertex(
        List<Vector3> vertices, List<Vector3> normals, List<Vector2> uvs,
        List<Vector2> uvs2, Vector3 vertex, float width, Vector2 flow)
    {
        vertices.Add(vertex);
        normals.Add(Vector3.Up);
        uvs.Add(new Vector2(width, 0.85f));
        uvs2.Add(flow * 0.85f);
    }
}
