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
    private const float BreachRebuildIntervalSec = 0.25f;

    private static readonly StringName ParamTimeSec = "time_sec";
    private static readonly StringName ParamSunDir = "sun_dir";
    private static readonly StringName ParamSunColor = "sun_color";

    private sealed class DamEntry
    {
        public required StructureStreamer.DamLandmarkInfo Info;
        public required DamConfig Config;
        public required DamGeometry.Plan Plan;
        public required ReservoirGrid Reservoir;
        public required FloodChannel Channel;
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
    private double _elapsedSec;

    internal int ActiveDamCount => _dams.Length;

    internal void Initialize(
        IReadOnlyList<StructureStreamer.DamLandmarkInfo> dams,
        ITerrainSource map,
        WorldDestructionState? state)
    {
        ClearMeshes();
        _map = map;
        _destructionState = state;
        _elapsedSec = 0.0;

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

            var ringEN = new double[info.Ring.Length * 2];
            for (int r = 0; r < info.Ring.Length; r++)
            {
                ringEN[r * 2] = info.Centre.X + info.Ring[r].X;
                ringEN[r * 2 + 1] = info.Centre.Y + info.Ring[r].Y;
            }

            DamGeometry.Plan plan = DamGeometry.Compute(
                ringEN, map.HeightAt, info.Height, info.Style == "arch",
                info.UpstreamDegrees, cfg.ReservoirWaterLevelM, cfg.CrestAltitudeM);
            if (plan.Segments.Count == 0)
            {
                continue;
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

            var reservoir = ReservoirGrid.BuildContour(
                cfg, map.HeightAt, wallE, wallN, upE, upN);
            var channel = FloodChannel.TraceValley(
                cfg, map.HeightAt, wallE, wallN, -upE, -upN);

            var entry = new DamEntry
            {
                Info = info,
                Config = cfg,
                Plan = plan,
                Reservoir = reservoir,
                Channel = channel,
                WallEast = wallE,
                WallNorth = wallN,
                UpstreamEast = upE,
                UpstreamNorth = upN,
                WallLengthM = wallLen,
                TimeSinceFloodRebuild = BreachRebuildIntervalSec,
            };

            entry.ReservoirNode = BuildReservoirNode(entry);
            entries.Add(entry);
        }

        _dams = entries.ToArray();
        GD.Print($"DamHydrologyRenderer: initialized {_dams.Length} dam hydrology volume(s).");
    }

    internal FloodChannel? LookupFloodChannel(ulong damKey)
    {
        for (int i = 0; i < _dams.Length; i++)
        {
            if (_dams[i].Info.Key == damKey)
            {
                return _dams[i].Channel;
            }
        }

        return null;
    }

    internal bool TryGetWaterSurface(double eastM, double northM, out double waterSurfaceM)
    {
        bool found = false;
        double best = double.NegativeInfinity;

        for (int i = 0; i < _dams.Length; i++)
        {
            DamEntry d = _dams[i];
            double drawdown = 0.0;
            double breach = 0.0;
            double age = 0.0;
            if (_destructionState is not null
                && _destructionState.IsDamBreached(d.Info.Key, out breach, out age, out double dd))
            {
                drawdown = dd;
            }

            if (d.Reservoir.TryGetWaterLevel(eastM, northM, drawdown, out double resZ))
            {
                if (!found || resZ > best)
                {
                    best = resZ;
                }
                found = true;
            }

            if (breach > 0.01 && d.Channel.TryEvaluateAt(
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

            float breach = (float)breachD;
            float age = (float)ageD;
            float drawdown = (float)drawdownD;
            float maxVisualDrop = (float)Math.Max(0.25, d.Reservoir.WaterLevelM - d.Reservoir.ValleyFloorM - 0.35);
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
        ReservoirGrid grid = d.Reservoir;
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

        double waterTop = d.Reservoir.WaterLevelM - drawdown;
        int segCount = d.Plan.Segments.Count;
        int bayCount = seg.SectionCount;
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
            Vector3 c0 = new(
                (float)(s.StartEast - upE * crestOffset - d.WallEast),
                crestZ,
                (float)-(s.StartNorth - upN * crestOffset - d.WallNorth));
            Vector3 c1 = new(
                (float)(s.EndEast - upE * crestOffset - d.WallEast),
                crestZ,
                (float)-(s.EndNorth - upN * crestOffset - d.WallNorth));
            Vector3 b0 = new(
                (float)(s.StartEast - upE * toeOffset - d.WallEast),
                toeZ,
                (float)-(s.StartNorth - upN * toeOffset - d.WallNorth));
            Vector3 b1 = new(
                (float)(s.EndEast - upE * toeOffset - d.WallEast),
                toeZ,
                (float)-(s.EndNorth - upN * toeOffset - d.WallNorth));

            int idx = verts.Count;
            float w = c0.DistanceTo(c1);
            verts.Add(c0); verts.Add(c1); verts.Add(b1); verts.Add(b0);
            var nrm = new Vector3((float)-upE, 0.4f, (float)upN).Normalized();
            for (int k = 0; k < 4; k++) normals.Add(nrm);
            uvs.Add(new Vector2(0.0f, 0.0f));
            uvs.Add(new Vector2(w, 0.0f));
            uvs.Add(new Vector2(w, dropH));
            uvs.Add(new Vector2(0.0f, dropH));
            indices.Add(idx); indices.Add(idx + 1); indices.Add(idx + 2);
            indices.Add(idx); indices.Add(idx + 2); indices.Add(idx + 3);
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

        IReadOnlyList<FloodCrossSection> secs = d.Channel.Sections;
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

        for (int i = 0; i < secs.Count; i++)
        {
            FloodCrossSection sec = secs[i];
            if (sec.DistanceAlongM > frontDist + 20.0 && i > 1)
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
