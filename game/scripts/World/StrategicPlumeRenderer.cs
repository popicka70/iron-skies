using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Pooled developing strategic fire &amp; towering wind-advected smoke plume renderer
/// (&lt;= 32 simultaneous plumes, visible to 60 km, driven by <see cref="StrategicPlumeSimulation"/>
/// at native frame rate with zero per-frame managed heap allocations; Spec 0168 / Spec 0066 / ADR-0037).
/// Combines:
/// <list type="bullet">
///   <item>One bulk <c>smoke_plume.gdshader</c> MultiMesh (Spec 0088 6-way + optical-flow atlases +
///         ADR-0040 <c>atmo_air_lit</c> aerial perspective) for Lagrangian wind-carried smoke clouds.</item>
///   <item>One bulk <c>structure_fire.gdshader</c> MultiMesh for multi-tongue raging hydrocarbon /
///         ordnance pool fires &amp; rising embers anchored at burning targets.</item>
///   <item>Up to 4 non-shadow-casting <see cref="OmniLight3D"/> nodes for warm local fire bounce.</item>
/// </list>
/// </summary>
public sealed partial class StrategicPlumeRenderer : Node3D
{
    public const int MaxPlumes = StrategicPlumeSimulation.MaxPlumes;
    public const int PuffsPerPlume = StrategicPlumeSimulation.ParcelsPerPlume;
    public const int MaxTotalPuffs = MaxPlumes * PuffsPerPlume;
    public const int FireQuadsPerPlume = 4;
    public const int MaxFireQuads = MaxPlumes * FireQuadsPerPlume;
    public const int MaxFireLights = 4;
    public const float MaxVisibilityRangeM = 60_000.0f;
    public const float MaxFireVisibilityRangeM = 28_000.0f;

    private const int FloatsPerInstance = 20; // 3x4 row-major transform + RGBA color + RGBA custom
    private const string AtlasBaseDir = "res://assets/vfx/explosions/";

    private static readonly StringName SunDirParam = new("sun_dir");
    private static readonly StringName SunColorParam = new("sun_color");
    private static readonly StringName SunEnergyParam = new("sun_energy");
    private static readonly StringName SunEnergyRefParam = new("sun_energy_ref");
    private static readonly StringName AmbientEnergyParam = new("ambient_energy");
    private static readonly StringName HdrEmissionScaleParam = new("hdr_emission_scale");
    private static readonly StringName SkyHorizonParam = new("sky_horizon");
    private static readonly StringName SkyTopParam = new("sky_top");
    private static readonly StringName SteadyPlumeParam = new("steady_plume");
    private static readonly StringName UsePaletteTintParam = new("use_palette_tint");
    private static readonly StringName ApplyAerialPerspectiveParam = new("apply_aerial_perspective");
    private static readonly StringName FireUnderglowParam = new("fire_underglow");
    private static readonly StringName DetailLodDistParam = new("detail_lod_dist_m");
    private static readonly StringName UseBakedAtlasParam = new("use_baked_atlas");
    private static readonly StringName FireballBillowAtlasParam = new("fireball_billow_atlas");
    private static readonly StringName FireballFlowAtlasParam = new("fireball_flow_atlas");
    private static readonly StringName Plume6WayPosAtlasParam = new("plume_6way_pos_atlas");
    private static readonly StringName Plume6WayNegAtlasParam = new("plume_6way_neg_atlas");
    private static readonly StringName BlastLightPosRadParam = new("blast_light_pos_rad");
    private static readonly StringName BlastLightColEnergyParam = new("blast_light_col_energy");
    private static readonly StringName FireTimeParam = new("fire_time");
    private static readonly StringName NightFactorParam = new("night_factor");
    private static readonly StringName WindLeanParam = new("wind_lean");

    private static readonly Vector2[] FireQuadOffsets =
    {
        new(0.0f, 0.0f),
        new(0.55f, 0.18f),
        new(-0.52f, 0.28f),
        new(0.24f, -0.58f),
        new(-0.34f, -0.48f),
        new(0.05f, 0.42f),
    };

