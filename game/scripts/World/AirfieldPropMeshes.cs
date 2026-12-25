using System;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Builds and caches single-surface, colour-only procedural <see cref="ArrayMesh"/>
/// geometry and the shared <see cref="ShaderMaterial"/> for batched <see cref="MultiMeshInstance3D"/>
/// 1944 airfield revetments and static props (ADR-0015, zero external textures).
/// </summary>
internal static class AirfieldPropMeshes
{
    private static ShaderMaterial? _sharedMaterial;
    private static ArrayMesh? _epenMesh;
    private static ArrayMesh? _hardstandPspMesh;
    private static ArrayMesh? _hardstandConcreteMesh;
    private static ArrayMesh? _fuelDrumStackMesh;
    private static ArrayMesh? _bowserCartMesh;
    private static ArrayMesh? _perimeterMarkerMesh;
    private static ArrayMesh? _sandbagAaPitMesh;
    private static ArrayMesh? _apronSupportClusterMesh;
    private static ArrayMesh? _flak88Mesh;
    private static ArrayMesh? _rafJHangarMesh;
    private static ArrayMesh? _casemateBunkerMesh;
    private static ArrayMesh? _frenchHouseMesh;

    internal static ShaderMaterial SharedMaterial => _sharedMaterial ??= new ShaderMaterial
    {
        Shader = GD.Load<Shader>("res://assets/shaders/airfield_prop.gdshader"),
    };

    internal static ArrayMesh GetFlak88Mesh() =>
        _flak88Mesh ??= AaaSiteRenderer.TryFlattenGlbForPropShader(
            AaaSiteRenderer.HeavyFlakModelPath, SharedMaterial) ?? BuildSandbagAaPit();

    internal static ArrayMesh GetRafJHangarMesh() =>
        _rafJHangarMesh ??= AaaSiteRenderer.TryFlattenGlbForPropShader(
            "res://assets/airfields/models/raf-j-hangar.glb", SharedMaterial) ?? BuildEpenRevetment();

    internal static ArrayMesh GetCasemateBunkerMesh() =>
        _casemateBunkerMesh ??= AaaSiteRenderer.TryFlattenGlbForPropShader(
            "res://assets/airfields/models/casemate-bunker.glb", SharedMaterial) ?? BuildSandbagAaPit();

    internal static ArrayMesh GetFrenchHouseMesh() =>
        _frenchHouseMesh ??= AaaSiteRenderer.TryFlattenGlbForPropShader(
            "res://assets/airfields/models/french-house-ww2.glb", SharedMaterial) ?? BuildApronSupportCluster();

    internal static ArrayMesh GetMesh(AirfieldPropKind kind, AirfieldSurfaceType surfaceStyle) => kind switch
    {
        AirfieldPropKind.EpenRevetment => _epenMesh ??= BuildEpenRevetment(),
        AirfieldPropKind.HardstandPad => surfaceStyle == AirfieldSurfaceType.Concrete
            ? (_hardstandConcreteMesh ??= BuildHardstandPad(concrete: true))
            : (_hardstandPspMesh ??= BuildHardstandPad(concrete: false)),
        AirfieldPropKind.FuelDrumStack => _fuelDrumStackMesh ??= BuildFuelDrumStack(),
        AirfieldPropKind.RefuelBowserCart => _bowserCartMesh ??= BuildBowserCart(),
        AirfieldPropKind.PerimeterMarker => _perimeterMarkerMesh ??= BuildPerimeterMarker(),
        AirfieldPropKind.SandbagAaPit => _sandbagAaPitMesh ??= BuildSandbagAaPit(),
        AirfieldPropKind.ApronSupportCluster => _apronSupportClusterMesh ??= BuildApronSupportCluster(),
        _ => _perimeterMarkerMesh ??= BuildPerimeterMarker(),
    };

