using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class CombatVisual
{
    /// <summary>
    /// Pooled ballistic impact FX (ground dirt kick-up, HE ground burst, water columns + foam
    /// rings, AP armor sparks, Incendiary flashes, HE/Minengeschoss airframe blasts, and
    /// Zerleger mid-air cottony smoke puffs). Preallocated fixed arrays + batched
    /// <see cref="MultiMesh"/> nodes: 0 B per-frame allocations and strictly 0 draw calls
    /// (<c>Visible = false</c>) whenever active impact count is 0 (Spec 0093 Step 3).
    /// </summary>
    private const int MaxActiveImpacts = 192;
    private const int MaxImpactPlumeInstances = MaxActiveImpacts * 3;
    private const int MaxImpactRingInstances = MaxActiveImpacts;
    private const int MaxTrackedGunners = 16;

    private struct ActiveImpact
    {
        public Vec3 SimPosition;
        public BallisticImpactVisualKind Kind;
        public float AgeSeconds;
        public float DurationSeconds;
        public float CaliberMm;
        public float Seed;
        public bool Explosive;
        public bool Incendiary;
        public bool FrozenDemo;
    }

    private readonly ActiveImpact[] _impacts = new ActiveImpact[MaxActiveImpacts];
    private int _activeImpactCount;
    private int _impactOverwriteCursor;
    private long _impactSequence;
    private long[] _simImpactCursors = new long[32];
    private long[] _gunnerImpactCursors = new long[MaxTrackedGunners];
    private Func<Vec3, bool>? _isWaterSurface;
    private Func<Vec3, double>? _groundHeightAt;

    private MultiMesh? _impactPlumes;
    private MultiMeshInstance3D? _impactPlumesNode;
    private MultiMesh? _impactRings;
    private MultiMeshInstance3D? _impactRingsNode;
    private ShaderMaterial? _impactMat;
    private int _lastImpactAtmoRevision = -1;
    private int _activeImpactPlumeCount;
    private int _activeImpactRingCount;

    /// <summary>Number of currently live ballistic impact effects (0 when idle).</summary>
    public int ActiveImpactCount => _activeImpactCount;

    /// <summary>Total MultiMesh instances drawn for ballistic impacts on the last frame (0 when idle).</summary>
    public int ActiveImpactInstanceCount => _activeImpactPlumeCount + _activeImpactRingCount;

    /// <summary>
    /// Registers cached terrain surface queries used to classify ground vs ocean/river
    /// water impacts (and defensive gunner ground strikes) in both flat and <c>--globe</c>
    /// modes without per-frame allocations.
    /// </summary>
    public void SetSurfaceQueries(
        Func<Vec3, bool>? isWaterSurface,
        Func<Vec3, double>? groundHeightAt = null)
    {
        _isWaterSurface = isWaterSurface;
        _groundHeightAt = groundHeightAt;
    }

    /// <summary>Clears all active ballistic impact effects and hides impact MultiMeshes immediately.</summary>
    public void ClearImpacts()
    {
        _activeImpactCount = 0;
        _impactOverwriteCursor = 0;
        _activeImpactPlumeCount = 0;
        _activeImpactRingCount = 0;
        if (_impactPlumes is not null)
        {
            _impactPlumes.VisibleInstanceCount = 0;
        }
        if (_impactPlumesNode is not null)
        {
            _impactPlumesNode.Visible = false;
        }
        if (_impactRings is not null)
        {
            _impactRings.VisibleInstanceCount = 0;
        }
        if (_impactRingsNode is not null)
        {
            _impactRingsNode.Visible = false;
        }
    }

    /// <summary>
    /// Spawns a frozen deterministic impact for <c>--demo-strafe-impacts</c> showcase captures.
    /// Unused during normal live flight or tests.
    /// </summary>
    public void SpawnDemoImpact(
        Vec3 simPosition,
        BallisticImpactVisualKind kind,
        float ageSeconds,
        float caliberMm,
        bool explosive,
        float seed)
    {
        float cal = BallisticImpactFxModel.SanitizeCaliberMm(caliberMm);
        float dur = BallisticImpactFxModel.ComputeDurationSeconds(kind, cal, explosive, seed);
        float clampedAge = Mathf.Clamp(ageSeconds, 0.0f, System.MathF.Max(0.01f, dur - 0.01f));
        InsertImpact(new ActiveImpact
        {
            SimPosition = simPosition,
            Kind = kind,
            AgeSeconds = clampedAge,
            DurationSeconds = dur,
            CaliberMm = cal,
            Seed = seed,
            Explosive = explosive,
            Incendiary = kind == BallisticImpactVisualKind.IncendiaryFlash,
            FrozenDemo = true,
        });
    }

    private void BuildImpactVisuals()
    {
        Shader? impactShader = ResourceLoader.Load<Shader>("res://assets/shaders/ballistic_impact_fx.gdshader");
        if (impactShader is null)
        {
            return;
        }

        _impactMat = new ShaderMaterial
        {
            Shader = impactShader,
            RenderPriority = 3,
        };
        _lastImpactAtmoRevision = -1;

        var hugeBounds = new Aabb(
            new Vector3(-50_000f, -50_000f, -50_000f),
            new Vector3(100_000f, 100_000f, 100_000f));

        _impactPlumes = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxImpactPlumeInstances,
            VisibleInstanceCount = 0,
            Mesh = BuildBaseAnchoredQuadMesh(),
        };
        _impactPlumesNode = new MultiMeshInstance3D
        {
            Name = "BallisticImpactPlumes",
            Multimesh = _impactPlumes,
            MaterialOverride = _impactMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = hugeBounds,
            Visible = false,
        };
        AddChild(_impactPlumesNode);

        _impactRings = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxImpactRingInstances,
            VisibleInstanceCount = 0,
            Mesh = BuildHorizontalRingQuadMesh(),
        };
        _impactRingsNode = new MultiMeshInstance3D
        {
            Name = "BallisticImpactRings",
            Multimesh = _impactRings,
            MaterialOverride = _impactMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = hugeBounds,
            Visible = false,
        };
        AddChild(_impactRingsNode);
    }

    private void SyncGunnerImpactCursors()
    {
        if (_gunnerImpactCursors.Length < _gunners.Count)
        {
            _gunnerImpactCursors = new long[_gunners.Count];
        }
        for (int g = 0; g < _gunners.Count; g++)
        {
            _gunnerImpactCursors[g] = _gunners[g].ImpactEventTotal;
        }
    }

    private static ArrayMesh BuildBaseAnchoredQuadMesh()
    {
        // Unit vertical quad: X in [-0.5, +0.5], Y in [0.0, 1.0], Z = 0.
        // UV.y = 0 at base (ground/water contact), UV.y = 1 at crest.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(Vector3.Back);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Vector3 bl = new(-0.5f, 0.0f, 0.0f);
        Vector3 br = new(0.5f, 0.0f, 0.0f);
        Vector3 tr = new(0.5f, 1.0f, 0.0f);
        Vector3 tl = new(-0.5f, 1.0f, 0.0f);

        Emit(bl, new Vector2(0.0f, 0.0f));
        Emit(br, new Vector2(1.0f, 0.0f));
        Emit(tr, new Vector2(1.0f, 1.0f));
        Emit(bl, new Vector2(0.0f, 0.0f));
        Emit(tr, new Vector2(1.0f, 1.0f));
        Emit(tl, new Vector2(0.0f, 1.0f));
        return st.Commit();
    }

    private static ArrayMesh BuildHorizontalRingQuadMesh()
    {
        // Horizontal unit quad on X-Z plane (Y = 0) for expanding water foam splash rings.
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
        Emit(b, new Vector2(1.0f, 0.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(d, new Vector2(0.0f, 1.0f));
        return st.Commit();
    }

    private void InsertImpact(in ActiveImpact impact)
    {
        int slot;
        if (_activeImpactCount < MaxActiveImpacts)
        {
            slot = _activeImpactCount++;
        }
        else
        {
            slot = _impactOverwriteCursor;
            _impactOverwriteCursor = (_impactOverwriteCursor + 1) % MaxActiveImpacts;
        }
        _impacts[slot] = impact;
    }

    private void SpawnLiveImpact(in ProjectileImpactEvent evt)
    {
        bool isWater = evt.Kind == ProjectileImpactKind.Ground
            && (_isWaterSurface?.Invoke(evt.Position) ?? false);
        BallisticImpactVisualKind kind = BallisticImpactFxModel.ClassifyImpact(in evt, isWater);
        float cal = BallisticImpactFxModel.SanitizeCaliberMm(evt.CaliberMm);
        long seq = _impactSequence++;
        float seed = BallisticImpactFxModel.HashSeed(evt.Position.X, evt.Position.Y, evt.Position.Z, seq);
        float duration = BallisticImpactFxModel.ComputeDurationSeconds(kind, cal, evt.Explosive, seed);

        InsertImpact(new ActiveImpact
        {
            SimPosition = evt.Position,
            Kind = kind,
            AgeSeconds = 0.0f,
            DurationSeconds = duration,
            CaliberMm = cal,
            Seed = seed,
            Explosive = evt.Explosive,
            Incendiary = evt.Incendiary || evt.RoundKind == AmmunitionKind.Incendiary,
            FrozenDemo = false,
        });
    }

    private void DrainWeaponImpacts()
    {
        for (int s = 0; s < _sims.Count; s++)
        {
            WeaponSystem weapons = _sims[s].Weapons;
            long total = weapons.ImpactEventTotal;
            long cursor = _simImpactCursors[s];
            if (total < cursor)
            {
                cursor = 0;
            }
            if (total == cursor)
            {
                continue;
            }

            long oldest = total - weapons.ImpactEventCount;
            if (cursor < oldest)
            {
                cursor = oldest;
            }

            for (long seq = cursor; seq < total; seq++)
            {
                if (weapons.TryGetImpactEvent(seq, out ProjectileImpactEvent evt))
                {
                    SpawnLiveImpact(in evt);
                }
            }
            _simImpactCursors[s] = total;
        }
    }

    private void DrainGunnerImpacts()
    {
        int gunnerCount = _gunners.Count;
        if (gunnerCount == 0)
        {
            return;
        }
        if (_gunnerImpactCursors.Length < gunnerCount)
        {
            _gunnerImpactCursors = new long[gunnerCount];
        }

        const int maxImpactsPerFrame = 16;
        int spawnedThisFrame = 0;
        for (int g = 0; g < gunnerCount && spawnedThisFrame < maxImpactsPerFrame; g++)
        {
            GunnerSystem gunner = _gunners[g];
            long total = gunner.ImpactEventTotal;
            long cursor = _gunnerImpactCursors[g];
            if (total < cursor)
            {
                cursor = 0;
            }
            if (total == cursor)
            {
                continue;
            }

            long oldest = total - gunner.ImpactEventCount;
            if (cursor < oldest)
            {
                cursor = oldest;
            }

            for (long seq = cursor; seq < total && spawnedThisFrame < maxImpactsPerFrame; seq++)
            {
                if (gunner.TryGetImpactEvent(seq, out ProjectileImpactEvent evt))
                {
                    SpawnLiveImpact(in evt);
                    spawnedThisFrame++;
                }
            }
            _gunnerImpactCursors[g] = total;
        }
    }

    private void SyncImpactAtmosphereUniforms()
    {
        if (_impactMat is null)
        {
            return;
        }

        int rev = SkyAtmosphereModel.CurrentRevision;
        if (rev == _lastImpactAtmoRevision)
        {
            return;
        }
        _lastImpactAtmoRevision = rev;

        SkyAtmosphereState atm = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        float night = CombatLightingModel.ComputeNightFactor(atm.SunElevationDegrees);

        _impactMat.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _impactMat.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(atm.DirectionalLightColor));
        _impactMat.SetShaderParameter(SunEnergyParam, atm.DirectionalLightEnergy);
        _impactMat.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(atm.SkyHorizonColor));
        _impactMat.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(atm.SkyTopColor));
        _impactMat.SetShaderParameter(NightFactorParam, night);
    }

    private void UpdateImpacts(double delta)
    {
        if (_impactPlumes is null || _impactPlumesNode is null
            || _impactRings is null || _impactRingsNode is null)
        {
            return;
        }

        float dt = (float)delta;
        if (!float.IsFinite(dt) || dt < 0.0f)
        {
            dt = 0.0f;
        }

        DrainWeaponImpacts();
        DrainGunnerImpacts();

        if (_activeImpactCount == 0)
        {
            _activeImpactPlumeCount = 0;
            _activeImpactRingCount = 0;
            if (_impactPlumesNode.Visible)
            {
                _impactPlumes.VisibleInstanceCount = 0;
                _impactPlumesNode.Visible = false;
            }
            if (_impactRingsNode.Visible)
            {
                _impactRings.VisibleInstanceCount = 0;
                _impactRingsNode.Visible = false;
            }
            return;
        }

        SyncImpactAtmosphereUniforms();
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;

        int plumeCount = 0;
        int ringCount = 0;

        for (int i = _activeImpactCount - 1; i >= 0; i--)
        {
            ref ActiveImpact impact = ref _impacts[i];
            if (!impact.FrozenDemo)
            {
                impact.AgeSeconds = BallisticImpactFxModel.AdvanceAge(
                    impact.AgeSeconds, dt, impact.DurationSeconds, out bool stillActive);
                if (!stillActive)
                {
                    _activeImpactCount--;
                    if (i < _activeImpactCount)
                    {
                        _impacts[i] = _impacts[_activeImpactCount];
                    }
                    continue;
                }
            }

            BallisticImpactSample sample = BallisticImpactFxModel.Evaluate(
                impact.Kind,
                impact.AgeSeconds,
                impact.CaliberMm,
                impact.Explosive,
                sunElev,
                impact.Seed);
            if (!sample.Active)
            {
                if (!impact.FrozenDemo)
                {
                    _activeImpactCount--;
                    if (i < _activeImpactCount)
                    {
                        _impacts[i] = _impacts[_activeImpactCount];
                    }
                }
                continue;
            }

            Vector3 basePos = CombatPosition(impact.SimPosition);
            Vector3 up = Globe is { } globe
                ? globe.EcefVector(impact.SimPosition.NormalizedOrZero()).Normalized()
                : Vector3.Up;
            if (up.LengthSquared() < 0.01f)
            {
                up = Vector3.Up;
            }
            Vector3 helper = Mathf.Abs(up.Y) < 0.9f ? Vector3.Up : Vector3.Right;
            Vector3 east = helper.Cross(up).Normalized();
            Vector3 north = up.Cross(east).Normalized();

            float calNorm = Mathf.Clamp((impact.CaliberMm - 7.7f) / 22.3f, 0.0f, 1.0f);
            float seed2 = (impact.Seed + 0.371f) % 1.0f;

            switch (sample.Kind)
            {
                case BallisticImpactVisualKind.GroundDirt:
                {
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                        new Color(sample.NormalizedAge, 0.0f, impact.Seed, sample.PlumeOpacity),
                        new Color(0.0f, 0.0f, sample.NightVisibilityBoost, calNorm));
                    EmitPlumeInstance(
                        ref plumeCount, basePos + up * (sample.PlumeRiseMeters * 0.35f), east, up, north,
                        sample.PlumeWidthMeters * 1.48f, sample.PlumeHeightMeters * 0.56f,
                        new Color(sample.NormalizedAge, 0.0f, seed2, sample.PlumeOpacity * 0.78f),
                        new Color(0.0f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    if (impact.Incendiary && impact.AgeSeconds < 0.075f)
                    {
                        float ft = 1.0f - impact.AgeSeconds / 0.075f;
                        float flashDiam = (0.55f + 0.45f * calNorm) * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * 0.25f, east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 6.0f, impact.Seed, 1.0f),
                            new Color(ft * ft, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.GroundHeBurst:
                {
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                        new Color(sample.NormalizedAge, 1.0f, impact.Seed, sample.PlumeOpacity),
                        new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    EmitPlumeInstance(
                        ref plumeCount, basePos + up * (sample.PlumeRiseMeters * 0.30f), east, up, north,
                        sample.PlumeWidthMeters * 1.45f, sample.PlumeHeightMeters * 0.58f,
                        new Color(sample.NormalizedAge, 1.0f, seed2, sample.PlumeOpacity * 0.82f),
                        new Color(sample.FlashIntensity * 0.70f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    if (sample.FlashIntensity > 0.01f && sample.FlashRadiusMeters > 0.05f)
                    {
                        float flashDiam = sample.FlashRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * (sample.FlashRadiusMeters * 0.36f), east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 5.0f, impact.Seed, 1.0f),
                            new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.WaterColumn:
                {
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                        new Color(sample.NormalizedAge, 2.0f, impact.Seed, sample.PlumeOpacity),
                        new Color(0.0f, 0.0f, sample.NightVisibilityBoost, calNorm));
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters * 1.65f, sample.PlumeHeightMeters * 0.44f,
                        new Color(sample.NormalizedAge, 2.0f, seed2, sample.PlumeOpacity * 0.84f),
                        new Color(0.0f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    if (sample.RingOpacity > 0.005f && sample.RingRadiusMeters > 0.1f && ringCount < MaxImpactRingInstances)
                    {
                        float ringDiam = sample.RingRadiusMeters * 2.0f;
                        var ringBasis = new Basis(east * ringDiam, up, north * ringDiam);
                        _impactRings.SetInstanceTransform(ringCount, new Transform3D(ringBasis, basePos + up * 0.14f));
                        _impactRings.SetInstanceCustomData(ringCount, new Color(sample.NormalizedAge, 4.0f, impact.Seed, sample.RingOpacity));
                        _impactRings.SetInstanceColor(ringCount, new Color(0.0f, 0.0f, sample.NightVisibilityBoost, calNorm));
                        ringCount++;
                    }
                    break;
                }

                case BallisticImpactVisualKind.ArmorSparks:
                {
                    if (sample.PlumeOpacity > 0.005f)
                    {
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * sample.PlumeRiseMeters, east, up, north,
                            sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                            new Color(sample.NormalizedAge, 3.0f, seed2, sample.PlumeOpacity),
                            new Color(0.0f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.SparkIntensity > 0.01f && sample.SparkRadiusMeters > 0.05f)
                    {
                        float sparkDiam = sample.SparkRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            sparkDiam, sparkDiam,
                            new Color(sample.NormalizedAge, 3.0f, impact.Seed, 1.0f),
                            new Color(sample.SparkIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.IncendiaryFlash:
                {
                    // Crisp white magnesium/phosphorus smoke tuft (Kind 6 sub_layer 1).
                    if (sample.PlumeOpacity > 0.005f)
                    {
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * sample.PlumeRiseMeters, east, up, north,
                            sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                            new Color(sample.NormalizedAge, 6.0f, seed2, sample.PlumeOpacity),
                            new Color(sample.FlashIntensity * 0.75f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    // Bright white-blue / white-amber hit flash (Kind 6 sub_layer 0).
                    if (sample.FlashIntensity > 0.01f && sample.FlashRadiusMeters > 0.05f)
                    {
                        float flashDiam = sample.FlashRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 6.0f, impact.Seed, 1.0f),
                            new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.SparkIntensity > 0.02f && sample.SparkRadiusMeters > 0.05f)
                    {
                        float sparkDiam = sample.SparkRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            sparkDiam, sparkDiam,
                            new Color(sample.NormalizedAge, 3.0f, seed2, 0.75f),
                            new Color(sample.SparkIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.ArmorHeBurst:
                {
                    // Dark grey-black explosive burst cloud (Kind 8) + orange-yellow HE flash core (Kind 5) + sparks (Kind 3).
                    if (sample.PlumeOpacity > 0.005f)
                    {
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * sample.PlumeRiseMeters, east, up, north,
                            sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                            new Color(sample.NormalizedAge, 8.0f, seed2, sample.PlumeOpacity),
                            new Color(sample.FlashIntensity, 1.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.FlashIntensity > 0.01f && sample.FlashRadiusMeters > 0.05f)
                    {
                        float flashDiam = sample.FlashRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 5.0f, impact.Seed, 1.0f),
                            new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.SparkIntensity > 0.02f && sample.SparkRadiusMeters > 0.05f)
                    {
                        float sparkDiam = sample.SparkRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            sparkDiam, sparkDiam,
                            new Color(sample.NormalizedAge, 3.0f, impact.Seed, 0.85f),
                            new Color(sample.SparkIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.MinengeschossBlast:
                {
                    // Large 2.8-4.0 m dark blast cloud (2 layered Kind 8 spheres) + high-energy orange-white flash (Kind 5).
                    if (sample.PlumeOpacity > 0.005f)
                    {
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * sample.PlumeRiseMeters, east, up, north,
                            sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                            new Color(sample.NormalizedAge, 8.0f, impact.Seed, sample.PlumeOpacity),
                            new Color(sample.FlashIntensity, 1.0f, sample.NightVisibilityBoost, calNorm));
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * (sample.PlumeRiseMeters * 0.45f), east, up, north,
                            sample.PlumeWidthMeters * 0.78f, sample.PlumeHeightMeters * 0.78f,
                            new Color(sample.NormalizedAge, 8.0f, seed2, sample.PlumeOpacity * 0.85f),
                            new Color(sample.FlashIntensity * 0.85f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.FlashIntensity > 0.01f && sample.FlashRadiusMeters > 0.05f)
                    {
                        float flashDiam = sample.FlashRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 5.0f, impact.Seed, 1.0f),
                            new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.AirburstPuff:
                {
                    // Zerleger mid-air self-destruct: spherical grey-white cottony smoke puff (Kind 7 sub_layer 1)
                    // + millisecond flash (Kind 7 sub_layer 0). Strictly NEVER emits a ground dirt fountain!
                    if (sample.PlumeOpacity > 0.005f)
                    {
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * sample.PlumeRiseMeters, east, up, north,
                            sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                            new Color(sample.NormalizedAge, 7.0f, impact.Seed, sample.PlumeOpacity),
                            new Color(sample.FlashIntensity * 0.85f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.FlashIntensity > 0.01f && sample.FlashRadiusMeters > 0.05f)
                    {
                        float flashDiam = sample.FlashRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 7.0f, seed2, 1.0f),
                            new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }
            }
        }

        _impactPlumes.VisibleInstanceCount = plumeCount;
        _impactPlumesNode.Visible = plumeCount > 0;
        _impactRings.VisibleInstanceCount = ringCount;
        _impactRingsNode.Visible = ringCount > 0;
        _activeImpactPlumeCount = plumeCount;
        _activeImpactRingCount = ringCount;
    }

    private void EmitPlumeInstance(
        ref int count,
        Vector3 position,
        Vector3 east,
        Vector3 up,
        Vector3 north,
        float width,
        float height,
        Color customData,
        Color colorData)
    {
        if (_impactPlumes is null || count >= MaxImpactPlumeInstances)
        {
            return;
        }

        var basis = new Basis(east * width, up * height, north * width);
        _impactPlumes.SetInstanceTransform(count, new Transform3D(basis, position));
        _impactPlumes.SetInstanceCustomData(count, customData);
        _impactPlumes.SetInstanceColor(count, colorData);
        count++;
    }
}
