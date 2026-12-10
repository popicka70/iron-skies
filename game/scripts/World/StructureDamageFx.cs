using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Pooled, coalesced WWII fire/smoke plume and detonation flash renderer (spec 0022 D5.2).
/// Reuses <c>smoke_plume.gdshader</c> and a procedural additive glow shader across just two
/// <see cref="MultiMeshInstance3D"/> draw calls, enforcing <c>&lt;= 24</c> emitters per 2 km
/// cell via <see cref="StructureDamageFxPlanner"/> with zero per-frame allocations.
/// </summary>
public sealed partial class StructureDamageFx : Node3D
{
    public const int MaxVisibleEmitters = 128;
    public const int MaxPlumePuffs = 1792;
    public const int MaxFlashQuads = 192;
    public const int MaxDetonationBursts = 32;
    public const int MaxFireLights = 4;
    public const double PlumeRangeMeters = 16_000.0;

    private const int FloatsPerInstance = 20; // 12 transform + 4 colour + 4 custom
    private const double RefocusPlanMeters = 150.0;
    private const float BurstDurationSeconds = 5.5f;

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";

    private const string RadialFlashShaderCode = @"
shader_type spatial;
render_mode blend_add, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

varying vec4 v_col;

void vertex() {
	v_col = COLOR;
	float scale = length(MODEL_MATRIX[0].xyz);
	vec3 cam_right = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_up = INV_VIEW_MATRIX[1].xyz;
	vec3 cam_fwd = INV_VIEW_MATRIX[2].xyz;
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(cam_right * scale, 0.0),
		vec4(cam_up * scale, 0.0),
		vec4(cam_fwd * scale, 0.0),
		MODEL_MATRIX[3]);
	NORMAL = vec3(0.0, 0.0, 1.0);
}

