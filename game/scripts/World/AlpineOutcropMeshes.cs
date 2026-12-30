using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Project-original procedural ADR-0015 faceted angular rock outcrop meshes (Spec 0167):
/// five distinct geological archetypes (~60–140 triangles each) with flat/sharp dihedral normals,
/// verified Godot CW outward winding (<c>cull_back</c>), deep buried root skirts so steep-slope
/// rocks never float, and encoded vertex <c>COLOR</c> (<c>r</c>=cavity AO, <c>g</c>=upward ledge
/// snow/moss mask, <c>b</c>=per-facet mineral tonal variation).
/// </summary>
internal static class AlpineOutcropMeshes
{
    private sealed class FacetBuilder
    {
        private readonly List<Vector3> _verts = new(384);
        private readonly List<Vector3> _normals = new(384);
        private readonly List<Color> _colors = new(384);
        private int _facetIndex;

        public int TriangleCount => _verts.Count / 3;

        public void AddOutwardTri(
            Vector3 v0,
            Vector3 v1,
            Vector3 v2,
            Vector3 centroid,
            float cavityBias = 0.88f,
            float ledgeBoost = 0.0f)
        {
            // Godot front faces are clockwise (CW) when viewed from outside:
            // outward normal = (v2 - v0).Cross(v1 - v0).
            Vector3 rawN = (v2 - v0).Cross(v1 - v0);
            float lenSq = rawN.LengthSquared();
            if (lenSq < 1e-10f)
            {
                return;
            }

            Vector3 faceCenter = (v0 + v1 + v2) * (1.0f / 3.0f);
            if (rawN.Dot(faceCenter - centroid) < 0.0f)
            {
                (v1, v2) = (v2, v1);
                rawN = -rawN;
            }

            Vector3 n = rawN / MathF.Sqrt(lenSq);
            int fid = _facetIndex++;
            float facetVar = 0.28f + 0.68f * HashFacet(fid);
            float upLedge = Math.Clamp(SmoothStep(0.58f, 0.88f, n.Y) + ledgeBoost * SmoothStep(0.45f, 0.78f, n.Y), 0.0f, 1.0f);
            float overhangShade = n.Y < -0.10f ? 0.74f : 1.0f;

            EmitVertex(v0, n, cavityBias, overhangShade, upLedge, facetVar);
            EmitVertex(v1, n, cavityBias, overhangShade, upLedge, facetVar);
            EmitVertex(v2, n, cavityBias, overhangShade, upLedge, facetVar);
        }

        public void AddOutwardQuad(
            Vector3 a,
            Vector3 b,
            Vector3 c,
            Vector3 d,
            Vector3 centroid,
            bool flipDiag,
            float cavityBias = 0.88f,
            float ledgeBoost = 0.0f)
        {
            if (flipDiag)
            {
                AddOutwardTri(a, b, c, centroid, cavityBias, ledgeBoost);
                AddOutwardTri(a, c, d, centroid, cavityBias, ledgeBoost);
            }
            else
            {
                AddOutwardTri(a, b, d, centroid, cavityBias, ledgeBoost);
                AddOutwardTri(b, c, d, centroid, cavityBias, ledgeBoost);
            }
        }

