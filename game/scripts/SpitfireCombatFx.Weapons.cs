using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class SpitfireCombatFx
{
    private static readonly StringName NightFactorParam = "night_factor";
    private static readonly StringName SlipstreamShearParam = "slipstream_shear";

    /// <summary>Dedicated pooled cordite smoke ring capacity (separate from engine fire MaxPlumes = 96).</summary>
    public const int MaxCorditePuffs = 256;

    /// <summary>Dedicated pooled night-only incandescent powder ember capacity (3–8 sparks/shot at night).</summary>
    public const int MaxWeaponEmbers = 128;

    private struct CorditePuffParticle
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Seed;
        public float Opacity;
    }

    private struct WeaponEmberParticle
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float LengthScale;
    }

    private readonly MuzzleMountArchetype[] _muzzleArchetype = new MuzzleMountArchetype[MaxMuzzleNodes];
    private readonly float[] _muzzleAge = new float[MaxMuzzleNodes];
    private readonly bool[] _muzzleActive = new bool[MaxMuzzleNodes];
    private ShaderMaterial? _muzzleMat;
    private float _lastMuzzleShaderNight = -1.0f;
    private float _lastMuzzleShaderShear = -1.0f;
    private float _lastMuzzleBounceScale = 1.0f;

    // Dedicated cordite smoke ring (MaxCorditePuffs = 256, never contends with engine fire).
    private MultiMeshInstance3D _corditeNode = null!;
    private MultiMesh _corditeMm = null!;
    private Rid _corditeMmRid;
    private readonly float[] _corditeBuffer = new float[MaxCorditePuffs * MultiMeshBulkUpload.StrideTransformCustom];
    private int _lastCorditeVisible;
    private ShaderMaterial _corditeMat = null!;
    private readonly CorditePuffParticle[] _cordite = new CorditePuffParticle[MaxCorditePuffs];
    private int _corditeCursor;
    private bool _anyCorditeActive;

    // Dedicated night-only incandescent powder embers (3–8 sparks/shot when nightFactor >= 0.25).
    private MultiMeshInstance3D _embersNode = null!;
    private MultiMesh _embersMm = null!;
    private Rid _embersMmRid;
    private readonly float[] _embersBuffer = new float[MaxWeaponEmbers * MultiMeshBulkUpload.StrideTransform];
    private int _lastEmbersVisible;
    private readonly WeaponEmberParticle[] _embers = new WeaponEmberParticle[MaxWeaponEmbers];
    private int _emberCursor;
    private bool _anyEmbersActive;

    // Remote multiplayer fixed-gun cadence tracking (0 B/frame steady-state).
    private bool _remoteDefInit;
    private readonly float[] _remoteSlotRpm = new float[MaxMuzzleNodes];
    private readonly float[] _remoteSlotCooldown = new float[MaxMuzzleNodes];
    private readonly int[] _remoteSlotRoundIndex = new int[MaxMuzzleNodes];

    /// <summary>Number of active cordite smoke puffs on the last frame (0 when idle).</summary>
    public int ActiveCorditePuffs { get; private set; }

    /// <summary>Number of active night powder embers on the last frame (0 in daylight or when idle).</summary>
    public int ActiveWeaponEmbers { get; private set; }

    private void BuildWeaponCorditeAndEmbers()
    {
        Shader? plumeShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_fx_plume.gdshader");
        _corditeMat = new ShaderMaterial
        {
            Shader = plumeShader,
            RenderPriority = 1,
        };
        _corditeMat.SetShaderParameter(SunDirParam, _lastSunDir);
        _corditeMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxCorditePuffs,
            VisibleInstanceCount = 0,
            Mesh = new QuadMesh { Size = Vector2.One },
        };
        _corditeMmRid = _corditeMm.GetRid();
        _corditeNode = new MultiMeshInstance3D
        {
            Name = "WeaponCorditePuffs",
            Multimesh = _corditeMm,
            MaterialOverride = _corditeMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        _worldRoot.AddChild(_corditeNode);

        var emberMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.72f, 0.24f),
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.56f, 0.14f),
            EmissionEnergyMultiplier = 3.2f,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
        };
        _embersMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            InstanceCount = MaxWeaponEmbers,
            VisibleInstanceCount = 0,
            Mesh = new BoxMesh { Size = Vector3.One },
        };
        _embersMmRid = _embersMm.GetRid();
        _embersNode = new MultiMeshInstance3D
        {
            Name = "WeaponPowderEmbers",
            Multimesh = _embersMm,
            MaterialOverride = emberMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        _worldRoot.AddChild(_embersNode);
    }

    private void ResetWeaponPools()
    {
        Array.Clear(_muzzleActive);
        Array.Clear(_muzzleAge);
        Array.Clear(_muzzleDuration);
        Array.Clear(_cordite);
        Array.Clear(_embers);
        Array.Clear(_remoteSlotCooldown);
        Array.Clear(_remoteSlotRoundIndex);
        _corditeCursor = 0;
        _anyCorditeActive = false;
        _emberCursor = 0;
        _anyEmbersActive = false;
        ActiveCorditePuffs = 0;
        ActiveWeaponEmbers = 0;
        _lastMuzzleBounceScale = 1.0f;
        _lastMuzzleShaderNight = -1.0f;
        _lastMuzzleShaderShear = -1.0f;
        if (_corditeNode is not null)
        {
            MultiMeshBulkUpload.Commit(_corditeMmRid, _corditeNode, _corditeBuffer, 0, ref _lastCorditeVisible);
        }
        if (_embersNode is not null)
        {
            MultiMeshBulkUpload.Commit(_embersMmRid, _embersNode, _embersBuffer, 0, ref _lastEmbersVisible);
        }
    }

    private void ShiftWeaponPools(Vector3 shift)
    {
        if (_anyCorditeActive)
        {
            for (int i = 0; i < MaxCorditePuffs; i++)
            {
                if (_cordite[i].Active)
                {
                    _cordite[i].Pos += shift;
                }
            }
        }
        if (_anyEmbersActive)
        {
            for (int i = 0; i < MaxWeaponEmbers; i++)
            {
                if (_embers[i].Active)
                {
                    _embers[i].Pos += shift;
                }
            }
        }
    }

    private void SyncWeaponSunDir(Vector3 sunDir)
    {
        _corditeMat?.SetShaderParameter(SunDirParam, sunDir);
    }

    private void UpdateWeapons(
        WeaponSystem weapons,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        float dt)
    {
        int slots = Math.Min(weapons.SlotCount, _weaponSlotCount > 0 ? _weaponSlotCount : MaxMuzzleNodes);
        if (slots == 0)
        {
            return;
        }

        if (!_weaponTrackingInit)
        {
            for (int s = 0; s < slots; s++)
            {
                _lastSlotFired[s] = weapons.SlotFiredCount(s);
            }
            _weaponTrackingInit = true;
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        double tasMs = aircraftVelWorld.Length();
        Basis airBasis = aircraftXform.Basis;

        for (int s = 0; s < slots; s++)
        {
            int firedNow = weapons.SlotFiredCount(s);
            int deltaShots = firedNow - _lastSlotFired[s];
            if (deltaShots < 0)
            {
                _lastSlotFired[s] = firedNow;
                continue;
            }
            if (deltaShots == 0)
            {
                continue;
            }

            _lastSlotFired[s] = firedNow;
            int visCount = _slotVisualCount[s];
            if (visCount <= 0)
            {
                continue;
            }

            int visualIdx = _slotVisualStart[s] + (visCount > 1 ? (firedNow % visCount) : 0);
            TriggerBarrelShotFx(
                visualIdx, s, firedNow, deltaShots,
                aircraftXform, airBasis, aircraftVelWorld, tasMs, sunElev, spawnCases: true);
        }

        UpdateActiveMuzzleFlashes(tasMs, sunElev, dt);
    }

    /// <summary>
    /// Drives fixed-gun muzzle flashes, aft-swept cordite smoke puffs, and night embers
    /// for a remote multiplayer aircraft using only its firing bit (0 B/frame, Spec 0093 Step 4).
    /// </summary>
    public void UpdateRemoteWeapons(
        AircraftDefinition definition,
        bool weaponsFiring,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        float dt,
        Action<int, int, Vector3, Vector3>? onRemoteRoundFired = null)
    {
        if (dt <= 0.0f || !float.IsFinite(dt))
        {
            return;
        }

        if (!_remoteDefInit)
        {
            InitMuzzlesFromDefinition(definition);
            _remoteDefInit = true;
        }

        _fxTimeSec += dt;
        UpdateSunUniforms();

        if (!_hasForwardWeapons || _weaponSlotCount <= 0)
        {
            return;
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        double tasMs = aircraftVelWorld.Length();
        Basis airBasis = aircraftXform.Basis;

        for (int s = 0; s < _weaponSlotCount; s++)
        {
            float cd = _remoteSlotCooldown[s] - dt;
            if (!weaponsFiring)
            {
                _remoteSlotCooldown[s] = MathF.Max(0.0f, cd);
                continue;
            }

            float rpm = _remoteSlotRpm[s];
            float interval = rpm > 1.0f ? 60.0f / rpm : 0.1f;
            int firedThisFrame = 0;
            while (cd <= 0.0f && firedThisFrame < 2)
            {
                cd += interval;
                firedThisFrame++;
                int roundIdx = _remoteSlotRoundIndex[s]++;
                int visCount = _slotVisualCount[s];
                if (visCount > 0)
                {
                    int visualIdx = _slotVisualStart[s] + (visCount > 1 ? (roundIdx % visCount) : 0);
                    TriggerBarrelShotFx(
                        visualIdx, s, roundIdx, deltaShots: 1,
                        aircraftXform, airBasis, aircraftVelWorld, tasMs, sunElev, spawnCases: false);
                    if (onRemoteRoundFired is not null)
                    {
                        Vector3 muzzleWorld = aircraftXform * _muzzlePositions[visualIdx];
                        Vector3 fwdWorld = (-airBasis.Z).Normalized();
                        onRemoteRoundFired(s, roundIdx, muzzleWorld, fwdWorld);
                    }
                }
            }
            _remoteSlotCooldown[s] = MathF.Max(0.0f, cd);
        }

        UpdateActiveMuzzleFlashes(tasMs, sunElev, dt);
        UpdateCombatLight();
        UploadCorditePuffs(dt);
        UploadWeaponEmbers(dt);
    }

    private void InitMuzzlesFromDefinition(AircraftDefinition definition)
    {
        WeaponDefinition[] defs = definition.Weapons;
        int slotCount = Math.Min(defs.Length, MaxMuzzleNodes);
        _weaponSlotCount = slotCount;
        _hasForwardWeapons = slotCount > 0;

        int nodeCursor = 0;
        for (int s = 0; s < slotCount; s++)
        {
            WeaponDefinition w = defs[s];
            _remoteSlotRpm[s] = (float)w.RoundsPerMinute;
            RegisterWeaponSlotMuzzles(s, w, ref nodeCursor);
        }
        _muzzleNodeCount = nodeCursor;
    }

    private void TriggerBarrelShotFx(
        int visualIdx,
        int slotIdx,
        int firedCount,
        int deltaShots,
        Transform3D aircraftXform,
        Basis airBasis,
        Vector3 aircraftVelWorld,
        double tasMs,
        float sunElev,
        bool spawnCases)
    {
        float calMm = _muzzleCalibreMm[visualIdx];
        MuzzleMountArchetype archetype = _muzzleArchetype[visualIdx];

        _muzzleActive[visualIdx] = true;
        _muzzleAge[visualIdx] = 0.0f;
        _muzzleDuration[visualIdx] = MuzzleFlashVisualModel.ComputeDurationSeconds(calMm, sunElev);
        _muzzlePhase[visualIdx] = NextFloat();

        // Dedicated aft-swept cordite smoke puff (MaxCorditePuffs = 256, never contends with engine fire).
        CorditePuffSample puff = MuzzleFlashVisualModel.EvaluateCorditePuff(archetype, calMm, tasMs, sunElev);
        Vector3 muzzleWorld = aircraftXform * _muzzlePositions[visualIdx];
        Vector3 localJitter = new(
            (NextFloat() - 0.5f) * 1.1f,
            (NextFloat() - 0.5f) * 0.8f,
            2.2f + NextFloat() * 1.4f);
        Vector3 smokeVel = aircraftVelWorld * puff.AftAdvectionFactor + airBasis * localJitter;
        SpawnCorditePuff(
            muzzleWorld,
            smokeVel,
            puff.LifetimeSeconds,
            puff.StartScaleMeters,
            puff.EndScaleMeters,
            puff.Opacity);

        // Night-only incandescent powder embers (0 in daylight; 3-8 grains streaking aft at dusk/night).
        int emberCount = MuzzleFlashVisualModel.ComputeNightEmberCount(archetype, calMm, sunElev);
        for (int e = 0; e < emberCount; e++)
        {
            Vector3 ejectLocal = new(
                (NextFloat() - 0.5f) * 6.5f,
                (NextFloat() - 0.5f) * 5.0f,
                -(8.0f + NextFloat() * 18.0f));
            Vector3 emberVel = aircraftVelWorld * (0.45f + NextFloat() * 0.30f) + airBasis * ejectLocal;
            SpawnWeaponEmber(
                muzzleWorld,
                emberVel,
                lifetime: 0.045f + NextFloat() * 0.055f,
                lengthScale: 0.14f + NextFloat() * 0.18f);
        }

        if (!spawnCases)
        {
            return;
        }

        // Spent brass cartridge cases & disintegrating steel belt links from ejection chutes.
        bool isCannon = _slotIsCannon[slotIdx];
        Vector3 chuteWorld = aircraftXform * _slotChutePositions[slotIdx];
        float sideSign = _slotSideSign[slotIdx];
        int spawnCount = Math.Min(deltaShots, 2);
        for (int c = 0; c < spawnCount; c++)
        {
            Vector3 ejectLocal = new(
                sideSign * (0.3f + NextFloat() * 0.9f),
                -(3.2f + NextFloat() * 2.2f),
                1.2f + NextFloat() * 1.8f);
            Vector3 caseScale = isCannon
                ? new Vector3(0.030f, 0.155f, 0.030f)
                : new Vector3(0.020f, 0.105f, 0.020f);
            SpawnCase(
                chuteWorld,
                aircraftVelWorld * 0.95f + airBasis * ejectLocal,
                caseScale,
                new Color(0.96f, 0.76f, 0.28f),
                lifetime: 1.25f);

            if (isCannon || ((firedCount + c) & 1) == 0)
            {
                Vector3 linkLocal = new(
                    sideSign * (0.2f + NextFloat() * 1.1f),
                    -(2.8f + NextFloat() * 1.9f),
                    2.0f + NextFloat() * 2.2f);
                Vector3 linkScale = isCannon
                    ? new Vector3(0.036f, 0.052f, 0.022f)
                    : new Vector3(0.024f, 0.036f, 0.016f);
                SpawnCase(
                    chuteWorld,
                    aircraftVelWorld * 0.92f + airBasis * linkLocal,
                    linkScale,
                    new Color(0.22f, 0.23f, 0.26f),
                    lifetime: 1.05f);
            }
        }
    }

    private void UpdateActiveMuzzleFlashes(double tasMs, float sunElev, float dt)
    {
        float night = MuzzleFlashVisualModel.ComputePhotopicNightFactor(sunElev);
        float shear = MuzzleFlashVisualModel.ComputeSlipstreamFactor(tasMs);

        if (_muzzleMat is not null)
        {
            if (MathF.Abs(night - _lastMuzzleShaderNight) > 1e-3f)
            {
                _lastMuzzleShaderNight = night;
                _muzzleMat.SetShaderParameter(NightFactorParam, night);
            }
            if (MathF.Abs(shear - _lastMuzzleShaderShear) > 5e-3f)
            {
                _lastMuzzleShaderShear = shear;
                _muzzleMat.SetShaderParameter(SlipstreamShearParam, shear);
            }
        }

        int activeFlashes = 0;
        float peakFlash = 0.0f;
        float peakCalibre = 7.7f;
        float weightSum = 0.0f;
        float bounceAccum = 0.0f;
        Vector3 centroidAccum = Vector3.Zero;

        for (int i = 0; i < _muzzleNodeCount; i++)
        {
            if (!_muzzleActive[i])
            {
                continue;
            }

            // Evaluate at current age so a 1-frame daylight impulse (<= 16 ms) is always visible on its firing frame.
            float age = _muzzleAge[i];
            float calibreMm = _muzzleCalibreMm[i] > 0.0f ? _muzzleCalibreMm[i] : 7.7f;
            MuzzleFlashSample sample = MuzzleFlashVisualModel.EvaluateFlash(
                _muzzleArchetype[i], calibreMm, tasMs, sunElev, age);

            _muzzleAge[i] = age + dt;
            if (!sample.Visible)
            {
                _muzzleActive[i] = false;
                continue;
            }

            if (_muzzleAge[i] >= sample.DurationSeconds)
            {
                // Keep rendered for this frame, then retire on next frame.
                _muzzleActive[i] = false;
            }

            float calNorm = Math.Clamp((calibreMm - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);
            float hiderFlag = sample.SuppressWhiteCore ? 1.0f : 0.0f;

            Basis rot = Basis.FromEuler(new Vector3(0.0f, 0.0f, _muzzlePhase[i] * Mathf.Tau));
            Basis scale = Basis.FromScale(new Vector3(
                sample.TransverseRadiusMeters,
                sample.TransverseRadiusMeters,
                sample.ForwardLengthMeters));
            MultiMeshBulkUpload.WriteTransformCustom(
                _muzzleBuffer,
                activeFlashes,
                new Transform3D(rot * scale, _muzzlePositions[i]),
                new Color(sample.Intensity, calNorm, _muzzlePhase[i], hiderFlag));
            activeFlashes++;

            float weight = sample.Intensity * (calibreMm * 0.05f);
            centroidAccum += _muzzlePositions[i] * weight;
            bounceAccum += sample.BounceLightScale * weight;
            weightSum += weight;
            if (sample.Intensity > peakFlash) peakFlash = sample.Intensity;
            if (calibreMm > peakCalibre) peakCalibre = calibreMm;
        }

        if (activeFlashes > 0 && weightSum > 1e-4f)
        {
            _lastMuzzleFlashIntensity = MathF.Min(1.0f, peakFlash + 0.06f * (activeFlashes - 1));
            _lastMuzzlePeakCalibreMm = peakCalibre;
            _lastMuzzleBounceScale = Math.Clamp(bounceAccum / weightSum, 0.0f, 1.2f);
            Vector3 c = centroidAccum / weightSum;
            float liftY = MathF.Max(c.Y + 0.55f, 0.52f);
            _lastMuzzleCentroidLocal = new Vector3(c.X * 0.65f, liftY, c.Z + 0.35f);
        }
        else
        {
            _lastMuzzleFlashIntensity = 0.0f;
            _lastMuzzleBounceScale = 0.0f;
        }

        ActiveMuzzleFlashes = activeFlashes;
        if (activeFlashes > 0 || _muzzleNode.Visible)
        {
            MultiMeshBulkUpload.Commit(_muzzleMmRid, _muzzleNode, _muzzleBuffer, activeFlashes, ref _lastMuzzleVisible);
        }
    }

    private void SpawnCorditePuff(
        Vector3 pos, Vector3 vel, float lifetime, float startScale, float endScale, float opacity)
    {
        int idx = _corditeCursor;
        _corditeCursor = (_corditeCursor + 1) % MaxCorditePuffs;
        _cordite[idx] = new CorditePuffParticle
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = lifetime,
            StartScale = startScale,
            EndScale = endScale,
            Seed = NextFloat(),
            Opacity = opacity,
        };
        _anyCorditeActive = true;
    }

    private void UploadCorditePuffs(float dt)
    {
        if (!_anyCorditeActive)
        {
            return;
        }

        int visible = 0;
        float drag = MathF.Exp(-2.6f * dt);
        for (int i = 0; i < MaxCorditePuffs; i++)
        {
            if (!_cordite[i].Active)
            {
                continue;
            }
            _cordite[i].Age += dt;
            if (_cordite[i].Age >= _cordite[i].Lifetime)
            {
                _cordite[i].Active = false;
                continue;
            }

            _cordite[i].Vel *= drag;
            _cordite[i].Pos += _cordite[i].Vel * dt;
            float normAge = _cordite[i].Age / _cordite[i].Lifetime;
            float scale = Mathf.Lerp(_cordite[i].StartScale, _cordite[i].EndScale, MathF.Sqrt(normAge));

            MultiMeshBulkUpload.WriteTransformCustom(
                _corditeBuffer,
                visible,
                new Transform3D(Basis.FromScale(Vector3.One * scale), _cordite[i].Pos),
                new Color(normAge, 2.0f, _cordite[i].Seed, _cordite[i].Opacity));
            visible++;
        }

        _anyCorditeActive = visible > 0;
        ActiveCorditePuffs = visible;
        MultiMeshBulkUpload.Commit(_corditeMmRid, _corditeNode, _corditeBuffer, visible, ref _lastCorditeVisible);
    }

    private void SpawnWeaponEmber(Vector3 pos, Vector3 vel, float lifetime, float lengthScale)
    {
        int idx = _emberCursor;
        _emberCursor = (_emberCursor + 1) % MaxWeaponEmbers;
        _embers[idx] = new WeaponEmberParticle
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = lifetime,
            LengthScale = lengthScale,
        };
        _anyEmbersActive = true;
    }

    private void UploadWeaponEmbers(float dt)
    {
        if (!_anyEmbersActive)
        {
            return;
        }

        int visible = 0;
        float drag = MathF.Exp(-5.5f * dt);
        for (int i = 0; i < MaxWeaponEmbers; i++)
        {
            if (!_embers[i].Active)
            {
                continue;
            }
            _embers[i].Age += dt;
            if (_embers[i].Age >= _embers[i].Lifetime)
            {
                _embers[i].Active = false;
                continue;
            }

            _embers[i].Vel *= drag;
            _embers[i].Vel.Y -= 9.81f * dt;
            _embers[i].Pos += _embers[i].Vel * dt;
            float fade = 1.0f - _embers[i].Age / _embers[i].Lifetime;
            Vector3 dir = _embers[i].Vel.LengthSquared() > 0.01f ? _embers[i].Vel.Normalized() : Vector3.Forward;
            Vector3 helper = Mathf.Abs(dir.Y) < 0.9f ? Vector3.Up : Vector3.Right;
            Vector3 x = dir.Cross(helper).Normalized();
            Vector3 y = dir.Cross(x);
            float thickness = 0.014f * fade;
            float len = _embers[i].LengthScale * fade;
            Basis b = new(x * thickness, y * thickness, dir * len);
            MultiMeshBulkUpload.WriteTransform(_embersBuffer, visible, new Transform3D(b, _embers[i].Pos));
            visible++;
        }

        _anyEmbersActive = visible > 0;
        ActiveWeaponEmbers = visible;
        MultiMeshBulkUpload.Commit(_embersMmRid, _embersNode, _embersBuffer, visible, ref _lastEmbersVisible);
    }
}
