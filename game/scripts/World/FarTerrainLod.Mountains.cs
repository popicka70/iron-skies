using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Spec 0166 mountain geometry extensions for <see cref="FarTerrainLod"/>:
/// <list type="bullet">
///   <item>Ridge-aligned quad diagonal flipping and matching parent/surface interpolation.</item>
///   <item>Per-vertex mountain relief attributes (<c>COLOR</c>: preserved steepness, ridge
///   convexity, cirque sky-AO, <c>a = 0.0</c>) so 10–50 km cliffs retain full rock contrast.</item>
///   <item>Async coarse-DEM far ridge-horizon shadow map (<c>256×256</c> R8, <c>±64 km</c>,
///   zero main-thread stall and zero steady-state allocations) uploaded to both rock and
///   lowland terrain materials.</item>
/// </list>
/// </summary>
public sealed partial class FarTerrainLod
{
    private static readonly bool IsHeadlessDisplay =
        DisplayServer.GetName().Equals("headless", StringComparison.OrdinalIgnoreCase);

    private static readonly StringName ParamMountainShadowTex = new("mountain_shadow_tex");
    private static readonly StringName ParamMountainShadowRect = new("mountain_shadow_rect");
    private static readonly StringName ParamMountainShadowEnabled = new("mountain_shadow_enabled");

    private readonly TerrainHorizonShadowModel.Workspace _shadowWorkspace = new();
    private readonly double[] _shadowRowMins = new double[TerrainHorizonShadowModel.PaddedSize];
    private readonly double[] _shadowRowMaxs = new double[TerrainHorizonShadowModel.PaddedSize];
    private readonly byte[] _shadowUploadBytes =
        new byte[TerrainHorizonShadowModel.MapSize * TerrainHorizonShadowModel.MapSize];
    private readonly object _shadowGate = new();

    private Image? _shadowImage;
    private ImageTexture? _shadowTexture;
    private Task? _shadowTask;
    private volatile bool _shadowTaskRunning;
    private volatile bool _shadowResultReady;

    private bool _shadowPendingActive;
    private double _shadowPendingCenterEast;
    private double _shadowPendingCenterNorth;
    private double _shadowPendingSunEast;
    private double _shadowPendingSunNorth;
    private double _shadowPendingSunUp;
    private long _shadowPendingGeneration = -1;

    private bool _shadowHasApplied;
    private bool _shadowAppliedEnabled;
    private bool _shadowTexBound;
    private double _shadowBuiltCenterEast;
    private double _shadowBuiltCenterNorth;
    private double _shadowBuiltSunEast;
    private double _shadowBuiltSunNorth;
    private double _shadowBuiltSunUp;
    private long _shadowBuiltGeneration = -1;
    private double _shadowRenderOriginEast;
    private double _shadowRenderOriginNorth;
    private Vector4 _shadowAppliedRect = new(float.NaN, float.NaN, float.NaN, float.NaN);
    private int _shadowLastAtmoRevision = -1;
    private double _shadowLastCheckedFocusE = double.NaN;
    private double _shadowLastCheckedFocusN = double.NaN;

    /// <summary>
    /// Samples one far-ring vertex's crest height, bounded normal, and Spec 0166 mountain
    /// <c>COLOR</c> attributes (<c>r=preserved_sin_slope, g=ridge_convexity_01, b=sky_ao, a=0</c>).
    /// Flat lowlands take the 5-sample early-out with zero extra DEM queries.
    /// </summary>
    private static void SampleFarMountainVertex(
        int ringIndex,
        Func<double, double, double> ringSampler,
        double east,
        double north,
        double stepMeters,
        out float height,
        out Vector3 normal,
        out Color mountainVtx)
    {
        double h = TerrainLodMath.SampleCrestAndNormal(
            ringSampler, east, north, stepMeters,
            out Vec3 nEnu, out double crestE, out double crestN, out double fiveRelief);
        height = (float)h;
        normal = new Vector3((float)nEnu.X, (float)nEnu.Z, (float)-nEnu.Y).Normalized();

        if (h <= TerrainLodMath.WaterFloorMeters)
        {
            mountainVtx = new Color(0.0f, 0.5f, 1.0f, 0.0f);
            return;
        }

        if (h < 120.0 && fiveRelief < 3.0 && nEnu.Z > 0.99)
        {
            double baseSin = Math.Sqrt(Math.Max(0.0, 1.0 - nEnu.Z * nEnu.Z));
            mountainVtx = new Color((float)baseSin, 0.5f, 1.0f, 0.0f);
            return;
        }

        double tightProbe = ringIndex <= 2 ? TerrainLodMath.TightSlopeProbeHalfMeters : 60.0;
        TerrainLodMath.MountainVertexAttributes attr = TerrainLodMath.SampleMountainAttributes(
            ringSampler, east, north, h, nEnu.Z, tightProbe, crestE, crestN);
        mountainVtx = new Color(
            (float)attr.PreservedSinSlope,
            (float)attr.RidgeConvexity01,
            (float)attr.SkyAo,
            0.0f);
    }