    private readonly float[] _smokeBuffer = new float[MaxTotalPuffs * FloatsPerInstance];
    private readonly float[] _fireBuffer = new float[MaxFireQuads * FloatsPerInstance];
    private readonly OmniLight3D?[] _fireLights = new OmniLight3D?[MaxFireLights];
    private readonly float[] _lightScore = new float[MaxFireLights];
    private readonly Vector3[] _lightPos = new Vector3[MaxFireLights];
    private readonly float[] _lightRange = new float[MaxFireLights];
    private readonly float[] _lightEnergy = new float[MaxFireLights];
    private readonly Color[] _lightColor = new Color[MaxFireLights];
    private readonly StrategicPlumeSimulation _ownedSim = new();

    private ShaderMaterial? _smokeMaterial;
    private MultiMesh? _smokeMm;
    private Rid _smokeMmRid;
    private MultiMeshInstance3D? _smokeNode;

    private ShaderMaterial? _fireMaterial;
    private MultiMesh? _fireMm;
    private Rid _fireMmRid;
    private MultiMeshInstance3D? _fireNode;

    private RenderOrigin? _origin;
    private double _lastSimTimeSec = double.NaN;
    private double _fireClockSec;
    private float _windEastMs = 5.0f;
    private float _windNorthMs = 1.5f;
    private bool _resourcesBuilt;

    internal GlobeRender? Globe { get; set; }

    public StrategicPlumeSimulation Simulation => _ownedSim;
    public int VisiblePlumeCount { get; private set; }
    public int VisiblePuffCount { get; private set; }
    public int VisibleFireQuadCount { get; private set; }
    public int ActiveFireLightCount { get; private set; }

