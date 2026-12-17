using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Pooled, coalesced WWII fire/smoke plume and detonation flash renderer (spec 0022 D5.2).
/// Combines <c>smoke_plume.gdshader</c> (billowing cauliflower smoke with warm amber throat
/// under-lighting) and <c>structure_fire.gdshader</c> (domain-warped licking flame tongues
/// and rising ember sparks) across just two <see cref="MultiMeshInstance3D"/> draw calls,
/// enforcing <c>&lt;= 24</c> emitters per 2 km cell via <see cref="StructureDamageFxPlanner"/>
/// with zero per-frame allocations.
/// </summary>
public sealed partial class StructureDamageFx : Node3D
{
    public const int MaxVisibleEmitters = 128;
    public const int MaxPlumePuffs = 2304;
    public const int MaxFlashQuads = 384;
    public const int MaxDetonationBursts = 32;
    public const int MaxFireLights = 4;
    public const double PlumeRangeMeters = 16_000.0;

    private const int FloatsPerInstance = 20; // 12 transform + 4 colour + 4 custom
    private const double RefocusPlanMeters = 150.0;
    private const float BurstDurationSeconds = 5.5f;
    private const float BurstFireballSeconds = 1.65f;

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly StringName FireUnderGlowParam = "fire_underglow";
    private static readonly StringName FireTimeParam = "fire_time";
    private static readonly StringName NightFactorParam = "night_factor";
    private static readonly StringName WindLeanParam = "wind_lean";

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
    private readonly ulong[] _segTrackIds = new ulong[16];
    private readonly ushort[] _segTrackStages = new ushort[16];
    private int _segTrackCount;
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
        SetProcess(_state is not null || _sync is not null);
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
            _state.SegmentedMutated += OnSegmentedMutated;
        }
        _segTrackCount = 0;

        if (_sync is not null)
        {
            _sync.BlockSummarySynced += OnBlockSummarySynced;
            _sync.DetonationReceived += OnDetonationReceived;
        }

        _planDirty = true;
        SetProcess(_state is not null || _sync is not null);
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
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        UpdatePlumeLighting(sunElev);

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

            EmitSteadyPlume(in em, in frame, sunElev, ref puffCount, ref flashCount);
        }

        // 2. Cosmetic detonation fireballs & dust/soot bursts.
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

            EmitDetonationBurst(in _bursts[b], originE, originN, sunElev, ref puffCount, ref flashCount);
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
                _smokeMm.SetInstanceColor(i, new Color(
                    _smokeBuffer[o + 12], _smokeBuffer[o + 13], _smokeBuffer[o + 14], _smokeBuffer[o + 15]));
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
                var basis = new Basis(
                    new Vector3(_flashBuffer[o + 0], _flashBuffer[o + 1], _flashBuffer[o + 2]),
                    new Vector3(_flashBuffer[o + 4], _flashBuffer[o + 5], _flashBuffer[o + 6]),
                    new Vector3(_flashBuffer[o + 8], _flashBuffer[o + 9], _flashBuffer[o + 10]));
                var pos = new Vector3(_flashBuffer[o + 3], _flashBuffer[o + 7], _flashBuffer[o + 11]);
                _flashMm.SetInstanceTransform(i, new Transform3D(basis, pos));
                _flashMm.SetInstanceColor(i, new Color(
                    _flashBuffer[o + 12], _flashBuffer[o + 13], _flashBuffer[o + 14], _flashBuffer[o + 15]));
                _flashMm.SetInstanceCustomData(i, new Color(
                    _flashBuffer[o + 16], _flashBuffer[o + 17], _flashBuffer[o + 18], _flashBuffer[o + 19]));
            }
            _flashMm.VisibleInstanceCount = flashCount;
            _flashNode.Visible = true;
        }
        else if (_flashNode is not null)
        {
            _flashNode.Visible = false;
        }

        UpdateBuildingFireLights(sunElev);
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
            candCount = _streamer.CollectSegmentedSmokeCandidates(
                _focusEast, _focusNorth, PlumeRangeMeters, _candidateScratch, candCount);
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
        float sunElev,
        ref int puffCount,
        ref int flashCount)
    {
        float seed = ((em.SeedId ^ (em.SeedId >> 27)) & 0xFFFFUL) / 65535.0f;
        bool activeFire = em.Fire == FireState.ActiveFire;
        bool richPlume = em.IsCoalesced || em.IsLandmark;
        int steps = activeFire
            ? (em.IsLandmark ? 26 : (em.IsCoalesced ? 22 : 18))
            : (em.IsLandmark ? 14 : 10);

        float smokeBaseH = MathF.Max(1.5f, em.TopHeightM * 0.44f);
        if (activeFire)
        {
            // Grounded multi-layered turbulent licking flame tongues inside the ruined footprint.
            int tongueCount = richPlume ? 3 : 2;
            float primaryWidth = 7.6f * em.Scale;
            for (int layer = 0; layer < tongueCount && flashCount < MaxFlashQuads; layer++)
            {
                TurbulentFireFxModel.FlameTongueSample flame = TurbulentFireFxModel.ComputeFlameTongue(
                    em.Scale, em.TopHeightM, sunElev, seed, _time,
                    isDetonation: false, detonationAgeFrac: 0.0f, tongueLayer: layer);
                if (!flame.Active)
                {
                    continue;
                }

                if (layer == 0)
                {
                    primaryWidth = flame.WidthM;
                    // Anchor smoke throat directly inside the upper flame tips so smoke billows out seamlessly.
                    smokeBaseH = MathF.Max(1.8f, flame.CenterOffsetYM + flame.HeightM * 0.08f);
                }

                Vector3 lateralOffset = Vector3.Zero;
                if (layer > 0)
                {
                    float ang = seed * 6.2831853f + (layer == 1 ? 0.9f : 3.9f);
                    float rad = primaryWidth * (layer == 1 ? 0.24f : 0.28f);
                    lateralOffset = frame.EastAxis * (MathF.Cos(ang) * rad)
                        + frame.NorthAxis * (MathF.Sin(ang) * rad);
                }

                Vector3 flamePos = frame.BasePos + lateralOffset + frame.UpAxis * flame.CenterOffsetYM;
                WriteOrientedInstance(
                    _flashBuffer, ref flashCount, flamePos,
                    frame.EastAxis * flame.WidthM,
                    frame.UpAxis * flame.HeightM,
                    frame.NorthAxis * flame.WidthM,
                    Colors.White,
                    flame.BurstAgeFrac, flame.AspectStretch, flame.PhaseSeed, flame.Intensity);
            }
        }

        float colHeight = activeFire
            ? em.Scale * (em.IsLandmark ? 220.0f : (em.IsCoalesced ? 175.0f : 120.0f))
            : em.Scale * 82.0f;

        for (int k = 0; k < steps; k++)
        {
            if (puffCount >= MaxPlumePuffs)
            {
                break;
            }

            TurbulentFireFxModel.SmokePuffSample puff = TurbulentFireFxModel.ComputeSteadySmokePuff(
                k, steps, em.Scale, smokeBaseH, colHeight, seed, _time,
                _windEastMs, _windNorthMs, activeFire, richPlume, sunElev);

            Vector3 pos = frame.BasePos
                + frame.EastAxis * puff.DriftEastM
                + frame.NorthAxis * puff.DriftNorthM
                + frame.UpAxis * puff.RiseM;

            float underGlowNorm = Math.Clamp(puff.UnderGlow / TurbulentFireFxModel.MaxUnderGlow, 0.0f, 1.0f);
            WriteInstance(
                _smokeBuffer, ref puffCount, pos, puff.ScaleM,
                new Color(underGlowNorm, 1.0f, 1.0f, 1.0f),
                puff.ShaderAge, customG: 0.0f, puff.PuffSeed, puff.Opacity);
        }
    }

    private void EmitDetonationBurst(
        in DetonationBurst burst,
        double originE,
        double originN,
        float sunElev,
        ref int puffCount,
        ref int flashCount)
    {
        ComputeFrame(burst.EastM, burst.NorthM, burst.AltitudeM, originE, originN,
            out Vector3 basePos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

        float t = Math.Clamp(burst.Age / BurstDurationSeconds, 0.0f, 1.0f);
        float s = burst.BlastScale;

        // Turbulent blast fireball & licking flame tongues (0..1.65 s).
        if (burst.Age < BurstFireballSeconds)
        {
            float fFrac = burst.Age / BurstFireballSeconds;
            for (int layer = 0; layer < 2 && flashCount < MaxFlashQuads; layer++)
            {
                TurbulentFireFxModel.FlameTongueSample flame = TurbulentFireFxModel.ComputeFlameTongue(
                    s, 0.0f, sunElev, burst.Seed, _time,
                    isDetonation: true, detonationAgeFrac: fFrac, tongueLayer: layer);
                if (!flame.Active)
                {
                    continue;
                }

                Vector3 offset = Vector3.Zero;
                if (layer > 0)
                {
                    float ang = burst.Seed * 6.2831853f + 1.9f;
                    float rad = 2.6f * s;
                    offset = eastAxis * (MathF.Cos(ang) * rad) + northAxis * (MathF.Sin(ang) * rad);
                }

                WriteOrientedInstance(
                    _flashBuffer, ref flashCount,
                    basePos + offset + upAxis * flame.CenterOffsetYM,
                    eastAxis * flame.WidthM,
                    upAxis * flame.HeightM,
                    northAxis * flame.WidthM,
                    Colors.White,
                    flame.BurstAgeFrac, flame.AspectStretch, flame.PhaseSeed, flame.Intensity);
            }
        }

        // Outward dust/debris skirt.
        for (int i = 0; i < 6 && puffCount < MaxPlumePuffs; i++)
        {
            float ang = burst.Seed * 6.2831853f + i * 1.0472f;
            float r = (1.5f + t * 14.0f) * s;
            Vector3 pos = basePos
                + eastAxis * (MathF.Cos(ang) * r)
                + northAxis * (MathF.Sin(ang) * r)
                + upAxis * ((1.2f + t * 4.5f) * s);
            WriteInstance(
                _smokeBuffer, ref puffCount, pos,
                Mathf.Lerp(4.8f, 15.0f, MathF.Sqrt(t)) * s,
                new Color(0.0f, 1.0f, 1.0f, 1.0f),
                t, customG: 1.0f, Fract(burst.Seed + i * 0.17f), 0.78f);
        }

        // Rising turbulent soot mushroom column with warm throat under-lighting.
        for (int i = 0; i < 6 && puffCount < MaxPlumePuffs; i++)
        {
            float ang = burst.Seed * 12.56f + i * 1.0472f;
            float spread = (1.2f + t * 7.0f) * s;
            float rise = (2.0f + t * 48.0f + i * 3.2f) * s;
            Vector3 pos = basePos
                + eastAxis * (MathF.Cos(ang) * spread + _windEastMs * t * 3.0f)
                + northAxis * (MathF.Sin(ang) * spread + _windNorthMs * t * 3.0f)
                + upAxis * rise;
            float kind = (i < 2 && t < 0.30f) ? 2.0f : 0.0f;
            float ug = kind < 0.5f
                ? Math.Clamp(
                    TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(sunElev, burst.Age, t * 0.65f)
                    / TurbulentFireFxModel.MaxUnderGlow, 0.0f, 1.0f)
                : 0.0f;
            WriteInstance(
                _smokeBuffer, ref puffCount, pos,
                Mathf.Lerp(6.2f, 20.0f, MathF.Pow(t, 0.6f)) * s,
                new Color(ug, 1.0f, 1.0f, 1.0f),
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

    private static void WriteOrientedInstance(
        float[] buffer,
        ref int count,
        Vector3 pos,
        Vector3 col0,
        Vector3 col1,
        Vector3 col2,
        Color color,
        float customR,
        float customG,
        float customB,
        float customA)
    {
        int o = count * FloatsPerInstance;
        buffer[o + 0] = col0.X; buffer[o + 1] = col0.Y; buffer[o + 2] = col0.Z; buffer[o + 3] = pos.X;
        buffer[o + 4] = col1.X; buffer[o + 5] = col1.Y; buffer[o + 6] = col1.Z; buffer[o + 7] = pos.Y;
        buffer[o + 8] = col2.X; buffer[o + 9] = col2.Y; buffer[o + 10] = col2.Z; buffer[o + 11] = pos.Z;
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
            RenderPriority = 2,
        };
        _smokeMaterial.SetShaderParameter("steady_plume", true);
        _smokeMaterial.SetShaderParameter(FireUnderGlowParam, TurbulentFireFxModel.MaxUnderGlow);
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

        _flashMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 3,
        };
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

    private void UpdatePlumeLighting(float sunElevationDeg)
    {
        if (_smokeMaterial is not null)
        {
            SkyAtmosphereState state = SkyAtmosphereModel.Current;
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            _smokeMaterial.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
            _smokeMaterial.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
            _smokeMaterial.SetShaderParameter(SunEnergyParam, state.DirectionalLightEnergy);
            _smokeMaterial.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
            _smokeMaterial.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
        }

        if (_flashMaterial is not null)
        {
            _flashMaterial.SetShaderParameter(FireTimeParam, (float)(_time % 1000.0));
            _flashMaterial.SetShaderParameter(NightFactorParam, CombatLightingModel.ComputeNightFactor(sunElevationDeg));
            _flashMaterial.SetShaderParameter(WindLeanParam, new Vector2(_windEastMs, _windNorthMs));
        }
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
            _state.SegmentedMutated -= OnSegmentedMutated;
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

    private void OnSegmentedMutated(SegmentedStructureSnapshot snap)
    {
        _planDirty = true;
        int trackIdx = -1;
        for (int i = 0; i < _segTrackCount; i++)
        {
            if (_segTrackIds[i] == snap.CanonicalId)
            {
                trackIdx = i;
                break;
            }
        }

        ushort prevStages = trackIdx >= 0 ? _segTrackStages[trackIdx] : (ushort)0;
        if (trackIdx >= 0)
        {
            _segTrackStages[trackIdx] = snap.StageBits;
        }
        else if (_segTrackCount < _segTrackIds.Length)
        {
            _segTrackIds[_segTrackCount] = snap.CanonicalId;
            _segTrackStages[_segTrackCount] = snap.StageBits;
            _segTrackCount++;
        }

        bool newlyCollapsed = false;
        for (int s = 0; s < snap.SectionCount; s++)
        {
            int shift = s * 2;
            int prevRaw = (prevStages >> shift) & 0b11;
            if (prevRaw < (int)SectionStage.Collapsed && snap.StageAt(s) == SectionStage.Collapsed)
            {
                newlyCollapsed = true;
                break;
            }
        }

        if (newlyCollapsed
            && _streamer is not null
            && _streamer.TryGetLandmarkPosition(snap.CanonicalId, out double eastM, out double northM, out float heightM))
        {
            double groundZ = _map?.HeightAt(eastM, northM) ?? 0.0;
            int slot = _burstCursor;
            _burstCursor = (_burstCursor + 1) % MaxDetonationBursts;
            _bursts[slot] = new DetonationBurst
            {
                Active = true,
                EastM = eastM,
                NorthM = northM,
                AltitudeM = groundZ + heightM * 0.45,
                BlastScale = 1.6f,
                Age = BurstFireballSeconds,
                Seed = NextFloat(),
            };
        }
    }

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