    /// <summary>
    /// Emits a clockwise far-ring quad using <see cref="TerrainLodMath.ShouldFlipQuadDiagonal"/>
    /// to align shorelines and steep mountain ridges (<c>&gt; 12 m</c> relief) along their crest.
    /// </summary>
    private static void EmitMountainRingQuad(
        int[] indices, ref int cursor, int a, int b, int c, int d, float[] fineHeights)
    {
        if (TerrainLodMath.ShouldFlipQuadDiagonal(
                fineHeights[a], fineHeights[b], fineHeights[c], fineHeights[d]))
        {
            indices[cursor++] = a;
            indices[cursor++] = c;
            indices[cursor++] = d;
            indices[cursor++] = a;
            indices[cursor++] = d;
            indices[cursor++] = b;
            return;
        }

        indices[cursor++] = a;
        indices[cursor++] = c;
        indices[cursor++] = b;
        indices[cursor++] = b;
        indices[cursor++] = c;
        indices[cursor++] = d;
    }

    private static void InterpolateParent(
        RingSampleData data, int i, int j, int side, out float height, out Vector3 normal)
    {
        bool oddX = (i & 1) != 0;
        bool oddY = (j & 1) != 0;
        if (!oddX && !oddY)
        {
            int idx = j * side + i;
            height = data.ParentHeights[idx];
            normal = data.ParentNormals[idx];
            return;
        }

        if (oddX && !oddY)
        {
            int l = j * side + (i - 1);
            int r = j * side + (i + 1);
            height = 0.5f * (data.ParentHeights[l] + data.ParentHeights[r]);
            normal = (data.ParentNormals[l] + data.ParentNormals[r]).Normalized();
            return;
        }

        if (!oddX && oddY)
        {
            int s = (j - 1) * side + i;
            int n = (j + 1) * side + i;
            height = 0.5f * (data.ParentHeights[s] + data.ParentHeights[n]);
            normal = (data.ParentNormals[s] + data.ParentNormals[n]).Normalized();
            return;
        }

        // Odd-odd center: match parent quad's exact diagonal choice (a-d when flipped, else b-c).
        int ga = (j - 1) * side + (i - 1);
        int gb = (j - 1) * side + (i + 1);
        int gc = (j + 1) * side + (i - 1);
        int gd = (j + 1) * side + (i + 1);
        if (TerrainLodMath.ShouldFlipQuadDiagonal(
                data.ParentHeights[ga], data.ParentHeights[gb],
                data.ParentHeights[gc], data.ParentHeights[gd]))
        {
            height = 0.5f * (data.ParentHeights[ga] + data.ParentHeights[gd]);
            normal = (data.ParentNormals[ga] + data.ParentNormals[gd]).Normalized();
        }
        else
        {
            height = 0.5f * (data.ParentHeights[gb] + data.ParentHeights[gc]);
            normal = (data.ParentNormals[gb] + data.ParentNormals[gc]).Normalized();
        }
    }

