using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace IronSkies.Game.World;

/// <summary>One procedural tree species (spec 0017).</summary>
public sealed class ForestSpecies
{
    public string Id { get; set; } = "";
    public string Leaf { get; set; } = "broadleaf";
    public float Height { get; set; } = 24.0f;
    public float CrownWidth { get; set; } = 10.0f;
    public float TrunkRadius { get; set; } = 0.35f;
    public float TrunkFraction { get; set; } = 0.4f;
    public int Tiers { get; set; } = 4;
    public int Cards { get; set; } = 8;
    public int AtlasCell { get; set; }
    public float[] Palette { get; set; } = Array.Empty<float>();
}

/// <summary>
/// Procedural near meshes and mid impostor billboards for the six forest species
/// (spec 0017). Geometry and the leaf/impostor atlases are original in-house work
/// (CC BY 4.0); no third-party asset is involved. The near mesh has a trunk
/// surface and an alpha-tested leaf-card surface; the mid mesh is a pair of
/// crossed quads sampling the two-view impostor atlas.
/// </summary>
public sealed class ForestAssets
{
    public const int SpeciesCount = 6;

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private sealed class SpeciesFile
    {
        public ForestSpecies[] Species { get; set; } = Array.Empty<ForestSpecies>();
    }

    private readonly List<ForestSpecies> _species = new();
    private Texture2D? _leafAtlas;
    private Texture2D? _impostorAtlas;
    private ShaderMaterial? _leafMaterial;
    private ShaderMaterial? _impostorMaterial;
    private ArrayMesh?[] _nearLod0 = Array.Empty<ArrayMesh?>();
    private ArrayMesh?[] _nearLod1 = Array.Empty<ArrayMesh?>();
    private ArrayMesh?[] _mid = Array.Empty<ArrayMesh?>();

    public IReadOnlyList<ForestSpecies> Species => _species;
    public ShaderMaterial? LeafMaterial => _leafMaterial;
    public ShaderMaterial? ImpostorMaterial => _impostorMaterial;

    public ArrayMesh? NearLod0(int species) =>
        species >= 0 && species < _nearLod0.Length ? _nearLod0[species] : null;

    public ArrayMesh? NearLod1(int species) =>
        species >= 0 && species < _nearLod1.Length ? _nearLod1[species] : null;

    public ArrayMesh? Mid(int species) =>
        species >= 0 && species < _mid.Length ? _mid[species] : null;

    public bool Load()
    {
        try
        {
            string json = FileAccess.GetFileAsString("res://assets/forest/species.json");
            SpeciesFile? file = JsonSerializer.Deserialize<SpeciesFile>(json, JsonOptions);
            if (file is null || file.Species.Length < SpeciesCount)
            {
                GD.PushError("Forest: species.json is incomplete");
                return false;
            }

            _species.Clear();
            _species.AddRange(file.Species);
            _leafAtlas = LoadPng("res://assets/forest/textures/leaf_atlas.png");
            _impostorAtlas = LoadPng("res://assets/forest/textures/impostor_atlas.png");
            if (_leafAtlas is null || _impostorAtlas is null)
            {
                return false;
            }

            Shader treeShader = GD.Load<Shader>("res://assets/shaders/tree.gdshader");
            Shader impostorShader =
                GD.Load<Shader>("res://assets/shaders/tree_impostor.gdshader");
            _leafMaterial = new ShaderMaterial { Shader = treeShader };
            _leafMaterial.SetShaderParameter("albedo_tex", _leafAtlas);
            _impostorMaterial = new ShaderMaterial { Shader = impostorShader };
            _impostorMaterial.SetShaderParameter("albedo_tex", _impostorAtlas);

            _nearLod0 = new ArrayMesh?[SpeciesCount];
            _nearLod1 = new ArrayMesh?[SpeciesCount];
            _mid = new ArrayMesh?[SpeciesCount];
            for (int i = 0; i < SpeciesCount; i++)
            {
                _nearLod0[i] = BuildNear(_species[i], i, lowDetail: false);
                _nearLod1[i] = BuildNear(_species[i], i, lowDetail: true);
                _mid[i] = BuildMid(_species[i], i);
                if (_nearLod0[i] is not null && _nearLod0[i]!.GetSurfaceCount() > 1)
                {
                    _nearLod0[i]!.SurfaceSetMaterial(1, _leafMaterial);
                }

                if (_nearLod1[i] is not null && _nearLod1[i]!.GetSurfaceCount() > 1)
                {
                    _nearLod1[i]!.SurfaceSetMaterial(1, _leafMaterial);
                }

                if (_mid[i] is not null)
                {
                    _mid[i]!.SurfaceSetMaterial(0, _impostorMaterial);
                }
            }

            return true;
        }
        catch (Exception error)
        {
            GD.PushError($"Forest assets failed: {error.Message}");
            return false;
        }
    }

