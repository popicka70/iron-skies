using System;
using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class Airfield
{
    /// <summary>
    /// Sentinel yielded by streaming <see cref="BuildSteps"/> while waiting for asynchronous
    /// <see cref="ResourceLoader.LoadThreadedRequest"/> GLB loads to finish without spinning
    /// on the main thread.
    /// </summary>
    internal static readonly object WaitNextFrame = new();

    private readonly record struct DispersalPadBuffers(byte[] Albedo, byte[] Orm, byte[] Normal);

    private static Task<DispersalPadBuffers>? s_dispersalPadTask;
    private static readonly object s_dispersalPadTaskGate = new();

    private static DispersalPadBuffers GenerateDispersalPadPixelBuffers()
    {
        const int n = DispersalTexSize;
        const float padW = 25.5f;
        const float padL = 28.5f;
        const float zCenter = -3.2f;

        var albedo = new byte[n * n * 4];
        var orm = new byte[n * n * 4];
        var normal = new byte[n * n * 3];
        var heightField = new float[n * n];

        static float Hash(int ix, int iy, int seed)
        {
            uint h = (uint)(ix * 374761393 + iy * 668265263 + seed * 1442695041);
            h = (h ^ (h >> 13)) * 1274126177u;
            return ((h ^ (h >> 16)) & 0x00FFFFFFu) / 16777216.0f;
        }

        static float ValueNoise(float x, float y, int seed)
        {
            int ix = (int)MathF.Floor(x);
            int iy = (int)MathF.Floor(y);
            float fx = x - ix;
            float fy = y - iy;
            float ux = fx * fx * (3.0f - 2.0f * fx);
            float uy = fy * fy * (3.0f - 2.0f * fy);
            float a = Hash(ix, iy, seed);
            float b = Hash(ix + 1, iy, seed);
            float c = Hash(ix, iy + 1, seed);
            float d = Hash(ix + 1, iy + 1, seed);
            return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
        }

        static float Fbm(float x, float y, int seed) =>
            0.54f * ValueNoise(x, y, seed)
            + 0.30f * ValueNoise(x * 2.07f + 7.3f, y * 2.07f + 3.1f, seed + 19)
            + 0.16f * ValueNoise(x * 4.19f + 13.7f, y * 4.19f + 11.9f, seed + 47);

        static float SmoothStep(float e0, float e1, float v)
        {
            float t = Math.Clamp((v - e0) / (e1 - e0), 0.0f, 1.0f);
            return t * t * (3.0f - 2.0f * t);
        }

        static byte ToByte(float value) => (byte)Math.Clamp((int)MathF.Round(value * 255.0f), 0, 255);

        for (int py = 0; py < n; py++)
        {
            float v = (py + 0.5f) / n;
            float z = zCenter + (v - 0.5f) * padL;
            int rowBase = py * n;
            for (int px = 0; px < n; px++)
            {
                float u = (px + 0.5f) / n;
                float x = (u - 0.5f) * padW;

                float macro = Fbm(x * 0.22f + 10.0f, z * 0.22f + 10.0f, 1);
                float mid = Fbm(x * 0.95f + 22.0f, z * 0.95f + 5.0f, 2);
                float fine = ValueNoise(x * 5.2f, z * 5.2f, 3);
                float pebble = Hash(px, py, 4);

                float edgeJitter = (macro - 0.5f) * 2.4f + (mid - 0.5f) * 1.1f;
                float qxBay = MathF.Max(MathF.Abs(x) - 8.6f, 0.0f);
                float qzBay = MathF.Max(MathF.Abs(z - 0.2f) - 7.6f, 0.0f);
                float dBay = MathF.Sqrt(qxBay * qxBay + qzBay * qzBay) + edgeJitter * 0.55f;
                float mBay = 1.0f - SmoothStep(0.3f, 3.4f, dBay);

                float fanWidth = 5.4f + SmoothStep(-7.5f, -15.0f, z) * 2.8f;
                float qxFan = MathF.Max(MathF.Abs(x) - fanWidth, 0.0f);
                float qzFan = MathF.Max(MathF.Abs(z + 11.0f) - 3.6f, 0.0f);
                float dFan = MathF.Sqrt(qxFan * qxFan + qzFan * qzFan) + edgeJitter * 0.65f;
                float mFan = 1.0f - SmoothStep(0.2f, 3.3f, dFan);

                float alpha = MathF.Max(mBay, mFan * 0.92f);
                if (MathF.Abs(x) < 7.8f && z > -8.2f && z < 6.6f)
                {
                    alpha = 1.0f;
                }

                float inTrackZ = SmoothStep(3.8f, 1.5f, z) * (1.0f - SmoothStep(-14.5f, -16.8f, z));
                float drift = MathF.Sin((z + 2.0f) * 0.12f) * 0.25f;
                float dxL = (x + 0.95f - drift) / 0.42f;
                float dxR = (x - 0.95f - drift) / 0.42f;
                float dxC = (x - drift * 0.7f) / 0.30f;
                float mainL = MathF.Exp(-(dxL * dxL));
                float mainR = MathF.Exp(-(dxR * dxR));
                float tailC = MathF.Exp(-(dxC * dxC)) * 0.55f;
                float tracks = Math.Clamp((mainL + mainR + tailC) * inTrackZ * (0.65f + 0.35f * mid), 0.0f, 1.0f);

                float ox = x / 1.9f;
                float oz = (z + 1.8f) / 2.6f;
                float oilDist = MathF.Sqrt(ox * ox + oz * oz);
                float oil = (1.0f - SmoothStep(0.25f, 1.15f, oilDist)) * SmoothStep(0.32f, 0.78f, mid);

                float gravelMix = SmoothStep(0.28f, 0.74f, macro * 0.55f + mid * 0.45f);
                float r = 0.34f + 0.11f * gravelMix;
                float g = 0.30f + 0.10f * gravelMix;
                float b = 0.23f + 0.08f * gravelMix;

                float grain = (fine - 0.5f) * 0.055f + (pebble - 0.5f) * 0.075f + (macro - 0.5f) * 0.06f;
                r += grain;
                g += grain * 0.95f;
                b += grain * 0.85f;

                r = r * (1.0f - tracks * 0.24f) + 0.22f * tracks * 0.24f;
                g = g * (1.0f - tracks * 0.26f) + 0.18f * tracks * 0.26f;
                b = b * (1.0f - tracks * 0.28f) + 0.13f * tracks * 0.28f;

                r *= 1.0f - oil * 0.48f;
                g *= 1.0f - oil * 0.50f;
                b *= 1.0f - oil * 0.52f;

                float wallProx = SmoothStep(5.8f, 7.7f, MathF.Max(MathF.Abs(x), z + 1.2f));
                float vergeGrass = Math.Clamp((1.0f - alpha) * 0.7f + wallProx * SmoothStep(0.50f, 0.82f, mid) * 0.45f, 0.0f, 0.65f);
                r = r * (1.0f - vergeGrass) + 0.22f * vergeGrass;
                g = g * (1.0f - vergeGrass) + 0.27f * vergeGrass;
                b = b * (1.0f - vergeGrass) + 0.15f * vergeGrass;

                byte alphaByte = ToByte(Math.Clamp(alpha, 0.0f, 1.0f));
                int idx4 = (rowBase + px) * 4;
                albedo[idx4 + 0] = ToByte(Math.Clamp(r, 0.04f, 0.85f));
                albedo[idx4 + 1] = ToByte(Math.Clamp(g, 0.04f, 0.85f));
                albedo[idx4 + 2] = ToByte(Math.Clamp(b, 0.04f, 0.85f));
                albedo[idx4 + 3] = alphaByte;

                float rough = Math.Clamp(0.94f - oil * 0.24f - tracks * 0.05f + (pebble - 0.5f) * 0.05f, 0.62f, 0.98f);
                float ao = Math.Clamp(1.0f - tracks * 0.16f - oil * 0.18f - (0.5f - pebble) * 0.06f, 0.55f, 1.0f);
                orm[idx4 + 0] = ToByte(ao);
                orm[idx4 + 1] = ToByte(rough);
                orm[idx4 + 2] = 0;
                orm[idx4 + 3] = alphaByte;

                heightField[rowBase + px] = (mid - 0.5f) * 0.09f + (fine - 0.5f) * 0.14f
                    + (pebble - 0.5f) * 0.20f - tracks * 0.24f;
            }
        }

        for (int py = 0; py < n; py++)
        {
            int ym = Math.Max(0, py - 1);
            int yp = Math.Min(n - 1, py + 1);
            int rowBase = py * n;
            for (int px = 0; px < n; px++)
            {
                int xm = Math.Max(0, px - 1);
                int xp = Math.Min(n - 1, px + 1);
                float dx = (heightField[rowBase + xp] - heightField[rowBase + xm]) * 0.55f;
                float dy = (heightField[yp * n + px] - heightField[ym * n + px]) * 0.55f;
                float invLen = 1.0f / MathF.Sqrt(dx * dx + dy * dy + 1.0f);
                int idx3 = (rowBase + px) * 3;
                normal[idx3 + 0] = ToByte((-dx * invLen) * 0.5f + 0.5f);
                normal[idx3 + 1] = ToByte((-dy * invLen) * 0.5f + 0.5f);
                normal[idx3 + 2] = ToByte(invLen * 0.5f + 0.5f);
            }
        }

        return new DispersalPadBuffers(albedo, orm, normal);
    }

    private static void UploadDispersalPadBuffers(in DispersalPadBuffers buffers)
    {
        if (_dispersalAlbedo is not null && _dispersalNormal is not null && _dispersalOrm is not null)
        {
            return;
        }

        const int n = DispersalTexSize;
        Image albedoImg = Image.CreateFromData(n, n, false, Image.Format.Rgba8, buffers.Albedo);
        Image ormImg = Image.CreateFromData(n, n, false, Image.Format.Rgba8, buffers.Orm);
        Image normalImg = Image.CreateFromData(n, n, false, Image.Format.Rgb8, buffers.Normal);
        albedoImg.GenerateMipmaps();
        normalImg.GenerateMipmaps();
        ormImg.GenerateMipmaps();
        _dispersalAlbedo = ImageTexture.CreateFromImage(albedoImg);
        _dispersalNormal = ImageTexture.CreateFromImage(normalImg);
        _dispersalOrm = ImageTexture.CreateFromImage(ormImg);
    }

    private static IEnumerable EnsureDispersalPadTexturesSteps(bool streaming)
    {
        if (_dispersalAlbedo is not null && _dispersalNormal is not null && _dispersalOrm is not null)
        {
            yield break;
        }

        if (!streaming)
        {
            UploadDispersalPadBuffers(GenerateDispersalPadPixelBuffers());
            yield break;
        }

        Task<DispersalPadBuffers> task;
        lock (s_dispersalPadTaskGate)
        {
            task = s_dispersalPadTask ??= Task.Run(GenerateDispersalPadPixelBuffers);
        }

        while (!task.IsCompleted)
        {
            yield return WaitNextFrame;
        }

        DispersalPadBuffers buffers = task.GetAwaiter().GetResult();
        const int n = DispersalTexSize;
        if (_dispersalAlbedo is null)
        {
            Image albedoImg = Image.CreateFromData(n, n, false, Image.Format.Rgba8, buffers.Albedo);
            albedoImg.GenerateMipmaps();
            _dispersalAlbedo = ImageTexture.CreateFromImage(albedoImg);
            yield return WaitNextFrame;
        }

        if (_dispersalNormal is null)
        {
            Image normalImg = Image.CreateFromData(n, n, false, Image.Format.Rgb8, buffers.Normal);
            normalImg.GenerateMipmaps();
            _dispersalNormal = ImageTexture.CreateFromImage(normalImg);
            yield return WaitNextFrame;
        }

        if (_dispersalOrm is null)
        {
            Image ormImg = Image.CreateFromData(n, n, false, Image.Format.Rgba8, buffers.Orm);
            ormImg.GenerateMipmaps();
            _dispersalOrm = ImageTexture.CreateFromImage(ormImg);
            yield return WaitNextFrame;
        }
    }

    private static Mesh? CacheModelMeshFromScene(string modelId, string path, PackedScene? scene)
    {
        Node3D? root = scene?.Instantiate<Node3D>();
        if (root is null)
        {
            GD.PushWarning($"Airfield: could not instantiate {path}");
            return null;
        }

        Mesh? found = FindFirstMesh(root);
        root.Free();
        if (found is null)
        {
            GD.PushWarning($"Airfield: no MeshInstance3D inside {path}");
            return null;
        }

        Mesh processed = ApplyAuthoredSurfaceShaders(found);
        _modelMeshCache[modelId] = processed;
        return processed;
    }

    private IEnumerable BuildStructuresSteps(
        ITerrainSource map, AirfieldSurfaceProfile profile, ApronBay[] bays, bool streaming)
    {
        EnsureShadowTextures();
        foreach (object? step in EnsureDispersalPadTexturesSteps(streaming))
        {
            yield return step;
        }

        IReadOnlyList<AirfieldPlacement> placements = AirfieldStructureLayout.PlacementsFor(profile);
        var grouped = new Dictionary<string, List<(AirfieldPlacement Placement, Transform3D Transform)>>(
            StringComparer.OrdinalIgnoreCase);

        Func<double, double, double> heightAt = (e, n) => VisualGroundHeightAt(map, bays, e, n);
        double headingDeg = _placement.GridHeadingRad * (180.0 / System.Math.PI);
        int shadowDecals = 0;

        foreach (AirfieldPlacement p in placements)
        {
            if (!AirfieldStructureLayout.Catalog.TryGetValue(p.ModelId, out AirfieldModelSpec? spec))
            {
                continue;
            }

            if (!AirfieldStructureLayout.IsClearOfSecondaryRunways(
                in _placement, p.EastOffset, p.Along, spec.HalfWidthMeters, spec.HalfLengthMeters, p.YawDeg))
            {
                continue;
            }

            (double east, double north) = LocalToWorld(p.EastOffset, p.Along);
            double worldYawDeg = p.YawDeg - headingDeg;
            AirfieldSeatingResult seat = AirfieldStructureLayout.ComputeSeating(
                heightAt, east, north, worldYawDeg, spec);
            Transform3D xform = BuildPlacementTransform(
                east - _placement.CenterEast, north - _placement.CenterNorth, worldYawDeg, seat);

            if (!grouped.TryGetValue(p.ModelId, out var list))
            {
                list = new List<(AirfieldPlacement, Transform3D)>();
                grouped[p.ModelId] = list;
            }

            list.Add((p, xform));

            if (spec.ContactShadowOpacity > 0.0f)
            {
                shadowDecals += AddContactShadows(p, spec, xform);
            }

            if (string.Equals(p.ModelId, "raf-windsock", StringComparison.OrdinalIgnoreCase))
            {
                AddAnimatedWindsock(p, xform, worldYawDeg, spec.VisibilityRangeEndMeters);
            }
        }

        List<(string ModelId, string Path)>? asyncPending = null;
        if (streaming)
        {
            yield return WaitNextFrame;
            foreach (string modelId in grouped.Keys)
            {
                if (_modelMeshCache.TryGetValue(modelId, out Mesh? cached) && GodotObject.IsInstanceValid(cached))
                {
                    continue;
                }

                string path = $"res://assets/airfields/models/{modelId}.glb";
                if (!ResourceLoader.Exists(path, "PackedScene"))
                {
                    continue;
                }

                ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
                if (status != ResourceLoader.ThreadLoadStatus.Loaded
                    && status != ResourceLoader.ThreadLoadStatus.InProgress)
                {
                    ResourceLoader.LoadThreadedRequest(
                        path, "PackedScene", useSubThreads: false, ResourceLoader.CacheMode.Reuse);
                }

                (asyncPending ??= new List<(string, string)>()).Add((modelId, path));
            }

            if (asyncPending is not null)
            {
                while (true)
                {
                    bool anyInProgress = false;
                    for (int i = 0; i < asyncPending.Count; i++)
                    {
                        ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(asyncPending[i].Path);
                        if (status == ResourceLoader.ThreadLoadStatus.InProgress)
                        {
                            anyInProgress = true;
                            break;
                        }
                    }

                    if (!anyInProgress)
                    {
                        break;
                    }

                    yield return WaitNextFrame;
                }
            }
        }

        int loadedModels = 0;
        int placedInstances = 0;
        foreach (KeyValuePair<string, List<(AirfieldPlacement Placement, Transform3D Transform)>> pair in grouped)
        {
            string modelId = pair.Key;
            AirfieldModelSpec spec = AirfieldStructureLayout.Catalog[modelId];
            bool wasCached = _modelMeshCache.TryGetValue(modelId, out Mesh? mesh) && GodotObject.IsInstanceValid(mesh);
            if (!wasCached)
            {
                if (streaming)
                {
                    string path = $"res://assets/airfields/models/{modelId}.glb";
                    if (ResourceLoader.LoadThreadedGetStatus(path) == ResourceLoader.ThreadLoadStatus.Loaded)
                    {
                        mesh = CacheModelMeshFromScene(modelId, path, ResourceLoader.LoadThreadedGet(path) as PackedScene);
                    }
                    else
                    {
                        mesh = LoadModelMesh(modelId);
                    }
                }
                else
                {
                    mesh = LoadModelMesh(modelId);
                }
            }

            if (mesh is null)
            {
                continue;
            }

            loadedModels++;
            var items = pair.Value;
            placedInstances += items.Count;
            GeometryInstance3D.ShadowCastingSetting shadowMode = spec.CastShadows
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off;

            if (items.Count == 1)
            {
                AddChild(new MeshInstance3D
                {
                    Name = $"Airfield_{items[0].Placement.Tag}",
                    Mesh = mesh,
                    Transform = items[0].Transform,
                    CastShadow = shadowMode,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = spec.VisibilityRangeEndMeters,
                });
            }
            else
            {
                var multi = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    InstanceCount = items.Count,
                    Mesh = mesh,
                };
                var buf = new float[items.Count * MultiMeshBulkUpload.StrideTransform];
                for (int i = 0; i < items.Count; i++)
                {
                    MultiMeshBulkUpload.WriteTransform(buf, i, items[i].Transform);
                }
                multi.Buffer = buf;

                AddChild(new MultiMeshInstance3D
                {
                    Name = $"AirfieldBatch_{modelId}",
                    Multimesh = multi,
                    CastShadow = shadowMode,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = spec.VisibilityRangeEndMeters,
                });
            }

            if (streaming && !wasCached)
            {
                // Spread first-time GLB instantiation and shader setup across frames.
                yield return WaitNextFrame;
            }
        }

        AirfieldProfileBudget budget = AirfieldStructureLayout.ComputeBudget(profile);
        GD.Print($"Airfield structures: {_placement.Id} ({profile.Id}, {placedInstances} objects, {loadedModels} models, " +
                 $"{budget.TotalTriangles} tris, {budget.BatchedDrawCalls} batched draws, {shadowDecals} contact decals)");
    }

    private IEnumerable BuildProceduralPropsSteps(
        ITerrainSource map, AirfieldSurfaceProfile profile, ApronBay[] bays, bool streaming)
    {
        IReadOnlyList<AirfieldPropPlacement> planned = AirfieldStructureLayout.PlanProps(
            profile, _placement.LengthMeters, _placement.WidthMeters, _placement.Id, _placement);
        if (planned.Count == 0)
        {
            yield break;
        }

        var grouped = new Dictionary<AirfieldPropKind, (AirfieldSurfaceType Style, List<Transform3D> Transforms)>(7);
        Func<double, double, double> heightAt = (e, n) => VisualGroundHeightAt(map, bays, e, n);
        double headingDeg = _placement.GridHeadingRad * (180.0 / System.Math.PI);

        for (int i = 0; i < planned.Count; i++)
        {
            AirfieldPropPlacement p = planned[i];
            if (!AirfieldStructureLayout.PropCatalog.TryGetValue(p.Kind, out AirfieldPropSpec? spec))
            {
                continue;
            }

            (double east, double north) = LocalToWorld(p.EastOffset, p.Along);
            double worldYawDeg = p.YawDeg - headingDeg;
            AirfieldSeatingResult seat = AirfieldStructureLayout.ComputePropSeating(
                heightAt, east, north, worldYawDeg, spec);
            Transform3D xform = BuildPlacementTransform(
                east - _placement.CenterEast, north - _placement.CenterNorth, worldYawDeg, seat);

            if (!grouped.TryGetValue(p.Kind, out var bucket))
            {
                bucket = (p.SurfaceStyle, new List<Transform3D>(16));
                grouped[p.Kind] = bucket;
            }

            bucket.Transforms.Add(xform);
        }

        if (streaming)
        {
            yield return null;
        }

        ShaderMaterial propMaterial = AirfieldPropMeshes.SharedMaterial;
        int batchDrawCalls = 0;
        foreach (var pair in grouped)
        {
            AirfieldPropKind kind = pair.Key;
            var (style, transforms) = pair.Value;
            if (transforms.Count == 0)
            {
                continue;
            }

            AirfieldPropSpec spec = AirfieldStructureLayout.PropCatalog[kind];
            ArrayMesh mesh = AirfieldPropMeshes.GetMesh(kind, style);
            var multi = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                InstanceCount = transforms.Count,
                Mesh = mesh,
            };
            var buf = new float[transforms.Count * MultiMeshBulkUpload.StrideTransform];
            for (int i = 0; i < transforms.Count; i++)
            {
                MultiMeshBulkUpload.WriteTransform(buf, i, transforms[i]);
            }
            multi.Buffer = buf;

            AddChild(new MultiMeshInstance3D
            {
                Name = $"AirfieldProps_{kind}",
                Multimesh = multi,
                MaterialOverride = propMaterial,
                CastShadow = spec.CastShadows
                    ? GeometryInstance3D.ShadowCastingSetting.On
                    : GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                VisibilityRangeEnd = spec.VisibilityRangeEndMeters,
                VisibilityRangeEndMargin = spec.VisibilityRangeEndMarginMeters,
                VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
            });
            batchDrawCalls++;
            if (streaming)
            {
                yield return null;
            }
        }

        GD.Print($"Airfield props: {_placement.Id} ({profile.Id}, {planned.Count} instances in {batchDrawCalls} MultiMesh draws)");
    }
}