    private static void InterpolateGlobeParentOddOdd(
        RingSampleData data,
        int[] map,
        Vector3[] projectedCoarsePos,
        Vector3[] projectedCoarseNrm,
        int i,
        int j,
        int side,
        out Vector3 cp,
        out Vector3 cn)
    {
        int ga = (j - 1) * side + (i - 1);
        int gb = (j - 1) * side + (i + 1);
        int gc = (j + 1) * side + (i - 1);
        int gd = (j + 1) * side + (i + 1);
        if (TerrainLodMath.ShouldFlipQuadDiagonal(
                data.ParentHeights[ga], data.ParentHeights[gb],
                data.ParentHeights[gc], data.ParentHeights[gd]))
        {
            int a = map[ga];
            int d = map[gd];
            cp = 0.5f * (projectedCoarsePos[a] + projectedCoarsePos[d]);
            cn = (projectedCoarseNrm[a] + projectedCoarseNrm[d]).Normalized();
        }
        else
        {
            int b = map[gb];
            int c = map[gc];
            cp = 0.5f * (projectedCoarsePos[b] + projectedCoarsePos[c]);
            cn = (projectedCoarseNrm[b] + projectedCoarseNrm[c]).Normalized();
        }
    }

    private static void CollectRing0InnerBoundaryEdges(
        RingSampleData ring0, int[] map, List<(int A, int B)> edges)
    {
        int cells = ring0.Ring.CellsPerSide;
        int side = ring0.Ring.VerticesPerSide;
        bool[] emit = ring0.QuadEmit;

        for (int j = 0; j < cells; j++)
        {
            for (int i = 0; i < cells; i++)
            {
                if (!emit[j * cells + i])
                    continue;
                int a = map[j * side + i];
                int b = map[j * side + i + 1];
                int c = map[(j + 1) * side + i];
                int d = map[(j + 1) * side + i + 1];

                // If an interior neighbor quad was skipped, add a skirt along the shared edge.
                if (j > 0 && !emit[(j - 1) * cells + i])
                    edges.Add((a, b));
                if (j < cells - 1 && !emit[(j + 1) * cells + i])
                    edges.Add((d, c));
                if (i > 0 && !emit[j * cells + (i - 1)])
                    edges.Add((c, a));
                if (i < cells - 1 && !emit[j * cells + (i + 1)])
                    edges.Add((b, d));
            }
        }
    }

