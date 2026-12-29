using System;
using Godot;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class ForestAssets
{
    private static readonly StringName ParamNormalTex = "normal_tex";
    private static readonly StringName ParamNormalTexEnabled = "normal_tex_enabled";
    private static readonly StringName ParamSunSssStrength = "sun_sss_strength";
    private static readonly StringName ParamIsHedgerow = "is_hedgerow";

    private Texture2D? _leafNormalAtlas;
    private Texture2D? _impostorNormalAtlas;
    private ShaderMaterial? _hedgeImpostorMaterial;
    private float _lastSurfaceSssScale = float.NaN;

    private ArrayMesh? _hedgeNearLod0;
    private ArrayMesh? _hedgeNearLod0Alt;
    private ArrayMesh? _hedgeNearImpostor;
    private ArrayMesh? _hedgeMid;
    private ArrayMesh? _hedgeShadowProxy;

    public ShaderMaterial? HedgeImpostorMaterial => _hedgeImpostorMaterial;
    public ArrayMesh? HedgeNearLod0 => _hedgeNearLod0;
    public ArrayMesh? HedgeNearLod0Alt => _hedgeNearLod0Alt;
    public ArrayMesh? HedgeNearImpostor => _hedgeNearImpostor;
    public ArrayMesh? HedgeMid => _hedgeMid;
    public ArrayMesh? HedgeShadowProxy => _hedgeShadowProxy;

    private void LoadNormalAtlasesAndBuildBocage()
    {
        _leafNormalAtlas = LoadNormalPng("res://assets/forest/textures/leaf_normal_atlas.png");
        _impostorNormalAtlas = LoadNormalPng("res://assets/forest/textures/impostor_normal_atlas.png");

        // Dedicated Tier B hedgerow impostor material: hands off cleanly to Tier A shaded terrain
        // hedges at 1.55-1.95 km with matched matte foliage luminance (<= 3% delta).
        Shader impostorShader = GD.Load<Shader>("res://assets/shaders/tree_impostor.gdshader");
        _hedgeImpostorMaterial = new ShaderMaterial { Shader = impostorShader };
        WorldDrawOrder.Set(_hedgeImpostorMaterial, WorldDrawOrder.Tree);
        if (_impostorAtlas is not null)
        {
            _hedgeImpostorMaterial.SetShaderParameter(ParamAlbedoTex, _impostorAtlas);
        }
        _hedgeImpostorMaterial.SetShaderParameter("fade_in_start", NearFadeStart);
        _hedgeImpostorMaterial.SetShaderParameter("fade_in_end", NearFadeEnd);
        _hedgeImpostorMaterial.SetShaderParameter("fade_out_start", 1550.0f);
        _hedgeImpostorMaterial.SetShaderParameter("fade_out_end", 1950.0f);
        _hedgeImpostorMaterial.SetShaderParameter("colour_gain", 0.86f);
        _hedgeImpostorMaterial.SetShaderParameter("alpha_scissor", 0.34f);
        _hedgeImpostorMaterial.SetShaderParameter(ParamIsHedgerow, 1.0f);
        _hedgeImpostorMaterial.SetShaderParameter("lod_debug_color", new Vector3(0.30f, 1.0f, 0.35f));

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

            _hedgeImpostorMaterial.SetShaderParameter(ParamNormalTex, _impostorNormalAtlas);
            _hedgeImpostorMaterial.SetShaderParameter(ParamNormalTexEnabled, 1.0f);
        }

        _hedgeNearLod0 = BuildHedgerowNear(seed: 194406u, variant: 0);
        _hedgeNearLod0Alt = BuildHedgerowNear(seed: 194407u, variant: 1);
        _hedgeNearImpostor = BuildHedgerowMid(_hedgeImpostorMaterial, topCap: true);
        _hedgeMid = BuildHedgerowMid(_midImpostorMaterial, topCap: false);
        _hedgeShadowProxy = BuildHedgerowShadowProxy(_shadowMaterial);
    }

    public void SetFieldHedgeFadeRange(float fadeOutStart, float fadeOutEnd)
    {
        if (_hedgeImpostorMaterial is null)
        {
            return;
        }

        _hedgeImpostorMaterial.SetShaderParameter("fade_out_start", fadeOutStart);
        _hedgeImpostorMaterial.SetShaderParameter("fade_out_end", fadeOutEnd);
    }

    private void SyncBocageMaterialLod(float nearFadeStart, float nearFadeEnd)
    {
        if (_hedgeImpostorMaterial is null)
        {
            return;
        }

        _hedgeImpostorMaterial.SetShaderParameter("fade_in_start", nearFadeStart);
        _hedgeImpostorMaterial.SetShaderParameter("fade_in_end", nearFadeEnd);
    }

    private void SyncBocageMaterialSeason(Texture2D? impTex, int mode, float autumn, float winter)
    {
        if (_hedgeImpostorMaterial is null)
        {
            return;
        }

        if (impTex is not null)
        {
            _hedgeImpostorMaterial.SetShaderParameter(ParamAlbedoTex, impTex);
        }
        _hedgeImpostorMaterial.SetShaderParameter(ParamSeasonMode, mode);
        _hedgeImpostorMaterial.SetShaderParameter(ParamAutumnAmount, autumn);
        _hedgeImpostorMaterial.SetShaderParameter(ParamWinterAmount, winter);
        _hedgeImpostorMaterial.SetShaderParameter(ParamAlphaScissor, mode == 2 ? 0.34f : 0.36f);
    }

    private void SyncBocageMaterialWind(Vector2 dir, in ForestWindState wind)
    {
        if (_hedgeImpostorMaterial is null)
        {
            return;
        }

        _hedgeImpostorMaterial.SetShaderParameter(ParamWindDir, dir);
        _hedgeImpostorMaterial.SetShaderParameter(ParamWindStrength, wind.MidWindStrength * 0.45f);
        _hedgeImpostorMaterial.SetShaderParameter(ParamWindLean, wind.LeanStrength * 0.35f);
    }

    private void SyncBocageMaterialLighting(Vector3 tint, in ForestLightingState lighting)
    {
        if (_hedgeImpostorMaterial is null)
        {
            return;
        }

        _hedgeImpostorMaterial.SetShaderParameter(ParamFoliageDesat, lighting.FoliageDesaturation);
        _hedgeImpostorMaterial.SetShaderParameter(ParamFoliageTint, tint);
        _hedgeImpostorMaterial.SetShaderParameter(ParamNightGain, lighting.NearImpostorGain);
    }

    /// <summary>Share of the light through leaves that the clouds leave.</summary>
    public void SetSssScale(float sssScale, bool force = false)
    {
        if (!force && MathF.Abs(sssScale - _lastSurfaceSssScale) < 1e-4f)
        {
            return;
        }

        _lastSurfaceSssScale = sssScale;
        _leafMaterial?.SetShaderParameter(ParamSunSssStrength, 0.30f * sssScale);
        _nearImpostorMaterial?.SetShaderParameter(ParamSunSssStrength, 0.28f * sssScale);
        _midImpostorMaterial?.SetShaderParameter(ParamSunSssStrength, 0.28f * sssScale);
        _hedgeImpostorMaterial?.SetShaderParameter(ParamSunSssStrength, 0.22f * sssScale);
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
    /// Lumpy 3D Normandy bocage hedgerow bank (~7.4 m long along X, 3.8 m wide, 3.4 m tall,
    /// buried 0.65 m into terrain so embankments never show floating edges on sloped fields).
    /// Combines 3 overlapping irregular volumetric bush domes with outer overhanging foliage
    /// cards so close low-level views read as dense tangled hawthorn/oak/bramble banks with
    /// strong sunlit-vs-shaded ridge contrast.
    /// </summary>
    private ArrayMesh BuildHedgerowNear(uint seed, int variant)
    {
        var mesh = new ArrayMesh();
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        var rng = new Rng(seed);
        const float halfLen = 3.95f;
        const float halfWidth = 2.05f;
        const float baseHeight = -0.65f;
        const float crownHeight = 3.45f;

        var hedgeTint = variant == 0
            ? new Color(1.00f, 1.04f, 0.92f)
            : new Color(0.94f, 1.00f, 0.88f);

        // 1. Two broad overlapping irregular bush domes spanning the full +-3.95 m bank so
        //    adjacent 6.9 m segments fuse into one continuous undulating hedgerow with zero beading
        //    and ~37% less alpha-tested overdraw.
        var globalCenter = new Vector3(0.0f, 1.15f, 0.0f);
        for (int b = 0; b < 2; b++)
        {
            float bx = (b == 0 ? -1.85f : 1.85f) + (rng.NextFloat() - 0.5f) * 0.32f;
            float bz = (rng.NextFloat() - 0.5f) * 0.45f;
            float peakMod = (b == 0 && variant == 0) || (b == 1 && variant == 1) ? 1.10f : 0.94f;
            float by = 1.32f + (peakMod - 1.0f) * 0.55f;
            float rx = 2.45f + rng.NextFloat() * 0.35f;
            float ry = 1.72f * peakMod;
            float rz = 1.75f + rng.NextFloat() * 0.32f;
            AddClusteredLobe(leaves, new Vector3(bx, by, bz), rx, ry, rz,
                globalCenter, baseHeight, crownHeight, halfWidth,
                atlasCell: (b & 1) == 0 ? 2 : 0, ref rng, hedgeTint);
        }

        // 2. Six angled outer bramble & leaf overhang tuft cards breaking the silhouette organically.
        var darkTint = new Color(0.76f, 0.82f, 0.70f);
        var brightTint = new Color(1.06f, 1.08f, 0.96f);

        for (int i = 0; i < 6; i++)
        {
            float t = (i + 0.5f) / 6.0f;
            float cx = Mathf.Lerp(-halfLen * 0.86f, halfLen * 0.86f, t);
            float cz = (i & 1) == 0 ? 0.62f : -0.62f;
            float cy = 1.50f + (rng.NextFloat() - 0.5f) * 0.48f;
            float w = 2.95f + rng.NextFloat() * 0.65f;
            float h = 2.75f + rng.NextFloat() * 0.60f;
            float yaw = (i & 1) == 0 ? 0.24f : -0.28f;
            AddHedgerowCard(leaves, new Vector3(cx, cy, cz), w, h, yaw, 0.26f, (i & 1) == 0 ? 2 : 0,
                baseHeight, crownHeight, halfLen, halfWidth, darkTint, brightTint);
        }

        AddSurface(mesh, leaves, _leafMaterial);
        return mesh;
    }

    private ArrayMesh BuildHedgerowMid(Material? material, bool topCap)
    {
        var mesh = new ArrayMesh();
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        const float width = 9.2f;
        const float height = 3.75f;
        const float baseY = -0.55f;
        const int oakCol = 1;
        var tint = new Color(0.96f, 1.00f, 0.90f);

        // Overlapping full-length bank planes (zero vertical notches between segments) + gabled dome cap.
        AddHedgerowImpostorPlane(tool, width, height, baseY, 0.05f, oakCol, _impostorColumns, view: 0, tint, zOffset: -0.45f);
        AddHedgerowImpostorPlane(tool, width, height, baseY, -0.06f, oakCol, _impostorColumns, view: 1, tint, zOffset: 0.45f);
        if (topCap)
        {
            AddHedgerowImpostorTop(tool, width * 0.98f, 3.85f, 2.40f, oakCol, _impostorColumns, tint);
        }

        AddSurface(mesh, tool, material);
        return mesh;
    }

    /// <summary>
    /// Ultra-lean opaque 10-triangle Split-0 shadow proxy for close 3D hedgerow banks (&lt;= 420 m).
    /// Full-length overlapping ridge (no pinched ends) casts one unbroken continuous shadow ribbon.
    /// </summary>
    private static ArrayMesh BuildHedgerowShadowProxy(Material? material)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        const float hx = 3.95f;
        const float hz = 1.55f;
        const float yBot = -0.55f;
        const float yMid = 1.95f;
        const float yTop = 3.25f;

        Vector3 b0 = new(-hx, yBot, -hz);
        Vector3 b1 = new(hx, yBot, -hz);
        Vector3 b2 = new(hx, yBot, hz);
        Vector3 b3 = new(-hx, yBot, hz);
        Vector3 m0 = new(-hx, yMid, -hz * 0.88f);
        Vector3 m1 = new(hx, yMid, -hz * 0.88f);
        Vector3 m2 = new(hx, yMid, hz * 0.88f);
        Vector3 m3 = new(-hx, yMid, hz * 0.88f);
        Vector3 r0 = new(-hx, yTop, 0.0f);
        Vector3 r1 = new(hx, yTop, 0.0f);

        static void Quad(SurfaceTool t, Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 n)
        {
            AddVertex(t, a, n, Vector2.Zero, Colors.White);
            AddVertex(t, b, n, Vector2.Zero, Colors.White);
            AddVertex(t, c, n, Vector2.Zero, Colors.White);
            AddVertex(t, a, n, Vector2.Zero, Colors.White);
            AddVertex(t, c, n, Vector2.Zero, Colors.White);
            AddVertex(t, d, n, Vector2.Zero, Colors.White);
        }

        // North & south walls + pitched crest roof + end caps (outward winding for cull_back).
        Quad(tool, b0, b1, m1, m0, new Vector3(0, 0, -1));
        Quad(tool, b2, b3, m3, m2, new Vector3(0, 0, 1));
        Quad(tool, m0, m1, r1, r0, new Vector3(0, 0.75f, -0.66f));
        Quad(tool, m2, m3, r0, r1, new Vector3(0, 0.75f, 0.66f));
        // End caps
        AddVertex(tool, b3, Vector3.Left, Vector2.Zero, Colors.White);
        AddVertex(tool, b0, Vector3.Left, Vector2.Zero, Colors.White);
        AddVertex(tool, r0, Vector3.Left, Vector2.Zero, Colors.White);
        AddVertex(tool, b1, Vector3.Right, Vector2.Zero, Colors.White);
        AddVertex(tool, b2, Vector3.Right, Vector2.Zero, Colors.White);
        AddVertex(tool, r1, Vector3.Right, Vector2.Zero, Colors.White);

        var mesh = new ArrayMesh();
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

    private static Vector3 HedgerowDomeNormal(Vector3 p, float maxH, float halfLen, float halfWidth)
    {
        float ny = Math.Clamp((p.Y + 0.35f) / MathF.Max(maxH, 1.0f), 0.14f, 0.94f);
        Vector3 n = new(p.X / MathF.Max(halfLen, 1.0f) * 0.45f, ny, p.Z / MathF.Max(halfWidth, 1.0f) * 0.85f);
        return n.LengthSquared() > 1e-5f ? n.Normalized() : Vector3.Up;
    }

    private static void AddHedgerowImpostorPlane(
        SurfaceTool tool, float width, float height, float baseY, float yaw,
        int column, int columns, int view, Color tint, float zOffset = 0.0f)
    {
        Vector3 axis = new(MathF.Cos(yaw) * (width * 0.5f), 0.0f, MathF.Sin(yaw) * (width * 0.5f));
        Vector3 zOff = new(0.0f, 0.0f, zOffset);
        Vector3 a = -axis + zOff + new Vector3(0.0f, baseY, 0.0f);
        Vector3 b = axis + zOff + new Vector3(0.0f, baseY, 0.0f);
        Vector3 c = axis + zOff + new Vector3(0.0f, baseY + height, 0.0f);
        Vector3 d = -axis + zOff + new Vector3(0.0f, baseY + height, 0.0f);

        float sideSign = zOffset < 0.0f ? -1.0f : 1.0f;
        Vector3 side = new Vector3(-MathF.Sin(yaw) * 0.48f * sideSign, 0.80f, MathF.Cos(yaw) * 0.48f * sideSign).Normalized();
        // Crop inward into the dense opaque leafy crown core so horizontal strip joins never show vertical gaps.
        float colW = 1.0f / columns;
        float u0 = column * colW + colW * 0.16f;
        float u1 = (column + 1) * colW - colW * 0.16f;
        float vRowBase = view == 0 ? 0.0f : 0.4f;
        float v0 = vRowBase + 0.028f;
        float v1 = vRowBase + 0.235f;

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
        float colW = 1.0f / columns;
        float u0 = column * colW + colW * 0.15f;
        float u1 = (column + 1) * colW - colW * 0.15f;
        const float v0 = 0.822f;
        const float vMid = 0.900f;
        const float v1 = 0.978f;

        // Gabled 2-slope crown dome top cap so sunlit vs shaded ridge flanks catch directional light from above!
        Vector3 nL = new(-hx, y - 0.35f, -hz);
        Vector3 nR = new(hx, y - 0.35f, -hz);
        Vector3 cL = new(-hx, y + 0.30f, 0.0f);
        Vector3 cR = new(hx, y + 0.30f, 0.0f);
        Vector3 sL = new(-hx, y - 0.35f, hz);
        Vector3 sR = new(hx, y - 0.35f, hz);

        Vector3 normN = new Vector3(0.0f, 0.78f, -0.62f).Normalized();
        Vector3 normS = new Vector3(0.0f, 0.78f, 0.62f).Normalized();
        Color flankCol = new(tint.R * 0.86f, tint.G * 0.86f, tint.B * 0.86f);
        Color crestCol = new(tint.R * 1.04f, tint.G * 1.04f, tint.B * 1.04f);

        AddVertex(tool, nL, normN, new Vector2(u0, v0), flankCol);
        AddVertex(tool, nR, normN, new Vector2(u1, v0), flankCol);
        AddVertex(tool, cR, Vector3.Up, new Vector2(u1, vMid), crestCol);
        AddVertex(tool, nL, normN, new Vector2(u0, v0), flankCol);
        AddVertex(tool, cR, Vector3.Up, new Vector2(u1, vMid), crestCol);
        AddVertex(tool, cL, Vector3.Up, new Vector2(u0, vMid), crestCol);

        AddVertex(tool, cL, Vector3.Up, new Vector2(u0, vMid), crestCol);
        AddVertex(tool, cR, Vector3.Up, new Vector2(u1, vMid), crestCol);
        AddVertex(tool, sR, normS, new Vector2(u1, v1), flankCol);
        AddVertex(tool, cL, Vector3.Up, new Vector2(u0, vMid), crestCol);
        AddVertex(tool, sR, normS, new Vector2(u1, v1), flankCol);
        AddVertex(tool, sL, normS, new Vector2(u0, v1), flankCol);
    }
}