        public void AddFacetedColumn(
            Vector3[][] rings,
            Vector3 topApex,
            bool hasTopApex,
            Vector3 bottomApex,
            Vector3 centroid,
            float sideCavity = 0.88f,
            float topCavity = 0.98f,
            float topLedgeBoost = 0.0f,
            int diagSeed = 0)
        {
            int ringCount = rings.Length;
            int sides = rings[0].Length;

            // Connect consecutive rings with alternating angular ridge diagonals.
            for (int r = 0; r < ringCount - 1; r++)
            {
                Vector3[] lower = rings[r];
                Vector3[] upper = rings[r + 1];
                float tierCav = sideCavity * (0.76f + 0.24f * ((r + 1.0f) / ringCount));
                for (int i = 0; i < sides; i++)
                {
                    int next = (i + 1) % sides;
                    bool flip = ((i + r + diagSeed) & 1) == 0;
                    AddOutwardQuad(lower[i], upper[i], upper[next], lower[next], centroid, flip, tierCav, 0.0f);
                }
            }

            // Cap top (either sharp apex spire or faceted flat/tilted cap).
            Vector3[] topRing = rings[ringCount - 1];
            if (hasTopApex)
            {
                for (int i = 0; i < sides; i++)
                {
                    int next = (i + 1) % sides;
                    AddOutwardTri(topRing[i], topApex, topRing[next], centroid, topCavity, topLedgeBoost);
                }
            }
            else
            {
                for (int i = 1; i < sides - 1; i++)
                {
                    AddOutwardTri(topRing[0], topRing[i], topRing[i + 1], centroid, topCavity, topLedgeBoost);
                }
            }

            // Close bottom root so back-face culling never exposes holes from below on sheer overhangs.
            Vector3[] botRing = rings[0];
            for (int i = 0; i < sides; i++)
            {
                int next = (i + 1) % sides;
                AddOutwardTri(botRing[next], bottomApex, botRing[i], centroid, 0.45f, 0.0f);
            }
        }

