using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Unified, pooled, zero-allocation WW2 bomb/rocket/drop-tank detonation renderer (spec 0057).
/// Serves local player stores, AI formations, and remote multiplayer <see cref="NetStructureDetonation"/>
/// events identically across flat and <c>--globe</c> tangent frames using bulk
/// <see cref="MultiMesh.Buffer"/> uploads only (never per-frame <c>SetInstanceTransform</c>).
/// Driven explicitly once per rendered frame (<c>SetProcess(false)</c>).
/// </summary>
public sealed partial class DetonationFxSystem : Node3D
{
    public const int MaxPendingEvents = 64;
    public const int MaxActiveSlots = 32;
    public const int MaxPlumes = 2048;
    public const int MaxCoreFlashQuads = 128;
    public const int MaxFlashLights = 6;

    internal const int FloatsPerInstance = 20; // 12 row-major 3x4 + 4 color + 4 custom

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly StringName FireUnderGlowParam = "fire_underglow";
    private static readonly StringName FireTimeParam = "fire_time";
    private static readonly StringName NightFactorParam = "night_factor";
    private static readonly StringName UsePaletteTintParam = "use_palette_tint";
    private static readonly StringName WindLeanParam = "wind_lean";

    private struct PendingEvent
    {
        public DetonationEvent Event;
        public bool IsEcef;
    }

    internal struct DetonationSlot
    {
        public bool Active;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public Vector3 BasePos;
        public Vector3 EastAxis;
        public Vector3 NorthAxis;
        public Vector3 UpAxis;
        public double CachedOriginE;
        public double CachedOriginN;
        public long CachedEpoch;
        public bool FrameValid;

        public DetonationEvent Event;
        public DetonationFxProfile Profile;
        public double Age;
        public double TotalLifetime;
        public float EmitAccum;
        public float Seed;
        public bool IsRemote;
        public bool WaterSpawned;
    }

    internal struct PlumeParticle
    {
        public bool Active;
        public int SlotIndex;
        public Vector3 LocalPos; // tangent frame (X=East, Y=Up, Z=North)
        public Vector3 LocalVel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Drag;
        public float Buoyancy;
        public float CurlFreq;
        public float CurlPhase;
        public float CurlAmp;
        public float Kind; // 0 = smoke, 1 = dust skirt, 2 = fireball->soot core, 3 = aluminized Al2O3
        public float Seed;
        public float Opacity;
        public float ColorR;
        public float ColorG;
        public float ColorB;
        public bool IsCap;
    }

    private readonly PendingEvent[] _pending = new PendingEvent[MaxPendingEvents];
    private int _pendingCount;

    private readonly DetonationSlot[] _slots = new DetonationSlot[MaxActiveSlots];
    private readonly PlumeParticle[] _plumes = new PlumeParticle[MaxPlumes];
    private int _plumeCursor;

    private int _maxSlotsBudget = MaxActiveSlots;
    private int _maxPlumesBudget = MaxPlumes;
    private int _maxLightsBudget = MaxFlashLights;
    private bool _enableWilsonDome = true;

    private ShaderMaterial? _plumeMaterial;
    private MultiMesh? _plumeMm;
    private MultiMeshInstance3D? _plumeNode;
    private float[] _plumeBuffer = Array.Empty<float>();

    private ShaderMaterial? _flashMaterial;
    private MultiMesh? _flashMm;
    private MultiMeshInstance3D? _flashNode;
    private float[] _flashBuffer = Array.Empty<float>();

    private readonly OmniLight3D?[] _lights = new OmniLight3D?[MaxFlashLights];
    private readonly int[] _lightSlotIdx = new int[MaxFlashLights];
    private readonly float[] _lightScore = new float[MaxFlashLights];

    private RenderOrigin? _origin;
    private DetonationSurfaceClassifier _classifier = new();
    private double _fxTime;
    private double _lastWindSpeed = double.NaN;
    private double _lastWindDir = double.NaN;
    private float _windEastMs = 2.0f;
    private float _windNorthMs = 0.8f;
    private WorldSurfaceWeatherState _surfaceWeather;
    private double _relativeHumidity = 0.62;
    private uint _rng = 0x57B0_1944u;
    private bool _resourcesBuilt;

    private Vector3 _lastSunDir = new(float.NaN, 0f, 0f);
    private Color _lastSunColor;
    private float _lastSunEnergy = float.NaN;
    private Color _lastSkyHorizon;
    private Color _lastSkyTop;

    // Close-range blast impulse accumulator (read by Main.CameraFxAndCinema only when shake is enabled).
    public Vector3 LastBlastImpulseLocal { get; private set; }
    public double LastBlastImpulseAgeSec { get; private set; } = 999.0;

    internal GlobeRender? Globe { get; set; }
    public DetonationAudio? Audio { get; set; }
    public int ActiveSlotCount { get; private set; }
    public int VisiblePlumeCount { get; private set; }
    public int VisibleFlashCount { get; private set; }
    public int ActiveLightCount { get; private set; }

    public DetonationSurfaceClassifier SurfaceClassifier => _classifier;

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

    public void ConfigureClassifier(
        ITerrainSource? heightmap,
        WaterMask? waterMask,
        ForestStreamer? forests,
        AirfieldSurface? airfieldSurface,
        string? weatherPresetName)
    {
        _classifier.Configure(heightmap, waterMask, forests, airfieldSurface, weatherPresetName);
    }

