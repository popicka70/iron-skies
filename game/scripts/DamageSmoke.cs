using System;
using Godot;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Volumetric battle-damage smoke and fire emitters attached to an aircraft (via
/// <see cref="AircraftVisual.GetSmokeAnchor"/>) or vehicle wreck. Renders domain-warped
/// FBM spherical-billboard plumes with sunward directional shading, smooth severity
/// progression (glycol/coolant mist to dense oily soot and cowling fire), depth-fade
/// against airframe geometry, and zero per-frame managed heap allocations.
/// </summary>
public sealed partial class DamageSmoke : Node3D
{
    private const int MaxSmoke = 96;
    private const int MaxFire = 32;
    private const int MaxPuffs = MaxSmoke + MaxFire;
    private const float EmitThreshold = 0.015f;

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-50_000.0f, -50_000.0f, -50_000.0f),
        new Vector3(100_000.0f, 100_000.0f, 100_000.0f));

    private struct PlumePuff
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Kind;      // <1.5: smoke severity (0..1); >=1.5: fire (2.0 + intensity)
        public float Seed;
        public float Opacity;
        public float Buoyancy;
        public float FireSpill; // 0..1 warm fire glow inside fresh soot puffs
    }

    private readonly PlumePuff[] _smokePuffs = new PlumePuff[MaxSmoke];
    private readonly PlumePuff[] _firePuffs = new PlumePuff[MaxFire];
    private readonly float[] _puffBuf = new float[MaxPuffs * MultiMeshBulkUpload.StrideTransformColorCustom];
    private int _smokeCursor;
    private int _fireCursor;
    private int _activeSmokeCount;
    private int _activeFireCount;

    private MultiMesh _puffMm = null!;
    private Rid _puffMmRid;
    private MultiMeshInstance3D _puffNode = null!;
    private ShaderMaterial? _material;
    private int _lastVisibleCount;
    private int _lastSkyRevision = -1;
    private int _prewarmFramesLeft;
    private static bool s_pipelinePrewarmed;
    private bool _built;

    private float _smokeLevel;
    private float _fireLevel;
    private float _fuelLeakLevel;
    private float _smokeDistAccum;
    private float _fireAccum;
    private bool _hasPrevPos;
    private Vector3 _prevEmitterPos;
    private uint _rng = 0x6D2B79F5u;

    public void Build()
    {
        // Emit directly from the parent anchor (e.g. DamageSmokeAnchor on aircraft).
        Position = Vector3.Zero;
        _rng = 0x6D2B79F5u ^ (uint)GetInstanceId();
        if (_rng == 0)
        {
            _rng = 0x6D2B79F5u;
        }

        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/aircraft_damage_smoke.gdshader");
        var quad = new QuadMesh { Size = Vector2.One };
        if (shader is not null)
        {
            _material = new ShaderMaterial
            {
                Shader = shader,
                RenderPriority = 1,
            };
            UpdateLightingUniforms();
        }

        _puffMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxPuffs,
            VisibleInstanceCount = 0,
            Mesh = quad,
        };
        _puffMmRid = _puffMm.GetRid();
        _puffNode = new MultiMeshInstance3D
        {
            Name = "AircraftDamageSmoke",
            TopLevel = true,
            GlobalTransform = Transform3D.Identity,
            Multimesh = _puffMm,
            MaterialOverride = _material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = WorldFxBounds,
            ExtraCullMargin = 16_384.0f,
            Visible = false,
        };
        AddChild(_puffNode);
        _built = true;

        if (!s_pipelinePrewarmed
            && !string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            s_pipelinePrewarmed = true;
            var tf = new Transform3D(Basis.FromScale(new Vector3(0.001f, 0.001f, 0.001f)), new Vector3(0f, -5000f, 0f));
            MultiMeshBulkUpload.WriteTransformColorCustom(_puffBuf, 0, in tf, new Color(0f, 0f, 0f, 1f), new Color(0f, 0f, 0f, 0f));
            MultiMeshBulkUpload.Commit(_puffMmRid, _puffNode, _puffBuf, 1, ref _lastVisibleCount);
            _prewarmFramesLeft = 2;
            SetProcess(true);
        }
        else
        {
            SetProcess(false);
        }
    }

    public void Update(double smokeLevel, double fireLevel = 0.0)
    {
        _smokeLevel = double.IsFinite(smokeLevel) ? Mathf.Clamp((float)smokeLevel, 0.0f, 1.0f) : 0.0f;
        _fireLevel = double.IsFinite(fireLevel) ? Mathf.Clamp((float)fireLevel, 0.0f, 1.0f) : 0.0f;
        _fuelLeakLevel = 0.0f;
        if ((_smokeLevel > EmitThreshold || _fireLevel > EmitThreshold * 0.85f) && _built && !IsProcessing())
        {
            SetProcess(true);
        }
    }

    /// <summary>
    /// Updates smoke, fire, and finite-fuel leak mist directly from structural/engine damage
    /// fields (useful for remote multiplayer or primitive fallback aircraft). Fuel-leak mist
    /// stops cleanly once <paramref name="remainingFuelKg"/> reaches 0.
    /// </summary>
    public void UpdateFromDamage(
        double engineDamage,
        double structuralFraction,
        double fuelDamage,
        double smoke,
        double fire,
        double coolantC,
        bool engineSeized,
        double remainingFuelKg = double.PositiveInfinity)
    {
        SpitfireCombatFxModel.DamagePlumeState plumes = SpitfireCombatFxModel.ComputeDamagePlumes(
            engineDamage,
            structuralFraction,
            fuelDamage,
            smoke,
            fire,
            coolantC,
            engineSeized,
            remainingFuelKg);

        float rawSmoke = double.IsFinite(smoke) ? Mathf.Clamp((float)smoke, 0.0f, 1.0f) : 0.0f;
        float rawFire = double.IsFinite(fire) ? Mathf.Clamp((float)fire, 0.0f, 1.0f) : 0.0f;
        _smokeLevel = MathF.Max(MathF.Max(plumes.GlycolIntensity * 0.65f, plumes.OilSmokeIntensity), rawSmoke);
        _fireLevel = MathF.Max(plumes.EngineFireIntensity, rawFire);

        bool hasFuel = !double.IsNaN(remainingFuelKg) && remainingFuelKg > 0.0;
        _fuelLeakLevel = hasFuel && double.IsFinite(fuelDamage)
            ? Mathf.Clamp((float)fuelDamage, 0.0f, 1.0f)
            : 0.0f;

        if ((_smokeLevel > EmitThreshold || _fireLevel > EmitThreshold * 0.85f || _fuelLeakLevel > EmitThreshold)
            && _built && !IsProcessing())
        {
            SetProcess(true);
        }
    }

    public override void _Process(double delta)
    {
        if (!_built)
        {
            return;
        }

        float dt = (float)Math.Min(delta, 0.1);
        if (dt <= 0.0f || !float.IsFinite(dt))
        {
            return;
        }

        float effectiveSmoke = MathF.Max(_smokeLevel, _fireLevel * 0.85f);
        bool wantsFuelMist = effectiveSmoke <= EmitThreshold && _fireLevel <= EmitThreshold && _fuelLeakLevel > EmitThreshold;
        bool wantsEmit = IsVisibleInTree()
            && (effectiveSmoke > EmitThreshold || _fireLevel > EmitThreshold || wantsFuelMist);

        if (!wantsEmit && _activeSmokeCount == 0 && _activeFireCount == 0)
        {
            if (_prewarmFramesLeft > 0)
            {
                _prewarmFramesLeft--;
                if (_prewarmFramesLeft == 0)
                {
                    MultiMeshBulkUpload.Commit(_puffMmRid, _puffNode, _puffBuf, 0, ref _lastVisibleCount);
                    SetProcess(false);
                }
                return;
            }
            _hasPrevPos = false;
            if (_puffNode.Visible || _lastVisibleCount != 0)
            {
                MultiMeshBulkUpload.Commit(_puffMmRid, _puffNode, _puffBuf, 0, ref _lastVisibleCount);
            }
            SetProcess(false);
            return;
        }
        _prewarmFramesLeft = 0;

        Vector3 emitterPos = GlobalPosition;
        Vector3 prevPos;
        Vector3 displacement;
        if (!_hasPrevPos)
        {
            _hasPrevPos = true;
            _prevEmitterPos = emitterPos;
            prevPos = emitterPos;
            displacement = Vector3.Zero;
        }
        else
        {
            displacement = emitterPos - _prevEmitterPos;
            float distSq = displacement.LengthSquared();
            if (distSq > 250_000.0f)
            {
                // Single-frame jump > 500 m: preserve trail across 4 km / --globe rebases
                // (<= 6.3 km), or clear old puffs on teleports / respawns.
                if (distSq <= 40_000_000.0f)
                {
                    ShiftPuffs(_smokePuffs, displacement);
                    ShiftPuffs(_firePuffs, displacement);
                }
                else
                {
                    Array.Clear(_smokePuffs);
                    Array.Clear(_firePuffs);
                    _activeSmokeCount = 0;
                    _activeFireCount = 0;
                }
                prevPos = emitterPos;
                displacement = Vector3.Zero;
            }
            else
            {
                prevPos = _prevEmitterPos;
            }
            _prevEmitterPos = emitterPos;
        }

        Vector3 emitterVel = displacement / dt;
        float speed = emitterVel.Length();
        float dist = displacement.Length();

        AdvancePuffs(_smokePuffs, dt, dragRate: 2.6f, swayScale: 1.15f, ref _activeSmokeCount);
        AdvancePuffs(_firePuffs, dt, dragRate: 4.2f, swayScale: 0.45f, ref _activeFireCount);

        if (wantsEmit)
        {
            if (effectiveSmoke > EmitThreshold)
            {
                EmitSmoke(prevPos, emitterPos, emitterVel, dist, dt, effectiveSmoke);
            }
            else if (wantsFuelMist)
            {
                EmitFuelMist(prevPos, emitterPos, emitterVel, dist, dt, _fuelLeakLevel);
            }
            if (_fireLevel > EmitThreshold)
            {
                EmitFire(prevPos, emitterPos, emitterVel, speed, dt, _fireLevel);
            }
        }

        int visible = 0;
        UploadRing(_smokePuffs, _smokeCursor, ref visible);
        UploadRing(_firePuffs, _fireCursor, ref visible);

        bool show = visible > 0 && IsVisibleInTree();
        MultiMeshBulkUpload.Commit(_puffMmRid, _puffNode, _puffBuf, show ? visible : 0, ref _lastVisibleCount);
        if (show)
        {
            UpdateLightingUniforms();
        }
    }

    private void EmitSmoke(
        Vector3 prevPos, Vector3 currPos, Vector3 emitterVel, float dist, float dt, float smoke)
    {
        float spacing = Mathf.Lerp(1.85f, 0.95f, smoke);
        float temporalRate = Mathf.Lerp(5.0f, 15.0f, smoke);
        _smokeDistAccum += dist + temporalRate * spacing * dt;

        int toSpawn = (int)(_smokeDistAccum / spacing);
        if (toSpawn <= 0)
        {
            return;
        }

        _smokeDistAccum -= toSpawn * spacing;
        if (toSpawn > 5)
        {
            toSpawn = 5;
            _smokeDistAccum = 0.0f;
        }

        float severity = Mathf.Clamp(smoke * 0.90f + _fireLevel * 0.35f, 0.0f, 1.0f);
        float opacity = Mathf.Lerp(0.24f, 0.84f, MathF.Pow(smoke, 0.72f));
        float startScale = Mathf.Lerp(0.78f, 1.48f, smoke);
        float endScale = Mathf.Lerp(2.85f, 6.20f, smoke);
        float baseLifetime = Mathf.Lerp(0.85f, 1.25f, smoke);
        float buoyancy = Mathf.Lerp(1.8f, 3.4f, severity);

        for (int i = 0; i < toSpawn; i++)
        {
            float t = (i + 0.5f) / toSpawn;
            Vector3 spawnPos = prevPos.Lerp(currPos, t) + new Vector3(
                (NextFloat() - 0.5f) * 0.32f,
                (NextFloat() - 0.5f) * 0.24f,
                (NextFloat() - 0.5f) * 0.32f);
            Vector3 vel = emitterVel * 0.62f + new Vector3(
                (NextFloat() - 0.5f) * 2.2f,
                0.45f + NextFloat() * 0.85f,
                (NextFloat() - 0.5f) * 2.2f);

            int idx = _smokeCursor;
            _smokeCursor = (_smokeCursor + 1) % MaxSmoke;
            if (!_smokePuffs[idx].Active)
            {
                _activeSmokeCount++;
            }

            _smokePuffs[idx] = new PlumePuff
            {
                Active = true,
                Pos = spawnPos,
                Vel = vel,
                Age = 0.0f,
                Lifetime = baseLifetime * (0.90f + NextFloat() * 0.20f),
                StartScale = startScale * (0.92f + NextFloat() * 0.16f),
                EndScale = endScale * (0.88f + NextFloat() * 0.24f),
                Kind = severity,
                Seed = NextFloat(),
                Opacity = opacity,
                Buoyancy = buoyancy,
                FireSpill = _fireLevel,
            };
        }
    }

    private void EmitFuelMist(
        Vector3 prevPos, Vector3 currPos, Vector3 emitterVel, float dist, float dt, float leakLevel)
    {
        float spacing = Mathf.Lerp(2.10f, 1.15f, leakLevel);
        float temporalRate = Mathf.Lerp(4.0f, 10.0f, leakLevel);
        _smokeDistAccum += dist + temporalRate * spacing * dt;

        int toSpawn = (int)(_smokeDistAccum / spacing);
        if (toSpawn <= 0)
        {
            return;
        }

        _smokeDistAccum -= toSpawn * spacing;
        if (toSpawn > 4)
        {
            toSpawn = 4;
            _smokeDistAccum = 0.0f;
        }

        float opacity = Mathf.Lerp(0.10f, 0.28f, leakLevel);
        float startScale = Mathf.Lerp(0.32f, 0.56f, leakLevel);
        float endScale = Mathf.Lerp(1.25f, 2.25f, leakLevel);

        for (int i = 0; i < toSpawn; i++)
        {
            float t = (i + 0.5f) / toSpawn;
            Vector3 spawnPos = prevPos.Lerp(currPos, t) + new Vector3(
                (NextFloat() - 0.5f) * 0.16f,
                (NextFloat() - 0.5f) * 0.12f,
                (NextFloat() - 0.5f) * 0.16f);
            Vector3 vel = emitterVel * 0.72f + new Vector3(
                (NextFloat() - 0.5f) * 0.8f,
                -0.35f + (NextFloat() - 0.5f) * 0.4f,
                (NextFloat() - 0.5f) * 0.8f);

            int idx = _smokeCursor;
            _smokeCursor = (_smokeCursor + 1) % MaxSmoke;
            if (!_smokePuffs[idx].Active)
            {
                _activeSmokeCount++;
            }

            _smokePuffs[idx] = new PlumePuff
            {
                Active = true,
                Pos = spawnPos,
                Vel = vel,
                Age = 0.0f,
                Lifetime = 0.55f + NextFloat() * 0.25f,
                StartScale = startScale * (0.90f + NextFloat() * 0.20f),
                EndScale = endScale * (0.90f + NextFloat() * 0.20f),
                Kind = 0.05f,
                Seed = NextFloat(),
                Opacity = opacity,
                Buoyancy = -0.25f,
                FireSpill = 0.0f,
            };
        }
    }

    private void EmitFire(
        Vector3 prevPos, Vector3 currPos, Vector3 emitterVel, float speed, float dt, float fire)
    {
        float rate = Mathf.Lerp(22.0f, 58.0f, fire) + MathF.Min(speed, 160.0f) * 0.24f * fire;
        _fireAccum += rate * dt;
        int toSpawn = (int)_fireAccum;
        if (toSpawn <= 0)
        {
            return;
        }

        _fireAccum -= toSpawn;
        if (toSpawn > 4)
        {
            toSpawn = 4;
            _fireAccum = 0.0f;
        }

        float opacity = Mathf.Lerp(0.48f, 0.96f, MathF.Pow(fire, 0.65f));
        float startScale = Mathf.Lerp(0.46f, 0.98f, fire);
        float endScale = Mathf.Lerp(0.95f, 1.85f, fire);

        for (int i = 0; i < toSpawn; i++)
        {
            float t = (i + 0.5f) / toSpawn;
            Vector3 spawnPos = prevPos.Lerp(currPos, t) + new Vector3(
                (NextFloat() - 0.5f) * 0.20f,
                (NextFloat() - 0.5f) * 0.16f,
                (NextFloat() - 0.5f) * 0.20f);
            Vector3 vel = emitterVel * 0.91f + new Vector3(
                (NextFloat() - 0.5f) * 1.1f,
                0.45f + NextFloat() * 0.70f,
                (NextFloat() - 0.5f) * 1.1f);

            int idx = _fireCursor;
            _fireCursor = (_fireCursor + 1) % MaxFire;
            if (!_firePuffs[idx].Active)
            {
                _activeFireCount++;
            }

            _firePuffs[idx] = new PlumePuff
            {
                Active = true,
                Pos = spawnPos,
                Vel = vel,
                Age = 0.0f,
                Lifetime = 0.13f + NextFloat() * 0.07f,
                StartScale = startScale * (0.90f + NextFloat() * 0.20f),
                EndScale = endScale * (0.90f + NextFloat() * 0.20f),
                Kind = 2.0f + fire,
                Seed = NextFloat(),
                Opacity = opacity,
                Buoyancy = 2.4f,
                FireSpill = 0.0f,
            };
        }
    }

    private static void AdvancePuffs(
        PlumePuff[] puffs, float dt, float dragRate, float swayScale, ref int activeCount)
    {
        if (activeCount == 0)
        {
            return;
        }

        float drag = MathF.Exp(-dragRate * dt);
        int alive = 0;
        for (int i = 0; i < puffs.Length; i++)
        {
            if (!puffs[i].Active)
            {
                continue;
            }

            puffs[i].Age += dt;
            if (puffs[i].Age >= puffs[i].Lifetime)
            {
                puffs[i].Active = false;
                continue;
            }

            float normAge = puffs[i].Age / puffs[i].Lifetime;
            float phase = puffs[i].Seed * 6.2831853f + normAge * 4.5f;
            puffs[i].Vel *= drag;
            puffs[i].Vel.Y += puffs[i].Buoyancy * dt;
            puffs[i].Vel.X += MathF.Sin(phase) * swayScale * dt;
            puffs[i].Vel.Z += MathF.Cos(phase * 1.13f) * swayScale * dt;
            puffs[i].Pos += puffs[i].Vel * dt;
            alive++;
        }
        activeCount = alive;
    }

    private static void ShiftPuffs(PlumePuff[] puffs, Vector3 shift)
    {
        for (int i = 0; i < puffs.Length; i++)
        {
            if (puffs[i].Active)
            {
                puffs[i].Pos += shift;
            }
        }
    }

    private void UploadRing(PlumePuff[] puffs, int cursor, ref int visible)
    {
        int len = puffs.Length;
        for (int k = 0; k < len && visible < MaxPuffs; k++)
        {
            // Oldest to newest so fresh cowling puffs layer cleanly over trailing haze.
            int idx = (cursor + k) % len;
            if (!puffs[idx].Active)
            {
                continue;
            }

            float normAge = puffs[idx].Age / puffs[idx].Lifetime;
            float scale = Mathf.Lerp(puffs[idx].StartScale, puffs[idx].EndScale, MathF.Sqrt(normAge));
            var tf = new Transform3D(Basis.FromScale(Vector3.One * scale), puffs[idx].Pos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _puffBuf,
                visible++,
                in tf,
                new Color(puffs[idx].FireSpill, 0.0f, 0.0f, 1.0f),
                new Color(normAge, puffs[idx].Kind, puffs[idx].Seed, puffs[idx].Opacity));
        }
    }

    private void UpdateLightingUniforms()
    {
        if (_material is null)
        {
            return;
        }

        int skyRev = SkyAtmosphereModel.CurrentRevision;
        if (skyRev == _lastSkyRevision)
        {
            return;
        }
        _lastSkyRevision = skyRev;

        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        _material.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _material.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
        _material.SetShaderParameter(SunEnergyParam, state.DirectionalLightEnergy);
        _material.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
        _material.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
    }

    private float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FFFFFFu) * (1.0f / 16777216.0f);
    }
}
