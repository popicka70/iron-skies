using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public sealed partial class SpitfireCombatFx
{
    // Supports up to 16 fixed forward muzzle nodes (12-gun Hurricane Mk IIb, 8-gun P-47/Mosquito,
    // 6-port Spitfire C-wing, and future heavy multi-gun batteries) with zero per-frame allocations.
    public const int MaxMuzzleNodes = 16;

    // Muzzle flash local state (attached to aircraft).
    private bool _hasForwardWeapons = true;
    private int _weaponSlotCount;
    private int _muzzleNodeCount = 6;
    private readonly int[] _slotVisualStart = new int[MaxMuzzleNodes];
    private readonly int[] _slotVisualCount = new int[MaxMuzzleNodes];
    private readonly Vector3[] _slotChutePositions = new Vector3[MaxMuzzleNodes];
    private readonly bool[] _slotIsCannon = new bool[MaxMuzzleNodes];
    private readonly bool[] _slotIsHeavyCannon = new bool[MaxMuzzleNodes];
    private readonly float[] _slotSideSign = new float[MaxMuzzleNodes];
    private readonly Vector3[] _muzzlePositions = new Vector3[MaxMuzzleNodes];
    private readonly bool[] _muzzleIsCannon = new bool[MaxMuzzleNodes];
    private readonly bool[] _muzzleIsHeavyCannon = new bool[MaxMuzzleNodes];
    private readonly float[] _muzzleCalibreMm = new float[MaxMuzzleNodes];
    private readonly float[] _muzzleTimer = new float[MaxMuzzleNodes];
    private readonly float[] _muzzleDuration = new float[MaxMuzzleNodes];
    private readonly float[] _muzzlePhase = new float[MaxMuzzleNodes];
    private readonly int[] _lastSlotFired = new int[MaxMuzzleNodes];
    private bool _weaponTrackingInit;

    private MultiMeshInstance3D _muzzleNode = null!;
    private MultiMesh _muzzleMm = null!;

    private static Vector3 BodyToGodot(Vec3 body) => new((float)body.Y, (float)-body.Z, (float)-body.X);

    private void InitMuzzlesFromWeapons(WeaponSystem weapons)
    {
        int slotCount = Math.Min(weapons.SlotCount, MaxMuzzleNodes);
        _weaponSlotCount = slotCount;
        _hasForwardWeapons = slotCount > 0;

        int nodeCursor = 0;
        for (int s = 0; s < slotCount; s++)
        {
            WeaponDefinition w = weapons.SlotDefinition(s);
            bool isCannon = double.IsFinite(w.ProjectileMassKg)
                && w.ProjectileMassKg >= FleetCombatFxModel.CannonProjectileMassThresholdKg;
            bool isHeavy = double.IsFinite(w.ProjectileMassKg)
                && w.ProjectileMassKg >= FleetCombatFxModel.HeavyCannonProjectileMassThresholdKg;
            float calibreMm = CombatLightingModel.InferCalibreMm(w.ProjectileMassKg);

            Vector3 primaryGodot = BodyToGodot(w.MuzzleOffsetBody);
            _slotIsCannon[s] = isCannon;
            _slotIsHeavyCannon[s] = isHeavy;
            _slotSideSign[s] = primaryGodot.X < 0.0f ? -1.0f : 1.0f;
            _slotChutePositions[s] = w.ChuteOffsetBody is { } chute
                ? BodyToGodot(chute)
                : ToVec3(FleetCombatFxModel.ComputeEjectionChuteGodot(ToVec3F(primaryGodot)));

            _slotVisualStart[s] = nodeCursor;
            int added = 0;
            if (w.VisualMuzzlesBody is { Length: > 0 } visMuzzles)
            {
                for (int v = 0; v < visMuzzles.Length && nodeCursor < MaxMuzzleNodes; v++)
                {
                    _muzzlePositions[nodeCursor] = BodyToGodot(visMuzzles[v]);
                    _muzzleIsCannon[nodeCursor] = isCannon;
                    _muzzleIsHeavyCannon[nodeCursor] = isHeavy;
                    _muzzleCalibreMm[nodeCursor] = calibreMm;
                    nodeCursor++;
                    added++;
                }
            }
            else if (nodeCursor < MaxMuzzleNodes)
            {
                _muzzlePositions[nodeCursor] = primaryGodot;
                _muzzleIsCannon[nodeCursor] = isCannon;
                _muzzleIsHeavyCannon[nodeCursor] = isHeavy;
                _muzzleCalibreMm[nodeCursor] = calibreMm;
                nodeCursor++;
                added = 1;
            }

            _slotVisualCount[s] = added;
        }

        _muzzleNodeCount = nodeCursor;
    }

    private void BuildMuzzleFlashes()
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_muzzle_flash.gdshader");
        var mat = new ShaderMaterial
        {
            Shader = shader,
            RenderPriority = 3,
        };
        _muzzleMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxMuzzleNodes,
            VisibleInstanceCount = 0,
            Mesh = BuildMuzzleFlashUnitMesh(),
        };
        _muzzleNode = new MultiMeshInstance3D
        {
            Name = "SpitfireMuzzleFlashes",
            Multimesh = _muzzleMm,
            MaterialOverride = mat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = new Aabb(new Vector3(-12f, -4f, -10f), new Vector3(24f, 8f, 20f)),
            Visible = false,
        };
        AddChild(_muzzleNode);
    }

    private static ArrayMesh BuildMuzzleFlashUnitMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        Color plumeCol = new(0.0f, 0.0f, 0.0f, 1.0f);
        for (int p = 0; p < 2; p++)
        {
            float ang = p == 0 ? 0.35f : 0.35f + Mathf.Pi * 0.5f;
            Vector3 w = new(Mathf.Cos(ang) * 0.38f, Mathf.Sin(ang) * 0.38f, 0.0f);
            Vector3 n = new(-Mathf.Sin(ang), Mathf.Cos(ang), 0.0f);
            EmitQuad(st, -w, w, new Vector3(w.X, w.Y, -1.0f), new Vector3(-w.X, -w.Y, -1.0f), n, plumeCol);
        }

        Color starCol = new(1.0f, 0.0f, 0.0f, 1.0f);
        const float sr = 0.44f;
        const float sz = -0.10f;
        EmitQuad(
            st,
            new Vector3(-sr, -sr, sz),
            new Vector3(sr, -sr, sz),
            new Vector3(sr, sr, sz),
            new Vector3(-sr, sr, sz),
            Vector3.Forward,
            starCol);

        return st.Commit();
    }

    // -----------------------------------------------------------------------
    // 1. Guns: muzzle flashes, spent brass cases & steel links, cordite gun smoke
    // -----------------------------------------------------------------------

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
            bool isCannon = _slotIsCannon[s];
            bool isHeavy = _slotIsHeavyCannon[s];
            Vector3 chuteLocal = _slotChutePositions[s];
            float sideSign = _slotSideSign[s];

            // Trigger muzzle flash on the fired barrel (slightly longer decay for daylight visibility).
            float dur = isHeavy ? 0.078f : isCannon ? 0.068f : 0.050f;
            _muzzleTimer[visualIdx] = dur;
            _muzzleDuration[visualIdx] = dur;
            _muzzlePhase[visualIdx] = NextFloat();

            // Subtle pale cordite gun-muzzle smoke wisp.
            Vector3 muzzleWorld = aircraftXform * _muzzlePositions[visualIdx];
            Vector3 smokeVel = aircraftVelWorld * 0.84f
                + airBasis * new Vector3((NextFloat() - 0.5f) * 1.2f, (NextFloat() - 0.5f) * 0.8f, 2.5f);
            SpawnPlume(
                muzzleWorld,
                smokeVel,
                lifetime: isHeavy ? 0.48f : isCannon ? 0.42f : 0.28f,
                startScale: isHeavy ? 0.36f : isCannon ? 0.28f : 0.16f,
                endScale: isHeavy ? 1.25f : isCannon ? 0.95f : 0.52f,
                kind: 2.0f,
                opacity: isCannon ? 0.65f : 0.40f);

            // Spent brass cartridge cases & disintegrating steel belt links from ejection chutes.
            Vector3 chuteWorld = aircraftXform * chuteLocal;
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

                if (isCannon || ((firedNow + c) & 1) == 0)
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

        int activeFlashes = 0;
        float peakFlash = 0.0f;
        float peakCalibre = 7.7f;
        float weightSum = 0.0f;
        Vector3 centroidAccum = Vector3.Zero;
        for (int i = 0; i < _muzzleNodeCount; i++)
        {
            if (_muzzleTimer[i] <= 0.0f) continue;
            _muzzleTimer[i] = MathF.Max(0.0f, _muzzleTimer[i] - dt);
            if (_muzzleTimer[i] <= 0.0f) continue;

            bool isCannon = _muzzleIsCannon[i];
            bool isHeavy = _muzzleIsHeavyCannon[i];
            float norm = _muzzleTimer[i] / MathF.Max(0.01f, _muzzleDuration[i]);
            float intensity = MathF.Pow(norm, 0.45f);
            float heavyMul = isHeavy ? 1.22f : 1.0f;
            float len = (isCannon ? (1.15f + 0.42f * norm) : (0.68f + 0.25f * norm)) * heavyMul;
            float rad = (isCannon ? (0.95f + 0.30f * norm) : (0.56f + 0.18f * norm)) * heavyMul;

            Basis rot = Basis.FromEuler(new Vector3(0.0f, 0.0f, _muzzlePhase[i] * Mathf.Tau));
            Basis scale = Basis.FromScale(new Vector3(rad, rad, len));
            _muzzleMm.SetInstanceTransform(activeFlashes, new Transform3D(rot * scale, _muzzlePositions[i]));
            _muzzleMm.SetInstanceCustomData(activeFlashes, new Color(intensity, isCannon ? 0.0f : 1.0f, _muzzlePhase[i], 1.0f));
            activeFlashes++;

            float calibreMm = _muzzleCalibreMm[i] > 0.0f
                ? _muzzleCalibreMm[i]
                : (isHeavy ? 30.0f : isCannon ? 20.0f : 12.7f);
            float weight = intensity * (calibreMm * 0.05f);
            centroidAccum += _muzzlePositions[i] * weight;
            weightSum += weight;
            if (intensity > peakFlash) peakFlash = intensity;
            if (calibreMm > peakCalibre) peakCalibre = calibreMm;
        }

        if (activeFlashes > 0 && weightSum > 1e-4f)
        {
            _lastMuzzleFlashIntensity = MathF.Min(1.0f, peakFlash + 0.08f * (activeFlashes - 1));
            _lastMuzzlePeakCalibreMm = peakCalibre;
            Vector3 c = centroidAccum / weightSum;
            float liftY = MathF.Max(c.Y + 0.55f, 0.52f);
            _lastMuzzleCentroidLocal = new Vector3(c.X * 0.65f, liftY, c.Z + 0.35f);
        }
        else
        {
            _lastMuzzleFlashIntensity = 0.0f;
        }

        ActiveMuzzleFlashes = activeFlashes;
        if (activeFlashes > 0 || _muzzleNode.Visible)
        {
            _muzzleMm.VisibleInstanceCount = activeFlashes;
            _muzzleNode.Visible = activeFlashes > 0;
        }
    }
}