    public void SetQualityPreset(GraphicsQualityPreset preset)
    {
        switch (preset)
        {
            case GraphicsQualityPreset.Low:
                _maxSlotsBudget = 16;
                _maxPlumesBudget = 960;
                _maxLightsBudget = 2;
                _enableWilsonDome = false;
                break;
            case GraphicsQualityPreset.Medium:
                _maxSlotsBudget = 24;
                _maxPlumesBudget = 1440;
                _maxLightsBudget = 4;
                _enableWilsonDome = true;
                break;
            default:
                _maxSlotsBudget = MaxActiveSlots;
                _maxPlumesBudget = MaxPlumes;
                _maxLightsBudget = MaxFlashLights;
                _enableWilsonDome = true;
                break;
        }
        SetQualityPresetPartial(preset);
        SetQualityPresetDebris(preset);
    }

    public void SetWind(double speedMs, double directionFromDeg)
    {
        if (speedMs == _lastWindSpeed && directionFromDeg == _lastWindDir)
        {
            return;
        }

        _lastWindSpeed = speedMs;
        _lastWindDir = directionFromDeg;
        double blowRad = (directionFromDeg + 180.0) * Math.PI / 180.0;
        double clamped = Math.Clamp(speedMs, 0.0, 28.0);
        _windEastMs = (float)(Math.Sin(blowRad) * clamped);
        _windNorthMs = (float)(Math.Cos(blowRad) * clamped);
    }

    public void SetWeatherState(in WorldSurfaceWeatherState weather, double relativeHumidity01, string? presetName = null)
    {
        _surfaceWeather = weather;
        _relativeHumidity = Math.Clamp(double.IsFinite(relativeHumidity01) ? relativeHumidity01 : 0.55, 0.0, 1.0);
        if (presetName is not null)
        {
            _classifier.UpdateDesertFlag(presetName);
        }
    }

    public void ResetAll()
    {
        _pendingCount = 0;
        Array.Clear(_slots);
        Array.Clear(_plumes);
        _plumeCursor = 0;
        ActiveSlotCount = 0;
        VisiblePlumeCount = 0;
        VisibleFlashCount = 0;
        ActiveLightCount = 0;
        LastBlastImpulseLocal = Vector3.Zero;
        LastBlastImpulseAgeSec = 999.0;
        HideBaseNodes();
        ResetPartial();
        ResetShockwaves();
        ResetDebris();
        ResetWaterPlumes();
        ResetCraters();
        ResetSecondaryFires();
    }

    /// <summary>Drains all explosive and non-explosive FX events emitted on the latest sim tick (0 B).</summary>
    public void CaptureStores(StoreSystem? stores, bool isEcef)
    {
        if (stores is null)
        {
            return;
        }

        int detCount = stores.DetonationCount;
        for (int i = 0; i < detCount; i++)
        {
            DetonationEvent evt = stores.DetonationAt(i);
            EnqueueEvent(in evt, isEcef);
        }

        int fxCount = stores.ImpactFxCount;
        for (int i = 0; i < fxCount; i++)
        {
            DetonationEvent evt = stores.ImpactFxAt(i);
            EnqueueEvent(in evt, isEcef);
        }
    }

    public void EnqueueEvent(in DetonationEvent evt, bool isEcef = false)
    {
        if (_pendingCount >= MaxPendingEvents)
        {
            return;
        }

        _pending[_pendingCount++] = new PendingEvent { Event = evt, IsEcef = isEcef };
    }

    public void EnqueueNetDetonation(in NetStructureDetonation det)
    {
        var evt = new DetonationEvent(
            det.Position,
            det.DamageRadiusM,
            det.ExplosiveMassKg,
            det.Warhead,
            det.Filler,
            det.Medium,
            FuzeDelaySeconds: det.IsBuriedOrInterior ? 0.12 : 0.0,
            ImpactVelocity: det.ImpactDirection * 120.0,
            IsBuriedOrInterior: det.IsBuriedOrInterior,
            FuelMassKg: det.FuelMassKg,
            EventKind: det.EventKind);
        EnqueueEvent(in evt, det.IsEcef);
    }