        public ArrayMesh Commit(Material material)
        {
            var mesh = new ArrayMesh();
            using var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, _verts.ToArray());
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, _normals.ToArray());
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, _colors.ToArray());
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            if (mesh.GetSurfaceCount() > 0)
            {
                mesh.SurfaceSetMaterial(0, material);
            }

            return mesh;
        }

        private void EmitVertex(
            Vector3 v,
            Vector3 n,
            float cavityBias,
            float overhangShade,
            float upLedge,
            float facetVar)
        {
            float rootAo = 0.46f + 0.54f * SmoothStep(-0.62f, 0.22f, v.Y);
            float ao = Math.Clamp(cavityBias * overhangShade * rootAo, 0.34f, 1.0f);
            _verts.Add(v);
            _normals.Add(n);
            _colors.Add(new Color(ao, upLedge, facetVar, 1.0f));
        }

        private static float SmoothStep(float e0, float e1, float x)
        {
            float t = Math.Clamp((x - e0) / (e1 - e0), 0.0f, 1.0f);
            return t * t * (3.0f - 2.0f * t);
        }

        private static float HashFacet(int idx)
        {
            uint h = (uint)(idx * 747796405 + 2891336453);
            h = ((h >> ((int)(h >> 28) + 4)) ^ h) * 277803737u;
            h ^= h >> 22;
            return (h & 0xFFFFu) / 65536.0f;
        }
    }

    internal static ArrayMesh BuildArchetypeMesh(AlpineOutcropArchetype archetype, Material material) => archetype switch
    {
        AlpineOutcropArchetype.CliffButtress => BuildCliffButtress(material),
        AlpineOutcropArchetype.RidgeTooth => BuildRidgeTooth(material),
        AlpineOutcropArchetype.StratifiedLedge => BuildStratifiedLedge(material),
        AlpineOutcropArchetype.TalusBoulder => BuildTalusBoulder(material),
        AlpineOutcropArchetype.MoorCrag => BuildMoorCrag(material),
        _ => BuildTalusBoulder(material),
    };

    /// <summary>
    /// Archetype 0: Asymmetric jagged angular vertical/diagonal cliff buttress rib (~110 tris).
    /// Local +Z is the proud jagged cliff prow jutting out from the wall; -Z &amp; -Y form the
    /// deep buried anchor root.
    /// </summary>
    private static ArrayMesh BuildCliffButtress(Material material)
    {
        var b = new FacetBuilder();

        // Primary tall dihedral rock rib (7-sided asymmetric cross-section with proud +Z prow & deep -Z anchor).
        float[] angles = { 0.0f, 0.72f, 1.58f, 2.48f, 3.22f, 4.18f, 5.26f };
        float[] rx =     { 0.46f, 0.50f, 0.54f, 0.48f, 0.50f, 0.56f, 0.44f };
        float[] rz =     { 0.68f, 0.52f, 0.42f, 0.68f, 0.74f, 0.60f, 0.48f };

        Vector3[][] mainRings =
        {
            BuildRing(angles, rx, rz, scaleX: 1.24f, scaleZ: 1.28f, y: -0.74f, yJitter: 0.04f, offsetZ: -0.14f, seed: 11),
            BuildRing(angles, rx, rz, scaleX: 1.06f, scaleZ: 1.08f, y: -0.22f, yJitter: 0.08f, offsetZ:  0.02f, seed: 23),
            BuildRing(angles, rx, rz, scaleX: 0.90f, scaleZ: 0.90f, y:  0.18f, yJitter: 0.09f, offsetZ: -0.04f, seed: 37),
            BuildRing(angles, rx, rz, scaleX: 0.68f, scaleZ: 0.66f, y:  0.46f, yJitter: 0.08f, offsetZ: -0.12f, seed: 53),
        };
        b.AddFacetedColumn(
            mainRings,
            topApex: new Vector3(-0.04f, 0.56f, -0.16f),
            hasTopApex: false,
            bottomApex: new Vector3(0.0f, -0.84f, -0.16f),
            centroid: new Vector3(0.0f, -0.08f, -0.06f),
            sideCavity: 0.90f,
            topCavity: 0.98f,
            topLedgeBoost: 0.35f,
            diagSeed: 1);

        // Secondary angular flanking buttress shoulder fused tightly into the main cliff rib.
        float[] spAng = { 0.10f, 1.35f, 2.75f, 4.10f, 5.20f };
        float[] spR =   { 0.36f, 0.32f, 0.38f, 0.30f, 0.34f };
        Vector3[][] spurRings =
        {
            BuildRingOffset(spAng, spR, spR, 1.22f, 1.16f, -0.62f, 0.03f, new Vector3(0.28f, 0.0f, 0.02f), 71),
            BuildRingOffset(spAng, spR, spR, 0.96f, 0.96f, -0.12f, 0.06f, new Vector3(0.26f, 0.0f, 0.06f), 83),
            BuildRingOffset(spAng, spR, spR, 0.68f, 0.66f,  0.22f, 0.06f, new Vector3(0.22f, 0.0f, -0.02f), 97),
        };
        b.AddFacetedColumn(
            spurRings,
            topApex: new Vector3(0.22f, 0.30f, -0.02f),
            hasTopApex: false,
            bottomApex: new Vector3(0.28f, -0.68f, 0.02f),
            centroid: new Vector3(0.26f, -0.16f, 0.02f),
            sideCavity: 0.84f,
            topCavity: 0.94f,
            topLedgeBoost: 0.35f,
            diagSeed: 2);

        return b.Commit(material);
    }

    /// <summary>
    /// Archetype 1: Sharp sawtooth alpine arête spire &amp; flanking tooth (~96 tris).
    /// Broad flared buried skirt so sharp summit crests never expose floating undersides.
    /// </summary>
    private static ArrayMesh BuildRidgeTooth(Material material)
    {
        var b = new FacetBuilder();

        // Main rugged asymmetric chisel-crest arête crag (broad flared shoulders, oblique fractured top — never a cone).
        float[] angles = { 0.0f, 0.92f, 1.72f, 2.58f, 3.38f, 4.35f, 5.38f };
        float[] rx =     { 0.58f, 0.46f, 0.40f, 0.54f, 0.60f, 0.44f, 0.42f };
        float[] rz =     { 0.44f, 0.50f, 0.40f, 0.42f, 0.46f, 0.48f, 0.38f };

        Vector3[][] spireRings =
        {
            BuildRing(angles, rx, rz, 1.32f, 1.24f, -0.72f, 0.04f, 0.0f, 101),
            BuildRing(angles, rx, rz, 1.04f, 0.96f, -0.18f, 0.08f, 0.02f, 113),
            BuildRing(angles, rx, rz, 0.72f, 0.58f,  0.24f, 0.10f, -0.02f, 127),
            BuildRing(angles, rx, rz, 0.46f, 0.28f,  0.50f, 0.11f, -0.01f, 139),
        };
        b.AddFacetedColumn(
            spireRings,
            topApex: new Vector3(0.05f, 0.58f, 0.0f),
            hasTopApex: false,
            bottomApex: new Vector3(0.0f, -0.80f, 0.0f),
            centroid: new Vector3(0.0f, -0.08f, 0.0f),
            sideCavity: 0.92f,
            topCavity: 0.98f,
            topLedgeBoost: 0.25f,
            diagSeed: 0);

        // Interlocking broad flanking ridge bastion on -X side creating an organic stepped arête shoulder.
        float[] subAng = { 0.20f, 1.50f, 2.85f, 4.15f, 5.40f };
        float[] subR =   { 0.38f, 0.32f, 0.40f, 0.34f, 0.32f };
        Vector3[][] subRings =
        {
            BuildRingOffset(subAng, subR, subR, 1.26f, 1.14f, -0.64f, 0.03f, new Vector3(-0.34f, 0.0f, 0.04f), 149),
            BuildRingOffset(subAng, subR, subR, 0.90f, 0.80f, -0.08f, 0.06f, new Vector3(-0.32f, 0.0f, 0.02f), 163),
            BuildRingOffset(subAng, subR, subR, 0.56f, 0.44f,  0.28f, 0.08f, new Vector3(-0.30f, 0.0f, 0.00f), 173),
        };
        b.AddFacetedColumn(
            subRings,
            topApex: new Vector3(-0.30f, 0.36f, 0.0f),
            hasTopApex: false,
            bottomApex: new Vector3(-0.34f, -0.72f, 0.04f),
            centroid: new Vector3(-0.32f, -0.14f, 0.02f),
            sideCavity: 0.86f,
            topCavity: 0.96f,
            topLedgeBoost: 0.25f,
            diagSeed: 3);

        return b.Commit(material);
    }

    /// <summary>
    /// Archetype 2: Blocky vertical-fluted Dolomite / calcareous cliff bastion with stepped
    /// horizontal bedding shelves (~120 tris). Fuses a tall rectangular fractured pillar with
    /// an asymmetric cantilevered lower bench — solid rock architecture, never thin flat discs.
    /// </summary>
    private static ArrayMesh BuildStratifiedLedge(Material material)
    {
        var b = new FacetBuilder();

        // Primary vertical-fractured calcareous cliff pillar deeply anchored in -Z and -Y.
        AddStratifiedSlab(
            b,
            center: new Vector3(-0.06f, -0.06f, -0.12f),
            halfW: 0.48f, halfH: 0.56f, halfD: 0.62f,
            topTiltX: 0.05f, topTiltZ: 0.04f,
            cavity: 0.88f, seed: 211);

        // Stepped flanking limestone bench fused onto the right/lower shoulder (forms authentic cenge ledge).
        AddStratifiedSlab(
            b,
            center: new Vector3(0.32f, -0.26f, -0.04f),
            halfW: 0.42f, halfH: 0.42f, halfD: 0.56f,
            topTiltX: -0.04f, topTiltZ: 0.03f,
            cavity: 0.84f, seed: 229);

        // Recessed upper corner turret crown offset back into the cliff wall.
        AddStratifiedSlab(
            b,
            center: new Vector3(-0.18f, 0.36f, -0.24f),
            halfW: 0.32f, halfH: 0.22f, halfD: 0.42f,
            topTiltX: 0.03f, topTiltZ: -0.03f,
            cavity: 0.94f, seed: 241);

        return b.Commit(material);
    }

    /// <summary>
    /// Archetype 3: Fractured angular blocky scree/talus boulder (~68 tris).
    /// Sheared planar cleavage facets with flat-ish upper face and embedded base skirt.
    /// </summary>
    private static ArrayMesh BuildTalusBoulder(Material material)
    {
        var b = new FacetBuilder();

        float[] angles = { 0.05f, 0.95f, 1.82f, 2.74f, 3.60f, 4.52f, 5.40f };
        float[] rx =     { 0.52f, 0.44f, 0.48f, 0.54f, 0.42f, 0.48f, 0.46f };
        float[] rz =     { 0.46f, 0.52f, 0.44f, 0.48f, 0.50f, 0.42f, 0.48f };

        Vector3[][] rings =
        {
            BuildRing(angles, rx, rz, 0.92f, 0.88f, -0.44f, 0.04f, 0.0f, 307),
            BuildRing(angles, rx, rz, 1.06f, 1.02f, -0.04f, 0.08f, 0.02f, 317),
            BuildRing(angles, rx, rz, 0.74f, 0.70f,  0.34f, 0.07f, -0.03f, 331),
        };
        b.AddFacetedColumn(
            rings,
            topApex: new Vector3(0.04f, 0.52f, -0.02f),
            hasTopApex: false,
            bottomApex: new Vector3(0.0f, -0.54f, 0.0f),
            centroid: new Vector3(0.0f, 0.02f, 0.0f),
            sideCavity: 0.88f,
            topCavity: 0.98f,
            topLedgeBoost: 0.55f,
            diagSeed: 1);

        return b.Commit(material);
    }

    /// <summary>
    /// Archetype 4: Dark angular moorland &amp; sub-alpine volcanic/metamorphic crag (~92 tris).
    /// Two interlocking fractured outcrops emerging from steep Scottish/Norwegian flanks.
    /// </summary>
    private static ArrayMesh BuildMoorCrag(Material material)
    {
        var b = new FacetBuilder();

        // Main chunky fractured bedrock mass.
        float[] angA = { 0.0f, 0.96f, 1.98f, 3.05f, 4.12f, 5.18f };
        float[] rA =   { 0.54f, 0.48f, 0.52f, 0.46f, 0.56f, 0.44f };
        Vector3[][] ringsA =
        {
            BuildRing(angA, rA, rA, 1.14f, 1.08f, -0.58f, 0.04f, -0.04f, 401),
            BuildRing(angA, rA, rA, 0.96f, 0.94f, -0.08f, 0.07f,  0.04f, 419),
            BuildRing(angA, rA, rA, 0.64f, 0.58f,  0.34f, 0.08f, -0.02f, 431),
        };
        b.AddFacetedColumn(
            ringsA,
            topApex: new Vector3(-0.04f, 0.48f, -0.02f),
            hasTopApex: false,
            bottomApex: new Vector3(0.0f, -0.68f, -0.04f),
            centroid: new Vector3(0.0f, -0.10f, 0.0f),
            sideCavity: 0.88f,
            topCavity: 0.96f,
            topLedgeBoost: 0.45f,
            diagSeed: 0);

        // Interlocking angular shoulder crag creating a deep shaded V-cleft.
        float[] angB = { 0.15f, 1.42f, 2.68f, 3.94f, 5.10f };
        float[] rB =   { 0.36f, 0.32f, 0.38f, 0.30f, 0.34f };
        Vector3[][] ringsB =
        {
            BuildRingOffset(angB, rB, rB, 1.16f, 1.12f, -0.54f, 0.03f, new Vector3(0.36f, 0.0f, -0.16f), 443),
            BuildRingOffset(angB, rB, rB, 0.90f, 0.86f, -0.06f, 0.06f, new Vector3(0.34f, 0.0f, -0.12f), 457),
            BuildRingOffset(angB, rB, rB, 0.56f, 0.52f,  0.24f, 0.05f, new Vector3(0.30f, 0.0f, -0.14f), 467),
        };
        b.AddFacetedColumn(
            ringsB,
            topApex: new Vector3(0.28f, 0.36f, -0.14f),
            hasTopApex: true,
            bottomApex: new Vector3(0.34f, -0.62f, -0.14f),
            centroid: new Vector3(0.33f, -0.14f, -0.14f),
            sideCavity: 0.82f,
            topCavity: 0.94f,
            topLedgeBoost: 0.35f,
            diagSeed: 2);

        return b.Commit(material);
    }

    private static void AddStratifiedSlab(
        FacetBuilder b,
        Vector3 center,
        float halfW,
        float halfH,
        float halfD,
        float topTiltX,
        float topTiltZ,
        float cavity,
        int seed)
    {
        // 7-sided irregular blocky fractured slab with vertical sheared faces & flat bedding shelf.
        float[] ang = { 0.06f, 0.88f, 1.78f, 2.66f, 3.48f, 4.38f, 5.26f };
        int n = ang.Length;
        var bot = new Vector3[n];
        var mid = new Vector3[n];
        var top = new Vector3[n];

        for (int i = 0; i < n; i++)
        {
            float jitterR = 0.84f + 0.30f * Hash01(seed + i * 17);
            float sx = MathF.Sin(ang[i]) * halfW * jitterR;
            float sz = MathF.Cos(ang[i]) * halfD * jitterR;
            // Undercut bottom slightly inward so bedding overhang casts natural shaded crease.
            bot[i] = center + new Vector3(sx * 0.90f, -halfH, sz * 0.90f);
            mid[i] = center + new Vector3(sx * 1.03f, -halfH * 0.08f + (Hash01(seed + i * 29) - 0.5f) * 0.04f, sz * 1.03f);
            float shelfY = halfH + sx * topTiltX + sz * topTiltZ + (Hash01(seed + i * 43) - 0.5f) * 0.03f;
            top[i] = center + new Vector3(sx * 0.96f, shelfY, sz * 0.96f);
        }

        b.AddFacetedColumn(
            new[] { bot, mid, top },
            topApex: center + new Vector3(0.0f, halfH, 0.0f),
            hasTopApex: false,
            bottomApex: center + new Vector3(0.0f, -halfH - 0.04f, 0.0f),
            centroid: center,
            sideCavity: cavity,
            topCavity: Math.Min(1.0f, cavity + 0.08f),
            topLedgeBoost: 0.95f,
            diagSeed: seed);
    }

    private static Vector3[] BuildRing(
        float[] angles,
        float[] rx,
        float[] rz,
        float scaleX,
        float scaleZ,
        float y,
        float yJitter,
        float offsetZ,
        int seed) =>
        BuildRingOffset(angles, rx, rz, scaleX, scaleZ, y, yJitter, new Vector3(0.0f, 0.0f, offsetZ), seed);

    private static Vector3[] BuildRingOffset(
        float[] angles,
        float[] rx,
        float[] rz,
        float scaleX,
        float scaleZ,
        float y,
        float yJitter,
        Vector3 offset,
        int seed)
    {
        var ring = new Vector3[angles.Length];
        for (int i = 0; i < angles.Length; i++)
        {
            float rJitter = 0.86f + 0.28f * Hash01(seed + i * 19);
            float dy = (Hash01(seed + i * 37 + 7) - 0.5f) * 2.0f * yJitter;
            float x = MathF.Sin(angles[i]) * rx[i] * scaleX * rJitter;
            float z = MathF.Cos(angles[i]) * rz[i] * scaleZ * rJitter;
            ring[i] = new Vector3(x + offset.X, y + dy + offset.Y, z + offset.Z);
        }

        return ring;
    }

    private static float Hash01(int seed)
    {
        uint h = (uint)(seed * 747796405 + 2891336453);
        h = ((h >> ((int)(h >> 28) + 4)) ^ h) * 277803737u;
        h ^= h >> 22;
        return (h & 0xFFFFu) / 65536.0f;
    }
}
