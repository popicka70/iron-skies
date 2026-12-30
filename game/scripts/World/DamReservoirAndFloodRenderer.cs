using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Renders restored 1944 dam reservoirs (<c>barrage-de-vezins</c>,
/// <c>barrage-de-la-roche-qui-boit</c>), upstream dry-gap water seals behind all 7 dams,
/// breaching spillway waterfalls, and downstream valley flood waves (spec 0040).
/// Works identically in flat ENU and curved <c>--globe</c> coordinates.
/// </summary>
internal sealed partial class DamReservoirAndFloodRenderer : Node3D
{
    private const float BreachRebuildIntervalSec = 0.05f;

    private static readonly StringName ParamTimeSec = "time_sec";
    private static readonly StringName ParamSunDir = "sun_dir";
    private static readonly StringName ParamSunColor = "sun_color";
    private static readonly StringName ParamCloudVolEnabled = "cloud_vol_enabled";
    private static readonly StringName ParamCloudVolTex = "cloud_vol_tex";

    private sealed class DamEntry
    {
        public required StructureStreamer.DamLandmarkInfo Info;
        public required DamConfig Config;
        public bool IsBuilt;
        public bool BuildFailed;
        public DamGeometry.Plan? Plan;
        public ReservoirGrid? Reservoir;
        public FloodChannel? Channel;
        public double WallEast;
        public double WallNorth;
        public double UpstreamEast;
        public double UpstreamNorth;
        public double WallLengthM;
        public float LastDrawdownM;
        public float LastBreachFraction;
        public float LastFloodAgeSec;
        public float TimeSinceFloodRebuild;
        public MeshInstance3D? ReservoirNode;
        public MeshInstance3D? FloodNode;
        public MeshInstance3D? WaterfallNode;
    }

    internal GlobeRender? Globe { get; init; }

    private DamEntry[] _dams = Array.Empty<DamEntry>();
    private WorldDestructionState? _destructionState;
    private ITerrainSource? _map;
    private ShaderMaterial? _calmMaterial;
    private ShaderMaterial? _floodMaterial;
    private ShaderMaterial? _waterfallMaterial;
    private Texture2D? _volumetricCloudTex;
    private bool _volumetricCloudActive;
    private double _elapsedSec;

    internal void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex))
        {
            return;
        }

        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        ApplyVolumetricCloudBuffer(_calmMaterial);
        ApplyVolumetricCloudBuffer(_floodMaterial);
        ApplyVolumetricCloudBuffer(_waterfallMaterial);
    }

    private void ApplyVolumetricCloudBuffer(ShaderMaterial? material)
    {
        if (material is null)
        {
            return;
        }

        material.SetShaderParameter(ParamCloudVolEnabled, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
        {
            material.SetShaderParameter(ParamCloudVolTex, _volumetricCloudTex);
        }
    }

    internal int ActiveDamCount => _dams.Length;

    private const double DamWaterQueryRadiusSqM = 25_000.0 * 25_000.0;
    private double _lastEnsureEast = double.NaN;
    private double _lastEnsureNorth = double.NaN;

    internal void Initialize(
        IReadOnlyList<StructureStreamer.DamLandmarkInfo> dams,
        ITerrainSource map,
        WorldDestructionState? state)
    {
        ClearMeshes();
        _map = map;
        _destructionState = state;
        _elapsedSec = 0.0;
        _lastEnsureEast = double.NaN;
        _lastEnsureNorth = double.NaN;

        if (dams.Count == 0)
        {
            _dams = Array.Empty<DamEntry>();
            return;
        }

        EnsureMaterials();
        var entries = new List<DamEntry>(dams.Count);

        for (int i = 0; i < dams.Count; i++)
        {
            StructureStreamer.DamLandmarkInfo info = dams[i];
            if (!DamConfigCatalog.TryGet(info.Id, out DamConfig cfg) || info.Ring.Length < 3)
            {
                continue;
            }

            if (Globe is null && (Math.Abs(info.Centre.X) > map.HalfExtent - 100.0
                || Math.Abs(info.Centre.Y) > map.HalfExtent - 100.0))
            {
                continue;
            }

            entries.Add(new DamEntry
            {
                Info = info,
                Config = cfg,
                TimeSinceFloodRebuild = BreachRebuildIntervalSec,
            });
        }

        _dams = entries.ToArray();
        GD.Print($"DamHydrologyRenderer: registered {_dams.Length} dam hydrology volume(s) (lazy).");
    }

    internal void EnsureNear(double eastM, double northM, double radiusM = 80_000.0)
    {
        if (_dams.Length == 0)
        {
            return;
        }

        if (!double.IsNaN(_lastEnsureEast))
        {
            double moveE = eastM - _lastEnsureEast;
            double moveN = northM - _lastEnsureNorth;
            if (moveE * moveE + moveN * moveN < 10_000.0 * 10_000.0)
            {
                return;
            }
        }

        _lastEnsureEast = eastM;
        _lastEnsureNorth = northM;
        double rSq = radiusM * radiusM;
        for (int i = 0; i < _dams.Length; i++)
        {
            DamEntry d = _dams[i];
            if (d.IsBuilt || d.BuildFailed)
            {
                continue;
            }

            double de = d.Info.Centre.X - eastM;
            double dn = d.Info.Centre.Y - northM;
            if (de * de + dn * dn <= rSq)
            {
                EnsureDamBuilt(d);
            }
        }
    }

    private bool EnsureDamBuilt(DamEntry entry)
    {
        if (entry.IsBuilt)
        {
            return true;
        }

        if (entry.BuildFailed || _map is null)
        {
            return false;
        }

        StructureStreamer.DamLandmarkInfo info = entry.Info;
        DamConfig cfg = entry.Config;
        var ringEN = new double[info.Ring.Length * 2];
        for (int r = 0; r < info.Ring.Length; r++)
        {
            ringEN[r * 2] = info.Centre.X + info.Ring[r].X;
            ringEN[r * 2 + 1] = info.Centre.Y + info.Ring[r].Y;
        }

        DamGeometry.Plan plan = DamGeometry.Compute(
            ringEN, _map.HeightAt, info.Height, info.Style == "arch",
            info.UpstreamDegrees, cfg.ReservoirWaterLevelM, cfg.CrestAltitudeM);
        if (plan.Segments.Count == 0)
        {
            entry.BuildFailed = true;
            return false;
        }

        DamGeometry.Segment first = plan.Segments[0];
        DamGeometry.Segment last = plan.Segments[^1];
        double wallE = (first.StartEast + last.EndEast) * 0.5;
        double wallN = (first.StartNorth + last.EndNorth) * 0.5;
        double upE = plan.UpstreamEast;
        double upN = plan.UpstreamNorth;
        double dE = last.EndEast - first.StartEast;
        double dN = last.EndNorth - first.StartNorth;
        double wallLen = System.Math.Max(20.0, DeterministicMath.Sqrt(dE * dE + dN * dN));

        entry.Plan = plan;
        entry.Reservoir = ReservoirGrid.BuildContour(
            cfg, _map.HeightAt, wallE, wallN, upE, upN);
        entry.Channel = FloodChannel.TraceValley(
            cfg, _map.HeightAt, wallE, wallN, -upE, -upN);
        entry.WallEast = wallE;
        entry.WallNorth = wallN;
        entry.UpstreamEast = upE;
        entry.UpstreamNorth = upN;
        entry.WallLengthM = wallLen;
        entry.ReservoirNode = BuildReservoirNode(entry);
        entry.IsBuilt = true;
        return true;
    }

    internal FloodChannel? LookupFloodChannel(ulong damKey)
    {
        for (int i = 0; i < _dams.Length; i++)
        {
            if (_dams[i].Info.Key == damKey)
            {
                return EnsureDamBuilt(_dams[i]) ? _dams[i].Channel : null;
            }
        }

        return null;
    }

    /// <summary>
    /// Fast conservative upper bound on dynamic dam water elevation for <see cref="CarvedTerrain"/>:
    /// returns <see cref="double.NegativeInfinity"/> outside the ~15 km radius of the few registered
    /// dams so high-altitude projectile ground checks skip exact waterway sampling in O(dams).
    /// </summary>
    internal double UpperBoundWaterHeightAt(double eastM, double northM)
    {
        for (int i = 0; i < _dams.Length; i++)
        {
            DamEntry d = _dams[i];
            if (d.BuildFailed)
            {
                continue;
            }

            double de = d.Info.Centre.X - eastM;
            double dn = d.Info.Centre.Y - northM;
            if (de * de + dn * dn <= DamWaterQueryRadiusSqM)
            {
                return double.PositiveInfinity;
            }
        }

        return double.NegativeInfinity;
    }

    internal bool TryGetWaterSurface(double eastM, double northM, out double waterSurfaceM)
    {
        bool found = false;
        double best = double.NegativeInfinity;

        for (int i = 0; i < _dams.Length; i++)
        {
            DamEntry d = _dams[i];
            if (!d.IsBuilt)
            {
                if (d.BuildFailed)
                {
                    continue;
                }

                double de = d.Info.Centre.X - eastM;
                double dn = d.Info.Centre.Y - northM;
                if (de * de + dn * dn > DamWaterQueryRadiusSqM || !EnsureDamBuilt(d))
                {
                    continue;
                }
            }

            double drawdown = 0.0;
            double breach = 0.0;
            double age = 0.0;
            if (_destructionState is not null
                && _destructionState.IsDamBreached(d.Info.Key, out breach, out age, out double dd))
            {
                drawdown = dd;
            }

            if (d.Reservoir!.TryGetWaterLevel(eastM, northM, drawdown, out double resZ))
            {
                if (!found || resZ > best)
                {
                    best = resZ;
                }
                found = true;
            }

            if (breach > 0.01 && d.Channel!.TryEvaluateAt(
                eastM, northM, breach, age, out double floodZ, out _, out _))
            {
                if (!found || floodZ > best)
                {
                    best = floodZ;
                }
                found = true;
            }
        }

        waterSurfaceM = found ? best : 0.0;
        return found;
    }

    internal void Update(double deltaSeconds, Vector3 sunDir, Color sunColor)
    {
        _elapsedSec += deltaSeconds;
        float t = (float)_elapsedSec;
        if (_calmMaterial is not null)
        {
            _calmMaterial.SetShaderParameter(ParamTimeSec, t);
            _calmMaterial.SetShaderParameter(ParamSunDir, sunDir);
            _calmMaterial.SetShaderParameter(ParamSunColor, new Vector3(sunColor.R, sunColor.G, sunColor.B));
        }

        if (_floodMaterial is not null)
        {
            _floodMaterial.SetShaderParameter(ParamTimeSec, t);
            _floodMaterial.SetShaderParameter(ParamSunDir, sunDir);
            _floodMaterial.SetShaderParameter(ParamSunColor, new Vector3(sunColor.R, sunColor.G, sunColor.B));
        }

        if (_waterfallMaterial is not null)
        {
            _waterfallMaterial.SetShaderParameter(ParamTimeSec, t);
            _waterfallMaterial.SetShaderParameter(ParamSunDir, sunDir);
            _waterfallMaterial.SetShaderParameter(ParamSunColor, new Vector3(sunColor.R, sunColor.G, sunColor.B));
        }

        if (_destructionState is null || _dams.Length == 0)
        {
            return;
        }

        for (int i = 0; i < _dams.Length; i++)
        {
            DamEntry d = _dams[i];
            if (!_destructionState.IsDamBreached(
                d.Info.Key, out double breachD, out double ageD, out double drawdownD))
            {
                continue;
            }

            if (!EnsureDamBuilt(d))
            {
                continue;
            }

            float breach = (float)breachD;
            float age = (float)ageD;
            float drawdown = (float)drawdownD;
            float maxVisualDrop = (float)Math.Max(0.25, d.Reservoir!.WaterLevelM - d.Reservoir.ValleyFloorM - 0.35);
            float visualDrawdown = Math.Min(drawdown, maxVisualDrop);
            if (Mathf.Abs(visualDrawdown - d.LastDrawdownM) > 0.02f && d.ReservoirNode is not null)
            {
                d.LastDrawdownM = visualDrawdown;
                d.ReservoirNode.SetInstanceShaderParameter("level_offset", visualDrawdown);
            }

            d.TimeSinceFloodRebuild += (float)deltaSeconds;
            bool breachChanged = Mathf.Abs(breach - d.LastBreachFraction) > 0.02f;
            if (breachChanged || d.TimeSinceFloodRebuild >= BreachRebuildIntervalSec)
            {
                d.TimeSinceFloodRebuild = 0.0f;
                d.LastBreachFraction = breach;
                d.LastFloodAgeSec = age;
                RebuildBreachVisuals(d, breach, age, drawdown);
            }
        }
    }

    private MeshInstance3D BuildReservoirNode(DamEntry d)
    {
        ReservoirGrid grid = d.Reservoir!;
        var verts = new List<Vector3>(grid.WetCellCount * 4);
        var normals = new List<Vector3>(grid.WetCellCount * 4);
        var uvs = new List<Vector2>(grid.WetCellCount * 4);
        var indices = new List<int>(grid.WetCellCount * 6);

        float waterY = (float)grid.WaterLevelM;
        double cs = grid.CellSizeM;
        double oE = grid.OriginEastM;
        double oN = grid.OriginNorthM;
        double refE = d.WallEast;
        double refN = d.WallNorth;

        for (int r = 0; r < grid.Height; r++)
        {
            for (int c = 0; c < grid.Width; c++)
            {
                if (!grid.ContainsCell(c, r))
                {
                    continue;
                }

                // Extend edge skirt slightly (+1.5 m overlap) along shore boundaries so DEM slope doesn't gap.
                float padW = grid.ContainsCell(c - 1, r) ? 0.0f : 2.0f;
                float padE = grid.ContainsCell(c + 1, r) ? 0.0f : 2.0f;
                float padS = grid.ContainsCell(c, r - 1) ? 0.0f : 2.0f;
                float padN = grid.ContainsCell(c, r + 1) ? 0.0f : 2.0f;

                float x0 = (float)(oE + c * cs - refE) - padW;
                float x1 = (float)(oE + (c + 1) * cs - refE) + padE;
                float z0 = (float)-(oN + r * cs - refN) + padS;
                float z1 = (float)-(oN + (r + 1) * cs - refN) - padN;

                float upE = (float)d.UpstreamEast;
                float upN = (float)d.UpstreamNorth;
                Vector2 v0 = ClampToWall(x0, z0, upE, upN, out float d0);
                Vector2 v1 = ClampToWall(x1, z0, upE, upN, out float d1);
                Vector2 v2 = ClampToWall(x1, z1, upE, upN, out float d2);
                Vector2 v3 = ClampToWall(x0, z1, upE, upN, out float d3);
                if (d0 < -2.0f && d1 < -2.0f && d2 < -2.0f && d3 < -2.0f)
                {
                    continue;
                }

                int baseIdx = verts.Count;
                verts.Add(new Vector3(v0.X, waterY, v0.Y));
                verts.Add(new Vector3(v1.X, waterY, v1.Y));
                verts.Add(new Vector3(v2.X, waterY, v2.Y));
                verts.Add(new Vector3(v3.X, waterY, v3.Y));

                for (int k = 0; k < 4; k++) normals.Add(Vector3.Up);
                uvs.Add(v0);
                uvs.Add(v1);
                uvs.Add(v2);
                uvs.Add(v3);

                indices.Add(baseIdx);
                indices.Add(baseIdx + 1);
                indices.Add(baseIdx + 2);
                indices.Add(baseIdx);
                indices.Add(baseIdx + 2);
                indices.Add(baseIdx + 3);
            }
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts.ToArray();
        arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV] = uvs.ToArray();
        arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();

        var mesh = new ArrayMesh();
        if (verts.Count > 0)
        {
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        }

        var node = new MeshInstance3D
        {
            Name = $"Reservoir_{d.Config.Id}",
            Mesh = mesh,
            MaterialOverride = _calmMaterial,
            Position = new Vector3((float)refE, 0.0f, (float)-refN),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        };
        AddChild(node);
        Globe?.Place(node, refE, refN, exactMesh: true);
        return node;

        static Vector2 ClampToWall(float vx, float vz, float upE, float upN, out float rawDot)
        {
            rawDot = vx * upE - vz * upN;
            if (rawDot < -1.5f)
            {
                float shift = -1.5f - rawDot;
                vx += upE * shift;
                vz -= upN * shift;
            }
            return new Vector2(vx, vz);
        }
    }

    private void RebuildBreachVisuals(DamEntry d, float breach, float age, float drawdown)
    {
        RebuildWaterfallNode(d, breach, drawdown);
        RebuildFloodRibbonNode(d, breach, age);
    }

    private void RebuildWaterfallNode(DamEntry d, float breach, float drawdown)
    {
        if (d.WaterfallNode is null)
        {
            d.WaterfallNode = new MeshInstance3D
            {
                Name = $"Waterfall_{d.Config.Id}",
                MaterialOverride = _waterfallMaterial,
                Position = new Vector3((float)d.WallEast, 0.0f, (float)-d.WallNorth),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            };
            AddChild(d.WaterfallNode);
            Globe?.Place(d.WaterfallNode, d.WallEast, d.WallNorth, exactMesh: true);
        }

        if (_destructionState is null || !_destructionState.TryGetSegmentedState(d.Info.Key, out var seg))
        {
            return;
        }

        var verts = new List<Vector3>(128);
        var normals = new List<Vector3>(128);
        var uvs = new List<Vector2>(128);
        var indices = new List<int>(192);

        double waterTop = d.Reservoir!.WaterLevelM - drawdown;
        int segCount = d.Plan!.Segments.Count;
        int bayCount = seg.SectionCount;
        const int arcSteps = 3;
        for (int i = 0; i < segCount; i++)
        {
            int bay = BridgeGeometry.SectionIndexForFraction((i + 0.5) / Math.Max(segCount, 1), bayCount);
            if (seg.StageAt(bay) != SectionStage.Collapsed)
            {
                continue;
            }

            DamGeometry.Segment s = d.Plan.Segments[i];
            double sillY = Math.Min(s.TopY, s.BaseY + 3.0);
            float crestZ = (float)Math.Max(waterTop, sillY + 1.2);
            float toeZ = (float)s.BaseY - 0.5f;
            float dropH = Math.Max(2.0f, crestZ - toeZ);

            double upE = s.UpstreamEast, upN = s.UpstreamNorth;
            double crestOffset = s.CrestHalfWidth * 0.25;
            double toeOffset = s.BaseHalfWidth + 4.5 + 3.0 * breach;
            var nrm = new Vector3((float)-upE, 0.4f, (float)upN).Normalized();

            Vector3 prev0 = default, prev1 = default;
            float w = 0.0f;
            for (int k = 0; k <= arcSteps; k++)
            {
                float u = k / (float)arcSteps;
                double off = crestOffset + (toeOffset - crestOffset) * u;
                float z = crestZ - (crestZ - toeZ) * u * u;
                Vector3 p0 = new(
                    (float)(s.StartEast - upE * off - d.WallEast),
                    z,
                    (float)-(s.StartNorth - upN * off - d.WallNorth));
                Vector3 p1 = new(
                    (float)(s.EndEast - upE * off - d.WallEast),
                    z,
                    (float)-(s.EndNorth - upN * off - d.WallNorth));
                if (k == 0)
                {
                    w = p0.DistanceTo(p1);
                    prev0 = p0;
                    prev1 = p1;
                    continue;
                }

                float v0 = ((k - 1) / (float)arcSteps) * dropH;
                float v1 = u * dropH;
                int idx = verts.Count;
                verts.Add(prev0); verts.Add(prev1); verts.Add(p1); verts.Add(p0);
                for (int n = 0; n < 4; n++) normals.Add(nrm);
                uvs.Add(new Vector2(0.0f, v0));
                uvs.Add(new Vector2(w, v0));
                uvs.Add(new Vector2(w, v1));
                uvs.Add(new Vector2(0.0f, v1));
                indices.Add(idx); indices.Add(idx + 1); indices.Add(idx + 2);
                indices.Add(idx); indices.Add(idx + 2); indices.Add(idx + 3);
                prev0 = p0;
                prev1 = p1;
            }

            // Foaming plunge-pool apron at the downstream toe.
            double apronOffset = toeOffset + 10.0;
            float apronZ = toeZ + 0.5f;
            Vector3 a0 = new(
                (float)(s.StartEast - upE * apronOffset - d.WallEast),
                apronZ,
                (float)-(s.StartNorth - upN * apronOffset - d.WallNorth));
            Vector3 a1 = new(
                (float)(s.EndEast - upE * apronOffset - d.WallEast),
                apronZ,
                (float)-(s.EndNorth - upN * apronOffset - d.WallNorth));
            int aIdx = verts.Count;
            verts.Add(prev0); verts.Add(prev1); verts.Add(a1); verts.Add(a0);
            for (int n = 0; n < 4; n++) normals.Add(Vector3.Up);
            uvs.Add(new Vector2(0.0f, dropH));
            uvs.Add(new Vector2(w, dropH));
            uvs.Add(new Vector2(w, dropH + 10.0f));
            uvs.Add(new Vector2(0.0f, dropH + 10.0f));
            indices.Add(aIdx); indices.Add(aIdx + 1); indices.Add(aIdx + 2);
            indices.Add(aIdx); indices.Add(aIdx + 2); indices.Add(aIdx + 3);
        }

        var mesh = new ArrayMesh();
        if (verts.Count > 0)
        {
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = verts.ToArray();
            arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
            arrays[(int)Mesh.ArrayType.TexUV] = uvs.ToArray();
            arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        }

        d.WaterfallNode.Mesh = mesh;
    }

    private void RebuildFloodRibbonNode(DamEntry d, float breach, float age)
    {
        if (d.FloodNode is null)
        {
            d.FloodNode = new MeshInstance3D
            {
                Name = $"FloodWave_{d.Config.Id}",
                MaterialOverride = _floodMaterial,
                Position = new Vector3((float)d.WallEast, 0.0f, (float)-d.WallNorth),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            };
            AddChild(d.FloodNode);
            Globe?.Place(d.FloodNode, d.WallEast, d.WallNorth, exactMesh: true);
        }

        IReadOnlyList<FloodCrossSection> secs = d.Channel!.Sections;
        if (secs.Count < 2 || age <= 0.01f || breach <= 0.01f)
        {
            return;
        }

        double propSpeed = d.Channel.PeakSpeedMps * (0.45 + 0.55 * breach);
        double frontDist = Math.Min(d.Channel.MaxLengthM, age * propSpeed);

        var verts = new List<Vector3>(secs.Count * 2);
        var normals = new List<Vector3>(secs.Count * 2);
        var uvs = new List<Vector2>(secs.Count * 2);
        var indices = new List<int>(secs.Count * 6);

        int lastAdded = -1;
        double lastY = 0.0;
        for (int i = 0; i < secs.Count; i++)
        {
            FloodCrossSection sec = secs[i];
            if (sec.DistanceAlongM > frontDist && i > 1)
            {
                break;
            }

            if (!d.Channel.TryEvaluateAt(
                sec.CenterEast, sec.CenterNorth, breach, age, out double floodZ, out _, out _))
            {
                floodZ = sec.ThalwegElevationM + 0.3;
            }

            double perpE = -sec.DirNorth;
            double perpN = sec.DirEast;
            double lW = sec.LeftHalfWidthM * (0.65 + 0.35 * breach);
            double rW = sec.RightHalfWidthM * (0.65 + 0.35 * breach);

            double lE = sec.CenterEast + perpE * lW - d.WallEast;
            double lN = sec.CenterNorth + perpN * lW - d.WallNorth;
            double rE = sec.CenterEast - perpE * rW - d.WallEast;
            double rN = sec.CenterNorth - perpN * rW - d.WallNorth;
            double demCenter = _map?.HeightAt(sec.CenterEast, sec.CenterNorth) ?? sec.ThalwegElevationM;
            float y = (float)Math.Max(floodZ, demCenter + 0.9);

            verts.Add(new Vector3((float)lE, y, (float)-lN));
            verts.Add(new Vector3((float)rE, y, (float)-rN));
            normals.Add(Vector3.Up);
            normals.Add(Vector3.Up);
            float dist = (float)sec.DistanceAlongM;
            uvs.Add(new Vector2((float)-lW, dist));
            uvs.Add(new Vector2((float)rW, dist));

            if (verts.Count >= 4)
            {
                int b = verts.Count - 4;
                indices.Add(b); indices.Add(b + 1); indices.Add(b + 3);
                indices.Add(b); indices.Add(b + 3); indices.Add(b + 2);
            }

            lastAdded = i;
            lastY = y;
        }

        if (lastAdded >= 0 && lastAdded + 1 < secs.Count && frontDist > secs[lastAdded].DistanceAlongM)
        {
            FloodCrossSection s0 = secs[lastAdded];
            FloodCrossSection s1 = secs[lastAdded + 1];
            double segSpan = Math.Max(1.0, s1.DistanceAlongM - s0.DistanceAlongM);
            double t = Math.Clamp((frontDist - s0.DistanceAlongM) / segSpan, 0.0, 1.0);
            if (t > 0.02)
            {
                double cE = s0.CenterEast + (s1.CenterEast - s0.CenterEast) * t;
                double cN = s0.CenterNorth + (s1.CenterNorth - s0.CenterNorth) * t;
                double dE = s0.DirEast + (s1.DirEast - s0.DirEast) * t;
                double dN = s0.DirNorth + (s1.DirNorth - s0.DirNorth) * t;
                double dLen = DeterministicMath.Sqrt(dE * dE + dN * dN);
                if (dLen > 1e-6)
                {
                    dE /= dLen;
                    dN /= dLen;
                }
                double perpE = -dN;
                double perpN = dE;
                double boreTaper = 0.72 + 0.28 * (1.0 - t * 0.35);
                double lW = (s0.LeftHalfWidthM + (s1.LeftHalfWidthM - s0.LeftHalfWidthM) * t) * (0.65 + 0.35 * breach) * boreTaper;
                double rW = (s0.RightHalfWidthM + (s1.RightHalfWidthM - s0.RightHalfWidthM) * t) * (0.65 + 0.35 * breach) * boreTaper;
                double lE = cE + perpE * lW - d.WallEast;
                double lN = cN + perpN * lW - d.WallNorth;
                double rE = cE - perpE * rW - d.WallEast;
                double rN = cN - perpN * rW - d.WallNorth;
                double demNext = _map?.HeightAt(s1.CenterEast, s1.CenterNorth) ?? s1.ThalwegElevationM;
                double nextFloodZ = Math.Max(s1.ThalwegElevationM + 0.35, demNext + 0.9);
                float y = (float)(lastY + (nextFloodZ - lastY) * t);

                verts.Add(new Vector3((float)lE, y, (float)-lN));
                verts.Add(new Vector3((float)rE, y, (float)-rN));
                normals.Add(Vector3.Up);
                normals.Add(Vector3.Up);
                float dist = (float)frontDist;
                uvs.Add(new Vector2((float)-lW, dist));
                uvs.Add(new Vector2((float)rW, dist));

                if (verts.Count >= 4)
                {
                    int b = verts.Count - 4;
                    indices.Add(b); indices.Add(b + 1); indices.Add(b + 3);
                    indices.Add(b); indices.Add(b + 3); indices.Add(b + 2);
                }
            }
        }

        var mesh = new ArrayMesh();
        if (indices.Count >= 3)
        {
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = verts.ToArray();
            arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
            arrays[(int)Mesh.ArrayType.TexUV] = uvs.ToArray();
            arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        }

        d.FloodNode.Mesh = mesh;
    }

    private void EnsureMaterials()
    {
        if (_calmMaterial is not null)
        {
            return;
        }

        var shader = GD.Load<Shader>("res://assets/shaders/flood_water.gdshader");
        _calmMaterial = new ShaderMaterial { Shader = shader };
        _calmMaterial.SetShaderParameter("waterfall_mode", 0.0f);
        _calmMaterial.SetShaderParameter("turbulence", 0.0f);

        _floodMaterial = new ShaderMaterial { Shader = shader };
        _floodMaterial.SetShaderParameter("waterfall_mode", 0.0f);
        _floodMaterial.SetShaderParameter("turbulence", 0.9f);

        _waterfallMaterial = new ShaderMaterial { Shader = shader };
        _waterfallMaterial.SetShaderParameter("waterfall_mode", 1.0f);
        _waterfallMaterial.SetShaderParameter("turbulence", 1.0f);
        ApplyVolumetricCloudBuffer(_calmMaterial);
        ApplyVolumetricCloudBuffer(_floodMaterial);
        ApplyVolumetricCloudBuffer(_waterfallMaterial);
    }

    private void ClearMeshes()
    {
        for (int i = 0; i < _dams.Length; i++)
        {
            _dams[i].ReservoirNode?.QueueFree();
            _dams[i].FloodNode?.QueueFree();
            _dams[i].WaterfallNode?.QueueFree();
        }
    }
}