    public void UpdateFx(double delta, RenderOrigin origin, Vector3 cameraPos)
    {
        EnsureResources();
        if (_origin != origin)
        {
            SetRenderOrigin(origin);
        }
        if (_origin is not null && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        _fxTime += dt;
        LastBlastImpulseAgeSec += dt;

        // 1. Drain newly queued events from physics ticks / net sync.
        for (int i = 0; i < _pendingCount; i++)
        {
            SpawnSlot(in _pending[i].Event, _pending[i].IsEcef, origin, cameraPos);
        }
        _pendingCount = 0;

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        long epoch = origin.Epoch;
        double originE = origin.East;
        double originN = origin.North;

        int activeSlots = 0;
        int flashCount = 0;
        for (int i = 0; i < _maxSlotsBudget; i++)
        {
            ref DetonationSlot s = ref _slots[i];
            if (!s.Active)
            {
                continue;
            }

            if (!s.FrameValid || s.CachedEpoch != epoch || s.CachedOriginE != originE || s.CachedOriginN != originN)
            {
                ComputeFrame(s.EastM, s.NorthM, s.AltitudeM, originE, originN,
                    out s.BasePos, out s.EastAxis, out s.NorthAxis, out s.UpAxis);
                s.CachedEpoch = epoch;
                s.CachedOriginE = originE;
                s.CachedOriginN = originN;
                s.FrameValid = true;
            }

            s.Age += dt;
            if (s.Age >= s.TotalLifetime)
            {
                s.Active = false;
                continue;
            }

            activeSlots++;
            if (s.Profile.PlumeEmitSeconds > 0.0 && s.Age < s.Profile.PlumeEmitSeconds)
            {
                EmitColumnSmoke(i, ref s, dt, cameraPos);
            }

            EmitLayer1FlashAndCore(in s, sunElev, ref flashCount);
        }

        ActiveSlotCount = activeSlots;

        bool anyPlumes = false;
        int plumeCount = UpdatePlumes(dt, sunElev, ref anyPlumes);
        VisiblePlumeCount = plumeCount;
        VisibleFlashCount = flashCount;

        if (activeSlots > 0 || anyPlumes)
        {
            UpdateLightingUniforms(sunElev);
        }

        CommitPool(_plumeMm, _plumeNode, _plumeBuffer, plumeCount);
        CommitPool(_flashMm, _flashNode, _flashBuffer, flashCount);
        UpdateFlashLights(activeSlots, sunElev);

        UpdatePartials(dt, sunElev, origin, cameraPos, activeSlots);
        UpdateShockwaves(activeSlots);
        UpdateDebris(dt, sunElev);
        UpdateWaterPlumes(dt, sunElev, activeSlots);
        UpdateCraters(origin);
        UpdateSecondaryFires(dt, sunElev, origin);
    }

    private void SpawnSlot(in DetonationEvent rawEvt, bool isEcef, RenderOrigin origin, Vector3 cameraPos)
    {
        double eastM = rawEvt.Position.X;
        double northM = rawEvt.Position.Y;
        double altM = rawEvt.Position.Z;
        if (isEcef && origin.Globe is { } globe)
        {
            Vec3 grid = globe.GridAt(GlobeGeodesy.FromEcef(rawEvt.Position));
            eastM = grid.X;
            northM = grid.Y;
            altM = grid.Z;
        }

        ImpactMediumKind medium = _classifier.Classify(rawEvt.Medium, eastM, northM, altM, in _surfaceWeather);
        DetonationEvent evt = rawEvt with { Medium = medium };

        bool isCoastal = _classifier.IsCoastalAt(eastM, northM, altM);
        double effHumidity = DetonationFxModel.ComputeAmbientRelativeHumidity(
            _surfaceWeather.Wetness > 0.05 ? _surfaceWeather.Wetness : 0.0,
            SkyAtmosphereModel.Current.OvercastFactor,
            _surfaceWeather.Wetness,
            _classifier.IsDesertRegion,
            isCoastal);
        // Honor caller-supplied higher humidity override if present.
        if (_relativeHumidity > effHumidity)
        {
            effHumidity = _relativeHumidity;
        }

        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, effHumidity);

        int idx = AllocateSlot();
        ref DetonationSlot s = ref _slots[idx];
        s = default;
        s.Active = true;
        s.EastM = eastM;
        s.NorthM = northM;
        s.AltitudeM = altM;
        s.Event = evt;
        s.Profile = profile;
        s.Seed = NextFloat();
        s.TotalLifetime = ComputeSlotLifetime(in profile);
        ComputeFrame(eastM, northM, altM, origin.East, origin.North,
            out s.BasePos, out s.EastAxis, out s.NorthAxis, out s.UpAxis);
        s.CachedEpoch = origin.Epoch;
        s.CachedOriginE = origin.East;
        s.CachedOriginN = origin.North;
        s.FrameValid = true;

        float distM = cameraPos.DistanceTo(s.BasePos);
        if (profile.ShockwaveScourRadiusM > 0.0 && distM < Math.Max(profile.ShockwaveScourRadiusM * 2.5, 120.0))
        {
            float strength = (float)Math.Clamp(
                (1.0 - distM / Math.Max(profile.ShockwaveScourRadiusM * 2.5, 120.0))
                * Math.Clamp(profile.CubeRootYield / 5.0, 0.25, 2.2), 0.0, 1.8);
            Vector3 away = (cameraPos - s.BasePos).Normalized();
            LastBlastImpulseLocal = away * strength + Vector3.Up * (strength * 0.4f);
            LastBlastImpulseAgeSec = 0.0;
        }

        Audio?.Trigger(in evt, in profile, s.BasePos);
        if (profile.IsWater)
        {
            SpawnWaterBurstPartial(idx, in s);
            return;
        }

        SpawnCoreAndSkirtParticles(idx, in s, distM);
        SpawnSlotPartials(idx, ref s, distM);
        SpawnDebrisBurst(idx, in s, distM);
        SpawnCraterForSlot(in s);
        MaybeSpawnSecondaryFire(in s);
    }

    private static double ComputeSlotLifetime(in DetonationFxProfile p)
    {
        double life = Math.Max(p.PlumeLifetimeSec + p.PlumeEmitSeconds, p.FireballDurationSec + 1.5);
        life = Math.Max(life, p.ShockwaveDurationSec + 1.0);
        life = Math.Max(life, p.WaterFoamLifeSec + 1.0);
        return Math.Max(life, 4.0);
    }

    private int AllocateSlot()
    {
        for (int i = 0; i < _maxSlotsBudget; i++)
        {
            if (!_slots[i].Active)
            {
                return i;
            }
        }

        int oldest = 0;
        double maxAge = _slots[0].Age;
        for (int i = 1; i < _maxSlotsBudget; i++)
        {
            if (_slots[i].Age > maxAge)
            {
                maxAge = _slots[i].Age;
                oldest = i;
            }
        }
        return oldest;
    }

    private void SpawnCoreAndSkirtParticles(int slotIdx, in DetonationSlot s, float distM)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        float lodScale = distM > 3000.0f ? 0.50f : 1.0f;
        float scaleRef = (float)Math.Max(p.CubeRootYield, 0.65);

