using System;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Expanded 11-species × 3 crown-shape procedural near volumetric tree meshes and
/// species-proportioned multi-angle impostors (spec 0079): beech, oak, spruce, Scots pine,
/// silver fir, birch, elm, ash, lime, orchard apple, and Lombardy poplar.
/// Every crown uses hybrid sub-bough + global crown normals and true crown-core vertex AO
/// so individual bough clusters catch directional light instead of shading as smooth spheres.
/// </summary>
public sealed partial class ForestAssets
{
    private ArrayMesh?[,] _speciesNearLod0 = new ArrayMesh?[0, 0];
    private ArrayMesh?[] _speciesNearImpostor = Array.Empty<ArrayMesh?>();
    private ArrayMesh?[] _speciesMid = Array.Empty<ArrayMesh?>();

    public ArrayMesh? NearLod0Variant(int speciesIndex, int variant)
    {
        if ((uint)speciesIndex >= (uint)_speciesNearLod0.GetLength(0))
        {
            return null;
        }

        int v = (uint)variant < (uint)_speciesNearLod0.GetLength(1) ? variant : 0;
        return _speciesNearLod0[speciesIndex, v];
    }

    public ArrayMesh? NearImpostorSpecies(int speciesIndex) =>
        (uint)speciesIndex < (uint)_speciesNearImpostor.Length ? _speciesNearImpostor[speciesIndex] : null;

    public ArrayMesh? MidSpeciesMesh(int speciesIndex) =>
        (uint)speciesIndex < (uint)_speciesMid.Length ? _speciesMid[speciesIndex] : null;

    private void BuildExpandedSpeciesMeshes()
    {
        int total = ForestSpeciesCatalog.TotalSpeciesCount;
        int variants = ForestSpeciesCatalog.CrownVariantCount;
        _speciesNearLod0 = new ArrayMesh?[total, variants];
        _speciesNearImpostor = new ArrayMesh?[total];
        _speciesMid = new ArrayMesh?[total];

        for (int s = 0; s < total; s++)
        {
            ref readonly ForestSpeciesProfile profile = ref ForestSpeciesCatalog.GetProfile(s);
            for (int v = 0; v < variants; v++)
            {
                ArrayMesh near = BuildSpeciesNear(in profile, v);
                if (near.GetSurfaceCount() > 0)
                {
                    near.SurfaceSetMaterial(0, _trunkMaterial);
                }
                if (near.GetSurfaceCount() > 1)
                {
                    near.SurfaceSetMaterial(1, _leafMaterial);
                }
                _speciesNearLod0[s, v] = near;
            }

            // NearImpostor (380-2000 m): 3-plane star (0/60/120 deg) + angled crown dome cap
            // for volumetric depth from every azimuth and dive angle. Coconut palms use a
            // lightweight 3D palm-star silhouette with impostor-range fade distances so
            // coastal palms stay unmistakable to 2 km.
            if (s == ForestSpeciesCatalog.CoconutPalm
                && _trunkMaterial is not null
                && _leafMaterial is not null)
            {
                ArrayMesh palmImp = BuildCoconutPalmImpostor(in profile);
                var palmImpTrunk = (ShaderMaterial)_trunkMaterial.Duplicate();
                palmImpTrunk.SetShaderParameter("fade_start", MidHandoverStart);
                palmImpTrunk.SetShaderParameter("fade_end", MidHandoverEnd);
                var palmImpLeaf = (ShaderMaterial)_leafMaterial.Duplicate();
                palmImpLeaf.SetShaderParameter("fade_start", MidHandoverStart);
                palmImpLeaf.SetShaderParameter("fade_end", MidHandoverEnd);
                if (palmImp.GetSurfaceCount() > 0)
                    palmImp.SurfaceSetMaterial(0, palmImpTrunk);
                if (palmImp.GetSurfaceCount() > 1)
                    palmImp.SurfaceSetMaterial(1, palmImpLeaf);
                _speciesNearImpostor[s] = palmImp;
            }
            else
            {
                _speciesNearImpostor[s] = BuildSpeciesImpostor(
                    in profile, _impostorColumns, _nearImpostorMaterial, sidePlanes: 3, topCap: true);
            }
            // Mid (1800-8000 m): lean 2-plane crossed billboard matching species silhouette.
            _speciesMid[s] = BuildSpeciesImpostor(
                in profile, _impostorColumns, _midImpostorMaterial, sidePlanes: 2, topCap: false);
        }

        // Preserve legacy accessors mapped cleanly to the upgraded 11-species meshes.
        for (int i = 0; i < SpeciesCount; i++)
        {
            _nearLod0[i] = _speciesNearLod0[i, 0];
            _nearImpostor[i] = _speciesNearImpostor[i];
            _mid[i] = _speciesMid[i];
        }

        _poplarNearLod0 = _speciesNearLod0[ForestSpeciesCatalog.Poplar, 0];
        _poplarNearImpostor = _speciesNearImpostor[ForestSpeciesCatalog.Poplar];
        _poplarMid = _speciesMid[ForestSpeciesCatalog.Poplar];
    }

    private static Color ExpandedBarkColour(int speciesIndex) => speciesIndex switch
    {
        ForestSpeciesCatalog.Birch => new Color(0.78f, 0.76f, 0.71f),
        ForestSpeciesCatalog.ScotsPine => new Color(0.54f, 0.31f, 0.18f),
        ForestSpeciesCatalog.Spruce or ForestSpeciesCatalog.SilverFir => new Color(0.28f, 0.21f, 0.15f),
        ForestSpeciesCatalog.Beech => new Color(0.46f, 0.44f, 0.41f),
        ForestSpeciesCatalog.Ash => new Color(0.44f, 0.41f, 0.36f),
        ForestSpeciesCatalog.Elm => new Color(0.30f, 0.24f, 0.19f),
        ForestSpeciesCatalog.Lime => new Color(0.35f, 0.30f, 0.24f),
        ForestSpeciesCatalog.OrchardApple => new Color(0.34f, 0.27f, 0.21f),
        ForestSpeciesCatalog.Poplar => new Color(0.32f, 0.29f, 0.24f),
        ForestSpeciesCatalog.CoconutPalm => new Color(0.49f, 0.43f, 0.35f),
        ForestSpeciesCatalog.TropicalEmergent => new Color(0.38f, 0.33f, 0.27f),
        ForestSpeciesCatalog.TropicalCanopy => new Color(0.30f, 0.26f, 0.21f),
        ForestSpeciesCatalog.TropicalMangrove => new Color(0.28f, 0.23f, 0.18f),
        _ => new Color(0.31f, 0.24f, 0.18f),
    };

