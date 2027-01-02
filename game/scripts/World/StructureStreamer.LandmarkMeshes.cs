using System;
using System.Buffers;
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using Godot;
using FileAccess = Godot.FileAccess;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer : Node3D
{
    private void BuildLandmark(Landmark landmark, PackedScene? preloadedScene = null, bool allowSyncLoad = true)
    {
        if (landmark.Built)
        {
            return;
        }

        long start = Stopwatch.GetTimestamp();
        BuildingDamageFlags dmgFlags = BuildingDamageFlags.Intact;
        DamageStage effectiveStage = DamageStage.Intact;
        float scorchF = 0.0f;
        uint segRev = 0u;
        if (_destructionState is not null)
        {
            if (DestructionConfig.IsBridgeOrDamKind(landmark.Kind))
            {
                if (_destructionState.TryGetSegmentedState(landmark.Key, out SegmentedStructureSnapshot seg))
                {
                    segRev = seg.Revision;
                    if (seg.HasAnyCollapsedSection)
                    {
                        effectiveStage = DamageStage.Gutted;
                        scorchF = 0.85f;
                    }
                    else if (seg.StageBits != 0 || seg.PierCollapsedMask != 0)
                    {
                        effectiveStage = DamageStage.Light;
                        scorchF = 0.50f;
                    }
                }
            }
            else
            {
                dmgFlags = _destructionState.GetLandmarkFlags(landmark.Key);
                effectiveStage = dmgFlags.Stage;
                scorchF = StructureDestructionMapping.ScorchFactor(dmgFlags);
            }
        }

        landmark.AppliedStage = effectiveStage;
        landmark.AppliedScorch = StructureDestructionMapping.QuantizeScorch(scorchF);
        landmark.AppliedBreach = dmgFlags.BreachVariant;
        landmark.AppliedSegmentedRev = segRev;

        bool hasRuinGlb = landmark.Model is { } m
            && LandmarkResourceExists($"res://assets/landmarks/{m.Id}_ruin.glb");
        LandmarkVisualMode visualMode = LandmarkDamageSelector.SelectVisualMode(
            landmark.Kind, landmark.Model is not null, hasRuinGlb, effectiveStage);

        if (landmark.Model is { } model
            && (visualMode is LandmarkVisualMode.AuthoredIntact
                or LandmarkVisualMode.AuthoredScorched
                or LandmarkVisualMode.AuthoredRuinGlb)
            && TryBuildLandmarkModel(landmark, model, visualMode, scorchF, preloadedScene, allowSyncLoad))
        {
            return;
        }

        // Node origin: the lowest ground under the footprint (sampled at every
        // vertex and at most every 10 m along each edge) minus the wall footing.
        // Every element then grounds itself locally against the same sampler
        // (spec 0009 step 13b: the castle's north wall and keep used to sit under
        // the promontory because the whole landmark shared one base).
        float minGround = float.MaxValue;
        for (int i = 0; i < landmark.Ring.Length; i++)
        {
            Vector2 a = landmark.Ring[i];
            Vector2 b = landmark.Ring[(i + 1) % landmark.Ring.Length];
            int steps = Math.Max(1, Mathf.CeilToInt(a.DistanceTo(b) / 10.0f));
            for (int k = 0; k < steps; k++)
            {
                Vector2 point = a.Lerp(b, k / (float)steps);
                minGround = Math.Min(minGround, (float)_map.HeightAt(
                    landmark.Centre.X + point.X, landmark.Centre.Y + point.Y));
            }
        }

        if (minGround == float.MaxValue)
        {
            minGround = (float)_map.HeightAt(landmark.Centre.X, landmark.Centre.Y);
        }

        float baseY = minGround - LandmarkKit.WallFooting;
        Vector2 centre = landmark.Centre;
        LandmarkKit.GroundHeight ground = (east, north) =>
            (float)_map.HeightAt(centre.X + east, centre.Y + north) - baseY;
        LandmarkKit.WaterHeight? water = _map is IWaterSurfaceProvider wp
            ? (east, north) => wp.TryGetWaterSurface(centre.X + east, centre.Y + north, out double wz)
                ? (float)wz - baseY
                : null
            : null;
        Color palette = LandmarkColour(landmark);
        float? reservoirLocal = null;
        float? crestLocal = null;
        if (string.Equals(landmark.Kind, "dam", StringComparison.OrdinalIgnoreCase)
            && DamConfigCatalog.TryGet(landmark.Id, out DamConfig damCfg))
        {
            reservoirLocal = (float)damCfg.ReservoirWaterLevelM - baseY;
            crestLocal = (float)damCfg.CrestAltitudeM - baseY;
        }
        var parameters = new LandmarkKit.Params
        {
            Chimneys = landmark.Chimneys,
            WestTowersMeters = landmark.WestTowersMeters,
            CrossingMeters = landmark.CrossingMeters,
            CrossingSpire = landmark.CrossingSpire,
            WestSpire = landmark.WestSpire,
            WestTowerSide = landmark.WestTowerSide,
            CrossingDome = landmark.CrossingDome,
            KeepMeters = landmark.KeepMeters,
            ChimneyMeters = landmark.ChimneyMeters,
            WidthMeters = landmark.WidthMeters,
            ShaftMeters = landmark.ShaftMeters,
            Top = landmark.Top,
            UpstreamDegrees = landmark.UpstreamDegrees,
            Spans = landmark.Spans,
            Towers = landmark.Towers,
            TowerMeters = landmark.TowerMeters,
            RoofMeters = landmark.RoofMeters,
            Bays = landmark.Bays,
            WaterDegrees = landmark.WaterDegrees,
            Key = landmark.Key,
            Water = water,
            ReservoirWaterLevelMeters = reservoirLocal,
            CrestAltitudeMeters = crestLocal,
            LandmarkId = landmark.Id,
            SegmentedDamage = _destructionState,
        };
        byte archIdx = DestructionConfig.ArchetypeIndexForName(landmark.Kind);
        float rubbleHeightM = _destructionState is not null
            ? (float)_destructionState.GetRubbleHeightM(archIdx)
            : 2.6f;
        DamageStage procStage = DestructionConfig.IsBridgeOrDamKind(landmark.Kind)
            ? DamageStage.Intact
            : dmgFlags.Stage;
        var nearParts = new Dictionary<string, int>();
        var coarseParts = new Dictionary<string, int>();
        var nearDeck = new NetMesh(1024);
        var coarseDeck = new NetMesh(256);
        NetMesh near = LandmarkKit.Build(landmark.Kind, landmark.Ring, landmark.Height,
            landmark.Style, parameters, palette, coarse: false, ground, nearParts,
            nearDeck, procStage, dmgFlags.BreachVariant, rubbleHeightM);
        NetMesh coarse = LandmarkKit.Build(landmark.Kind, landmark.Ring, landmark.Height,
            landmark.Style, parameters, palette, coarse: true, ground, coarseParts,
            coarseDeck, procStage, dmgFlags.BreachVariant, rubbleHeightM);
        (float nearBottom, float nearTop) = Bounds(near);

        var node = new Node3D
        {
            Name = $"Landmark_{landmark.Id}",
            Position = new Vector3(landmark.Centre.X, baseY, -landmark.Centre.Y),
        };
        AddChild(node);
        PlaceOnGlobe(node, centre.X, centre.Y, baseY);
        landmark.Node = node;
        bool shadows = DistanceToFocus(landmark.Centre) <= LandmarkShadowRadius;
        landmark.Near = MakeLandmarkMesh(node, "Near", near, landmark.Palette.BakedDoubleSidedMaterial,
            new Vector4(-2.0f, -1.0f, LandmarkNearFadeStart, LandmarkNearFadeEnd),
            0.0f, LandmarkNearRange, shadows);
        landmark.Coarse = MakeLandmarkMesh(node, "Far", coarse, landmark.Palette.BakedDoubleSidedMaterial,
            new Vector4(LandmarkNearFadeStart, LandmarkNearFadeEnd,
                LandmarkFarFadeStart, LandmarkFarFadeEnd),
            0.0f, LandmarkFarRange, false);
        // Bascule decks are road surfaces: network shader, same as StructureNetwork.
        landmark.NearDeck = MakeLandmarkMesh(node, "NearDeck", nearDeck,
            _networkMaterial,
            new Vector4(-2.0f, -1.0f, LandmarkNearFadeStart, LandmarkNearFadeEnd),
            0.0f, LandmarkNearRange, shadows);
        landmark.CoarseDeck = MakeLandmarkMesh(node, "FarDeck", coarseDeck,
            _networkMaterial,
            new Vector4(LandmarkNearFadeStart, LandmarkNearFadeEnd,
                LandmarkFarFadeStart, LandmarkFarFadeEnd),
            0.0f, LandmarkFarRange, false);

        landmark.GeometryInstances = (landmark.Near is null ? 0 : 1)
            + (landmark.Coarse is null ? 0 : 1)
            + (landmark.NearDeck is null ? 0 : 1)
            + (landmark.CoarseDeck is null ? 0 : 1);
        int nearTris = (near.Count + nearDeck.Count) / 3;
        int coarseTris = (coarse.Count + coarseDeck.Count) / 3;
        landmark.Triangles = nearTris + coarseTris;
        landmark.Bytes = (near.Count + coarse.Count + nearDeck.Count
            + coarseDeck.Count) * 44L;
        RecordLandmarkBuild(landmark);
        GD.Print($"Landmark {landmark.Id} ({landmark.Kind}/{landmark.Style}): "
                 + $"{nearTris} near + {coarseTris} coarse tris in "
                 + $"{Elapsed(start):0.00} ms, {nearBottom:0.0}-{nearTop:0.0} m over the base"
                 + $", base {baseY:0.0} m MSL");
        GD.Print($"  parts: {Describe(nearParts)}");
        GD.Print($"  coarse parts: {Describe(coarseParts)}");
    }

    private static bool ValidModelPlacement(LandmarkModel model) =>
        !string.IsNullOrEmpty(model.Id)
        && System.Text.RegularExpressions.Regex.IsMatch(model.Id, @"\A[a-z0-9-]+\z")
        && model.Size is [> 0, > 0] && Array.TrueForAll(model.Size, float.IsFinite)
        && model.Offset is [_, _] && Array.TrueForAll(model.Offset, float.IsFinite)
        && model.Heading >= 0 && model.Heading < 360;

    private bool TryBuildLandmarkModel(
        Landmark landmark,
        LandmarkModel model,
        LandmarkVisualMode visualMode,
        float scorchFactor,
        PackedScene? preloadedScene = null,
        bool allowSyncLoad = true)
    {
        if (!ValidModelPlacement(model))
        {
            if (_warnedInvalidPlacementLandmarks.Add(landmark.Id))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} has invalid model placement; using recipe");
            }

            return false;
        }

        // ResourceLoader (not FileAccess) resolves imported GLBs in exported PCKs.
        string path = visualMode == LandmarkVisualMode.AuthoredRuinGlb
            ? $"res://assets/landmarks/{model.Id}_ruin.glb"
            : $"res://assets/landmarks/{model.Id}.glb";
        PackedScene? scene = preloadedScene;
        if (scene is null)
        {
            if (!allowSyncLoad)
            {
                if (!LandmarkResourceExists(path) && _failedModelPaths.Add(path))
                {
                    GD.PushWarning($"Structures: landmark {landmark.Id} model {path} missing or invalid; using recipe");
                }

                return false;
            }

            scene = LandmarkResourceExists(path)
                ? ResourceLoader.Load<PackedScene>(path)
                : null;
        }

        Node3D? root = scene?.Instantiate<Node3D>();
        Node3D? grade = root?.GetNodeOrNull<Node3D>("Grade");
        if (root is null
            || root.GetChildCount() != (grade is null ? 3 : 4)
            || root.GetNodeOrNull<MeshInstance3D>("LOD0") is not { Mesh: ArrayMesh nearMesh } near
            || root.GetNodeOrNull<MeshInstance3D>("LOD1") is not { Mesh: ArrayMesh midMesh } mid
            || root.GetNodeOrNull<MeshInstance3D>("LOD2") is not { Mesh: ArrayMesh farMesh } far)
        {
            root?.Free();
            if (_failedModelPaths.Add(path))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} model {path} missing or invalid; using recipe");
            }

            return false;
        }

        root.Name = $"Landmark_{landmark.Id}";
        root.Position = new Vector3(landmark.Centre.X + model.Offset[0], 0,
            -landmark.Centre.Y - model.Offset[1]);
        root.RotationDegrees = new Vector3(0, 90 - model.Heading, 0);
        root.Scale = new Vector3(model.Size[0], 1, model.Size[1]);
        // A rigid model should meet the terrain at its main entrance or foot,
        // not at an unrelated terrain extremum elsewhere in the ring. The
        // `max_skirt` opt-in (spec 0010 Belarus round 3) instead seats the
        // grade plane at the highest terrain under the footprint ring and
        // hangs an earth skirt down to the terrain, so relief cannot bury a
        // long fortress ring (Brest) or float one end over a pond shore
        // (Nesvizh).
        Vector3 contact = root.Transform * (grade?.Position ?? Vector3.Zero);
        float groundY = (float)_map.HeightAt(contact.X, -contact.Z);
        if (landmark.Kind.StartsWith("bridge_", StringComparison.Ordinal)
            && _map is IWaterSurfaceProvider waterProvider)
        {
            if (waterProvider.TryGetWaterSurface(contact.X, -contact.Z, out double contactWater))
            {
                groundY = Math.Max(groundY, (float)contactWater);
            }

            for (int i = 0; i < landmark.Ring.Length; i++)
            {
                Vector2 pt = landmark.Ring[i];
                if (waterProvider.TryGetWaterSurface(
                    landmark.Centre.X + pt.X, landmark.Centre.Y + pt.Y, out double ringWater))
                {
                    groundY = Math.Max(groundY, (float)ringWater);
                }
            }
        }
        if (landmark.GroundFit == "max_skirt")
        {
            float maxGround = float.MinValue;
            for (int i = 0; i < landmark.Ring.Length; i++)
            {
                Vector2 a = landmark.Ring[i];
                Vector2 b = landmark.Ring[(i + 1) % landmark.Ring.Length];
                int steps = Math.Max(1, Mathf.CeilToInt(a.DistanceTo(b) / 5.0f));
                for (int k = 0; k < steps; k++)
                {
                    Vector2 point = a.Lerp(b, k / (float)steps);
                    maxGround = Math.Max(maxGround, (float)_map.HeightAt(
                        landmark.Centre.X + point.X, landmark.Centre.Y + point.Y));
                }
            }

            if (maxGround > float.MinValue)
                groundY = maxGround;
        }

        root.Position += Vector3.Up * (groundY - contact.Y);
        // The skirt is built in the model's pre-globe local space so it
        // follows the floating-origin rebase with its parent.
        Transform3D modelFrame = root.Transform;

        const float midBegin = 1000.0f;
        near.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        mid.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        far.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        ConfigureModelLod(near, 0, midBegin);
        ConfigureModelLod(mid, midBegin, LandmarkNearFadeEnd);
        ConfigureModelLod(far, LandmarkNearFadeEnd, LandmarkFarFadeEnd);
        far.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        ApplyLandmarkMaterials(near, nearMesh, farContrast: false);
        ApplyLandmarkMaterials(mid, midMesh, farContrast: false);
        ApplyLandmarkMaterials(far, farMesh, farContrast: true);
        if (visualMode == LandmarkVisualMode.AuthoredScorched && scorchFactor > 0.001f)
        {
            ApplyModelScorchMaterials(near, nearMesh, scorchFactor);
            ApplyModelScorchMaterials(mid, midMesh, scorchFactor);
            ApplyModelScorchMaterials(far, farMesh, scorchFactor);
        }
        AddChild(root);
        if (Globe is { } globe)
        {
            Transform3D source = root.Transform;
            PlaceOnGlobe(root, source.Origin.X, -source.Origin.Z, source.Origin.Y, modelBasis: source.Basis);
        }
        if (_landmarkData is not null && _landmarkData.Silhouettes.TryGetValue(model.Id, out var profile))
        {
            float farHeight = farMesh.GetAabb().End.Y;
            if (profile.IsFinite() && profile.X > 0 && profile.Y >= 1
                && float.IsFinite(farHeight) && farHeight > 0)
            {
                _silhouettes.Add((far, profile.X, farHeight, profile.Y));
                landmark.HasSilhouette = true;
            }
            else
            {
                GD.PushWarning($"Structures: landmark {model.Id} has an invalid silhouette profile");
            }
        }
        landmark.Node = root;
        landmark.Near = near;
        landmark.Mid = mid;
        landmark.Coarse = far;
        landmark.GeometryInstances = 3;
        foreach (ArrayMesh mesh in new[] { nearMesh, midMesh, farMesh })
        {
            for (int i = 0; i < mesh.GetSurfaceCount(); i++)
            {
                int vertices = mesh.SurfaceGetArrayLen(i);
                int indices = mesh.SurfaceGetArrayIndexLen(i);
                landmark.Triangles += (indices > 0 ? indices : vertices) / 3;
                landmark.Bytes += vertices * 32L + Math.Max(0, indices) * 4L;
            }
        }
        if (landmark.GroundFit == "max_skirt")
            BuildLandmarkSkirt(landmark, root, modelFrame, groundY);
        RecordLandmarkBuild(landmark);
        GD.Print($"Landmark {landmark.Id} (authored {model.Id}): {landmark.Triangles} resident tris, "
                 + $"base {groundY:0.0} m MSL");
        return true;
    }

    /// <summary>
    /// Earth curtain for <c>ground_fit = "max_skirt"</c> landmarks (spec 0010
    /// Belarus round 3). The grade plane is seated at the highest terrain under
    /// the footprint ring; this hangs a vertical skirt from that plane down to
    /// the terrain (minus a burying margin) around the whole ring, so no
    /// stretch of relief opens a gap under the model. Vertices are expressed in
    /// the model's pre-globe local space, so the skirt follows the
    /// floating-origin rebase with its parent. No shadows; a few hundred
    /// triangles at most.
    /// </summary>
    private void BuildLandmarkSkirt(Landmark landmark, Node3D root,
        Transform3D frame, float gradeY)
    {
        const float buryMargin = 0.25f;
        int count = landmark.Ring.Length;
        if (count < 3)
            return;

        // Ring samples every ~5 m in the pre-globe world frame.
        var top = new List<Vector3>(count * 4);
        var bottom = new List<Vector3>(count * 4);
        for (int i = 0; i < count; i++)
        {
            Vector2 a = landmark.Ring[i];
            Vector2 b = landmark.Ring[(i + 1) % count];
            int steps = Math.Max(1, Mathf.CeilToInt(a.DistanceTo(b) / 5.0f));
            for (int k = 0; k < steps; k++)
            {
                Vector2 point = a.Lerp(b, k / (float)steps);
                float east = landmark.Centre.X + point.X;
                float north = landmark.Centre.Y + point.Y;
                float ground = (float)_map.HeightAt(east, north) - buryMargin;
                top.Add(frame.AffineInverse() * new Vector3(east, gradeY, -north));
                bottom.Add(frame.AffineInverse() * new Vector3(east, ground, -north));
            }
        }

        // Vertical curtain with outward horizontal normals (average of the
        // adjacent edge normals, flipped away from the local centroid).
        Vector2 centroid = Vector2.Zero;
        foreach (Vector3 vertex in top)
            centroid += new Vector2(vertex.X, vertex.Z);
        centroid /= top.Count;
        var edgeNormals = new Vector3[top.Count];
        for (int i = 0; i < top.Count; i++)
        {
            Vector3 d = top[(i + 1) % top.Count] - top[i];
            Vector3 n = new(d.Z, 0, -d.X);
            Vector3 radial = new(top[i].X - centroid.X, 0, top[i].Z - centroid.Y);
            if (n.LengthSquared() < 1e-8f)
                n = radial;
            if (n.Dot(radial) < 0)
                n = -n;
            edgeNormals[i] = n.LengthSquared() > 1e-8f ? n.Normalized() : new Vector3(1, 0, 0);
        }
        var vertexNormals = new Vector3[top.Count];
        for (int i = 0; i < top.Count; i++)
            vertexNormals[i] = (edgeNormals[(i + top.Count - 1) % top.Count]
                + edgeNormals[i]).Normalized();

        var vertices = new List<Vector3>(top.Count * 2);
        var normals = new List<Vector3>(top.Count * 2);
        var indices = new List<int>(top.Count * 6);
        for (int i = 0; i < top.Count; i++)
        {
            int j = (i + 1) % top.Count;
            int b0 = vertices.Count;
            vertices.Add(top[i]);
            normals.Add(vertexNormals[i]);
            vertices.Add(top[j]);
            normals.Add(vertexNormals[j]);
            vertices.Add(bottom[j]);
            normals.Add(vertexNormals[j]);
            vertices.Add(bottom[i]);
            normals.Add(vertexNormals[i]);
            indices.AddRange(new[] { b0, b0 + 1, b0 + 2, b0, b0 + 2, b0 + 3 });
        }

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, vertices.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, normals.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Index, indices.ToArray());
        var arrayMesh = new ArrayMesh();
        MeshRelease.AddSurface(arrayMesh, arrays);
        var instance = new MeshInstance3D
        {
            Name = "Skirt",
            Mesh = arrayMesh,
            // Dark earth; the game sun lifts it, so the albedo stays low like
            // the sunk aprons it hides.
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.10f, 0.08f, 0.055f),
                Roughness = 1.0f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = LandmarkFarRange,
            VisibilityRangeEndMargin = 200.0f,
        };
        root.AddChild(instance);
        landmark.GeometryInstances++;
        landmark.Triangles += top.Count * 2;
        landmark.Bytes += vertices.Count * 36L + indices.Count * 4L;
    }

    private void UpdateSilhouettes()
    {
        if (_silhouettes.Count == 0 || GetViewport().GetCamera3D() is not
            { Projection: Camera3D.ProjectionType.Perspective } camera)
        {
            return;
        }

        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        float focalPixels = (camera.KeepAspect == Camera3D.KeepAspectEnum.Height
            ? viewport.Y : viewport.X) / (2 * Mathf.Tan(Mathf.DegToRad(camera.Fov * 0.5f)));
        if (focalPixels <= 0)
            return;

        Vector3 eye = camera.GlobalPosition;
        foreach (var (mesh, width, height, maxScale) in _silhouettes)
        {
            float distance = eye.DistanceTo(mesh.GlobalPosition);
            (float wide, float tall) = LandmarkSilhouette.ComputeScale(
                distance, focalPixels, width, height, maxScale);
            Vector3 scale = new(wide, tall, wide);
            if (!mesh.Scale.IsEqualApprox(scale))
                mesh.Scale = scale;
        }
    }

    private static void ConfigureModelLod(MeshInstance3D instance, float begin, float end)
    {
        instance.VisibilityRangeBegin = begin;
        instance.VisibilityRangeEnd = end;
        instance.VisibilityRangeBeginMargin = begin > 0 ? 50 : 0;
        instance.VisibilityRangeEndMargin = 50;
    }

    private static void EnsureLandmarkPackedMaterials()
    {
        if (s_landmarkPackedSingle is not null)
        {
            return;
        }

        s_landmarkPackedSingle = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed.gdshader"),
        };
        s_landmarkPackedDouble = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed_double.gdshader"),
        };
        s_landmarkPackedFarSingle = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed_far.gdshader"),
        };
        s_landmarkPackedFarDouble = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed_far_double.gdshader"),
        };
        WorldDrawOrder.Set(s_landmarkPackedSingle, WorldDrawOrder.Building);
        WorldDrawOrder.Set(s_landmarkPackedDouble, WorldDrawOrder.Building);
        WorldDrawOrder.Set(s_landmarkPackedFarSingle, WorldDrawOrder.BuildingFading);
        WorldDrawOrder.Set(s_landmarkPackedFarDouble, WorldDrawOrder.BuildingFading);
    }

    private static ShaderMaterial? ResolvePackedLandmarkMaterial(string? resourceName, bool farContrast) =>
        resourceName switch
        {
            LandmarkPackedSingleName => farContrast ? s_landmarkPackedFarSingle : s_landmarkPackedSingle,
            LandmarkPackedDoubleName => farContrast ? s_landmarkPackedFarDouble : s_landmarkPackedDouble,
            _ => null,
        };

    private void SpawnLandmarkPipelinePrewarm()
    {
        if (_landmarkPrewarmMesh is not null)
        {
            return;
        }

        var mesh = new ArrayMesh();
        var verts = new[]
        {
            new Vector3(0.0f, 0.0f, 0.0f),
            new Vector3(0.01f, 0.0f, 0.0f),
            new Vector3(0.0f, 0.01f, 0.0f),
        };
        var norms = new[] { Vector3.Up, Vector3.Up, Vector3.Up };
        var cols = new[] { Colors.White, Colors.White, Colors.White };
        var uvs = new[]
        {
            new Vector2(0.9f, 0.0f),
            new Vector2(0.9f, 0.0f),
            new Vector2(0.9f, 0.0f),
        };
        var uv2s = new[] { Vector2.Zero, Vector2.Zero, Vector2.Zero };
        var indices = new[] { 0, 1, 2 };

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, verts);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, norms);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, cols);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV, uvs);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, uv2s);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Index, indices);

        var prewarmMats = new List<Material>(16)
        {
            s_landmarkPackedSingle!,
            s_landmarkPackedDouble!,
            s_landmarkPackedFarSingle!,
            s_landmarkPackedFarDouble!,
        };
        if (_networkMaterial is not null) prewarmMats.Add(_networkMaterial);
        if (_networkBridgeOpaqueMaterial is not null) prewarmMats.Add(_networkBridgeOpaqueMaterial);
        if (_networkRoadMaterial is not null) prewarmMats.Add(_networkRoadMaterial);
        if (_networkRoadOpaqueMaterial is not null) prewarmMats.Add(_networkRoadOpaqueMaterial);
        if (_defaultPalette is not null)
        {
            prewarmMats.Add(_defaultPalette.BakedMaterial);
            prewarmMats.Add(_defaultPalette.BakedMaterialOpaque);
            prewarmMats.Add(_defaultPalette.BlockMaterialOpaque);
            prewarmMats.Add(_defaultPalette.BakedDoubleSidedMaterial);
            if (_structureOpaqueShader is not null)
            {
                prewarmMats.Add(NewMaterial(_structureOpaqueShader, _defaultPalette, instanced: false));
            }
        }
        // Prewarm StandardMaterial3D PBR surface variants used by authored GLB landmarks
        // (textured opaque, LambertWrap far-contrast, double-sided, and alpha-scissor) so
        // castles/cathedrals/bridges do not trigger +16 mid-flight pipeline compilations on entry.
        var dummyImg = Image.CreateEmpty(2, 2, false, Image.Format.Rgba8);
        dummyImg.Fill(new Color(0.5f, 0.5f, 1.0f, 1.0f));
        var dummyTex = ImageTexture.CreateFromImage(dummyImg);
        prewarmMats.Add(new StandardMaterial3D
        {
            AlbedoTexture = dummyTex,
            RoughnessTexture = dummyTex,
            NormalEnabled = true,
            NormalTexture = dummyTex,
        });
        prewarmMats.Add(new StandardMaterial3D
        {
            AlbedoTexture = dummyTex,
            RoughnessTexture = dummyTex,
            NormalEnabled = true,
            NormalTexture = dummyTex,
            DiffuseMode = BaseMaterial3D.DiffuseModeEnum.LambertWrap,
        });
        prewarmMats.Add(new StandardMaterial3D
        {
            AlbedoTexture = dummyTex,
            RoughnessTexture = dummyTex,
            NormalEnabled = true,
            NormalTexture = dummyTex,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        });
        prewarmMats.Add(new StandardMaterial3D
        {
            AlbedoTexture = dummyTex,
            Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        });

        for (int i = 0; i < prewarmMats.Count; i++)
        {
            MeshRelease.AddSurface(mesh, arrays);
            mesh.SurfaceSetMaterial(i, prewarmMats[i]);
        }

        _landmarkPrewarmMesh = new MeshInstance3D
        {
            Name = "LandmarkPipelinePrewarm",
            Mesh = mesh,
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            ExtraCullMargin = 1_000_000.0f,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        };
        if (_defaultPalette is not null && _kit.Length > 0)
        {
            AddInstancedPrewarmChild(_landmarkPrewarmMesh, _kit[0], _defaultPalette.InstancedMaterial, "InstancedPrewarm");
            AddInstancedPrewarmChild(_landmarkPrewarmMesh, _kit[0], _defaultPalette.InstancedMaterialOpaque, "InstancedOpaquePrewarm");
            AddInstancedPrewarmChild(_landmarkPrewarmMesh, _kit[0], _defaultPalette.FurnitureMaterial, "FurniturePrewarm");
            if (_damagedKit.Length > 1)
            {
                AddInstancedPrewarmChild(_landmarkPrewarmMesh, _damagedKit[1], _defaultPalette.DamagedInstancedMaterial, "DamagedInstancedPrewarm");
            }
        }
        AddChild(_landmarkPrewarmMesh);
        _landmarkPrewarmFramesLeft = 2;
    }

    private static void AddInstancedPrewarmChild(
        Node3D parent, ArrayMesh unitMesh, ShaderMaterial material, string name)
    {
        var prewarmAabb = new Aabb(new Vector3(-1.0f, -1.0f, -1.0f), new Vector3(2.0f, 2.0f, 2.0f));
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = unitMesh,
            CustomAabb = prewarmAabb,
            InstanceCount = 1,
        };
        var buffer = new float[FloatsPerInstance];
        buffer[0] = 0.01f;
        buffer[5] = 0.01f;
        buffer[10] = 0.01f;
        mm.Buffer = buffer;
        parent.AddChild(new MultiMeshInstance3D
        {
            Name = name,
            Multimesh = mm,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            ExtraCullMargin = 1_000_000.0f,
        });
    }

    private static void ApplyLandmarkMaterials(MeshInstance3D instance, ArrayMesh mesh, bool farContrast)
    {
        EnsureLandmarkPackedMaterials();
        for (int i = 0; i < mesh.GetSurfaceCount(); i++)
        {
            Material? surfaceMat = mesh.SurfaceGetMaterial(i);
            if (ResolvePackedLandmarkMaterial(surfaceMat?.ResourceName, farContrast) is { } packed)
            {
                instance.SetSurfaceOverrideMaterial(i, packed);
                continue;
            }

            if (farContrast && surfaceMat is StandardMaterial3D source)
            {
                var adjusted = (StandardMaterial3D)source.Duplicate();
                adjusted.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.LambertWrap;
                adjusted.Roughness = MathF.Max(source.Roughness, 0.90f);
                Color linear = source.AlbedoColor.SrgbToLinear();
                (float r, float g, float b) = LandmarkSilhouette.ComputeFarContrastLinear(
                    linear.R, linear.G, linear.B);
                adjusted.AlbedoColor = new Color(r, g, b, linear.A).LinearToSrgb();
                instance.SetSurfaceOverrideMaterial(i, adjusted);
            }
        }
    }

    private static void ApplyModelScorchMaterials(MeshInstance3D instance, ArrayMesh mesh, float scorch)
    {
        float s = Math.Clamp(scorch, 0.0f, 1.0f);
        bool hasPackedSurface = false;
        for (int i = 0; i < mesh.GetSurfaceCount(); i++)
        {
            Material? surfaceMat = mesh.SurfaceGetMaterial(i);
            if (surfaceMat is not null
                && (surfaceMat.ResourceName == LandmarkPackedSingleName
                    || surfaceMat.ResourceName == LandmarkPackedDoubleName))
            {
                hasPackedSurface = true;
                continue;
            }

            Material? baseMat = instance.GetSurfaceOverrideMaterial(i) ?? surfaceMat;
            if (baseMat is not StandardMaterial3D source)
            {
                continue;
            }

            var scorched = (StandardMaterial3D)source.Duplicate();
            Color col = source.AlbedoColor;
            float luma = col.R * 0.299f + col.G * 0.587f + col.B * 0.114f;
            var sootTarget = new Color(luma * 0.34f + 0.04f, luma * 0.32f + 0.036f, luma * 0.30f + 0.034f, col.A);
            scorched.AlbedoColor = col.Lerp(sootTarget, Math.Clamp(s * 0.85f, 0.25f, 0.88f));
            scorched.Roughness = MathF.Max(source.Roughness, 0.95f);
            scorched.MetallicSpecular = MathF.Min(source.MetallicSpecular, 0.05f);
            instance.SetSurfaceOverrideMaterial(i, scorched);
        }

        if (hasPackedSurface)
        {
            instance.SetInstanceShaderParameter(ParamScorchFactor, s);
        }
    }

    private void RecordLandmarkBuild(Landmark landmark)
    {
        landmark.Built = true;
        _landmarkBytes += landmark.Bytes;
        ResidentGeometryInstances += landmark.GeometryInstances;
        ResidentTrianglesBaked += landmark.Triangles;
    }

    /// <summary>Vertical extent of a built mesh (node-local metres).</summary>
    private static (float Bottom, float Top) Bounds(NetMesh mesh)
    {
        if (mesh.Count == 0)
        {
            return (0.0f, 0.0f);
        }

        float bottom = float.MaxValue, top = float.MinValue;
        foreach (Vector3 vertex in mesh.Vertices)
        {
            bottom = Math.Min(bottom, vertex.Y);
            top = Math.Max(top, vertex.Y);
        }

        return (bottom, top);
    }

    private static string Describe(Dictionary<string, int> parts)
    {
        var builder = new System.Text.StringBuilder();
        foreach (KeyValuePair<string, int> part in parts)
        {
            if (builder.Length > 0)
            {
                builder.Append(", ");
            }

            builder.Append(part.Key).Append(' ').Append(part.Value);
        }

        return builder.Length == 0 ? "none" : builder.ToString();
    }

    private MeshInstance3D? MakeLandmarkMesh(Node3D node, string name, NetMesh mesh,
        Material material, Vector4 fade, float rangeBegin, float rangeEnd, bool shadows)
    {
        if (mesh.Count == 0)
        {
            return null;
        }

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, mesh.Vertices.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV, mesh.Uv.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, mesh.Uv2.ToArray());
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Color, mesh.Colors.ToArray());
        var arrayMesh = new ArrayMesh();
        MeshRelease.AddSurface(arrayMesh, arrays);
        var instance = new MeshInstance3D
        {
            Name = name,
            Mesh = arrayMesh,
            MaterialOverride = material,
            CastShadow = shadows
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeBegin = rangeBegin,
            VisibilityRangeEnd = rangeEnd,
            VisibilityRangeEndMargin = 200.0f,
        };
        instance.SetInstanceShaderParameter(ParamFade, fade);
        node.AddChild(instance);
        return instance;
    }

    private void UpdateLandmarkShadows()
    {
        foreach (Landmark landmark in _landmarks)
        {
            if (landmark.Near is null)
            {
                continue;
            }

            GeometryInstance3D.ShadowCastingSetting setting =
                DistanceToFocus(landmark.Centre) <= LandmarkShadowRadius
                    ? GeometryInstance3D.ShadowCastingSetting.On
                    : GeometryInstance3D.ShadowCastingSetting.Off;
            if (landmark.Near.CastShadow != setting)
            {
                landmark.Near.CastShadow = setting;
            }

            if (landmark.NearDeck is not null && landmark.NearDeck.CastShadow != setting)
            {
                landmark.NearDeck.CastShadow = setting;
            }
            if (landmark.Mid is not null && landmark.Mid.CastShadow != setting)
            {
                landmark.Mid.CastShadow = setting;
            }
        }
    }

    private static int ClosestWall(float[][] walls, float r, float g, float b)
    {
        int best = 0;
        float bestDistance = float.MaxValue;
        for (int i = 0; i < walls.Length && i < 16; i++)
        {
            float[] c = walls[i];
            if (c.Length < 3)
            {
                continue;
            }

            float d = (c[0] - r) * (c[0] - r) + (c[1] - g) * (c[1] - g) + (c[2] - b) * (c[2] - b);
            if (d < bestDistance)
            {
                bestDistance = d;
                best = i;
            }
        }

        return best;
    }

    private Color LandmarkColour(Landmark landmark)
    {
        // Dams are concrete: the palette wall closest to weathered concrete
        // (.70/.69/.66), with no facade windows (style 0). Looked up by colour, not
        // index, so palettes without a concrete row still get a light grey wall.
        // The seed keeps the per-landmark weathering the shader applies to walls
        // (spec 0009 14).
        if (landmark.Kind == "dam")
        {
            int wall = ClosestWall(landmark.Palette.Data.Walls, 0.70f, 0.69f, 0.66f);
            ulong mixed = (landmark.Key ^ (landmark.Key >> 29)) * 0xBF58476D1CE4E5B9UL;
            float seed = ((mixed >> 40) & 255) / 255.0f;
            return new Color(wall / 15.0f, 0.0f, 0.0f, seed);
        }

        // Reuse the baked-mesh palette lookup: limestone walls and slate roofs for
        // the stone kinds. Abbeys/cathedrals take the church facade style (tall
        // lancet-like openings) rather than the generic abbey style, whose 3 m
        // window grid reads as an office block on a 55 m tower. Works and the
        // bascule use the industrial palette; the lighthouse its own white row.
        string archetype = landmark.Kind switch
        {
            // Named abbeys, cathedrals and churches are stone: use the
            // palette's `cathedral` row (Caen limestone in Normandy, pale
            // limestone in the north, Portland stone in England, Haussmann
            // limestone in Paris) rather than the `church` row, whose northern
            // variants alternate red brick and limestone and made Amiens,
            // Beauvais and Saint-Omer read as brick parish churches. Both rows
            // use facade style 3, so the window treatment is the same.
            "abbey" or "cathedral" or "church" => "cathedral",
            "works" or "bridge_bascule" or "tower" or "pen" => "industrial",
            _ => landmark.Kind,
        };
        int index = Array.IndexOf(StructureCell.Archetypes, archetype);
        if (index < 0)
        {
            index = Array.IndexOf(StructureCell.Archetypes, "church");
        }

        if (index < 0)
        {
            index = 0;
        }

        Color colour = PaletteColour(landmark.Palette, (byte)index,
            (byte)(landmark.Key & 7), landmark.Key);
        if (landmark.Kind == "pen")
        {
            // A concrete shelter has no window grid: the only openings are the
            // bay quads the recipe draws, so force facade style 0 (none). The
            // wall and roof indices stay the industrial row's grey concrete.
            colour = new Color(colour.R, colour.G, 0.0f, colour.A);
        }

        return colour;
    }

    private double DistanceToFocus(Vector2 point)
    {
        double dx = point.X - _focusEast, dy = point.Y - _focusNorth;
        return Math.Sqrt(dx * dx + dy * dy);
    }

    private void UpdateShadows()
    {
        foreach (Resident resident in _resident.Values)
        {
            if (resident.Kind != Kind.Cell)
            {
                continue;
            }

            (int x, int y) = ((int)Math.Floor(resident.Centre.X / _cellSize),
                (int)Math.Floor(resident.Centre.Y / _cellSize));
            bool shadows = _qualityAllowShadows && RectDistance(x, y, _cellSize) <= ShadowRadius;
            if (shadows == resident.Shadows)
            {
                continue;
            }

            resident.Shadows = shadows;
            foreach (Node child in resident.Node.GetChildren())
            {
                if (child is not GeometryInstance3D geometry)
                {
                    continue;
                }

                // Roads, railways and bridges never cast shadows. A large
                // category may now span several surfaces ("Network_1", …).
                string name = child.Name.ToString();
                if (!name.StartsWith("Network", StringComparison.Ordinal)
                    && !name.StartsWith("Bridges", StringComparison.Ordinal)
                    && !name.StartsWith("Near", StringComparison.Ordinal))
                {
                    geometry.CastShadow = shadows
                        ? GeometryInstance3D.ShadowCastingSetting.On
                        : GeometryInstance3D.ShadowCastingSetting.Off;
                }
            }
        }
    }

}