        // 1. Short-lived soot-quenched fireball core (kind = 2).
        if (p.FireballDiameterM > 0.2 && p.FireballDurationSec > 0.05)
        {
            int coreCount = Math.Max(4, (int)MathF.Round((p.IsFuelFire ? 18 : 14) * lodScale));
            float coreDia = (float)p.FireballDiameterM;
            for (int i = 0; i < coreCount; i++)
            {
                float theta = NextFloat() * Mathf.Tau;
                float elev = 0.22f + NextFloat() * 1.15f;
                float cosE = MathF.Cos(elev);
                float r = (0.10f + NextFloat() * 0.28f) * coreDia;
                float spd = (0.6f + NextFloat() * 1.4f) * coreDia / (float)Math.Max(p.FireballDurationSec, 0.25);
                SpawnPlume(
                    slotIdx,
                    new Vector3(MathF.Cos(theta) * r, (0.18f + NextFloat() * 0.34f) * coreDia, MathF.Sin(theta) * r),
                    new Vector3(MathF.Cos(theta) * cosE * spd * 0.35f, MathF.Sin(elev) * spd * 0.45f, MathF.Sin(theta) * cosE * spd * 0.35f),
                    lifetime: (float)p.FireballDurationSec * (0.78f + NextFloat() * 0.42f),
                    startScale: coreDia * (0.48f + NextFloat() * 0.25f) * (lodScale < 0.7f ? 1.35f : 1.0f),
                    endScale: coreDia * (0.95f + NextFloat() * 0.45f),
                    drag: 1.9f,
                    buoyancy: p.IsFuelFire ? 2.8f : 1.9f,
                    curlFreq: 0.9f + NextFloat() * 0.7f,
                    curlAmp: 0.45f * scaleRef,
                    kind: 2.0f,
                    opacity: 0.92f,
                    p.FireCoreRgb,
                    isCap: false);
            }
        }

        // 2. Surface-tinted base ejecta/dust skirt (kind = 1).
        if (p.PlumeCapRadiusM > 0.5 || p.EventKindIsKinetic(in s.Event))
        {
            int skirtBase = p.EventKindIsKinetic(in s.Event) ? 10 : 28;
            int skirtCount = Math.Max(6, (int)MathF.Round(skirtBase * lodScale));
            float skirtR = p.EventKindIsKinetic(in s.Event) ? 2.2f : Math.Max(3.0f, (float)p.PlumeCapRadiusM * 0.32f);
            float coneMin = (float)(p.EjectaConeMinDeg * Math.PI / 180.0);
            float coneMax = (float)(p.EjectaConeMaxDeg * Math.PI / 180.0);
            for (int i = 0; i < skirtCount; i++)
            {
                float theta = NextFloat() * Mathf.Tau;
                float elev = i < skirtCount / 2
                    ? 0.08f + NextFloat() * 0.36f
                    : Mathf.Lerp(coneMin, coneMax, NextFloat());
                float cosE = MathF.Cos(elev);
                float spd = (2.8f + NextFloat() * 5.2f) * scaleRef * (p.EventKindIsKinetic(in s.Event) ? 0.8f : 1.15f);
                SpawnPlume(
                    slotIdx,
                    new Vector3(MathF.Cos(theta) * skirtR * NextFloat(), 0.4f + NextFloat() * 1.1f * scaleRef, MathF.Sin(theta) * skirtR * NextFloat()),
                    new Vector3(MathF.Cos(theta) * cosE * spd, MathF.Sin(elev) * spd, MathF.Sin(theta) * cosE * spd),
                    lifetime: p.EventKindIsKinetic(in s.Event) ? (1.6f + NextFloat() * 1.4f) : (4.2f + NextFloat() * 3.8f) * Math.Clamp(scaleRef / 3.0f, 0.7f, 2.2f),
                    startScale: Math.Max(1.8f, skirtR * 0.42f) * (lodScale < 0.7f ? 1.4f : 1.0f),
                    endScale: Math.Max(5.0f, skirtR * 1.55f),
                    drag: 1.30f,
                    buoyancy: -2.4f,
                    curlFreq: 0.55f + NextFloat() * 0.55f,
                    curlAmp: 0.55f * scaleRef,
                    kind: 1.0f,
                    opacity: 0.74f + NextFloat() * 0.16f,
                    p.DustLit,
                    isCap: false);
            }
        }