    /// <summary>
    /// Samples the rendered clipmap mesh triangle at absolute ENU (east, north), applying the
    /// exact GPU vertex-shader geomorph and matching ridge-aligned quad diagonals.
    /// Used only by TerrainLodCapture.
    /// </summary>
    internal bool SampleRenderedSurface(
        double east, double north, double focusEast, double focusNorth,
        out double height, out Vector3 normal, out string ringLabel)
    {
        height = 0.0;
        normal = Vector3.Up;
        ringLabel = "far";
        if (_builtRingCount <= 0)
            return false;

        for (int k = 0; k < _builtRingCount; k++)
        {
            if (_builtLayouts[k] is not { } layout
                || _ringMeshes[k, _ringFrontSlot[k]] is not { } mesh
                || mesh.GetSurfaceCount() == 0)
                continue;

            TerrainLodMath.ClipmapRing ring = layout.Ring;
            if (east < ring.MinEast || east > ring.MaxEast || north < ring.MinNorth || north > ring.MaxNorth)
                continue;

            int cells = ring.CellsPerSide;
            int side = ring.VerticesPerSide;
            int i = Math.Clamp((int)Math.Floor((east - ring.MinEast) / ring.StepMeters), 0, cells - 1);
            int j = Math.Clamp((int)Math.Floor((north - ring.MinNorth) / ring.StepMeters), 0, cells - 1);
            if (!layout.QuadEmit[j * cells + i])
                continue;

            int a = layout.VertexIndexMap[j * side + i];
            int b = layout.VertexIndexMap[j * side + i + 1];
            int c = layout.VertexIndexMap[(j + 1) * side + i];
            int d = layout.VertexIndexMap[(j + 1) * side + i + 1];

            using var arrays = mesh.SurfaceGetArrays(0);
            var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
            var c0 = arrays[(int)Mesh.ArrayType.Custom0].AsFloat32Array();
            var c1 = arrays[(int)Mesh.ArrayType.Custom1].AsFloat32Array();
            var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            Vector2[]? uvs = Globe is not null ? arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array() : null;

            Vector3 MorphedPos(int idx)
            {
                double ve = uvs is not null ? layout.AnchorEast + uvs[idx].X : vertices[idx].X;
                double vn = uvs is not null ? layout.AnchorNorth - uvs[idx].Y : -vertices[idx].Z;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
            }

            Vector3 MorphedNrm(int idx)
            {
                double ve = uvs is not null ? layout.AnchorEast + uvs[idx].X : vertices[idx].X;
                double vn = uvs is not null ? layout.AnchorNorth - uvs[idx].Y : -vertices[idx].Z;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return (normals[idx] + new Vector3(c1[o], c1[o + 1], c1[o + 2]) * m).Normalized();
            }

            bool flipped = IsQuadFlippedInIndices(indices, a, b, c, d);
            double tx = (east - (ring.MinEast + i * ring.StepMeters)) / ring.StepMeters;
            double ty = (north - (ring.MinNorth + j * ring.StepMeters)) / ring.StepMeters;
            Vector3 v;
            Vector3 n;
            if (flipped)
            {
                if (tx <= ty)
                {
                    float wD = (float)tx, wC = (float)(ty - tx), wA = (float)(1.0 - ty);
                    v = MorphedPos(a) * wA + MorphedPos(c) * wC + MorphedPos(d) * wD;
                    n = (MorphedNrm(a) * wA + MorphedNrm(c) * wC + MorphedNrm(d) * wD).Normalized();
                }
                else
                {
                    float wD = (float)ty, wB = (float)(tx - ty), wA = (float)(1.0 - tx);
                    v = MorphedPos(a) * wA + MorphedPos(d) * wD + MorphedPos(b) * wB;
                    n = (MorphedNrm(a) * wA + MorphedNrm(d) * wD + MorphedNrm(b) * wB).Normalized();
                }
            }
            else if (tx + ty <= 1.0)
            {
                float wB = (float)tx, wC = (float)ty, wA = 1.0f - wB - wC;
                v = MorphedPos(a) * wA + MorphedPos(b) * wB + MorphedPos(c) * wC;
                n = (MorphedNrm(a) * wA + MorphedNrm(b) * wB + MorphedNrm(c) * wC).Normalized();
            }
            else
            {
                float wC = (float)(1.0 - tx), wB = (float)(1.0 - ty), wD = 1.0f - wB - wC;
                v = MorphedPos(d) * wD + MorphedPos(c) * wC + MorphedPos(b) * wB;
                n = (MorphedNrm(d) * wD + MorphedNrm(c) * wC + MorphedNrm(b) * wB).Normalized();
            }

            ringLabel = $"far_r{k}_{(int)ring.StepMeters}m";
            return ExtractSample(layout, east, north, v, n, out height, out normal);
        }

        return false;
    }

    private static bool IsQuadFlippedInIndices(int[] indices, int a, int b, int c, int d)
    {
        for (int t = 0; t + 2 < indices.Length; t += 3)
        {
            if (indices[t] == a && indices[t + 1] == c)
                return indices[t + 2] == d;
        }

        return false;
    }

    private bool ExtractSample(
        BuiltRingLayout layout, double east, double north, Vector3 v, Vector3 n, out double height, out Vector3 normal)
    {
        if (Globe is { } globe)
        {
            GlobeGeodesy.Frame anchor = globe.UnitAt(layout.AnchorEast, layout.AnchorNorth).Basis;
            GlobeGeodesy.Frame surface = globe.SurfaceAt(east, north);
            Vec3 ecefPos = anchor.Origin + anchor.ToEcefVector(SimBridge.ToSim(v));
            height = (ecefPos - surface.Origin).Dot(surface.Up);
            Vec3 ecefN = anchor.ToEcefVector(SimBridge.ToSim(n));
            normal = new Vector3(
                (float)ecefN.Dot(surface.East),
                (float)ecefN.Dot(surface.Up),
                (float)-ecefN.Dot(surface.North)).Normalized();
            return true;
        }

        height = v.Y;
        normal = n.Normalized();
        return true;
    }