    private static Texture2D? LoadPng(string path)
    {
        byte[] bytes = FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            GD.PushError($"Forest texture missing: {path}");
            return null;
        }

        var image = new Image();
        Error error = image.LoadPngFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushError($"Forest texture decode failed ({error}): {path}");
            return null;
        }

        image.FixAlphaEdges();
        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }

    private static ArrayMesh BuildNear(ForestSpecies species, int speciesIndex,
        bool lowDetail)
    {
        var trunk = new SurfaceTool();
        trunk.Begin(Mesh.PrimitiveType.Triangles);
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        var random = new Rng(0x9E3779B9u * (uint)(speciesIndex + 1)
            ^ (lowDetail ? 0x51ED270Bu : 0x85EBCA6Bu));
        int cardCount = lowDetail ? Math.Max(4, species.Cards / 3)
            : Math.Max(5, species.Cards * 2 / 3);
        int tiers = lowDetail ? Math.Max(2, species.Tiers / 2) : species.Tiers;
        int sides = lowDetail ? 5 : 7;
        float trunkHeight = species.Height * species.TrunkFraction;
        float trunkRadius = species.TrunkRadius * (lowDetail ? 1.25f : 1.0f);

        AddTaperedCylinder(trunk, new Vector3(0, 0, 0),
            new Vector3(0, trunkHeight, 0), trunkRadius, trunkRadius * 0.55f, sides);
        int branches = lowDetail ? 2 : (species.Leaf == "needle" ? 3 : 5);
        for (int branch = 0; branch < branches; branch++)
        {
            float t = 0.45f + 0.5f * (branch + 0.5f) / branches;
            float angle = random.NextFloat() * Mathf.Tau;
            float length = species.CrownWidth * (0.32f + 0.12f * random.NextFloat());
            var start = new Vector3(0, trunkHeight * t, 0);
            var end = start + new Vector3(
                Mathf.Cos(angle) * length,
                species.Height * (0.10f + 0.08f * random.NextFloat()),
                Mathf.Sin(angle) * length);
            AddTaperedCylinder(trunk, start, end,
                trunkRadius * 0.34f, trunkRadius * 0.16f, lowDetail ? 3 : 4);
        }

        int baseCell = species.AtlasCell;
        for (int tier = 0; tier < tiers; tier++)
        {
            float t = (tier + 0.55f) / tiers;
            float y = trunkHeight + (species.Height - trunkHeight) * t;
            float crownRadius = species.CrownWidth * 0.5f
                * (0.55f + 0.55f * (1.0f - t));
            if (species.Leaf == "needle")
            {
                crownRadius *= 0.72f;
            }

            for (int card = 0; card < cardCount; card++)
            {
                float angle = Mathf.Tau * (card + 0.35f * random.NextFloat()) / cardCount
                    + tier * 0.8f;
                float radius = crownRadius * (0.35f + 0.55f * random.NextFloat());
                var centre = new Vector3(
                    Mathf.Cos(angle) * radius,
                    y + (random.NextFloat() - 0.5f) * species.Height * 0.06f,
                    Mathf.Sin(angle) * radius);
                float size = species.CrownWidth * (0.38f + 0.18f * random.NextFloat());
                if (lowDetail)
                {
                    size *= 1.35f;
                }

                // Broadleaf cards lie mostly flat (normal up); conifer cards tilt
                // down around the crown so the silhouette is a cone.
                Vector3 normal;
                if (species.Leaf == "needle")
                {
                    normal = new Vector3(
                        Mathf.Cos(angle) * 0.55f, 0.82f,
                        Mathf.Sin(angle) * 0.55f).Normalized();
                }
                else
                {
                    normal = new Vector3(
                        (random.NextFloat() - 0.5f) * 0.5f, 1.0f,
                        (random.NextFloat() - 0.5f) * 0.5f).Normalized();
                }

                int cell = baseCell + random.NextInt(0, 4);
                AddLeafCard(leaves, centre, normal, size, size * 0.82f, cell,
                    0.82f + 0.30f * random.NextFloat());
            }
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, trunk, NearTrunkMaterial());
        AddSurface(mesh, leaves, null);
        return mesh;
    }

    private static ArrayMesh BuildMid(ForestSpecies species, int speciesIndex)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        float height = species.Height;
        float width = Mathf.Max(species.CrownWidth * 1.05f, height * 0.42f);
        AddImpostorQuad(tool, new Vector3(0, 0, 0), new Vector3(1, 0, 0),
            new Vector3(0, height, 0), width, speciesIndex, view: 0);
        AddImpostorQuad(tool, new Vector3(0, 0, 0), new Vector3(0, 0, 1),
            new Vector3(0, height, 0), width, speciesIndex, view: 1);
        var mesh = new ArrayMesh();
        AddSurface(mesh, tool, null);
        return mesh;
    }

    private static void AddSurface(ArrayMesh mesh, SurfaceTool tool, Material? material)
    {
        tool.Index();
        ArrayMesh part = tool.Commit();
        if (part.GetSurfaceCount() == 0)
        {
            return;
        }

        Godot.Collections.Array arrays = part.SurfaceGetArrays(0);
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        mesh.SurfaceSetMaterial(mesh.GetSurfaceCount() - 1, material);
    }

    private static StandardMaterial3D? _trunkMaterial;

    private static Material NearTrunkMaterial() =>
        _trunkMaterial ??= new StandardMaterial3D
        {
            AlbedoColor = new Color(0.29f, 0.22f, 0.15f),
            Roughness = 0.96f,
            MetallicSpecular = 0.08f,
        };

    private static void AddTaperedCylinder(
        SurfaceTool tool, Vector3 start, Vector3 end,
        float startRadius, float endRadius, int sides)
    {
        Vector3 axis = (end - start).Normalized();
        Vector3 helper = Mathf.Abs(axis.Y) > 0.92f
            ? Vector3.Right : Vector3.Up;
        Vector3 right = axis.Cross(helper).Normalized();
        Vector3 forward = right.Cross(axis).Normalized();
        for (int side = 0; side < sides; side++)
        {
            float a0 = Mathf.Tau * side / sides;
            float a1 = Mathf.Tau * (side + 1) / sides;
            Vector3 n0 = right * Mathf.Cos(a0) + forward * Mathf.Sin(a0);
            Vector3 n1 = right * Mathf.Cos(a1) + forward * Mathf.Sin(a1);
            Vector3 s0 = start + n0 * startRadius;
            Vector3 s1 = start + n1 * startRadius;
            Vector3 e0 = end + n0 * endRadius;
            Vector3 e1 = end + n1 * endRadius;
            AddVertex(tool, s0, n0, new Vector2(0, 1), Colors.White);
            AddVertex(tool, e0, n0, new Vector2(0, 0), Colors.White);
            AddVertex(tool, e1, n1, new Vector2(1, 0), Colors.White);
            AddVertex(tool, s0, n0, new Vector2(0, 1), Colors.White);
            AddVertex(tool, e1, n1, new Vector2(1, 0), Colors.White);
            AddVertex(tool, s1, n1, new Vector2(1, 1), Colors.White);
        }
    }

    private static void AddLeafCard(
        SurfaceTool tool, Vector3 centre, Vector3 normal,
        float width, float height, int atlasCell, float shade)
    {
        Vector3 helper = Mathf.Abs(normal.Y) > 0.92f ? Vector3.Right : Vector3.Up;
        Vector3 right = normal.Cross(helper).Normalized();
        Vector3 up = right.Cross(normal).Normalized();
        int column = atlasCell % 4;
        int row = atlasCell / 4;
        const float inset = 0.008f;
        float u0 = column * 0.25f + inset;
        float u1 = (column + 1) * 0.25f - inset;
        float v0 = row * 0.25f + inset;
        float v1 = (row + 1) * 0.25f - inset;
        var colour = new Color(shade, shade, shade);
        Vector3 a = centre - right * width * 0.5f - up * height * 0.5f;
        Vector3 b = centre + right * width * 0.5f - up * height * 0.5f;
        Vector3 c = centre + right * width * 0.5f + up * height * 0.5f;
        Vector3 d = centre - right * width * 0.5f + up * height * 0.5f;
        AddVertex(tool, a, normal, new Vector2(u0, v1), colour);
        AddVertex(tool, b, normal, new Vector2(u1, v1), colour);
        AddVertex(tool, c, normal, new Vector2(u1, v0), colour);
        AddVertex(tool, a, normal, new Vector2(u0, v1), colour);
        AddVertex(tool, c, normal, new Vector2(u1, v0), colour);
        AddVertex(tool, d, normal, new Vector2(u0, v0), colour);
    }

    private static void AddImpostorQuad(
        SurfaceTool tool, Vector3 baseCentre, Vector3 rightAxis,
        Vector3 upAxis, float width, int speciesIndex, int view)
    {
        Vector3 right = rightAxis * (width * 0.5f);
        Vector3 up = upAxis;
        float u0 = speciesIndex / (float)SpeciesCount;
        float u1 = (speciesIndex + 1) / (float)SpeciesCount;
        float v0 = view * 0.5f;
        float v1 = (view + 1) * 0.5f;
        Vector3 a = baseCentre - right;
        Vector3 b = baseCentre + right;
        Vector3 c = baseCentre + right + up;
        Vector3 d = baseCentre - right + up;
        Vector3 normal = rightAxis.Cross(Vector3.Up).Normalized();
        AddVertex(tool, a, normal, new Vector2(u0, v1), Colors.White);
        AddVertex(tool, b, normal, new Vector2(u1, v1), Colors.White);
        AddVertex(tool, c, normal, new Vector2(u1, v0), Colors.White);
        AddVertex(tool, a, normal, new Vector2(u0, v1), Colors.White);
        AddVertex(tool, c, normal, new Vector2(u1, v0), Colors.White);
        AddVertex(tool, d, normal, new Vector2(u0, v0), Colors.White);
    }

    private static void AddVertex(
        SurfaceTool tool, Vector3 position, Vector3 normal, Vector2 uv, Color colour)
    {
        tool.SetNormal(normal);
        tool.SetUV(uv);
        tool.SetColor(colour);
        tool.AddVertex(position);
    }

    private struct Rng
    {
        private uint _state;

        public Rng(uint seed)
        {
            _state = seed == 0 ? 0x9E3779B9u : seed;
        }

        public uint Next()
        {
            _state ^= _state << 13;
            _state ^= _state >> 17;
            _state ^= _state << 5;
            return _state;
        }

        public float NextFloat() => (Next() & 0xFFFFFF) / 16777216.0f;

        public int NextInt(int min, int maxExclusive) =>
            min + (int)(Next() % (uint)(maxExclusive - min));
    }
}