    // -------------------------------------------------------------------------
    // 1. E-Shaped Double Fighter Revetment Pen (~41 x 18 x 2.7 m, mouths -Z)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildEpenRevetment()
    {
        var tool = BeginMesh();
        var sodTop = new Color(0.145f, 0.175f, 0.082f, 1.0f);
        var sodSlope = new Color(0.160f, 0.140f, 0.088f, 0.85f);
        var loamBase = new Color(0.130f, 0.105f, 0.070f, 0.65f);
        var ironWall = new Color(0.165f, 0.170f, 0.160f, 0.88f);
        var timber = new Color(0.095f, 0.072f, 0.048f, 0.88f);

        // Back embankment (x: -20.5..+20.5, z: +6.0..+9.2, outer slope +Z, inner wall at z = +6.0)
        AddRevetmentBerm(tool, -20.5f, 20.5f, 6.0f, 9.2f, 2.65f, -0.45f,
            slopeSouth: false, slopeNorth: true, slopeWest: true, slopeEast: true,
            sodTop, sodSlope, loamBase);

        // Three perpendicular wing walls forming 2 bays (bay centers at x = -9.55 and +9.55)
        float[] wingMinX = { -20.5f, -1.55f, 17.4f };
        float[] wingMaxX = { -17.4f, 1.55f, 20.5f };
        for (int w = 0; w < 3; w++)
        {
            AddRevetmentBerm(tool, wingMinX[w], wingMaxX[w], -7.8f, 6.0f, 2.65f, -0.45f,
                slopeSouth: true, slopeNorth: false,
                slopeWest: w == 0, slopeEast: w == 2,
                sodTop, sodSlope, loamBase);
        }

        // Corrugated steel inner retaining walls + creosoted timber posts inside both bays
        // Left bay: x in [-17.45..-1.50], z in [-6.60..+5.95]
        // Right bay: x in [+1.50..+17.45], z in [-6.60..+5.95]
        float[] bayInnerMinX = { -17.42f, 1.53f };
        float[] bayInnerMaxX = { -1.53f, 17.42f };
        for (int b = 0; b < 2; b++)
        {
            float xL = bayInnerMinX[b];
            float xR = bayInnerMaxX[b];
            // Back corrugated retaining panel
            AddBox(tool, 0.5f * (xL + xR), 1.15f, 5.95f, (xR - xL), 2.75f, 0.16f,
                ironWall, rough: 0.62f, metal: 0.55f, mode: 3.0f, detail: 0.85f);
            // Left corrugated wing lining (stops inside the front sloped berm at z = -6.55)
            AddBox(tool, xL + 0.08f, 1.15f, -0.30f, 0.16f, 2.75f, 12.50f,
                ironWall, rough: 0.62f, metal: 0.55f, mode: 3.0f, detail: 0.85f);
            // Right corrugated wing lining
            AddBox(tool, xR - 0.08f, 1.15f, -0.30f, 0.16f, 2.75f, 12.50f,
                ironWall, rough: 0.62f, metal: 0.55f, mode: 3.0f, detail: 0.85f);

            // Vertical timber buttress posts along back & sides
            for (int px = 0; px <= 4; px++)
            {
                float postX = Mathf.Lerp(xL + 0.35f, xR - 0.35f, px / 4.0f);
                AddBox(tool, postX, 1.22f, 5.82f, 0.18f, 2.90f, 0.18f,
                    timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
            }

            for (int pz = 0; pz < 4; pz++)
            {
                float postZ = Mathf.Lerp(-6.45f, 3.6f, pz / 3.0f);
                AddBox(tool, xL + 0.20f, 1.22f, postZ, 0.18f, 2.90f, 0.18f,
                    timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
                AddBox(tool, xR - 0.20f, 1.22f, postZ, 0.18f, 2.90f, 0.18f,
                    timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
            }
        }

        return tool.Commit();
    }

    private static void AddRevetmentBerm(
        SurfaceTool tool,
        float x0, float x1, float z0, float z1,
        float topY, float botY,
        bool slopeSouth, bool slopeNorth, bool slopeWest, bool slopeEast,
        Color colTop, Color colSlope, Color colBase)
    {
        float insetS = slopeSouth ? 1.15f : 0.12f;
        float insetN = slopeNorth ? 1.55f : 0.12f;
        float insetW = slopeWest ? 1.55f : 0.12f;
        float insetE = slopeEast ? 1.55f : 0.12f;

        float tx0 = x0 + insetW;
        float tx1 = x1 - insetE;
        float tz0 = z0 + insetS;
        float tz1 = z1 - insetN;

        // Top sod crest
        AddQuad(tool,
            new Vector3(tx0, topY, tz0),
            new Vector3(tx0, topY, tz1),
            new Vector3(tx1, topY, tz1),
            new Vector3(tx1, topY, tz0),
            Vector3.Up, colTop, colTop, colTop, colTop,
            rough: 0.94f, metal: 0.0f, mode: 0.0f, detail: 0.8f);

        // Four sides with explicit outward hints (no backface culling)
        AddSlopedFace(tool, new Vector3(x0, botY, z0), new Vector3(x1, botY, z0),
            new Vector3(tx1, topY, tz0), new Vector3(tx0, topY, tz0),
            new Vector3(0.0f, 0.35f, -1.0f), colBase, colSlope, rough: 0.94f);
        AddSlopedFace(tool, new Vector3(x1, botY, z1), new Vector3(x0, botY, z1),
            new Vector3(tx0, topY, tz1), new Vector3(tx1, topY, tz1),
            new Vector3(0.0f, 0.35f, +1.0f), colBase, colSlope, rough: 0.94f);
        AddSlopedFace(tool, new Vector3(x0, botY, z1), new Vector3(x0, botY, z0),
            new Vector3(tx0, topY, tz0), new Vector3(tx0, topY, tz1),
            new Vector3(-1.0f, 0.35f, 0.0f), colBase, colSlope, rough: 0.94f);
        AddSlopedFace(tool, new Vector3(x1, botY, z0), new Vector3(x1, botY, z1),
            new Vector3(tx1, topY, tz1), new Vector3(tx1, topY, tz0),
            new Vector3(+1.0f, 0.35f, 0.0f), colBase, colSlope, rough: 0.94f);
    }

    // -------------------------------------------------------------------------
    // 2. PSP Marston-Mat / Poured Concrete Dispersal Hardstand Pad (15.4 x 13.4 m)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildHardstandPad(bool concrete)
    {
        var tool = BeginMesh();
        float hw = 7.45f;
        float hl = 6.45f;
        float skirtW = 8.15f;
        float skirtL = 7.15f;
        float topY = 0.08f;
        float botY = -0.80f;

        Color deckCol = concrete
            ? new Color(0.195f, 0.190f, 0.175f, 1.0f)
            : new Color(0.135f, 0.125f, 0.105f, 1.0f);
        Color skirtCol = new Color(0.140f, 0.120f, 0.088f, 0.72f);
        float rough = concrete ? 0.86f : 0.62f;
        float metal = concrete ? 0.0f : 0.46f;
        float mode = concrete ? 2.0f : 1.0f;

        // Top hardstand deck (subdivided 3x3 for smooth shading)
        const int segs = 3;
        for (int iz = 0; iz < segs; iz++)
        {
            float z0 = Mathf.Lerp(-hl, hl, iz / (float)segs);
            float z1 = Mathf.Lerp(-hl, hl, (iz + 1) / (float)segs);
            for (int ix = 0; ix < segs; ix++)
            {
                float x0 = Mathf.Lerp(-hw, hw, ix / (float)segs);
                float x1 = Mathf.Lerp(-hw, hw, (ix + 1) / (float)segs);
                AddQuad(tool,
                    new Vector3(x0, topY, z0),
                    new Vector3(x0, topY, z1),
                    new Vector3(x1, topY, z1),
                    new Vector3(x1, topY, z0),
                    Vector3.Up, deckCol, deckCol, deckCol, deckCol,
                    rough, metal, mode, detail: 0.90f);
            }
        }

        // Four chamfered earth-tucking perimeter ramp skirts
        AddSlopedFace(tool, new Vector3(-skirtW, botY, -skirtL), new Vector3(skirtW, botY, -skirtL),
            new Vector3(hw, topY, -hl), new Vector3(-hw, topY, -hl),
            new Vector3(0.0f, 0.65f, -1.0f), skirtCol, deckCol, rough);
        AddSlopedFace(tool, new Vector3(skirtW, botY, skirtL), new Vector3(-skirtW, botY, skirtL),
            new Vector3(-hw, topY, hl), new Vector3(hw, topY, hl),
            new Vector3(0.0f, 0.65f, +1.0f), skirtCol, deckCol, rough);
        AddSlopedFace(tool, new Vector3(-skirtW, botY, skirtL), new Vector3(-skirtW, botY, -skirtL),
            new Vector3(-hw, topY, -hl), new Vector3(-hw, topY, hl),
            new Vector3(-1.0f, 0.65f, 0.0f), skirtCol, deckCol, rough);
        AddSlopedFace(tool, new Vector3(skirtW, botY, -skirtL), new Vector3(skirtW, botY, skirtL),
            new Vector3(hw, topY, hl), new Vector3(hw, topY, -hl),
            new Vector3(+1.0f, 0.65f, 0.0f), skirtCol, deckCol, rough);

        return tool.Commit();
    }

    // -------------------------------------------------------------------------
    // 3. Stacked Aviation Fuel Drums (6-drum pyramid + 2 upright + pallet)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildFuelDrumStack()
    {
        var tool = BeginMesh();
        var timber = new Color(0.185f, 0.140f, 0.088f, 0.86f);
        var oliveDrum = new Color(0.095f, 0.115f, 0.065f, 0.96f);
        var redBand = new Color(0.320f, 0.055f, 0.035f, 0.98f);
        var yellowDrum = new Color(0.360f, 0.255f, 0.055f, 0.96f);

        // Timber cradle / pallet grounded with -0.25 m skirt
        AddBox(tool, -0.32f, -0.09f, 0.0f, 1.85f, 0.34f, 1.05f, timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.7f);

        // 3+2+1 horizontal 44-gal fuel drums (r = 0.285 m, len = 0.86 m along Z)
        float r = 0.285f;
        float len = 0.86f;
        float yRow0 = 0.08f + r;
        float yRow1 = yRow0 + r * 1.732f;
        float yRow2 = yRow1 + r * 1.732f;

        (float cx, float cy, Color bodyCol)[] stack =
        {
            (-0.90f, yRow0, oliveDrum),
            (-0.32f, yRow0, redBand),
            (+0.26f, yRow0, oliveDrum),
            (-0.61f, yRow1, oliveDrum),
            (-0.03f, yRow1, yellowDrum),
            (-0.32f, yRow2, redBand),
        };

        foreach (var (cx, cy, col) in stack)
        {
            AddHorizontalDrum(tool, cx, cy, 0.0f, r, len, col, redBand);
        }

        // Two upright drums beside the pyramid
        AddVerticalDrum(tool, 0.88f, 0.0f, -0.34f, r, len, oliveDrum, yellowDrum);
        AddVerticalDrum(tool, 0.94f, 0.0f, +0.34f, r, len, redBand, oliveDrum);

        return tool.Commit();
    }

    private static void AddHorizontalDrum(
        SurfaceTool tool, float cx, float cy, float cz, float r, float len, Color body, Color stripe)
    {
        float half = len * 0.5f;
        AddCylinderZ(tool, cx, cy, cz - half, cz - half * 0.35f, r, 8, body, rough: 0.52f, metal: 0.45f);
        AddCylinderZ(tool, cx, cy, cz - half * 0.35f, cz + half * 0.35f, r * 1.03f, 8, stripe, rough: 0.48f, metal: 0.48f);
        AddCylinderZ(tool, cx, cy, cz + half * 0.35f, cz + half, r, 8, body, rough: 0.52f, metal: 0.45f);
    }

    private static void AddVerticalDrum(
        SurfaceTool tool, float cx, float y0, float cz, float r, float h, Color body, Color band)
    {
        AddCylinderY(tool, cx, y0 - 0.20f, y0 + h * 0.38f, cz, r, 8, body, rough: 0.52f, metal: 0.45f);
        AddCylinderY(tool, cx, y0 + h * 0.38f, y0 + h * 0.64f, cz, r * 1.03f, 8, band, rough: 0.48f, metal: 0.48f);
        AddCylinderY(tool, cx, y0 + h * 0.64f, y0 + h, cz, r, 8, body, rough: 0.52f, metal: 0.45f);
    }

    // -------------------------------------------------------------------------
    // 4. Hand-Towed Refuelling Bowser Cart (~2.2 x 1.3 x 1.35 m)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildBowserCart()
    {
        var tool = BeginMesh();
        var chassis = new Color(0.075f, 0.082f, 0.072f, 0.92f);
        var tankCol = new Color(0.105f, 0.125f, 0.072f, 0.98f);
        var tankStripe = new Color(0.350f, 0.065f, 0.038f, 0.98f);
        var tyre = new Color(0.032f, 0.032f, 0.034f, 0.85f);
        var hub = new Color(0.180f, 0.165f, 0.120f, 0.95f);
        var hoseCol = new Color(0.045f, 0.045f, 0.042f, 0.92f);

        // Twin side wheels (radius 0.36 m, axle at y = 0.34 m, z = +0.10 m)
        AddCylinderX(tool, -0.58f, -0.44f, 0.34f, 0.10f, 0.36f, 10, tyre, rough: 0.88f, metal: 0.0f);
        AddCylinderX(tool, +0.44f, +0.58f, 0.34f, 0.10f, 0.36f, 10, tyre, rough: 0.88f, metal: 0.0f);
        AddCylinderX(tool, -0.60f, -0.42f, 0.34f, 0.10f, 0.16f, 8, hub, rough: 0.55f, metal: 0.45f);
        AddCylinderX(tool, +0.42f, +0.60f, 0.34f, 0.10f, 0.16f, 8, hub, rough: 0.55f, metal: 0.45f);

        // Steel axle, frame rails & front prop stand (grounded to -0.18 m)
        AddBox(tool, 0.0f, 0.34f, 0.10f, 1.12f, 0.08f, 0.08f, chassis, rough: 0.55f, metal: 0.55f, mode: 0.0f, detail: 0.4f);
        AddBox(tool, 0.0f, 0.42f, 0.02f, 0.84f, 0.08f, 1.56f, chassis, rough: 0.55f, metal: 0.55f, mode: 0.0f, detail: 0.4f);
        AddBox(tool, 0.0f, 0.12f, -0.68f, 0.12f, 0.60f, 0.10f, chassis, rough: 0.60f, metal: 0.50f, mode: 0.0f, detail: 0.4f);

        // Tow drawbar & T-handle (-Z forward)
        AddBox(tool, 0.0f, 0.44f, -0.98f, 0.08f, 0.07f, 0.68f, chassis, rough: 0.55f, metal: 0.55f, mode: 0.0f, detail: 0.4f);
        AddBox(tool, 0.0f, 0.45f, -1.30f, 0.46f, 0.06f, 0.06f, chassis, rough: 0.55f, metal: 0.55f, mode: 0.0f, detail: 0.4f);

        // Horizontal cylindrical aviation-spirit tank + warning stripe
        AddCylinderZ(tool, 0.0f, 0.84f, -0.62f, +0.58f, 0.38f, 10, tankCol, rough: 0.48f, metal: 0.45f);
        AddCylinderZ(tool, 0.0f, 0.84f, -0.12f, +0.16f, 0.39f, 10, tankStripe, rough: 0.46f, metal: 0.45f);
        // Top filler hatch
        AddCylinderY(tool, 0.0f, 1.18f, 1.32f, -0.20f, 0.13f, 8, hub, rough: 0.45f, metal: 0.60f);

        // Rear Zwicky hand-pump cabinet & coiled hose
        AddBox(tool, 0.0f, 0.72f, 0.72f, 0.52f, 0.52f, 0.30f, tankCol, rough: 0.58f, metal: 0.35f, mode: 0.0f, detail: 0.6f);
        AddCylinderZ(tool, 0.0f, 0.80f, 0.86f, 0.96f, 0.20f, 8, hoseCol, rough: 0.86f, metal: 0.0f);

        return tool.Commit();
    }

    // -------------------------------------------------------------------------
    // 5. Perimeter Blast / Boundary Warning Marker (~1.30 x 0.52 x 0.48 m)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildPerimeterMarker()
    {
        var tool = BeginMesh();
        var whiteWash = new Color(0.560f, 0.545f, 0.495f, 0.96f);
        var redBand = new Color(0.420f, 0.070f, 0.035f, 0.98f);
        var baseDark = new Color(0.110f, 0.095f, 0.072f, 0.70f);

        // Buried base stake/plinth (-0.30..+0.02 m)
        AddBox(tool, 0.0f, -0.14f, 0.0f, 0.58f, 0.32f, 1.48f, baseDark, rough: 0.94f, metal: 0.0f, mode: 0.0f, detail: 0.4f);

        // Gable prism: 3 longitudinal segments (white - red - white) along Z [-0.74..+0.74]
        AddGableSegment(tool, -0.74f, -0.25f, 0.32f, 0.56f, whiteWash);
        AddGableSegment(tool, -0.25f, +0.25f, 0.325f, 0.57f, redBand);
        AddGableSegment(tool, +0.25f, +0.74f, 0.32f, 0.56f, whiteWash);

        return tool.Commit();
    }

    private static void AddGableSegment(
        SurfaceTool tool, float z0, float z1, float halfW, float ridgeH, Color col, float cx = 0.0f)
    {
        var bl0 = new Vector3(cx - halfW, 0.0f, z0);
        var br0 = new Vector3(cx + halfW, 0.0f, z0);
        var t0 = new Vector3(cx, ridgeH, z0);
        var bl1 = new Vector3(cx - halfW, 0.0f, z1);
        var br1 = new Vector3(cx + halfW, 0.0f, z1);
        var t1 = new Vector3(cx, ridgeH, z1);

        Vector3 leftN = new Vector3(-ridgeH, halfW, 0.0f).Normalized();
        Vector3 rightN = new Vector3(+ridgeH, halfW, 0.0f).Normalized();
        AddQuad(tool, bl1, bl0, t0, t1, leftN, col, col, col, col, rough: 0.82f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
        AddQuad(tool, br0, br1, t1, t0, rightN, col, col, col, col, rough: 0.82f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
        AddTriangle(tool, bl0, br0, t0, new Vector3(0.0f, 0.0f, -1.0f), col, col, col, rough: 0.82f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
        AddTriangle(tool, br1, bl1, t1, new Vector3(0.0f, 0.0f, +1.0f), col, col, col, rough: 0.82f, metal: 0.0f, mode: 0.0f, detail: 0.6f);
    }

    // -------------------------------------------------------------------------
    // 6. Octagonal Sandbagged AA Gun Pit + Static Light AA Mount (~7.2 x 7.2 m)
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildSandbagAaPit()
    {
        var tool = BeginMesh();
        var sodBerm = new Color(0.155f, 0.150f, 0.085f, 0.88f);
        var sodTop = new Color(0.140f, 0.172f, 0.080f, 0.98f);
        var sandbag = new Color(0.325f, 0.268f, 0.172f, 0.94f);
        var floorCol = new Color(0.155f, 0.132f, 0.095f, 0.88f);
        var timber = new Color(0.095f, 0.072f, 0.048f, 0.90f);
        var gunSteel = new Color(0.062f, 0.068f, 0.070f, 0.96f);
        var shieldOlive = new Color(0.105f, 0.122f, 0.072f, 0.96f);
        var crateWood = new Color(0.245f, 0.185f, 0.105f, 0.94f);

        const int sides = 8;
        const float rOuterBot = 3.65f;
        const float rOuterTop = 2.68f;
        const float rInner = 2.02f;
        const float botY = -0.45f;
        const float floorY = 0.02f;
        const float wallTopY = 1.24f;

        // Compacted octagonal earth floor
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides + MathF.PI / sides;
            float a1 = MathF.Tau * (i + 1) / sides + MathF.PI / sides;
            var p0 = new Vector3(rInner * MathF.Cos(a0), floorY, rInner * MathF.Sin(a0));
            var p1 = new Vector3(rInner * MathF.Cos(a1), floorY, rInner * MathF.Sin(a1));
            var pc = new Vector3(0.0f, floorY, 0.0f);
            AddTriangle(tool, pc, p0, p1, Vector3.Up, floorCol, floorCol, floorCol,
                rough: 0.95f, metal: 0.0f, mode: 0.0f, detail: 0.8f);

            // Outer earth berm + top sod parapet + inner sandbag parapet wall
            var ob0 = new Vector3(rOuterBot * MathF.Cos(a0), botY, rOuterBot * MathF.Sin(a0));
            var ob1 = new Vector3(rOuterBot * MathF.Cos(a1), botY, rOuterBot * MathF.Sin(a1));
            var ot0 = new Vector3(rOuterTop * MathF.Cos(a0), wallTopY, rOuterTop * MathF.Sin(a0));
            var ot1 = new Vector3(rOuterTop * MathF.Cos(a1), wallTopY, rOuterTop * MathF.Sin(a1));
            var it0 = new Vector3(rInner * MathF.Cos(a0), wallTopY, rInner * MathF.Sin(a0));
            var it1 = new Vector3(rInner * MathF.Cos(a1), wallTopY, rInner * MathF.Sin(a1));
            var ib0 = new Vector3(rInner * MathF.Cos(a0), floorY - 0.15f, rInner * MathF.Sin(a0));
            var ib1 = new Vector3(rInner * MathF.Cos(a1), floorY - 0.15f, rInner * MathF.Sin(a1));

            // Outer sloped earth berm
            float midA = 0.5f * (a0 + a1);
            Vector3 outward = new Vector3(MathF.Cos(midA), 0.45f, MathF.Sin(midA));
            AddSlopedFace(tool, ob1, ob0, ot0, ot1, outward, sodBerm, sodTop, rough: 0.94f);
            // Parapet crest
            AddQuad(tool, ot0, it0, it1, ot1, Vector3.Up, sodTop, sandbag, sandbag, sodTop,
                rough: 0.94f, metal: 0.0f, mode: 4.0f, detail: 0.7f);
            // Inner coursed sandbag wall
            Vector3 inward = -new Vector3(MathF.Cos(0.5f * (a0 + a1)), 0.0f, MathF.Sin(0.5f * (a0 + a1))).Normalized();
            AddQuad(tool, ib0, ib1, it1, it0, inward, sandbag, sandbag, sandbag, sandbag,
                rough: 0.93f, metal: 0.0f, mode: 4.0f, detail: 0.95f);

            // Timber revetment corner post
            AddBox(tool, rInner * MathF.Cos(a0) * 0.96f, 0.62f, rInner * MathF.Sin(a0) * 0.96f,
                0.14f, 1.32f, 0.14f, timber, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.5f);
        }

        // Static light AA gun mount at pit center (cruciform base, pedestal, splinter shield, barrel)
        AddBox(tool, 0.0f, 0.07f, 0.0f, 1.45f, 0.10f, 0.24f, gunSteel, rough: 0.55f, metal: 0.65f, mode: 0.0f, detail: 0.5f);
        AddBox(tool, 0.0f, 0.07f, 0.0f, 0.24f, 0.10f, 1.45f, gunSteel, rough: 0.55f, metal: 0.65f, mode: 0.0f, detail: 0.5f);
        AddCylinderY(tool, 0.0f, 0.10f, 0.92f, 0.0f, 0.22f, 8, gunSteel, rough: 0.50f, metal: 0.68f);
        // Turntable & breech cradle
        AddBox(tool, 0.0f, 1.02f, 0.05f, 0.46f, 0.24f, 0.72f, gunSteel, rough: 0.48f, metal: 0.70f, mode: 0.0f, detail: 0.5f);
        // Angled steel splinter shield facing -Z
        AddBox(tool, 0.0f, 1.18f, -0.26f, 0.96f, 0.68f, 0.06f, shieldOlive, rough: 0.64f, metal: 0.35f, mode: 0.0f, detail: 0.6f);
        // Elevated AA barrel pointing forward-up (-Z, +Y at ~32 deg elevation)
        AddTube(tool, new Vector3(0.0f, 1.10f, -0.15f), new Vector3(0.0f, 1.98f, -1.52f), 0.055f, 6, gunSteel, rough: 0.42f, metal: 0.78f);
        AddTube(tool, new Vector3(0.0f, 1.98f, -1.52f), new Vector3(0.0f, 2.08f, -1.68f), 0.075f, 6, gunSteel, rough: 0.45f, metal: 0.75f);
        // Gunner seat
        AddBox(tool, 0.26f, 0.78f, 0.44f, 0.28f, 0.08f, 0.28f, shieldOlive, rough: 0.75f, metal: 0.20f, mode: 0.0f, detail: 0.4f);

        // Stacked ammo crates inside pit perimeter
        AddBox(tool, -1.25f, 0.22f, 0.92f, 0.58f, 0.40f, 0.38f, crateWood, rough: 0.88f, metal: 0.0f, mode: 0.0f, detail: 0.7f);
        AddBox(tool, -1.20f, 0.56f, 0.94f, 0.48f, 0.28f, 0.34f, shieldOlive, rough: 0.78f, metal: 0.15f, mode: 0.0f, detail: 0.7f);
        AddBox(tool, +1.28f, 0.20f, 0.85f, 0.54f, 0.36f, 0.36f, crateWood, rough: 0.88f, metal: 0.0f, mode: 0.0f, detail: 0.7f);

        return tool.Commit();
    }

    // -------------------------------------------------------------------------
    // 7. Hangar Apron Ground-Crew Cluster: Towbar + Wheel Chocks + Crates
    // -------------------------------------------------------------------------
    private static ArrayMesh BuildApronSupportCluster()
    {
        var tool = BeginMesh();
        var palletWood = new Color(0.215f, 0.165f, 0.105f, 0.86f);
        var crateWood = new Color(0.285f, 0.215f, 0.125f, 0.95f);
        var strapIron = new Color(0.065f, 0.068f, 0.065f, 0.94f);
        var jerryOlive = new Color(0.095f, 0.118f, 0.068f, 0.95f);
        var towbarRed = new Color(0.280f, 0.072f, 0.048f, 0.96f);
        var chockYellow = new Color(0.520f, 0.360f, 0.055f, 0.98f);

        // Timber pallet base (-0.18..+0.05 m) under spares crates
        AddBox(tool, -0.68f, -0.065f, -0.10f, 1.38f, 0.23f, 1.08f, palletWood, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.7f);

        // Two stacked slatted wooden spares crates + iron strapping
        AddBox(tool, -0.82f, 0.36f, -0.14f, 0.88f, 0.62f, 0.78f, crateWood, rough: 0.88f, metal: 0.0f, mode: 0.0f, detail: 0.8f);
        AddBox(tool, -0.82f, 0.36f, -0.14f, 0.90f, 0.06f, 0.80f, strapIron, rough: 0.55f, metal: 0.60f, mode: 0.0f, detail: 0.4f);
        AddBox(tool, -0.86f, 0.83f, -0.16f, 0.62f, 0.34f, 0.56f, crateWood, rough: 0.88f, metal: 0.0f, mode: 0.0f, detail: 0.8f);

        // Olive jerrycans beside the crates
        AddBox(tool, -0.16f, 0.26f, +0.16f, 0.22f, 0.46f, 0.36f, jerryOlive, rough: 0.54f, metal: 0.42f, mode: 0.0f, detail: 0.6f);
        AddBox(tool, -0.16f, 0.26f, -0.26f, 0.22f, 0.46f, 0.36f, jerryOlive, rough: 0.54f, metal: 0.42f, mode: 0.0f, detail: 0.6f);

        // Wooden aircraft maintenance trestle / step bench
        AddBox(tool, +0.98f, 0.76f, -0.52f, 0.82f, 0.08f, 0.40f, crateWood, rough: 0.88f, metal: 0.0f, mode: 0.0f, detail: 0.7f);
        AddBox(tool, +0.66f, 0.30f, -0.52f, 0.08f, 0.94f, 0.36f, palletWood, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.5f);
        AddBox(tool, +1.30f, 0.30f, -0.52f, 0.08f, 0.94f, 0.36f, palletWood, rough: 0.90f, metal: 0.0f, mode: 0.0f, detail: 0.5f);

        // A-frame aircraft tail/axle towbar lying on apron (+X, +Z quadrant)
        AddTube(tool, new Vector3(0.42f, 0.06f, 0.15f), new Vector3(1.18f, 0.06f, 0.78f), 0.032f, 6, towbarRed, rough: 0.52f, metal: 0.55f);
        AddTube(tool, new Vector3(0.42f, 0.06f, 0.58f), new Vector3(1.18f, 0.06f, 0.78f), 0.032f, 6, towbarRed, rough: 0.52f, metal: 0.55f);
        AddTube(tool, new Vector3(1.18f, 0.06f, 0.78f), new Vector3(1.62f, 0.06f, 0.92f), 0.035f, 6, strapIron, rough: 0.48f, metal: 0.65f);
        AddBox(tool, 0.42f, 0.06f, 0.365f, 0.06f, 0.06f, 0.48f, strapIron, rough: 0.50f, metal: 0.65f, mode: 0.0f, detail: 0.4f);

        // Paired triangular timber wheel chocks painted warning yellow-ochre
        AddWheelChock(tool, 0.45f, 0.85f, 0.42f, 0.24f, 0.18f, chockYellow);
        AddWheelChock(tool, 0.92f, 0.30f, 0.42f, 0.24f, 0.18f, chockYellow);

        return tool.Commit();
    }

    private static void AddWheelChock(
        SurfaceTool tool, float cx, float cz, float lenX, float widthZ, float heightY, Color col)
    {
        float hx = lenX * 0.5f;
        float hz = widthZ * 0.5f;
        AddGableSegment(tool, cz - hz, cz + hz, hx, heightY, col, cx);
        AddBox(tool, cx, -0.06f, cz, lenX, 0.16f, widthZ, col, rough: 0.82f, metal: 0.0f, mode: 0.0f, detail: 0.5f);
    }

    // -------------------------------------------------------------------------
    // Geometry primitives (all single-surface, outward CW winding verified)
    // -------------------------------------------------------------------------
    private static SurfaceTool BeginMesh()
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);
        return tool;
    }

    private static void Emit(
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
        // Godot front faces are clockwise when viewed from outside: (c - a) x (b - a) aligns with outwardNormal.
        if ((c - a).Cross(b - a).Dot(outwardNormal) < 0.0f)
        {
            (b, c) = (c, b);
            (cb, cc) = (cc, cb);
        }

        Emit(tool, a, outwardNormal, ca, rough, metal, mode, detail);
        Emit(tool, b, outwardNormal, cb, rough, metal, mode, detail);
        Emit(tool, c, outwardNormal, cc, rough, metal, mode, detail);
    }

    private static void AddQuad(
        SurfaceTool tool, Vector3 v0, Vector3 v1, Vector3 v2, Vector3 v3, Vector3 outwardNormal,
        Color c0, Color c1, Color c2, Color c3,
        float rough, float metal, float mode, float detail)
    {
        AddTriangle(tool, v0, v1, v2, outwardNormal, c0, c1, c2, rough, metal, mode, detail);
        AddTriangle(tool, v0, v2, v3, outwardNormal, c0, c2, c3, rough, metal, mode, detail);
    }

    private static void AddSlopedFace(
        SurfaceTool tool, Vector3 b0, Vector3 b1, Vector3 t1, Vector3 t0,
        Vector3 outwardHint, Color colBase, Color colTop, float rough)
    {
        Vector3 nrm = (b1 - b0).Cross(t0 - b0).Normalized();
        if (nrm.LengthSquared() < 1e-6f)
        {
            nrm = outwardHint.Normalized();
        }

        if (nrm.Dot(outwardHint) < 0.0f)
        {
            nrm = -nrm;
        }

        AddQuad(tool, b0, b1, t1, t0, nrm, colBase, colBase, colTop, colTop, rough, 0.0f, 0.0f, 0.8f);
    }

    private static void AddBox(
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

    private static void AddCylinderY(
        SurfaceTool tool, float cx, float y0, float y1, float cz,
        float radius, int sides, Color col, float rough, float metal)
    {
        var botCenter = new Vector3(cx, y0, cz);
        var topCenter = new Vector3(cx, y1, cz);
        Color botCol = new Color(col.R, col.G, col.B, col.A * 0.80f);
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            var d0 = new Vector3(MathF.Cos(a0), 0.0f, MathF.Sin(a0));
            var d1 = new Vector3(MathF.Cos(a1), 0.0f, MathF.Sin(a1));
            Vector3 midN = (d0 + d1).Normalized();
            var b0 = new Vector3(cx + d0.X * radius, y0, cz + d0.Z * radius);
            var b1 = new Vector3(cx + d1.X * radius, y0, cz + d1.Z * radius);
            var t0 = new Vector3(cx + d0.X * radius, y1, cz + d0.Z * radius);
            var t1 = new Vector3(cx + d1.X * radius, y1, cz + d1.Z * radius);
            AddQuad(tool, b0, b1, t1, t0, midN, botCol, botCol, col, col, rough, metal, 0.0f, 0.6f);
            AddTriangle(tool, topCenter, t0, t1, Vector3.Up, col, col, col, rough, metal, 0.0f, 0.5f);
            AddTriangle(tool, botCenter, b1, b0, Vector3.Down, botCol, botCol, botCol, rough, metal, 0.0f, 0.4f);
        }
    }

    private static void AddCylinderZ(
        SurfaceTool tool, float cx, float cy, float z0, float z1,
        float radius, int sides, Color col, float rough, float metal)
    {
        var cap0 = new Vector3(cx, cy, z0);
        var cap1 = new Vector3(cx, cy, z1);
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            var d0 = new Vector3(MathF.Cos(a0), MathF.Sin(a0), 0.0f);
            var d1 = new Vector3(MathF.Cos(a1), MathF.Sin(a1), 0.0f);
            Vector3 midN = (d0 + d1).Normalized();
            var p00 = new Vector3(cx + d0.X * radius, cy + d0.Y * radius, z0);
            var p10 = new Vector3(cx + d1.X * radius, cy + d1.Y * radius, z0);
            var p01 = new Vector3(cx + d0.X * radius, cy + d0.Y * radius, z1);
            var p11 = new Vector3(cx + d1.X * radius, cy + d1.Y * radius, z1);
            AddQuad(tool, p00, p10, p11, p01, midN, col, col, col, col, rough, metal, 0.0f, 0.6f);
            AddTriangle(tool, cap0, p10, p00, new(0, 0, -1), col, col, col, rough, metal, 0.0f, 0.5f);
            AddTriangle(tool, cap1, p01, p11, new(0, 0, 1), col, col, col, rough, metal, 0.0f, 0.5f);
        }
    }

    private static void AddCylinderX(
        SurfaceTool tool, float x0, float x1, float cy, float cz,
        float radius, int sides, Color col, float rough, float metal)
    {
        var cap0 = new Vector3(x0, cy, cz);
        var cap1 = new Vector3(x1, cy, cz);
        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            var d0 = new Vector3(0.0f, MathF.Cos(a0), MathF.Sin(a0));
            var d1 = new Vector3(0.0f, MathF.Cos(a1), MathF.Sin(a1));
            Vector3 midN = (d0 + d1).Normalized();
            var p00 = new Vector3(x0, cy + d0.Y * radius, cz + d0.Z * radius);
            var p10 = new Vector3(x0, cy + d1.Y * radius, cz + d1.Z * radius);
            var p01 = new Vector3(x1, cy + d0.Y * radius, cz + d0.Z * radius);
            var p11 = new Vector3(x1, cy + d1.Y * radius, cz + d1.Z * radius);
            AddQuad(tool, p00, p10, p11, p01, midN, col, col, col, col, rough, metal, 0.0f, 0.5f);
            AddTriangle(tool, cap0, p10, p00, new(-1, 0, 0), col, col, col, rough, metal, 0.0f, 0.5f);
            AddTriangle(tool, cap1, p01, p11, new(1, 0, 0), col, col, col, rough, metal, 0.0f, 0.5f);
        }
    }

    private static void AddTube(
        SurfaceTool tool, Vector3 a, Vector3 b, float radius, int sides, Color col, float rough, float metal)
    {
        Vector3 diff = b - a;
        if (diff.LengthSquared() < 1e-8f)
        {
            return;
        }

        Vector3 axis = diff.Normalized();
        Vector3 u = MathF.Abs(axis.Y) < 0.9f
            ? axis.Cross(Vector3.Up).Normalized()
            : axis.Cross(Vector3.Right).Normalized();
        Vector3 v = axis.Cross(u).Normalized();

        for (int i = 0; i < sides; i++)
        {
            float a0 = MathF.Tau * i / sides;
            float a1 = MathF.Tau * (i + 1) / sides;
            Vector3 d0 = u * MathF.Cos(a0) + v * MathF.Sin(a0);
            Vector3 d1 = u * MathF.Cos(a1) + v * MathF.Sin(a1);
            Vector3 midN = (d0 + d1).Normalized();
            Vector3 p00 = a + d0 * radius;
            Vector3 p01 = a + d1 * radius;
            Vector3 p10 = b + d0 * radius;
            Vector3 p11 = b + d1 * radius;
            AddQuad(tool, p00, p10, p11, p01, midN, col, col, col, col, rough, metal, 0.0f, 0.4f);
            AddTriangle(tool, b, p10, p11, axis, col, col, col, rough, metal, 0.0f, 0.4f);
            AddTriangle(tool, a, p01, p00, -axis, col, col, col, rough, metal, 0.0f, 0.4f);
        }
    }
}