    /// <summary>
    /// Synchronizes the floating render origin for <c>mountain_shadow_rect</c> so the far
    /// shadow map never shifts on a 16 km <see cref="RenderOrigin"/> rebase.
    /// </summary>
    internal void SetMountainShadowOrigin(double originEast, double originNorth)
    {
        if (originEast == _shadowRenderOriginEast && originNorth == _shadowRenderOriginNorth)
            return;
        _shadowRenderOriginEast = originEast;
        _shadowRenderOriginNorth = originNorth;
        if (_shadowAppliedEnabled)
            ApplyMountainShadowRect();
    }

    private Func<double, double, double> GetShadowHeightSampler()
    {
        if (GeographicHeightByRing is { } geo)
        {
            // Ring 3 samples GeodeticTerrain.Mid (h300, ~280 m spacing, includeInset30: false),
            // matching our 500 m shadow texel with zero 30 m inset cache pressure.
            return (e, n) => geo(e, n, 3);
        }

        return (e, n) => Math.Abs(e) > _mapHalfExtent || Math.Abs(n) > _mapHalfExtent
            ? 0.0
            : _heightAt(e, n);
    }

    private static bool TryGetActiveSunDirectionEnu(out double sunEast, out double sunNorth, out double sunUp)
    {
        SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
        if (!SkyAtmosphereApplier.SunIsMainLight(in atmo))
        {
            sunEast = sunNorth = sunUp = 0.0;
            return false;
        }

        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        if (!TerrainHorizonShadowModel.IsSunInRange(sy))
        {
            sunEast = sunNorth = sunUp = 0.0;
            return false;
        }

        double lenSq = (double)sx * sx + (double)sy * sy + (double)sz * sz;
        if (lenSq < 1e-8)
        {
            sunEast = sunNorth = sunUp = 0.0;
            return false;
        }

        double invLen = 1.0 / Math.Sqrt(lenSq);
        sunEast = sx * invLen;
        sunNorth = -sz * invLen;
        sunUp = sy * invLen;
        return TerrainHorizonShadowModel.IsSunInRange(sunUp);
    }

    private void StepMountainShadowMap()
    {
        if (IsHeadlessDisplay || _rockMaterial is null || _stopping)
            return;

        if (_shadowResultReady)
            CommitPendingMountainShadow();

        if (!TryGetActiveSunDirectionEnu(out double sunEast, out double sunNorth, out double sunUp))
        {
            if (_shadowAppliedEnabled)
                SetMountainShadowEnabled(false);
            _shadowHasApplied = false;
            return;
        }

        long gen = Interlocked.Read(ref _cacheGeneration);
        int atmoRev = SkyAtmosphereModel.CurrentRevision;
        if (_shadowHasApplied
            && _shadowBuiltGeneration == gen
            && atmoRev == _shadowLastAtmoRevision
            && _focusEast == _shadowLastCheckedFocusE
            && _focusNorth == _shadowLastCheckedFocusN)
        {
            return;
        }

        bool needUpdate = _shadowBuiltGeneration != gen
            || TerrainHorizonShadowModel.NeedsUpdate(
                _shadowHasApplied,
                _focusEast, _focusNorth,
                _shadowBuiltCenterEast, _shadowBuiltCenterNorth,
                sunEast, sunNorth, sunUp,
                _shadowBuiltSunEast, _shadowBuiltSunNorth, _shadowBuiltSunUp);

        if (!needUpdate)
        {
            _shadowLastAtmoRevision = atmoRev;
            _shadowLastCheckedFocusE = _focusEast;
            _shadowLastCheckedFocusN = _focusNorth;
            return;
        }

        if (_shadowTaskRunning)
            return;

        StartMountainShadow(gen, sunEast, sunNorth, sunUp);
    }

