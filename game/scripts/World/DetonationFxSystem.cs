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
/// Unified, pooled, zero-allocation WW2 bomb/rocket/drop-tank detonation renderer (spec 0057 / 0088).
/// Serves local player stores, AI formations, and remote multiplayer <see cref="NetStructureDetonation"/>
/// events identically across flat and <c>--globe</c> tangent frames using bulk
/// <see cref="RenderingServer.MultimeshSetBuffer"/> uploads only (zero per-frame allocations).
/// Driven explicitly once per rendered frame (<c>SetProcess(false)</c>).
/// </summary>
public sealed partial class DetonationFxSystem : Node3D
{
    public const int MaxPendingEvents = 64;
    public const int MaxActiveSlots = 48;
    public const int MaxPlumes = 3072;
    public const int MaxCoreFlashQuads = 128;

    internal const int FloatsPerInstance = 20; // 12 row-major 3x4 + 4 color + 4 custom
    private const int TrigLutSize = 256;
    private const int TrigLutMask = TrigLutSize - 1;
    private const float RadToLutIndex = TrigLutSize / Mathf.Tau;

    private static readonly float[] SinLut = BuildTrigLut(isCos: false);
    private static readonly float[] CosLut = BuildTrigLut(isCos: true);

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
        public bool NearWater;
    }

    internal struct PlumeParticle
    {
        public int SlotIndex;
        public float Lx, Ly, Lz;
        public float Vx, Vy, Vz;
        public float Age;
        public float InvLifetime;
        public float StartScale;
        public float DeltaScale;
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
        public bool IsStem;
    }

    private readonly PendingEvent[] _pending = new PendingEvent[MaxPendingEvents];
    private int _pendingCount;

    private readonly DetonationSlot[] _slots = new DetonationSlot[MaxActiveSlots];
    private readonly PlumeParticle[] _plumes = new PlumeParticle[MaxPlumes];
    private readonly float[] _slotTargetH = new float[MaxActiveSlots];
    private readonly float[] _slotCapR = new float[MaxActiveSlots];
    private readonly float[] _slotUnderGlowBase = new float[MaxActiveSlots];
    private int _activePlumeCount;
    private int _plumeEvictCursor;
    private int _pendingBatchHint;

    private GraphicsQualityPreset _qualityPreset = GraphicsQualityPreset.High;
    private int _maxSlotsBudget = 32;
    private int _maxPlumesBudget = 2048; // ADR-0042 High cap
    private int _maxLightsBudget = 6;
    private bool _enableWilsonDome = true;

    private ShaderMaterial? _plumeMaterial;
    private MultiMesh? _plumeMm;
    private Rid _plumeMmRid;
    private MultiMeshInstance3D? _plumeNode;
    private float[] _plumeBuffer = Array.Empty<float>();

    private ShaderMaterial? _flashMaterial;
    private MultiMesh? _flashMm;
    private Rid _flashMmRid;
    private MultiMeshInstance3D? _flashNode;
    private float[] _flashBuffer = Array.Empty<float>();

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

    private double _lastCoastalE = double.NaN;
    private double _lastCoastalN = double.NaN;
    private bool _lastCoastalResult;

    private Vector3 _lastSunDir = new(float.NaN, 0f, 0f);
    private Color _lastSunColor;
    private float _lastSunEnergy = float.NaN;
    private Color _lastSkyHorizon;
    private Color _lastSkyTop;

    // Close-range blast impulse accumulator (updated at physical shock-front arrival; read by
    // Main.CameraFxAndCinema strictly when GameSettings.CockpitCameraShakeEnabled is true).
    public Vector3 LastBlastImpulseLocal { get; private set; }
    public double LastBlastImpulseAgeSec { get; private set; } = 999.0;

    public bool BypassClassifierForShowcase { get; set; }
    public double ShowcaseHumidityOverride { get; set; } = -1.0;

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
        _lastCoastalE = double.NaN;
    }

    public void SetQualityPreset(GraphicsQualityPreset preset)
    {
        _qualityPreset = preset;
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
            case GraphicsQualityPreset.High:
                _maxSlotsBudget = 32;
                _maxPlumesBudget = 2048;
                _maxLightsBudget = 6;
                _enableWilsonDome = true;
                break;
            default: // Ultra
                _maxSlotsBudget = MaxActiveSlots;
                _maxPlumesBudget = MaxPlumes;
                _maxLightsBudget = MaxFlashLights;
                _enableWilsonDome = true;
                break;
        }
        ResizePoolCapacity(_plumeMm, ref _plumeBuffer, _maxPlumesBudget);
        if (_activePlumeCount > _maxPlumesBudget) _activePlumeCount = _maxPlumesBudget;
        RefractionEffect?.SetQualityPreset(preset);
        SetQualityPresetPartial(preset);
        SetQualityPresetDebris(preset);
        SetQualityPresetCraters(preset);
    }

    public void SetWind(double speedMs, double directionFromDeg)
    {
        if (speedMs == _lastWindSpeed && directionFromDeg == _lastWindDir) return;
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
        if (presetName is not null) _classifier.UpdateDesertFlag(presetName);
    }

    public void ResetAll()
    {
        _pendingCount = 0;
        _pendingBatchHint = 0;
        Array.Clear(_slots);
        _activePlumeCount = 0;
        _plumeEvictCursor = 0;
        ActiveSlotCount = 0;
        VisiblePlumeCount = 0;
        VisibleFlashCount = 0;
        ActiveLightCount = 0;
        LastBlastImpulseLocal = Vector3.Zero;
        LastBlastImpulseAgeSec = 999.0;
        HideBaseNodes();
        ClearBlastBounceIfActive();
        ResetPartial();
        ResetShockBus();
        ResetShockwaves();
        ResetDebris();
        ResetChunks();
        ResetWaterPlumes();
        ResetCraters();
        ResetSecondaryFires();
    }

    /// <summary>Drains all explosive and non-explosive FX events emitted on the latest sim tick (0 B).</summary>
    public void CaptureStores(StoreSystem? stores, bool isEcef)
    {
        if (stores is null) return;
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
        if (_pendingCount >= MaxPendingEvents) return;
        _pending[_pendingCount++] = new PendingEvent { Event = evt, IsEcef = isEcef };
    }

    public void EnqueueNetDetonation(in NetStructureDetonation det)
    {
        var evt = new DetonationEvent(
            det.Position, det.DamageRadiusM, det.ExplosiveMassKg, det.Warhead, det.Filler, det.Medium,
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
        if (_origin != origin) SetRenderOrigin(origin);
        if (_origin is not null && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        _fxTime += dt;
        LastBlastImpulseAgeSec += dt;

        // 1. Drain newly queued events with stick-aware batch hint so simultaneous carpet-stick spawns
        //    scale density immediately on frame 0 (eliminating frame-0 pool overflow spikes).
        if (_pendingCount > 0)
        {
            _pendingBatchHint = Math.Max(ActiveSlotCount + _pendingCount, _pendingCount);
            int audioTriggersThisFrame = 0;
            for (int i = 0; i < _pendingCount; i++)
            {
                bool allowAudio = audioTriggersThisFrame < 6;
                if (SpawnSlot(in _pending[i].Event, _pending[i].IsEcef, origin, cameraPos, allowAudio))
                {
                    audioTriggersThisFrame++;
                }
            }
            _pendingCount = 0;
            _pendingBatchHint = 0;
        }

        // Fast zero-work idle early-out when no slots, particles, shockwaves, craters, or fires exist.
        if (ActiveSlotCount == 0
            && _activePlumeCount == 0
            && _activeDebrisCount == 0
            && _activeChunkCount == 0
            && _activeWaterCount == 0
            && _activeShockwaveCount == 0
            && _recentEpicenterCount == 0
            && _craterCount == 0
            && _secondaryFireCount == 0)
        {
            return;
        }

        SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
        float sunElev = atmo.SunElevationDegrees;
        long epoch = origin.Epoch;
        double originE = origin.East;
        double originN = origin.North;

        int activeSlots = 0;
        for (int i = 0; i < _maxSlotsBudget; i++)
        {
            ref DetonationSlot s = ref _slots[i];
            if (!s.Active) continue;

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
            _slotTargetH[i] = Math.Max(8.0f, (float)s.Profile.PlumeHeightM);
            _slotCapR[i] = (float)s.Profile.PlumeCapRadiusM;
            _slotUnderGlowBase[i] = (s.Profile.FireballDurationSec > 0.0 && s.Age < s.Profile.FireballDurationSec * 2.5 + 4.5)
                ? Math.Clamp(
                    TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(sunElev, (float)s.Age, 0.35f)
                    / TurbulentFireFxModel.MaxUnderGlow, 0.0f, 1.0f)
                : 0.0f;

            if (s.Profile.PlumeEmitSeconds > 0.0 && s.Age < s.Profile.PlumeEmitSeconds)
            {
                EmitColumnSmoke(i, ref s, dt, cameraPos);
            }
        }

        ActiveSlotCount = activeSlots;

        // 2. Advance shared shock-arrival bus (updates LastBlastImpulseLocal at wave arrival).
        UpdateShockBus(dt, origin, cameraPos);

        // 3. Step plumes, lighting, shockwaves, debris, 3D chunks, water, craters, secondary fires.
        int plumeCount = UpdatePlumes(dt);
        VisiblePlumeCount = plumeCount;
        VisibleFlashCount = 0;

        if (activeSlots > 0 || plumeCount > 0 || _secondaryFireCount > 0 || _craterCount > 0 || _activeShockwaveCount > 0)
        {
            UpdateLightingUniforms(in atmo, sunElev);
        }

        CommitPoolFast(_plumeMm, _plumeMmRid, _plumeNode, _plumeBuffer, plumeCount);
        UpdatePartials(dt, sunElev, origin, cameraPos, activeSlots);
        UpdateShockwaves(dt, activeSlots, sunElev, cameraPos);
        UpdateDebris(dt, sunElev);
        UpdateChunks(dt);
        UpdateWaterPlumes(dt, sunElev, activeSlots);
        UpdateCraters(origin);
        UpdateSecondaryFires(dt, sunElev, origin);
        UpdateBlastLightsAndBounce(activeSlots, in atmo);
    }

    internal float ComputeStickDensityScale(float distM)
    {
        float distLod = distM > 4000.0f ? 0.30f : (distM > 1500.0f ? 0.60f : 1.0f);
        int effSlots = Math.Max(ActiveSlotCount, _pendingBatchHint);
        if (effSlots <= 4) return distLod;
        float stickFactor = Math.Clamp(6.5f / (effSlots + 2.5f), 0.28f, 1.0f);
        return distLod * stickFactor;
    }

    private bool SpawnSlot(in DetonationEvent rawEvt, bool isEcef, RenderOrigin origin, Vector3 cameraPos, bool allowAudio)
    {
        double eastM = rawEvt.Position.X;
        double northM = rawEvt.Position.Y;
        double altM = rawEvt.Position.Z;
        if (isEcef && origin.Globe is { } globe)
        {
            if (!globe.TryGridAt(GlobeGeodesy.FromEcef(rawEvt.Position), out Vec3 grid))
            {
                return false;
            }
            eastM = grid.X;
            northM = grid.Y;
            altM = grid.Z;
        }

        ImpactMediumKind medium = BypassClassifierForShowcase
            ? rawEvt.Medium
            : _classifier.Classify(rawEvt.Medium, eastM, northM, altM, in _surfaceWeather);
        DetonationEvent evt = rawEvt with { Medium = medium };

        bool isCoastal = false;
        if (!BypassClassifierForShowcase)
        {
            double de = eastM - _lastCoastalE;
            double dn = northM - _lastCoastalN;
            if (!double.IsNaN(_lastCoastalE) && (de * de + dn * dn) < 250_000.0)
            {
                isCoastal = _lastCoastalResult;
            }
            else
            {
                isCoastal = _classifier.IsCoastalAt(eastM, northM, altM);
                _lastCoastalE = eastM;
                _lastCoastalN = northM;
                _lastCoastalResult = isCoastal;
            }
        }

        double effHumidity = ShowcaseHumidityOverride >= 0.0
            ? Math.Clamp(ShowcaseHumidityOverride, 0.0, 1.0)
            : DetonationFxModel.ComputeAmbientRelativeHumidity(
                _surfaceWeather.Wetness > 0.05 ? _surfaceWeather.Wetness : 0.0,
                SkyAtmosphereModel.Current.OvercastFactor,
                _surfaceWeather.Wetness,
                _classifier.IsDesertRegion,
                isCoastal);
        if (ShowcaseHumidityOverride < 0.0 && _relativeHumidity > effHumidity)
        {
            effHumidity = _relativeHumidity;
        }

        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, effHumidity);

        int idx = AllocateSlot();
        bool wasActive = _slots[idx].Active;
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
        s.NearWater = isCoastal || profile.IsWater;
        _slotRingPuffAccum[idx] = 0.0f;
        ComputeFrame(eastM, northM, altM, origin.East, origin.North,
            out s.BasePos, out s.EastAxis, out s.NorthAxis, out s.UpAxis);
        s.CachedEpoch = origin.Epoch;
        s.CachedOriginE = origin.East;
        s.CachedOriginN = origin.North;
        s.FrameValid = true;
        if (!wasActive) ActiveSlotCount++;

        RegisterShockBusDetonation(in s);

        float distM = cameraPos.DistanceTo(s.BasePos);
        if (allowAudio) Audio?.Trigger(in evt, in profile, s.BasePos);
        if (profile.IsWater)
        {
            SpawnWaterBurstPartial(idx, in s);
            return allowAudio;
        }

        SpawnCoreAndSkirtParticles(idx, in s, distM);
        SpawnSlotPartials(idx, ref s, distM);
        SpawnDebrisBurst(idx, in s, distM);
        SpawnCraterForSlot(in s, origin, cameraPos);
        MaybeSpawnSecondaryFire(in s);
        return allowAudio;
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
            if (!_slots[i].Active) return i;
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
        float density = ComputeStickDensityScale(distM);
        float sizeBoost = density < 0.65f ? Mathf.Lerp(1.38f, 1.0f, density / 0.65f) : 1.0f;
        float scaleRef = (float)Math.Max(p.CubeRootYield, 0.65);

        // 1. Tightly overlapping soot-quenched fireball core (kind = 2) inside the lower throat.
        if (p.FireballDiameterM > 0.2 && p.FireballDurationSec > 0.05)
        {
            int coreCount = Math.Max(5, (int)MathF.Round((p.IsFuelFire ? 20 : 16) * density));
            float coreDia = (float)p.FireballDiameterM;
            for (int i = 0; i < coreCount; i++)
            {
                (float st, float ct) = FastSinCos(NextFloat() * Mathf.Tau);
                float elev = p.IsAirburst ? (-0.95f + NextFloat() * 1.90f) : (0.35f + NextFloat() * 1.05f);
                (float se, float ce) = FastSinCos(elev);
                float r = (0.04f + NextFloat() * 0.20f) * coreDia;
                float spd = (0.45f + NextFloat() * 0.75f) * coreDia / (float)Math.Max(p.FireballDurationSec, 0.25);
                SpawnPlume(
                    slotIdx,
                    new Vector3(ct * r, p.IsAirburst ? (se * r) : ((0.14f + NextFloat() * 0.30f) * coreDia), st * r),
                    new Vector3(ct * ce * spd * 0.26f, se * spd * 0.42f, st * ce * spd * 0.26f),
                    lifetime: (float)p.FireballDurationSec * (0.90f + NextFloat() * 0.45f),
                    startScale: coreDia * (0.72f + NextFloat() * 0.34f) * sizeBoost,
                    endScale: coreDia * (1.38f + NextFloat() * 0.48f) * sizeBoost,
                    drag: 2.0f,
                    buoyancy: p.IsAirburst ? 0.5f : (p.IsFuelFire ? 2.6f : 2.0f),
                    curlFreq: 0.9f + NextFloat() * 0.6f,
                    curlAmp: 0.36f * scaleRef,
                    kind: 2.0f, opacity: 0.95f, p.FireCoreRgb, isCap: false, isStem: true);
            }
        }

        // 2. Zone 1: Ground-hugging base dust skirt (kind = 1; strictly stays below 0.22 * PlumeHeightM).
        if (!p.IsAirburst && (p.GroundDustScale > 0.01 || p.EventKindIsKinetic(in s.Event)))
        {
            int skirtBase = p.EventKindIsKinetic(in s.Event) ? 10 : (p.IsSubterraneanHeave ? 26 : 18);
            int skirtCount = Math.Max(4, (int)MathF.Round(skirtBase * density));
            float skirtR = p.EventKindIsKinetic(in s.Event) ? 2.4f : Math.Max(3.2f, (float)p.PlumeCapRadiusM * 0.36f);
            float maxOutSpd = Math.Clamp(skirtR * 1.15f, 4.5f, 18.0f);
            float maxUpSpd = Math.Clamp((float)p.PlumeHeightM * 0.08f, 1.8f, 7.5f);
            var skirtTint = new DetonationColorRgb(p.DustLit.R * 0.78, p.DustLit.G * 0.78, p.DustLit.B * 0.78);
            for (int i = 0; i < skirtCount; i++)
            {
                (float st, float ct) = FastSinCos((i + NextFloat() * 0.7f) * (Mathf.Tau / skirtCount));
                float outSpd = maxOutSpd * (0.35f + NextFloat() * 0.65f);
                float upSpd = maxUpSpd * (0.25f + NextFloat() * 0.75f);
                float r0 = skirtR * (0.18f + 0.62f * NextFloat());
                SpawnPlume(
                    slotIdx,
                    new Vector3(ct * r0, 0.45f + NextFloat() * 1.4f, st * r0),
                    new Vector3(ct * outSpd, upSpd, st * outSpd),
                    lifetime: p.EventKindIsKinetic(in s.Event) ? (1.6f + NextFloat() * 1.2f) : (3.4f + NextFloat() * 2.6f) * Math.Clamp(scaleRef / 3.5f, 0.75f, 1.8f),
                    startScale: Math.Clamp(skirtR * 0.62f, 2.8f, 11.0f) * sizeBoost,
                    endScale: Math.Clamp(skirtR * 1.55f, 6.5f, 24.0f) * sizeBoost,
                    drag: 2.35f, buoyancy: -3.2f,
                    curlFreq: 0.55f + NextFloat() * 0.45f,
                    curlAmp: 0.40f * Math.Clamp(scaleRef, 0.7f, 4.0f),
                    kind: 1.0f, opacity: 0.72f + NextFloat() * 0.16f, skirtTint, isCap: false, isStem: false);
            }
        }

        // 3. Zone 2+3: Tightly connected dark charcoal HE stem & rising toroidal mushroom cap.
        if (p.PlumeHeightM > 1.0 && p.PlumeLifetimeSec > 0.5)
        {
            int capBase = p.IsAirburst ? 18 : 34;
            int capCount = Math.Max(8, (int)MathF.Round(capBase * density));
            float capR = (float)p.PlumeCapRadiusM;
            float kind = p.HasAluminizedStreaks ? 3.0f : 0.0f;
            DetonationColorRgb smokeTint = (p.IsThermite || p.HasAluminizedStreaks)
                ? p.SmokeLit
                : new DetonationColorRgb(p.SmokeLit.R * 0.72, p.SmokeLit.G * 0.72, p.SmokeLit.B * 0.72);

            for (int i = 0; i < capCount; i++)
            {
                float frac = i / (float)capCount;
                (float st, float ct) = FastSinCos(NextFloat() * Mathf.Tau);
                float r = capR * (0.04f + NextFloat() * 0.22f);
                float riseSpd = p.IsAirburst
                    ? (1.2f + NextFloat() * 2.2f)
                    : (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 0.30, 2.8)) * (0.72f + frac * 0.40f);
                Vector3 pos;
                Vector3 vel;
                if (p.IsAirburst)
                {
                    (float sa, float ca) = FastSinCos(-1.2f + NextFloat() * 2.4f);
                    pos = new Vector3(ct * ca * r, sa * r, st * ca * r);
                    vel = pos.Normalized() * (3.2f + NextFloat() * 3.8f);
                }
                else
                {
                    pos = new Vector3(ct * r, 0.8f + frac * Math.Max(3.0f, (float)p.FireballDiameterM * 0.55f), st * r);
                    vel = new Vector3(ct * riseSpd * 0.16f, riseSpd, st * riseSpd * 0.16f);
                }
                bool isCap = !p.IsAirburst && frac >= 0.32f;
                SpawnPlume(
                    slotIdx, pos, vel,
                    lifetime: (float)p.PlumeLifetimeSec * (0.76f + NextFloat() * 0.24f),
                    startScale: Math.Max(3.4f, capR * (0.50f + 0.18f * frac)) * sizeBoost,
                    endScale: Math.Max(9.5f, capR * (1.05f + 0.25f * frac)) * sizeBoost,
                    drag: p.IsAirburst ? 1.45f : 0.46f,
                    buoyancy: p.IsAirburst ? 0.35f : (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 1.75, 11.5)),
                    curlFreq: 0.46f + NextFloat() * 0.48f,
                    curlAmp: Math.Max(0.40f, capR * 0.08f),
                    kind: kind, opacity: 0.90f + NextFloat() * 0.08f, smokeTint, isCap: isCap, isStem: !isCap);
            }
        }
    }

    private void EmitColumnSmoke(int slotIdx, ref DetonationSlot s, float dt, Vector3 cameraPos)
    {
        ref readonly DetonationFxProfile p = ref s.Profile;
        if (p.PlumeHeightM <= 1.0 || p.IsAirburst) return;

        float distM = cameraPos.DistanceTo(s.BasePos);
        float density = ComputeStickDensityScale(distM);
        float sizeBoost = density < 0.65f ? Mathf.Lerp(1.38f, 1.0f, density / 0.65f) : 1.0f;
        float frac = (float)Math.Clamp(s.Age / Math.Max(p.PlumeEmitSeconds, 0.5), 0.0, 1.0);
        float rate = Mathf.Lerp(17.5f, 4.5f, frac) * density;
        s.EmitAccum += dt * rate;

        float capR = (float)p.PlumeCapRadiusM;
        float stemR = Math.Max(1.0f, capR * 0.20f);
        float kind = p.HasAluminizedStreaks ? 3.0f : 0.0f;
        DetonationColorRgb smokeTint = (p.IsThermite || p.HasAluminizedStreaks)
            ? p.SmokeLit
            : new DetonationColorRgb(p.SmokeLit.R * 0.72, p.SmokeLit.G * 0.72, p.SmokeLit.B * 0.72);

        while (s.EmitAccum >= 1.0f)
        {
            s.EmitAccum -= 1.0f;
            (float st, float ct) = FastSinCos(NextFloat() * Mathf.Tau);
            float r = stemR * (0.20f + NextFloat() * 0.85f);
            float riseSpd = (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 0.40, 3.8))
                * Mathf.Lerp(1.05f, 0.45f, frac) * (0.88f + NextFloat() * 0.24f);
            SpawnPlume(
                slotIdx,
                new Vector3(ct * r, 0.6f + NextFloat() * 1.4f, st * r),
                new Vector3(-ct * riseSpd * 0.09f, riseSpd, -st * riseSpd * 0.09f),
                lifetime: (float)p.PlumeLifetimeSec * Mathf.Lerp(0.76f, 0.48f, frac),
                startScale: Math.Max(3.0f, stemR * 1.90f) * sizeBoost,
                endScale: Math.Max(6.0f, capR * 0.82f) * sizeBoost,
                drag: 0.40f,
                buoyancy: (float)(p.PlumeHeightM / Math.Max(p.PlumeLifetimeSec * 2.2, 13.5)),
                curlFreq: 0.52f + NextFloat() * 0.48f,
                curlAmp: Math.Max(0.32f, capR * 0.06f),
                kind: kind, opacity: Mathf.Lerp(0.88f, 0.46f, frac), smokeTint, isCap: frac < 0.48f, isStem: true);
        }
    }

    internal void SpawnPlume(
        int slotIdx, Vector3 localPos, Vector3 localVel, float lifetime,
        float startScale, float endScale, float drag, float buoyancy,
        float curlFreq, float curlAmp, float kind, float opacity,
        DetonationColorRgb tint, bool isCap, bool isStem = false)
    {
        int cap = Math.Clamp(_maxPlumesBudget, 1, MaxPlumes);
        int idx;
        if (_activePlumeCount < cap) idx = _activePlumeCount++;
        else { idx = _plumeEvictCursor % cap; _plumeEvictCursor = (idx + 1) % cap; }

        float safeLife = lifetime > 0.2f ? lifetime : 0.2f;
        _plumes[idx] = new PlumeParticle
        {
            SlotIndex = slotIdx,
            Lx = localPos.X, Ly = localPos.Y, Lz = localPos.Z,
            Vx = localVel.X, Vy = localVel.Y, Vz = localVel.Z,
            Age = 0.0f,
            InvLifetime = 1.0f / safeLife,
            StartScale = startScale,
            DeltaScale = endScale - startScale,
            Drag = drag,
            Buoyancy = buoyancy,
            CurlFreq = curlFreq,
            CurlPhase = NextFloat() * Mathf.Tau,
            CurlAmp = curlAmp,
            Kind = kind,
            Seed = NextFloat(),
            Opacity = opacity,
            ColorR = (float)tint.R, ColorG = (float)tint.G, ColorB = (float)tint.B,
            IsCap = isCap,
            IsStem = isStem,
        };
    }

    private int UpdatePlumes(float dt)
    {
        if (_activePlumeCount <= 0) return 0;

        bool flatWorld = Globe is null;
        float[] buf = _plumeBuffer;
        int visible = 0;
        int cap = Math.Clamp(_maxPlumesBudget, 1, MaxPlumes);
        float windE = _windEastMs;
        float windN = _windNorthMs;

        for (int i = _activePlumeCount - 1; i >= 0; i--)
        {
            ref PlumeParticle pt = ref _plumes[i];
            pt.Age += dt;
            float normAge = pt.Age * pt.InvLifetime;
            int slotIdx = pt.SlotIndex;
            if (normAge >= 1.0f || (uint)slotIdx >= (uint)_maxSlotsBudget || !_slots[slotIdx].Active)
            {
                _plumes[i] = _plumes[--_activePlumeCount];
                continue;
            }

            ref readonly DetonationSlot s = ref _slots[slotIdx];
            if (dt > 0.0f)
            {
                float damp = 1.0f / (1.0f + pt.Drag * dt);
                float vx = pt.Vx * damp;
                float vy = pt.Vy * damp;
                float vz = pt.Vz * damp;

                float targetH = _slotTargetH[slotIdx];
                float hFrac = pt.Ly / targetH;
                if (hFrac < 0.0f) hFrac = 0.0f;
                else if (hFrac > 1.25f) hFrac = 1.25f;

                if (pt.Buoyancy > 0.0f)
                {
                    float buoyDecay = 1.0f - hFrac * 0.88f;
                    if (buoyDecay > 0.0f) vy += pt.Buoyancy * buoyDecay * dt;
                }
                else
                {
                    vy += pt.Buoyancy * dt;
                }

                // Keep ground dust skirt (kind == 1) hugging the ground on land.
                if (!s.Profile.IsWater && !s.Profile.IsAirburst && pt.Kind > 0.5f && pt.Kind < 1.5f)
                {
                    float maxSkirtY = targetH * 0.20f;
                    if (pt.Ly > maxSkirtY) vy -= (pt.Ly - maxSkirtY) * 1.4f * dt;
                }

                // Coherent 3-zone kinematics: stem inward entrainment + toroidal cap roll-over.
                float capR = _slotCapR[slotIdx];
                if (!s.Profile.IsAirburst && !s.Profile.IsWater && capR > 2.0f)
                {
                    float rx = pt.Lx;
                    float rz = pt.Lz;
                    float radSq = rx * rx + rz * rz;
                    if (pt.IsStem && hFrac < 0.56f && radSq > capR * capR * 0.0256f)
                    {
                        float rad = MathF.Sqrt(radSq);
                        float invRad = 1.0f / rad;
                        float pull = (rad - capR * 0.20f) / (capR * 0.45f);
                        if (pull > 1.0f) pull = 1.0f;
                        if (pull > 0.0f)
                        {
                            float pDt = pull * capR * 0.16f * dt;
                            vx -= rx * invRad * pDt;
                            vz -= rz * invRad * pDt;
                            vy += pDt * 0.35f;
                        }
                    }
                    else if (pt.IsCap && hFrac > 0.48f)
                    {
                        float rad = radSq > 0.0625f ? MathF.Sqrt(radSq) : 0.0f;
                        float dirX, dirZ;
                        if (rad > 0.25f) { float invR = 1.0f / rad; dirX = rx * invR; dirZ = rz * invR; }
                        else { (dirZ, dirX) = FastSinCos(pt.Seed * Mathf.Tau); }

                        float rollT = (hFrac - 0.48f) * 2.4f;
                        if (rollT > 1.0f) rollT = 1.0f;
                        float rollDt = rollT * capR * 0.19f * dt;
                        if (rad < capR * 0.70f)
                        {
                            vx += dirX * rollDt;
                            vz += dirZ * rollDt;
                            if (hFrac > 0.86f) vy -= rollDt * 0.52f;
                        }
                        else
                        {
                            float rimEx = (rad - capR * 0.70f) / (capR * 0.35f);
                            if (rimEx > 1.0f) rimEx = 1.0f;
                            vy -= rollDt * (0.78f + 0.30f * rimEx);
                            vx -= dirX * rollDt * (0.48f + 0.24f * rimEx);
                            vz -= dirZ * rollDt * (0.48f + 0.24f * rimEx);
                        }
                    }
                }

                float windFactor = (pt.Kind < 0.5f || pt.Kind > 2.5f)
                    ? (1.0f + 0.85f * (pt.Ly > 180.0f ? 1.5f : (pt.Ly > 0.0f ? pt.Ly * (1.0f / 120.0f) : 0.0f)))
                    : 0.22f;
                float windRamp = pt.Age * 0.25f;
                if (windRamp > 1.0f) windRamp = 1.0f;
                float wf = windFactor * windRamp;

                int lutIdx = (int)((pt.Age * pt.CurlFreq + pt.CurlPhase) * RadToLutIndex) & TrigLutMask;
                float curlW = (pt.Age * 0.7f < 1.0f ? pt.Age * 0.7f : 1.0f) * pt.CurlAmp;

                pt.Lx += (vx + CosLut[lutIdx] * curlW + windE * wf) * dt;
                pt.Ly += vy * dt;
                pt.Lz += (vz + SinLut[lutIdx] * curlW + windN * wf) * dt;
                pt.Vx = vx; pt.Vy = vy; pt.Vz = vz;

                if (!s.Profile.IsAirburst && pt.Kind > 0.5f && pt.Kind < 1.5f && pt.Ly < 0.35f)
                {
                    pt.Ly = 0.35f;
                    if (pt.Vy < 0.0f) pt.Vy = -pt.Vy * 0.10f;
                }
            }

            if (visible < cap)
            {
                // Fast smooth ease-out matching sqrt(normAge) without libm powf/sqrtf overhead.
                float ease = normAge * (1.85f - 0.85f * normAge);
                float scale = pt.StartScale + pt.DeltaScale * ease;
                float wx, wy, wz;
                if (flatWorld)
                {
                    wx = s.BasePos.X + pt.Lx;
                    wy = s.BasePos.Y + pt.Ly;
                    wz = s.BasePos.Z - pt.Lz;
                }
                else
                {
                    wx = s.BasePos.X + s.EastAxis.X * pt.Lx + s.UpAxis.X * pt.Ly + s.NorthAxis.X * pt.Lz;
                    wy = s.BasePos.Y + s.EastAxis.Y * pt.Lx + s.UpAxis.Y * pt.Ly + s.NorthAxis.Y * pt.Lz;
                    wz = s.BasePos.Z + s.EastAxis.Z * pt.Lx + s.UpAxis.Z * pt.Ly + s.NorthAxis.Z * pt.Lz;
                }

                float underGlow = (pt.Kind < 0.5f || pt.Kind > 2.5f)
                    ? _slotUnderGlowBase[slotIdx] * (1.0f - normAge * 0.65f)
                    : 0.0f;

                int o = visible * FloatsPerInstance;
                buf[o + 0] = scale; buf[o + 1] = 0.0f;  buf[o + 2] = 0.0f;  buf[o + 3] = wx;
                buf[o + 4] = 0.0f;  buf[o + 5] = scale; buf[o + 6] = 0.0f;  buf[o + 7] = wy;
                buf[o + 8] = 0.0f;  buf[o + 9] = 0.0f;  buf[o + 10] = scale; buf[o + 11] = wz;
                buf[o + 12] = pt.ColorR; buf[o + 13] = pt.ColorG; buf[o + 14] = pt.ColorB; buf[o + 15] = underGlow;
                buf[o + 16] = normAge;   buf[o + 17] = pt.Kind;   buf[o + 18] = pt.Seed;   buf[o + 19] = pt.Opacity;
                visible++;
            }
        }
        return visible;
    }

    private void HideBaseNodes()
    {
        HidePool(_plumeMm, _plumeNode);
        HidePool(_flashMm, _flashNode);
        HideLights();
    }

    private void EnsureResources()
    {
        if (_resourcesBuilt) return;
        _resourcesBuilt = true;
        var bounds = new Aabb(new Vector3(-30_000f, -2_000f, -30_000f), new Vector3(60_000f, 12_000f, 60_000f));

        _plumeMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
            RenderPriority = 2,
        };
        _plumeMaterial.SetShaderParameter(FireUnderGlowParam, TurbulentFireFxModel.MaxUnderGlow);
        _plumeMaterial.SetShaderParameter(UsePaletteTintParam, true);
        int plumeCap = Math.Clamp(_maxPlumesBudget, 1, MaxPlumes);
        _plumeBuffer = new float[plumeCap * FloatsPerInstance];
        _plumeMm = CreateMultiMesh(plumeCap, new QuadMesh { Size = Vector2.One, Material = _plumeMaterial }, bounds);
        _plumeMmRid = _plumeMm.GetRid();
        _plumeNode = CreateMultiMeshNode("DetonationPlumes", _plumeMm, bounds);
        AddChild(_plumeNode);

        _flashMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 4,
        };
        _flashBuffer = new float[MaxCoreFlashQuads * FloatsPerInstance];
        _flashMm = CreateMultiMesh(MaxCoreFlashQuads, new QuadMesh { Size = Vector2.One, Material = _flashMaterial }, bounds);
        _flashMmRid = _flashMm.GetRid();
        _flashNode = CreateMultiMeshNode("DetonationFlashes", _flashMm, bounds);
        AddChild(_flashNode);

        EnsurePartialResources(bounds);
        EnsureShockwaveResources(bounds);
        EnsureDebrisResources(bounds);
        EnsureChunkResources(bounds);
        EnsureWaterResources(bounds);
        EnsureCraterResources(bounds);
        EnsureSecondaryFireResources(bounds);
        EnsureBlastLightResources();
    }

    private void UpdateLightingUniforms(in SkyAtmosphereState state, float sunElev)
    {
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        var sunDir = new Vector3(sx, sy, sz);
        Color sunCol = SkyAtmosphereApplier.ToColor(state.DirectionalLightColor);
        float sunEn = state.DirectionalLightEnergy;
        float sunEnRef = SkyAtmosphereModel.MiddayLightEnergy;
        float ambEn = SkyAtmosphereModel.ComputeAmbientLightEnergy(in state);
        float hdrScale = ComputeHdrEmissionScale(in state);
        Color skyHor = SkyAtmosphereApplier.ToColor(state.SkyHorizonColor);
        Color skyTop = SkyAtmosphereApplier.ToColor(state.SkyTopColor);

        bool sunChanged = sunDir != _lastSunDir || sunCol != _lastSunColor || sunEn != _lastSunEnergy
            || skyHor != _lastSkyHorizon || skyTop != _lastSkyTop
            || ambEn != _lastAmbientEnergy || hdrScale != _lastHdrEmissionScale
            || _reduceFlashes != _lastAppliedReduceFlashes;
        if (sunChanged)
        {
            _lastSunDir = sunDir;
            _lastSunColor = sunCol;
            _lastSunEnergy = sunEn;
            _lastSkyHorizon = skyHor;
            _lastSkyTop = skyTop;
            _lastAmbientEnergy = ambEn;
            _lastHdrEmissionScale = hdrScale;
            _lastAppliedReduceFlashes = _reduceFlashes;

            ApplyAtmosphereContractUniforms(_plumeMaterial, sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, _reduceFlashes, skyHor, skyTop, hasEmissiveControls: true);
            UpdatePartialSunUniforms(sunDir, sunCol, sunEn, skyHor, skyTop);
            UpdateShockwaveAtmosphereUniforms(sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, _reduceFlashes, skyHor, skyTop);
            UpdateDebrisAtmosphereUniforms(sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, _reduceFlashes, skyHor, skyTop);
            UpdateWaterAtmosphereUniforms(sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, _reduceFlashes, skyHor, skyTop);
            UpdateCraterAtmosphereUniforms(sunDir, sunCol, sunEn, sunEnRef, ambEn, hdrScale, _reduceFlashes, skyHor, skyTop);
        }

        if (_flashMaterial is not null && _secondaryFireCount > 0)
        {
            _flashMaterial.SetShaderParameter(FireTimeParam, (float)(_fxTime % 1000.0));
            _flashMaterial.SetShaderParameter(NightFactorParam, CombatLightingModel.ComputeNightFactor(sunElev));
            _flashMaterial.SetShaderParameter(WindLeanParam, new Vector2(_windEastMs, _windNorthMs));
        }
    }

    internal static void ResizePoolCapacity(MultiMesh? mm, ref float[] buffer, int newCapacity)
    {
        if (mm is null) return;
        int cap = Math.Max(1, newCapacity);
        if (mm.InstanceCount == cap && buffer.Length == cap * FloatsPerInstance) return;
        mm.VisibleInstanceCount = 0;
        mm.InstanceCount = cap;
        buffer = new float[cap * FloatsPerInstance];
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
        if (mm is null || node is null) return;
        CommitPoolFast(mm, mm.GetRid(), node, buffer, count);
    }

    /// <summary>
    /// Fast zero-signal bulk upload bypassing <c>MultiMesh.Buffer</c> <c>Resource::emit_changed</c>
    /// overhead, and using direct per-instance RS setters when sparse (<c>count &lt;= 16</c> in a
    /// much larger pool) so single-bomb frames avoid marshaling 40k+ floats.
    /// </summary>
    internal static void CommitPoolFast(MultiMesh? mm, Rid mmRid, MultiMeshInstance3D? node, float[] buffer, int count)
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

        // Sparse fast path: when uploading <= 16 instances into a >= 128-slot pool, writing
        // directly avoids marshaling 20-160 KB across C# -> PackedFloat32Array -> CommandQueueMT.
        int capacity = buffer.Length / FloatsPerInstance;
        if (count <= 16 && capacity >= 128)
        {
            for (int i = 0; i < count; i++)
            {
                int o = i * FloatsPerInstance;
                var basis = new Basis(
                    new Vector3(buffer[o + 0], buffer[o + 4], buffer[o + 8]),
                    new Vector3(buffer[o + 1], buffer[o + 5], buffer[o + 9]),
                    new Vector3(buffer[o + 2], buffer[o + 6], buffer[o + 10]));
                var origin = new Vector3(buffer[o + 3], buffer[o + 7], buffer[o + 11]);
                RenderingServer.MultimeshInstanceSetTransform(mmRid, i, new Transform3D(basis, origin));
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

    internal static (float Sin, float Cos) FastSinCos(float rad)
    {
        int idx = (int)(rad * RadToLutIndex) & TrigLutMask;
        return (SinLut[idx], CosLut[idx]);
    }

    private static float[] BuildTrigLut(bool isCos)
    {
        var lut = new float[TrigLutSize];
        for (int i = 0; i < TrigLutSize; i++)
        {
            float a = i * (Mathf.Tau / TrigLutSize);
            lut[i] = isCos ? MathF.Cos(a) : MathF.Sin(a);
        }
        return lut;
    }

    private void ComputeFrame(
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

    internal float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FF_FFFFu) * (1.0f / 16777216.0f);
    }

    partial void EnsurePartialResources(Aabb bounds);
    partial void SetQualityPresetPartial(GraphicsQualityPreset preset);
    partial void ResetPartial();
    partial void SpawnSlotPartials(int slotIdx, ref DetonationSlot s, float distM);
    partial void SpawnWaterBurstPartial(int slotIdx, in DetonationSlot s);
    partial void UpdatePartials(float dt, float sunElev, RenderOrigin origin, Vector3 cameraPos, int activeSlots);
    partial void UpdatePartialSunUniforms(Vector3 sunDir, Color sunCol, float sunEn, Color skyHor, Color skyTop);

    partial void EnsureDebrisResources(Aabb bounds);
    partial void SetQualityPresetDebris(GraphicsQualityPreset preset);
    partial void ResetDebris();
    partial void SpawnDebrisBurst(int slotIdx, in DetonationSlot s, float distM);
    partial void UpdateDebris(float dt, float sunElev);

    partial void EnsureWaterResources(Aabb bounds);
    partial void ResetWaterPlumes();
    partial void UpdateWaterPlumes(float dt, float sunElev, int activeSlots);

    partial void EnsureCraterResources(Aabb bounds);
    partial void ResetCraters();
    partial void UpdateCraters(RenderOrigin origin);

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
