using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Combat;

/// <summary>
/// Event-driven, pooled (<c>256</c>-instance) heavy AA cordite flak puff and light *Zerleger*
/// self-destruct renderer driven strictly by physical shell detonation events from
/// <see cref="AaaBatteryModel"/> (SP) or <c>TypeAaaBallisticEvent</c> (MP) (Spec 0164 / ADR-0069).
///
/// <para>Uses the upgraded ADR-0015 <c>flak_burst.gdshader</c> with per-instance faction/caliber
/// cordite tinting (<c>COLOR.b</c>: <c>0.0</c> Axis charcoal-black, <c>0.5</c> Allied slate-grey/tan,
/// <c>1.0</c> crisp light-grey/white *Zerleger*), <c>25–40 s</c> heavy wind-drifting persistence,
/// zero per-frame managed heap allocations, and strict zero-cost hiding when idle.</para>
/// </summary>
public sealed partial class FlakBurstPoolFx : Node3D
{
    public const int MaxActiveFlakPuffs = 256;
    public const int MaxSelfDestructPuffs = 48;

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";

    private struct FlakPuffSlot
    {
        public bool Active;
        public bool IsSelfDestruct;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public float AgeSec;
        public float LifeSec;
        public float BaseRadiusM;
        public float PeakRadiusM;
        public float FlashDurationSec;
        public float CorditeTint; // 0.0 Axis black, 0.5 Allied grey-tan, 1.0 Zerleger white
        public float BaseOpacity;
        public float ThermalRiseRate;
        public float Seed01;
    }

    private readonly FlakPuffSlot[] _puffs = new FlakPuffSlot[MaxActiveFlakPuffs];
    private readonly float[] _mmBuf = new float[MaxActiveFlakPuffs * MultiMeshBulkUpload.StrideTransformColorCustom];
    private int _cursor;
    private int _activeCount;
    private int _activeSelfDestructCount;

    private float _windEastMs = 3.5f;
    private float _windNorthMs = 1.2f;

    private RenderOrigin? _origin;
    private ShaderMaterial? _material;
    private MultiMesh? _mm;
    private Rid _mmRid;
    private MultiMeshInstance3D? _node;
    private int _lastVisibleCount;
    private int _lastSkyRevision = -1;
    private int _prewarmFramesLeft;

    internal GlobeRender? Globe { get; set; }

    public int VisiblePuffCount { get; private set; }

