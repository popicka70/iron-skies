using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Unified, pooled, zero-allocation GPU-instanced collapse proxy and dust-curtain manager
/// for buildings, landmarks, bridges, and dams (Spec 0088 Phase 3 / ADR-0042).
/// Uses <c>&lt;= 2</c> <see cref="MultiMeshInstance3D"/> draw calls (<c>structure_collapse.gdshader</c>
/// + <c>smoke_plume.gdshader</c>), <c>0</c> <see cref="RigidBody3D"/> nodes, and <c>Visible = false</c>
/// when idle (<c>0.00 ms</c> GPU / <c>0 B/frame</c> CPU). Driven once per frame via <see cref="Update"/>.
/// </summary>
public sealed partial class TargetDestructionAnimator : Node3D
{
    public const int MaxBuildingSlots = 48;
    public const int MaxBridgeSpanSlots = 32;
    public const int MaxDamBreachSlots = 16;
    public const int MaxBallisticPieces = 224;
    public const int MaxProxyInstances = 384;
    public const int MaxDustInstances = 384;
    public const int MaxQueuedWaves = 32;
    public const int MaxBlastBounceLights = 4;
    public const double MaxCollapseDistanceMeters = 3500.0;
    internal const int FloatsPerInstance = 20;

    private static readonly StringName ParamBlastLightPosRad = new("blast_light_pos_rad");
    private static readonly StringName ParamBlastLightColEnergy = new("blast_light_col_energy");
    private static readonly StringName ParamHdrEmissionScale = new("hdr_emission_scale");
    private static readonly StringName ParamReduceFlashes = new("reduce_flashes");
    private static readonly StringName ParamWeatherWetness = new("weather_wetness");
    private static readonly StringName ParamSunDir = new("sun_dir");
    private static readonly StringName ParamSunColor = new("sun_color");
    private static readonly StringName ParamSunEnergy = new("sun_energy");
    private static readonly StringName ParamSunEnergyRef = new("sun_energy_ref");
    private static readonly StringName ParamAmbientEnergy = new("ambient_energy");
    private static readonly StringName ParamSkyHorizon = new("sky_horizon");
    private static readonly StringName ParamSkyTop = new("sky_top");
    private static readonly StringName ParamUsePaletteTint = new("use_palette_tint");
    private static readonly StringName ParamSteadyPlume = new("steady_plume");
    private static readonly StringName ParamFireUnderglow = new("fire_underglow");
    private static readonly StringName ParamCloudVolEnabled = new("cloud_vol_enabled");
    private static readonly StringName ParamCloudVolTex = new("cloud_vol_tex");
    private static readonly StringName ParamUseBakedAtlas = new("use_baked_atlas");
    private static readonly StringName ParamFireballBillowAtlas = new("fireball_billow_atlas");
    private static readonly StringName ParamFireballFlowAtlas = new("fireball_flow_atlas");
    private static readonly StringName ParamPlume6WayPosAtlas = new("plume_6way_pos_atlas");
    private static readonly StringName ParamPlume6WayNegAtlas = new("plume_6way_neg_atlas");

    internal struct TangentFrameCache
    {
        public Vector3 BasePos, EastAxis, NorthAxis, UpAxis;
        public double CachedOriginE, CachedOriginN;
        public long CachedEpoch;
        public bool Valid;
    }

    internal struct BallisticPieceSlot
    {
        public bool Active, ImpactHandled, OverWater;
        public double OriginEastM, OriginNorthM, BaseYM, ElapsedSec, PostImpactHoldSec, WaterOrGroundYM;
        public TangentFrameCache Frame;
        public CollapsePieceTrajectory Trajectory;
        public float SizeX, SizeY, SizeZ, Mode, Seed, Scorch, ColR, ColG, ColB, Roughness;
    }

    internal struct DustPuffSlot
    {
        public bool Active;
        public double OriginEastM, OriginNorthM, BaseYM;
        public TangentFrameCache Frame;
        public Vector3 LocalPos, LocalVel;
        public float Age, Lifetime, StartScale, EndScale, Drag, Buoyancy, Opacity, Seed, Kind, ColR, ColG, ColB;
    }

    private enum QueuedWaveKind : byte { Building = 0, BridgeSpan = 1, DamBreach = 2 }

    private struct QueuedWaveSlot
    {
        public bool Active;
        public QueuedWaveKind Kind;
        public double DelayRemainingSec;
        public BuildingCollapseSpec Building;
        public BridgeSpanCollapseSpec Bridge;
        public DamBreachCollapseSpec Dam;
    }

    private readonly BallisticPieceSlot[] _pieces = new BallisticPieceSlot[MaxBallisticPieces];
    private readonly DustPuffSlot[] _dustPuffs = new DustPuffSlot[MaxDustInstances];
    private readonly QueuedWaveSlot[] _queuedWaves = new QueuedWaveSlot[MaxQueuedWaves];
    private int _pieceCursor, _dustCursor, _activePieceCount, _activeDustCount;

    private readonly Vector4[] _blastPosRad = new Vector4[MaxBlastBounceLights];
    private readonly Vector4[] _blastColEnergy = new Vector4[MaxBlastBounceLights];
    private bool _hadBlastLights;

