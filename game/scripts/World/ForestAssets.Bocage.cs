using System;
using Godot;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class ForestAssets
{
    private static readonly StringName ParamNormalTex = "normal_tex";
    private static readonly StringName ParamNormalTexEnabled = "normal_tex_enabled";
    private static readonly StringName ParamSunSssStrength = "sun_sss_strength";
    private static readonly StringName ParamWeatherWetness = "weather_wetness";
    private static readonly StringName ParamWeatherSnow = "weather_snow";

    private Texture2D? _leafNormalAtlas;
    private Texture2D? _impostorNormalAtlas;
    private float _lastSurfaceWetness = float.NaN;
    private float _lastSurfaceSnow = float.NaN;
    private float _lastSurfaceSssScale = float.NaN;

    private ArrayMesh? _hedgeNearLod0;
    private ArrayMesh? _hedgeNearImpostor;
    private ArrayMesh? _hedgeMid;

    public ArrayMesh? HedgeNearLod0 => _hedgeNearLod0;
    public ArrayMesh? HedgeNearImpostor => _hedgeNearImpostor;
    public ArrayMesh? HedgeMid => _hedgeMid;

    private void LoadNormalAtlasesAndBuildBocage()
    {
        _leafNormalAtlas = LoadNormalPng("res://assets/forest/textures/leaf_normal_atlas.png");
        _impostorNormalAtlas = LoadNormalPng("res://assets/forest/textures/impostor_normal_atlas.png");

        if (_leafMaterial is not null && _leafNormalAtlas is not null)
        {
            _leafMaterial.SetShaderParameter(ParamNormalTex, _leafNormalAtlas);
            _leafMaterial.SetShaderParameter(ParamNormalTexEnabled, 1.0f);
        }

        if (_impostorNormalAtlas is not null)
        {
            if (_nearImpostorMaterial is not null)
            {
                _nearImpostorMaterial.SetShaderParameter(ParamNormalTex, _impostorNormalAtlas);
                _nearImpostorMaterial.SetShaderParameter(ParamNormalTexEnabled, 1.0f);
            }

            if (_midImpostorMaterial is not null)
            {
                _midImpostorMaterial.SetShaderParameter(ParamNormalTex, _impostorNormalAtlas);
                _midImpostorMaterial.SetShaderParameter(ParamNormalTexEnabled, 1.0f);
            }
        }

        _hedgeNearLod0 = BuildHedgerowNear();
        _hedgeNearImpostor = BuildHedgerowMid(_nearImpostorMaterial, topCap: true);
        _hedgeMid = BuildHedgerowMid(_midImpostorMaterial, topCap: false);
    }

    public void SetSurfaceWeather(float wetness, float snow, float sssScale, bool force = false)
    {
        if (!force
            && MathF.Abs(wetness - _lastSurfaceWetness) < 1e-4f
            && MathF.Abs(snow - _lastSurfaceSnow) < 1e-4f
            && MathF.Abs(sssScale - _lastSurfaceSssScale) < 1e-4f)
        {
            return;
        }

        _lastSurfaceWetness = wetness;
        _lastSurfaceSnow = snow;
        _lastSurfaceSssScale = sssScale;

        float nearSss = 0.28f * sssScale;
        float midSss = 0.26f * sssScale;
        if (_leafMaterial is not null)
        {
            _leafMaterial.SetShaderParameter(ParamWeatherWetness, wetness);
            _leafMaterial.SetShaderParameter(ParamWeatherSnow, snow);
            _leafMaterial.SetShaderParameter(ParamSunSssStrength, nearSss);
        }

        if (_nearImpostorMaterial is not null)
        {
            _nearImpostorMaterial.SetShaderParameter(ParamWeatherWetness, wetness);
            _nearImpostorMaterial.SetShaderParameter(ParamWeatherSnow, snow);
            _nearImpostorMaterial.SetShaderParameter(ParamSunSssStrength, midSss);
        }

        if (_midImpostorMaterial is not null)
        {
            _midImpostorMaterial.SetShaderParameter(ParamWeatherWetness, wetness);
            _midImpostorMaterial.SetShaderParameter(ParamWeatherSnow, snow);
            _midImpostorMaterial.SetShaderParameter(ParamSunSssStrength, midSss);
        }
    }

    private static Texture2D? LoadNormalPng(string path)
    {
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        byte[] bytes = FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            return null;
        }

        var image = new Image();
        Error error = image.LoadPngFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushWarning($"Forest normal texture decode failed ({error}): {path}");
            return null;
        }

        // Do not run FixAlphaEdges on RGB normal/thickness atlases.
        image.GenerateMipmaps();
        return ImageTexture.CreateFromImage(image);
    }

    /// <summary>
    /// Low Normandy bocage hedgerow bank (~6.8 m long along X, 3.4 m wide, 3.2 m tall,
    /// buried 0.45 m into ground so embankments never expose gaps on sloped verges).
    /// Uses oak/beech broadleaf foliage cells (cells 0..3) and outward dome normals.
    /// </summary>
    private ArrayMesh BuildHedgerowNear()
    {
        var mesh = new ArrayMesh();
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        var rng = new Rng(194406u);
        const float halfLen = 3.4f;
        const float halfWidth = 1.65f;
        const float baseHeight = -0.45f;
        const float crownHeight = 3.25f;
        const float centreY = 1.35f;

        // Core dense leafy cards running slightly oblique along hedgerow axis + cross ribs.
        var darkTint = new Color(0.68f, 0.72f, 0.64f);
        var midTint = new Color(0.84f, 0.87f, 0.78f);
        var brightTint = new Color(0.96f, 0.98f, 0.90f);

        for (int i = 0; i < 6; i++)
        {
            float t = (i + 0.5f) / 6.0f;
            float cx = Mathf.Lerp(-halfLen * 0.72f, halfLen * 0.72f, t);
            float cz = (rng.NextFloat() - 0.5f) * 0.75f;
            float cy = centreY + (rng.NextFloat() - 0.5f) * 0.35f;
            float w = 2.65f + rng.NextFloat() * 0.65f;
            float h = 2.55f + rng.NextFloat() * 0.55f;
            float yaw = (i & 1) == 0 ? 0.25f : -0.30f;
            int cell = (i & 1) == 0 ? 0 : 2;
            AddHedgerowCard(leaves, new Vector3(cx, cy, cz), w, h, yaw, 0.18f, cell,
                baseHeight, crownHeight, halfLen, halfWidth, darkTint, midTint);

            float crossYaw = MathF.PI * 0.5f + (rng.NextFloat() - 0.5f) * 0.45f;
            AddHedgerowCard(leaves, new Vector3(cx, cy + 0.15f, cz), w * 0.92f, h * 0.94f,
                crossYaw, 0.22f, (i & 1) == 0 ? 1 : 3,
                baseHeight, crownHeight, halfLen, halfWidth, midTint, brightTint);
        }

        // Low horizontal top dome cap cards so steeper dive angles see rounded hedge volume.
        for (int j = 0; j < 2; j++)
        {
            float cx = j == 0 ? -1.45f : 1.45f;
            AddHedgerowTopCap(leaves, new Vector3(cx, 2.35f, 0.0f), 3.3f, 2.7f,
                j == 0 ? 0 : 2, brightTint);
        }

        AddSurface(mesh, leaves, _leafMaterial);
        return mesh;
    }

    private ArrayMesh BuildHedgerowMid(Material? material, bool topCap)
    {
        var mesh = new ArrayMesh();
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        const float width = 6.8f;
        const float height = 3.5f;
        const float baseY = -0.35f;
        const int oakCol = 0;
        var tint = new Color(0.84f, 0.87f, 0.80f);

        // Two crossed low billboard planes along and slightly oblique to hedge axis (views 0 & 1 of oak).
        AddHedgerowImpostorPlane(tool, width, height, baseY, 0.08f, oakCol, _impostorColumns, view: 0, tint);
        AddHedgerowImpostorPlane(tool, width * 0.72f, height, baseY, 1.38f, oakCol, _impostorColumns, view: 1, tint);
        if (topCap)
        {
            AddHedgerowImpostorTop(tool, width * 0.85f, 3.3f, 2.15f, oakCol, _impostorColumns, tint);
        }

        AddSurface(mesh, tool, material);
        return mesh;
    }

    private static void AddHedgerowCard(
        SurfaceTool tool, Vector3 center, float width, float height,
        float yaw, float tilt, int cell, float baseY, float maxH,
        float halfLen, float halfWidth, Color lowCol, Color hiCol)
    {
        float cy = MathF.Cos(yaw);
        float sy = MathF.Sin(yaw);
        Vector3 right = new(cy, 0.0f, sy);
        Vector3 up = new(-sy * MathF.Sin(tilt), MathF.Cos(tilt), cy * MathF.Sin(tilt));
        Vector3 hw = right * (width * 0.5f);
        Vector3 hh = up * (height * 0.5f);

        Vector3 a = center - hw - hh;
        Vector3 b = center + hw - hh;
        Vector3 c = center + hw + hh;
        Vector3 d = center - hw + hh;
        a.Y = MathF.Max(a.Y, baseY);
        b.Y = MathF.Max(b.Y, baseY);

        Vector3 nA = HedgerowDomeNormal(a, maxH, halfLen, halfWidth);
        Vector3 nB = HedgerowDomeNormal(b, maxH, halfLen, halfWidth);
        Vector3 nC = HedgerowDomeNormal(c, maxH, halfLen, halfWidth);
        Vector3 nD = HedgerowDomeNormal(d, maxH, halfLen, halfWidth);

        const float pad = 0.015f;
        int col = cell & 3;
        int row = (cell >> 2) & 3;
        float u0 = col * 0.25f + pad * 0.25f;
        float u1 = (col + 1) * 0.25f - pad * 0.25f;
        float v0 = row * 0.25f + pad * 0.25f;
        float v1 = (row + 1) * 0.25f - pad * 0.25f;

        AddVertex(tool, a, nA, new Vector2(u0, v1), lowCol);
        AddVertex(tool, b, nB, new Vector2(u1, v1), lowCol);
        AddVertex(tool, c, nC, new Vector2(u1, v0), hiCol);
        AddVertex(tool, a, nA, new Vector2(u0, v1), lowCol);
        AddVertex(tool, c, nC, new Vector2(u1, v0), hiCol);
        AddVertex(tool, d, nD, new Vector2(u0, v0), hiCol);
    }

    private static void AddHedgerowTopCap(
        SurfaceTool tool, Vector3 center, float len, float wid, int cell, Color col)
    {
        float hx = len * 0.5f;
        float hz = wid * 0.5f;
        Vector3 a = center + new Vector3(-hx, 0.0f, -hz);
        Vector3 b = center + new Vector3(hx, 0.0f, -hz);
        Vector3 c = center + new Vector3(hx, 0.0f, hz);
        Vector3 d = center + new Vector3(-hx, 0.0f, hz);
        Vector3 nA = new Vector3(-0.35f, 0.92f, -0.18f).Normalized();
        Vector3 nB = new Vector3(0.35f, 0.92f, -0.18f).Normalized();
        Vector3 nC = new Vector3(0.35f, 0.92f, 0.18f).Normalized();
        Vector3 nD = new Vector3(-0.35f, 0.92f, 0.18f).Normalized();

        const float pad = 0.015f;
        int ux = cell & 3;
        int uy = (cell >> 2) & 3;
        float u0 = ux * 0.25f + pad * 0.25f;
        float u1 = (ux + 1) * 0.25f - pad * 0.25f;
        float v0 = uy * 0.25f + pad * 0.25f;
        float v1 = (uy + 1) * 0.25f - pad * 0.25f;

        AddVertex(tool, a, nA, new Vector2(u0, v0), col);
        AddVertex(tool, b, nB, new Vector2(u1, v0), col);
        AddVertex(tool, c, nC, new Vector2(u1, v1), col);
        AddVertex(tool, a, nA, new Vector2(u0, v0), col);
        AddVertex(tool, c, nC, new Vector2(u1, v1), col);
        AddVertex(tool, d, nD, new Vector2(u0, v1), col);
    }

    private static Vector3 HedgerowDomeNormal(Vector3 p, float maxH, float halfLen, float halfWidth)
    {
        float ny = Math.Clamp((p.Y + 0.3f) / MathF.Max(maxH, 1.0f), 0.12f, 0.95f);
        Vector3 n = new(p.X / MathF.Max(halfLen, 1.0f) * 0.55f, ny, p.Z / MathF.Max(halfWidth, 1.0f) * 0.72f);
        return n.LengthSquared() > 1e-5f ? n.Normalized() : Vector3.Up;
    }

    private static void AddHedgerowImpostorPlane(
        SurfaceTool tool, float width, float height, float baseY, float yaw,
        int column, int columns, int view, Color tint)
    {
        Vector3 axis = new(MathF.Cos(yaw) * (width * 0.5f), 0.0f, MathF.Sin(yaw) * (width * 0.5f));
        Vector3 a = -axis + new Vector3(0.0f, baseY, 0.0f);
        Vector3 b = axis + new Vector3(0.0f, baseY, 0.0f);
        Vector3 c = axis + new Vector3(0.0f, baseY + height, 0.0f);
        Vector3 d = -axis + new Vector3(0.0f, baseY + height, 0.0f);

        Vector3 side = new Vector3(-MathF.Sin(yaw) * 0.35f, 0.78f, MathF.Cos(yaw) * 0.35f).Normalized();
        float u0 = column / (float)columns + 0.004f;
        float u1 = (column + 1) / (float)columns - 0.004f;
        // Crop off the bare trunk portion (bottom 35% of tree impostor cell -> map crown cleanly)
        float vRowBase = view == 0 ? 0.0f : 0.4f;
        float v0 = vRowBase + 0.015f;
        float v1 = vRowBase + 0.255f;

        Color lo = new(tint.R * 0.72f, tint.G * 0.72f, tint.B * 0.72f);
        AddVertex(tool, a, side, new Vector2(u0, v1), lo);
        AddVertex(tool, b, side, new Vector2(u1, v1), lo);
        AddVertex(tool, c, Vector3.Up, new Vector2(u1, v0), tint);
        AddVertex(tool, a, side, new Vector2(u0, v1), lo);
        AddVertex(tool, c, Vector3.Up, new Vector2(u1, v0), tint);
        AddVertex(tool, d, Vector3.Up, new Vector2(u0, v0), tint);
    }

    private static void AddHedgerowImpostorTop(
        SurfaceTool tool, float len, float wid, float y, int column, int columns, Color tint)
    {
        float hx = len * 0.5f;
        float hz = wid * 0.5f;
        Vector3 a = new(-hx, y, -hz);
        Vector3 b = new(hx, y, -hz);
        Vector3 c = new(hx, y, hz);
        Vector3 d = new(-hx, y, hz);
        float u0 = column / (float)columns + 0.004f;
        float u1 = (column + 1) / (float)columns - 0.004f;
        const float v0 = 0.805f;
        const float v1 = 0.995f;

        AddVertex(tool, a, Vector3.Up, new Vector2(u0, v0), tint);
        AddVertex(tool, b, Vector3.Up, new Vector2(u1, v0), tint);
        AddVertex(tool, c, Vector3.Up, new Vector2(u1, v1), tint);
        AddVertex(tool, a, Vector3.Up, new Vector2(u0, v0), tint);
        AddVertex(tool, c, Vector3.Up, new Vector2(u1, v1), tint);
        AddVertex(tool, d, Vector3.Up, new Vector2(u0, v1), tint);
    }
}