    private static Color SpeciesVertexTint(int speciesIndex, int variant)
    {
        float vShift = variant == 0 ? 1.0f : (variant == 1 ? 0.96f : 1.04f);
        return speciesIndex switch
        {
            ForestSpeciesCatalog.Elm => new Color(0.94f * vShift, 0.98f * vShift, 0.92f * vShift),
            ForestSpeciesCatalog.Ash => new Color(1.02f * vShift, 1.04f * vShift, 0.92f * vShift),
            ForestSpeciesCatalog.Lime => new Color(1.00f * vShift, 1.03f * vShift, 0.90f * vShift),
            ForestSpeciesCatalog.OrchardApple => new Color(0.97f * vShift, 0.98f * vShift, 0.94f * vShift),
            ForestSpeciesCatalog.Poplar => new Color(1.06f * vShift, 1.06f * vShift, 0.90f * vShift),
            // Vibrant humid South Pacific tropical greens: sunlit yellow-emerald palm fronds,
            // deep saturated rainforest canopy, and dark coastal mangrove jade.
            ForestSpeciesCatalog.CoconutPalm => new Color(0.96f * vShift, 1.12f * vShift, 0.78f * vShift),
            ForestSpeciesCatalog.TropicalEmergent => new Color(0.76f * vShift, 1.04f * vShift, 0.74f * vShift),
            ForestSpeciesCatalog.TropicalCanopy => new Color(0.66f * vShift, 0.98f * vShift, 0.68f * vShift),
            ForestSpeciesCatalog.TropicalMangrove => new Color(0.58f * vShift, 0.88f * vShift, 0.64f * vShift),
            _ => new Color(vShift, vShift, vShift),
        };
    }

    private static float ExpandedCrownSpread(int speciesIndex) => speciesIndex switch
    {
        ForestSpeciesCatalog.Spruce or ForestSpeciesCatalog.SilverFir => 1.44f,
        ForestSpeciesCatalog.Poplar => 1.04f,
        ForestSpeciesCatalog.OrchardApple => 1.18f,
        ForestSpeciesCatalog.CoconutPalm => 1.12f,
        ForestSpeciesCatalog.TropicalEmergent => 1.42f,
        ForestSpeciesCatalog.TropicalCanopy => 1.38f,
        ForestSpeciesCatalog.TropicalMangrove => 1.28f,
        ForestSpeciesCatalog.Elm => 1.30f,
        ForestSpeciesCatalog.Ash => 1.24f,
        ForestSpeciesCatalog.Lime => 1.32f,
        _ => 1.34f,
    };