    private ShaderMaterial? _proxyMaterial, _dustMaterial;
    private MultiMesh? _proxyMm, _dustMm;
    private Rid _proxyMmRid, _dustMmRid;
    private MultiMeshInstance3D? _proxyNode, _dustNode;
    private float[] _proxyBuffer = Array.Empty<float>();
    private float[] _dustBuffer = Array.Empty<float>();
    private bool _blastLightsPendingUpload;

    private RenderOrigin? _origin;
    private ITerrainSource? _map;
    private Texture2D? _volumetricCloudTex;
    private bool _volumetricCloudActive, _hasCloudShadowBinding, _hasCameraPos, _resourcesBuilt, _atmospherePushedExplicitly;
    private VolumetricCloudShadowBinding _cloudShadowBinding;

    private Vector3 _lastCameraRenderPos;
    private float _windEastMs = 2.0f, _windNorthMs = 0.8f;
    private uint _rng = 0x8830_1944u;

    private Vector3 _lastSunDir = new(float.NaN, 0f, 0f);
    private Color _lastSunColor, _lastSkyHorizon, _lastSkyTop;
    private float _lastSunEnergy = float.NaN, _lastAmbientEnergy = float.NaN;
    private float _lastHdrEmissionScale = float.NaN, _lastReduceFlashes = float.NaN, _lastWeatherWetness = float.NaN;

    private int _maxActiveCollapses = 28, _maxDustBudget = 360, _maxPieceBudget = 192;

    internal GlobeRender? Globe { get; set; }

    /// <summary>Zero-alloc callback invoked while a building/landmark collapses: <c>(handoverId, ruinReveal01)</c>.</summary>
    public Action<ulong, float>? BuildingRevealCallback { get; set; }

    /// <summary>Zero-alloc callback guaranteed to fire once when a building/landmark collapse completes, evicts, or skips.</summary>
    public Action<ulong>? CollapseCompletedCallback { get; set; }

    /// <summary>Optional zero-alloc callback on bridge span plunge or dam monolith impact: <c>(eastM, northM, surfaceYM, impactSpeedMs, isWater)</c>.</summary>
    public Action<double, double, double, float, bool>? SurfaceImpactCallback { get; set; }

    public int MaxActiveCollapses => _maxActiveCollapses;
    public int ActiveCollapseCount { get; private set; }
    public int ActiveProxyCount { get; private set; }
    public int ActiveDustCount { get; private set; }
    public int QueuedWaveCount { get; private set; }
    public long CompletedHandoverCount { get; private set; }

    public override void _Ready()
    {
        SetProcess(false);
        EnsureResources();
    }