    public override void _Ready()
    {
        SetProcess(false);
        EnsureResources();
        if (!string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            ArmPipelinePrewarm();
        }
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

    public void SetWind(double speedMs, double directionFromDeg)
    {
        if (!double.IsFinite(speedMs) || !double.IsFinite(directionFromDeg))
        {
            return;
        }

        double blowRad = (directionFromDeg + 180.0) * Math.PI / 180.0;
        double clamped = Math.Clamp(speedMs, 0.0, 32.0);
        _windEastMs = (float)(Math.Sin(blowRad) * clamped);
        _windNorthMs = (float)(Math.Cos(blowRad) * clamped);
    }

    public void SetWindVectorEnu(Vec3 surfaceWindEnu)
    {
        if (!double.IsFinite(surfaceWindEnu.X) || !double.IsFinite(surfaceWindEnu.Y))
        {
            return;
        }

        _windEastMs = (float)Math.Clamp(surfaceWindEnu.X, -32.0, 32.0);
        _windNorthMs = (float)Math.Clamp(surfaceWindEnu.Y, -32.0, 32.0);
    }

    public void ResetAll()
    {
        Array.Clear(_puffs);
        _activeCount = 0;
        _activeSelfDestructCount = 0;
        _cursor = 0;
        VisiblePuffCount = 0;
        if (_prewarmFramesLeft <= 0 && _mm is not null)
        {
            MultiMeshBulkUpload.Commit(_mmRid, _node, _mmBuf, 0, ref _lastVisibleCount);
        }
    }

    /// <summary>
    /// Spawns one physical heavy AA airburst or light *Zerleger* self-destruct puff in theatre-local ENU metres.
    /// Zero heap allocations.
    /// </summary>
    public void SpawnAirburst(
        Vec3 posEnu,
        AaaFaction faction,
        byte caliberCode,
        byte radiusCode,
        byte seed,
        bool isSelfDestruct)
    {
        if (!double.IsFinite(posEnu.X) || !double.IsFinite(posEnu.Y) || !double.IsFinite(posEnu.Z))
        {
            return;
        }

        float s01 = ((seed * 73u + 19u) & 0xFFu) * (1.0f / 255.0f);
        float s02 = ((seed * 151u + 41u) & 0xFFu) * (1.0f / 255.0f);

        float tint;
        float lifeSec;
        float baseR;
        float peakR;
        float flashDur;
        float opacity;
        float rise;

        if (isSelfDestruct)
        {
            // Crisp compact light-grey/white 20/37/40 mm Zerleger self-destruct wisp.
            // Kept compact & short-lived (2.4-3.8 s) and capped to MaxSelfDestructPuffs so
            // light AA bursts never bloat 4K overdraw or evict 25-40 s heavy flak clouds.
            tint = 1.0f;
            bool isMedium = (caliberCode & 0x03) >= 1;
            lifeSec = isMedium ? (3.4f + s01 * 1.6f) : (2.2f + s01 * 1.3f);
            float medScale = isMedium ? 1.45f : 1.0f;
            baseR = 0.85f * medScale;
            peakR = (2.0f + s02 * 1.1f) * medScale;
            flashDur = 0.075f;
            opacity = 0.78f;
            rise = 0.14f;
        }
        else
        {
            // Heavy AA airburst: 25-40 s drifting cordite cloud (Axis charcoal-black vs Allied slate-grey/tan).
            bool superHeavy = (caliberCode & 0x03) >= 3 || radiusCode >= 3;
            float calScale = superHeavy ? 1.28f : 1.0f;
            tint = faction == AaaFaction.Axis ? 0.0f : 0.5f;
            lifeSec = (faction == AaaFaction.Axis ? 28.0f : 25.0f) + s01 * 12.0f;
            baseR = 4.5f * calScale;
            peakR = (17.5f + s02 * 6.5f) * calScale;
            flashDur = superHeavy ? 0.16f : 0.14f;
            opacity = faction == AaaFaction.Axis ? 0.96f : 0.88f;
            rise = 0.42f;
        }

        AllocateSlot(
            posEnu.X, posEnu.Y, posEnu.Z,
            lifeSec, baseR, peakR, flashDur, tint, opacity, rise, s01, isSelfDestruct);
    }

    /// <summary>Spawns a brief ground-level cordite dust/smoke ring at a heavy gun muzzle pit (0 B alloc).</summary>
    public void SpawnMuzzleDust(Vec3 muzzlePosEnu, AaaFaction faction, byte caliberCode, byte seed)
    {
        if (!double.IsFinite(muzzlePosEnu.X) || !double.IsFinite(muzzlePosEnu.Y) || !double.IsFinite(muzzlePosEnu.Z))
        {
            return;
        }

        bool isHeavy = (caliberCode & 0x03) >= 2;
        float s01 = ((seed * 97u + 31u) & 0xFFu) * (1.0f / 255.0f);
        float tint = faction == AaaFaction.Axis ? 0.42f : 0.58f;
        float lifeSec = isHeavy ? (4.5f + s01 * 2.5f) : (2.0f + s01 * 1.2f);
        float baseR = isHeavy ? 2.2f : 0.7f;
        float peakR = isHeavy ? (7.5f + s01 * 3.0f) : (2.2f + s01 * 1.0f);
        AllocateSlot(
            muzzlePosEnu.X, muzzlePosEnu.Y, muzzlePosEnu.Z + (isHeavy ? 1.2 : 0.5),
            lifeSec, baseR, peakR, flashDurationSec: 0.0f, tint, opacity: isHeavy ? 0.52f : 0.32f,
            thermalRiseRate: isHeavy ? 0.65f : 0.25f, s01, isSelfDestruct: !isHeavy);
    }

    public void UpdateFx(double delta)
    {
        if (_activeCount <= 0)
        {
            if (_prewarmFramesLeft > 0)
            {
                _prewarmFramesLeft--;
                if (_prewarmFramesLeft == 0 && _mm is not null)
                {
                    MultiMeshBulkUpload.Commit(_mmRid, _node, _mmBuf, 0, ref _lastVisibleCount);
                }
                return;
            }
            if (VisiblePuffCount != 0 || _lastVisibleCount != 0)
            {
                VisiblePuffCount = 0;
                if (_mm is not null)
                {
                    MultiMeshBulkUpload.Commit(_mmRid, _node, _mmBuf, 0, ref _lastVisibleCount);
                }
            }
            return;
        }

        _prewarmFramesLeft = 0;
        EnsureResources();
        if (_mm is null || _node is null || _material is null)
        {
            return;
        }

        if (_origin is not null && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;

        SkyAtmosphereState sky = SkyAtmosphereModel.Current;
        int skyRev = SkyAtmosphereModel.CurrentRevision;
        if (skyRev != _lastSkyRevision)
        {
            _lastSkyRevision = skyRev;
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            _material.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
            _material.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(sky.DirectionalLightColor));
            _material.SetShaderParameter(SunEnergyParam, sky.DirectionalLightEnergy);
            _material.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(sky.SkyHorizonColor));
            _material.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(sky.SkyTopColor));
        }

