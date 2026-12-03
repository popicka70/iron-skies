using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game.World;

/// <summary>Render the water-tile neighbourhood in the same frame as the terrain.</summary>
internal sealed partial class WaterwayStreamer : Node3D
{
    private const int Radius = 2;
    private readonly Dictionary<Vector2I, MeshInstance3D> _meshes = new();
    private readonly HashSet<Vector2I> _failed = new();
    private readonly List<Vector2I> _remove = new();
    private WaterwayData _data = null!;
    private ShaderMaterial _material = null!;
    private Vector2I _focus;
    private bool _hasFocus;
    private Task<WaterwayData.Tile?>? _read;
    private Vector2I _reading;

    internal void Build(WaterwayData data)
    {
        _data = data;
        _material = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/river.gdshader") };
        _material.SetShaderParameter("bank_mesh", true);
        SetProcess(false);
    }

    internal void SetFocus(double east, double north)
    {
        Vector2I focus = WaterwayData.Key(east, north);
        if (_hasFocus && focus == _focus)
            return;
        _hasFocus = true;
        _focus = focus;
        _remove.Clear();
        foreach (Vector2I key in _meshes.Keys)
            if (!InRange(key))
                _remove.Add(key);
        foreach (Vector2I key in _remove)
        {
            _meshes[key].QueueFree();
            _meshes.Remove(key);
        }
        SetProcess(true);
    }

    private bool InRange(Vector2I key) =>
        System.Math.Abs(key.X - _focus.X) <= Radius && System.Math.Abs(key.Y - _focus.Y) <= Radius;

    public override void _Process(double delta)
    {
        if (_read is not null)
        {
            if (!_read.IsCompleted)
                return;
            WaterwayData.Tile? tile = _read.GetAwaiter().GetResult();
            _read = null;
            if (tile is null)
                _failed.Add(_reading);
            else if (InRange(_reading))
                AddTile(_reading, tile);
        }
        for (int ring = 0; ring <= Radius; ring++)
        for (int y = -ring; y <= ring; y++)
        for (int x = -ring; x <= ring; x++)
        {
            Vector2I key = _focus + new Vector2I(x, y);
            if (!_data.Contains(key) || _meshes.ContainsKey(key) || _failed.Contains(key))
                continue;
            _reading = key;
            WaterwayData data = _data;
            _read = Task.Run(() => data.Get(key));
            return;
        }
        SetProcess(false);
    }

    private void AddTile(Vector2I key, WaterwayData.Tile tile)
    {
        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = tile.Vertices;
        var normals = new Vector3[tile.Vertices.Length];
        System.Array.Fill(normals, Vector3.Up);
        arrays[(int)Mesh.ArrayType.Normal] = normals;
        arrays[(int)Mesh.ArrayType.Index] = tile.Indices;
        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        var node = new MeshInstance3D
        {
            Name = $"Water_{key.X}_{key.Y}",
            Mesh = mesh,
            Position = new Vector3(key.X * WaterwayData.TileSize, 0, -key.Y * WaterwayData.TileSize),
            MaterialOverride = _material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        node.SetInstanceShaderParameter("tile_offset", new Vector2(node.Position.X, node.Position.Z));
        AddChild(node);
        _meshes.Add(key, node);
    }
}