    // Apart from the check, or the check would create the object for the lambda in every frame.
    private void StartMountainShadow(long gen, double sunEast, double sunNorth, double sunUp)
    {
        double centerEast = TerrainHorizonShadowModel.SnapCenter(_focusEast);
        double centerNorth = TerrainHorizonShadowModel.SnapCenter(_focusNorth);
        _shadowTaskRunning = true;
        _shadowTask = Task.Run(() =>
        {
            try
            {
                ComputeMountainShadowOnWorker(centerEast, centerNorth, gen, sunEast, sunNorth, sunUp);
            }
            catch (Exception error)
            {
                GD.PushError($"[far] mountain horizon shadow failed: {error.Message}");
            }
            finally
            {
                _shadowTaskRunning = false;
            }
        });
    }

    private void PrewarmMountainShadowMap()
    {
        if (IsHeadlessDisplay || _rockMaterial is null)
            return;

        WaitForShadowTask();

        if (!TryGetActiveSunDirectionEnu(out double sunEast, out double sunNorth, out double sunUp))
        {
            SetMountainShadowEnabled(false);
            _shadowHasApplied = false;
            return;
        }

        long gen = Interlocked.Read(ref _cacheGeneration);
        double centerEast = TerrainHorizonShadowModel.SnapCenter(_focusEast);
        double centerNorth = TerrainHorizonShadowModel.SnapCenter(_focusNorth);
        long t0 = Stopwatch.GetTimestamp();
        ComputeMountainShadowOnWorker(centerEast, centerNorth, gen, sunEast, sunNorth, sunUp);
        CommitPendingMountainShadow();
        double ms = ElapsedMilliseconds(t0);
        if (_shadowAppliedEnabled)
        {
            GD.Print($"[far] mountain shadow prewarm {TerrainHorizonShadowModel.MapSize}² "
                     + $"±{TerrainHorizonShadowModel.HalfExtentMeters / 1000.0:0} km "
                     + $"relief={_shadowWorkspace.MaxHeight - _shadowWorkspace.MinHeight:0} m "
                     + $"in {ms:0.0} ms");
        }
    }

    private void ComputeMountainShadowOnWorker(
        double centerEast, double centerNorth, long generation,
        double sunEast, double sunNorth, double sunUp)
    {
        if (_stopping)
            return;

        if (TerrainHorizonShadowModel.PrepareHeightUpdate(
                _shadowWorkspace, centerEast, centerNorth, generation,
                out int shiftCol, out int shiftRow, out bool reuseOverlap))
        {
            Func<double, double, double> sampler = GetShadowHeightSampler();
            Parallel.For(0, TerrainHorizonShadowModel.PaddedSize, BackgroundParallelOptions, row =>
            {
                TerrainHorizonShadowModel.UpdateHeightsRow(
                    _shadowWorkspace, row, centerEast, centerNorth, shiftCol, shiftRow, reuseOverlap,
                    sampler, out double rMin, out double rMax);
                _shadowRowMins[row] = rMin;
                _shadowRowMaxs[row] = rMax;
            });

            double minH = double.PositiveInfinity;
            double maxH = double.NegativeInfinity;
            for (int r = 0; r < TerrainHorizonShadowModel.PaddedSize; r++)
            {
                if (_shadowRowMins[r] < minH) minH = _shadowRowMins[r];
                if (_shadowRowMaxs[r] > maxH) maxH = _shadowRowMaxs[r];
            }

            TerrainHorizonShadowModel.FinalizeHeightUpdate(
                _shadowWorkspace, centerEast, centerNorth, generation, minH, maxH);
        }

        bool active = _shadowWorkspace.HasRelief && TerrainHorizonShadowModel.IsSunInRange(sunUp);
        if (active)
        {
            Parallel.For(0, TerrainHorizonShadowModel.MapSize, BackgroundParallelOptions, row =>
                TerrainHorizonShadowModel.ComputeShadowRow(
                    _shadowWorkspace, row, sunEast, sunNorth, sunUp));
        }

        lock (_shadowGate)
        {
            if (active)
            {
                Buffer.BlockCopy(
                    _shadowWorkspace.ShadowBytes, 0,
                    _shadowUploadBytes, 0,
                    _shadowUploadBytes.Length);
            }

            _shadowPendingActive = active;
            _shadowPendingCenterEast = centerEast;
            _shadowPendingCenterNorth = centerNorth;
            _shadowPendingSunEast = sunEast;
            _shadowPendingSunNorth = sunNorth;
            _shadowPendingSunUp = sunUp;
            _shadowPendingGeneration = generation;
            _shadowResultReady = true;
        }
    }