        float nightFactor = FlakAndSearchlightModel.ComputeSearchlightFactor(sky.SunElevationDegrees);

        // Pass 1: advance puff lifecycles & altitude wind drift, collecting up to 8 active flash sources.
        Span<int> flashSlots = stackalloc int[8];
        int flashCount = 0;
        int alive = 0;
        int aliveSelfDestruct = 0;

        for (int i = 0; i < MaxActiveFlakPuffs; i++)
        {
            ref FlakPuffSlot p = ref _puffs[i];
            if (!p.Active)
            {
                continue;
            }

            p.AgeSec += dt;
            if (p.AgeSec >= p.LifeSec)
            {
                p.Active = false;
                continue;
            }

            // Altitude Ekman wind amplification (~1.0x surface to 1.6x at 6 km) so puffs visibly drift.
            float altWindScale = 1.0f + Math.Clamp((float)(p.AltitudeM / 10_000.0), 0.0f, 0.75f);
            p.EastM += _windEastMs * altWindScale * dt;
            p.NorthM += _windNorthMs * altWindScale * dt;
            float riseDecay = MathF.Exp(-p.AgeSec * 0.16f);
            p.AltitudeM += p.ThermalRiseRate * riseDecay * dt;

            if (p.FlashDurationSec > 0.0f && p.AgeSec < p.FlashDurationSec && flashCount < flashSlots.Length)
            {
                flashSlots[flashCount++] = i;
            }

            alive++;
            if (p.IsSelfDestruct) aliveSelfDestruct++;
        }

        _activeCount = alive;
        _activeSelfDestructCount = aliveSelfDestruct;
        if (alive == 0)
        {
            VisiblePuffCount = 0;
            MultiMeshBulkUpload.Commit(_mmRid, _node, _mmBuf, 0, ref _lastVisibleCount);
            return;
        }