    public void SetRenderOrigin(RenderOrigin? origin)
    {
        _origin = origin;
        Globe = origin?.Globe;
        if (origin is not null && IsInsideTree())
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }
    }

    public void SetTerrainSource(ITerrainSource? map) => _map = map;

    public void SetQualityPreset(GraphicsQualityPreset preset)
    {
        (_maxActiveCollapses, _maxDustBudget, _maxPieceBudget) = preset switch
        {
            GraphicsQualityPreset.Low => (8, 128, 64),
            GraphicsQualityPreset.Medium => (16, 224, 128),
            GraphicsQualityPreset.High => (28, 360, 192),
            _ => (40, MaxDustInstances, MaxBallisticPieces),
        };
        EnforceActiveCollapseCap();
    }

    public void SetWind(double speedMs, double directionFromDeg)
    {
        double blowRad = (directionFromDeg + 180.0) * DeterministicMath.DegToRad;
        double clamped = Math.Clamp(double.IsFinite(speedMs) ? speedMs : 0.0, 0.0, 28.0);
        _windEastMs = (float)(Math.Sin(blowRad) * clamped);
        _windNorthMs = (float)(Math.Cos(blowRad) * clamped);
    }

    /// <summary>Forwards top-4 active analytic blast bounce lights to both collapse proxies and dust curtains.</summary>
    public void SetBlastLights(Vector4[] posRad, Vector4[] colEnergy)
    {
        bool anyActive = false;
        int n = Math.Min(MaxBlastBounceLights, Math.Min(posRad?.Length ?? 0, colEnergy?.Length ?? 0));
        for (int i = 0; i < MaxBlastBounceLights; i++)
        {
            if (i < n && posRad![i].W > 0.001f && colEnergy![i].W > 0.001f)
            {
                _blastPosRad[i] = posRad[i];
                _blastColEnergy[i] = colEnergy[i];
                anyActive = true;
            }
            else
            {
                _blastPosRad[i] = Vector4.Zero;
                _blastColEnergy[i] = Vector4.Zero;
            }
        }

        if (!anyActive && !_hadBlastLights) return;
        _hadBlastLights = anyActive;
        if (ActiveProxyCount == 0 && ActiveDustCount == 0 && anyActive)
        {
            _blastLightsPendingUpload = true;
            return;
        }
        _blastLightsPendingUpload = false;
        _proxyMaterial?.SetShaderParameter(ParamBlastLightPosRad, _blastPosRad);
        _proxyMaterial?.SetShaderParameter(ParamBlastLightColEnergy, _blastColEnergy);
        _dustMaterial?.SetShaderParameter(ParamBlastLightPosRad, _blastPosRad);
        _dustMaterial?.SetShaderParameter(ParamBlastLightColEnergy, _blastColEnergy);
    }

    public void SetAtmosphere(
        in SkyAtmosphereState state, Vector3 sunDir,
        float hdrEmissionScale = 1.0f, float reduceFlashes = 0.0f, float weatherWetness = 0.0f)
    {
        _atmospherePushedExplicitly = true;
        ApplyAtmosphereInternal(in state, sunDir, hdrEmissionScale, reduceFlashes, weatherWetness);
    }

    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex)) return;
        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        ApplyVolumetricCloudToDust();
    }

    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasCloudShadowBinding && _cloudShadowBinding.IsEffectivelyEqual(in binding)) return;
        _cloudShadowBinding = binding;
        _hasCloudShadowBinding = true;
        binding.ApplyTo(_proxyMaterial);
        binding.ApplyTo(_dustMaterial);
    }

    /// <summary>Advances all queued waves, active collapses, ballistic pieces, and dust curtains (0 B/frame).</summary>
    public void Update(double dtSec, Vector3 cameraRenderPos, RenderOrigin? origin = null)
    {
        if (origin is not null && !ReferenceEquals(_origin, origin)) SetRenderOrigin(origin);
        _lastCameraRenderPos = cameraRenderPos;
        _hasCameraPos = true;

        if (!HasAnyPendingOrActiveWork())
        {
            if (ActiveProxyCount > 0 || ActiveDustCount > 0 || ActiveCollapseCount > 0)
            {
                ActiveProxyCount = 0;
                ActiveDustCount = 0;
                ActiveCollapseCount = 0;
                QueuedWaveCount = 0;
                HidePools();
            }
            return;
        }

        EnsureResources();
        if (_origin is not null && IsInsideTree() && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        if (!_atmospherePushedExplicitly) RefreshDefaultAtmosphere();
        if (_blastLightsPendingUpload)
        {
            _blastLightsPendingUpload = false;
            _proxyMaterial?.SetShaderParameter(ParamBlastLightPosRad, _blastPosRad);
            _proxyMaterial?.SetShaderParameter(ParamBlastLightColEnergy, _blastColEnergy);
            _dustMaterial?.SetShaderParameter(ParamBlastLightPosRad, _blastPosRad);
            _dustMaterial?.SetShaderParameter(ParamBlastLightColEnergy, _blastColEnergy);
        }

        double dt = Math.Clamp(double.IsFinite(dtSec) ? dtSec : 0.0, 0.0, 0.1);
        long epoch = _origin?.Epoch ?? 0L;
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;

        StepQueuedWaves(dt);

        int proxyWritten = 0, dustWritten = 0, activeCollapses = 0;
        StepBuildings(dt, originE, originN, epoch, ref proxyWritten, ref activeCollapses);
        StepBridgesAndDams(dt, originE, originN, epoch, ref proxyWritten, ref activeCollapses);
        StepBallisticPieces(dt, originE, originN, epoch, ref proxyWritten);
        StepDustPuffs((float)dt, originE, originN, epoch, ref dustWritten);

        ActiveCollapseCount = activeCollapses;
        ActiveProxyCount = proxyWritten;
        ActiveDustCount = dustWritten;
        CommitPoolFast(_proxyMm, _proxyMmRid, _proxyNode, _proxyBuffer, proxyWritten);
        CommitPoolFast(_dustMm, _dustMmRid, _dustNode, _dustBuffer, dustWritten);
    }

    public void ResetAll()
    {
        for (int i = 0; i < MaxQueuedWaves; i++)
        {
            if (_queuedWaves[i].Active && _queuedWaves[i].Kind == QueuedWaveKind.Building)
                CompleteHandover(_queuedWaves[i].Building.HandoverId);
            _queuedWaves[i].Active = false;
        }
        ResetBuildings();
        ResetBridgesAndDams();
        Array.Clear(_pieces);
        Array.Clear(_dustPuffs);
        _pieceCursor = 0;
        _dustCursor = 0;
        _activePieceCount = 0;
        _activeDustCount = 0;
        ActiveCollapseCount = 0;
        ActiveProxyCount = 0;
        ActiveDustCount = 0;
        QueuedWaveCount = 0;
        HidePools();
    }

    private bool HasAnyPendingOrActiveWork() =>
        QueuedWaveCount > 0 || _activePieceCount > 0 || _activeDustCount > 0 || HasActiveBuildings() || HasActiveBridgesOrDams();

    private void StepQueuedWaves(double dt)
    {
        if (QueuedWaveCount <= 0) return;
        int remaining = 0;
        for (int i = 0; i < MaxQueuedWaves; i++)
        {
            ref QueuedWaveSlot q = ref _queuedWaves[i];
            if (!q.Active) continue;
            q.DelayRemainingSec -= dt;
            if (q.DelayRemainingSec <= 0.0)
            {
                q.Active = false;
                if (q.Kind == QueuedWaveKind.Building) TriggerBuildingCollapse(in q.Building);
                else if (q.Kind == QueuedWaveKind.BridgeSpan) TriggerBridgeSpanCollapse(in q.Bridge);
                else TriggerDamBreachCollapse(in q.Dam);
            }
            else remaining++;
        }
        QueuedWaveCount = remaining;
    }

    private void EnqueueWaveSlot(QueuedWaveKind kind, double delaySec,
        in BuildingCollapseSpec building, in BridgeSpanCollapseSpec bridge, in DamBreachCollapseSpec dam)
    {
        int freeIdx = -1, soonestIdx = 0;
        double minDelay = double.MaxValue;
        for (int i = 0; i < MaxQueuedWaves; i++)
        {
            if (!_queuedWaves[i].Active) { freeIdx = i; break; }
            if (_queuedWaves[i].DelayRemainingSec < minDelay) { minDelay = _queuedWaves[i].DelayRemainingSec; soonestIdx = i; }
        }

        if (freeIdx < 0)
        {
            ref QueuedWaveSlot ev = ref _queuedWaves[soonestIdx];
            ev.Active = false;
            QueuedWaveCount = Math.Max(0, QueuedWaveCount - 1);
            if (ev.Kind == QueuedWaveKind.Building) TriggerBuildingCollapse(in ev.Building);
            else if (ev.Kind == QueuedWaveKind.BridgeSpan) TriggerBridgeSpanCollapse(in ev.Bridge);
            else TriggerDamBreachCollapse(in ev.Dam);
            freeIdx = soonestIdx;
        }

        _queuedWaves[freeIdx] = new QueuedWaveSlot
        {
            Active = true, Kind = kind, DelayRemainingSec = Math.Clamp(delaySec, 0.0, 12.0),
            Building = building, Bridge = bridge, Dam = dam,
        };
        QueuedWaveCount++;
    }

    internal void CompleteHandover(ulong handoverId)
    {
        if (handoverId == 0UL) return;
        CompletedHandoverCount++;
        CollapseCompletedCallback?.Invoke(handoverId);
    }

    internal bool IsBeyondMaxCollapseDistance(double eastM, double northM, double baseYM, out float distSq)
    {
        if (!_hasCameraPos) { distSq = 0.0f; return false; }
        ComputeFrame(eastM, northM, baseYM, _origin?.East ?? 0.0, _origin?.North ?? 0.0, out Vector3 pos, out _, out _, out _);
        distSq = pos.DistanceSquaredTo(_lastCameraRenderPos);
        return distSq > (float)(MaxCollapseDistanceMeters * MaxCollapseDistanceMeters);
    }

    internal void EnsureFrame(
        ref TangentFrameCache frame, double eastM, double northM, double baseYM,
        double originE, double originN, long epoch)
    {
        if (frame.Valid && frame.CachedEpoch == epoch && frame.CachedOriginE == originE && frame.CachedOriginN == originN) return;
        ComputeFrame(eastM, northM, baseYM, originE, originN, out frame.BasePos, out frame.EastAxis, out frame.NorthAxis, out frame.UpAxis);
        frame.CachedEpoch = epoch;
        frame.CachedOriginE = originE;
        frame.CachedOriginN = originN;
        frame.Valid = true;
    }

    internal void ComputeFrame(
        double eastM, double northM, double groundYM, double originE, double originN,
        out Vector3 basePos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis)
    {
        if (Globe is { } globe)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            GlobeGeodesy.Frame anchor = globe.UnitAt(originE, originN).Basis;
            basePos = SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * groundYM));
            eastAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.East));
            northAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.North));
            upAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.Up));
            return;
        }
        basePos = new Vector3((float)(eastM - originE), (float)groundYM, (float)-(northM - originN));
        eastAxis = Vector3.Right;
        northAxis = Vector3.Forward;
        upAxis = Vector3.Up;
    }

    internal void SpawnBallisticPiece(in BallisticPieceSlot spec)
    {
        int cap = Math.Min(_maxPieceBudget, MaxBallisticPieces);
        if (cap <= 0) return;
        int slot = -1;
        for (int i = 0; i < cap; i++)
        {
            int idx = (_pieceCursor + i) % cap;
            if (!_pieces[idx].Active) { slot = idx; _pieceCursor = (idx + 1) % cap; break; }
        }
        if (slot < 0) { slot = _pieceCursor % cap; _pieceCursor = (slot + 1) % cap; }
        if (!_pieces[slot].Active) _activePieceCount++;
        _pieces[slot] = spec;
        _pieces[slot].Active = true;
    }

    internal void SpawnDustPuff(in DustPuffSlot spec)
    {
        int cap = Math.Min(_maxDustBudget, MaxDustInstances);
        if (cap <= 0) return;
        int slot = -1;
        for (int i = 0; i < cap; i++)
        {
            int idx = (_dustCursor + i) % cap;
            if (!_dustPuffs[idx].Active) { slot = idx; _dustCursor = (idx + 1) % cap; break; }
        }
        if (slot < 0) { slot = _dustCursor % cap; _dustCursor = (slot + 1) % cap; }
        if (!_dustPuffs[slot].Active) _activeDustCount++;
        _dustPuffs[slot] = spec;
        _dustPuffs[slot].Active = true;
    }

    private void StepBallisticPieces(double dt, double originE, double originN, long epoch, ref int proxyWritten)
    {
        if (_activePieceCount <= 0) return;
        bool isFlat = Globe is null;
        float[] buf = _proxyBuffer;
        int live = 0;
        int remaining = _activePieceCount;
        for (int i = 0; i < MaxBallisticPieces && remaining > 0; i++)
        {
            ref BallisticPieceSlot p = ref _pieces[i];
            if (!p.Active) continue;
            remaining--;
            p.ElapsedSec += dt;
            CollapsePiecePose pose = TargetCollapseModel.EvaluateBallisticPiece(in p.Trajectory, p.ElapsedSec);

            if (pose.HasImpacted && !p.ImpactHandled)
            {
                p.ImpactHandled = true;
                double hitE = p.OriginEastM + pose.OffsetEastM, hitN = p.OriginNorthM + pose.OffsetNorthM;
                SurfaceImpactCallback?.Invoke(hitE, hitN, p.WaterOrGroundYM, (float)pose.ImpactSpeedMs, p.OverWater);
                EmitPieceImpactPuff(in p, hitE, hitN);
            }

            if (p.ElapsedSec >= p.Trajectory.ImpactTimeSec + p.PostImpactHoldSec) { p.Active = false; continue; }
            live++;
            if (proxyWritten >= MaxProxyInstances) continue;

            float settle = p.ElapsedSec > p.Trajectory.ImpactTimeSec && p.PostImpactHoldSec > 0.05
                ? 1.0f - (float)Math.Clamp((p.ElapsedSec - p.Trajectory.ImpactTimeSec) / p.PostImpactHoldSec, 0.0, 1.0)
                : 1.0f;
            float sx = p.SizeX * (0.35f + 0.65f * settle);
            float sy = p.SizeY * (0.25f + 0.75f * settle);
            float sz = p.SizeZ * (0.35f + 0.65f * settle);
            float prog01 = (float)Math.Clamp(p.ElapsedSec / Math.Max(0.1, p.Trajectory.ImpactTimeSec), 0.0, 1.0);

            if (isFlat)
            {
                float px = (float)(p.OriginEastM - originE + pose.OffsetEastM);
                float py = (float)(p.BaseYM + pose.OffsetUpM);
                float pz = (float)-(p.OriginNorthM - originN + pose.OffsetNorthM);
                (float sp, float cp) = DetonationFxSystem.FastSinCos((float)pose.PitchRad);
                (float syw, float cyw) = DetonationFxSystem.FastSinCos((float)pose.YawRad);
                (float sr, float cr) = DetonationFxSystem.FastSinCos((float)pose.RollRad);
                // YXZ Euler basis columns scaled by (sx, sy, sz) written directly into flat MultiMesh buffer.
                float m00 = (cyw * cr + syw * sp * sr) * sx;
                float m10 = (cp * sr) * sx;
                float m20 = (-syw * cr + cyw * sp * sr) * sx;
                float m01 = (-cyw * sr + syw * sp * cr) * sy;
                float m11 = (cp * cr) * sy;
                float m21 = (syw * sr + cyw * sp * cr) * sy;
                float m02 = (syw * cp) * sz;
                float m12 = (-sp) * sz;
                float m22 = (cyw * cp) * sz;
                int o = proxyWritten * FloatsPerInstance;
                buf[o + 0] = m00; buf[o + 1] = m01; buf[o + 2] = m02; buf[o + 3] = px;
                buf[o + 4] = m10; buf[o + 5] = m11; buf[o + 6] = m12; buf[o + 7] = py;
                buf[o + 8] = m20; buf[o + 9] = m21; buf[o + 10] = m22; buf[o + 11] = pz;
                buf[o + 12] = p.ColR; buf[o + 13] = p.ColG; buf[o + 14] = p.ColB; buf[o + 15] = p.Roughness;
                buf[o + 16] = prog01; buf[o + 17] = p.Mode; buf[o + 18] = p.Seed; buf[o + 19] = p.Scorch;
                proxyWritten++;
                continue;
            }

            EnsureFrame(ref p.Frame, p.OriginEastM, p.OriginNorthM, p.BaseYM, originE, originN, epoch);
            Vector3 worldPos = p.Frame.BasePos + p.Frame.EastAxis * (float)pose.OffsetEastM
                + p.Frame.NorthAxis * (float)pose.OffsetNorthM + p.Frame.UpAxis * (float)pose.OffsetUpM;
            Basis b = new Basis(p.Frame.EastAxis, p.Frame.UpAxis, -p.Frame.NorthAxis)
                * Basis.FromEuler(new Vector3((float)pose.PitchRad, (float)pose.YawRad, (float)pose.RollRad));
            WriteInstance(buf, ref proxyWritten, worldPos, b.X * sx, b.Y * sy, b.Z * sz,
                p.ColR, p.ColG, p.ColB, p.Roughness, prog01, p.Mode, p.Seed, p.Scorch);
        }
        _activePieceCount = live;
    }

    private void EmitPieceImpactPuff(in BallisticPieceSlot p, double hitE, double hitN)
    {
        float scale = Math.Clamp(MathF.Max(p.SizeX, p.SizeZ) * 1.15f, 2.2f, 12.0f);
        float r = p.OverWater ? 0.76f : p.ColR * 0.72f + 0.07f;
        float g = p.OverWater ? 0.80f : p.ColG * 0.69f + 0.06f;
        float b = p.OverWater ? 0.84f : p.ColB * 0.65f + 0.05f;
        SpawnDustPuff(new DustPuffSlot
        {
            OriginEastM = hitE, OriginNorthM = hitN, BaseYM = p.WaterOrGroundYM,
            LocalPos = new Vector3(0.0f, scale * 0.22f, 0.0f),
            LocalVel = new Vector3((NextFloat() - 0.5f) * 2.5f, p.OverWater ? 5.5f : 2.2f, (NextFloat() - 0.5f) * 2.5f),
            Lifetime = p.OverWater ? 1.6f : 2.4f, StartScale = scale * 0.55f, EndScale = scale * 1.85f,
            Drag = 1.75f, Buoyancy = p.OverWater ? -3.0f : 0.35f, Opacity = p.OverWater ? 0.58f : 0.50f,
            Seed = NextFloat(), Kind = 1.0f, ColR = r, ColG = g, ColB = b,
        });
    }

    private void StepDustPuffs(float dt, double originE, double originN, long epoch, ref int dustWritten)
    {
        if (_activeDustCount <= 0) return;
        int cap = Math.Min(_maxDustBudget, MaxDustInstances);
        bool isFlat = Globe is null;
        float[] buf = _dustBuffer;
        float windE = _windEastMs * 0.35f * dt;
        float windN = _windNorthMs * 0.35f * dt;
        int live = 0;
        int remaining = _activeDustCount;
        for (int i = 0; i < MaxDustInstances && remaining > 0; i++)
        {
            ref DustPuffSlot d = ref _dustPuffs[i];
            if (!d.Active) continue;
            remaining--;
            d.Age += dt;
            if (d.Age >= d.Lifetime) { d.Active = false; continue; }
            live++;

            float damp = MathF.Max(0.0f, 1.0f - d.Drag * dt);
            d.LocalVel.X *= damp;
            d.LocalVel.Z *= damp;
            d.LocalVel.Y = d.LocalVel.Y * damp + d.Buoyancy * dt;
            d.LocalPos.X += d.LocalVel.X * dt + windE;
            float ny = d.LocalPos.Y + d.LocalVel.Y * dt;
            d.LocalPos.Y = ny > 0.25f ? ny : 0.25f;
            d.LocalPos.Z += d.LocalVel.Z * dt + windN;
            if (dustWritten >= cap) continue;

            float age01 = d.Age / (d.Lifetime > 0.05f ? d.Lifetime : 0.05f);
            if (age01 > 1.0f) age01 = 1.0f;
            float ease = age01 * (2.0f - age01);
            float scale = d.StartScale + (d.EndScale - d.StartScale) * ease;

            float wx, wy, wz;
            if (isFlat)
            {
                wx = (float)(d.OriginEastM - originE) + d.LocalPos.X;
                wy = (float)d.BaseYM + d.LocalPos.Y;
                wz = (float)-(d.OriginNorthM - originN) - d.LocalPos.Z;
            }
            else
            {
                EnsureFrame(ref d.Frame, d.OriginEastM, d.OriginNorthM, d.BaseYM, originE, originN, epoch);
                wx = d.Frame.BasePos.X + d.Frame.EastAxis.X * d.LocalPos.X + d.Frame.UpAxis.X * d.LocalPos.Y + d.Frame.NorthAxis.X * d.LocalPos.Z;
                wy = d.Frame.BasePos.Y + d.Frame.EastAxis.Y * d.LocalPos.X + d.Frame.UpAxis.Y * d.LocalPos.Y + d.Frame.NorthAxis.Y * d.LocalPos.Z;
                wz = d.Frame.BasePos.Z + d.Frame.EastAxis.Z * d.LocalPos.X + d.Frame.UpAxis.Z * d.LocalPos.Y + d.Frame.NorthAxis.Z * d.LocalPos.Z;
            }

            int o = dustWritten * FloatsPerInstance;
            buf[o + 0] = scale; buf[o + 1] = 0.0f; buf[o + 2] = 0.0f; buf[o + 3] = wx;
            buf[o + 4] = 0.0f; buf[o + 5] = scale; buf[o + 6] = 0.0f; buf[o + 7] = wy;
            buf[o + 8] = 0.0f; buf[o + 9] = 0.0f; buf[o + 10] = scale; buf[o + 11] = wz;
            buf[o + 12] = d.ColR; buf[o + 13] = d.ColG; buf[o + 14] = d.ColB; buf[o + 15] = 0.0f;
            buf[o + 16] = age01; buf[o + 17] = d.Kind; buf[o + 18] = d.Seed; buf[o + 19] = d.Opacity;
            dustWritten++;
        }
        _activeDustCount = live;
    }

    private void EnsureResources()
    {
        if (_resourcesBuilt) return;
        _resourcesBuilt = true;
        var bounds = new Aabb(new Vector3(-30_000f, -2_000f, -30_000f), new Vector3(60_000f, 12_000f, 60_000f));

        _proxyMaterial = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/structure_collapse.gdshader") };
        _proxyBuffer = new float[MaxProxyInstances * FloatsPerInstance];
        _proxyMm = CreateMultiMesh(MaxProxyInstances, BuildUnitCollapseBoxMesh(_proxyMaterial), bounds);
        _proxyMmRid = _proxyMm.GetRid();
        // Transient collapse proxies stay CastShadow = Off so directional shadow cascades do not add +4 draws (ADR-0042 <= 16 draws).
        _proxyNode = CreateMultiMeshNode("TargetCollapseProxies", _proxyMm, bounds, shadows: false);
        AddChild(_proxyNode);

        _dustMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
            RenderPriority = 2,
        };
        _dustMaterial.SetShaderParameter(ParamUsePaletteTint, true);
        _dustMaterial.SetShaderParameter(ParamSteadyPlume, false);
        _dustMaterial.SetShaderParameter(ParamFireUnderglow, 0.0f);
        BindOptionalDustAtlases();
        _dustBuffer = new float[MaxDustInstances * FloatsPerInstance];
        _dustMm = CreateMultiMesh(MaxDustInstances, new QuadMesh { Size = Vector2.One, Material = _dustMaterial }, bounds);
        _dustMmRid = _dustMm.GetRid();
        _dustNode = CreateMultiMeshNode("TargetCollapseDust", _dustMm, bounds, shadows: false);
        AddChild(_dustNode);

        if (_hasCloudShadowBinding) { _cloudShadowBinding.ApplyTo(_proxyMaterial); _cloudShadowBinding.ApplyTo(_dustMaterial); }
        ApplyVolumetricCloudToDust();
        RefreshDefaultAtmosphere();
    }

    private void BindOptionalDustAtlases()
    {
        if (_dustMaterial is null || DisplayServer.GetName() == "headless") return;
        const string p0 = "res://assets/vfx/explosions/fireball_billow_8x8.png";
        const string p1 = "res://assets/vfx/explosions/fireball_flow_8x8.png";
        const string p2 = "res://assets/vfx/explosions/plume_6way_pos_8x8.png";
        const string p3 = "res://assets/vfx/explosions/plume_6way_neg_8x8.png";
        if (!ResourceLoader.Exists(p0) || !ResourceLoader.Exists(p1) || !ResourceLoader.Exists(p2) || !ResourceLoader.Exists(p3)) return;
        if (ResourceLoader.Load<Texture2D>(p0) is { } b && ResourceLoader.Load<Texture2D>(p1) is { } f
            && ResourceLoader.Load<Texture2D>(p2) is { } pos && ResourceLoader.Load<Texture2D>(p3) is { } neg)
        {
            _dustMaterial.SetShaderParameter(ParamUseBakedAtlas, true);
            _dustMaterial.SetShaderParameter(ParamFireballBillowAtlas, b);
            _dustMaterial.SetShaderParameter(ParamFireballFlowAtlas, f);
            _dustMaterial.SetShaderParameter(ParamPlume6WayPosAtlas, pos);
            _dustMaterial.SetShaderParameter(ParamPlume6WayNegAtlas, neg);
        }
    }

    private static ArrayMesh BuildUnitCollapseBoxMesh(Material material)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        static void Face(SurfaceTool s, Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 n)
        {
            s.SetNormal(n); s.AddVertex(a); s.SetNormal(n); s.AddVertex(b); s.SetNormal(n); s.AddVertex(c);
            s.SetNormal(n); s.AddVertex(a); s.SetNormal(n); s.AddVertex(c); s.SetNormal(n); s.AddVertex(d);
        }
        Vector3 p000 = new(-0.5f, 0f, -0.5f), p100 = new(0.5f, 0f, -0.5f), p101 = new(0.5f, 0f, 0.5f), p001 = new(-0.5f, 0f, 0.5f);
        Vector3 p010 = new(-0.5f, 1f, -0.5f), p110 = new(0.5f, 1f, -0.5f), p111 = new(0.5f, 1f, 0.5f), p011 = new(-0.5f, 1f, 0.5f);
        Face(st, p010, p110, p111, p011, Vector3.Up); Face(st, p001, p101, p100, p000, Vector3.Down);
        Face(st, p001, p011, p111, p101, Vector3.Back); Face(st, p100, p110, p010, p000, Vector3.Forward);
        Face(st, p101, p111, p110, p100, Vector3.Right); Face(st, p000, p010, p011, p001, Vector3.Left);
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, material);
        return mesh;
    }

    private void RefreshDefaultAtmosphere()
    {
        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        ApplyAtmosphereInternal(in state, new Vector3(sx, sy, sz), DetonationFxSystem.ComputeHdrEmissionScale(in state), 0.0f, 0.0f);
    }

    private void ApplyAtmosphereInternal(
        in SkyAtmosphereState state, Vector3 sunDir,
        float hdrEmissionScale, float reduceFlashes, float weatherWetness)
    {
        Color sunCol = SkyAtmosphereApplier.ToColor(state.DirectionalLightColor);
        float sunEn = state.DirectionalLightEnergy;
        float ambEn = SkyAtmosphereModel.ComputeAmbientLightEnergy(in state);
        Color skyHor = SkyAtmosphereApplier.ToColor(state.SkyHorizonColor);
        Color skyTop = SkyAtmosphereApplier.ToColor(state.SkyTopColor);
        if (sunDir == _lastSunDir && sunCol == _lastSunColor && sunEn == _lastSunEnergy && ambEn == _lastAmbientEnergy
            && skyHor == _lastSkyHorizon && skyTop == _lastSkyTop && hdrEmissionScale == _lastHdrEmissionScale
            && reduceFlashes == _lastReduceFlashes && weatherWetness == _lastWeatherWetness) return;

        _lastSunDir = sunDir; _lastSunColor = sunCol; _lastSunEnergy = sunEn; _lastAmbientEnergy = ambEn;
        _lastSkyHorizon = skyHor; _lastSkyTop = skyTop; _lastHdrEmissionScale = hdrEmissionScale;
        _lastReduceFlashes = reduceFlashes; _lastWeatherWetness = weatherWetness;

        if (_proxyMaterial is not null)
        {
            _proxyMaterial.SetShaderParameter(ParamHdrEmissionScale, hdrEmissionScale);
            _proxyMaterial.SetShaderParameter(ParamReduceFlashes, reduceFlashes);
            _proxyMaterial.SetShaderParameter(ParamWeatherWetness, weatherWetness);
        }
        if (_dustMaterial is not null)
        {
            _dustMaterial.SetShaderParameter(ParamSunDir, sunDir);
            _dustMaterial.SetShaderParameter(ParamSunColor, sunCol);
            _dustMaterial.SetShaderParameter(ParamSunEnergy, sunEn);
            _dustMaterial.SetShaderParameter(ParamSunEnergyRef, SkyAtmosphereModel.MiddayLightEnergy);
            _dustMaterial.SetShaderParameter(ParamAmbientEnergy, ambEn);
            _dustMaterial.SetShaderParameter(ParamSkyHorizon, skyHor);
            _dustMaterial.SetShaderParameter(ParamSkyTop, skyTop);
            _dustMaterial.SetShaderParameter(ParamHdrEmissionScale, hdrEmissionScale);
            _dustMaterial.SetShaderParameter(ParamReduceFlashes, reduceFlashes);
        }
    }

    private void ApplyVolumetricCloudToDust()
    {
        if (_dustMaterial is null) return;
        _dustMaterial.SetShaderParameter(ParamCloudVolEnabled, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
            _dustMaterial.SetShaderParameter(ParamCloudVolTex, _volumetricCloudTex);
    }

    private void HidePools()
    {
        if (_proxyNode is not null && _proxyNode.Visible)
        {
            RenderingServer.MultimeshSetVisibleInstances(_proxyMmRid, 0);
            _proxyNode.Visible = false;
        }
        if (_dustNode is not null && _dustNode.Visible)
        {
            RenderingServer.MultimeshSetVisibleInstances(_dustMmRid, 0);
            _dustNode.Visible = false;
        }
    }

    private static MultiMesh CreateMultiMesh(int count, Mesh mesh, Aabb bounds) => new()
    {
        TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, UseColors = true, UseCustomData = true,
        InstanceCount = count, VisibleInstanceCount = 0, Mesh = mesh, CustomAabb = bounds,
    };

    private static MultiMeshInstance3D CreateMultiMeshNode(string name, MultiMesh mm, Aabb bounds, bool shadows) => new()
    {
        Name = name, Multimesh = mm, CustomAabb = bounds, Visible = false,
        CastShadow = shadows ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
        GIMode = GeometryInstance3D.GIModeEnum.Disabled,
    };

    private static void CommitPoolFast(MultiMesh? mm, Rid mmRid, MultiMeshInstance3D? node, float[] buffer, int count)
    {
        if (mm is null || node is null) return;
        if (count <= 0)
        {
            if (node.Visible)
            {
                RenderingServer.MultimeshSetVisibleInstances(mmRid, 0);
                node.Visible = false;
            }
            return;
        }

        if (count <= 16)
        {
            for (int i = 0; i < count; i++)
            {
                int o = i * FloatsPerInstance;
                var basis = new Basis(
                    new Vector3(buffer[o + 0], buffer[o + 4], buffer[o + 8]),
                    new Vector3(buffer[o + 1], buffer[o + 5], buffer[o + 9]),
                    new Vector3(buffer[o + 2], buffer[o + 6], buffer[o + 10]));
                RenderingServer.MultimeshInstanceSetTransform(mmRid, i, new Transform3D(basis, new Vector3(buffer[o + 3], buffer[o + 7], buffer[o + 11])));
                RenderingServer.MultimeshInstanceSetColor(mmRid, i, new Color(buffer[o + 12], buffer[o + 13], buffer[o + 14], buffer[o + 15]));
                RenderingServer.MultimeshInstanceSetCustomData(mmRid, i, new Color(buffer[o + 16], buffer[o + 17], buffer[o + 18], buffer[o + 19]));
            }
        }
        else
        {
            RenderingServer.MultimeshSetBuffer(mmRid, buffer);
        }

        RenderingServer.MultimeshSetVisibleInstances(mmRid, count);
        if (!node.Visible) node.Visible = true;
    }

    internal static void WriteInstance(
        float[] buffer, ref int count, Vector3 pos, Vector3 bx, Vector3 by, Vector3 bz,
        float colR, float colG, float colB, float colA, float custR, float custG, float custB, float custA)
    {
        int o = count * FloatsPerInstance;
        buffer[o + 0] = bx.X; buffer[o + 1] = by.X; buffer[o + 2] = bz.X; buffer[o + 3] = pos.X;
        buffer[o + 4] = bx.Y; buffer[o + 5] = by.Y; buffer[o + 6] = bz.Y; buffer[o + 7] = pos.Y;
        buffer[o + 8] = bx.Z; buffer[o + 9] = by.Z; buffer[o + 10] = bz.Z; buffer[o + 11] = pos.Z;
        buffer[o + 12] = colR; buffer[o + 13] = colG; buffer[o + 14] = colB; buffer[o + 15] = colA;
        buffer[o + 16] = custR; buffer[o + 17] = custG; buffer[o + 18] = custB; buffer[o + 19] = custA;
        count++;
    }

    internal float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        _rng = x;
        return (x & 0x00FF_FFFFu) * (1.0f / 16777216.0f);
    }

    internal int TotalActivePrimaryCollapses() => CountActiveBuildings() + CountActiveBridgesAndDams();

    internal void EnforceActiveCollapseCap()
    {
        while (TotalActivePrimaryCollapses() > _maxActiveCollapses)
            if (!EvictFarthestOrOldestBuilding() && !EvictOldestBridgeOrDam()) break;
    }
}