        // 3. Initial rising plume cap seed puffs.
        if (p.PlumeHeightM > 1.0 && p.PlumeLifetimeSec > 0.5)
        {
            int capCount = Math.Max(8, (int)MathF.Round(24 * lodScale));
            float capR = (float)p.PlumeCapRadiusM;
            float kind = p.HasAluminizedStreaks ? 3.0f : 0.0f;
            for (int i = 0; i < capCount; i++)
            {
                float theta = NextFloat() * Mathf.Tau;
                float r = capR * (0.08f + NextFloat() * 0.25f);
                float riseSpd = (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 0.30, 3.0)) * (0.85f + NextFloat() * 0.35f);
                SpawnPlume(
                    slotIdx,
                    new Vector3(MathF.Cos(theta) * r, (0.4f + NextFloat() * 1.8f) * scaleRef, MathF.Sin(theta) * r),
                    new Vector3(MathF.Cos(theta) * riseSpd * 0.22f, riseSpd, MathF.Sin(theta) * riseSpd * 0.22f),
                    lifetime: (float)p.PlumeLifetimeSec * (0.72f + NextFloat() * 0.28f),
                    startScale: Math.Max(2.2f, capR * 0.34f) * (lodScale < 0.7f ? 1.45f : 1.0f),
                    endScale: Math.Max(7.0f, capR * 1.05f),
                    drag: 0.42f,
                    buoyancy: (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 1.8, 12.0)),
                    curlFreq: 0.48f + NextFloat() * 0.52f,
                    curlAmp: Math.Max(0.4f, capR * 0.09f),
                    kind: kind,
                    opacity: 0.84f + NextFloat() * 0.12f,
                    p.SmokeLit,
                    isCap: true);
            }
        }
    }

    private void EmitColumnSmoke(int slotIdx, ref DetonationSlot s, float dt, Vector3 cameraPos)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (p.PlumeHeightM <= 1.0)
        {
            return;
        }

        float distM = cameraPos.DistanceTo(s.BasePos);
        float lodScale = distM > 3000.0f ? 0.45f : 1.0f;
        float frac = (float)Math.Clamp(s.Age / Math.Max(p.PlumeEmitSeconds, 0.5), 0.0, 1.0);
        float rate = Mathf.Lerp(16.0f, 4.5f, frac) * lodScale;
        s.EmitAccum += dt * rate;

        float capR = (float)p.PlumeCapRadiusM;
        float stemR = Math.Max(1.0f, capR * 0.24f);
        float kind = p.HasAluminizedStreaks ? 3.0f : 0.0f;
        while (s.EmitAccum >= 1.0f)
        {
            s.EmitAccum -= 1.0f;
            float theta = NextFloat() * Mathf.Tau;
            float r = stemR * NextFloat();
            float riseSpd = (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 0.42, 4.0))
                * Mathf.Lerp(1.0f, 0.45f, frac) * (0.85f + NextFloat() * 0.30f);
            SpawnPlume(
                slotIdx,
                new Vector3(MathF.Cos(theta) * r, 0.6f + NextFloat() * 1.4f, MathF.Sin(theta) * r),
                new Vector3(MathF.Cos(theta) * riseSpd * 0.10f, riseSpd, MathF.Sin(theta) * riseSpd * 0.10f),
                lifetime: (float)p.PlumeLifetimeSec * Mathf.Lerp(0.75f, 0.48f, frac),
                startScale: Math.Max(1.8f, stemR * 1.35f) * (lodScale < 0.7f ? 1.45f : 1.0f),
                endScale: Math.Max(5.5f, capR * 0.78f),
                drag: 0.38f,
                buoyancy: (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 2.4, 15.0)),
                curlFreq: 0.55f + NextFloat() * 0.55f,
                curlAmp: Math.Max(0.35f, capR * 0.07f),
                kind: kind,
                opacity: Mathf.Lerp(0.84f, 0.42f, frac),
                p.SmokeLit,
                isCap: frac < 0.45f);
        }
    }

    private void EmitLayer1FlashAndCore(in DetonationSlot s, float sunElev, ref int flashCount)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (p.FlashDurationSec > 0.0 && s.Age < p.FlashDurationSec * 2.2 && flashCount < MaxCoreFlashQuads)
        {
            float fFrac = (float)(s.Age / (p.FlashDurationSec * 2.2));
            float size = (float)Math.Max(p.FireballDiameterM * 1.55, p.FlashRadiusM * 0.30)
                * Mathf.Lerp(0.75f, 1.35f, fFrac);
            float intensity = (1.0f - fFrac) * (1.0f - fFrac)
                * (1.0f + 0.6f * CombatLightingModel.ComputeNightFactor(sunElev));
            Vector3 pos = s.BasePos + s.UpAxis * (size * 0.28f);
            WriteInstance(
                _flashBuffer, ref flashCount, pos,
                s.EastAxis * size, s.UpAxis * size, s.NorthAxis * size,
                (float)p.FlashRgb.R, (float)p.FlashRgb.G, (float)p.FlashRgb.B, 1.0f,
                fFrac * 0.35f, 1.0f, s.Seed, Math.Clamp(intensity * 1.45f, 0.0f, 3.0f));
        }
    }

    private void SpawnPlume(
        int slotIdx,
        Vector3 localPos,
        Vector3 localVel,
        float lifetime,
        float startScale,
        float endScale,
        float drag,
        float buoyancy,
        float curlFreq,
        float curlAmp,
        float kind,
        float opacity,
        DetonationColorRgb tint,
        bool isCap)
    {
        int idx = _plumeCursor;
        _plumeCursor = (_plumeCursor + 1) % _maxPlumesBudget;
        _plumes[idx] = new PlumeParticle
        {
            Active = true,
            SlotIndex = slotIdx,
            LocalPos = localPos,
            LocalVel = localVel,
            Age = 0.0f,
            Lifetime = Math.Max(0.2f, lifetime),
            StartScale = startScale,
            EndScale = endScale,
            Drag = drag,
            Buoyancy = buoyancy,
            CurlFreq = curlFreq,
            CurlPhase = NextFloat() * Mathf.Tau,
            CurlAmp = curlAmp,
            Kind = kind,
            Seed = NextFloat(),
            Opacity = opacity,
            ColorR = (float)tint.R,
            ColorG = (float)tint.G,
            ColorB = (float)tint.B,
            IsCap = isCap,
        };
    }

    private int UpdatePlumes(float dt, float sunElev, ref bool anyActive)
    {
        int visible = 0;
        for (int i = 0; i < _plumes.Length; i++)
        {
            ref PlumeParticle pt = ref _plumes[i];
            if (!pt.Active)
            {
                continue;
            }

            pt.Age += dt;
            int slotIdx = pt.SlotIndex;
            if (pt.Age >= pt.Lifetime || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                pt.Active = false;
                continue;
            }

            anyActive = true;
            ref readonly DetonationSlot s = ref _slots[slotIdx];
            if (dt > 0.0f)
            {
                StepPlumeKinematics(ref pt, in s, dt);
            }

            float normAge = Math.Clamp(pt.Age / pt.Lifetime, 0.0f, 1.0f);
            float scale = Mathf.Lerp(pt.StartScale, pt.EndScale, MathF.Pow(normAge, 0.56f));
            Vector3 worldPos = s.BasePos
                + s.EastAxis * pt.LocalPos.X
                + s.UpAxis * pt.LocalPos.Y
                + s.NorthAxis * pt.LocalPos.Z;

            float underGlow = (pt.Kind < 0.5f || pt.Kind > 2.5f) && s.Profile.FireballDurationSec > 0.0
                ? Math.Clamp(
                    TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(sunElev, (float)s.Age, normAge)
                    / TurbulentFireFxModel.MaxUnderGlow, 0.0f, 1.0f)
                : 0.0f;

            if (visible < MaxPlumes)
            {
                WriteInstance(
                    _plumeBuffer, ref visible, worldPos,
                    new Vector3(scale, 0.0f, 0.0f),
                    new Vector3(0.0f, scale, 0.0f),
                    new Vector3(0.0f, 0.0f, scale),
                    pt.ColorR, pt.ColorG, pt.ColorB, underGlow,
                    normAge, pt.Kind, pt.Seed, pt.Opacity);
            }
        }
        return visible;
    }

    private void StepPlumeKinematics(ref PlumeParticle pt, in DetonationSlot s, float dt)
    {
        float damp = MathF.Exp(-pt.Drag * dt);
        pt.LocalVel *= damp;

        // Buoyancy decays smoothly as the plume approaches stabilized top height.
        float targetH = Math.Max(8.0f, (float)s.Profile.PlumeHeightM);
        float hFrac = Math.Clamp(pt.LocalPos.Y / targetH, 0.0f, 1.25f);
        if (pt.Buoyancy > 0.0f)
        {
            float buoyDecay = Math.Max(0.0f, 1.0f - hFrac * 0.88f);
            pt.LocalVel.Y += pt.Buoyancy * buoyDecay * dt;
        }
        else
        {
            pt.LocalVel.Y += pt.Buoyancy * dt;
        }

        // Toroidal-vortex mushroom cap roll-over (Step 8 upgrades cleanly in place here).
        if (pt.IsCap && hFrac > 0.52f && s.Profile.PlumeCapRadiusM > 2.0)
        {
            float capR = (float)s.Profile.PlumeCapRadiusM;
            float rx = pt.LocalPos.X;
            float rz = pt.LocalPos.Z;
            float rad = MathF.Sqrt(rx * rx + rz * rz);
            float invRad = rad > 0.25f ? 1.0f / rad : 0.0f;
            float dirX = rad > 0.25f ? rx * invRad : MathF.Cos(pt.Seed * Mathf.Tau);
            float dirZ = rad > 0.25f ? rz * invRad : MathF.Sin(pt.Seed * Mathf.Tau);
            float rollStrength = Math.Clamp((hFrac - 0.52f) * 2.2f, 0.0f, 1.0f) * capR * 0.16f;
            if (rad < capR * 0.82f)
            {
                pt.LocalVel.X += dirX * rollStrength * dt;
                pt.LocalVel.Z += dirZ * rollStrength * dt;
                if (hFrac > 0.88f)
                {
                    pt.LocalVel.Y -= rollStrength * 0.45f * dt;
                }
            }
            else
            {
                // Curl down and tuck back inward underneath the outer rim.
                pt.LocalVel.Y -= rollStrength * 0.72f * dt;
                pt.LocalVel.X -= dirX * rollStrength * 0.45f * dt;
                pt.LocalVel.Z -= dirZ * rollStrength * 0.45f * dt;
            }
        }

        // Altitude-dependent weather wind advection & shear.
        float windFactor = pt.Kind < 0.5f || pt.Kind > 2.5f
            ? (1.0f + 0.85f * Math.Min(Math.Max(0.0f, pt.LocalPos.Y) / 120.0f, 1.5f))
            : 0.22f;
        float windRamp = Math.Min(pt.Age * 0.25f, 1.0f);

        float swirl1 = pt.Age * pt.CurlFreq + pt.CurlPhase;
        float swirl2 = pt.Age * (pt.CurlFreq * 2.07f) - pt.Seed * Mathf.Tau;
        float curlW = Math.Min(1.0f, pt.Age * 0.7f) * pt.CurlAmp;
        float curlX = MathF.Cos(swirl1) * curlW + MathF.Sin(swirl2) * (curlW * 0.42f);
        float curlZ = MathF.Sin(swirl1) * curlW + MathF.Cos(swirl2) * (curlW * 0.42f);

        pt.LocalPos.X += (pt.LocalVel.X + curlX + _windEastMs * windFactor * windRamp) * dt;
        pt.LocalPos.Y += pt.LocalVel.Y * dt;
        pt.LocalPos.Z += (pt.LocalVel.Z + curlZ + _windNorthMs * windFactor * windRamp) * dt;

        if (pt.Kind > 0.5f && pt.Kind < 1.5f && pt.LocalPos.Y < 0.35f)
        {
            pt.LocalPos.Y = 0.35f;
            if (pt.LocalVel.Y < 0.0f)
            {
                pt.LocalVel.Y = -pt.LocalVel.Y * 0.12f;
            }
        }
    }

    private void UpdateFlashLights(int activeSlots, float sunElev)
    {
        if (activeSlots == 0)
        {
            HideLights();
            return;
        }

        int selected = 0;
        for (int s = 0; s < _maxLightsBudget; s++)
        {
            _lightSlotIdx[s] = -1;
            _lightScore[s] = 0.0f;
        }

        float nightBoost = 1.0f + 1.25f * CombatLightingModel.ComputeNightFactor(sunElev);
        for (int i = 0; i < _maxSlotsBudget; i++)
        {
            ref readonly DetonationSlot slot = ref _slots[i];
            if (!slot.Active || slot.Profile.FlashPeakEnergy <= 0.0)
            {
                continue;
            }

            double lightWindow = Math.Max(slot.Profile.FlashDurationSec * 5.0, slot.Profile.FireballDurationSec * 1.1);
            if (slot.Age >= lightWindow)
            {
                continue;
            }

            float k = (float)(slot.Age / lightWindow);
            float falloff = (1.0f - k) * (1.0f - k);
            float energy = (float)slot.Profile.FlashPeakEnergy * falloff * nightBoost;
            if (energy < 0.15f)
            {
                continue;
            }

            int insertAt = -1;
            if (selected < _maxLightsBudget)
            {
                insertAt = selected++;
            }
            else if (energy > _lightScore[_maxLightsBudget - 1])
            {
                insertAt = _maxLightsBudget - 1;
            }

            if (insertAt >= 0)
            {
                while (insertAt > 0 && energy > _lightScore[insertAt - 1])
                {
                    _lightSlotIdx[insertAt] = _lightSlotIdx[insertAt - 1];
                    _lightScore[insertAt] = _lightScore[insertAt - 1];
                    insertAt--;
                }
                _lightSlotIdx[insertAt] = i;
                _lightScore[insertAt] = energy;
            }
        }

        int active = 0;
        for (int l = 0; l < MaxFlashLights; l++)
        {
            OmniLight3D? light = _lights[l];
            if (light is null) continue;
            if (l < selected)
            {
                ref readonly DetonationSlot slot = ref _slots[_lightSlotIdx[l]];
                float h = Math.Max(3.0f, (float)slot.Profile.FireballDiameterM * 0.45f);
                light.Position = slot.BasePos + slot.UpAxis * h;
                light.LightColor = new Color((float)slot.Profile.FlashRgb.R, (float)slot.Profile.FlashRgb.G, (float)slot.Profile.FlashRgb.B);
                light.LightEnergy = Math.Clamp(_lightScore[l], 0.0f, 36.0f);
                light.OmniRange = Math.Clamp((float)slot.Profile.FlashRadiusM, 24.0f, 280.0f);
                if (!light.Visible) light.Visible = true;
                active++;
            }
            else if (light.Visible)
            {
                light.Visible = false;
                light.LightEnergy = 0.0f;
            }
        }
        ActiveLightCount = active;
    }

    private void HideLights()
    {
        if (ActiveLightCount == 0) return;
        for (int i = 0; i < MaxFlashLights; i++)
        {
            if (_lights[i] is { Visible: true } light)
            {
                light.Visible = false;
                light.LightEnergy = 0.0f;
            }
        }
        ActiveLightCount = 0;
    }

    private void HideBaseNodes()
    {
        if (_plumeNode is not null) _plumeNode.Visible = false;
        if (_plumeMm is not null) _plumeMm.VisibleInstanceCount = 0;
        if (_flashNode is not null) _flashNode.Visible = false;
        if (_flashMm is not null) _flashMm.VisibleInstanceCount = 0;
        HideLights();
    }

    private void EnsureResources()
    {
        if (_resourcesBuilt)
        {
            return;
        }
        _resourcesBuilt = true;
        var bounds = new Aabb(new Vector3(-30_000f, -2_000f, -30_000f), new Vector3(60_000f, 12_000f, 60_000f));

        _plumeMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
            RenderPriority = 2,
        };
        _plumeMaterial.SetShaderParameter(FireUnderGlowParam, TurbulentFireFxModel.MaxUnderGlow);
        _plumeMaterial.SetShaderParameter(UsePaletteTintParam, true);
        _plumeBuffer = new float[MaxPlumes * FloatsPerInstance];
        _plumeMm = CreateMultiMesh(MaxPlumes, new QuadMesh { Size = Vector2.One, Material = _plumeMaterial }, bounds);
        _plumeNode = CreateMultiMeshNode("DetonationPlumes", _plumeMm, bounds);
        AddChild(_plumeNode);

        _flashMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 4,
        };
        _flashBuffer = new float[MaxCoreFlashQuads * FloatsPerInstance];
        _flashMm = CreateMultiMesh(MaxCoreFlashQuads, new QuadMesh { Size = Vector2.One, Material = _flashMaterial }, bounds);
        _flashNode = CreateMultiMeshNode("DetonationFlashes", _flashMm, bounds);
        AddChild(_flashNode);

        for (int i = 0; i < MaxFlashLights; i++)
        {
            var light = new OmniLight3D
            {
                Name = $"DetonationFlashLight{i}",
                LightColor = new Color(1.0f, 0.86f, 0.56f),
                LightEnergy = 0.0f,
                OmniRange = 64.0f,
                OmniAttenuation = 1.45f,
                ShadowEnabled = false,
                Visible = false,
            };
            AddChild(light);
            _lights[i] = light;
        }

        EnsurePartialResources(bounds);
        EnsureShockwaveResources(bounds);
        EnsureDebrisResources(bounds);
        EnsureWaterResources(bounds);
        EnsureCraterResources(bounds);
        EnsureSecondaryFireResources(bounds);
    }

    private void UpdateLightingUniforms(float sunElev)
    {
        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        var sunDir = new Vector3(sx, sy, sz);
        Color sunCol = SkyAtmosphereApplier.ToColor(state.DirectionalLightColor);
        float sunEn = state.DirectionalLightEnergy;
        Color skyHor = SkyAtmosphereApplier.ToColor(state.SkyHorizonColor);
        Color skyTop = SkyAtmosphereApplier.ToColor(state.SkyTopColor);

        bool sunChanged = sunDir != _lastSunDir || sunCol != _lastSunColor || sunEn != _lastSunEnergy
            || skyHor != _lastSkyHorizon || skyTop != _lastSkyTop;
        if (sunChanged)
        {
            _lastSunDir = sunDir;
            _lastSunColor = sunCol;
            _lastSunEnergy = sunEn;
            _lastSkyHorizon = skyHor;
            _lastSkyTop = skyTop;
            if (_plumeMaterial is not null)
            {
                _plumeMaterial.SetShaderParameter(SunDirParam, sunDir);
                _plumeMaterial.SetShaderParameter(SunColorParam, sunCol);
                _plumeMaterial.SetShaderParameter(SunEnergyParam, sunEn);
                _plumeMaterial.SetShaderParameter(SkyHorizonParam, skyHor);
                _plumeMaterial.SetShaderParameter(SkyTopParam, skyTop);
            }
            UpdatePartialSunUniforms(sunDir, sunCol, sunEn, skyHor, skyTop);
            UpdateShockwaveSunUniforms(sunDir, sunCol, sunEn, skyHor, skyTop);
            UpdateDebrisSunUniforms(sunDir, sunCol, sunEn, skyHor, skyTop);
            UpdateWaterSunUniforms(sunDir, sunCol, sunEn, skyHor, skyTop);
            UpdateCraterSunUniforms(sunDir, sunCol, sunEn, skyHor, skyTop);
        }

        if (_flashMaterial is not null)
        {
            _flashMaterial.SetShaderParameter(FireTimeParam, (float)(_fxTime % 1000.0));
            _flashMaterial.SetShaderParameter(NightFactorParam, CombatLightingModel.ComputeNightFactor(sunElev));
            _flashMaterial.SetShaderParameter(WindLeanParam, new Vector2(_windEastMs, _windNorthMs));
        }
    }

    internal static MultiMesh CreateMultiMesh(int count, Mesh mesh, Aabb bounds) => new()
    {
        TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
        UseColors = true,
        UseCustomData = true,
        InstanceCount = count,
        VisibleInstanceCount = 0,
        Mesh = mesh,
        CustomAabb = bounds,
    };

    internal static MultiMeshInstance3D CreateMultiMeshNode(string name, MultiMesh mm, Aabb bounds) => new()
    {
        Name = name,
        Multimesh = mm,
        CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        CustomAabb = bounds,
        Visible = false,
    };

    internal static void CommitPool(MultiMesh? mm, MultiMeshInstance3D? node, float[] buffer, int count)
    {
        if (mm is null || node is null)
        {
            return;
        }

        if (count <= 0)
        {
            mm.VisibleInstanceCount = 0;
            node.Visible = false;
            return;
        }

        mm.Buffer = buffer;
        mm.VisibleInstanceCount = count;
        node.Visible = true;
    }

    /// <summary>Row-major 3x4 + Color + CustomData (20 floats/instance, Godot 4.7 MultiMesh.Buffer layout).</summary>
    internal static void WriteInstance(
        float[] buffer,
        ref int count,
        Vector3 pos,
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
        buffer[o + 0] = bx.X; buffer[o + 1] = by.X; buffer[o + 2] = bz.X; buffer[o + 3] = pos.X;
        buffer[o + 4] = bx.Y; buffer[o + 5] = by.Y; buffer[o + 6] = bz.Y; buffer[o + 7] = pos.Y;
        buffer[o + 8] = bx.Z; buffer[o + 9] = by.Z; buffer[o + 10] = bz.Z; buffer[o + 11] = pos.Z;
        buffer[o + 12] = colR; buffer[o + 13] = colG; buffer[o + 14] = colB; buffer[o + 15] = colA;
        buffer[o + 16] = custR; buffer[o + 17] = custG; buffer[o + 18] = custB; buffer[o + 19] = custA;
        count++;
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
        northAxis = Vector3.Forward;
        upAxis = Vector3.Up;
    }

    internal float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FF_FFFFu) * (1.0f / 16777216.0f);
    }

    // Extension hooks implemented by partial classes in Steps 6–11.
    partial void EnsurePartialResources(Aabb bounds);
    partial void SetQualityPresetPartial(GraphicsQualityPreset preset);
    partial void ResetPartial();
    partial void SpawnSlotPartials(int slotIdx, ref DetonationSlot s, float distM);
    partial void SpawnWaterBurstPartial(int slotIdx, in DetonationSlot s);
    partial void UpdatePartials(float dt, float sunElev, RenderOrigin origin, Vector3 cameraPos, int activeSlots);
    partial void UpdatePartialSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop);

    partial void EnsureShockwaveResources(Aabb bounds);
    partial void ResetShockwaves();
    partial void UpdateShockwaves(int activeSlots);
    partial void UpdateShockwaveSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop);

    partial void EnsureDebrisResources(Aabb bounds);
    partial void SetQualityPresetDebris(GraphicsQualityPreset preset);
    partial void ResetDebris();
    partial void SpawnDebrisBurst(int slotIdx, in DetonationSlot s, float distM);
    partial void UpdateDebris(float dt, float sunElev);
    partial void UpdateDebrisSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop);

    partial void EnsureWaterResources(Aabb bounds);
    partial void ResetWaterPlumes();
    partial void UpdateWaterPlumes(float dt, float sunElev, int activeSlots);
    partial void UpdateWaterSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop);

    partial void EnsureCraterResources(Aabb bounds);
    partial void ResetCraters();
    partial void SpawnCraterForSlot(in DetonationSlot s);
    partial void UpdateCraters(RenderOrigin origin);
    partial void UpdateCraterSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop);

    partial void EnsureSecondaryFireResources(Aabb bounds);
    partial void ResetSecondaryFires();
    partial void MaybeSpawnSecondaryFire(in DetonationSlot s);
    partial void UpdateSecondaryFires(float dt, float sunElev, RenderOrigin origin);
}

internal static class DetonationFxProfileExtensions
{
    public static bool EventKindIsKinetic(this in DetonationFxProfile _, in DetonationEvent evt) =>
        evt.EventKind == DetonationEventKind.KineticImpact;
}
