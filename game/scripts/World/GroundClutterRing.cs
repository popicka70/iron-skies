using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Camera-centered, zero-allocation GPU-instanced low-altitude ground clutter ring
/// (&lt; 260 m AGL, Spec 0044 B1-W4). Scatters biome-routed grass tufts, scrub,
/// bushes, and rocks inside a 205 m radius snapped to a 16 m world grid. Hidden and
/// 0.0 ms CPU/GPU overhead above 260 m AGL.
/// </summary>
public sealed partial class GroundClutterRing : Node3D
{
    private const int MaxGrass = 14000;
    private const int MaxRocks = 600;
    private const int Stride = 16; // Transform3D (12) + CustomData (4)

    private static readonly StringName ParamWindDir = "wind_dir";
    private static readonly StringName ParamWindStrength = "wind_strength";
    private static readonly StringName ParamWindTime = "wind_time";
    private static readonly StringName ParamAglFade = "agl_fade";
    private static readonly StringName ParamNightGain = "night_gain";
    private static readonly StringName ParamSunSss = "sun_sss_strength";

    private ITerrainSource _map = null!;
    private IGroundSurface? _gradedGround;
    private GlobeRender? _globe;
    private WaterMask? _waterMask;
    private WaterwayData? _waterways;
    private CarvedTerrain? _carvedTerrain;
    private StructureStreamer? _structures;
    private ForestStreamer? _forests;

    private MultiMesh? _grassMultiMesh;
    private MultiMeshInstance3D? _grassNode;
    private MultiMesh? _rockMultiMesh;
    private MultiMeshInstance3D? _rockNode;
    private ShaderMaterial? _grassMaterial;
    private ShaderMaterial? _rockMaterial;
    private readonly float[] _grassBuffer = new float[MaxGrass * Stride];
    private readonly float[] _rockBuffer = new float[MaxRocks * Stride];

    private bool _enabled;
    private bool _hasCell;
    private int _lastCellX;
    private int _lastCellY;
    private float _lastAglFade = -1.0f;
    private double _windTime;
    private float _lastSss = float.NaN;
    private float _lastNightGain = float.NaN;
    private Vector2 _lastWindDir;
    private float _lastWindStrength = float.NaN;

    public bool Enabled => _enabled;

    internal void Build(
        ITerrainSource map,
        WaterMask? waterMask,
        WaterwayData? waterways,
        CarvedTerrain? carvedTerrain,
        StructureStreamer? structures,
        ForestStreamer? forests,
        GlobeRender? globe,
        bool enabled,
        IGroundSurface? gradedGround = null)
    {
        _map = map;
        _gradedGround = gradedGround;
        _waterMask = waterMask;
        _waterways = waterways;
        _carvedTerrain = carvedTerrain;
        _structures = structures;
        _forests = forests;
        _globe = globe;
        _enabled = enabled && DisplayServer.GetName() != "headless";
        if (!_enabled)
        {
            Visible = false;
            return;
        }

        Texture2D? atlas = LoadAtlasPng("res://assets/clutter/clutter_atlas.png");
        if (atlas is null)
        {
            _enabled = false;
            Visible = false;
            return;
        }

        var grassShader = GD.Load<Shader>("res://assets/shaders/ground_clutter.gdshader");
        var rockShader = GD.Load<Shader>("res://assets/shaders/ground_clutter_rock.gdshader");
        _grassMaterial = new ShaderMaterial { Shader = grassShader };
        _grassMaterial.SetShaderParameter("albedo_tex", atlas);
        _rockMaterial = new ShaderMaterial { Shader = rockShader };

        ArrayMesh grassMesh = BuildGrassTuftMesh(_grassMaterial);
        ArrayMesh rockMesh = BuildRockMesh(_rockMaterial);

        _grassMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = false,
            UseCustomData = true,
            Mesh = grassMesh,
            InstanceCount = MaxGrass,
            VisibleInstanceCount = 0,
        };
        _grassNode = new MultiMeshInstance3D
        {
            Name = "ClutterGrass",
            Multimesh = _grassMultiMesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            Visible = false,
        };
        AddChild(_grassNode);

