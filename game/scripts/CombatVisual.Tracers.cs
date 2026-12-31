using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class CombatVisual
{
    /// <summary>
    /// Pooled ballistic transient tracers for remote multiplayer fixed-gun and turret fire
    /// (Spec 0093 Steps 2 &amp; 4). Preallocated struct array with O(1) swap-remove (0 B alloc).
    /// </summary>
    private const int MaxTransientTracers = 512;
    private readonly TransientTracer[] _transients = new TransientTracer[MaxTransientTracers];
    private int _transientCount;
    private int _transientCursor;
    private int _lastTracerSmokeAtmoRevision = -1;

    private struct TransientTracer
    {
        public Vector3 Position;
        public Vector3 Velocity;
        public float Age;
        public float MaxAge;
        public float CaliberMm;
        public TracerColorKind TracerColor;
        public float IgnitionDelayS;
        public float BurnSeconds;
        public float Phase;
        public bool Kinematic;
        public Vector3 StaticTail;
    }

    /// <summary>
    /// Spawns a short-lived tracer streak for a legacy remote gunner fire call.
    /// Routes through the unified calibrated tracer pipeline.
    /// </summary>
    public void SpawnGunnerTracer(Vector3 head, Vector3 tail)
    {
        int slot = AllocateTransientSlot();
        Vector3 dir = head - tail;
        float len = dir.Length();
        _transients[slot] = new TransientTracer
        {
            Position = head,
            Velocity = len > 1e-4f ? (dir / len) * 860.0f : Vector3.Forward * 860.0f,
            Age = 0.03f,
            MaxAge = 0.15f,
            CaliberMm = 12.7f,
            TracerColor = TracerColorKind.RedHeadlight,
            IgnitionDelayS = 0.0f,
            BurnSeconds = 0.16f,
            Phase = ((slot + _transientCursor) * 0.37f) % 1.0f,
            Kinematic = false,
            StaticTail = tail,
        };
    }

    /// <summary>
    /// Spawns a forward-projected, belt-calibrated remote ballistic tracer (used by both
    /// remote multiplayer fixed guns and remote <c>TypeGunnerFire</c> turret events in Spec 0093 Step 4).
    /// Integrates simple gravity + drag in render space with 0 B heap allocations.
    /// </summary>
    public void SpawnRemoteCalibratedTracer(
        Vector3 muzzleWorld,
        Vector3 velocityWorld,
        double caliberMm,
        TracerColorKind color,
        double ignitionDelaySeconds,
        double burnSeconds,
        float phaseSeed)
    {
        if (color == TracerColorKind.None)
        {
            return;
        }

        int slot = AllocateTransientSlot();
        float burn = (float)(double.IsFinite(burnSeconds) && burnSeconds > 0.05 ? burnSeconds : 1.4);
        float ignite = (float)(double.IsFinite(ignitionDelaySeconds) && ignitionDelaySeconds >= 0.0
            ? ignitionDelaySeconds
            : 0.02);
        _transients[slot] = new TransientTracer
        {
            Position = muzzleWorld,
            Velocity = velocityWorld,
            Age = 0.0f,
            MaxAge = MathF.Min(burn + ignite, 2.8f),
            CaliberMm = (float)Math.Clamp(caliberMm, 5.0, 50.0),
            TracerColor = color,
            IgnitionDelayS = ignite,
            BurnSeconds = burn,
            Phase = phaseSeed,
            Kinematic = true,
            StaticTail = muzzleWorld,
        };
    }

    private int AllocateTransientSlot()
    {
        if (_transientCount < MaxTransientTracers)
        {
            return _transientCount++;
        }

        int slot = _transientCursor;
        _transientCursor = (_transientCursor + 1) % MaxTransientTracers;
        return slot;
    }

    private static ArrayMesh BuildSingleRibbonTracerMesh()
    {
        // Single camera-facing ribbon quad along +Z (-0.5 head -> +0.5 tail), width 1.0 across X.
        // Eliminates crossed-quad double alpha overlap and cuts vertex/fragment work in half.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(Vector3.Up);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Vector3 a = new(-0.5f, 0.0f, -0.5f);
        Vector3 b = new(0.5f, 0.0f, -0.5f);
        Vector3 c = new(0.5f, 0.0f, 0.5f);
        Vector3 d = new(-0.5f, 0.0f, 0.5f);

        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(b, new Vector2(0.0f, 1.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(d, new Vector2(1.0f, 0.0f));

        return st.Commit();
    }

    private void SyncTracerSmokeAtmosphereUniforms()
    {
        if (_tracerSmokeMat is null)
        {
            return;
        }

        int rev = SkyAtmosphereModel.CurrentRevision;
        if (rev == _lastTracerSmokeAtmoRevision)
        {
            return;
        }
        _lastTracerSmokeAtmoRevision = rev;

        SkyAtmosphereState atm = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        float night = CombatLightingModel.ComputeNightFactor(atm.SunElevationDegrees);

        _tracerSmokeMat.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _tracerSmokeMat.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(atm.DirectionalLightColor));
        _tracerSmokeMat.SetShaderParameter(SunEnergyParam, atm.DirectionalLightEnergy);
        _tracerSmokeMat.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(atm.SkyHorizonColor));
        _tracerSmokeMat.SetShaderParameter(NightFactorParam, night);
    }

    private void UpdateTracers(double delta)
    {
        float dt = (float)System.Math.Clamp(delta, 0.0, 0.1);
        // Step pooled transient remote tracers with O(1) swap-remove (0 B allocs).
        for (int t = _transientCount - 1; t >= 0; t--)
        {
            ref TransientTracer tr = ref _transients[t];
            tr.Age += dt;
            if (tr.Age >= tr.MaxAge)
            {
                _transientCount--;
                if (t < _transientCount)
                {
                    _transients[t] = _transients[_transientCount];
                }
                continue;
            }

            if (tr.Kinematic && dt > 0.0f)
            {
                float speed = tr.Velocity.Length();
                float drag = 0.00075f * speed * dt;
                tr.Velocity *= MathF.Max(0.2f, 1.0f - drag);
                tr.Velocity.Y -= 9.81f * dt;
                tr.Position += tr.Velocity * dt;
            }
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        float nightBoost = CombatLightingModel.ComputeNightTracerBoost(sunElev);
        if (System.MathF.Abs(nightBoost - _lastNightBoost) > 1e-4f)
        {
            _lastNightBoost = nightBoost;
            _spitfireTracersMat?.SetShaderParameter(NightBoostParam, nightBoost);
            _tracersMat?.SetShaderParameter(NightBoostParam, nightBoost);
        }

        SyncTracerSmokeAtmosphereUniforms();

        int count = 0;
        int spitfireCount = 0;
        int calibratedCount = 0;
        int smokeCount = 0;

        // 1. Fixed-gun rounds: unified calibrated caliber-proportional tracer & sun-lit smoke pipeline.
        for (int s = 0; s < _sims.Count; s++)
        {
            AircraftSimulator sim = _sims[s];
            double renderOffset = RenderTimeOffsetSeconds;
            for (int p = 0; p < sim.Weapons.Projectiles.Count; p++)
            {
                Projectile projectile = sim.Weapons.Projectiles[p];
                Vec3 projectilePosition = projectile.Position;
                double projectileAge = projectile.Age;
                if (renderOffset != 0.0)
                {
                    projectileAge += renderOffset;
                    if (projectileAge < 0.0)
                    {
                        continue;
                    }

                    projectilePosition += projectile.Velocity * renderOffset;
                }

                TracerColorKind tracerColor;
                double ignitionDelay;
                double burnDuration;
                double caliberMm;

                if (sim.Weapons.SlotHasBelt(projectile.SlotIndex))
                {
                    tracerColor = projectile.TracerColor;
                    ignitionDelay = projectile.TracerIgnitionDelaySeconds;
                    burnDuration = projectile.TracerBurnSeconds;
                    caliberMm = projectile.CaliberMm;
                }
                else
                {
                    // Legacy non-belt fallback (unit harnesses): map cleanly into calibrated pipeline.
                    double projMassKg = projectile.SlotIndex >= 0 && projectile.SlotIndex < sim.Weapons.SlotCount
                        ? sim.Weapons.SlotDefinition(projectile.SlotIndex).ProjectileMassKg
                        : 0.046;
                    var style = FleetCombatFxModel.ClassifyTracer(
                        sim.Definition.Id, projectile.SlotIndex, projectile.RoundIndex, projMassKg);
                    if (style.Kind == SpitfireCombatFxModel.TracerKind.None)
                    {
                        continue;
                    }

                    caliberMm = CombatLightingModel.InferCalibreMm(projMassKg);
                    tracerColor = style.Kind == SpitfireCombatFxModel.TracerKind.BrowningMg
                        ? TracerColorKind.Red
                        : TracerColorKind.YellowWhite;
                    ignitionDelay = 0.020;
                    burnDuration = 1.40;
                }

                if (tracerColor == TracerColorKind.None)
                {
                    continue;
                }

                EmitCalibratedProjectile(
                    projectilePosition,
                    projectile.Velocity,
                    projectileAge,
                    caliberMm,
                    tracerColor,
                    ignitionDelay,
                    burnDuration,
                    (projectile.RoundIndex * 0.37f) % 1.0f,
                    nightBoost,
                    ref calibratedCount,
                    ref smokeCount,
                    ref count);
            }
        }

        // 2. Defensive-gun rounds: read real GunnerSystem ProjectileSlot TracerColor, ignition delay,
        // burnout, age, and caliber (Spec 0092) and route through the unified _calibratedTracers pool!
        for (int g = 0; g < _gunners.Count; g++)
        {
            GunnerSystem gunner = _gunners[g];
            int capacity = gunner.ProjectileCapacity;
            for (int slot = 0; slot < capacity; slot++)
            {
                if (!gunner.TryGetProjectileBallistics(
                        slot,
                        out int id,
                        out Vec3 position,
                        out Vec3 velocity,
                        out double age,
                        out double caliberMm,
                        out TracerColorKind tracerColor,
                        out double ignitionDelay,
                        out double burnSeconds))
                {
                    continue;
                }

                // Fallback only if a synthetic unit-test GunnerSystem was built without belts.
                if (tracerColor == TracerColorKind.None)
                {
                    if (gunner.MountCount > 0 && gunner.MountHasBelt(0))
                    {
                        continue;
                    }

                    if (id % TracerEveryNth != 0)
                    {
                        continue;
                    }

                    tracerColor = TracerColorKind.RedHeadlight;
                    ignitionDelay = 0.020;
                    burnSeconds = 1.50;
                }

                if (RenderTimeOffsetSeconds != 0.0)
                {
                    age += RenderTimeOffsetSeconds;
                    if (age < 0.0)
                    {
                        continue;
                    }
                    position += velocity * RenderTimeOffsetSeconds;
                }

                EmitCalibratedProjectile(
                    position,
                    velocity,
                    age,
                    caliberMm > 0.0 ? caliberMm : 12.7,
                    tracerColor,
                    ignitionDelay,
                    burnSeconds,
                    (id * 0.37f) % 1.0f,
                    nightBoost,
                    ref calibratedCount,
                    ref smokeCount,
                    ref count);
            }
        }

        // 3. Remote multiplayer fixed-gun & defensive-gunner tracers routed through _calibratedTracers.
        for (int t = 0; t < _transientCount; t++)
        {
            ref readonly TransientTracer tr = ref _transients[t];
            float speed = tr.Velocity.Length();
            TracerVisualSample sample = TracerVisualModel.Evaluate(
                tr.TracerColor,
                tr.Age,
                tr.IgnitionDelayS,
                tr.BurnSeconds,
                speed,
                nightBoost,
                tr.CaliberMm);
            if (!sample.Visible)
            {
                continue;
            }

            Vector3 head = tr.Position;
            Vector3 tail;
            if (tr.Kinematic)
            {
                float distTraveled = speed * tr.Age;
                float visLen = MathF.Min(distTraveled, sample.TailLengthMeters);
                if (visLen < 0.10f)
                {
                    continue;
                }
                Vector3 velDir = speed > 1.0f ? tr.Velocity / speed : Vector3.Forward;
                tail = head - velDir * visLen;

                if (_tracerSmoke is not null && sample.SmokeOpacity > 0.03f && tr.Age > 0.035f)
                {
                    float smokeLen = MathF.Min(distTraveled, speed * sample.SmokeLengthSeconds);
                    if (smokeLen > visLen + 0.25f)
                    {
                        Vector3 smokeTail = head - velDir * smokeLen;
                        AddCalibratedTracerSmoke(
                            tail,
                            smokeTail,
                            sample.SmokeWidthMeters,
                            sample.MinPixels * 0.58f,
                            (tr.Phase + 0.19f) % 1.0f,
                            sample.SmokeOpacity,
                            ref smokeCount);
                    }
                }
            }
            else
            {
                tail = tr.StaticTail;
            }

            if (_calibratedTracers is not null)
            {
                AddCalibratedTracer(
                    head,
                    tail,
                    sample.ThicknessMeters,
                    sample.MinPixels,
                    sample.HdrMultiplier,
                    sample.HaloRadiusMultiplier,
                    new Color(sample.R, sample.G, sample.B, sample.Intensity),
                    (tr.Phase + tr.Age * 11.0f) % 1.0f,
                    ref calibratedCount);
            }
            else
            {
                AddTracer(head, tail, ref count, tr.Phase, tr.Age, sample.Intensity);
            }
        }

        // 4. Globe multiplayer falling stores (rounds are now driven by remote firing-mask bits at 0 B/s).
        if (Globe is { } globe && _netStores is { } stores)
        {
            _netAge += delta;
            int activeStores = 0;
            if (_netAge < 0.25)
            {
                for (int e = 0; e < _netEntities.Count; e++)
                {
                    NetGlobeEntity entity = _netEntities[e];
                    Vec3 position = entity.Position + entity.Velocity * System.Math.Min(_netAge, 1 / 30.0);
                    Vector3 head = globe.EcefPosition(position);
                    if (entity.Kind == NetGlobeEntityKind.Round)
                    {
                        // Backwards-compatibility fallback if connected to an older server sending Round entities.
                        EmitCalibratedProjectile(
                            position,
                            entity.Velocity,
                            _netAge + 0.04,
                            12.7,
                            TracerColorKind.Orange,
                            0.0,
                            1.5,
                            (calibratedCount * 0.37f) % 1.0f,
                            nightBoost,
                            ref calibratedCount,
                            ref smokeCount,
                            ref count);
                    }
                    else if (entity.Kind == NetGlobeEntityKind.Store && entity.Owner != _netLocalPlayer)
                    {
                        Vector3 y = globe.EcefVector(entity.Velocity).Normalized();
                        if (y == Vector3.Zero) y = Vector3.Down;
                        Vector3 x = y.Cross(Mathf.Abs(y.Y) > 0.9f ? Vector3.Right : Vector3.Up).Normalized();
                        stores.SetInstanceTransform(activeStores++,
                            new Transform3D(new Basis(x, y, x.Cross(y)), head));
                    }
                }
            }
            stores.VisibleInstanceCount = activeStores;
        }

        _tracers.VisibleInstanceCount = count;
        _tracersNode.Visible = count > 0;
        if (_spitfireTracers is not null && _spitfireTracersNode is not null)
        {
            _spitfireTracers.VisibleInstanceCount = spitfireCount;
            _spitfireTracersNode.Visible = spitfireCount > 0;
        }
        if (_calibratedTracers is not null && _calibratedTracersNode is not null)
        {
            _calibratedTracers.VisibleInstanceCount = calibratedCount;
            _calibratedTracersNode.Visible = calibratedCount > 0;
        }
        if (_tracerSmoke is not null && _tracerSmokeNode is not null)
        {
            _tracerSmoke.VisibleInstanceCount = smokeCount;
            _tracerSmokeNode.Visible = smokeCount > 0;
        }
        _tracerCount = count + spitfireCount + calibratedCount;
    }

    private void EmitCalibratedProjectile(
        Vec3 position,
        Vec3 velocity,
        double age,
        double caliberMm,
        TracerColorKind tracerColor,
        double ignitionDelay,
        double burnDuration,
        float phase,
        float nightBoost,
        ref int calibratedCount,
        ref int smokeCount,
        ref int fallbackCount)
    {
        double speedMs = System.Math.Max(1.0, velocity.Length);
        TracerVisualSample sample = TracerVisualModel.Evaluate(
            tracerColor,
            age,
            ignitionDelay,
            burnDuration,
            speedMs,
            nightBoost,
            caliberMm);
        if (!sample.Visible)
        {
            return;
        }

        // Never extend a brand-new tracer streak backward behind the muzzle.
        double distTraveled = speedMs * age;
        float visLen = (float)System.Math.Min(distTraveled, sample.TailLengthMeters);
        if (visLen < 0.10f)
        {
            return;
        }

        Vector3 head = CombatPosition(position);
        Vector3 tail = CombatPosition(position - velocity * (visLen / speedMs));
        if (_calibratedTracers is not null)
        {
            AddCalibratedTracer(
                head,
                tail,
                sample.ThicknessMeters,
                sample.MinPixels,
                sample.HdrMultiplier,
                sample.HaloRadiusMultiplier,
                new Color(sample.R, sample.G, sample.B, sample.Intensity),
                (phase + (float)age * 11.0f) % 1.0f,
                ref calibratedCount);
        }
        else
        {
            AddTracer(head, tail, ref fallbackCount, phase, (float)age, sample.Intensity);
        }

        if (_tracerSmoke is not null && sample.SmokeOpacity > 0.03f && age > 0.035)
        {
            double smokeSpanSec = System.Math.Min(age, sample.SmokeLengthSeconds);
            double smokeDist = speedMs * smokeSpanSec;
            if (smokeDist > visLen + 0.25)
            {
                Vector3 smokeTail = CombatPosition(position - velocity * smokeSpanSec);
                AddCalibratedTracerSmoke(
                    tail,
                    smokeTail,
                    sample.SmokeWidthMeters,
                    sample.MinPixels * 0.58f,
                    (phase + 0.19f) % 1.0f,
                    sample.SmokeOpacity,
                    ref smokeCount);
            }
        }
    }

    private void AddCalibratedTracer(
        Vector3 head,
        Vector3 tail,
        float worldWidth,
        float pxMin,
        float hdrMult,
        float haloMult,
        Color colorAndAlpha,
        float packedPhase,
        ref int count)
    {
        if (_calibratedTracers is null || count >= MaxTracers)
        {
            return;
        }

        Vector3 d = tail - head;
        float len = d.Length();
        if (len < 0.05f)
        {
            return;
        }

        Vector3 z = d / len;
        Vector3 helper = Mathf.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = z.Cross(helper).Normalized();
        Vector3 y = z.Cross(x);
        var basis = new Basis(x * worldWidth, y * worldWidth, z * len);
        _calibratedTracers.SetInstanceTransform(count, new Transform3D(basis, (head + tail) * 0.5f));
        _calibratedTracers.SetInstanceColor(count, colorAndAlpha);
        _calibratedTracers.SetInstanceCustomData(count, new Color(pxMin, hdrMult, haloMult, packedPhase));
        count++;
    }

    private void AddCalibratedTracerSmoke(
        Vector3 head,
        Vector3 tail,
        float worldWidth,
        float pxMin,
        float phase,
        float opacity,
        ref int count)
    {
        if (_tracerSmoke is null || count >= MaxTracers)
        {
            return;
        }

        Vector3 d = tail - head;
        float len = d.Length();
        if (len < 0.25f)
        {
            return;
        }

        Vector3 z = d / len;
        Vector3 helper = Mathf.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = z.Cross(helper).Normalized();
        Vector3 y = z.Cross(x);
        var basis = new Basis(x * worldWidth, y * worldWidth, z * len);
        _tracerSmoke.SetInstanceTransform(count, new Transform3D(basis, (head + tail) * 0.5f));
        _tracerSmoke.SetInstanceCustomData(count, new Color(pxMin, 0.0f, phase, opacity));
        count++;
    }
}
