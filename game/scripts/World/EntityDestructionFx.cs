using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Pooled GPU-instanced breakaway proxy, 3D debris shard, and fire/smoke/froth burst manager for
/// Spec 0088 Phase 4 entities (tanks, rails, maritime vessels, AAA/radars/balloons, strategic
/// facilities, and forests; ADR-0042). Zero <c>RigidBody3D</c>, zero shadow-cascade draws,
/// zero per-frame allocations, <c>RenderOrigin</c> + <c>--globe</c> safe, and <c>0.00 ms</c> idle.
/// </summary>
public sealed partial class EntityDestructionFx : Node3D
{
    public const int MaxProxies = 192;
    public const int MaxCylProxies = 64;
    public const int MaxChunks = 256;
    public const int MaxPuffs = 384;
    private const int FloatsPerInstance = 20;
    private const float GravityMs2 = 9.80665f;

    private static readonly Aabb SharedBounds = new(
        new Vector3(-80_000.0f, -4_000.0f, -80_000.0f),
        new Vector3(160_000.0f, 12_000.0f, 160_000.0f));

    private static readonly StringName
        ParamSunDir = new("sun_dir"), ParamSunColor = new("sun_color"),
        ParamSunEnergy = new("sun_energy"), ParamSunEnergyRef = new("sun_energy_ref"),
        ParamAmbientEnergy = new("ambient_energy"), ParamSkyHorizon = new("sky_horizon"),
        ParamSkyTop = new("sky_top"), ParamHdrEmissionScale = new("hdr_emission_scale"),
        ParamReduceFlashes = new("reduce_flashes"), ParamWeatherWetness = new("weather_wetness"),
        ParamBlastPosRad = new("blast_light_pos_rad"), ParamBlastColEnergy = new("blast_light_col_energy"),
        ParamCloudVolEnabled = new("cloud_vol_enabled"), ParamCloudVolTex = new("cloud_vol_tex"),
        ParamUsePaletteTint = new("use_palette_tint"), ParamFireUnderglow = new("fire_underglow"),
        ParamUseBakedAtlas = new("use_baked_atlas"), ParamFireballBillow = new("fireball_billow_atlas"),
        ParamFireballFlow = new("fireball_flow_atlas"), ParamPlume6WayPos = new("plume_6way_pos_atlas"),
        ParamPlume6WayNeg = new("plume_6way_neg_atlas");

    private enum ProxyMotion : byte { Ballistic = 0, HingedTopple = 1, BalloonDescent = 2, TankWallBuckle = 3, ShipHalfJackknife = 4 }

    private struct ProxySlot
    {
        public bool Active, UseCylinder;
        public ProxyMotion Motion;
        public double EastM, NorthM, AltM, GroundAltM;
        public float VelE, VelN, VelU, YawRad, PitchRad, RollRad, YawRate, PitchRate, RollRate, MaxTiltRad;
        public float ScaleX, ScaleY, ScaleZ, AgeSec, DurationSec, HoldAfterSec, Mode, Seed, Scorch, Roughness, TrailAccum;
        public Color Albedo;
    }

    private struct ChunkSlot
    {
        public bool Active;
        public double EastM, NorthM, AltM, GroundAltM;
        public float VelE, VelN, VelU, RotX, RotY, RotZ, SpinX, SpinY, SpinZ, Scale, AgeSec, LifeSec, MaterialKind, Seed, InitialHeat;
        public Color Albedo;
    }

    private struct PuffSlot
    {
        public bool Active;
        public double EastM, NorthM, AltM;
        public float VelE, VelN, VelU, Drag, StartScale, EndScale, AgeSec, LifeSec, Kind, Seed, Opacity, Underglow;
        public Color Tint;
    }

    private readonly ProxySlot[] _proxies = new ProxySlot[MaxProxies];
    private readonly ChunkSlot[] _chunks = new ChunkSlot[MaxChunks];
    private readonly PuffSlot[] _puffs = new PuffSlot[MaxPuffs];
    private readonly float[] _boxBuf = new float[MaxProxies * FloatsPerInstance];
    private readonly float[] _cylBuf = new float[MaxCylProxies * FloatsPerInstance];
    private readonly float[] _chunkBuf = new float[MaxChunks * FloatsPerInstance];
    private readonly float[] _puffBuf = new float[MaxPuffs * FloatsPerInstance];
    private readonly Vector4[] _blastPosRad = new Vector4[4];
    private readonly Vector4[] _blastColEnergy = new Vector4[4];

    private int _proxyCursor, _chunkCursor, _puffCursor;
    private int _proxyBudget = 160, _chunkBudget = 224, _puffBudget = 320;
    private float _maxRenderDistSq = 12_000.0f * 12_000.0f;

    private ShaderMaterial? _proxyMat, _chunkMat, _puffMat;
    private MultiMesh? _proxyMm, _cylMm, _chunkMm, _puffMm;
    private MultiMeshInstance3D? _proxyNode, _cylNode, _chunkNode, _puffNode;
    private Texture2D? _cloudTex;
    private bool _cloudActive, _resourcesBuilt;
    private VolumetricCloudShadowBinding _cloudShadow;
    private RenderOrigin? _origin;

    internal GlobeRender? Globe { get; set; }
    public int ActiveProxyCount { get; private set; }
    public int ActiveChunkCount { get; private set; }
    public int ActivePuffCount { get; private set; }
    public int TotalActiveCount => ActiveProxyCount + ActiveChunkCount + ActivePuffCount;
    public bool IsIdle => TotalActiveCount == 0;

    public override void _Ready() { SetProcess(false); EnsureResources(); }

    public void SetRenderOrigin(RenderOrigin? origin)
    {
        _origin = origin;
        Globe = origin?.Globe;
        if (origin is not null && IsInsideTree()) { TopLevel = true; GlobalTransform = Transform3D.Identity; }
    }

    public void SetQualityPreset(GraphicsQualityPreset preset)
    {
        (_proxyBudget, _chunkBudget, _puffBudget, float dist) = preset switch
        {
            GraphicsQualityPreset.Low => (64, 96, 128, 6_000.0f),
            GraphicsQualityPreset.Medium => (112, 160, 224, 9_000.0f),
            GraphicsQualityPreset.Ultra => (MaxProxies, MaxChunks, MaxPuffs, 16_000.0f),
            _ => (160, 224, 320, 12_000.0f),
        };
        _maxRenderDistSq = dist * dist;
    }

    public void SetBlastLights(Vector4[] posRad, Vector4[] colEnergy)
    {
        int n = Math.Min(4, Math.Min(posRad?.Length ?? 0, colEnergy?.Length ?? 0));
        for (int i = 0; i < 4; i++)
        {
            _blastPosRad[i] = i < n ? posRad![i] : Vector4.Zero;
            _blastColEnergy[i] = i < n ? colEnergy![i] : Vector4.Zero;
        }
        if (!_resourcesBuilt) return;
        ApplyBlastLights(_proxyMat); ApplyBlastLights(_chunkMat); ApplyBlastLights(_puffMat);
    }

    public void SetAtmosphere(
        in SkyAtmosphereState sky, Vector3 sunDir,
        float hdrEmissionScale = 1.0f, float reduceFlashes = 0.0f, float weatherWetness = 0.0f) =>
        SetAtmosphere(
            sunDir, SkyAtmosphereApplier.ToColor(sky.DirectionalLightColor), sky.DirectionalLightEnergy, 1.4f,
            SkyAtmosphereModel.ComputeAmbientLightEnergy(in sky),
            SkyAtmosphereApplier.ToColor(sky.SkyHorizonColor), SkyAtmosphereApplier.ToColor(sky.SkyTopColor),
            hdrEmissionScale, reduceFlashes, weatherWetness);

