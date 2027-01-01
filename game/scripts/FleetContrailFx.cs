using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Scene-level batched GPU renderer for aircraft wingtip vortices and Schmidt-Appleman
/// exhaust contrails across all 26 aircraft types (single-, twin-, tri-, and four-engine
/// piston and turbojet aircraft, player + AI).
///
/// <para>Uses GPU-aged history segments (<c>fleet_condensation.gdshader</c>): each emitted
/// segment is uploaded once to a circular <see cref="MultiMesh"/> ring and aged/tapered in
/// the vertex shader via <c>sim_time</c>, while only active live tips (1 per emitting
/// engine/wingtip) update per frame via a compact bulk buffer. Handles 36+ four-engine
/// bomber formations within a &lt;0.1 ms CPU/GPU budget and 0 draw calls when inactive.</para>
/// </summary>
public sealed partial class FleetContrailFx : Node3D
{
    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SimTimeParam = "sim_time";
    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-120_000.0f, -120_000.0f, -120_000.0f),
        new Vector3(240_000.0f, 240_000.0f, 240_000.0f));

    private const float VortexLifetimeSec = 1.25f;
    private const float VortexSampleIntervalSec = 0.036f;
    private const float ContrailLifetimeSec = 8.0f;
    private const float ContrailSampleIntervalSec = 0.60f;
    private const float ModelEvalIntervalSec = 0.065f;
    private const float ContrailBaseStartWidth = 0.55f;
    private const float ContrailBaseEndWidth = 5.20f;
    private const float VortexBaseStartWidth = 0.055f;
    private const float VortexBaseEndWidth = 0.36f;

    private const int MaxLiveTips = 192;
    private const int MaxHistorySegments = 2_560;
    private const int FloatsPerInstance = 20; // 12 Transform3D + 4 Color + 4 CustomData

    private struct HistorySlotMeta
    {
        public Vec3 SimPosA;
        public Vec3 SimPosB;
        public float SpawnTimeA;
        public float DtAtoB;
        public float Kind;
        public float StartWidth;
        public float EndWidth;
        public float InvLifetime;
        public float Intensity;
        public bool Valid;
    }

    private sealed class TrailStream
    {
        public bool HasPrev;
        public Vector3 PrevRenderPos;
        public Vec3 PrevSimPos;
        public float PrevSpawnTime;
        public float SampleAccum;
        public readonly float StaggerOffset;

        public TrailStream(float staggerOffset)
        {
            StaggerOffset = staggerOffset;
        }

        public void Reset()
        {
            HasPrev = false;
            SampleAccum = 0.0f;
        }
    }

    private sealed class AircraftTrack
    {
        public required AircraftVisual Visual;
        public required FleetEmitterAnchorsBody AnchorsBody;
        public required Vector3 WingtipLeftLocal;
        public required Vector3 WingtipRightLocal;
        public required Vector3[] EngineExhaustsLocal;
        public required int EngineCount;
        public required float WidthScale;
        public required TrailStream VortexLeft;
        public required TrailStream VortexRight;
        public required TrailStream[] Contrails;
        public float EvalAccum;
        public bool HasEvaluated;
        public float CachedVortexIntensity;
        public float CachedEngine0;
        public float CachedEngine1;
        public float CachedEngine2;
        public float CachedEngine3;
        public bool SeenThisFrame;
        public bool HasAnyActive;
    }

    private MultiMeshInstance3D _liveTipNode = null!;
    private MultiMesh _liveTipMm = null!;
    private Rid _liveTipMmRid;
    private int _lastLiveTipVisible = -1;
    private MultiMeshInstance3D _historyNode = null!;
    private MultiMesh _historyMm = null!;
    private Rid _historyMmRid;
    private int _lastHistoryVisible = -1;
    private bool _historyDirty;
    private ShaderMaterial _ribbonMat = null!;

    private readonly float[] _liveTipBuffer = new float[MaxLiveTips * FloatsPerInstance];
    private readonly float[] _historyBuffer = new float[MaxHistorySegments * FloatsPerInstance];
    private readonly HistorySlotMeta[] _historyMeta = new HistorySlotMeta[MaxHistorySegments];

    private readonly List<AircraftTrack> _tracks = new(64);
    private readonly Dictionary<AircraftVisual, int> _trackIndexByVisual = new(64);

    private bool _built;
    private bool _hasOrigin;
    private long _lastOriginEpoch;
    private double _prevOriginEast;
    private double _prevOriginNorth;

    private bool _hasHistoryAnchor;
    private double _historyAnchorEast;
    private double _historyAnchorNorth;

    private double _simTime;
    private float _frameDt;
    private double _frameRelHumidity = 0.52;
    private double? _frameAmbientTempK;
    private double _frameSurfaceTempOffsetC;

    private int _liveTipCount;
    private int _historyCursor;
    private int _historyVisibleCount;
    private double _maxHistoryExpireTime;

    private Vector3 _lastSunDir = new(0.4f, 0.7f, 0.5f);
    private double _perfAccumBuildMs;
    private double _perfAccumUploadMs;
    private int _perfSamples;

    /// <summary>Master enable flag (set false by <c>--no-contrails</c>).</summary>
    public bool Enabled { get; set; } = true;

    /// <summary>Total active live-tip + history segments (for telemetry/tests).</summary>
    public int ActiveRibbonSegments { get; private set; }

    /// <summary>Converts simulation body coordinates (+X fwd, +Y right, +Z down) to Godot local (+X right, +Y up, -Z fwd).</summary>
    public static Vector3 BodyToGodotLocal(Vec3 body) =>
        new((float)body.Y, (float)-body.Z, (float)-body.X);

    public void Build()
    {
        if (_built)
        {
            return;
        }

        _built = true;
        Name = "FleetContrailFx";
        TopLevel = true;
        GlobalTransform = Transform3D.Identity;

        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/fleet_condensation.gdshader");
        _ribbonMat = new ShaderMaterial
        {
            Shader = shader,
            RenderPriority = 1,
        };
        _ribbonMat.SetShaderParameter(SunDirParam, _lastSunDir);
        _ribbonMat.SetShaderParameter(SimTimeParam, 0.0f);

        ArrayMesh ribbonMesh = BuildCrossedRibbonSegmentMesh();

        _liveTipMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxLiveTips,
            VisibleInstanceCount = 0,
            Mesh = ribbonMesh,
        };
        _liveTipMmRid = _liveTipMm.GetRid();
        _lastLiveTipVisible = 0;
        _liveTipNode = new MultiMeshInstance3D
        {
            Name = "FleetContrailsLiveTips",
            Multimesh = _liveTipMm,
            MaterialOverride = _ribbonMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = WorldFxBounds,
            ExtraCullMargin = 16_384.0f,
            Visible = false,
        };
        AddChild(_liveTipNode);

        _historyMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxHistorySegments,
            VisibleInstanceCount = 0,
            Mesh = ribbonMesh,
        };
        _historyMmRid = _historyMm.GetRid();
        _lastHistoryVisible = 0;
        _historyNode = new MultiMeshInstance3D
        {
            Name = "FleetContrailsHistory",
            Multimesh = _historyMm,
            MaterialOverride = _ribbonMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = WorldFxBounds,
            ExtraCullMargin = 16_384.0f,
            Visible = false,
        };
        AddChild(_historyNode);
    }

    public void ResetState()
    {
        _tracks.Clear();
        _trackIndexByVisual.Clear();
        Array.Clear(_historyMeta);
        _hasOrigin = false;
        _hasHistoryAnchor = false;
        _simTime = 0.0;
        _liveTipCount = 0;
        _historyCursor = 0;
        _historyVisibleCount = 0;
        _maxHistoryExpireTime = 0.0;
        ActiveRibbonSegments = 0;
        _historyDirty = false;
        if (_built)
        {
            MultiMeshBulkUpload.Commit(_liveTipMmRid, _liveTipNode, _liveTipBuffer, 0, ref _lastLiveTipVisible);
            if (_lastHistoryVisible != 0)
            {
                RenderingServer.MultimeshSetVisibleInstances(_historyMmRid, 0);
                _lastHistoryVisible = 0;
            }
            _historyNode.Position = Vector3.Zero;
            _historyNode.Visible = false;
        }
    }

    public void BeginFrame(
        double delta,
        RenderOrigin origin,
        double relativeHumidity,
        double? ambientTemperatureK = null,
        double surfaceTemperatureOffsetC = 0.0,
        DirectionalLight3D? sun = null)
    {
        if (!_built)
        {
            return;
        }

        _liveTipCount = 0;
        if (!Enabled || delta <= 0.0 || !double.IsFinite(delta))
        {
            ActiveRibbonSegments = 0;
            MultiMeshBulkUpload.Commit(_liveTipMmRid, _liveTipNode, _liveTipBuffer, 0, ref _lastLiveTipVisible);
            if (_lastHistoryVisible != 0)
            {
                RenderingServer.MultimeshSetVisibleInstances(_historyMmRid, 0);
                _lastHistoryVisible = 0;
            }
            _historyNode.Visible = false;
            return;
        }

        long t0 = PerfTrace.Enabled ? Stopwatch.GetTimestamp() : 0;

        _frameDt = (float)Math.Min(delta, 0.1);
        _simTime += _frameDt;
        _frameRelHumidity = Math.Clamp(relativeHumidity, 0.0, 1.0);
        _frameAmbientTempK = ambientTemperatureK;
        _frameSurfaceTempOffsetC = surfaceTemperatureOffsetC;

        if (!_hasHistoryAnchor)
        {
            _hasHistoryAnchor = true;
            _historyAnchorEast = origin.East;
            _historyAnchorNorth = origin.North;
            _historyNode.Position = Vector3.Zero;
        }

        if (sun is not null)
        {
            Vector3 sunDir = sun.GlobalTransform.Basis.Z.Normalized();
            if (sunDir.DistanceSquaredTo(_lastSunDir) > 1e-6f)
            {
                _lastSunDir = sunDir;
                _ribbonMat.SetShaderParameter(SunDirParam, sunDir);
            }
        }

        SyncRenderOrigin(origin);

        for (int i = 0; i < _tracks.Count; i++)
        {
            _tracks[i].SeenThisFrame = false;
        }
        if (PerfTrace.Enabled)
        {
            _perfAccumBuildMs += (Stopwatch.GetTimestamp() - t0) * 1000.0 / Stopwatch.Frequency;
        }
    }

    public void UpdateAircraft(
        AircraftSimulator sim,
        AircraftVisual visual,
        RenderOrigin origin,
        Transform3D? precomputedTransform = null)
    {
        if (!_built || !Enabled || _frameDt <= 0.0f)
        {
            return;
        }

        long t0 = PerfTrace.Enabled ? Stopwatch.GetTimestamp() : 0;

        if (visual.HandlesOwnCondensation)
        {
            return;
        }

        AircraftTrack? track = GetOrCreateTrack(visual, sim.Definition);
        if (track is null)
        {
            return;
        }

        track.SeenThisFrame = true;

        bool alive = visual.Visible && !sim.Crashed && !sim.Destroyed;
        if (!alive)
        {
            if (track.HasAnyActive)
            {
                track.VortexLeft.Reset();
                track.VortexRight.Reset();
                for (int e = 0; e < track.EngineCount; e++) track.Contrails[e].Reset();
                track.HasAnyActive = false;
            }
            return;
        }

        int engineCount = track.EngineCount;
        track.EvalAccum += _frameDt;
        if (!track.HasEvaluated || track.EvalAccum >= ModelEvalIntervalSec)
        {
            track.HasEvaluated = true;
            track.EvalAccum = 0.0f;

            Span<double> rpms = stackalloc double[4];
            Span<double> powers = stackalloc double[4];
            Span<bool> inactive = stackalloc bool[4];
            for (int i = 0; i < engineCount; i++)
            {
                rpms[i] = sim.EngineRpmAt(i);
                powers[i] = sim.EnginePowerWattsAt(i);
                inactive[i] = sim.EngineFailedAt(i) || sim.EngineFeatheredAt(i) || sim.EngineFlamedOutAt(i);
            }

            Quat qEval = sim.State.Orientation;
            Vec3 right = qEval.Rotate(Vec3.UnitY);
            Vec3 up = -qEval.Rotate(Vec3.UnitZ);
            double bankRad = DeterministicMath.Atan2(right.Z, up.Z);
            double tempK = FleetContrailModel.ResolveAmbientTemperatureK(
                sim.State.AltitudeMeters, _frameAmbientTempK, _frameSurfaceTempOffsetC);

            var input = new FleetCondensationInput(
                AltitudeMeters: sim.State.AltitudeMeters,
                SpeedMs: sim.Telemetry.SpeedMs,
                LoadFactorG: sim.Telemetry.LoadFactorG,
                DynamicPressurePa: sim.Telemetry.DynamicPressurePa,
                MassKg: sim.State.MassKg,
                BankAngleRad: bankRad,
                OnGround: sim.Telemetry.OnGround,
                RelativeHumidity: _frameRelHumidity,
                AmbientTemperatureK: tempK);

            FleetContrailState state = FleetContrailModel.Evaluate(
                sim.Definition, in input, rpms[..engineCount], powers[..engineCount], inactive[..engineCount]);

            track.CachedVortexIntensity = (float)state.WingtipVortexIntensity;
            track.CachedEngine0 = (float)state.Engine0;
            track.CachedEngine1 = (float)state.Engine1;
            track.CachedEngine2 = (float)state.Engine2;
            track.CachedEngine3 = (float)state.Engine3;
        }

        float vortexIntensity = track.CachedVortexIntensity;
        float maxContrail = MathF.Max(
            MathF.Max(track.CachedEngine0, track.CachedEngine1),
            MathF.Max(track.CachedEngine2, track.CachedEngine3));
        if (!track.HasAnyActive && vortexIntensity <= 0.005f && maxContrail <= 0.005f)
        {
            if (PerfTrace.Enabled)
            {
                _perfAccumBuildMs += (Stopwatch.GetTimestamp() - t0) * 1000.0 / Stopwatch.Frequency;
            }
            return;
        }

        Quat q = sim.State.Orientation;
        Transform3D xform = precomputedTransform ?? visual.GlobalTransform;
        bool anyActive = false;

        if (vortexIntensity > 0.005f)
        {
            float vStart = VortexBaseStartWidth * track.WidthScale;
            float vEnd = VortexBaseEndWidth * track.WidthScale;
            StepStream(
                track.VortexLeft, vortexIntensity, VortexLifetimeSec, VortexSampleIntervalSec,
                kind: 0.0f, vStart, vEnd, xform, track.WingtipLeftLocal,
                sim.State.Position, q, track.AnchorsBody.LeftWingtip, origin);
            StepStream(
                track.VortexRight, vortexIntensity, VortexLifetimeSec, VortexSampleIntervalSec,
                kind: 0.0f, vStart, vEnd, xform, track.WingtipRightLocal,
                sim.State.Position, q, track.AnchorsBody.RightWingtip, origin);
            anyActive = true;
        }
        else
        {
            track.VortexLeft.Reset();
            track.VortexRight.Reset();
        }

        float cStart = ContrailBaseStartWidth * track.WidthScale;
        float cEnd = ContrailBaseEndWidth * track.WidthScale;
        for (int e = 0; e < engineCount; e++)
        {
            float eIntensity = e switch
            {
                0 => track.CachedEngine0,
                1 => track.CachedEngine1,
                2 => track.CachedEngine2,
                _ => track.CachedEngine3,
            };
            TrailStream stream = track.Contrails[e];
            if (eIntensity > 0.005f)
            {
                StepStream(
                    stream, eIntensity, ContrailLifetimeSec, ContrailSampleIntervalSec,
                    kind: 1.0f, cStart, cEnd, xform, track.EngineExhaustsLocal[e],
                    sim.State.Position, q, track.AnchorsBody.GetEngineExhaust(e), origin);
                anyActive = true;
            }
            else
            {
                stream.Reset();
            }
        }

        track.HasAnyActive = anyActive;
        if (PerfTrace.Enabled)
        {
            _perfAccumBuildMs += (Stopwatch.GetTimestamp() - t0) * 1000.0 / Stopwatch.Frequency;
        }
    }

    public void UpdateRemoteAircraft(
        AircraftDefinition definition,
        Vec3 positionEnu,
        Quat orientation,
        double speedMs,
        double rpm,
        bool onGround,
        AircraftVisual visual,
        RenderOrigin origin)
    {
        if (!_built || !Enabled || _frameDt <= 0.0f || visual.HandlesOwnCondensation)
        {
            return;
        }

        long t0 = PerfTrace.Enabled ? Stopwatch.GetTimestamp() : 0;

        AircraftTrack? track = GetOrCreateTrack(visual, definition);
        if (track is null)
        {
            return;
        }

        track.SeenThisFrame = true;
        if (!visual.Visible)
        {
            if (track.HasAnyActive)
            {
                for (int e = 0; e < track.EngineCount; e++) track.Contrails[e].Reset();
                track.HasAnyActive = false;
            }
            return;
        }

        int engineCount = track.EngineCount;
        Span<double> rpms = stackalloc double[4];
        Span<double> powers = stackalloc double[4];
        Span<bool> inactive = stackalloc bool[4];
        double estPower = rpm > 500.0 ? 600_000.0 : 0.0;
        for (int i = 0; i < engineCount; i++)
        {
            rpms[i] = rpm;
            powers[i] = estPower;
            inactive[i] = false;
        }

        double tempK = FleetContrailModel.ResolveAmbientTemperatureK(
            positionEnu.Z, _frameAmbientTempK, _frameSurfaceTempOffsetC);
        var input = new FleetCondensationInput(
            AltitudeMeters: positionEnu.Z,
            SpeedMs: speedMs,
            LoadFactorG: 1.0,
            DynamicPressurePa: 0.0,
            MassKg: definition.MassKg,
            BankAngleRad: 0.0,
            OnGround: onGround,
            RelativeHumidity: _frameRelHumidity,
            AmbientTemperatureK: tempK);

        FleetContrailState state = FleetContrailModel.Evaluate(
            definition, in input, rpms[..engineCount], powers[..engineCount], inactive[..engineCount]);

        if (!track.HasAnyActive && state.MaxContrailIntensity <= 0.005)
        {
            return;
        }

        Transform3D xform = visual.GlobalTransform;
        bool anyActive = false;
        float cStart = ContrailBaseStartWidth * track.WidthScale;
        float cEnd = ContrailBaseEndWidth * track.WidthScale;
        for (int e = 0; e < engineCount; e++)
        {
            float eIntensity = (float)state.GetEngineIntensity(e);
            TrailStream stream = track.Contrails[e];
            if (eIntensity > 0.005f)
            {
                StepStream(
                    stream, eIntensity, ContrailLifetimeSec, ContrailSampleIntervalSec,
                    kind: 1.0f, cStart, cEnd, xform, track.EngineExhaustsLocal[e],
                    positionEnu, orientation, track.AnchorsBody.GetEngineExhaust(e), origin);
                anyActive = true;
            }
            else
            {
                stream.Reset();
            }
        }

        track.HasAnyActive = anyActive;
        if (PerfTrace.Enabled)
        {
            _perfAccumBuildMs += (Stopwatch.GetTimestamp() - t0) * 1000.0 / Stopwatch.Frequency;
        }
    }

    public void EndFrame()
    {
        if (!_built || !Enabled || _frameDt <= 0.0f)
        {
            return;
        }

        for (int i = _tracks.Count - 1; i >= 0; i--)
        {
            AircraftTrack track = _tracks[i];
            if (track.SeenThisFrame)
            {
                continue;
            }

            if (!GodotObject.IsInstanceValid(track.Visual))
            {
                RemoveTrackAt(i);
            }
            else if (track.HasAnyActive)
            {
                track.VortexLeft.Reset();
                track.VortexRight.Reset();
                for (int e = 0; e < track.EngineCount; e++) track.Contrails[e].Reset();
                track.HasAnyActive = false;
            }
        }

        bool historyAlive = _historyVisibleCount > 0 && _simTime <= _maxHistoryExpireTime;
        if (!historyAlive && _historyVisibleCount > 0)
        {
            _historyVisibleCount = 0;
            _historyCursor = 0;
            _hasHistoryAnchor = false;
            _historyDirty = false;
            if (_lastHistoryVisible != 0)
            {
                RenderingServer.MultimeshSetVisibleInstances(_historyMmRid, 0);
                _lastHistoryVisible = 0;
            }
            _historyNode.Visible = false;
        }

        ActiveRibbonSegments = _liveTipCount + _historyVisibleCount;
        if (_liveTipCount == 0 && !historyAlive)
        {
            MultiMeshBulkUpload.Commit(_liveTipMmRid, _liveTipNode, _liveTipBuffer, 0, ref _lastLiveTipVisible);
            return;
        }

        long uploadStart = PerfTrace.Enabled ? Stopwatch.GetTimestamp() : 0;

        _ribbonMat.SetShaderParameter(SimTimeParam, (float)_simTime);
        MultiMeshBulkUpload.Commit(_liveTipMmRid, _liveTipNode, _liveTipBuffer, _liveTipCount, ref _lastLiveTipVisible);

        if (historyAlive)
        {
            if (_historyDirty)
            {
                RenderingServer.MultimeshSetBuffer(_historyMmRid, _historyBuffer);
                _historyDirty = false;
            }
            if (_historyVisibleCount != _lastHistoryVisible)
            {
                RenderingServer.MultimeshSetVisibleInstances(_historyMmRid, _historyVisibleCount);
                _lastHistoryVisible = _historyVisibleCount;
            }
            if (!_historyNode.Visible)
            {
                _historyNode.Visible = true;
            }
        }

        if (PerfTrace.Enabled)
        {
            long now = Stopwatch.GetTimestamp();
            _perfAccumUploadMs += (now - uploadStart) * 1000.0 / Stopwatch.Frequency;
            _perfSamples++;
            if (_perfSamples >= 60)
            {
                GD.Print($"[contrail-perf] tips={_liveTipCount} hist={_historyVisibleCount} "
                    + $"selfCpuMs={_perfAccumBuildMs / _perfSamples:F3} uploadMs={_perfAccumUploadMs / _perfSamples:F3}");
                _perfAccumBuildMs = 0.0;
                _perfAccumUploadMs = 0.0;
                _perfSamples = 0;
            }
        }
    }

    private void StepStream(
        TrailStream stream,
        float intensity,
        float lifetimeSec,
        float sampleIntervalSec,
        float kind,
        float startWidth,
        float endWidth,
        Transform3D aircraftXform,
        Vector3 localAnchor,
        Vec3 aircraftPosEnu,
        Quat aircraftOrient,
        Vec3 bodyAnchor,
        RenderOrigin origin)
    {
        Vector3 livePos = aircraftXform * localAnchor;
        float nowSec = (float)_simTime;

        if (!stream.HasPrev)
        {
            stream.HasPrev = true;
            stream.PrevRenderPos = livePos;
            stream.PrevSimPos = aircraftPosEnu + aircraftOrient.Rotate(bodyAnchor);
            stream.PrevSpawnTime = nowSec;
            stream.SampleAccum = stream.StaggerOffset * sampleIntervalSec;
            return;
        }

        stream.SampleAccum += _frameDt;
        if (stream.SampleAccum >= sampleIntervalSec)
        {
            stream.SampleAccum -= sampleIntervalSec;
            if (stream.SampleAccum >= sampleIntervalSec)
            {
                stream.SampleAccum = 0.0f;
            }

            Vec3 curSimPos = aircraftPosEnu + aircraftOrient.Rotate(bodyAnchor);
            EmitHistorySegment(
                livePos,
                stream.PrevRenderPos,
                curSimPos,
                stream.PrevSimPos,
                nowSec,
                nowSec - stream.PrevSpawnTime,
                kind,
                startWidth,
                endWidth,
                lifetimeSec,
                intensity,
                origin);

            stream.PrevRenderPos = livePos;
            stream.PrevSimPos = curSimPos;
            stream.PrevSpawnTime = nowSec;
        }

        // Write live tip connecting current aircraft anchor to most recent history anchor.
        if (_liveTipCount < MaxLiveTips)
        {
            Vector3 d = stream.PrevRenderPos - livePos;
            float lenSq = d.LengthSquared();
            if (lenSq >= 0.0016f && lenSq <= 40_000.0f)
            {
                float len = MathF.Sqrt(lenSq);
                Vector3 zDir = d / len;
                Vector3 x = aircraftXform.Basis.X;
                Vector3 y = zDir.Cross(x);
                WriteLiveTipToBuffer(
                    0.5f * (livePos + stream.PrevRenderPos),
                    x,
                    y,
                    zDir * len,
                    startWidth,
                    endWidth,
                    1.0f / lifetimeSec,
                    nowSec,
                    kind,
                    MathF.Max(0.0f, nowSec - stream.PrevSpawnTime),
                    intensity);
            }
        }
    }

    private void EmitHistorySegment(
        Vector3 posA,
        Vector3 posB,
        Vec3 simPosA,
        Vec3 simPosB,
        float spawnTimeA,
        float dtAtoB,
        float kind,
        float startWidth,
        float endWidth,
        float lifetimeSec,
        float intensity,
        RenderOrigin origin)
    {
        Vector3 d = posB - posA;
        float lenSq = d.LengthSquared();
        if (lenSq < 0.0025f || lenSq > 40_000.0f)
        {
            return;
        }

        // In flat mode, store positions relative to _historyAnchor so RenderOrigin shifts only
        // translate _historyNode.Position in O(1). In globe mode, store current render pos
        // and reproject from SimPos only on 4 km tangent-frame rebase.
        Vector3 anchorOffset = origin.Globe is null
            ? new Vector3((float)(origin.East - _historyAnchorEast), 0.0f, (float)(_historyAnchorNorth - origin.North))
            : Vector3.Zero;

        float len = MathF.Sqrt(lenSq);
        Vector3 zDir = d / len;
        Basis basis = BuildRibbonBasis(zDir, len);
        Vector3 center = 0.5f * (posA + posB) + anchorOffset;
        float invLife = 1.0f / lifetimeSec;

        int slot = _historyCursor;
        _historyCursor = (_historyCursor + 1) % MaxHistorySegments;
        if (_historyVisibleCount < MaxHistorySegments)
        {
            _historyVisibleCount++;
        }

        MultiMeshBulkUpload.WriteTransformColorCustom(
            _historyBuffer,
            slot,
            new Transform3D(basis, center),
            new Color(startWidth, endWidth, invLife, 1.0f),
            new Color(spawnTimeA, kind, dtAtoB, intensity));
        _historyDirty = true;

        _historyMeta[slot] = new HistorySlotMeta
        {
            SimPosA = simPosA,
            SimPosB = simPosB,
            SpawnTimeA = spawnTimeA,
            DtAtoB = dtAtoB,
            Kind = kind,
            StartWidth = startWidth,
            EndWidth = endWidth,
            InvLifetime = invLife,
            Intensity = intensity,
            Valid = true,
        };

        double expireAt = _simTime + lifetimeSec;
        if (expireAt > _maxHistoryExpireTime)
        {
            _maxHistoryExpireTime = expireAt;
        }
    }

    private void WriteLiveTipToBuffer(
        Vector3 center,
        Vector3 bx,
        Vector3 by,
        Vector3 bz,
        float startWidth,
        float endWidth,
        float invLifetime,
        float spawnTimeA,
        float kind,
        float dtAtoB,
        float intensity)
    {
        int o = _liveTipCount * FloatsPerInstance;
        _liveTipBuffer[o + 0] = bx.X; _liveTipBuffer[o + 1] = by.X; _liveTipBuffer[o + 2] = bz.X; _liveTipBuffer[o + 3] = center.X;
        _liveTipBuffer[o + 4] = bx.Y; _liveTipBuffer[o + 5] = by.Y; _liveTipBuffer[o + 6] = bz.Y; _liveTipBuffer[o + 7] = center.Y;
        _liveTipBuffer[o + 8] = bx.Z; _liveTipBuffer[o + 9] = by.Z; _liveTipBuffer[o + 10] = bz.Z; _liveTipBuffer[o + 11] = center.Z;
        _liveTipBuffer[o + 12] = startWidth;
        _liveTipBuffer[o + 13] = endWidth;
        _liveTipBuffer[o + 14] = invLifetime;
        _liveTipBuffer[o + 15] = 1.0f;
        _liveTipBuffer[o + 16] = spawnTimeA;
        _liveTipBuffer[o + 17] = kind;
        _liveTipBuffer[o + 18] = dtAtoB;
        _liveTipBuffer[o + 19] = intensity;
        _liveTipCount++;
    }

    private static Basis BuildRibbonBasis(Vector3 zDir, float len)
    {
        Vector3 helper = MathF.Abs(zDir.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = zDir.Cross(helper).Normalized();
        Vector3 y = zDir.Cross(x);
        return new Basis(x, y, zDir * len);
    }

    private void SyncRenderOrigin(RenderOrigin origin)
    {
        if (!_hasOrigin)
        {
            _hasOrigin = true;
            _lastOriginEpoch = origin.Epoch;
            _prevOriginEast = origin.East;
            _prevOriginNorth = origin.North;
            return;
        }

        if (origin.Epoch == _lastOriginEpoch)
        {
            return;
        }

        if (origin.Globe is null)
        {
            Vector3 shift = new(
                (float)(_prevOriginEast - origin.East),
                0.0f,
                (float)(origin.North - _prevOriginNorth));
            for (int i = 0; i < _tracks.Count; i++)
            {
                ShiftTrackPrev(_tracks[i], shift);
            }
            _historyNode.Position = new Vector3(
                (float)(_historyAnchorEast - origin.East),
                0.0f,
                (float)(origin.North - _historyAnchorNorth));
        }
        else
        {
            for (int i = 0; i < _tracks.Count; i++)
            {
                ReprojectTrackPrevGlobe(_tracks[i], origin);
            }
            _historyNode.Position = Vector3.Zero;
            float nowSec = (float)_simTime;
            for (int slot = 0; slot < _historyVisibleCount; slot++)
            {
                HistorySlotMeta meta = _historyMeta[slot];
                if (!meta.Valid || (nowSec - meta.SpawnTimeA) * meta.InvLifetime >= 1.0f)
                {
                    continue;
                }
                Vector3 posA = SimBridge.ToGodot(meta.SimPosA, origin);
                Vector3 posB = SimBridge.ToGodot(meta.SimPosB, origin);
                Vector3 d = posB - posA;
                float lenSq = d.LengthSquared();
                if (lenSq < 0.0025f) continue;
                float len = MathF.Sqrt(lenSq);
                Basis basis = BuildRibbonBasis(d / len, len);
                MultiMeshBulkUpload.WriteTransformColorCustom(
                    _historyBuffer,
                    slot,
                    new Transform3D(basis, 0.5f * (posA + posB)),
                    new Color(meta.StartWidth, meta.EndWidth, meta.InvLifetime, 1.0f),
                    new Color(meta.SpawnTimeA, meta.Kind, meta.DtAtoB, meta.Intensity));
                _historyDirty = true;
            }
        }

        _lastOriginEpoch = origin.Epoch;
        _prevOriginEast = origin.East;
        _prevOriginNorth = origin.North;
    }

    private static void ShiftTrackPrev(AircraftTrack track, Vector3 shift)
    {
        if (track.VortexLeft.HasPrev) track.VortexLeft.PrevRenderPos += shift;
        if (track.VortexRight.HasPrev) track.VortexRight.PrevRenderPos += shift;
        for (int e = 0; e < track.EngineCount; e++)
        {
            if (track.Contrails[e].HasPrev) track.Contrails[e].PrevRenderPos += shift;
        }
    }

    private static void ReprojectTrackPrevGlobe(AircraftTrack track, RenderOrigin origin)
    {
        if (track.VortexLeft.HasPrev) track.VortexLeft.PrevRenderPos = SimBridge.ToGodot(track.VortexLeft.PrevSimPos, origin);
        if (track.VortexRight.HasPrev) track.VortexRight.PrevRenderPos = SimBridge.ToGodot(track.VortexRight.PrevSimPos, origin);
        for (int e = 0; e < track.EngineCount; e++)
        {
            if (track.Contrails[e].HasPrev) track.Contrails[e].PrevRenderPos = SimBridge.ToGodot(track.Contrails[e].PrevSimPos, origin);
        }
    }

    private AircraftTrack? GetOrCreateTrack(AircraftVisual visual, AircraftDefinition definition)
    {
        if (_trackIndexByVisual.TryGetValue(visual, out int idx))
        {
            return _tracks[idx];
        }

        int trackIdx = _tracks.Count;
        FleetEmitterAnchorsBody anchors = FleetContrailModel.ComputeEmitterAnchorsBody(definition);
        int engineCount = Math.Clamp(anchors.EngineCount, 1, 4);
        var exhaustsLocal = new Vector3[engineCount];
        var contrails = new TrailStream[engineCount];
        for (int i = 0; i < engineCount; i++)
        {
            exhaustsLocal[i] = BodyToGodotLocal(anchors.GetEngineExhaust(i));
            float stagger = ((trackIdx * 4 + i) * 0.137f) % 1.0f;
            contrails[i] = new TrailStream(stagger);
        }

        var track = new AircraftTrack
        {
            Visual = visual,
            AnchorsBody = anchors,
            WingtipLeftLocal = BodyToGodotLocal(anchors.LeftWingtip),
            WingtipRightLocal = BodyToGodotLocal(anchors.RightWingtip),
            EngineExhaustsLocal = exhaustsLocal,
            EngineCount = engineCount,
            WidthScale = (float)FleetContrailModel.ComputeContrailWidthScale(definition),
            VortexLeft = new TrailStream(((trackIdx * 2) * 0.193f) % 1.0f),
            VortexRight = new TrailStream(((trackIdx * 2 + 1) * 0.193f) % 1.0f),
            Contrails = contrails,
            EvalAccum = ((trackIdx * 0.017f) % ModelEvalIntervalSec),
        };
        _trackIndexByVisual[visual] = trackIdx;
        _tracks.Add(track);
        return track;
    }

    private void RemoveTrackAt(int index)
    {
        int last = _tracks.Count - 1;
        AircraftTrack removed = _tracks[index];
        _trackIndexByVisual.Remove(removed.Visual);
        if (index < last)
        {
            AircraftTrack moved = _tracks[last];
            _tracks[index] = moved;
            _trackIndexByVisual[moved.Visual] = index;
        }
        _tracks.RemoveAt(last);
    }

    private static ArrayMesh BuildCrossedRibbonSegmentMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color white = Colors.White;
        EmitQuad(
            st,
            new Vector3(-0.5f, 0.0f, -0.5f),
            new Vector3(0.5f, 0.0f, -0.5f),
            new Vector3(0.5f, 0.0f, 0.5f),
            new Vector3(-0.5f, 0.0f, 0.5f),
            Vector3.Up,
            white);
        return st.Commit();
    }

    private static void EmitQuad(
        SurfaceTool st, Vector3 v0, Vector3 v1, Vector3 v2, Vector3 v3,
        Vector3 normal, Color col)
    {
        Vector2 uv0 = new(0.0f, 0.0f);
        Vector2 uv1 = new(0.0f, 1.0f);
        Vector2 uv2 = new(1.0f, 1.0f);
        Vector2 uv3 = new(1.0f, 0.0f);

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(normal);
            st.SetColor(col);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Emit(v0, uv0);
        Emit(v1, uv1);
        Emit(v2, uv2);
        Emit(v0, uv0);
        Emit(v2, uv2);
        Emit(v3, uv3);
    }
}