        // Pass 2: pack visible MultiMesh instances into contiguous buffer (0 B alloc, zero RD::buffer_get_data stall).
        int written = 0;
        for (int i = 0; i < MaxActiveFlakPuffs; i++)
        {
            ref readonly FlakPuffSlot p = ref _puffs[i];
            if (!p.Active)
            {
                continue;
            }

            float ageNorm = Math.Clamp(p.AgeSec / p.LifeSec, 0.0f, 1.0f);

            // Rapid explosive bloom in first 0.6 s, slow turbulent expansion over remaining lifecycle.
            float bloom = 1.0f - MathF.Exp(-p.AgeSec * 3.8f);
            float slowExpand = 1.0f + ageNorm * 0.42f;
            float radiusM = (p.BaseRadiusM + (p.PeakRadiusM - p.BaseRadiusM) * bloom) * slowExpand;

            float flash = 0.0f;
            if (p.FlashDurationSec > 0.0f && p.AgeSec < p.FlashDurationSec)
            {
                float fu = 1.0f - (p.AgeSec / p.FlashDurationSec);
                flash = fu * fu;
            }

            // Hold dense cordite cloud visible across the middle lifecycle, fading gracefully in final 30%.
            float fadeIn = Math.Clamp(p.AgeSec / 0.08f, 0.35f, 1.0f);
            float fadeOut = ageNorm < 0.68f ? 1.0f : Math.Clamp(1.0f - (ageNorm - 0.68f) / 0.32f, 0.0f, 1.0f);
            float opacity = p.BaseOpacity * fadeIn * (fadeOut * fadeOut * (3.0f - 2.0f * fadeOut));

            float nearbyFlash = 0.0f;
            if (nightFactor > 0.01f && flashCount > 0)
            {
                for (int f = 0; f < flashCount; f++)
                {
                    int fi = flashSlots[f];
                    if (fi == i) continue;
                    ref readonly FlakPuffSlot src = ref _puffs[fi];
                    double de = p.EastM - src.EastM;
                    double dn = p.NorthM - src.NorthM;
                    double du = p.AltitudeM - src.AltitudeM;
                    double d2 = de * de + dn * dn + du * du;
                    if (d2 < 260.0 * 260.0)
                    {
                        float srcFu = 1.0f - (src.AgeSec / src.FlashDurationSec);
                        float att = 1.0f - (float)(Math.Sqrt(d2) / 260.0);
                        float contrib = att * att * (srcFu * srcFu);
                        if (contrib > nearbyFlash) nearbyFlash = contrib;
                    }
                }
            }

            Vector3 pos = ComputePoint(p.EastM, p.NorthM, p.AltitudeM, originE, originN, globeAnchor);
            float diameter = radiusM * 2.0f;
            var tf = new Transform3D(Basis.FromScale(new Vector3(diameter, diameter, diameter)), pos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _mmBuf,
                written++,
                in tf,
                new Color(nearbyFlash, nightFactor, p.CorditeTint, 1.0f),
                new Color(ageNorm, flash, p.Seed01, opacity));
        }