    public void SetAtmosphere(
        Vector3 sunDir, Color sunColor, float sunEnergy, float sunEnergyRef, float ambientEnergy,
        Color skyHorizon, Color skyTop,
        float hdrEmissionScale = 1.0f, float reduceFlashes = 0.0f, float weatherWetness = 0.0f)
    {
        if (!_resourcesBuilt) return;
        float hdr = Math.Clamp(hdrEmissionScale, 0.25f, 6.0f), rf = Math.Clamp(reduceFlashes, 0.0f, 1.0f), sRef = Math.Max(sunEnergyRef, 0.05f);
        if (_proxyMat is not null)
        {
            _proxyMat.SetShaderParameter(ParamHdrEmissionScale, hdr);
            _proxyMat.SetShaderParameter(ParamReduceFlashes, rf);
            _proxyMat.SetShaderParameter(ParamWeatherWetness, Math.Clamp(weatherWetness, 0.0f, 1.0f));
        }
        ApplyUnshadedAtmos(_chunkMat, sunDir, sunColor, sunEnergy, sRef, ambientEnergy, skyHorizon, skyTop, hdr, rf);
        ApplyUnshadedAtmos(_puffMat, sunDir, sunColor, sunEnergy, sRef, ambientEnergy, skyHorizon, skyTop, hdr, rf);
    }

    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_cloudActive == enable && ReferenceEquals(_cloudTex, cloudTex)) return;
        _cloudTex = cloudTex; _cloudActive = enable;
        if (!_resourcesBuilt) return;
        ApplyCloudOverlay(_chunkMat); ApplyCloudOverlay(_puffMat);
    }

    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding)
    {
        if (_cloudShadow.IsEffectivelyEqual(in binding)) return;
        _cloudShadow = binding;
        if (!_resourcesBuilt) return;
        _cloudShadow.ApplyTo(_proxyMat); _cloudShadow.ApplyTo(_chunkMat); _cloudShadow.ApplyTo(_puffMat);
    }

    public void Clear()
    {
        Array.Clear(_proxies); Array.Clear(_chunks); Array.Clear(_puffs);
        ActiveProxyCount = ActiveChunkCount = ActivePuffCount = 0;
        SetBatchCount(_proxyNode, _proxyMm, 0); SetBatchCount(_cylNode, _cylMm, 0);
        SetBatchCount(_chunkNode, _chunkMm, 0); SetBatchCount(_puffNode, _puffMm, 0);
    }

    /// <summary>Launches a spinning tank turret + gun barrel proxy plus a tall ammo-cookoff hatch jet-flame.</summary>
    public void SpawnTankTurretPop(
        double eastM, double northM, double altM, double groundAltM,
        double yawRad, double velEastMs, double velNorthMs, double velUpMs,
        double spinRateRadS, double pitchRateRadS, bool isAxis, ulong seed)
    {
        EnsureResources();
        float vu = Math.Max(13.5f, (float)velUpMs);
        float ve = (float)velEastMs, vn = (float)velNorthMs;
        float rollRate = (Hash01(seed ^ 17UL) - 0.5f) * 4.2f;
        Color turretCol = isAxis ? new Color(0.32f, 0.30f, 0.24f) : new Color(0.24f, 0.28f, 0.19f);
        // Armored turret body + coaxially launched gun barrel so airborne turret silhouette reads unmistakably.
        EmitProxy(ProxyMotion.Ballistic, false, eastM, northM, altM, groundAltM, ve, vn, vu,
            (float)yawRad, 0.0f, 0.0f, (float)spinRateRadS, (float)pitchRateRadS, rollRate,
            0.0f, 2.7f, 1.15f, 2.4f, 4.5f, 4.0f, 3.0f, Hash01(seed), 0.56f, 0.68f, turretCol);
        EmitProxy(ProxyMotion.Ballistic, true, eastM + Math.Sin(yawRad) * 1.4, northM + Math.Cos(yawRad) * 1.4, altM + 0.55, groundAltM,
            ve * 1.05f, vn * 1.05f, vu * 1.02f, (float)yawRad, MathF.PI * 0.5f, 0.0f,
            (float)spinRateRadS, (float)pitchRateRadS, rollRate,
            0.0f, 0.32f, 4.0f, 0.32f, 4.5f, 4.0f, 3.0f, Hash01(seed ^ 5UL), 0.52f, 0.55f, new Color(0.18f, 0.18f, 0.17f));

        // Vertical ammo-cookoff hatch jet-flame column + dark oily smoke.
        for (int i = 0; i < 6; i++)
        {
            float u = i / 5.0f;
            bool jet = i < 4;
            EmitPuff(eastM, northM, altM + 0.4 + i * 0.85,
                (Hash01(seed + (ulong)i * 7UL) - 0.5f) * 1.6f, (Hash01(seed + (ulong)i * 13UL) - 0.5f) * 1.6f,
                jet ? (11.0f + i * 3.8f) : (7.0f + i * 1.8f),
                jet ? 0.85f : 0.45f, jet ? (1.4f + u * 0.9f) : 2.6f, jet ? (3.8f + u * 2.8f) : 8.5f,
                jet ? (0.95f + u * 0.7f) : 3.2f, jet ? 2.0f : 0.0f,
                Hash01(seed ^ ((ulong)i * 0x9E37UL)), jet ? 0.90f : 0.74f, jet ? 1.0f : 0.35f,
                jet ? new Color(1.0f, 0.56f, 0.14f) : new Color(0.09f, 0.085f, 0.08f));
        }
    }

    /// <summary>Emits splintered wooden sleepers, bent steel rails, ballast clods, and dust on a rail cut.</summary>
    public void SpawnRailCutBurst(
        double eastM, double northM, double altM, double tangentEast, double tangentNorth, double radiusM, ulong seed)
    {
        EnsureResources();
        float spread = Math.Clamp((float)(radiusM * 0.50), 3.5f, 10.0f);
        for (int i = 0; i < 16; i++)
        {
            ulong s = seed ^ ((ulong)(i + 1) * 0xBF58_476DUL);
            float ang = Hash01(s) * MathF.Tau, spd = (5.0f + Hash01(s ^ 3UL) * 12.5f) * (spread / 5.0f);
            float kind = i < 6 ? 2.0f : (i < 11 ? 3.0f : 0.0f); // 6 timber sleepers, 5 steel rails, 5 ballast clods
            float sc = kind < 0.5f ? 0.72f : (kind < 2.5f ? 1.48f : 1.25f);
            Color col = kind < 0.5f ? new Color(0.32f, 0.29f, 0.25f) : (kind < 2.5f ? new Color(0.28f, 0.18f, 0.10f) : new Color(0.34f, 0.30f, 0.28f));
            EmitChunk(eastM + tangentEast * (Hash01(s ^ 5UL) - 0.5) * 3.5, northM + tangentNorth * (Hash01(s ^ 9UL) - 0.5) * 3.5,
                altM + 0.55, altM, MathF.Cos(ang) * spd, MathF.Sin(ang) * spd, 9.0f + Hash01(s ^ 11UL) * 12.5f,
                sc, 2.8f + Hash01(s ^ 23UL) * 1.4f, kind, s, kind >= 2.5f ? 0.28f : 0.0f, col);
        }
        for (int p = 0; p < 3; p++)
        {
            ulong s = seed ^ ((ulong)(p + 101) * 0x9E37_79B9UL);
            EmitPuff(eastM, northM, altM + 0.6, (Hash01(s) - 0.5f) * 3.5f, (Hash01(s ^ 5UL) - 0.5f) * 3.5f, 3.2f + p * 1.5f,
                0.88f, 2.2f, 7.5f + p * 2.0f, 2.2f + p * 0.5f, 1.0f, Hash01(s ^ 11UL), 0.55f, 0.08f, new Color(0.42f, 0.38f, 0.32f));
        }
    }

    /// <summary>Spawns midships magazine flash, deck debris, turret launch, waterline steam, and optional jackknifing hull halves.</summary>
    public void SpawnMaritimeHullBreak(
        double eastM, double northM, double altM, double waterSurfaceM,
        double headingRad, double lengthM, double beamM, bool isTankerOrBleve, ulong seed,
        bool spawnHullHalves = true)
    {
        EnsureResources();
        float sc = Math.Clamp((float)(lengthM * 0.16), 5.0f, 24.0f);
        double baseAlt = Math.Max(altM, waterSurfaceM);
        if (spawnHullHalves)
        {
            // Render two riveted-steel jackknifing ship hull halves (bow + stern) + bridge & funnel over the sea.
            float len = Math.Clamp((float)lengthM, 24.0f, 160.0f);
            float beam = Math.Clamp((float)beamM, 6.0f, 26.0f);
            float hullH = Math.Clamp(beam * 0.52f, 4.2f, 11.5f);
            float halfLen = len * 0.44f;
            float fwdE = MathF.Sin((float)headingRad), fwdN = MathF.Cos((float)headingRad);
            double hullY = waterSurfaceM - hullH * 0.38;
            Color hullCol = new(0.24f, 0.27f, 0.30f);
            Color deckCol = new(0.28f, 0.30f, 0.33f);
            // Bow half (forward +fwd): pitches bow-up (+0.52 rad) while midships keel dips into sea.
            EmitProxy(ProxyMotion.ShipHalfJackknife, false, eastM + fwdE * (len * 0.24), northM + fwdN * (len * 0.24), hullY, waterSurfaceM - 12.0,
                0, 0, 0, (float)headingRad, 0.14f, 0.12f, 0, 0, 0, 0.52f, beam, hullH, halfLen,
                4.2f, 4.0f, 3.0f, Hash01(seed ^ 101UL), 0.52f, 0.72f, hullCol);
            EmitProxy(ProxyMotion.ShipHalfJackknife, false, eastM + fwdE * (len * 0.16), northM + fwdN * (len * 0.16), hullY + hullH * 0.85, waterSurfaceM - 10.0,
                0, 0, 0, (float)headingRad, 0.14f, 0.12f, 0, 0, 0, 0.52f, beam * 0.62f, hullH * 0.82f, halfLen * 0.30f,
                4.2f, 4.0f, 3.0f, Hash01(seed ^ 103UL), 0.56f, 0.74f, deckCol);
            // Stern half (aft -fwd): pitches stern-up (-0.48 rad) with cylindrical funnel tilting aft.
            EmitProxy(ProxyMotion.ShipHalfJackknife, false, eastM - fwdE * (len * 0.24), northM - fwdN * (len * 0.24), hullY, waterSurfaceM - 12.0,
                0, 0, 0, (float)headingRad, -0.14f, -0.16f, 0, 0, 0, -0.48f, beam, hullH, halfLen,
                4.2f, 4.0f, 3.0f, Hash01(seed ^ 107UL), 0.55f, 0.72f, hullCol);
            EmitProxy(ProxyMotion.ShipHalfJackknife, true, eastM - fwdE * (len * 0.18), northM - fwdN * (len * 0.18), hullY + hullH * 0.90, waterSurfaceM - 10.0,
                0, 0, 0, (float)headingRad, -0.14f, -0.16f, 0, 0, 0, -0.48f, beam * 0.26f, hullH * 1.15f, beam * 0.26f,
                4.2f, 4.0f, 3.0f, Hash01(seed ^ 109UL), 0.58f, 0.68f, new Color(0.18f, 0.19f, 0.20f));
        }

        for (int i = 0; i < 6; i++)
        {
            ulong s = seed ^ ((ulong)(i + 1) * 0x9E37_79B9UL);
            bool fire = i < 3;
            EmitPuff(eastM + (Hash01(s) - 0.5) * beamM * 0.55, northM + (Hash01(s ^ 3UL) - 0.5) * beamM * 0.55, baseAlt + 2.0 + i * 1.8,
                (Hash01(s ^ 5UL) - 0.5f) * 4.5f, (Hash01(s ^ 7UL) - 0.5f) * 4.5f, fire ? (11.5f + i * 3.5f) : (4.5f + i * 1.4f),
                0.55f, sc * (fire ? 0.45f : 0.65f), sc * (isTankerOrBleve ? 2.1f : 1.55f), fire ? (2.2f + i * 0.4f) : 4.0f,
                fire ? 2.0f : 1.0f, Hash01(s ^ 11UL), fire ? 0.90f : 0.58f, fire ? 1.0f : 0.0f,
                fire ? new Color(1.0f, 0.52f, 0.15f) : new Color(0.86f, 0.90f, 0.95f));
        }
        SpawnRadialChunks(eastM, northM, baseAlt + 3.5, waterSurfaceM - 1.5, 12, 7.0f, 16.0f, 13.0f, 17.0f, 1.45f, 3.8f, 3.0f, 0.28f, new Color(0.24f, 0.26f, 0.28f), seed ^ 41UL);
        SpawnMaritimeDeckTurretLaunch(eastM, northM, baseAlt + 4.5, waterSurfaceM, headingRad, seed ^ 0xCAFEUL);
    }

    public void SpawnMaritimeDeckTurretLaunch(double eastM, double northM, double altM, double waterSurfaceM, double headingRad, ulong seed)
    {
        EnsureResources();
        float ang = (float)headingRad + (Hash01(seed) - 0.5f) * 2.2f, spd = 6.5f + Hash01(seed ^ 5UL) * 8.5f;
        float ve = MathF.Sin(ang) * spd, vn = MathF.Cos(ang) * spd, vu = 16.5f + Hash01(seed ^ 7UL) * 7.5f;
        EmitProxy(ProxyMotion.Ballistic, false, eastM, northM, altM, waterSurfaceM - 2.0, ve, vn, vu,
            (float)headingRad, 0.0f, 0.0f, 3.8f, 3.1f, -2.5f, 0.0f, 3.6f, 2.0f, 4.2f, 4.5f, 0.1f,
            3.0f, Hash01(seed ^ 11UL), 0.54f, 0.62f, new Color(0.24f, 0.26f, 0.28f));
        EmitProxy(ProxyMotion.Ballistic, true, eastM + Math.Sin(headingRad) * 2.0, northM + Math.Cos(headingRad) * 2.0, altM + 0.8, waterSurfaceM - 2.0,
            ve * 1.04f, vn * 1.04f, vu * 1.02f, (float)headingRad, MathF.PI * 0.5f, 0.0f, 3.8f, 3.1f, -2.5f, 0.0f,
            0.46f, 5.4f, 0.46f, 4.5f, 0.1f, 3.0f, Hash01(seed ^ 19UL), 0.50f, 0.55f, new Color(0.18f, 0.19f, 0.21f));
    }

    public void SpawnMaritimeFireSmoke(double eastM, double northM, double altM, float intensity01, double beamM, ulong seed)
    {
        if (intensity01 <= 0.04f) return;
        EnsureResources();
        float k = Math.Clamp(intensity01, 0.05f, 1.0f), w = Math.Clamp((float)beamM * 0.42f, 2.2f, 10.0f);
        EmitPuff(eastM + (Hash01(seed) - 0.5) * w * 0.5, northM + (Hash01(seed ^ 3UL) - 0.5) * w * 0.5, altM,
            2.4f + (Hash01(seed ^ 7UL) - 0.5f) * 1.4f, 0.8f + (Hash01(seed ^ 11UL) - 0.5f) * 1.4f, 4.2f + k * 4.8f,
            0.28f, w * (0.60f + 0.40f * k), w * (2.4f + 2.0f * k), 4.5f + k * 3.5f,
            k > 0.68f && Hash01(seed ^ 17UL) < 0.25f ? 2.0f : 0.0f, Hash01(seed ^ 23UL),
            0.35f + 0.42f * k, k * 0.55f, new Color(0.09f, 0.085f, 0.08f));
    }

    public void SpawnMaritimeWaterlineFroth(double eastM, double northM, double waterSurfaceM, double lengthM, double beamM, ulong seed)
    {
        EnsureResources();
        float span = Math.Clamp((float)(lengthM * 0.38), 4.0f, 38.0f), w = Math.Clamp((float)(beamM * 0.72), 3.0f, 13.0f);
        for (int i = 0; i < 2; i++)
        {
            ulong s = seed ^ ((ulong)(i + 1) * 0x517C_C1B7UL);
            EmitPuff(eastM + (Hash01(s) - 0.5) * span, northM + (Hash01(s ^ 3UL) - 0.5) * span, waterSurfaceM + 0.8,
                (Hash01(s ^ 5UL) - 0.5f) * 2.5f, (Hash01(s ^ 7UL) - 0.5f) * 2.5f, 1.6f,
                0.65f, w * 0.70f, w * 2.0f, 2.6f, 1.0f, Hash01(s ^ 13UL), 0.44f, 0.0f, new Color(0.88f, 0.92f, 0.96f));
        }
    }

    /// <summary>Spawns a localized hydrogen fireball and multi-segment crumpling deflated blimp envelope falling to ground.</summary>
    public void SpawnBarrageBalloonDestruction(
        double eastM, double northM, double altM, double groundAltM, double headingRad, double scale, ulong seed)
    {
        EnsureResources();
        float sc = Math.Clamp((float)scale, 0.5f, 2.5f);
        float sinH = MathF.Sin((float)headingRad), cosH = MathF.Cos((float)headingRad);
        // Localized bright hydrogen rupture burst + billowing dark charcoal smoke.
        for (int i = 0; i < 6; i++)
        {
            ulong s = seed ^ ((ulong)(i + 1) * 0x9E37_79B9UL);
            bool core = i < 3;
            EmitPuff(eastM + (Hash01(s) - 0.5) * 4.5 * sc, northM + (Hash01(s ^ 3UL) - 0.5) * 4.5 * sc, altM + (Hash01(s ^ 5UL) - 0.5) * 3.5 * sc,
                (Hash01(s ^ 7UL) - 0.5f) * 5.0f, (Hash01(s ^ 11UL) - 0.5f) * 5.0f, core ? (5.5f + i * 2.2f) : (3.5f + i * 1.2f),
                0.48f, (core ? 5.2f : 4.5f) * sc, (core ? 15.0f : 18.0f) * sc, core ? (1.8f + i * 0.3f) : 4.6f,
                core ? 2.0f : 0.0f, Hash01(s ^ 13UL), core ? 0.92f : 0.78f, core ? 1.0f : 0.25f,
                core ? new Color(1.0f, 0.62f, 0.20f) : new Color(0.08f, 0.075f, 0.07f));
        }

        // 3 horizontal deflating cylindrical blimp lobes sagging into a folded envelope (zero vertical lava box!).
        float fallDur = Math.Clamp((float)(Math.Max(15.0, altM - groundAltM) / 13.5) + 2.5f, 4.0f, 28.0f);
        float driftE = (Hash01(seed ^ 19UL) - 0.5f) * 3.5f, driftN = (Hash01(seed ^ 23UL) - 0.5f) * 3.5f;
        float[] segOffsets = { -4.2f, 0.0f, 4.2f };
        float[] segDia = { 4.4f, 6.2f, 4.0f };
        float[] segLen = { 5.0f, 5.8f, 4.8f };
        float[] segFoldPitch = { MathF.PI * 0.5f + 0.32f, MathF.PI * 0.5f, MathF.PI * 0.5f - 0.36f };
        for (int k = 0; k < 3; k++)
        {
            double off = segOffsets[k] * sc;
            EmitProxy(ProxyMotion.BalloonDescent, true, eastM + sinH * off, northM + cosH * off, altM - Math.Abs(k - 1) * 0.7, groundAltM,
                driftE, driftN, -2.5f - k * 0.25f, (float)headingRad, segFoldPitch[k], (k - 1) * 0.22f,
                0.35f, (k - 1) * 0.28f, 0.55f, 0.0f, segDia[k] * sc, segLen[k] * sc, segDia[k] * 0.78f * sc,
                fallDur, 3.0f, 4.0f, Hash01(seed ^ ((ulong)(k + 29) * 0x9E37UL)), 0.54f, 0.90f, new Color(0.24f, 0.23f, 0.22f));
        }
        // Two torn tail stabilizer fins fluttering off the deflating bag.
        for (int f = 0; f < 2; f++)
        {
            float sign = f == 0 ? 1.0f : -1.0f;
            EmitProxy(ProxyMotion.Ballistic, false, eastM - sinH * 6.5 * sc, northM - cosH * 6.5 * sc, altM, groundAltM,
                driftE + sign * 3.5f, driftN - sign * 2.2f, 1.5f, (float)headingRad, 0.0f, 0.0f,
                2.2f * sign, 3.4f, 2.8f * sign, 0.0f, 4.6f * sc, 0.22f, 2.6f * sc,
                fallDur * 0.75f, 2.0f, 4.0f, Hash01(seed ^ ((ulong)(f + 61) * 0x517CUL)), 0.52f, 0.88f, new Color(0.32f, 0.33f, 0.34f));
        }
    }

    /// <summary>Spawns radar 80° topple sparks, gun/director cook-off sparks, or searchlight arc-flash shatter.</summary>
    public void SpawnAaaUnitDestruction(
        AaaEquipmentCategory category, double eastM, double northM, double altM, double groundAltM,
        double headingRad, double scale, double blastEastM, double blastNorthM, ulong seed)
    {
        if (category == AaaEquipmentCategory.BarrageBalloon)
        {
            SpawnBarrageBalloonDestruction(eastM, northM, altM, groundAltM, headingRad, scale, seed);
            return;
        }
        EnsureResources();
        float sc = Math.Clamp((float)scale, 0.5f, 2.5f);
        ComputeAwayDir(eastM, northM, blastEastM, blastNorthM, seed, out float awayE, out float awayN);
        bool isSl = category == AaaEquipmentCategory.Searchlight;
        bool isRad = category is AaaEquipmentCategory.EarlyWarningRadar or AaaEquipmentCategory.FireControlRadar;
        SpawnRadialChunks(eastM, northM, altM + (isRad ? 3.2 : 1.4), altM, isSl ? 10 : 7, 5.0f, 12.0f, 6.5f, 10.5f,
            (isSl ? 0.40f : 0.62f) * sc, 2.4f, 3.0f, isSl ? 0.35f : 0.26f,
            isSl ? new Color(0.75f, 0.88f, 1.0f) : new Color(0.28f, 0.27f, 0.24f), seed, awayE * 4.5f, awayN * 4.5f);
        for (int p = 0; p < 3; p++)
        {
            bool flash = p == 0;
            Color tint = isSl && flash ? new Color(0.72f, 0.88f, 1.0f) : (flash ? new Color(1.0f, 0.56f, 0.16f) : new Color(0.14f, 0.13f, 0.12f));
            EmitPuff(eastM, northM, altM + (isRad ? 3.0 : 1.5), awayE * 2.2f, awayN * 2.2f, flash ? 4.5f : (3.2f + p * 1.5f),
                0.7f, (flash ? 2.4f : 2.0f) * sc, (flash ? 7.0f : 9.0f) * sc, flash ? 0.9f : 3.0f,
                flash ? 2.0f : 0.0f, Hash01(seed ^ ((ulong)(p + 71) * 0x9E37UL)), flash ? 0.92f : 0.65f, flash ? 1.0f : 0.22f, tint);
        }
    }

    /// <summary>Spawns cylindrical tank-lid launches, cylindrical tower topples, sawtooth roof sheets, or bunker spall.</summary>
    public void SpawnStrategicFacilityCollapse(
        string shapeKind, StrategicComponentStage stage,
        double eastM, double northM, double altM, double radiusM, double heightM, double headingRad,
        double blastEastM, double blastNorthM, double equivalentTntKg, ulong seed)
    {
        EnsureResources();
        ComputeAwayDir(eastM, northM, blastEastM, blastNorthM, seed, out float awayE, out float awayN);
        float r = Math.Clamp((float)radiusM, 2.5f, 35.0f), h = Math.Clamp((float)heightM, 3.0f, 55.0f);
        double tnt = Math.Max(150.0, equivalentTntKg);

        if (shapeKind == "storage_tank")
        {
            // Cylindrical riveted-steel tank lid blasting skyward + buckling cylindrical tank drum (mode=3, zero building windows).
            CollapsePieceTrajectory lid = TargetCollapseModel.ComputeTankLidLaunch(h, awayE, awayN, tnt, seed);
            EmitProxy(ProxyMotion.Ballistic, true, eastM + lid.StartOffsetEastM, northM + lid.StartOffsetNorthM, altM + lid.StartOffsetUpM, altM,
                (float)lid.VelEastMs, (float)lid.VelNorthMs, (float)lid.VelUpMs,
                (float)headingRad, 0.0f, 0.0f, (float)lid.YawRateRadS, (float)lid.PitchRateRadS, (float)lid.RollRateRadS, 0.0f,
                r * 2.05f, Math.Clamp(h * 0.14f, 0.9f, 2.2f), r * 2.05f, Math.Clamp((float)lid.ImpactTimeSec, 2.0f, 9.5f), 3.0f,
                3.0f, Hash01(seed), 0.56f, 0.62f, new Color(0.46f, 0.45f, 0.43f));
            EmitProxy(ProxyMotion.TankWallBuckle, true, eastM, northM, altM, altM, 0, 0, 0,
                (float)headingRad, 0, 0, 0, 0, 0, 0, r * 2.0f, h * 0.92f, r * 2.0f, 1.45f, 0.25f,
                3.0f, Hash01(seed ^ 7UL), 0.60f, 0.72f, new Color(0.36f, 0.35f, 0.33f));
        }
        else if (shapeKind == "cracking_tower")
        {
            TargetCollapsePlan plan = TargetCollapseModel.PlanCollapse(
                CollapseTargetKind.CrackingTower, eastM, northM, h, r, blastEastM, blastNorthM, tnt, seed);
            float toppleYaw = MathF.Atan2((float)plan.ImpulseDirEast, (float)plan.ImpulseDirNorth);
            EmitProxy(ProxyMotion.HingedTopple, true, eastM, northM, altM, altM, 0, 0, 0,
                toppleYaw, 0, 0, 0, 0, 0, (float)Math.Clamp(plan.MaxTiltRad, 1.25, 1.52),
                Math.Max(2.8f, r * 0.85f), h, Math.Max(2.8f, r * 0.85f), Math.Clamp((float)plan.DurationSec, 2.2f, 3.5f), 1.5f,
                3.0f, Hash01(seed ^ 13UL), 0.54f, 0.62f, new Color(0.44f, 0.46f, 0.48f));
            SpawnRadialChunks(eastM, northM, altM + h * 0.45, altM, 8, 5.0f, 11.0f, 6.0f, 10.0f, 0.55f, 2.6f, 3.0f, 0.30f, new Color(0.32f, 0.30f, 0.28f), seed ^ 31UL);
        }
        else if (shapeKind is "bunker" or "magazine")
            SpawnRadialChunks(eastM, northM, altM + h * 0.85, altM, 14, 5.0f, 13.0f, 9.0f, 14.0f, 1.25f, 3.2f, 1.0f, 0.12f, new Color(0.54f, 0.52f, 0.48f), seed);
        else
        {
            TargetCollapsePlan plan = TargetCollapseModel.PlanCollapse(
                CollapseTargetKind.BuildingIndustrial, eastM, northM, h, r, blastEastM, blastNorthM, tnt, seed);
            int sheets = 8 + (int)(seed % 9UL);
            for (int i = 0; i < sheets; i++)
            {
                CollapsePieceTrajectory slab = TargetCollapseModel.ComputeRoofSlabTrajectory(i, sheets, in plan, seed);
                EmitProxy(ProxyMotion.Ballistic, false, eastM + slab.StartOffsetEastM, northM + slab.StartOffsetNorthM, altM + slab.StartOffsetUpM, altM,
                    (float)slab.VelEastMs, (float)slab.VelNorthMs, Math.Max(7.0f, (float)slab.VelUpMs),
                    (float)headingRad + i * 0.4f, 0.0f, 0.0f, (float)slab.YawRateRadS * 1.25f, (float)slab.PitchRateRadS * 1.35f, (float)slab.RollRateRadS * 1.45f, 0.0f,
                    Math.Clamp(r * 0.42f, 2.2f, 5.5f), 0.18f, Math.Clamp(r * 0.30f, 1.6f, 4.2f),
                    Math.Clamp((float)slab.ImpactTimeSec, 2.2f, 5.5f), 2.0f, 2.0f, Hash01(seed ^ ((ulong)i * 0x9E37UL)), 0.52f, 0.62f, new Color(0.42f, 0.44f, 0.46f));
            }
        }

        bool fiery = stage == StrategicComponentStage.CatastrophicDestroyed || shapeKind == "storage_tank";
        for (int p = 0; p < 5; p++)
        {
            float ang = p * (MathF.Tau / 5.0f);
            bool flame = fiery && p < 2;
            EmitPuff(eastM + MathF.Cos(ang) * r * 0.42, northM + MathF.Sin(ang) * r * 0.42, altM + h * (0.28 + 0.16 * p),
                awayE * 3.0f + MathF.Cos(ang) * 2.5f, awayN * 3.0f + MathF.Sin(ang) * 2.5f, flame ? (11.0f + p * 3.2f) : (4.2f + p * 1.4f),
                0.50f, r * 0.65f, r * (flame ? 2.4f : 2.2f), flame ? 2.4f : 4.2f, flame ? 2.0f : 0.0f,
                Hash01(seed ^ ((ulong)(p + 201) * 0x9E37UL)), flame ? 0.90f : 0.78f, flame ? 1.0f : 0.22f,
                flame ? new Color(1.0f, 0.50f, 0.14f) : new Color(0.11f, 0.10f, 0.095f));
        }
    }

    /// <summary>Spawns torn canopy leaves and shattered wood splinters when a shockwave sweeps forested tiles.</summary>
    public void SpawnForestBlastBurst(double eastM, double northM, double altM, double radiusM, double impulseStrength01, ulong seed)
    {
        EnsureResources();
        float str = Math.Clamp((float)impulseStrength01, 0.15f, 1.0f), rad = Math.Clamp((float)radiusM, 6.0f, 45.0f);
        int count = Math.Clamp((int)(8 + str * 14), 8, 22);
        for (int i = 0; i < count; i++)
        {
            ulong s = seed ^ ((ulong)(i + 1) * 0x517C_C1B7UL);
            float ang = Hash01(s) * MathF.Tau, dist = Hash01(s ^ 3UL) * rad * 0.65f;
            bool timber = (i & 1) == 0;
            float spd = (6.0f + Hash01(s ^ 5UL) * 14.0f) * (0.6f + 0.6f * str);
            EmitChunk(eastM + MathF.Cos(ang) * dist, northM + MathF.Sin(ang) * dist, altM + 4.0 + Hash01(s ^ 7UL) * 10.0, altM,
                MathF.Cos(ang) * spd, MathF.Sin(ang) * spd, 4.5f + Hash01(s ^ 9UL) * 9.5f,
                timber ? (0.75f + Hash01(s ^ 17UL) * 0.55f) : (0.50f + Hash01(s ^ 17UL) * 0.45f), 2.4f + Hash01(s ^ 19UL) * 1.8f,
                timber ? 2.0f : 0.0f, s, timber && str > 0.7f ? 0.22f : 0.0f,
                timber ? new Color(0.28f, 0.20f, 0.12f) : new Color(0.16f, 0.27f, 0.11f));
        }
    }

    public void Update(double dtSec, Vector3 cameraRenderPos)
    {
        if (!_resourcesBuilt || IsIdle) return;
        float dt = Math.Clamp((float)dtSec, 0.0f, 0.1f);
        double originE = _origin?.East ?? 0.0, originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        StepProxies(dt, originE, originN, globeAnchor, cameraRenderPos, out int boxVis, out int cylVis);
        UploadBatch(_proxyNode, _proxyMm, _boxBuf, boxVis);
        UploadBatch(_cylNode, _cylMm, _cylBuf, cylVis);
        UploadBatch(_chunkNode, _chunkMm, _chunkBuf, StepChunks(dt, originE, originN, globeAnchor, cameraRenderPos));
        UploadBatch(_puffNode, _puffMm, _puffBuf, StepPuffs(dt, originE, originN, globeAnchor, cameraRenderPos));
    }

    private void StepProxies(float dt, double originE, double originN, GlobeGeodesy.Frame? anchor, Vector3 camPos, out int boxVis, out int cylVis)
    {
        int active = 0; boxVis = 0; cylVis = 0;
        for (int i = 0; i < MaxProxies; i++)
        {
            ref ProxySlot p = ref _proxies[i];
            if (!p.Active) continue;
            p.AgeSec += dt;
            if (p.AgeSec >= p.DurationSec + p.HoldAfterSec) { p.Active = false; continue; }
            float prog = Math.Clamp(p.AgeSec / Math.Max(0.1f, p.DurationSec), 0.0f, 1.0f);
            float sx = p.ScaleX, sy = p.ScaleY, sz = p.ScaleZ;

            if (p.Motion == ProxyMotion.Ballistic && (p.AltM > p.GroundAltM + 0.05 || p.VelU > 0.0f))
            {
                p.VelU -= GravityMs2 * dt; p.EastM += p.VelE * dt; p.NorthM += p.VelN * dt; p.AltM += p.VelU * dt;
                p.YawRad += p.YawRate * dt; p.PitchRad += p.PitchRate * dt; p.RollRad += p.RollRate * dt;
                if (p.AltM <= p.GroundAltM)
                {
                    p.AltM = p.GroundAltM; p.VelE *= 0.25f; p.VelN *= 0.25f; p.VelU = 0.0f;
                    p.YawRate *= 0.2f; p.PitchRate *= 0.2f; p.RollRate *= 0.2f;
                }
            }
            else if (p.Motion == ProxyMotion.HingedTopple) p.PitchRad = p.MaxTiltRad * prog * prog;
            else if (p.Motion == ProxyMotion.ShipHalfJackknife)
            {
                float ease = 0.28f + 0.72f * (1.0f - (1.0f - prog) * (1.0f - prog));
                p.PitchRad = p.MaxTiltRad * ease;
                p.AltM = Math.Max(p.GroundAltM, p.AltM - dt * 0.95);
            }
            else if (p.Motion == ProxyMotion.TankWallBuckle) { sy *= 1.0f - 0.55f * prog * prog; sx *= 1.0f + 0.14f * prog; sz *= 1.0f + 0.14f * prog; }
            else if (p.Motion == ProxyMotion.BalloonDescent)
            {
                if (p.AltM > p.GroundAltM + 0.35)
                {
                    p.VelU = Math.Max(-14.0f, p.VelU - 4.8f * dt);
                    float d = MathF.Exp(-0.35f * dt); p.VelE *= d; p.VelN *= d;
                    p.EastM += p.VelE * dt; p.NorthM += p.VelN * dt; p.AltM = Math.Max(p.GroundAltM, p.AltM + p.VelU * dt);
                    p.PitchRad += p.PitchRate * dt * 0.35f; p.RollRad += p.RollRate * dt * 0.45f; p.YawRad += p.YawRate * dt * 0.35f;
                    if ((p.TrailAccum += dt) >= 0.24f)
                    {
                        p.TrailAccum = 0.0f;
                        EmitPuff(p.EastM, p.NorthM, p.AltM + 0.8, 1.4f, 0.4f, 3.6f, 0.32f, 2.8f, 11.5f, 3.8f,
                            p.AgeSec < 2.2f ? 2.0f : 0.0f, Hash01((ulong)(p.AgeSec * 1000.0f) ^ (ulong)(i * 37 + 77)),
                            0.72f, p.AgeSec < 2.8f ? 0.70f : 0.08f, new Color(0.08f, 0.075f, 0.07f));
                    }
                }
                else p.AltM = p.GroundAltM;
                float cr = 1.0f - 0.52f * Math.Min(1.0f, p.AgeSec * 0.32f);
                sx *= cr; sy *= 0.82f + 0.18f * cr; sz *= cr * 0.78f;
            }

            active++;
            if (boxVis + cylVis >= _proxyBudget) continue;
            MaritimeVesselRenderer.ComputeLocalFrame(Globe, p.EastM, p.NorthM, p.AltM, originE, originN, anchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
            if ((pos - camPos).LengthSquared() > _maxRenderDistSq) continue;
            Basis local = new Basis(eastAxis, upAxis, -northAxis)
                * Basis.FromEuler(new Vector3(p.PitchRad, -p.YawRad, p.RollRad))
                * Basis.FromScale(new Vector3(sx, sy, sz));
            Color col = new(p.Albedo.R, p.Albedo.G, p.Albedo.B, p.Roughness);
            Color cus = new(prog, p.Mode, p.Seed, p.Scorch);
            if (p.UseCylinder && cylVis < MaxCylProxies) WriteInst(_cylBuf, cylVis++, local, pos, col, cus);
            else if (!p.UseCylinder && boxVis < MaxProxies) WriteInst(_boxBuf, boxVis++, local, pos, col, cus);
        }
        ActiveProxyCount = active;
    }

    private int StepChunks(float dt, double originE, double originN, GlobeGeodesy.Frame? anchor, Vector3 camPos)
    {
        int active = 0, vis = 0;
        for (int i = 0; i < MaxChunks; i++)
        {
            ref ChunkSlot c = ref _chunks[i];
            if (!c.Active) continue;
            c.AgeSec += dt;
            if (c.AgeSec >= c.LifeSec) { c.Active = false; continue; }
            if (c.AltM > c.GroundAltM + 0.04 || c.VelU > 0.0f)
            {
                c.VelU -= GravityMs2 * dt; c.EastM += c.VelE * dt; c.NorthM += c.VelN * dt; c.AltM += c.VelU * dt;
                c.RotX += c.SpinX * dt; c.RotY += c.SpinY * dt; c.RotZ += c.SpinZ * dt;
                if (c.AltM <= c.GroundAltM)
                {
                    c.AltM = c.GroundAltM; c.VelE *= 0.25f; c.VelN *= 0.25f; c.VelU = 0.0f;
                    c.SpinX *= 0.15f; c.SpinY *= 0.15f; c.SpinZ *= 0.15f;
                }
            }
            active++;
            if (vis >= _chunkBudget) continue;
            MaritimeVesselRenderer.ComputeLocalFrame(Globe, c.EastM, c.NorthM, c.AltM, originE, originN, anchor, out Vector3 pos, out _, out _, out _);
            if ((pos - camPos).LengthSquared() > _maxRenderDistSq) continue;
            Basis rot = Basis.FromEuler(new Vector3(c.RotX, c.RotY, c.RotZ)) * Basis.FromScale(new Vector3(c.Scale, c.Scale, c.Scale));
            WriteInst(_chunkBuf, vis++, rot, pos, new Color(c.Albedo.R, c.Albedo.G, c.Albedo.B, 1.0f),
                new Color(Math.Clamp(c.AgeSec / Math.Max(0.05f, c.LifeSec), 0.0f, 1.0f), c.MaterialKind, c.Seed, c.InitialHeat));
        }
        ActiveChunkCount = active;
        return vis;
    }

    private int StepPuffs(float dt, double originE, double originN, GlobeGeodesy.Frame? anchor, Vector3 camPos)
    {
        int active = 0, vis = 0;
        for (int i = 0; i < MaxPuffs; i++)
        {
            ref PuffSlot p = ref _puffs[i];
            if (!p.Active) continue;
            p.AgeSec += dt;
            if (p.AgeSec >= p.LifeSec) { p.Active = false; continue; }
            float drag = MathF.Exp(-p.Drag * dt);
            p.EastM += p.VelE * dt; p.NorthM += p.VelN * dt; p.AltM += p.VelU * dt;
            p.VelE *= drag; p.VelN *= drag; p.VelU *= drag;
            active++;
            if (vis >= _puffBudget) continue;
            MaritimeVesselRenderer.ComputeLocalFrame(Globe, p.EastM, p.NorthM, p.AltM, originE, originN, anchor, out Vector3 pos, out _, out _, out _);
            if ((pos - camPos).LengthSquared() > _maxRenderDistSq) continue;
            float normAge = Math.Clamp(p.AgeSec / Math.Max(0.05f, p.LifeSec), 0.0f, 1.0f);
            float sc = Mathf.Lerp(p.StartScale, p.EndScale, MathF.Pow(normAge, 0.72f));
            WriteInst(_puffBuf, vis++, Basis.FromScale(new Vector3(sc, sc, sc)), pos,
                new Color(p.Tint.R, p.Tint.G, p.Tint.B, p.Underglow), new Color(normAge, p.Kind, p.Seed, p.Opacity));
        }
        ActivePuffCount = active;
        return vis;
    }

    private void SpawnRadialChunks(
        double e, double n, double alt, double gAlt, int count, float minSpd, float maxSpd,
        float minUp, float maxUp, float baseScale, float life, float kind, float heat, Color col,
        ulong seed, float biasE = 0.0f, float biasN = 0.0f)
    {
        for (int i = 0; i < count; i++)
        {
            ulong s = seed ^ ((ulong)(i + 1) * 0xBF58_476DUL);
            float ang = Hash01(s) * MathF.Tau, spd = minSpd + Hash01(s ^ 3UL) * (maxSpd - minSpd);
            EmitChunk(e, n, alt, gAlt, biasE + MathF.Cos(ang) * spd, biasN + MathF.Sin(ang) * spd,
                minUp + Hash01(s ^ 7UL) * (maxUp - minUp), baseScale * (0.7f + Hash01(s ^ 17UL) * 0.6f), life, kind, s, heat, col);
        }
    }

    private void EmitProxy(
        ProxyMotion motion, bool useCylinder, double e, double n, double alt, double gAlt, float ve, float vn, float vu,
        float yaw, float pitch, float roll, float yRate, float pRate, float rRate, float maxTilt, float sx, float sy, float sz,
        float dur, float hold, float mode, float seed, float scorch, float rough, Color albedo)
    {
        _proxies[_proxyCursor] = new ProxySlot
        {
            Active = true, UseCylinder = useCylinder, Motion = motion, EastM = e, NorthM = n, AltM = alt, GroundAltM = gAlt,
            VelE = ve, VelN = vn, VelU = vu, YawRad = yaw, PitchRad = pitch, RollRad = roll, YawRate = yRate, PitchRate = pRate, RollRate = rRate,
            MaxTiltRad = maxTilt, ScaleX = sx, ScaleY = sy, ScaleZ = sz, DurationSec = dur, HoldAfterSec = hold,
            Mode = mode, Seed = seed, Scorch = scorch, Roughness = rough, Albedo = albedo,
        };
        _proxyCursor = (_proxyCursor + 1) % MaxProxies;
        ActiveProxyCount = Math.Min(MaxProxies, ActiveProxyCount + 1);
    }

    private void EmitChunk(double e, double n, double alt, double gAlt, float ve, float vn, float vu, float sc, float life, float kind, ulong s, float heat, Color albedo)
    {
        _chunks[_chunkCursor] = new ChunkSlot
        {
            Active = true, EastM = e, NorthM = n, AltM = alt, GroundAltM = gAlt, VelE = ve, VelN = vn, VelU = vu,
            SpinX = (Hash01(s ^ 9UL) - 0.5f) * 10.0f, SpinY = (Hash01(s ^ 11UL) - 0.5f) * 10.0f,
            SpinZ = (Hash01(s ^ 13UL) - 0.5f) * 10.0f, Scale = sc, LifeSec = life,
            MaterialKind = kind, Seed = Hash01(s ^ 19UL), InitialHeat = heat, Albedo = albedo,
        };
        _chunkCursor = (_chunkCursor + 1) % MaxChunks;
        ActiveChunkCount = Math.Min(MaxChunks, ActiveChunkCount + 1);
    }

    private void EmitPuff(double e, double n, double alt, float ve, float vn, float vu, float drag, float s0, float s1, float life, float kind, float seed, float opacity, float underglow, Color tint)
    {
        _puffs[_puffCursor] = new PuffSlot
        {
            Active = true, EastM = e, NorthM = n, AltM = alt, VelE = ve, VelN = vn, VelU = vu, Drag = drag,
            StartScale = s0, EndScale = s1, LifeSec = life, Kind = kind, Seed = seed, Opacity = opacity, Underglow = underglow, Tint = tint,
        };
        _puffCursor = (_puffCursor + 1) % MaxPuffs;
        ActivePuffCount = Math.Min(MaxPuffs, ActivePuffCount + 1);
    }

    private void EnsureResources()
    {
        if (_resourcesBuilt || DisplayServer.GetName() == "headless") return;
        _proxyMat = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/structure_collapse.gdshader") };
        _chunkMat = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/detonation_chunk.gdshader"), RenderPriority = 3 };
        _puffMat = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"), RenderPriority = 2 };
        _puffMat.SetShaderParameter(ParamUsePaletteTint, true);
        _puffMat.SetShaderParameter(ParamFireUnderglow, 1.0f);
        TryBindBakedPlumeAtlases(_puffMat);

        // CastShadow = Off across all transient VFX pools to stay inside the <= 16 batched draw budget.
        (_proxyNode, _proxyMm) = CreatePool("EntityCollapseProxies", BuildUnitBasePivotBox(), _proxyMat, MaxProxies);
        (_cylNode, _cylMm) = CreatePool("EntityCylindricalProxies", BuildUnitCylinderMesh(), _proxyMat, MaxCylProxies);
        (_chunkNode, _chunkMm) = CreatePool("EntityDebrisChunks", BuildUnitShardMesh(), _chunkMat, MaxChunks);
        (_puffNode, _puffMm) = CreatePool("EntityBurstPuffs", new QuadMesh { Size = Vector2.One }, _puffMat, MaxPuffs);

        ApplyBlastLights(_proxyMat); ApplyBlastLights(_chunkMat); ApplyBlastLights(_puffMat);
        ApplyCloudOverlay(_chunkMat); ApplyCloudOverlay(_puffMat);
        _cloudShadow.ApplyTo(_proxyMat); _cloudShadow.ApplyTo(_chunkMat); _cloudShadow.ApplyTo(_puffMat);
        _resourcesBuilt = true;
    }

    private (MultiMeshInstance3D, MultiMesh) CreatePool(string name, Mesh mesh, Material mat, int capacity)
    {
        var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, UseColors = true, UseCustomData = true, Mesh = mesh, InstanceCount = capacity, VisibleInstanceCount = 0, CustomAabb = SharedBounds };
        var node = new MultiMeshInstance3D { Name = name, Multimesh = mm, MaterialOverride = mat, CustomAabb = SharedBounds, GIMode = GeometryInstance3D.GIModeEnum.Disabled, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off, Visible = false };
        AddChild(node);
        return (node, mm);
    }

    private static void TryBindBakedPlumeAtlases(ShaderMaterial mat)
    {
        const string dir = "res://assets/vfx/explosions/";
        string b = dir + "fireball_billow_8x8.png", fl = dir + "fireball_flow_8x8.png", p6 = dir + "plume_6way_pos_8x8.png", n6 = dir + "plume_6way_neg_8x8.png";
        if (!ResourceLoader.Exists(b) || !ResourceLoader.Exists(fl) || !ResourceLoader.Exists(p6) || !ResourceLoader.Exists(n6)) { mat.SetShaderParameter(ParamUseBakedAtlas, false); return; }
        Texture2D? tb = ResourceLoader.Load<Texture2D>(b), tf = ResourceLoader.Load<Texture2D>(fl), tp = ResourceLoader.Load<Texture2D>(p6), tn = ResourceLoader.Load<Texture2D>(n6);
        if (tb is not null && tf is not null && tp is not null && tn is not null)
        {
            mat.SetShaderParameter(ParamFireballBillow, tb); mat.SetShaderParameter(ParamFireballFlow, tf);
            mat.SetShaderParameter(ParamPlume6WayPos, tp); mat.SetShaderParameter(ParamPlume6WayNeg, tn);
            mat.SetShaderParameter(ParamUseBakedAtlas, true);
        }
    }

    private void ApplyBlastLights(ShaderMaterial? mat) { if (mat is null) return; mat.SetShaderParameter(ParamBlastPosRad, _blastPosRad); mat.SetShaderParameter(ParamBlastColEnergy, _blastColEnergy); }
    private void ApplyCloudOverlay(ShaderMaterial? mat) { if (mat is null) return; mat.SetShaderParameter(ParamCloudVolEnabled, _cloudActive ? 1.0f : 0.0f); if (_cloudActive && _cloudTex is not null) mat.SetShaderParameter(ParamCloudVolTex, _cloudTex); }

    private static void ApplyUnshadedAtmos(ShaderMaterial? mat, Vector3 sunDir, Color sunCol, float sunEnergy, float sunRef, float ambient, Color skyHor, Color skyTop, float hdr, float rf)
    {
        if (mat is null) return;
        mat.SetShaderParameter(ParamSunDir, sunDir); mat.SetShaderParameter(ParamSunColor, sunCol);
        mat.SetShaderParameter(ParamSunEnergy, sunEnergy); mat.SetShaderParameter(ParamSunEnergyRef, sunRef);
        mat.SetShaderParameter(ParamAmbientEnergy, ambient); mat.SetShaderParameter(ParamSkyHorizon, skyHor);
        mat.SetShaderParameter(ParamSkyTop, skyTop); mat.SetShaderParameter(ParamHdrEmissionScale, hdr); mat.SetShaderParameter(ParamReduceFlashes, rf);
    }

    private static void UploadBatch(MultiMeshInstance3D? node, MultiMesh? mm, float[] buf, int count)
    {
        if (node is null || mm is null) return;
        if (count <= 0) { mm.VisibleInstanceCount = 0; node.Visible = false; return; }
        mm.Buffer = buf; mm.VisibleInstanceCount = count; node.Visible = true;
    }

    private static void SetBatchCount(MultiMeshInstance3D? node, MultiMesh? mm, int count) { if (node is null || mm is null) return; mm.VisibleInstanceCount = count; node.Visible = count > 0; }

    private static void WriteInst(float[] buf, int idx, in Basis b, in Vector3 pos, in Color col, in Color custom)
    {
        int o = idx * FloatsPerInstance;
        buf[o + 0] = b.X.X; buf[o + 1] = b.Y.X; buf[o + 2] = b.Z.X; buf[o + 3] = pos.X;
        buf[o + 4] = b.X.Y; buf[o + 5] = b.Y.Y; buf[o + 6] = b.Z.Y; buf[o + 7] = pos.Y;
        buf[o + 8] = b.X.Z; buf[o + 9] = b.Y.Z; buf[o + 10] = b.Z.Z; buf[o + 11] = pos.Z;
        buf[o + 12] = col.R; buf[o + 13] = col.G; buf[o + 14] = col.B; buf[o + 15] = col.A;
        buf[o + 16] = custom.R; buf[o + 17] = custom.G; buf[o + 18] = custom.B; buf[o + 19] = custom.A;
    }

    private static void ComputeAwayDir(double e, double n, double be, double bn, ulong seed, out float awayE, out float awayN)
    {
        double de = e - be, dn = n - bn, d2 = de * de + dn * dn;
        if (d2 > 1e-4) { double inv = 1.0 / Math.Sqrt(d2); awayE = (float)(de * inv); awayN = (float)(dn * inv); return; }
        float a = Hash01(seed) * MathF.Tau; awayE = MathF.Cos(a); awayN = MathF.Sin(a);
    }

    private static float Hash01(ulong x)
    {
        x ^= x >> 30; x *= 0xBF58476D1CE4E5B9UL;
        x ^= x >> 27; x *= 0x94D049BB133111EBUL;
        x ^= x >> 31;
        return (x & 0xFFFFFFUL) * (1.0f / 16777216.0f);
    }

    private static ArrayMesh BuildUnitBasePivotBox()
    {
        var st = new SurfaceTool(); st.Begin(Mesh.PrimitiveType.Triangles);
        Vector3[] c = { new(-0.5f, 0.0f, -0.5f), new(0.5f, 0.0f, -0.5f), new(0.5f, 1.0f, -0.5f), new(-0.5f, 1.0f, -0.5f), new(-0.5f, 0.0f, 0.5f), new(0.5f, 0.0f, 0.5f), new(0.5f, 1.0f, 0.5f), new(-0.5f, 1.0f, 0.5f) };
        int[] f = { 0,1,2, 0,2,3, 5,4,7, 5,7,6, 4,0,3, 4,3,7, 1,5,6, 1,6,2, 3,2,6, 3,6,7, 4,5,1, 4,1,0 };
        for (int i = 0; i < f.Length; i++) st.AddVertex(c[f[i]]);
        st.GenerateNormals(); return st.Commit();
    }

    private static ArrayMesh BuildUnitCylinderMesh()
    {
        const int segs = 16;
        var st = new SurfaceTool(); st.Begin(Mesh.PrimitiveType.Triangles);
        Vector3 botC = new(0.0f, 0.0f, 0.0f), topC = new(0.0f, 1.0f, 0.0f);
        for (int i = 0; i < segs; i++)
        {
            float a0 = i * (MathF.Tau / segs), a1 = (i + 1) * (MathF.Tau / segs);
            Vector3 b0 = new(MathF.Cos(a0) * 0.5f, 0.0f, MathF.Sin(a0) * 0.5f);
            Vector3 b1 = new(MathF.Cos(a1) * 0.5f, 0.0f, MathF.Sin(a1) * 0.5f);
            Vector3 t0 = new(b0.X, 1.0f, b0.Z), t1 = new(b1.X, 1.0f, b1.Z);
            st.AddVertex(b0); st.AddVertex(t1); st.AddVertex(t0);
            st.AddVertex(b0); st.AddVertex(b1); st.AddVertex(t1);
            st.AddVertex(topC); st.AddVertex(t0); st.AddVertex(t1);
            st.AddVertex(botC); st.AddVertex(b1); st.AddVertex(b0);
        }
        st.GenerateNormals(); return st.Commit();
    }

    private static ArrayMesh BuildUnitShardMesh()
    {
        var st = new SurfaceTool(); st.Begin(Mesh.PrimitiveType.Triangles);
        Vector3[] v = { new(0.0f, 1.0f, 0.0f), new(0.95f, 0.1f, 0.0f), new(0.0f, -0.1f, 0.95f), new(-0.92f, 0.15f, 0.0f), new(0.0f, 0.05f, -0.92f), new(0.0f, -1.0f, 0.0f) };
        int[] f = { 0,1,2, 0,2,3, 0,3,4, 0,4,1, 5,2,1, 5,3,2, 5,4,3, 5,1,4 };
        for (int i = 0; i < f.Length; i++) st.AddVertex(v[f[i]]);
        st.GenerateNormals(); return st.Commit();
    }
}