    private void CommitPendingMountainShadow()
    {
        bool active;
        lock (_shadowGate)
        {
            if (!_shadowResultReady)
                return;

            active = _shadowPendingActive;
            _shadowBuiltCenterEast = _shadowPendingCenterEast;
            _shadowBuiltCenterNorth = _shadowPendingCenterNorth;
            _shadowBuiltSunEast = _shadowPendingSunEast;
            _shadowBuiltSunNorth = _shadowPendingSunNorth;
            _shadowBuiltSunUp = _shadowPendingSunUp;
            _shadowBuiltGeneration = _shadowPendingGeneration;
            _shadowHasApplied = true;
            _shadowResultReady = false;

            if (active)
            {
                if (_shadowImage is null)
                {
                    _shadowImage = Image.CreateFromData(
                        TerrainHorizonShadowModel.MapSize,
                        TerrainHorizonShadowModel.MapSize,
                        false,
                        Image.Format.R8,
                        _shadowUploadBytes);
                    _shadowTexture = ImageTexture.CreateFromImage(_shadowImage);
                }
                else
                {
                    _shadowImage.SetData(
                        TerrainHorizonShadowModel.MapSize,
                        TerrainHorizonShadowModel.MapSize,
                        false,
                        Image.Format.R8,
                        _shadowUploadBytes);
                    _shadowTexture!.Update(_shadowImage);
                }
            }
        }

        if (!active)
        {
            SetMountainShadowEnabled(false);
            return;
        }

        if (!_shadowTexBound && _shadowTexture is not null)
        {
            _rockMaterial.SetShaderParameter(ParamMountainShadowTex, _shadowTexture);
            if (!ReferenceEquals(_lowlandMaterial, _rockMaterial))
                _lowlandMaterial.SetShaderParameter(ParamMountainShadowTex, _shadowTexture);
            _shadowTexBound = true;
        }

        ApplyMountainShadowRect();
        SetMountainShadowEnabled(true);
    }

    private void ApplyMountainShadowRect()
    {
        TerrainHorizonShadowModel.RenderRect r = TerrainHorizonShadowModel.ComputeRenderRect(
            _shadowBuiltCenterEast, _shadowBuiltCenterNorth,
            _shadowRenderOriginEast, _shadowRenderOriginNorth);
        var rect = new Vector4((float)r.X, (float)r.Y, (float)r.Width, (float)r.Height);
        if (rect == _shadowAppliedRect)
            return;

        _shadowAppliedRect = rect;
        _rockMaterial.SetShaderParameter(ParamMountainShadowRect, rect);
        if (!ReferenceEquals(_lowlandMaterial, _rockMaterial))
            _lowlandMaterial.SetShaderParameter(ParamMountainShadowRect, rect);
    }

    private void SetMountainShadowEnabled(bool enabled)
    {
        if (_shadowAppliedEnabled == enabled && _shadowHasApplied)
            return;

        _shadowAppliedEnabled = enabled;
        float val = enabled ? 1.0f : 0.0f;
        _rockMaterial.SetShaderParameter(ParamMountainShadowEnabled, val);
        if (!ReferenceEquals(_lowlandMaterial, _rockMaterial))
            _lowlandMaterial.SetShaderParameter(ParamMountainShadowEnabled, val);
    }

    private void WaitForShadowTask()
    {
        Task? pending = _shadowTask;
        if (pending is null)
            return;
        try
        {
            pending.Wait(1500);
        }
        catch
        {
        }
        _shadowTask = null;
    }

    private void ShutdownMountainShadowMap()
    {
        WaitForShadowTask();
        _shadowTexture?.Dispose();
        _shadowTexture = null;
        _shadowImage?.Dispose();
        _shadowImage = null;
        _shadowTexBound = false;
        _shadowAppliedEnabled = false;
    }
}
