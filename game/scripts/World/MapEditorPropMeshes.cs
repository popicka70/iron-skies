using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Procedural single-material meshes and terrain-conforming ground decal mesh builders
/// for the M4 in-engine map editor (ADR-0015, zero external textures).
/// Reuses <see cref="AirfieldPropMeshes"/> for airfield prop archetypes and adds
/// matching-material <see cref="EditorPlaceableKind.TreeCluster"/> and
/// <see cref="EditorPlaceableKind.Barricade"/> procedural geometry.
/// </summary>
internal static class MapEditorPropMeshes
{
    private static ArrayMesh? _treeClusterMesh;
    private static ArrayMesh? _barricadeMesh;
    private static ShaderMaterial? _groundPatchMaterial;

    internal static ShaderMaterial PropMaterial => AirfieldPropMeshes.SharedMaterial;

    internal static ShaderMaterial GroundPatchMaterial => _groundPatchMaterial ??= new ShaderMaterial
    {
        Shader = GD.Load<Shader>("res://assets/shaders/editor_ground_patch.gdshader"),
        RenderPriority = 1,
    };

    internal static ArrayMesh GetPropMesh(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.EpenRevetment, AirfieldSurfaceType.SommerfeldTrack),
        EditorPlaceableKind.FuelDrums => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.FuelDrumStack, AirfieldSurfaceType.SommerfeldTrack),
        EditorPlaceableKind.Bowser => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.RefuelBowserCart, AirfieldSurfaceType.SommerfeldTrack),
        EditorPlaceableKind.SandbagPit => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.SandbagAaPit, AirfieldSurfaceType.SommerfeldTrack),
        EditorPlaceableKind.CrateStack => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.ApronSupportCluster, AirfieldSurfaceType.SommerfeldTrack),
        EditorPlaceableKind.MarkerPost => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.PerimeterMarker, AirfieldSurfaceType.SommerfeldTrack),
        EditorPlaceableKind.TreeCluster => _treeClusterMesh ??= BuildTreeCluster(),
        EditorPlaceableKind.Barricade => _barricadeMesh ??= BuildBarricade(),
        EditorPlaceableKind.RafJHangar => AirfieldPropMeshes.GetRafJHangarMesh(),
        EditorPlaceableKind.CasemateBunker => AirfieldPropMeshes.GetCasemateBunkerMesh(),
        EditorPlaceableKind.FrenchHouse => AirfieldPropMeshes.GetFrenchHouseMesh(),
        EditorPlaceableKind.Flak88 => AirfieldPropMeshes.GetFlak88Mesh(),
        _ => AirfieldPropMeshes.GetMesh(
            AirfieldPropKind.PerimeterMarker, AirfieldSurfaceType.SommerfeldTrack),
    };

    internal static float VisibilityRangeEndFor(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.RafJHangar => 8000.0f,
        EditorPlaceableKind.Revetment => 5200.0f,
        EditorPlaceableKind.FrenchHouse => 4800.0f,
        EditorPlaceableKind.CasemateBunker => 3800.0f,
        _ => 3200.0f,
    };

    /// <summary>
    /// Builds one batched terrain-conforming <see cref="ArrayMesh"/> covering all
    /// painted ground patches in <paramref name="model"/>. Vertices are placed in
    /// world ENU/Godot space (<c>east</c>, <c>visualGroundY + lift</c>, <c>-north</c>)
    /// so parenting under <c>WorldRoot</c> inherits floating-origin rebasing for free.
    /// </summary>
    internal static ArrayMesh? BuildGroundPatchesMesh(
        MapEditorModel model,
        Func<double, double, double> visualGroundHeightAt,
        GlobeRender? globe)
    {
        int count = model.GroundPatchCount;
        if (count == 0)
        {
            return null;
        }

        const int GridSegs = 8;
        const float SurfaceLiftMeters = 0.06f;
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        var gridPos = new Vector3[(GridSegs + 1) * (GridSegs + 1)];
        var gridNrm = new Vector3[(GridSegs + 1) * (GridSegs + 1)];
        var gridUv = new Vector2[(GridSegs + 1) * (GridSegs + 1)];

        for (int p = 0; p < count; p++)
        {
            MapEditorGroundPatch patch = model.GetGroundPatch(p);
            double r = patch.RadiusMeters;
            float seed = ((patch.Id * 2654435761UL) & 0xFFFFUL) / 65535.0f;
            var metaColor = new Color(seed, (float)r, 0.0f, 1.0f);
            var metaUv2 = new Vector2((float)patch.BrushKind, (float)patch.Opacity);

            for (int iz = 0; iz <= GridSegs; iz++)
            {
                float vz = -1.0f + 2.0f * (iz / (float)GridSegs);
                double north = patch.NorthMeters - vz * r;
                for (int ix = 0; ix <= GridSegs; ix++)
                {
                    float ux = -1.0f + 2.0f * (ix / (float)GridSegs);
                    double east = patch.EastMeters + ux * r;
                    double h = visualGroundHeightAt(east, north) + SurfaceLiftMeters;
                    int idx = iz * (GridSegs + 1) + ix;

                    if (globe is not null)
                    {
                        gridPos[idx] = globe.Position(new IronSkies.FlightModel.Math.Vec3(east, north, h));
                        gridNrm[idx] = globe.Orientation(
                            new IronSkies.FlightModel.Math.Vec3(east, north, h), Basis.Identity).Y;
                    }
                    else
                    {
                        gridPos[idx] = new Vector3((float)east, (float)h, (float)-north);
                        gridNrm[idx] = Vector3.Up;
                    }

                    gridUv[idx] = new Vector2(ux, vz);
                }
            }

            for (int iz = 0; iz < GridSegs; iz++)
            {
                for (int ix = 0; ix < GridSegs; ix++)
                {
                    int i00 = iz * (GridSegs + 1) + ix;
                    int i10 = i00 + 1;
                    int i01 = i00 + (GridSegs + 1);
                    int i11 = i01 + 1;

                    // Upward CW winding viewed from +Y: (i00, i10, i11) and (i00, i11, i01)
                    EmitGroundVertex(tool, gridPos[i00], gridNrm[i00], gridUv[i00], metaUv2, metaColor);
                    EmitGroundVertex(tool, gridPos[i10], gridNrm[i10], gridUv[i10], metaUv2, metaColor);
                    EmitGroundVertex(tool, gridPos[i11], gridNrm[i11], gridUv[i11], metaUv2, metaColor);

                    EmitGroundVertex(tool, gridPos[i00], gridNrm[i00], gridUv[i00], metaUv2, metaColor);
                    EmitGroundVertex(tool, gridPos[i11], gridNrm[i11], gridUv[i11], metaUv2, metaColor);
                    EmitGroundVertex(tool, gridPos[i01], gridNrm[i01], gridUv[i01], metaUv2, metaColor);
                }
            }
        }

        return tool.Commit();
    }

    internal static ArrayMesh BuildRingMesh(float radiusMeters, float tubeHalfWidthMeters = 0.28f, int segments = 48)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        float inner = MathF.Max(0.2f, radiusMeters - tubeHalfWidthMeters);
        float outer = radiusMeters + tubeHalfWidthMeters;

        for (int i = 0; i < segments; i++)
        {
            float a0 = MathF.Tau * i / segments;
            float a1 = MathF.Tau * (i + 1) / segments;
            float c0 = MathF.Cos(a0), s0 = MathF.Sin(a0);
            float c1 = MathF.Cos(a1), s1 = MathF.Sin(a1);

            var pIn0 = new Vector3(c0 * inner, 0.0f, s0 * inner);
            var pOut0 = new Vector3(c0 * outer, 0.0f, s0 * outer);
            var pOut1 = new Vector3(c1 * outer, 0.0f, s1 * outer);
            var pIn1 = new Vector3(c1 * inner, 0.0f, s1 * inner);

            tool.SetNormal(Vector3.Up);
            tool.AddVertex(pIn0);
            tool.SetNormal(Vector3.Up);
            tool.AddVertex(pOut0);
            tool.SetNormal(Vector3.Up);
            tool.AddVertex(pOut1);

            tool.SetNormal(Vector3.Up);
            tool.AddVertex(pIn0);
            tool.SetNormal(Vector3.Up);
            tool.AddVertex(pOut1);
            tool.SetNormal(Vector3.Up);
            tool.AddVertex(pIn1);
        }

        return tool.Commit();
    }

    private static void EmitGroundVertex(
        SurfaceTool tool, Vector3 pos, Vector3 nrm, Vector2 uv, Vector2 uv2, Color color)
    {
        tool.SetNormal(nrm);
        tool.SetUV(uv);
        tool.SetUV2(uv2);
        tool.SetColor(color);
        tool.AddVertex(pos);
    }

    // -------------------------------------------------------------------------
    // Procedural Normandy Tree Cluster (3 varied broadleaf trees, ~12 x 12 x 10 m)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildTreeCluster()
    {
        var tool = BeginMesh();
        var bark = new Color(0.115f, 0.085f, 0.056f, 0.84f);
        var foliageDark = new Color(0.068f, 0.115f, 0.048f, 0.78f);
        var foliageMid = new Color(0.095f, 0.150f, 0.062f, 0.94f);
        var foliageTop = new Color(0.125f, 0.180f, 0.075f, 1.0f);

        (float tx, float tz, float h, float rCrown)[] trees =
        {
            (0.0f, -0.4f, 9.6f, 3.6f),
            (-3.2f, 1.8f, 7.8f, 2.9f),
            (2.9f, 1.5f, 8.4f, 3.1f),
        };

        for (int t = 0; t < trees.Length; t++)
        {
            var (tx, tz, h, rc) = trees[t];
            AddTaperedTrunk(tool, tx, -0.40f, h * 0.56f, tz, 0.34f, 0.19f, 7, bark);
            AddFoliageTier(tool, tx, h * 0.44f, tz, rc, h * 0.34f, 8, foliageDark, foliageMid);
            AddFoliageTier(tool, tx + 0.18f, h * 0.64f, tz - 0.14f, rc * 0.80f, h * 0.30f, 8, foliageMid, foliageTop);
            AddFoliageTier(tool, tx - 0.12f, h * 0.82f, tz + 0.10f, rc * 0.50f, h * 0.22f, 7, foliageMid, foliageTop);
        }

        return tool.Commit();
    }

    // -------------------------------------------------------------------------
    // Procedural 1944 Road Barricade (sandbag wall + timber beam + Czech hedgehogs)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildBarricade()
    {
        var tool = BeginMesh();
        var sandbag = new Color(0.325f, 0.268f, 0.172f, 0.92f);
        var timber = new Color(0.145f, 0.105f, 0.068f, 0.88f);
        var iron = new Color(0.115f, 0.110f, 0.105f, 0.92f);
        var whitePaint = new Color(0.540f, 0.525f, 0.480f, 0.96f);
        var redPaint = new Color(0.380f, 0.075f, 0.045f, 0.98f);

        // Coursed sandbag breastwork (mode = 4.0f) grounded to -0.25 m
        AddPropBox(tool, 0.0f, 0.42f, 0.45f, 6.2f, 1.34f, 0.85f, sandbag, rough: 0.94f, metal: 0.0f, mode: 4.0f, detail: 0.95f);

        // Timber barrier posts & striped pole
        AddPropBox(tool, -2.85f, 0.62f, -0.45f, 0.24f, 1.75f, 0.24f, timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.7f);
        AddPropBox(tool, +2.85f, 0.62f, -0.45f, 0.24f, 1.75f, 0.24f, timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.7f);
        for (int s = 0; s < 5; s++)
        {
            float sx = -2.4f + s * 1.2f;
            Color stripe = (s & 1) == 0 ? whitePaint : redPaint;
            AddPropBox(tool, sx, 1.08f, -0.45f, 1.18f, 0.20f, 0.12f, stripe, rough: 0.78f, metal: 0.0f, mode: 0.0f, detail: 0.5f);
        }

        // Two steel anti-tank Czech hedgehogs in front (-Z)
        AddHedgehog(tool, -1.65f, 0.0f, -1.35f, iron);
        AddHedgehog(tool, +1.65f, 0.0f, -1.35f, iron);

        return tool.Commit();
    }

    private static void AddHedgehog(SurfaceTool tool, float cx, float baseY, float cz, Color iron)
    {
        var center = new Vector3(cx, baseY + 0.55f, cz);
        Vector3[] axes =
        {
            new Vector3(0.75f, 0.58f, 0.52f),
            new Vector3(-0.75f, 0.58f, 0.52f),
            new Vector3(0.0f, 0.58f, -0.78f),
        };
        for (int i = 0; i < axes.Length; i++)
        {
            Vector3 d = axes[i];
            AddBeam(tool, center - d, center + d, 0.065f, iron);
        }
    }

    private static void AddBeam(SurfaceTool tool, Vector3 a, Vector3 b, float radius, Color col)
    {
        Vector3 diff = b - a;
        if (diff.LengthSquared() < 1e-6f)
        {
            return;
        }

        Vector3 axis = diff.Normalized();
        Vector3 u = MathF.Abs(axis.Y) < 0.9f
            ? axis.Cross(Vector3.Up).Normalized()
            : axis.Cross(Vector3.Right).Normalized();
        Vector3 v = axis.Cross(u).Normalized();
        const int Sides = 4;
        for (int i = 0; i < Sides; i++)
        {
            float a0 = MathF.Tau * i / Sides;
            float a1 = MathF.Tau * (i + 1) / Sides;
            Vector3 d0 = u * MathF.Cos(a0) + v * MathF.Sin(a0);
            Vector3 d1 = u * MathF.Cos(a1) + v * MathF.Sin(a1);
            Vector3 nrm = (d0 + d1).Normalized();
            AddQuad(tool, a + d0 * radius, b + d0 * radius, b + d1 * radius, a + d1 * radius,
                nrm, col, col, col, col, rough: 0.62f, metal: 0.58f, mode: 0.0f, detail: 0.6f);
        }
    }

    private static void AddTaperedTrunk(
        SurfaceTool tool, float cx, float y0, float y1, float cz,
        float rBot, float rTop, int sides, Color col)
    {
        Color botCol = new Color(col.R, col.G, col.B, col.A * 0.72f);
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            Vector3 d0 = new Vector3(MathF.Cos(a0), 0.0f, MathF.Sin(a0));
            Vector3 d1 = new Vector3(MathF.Cos(a1), 0.0f, MathF.Sin(a1));
            Vector3 nrm = (d0 + d1).Normalized();
            Vector3 b0 = new Vector3(cx + d0.X * rBot, y0, cz + d0.Z * rBot);
            Vector3 b1 = new Vector3(cx + d1.X * rBot, y0, cz + d1.Z * rBot);
            Vector3 t0 = new Vector3(cx + d0.X * rTop, y1, cz + d0.Z * rTop);
            Vector3 t1 = new Vector3(cx + d1.X * rTop, y1, cz + d1.Z * rTop);
            AddQuad(tool, b0, b1, t1, t0, nrm, botCol, botCol, col, col, 0.92f, 0.0f, 0.0f, 0.65f);
        }
    }

    private static void AddFoliageTier(
        SurfaceTool tool, float cx, float baseY, float cz,
        float radius, float height, int sides, Color colBot, Color colTop)
    {
        var apex = new Vector3(cx, baseY + height, cz);
        var centerBot = new Vector3(cx, baseY, cz);
        float midY = baseY + height * 0.45f;

        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            float r0 = radius * (0.90f + 0.16f * MathF.Sin(i * 2.3f));
            float r1 = radius * (0.90f + 0.16f * MathF.Sin((i + 1) * 2.3f));
            var p0 = new Vector3(cx + MathF.Cos(a0) * r0, midY, cz + MathF.Sin(a0) * r0);
            var p1 = new Vector3(cx + MathF.Cos(a1) * r1, midY, cz + MathF.Sin(a1) * r1);

            Vector3 topN = (p1 - apex).Cross(p0 - apex).Normalized();
            if (topN.Y < 0.0f)
            {
                topN = -topN;
            }
            AddTriangle(tool, apex, p0, p1, topN, colTop, colBot, colBot, 0.90f, 0.0f, 0.0f, 0.85f);

            Vector3 botN = (p0 - centerBot).Cross(p1 - centerBot).Normalized();
            if (botN.Y > 0.0f)
            {
                botN = -botN;
            }
            AddTriangle(tool, centerBot, p1, p0, botN, colBot, colBot, colBot, 0.92f, 0.0f, 0.0f, 0.7f);
        }
    }

    private static SurfaceTool BeginMesh()
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        return tool;
    }

    private static void EmitProp(
        SurfaceTool tool, Vector3 pos, Vector3 nrm, Color col,
        float rough, float metal, float mode, float detail)
    {
        tool.SetNormal(nrm);
        tool.SetUV(new Vector2(rough, metal));
        tool.SetUV2(new Vector2(mode, detail));
        tool.SetColor(col);
        tool.AddVertex(pos);
    }

    private static void AddTriangle(
        SurfaceTool tool, Vector3 a, Vector3 b, Vector3 c, Vector3 outwardNormal,
        Color ca, Color cb, Color cc,
        float rough, float metal, float mode, float detail)
    {
        if ((c - a).Cross(b - a).Dot(outwardNormal) < 0.0f)
        {
            (b, c) = (c, b);
            (cb, cc) = (cc, cb);
        }

        EmitProp(tool, a, outwardNormal, ca, rough, metal, mode, detail);
        EmitProp(tool, b, outwardNormal, cb, rough, metal, mode, detail);
        EmitProp(tool, c, outwardNormal, cc, rough, metal, mode, detail);
    }

    private static void AddQuad(
        SurfaceTool tool, Vector3 v0, Vector3 v1, Vector3 v2, Vector3 v3, Vector3 outwardNormal,
        Color c0, Color c1, Color c2, Color c3,
        float rough, float metal, float mode, float detail)
    {
        AddTriangle(tool, v0, v1, v2, outwardNormal, c0, c1, c2, rough, metal, mode, detail);
        AddTriangle(tool, v0, v2, v3, outwardNormal, c0, c2, c3, rough, metal, mode, detail);
    }

    private static void AddPropBox(
        SurfaceTool tool, float cx, float cy, float cz,
        float sx, float sy, float sz,
        Color col, float rough, float metal, float mode, float detail)
    {
        float hx = sx * 0.5f;
        float hy = sy * 0.5f;
        float hz = sz * 0.5f;
        float x0 = cx - hx, x1 = cx + hx;
        float y0 = cy - hy, y1 = cy + hy;
        float z0 = cz - hz, z1 = cz + hz;
        Color botCol = new Color(col.R, col.G, col.B, col.A * 0.78f);

        AddQuad(tool, new(x0, y1, z0), new(x0, y1, z1), new(x1, y1, z1), new(x1, y1, z0),
            Vector3.Up, col, col, col, col, rough, metal, mode, detail);
        AddQuad(tool, new(x0, y0, z0), new(x1, y0, z0), new(x1, y1, z0), new(x0, y1, z0),
            new(0, 0, -1), botCol, botCol, col, col, rough, metal, mode, detail);
        AddQuad(tool, new(x1, y0, z1), new(x0, y0, z1), new(x0, y1, z1), new(x1, y1, z1),
            new(0, 0, 1), botCol, botCol, col, col, rough, metal, mode, detail);
        AddQuad(tool, new(x0, y0, z1), new(x0, y0, z0), new(x0, y1, z0), new(x0, y1, z1),
            new(-1, 0, 0), botCol, botCol, col, col, rough, metal, mode, detail);
        AddQuad(tool, new(x1, y0, z0), new(x1, y0, z1), new(x1, y1, z1), new(x1, y1, z0),
            new(1, 0, 0), botCol, botCol, col, col, rough, metal, mode, detail);
    }
}