    public override void _Ready()
    {
        SetProcess(false);
        EnsureResources();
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

    public void SetWind(double windEastMs, double windNorthMs)
    {
        if (double.IsFinite(windEastMs) && double.IsFinite(windNorthMs))
        {
            _windEastMs = (float)Math.Clamp(windEastMs, -40.0, 40.0);
            _windNorthMs = (float)Math.Clamp(windNorthMs, -40.0, 40.0);
        }
    }

    public void SetWindFromMeteorological(double speedMs, double directionFromDeg)
    {
        if (!double.IsFinite(speedMs) || !double.IsFinite(directionFromDeg))
        {
            return;
        }

        double blowRad = (directionFromDeg + 180.0) * (Math.PI / 180.0);
        double spd = Math.Clamp(speedMs, 0.0, 40.0);
        _windEastMs = (float)(Math.Sin(blowRad) * spd);
        _windNorthMs = (float)(Math.Cos(blowRad) * spd);
    }

    public void SetBlastLights(Vector4[] posRad, Vector4[] colEnergy)
    {
        if (_smokeMaterial is null)
        {
            return;
        }

        _smokeMaterial.SetShaderParameter(BlastLightPosRadParam, posRad);
        _smokeMaterial.SetShaderParameter(BlastLightColEnergyParam, colEnergy);
    }

    public void ResetAll()
    {
        _ownedSim.Clear();
        _lastSimTimeSec = double.NaN;
        _fireClockSec = 0.0;
        HideAll();
    }

    public void HideAll()
    {
        VisiblePlumeCount = 0;
        VisiblePuffCount = 0;
        VisibleFireQuadCount = 0;
        ActiveFireLightCount = 0;
        if (_smokeNode is not null && _smokeMm is not null)
        {
            RenderingServer.MultimeshSetVisibleInstances(_smokeMmRid, 0);
            _smokeNode.Visible = false;
        }
        if (_fireNode is not null && _fireMm is not null)
        {
            RenderingServer.MultimeshSetVisibleInstances(_fireMmRid, 0);
            _fireNode.Visible = false;
        }
        for (int i = 0; i < MaxFireLights; i++)
        {
            if (_fireLights[i] is { Visible: true } light)
            {
                light.Visible = false;
                light.LightEnergy = 0.0f;
            }
        }
    }

    /// <summary>
    /// Backward-compatible entry point synchronizing <see cref="StrategicPlumeAnchor"/> snapshots
    /// into the internal developing <see cref="StrategicPlumeSimulation"/> and rendering.
    /// </summary>
    public void UpdatePlumes(ReadOnlySpan<StrategicPlumeAnchor> plumes, double simTimeSec)
    {
        double dt = double.IsNaN(_lastSimTimeSec)
            ? 0.05
            : Math.Clamp(simTimeSec - _lastSimTimeSec, 0.0, 0.25);
        _lastSimTimeSec = simTimeSec;

        _ownedSim.SyncAnchors(plumes, _windEastMs, _windNorthMs);
        StepAndRender(dt, _ownedSim, Vector3.Zero, hasCameraPos: false);
    }

    /// <summary>
    /// Advances <paramref name="sim"/> by <paramref name="dt"/> seconds under the live wind vector
    /// and uploads all developing smoke parcels, raging base fires, and dynamic fire lights in
    /// zero-allocation bulk MultiMesh calls. Call once per rendered frame.
    /// </summary>
    public void StepAndRender(
        double dt,
        StrategicPlumeSimulation sim,
        in Vector3 cameraPos,
        bool hasCameraPos = true)
    {
        double clampedDt = double.IsFinite(dt) ? Math.Clamp(dt, 0.0, 0.25) : 0.0;
        if (clampedDt > 0.0)
        {
            sim.Step(clampedDt, _windEastMs, _windNorthMs);
            _fireClockSec += clampedDt;
        }

        if (sim.ActivePlumeCount == 0)
        {
            HideAll();
            return;
        }

        EnsureResources();
        if (_smokeNode is null || _smokeMm is null || _smokeMaterial is null
            || _fireNode is null || _fireMm is null || _fireMaterial is null)
        {
            return;
        }

        SkyAtmosphereState sky = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        float sunEnRef = SkyAtmosphereModel.MiddayLightEnergy;
        float ambEn = SkyAtmosphereModel.ComputeAmbientLightEnergy(in sky);
        float hdrScale = DetonationFxSystem.ComputeHdrEmissionScale(in sky);
        float nightFactor = CombatLightingModel.ComputeNightFactor(sky.SunElevationDegrees);

        _smokeMaterial.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _smokeMaterial.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(sky.DirectionalLightColor));
        _smokeMaterial.SetShaderParameter(SunEnergyParam, sky.DirectionalLightEnergy);
        _smokeMaterial.SetShaderParameter(SunEnergyRefParam, sunEnRef);
        _smokeMaterial.SetShaderParameter(AmbientEnergyParam, ambEn);
        _smokeMaterial.SetShaderParameter(HdrEmissionScaleParam, hdrScale);
        _smokeMaterial.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(sky.SkyHorizonColor));
        _smokeMaterial.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(sky.SkyTopColor));

        _fireMaterial.SetShaderParameter(FireTimeParam, (float)(_fireClockSec % 1000.0));
        _fireMaterial.SetShaderParameter(NightFactorParam, nightFactor);
        _fireMaterial.SetShaderParameter(WindLeanParam, new Vector2(_windEastMs, _windNorthMs));

        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;

        int puffIdx = 0;
        int fireIdx = 0;
        int renderedPlumes = 0;
        int selectedLights = 0;
        for (int l = 0; l < MaxFireLights; l++)
        {
            _lightScore[l] = 0.0f;
        }

        double maxRangeSq = (double)MaxVisibilityRangeM * MaxVisibilityRangeM;
        double maxFireRangeSq = (double)MaxFireVisibilityRangeM * MaxFireVisibilityRangeM;

        for (int slot = 0; slot < MaxPlumes; slot++)
        {
            ref readonly StrategicPlumeState st = ref sim.GetPlume(slot);
            if (!st.Active)
            {
                continue;
            }

            double camE = hasCameraPos ? (originE + cameraPos.X) : originE;
            double camN = hasCameraPos ? (originN - cameraPos.Z) : originN;
            double de = st.BasePosition.X - camE;
            double dn = st.BasePosition.Y - camN;
            double distSq = de * de + dn * dn;
            if (distSq > maxRangeSq)
            {
                continue;
            }

            ComputeLocalFrame(
                st.BasePosition.X, st.BasePosition.Y, st.BasePosition.Z,
                originE, originN, globeAnchor,
                out Vector3 basePos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            float camDistM = hasCameraPos ? cameraPos.DistanceTo(basePos) : (float)Math.Sqrt(distSq);
            float farFrac = SmoothStep(8_000.0f, 45_000.0f, camDistM);
            float farScaleBoost = 1.0f + 0.34f * farFrac;
            float farOpacityBoost = 1.0f + 0.16f * SmoothStep(6_000.0f, 30_000.0f, camDistM);

            Color rgb = GetPlumeColor(st.Kind);
            float seedBase = (st.Seed & 0xFFFFu) * (1.0f / 65536.0f);
            float fireIntensity = (float)st.FireIntensity01;

            // 1. Emit raging multi-tongue ground/tank inferno quads when burning.
            if (fireIntensity > 0.04f && distSq <= maxFireRangeSq)
            {
                float fireDistFade = 1.0f - SmoothStep(16_000.0f, MaxFireVisibilityRangeM, camDistM);
                float baseR = (float)Math.Clamp(st.FireRadiusM * 0.78, 4.5, 11.5);
                int quadCount = camDistM > 6_000.0f ? 2 : FireQuadsPerPlume;
                float distFlameBoost = 1.0f + 0.30f * SmoothStep(2_500.0f, 14_000.0f, camDistM);
                Color flameTint = GetFlameTint(st.Kind);

                for (int q = 0; q < quadCount && fireIdx < MaxFireQuads; q++)
                {
                    Vector2 off = FireQuadOffsets[q];
                    float qSeed = (seedBase + q * 0.1917f) % 1.0f;
                    float scaleVar = q == 0 ? 1.12f : (0.68f + 0.34f * ((qSeed * 3.7f) % 1.0f));
                    float w = baseR * (0.98f + 0.28f * fireIntensity) * scaleVar * distFlameBoost;
                    float h = baseR * (1.15f + 0.48f * fireIntensity) * scaleVar * distFlameBoost;
                    float pulse = 0.90f + 0.16f * MathF.Sin((float)_fireClockSec * (3.1f + q * 0.7f) + qSeed * 6.283f);
                    Vector3 fPos = basePos
                        + eastAxis * (off.X * baseR * 0.75f)
                        + northAxis * (off.Y * baseR * 0.75f)
                        + upAxis * (h * 0.30f);
                    float stretch = 1.35f + 0.35f * (qSeed % 0.5f);
                    float intensityOut = Math.Clamp(fireIntensity * pulse * fireDistFade * 1.25f, 0.0f, 1.48f);

                    WriteBasisInstance(
                        _fireBuffer,
                        fireIdx++,
                        fPos,
                        eastAxis * w,
                        upAxis * h,
                        northAxis * w,
                        flameTint.R, flameTint.G, flameTint.B, fireDistFade,
                        0.0f, stretch, qSeed, intensityOut);
                }

                // Candidate dynamic fire OmniLight3D within 3 km.
                if (camDistM < 3_200.0f)
                {
                    float flicker = 0.84f + 0.16f * MathF.Sin((float)_fireClockSec * 7.3f + seedBase * 19.0f)
                        + 0.08f * MathF.Sin((float)_fireClockSec * 13.7f + seedBase * 31.0f);
                    float score = (fireIntensity * (1.0f + 0.75f * nightFactor)) / MathF.Max(60.0f, camDistM);
                    float energy = Math.Clamp(fireIntensity * flicker * (5.5f + 8.5f * nightFactor) * hdrScale, 1.0f, 22.0f);
                    float range = Math.Clamp(baseR * 12.0f, 95.0f, 360.0f);
                    InsertTopLight(
                        ref selectedLights,
                        score,
                        basePos + upAxis * (baseR * 1.15f),
                        range,
                        energy,
                        flameTint);
                }
            }

            // 2. Upload all active Lagrangian smoke parcels for this plume.
            ReadOnlySpan<StrategicSmokeParcel> parcels = sim.GetParcels(slot);
            for (int k = 0; k < parcels.Length && puffIdx < MaxTotalPuffs; k++)
            {
                ref readonly StrategicSmokeParcel p = ref parcels[k];
                if (!p.Active)
                {
                    continue;
                }

                float ageFrac = (float)Math.Clamp(p.AgeSec / Math.Max(p.LifetimeSec, 0.5), 0.0, 1.0);
                float fadeIn = SmoothStep(0.0f, 0.65f, (float)p.AgeSec);
                float fadeOut = 1.0f - SmoothStep(0.68f, 1.0f, ageFrac);
                float opacity = (float)p.OpacityScale * fadeIn * fadeOut * farOpacityBoost * 0.94f;
                if (opacity <= 0.01f)
                {
                    continue;
                }

                Vector3 worldPos = basePos
                    + eastAxis * (float)p.OffsetEastM
                    + northAxis * (float)p.OffsetNorthM
                    + upAxis * (float)p.OffsetAltM;

                float diameter = (float)p.CurrentRadiusM * 2.0f * farScaleBoost;
                float underglow = (float)Math.Clamp(p.Heat01, 0.0, 1.4);
                float kindFloat = p.KindByte == 2 && p.AgeSec < 14.0 ? 2.0f : 0.0f;
                float shaderAge = kindFloat > 1.5f
                    ? (float)Math.Clamp(p.AgeSec / 14.0, 0.0, 1.0)
                    : ageFrac;

                WriteSmokePuff(
                    puffIdx++,
                    worldPos,
                    diameter,
                    rgb,
                    underglow,
                    shaderAge,
                    kindFloat,
                    (float)p.Seed01,
                    Math.Clamp(opacity, 0.0f, 1.0f));
            }

            renderedPlumes++;
        }

        VisiblePlumeCount = renderedPlumes;
        VisiblePuffCount = puffIdx;
        VisibleFireQuadCount = fireIdx;
        ActiveFireLightCount = selectedLights;

        CommitBuffer(_smokeMmRid, _smokeNode, _smokeBuffer, puffIdx);
        CommitBuffer(_fireMmRid, _fireNode, _fireBuffer, fireIdx);
        ApplyFireLights(selectedLights);
    }

    private void InsertTopLight(
        ref int selected,
        float score,
        in Vector3 pos,
        float range,
        float energy,
        in Color color)
    {
        int insertAt = selected < MaxFireLights
            ? selected++
            : (score > _lightScore[MaxFireLights - 1] ? MaxFireLights - 1 : -1);
        if (insertAt < 0)
        {
            return;
        }

        while (insertAt > 0 && score > _lightScore[insertAt - 1])
        {
            _lightScore[insertAt] = _lightScore[insertAt - 1];
            _lightPos[insertAt] = _lightPos[insertAt - 1];
            _lightRange[insertAt] = _lightRange[insertAt - 1];
            _lightEnergy[insertAt] = _lightEnergy[insertAt - 1];
            _lightColor[insertAt] = _lightColor[insertAt - 1];
            insertAt--;
        }

        _lightScore[insertAt] = score;
        _lightPos[insertAt] = pos;
        _lightRange[insertAt] = range;
        _lightEnergy[insertAt] = energy;
        _lightColor[insertAt] = color;
    }

    private void ApplyFireLights(int selected)
    {
        for (int i = 0; i < MaxFireLights; i++)
        {
            OmniLight3D? light = _fireLights[i];
            if (light is null) continue;
            if (i < selected)
            {
                light.Position = _lightPos[i];
                light.OmniRange = _lightRange[i];
                light.LightColor = _lightColor[i];
                light.LightEnergy = _lightEnergy[i];
                if (!light.Visible) light.Visible = true;
            }
            else if (light.Visible)
            {
                light.Visible = false;
                light.LightEnergy = 0.0f;
            }
        }
    }

    private static void CommitBuffer(Rid mmRid, MultiMeshInstance3D node, float[] buffer, int count)
    {
        if (count <= 0)
        {
            if (node.Visible)
            {
                RenderingServer.MultimeshSetVisibleInstances(mmRid, 0);
                node.Visible = false;
            }
            return;
        }

        RenderingServer.MultimeshSetBuffer(mmRid, buffer);
        RenderingServer.MultimeshSetVisibleInstances(mmRid, count);
        if (!node.Visible)
        {
            node.Visible = true;
        }
    }

    private void WriteSmokePuff(
        int idx,
        in Vector3 pos,
        float scale,
        in Color rgb,
        float underglow,
        float age,
        float kind,
        float seed,
        float opacity)
    {
        int o = idx * FloatsPerInstance;
        _smokeBuffer[o + 0] = scale; _smokeBuffer[o + 1] = 0.0f;  _smokeBuffer[o + 2] = 0.0f;  _smokeBuffer[o + 3] = pos.X;
        _smokeBuffer[o + 4] = 0.0f;  _smokeBuffer[o + 5] = scale; _smokeBuffer[o + 6] = 0.0f;  _smokeBuffer[o + 7] = pos.Y;
        _smokeBuffer[o + 8] = 0.0f;  _smokeBuffer[o + 9] = 0.0f;  _smokeBuffer[o + 10] = scale; _smokeBuffer[o + 11] = pos.Z;
        _smokeBuffer[o + 12] = rgb.R; _smokeBuffer[o + 13] = rgb.G; _smokeBuffer[o + 14] = rgb.B; _smokeBuffer[o + 15] = underglow;
        _smokeBuffer[o + 16] = age;   _smokeBuffer[o + 17] = kind;  _smokeBuffer[o + 18] = seed;  _smokeBuffer[o + 19] = opacity;
    }

    private static void WriteBasisInstance(
        float[] buffer,
        int idx,
        in Vector3 pos,
        in Vector3 bx,
        in Vector3 by,
        in Vector3 bz,
        float colR,
        float colG,
        float colB,
        float colA,
        float custR,
        float custG,
        float custB,
        float custA)
    {
        int o = idx * FloatsPerInstance;
        buffer[o + 0] = bx.X; buffer[o + 1] = by.X; buffer[o + 2] = bz.X; buffer[o + 3] = pos.X;
        buffer[o + 4] = bx.Y; buffer[o + 5] = by.Y; buffer[o + 6] = bz.Y; buffer[o + 7] = pos.Y;
        buffer[o + 8] = bx.Z; buffer[o + 9] = by.Z; buffer[o + 10] = bz.Z; buffer[o + 11] = pos.Z;
        buffer[o + 12] = colR; buffer[o + 13] = colG; buffer[o + 14] = colB; buffer[o + 15] = colA;
        buffer[o + 16] = custR; buffer[o + 17] = custG; buffer[o + 18] = custB; buffer[o + 19] = custA;
    }

    private void EnsureResources()
    {
        if (_resourcesBuilt)
        {
            return;
        }

        _resourcesBuilt = true;
        var bounds = new Aabb(new Vector3(-75_000f, -4_000f, -75_000f), new Vector3(150_000f, 24_000f, 150_000f));

        _smokeMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/smoke_plume.gdshader"),
            RenderPriority = 2,
        };
        _smokeMaterial.SetShaderParameter(SteadyPlumeParam, true);
        _smokeMaterial.SetShaderParameter(UsePaletteTintParam, true);
        _smokeMaterial.SetShaderParameter(ApplyAerialPerspectiveParam, true);
        _smokeMaterial.SetShaderParameter(FireUnderglowParam, 1.45f);
        _smokeMaterial.SetShaderParameter(DetailLodDistParam, 22_000.0f);

        BindOptionalBakedAtlases(_smokeMaterial);

        var smokeQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _smokeMaterial,
        };
        _smokeMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxTotalPuffs,
            VisibleInstanceCount = 0,
            Mesh = smokeQuad,
            CustomAabb = bounds,
        };
        _smokeMmRid = _smokeMm.GetRid();
        _smokeNode = new MultiMeshInstance3D
        {
            Name = "StrategicPlumes",
            Multimesh = _smokeMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_smokeNode);

        _fireMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 4,
        };
        var fireQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _fireMaterial,
        };
        _fireMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxFireQuads,
            VisibleInstanceCount = 0,
            Mesh = fireQuad,
            CustomAabb = bounds,
        };
        _fireMmRid = _fireMm.GetRid();
        _fireNode = new MultiMeshInstance3D
        {
            Name = "StrategicFires",
            Multimesh = _fireMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_fireNode);

        for (int i = 0; i < MaxFireLights; i++)
        {
            var light = new OmniLight3D
            {
                Name = $"StrategicFireLight{i}",
                LightColor = new Color(1.0f, 0.46f, 0.12f),
                LightEnergy = 0.0f,
                OmniRange = 180.0f,
                OmniAttenuation = 1.55f,
                ShadowEnabled = false,
                Visible = false,
            };
            AddChild(light);
            _fireLights[i] = light;
        }
    }

    private static void BindOptionalBakedAtlases(ShaderMaterial mat)
    {
        if (DisplayServer.GetName() == "headless")
        {
            mat.SetShaderParameter(UseBakedAtlasParam, false);
            return;
        }

        Texture2D? billow = TryLoadOptionalTexture(AtlasBaseDir + "fireball_billow_8x8.png");
        Texture2D? flow = TryLoadOptionalTexture(AtlasBaseDir + "fireball_flow_8x8.png");
        Texture2D? pos6 = TryLoadOptionalTexture(AtlasBaseDir + "plume_6way_pos_8x8.png");
        Texture2D? neg6 = TryLoadOptionalTexture(AtlasBaseDir + "plume_6way_neg_8x8.png");
        bool ok = billow is not null && flow is not null && pos6 is not null && neg6 is not null;
        if (ok)
        {
            mat.SetShaderParameter(FireballBillowAtlasParam, billow!);
            mat.SetShaderParameter(FireballFlowAtlasParam, flow!);
            mat.SetShaderParameter(Plume6WayPosAtlasParam, pos6!);
            mat.SetShaderParameter(Plume6WayNegAtlasParam, neg6!);
        }
        mat.SetShaderParameter(UseBakedAtlasParam, ok);
    }

    private static Texture2D? TryLoadOptionalTexture(string path) =>
        ResourceLoader.Exists(path) ? GD.Load<Texture2D>(path) : null;

    private void ComputeLocalFrame(
        double eastM, double northM, double altM,
        double originE, double originN, GlobeGeodesy.Frame? globeAnchor,
        out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis)
    {
        if (Globe is { } globe && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            pos = SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altM));
            eastAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.East));
            northAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.North));
            upAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.Up));
            return;
        }

        pos = new Vector3((float)(eastM - originE), (float)altM, (float)-(northM - originN));
        eastAxis = Vector3.Right;
        northAxis = Vector3.Forward;
        upAxis = Vector3.Up;
    }

    private static float SmoothStep(float e0, float e1, float x)
    {
        float t = Math.Clamp((x - e0) / MathF.Max(e1 - e0, 1e-5f), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    private static Color GetPlumeColor(HazardPlumeKind kind) => kind switch
    {
        HazardPlumeKind.OilyBlack => new Color(0.055f, 0.054f, 0.060f, 1.0f),
        HazardPlumeKind.WhiteSteam => new Color(0.86f, 0.88f, 0.91f, 1.0f),
        HazardPlumeKind.ChemicalAmber => new Color(0.48f, 0.40f, 0.19f, 1.0f),
        _ => new Color(0.26f, 0.25f, 0.24f, 1.0f),
    };

    private static Color GetFlameTint(HazardPlumeKind kind) => kind switch
    {
        HazardPlumeKind.OilyBlack => new Color(1.0f, 0.62f, 0.18f, 1.0f),
        HazardPlumeKind.ChemicalAmber => new Color(0.95f, 0.78f, 0.26f, 1.0f),
        _ => new Color(1.0f, 0.72f, 0.28f, 1.0f),
    };
}