        VisiblePuffCount = written;
        MultiMeshBulkUpload.Commit(_mmRid, _node, _mmBuf, written, ref _lastVisibleCount);
    }

    private void AllocateSlot(
        double eastM,
        double northM,
        double altM,
        float lifeSec,
        float baseRadiusM,
        float peakRadiusM,
        float flashDurationSec,
        float corditeTint,
        float opacity,
        float thermalRiseRate,
        float seed01,
        bool isSelfDestruct)
    {
        int chosen = -1;

        if (isSelfDestruct && _activeSelfDestructCount >= MaxSelfDestructPuffs)
        {
            // Evict oldest self-destruct wisp only, keeping heavy flak slots untouched.
            float maxAgeNorm = -1.0f;
            for (int i = 0; i < MaxActiveFlakPuffs; i++)
            {
                if (!_puffs[i].Active || !_puffs[i].IsSelfDestruct) continue;
                float an = _puffs[i].AgeSec / MathF.Max(0.1f, _puffs[i].LifeSec);
                if (an > maxAgeNorm)
                {
                    maxAgeNorm = an;
                    chosen = i;
                }
            }
        }
        else if (_activeCount < MaxActiveFlakPuffs)
        {
            for (int probe = 0; probe < MaxActiveFlakPuffs; probe++)
            {
                int idx = (_cursor + probe) & (MaxActiveFlakPuffs - 1);
                if (!_puffs[idx].Active)
                {
                    chosen = idx;
                    _cursor = (idx + 1) & (MaxActiveFlakPuffs - 1);
                    _activeCount++;
                    if (isSelfDestruct) _activeSelfDestructCount++;
                    break;
                }
            }
        }

        if (chosen < 0)
        {
            // Evict the oldest puff slot (preferring self-destruct puffs first if allocating a heavy burst).
            float maxAgeNorm = -1.0f;
            chosen = _cursor;
            for (int i = 0; i < MaxActiveFlakPuffs; i++)
            {
                float an = _puffs[i].AgeSec / MathF.Max(0.1f, _puffs[i].LifeSec);
                if (!isSelfDestruct && _puffs[i].IsSelfDestruct) an += 2.0f;
                if (an > maxAgeNorm)
                {
                    maxAgeNorm = an;
                    chosen = i;
                }
            }
            if (_puffs[chosen].Active)
            {
                if (_puffs[chosen].IsSelfDestruct && !isSelfDestruct) _activeSelfDestructCount--;
                else if (!_puffs[chosen].IsSelfDestruct && isSelfDestruct) _activeSelfDestructCount++;
            }
            else
            {
                _activeCount++;
                if (isSelfDestruct) _activeSelfDestructCount++;
            }
            _cursor = (chosen + 1) & (MaxActiveFlakPuffs - 1);
        }

        _puffs[chosen] = new FlakPuffSlot
        {
            Active = true,
            IsSelfDestruct = isSelfDestruct,
            EastM = eastM,
            NorthM = northM,
            AltitudeM = altM,
            AgeSec = 0.0f,
            LifeSec = lifeSec,
            BaseRadiusM = baseRadiusM,
            PeakRadiusM = peakRadiusM,
            FlashDurationSec = flashDurationSec,
            CorditeTint = corditeTint,
            BaseOpacity = opacity,
            ThermalRiseRate = thermalRiseRate,
            Seed01 = seed01,
        };
    }

    private Vector3 ComputePoint(
        double eastM,
        double northM,
        double altitudeM,
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor)
    {
        if (Globe is { } globe && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            return SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altitudeM));
        }

        return new Vector3((float)(eastM - originE), (float)altitudeM, (float)-(northM - originN));
    }

    private void EnsureResources()
    {
        if (_node is not null)
        {
            return;
        }

        var bounds = new Aabb(new Vector3(-35_000f, -2_000f, -35_000f), new Vector3(70_000f, 20_000f, 70_000f));
        _material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/flak_burst.gdshader"),
            RenderPriority = 3,
        };
        var quad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _material,
        };
        _mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxActiveFlakPuffs,
            VisibleInstanceCount = 0,
            Mesh = quad,
            CustomAabb = bounds,
        };
        _mmRid = _mm.GetRid();
        _node = new MultiMeshInstance3D
        {
            Name = "LiveFlakBurstPool",
            Multimesh = _mm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_node);
    }

    private void ArmPipelinePrewarm()
    {
        if (_mm is null || _node is null) return;
        // Render 1 zero-opacity microscopic instance for 2 startup frames so flak_burst.gdshader
        // compiles its Vulkan PSO during handoff instead of stalling 20-75 ms on the first airburst.
        var tf = new Transform3D(Basis.FromScale(new Vector3(0.001f, 0.001f, 0.001f)), new Vector3(0f, -5000f, 0f));
        MultiMeshBulkUpload.WriteTransformColorCustom(_mmBuf, 0, in tf, new Color(0f, 0f, 0f, 1f), new Color(0f, 0f, 0f, 0f));
        MultiMeshBulkUpload.Commit(_mmRid, _node, _mmBuf, 1, ref _lastVisibleCount);
        _prewarmFramesLeft = 2;
    }
}
