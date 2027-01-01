using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Batched GPU renderer for realistic distant aircraft spotting (ADR-0024 / Spec 0041):
/// 1) aspect-preserving 3D oriented far silhouettes with angular thickness floor,
/// 2) analytical canopy/wing/fuselage sun glint flashes, and
/// 3) extended low-altitude cruciform ground shadows (4–480 m AGL).
/// Preallocates fixed <see cref="MultiMesh"/> buffers with zero per-frame heap allocations
/// and zero draw calls when empty.
/// </summary>
public sealed partial class AircraftVisibilityFx : Node3D
{
    public const int MaxAircraft = 128;
    private const int FloatsPerInstance = 20;

    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-120_000.0f, -120_000.0f, -120_000.0f),
        new Vector3(240_000.0f, 240_000.0f, 240_000.0f));

    private static readonly StringName ParamSunDir = new("sun_dir");
    private static readonly StringName ParamSunColor = new("sun_color");
    private static readonly StringName ParamSkyHorizonColor = new("sky_horizon_color");
    private static readonly StringName ParamFogColor = new("fog_color");
    private static readonly StringName ParamNightFactor = new("night_factor");
    private static readonly StringName ParamOvercastFactor = new("overcast_factor");
    private static readonly StringName ParamCloudVolEnabled = new("cloud_vol_enabled");
    private static readonly StringName ParamCloudVolTex = new("cloud_vol_tex");

    private MultiMesh _silMm = null!;
    private Rid _silMmRid;
    private int _silLastVisible = -1;
    private MultiMeshInstance3D _silNode = null!;
    private ShaderMaterial _silMat = null!;
    private readonly float[] _silBuffer = new float[MaxAircraft * FloatsPerInstance];

    private MultiMesh _glintMm = null!;
    private Rid _glintMmRid;
    private int _glintLastVisible = -1;
    private MultiMeshInstance3D _glintNode = null!;
    private ShaderMaterial _glintMat = null!;
    private readonly float[] _glintBuffer = new float[MaxAircraft * FloatsPerInstance];

    private MultiMesh _shadowMm = null!;
    private Rid _shadowMmRid;
    private int _shadowLastVisible = -1;
    private MultiMeshInstance3D _shadowNode = null!;
    private ShaderMaterial _shadowMat = null!;
    private readonly float[] _shadowBuffer = new float[MaxAircraft * FloatsPerInstance];

    private bool _built;
    private Texture2D? _volumetricCloudTex;
    private bool _volumetricCloudActive;
    private int _silCount;
    private int _glintCount;
    private int _shadowCount;

    private Vector3 _camPos;
    private double _fovRad = 72.0 * DeterministicMath.DegToRad;
    private double _viewportHeightPx = 1080.0;
    private VisibilityAtmosphereInput _atmoInput;

    private int _lastAtmoRevision = -1;
    private Vector3 _lastUniformSunDir;
    private float _lastUniformOvercast = float.NaN;
    private float _lastUniformNight = float.NaN;

    public int ActiveSilhouettes { get; private set; }
    public int ActiveGlints { get; private set; }
    public int ActiveGroundShadows { get; private set; }

    public void Build()
    {
        if (_built)
        {
            return;
        }

        _built = true;
        Name = "AircraftVisibilityFx";
        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        Shader? silShader = ResourceLoader.Load<Shader>("res://assets/shaders/aircraft_silhouette.gdshader");
        _silMat = new ShaderMaterial
        {
            Shader = silShader,
            RenderPriority = 0,
        };

        Shader? glintShader = ResourceLoader.Load<Shader>("res://assets/shaders/aircraft_glint.gdshader");
        _glintMat = new ShaderMaterial
        {
            Shader = glintShader,
            RenderPriority = 2,
        };

        Shader? shadowShader = ResourceLoader.Load<Shader>("res://assets/shaders/aircraft_ground_shadow.gdshader");
        _shadowMat = new ShaderMaterial
        {
            Shader = shadowShader,
            RenderPriority = 0,
        };
        ApplyCloudOverlayToShadowMaterial();

        ArrayMesh silMesh = BuildSilhouetteMesh();
        ArrayMesh glintMesh = BuildUnitQuadMesh(horizontal: false, halfExtent: 0.5f);
        ArrayMesh shadowMesh = BuildUnitQuadMesh(horizontal: true, halfExtent: 0.65f);

        (_silMm, _silNode) = CreatePool("AircraftSilhouettes", silMesh, _silMat);
        _silMmRid = _silMm.GetRid();
        (_glintMm, _glintNode) = CreatePool("AircraftSunGlints", glintMesh, _glintMat);
        _glintMmRid = _glintMm.GetRid();
        (_shadowMm, _shadowNode) = CreatePool("AircraftGroundShadows", shadowMesh, _shadowMat);
        _shadowMmRid = _shadowMm.GetRid();
    }

    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex))
        {
            return;
        }

        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        ApplyCloudOverlayToShadowMaterial();
    }

    private void ApplyCloudOverlayToShadowMaterial()
    {
        if (!_built || _shadowMat is null)
        {
            return;
        }

        _shadowMat.SetShaderParameter(ParamCloudVolEnabled, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
        {
            _shadowMat.SetShaderParameter(ParamCloudVolTex, _volumetricCloudTex);
        }
    }

    private (MultiMesh Mm, MultiMeshInstance3D Node) CreatePool(
        string nodeName,
        ArrayMesh mesh,
        ShaderMaterial material)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxAircraft,
            VisibleInstanceCount = 0,
            Mesh = mesh,
        };
        var node = new MultiMeshInstance3D
        {
            Name = nodeName,
            Multimesh = mm,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = WorldFxBounds,
            ExtraCullMargin = 16_384.0f,
            Visible = false,
        };
        AddChild(node);
        return (mm, node);
    }

    public void ResetState()
    {
        _silCount = 0;
        _glintCount = 0;
        _shadowCount = 0;
        ActiveSilhouettes = 0;
        ActiveGlints = 0;
        ActiveGroundShadows = 0;
        if (!_built)
        {
            return;
        }

        _silMm.VisibleInstanceCount = 0;
        _silNode.Visible = false;
        _glintMm.VisibleInstanceCount = 0;
        _glintNode.Visible = false;
        _shadowMm.VisibleInstanceCount = 0;
        _shadowNode.Visible = false;
    }

    public void BeginFrame(
        Camera3D? camera,
        Viewport? viewport,
        DirectionalLight3D? sun,
        double visibilityMeters,
        float? overcastOverride = null,
        float? nightOverride = null)
    {
        if (!_built)
        {
            return;
        }

        _silCount = 0;
        _glintCount = 0;
        _shadowCount = 0;

        if (camera is not null)
        {
            _camPos = camera.GlobalPosition;
            _fovRad = Mathf.DegToRad(Mathf.Clamp(camera.Fov, 5.0f, 135.0f));
        }
        else
        {
            _camPos = Vector3.Zero;
            _fovRad = 72.0 * DeterministicMath.DegToRad;
        }

        if (viewport is not null)
        {
            Vector2 vpSize = viewport.GetVisibleRect().Size;
            _viewportHeightPx = vpSize.Y >= 240.0f ? vpSize.Y : 1080.0;
        }
        else
        {
            _viewportHeightPx = 1080.0;
        }

        SkyAtmosphereState sky = SkyAtmosphereModel.Current;
        Vector3 sunDir;
        double sunElevDeg;
        if (sun is not null)
        {
            sunDir = sun.GlobalTransform.Basis.Z.Normalized();
            sunElevDeg = System.Math.Asin(System.Math.Clamp(sunDir.Y, -1.0f, 1.0f)) * (180.0 / System.Math.PI);
        }
        else
        {
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            sunDir = new Vector3(sx, sy, sz).Normalized();
            sunElevDeg = sky.SunElevationDegrees;
        }

        float overcast = overcastOverride ?? sky.OvercastFactor;
        float night = nightOverride ?? sky.NightFactor;
        double visM = double.IsFinite(visibilityMeters) && visibilityMeters > 0.0
            ? visibilityMeters
            : 40_000.0;

        _atmoInput = new VisibilityAtmosphereInput(
            SunDirX: sunDir.X,
            SunDirY: sunDir.Y,
            SunDirZ: sunDir.Z,
            SunElevationDeg: sunElevDeg,
            OvercastFactor: overcast,
            VisibilityMeters: visM,
            NightFactor: night);

        int rev = SkyAtmosphereModel.CurrentRevision;
        bool dirChanged = sunDir.DistanceSquaredTo(_lastUniformSunDir) > 1e-6f;
        if (rev != _lastAtmoRevision
            || dirChanged
            || MathF.Abs(overcast - _lastUniformOvercast) > 1e-3f
            || MathF.Abs(night - _lastUniformNight) > 1e-3f)
        {
            _lastAtmoRevision = rev;
            _lastUniformSunDir = sunDir;
            _lastUniformOvercast = overcast;
            _lastUniformNight = night;

            Vector3 sunColor = new(sky.DirectionalLightColor.R, sky.DirectionalLightColor.G, sky.DirectionalLightColor.B);
            Vector3 skyHoriz = new(sky.SkyHorizonColor.R, sky.SkyHorizonColor.G, sky.SkyHorizonColor.B);
            Vector3 fogCol = new(sky.FogLightColor.R, sky.FogLightColor.G, sky.FogLightColor.B);

            _silMat.SetShaderParameter(ParamSunDir, sunDir);
            _silMat.SetShaderParameter(ParamSunColor, sunColor);
            _silMat.SetShaderParameter(ParamSkyHorizonColor, skyHoriz);
            _silMat.SetShaderParameter(ParamFogColor, fogCol);
            _silMat.SetShaderParameter(ParamNightFactor, night);
            _silMat.SetShaderParameter(ParamOvercastFactor, overcast);

            _shadowMat.SetShaderParameter(ParamSkyHorizonColor, skyHoriz);
            _shadowMat.SetShaderParameter(ParamFogColor, fogCol);
        }
    }

    public void SubmitAircraft(
        string aircraftId,
        double wingSpanM,
        double lengthM,
        Transform3D renderTransform,
        Vec3 simPositionEnu,
        IGroundSurface? ground,
        RenderOrigin origin,
        bool isLocalPlayer,
        bool cockpitView,
        AircraftVisual? visual)
    {
        if (!_built)
        {
            return;
        }

        AircraftVisibilityMode mode = GameSettings.AircraftVisibility;
        visual?.SetVisibilityFxActive(mode != AircraftVisibilityMode.Off);

        Vector3 acPos = renderTransform.Origin;
        Vector3 toCam = _camPos - acPos;
        double distM = toCam.Length();

        double aglM = ground is not null && origin.Globe is null
            ? simPositionEnu.Z - ground.HeightAt(simPositionEnu.X, simPositionEnu.Y)
            : double.NaN;

        float meshScale = isLocalPlayer
            ? 1.0f
            : (float)AircraftVisibilityModel.EvaluateBounded3DMeshScale(mode, distM, aglM);
        visual?.SetVisibilityScale(meshScale);

        if (mode == AircraftVisibilityMode.Off)
        {
            return;
        }

        AircraftVisibilityProfile profile = AircraftVisibilityModel.ProfileFor(aircraftId, wingSpanM, lengthM);
        bool skipAerial = isLocalPlayer && (cockpitView || distM < 35.0);

        if (!skipAerial)
        {
            SilhouetteEvaluation sil = AircraftVisibilityModel.EvaluateSilhouette(
                mode, in profile, distM, _fovRad, _viewportHeightPx, in _atmoInput);
            if (sil.Visible && _silCount < MaxAircraft)
            {
                Basis b = renderTransform.Basis.Orthonormalized();
                float sx = (float)(profile.WingSpanM * sil.ScaleMultiplier);
                float sy = (float)(profile.HeightM * sil.ScaleMultiplier);
                float sz = (float)(profile.LengthM * sil.ScaleMultiplier);
                Vector3 bx = b.X * sx;
                Vector3 by = b.Y * sy;
                Vector3 bz = b.Z * sz;
                float tone = (float)profile.AlbedoLuminance;

                WriteInstance(
                    _silBuffer,
                    ref _silCount,
                    acPos,
                    bx,
                    by,
                    bz,
                    tone * 0.96f,
                    tone * 1.00f,
                    tone * 0.94f,
                    (float)sil.Alpha,
                    (float)sil.MinHalfThicknessM,
                    (float)sil.ContrastDarkening,
                    (float)(1.0 - sil.Transmittance),
                    1.0f);
            }

            Vector3 r = renderTransform.Basis.X.Normalized();
            Vector3 u = renderTransform.Basis.Y.Normalized();
            Vector3 f = (-renderTransform.Basis.Z).Normalized();
            GlintEvaluation glint = AircraftVisibilityModel.EvaluateSunGlint(
                mode,
                in profile,
                distM,
                _fovRad,
                _viewportHeightPx,
                toCam.X, toCam.Y, toCam.Z,
                r.X, r.Y, r.Z,
                u.X, u.Y, u.Z,
                f.X, f.Y, f.Z,
                in _atmoInput);
            if (glint.Visible && _glintCount < MaxAircraft)
            {
                Vector3 glintPos = acPos + u * (float)(profile.HeightM * 0.28);
                WriteInstance(
                    _glintBuffer,
                    ref _glintCount,
                    glintPos,
                    Vector3.Right,
                    Vector3.Up,
                    Vector3.Back,
                    1.0f, 1.0f, 1.0f, 1.0f,
                    (float)glint.RadiusM,
                    (float)glint.Intensity,
                    (float)glint.Warmth,
                    1.0f);
            }
        }

        if (ground is not null && origin.Globe is null && double.IsFinite(aglM))
        {
            GroundShadowEvaluation sh = AircraftVisibilityModel.EvaluateGroundShadow(
                mode, in profile, aglM, distM, in _atmoInput);
            if (sh.Visible && _shadowCount < MaxAircraft)
            {
                double shadowEast = simPositionEnu.X + sh.OffsetX;
                double shadowNorth = simPositionEnu.Y - sh.OffsetZ;
                double groundH = ground.HeightAt(shadowEast, shadowNorth);
                float lift = (float)System.Math.Clamp(0.32 + distM * 0.00045, 0.32, 2.5);
                Vector3 shPos = new(
                    (float)(shadowEast - origin.East),
                    (float)groundH + lift,
                    (float)(-(shadowNorth - origin.North)));

                Vector3 fwdHz = new(-renderTransform.Basis.Z.X, 0.0f, -renderTransform.Basis.Z.Z);
                if (fwdHz.LengthSquared() < 1e-4f)
                {
                    fwdHz = Vector3.Forward;
                }
                else
                {
                    fwdHz = fwdHz.Normalized();
                }

                Vector3 rightHz = new(-fwdHz.Z, 0.0f, fwdHz.X);
                float hazeFade = (float)(1.0 - AircraftVisibilityModel.ComputeAtmosphericTransmittance(
                    distM, _atmoInput.VisibilityMeters));

                WriteInstance(
                    _shadowBuffer,
                    ref _shadowCount,
                    shPos,
                    rightHz * (float)sh.SpanM,
                    Vector3.Up,
                    (-fwdHz) * (float)sh.LengthM,
                    0.0f, 0.0f, 0.0f, hazeFade,
                    (float)sh.Opacity,
                    (float)sh.Softness,
                    (float)(sh.SpanM / System.Math.Max(sh.LengthM, 1.0)),
                    1.0f);
            }
        }
    }

    public void EndFrame()
    {
        if (!_built)
        {
            return;
        }

        ActiveSilhouettes = _silCount;
        ActiveGlints = _glintCount;
        ActiveGroundShadows = _shadowCount;

        MultiMeshBulkUpload.Commit(_silMmRid, _silNode, _silBuffer, _silCount, ref _silLastVisible);
        MultiMeshBulkUpload.Commit(_glintMmRid, _glintNode, _glintBuffer, _glintCount, ref _glintLastVisible);
        MultiMeshBulkUpload.Commit(_shadowMmRid, _shadowNode, _shadowBuffer, _shadowCount, ref _shadowLastVisible);
    }

    private static void WriteInstance(
        float[] buffer,
        ref int count,
        Vector3 center,
        Vector3 bx,
        Vector3 by,
        Vector3 bz,
        float colR,
        float colG,
        float colB,
        float colA,
        float custR,
        float custG,
        float custB,
        float custA)
    {
        int o = count * FloatsPerInstance;
        buffer[o + 0] = bx.X; buffer[o + 1] = by.X; buffer[o + 2] = bz.X; buffer[o + 3] = center.X;
        buffer[o + 4] = bx.Y; buffer[o + 5] = by.Y; buffer[o + 6] = bz.Y; buffer[o + 7] = center.Y;
        buffer[o + 8] = bx.Z; buffer[o + 9] = by.Z; buffer[o + 10] = bz.Z; buffer[o + 11] = center.Z;
        buffer[o + 12] = colR;
        buffer[o + 13] = colG;
        buffer[o + 14] = colB;
        buffer[o + 15] = colA;
        buffer[o + 16] = custR;
        buffer[o + 17] = custG;
        buffer[o + 18] = custB;
        buffer[o + 19] = custA;
        count++;
    }

    private static ArrayMesh BuildUnitQuadMesh(bool horizontal, float halfExtent)
    {
        Vector3[] verts;
        Vector3[] normals;
        if (horizontal)
        {
            verts = new[]
            {
                new Vector3(-halfExtent, 0.0f, -halfExtent),
                new Vector3(halfExtent, 0.0f, -halfExtent),
                new Vector3(halfExtent, 0.0f, halfExtent),
                new Vector3(-halfExtent, 0.0f, halfExtent),
            };
            normals = new[] { Vector3.Up, Vector3.Up, Vector3.Up, Vector3.Up };
        }
        else
        {
            verts = new[]
            {
                new Vector3(-halfExtent, -halfExtent, 0.0f),
                new Vector3(halfExtent, -halfExtent, 0.0f),
                new Vector3(halfExtent, halfExtent, 0.0f),
                new Vector3(-halfExtent, halfExtent, 0.0f),
            };
            normals = new[] { Vector3.Back, Vector3.Back, Vector3.Back, Vector3.Back };
        }

        Vector2[] uvs =
        {
            new(0.0f, 0.0f),
            new(1.0f, 0.0f),
            new(1.0f, 1.0f),
            new(0.0f, 1.0f),
        };
        int[] indices = { 0, 1, 2, 0, 2, 3 };

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts;
        arrays[(int)Mesh.ArrayType.Normal] = normals;
        arrays[(int)Mesh.ArrayType.TexUV] = uvs;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }

    private static ArrayMesh BuildSilhouetteMesh()
    {
        var verts = new List<Vector3>(192);
        var normals = new List<Vector3>(192);
        var indices = new List<int>(288);

        // Fuselage forward section (-Z nose to mid)
        AddTaperedBox(
            verts, normals, indices,
            new Vector3(0.0f, 0.0f, -0.50f), 0.042f, 0.050f,
            new Vector3(0.0f, 0.01f, -0.10f), 0.056f, 0.068f);
        // Fuselage aft section (mid to +Z tail)
        AddTaperedBox(
            verts, normals, indices,
            new Vector3(0.0f, 0.01f, -0.10f), 0.056f, 0.068f,
            new Vector3(0.0f, 0.015f, 0.50f), 0.020f, 0.030f);

        // Left & right main wings with slight dihedral (+Y toward tips)
        AddWingHalf(
            verts, normals, indices,
            rootCenter: new Vector3(0.0f, -0.01f, -0.07f), rootHalfChord: 0.088f, rootHalfThick: 0.018f,
            tipCenter: new Vector3(-0.50f, 0.022f, -0.05f), tipHalfChord: 0.042f, tipHalfThick: 0.010f,
            flipSign: true);
        AddWingHalf(
            verts, normals, indices,
            rootCenter: new Vector3(0.0f, -0.01f, -0.07f), rootHalfChord: 0.088f, rootHalfThick: 0.018f,
            tipCenter: new Vector3(0.50f, 0.022f, -0.05f), tipHalfChord: 0.042f, tipHalfThick: 0.010f,
            flipSign: false);

        // Left & right horizontal tailplanes
        AddWingHalf(
            verts, normals, indices,
            rootCenter: new Vector3(0.0f, 0.02f, 0.40f), rootHalfChord: 0.045f, rootHalfThick: 0.012f,
            tipCenter: new Vector3(-0.19f, 0.022f, 0.41f), tipHalfChord: 0.024f, tipHalfThick: 0.008f,
            flipSign: true);
        AddWingHalf(
            verts, normals, indices,
            rootCenter: new Vector3(0.0f, 0.02f, 0.40f), rootHalfChord: 0.045f, rootHalfThick: 0.012f,
            tipCenter: new Vector3(0.19f, 0.022f, 0.41f), tipHalfChord: 0.024f, tipHalfThick: 0.008f,
            flipSign: false);

        // Vertical fin
        AddTaperedBox(
            verts, normals, indices,
            new Vector3(0.0f, 0.02f, 0.40f), 0.014f, 0.014f,
            new Vector3(0.0f, 0.16f, 0.44f), 0.008f, 0.008f,
            verticalFin: true);

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts.ToArray();
        arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
        arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }

    private static void AddTaperedBox(
        List<Vector3> verts,
        List<Vector3> normals,
        List<int> indices,
        Vector3 aCenter, float aHalfX, float aHalfY,
        Vector3 bCenter, float bHalfX, float bHalfY,
        bool verticalFin = false)
    {
        Vector3 a0, a1, a2, a3, b0, b1, b2, b3;
        if (verticalFin)
        {
            a0 = aCenter + new Vector3(-aHalfX, 0.0f, -0.095f);
            a1 = aCenter + new Vector3(aHalfX, 0.0f, -0.095f);
            a2 = aCenter + new Vector3(aHalfX, 0.0f, 0.095f);
            a3 = aCenter + new Vector3(-aHalfX, 0.0f, 0.095f);

            b0 = bCenter + new Vector3(-bHalfX, 0.0f, -0.045f);
            b1 = bCenter + new Vector3(bHalfX, 0.0f, -0.045f);
            b2 = bCenter + new Vector3(bHalfX, 0.0f, 0.055f);
            b3 = bCenter + new Vector3(-bHalfX, 0.0f, 0.055f);
        }
        else
        {
            a0 = aCenter + new Vector3(-aHalfX, aHalfY, 0.0f);
            a1 = aCenter + new Vector3(aHalfX, aHalfY, 0.0f);
            a2 = aCenter + new Vector3(aHalfX, -aHalfY, 0.0f);
            a3 = aCenter + new Vector3(-aHalfX, -aHalfY, 0.0f);

            b0 = bCenter + new Vector3(-bHalfX, bHalfY, 0.0f);
            b1 = bCenter + new Vector3(bHalfX, bHalfY, 0.0f);
            b2 = bCenter + new Vector3(bHalfX, -bHalfY, 0.0f);
            b3 = bCenter + new Vector3(-bHalfX, -bHalfY, 0.0f);
        }

        AddQuad(verts, normals, indices, a0, b0, b1, a1);
        AddQuad(verts, normals, indices, a1, b1, b2, a2);
        AddQuad(verts, normals, indices, a2, b2, b3, a3);
        AddQuad(verts, normals, indices, a3, b3, b0, a0);
        AddQuad(verts, normals, indices, a0, a1, a2, a3);
        AddQuad(verts, normals, indices, b0, b3, b2, b1);
    }

    private static void AddWingHalf(
        List<Vector3> verts,
        List<Vector3> normals,
        List<int> indices,
        Vector3 rootCenter, float rootHalfChord, float rootHalfThick,
        Vector3 tipCenter, float tipHalfChord, float tipHalfThick,
        bool flipSign)
    {
        Vector3 rTopFore = rootCenter + new Vector3(0.0f, rootHalfThick, -rootHalfChord);
        Vector3 rTopAft = rootCenter + new Vector3(0.0f, rootHalfThick, rootHalfChord);
        Vector3 rBotAft = rootCenter + new Vector3(0.0f, -rootHalfThick, rootHalfChord);
        Vector3 rBotFore = rootCenter + new Vector3(0.0f, -rootHalfThick, -rootHalfChord);

        Vector3 tTopFore = tipCenter + new Vector3(0.0f, tipHalfThick, -tipHalfChord);
        Vector3 tTopAft = tipCenter + new Vector3(0.0f, tipHalfThick, tipHalfChord);
        Vector3 tBotAft = tipCenter + new Vector3(0.0f, -tipHalfThick, tipHalfChord);
        Vector3 tBotFore = tipCenter + new Vector3(0.0f, -tipHalfThick, -tipHalfChord);

        if (flipSign)
        {
            // Tip is -X: ensure outward normals point +Y/-Y/-Z/+Z/-X
            AddQuad(verts, normals, indices, tTopFore, tTopAft, rTopAft, rTopFore); // top (+Y)
            AddQuad(verts, normals, indices, tBotAft, tBotFore, rBotFore, rBotAft); // bottom (-Y)
            AddQuad(verts, normals, indices, tBotFore, tTopFore, rTopFore, rBotFore); // leading edge (-Z)
            AddQuad(verts, normals, indices, tTopAft, tBotAft, rBotAft, rTopAft); // trailing edge (+Z)
            AddQuad(verts, normals, indices, tTopAft, tTopFore, tBotFore, tBotAft); // wingtip (-X)
        }
        else
        {
            AddQuad(verts, normals, indices, rTopFore, rTopAft, tTopAft, tTopFore); // top (+Y)
            AddQuad(verts, normals, indices, rBotAft, rBotFore, tBotFore, tBotAft); // bottom (-Y)
            AddQuad(verts, normals, indices, rBotFore, rTopFore, tTopFore, tBotFore); // leading edge (-Z)
            AddQuad(verts, normals, indices, rTopAft, rBotAft, tBotAft, tTopAft); // trailing edge (+Z)
            AddQuad(verts, normals, indices, tTopFore, tTopAft, tBotAft, tBotFore); // wingtip (+X)
        }
    }

    private static void AddQuad(
        List<Vector3> verts,
        List<Vector3> normals,
        List<int> indices,
        Vector3 v0,
        Vector3 v1,
        Vector3 v2,
        Vector3 v3)
    {
        Vector3 n = (v1 - v0).Cross(v3 - v0);
        float lenSq = n.LengthSquared();
        n = lenSq > 1e-10f ? n / MathF.Sqrt(lenSq) : Vector3.Up;

        int b = verts.Count;
        verts.Add(v0);
        verts.Add(v1);
        verts.Add(v2);
        verts.Add(v3);
        normals.Add(n);
        normals.Add(n);
        normals.Add(n);
        normals.Add(n);
        indices.Add(b + 0);
        indices.Add(b + 1);
        indices.Add(b + 2);
        indices.Add(b + 0);
        indices.Add(b + 2);
        indices.Add(b + 3);
    }
}