        _rockMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = false,
            UseCustomData = true,
            Mesh = rockMesh,
            InstanceCount = MaxRocks,
            VisibleInstanceCount = 0,
        };
        _rockNode = new MultiMeshInstance3D
        {
            Name = "ClutterRocks",
            Multimesh = _rockMultiMesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            Visible = false,
        };
        AddChild(_rockNode);

        Visible = false;
        SetProcess(false);
    }

    public override void _Process(double delta) => TickWind(delta);

    public void SetLighting(float sunElevationDeg)
    {
        if (!_enabled)
        {
            return;
        }

        // Smooth twilight dim matching forest night_gain curve without System.MathF drift.
        float t = Math.Clamp((sunElevationDeg + 6.0f) / 14.0f, 0.0f, 1.0f);
        float nightGain = 0.06f + 0.94f * (t * t * (3.0f - 2.0f * t));
        if (MathF.Abs(nightGain - _lastNightGain) < 1e-3f)
        {
            return;
        }

        _lastNightGain = nightGain;
        _grassMaterial?.SetShaderParameter(ParamNightGain, nightGain);
        _rockMaterial?.SetShaderParameter(ParamNightGain, nightGain);
    }

    private double _windSpeedMs;

    public void SetWindParams(double speedMs, double fromDeg)
    {
        if (!_enabled)
        {
            return;
        }

        _windSpeedMs = Math.Clamp(speedMs, 0.0, 35.0);
        float strength = (float)(0.045 + 0.012 * _windSpeedMs);
        double rad = fromDeg * (Math.PI / 180.0);
        var dir = new Vector2(-(float)Math.Sin(rad), (float)Math.Cos(rad));

        if (MathF.Abs(strength - _lastWindStrength) > 0.002f
            || (dir - _lastWindDir).LengthSquared() > 1e-4f)
        {
            _lastWindDir = dir;
            _lastWindStrength = strength;
            _grassMaterial?.SetShaderParameter(ParamWindDir, dir);
            _grassMaterial?.SetShaderParameter(ParamWindStrength, strength);
        }
    }

    public void TickWind(double delta)
    {
        if (!_enabled || !Visible)
        {
            return;
        }

        _windTime = (_windTime + delta * (0.9 + 0.05 * _windSpeedMs)) % 4096.0;
        _grassMaterial?.SetShaderParameter(ParamWindTime, (float)_windTime);
    }

    /// <summary>Share of the light through leaves that the clouds leave.</summary>
    public void SetSssScale(float sssScale, bool force = false)
    {
        if (!_enabled)
        {
            return;
        }

        if (!force
            && MathF.Abs(sssScale - _lastSss) < 1e-4f)
        {
            return;
        }

        _lastSss = sssScale;
        _grassMaterial?.SetShaderParameter(ParamSunSss, 0.26f * sssScale);
    }

    public void UpdateFocus(double east, double north, double altitudeMslM)
    {
        if (!_enabled || _grassNode is null || _rockNode is null)
        {
            return;
        }

        double ground = _map.HeightAt(east, north);
        double agl = Math.Max(0.0, altitudeMslM - ground);
        float fade = (float)GroundClutterModel.ComputeAglFade(agl);
        if (fade <= 0.005f)
        {
            if (Visible)
            {
                Visible = false;
                _grassNode.Visible = false;
                _rockNode.Visible = false;
                SetProcess(false);
            }
            _lastAglFade = 0.0f;
            return;
        }

        if (!Visible)
        {
            Visible = true;
            SetProcess(true);
        }
        if (MathF.Abs(fade - _lastAglFade) > 0.01f)
        {
            _lastAglFade = fade;
            _grassMaterial?.SetShaderParameter(ParamAglFade, fade);
            _rockMaterial?.SetShaderParameter(ParamAglFade, fade);
        }

        int gx = GroundClutterModel.CellIndex(east);
        int gy = GroundClutterModel.CellIndex(north);
        if (_hasCell && gx == _lastCellX && gy == _lastCellY)
        {
            return;
        }

        _hasCell = true;
        _lastCellX = gx;
        _lastCellY = gy;
        RebuildGrid(gx, gy, east, north);
    }

    private void RebuildGrid(int centerGx, int centerGy, double focusE, double focusN)
    {
        GlobeGeodesy.Frame? anchor = _globe?.UnitAt(focusE, focusN).Basis;
        if (_globe is { } globe)
        {
            if (_grassNode is not null) globe.Place(_grassNode, focusE, focusN, exactMesh: true);
            if (_rockNode is not null) globe.Place(_rockNode, focusE, focusN, exactMesh: true);
        }
        int grassCount = 0;
        int rockCount = 0;

        const double maxDistSq = GroundClutterModel.RingRadiusMeters * GroundClutterModel.RingRadiusMeters;
        const int r = GroundClutterModel.GridRadiusCells;
        const double grid = GroundClutterModel.GridSizeMeters;

        for (int dy = -r; dy <= r; dy++)
        {
            int gy = centerGy + dy;
            double cellBaseN = gy * grid;
            for (int dx = -r; dx <= r; dx++)
            {
                int gx = centerGx + dx;
                double cellCenterE = gx * grid + grid * 0.5;
                double cellCenterN = cellBaseN + grid * 0.5;
                double deCenter = cellCenterE - focusE;
                double dnCenter = cellCenterN - focusN;
                double centerDistSq = deCenter * deCenter + dnCenter * dnCenter;
                if (centerDistSq > (GroundClutterModel.RingRadiusMeters + 16.0) * (GroundClutterModel.RingRadiusMeters + 16.0))
                {
                    continue;
                }

                bool cellInAirfieldClear = Airfield.IsInClearZone(cellCenterE, cellCenterN, 24.0);
                double centerGround = _map.HeightAt(cellCenterE, cellCenterN);
                if (IsWaterAt(cellCenterE, cellCenterN, centerGround))
                {
                    continue;
                }

                bool inForest = !cellInAirfieldClear
                    && _forests is { Enabled: true }
                    && _forests.CanopyHeightAt(cellCenterE, cellCenterN) > 1.0;
                uint cellHash = GroundClutterModel.HashCell(gx, gy, 0x1944u);
                int items = GroundClutterModel.ItemsPerCellForDistance(centerDistSq, inForest, cellInAirfieldClear);

                for (int k = 0; k < items; k++)
                {
                    uint itemHash = GroundClutterModel.HashCell(gx, gy, (uint)(k * 37 + 11));
                    double ox = ((itemHash & 0xFFFu) / 4096.0) * grid;
                    double oy = (((itemHash >> 12) & 0xFFFu) / 4096.0) * grid;
                    double east = gx * grid + ox;
                    double north = cellBaseN + oy;

                    double de = east - focusE;
                    double dn = north - focusN;
                    if (de * de + dn * dn > maxDistSq)
                    {
                        continue;
                    }

                    bool onAirfieldVerge = cellInAirfieldClear && Airfield.IsInClearZone(east, north, 16.0);
                    if (onAirfieldVerge && IsOnAnyAirfieldHardSurface(east, north))
                    {
                        continue;
                    }

                    if (_structures is { IsEnabled: true } && _structures.IsRoadsideBlocked(east, north))
                    {
                        continue;
                    }

                    double rawGround = _map.HeightAt(east, north);
                    double ground = _gradedGround is not null && onAirfieldVerge
                        ? Math.Max(rawGround, _gradedGround.HeightAt(east, north))
                        : rawGround;
                    if (IsWaterAt(east, north, rawGround))
                    {
                        continue;
                    }

                    double gxSlope = (_map.HeightAt(east + 4.0, north) - rawGround) * 0.25;
                    double gySlope = (_map.HeightAt(east, north + 4.0) - rawGround) * 0.25;
                    double slopeSin = Math.Sqrt(gxSlope * gxSlope + gySlope * gySlope);
                    slopeSin /= Math.Sqrt(1.0 + slopeSin * slopeSin);

                    ClutterCategory cat = onAirfieldVerge
                        ? ClutterCategory.MeadowGrass
                        : GroundClutterModel.Classify(ground, slopeSin, itemHash);
                    float yaw = (float)((((itemHash >> 20) & 0xFFFu) / 4096.0) * (Math.PI * 2.0));
                    float phase = (((itemHash >> 8) & 0xFFu) / 255.0f);
                    float hueShift = ((((itemHash >> 16) & 0xFFu) / 255.0f) - 0.5f) * 2.0f;

                    if (cat == ClutterCategory.Rock)
                    {
                        if (rockCount >= MaxRocks)
                        {
                            continue;
                        }

                        float s = 0.65f + 0.85f * ((cellHash & 0xFFu) / 255.0f);
                        Basis basis = Basis.Identity.Rotated(Vector3.Up, yaw)
                            .Scaled(new Vector3(s * 1.15f, s * 0.72f, s));
                        Transform3D tf = ToRenderTransform(anchor, east, north, (float)ground - 0.12f, basis);
                        WriteInstance(_rockBuffer, rockCount, tf, phase, 0.0f, hueShift);
                        rockCount++;
                    }
                    else
                    {
                        if (grassCount >= MaxGrass)
                        {
                            continue;
                        }

                        Basis basis;
                        if (onAirfieldVerge)
                        {
                            // Compact, finely scaled airfield verge grass tufts (no oversized '*' cards).
                            float sw = 0.72f + 0.36f * phase;
                            float sh = 0.36f + 0.26f * ((itemHash & 0xFFu) / 255.0f);
                            basis = Basis.Identity.Rotated(Vector3.Up, yaw)
                                .Scaled(new Vector3(sw, sh, sw));
                        }
                        else
                        {
                            float s = cat == ClutterCategory.ShrubBush
                                ? (0.95f + 0.70f * phase)
                                : (0.72f + 0.44f * phase);
                            basis = Basis.Identity.Rotated(Vector3.Up, yaw)
                                .Scaled(new Vector3(s * 1.02f, s * 0.88f, s * 1.02f));
                        }
                        Transform3D tf = ToRenderTransform(anchor, east, north, (float)ground - 0.04f, basis);
                        WriteInstance(_grassBuffer, grassCount, tf, phase, (int)cat / 4.0f, hueShift);
                        grassCount++;
                    }
                }
            }
        }

        Vector3 focusPos = _globe is not null
            ? Vector3.Zero
            : new Vector3((float)focusE, 0.0f, -(float)focusN);
        var aabb = new Aabb(focusPos - new Vector3(240.0f, 600.0f, 240.0f), new Vector3(480.0f, 1200.0f, 480.0f));

        if (_grassMultiMesh is not null && _grassNode is not null)
        {
            _grassMultiMesh.CustomAabb = aabb;
            if (grassCount > 0)
            {
                _grassMultiMesh.Buffer = _grassBuffer;
            }
            _grassMultiMesh.VisibleInstanceCount = grassCount;
            _grassNode.Visible = grassCount > 0;
        }

        if (_rockMultiMesh is not null && _rockNode is not null)
        {
            _rockMultiMesh.CustomAabb = aabb;
            if (rockCount > 0)
            {
                _rockMultiMesh.Buffer = _rockBuffer;
            }
            _rockMultiMesh.VisibleInstanceCount = rockCount;
            _rockNode.Visible = rockCount > 0;
        }
    }

    private Transform3D ToRenderTransform(
        GlobeGeodesy.Frame? anchor, double east, double north, float yGround, Basis localBasis)
    {
        if (anchor is { } frame && _globe is { } globe)
        {
            var surface = globe.SurfaceAt(east, north);
            var localAxes = new Basis(
                SimBridge.ToGodot(frame.ToLocalVector(surface.East)),
                SimBridge.ToGodot(frame.ToLocalVector(surface.Up)),
                SimBridge.ToGodot(frame.ToLocalVector(-surface.North)));
            return new Transform3D(localAxes * localBasis, GlobeRender.MeshPosition(frame, surface, yGround));
        }

        return new Transform3D(localBasis, new Vector3((float)east, yGround, -(float)north));
    }

    private static void WriteInstance(
        float[] buf, int index, Transform3D tf, float phase, float cellNorm, float hueShift)
    {
        int i = index * Stride;
        Basis b = tf.Basis;
        Vector3 o = tf.Origin;
        buf[i + 0] = b.Row0.X;
        buf[i + 1] = b.Row0.Y;
        buf[i + 2] = b.Row0.Z;
        buf[i + 3] = o.X;
        buf[i + 4] = b.Row1.X;
        buf[i + 5] = b.Row1.Y;
        buf[i + 6] = b.Row1.Z;
        buf[i + 7] = o.Y;
        buf[i + 8] = b.Row2.X;
        buf[i + 9] = b.Row2.Y;
        buf[i + 10] = b.Row2.Z;
        buf[i + 11] = o.Z;
        buf[i + 12] = phase;
        buf[i + 13] = cellNorm;
        buf[i + 14] = hueShift;
        buf[i + 15] = 0.0f;
    }

    private static bool IsOnAnyAirfieldHardSurface(double east, double north)
    {
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        for (int i = 0; i < airfields.Length; i++)
        {
            double de = east - airfields[i].CenterEast;
            double dn = north - airfields[i].CenterNorth;
            if (Math.Abs(de) > airfields[i].ClearBoundingHalfEast + 24.0
                || Math.Abs(dn) > airfields[i].ClearBoundingHalfNorth + 24.0)
            {
                continue;
            }
            if (GroundClutterModel.IsOnAirfieldHardSurface(in airfields[i], east, north))
            {
                return true;
            }
        }
        return false;
    }

    private bool IsWaterAt(double east, double north, double ground)
    {
        if (_waterMask is not null)
        {
            WaterClass wc = _waterMask.ClassAt(east, north);
            if (wc == WaterClass.Water || (wc == WaterClass.Unknown && ground <= 0.5))
            {
                return true;
            }
        }
        else if (ground <= 0.5)
        {
            return true;
        }

        if (_waterways is not null && _waterways.Covers(east, north)
            && double.IsFinite(_waterways.SurfaceAt(east, north, 6.0, out _)))
        {
            return true;
        }

        return _carvedTerrain is not null && _carvedTerrain.IsNearRiver(east, north, 4.0);
    }

    private static Texture2D? LoadAtlasPng(string path)
    {
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        byte[] bytes = FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            return null;
        }

        var img = new Image();
        if (img.LoadPngFromBuffer(bytes) != Error.Ok)
        {
            return null;
        }

        img.GenerateMipmaps();
        return ImageTexture.CreateFromImage(img);
    }

    private static ArrayMesh BuildGrassTuftMesh(Material material)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        const float w = 1.45f;
        const float h = 0.92f;
        for (int p = 0; p < 3; p++)
        {
            float ang = p * (MathF.PI / 3.0f);
            float cx = MathF.Cos(ang) * (w * 0.5f);
            float cz = MathF.Sin(ang) * (w * 0.5f);
            Vector3 a = new(-cx, 0.0f, -cz);
            Vector3 b = new(cx, 0.0f, cz);
            Vector3 c = new(cx, h, cz);
            Vector3 d = new(-cx, h, -cz);

            AddVert(tool, a, new Vector2(0, 1));
            AddVert(tool, b, new Vector2(1, 1));
            AddVert(tool, c, new Vector2(1, 0));
            AddVert(tool, a, new Vector2(0, 1));
            AddVert(tool, c, new Vector2(1, 0));
            AddVert(tool, d, new Vector2(0, 0));
        }

        ArrayMesh mesh = tool.Commit();
        if (mesh.GetSurfaceCount() > 0)
        {
            mesh.SurfaceSetMaterial(0, material);
        }
        return mesh;
    }

    private static ArrayMesh BuildRockMesh(Material material)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        // Low-poly asymmetric boulder dome (10 vertices, CW/CCW outward normals).
        Vector3 top = new(0.08f, 0.65f, -0.05f);
        Vector3[] ring =
        {
            new(-0.72f, 0.02f, -0.45f),
            new( 0.05f, 0.04f, -0.78f),
            new( 0.74f, 0.00f, -0.32f),
            new( 0.68f, 0.03f,  0.48f),
            new(-0.08f, 0.02f,  0.76f),
            new(-0.70f, 0.00f,  0.34f),
        };
        Vector3 baseCenter = new(0.0f, -0.15f, 0.0f);

        for (int i = 0; i < 6; i++)
        {
            int next = (i + 1) % 6;
            Vector3 a = ring[i];
            Vector3 b = ring[next];
            Vector3 n = (b - a).Cross(top - a).Normalized();
            tool.SetNormal(n);
            tool.AddVertex(a);
            tool.AddVertex(top);
            tool.AddVertex(b);

            tool.SetNormal(Vector3.Down);
            tool.AddVertex(b);
            tool.AddVertex(baseCenter);
            tool.AddVertex(a);
        }

        ArrayMesh mesh = tool.Commit();
        if (mesh.GetSurfaceCount() > 0)
        {
            mesh.SurfaceSetMaterial(0, material);
        }
        return mesh;
    }

    private static void AddVert(SurfaceTool tool, Vector3 pos, Vector2 uv)
    {
        tool.SetNormal(Vector3.Up);
        tool.SetUV(uv);
        tool.AddVertex(pos);
    }
}