void fragment() {
	vec2 p = (UV - vec2(0.5)) * 2.0;
	float r2 = dot(p, p);
	if (r2 >= 1.0) {
		discard;
	}
	float glow = exp(-r2 * 4.2) * (1.0 - r2);
	float alpha = glow * v_col.a;
	if (alpha <= 0.004) {
		discard;
	}
	ALBEDO = v_col.rgb * glow * 1.4;
	ALPHA = clamp(alpha, 0.0, 1.0);
}
";

    private struct DetonationBurst
    {
        public bool Active;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public float BlastScale;
        public float Age;
        public float Seed;
    }

    private struct EmitterFrameCache
    {
        public Vector3 BasePos;
        public Vector3 EastAxis;
        public Vector3 NorthAxis;
        public Vector3 UpAxis;
        public double CachedOriginEast;
        public double CachedOriginNorth;
        public long CachedEpoch;
        public bool Valid;
    }

    private readonly StructureDamageFxPlanner _planner = new();
    private readonly SmokeCandidate[] _candidateScratch = new SmokeCandidate[4096];
    private readonly PlannedSmokeEmitter[] _emitterBuffer = new PlannedSmokeEmitter[MaxVisibleEmitters];
    private readonly EmitterFrameCache[] _emitterFrames = new EmitterFrameCache[MaxVisibleEmitters];
    private readonly DetonationBurst[] _bursts = new DetonationBurst[MaxDetonationBursts];

    private int _emitterCount;
    private int _burstCursor;
    private bool _planDirty = true;
    private double _time;
    private double _lastPlanEast = double.NaN;
    private double _lastPlanNorth = double.NaN;
    private double _focusEast;
    private double _focusNorth;
    private bool _hasFocus;
    private float _windEastMs = 4.8f;
    private float _windNorthMs = 1.9f;

    private StructureStreamer? _streamer;
    private WorldDestructionState? _state;
    private DestructionClientSync? _sync;
    private ITerrainSource? _map;
    private RenderOrigin? _origin;

    private ShaderMaterial? _smokeMaterial;
    private MultiMesh? _smokeMm;
    private MultiMeshInstance3D? _smokeNode;
    private float[] _smokeBuffer = Array.Empty<float>();

    private ShaderMaterial? _flashMaterial;
    private MultiMesh? _flashMm;
    private MultiMeshInstance3D? _flashNode;
    private float[] _flashBuffer = Array.Empty<float>();

    // Fixed pool of 4 non-shadow-casting OmniLight3D nodes for dusk/night burning ruin glow.
    // Strictly Visible = false at midday (>= +5 deg) or when no burning plumes are within 600 m.
    private readonly OmniLight3D?[] _fireLights = new OmniLight3D?[MaxFireLights];
    private readonly int[] _nearestFireIndices = new int[MaxFireLights];
    private readonly float[] _nearestFireDistSq = new float[MaxFireLights];
    private bool _anyFireLightVisible;

    private uint _rng = 0x51A9_23C7u;

    internal GlobeRender? Globe { get; set; }

    public int ActiveEmitterCount => _emitterCount;
    public int VisiblePlumePuffs { get; private set; }
    public int VisibleFlashQuads { get; private set; }
    public int ActiveFireLights { get; private set; }

    public override void _Ready()
    {
        EnsureResources();
    }

    public override void _ExitTree()
    {
        UnbindEvents();
    }

    public void SetRenderOrigin(RenderOrigin? origin)
    {
        _origin = origin;
        if (origin is not null && IsInsideTree())
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }
    }

    public void SetMap(ITerrainSource? map) => _map = map;

    public void SetWind(double speedMs, double directionFromDeg)
    {
        double blowRad = (directionFromDeg + 180.0) * Math.PI / 180.0;
        double clamped = Math.Clamp(speedMs, 0.5, 18.0);
        _windEastMs = (float)(Math.Sin(blowRad) * clamped);
        _windNorthMs = (float)(Math.Cos(blowRad) * clamped);
    }

    public void Bind(
        StructureStreamer? streamer,
        WorldDestructionState? state,
        DestructionClientSync? sync,
        ITerrainSource? map = null,
        RenderOrigin? origin = null)
    {
        UnbindEvents();

        _streamer = streamer;
        _state = state;
        _sync = sync;
        if (map is not null) _map = map;
        if (origin is not null) SetRenderOrigin(origin);

        if (_state is not null)
        {
            _state.CellUpdated += OnCellUpdated;
            _state.LandmarksUpdated += OnLandmarksUpdated;
        }

        if (_sync is not null)
        {
            _sync.BlockSummarySynced += OnBlockSummarySynced;
            _sync.DetonationReceived += OnDetonationReceived;
        }

        _planDirty = true;
    }

    public void MarkDirty() => _planDirty = true;

    public void SetFocus(double eastM, double northM)
    {
        _focusEast = eastM;
        _focusNorth = northM;
        _hasFocus = true;
        if (double.IsNaN(_lastPlanEast)
            || Math.Abs(eastM - _lastPlanEast) > RefocusPlanMeters
            || Math.Abs(northM - _lastPlanNorth) > RefocusPlanMeters)
        {
            _planDirty = true;
        }
    }

    public override void _Process(double delta)
    {
        UpdateFx(delta);
    }

    public void UpdateFx(double delta)
    {
        if (_state is null && _sync is null)
        {
            HideNodes();
            return;
        }

        EnsureResources();
        if (_origin is not null && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        if (!_hasFocus && _streamer is not null && _streamer.TryGetFocus(out double fe, out double fn))
        {
            _focusEast = fe;
            _focusNorth = fn;
            _hasFocus = true;
        }

        if (!_hasFocus)
        {
            return;
        }

        if (_planDirty)
        {
            RebuildPlan();
        }

        _time += Math.Clamp(delta, 0.0, 0.1);
        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        UpdatePlumeLighting();

        int puffCount = 0;
        int flashCount = 0;
        long epoch = _origin?.Epoch ?? 0L;
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;

        // 1. Steady burning/smouldering city & landmark plumes.
        for (int i = 0; i < _emitterCount; i++)
        {
            ref readonly PlannedSmokeEmitter em = ref _emitterBuffer[i];
            ref EmitterFrameCache frame = ref _emitterFrames[i];
            if (!frame.Valid
                || frame.CachedEpoch != epoch
                || frame.CachedOriginEast != originE
                || frame.CachedOriginNorth != originN)
            {
                ComputeFrame(em.EastM, em.NorthM, em.GroundYM, originE, originN,
                    out frame.BasePos, out frame.EastAxis, out frame.NorthAxis, out frame.UpAxis);
                frame.CachedEpoch = epoch;
                frame.CachedOriginEast = originE;
                frame.CachedOriginNorth = originN;
                frame.Valid = true;
            }

            EmitSteadyPlume(in em, in frame, ref puffCount, ref flashCount);
        }

        // 2. Cosmetic detonation flashes & dust/soot bursts.
        for (int b = 0; b < _bursts.Length; b++)
        {
            if (!_bursts[b].Active)
            {
                continue;
            }

            _bursts[b].Age += dt;
            if (_bursts[b].Age >= BurstDurationSeconds)
            {
                _bursts[b].Active = false;
                continue;
            }

            EmitDetonationBurst(in _bursts[b], originE, originN, ref puffCount, ref flashCount);
        }

        VisiblePlumePuffs = puffCount;
        VisibleFlashQuads = flashCount;

        if (puffCount > 0 && _smokeMm is not null && _smokeNode is not null)
        {
            for (int i = 0; i < puffCount; i++)
            {
                int o = i * FloatsPerInstance;
                float s = _smokeBuffer[o + 0];
                var pos = new Vector3(_smokeBuffer[o + 3], _smokeBuffer[o + 7], _smokeBuffer[o + 11]);
                _smokeMm.SetInstanceTransform(i, new Transform3D(Basis.FromScale(new Vector3(s, s, s)), pos));
                _smokeMm.SetInstanceCustomData(i, new Color(
                    _smokeBuffer[o + 16], _smokeBuffer[o + 17], _smokeBuffer[o + 18], _smokeBuffer[o + 19]));
            }
            _smokeMm.VisibleInstanceCount = puffCount;
            _smokeNode.Visible = true;
        }
        else if (_smokeNode is not null)
        {
            _smokeNode.Visible = false;
        }

        if (flashCount > 0 && _flashMm is not null && _flashNode is not null)
        {
            for (int i = 0; i < flashCount; i++)
            {
                int o = i * FloatsPerInstance;
                float s = _flashBuffer[o + 0];
                var pos = new Vector3(_flashBuffer[o + 3], _flashBuffer[o + 7], _flashBuffer[o + 11]);
                _flashMm.SetInstanceTransform(i, new Transform3D(Basis.FromScale(new Vector3(s, s, s)), pos));
                _flashMm.SetInstanceColor(i, new Color(
                    _flashBuffer[o + 12], _flashBuffer[o + 13], _flashBuffer[o + 14], _flashBuffer[o + 15]));
            }
            _flashMm.VisibleInstanceCount = flashCount;
            _flashNode.Visible = true;
        }
        else if (_flashNode is not null)
        {
            _flashNode.Visible = false;
        }

        UpdateBuildingFireLights(SkyAtmosphereModel.Current.SunElevationDegrees);
    }

    private void RebuildPlan()
    {
        _planDirty = false;
        _lastPlanEast = _focusEast;
        _lastPlanNorth = _focusNorth;

        int candCount = 0;
        if (_streamer is not null)
        {
            candCount = _streamer.CollectSmokeCandidates(
                _focusEast, _focusNorth, PlumeRangeMeters, _candidateScratch);
        }
        else if (_state is not null)
        {
            candCount = CollectFallbackCandidates(_candidateScratch);
        }

        _planner.Plan(
            _candidateScratch.AsSpan(0, candCount),
            _focusEast,
            _focusNorth,
            PlumeRangeMeters,
            _emitterBuffer,
            out _emitterCount);

        for (int i = 0; i < _emitterCount; i++)
        {
            _emitterFrames[i].Valid = false;
        }
    }

    private int CollectFallbackCandidates(Span<SmokeCandidate> dest)
    {
        if (_state is null)
        {
            return 0;
        }

        int written = 0;
        Span<CellBuildingDamageSample> sampleScratch = stackalloc CellBuildingDamageSample[256];
        int activeCells = _state.ActiveCellCount;
        for (int c = 0; c < activeCells && written < dest.Length; c++)
        {
            ActiveCellSnapshotInfo info = _state.GetActiveCellInfo(c);
            double cellOriginE = info.CellX * WorldDestructionState.CellSizeMeters;
            double cellOriginN = info.CellY * WorldDestructionState.CellSizeMeters;
            int count = _state.CopyCellBuildingDamageSamples(info.CellX, info.CellY, sampleScratch);
            for (int i = 0; i < count && written < dest.Length; i++)
            {
                CellBuildingDamageSample s = sampleScratch[i];
                if (!s.HasLocalSubSector || (s.Flags.Fire != FireState.ActiveFire && s.Flags.Fire != FireState.Smouldering))
                {
                    continue;
                }

                int sx = s.SubSector & 0x0F;
                int sy = (s.SubSector >> 4) & 0x0F;
                double e = cellOriginE + (sx + 0.5) * WorldDestructionState.SubSectorSizeMeters;
                double n = cellOriginN + (sy + 0.5) * WorldDestructionState.SubSectorSizeMeters;
                double g = _map?.HeightAt(e, n) ?? 0.0;
                dest[written++] = new SmokeCandidate(
                    info.CellX, info.CellY, s.SubSector, e, n, g, 8.0f,
                    s.Flags.Stage, s.Flags.Fire, s.CanonicalId, IsLandmark: false);
            }
        }

        return written;
    }

    private void EmitSteadyPlume(
        in PlannedSmokeEmitter em,
        in EmitterFrameCache frame,
        ref int puffCount,
        ref int flashCount)
    {
        float seed = ((em.SeedId ^ (em.SeedId >> 27)) & 0xFFFFUL) / 65535.0f;
        bool activeFire = em.Fire == FireState.ActiveFire;
        int steps = activeFire
            ? (em.IsLandmark ? 22 : (em.IsCoalesced ? 18 : 14))
            : (em.IsLandmark ? 12 : 8);

        float baseH = MathF.Max(1.5f, em.TopHeightM * 0.58f);
        float colHeight = activeFire
            ? em.Scale * (em.IsLandmark ? 220.0f : (em.IsCoalesced ? 175.0f : 115.0f))
            : em.Scale * 80.0f;
        float period = 8.5f + seed * 3.5f;
        float startScale = (activeFire ? 8.5f : 5.5f) * em.Scale;
        float endScale = (activeFire ? 34.0f : 22.0f) * em.Scale;

        for (int k = 0; k < steps; k++)
        {
            if (puffCount >= MaxPlumePuffs)
            {
                break;
            }

            float phase = (float)(_time / period) + seed * 3.17f + k / (float)steps;
            float t = phase - MathF.Floor(phase);
            float rise = baseH + colHeight * MathF.Pow(t, 0.86f);
            float driftTime = t * 14.0f * em.Scale;
            float driftE = _windEastMs * MathF.Pow(t, 1.35f) * 8.5f * em.Scale;
            float driftN = _windNorthMs * MathF.Pow(t, 1.35f) * 8.5f * em.Scale;

            float swirlAngle = t * 7.2f + seed * 6.28318f + k * 1.13f;
            float swirlAmp = (1.6f + t * 10.5f) * em.Scale;
            driftE += MathF.Cos(swirlAngle) * swirlAmp;
            driftN += MathF.Sin(swirlAngle) * swirlAmp;

            Vector3 pos = frame.BasePos
                + frame.EastAxis * driftE
                + frame.NorthAxis * driftN
                + frame.UpAxis * rise;

            float scale = Mathf.Lerp(startScale, endScale, MathF.Pow(t, 0.62f));
            float puffSeed = Fract(seed * 13.37f + k * 0.618034f);
            float shaderAge = activeFire ? t : 0.24f + t * 0.74f;
            float opacity = activeFire
                ? (em.IsCoalesced || em.IsLandmark ? 0.90f : 0.82f)
                : 0.54f;

            WriteInstance(
                _smokeBuffer, ref puffCount, pos, scale,
                Color.Color8(255, 255, 255, 255),
                shaderAge, customG: 0.0f, puffSeed, opacity);
        }

        if (activeFire)
        {
            // Base fire / ember plumes (kind = 2 cooling fireball core) right above ruined roof.
            int flamePuffs = em.IsCoalesced || em.IsLandmark ? 3 : 2;
            for (int f = 0; f < flamePuffs && puffCount < MaxPlumePuffs; f++)
            {
                float fPhase = (float)(_time * 1.25) + seed * 5.0f + f * 0.37f;
                float ft = fPhase - MathF.Floor(fPhase);
                float fRise = baseH + ft * 12.0f * em.Scale + f * 1.8f;
                float fOff = (f - 0.5f) * 2.2f * em.Scale;
                Vector3 pos = frame.BasePos
                    + frame.EastAxis * (fOff * MathF.Cos(seed * 6.28f))
                    + frame.NorthAxis * (fOff * MathF.Sin(seed * 6.28f))
                    + frame.UpAxis * fRise;
                float fScale = (4.2f + f * 1.1f) * em.Scale * (0.85f + 0.25f * ft);
                float shaderAge = 0.05f + ft * 0.19f;
                WriteInstance(
                    _smokeBuffer, ref puffCount, pos, fScale,
                    Color.Color8(255, 255, 255, 255),
                    shaderAge, customG: 2.0f, Fract(seed + f * 0.29f), 0.92f);
            }

            if (flashCount < MaxFlashQuads)
            {
                float flicker = 0.78f + 0.22f * MathF.Sin((float)_time * 11.0f + seed * 29.0f);
                Vector3 glowPos = frame.BasePos + frame.UpAxis * (baseH + 4.0f * em.Scale);
                float glowScale = 22.0f * em.Scale * flicker;
                WriteInstance(
                    _flashBuffer, ref flashCount, glowPos, glowScale,
                    new Color(1.0f, 0.44f, 0.08f, 0.72f * flicker),
                    0.0f, 0.0f, seed, 1.0f);
            }
        }
    }

    private void EmitDetonationBurst(
        in DetonationBurst burst,
        double originE,
        double originN,
        ref int puffCount,
        ref int flashCount)
    {
        ComputeFrame(burst.EastM, burst.NorthM, burst.AltitudeM, originE, originN,
            out Vector3 basePos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

        float t = Math.Clamp(burst.Age / BurstDurationSeconds, 0.0f, 1.0f);
        float s = burst.BlastScale;

        // Brief bright detonation flash (0..0.42 s).
        if (burst.Age < 0.42f && flashCount < MaxFlashQuads)
        {
            float fFrac = burst.Age / 0.42f;
            float alpha = (1.0f - fFrac) * (1.0f - fFrac);
            float scale = Mathf.Lerp(14.0f, 38.0f, fFrac) * s;
            WriteInstance(
                _flashBuffer, ref flashCount,
                basePos + upAxis * (4.0f * s),
                scale,
                new Color(1.0f, 0.72f, 0.30f, 0.95f * alpha),
                fFrac, 0.0f, burst.Seed, 1.0f);
        }

        // Fireball cooling into soot + outward dust ring + rising mushroom puffs.
        for (int i = 0; i < 6 && puffCount < MaxPlumePuffs; i++)
        {
            float ang = burst.Seed * 6.28318f + i * 1.0472f;
            float r = (1.5f + t * 14.0f) * s;
            Vector3 pos = basePos
                + eastAxis * (MathF.Cos(ang) * r)
                + northAxis * (MathF.Sin(ang) * r)
                + upAxis * ((1.2f + t * 4.5f) * s);
            WriteInstance(
                _smokeBuffer, ref puffCount, pos,
                Mathf.Lerp(4.5f, 14.0f, MathF.Sqrt(t)) * s,
                Color.Color8(255, 255, 255, 255),
                t, customG: 1.0f, Fract(burst.Seed + i * 0.17f), 0.78f);
        }

        for (int i = 0; i < 4 && puffCount < MaxPlumePuffs; i++)
        {
            float ang = burst.Seed * 12.56f + i * 1.57f;
            float spread = (1.0f + t * 6.0f) * s;
            float rise = (2.0f + t * 46.0f + i * 4.0f) * s;
            Vector3 pos = basePos
                + eastAxis * (MathF.Cos(ang) * spread + _windEastMs * t * 3.0f)
                + northAxis * (MathF.Sin(ang) * spread + _windNorthMs * t * 3.0f)
                + upAxis * rise;
            float kind = (i < 2 && t < 0.35f) ? 2.0f : 0.0f;
            WriteInstance(
                _smokeBuffer, ref puffCount, pos,
                Mathf.Lerp(5.5f, 18.0f, MathF.Pow(t, 0.6f)) * s,
                Color.Color8(255, 255, 255, 255),
                t, kind, Fract(burst.Seed + 0.5f + i * 0.23f), 0.88f);
        }
    }

    private void ComputeFrame(
        double eastM,
        double northM,
        double groundYM,
        double originE,
        double originN,
        out Vector3 basePos,
        out Vector3 eastAxis,
        out Vector3 northAxis,
        out Vector3 upAxis)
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
        northAxis = Vector3.Forward; // (0, 0, -1) in Godot = +north
        upAxis = Vector3.Up;
    }

    private static void WriteInstance(
        float[] buffer,
        ref int count,
        Vector3 pos,
        float scale,
        Color color,
        float customR,
        float customG,
        float customB,
        float customA)
    {
        int o = count * FloatsPerInstance;
        buffer[o + 0] = scale; buffer[o + 1] = 0.0f;  buffer[o + 2] = 0.0f;  buffer[o + 3] = pos.X;
        buffer[o + 4] = 0.0f;  buffer[o + 5] = scale; buffer[o + 6] = 0.0f;  buffer[o + 7] = pos.Y;
        buffer[o + 8] = 0.0f;  buffer[o + 9] = 0.0f;  buffer[o + 10] = scale; buffer[o + 11] = pos.Z;
        buffer[o + 12] = color.R; buffer[o + 13] = color.G; buffer[o + 14] = color.B; buffer[o + 15] = color.A;
        buffer[o + 16] = customR; buffer[o + 17] = customG; buffer[o + 18] = customB; buffer[o + 19] = customA;
        count++;
    }

    private void EnsureResources()
    {
        if (_smokeNode is not null)
        {
            return;
        }

        _smokeMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
        };
        _smokeMaterial.SetShaderParameter("steady_plume", true);
        var smokeQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _smokeMaterial,
        };
        var bounds = new Aabb(new Vector3(-30_000f, -2_000f, -30_000f), new Vector3(60_000f, 10_000f, 60_000f));
        _smokeBuffer = new float[MaxPlumePuffs * FloatsPerInstance];
        _smokeMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxPlumePuffs,
            VisibleInstanceCount = 0,
            Mesh = smokeQuad,
            CustomAabb = bounds,
        };
        _smokeNode = new MultiMeshInstance3D
        {
            Name = "StructureSmokePlumes",
            Multimesh = _smokeMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_smokeNode);

        var flashShader = new Shader { Code = RadialFlashShaderCode };
        _flashMaterial = new ShaderMaterial { Shader = flashShader };
        var flashQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _flashMaterial,
        };
        _flashBuffer = new float[MaxFlashQuads * FloatsPerInstance];
        _flashMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxFlashQuads,
            VisibleInstanceCount = 0,
            Mesh = flashQuad,
            CustomAabb = bounds,
        };
        _flashNode = new MultiMeshInstance3D
        {
            Name = "StructureFireFlashes",
            Multimesh = _flashMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_flashNode);

        for (int i = 0; i < MaxFireLights; i++)
        {
            var light = new OmniLight3D
            {
                Name = $"StructureFireLight{i}",
                LightColor = new Color(1.0f, 0.45f, 0.10f),
                LightEnergy = 0.0f,
                OmniRange = 48.0f,
                OmniAttenuation = 1.35f,
                ShadowEnabled = false,
                Visible = false,
            };
            AddChild(light);
            _fireLights[i] = light;
        }
    }

    private void UpdatePlumeLighting()
    {
        if (_smokeMaterial is null)
        {
            return;
        }

        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        _smokeMaterial.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _smokeMaterial.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
        _smokeMaterial.SetShaderParameter(SunEnergyParam, state.DirectionalLightEnergy);
        _smokeMaterial.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
        _smokeMaterial.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
    }

    private void UpdateBuildingFireLights(float sunElevationDeg)
    {
        if (CombatLightingModel.ComputeNightFactor(sunElevationDeg) <= 0.0f || _emitterCount == 0)
        {
            HideFireLights();
            return;
        }

        Camera3D? cam = GetViewport()?.GetCamera3D();
        if (cam is null)
        {
            HideFireLights();
            return;
        }

        Vector3 camPos = cam.GlobalPosition;
        float maxDistSq = CombatLightingModel.BuildingFireMaxRangeM * CombatLightingModel.BuildingFireMaxRangeM;
        int selected = 0;
        for (int s = 0; s < MaxFireLights; s++)
        {
            _nearestFireIndices[s] = -1;
            _nearestFireDistSq[s] = maxDistSq;
        }

        for (int i = 0; i < _emitterCount; i++)
        {
            ref readonly PlannedSmokeEmitter em = ref _emitterBuffer[i];
            if (em.Fire != FireState.ActiveFire)
            {
                continue;
            }

            ref readonly EmitterFrameCache frame = ref _emitterFrames[i];
            if (!frame.Valid)
            {
                continue;
            }

            float baseH = MathF.Max(1.5f, em.TopHeightM * 0.58f);
            Vector3 lightPos = frame.BasePos + frame.UpAxis * (baseH + 4.5f * em.Scale);
            float distSq = camPos.DistanceSquaredTo(lightPos);
            if (distSq >= maxDistSq)
            {
                continue;
            }

            int insertAt = -1;
            if (selected < MaxFireLights)
            {
                insertAt = selected++;
            }
            else if (distSq < _nearestFireDistSq[MaxFireLights - 1])
            {
                insertAt = MaxFireLights - 1;
            }

            if (insertAt >= 0)
            {
                while (insertAt > 0 && distSq < _nearestFireDistSq[insertAt - 1])
                {
                    _nearestFireIndices[insertAt] = _nearestFireIndices[insertAt - 1];
                    _nearestFireDistSq[insertAt] = _nearestFireDistSq[insertAt - 1];
                    insertAt--;
                }
                _nearestFireIndices[insertAt] = i;
                _nearestFireDistSq[insertAt] = distSq;
            }
        }

        int activeCount = 0;
        for (int s = 0; s < MaxFireLights; s++)
        {
            OmniLight3D? light = _fireLights[s];
            if (light is null)
            {
                continue;
            }

            if (s < selected)
            {
                int emIdx = _nearestFireIndices[s];
                ref readonly PlannedSmokeEmitter em = ref _emitterBuffer[emIdx];
                ref readonly EmitterFrameCache frame = ref _emitterFrames[emIdx];
                float distM = MathF.Sqrt(_nearestFireDistSq[s]);
                float seed = ((em.SeedId ^ (em.SeedId >> 27)) & 0xFFFFUL) / 65535.0f;
                float fireIntensity = em.IsLandmark
                    ? 1.0f
                    : (em.IsCoalesced ? 0.92f : Math.Clamp(0.68f * em.Scale + 0.14f, 0.55f, 0.90f));
                CombatLightingModel.CombatLightSample sample = CombatLightingModel.ComputeBuildingFireLight(
                    sunElevationDeg,
                    fireIntensity,
                    distM,
                    _time + seed * 17.3);

                if (sample.Active)
                {
                    float baseH = MathF.Max(1.5f, em.TopHeightM * 0.58f);
                    light.Position = frame.BasePos + frame.UpAxis * (baseH + 4.5f * em.Scale);
                    light.LightColor = new Color(sample.R, sample.G, sample.B);
                    light.LightEnergy = sample.Energy;
                    light.OmniRange = sample.RangeM * Math.Clamp(em.Scale, 0.85f, 1.45f);
                    if (!light.Visible)
                    {
                        light.Visible = true;
                    }
                    activeCount++;
                    continue;
                }
            }

            if (light.Visible)
            {
                light.Visible = false;
                light.LightEnergy = 0.0f;
            }
        }

        ActiveFireLights = activeCount;
        _anyFireLightVisible = activeCount > 0;
    }

    private void HideFireLights()
    {
        if (!_anyFireLightVisible)
        {
            ActiveFireLights = 0;
            return;
        }

        for (int i = 0; i < MaxFireLights; i++)
        {
            OmniLight3D? light = _fireLights[i];
            if (light is not null && light.Visible)
            {
                light.Visible = false;
                light.LightEnergy = 0.0f;
            }
        }

        ActiveFireLights = 0;
        _anyFireLightVisible = false;
    }

    private void HideNodes()
    {
        VisiblePlumePuffs = 0;
        VisibleFlashQuads = 0;
        if (_smokeNode is not null) _smokeNode.Visible = false;
        if (_flashNode is not null) _flashNode.Visible = false;
        HideFireLights();
    }

    private void UnbindEvents()
    {
        if (_state is not null)
        {
            _state.CellUpdated -= OnCellUpdated;
            _state.LandmarksUpdated -= OnLandmarksUpdated;
        }

        if (_sync is not null)
        {
            _sync.BlockSummarySynced -= OnBlockSummarySynced;
            _sync.DetonationReceived -= OnDetonationReceived;
        }
    }

    private void OnCellUpdated(int cellX, int cellY, uint rev) => _planDirty = true;
    private void OnLandmarksUpdated(uint rev) => _planDirty = true;
    private void OnBlockSummarySynced(NetStructureBlockSummary summary) => _planDirty = true;

    private void OnDetonationReceived(NetStructureDetonation det)
    {
        Vec3 grid = det.Position;
        if (det.IsEcef && Globe is { } globe)
        {
            grid = globe.GridAt(GlobeGeodesy.FromEcef(det.Position));
        }

        int slot = _burstCursor;
        _burstCursor = (_burstCursor + 1) % MaxDetonationBursts;
        _bursts[slot] = new DetonationBurst
        {
            Active = true,
            EastM = grid.X,
            NorthM = grid.Y,
            AltitudeM = grid.Z,
            BlastScale = Math.Clamp(det.DamageRadiusM / 15.0f, 0.55f, 2.0f),
            Age = 0.0f,
            Seed = NextFloat(),
        };
    }

    private float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FF_FFFFu) / 16777216.0f;
    }

    private static float Fract(float v) => v - MathF.Floor(v);
}