    private static ArrayMesh BuildSpeciesNear(in ForestSpeciesProfile profile, int variant)
    {
        var trunk = new SurfaceTool();
        trunk.Begin(Mesh.PrimitiveType.Triangles);
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        uint seed = (0x9E3779B9u * (uint)(profile.Index + 1))
            ^ (0x85EBCA6Bu * (uint)(variant + 3))
            ^ 0xC2B2AE35u;
        var rng = new Rng(seed);

        float height = (float)profile.HeightMeters * (variant == 1 ? 0.95f : (variant == 2 ? 1.06f : 1.0f));
        float crownWidth = (float)profile.CrownWidthMeters * ExpandedCrownSpread(profile.Index)
            * (variant == 1 ? 1.09f : (variant == 2 ? 0.92f : 1.0f));
        float trunkFrac = (float)profile.TrunkFraction;
        float trunkHeight = height * trunkFrac;
        float crownHeight = height - trunkHeight;
        float trunkRadius = (float)profile.TrunkRadiusMeters;
        Color bark = ExpandedBarkColour(profile.Index);
        Color barkBase = new Color(bark.R * 0.68f, bark.G * 0.68f, bark.B * 0.68f);
        Color tint = SpeciesVertexTint(profile.Index, variant);

        // Bury trunk 0.55 m below origin so trees on sloped hillsides never float.
        var stemStart = new Vector3(0.0f, -0.55f, 0.0f);
        var crownCenter = new Vector3(0.0f, trunkHeight + crownHeight * 0.48f, 0.0f);
        int baseCell = profile.LeafAtlasBaseCell;

        switch (profile.Index)
        {
            case ForestSpeciesCatalog.Spruce:
            case ForestSpeciesCatalog.SilverFir:
                AddTaperedCylinder(trunk, stemStart, new Vector3(0.0f, height * 0.88f, 0.0f),
                    trunkRadius, trunkRadius * 0.25f, 5, barkBase, bark);
                BuildConiferSpireVariant(leaves, profile.Index == ForestSpeciesCatalog.SilverFir,
                    crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.ScotsPine:
                AddPineTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius, height, barkBase, bark, variant, ref rng);
                BuildScotsPineCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.Poplar:
                AddTaperedCylinder(trunk, stemStart, new Vector3(0.0f, height * 0.88f, 0.0f),
                    trunkRadius, trunkRadius * 0.25f, 5, barkBase, bark);
                BuildPoplarVariantCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.Birch:
                BuildBirchTrunkAndCrown(trunk, leaves, stemStart, crownWidth, crownCenter,
                    trunkHeight, crownHeight, height, trunkRadius, barkBase, bark, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.Elm:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 4, steepLimbs: true, barkBase, bark, variant, ref rng);
                BuildElmVaseCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.Ash:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 4, steepLimbs: true, barkBase, bark, variant, ref rng);
                BuildAshAiryCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.Lime:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 4, steepLimbs: false, barkBase, bark, variant, ref rng);
                BuildLimeHeartCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.OrchardApple:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 4, steepLimbs: false, barkBase, bark, variant, ref rng);
                BuildOrchardAppleCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.CoconutPalm:
                BuildCoconutPalmTrunkAndCrown(trunk, leaves, stemStart, crownWidth, height, trunkRadius, barkBase, bark, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.TropicalEmergent:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 5, steepLimbs: false, barkBase, bark, variant, ref rng);
                BuildTropicalEmergentCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.TropicalCanopy:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 5, steepLimbs: false, barkBase, bark, variant, ref rng);
                BuildTropicalCanopyCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            case ForestSpeciesCatalog.TropicalMangrove:
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 4, steepLimbs: false, barkBase, bark, variant, ref rng);
                BuildTropicalMangroveCrown(leaves, crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;

            default:
                // Oak (1) and Beech (0): rich 5-6 sub-bough multi-cluster crowns with 3 distinct forms.
                AddBroadleafTrunkAndLimbs(trunk, stemStart, trunkHeight, crownWidth, trunkRadius,
                    limbCount: 4, steepLimbs: profile.Index == ForestSpeciesCatalog.Beech, barkBase, bark, variant, ref rng);
                BuildOakOrBeechCrown(leaves, isOak: profile.Index == ForestSpeciesCatalog.Oak,
                    crownWidth, crownCenter, trunkHeight, crownHeight, height, baseCell, variant, tint, ref rng);
                break;
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, trunk, null);
        AddSurface(mesh, leaves, null);
        return mesh;
    }

    private static void AddBroadleafTrunkAndLimbs(
        SurfaceTool trunk, Vector3 stemStart, float trunkHeight, float crownWidth,
        float trunkRadius, int limbCount, bool steepLimbs, Color barkBase, Color bark, int variant, ref Rng rng)
    {
        float leanX = variant == 2 ? (rng.NextFloat() - 0.5f) * 0.65f : 0.0f;
        float leanZ = variant == 2 ? (rng.NextFloat() - 0.5f) * 0.65f : 0.0f;
        var stemTop = new Vector3(leanX, trunkHeight + crownWidth * 0.24f, leanZ);
        AddTaperedCylinder(trunk, stemStart, stemTop, trunkRadius * 1.15f, trunkRadius * 0.36f, 5, barkBase, bark);

        for (int i = 0; i < limbCount; i++)
        {
            float angle = Mathf.Tau * (i + 0.32f * rng.NextFloat()) / limbCount;
            float y0 = trunkHeight * (0.68f + 0.28f * (i / (float)Math.Max(1, limbCount)));
            float reach = crownWidth * (steepLimbs ? 0.22f : 0.30f) * (0.85f + 0.30f * rng.NextFloat());
            float rise = crownWidth * (steepLimbs ? 0.34f : 0.20f) * (0.82f + 0.36f * rng.NextFloat());
            var start = new Vector3(leanX * 0.5f, y0, leanZ * 0.5f);
            var end = start + new Vector3(Mathf.Cos(angle) * reach, rise, Mathf.Sin(angle) * reach);
            AddTaperedCylinder(trunk, start, end, trunkRadius * 0.36f, trunkRadius * 0.13f, 3, bark, bark);
        }
    }

    private static void AddPineTrunkAndLimbs(
        SurfaceTool trunk, Vector3 stemStart, float trunkHeight, float crownWidth,
        float trunkRadius, float height, Color barkBase, Color bark, int variant, ref Rng rng)
    {
        float bendX = variant == 2 ? 0.9f : (variant == 1 ? -0.45f : 0.15f);
        var midTrunk = new Vector3(bendX * 0.5f, trunkHeight * 0.85f, 0.0f);
        var topTrunk = new Vector3(bendX, height * 0.82f, 0.0f);
        Color lowerBark = new Color(barkBase.R * 0.72f, barkBase.G * 0.68f, barkBase.B * 0.66f);
        AddTaperedCylinder(trunk, stemStart, midTrunk, trunkRadius * 1.1f, trunkRadius * 0.68f, 5, lowerBark, bark);
        AddTaperedCylinder(trunk, midTrunk, topTrunk, trunkRadius * 0.68f, trunkRadius * 0.30f, 5, bark, bark);
        for (int i = 0; i < 3; i++)
        {
            float a = Mathf.Tau * (i + 0.3f * rng.NextFloat()) / 3.0f;
            var start = new Vector3(bendX * 0.8f, trunkHeight + (height - trunkHeight) * (0.20f + 0.22f * i), 0.0f);
            var end = start + new Vector3(Mathf.Cos(a) * crownWidth * 0.32f, 1.4f, Mathf.Sin(a) * crownWidth * 0.32f);
            AddTaperedCylinder(trunk, start, end, trunkRadius * 0.28f, trunkRadius * 0.11f, 3, bark, bark);
        }
    }

    private static void BuildOakOrBeechCrown(
        SurfaceTool leaves, bool isOak, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        float halfW = crownWidth * 0.5f;
        int lobeCount = variant == 1 ? 6 : 5;
        float squash = isOak ? 0.76f : 0.94f;
        float asymX = variant == 2 ? halfW * 0.20f : 0.0f;

        for (int l = 0; l < lobeCount; l++)
        {
            Vector3 c;
            float rx, ry, rz;
            if (l == lobeCount - 1)
            {
                c = new Vector3(asymX * 0.6f + (rng.NextFloat() - 0.5f) * halfW * 0.24f,
                    trunkHeight + crownHeight * (isOak ? 0.72f : 0.78f),
                    (rng.NextFloat() - 0.5f) * halfW * 0.24f);
                rx = halfW * (isOak ? 0.64f : 0.60f);
                ry = crownHeight * 0.30f * squash;
                rz = halfW * (isOak ? 0.60f : 0.58f);
            }
            else if (variant == 1 && l == lobeCount - 2)
            {
                // Twin-crown offset upper bough dome.
                float a2 = 2.1f + rng.NextFloat() * 0.5f;
                c = new Vector3(Mathf.Cos(a2) * halfW * 0.42f, trunkHeight + crownHeight * 0.64f, Mathf.Sin(a2) * halfW * 0.42f);
                rx = halfW * 0.56f;
                ry = crownHeight * 0.28f * squash;
                rz = halfW * 0.54f;
            }
            else
            {
                int ring = variant == 1 ? lobeCount - 2 : lobeCount - 1;
                float ang = Mathf.Tau * (l + 0.32f * rng.NextFloat()) / ring;
                float dist = halfW * (isOak ? 0.42f : 0.34f) * (0.82f + 0.32f * rng.NextFloat());
                float hFrac = (isOak ? 0.22f : 0.26f) + 0.32f * ((l & 1) * 0.65f + 0.35f * rng.NextFloat());
                c = new Vector3(Mathf.Cos(ang) * dist + asymX * (l == 0 ? 0.6f : 0.0f),
                    trunkHeight + crownHeight * hFrac,
                    Mathf.Sin(ang) * dist);
                rx = halfW * (0.56f + 0.16f * rng.NextFloat());
                ry = crownHeight * (0.28f + 0.09f * rng.NextFloat()) * squash;
                rz = halfW * (0.54f + 0.16f * rng.NextFloat());
            }

            AddClusteredLobe(leaves, c, rx, ry, rz, crownCenter, trunkHeight, height, halfW,
                baseCell + (l & 1), ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 11, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: baseCell + 1, minElev: 0.10f, maxElev: 0.90f, widthBias: 1.0f, tint, ref rng);
    }

    private static void BuildElmVaseCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Classic 1940s English/Normandy elm: tall vase flaring wide at 65-85% height
        // with one bold asymmetrical outer plume and lower drooping shoulder cluster.
        float halfW = crownWidth * 0.5f;
        (float ang, float rFrac, float hFrac, float rxF, float ryF)[] lobes =
        {
            (0.4f,  0.34f, 0.28f, 0.48f, 0.24f),
            (2.4f,  0.36f, 0.38f, 0.50f, 0.26f),
            (4.5f,  0.46f, 0.54f, 0.58f, 0.30f),
            (1.2f,  0.52f, 0.68f, 0.62f, 0.30f),
            (3.7f,  0.44f, 0.74f, 0.58f, 0.28f),
            (0.0f,  0.14f, 0.86f, 0.52f, 0.22f),
        };
        float rot = variant * 1.15f;
        for (int i = 0; i < lobes.Length; i++)
        {
            var lb = lobes[i];
            float a = lb.ang + rot + (rng.NextFloat() - 0.5f) * 0.25f;
            float r = halfW * lb.rFrac * (variant == 1 && i == 3 ? 1.22f : 1.0f);
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * lb.hFrac, Mathf.Sin(a) * r);
            AddClusteredLobe(leaves, c, halfW * lb.rxF, crownHeight * lb.ryF, halfW * lb.rxF * 0.94f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1), ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 11, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: 2, minElev: 0.20f, maxElev: 0.94f, widthBias: 1.04f, tint, ref rng);
    }

    private static void BuildAshAiryCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int variant, Color tint, ref Rng rng)
    {
        // Tall airy ash: spaced feathered sub-crowns letting sky peek through bough gaps.
        float halfW = crownWidth * 0.5f;
        int lobes = 5;
        for (int i = 0; i < lobes; i++)
        {
            float a = i * 2.3999632f + variant * 0.9f;
            float hFrac = 0.28f + 0.54f * (i / (float)(lobes - 1));
            float r = halfW * (i == lobes - 1 ? 0.16f : 0.44f);
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * hFrac, Mathf.Sin(a) * r);
            float rx = halfW * (0.48f + 0.10f * rng.NextFloat());
            float ry = crownHeight * (0.24f + 0.06f * rng.NextFloat());
            int cell = (i & 1) == 0 ? 10 : 0; // blend airy pinnate cell 10 with broadleaf cell 0
            AddClusteredLobe(leaves, c, rx, ry, rx * 0.92f, crownCenter, trunkHeight, height, halfW, cell, ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 12, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            cellPrimary: 10, cellAlt: 11, minElev: 0.18f, maxElev: 0.92f, widthBias: 0.94f, tint, ref rng);
    }

    private static void BuildLimeHeartCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Dense broad-skirted heart/pyramidal dome reaching low over the trunk.
        float halfW = crownWidth * 0.5f;
        (float hFrac, float ringR, float lobeW, float lobeH, int count)[] tiers =
        {
            (0.22f, 0.42f, 0.58f, 0.26f, 3),
            (0.54f, 0.30f, 0.56f, 0.28f, 2),
            (0.80f, 0.08f, 0.46f, 0.24f, 1),
        };
        int idx = 0;
        foreach (var tier in tiers)
        {
            for (int k = 0; k < tier.count; k++)
            {
                float a = Mathf.Tau * k / tier.count + idx * 0.7f + variant * 0.8f;
                var c = new Vector3(Mathf.Cos(a) * halfW * tier.ringR,
                    trunkHeight + crownHeight * tier.hFrac,
                    Mathf.Sin(a) * halfW * tier.ringR);
                AddClusteredLobe(leaves, c, halfW * tier.lobeW, crownHeight * tier.lobeH, halfW * tier.lobeW,
                    crownCenter, trunkHeight, height, halfW, baseCell + (idx & 1), ref rng, tint);
                idx++;
            }
        }

        AddOuterCrownTufts(leaves, 10, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: 0, minElev: 0.08f, maxElev: 0.90f, widthBias: 0.98f, tint, ref rng);
    }

    private static void BuildBirchTrunkAndCrown(
        SurfaceTool trunk, SurfaceTool leaves, Vector3 stemStart, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, float trunkRadius,
        Color barkBase, Color bark, int baseCell, int variant, Color tint, ref Rng rng)
    {
        if (variant == 1)
        {
            // Twin-stemmed silver birch.
            AddTaperedCylinder(trunk, stemStart, new Vector3(-0.75f, height * 0.74f, 0.25f),
                trunkRadius * 0.92f, trunkRadius * 0.24f, 5, barkBase, bark);
            AddTaperedCylinder(trunk, stemStart, new Vector3(0.85f, height * 0.66f, -0.30f),
                trunkRadius * 0.82f, trunkRadius * 0.22f, 5, barkBase, bark);
        }
        else
        {
            AddTaperedCylinder(trunk, stemStart, new Vector3(variant == 2 ? 0.5f : 0.0f, height * 0.78f, 0.0f),
                trunkRadius, trunkRadius * 0.24f, 5, barkBase, bark);
        }

        float halfW = crownWidth * 0.5f;
        for (int i = 0; i < 4; i++)
        {
            float frac = i / 3.0f;
            float a = i * 2.1f + variant;
            float r = halfW * (0.34f - 0.20f * frac);
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * (0.22f + 0.58f * frac), Mathf.Sin(a) * r);
            float rx = halfW * (0.62f - 0.16f * frac);
            float ry = crownHeight * 0.28f;
            AddClusteredLobe(leaves, c, rx, ry, rx, crownCenter, trunkHeight, height, halfW,
                baseCell + (i & 1), ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 10, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: baseCell + 1, minElev: 0.10f, maxElev: 0.92f, widthBias: 0.90f, tint, ref rng);
    }

    private static void BuildOrchardAppleCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Low wide gnarled Normandy/Kent orchard apple tree (~9 m tall, broad rounded spreading crown).
        float halfW = crownWidth * 0.5f;
        for (int i = 0; i < 5; i++)
        {
            float a = i * 2.3999632f + variant * 1.1f;
            float r = i == 4 ? halfW * 0.12f : halfW * (0.44f + 0.10f * rng.NextFloat());
            float hFrac = i == 4 ? 0.68f : 0.28f + 0.24f * (i & 1);
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * hFrac, Mathf.Sin(a) * r);
            AddClusteredLobe(leaves, c, halfW * 0.58f, crownHeight * 0.34f, halfW * 0.56f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1), ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 9, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: 0, minElev: 0.12f, maxElev: 0.88f, widthBias: 1.05f, tint, ref rng);
    }

    private static void BuildScotsPineCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Flattened irregular horizontal bough pads high atop a tall reddish bole.
        float halfW = crownWidth * 0.5f;
        float bendX = variant == 2 ? 0.9f : (variant == 1 ? -0.45f : 0.15f);
        int pads = variant == 1 ? 5 : 4;
        for (int i = 0; i < pads; i++)
        {
            float a = i * 2.3999632f + variant * 0.8f;
            float r = i == pads - 1 ? halfW * 0.16f : halfW * (0.42f + 0.14f * rng.NextFloat());
            float hFrac = i == pads - 1 ? 0.78f : 0.32f + 0.34f * (i / (float)Math.Max(1, pads - 1));
            var c = new Vector3(bendX + Mathf.Cos(a) * r, trunkHeight + crownHeight * hFrac, Mathf.Sin(a) * r);
            AddClusteredLobe(leaves, c, halfW * 0.62f, crownHeight * 0.20f, halfW * 0.60f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1), ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 9, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: baseCell + 1, minElev: 0.24f, maxElev: 0.90f, widthBias: 1.02f, tint, ref rng);
    }

    private static void BuildConiferSpireVariant(
        SurfaceTool leaves, bool isFir, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        float halfW = crownWidth * 0.5f;
        int tiers = isFir ? 6 : 5;
        for (int tier = 0; tier < tiers; tier++)
        {
            float t = tier / (float)tiers;
            float yBase = trunkHeight + crownHeight * (0.02f + 0.82f * t);
            float yPeak = trunkHeight + crownHeight * MathF.Min(1.0f, (isFir ? 0.22f : 0.27f) + 0.78f * t);
            float taper = isFir ? (1.0f - 0.66f * t) : (1.14f - 0.84f * t);
            float skirtR = halfW * taper * (variant == 1 ? 1.08f : (variant == 2 ? 0.90f : 1.0f));
            float twist = tier * 0.68f + variant * 0.55f + rng.NextFloat() * 0.2f;
            AddConiferSkirtCone(leaves, yBase, yPeak, skirtR, twist,
                crownCenter, trunkHeight, height, halfW, baseCell + (tier & 1), ref rng);
        }

        if (isFir)
        {
            // Characteristic flattened "stork's nest" top crest on mature European silver fir.
            AddClusteredLobe(leaves, new Vector3(0.0f, trunkHeight + crownHeight * 0.93f, 0.0f),
                halfW * 0.34f, crownHeight * 0.08f, halfW * 0.34f,
                crownCenter, trunkHeight, height, halfW, baseCell, ref rng, tint);
        }

        int boughCards = 8;
        for (int i = 0; i < boughCards; i++)
        {
            float t = (i + 0.5f) / boughCards;
            float y = trunkHeight + crownHeight * (0.06f + 0.84f * t);
            float rad = halfW * (0.86f - 0.66f * t) * (0.80f + 0.28f * rng.NextFloat());
            float ang = i * 2.3999632f + variant * 0.9f + rng.NextFloat() * 0.35f;
            var pos = new Vector3(Mathf.Cos(ang) * rad, y, Mathf.Sin(ang) * rad);
            Vector3 cardNormal = new Vector3(Mathf.Cos(ang) * 0.62f, 0.76f, Mathf.Sin(ang) * 0.62f).Normalized();
            float size = crownWidth * (0.46f - 0.22f * t) * (0.88f + 0.22f * rng.NextFloat());
            AddCrownTuftCard(leaves, pos, cardNormal, size, size * 0.88f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1),
                rng.NextFloat() * Mathf.Tau, tint);
        }
    }

    private static void BuildPoplarVariantCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int variant, Color tint, ref Rng rng)
    {
        float halfW = crownWidth * 0.5f;
        (float elevFrac, float widthFrac, float heightFrac)[] lobeSpecs =
        {
            (0.16f, 0.86f, 0.20f),
            (0.36f, 1.02f, 0.22f),
            (0.56f, 0.94f, 0.22f),
            (0.76f, 0.72f, 0.20f),
            (0.90f, 0.44f, 0.14f),
        };
        for (int i = 0; i < lobeSpecs.Length; i++)
        {
            (float elevFrac, float widthFrac, float heightFrac) = lobeSpecs[i];
            float ang = i * 2.3999632f + variant * 1.1f;
            float offR = halfW * (variant == 1 ? 0.20f : 0.12f) * widthFrac;
            var center = new Vector3(Mathf.Cos(ang) * offR, trunkHeight + crownHeight * elevFrac, Mathf.Sin(ang) * offR);
            float rx = halfW * widthFrac * (0.94f + 0.12f * rng.NextFloat());
            float ry = crownHeight * heightFrac;
            AddClusteredLobe(leaves, center, rx, ry, rx, crownCenter, trunkHeight, height, halfW,
                i == 4 ? 0 : (i & 1), ref rng, tint);
        }

        AddOuterCrownTufts(leaves, 10, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            cellPrimary: 0, cellAlt: 1, minElev: 0.08f, maxElev: 0.92f, widthBias: 1.40f, tint, ref rng);
    }

    private static void BuildCoconutPalmTrunkAndCrown(
        SurfaceTool trunk, SurfaceTool leaves, Vector3 stemStart, float crownWidth,
        float height, float trunkRadius, Color barkBase, Color bark, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Curved slender coastal coconut palm trunk (4 segments leaning naturally toward sea/breeze).
        float leanAngle = variant == 0 ? 0.4f : (variant == 1 ? 2.5f : 4.6f);
        float leanDist = (variant == 1 ? 2.6f : (variant == 2 ? 1.9f : 1.3f));
        Vector3 leanDir = new Vector3(Mathf.Cos(leanAngle), 0.0f, Mathf.Sin(leanAngle));
        float topY = height * 0.86f;
        const int segs = 4;
        Vector3 prev = stemStart;
        float prevR = trunkRadius * 1.45f;
        for (int s = 1; s <= segs; s++)
        {
            float t = s / (float)segs;
            float curve = t * t * leanDist;
            Vector3 next = leanDir * curve + new Vector3(0.0f, Mathf.Lerp(stemStart.Y, topY, t), 0.0f);
            float nextR = Mathf.Lerp(trunkRadius * 1.25f, trunkRadius * 0.62f, t);
            AddTaperedCylinder(trunk, prev, next, prevR, nextR, 5, s == 1 ? barkBase : bark, bark);
            prev = next;
            prevR = nextR;
        }

        // Small coconut cluster tucked beneath the frond crown.
        Vector3 apex = prev;
        Color nutCol = new Color(0.32f, 0.25f, 0.14f);
        AddTaperedCylinder(trunk, apex + new Vector3(0.0f, -0.55f, 0.0f), apex + new Vector3(0.0f, 0.15f, 0.0f),
            trunkRadius * 1.55f, trunkRadius * 0.95f, 5, nutCol, nutCol);

        // Radiant star-rosette of 10 bold arching pinnate palm fronds (upper upright + drooping outer).
        float frondLen = crownWidth * 0.78f;
        Vector3 crownCenter = apex + new Vector3(0.0f, 0.8f, 0.0f);
        for (int f = 0; f < 10; f++)
        {
            bool upper = f < 4;
            float az = (upper ? (Mathf.Tau * f / 4.0f) : (Mathf.Tau * (f - 4) / 6.0f + 0.38f))
                + variant * 0.55f + (rng.NextFloat() - 0.5f) * 0.16f;
            Vector3 dir = new Vector3(Mathf.Cos(az), 0.0f, Mathf.Sin(az));
            float midRise = upper ? frondLen * 0.48f : frondLen * 0.26f;
            float tipRise = upper ? frondLen * 0.12f : -frondLen * 0.42f;
            AddPalmFrondArch(leaves, apex, dir, frondLen, midRise, tipRise,
                halfWidth: frondLen * 0.23f, crownCenter, topY - 1.5f, height, frondLen,
                atlasCell: 2 + (f & 1), tint);
        }
    }

    private static void AddPalmFrondArch(
        SurfaceTool tool, Vector3 apex, Vector3 dir, float length,
        float midRise, float tipRise, float halfWidth,
        Vector3 crownCenter, float trunkHeight, float treeHeight, float crownHalfW,
        int atlasCell, Color tint)
    {
        Vector3 side = new Vector3(-dir.Z, 0.0f, dir.X);
        Vector3 p0 = apex;
        Vector3 p1 = apex + dir * (length * 0.52f) + new Vector3(0.0f, midRise, 0.0f);
        Vector3 p2 = apex + dir * length + new Vector3(0.0f, tipRise, 0.0f);
        Vector3 droop = new Vector3(0.0f, -halfWidth * 0.42f, 0.0f);

        (float u0, float v0, float u1, float v1) = AtlasCellUv(atlasCell, coreOnly: true);
        float vMid = 0.5f * (v0 + v1);
        float crownH = treeHeight - trunkHeight;

        Vector3 a0 = p0 - side * (halfWidth * 0.45f);
        Vector3 b0 = p0 + side * (halfWidth * 0.45f);
        Vector3 a1 = p1 - side * halfWidth + droop;
        Vector3 b1 = p1 + side * halfWidth + droop;
        Vector3 a2 = p2 - side * (halfWidth * 0.24f) + droop * 1.5f;
        Vector3 b2 = p2 + side * (halfWidth * 0.24f) + droop * 1.5f;

        // Emit both upper and lower faces so arching palm fronds remain lush from every elevation angle.
        EmitCrownVertex(tool, a0, new Vector2(u0, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b0, new Vector2(u1, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b1, new Vector2(u1, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a0, new Vector2(u0, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b1, new Vector2(u1, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a1, new Vector2(u0, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b0, new Vector2(u1, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a0, new Vector2(u0, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b1, new Vector2(u1, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b1, new Vector2(u1, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a0, new Vector2(u0, v1), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a1, new Vector2(u0, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);

        EmitCrownVertex(tool, a1, new Vector2(u0, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b1, new Vector2(u1, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b2, new Vector2(u1, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a1, new Vector2(u0, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b2, new Vector2(u1, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a2, new Vector2(u0, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b1, new Vector2(u1, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a1, new Vector2(u0, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b2, new Vector2(u1, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, b2, new Vector2(u1, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a1, new Vector2(u0, vMid), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
        EmitCrownVertex(tool, a2, new Vector2(u0, v0), crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, tint);
    }

    private static ArrayMesh BuildCoconutPalmImpostor(in ForestSpeciesProfile profile)
    {
        var trunk = new SurfaceTool();
        trunk.Begin(Mesh.PrimitiveType.Triangles);
        var leaves = new SurfaceTool();
        leaves.Begin(Mesh.PrimitiveType.Triangles);

        float height = (float)profile.HeightMeters;
        float crownWidth = (float)profile.CrownWidthMeters * ExpandedCrownSpread(profile.Index);
        float trunkRadius = MathF.Max(0.22f, (float)profile.TrunkRadiusMeters * 1.15f);
        Color barkBase = ExpandedBarkColour(profile.Index) * 0.78f;
        Color bark = ExpandedBarkColour(profile.Index);
        Color tint = SpeciesVertexTint(profile.Index, 0);

        float topY = height * 0.86f;
        Vector3 mid = new Vector3(0.75f, topY * 0.52f, 0.25f);
        Vector3 apex = new Vector3(1.85f, topY, 0.55f);
        AddTaperedCylinder(trunk, new Vector3(0.0f, -0.45f, 0.0f), mid, trunkRadius * 1.35f, trunkRadius * 0.92f, 4, barkBase, bark);
        AddTaperedCylinder(trunk, mid, apex, trunkRadius * 0.92f, trunkRadius * 0.60f, 4, bark, bark);

        float frondLen = crownWidth * 0.78f;
        Vector3 crownCenter = apex + new Vector3(0.0f, 0.6f, 0.0f);
        for (int f = 0; f < 7; f++)
        {
            float az = Mathf.Tau * f / 7.0f;
            Vector3 dir = new Vector3(Mathf.Cos(az), 0.0f, Mathf.Sin(az));
            float midRise = (f & 1) == 0 ? frondLen * 0.38f : frondLen * 0.22f;
            float tipRise = (f & 1) == 0 ? frondLen * 0.04f : -frondLen * 0.38f;
            AddPalmFrondArch(leaves, apex, dir, frondLen, midRise, tipRise,
                halfWidth: frondLen * 0.24f, crownCenter, topY - 1.2f, height, frondLen,
                atlasCell: 2 + (f & 1), tint);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, trunk, material: null);
        AddSurface(mesh, leaves, material: null);
        return mesh;
    }

    private static void BuildTropicalEmergentCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Towering South Pacific rainforest emergent (Terminalia / Pometia): broad multi-tier umbrella crown.
        float halfW = crownWidth * 0.5f;
        int mainLobes = 6;
        for (int i = 0; i < mainLobes; i++)
        {
            float a = Mathf.Tau * i / mainLobes + variant * 0.65f + rng.NextFloat() * 0.25f;
            float r = halfW * (0.44f + 0.16f * rng.NextFloat());
            float hFrac = 0.48f + 0.24f * (i % 2) + 0.08f * rng.NextFloat();
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * hFrac, Mathf.Sin(a) * r);
            AddClusteredLobe(leaves, c, halfW * 0.52f, crownHeight * 0.22f, halfW * 0.50f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1), ref rng, tint);
        }
        // Broad central sunlit umbrella dome capping the emergent crown.
        AddClusteredLobe(leaves, new Vector3(0.0f, trunkHeight + crownHeight * 0.80f, 0.0f),
            halfW * 0.56f, crownHeight * 0.20f, halfW * 0.56f,
            crownCenter, trunkHeight, height, halfW, baseCell, ref rng, tint);
        AddOuterCrownTufts(leaves, 11, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: baseCell + 1, minElev: 0.34f, maxElev: 0.94f, widthBias: 1.06f, tint, ref rng);
    }

    private static void BuildTropicalCanopyCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Dense humid rainforest hardwood: lush overlapping pillows forming continuous jungle canopy.
        float halfW = crownWidth * 0.5f;
        for (int i = 0; i < 6; i++)
        {
            float a = i * 2.3999632f + variant * 0.72f;
            float r = i == 5 ? halfW * 0.12f : halfW * (0.34f + 0.16f * rng.NextFloat());
            float hFrac = i == 5 ? 0.76f : 0.28f + 0.38f * (i / 5.0f);
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * hFrac, Mathf.Sin(a) * r);
            AddClusteredLobe(leaves, c, halfW * 0.56f, crownHeight * 0.28f, halfW * 0.54f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1), ref rng, tint);
        }
        AddOuterCrownTufts(leaves, 10, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: baseCell + 1, minElev: 0.18f, maxElev: 0.92f, widthBias: 1.04f, tint, ref rng);
    }

    private static void BuildTropicalMangroveCrown(
        SurfaceTool leaves, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height, int baseCell, int variant, Color tint, ref Rng rng)
    {
        // Low spreading dark-jade coastal mangrove / tidal thicket.
        float halfW = crownWidth * 0.5f;
        for (int i = 0; i < 5; i++)
        {
            float a = Mathf.Tau * i / 5.0f + variant * 0.8f;
            float r = halfW * (0.32f + 0.16f * rng.NextFloat());
            var c = new Vector3(Mathf.Cos(a) * r, trunkHeight + crownHeight * (0.36f + 0.22f * (i & 1)), Mathf.Sin(a) * r);
            AddClusteredLobe(leaves, c, halfW * 0.54f, crownHeight * 0.32f, halfW * 0.52f,
                crownCenter, trunkHeight, height, halfW, baseCell + (i & 1), ref rng, tint);
        }
        AddOuterCrownTufts(leaves, 8, crownWidth, crownCenter, trunkHeight, crownHeight, height,
            baseCell, cellAlt: baseCell + 1, minElev: 0.12f, maxElev: 0.86f, widthBias: 1.0f, tint, ref rng);
    }

    /// <summary>
    /// Volumetric 5-sided sub-bough dome with hybrid local-bough (55%) + global-crown (45%)
    /// normals and recessed interior core AO so individual boughs shade in 3D instead of as one ball.
    /// </summary>
    private static void AddClusteredLobe(
        SurfaceTool tool, Vector3 center, float rx, float ry, float rz,
        Vector3 crownCenter, float trunkHeight, float treeHeight, float crownHalfW,
        int atlasCell, ref Rng random, Color tint)
    {
        const int sides = 5;
        (float uMin, float vMin, float uMax, float vMax) = AtlasCellUv(atlasCell, coreOnly: true);
        float uMid = 0.5f * (uMin + uMax);
        float vMid = 0.5f * (vMin + vMax);
        float uRad = 0.48f * (uMax - uMin);
        float vRad = 0.48f * (vMax - vMin);

        Vector3 top = center + new Vector3(0.0f, ry, 0.0f);
        Vector3 bot = center + new Vector3(0.0f, -ry * 0.72f, 0.0f);
        var ring = new Vector3[sides];
        var ringUv = new Vector2[sides];
        float phase = random.NextFloat() * Mathf.Tau;
        for (int i = 0; i < sides; i++)
        {
            float a = phase + Mathf.Tau * i / sides;
            float j = 0.84f + 0.30f * random.NextFloat();
            float yOff = (random.NextFloat() - 0.5f) * ry * 0.28f;
            ring[i] = center + new Vector3(Mathf.Cos(a) * rx * j, yOff, Mathf.Sin(a) * rz * j);
            ringUv[i] = new Vector2(uMid + Mathf.Cos(a) * uRad, vMid + Mathf.Sin(a) * vRad);
        }

        Vector2 poleUv = new Vector2(uMid, vMid);
        float crownH = treeHeight - trunkHeight;
        for (int i = 0; i < sides; i++)
        {
            int next = (i + 1) % sides;
            EmitBoughVertex(tool, top, poleUv, center, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, 1.06f, tint);
            EmitBoughVertex(tool, ring[next], ringUv[next], center, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, 0.92f, tint);
            EmitBoughVertex(tool, ring[i], ringUv[i], center, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, 0.92f, tint);

            EmitBoughVertex(tool, bot, poleUv, center, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, 0.54f, tint);
            EmitBoughVertex(tool, ring[i], ringUv[i], center, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, 0.92f, tint);
            EmitBoughVertex(tool, ring[next], ringUv[next], center, crownCenter, trunkHeight, treeHeight, crownH, crownHalfW, 0.92f, tint);
        }
    }

    private static void EmitBoughVertex(
        SurfaceTool tool, Vector3 pos, Vector2 uv, Vector3 lobeCenter, Vector3 crownCenter,
        float trunkHeight, float treeHeight, float crownHeight, float crownHalfW, float lobeExposure, Color tint)
    {
        Vector3 localD = pos - lobeCenter;
        localD.Y += crownHeight * 0.08f;
        Vector3 localN = localD.LengthSquared() > 1e-4f ? localD.Normalized() : Vector3.Up;
        Vector3 globalN = CrownNormal(pos, crownCenter, crownHeight);
        Vector3 normal = (localN * 0.55f + globalN * 0.45f).Normalized();

        float radialFrac = MathF.Sqrt(pos.X * pos.X + pos.Z * pos.Z) / MathF.Max(1.0f, crownHalfW);
        float baseAo = CrownAo(pos.Y, trunkHeight, treeHeight, radialFrac);
        // Darken vertices tucked inside the central crown core vs sunlit outer boughs.
        float coreDepth = Mathf.Lerp(0.72f, 1.06f, Mathf.Clamp(radialFrac, 0.0f, 1.0f));
        float ao = Mathf.Clamp(baseAo * lobeExposure * coreDepth, 0.36f, 1.12f);
        AddVertex(tool, pos, normal, uv, new Color(ao * tint.R, ao * tint.G, ao * tint.B));
    }

    private static void AddOuterCrownTufts(
        SurfaceTool leaves, int count, float crownWidth, Vector3 crownCenter,
        float trunkHeight, float crownHeight, float height,
        int cellPrimary, int cellAlt, float minElev, float maxElev, float widthBias, Color tint, ref Rng rng)
    {
        float halfW = crownWidth * 0.5f;
        for (int f = 0; f < count; f++)
        {
            float frac = (f + 0.5f) / count;
            float elevFrac = Mathf.Lerp(minElev, maxElev, frac);
            float profile = Mathf.Sin(Mathf.Pi * (0.10f + 0.82f * elevFrac));
            float ang = f * 2.3999632f + rng.NextFloat() * 0.45f;
            float rad = halfW * (0.50f + 0.42f * profile) * (0.85f + 0.22f * rng.NextFloat());
            var pos = new Vector3(
                Mathf.Cos(ang) * rad,
                trunkHeight + crownHeight * elevFrac + (rng.NextFloat() - 0.5f) * crownHeight * 0.06f,
                Mathf.Sin(ang) * rad);
            Vector3 outDir = (pos - crownCenter).Normalized();
            Vector3 cardNormal = (outDir * 0.72f + Vector3.Up * 0.55f
                + new Vector3(rng.NextFloat() - 0.5f, 0.0f, rng.NextFloat() - 0.5f) * 0.35f).Normalized();
            float cardSize = crownWidth * (0.38f + 0.14f * rng.NextFloat()) * widthBias;
            int cell = (f & 1) == 0 ? cellPrimary : cellAlt;
            AddCrownTuftCard(leaves, pos, cardNormal, cardSize, cardSize * 0.92f,
                crownCenter, trunkHeight, height, halfW, cell,
                rng.NextFloat() * Mathf.Tau, tint);
        }
    }

    private static ArrayMesh BuildSpeciesImpostor(
        in ForestSpeciesProfile profile, int impostorColumns,
        Material? material, int sidePlanes, bool topCap)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        float height = (float)profile.HeightMeters;
        float spread = ExpandedCrownSpread(profile.Index);
        float effectiveCrown = (float)profile.CrownWidthMeters * spread;
        float trunkHeight = height * (float)profile.TrunkFraction;
        float crownHeight = height - trunkHeight;
        float width = profile.Index == ForestSpeciesCatalog.Poplar
            ? 6.0f
            : Mathf.Max((float)profile.CrownWidthMeters * 1.15f, height * 0.46f) * spread;
        var crownCenter = new Vector3(0.0f, trunkHeight + crownHeight * 0.46f, 0.0f);
        int col = Math.Min(profile.ImpostorAtlasColumn, impostorColumns - 1);

        for (int p = 0; p < sidePlanes; p++)
        {
            float angle = p * (Mathf.Pi / sidePlanes);
            var rightAxis = new Vector3(Mathf.Cos(angle), 0.0f, Mathf.Sin(angle));
            AddImpostorSideQuad(tool, rightAxis, height, width, crownCenter, crownHeight,
                col, impostorColumns, view: p & 1);
        }

        if (topCap)
        {
            float capY = trunkHeight + crownHeight * (profile.IsConifer ? 0.42f : 0.56f);
            float capSize = profile.Index == ForestSpeciesCatalog.Poplar
                ? 4.6f
                : effectiveCrown * (profile.IsConifer ? 1.10f : 1.18f);
            AddImpostorTopCap(tool, capY, capSize, crownCenter, crownHeight, col, impostorColumns);
        }

        var mesh = new ArrayMesh();
        AddSurface(mesh, tool, material);
        return mesh;
    }
}
