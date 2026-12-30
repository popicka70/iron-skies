using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class TerrainWorld : Node3D
{
    private const int Lod0AttrCoarseSide = ChunkSizeMeters / 50 + 1; // 21 (stride-2 50 m sub-grid)
    private readonly ConditionalWeakTable<ChunkBufferSet, Color[]> _chunkColorBuffers = new();

    private sealed class MountainAttrThreadScratch
    {
        public readonly double[] CoarseSkyAo = new double[Lod0AttrCoarseSide * Lod0AttrCoarseSide];
        public readonly double[] CoarseAvgMid = new double[Lod0AttrCoarseSide * Lod0AttrCoarseSide];
        public readonly List<float> GlobeOrthoHeights = new(2048);
        public readonly List<float> GlobeFlatNormalY = new(2048);
    }

    [ThreadStatic] private static MountainAttrThreadScratch? t_mountainAttrScratch;

    private static MountainAttrThreadScratch GetMountainAttrScratch() =>
        t_mountainAttrScratch ??= new MountainAttrThreadScratch();

    private Color[] GetOrCreateChunkColors(ChunkBufferSet buffers)
    {
        if (_chunkColorBuffers.TryGetValue(buffers, out Color[]? colors)
            && colors.Length == buffers.VertexCount)
        {
            return colors;
        }

        colors = new Color[buffers.VertexCount];
        _chunkColorBuffers.AddOrUpdate(buffers, colors);
        return colors;
    }
    private readonly struct ParentLevelGrid
    {
        public readonly double MinEast;
        public readonly double MinNorth;
        public readonly int Step;
        public readonly int Cols;
        public readonly int Rows;
        public readonly double[] Heights;
        public readonly Vector3[] Normals;
        public readonly Vector3[]? GlobePositions;
        public readonly Vector3[]? GlobeNormals;

        public ParentLevelGrid(
            double minEast, double minNorth, int step, int cols, int rows,
            double[] heights, Vector3[] normals,
            Vector3[]? globePositions = null, Vector3[]? globeNormals = null)
        {
            MinEast = minEast;
            MinNorth = minNorth;
            Step = step;
            Cols = cols;
            Rows = rows;
            Heights = heights;
            Normals = normals;
            GlobePositions = globePositions;
            GlobeNormals = globeNormals;
        }

        public void InterpolateFlat(double east, double north, out double height, out Vector3 normal)
        {
            double fx = (east - MinEast) / Step;
            double fy = (north - MinNorth) / Step;
            int ix = Math.Clamp((int)Math.Floor(fx), 0, Cols - 2);
            int iy = Math.Clamp((int)Math.Floor(fy), 0, Rows - 2);
            double tx = Math.Clamp(fx - ix, 0.0, 1.0);
            double ty = Math.Clamp(fy - iy, 0.0, 1.0);
            int a = iy * Cols + ix, b = a + 1, c = a + Cols, d = c + 1;
            if (TerrainLodMath.ShouldFlipQuadDiagonal(Heights[a], Heights[b], Heights[c], Heights[d]))
            {
                if (tx <= ty)
                {
                    double wD = tx, wC = ty - tx, wA = 1.0 - ty;
                    height = Heights[a] * wA + Heights[c] * wC + Heights[d] * wD;
                    normal = (Normals[a] * (float)wA + Normals[c] * (float)wC + Normals[d] * (float)wD).Normalized();
                }
                else
                {
                    double wD = ty, wB = tx - ty, wA = 1.0 - tx;
                    height = Heights[a] * wA + Heights[d] * wD + Heights[b] * wB;
                    normal = (Normals[a] * (float)wA + Normals[d] * (float)wD + Normals[b] * (float)wB).Normalized();
                }
            }
            else if (tx + ty <= 1.0)
            {
                double wB = tx, wC = ty, wA = 1.0 - wB - wC;
                height = Heights[a] * wA + Heights[b] * wB + Heights[c] * wC;
                normal = (Normals[a] * (float)wA + Normals[b] * (float)wB + Normals[c] * (float)wC).Normalized();
            }
            else
            {
                double wC = 1.0 - tx, wB = 1.0 - ty, wD = 1.0 - wB - wC;
                height = Heights[d] * wD + Heights[c] * wC + Heights[b] * wB;
                normal = (Normals[d] * (float)wD + Normals[c] * (float)wC + Normals[b] * (float)wB).Normalized();
            }
        }

        public void InterpolateGlobe(double east, double north, out Vector3 pos, out Vector3 normal)
        {
            double fx = (east - MinEast) / Step;
            double fy = (north - MinNorth) / Step;
            int ix = Math.Clamp((int)Math.Floor(fx), 0, Cols - 2);
            int iy = Math.Clamp((int)Math.Floor(fy), 0, Rows - 2);
            double tx = Math.Clamp(fx - ix, 0.0, 1.0);
            double ty = Math.Clamp(fy - iy, 0.0, 1.0);
            int a = iy * Cols + ix, b = a + 1, c = a + Cols, d = c + 1;
            var ps = GlobePositions!;
            var ns = GlobeNormals!;
            if (TerrainLodMath.ShouldFlipQuadDiagonal(Heights[a], Heights[b], Heights[c], Heights[d]))
            {
                if (tx <= ty)
                {
                    float wD = (float)tx, wC = (float)(ty - tx), wA = (float)(1.0 - ty);
                    pos = ps[a] * wA + ps[c] * wC + ps[d] * wD;
                    normal = (ns[a] * wA + ns[c] * wC + ns[d] * wD).Normalized();
                }
                else
                {
                    float wD = (float)ty, wB = (float)(tx - ty), wA = (float)(1.0 - tx);
                    pos = ps[a] * wA + ps[d] * wD + ps[b] * wB;
                    normal = (ns[a] * wA + ns[d] * wD + ns[b] * wB).Normalized();
                }
            }
            else if (tx + ty <= 1.0)
            {
                float wB = (float)tx, wC = (float)ty, wA = 1.0f - wB - wC;
                pos = ps[a] * wA + ps[b] * wB + ps[c] * wC;
                normal = (ns[a] * wA + ns[b] * wB + ns[c] * wC).Normalized();
            }
            else
            {
                float wC = (float)(1.0 - tx), wB = (float)(1.0 - ty), wD = 1.0f - wB - wC;
                pos = ps[d] * wD + ps[c] * wC + ps[b] * wB;
                normal = (ns[d] * wD + ns[c] * wC + ns[b] * wB).Normalized();
            }
        }
    }

    private ParentLevelGrid BuildParentLevelGrid(
        double originEast, double originNorth, int sizeMeters, int parentStep,
        ChunkBuildScratch scratch,
        GlobeRender? globe = null, GlobeGeodesy.Frame anchor = default, double liftMeters = 0.0)
    {
        double minE = Math.Floor(originEast / parentStep) * parentStep;
        double maxE = Math.Ceiling((originEast + sizeMeters) / parentStep) * parentStep;
        double minN = Math.Floor(originNorth / parentStep) * parentStep;
        double maxN = Math.Ceiling((originNorth + sizeMeters) / parentStep) * parentStep;
        int cols = Math.Max(2, (int)Math.Round((maxE - minE) / parentStep) + 1);
        int rows = Math.Max(2, (int)Math.Round((maxN - minN) / parentStep) + 1);
        int count = cols * rows;
        if (scratch.ParentHeights.Length < count)
            scratch.ParentHeights = new double[count];
        if (scratch.ParentNormals.Length < count)
            scratch.ParentNormals = new Vector3[count];
        double[] heights = scratch.ParentHeights;
        Vector3[] normals = scratch.ParentNormals;
        Vector3[]? gPos = null;
        Vector3[]? gNrm = null;
        if (globe is not null)
        {
            if (scratch.ParentGlobePositions.Length < count)
                scratch.ParentGlobePositions = new Vector3[count];
            if (scratch.ParentGlobeNormals.Length < count)
                scratch.ParentGlobeNormals = new Vector3[count];
            gPos = scratch.ParentGlobePositions;
            gNrm = scratch.ParentGlobeNormals;
        }

        for (int j = 0; j < rows; j++)
        {
            double n = minN + j * parentStep;
            for (int i = 0; i < cols; i++)
            {
                double e = minE + i * parentStep;
                int idx = j * cols + i;
                double h = SampleNearLevel(e, n, parentStep, out Vector3 nrm);
                heights[idx] = h;
                normals[idx] = nrm;
                if (globe is not null)
                {
                    var surface = globe.SurfaceAt(e, n);
                    gPos![idx] = GlobeRender.MeshPosition(anchor, surface, h + liftMeters);
                    gNrm![idx] = GlobeRender.MeshNormal(anchor, surface, nrm);
                }
            }
        }

        return new ParentLevelGrid(minE, minN, parentStep, cols, rows, heights, normals, gPos, gNrm);
    }

    private const double RockChunkMinHeightMeters = 250.0;
    private const float RockChunkMaxFlatNormalY = 0.955f; // ~17.2 deg slope threshold

    private BuiltChunkData BuildChunkData(
        Vector2I key, int lod, double originEast, double originNorth, int sizeMeters, int stepMeters,
        ChunkBuildScratch? scratch = null)
    {
        scratch ??= GetThreadScratch();
        if (Globe is { } globe)
            return BuildGlobeGridData(globe, key, lod, originEast, originNorth, sizeMeters, stepMeters, scratch);

        int quads = sizeMeters / stepMeters;
        int side = quads + 1;
        int vertexCount = side * side;
        int indexCount = quads * quads * 6;
        bool isNearChunk = sizeMeters == ChunkSizeMeters && stepMeters <= 200;
        bool hasRockPotential = !isNearChunk;
        if (!hasRockPotential && _coastalCliffs is { } cliffs
            && cliffs.IntersectsBox(originEast, originNorth, originEast + sizeMeters, originNorth + sizeMeters))
        {
            hasRockPotential = true;
        }
        ChunkBufferSet buffers = RentChunkBuffers(
            lod, sizeMeters == ChunkSizeMeters, vertexCount, indexCount,
            needMorph: isNearChunk, needUv: false, needGeoUv: false);
        Vector3[] vertices = buffers.Vertices;
        Vector3[] normals = buffers.Normals;
        int[] indices = buffers.Indices;

        if (!isNearChunk)
        {
            for (int j = 0; j < side; j++)
            {
                double north = originNorth + j * (double)stepMeters;
                int row = j * side;
                for (int i = 0; i < side; i++)
                {
                    double east = originEast + i * (double)stepMeters;
                    double meshHeight = GridVertexHeight(east, north, stepMeters);
                    vertices[row + i] = new Vector3((float)east, (float)meshHeight, (float)-north);

                    double west = ProfileHeight(east - stepMeters, north, stepMeters, out _);
                    double eastH = ProfileHeight(east + stepMeters, north, stepMeters, out _);
                    double south = ProfileHeight(east, north - stepMeters, stepMeters, out _);
                    double northH = ProfileHeight(east, north + stepMeters, stepMeters, out _);
                    normals[row + i] = new Vector3(
                        (float)(-(eastH - west) / (2.0 * stepMeters)),
                        1.0f,
                        (float)((northH - south) / (2.0 * stepMeters))).Normalized();
                }
            }
        }

        float[]? custom0 = buffers.Custom0;
        float[]? custom1 = buffers.Custom1;
        if (isNearChunk)
        {
            (double mStart, double mEnd) = TerrainLodMath.NearMorphBand(lod);
            ParentLevelGrid parent = BuildParentLevelGrid(
                originEast, originNorth, sizeMeters, stepMeters * 2, scratch);

            // When normalStep == stepMeters (LOD 0: 25 m, LOD 1: 50 m), adjacent finite-difference
            // samples coincide with neighbouring grid vertices; pre-sampling once cuts queries 5x.
            int pSide = side + 2;
            (double Height, double Raw)[]? flatSamples = null;
            if (stepMeters <= 50)
            {
                int needed = pSide * pSide;
                if (scratch.FlatSamples.Length < needed)
                    scratch.FlatSamples = new (double, double)[needed];
                flatSamples = scratch.FlatSamples;
            }
            if (flatSamples is not null)
            {
                for (int jj = -1; jj <= side; jj++)
                {
                    double north = originNorth + jj * (double)stepMeters;
                    int rOff = (jj + 1) * pSide;
                    for (int ii = -1; ii <= side; ii++)
                    {
                        double east = originEast + ii * (double)stepMeters;
                        double ph = ProfileHeight(east, north, stepMeters, out double raw);
                        flatSamples[rOff + (ii + 1)] = (ph, raw);
                    }
                }
            }

            for (int j = 0; j < side; j++)
            {
                double north = originNorth + j * (double)stepMeters;
                int row = j * side;
                for (int i = 0; i < side; i++)
                {
                    double east = originEast + i * (double)stepMeters;
                    double fineH;
                    Vector3 fineN;
                    if (flatSamples is not null)
                    {
                        int sIdx = (j + 1) * pSide + (i + 1);
                        (double ph, double raw) = flatSamples[sIdx];
                        fineH = MeshWaterHeight(east, north, ph, raw);
                        double west = flatSamples[sIdx - 1].Height;
                        double eastH = flatSamples[sIdx + 1].Height;
                        double south = flatSamples[sIdx - pSide].Height;
                        double northH = flatSamples[sIdx + pSide].Height;
                        fineN = new Vector3(
                            (float)(-(eastH - west) / (2.0 * stepMeters)),
                            1.0f,
                            (float)((northH - south) / (2.0 * stepMeters))).Normalized();
                    }
                    else
                    {
                        fineH = SampleNearLevel(east, north, stepMeters, out fineN);
                    }

                    parent.InterpolateFlat(east, north, out double coarseH, out Vector3 coarseN);

                    int vIdx = row + i;
                    vertices[vIdx] = new Vector3((float)east, (float)fineH, (float)-north);
                    normals[vIdx] = fineN;
                    if (!hasRockPotential && (fineH >= RockChunkMinHeightMeters || fineN.Y <= RockChunkMaxFlatNormalY))
                        hasRockPotential = true;

                    int c4 = vIdx * 4;
                    custom0![c4] = 0.0f;
                    custom0[c4 + 1] = (float)(coarseH - fineH);
                    custom0[c4 + 2] = 0.0f;
                    custom0[c4 + 3] = -(float)mStart; // negative => Chebyshev box metric
                    custom1![c4] = coarseN.X - fineN.X;
                    custom1[c4 + 1] = coarseN.Y - fineN.Y;
                    custom1[c4 + 2] = coarseN.Z - fineN.Z;
                    custom1[c4 + 3] = (float)mEnd;
                }
            }

            if (hasRockPotential)
            {
                PopulateFlatMountainColors(
                    buffers, originEast, originNorth, side, stepMeters,
                    vertices, normals, flatSamples, pSide);
            }
        }

        int index = 0;
        for (int j = 0; j < quads; j++)
        {
            for (int i = 0; i < quads; i++)
            {
                int a = j * side + i;
                int b = a + 1;
                int c = a + side;
                int d = c + 1;

                // Godot front faces are clockwise when viewed from above; align coastal
                // shorelines and steep mountain ridges (> 12 m relief) along their crest.
                float ha = vertices[a].Y, hb = vertices[b].Y, hc = vertices[c].Y, hd = vertices[d].Y;
                if (TerrainLodMath.ShouldFlipQuadDiagonal(ha, hb, hc, hd))
                {
                    indices[index++] = a;
                    indices[index++] = c;
                    indices[index++] = d;
                    indices[index++] = a;
                    indices[index++] = d;
                    indices[index++] = b;
                }
                else
                {
                    indices[index++] = a;
                    indices[index++] = c;
                    indices[index++] = b;
                    indices[index++] = b;
                    indices[index++] = c;
                    indices[index++] = d;
                }
            }
        }

        return new BuiltChunkData
        {
            Key = key,
            Lod = lod,
            Buffers = buffers,
            IsMorph = isNearChunk,
            HasRockPotential = hasRockPotential,
        };
    }

    private void PopulateFlatMountainColors(
        ChunkBufferSet buffers,
        double originEast,
        double originNorth,
        int side,
        int stepMeters,
        Vector3[] vertices,
        Vector3[] normals,
        (double Height, double Raw)[]? flatSamples,
        int pSide)
    {
        Color[] colors = GetOrCreateChunkColors(buffers);
        Func<double, double, double> attrSampler = MountainAttrSampler();

        if (stepMeters == 25 && flatSamples is not null)
        {
            MountainAttrThreadScratch attrScratch = GetMountainAttrScratch();
            double[] coarseAo = attrScratch.CoarseSkyAo;
            double[] coarseMid = attrScratch.CoarseAvgMid;

            // Sample broad 8-direction sky-AO and 450 m mid-average on a 50 m (stride-2)
            // lattice and bilinearly interpolate to odd 25 m vertices (4x fewer DEM probes).
            for (int cj = 0; cj < Lod0AttrCoarseSide; cj++)
            {
                int j = cj * 2;
                double north = originNorth + j * 25.0;
                int cRow = cj * Lod0AttrCoarseSide;
                for (int ci = 0; ci < Lod0AttrCoarseSide; ci++)
                {
                    int i = ci * 2;
                    double east = originEast + i * 25.0;
                    double h = vertices[j * side + i].Y;
                    coarseAo[cRow + ci] = TerrainLodMath.SampleSkyAoAndMidAverage(
                        attrSampler, east, north, h, out double avgMid);
                    coarseMid[cRow + ci] = avgMid;
                }
            }

            const double rNear = TerrainLodMath.MountainAttrNearRadiusMeters;
            const double rMid = TerrainLodMath.MountainAttrMidRadiusMeters;

            for (int j = 0; j < side; j++)
            {
                double north = originNorth + j * 25.0;
                int row = j * side;
                int cj0 = Math.Min(j >> 1, Lod0AttrCoarseSide - 2);
                double ty = (j - (cj0 << 1)) * 0.5;
                int cRow0 = cj0 * Lod0AttrCoarseSide;
                int cRow1 = cRow0 + Lod0AttrCoarseSide;

                for (int i = 0; i < side; i++)
                {
                    int vIdx = row + i;
                    double fineH = vertices[vIdx].Y;
                    if (fineH <= TerrainLodMath.WaterFloorMeters)
                    {
                        colors[vIdx] = new Color(0.0f, 0.5f, 1.0f, 0.0f);
                        continue;
                    }

                    double east = originEast + i * 25.0;
                    int sIdx = (j + 1) * pSide + (i + 1);
                    double ph = flatSamples[sIdx].Height;
                    double preservedSin = TerrainLodMath.ComputePreservedSinSlope(
                        ph,
                        flatSamples[sIdx - 1].Height,
                        flatSamples[sIdx + 1].Height,
                        flatSamples[sIdx - pSide].Height,
                        flatSamples[sIdx + pSide].Height,
                        25.0,
                        normals[vIdx].Y);

                    double hNearW = i >= 4 ? flatSamples[sIdx - 4].Height : attrSampler(east - rNear, north);
                    double hNearE = i + 4 < side ? flatSamples[sIdx + 4].Height : attrSampler(east + rNear, north);
                    double hNearS = j >= 4 ? flatSamples[sIdx - 4 * pSide].Height : attrSampler(east, north - rNear);
                    double hNearN = j + 4 < side ? flatSamples[sIdx + 4 * pSide].Height : attrSampler(east, north + rNear);
                    double avgNear = 0.25 * (hNearW + hNearE + hNearS + hNearN);

                    int ci0 = Math.Min(i >> 1, Lod0AttrCoarseSide - 2);
                    double tx = (i - (ci0 << 1)) * 0.5;
                    double ao0 = coarseAo[cRow0 + ci0] + (coarseAo[cRow0 + ci0 + 1] - coarseAo[cRow0 + ci0]) * tx;
                    double ao1 = coarseAo[cRow1 + ci0] + (coarseAo[cRow1 + ci0 + 1] - coarseAo[cRow1 + ci0]) * tx;
                    double skyAo = ao0 + (ao1 - ao0) * ty;

                    double mid0 = coarseMid[cRow0 + ci0] + (coarseMid[cRow0 + ci0 + 1] - coarseMid[cRow0 + ci0]) * tx;
                    double mid1 = coarseMid[cRow1 + ci0] + (coarseMid[cRow1 + ci0 + 1] - coarseMid[cRow1 + ci0]) * tx;
                    double avgMid = mid0 + (mid1 - mid0) * ty;

                    double convexity01 = TerrainLodMath.ComputeRidgeConvexity01(ph, avgNear, rNear, avgMid, rMid);
                    colors[vIdx] = new Color((float)preservedSin, (float)convexity01, (float)skyAo, 0.0f);
                }
            }

            return;
        }

        for (int j = 0; j < side; j++)
        {
            double north = originNorth + j * (double)stepMeters;
            int row = j * side;
            for (int i = 0; i < side; i++)
            {
                int vIdx = row + i;
                double east = originEast + i * (double)stepMeters;
                double fineH = vertices[vIdx].Y;
                TerrainLodMath.MountainVertexAttributes attr = TerrainLodMath.SampleMountainAttributes(
                    attrSampler, east, north, fineH, normals[vIdx].Y,
                    TerrainLodMath.TightSlopeProbeHalfMeters, east, north);
                colors[vIdx] = new Color(
                    (float)attr.PreservedSinSlope,
                    (float)attr.RidgeConvexity01,
                    (float)attr.SkyAo,
                    0.0f);
            }
        }
    }

    private ArrayMesh CreateChunkMesh(BuiltChunkData data)
    {
        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, data.Vertices);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, data.Normals);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Index, data.Indices);
        if (data.IsMorph && data.HasRockPotential
            && _chunkColorBuffers.TryGetValue(data.Buffers, out Color[]? colors)
            && colors.Length == data.Vertices.Length)
        {
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, colors);
        }
        if (data.Custom0 is not null && data.Custom1 is not null)
        {
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Custom0, data.Custom0);
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Custom1, data.Custom1);
        }
        if (data.Uv is not null)
            MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV, data.Uv);
        if (data.GeographicUv is not null)
            MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, data.GeographicUv);

        var mesh = new ArrayMesh();
        if (data.IsMorph)
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, flags: MorphVertexFormat);
        else
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }

    private ArrayMesh BuildGridMesh(
        double originEast, double originNorth, int sizeMeters, int stepMeters)
        => BuildGridMesh(originEast, originNorth, sizeMeters, stepMeters, out _);

    private ArrayMesh BuildGridMesh(
        double originEast, double originNorth, int sizeMeters, int stepMeters,
        out bool hasRockPotential)
    {
        int lod = stepMeters <= 25 ? 0 : stepMeters <= 50 ? 1 : stepMeters <= 100 ? 2 : 3;
        BuiltChunkData data = BuildChunkData(Vector2I.Zero, lod, originEast, originNorth, sizeMeters, stepMeters);
        hasRockPotential = data.HasRockPotential;
        ArrayMesh mesh = CreateChunkMesh(data);
        ReturnChunkBuffers(data);
        return mesh;
    }

    private const int GlobeEdgeStep = 25;
    private const int GlobeSampleSide = ChunkSizeMeters / GlobeEdgeStep + 3;

    private ArrayMesh BuildGlobeGrid(GlobeRender globe, double east, double north, int size, int step)
        => BuildGlobeGrid(globe, east, north, size, step, out _);

    private ArrayMesh BuildGlobeGrid(GlobeRender globe, double east, double north, int size, int step, out bool hasRockPotential)
    {
        int lod = step <= 25 ? 0 : step <= 50 ? 1 : step <= 100 ? 2 : 3;
        BuiltChunkData data = BuildGlobeGridData(globe, Vector2I.Zero, lod, east, north, size, step);
        hasRockPotential = data.HasRockPotential;
        ArrayMesh mesh = CreateChunkMesh(data);
        ReturnChunkBuffers(data);
        return mesh;
    }

    private BuiltChunkData BuildGlobeGridData(
        GlobeRender globe, Vector2I key, int lod, double east, double north, int size, int step,
        ChunkBuildScratch? scratch = null)
    {
        scratch ??= GetThreadScratch();
        int quads = size / step, side = quads + 1;
        double half = size / 2.0;
        bool chunkRockPotential = size != ChunkSizeMeters
            || (_coastalCliffs is { } cliffs && cliffs.IntersectsBox(east, north, east + size, north + size));
        var anchor = globe.UnitAt(east + half, north + half).Basis;
        List<Vector3> vertices = scratch.Vertices;
        List<Vector3> normals = scratch.Normals;
        List<float> custom0 = scratch.Custom0;
        List<float> custom1 = scratch.Custom1;
        List<Vector2> uv = scratch.Uv;
        List<Vector2>? geographicUv = GeographicTerrain is null ? null : scratch.GeographicUv;
        List<int> indices = scratch.Indices;
        MountainAttrThreadScratch attrScratch = GetMountainAttrScratch();
        List<float> orthoHeights = attrScratch.GlobeOrthoHeights;
        List<float> flatNormalY = attrScratch.GlobeFlatNormalY;
        vertices.Clear();
        normals.Clear();
        custom0.Clear();
        custom1.Clear();
        uv.Clear();
        geographicUv?.Clear();
        indices.Clear();
        orthoHeights.Clear();
        flatNormalY.Clear();

        (double mStart, double mEnd) = TerrainLodMath.NearMorphBand(lod);
        // Keep ChunkLiftMeters (+0.35 m) on all near LODs so LOD 3 at m = 1 sits cleanly
        // +0.35 m above Far Ring 0 across the 8.4..10.0 km overlap (zero z-fighting).
        ParentLevelGrid parent = BuildParentLevelGrid(
            east, north, size, step * 2, scratch, globe, anchor, liftMeters: ChunkLiftMeters);

        // The centre and the four normal probes reuse the padded regular lattice.
        // Mixed-LOD edge/fan samples keep their own coordinates and shoulder mode.
        int sampleSide = side + 2;
        (double Height, double Raw, bool Valid)[]? samples = null;
        if (size == ChunkSizeMeters)
        {
            int needed = sampleSide * sampleSide;
            if (scratch.GlobeSamples.Length < needed)
                scratch.GlobeSamples = new (double, double, bool)[needed];
            else
                Array.Clear(scratch.GlobeSamples, 0, needed);
            samples = scratch.GlobeSamples;
        }

        double Sample(int x, int z, int sampleStep, out double raw)
        {
            if (samples is null || sampleStep != step || x % step != 0 || z % step != 0)
                return ProfileHeight(east + x, north + z, sampleStep, out raw);

            ref var sample = ref samples[(z / step + 1) * sampleSide + x / step + 1];
            if (!sample.Valid)
            {
                sample.Height = ProfileHeight(east + x, north + z, sampleStep, out sample.Raw);
                sample.Valid = true;
            }
            raw = sample.Raw;
            return sample.Height;
        }

        int Add(int x, int z, int sampleStep, bool isBoundary)
        {
            double e = east + x, n = north + z;
            Vector2 lonLat = default;
            var surface = geographicUv is null ? globe.SurfaceAt(e, n) : globe.SurfaceAt(e, n, out lonLat);

            double height;
            Vector3 normal;
            if (!isBoundary && step >= 200)
            {
                height = SampleNearLevel(e, n, step, out normal) + ChunkLiftMeters;
            }
            else
            {
                double profiled = Sample(x, z, sampleStep, out double raw);
                height = MeshWaterHeight(e, n, profiled, raw) + ChunkLiftMeters;
                int nStep = isBoundary ? GlobeEdgeStep : Math.Min(sampleStep, 50);
                double dx = Sample(x - nStep, z, nStep, out _) -
                    Sample(x + nStep, z, nStep, out _);
                double dz = Sample(x, z + nStep, nStep, out _) -
                    Sample(x, z - nStep, nStep, out _);
                normal = new Vector3((float)dx, 2 * nStep, (float)dz).Normalized();
            }

            Vector3 finePos = GlobeRender.MeshPosition(anchor, surface, height);
            Vector3 fineNrm = GlobeRender.MeshNormal(anchor, surface, normal);
            if (!chunkRockPotential && (height >= RockChunkMinHeightMeters || normal.Y <= RockChunkMaxFlatNormalY))
                chunkRockPotential = true;
            Vector3 dPos = Vector3.Zero;
            Vector3 dNrm = Vector3.Zero;
            float vStart = 0.0f;
            float vEnd = 0.0f;

            // Keep LOD 0..2 perimeters at exact 25 m so adjacent chunks stay 0.000 mm watertight;
            // morph all interior vertices and all LOD 3 vertices (over 6.55..7.35 km -> Far Ring 0).
            if (!isBoundary || lod == 3)
            {
                parent.InterpolateGlobe(e, n, out Vector3 coarsePos, out Vector3 coarseNrm);
                dPos = coarsePos - finePos;
                dNrm = coarseNrm - fineNrm;
                vStart = -(float)mStart; // negative => Chebyshev box metric
                vEnd = (float)mEnd;
            }

            int index = vertices.Count;
            vertices.Add(finePos);
            normals.Add(fineNrm);
            orthoHeights.Add((float)(height - ChunkLiftMeters));
            flatNormalY.Add(normal.Y);
            custom0.Add(dPos.X); custom0.Add(dPos.Y); custom0.Add(dPos.Z); custom0.Add(vStart);
            custom1.Add(dNrm.X); custom1.Add(dNrm.Y); custom1.Add(dNrm.Z); custom1.Add(vEnd);
            uv.Add(new Vector2((float)(x - half), (float)(half - z)));
            geographicUv?.Add(lonLat);
            return index;
        }

        for (int z = 0; z <= quads; z++)
        for (int x = 0; x <= quads; x++)
        {
            bool boundary = x == 0 || z == 0 || x == quads || z == quads;
            Add(x * step, z * step, boundary ? GlobeEdgeStep : step, boundary);
        }

        void Triangle(int a, int b, int c)
        {
            indices.Add(a);
            indices.Add(b);
            indices.Add(c);
        }

        // Only boundary quads fan out. Their perimeter always uses the same
        // positions, heights and normals, even while the adjacent chunk re-LODs.
        void Edge(int centre, int a, int b, int x, int z, int dx, int dz, bool split)
        {
            if (split)
            {
                for (int t = GlobeEdgeStep; t < step; t += GlobeEdgeStep)
                {
                    int extra = Add(x + t * dx, z + t * dz, GlobeEdgeStep, isBoundary: true);
                    Triangle(centre, a, extra);
                    a = extra;
                }
            }
            Triangle(centre, a, b);
        }

        for (int z = 0; z < quads; z++)
        for (int x = 0; x < quads; x++)
        {
            int a = z * side + x, b = a + 1, c = a + side, d = c + 1;
            if (step == GlobeEdgeStep || (x > 0 && z > 0 && x < quads - 1 && z < quads - 1))
            {
                float ha = orthoHeights[a], hb = orthoHeights[b], hc = orthoHeights[c], hd = orthoHeights[d];
                if (TerrainLodMath.ShouldFlipQuadDiagonal(ha, hb, hc, hd))
                {
                    Triangle(a, c, d);
                    Triangle(a, d, b);
                }
                else
                {
                    Triangle(a, c, b);
                    Triangle(b, c, d);
                }
                continue;
            }
            int e = x * step, n = z * step;
            int centre = Add(e + step / 2, n + step / 2, step, isBoundary: false);
            Edge(centre, a, c, e, n, 0, 1, x == 0);
            Edge(centre, c, d, e, n + step, 1, 0, z == quads - 1);
            Edge(centre, d, b, e + step, n + step, 0, -1, x == quads - 1);
            Edge(centre, b, a, e + step, n, -1, 0, z == 0);
        }

        bool wantGeoUv = geographicUv is not null;
        ChunkBufferSet buffers = RentChunkBuffers(
            lod, size == ChunkSizeMeters, vertices.Count, indices.Count,
            needMorph: true, needUv: true, needGeoUv: wantGeoUv);
        vertices.CopyTo(buffers.Vertices, 0);
        normals.CopyTo(buffers.Normals, 0);
        indices.CopyTo(buffers.Indices, 0);
        custom0.CopyTo(buffers.Custom0!, 0);
        custom1.CopyTo(buffers.Custom1!, 0);
        uv.CopyTo(buffers.Uv!, 0);
        if (wantGeoUv)
            geographicUv!.CopyTo(buffers.GeographicUv!, 0);

        if (size == ChunkSizeMeters && chunkRockPotential)
        {
            PopulateGlobeMountainColors(
                buffers, east, north, half, step, side, uv, orthoHeights, flatNormalY, attrScratch);
        }

        return new BuiltChunkData
        {
            Key = key,
            Lod = lod,
            Buffers = buffers,
            IsMorph = true,
            HasRockPotential = chunkRockPotential,
        };
    }

    private void PopulateGlobeMountainColors(
        ChunkBufferSet buffers,
        double originEast,
        double originNorth,
        double half,
        int step,
        int side,
        List<Vector2> uv,
        List<float> orthoHeights,
        List<float> flatNormalY,
        MountainAttrThreadScratch attrScratch)
    {
        Color[] colors = GetOrCreateChunkColors(buffers);
        Func<double, double, double> attrSampler = MountainAttrSampler();
        double centerE = originEast + half;
        double centerN = originNorth + half;

        if (step == GlobeEdgeStep && uv.Count == side * side)
        {
            double[] coarseAo = attrScratch.CoarseSkyAo;
            double[] coarseMid = attrScratch.CoarseAvgMid;

            for (int cj = 0; cj < Lod0AttrCoarseSide; cj++)
            {
                int j = cj * 2;
                double n = originNorth + j * 25.0;
                int cRow = cj * Lod0AttrCoarseSide;
                for (int ci = 0; ci < Lod0AttrCoarseSide; ci++)
                {
                    int i = ci * 2;
                    double e = originEast + i * 25.0;
                    double h = orthoHeights[j * side + i];
                    coarseAo[cRow + ci] = TerrainLodMath.SampleSkyAoAndMidAverage(
                        attrSampler, e, n, h, out double avgMid);
                    coarseMid[cRow + ci] = avgMid;
                }
            }

            const double rNear = TerrainLodMath.MountainAttrNearRadiusMeters;
            const double rMid = TerrainLodMath.MountainAttrMidRadiusMeters;
            for (int j = 0; j < side; j++)
            {
                double n = originNorth + j * 25.0;
                int row = j * side;
                int cj0 = Math.Min(j >> 1, Lod0AttrCoarseSide - 2);
                double ty = (j - (cj0 << 1)) * 0.5;
                int cRow0 = cj0 * Lod0AttrCoarseSide;
                int cRow1 = cRow0 + Lod0AttrCoarseSide;
                for (int i = 0; i < side; i++)
                {
                    int vIdx = row + i;
                    double h = orthoHeights[vIdx];
                    if (h <= TerrainLodMath.WaterFloorMeters)
                    {
                        colors[vIdx] = new Color(0.0f, 0.5f, 1.0f, 0.0f);
                        continue;
                    }

                    static double UnsinkWater(double v) => v <= TerrainLodMath.WaterFloorMeters ? 0.0 : v;

                    double e = originEast + i * 25.0;
                    double hw = i > 0 ? UnsinkWater(orthoHeights[vIdx - 1]) : UnsinkWater(attrSampler(e - 25.0, n));
                    double he = i + 1 < side ? UnsinkWater(orthoHeights[vIdx + 1]) : UnsinkWater(attrSampler(e + 25.0, n));
                    double hs = j > 0 ? UnsinkWater(orthoHeights[vIdx - side]) : UnsinkWater(attrSampler(e, n - 25.0));
                    double hn = j + 1 < side ? UnsinkWater(orthoHeights[vIdx + side]) : UnsinkWater(attrSampler(e, n + 25.0));
                    double preservedSin = TerrainLodMath.ComputePreservedSinSlope(
                        h, hw, he, hs, hn, 25.0, flatNormalY[vIdx]);

                    double hNearW = i >= 4 ? UnsinkWater(orthoHeights[vIdx - 4]) : UnsinkWater(attrSampler(e - rNear, n));
                    double hNearE = i + 4 < side ? UnsinkWater(orthoHeights[vIdx + 4]) : UnsinkWater(attrSampler(e + rNear, n));
                    double hNearS = j >= 4 ? UnsinkWater(orthoHeights[vIdx - 4 * side]) : UnsinkWater(attrSampler(e, n - rNear));
                    double hNearN = j + 4 < side ? UnsinkWater(orthoHeights[vIdx + 4 * side]) : UnsinkWater(attrSampler(e, n + rNear));
                    double avgNear = 0.25 * (hNearW + hNearE + hNearS + hNearN);

                    int ci0 = Math.Min(i >> 1, Lod0AttrCoarseSide - 2);
                    double tx = (i - (ci0 << 1)) * 0.5;
                    double ao0 = coarseAo[cRow0 + ci0] + (coarseAo[cRow0 + ci0 + 1] - coarseAo[cRow0 + ci0]) * tx;
                    double ao1 = coarseAo[cRow1 + ci0] + (coarseAo[cRow1 + ci0 + 1] - coarseAo[cRow1 + ci0]) * tx;
                    double skyAo = ao0 + (ao1 - ao0) * ty;

                    double mid0 = coarseMid[cRow0 + ci0] + (coarseMid[cRow0 + ci0 + 1] - coarseMid[cRow0 + ci0]) * tx;
                    double mid1 = coarseMid[cRow1 + ci0] + (coarseMid[cRow1 + ci0 + 1] - coarseMid[cRow1 + ci0]) * tx;
                    double avgMid = mid0 + (mid1 - mid0) * ty;

                    double convexity01 = TerrainLodMath.ComputeRidgeConvexity01(h, avgNear, rNear, avgMid, rMid);
                    colors[vIdx] = new Color((float)preservedSin, (float)convexity01, (float)skyAo, 0.0f);
                }
            }

            return;
        }

        for (int vIdx = 0; vIdx < uv.Count; vIdx++)
        {
            double ve = centerE + uv[vIdx].X;
            double vn = centerN - uv[vIdx].Y;
            TerrainLodMath.MountainVertexAttributes attr = TerrainLodMath.SampleMountainAttributes(
                attrSampler, ve, vn, orthoHeights[vIdx], flatNormalY[vIdx],
                TerrainLodMath.TightSlopeProbeHalfMeters, ve, vn);
            colors[vIdx] = new Color(
                (float)attr.PreservedSinSlope,
                (float)attr.RidgeConvexity01,
                (float)attr.SkyAo,
                0.0f);
        }
    }

    internal bool ReportGlobeChunkPlacement()
    {
        if (Globe is not { } globe)
            throw new InvalidOperationException("Globe chunk report requires --globe.");
        Vector2I key = ChunkCenter(_focus);
        int size = ChunkSizeMeters, half = size / 2;
        double east = key.X * size - _mapHalfMeters, north = key.Y * size - _mapHalfMeters;
        bool pass = true;
        double maxUvGap = 0;
        int uvPairs = 0;
        for (int lod = 0; lod < 4; lod++)
        {
            int a = GlobeEdgeStep << lod, b = GlobeEdgeStep << Math.Min(3, lod + 1);
            double max = 0, total = 0;
            int count = 0;
            foreach (bool eastEdge in new[] { true, false })
            {
                var left = Edge(east, north, a, eastEdge, half);
                var right = Edge(east + (eastEdge ? size : 0),
                    north + (eastEdge ? 0 : size), b, eastEdge, -half);
                for (int t = -half; t <= half; t += GlobeEdgeStep)
                {
                    var l = left[t];
                    var r = right[t];
                    float gap = l.Position.DistanceTo(r.Position);
                    max = Math.Max(max, gap);
                    total += gap;
                    count++;
                    if (GeographicTerrain is not null)
                    {
                        maxUvGap = Math.Max(maxUvGap, l.GeographicUv.DistanceTo(r.GeographicUv));
                        uvPairs++;
                    }
                }
            }
            GD.Print(FormattableString.Invariant(
                $"[globe-terrain-check] {a}/{b}m indexed chunk edges max/mean={max * 1000:F3}/{total / count * 1000:F3}mm (n={count})"));
            pass &= max <= 0.002;
        }
        if (GeographicTerrain is not null)
        {
            GD.Print(FormattableString.Invariant(
                $"[globe-terrain-check] geodetic imagery UV max gap={maxUvGap:G}deg (n={uvPairs})"));
            pass &= maxUvGap == 0;
        }
        double focusEast = _focus.X, focusNorth = -_focus.Z;
        double ground = _map.HeightAt(focusEast, focusNorth);
        GD.Print(FormattableString.Invariant($"[globe-terrain-check] ground={ground:F3}m MSL"));
        pass &= _farTerrain?.ReportGlobeOverlap(ChunkHeight) == true;
        if (_waterwayData is { } water)
            GlobeCheck.MeasureWaterTileEdges(globe, water, focusEast, focusNorth);
        return GlobeCheck.MeasureMeshProjection(globe, focusEast, focusNorth, ground) && pass;

        float? ChunkHeight(double e, double n)
        {
            Vector2I cell = ChunkCenter(new Vector3((float)e, 0, (float)-n));
            if (!_chunks.TryGetValue(cell, out Chunk? chunk) || chunk.Node.Mesh is not ArrayMesh mesh)
                return null;
            var p = new Vector2((float)(e - (cell.X * size - _mapHalfMeters + half)),
                (float)((cell.Y * size - _mapHalfMeters + half) - n));
            using var arrays = mesh.SurfaceGetArrays(0);
            var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            float[]? c0 = arrays[(int)Mesh.ArrayType.Custom0].VariantType == Variant.Type.PackedFloat32Array
                ? arrays[(int)Mesh.ArrayType.Custom0].AsFloat32Array() : null;
            float[]? c1 = arrays[(int)Mesh.ArrayType.Custom1].VariantType == Variant.Type.PackedFloat32Array
                ? arrays[(int)Mesh.ArrayType.Custom1].AsFloat32Array() : null;
            double cEast = cell.X * size - _mapHalfMeters + half;
            double cNorth = cell.Y * size - _mapHalfMeters + half;
            Vector3 Morphed(int idx)
            {
                if (c0 is null || c1 is null) return vertices[idx];
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(
                    (cEast + uv[idx].X) - focusEast, (cNorth - uv[idx].Y) - focusNorth,
                    c0[o + 3], c1[o + 3]);
                return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
            }
            for (int i = 0; i < indices.Length; i += 3)
            {
                int a = indices[i], b = indices[i + 1], c = indices[i + 2];
                Vector2 ab = uv[b] - uv[a], ac = uv[c] - uv[a], ap = p - uv[a];
                float wB = ap.Cross(ac) / ab.Cross(ac), wC = ab.Cross(ap) / ab.Cross(ac);
                if (wB >= -1e-5f && wC >= -1e-5f && wB + wC <= 1.00001f)
                {
                    Vector3 va = Morphed(a), vb = Morphed(b), vc = Morphed(c);
                    return (chunk.Node.GlobalTransform * (va + (vb - va) * wB + (vc - va) * wC)).Y;
                }
            }
            return null;
        }

        Dictionary<int, (Vector3 Position, Vector2 GeographicUv)> Edge(
            double e, double n, int step, bool eastEdge, int side)
        {
            using var mesh = BuildGlobeGrid(globe, e, n, size, step);
            using var surface = mesh.SurfaceGetArrays(0);
            var positions = surface[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var offsets = surface[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            var geographic = GeographicTerrain is null ? null : surface[(int)Mesh.ArrayType.TexUV2].AsVector2Array();
            var indices = surface[(int)Mesh.ArrayType.Index].AsInt32Array();
            Transform3D transform = globe.MeshTransform(globe.UnitAt(e + half, n + half).Basis);
            var points = new Dictionary<int, (Vector3, Vector2)>();
            for (int i = 0; i < indices.Length; i++)
            {
                int j = indices[i], k = indices[i % 3 == 2 ? i - 2 : i + 1];
                float a = eastEdge ? offsets[j].X : -offsets[j].Y;
                float b = eastEdge ? offsets[k].X : -offsets[k].Y;
                if (a != side || b != side)
                    continue;
                int t = (int)(eastEdge ? offsets[j].Y : offsets[j].X);
                int u = (int)(eastEdge ? offsets[k].Y : offsets[k].X);
                if (Math.Abs(t - u) != GlobeEdgeStep)
                    throw new InvalidOperationException("Unexpected globe boundary segment length.");
                points[t] = (transform * positions[j], geographic?[j] ?? default);
                points[u] = (transform * positions[k], geographic?[k] ?? default);
            }
            return points;
        }
    }

    /// <summary>
    /// Height of the drawn near-terrain triangle (lattice <paramref name="step"/>, chunk lift
    /// included) at a point. This is what covers or reveals anything laid on the ground.
    /// </summary>
    internal double RenderedHeightAt(double east, double north, int step)
    {
        double x = Math.Floor(east / step), y = Math.Floor(north / step);
        double fx = east / step - x, fy = north / step - y;
        double a = GridVertexHeight(x * step, y * step, step);
        double b = GridVertexHeight((x + 1) * step, y * step, step);
        double c = GridVertexHeight(x * step, (y + 1) * step, step);
        double d = GridVertexHeight((x + 1) * step, (y + 1) * step, step);
        double height;
        if (TerrainLodMath.ShouldFlipQuadDiagonal(a, b, c, d))
        {
            height = fx <= fy
                ? a * (1.0 - fy) + c * (fy - fx) + d * fx
                : a * (1.0 - fx) + d * fy + b * (fx - fy);
        }
        else if (fx + fy <= 1.0)
        {
            height = a + (b - a) * fx + (c - a) * fy;
        }
        else
        {
            height = d + (c - d) * (1.0 - fx) + (b - d) * (1.0 - fy);
        }

        return height + ChunkLiftMeters;
    }

    private double GridVertexHeight(double east, double north, int step)
    {
        double height = ProfileHeight(east, north, step, out double raw);
        return MeshWaterHeight(east, north, height, raw);
    }

    private double MeshWaterHeight(double east, double north, double height, double raw)
    {
        // Sink the sea floor below the plane to avoid z-fighting. Deepening a
        // river bed must not turn it or adjacent land into a sea-level depression.
        double seaHeight = _profiledTerrain?.Waterways?.Covers(east, north) == true ? raw : height;
        bool water = _profiledTerrain?.Waterways?.IsInland(east, north) == true
            ? _waterMask?.ClassAt(east, north) == WaterClass.Water
            : _waterMask?.IsWaterForMesh(east, north, seaHeight) ?? seaHeight <= 0.5;
        return water ? -10.0 : height;
    }

    /// <summary>
    /// Height from the composed map. Near/carved meshes get the narrow river-bank
    /// shoulder; coarse rows (step 0) sample without it so far terrain stays cheap.
    /// </summary>
    private double ProfileHeight(double east, double north, int stepMeters, out double raw)
    {
        if (_profiledTerrain is not null)
        {
            return _profiledTerrain.HeightAt(
                east, north,
                stepMeters > 0 && stepMeters <= 100 ? WaterwayData.MaxBankShoulder : -1,
                out raw);
        }

        return raw = _map.HeightAt(east, north);
    }

}
