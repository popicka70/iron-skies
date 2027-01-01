using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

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
    private readonly float[] _muzzleDuration = new float[MaxMuzzleNodes];
    private readonly float[] _muzzlePhase = new float[MaxMuzzleNodes];
    private readonly int[] _lastSlotFired = new int[MaxMuzzleNodes];
    private bool _weaponTrackingInit;

    private MultiMeshInstance3D _muzzleNode = null!;
    private MultiMesh _muzzleMm = null!;
    private Rid _muzzleMmRid;
    private readonly float[] _muzzleBuffer = new float[MaxMuzzleNodes * MultiMeshBulkUpload.StrideTransformCustom];
    private int _lastMuzzleVisible;

    // Cached RIDs and flat upload buffers for all SpitfireCombatFx MultiMeshes (zero GPU readbacks).
    private Rid _casesMmRid;
    private readonly float[] _casesBuffer = new float[MaxCases * MultiMeshBulkUpload.StrideTransformColor];
    private int _lastCasesVisible;
    private Rid _plumesMmRid;
    private readonly float[] _plumesBuffer = new float[MaxPlumes * MultiMeshBulkUpload.StrideTransformCustom];
    private int _lastPlumesVisible;
    private Rid _sparksMmRid;
    private readonly float[] _sparksBuffer = new float[MaxSparks * MultiMeshBulkUpload.StrideTransform];
    private int _lastSparksVisible;
    private Rid _ribbonMmRid;
    private float[] _ribbonBuffer = Array.Empty<float>();
    private int _lastRibbonVisible;
    private Rid _propVapourMmRid;
    private float[]? _propVapourBuffer;
    private int _lastPropVapourVisible;

    private void ResetBulkUploadNodes()
    {
        if (_muzzleNode is not null) MultiMeshBulkUpload.Commit(_muzzleMmRid, _muzzleNode, _muzzleBuffer, 0, ref _lastMuzzleVisible);
        if (_casesNode is not null) MultiMeshBulkUpload.Commit(_casesMmRid, _casesNode, _casesBuffer, 0, ref _lastCasesVisible);
        if (_plumesNode is not null) MultiMeshBulkUpload.Commit(_plumesMmRid, _plumesNode, _plumesBuffer, 0, ref _lastPlumesVisible);
        if (_sparksNode is not null) MultiMeshBulkUpload.Commit(_sparksMmRid, _sparksNode, _sparksBuffer, 0, ref _lastSparksVisible);
        if (_ribbonNode is not null) MultiMeshBulkUpload.Commit(_ribbonMmRid, _ribbonNode, _ribbonBuffer, 0, ref _lastRibbonVisible);
        if (_propVapourNode is not null && _propVapourBuffer is not null) MultiMeshBulkUpload.Commit(_propVapourMmRid, _propVapourNode, _propVapourBuffer, 0, ref _lastPropVapourVisible);
    }

    private static Vector3 BodyToGodot(Vec3 body) => new((float)body.Y, (float)-body.Z, (float)-body.X);

    private void InitMuzzlesFromWeapons(WeaponSystem weapons)
    {
        int slotCount = Math.Min(weapons.SlotCount, MaxMuzzleNodes);
        _weaponSlotCount = slotCount;
        _hasForwardWeapons = slotCount > 0;

        int nodeCursor = 0;
        for (int s = 0; s < slotCount; s++)
        {
            RegisterWeaponSlotMuzzles(s, weapons.SlotDefinition(s), ref nodeCursor);
        }

        _muzzleNodeCount = nodeCursor;
    }

    private void RegisterWeaponSlotMuzzles(int slotIndex, WeaponDefinition w, ref int nodeCursor)
    {
        bool isCannon = double.IsFinite(w.ProjectileMassKg)
            && w.ProjectileMassKg >= FleetCombatFxModel.CannonProjectileMassThresholdKg;
        bool isHeavy = double.IsFinite(w.ProjectileMassKg)
            && w.ProjectileMassKg >= FleetCombatFxModel.HeavyCannonProjectileMassThresholdKg;
        float calibreMm = MuzzleFlashVisualModel.InferCaliberMm(w);
        MuzzleMountArchetype archetype = MuzzleFlashVisualModel.DeriveArchetype(w, _isJet);

        Vector3 primaryGodot = BodyToGodot(w.MuzzleOffsetBody);
        _slotIsCannon[slotIndex] = isCannon;
        _slotIsHeavyCannon[slotIndex] = isHeavy;
        _slotSideSign[slotIndex] = primaryGodot.X < 0.0f ? -1.0f : 1.0f;
        _slotChutePositions[slotIndex] = w.ChuteOffsetBody is { } chute
            ? BodyToGodot(chute)
            : ToVec3(FleetCombatFxModel.ComputeEjectionChuteGodot(ToVec3F(primaryGodot)));

        _slotVisualStart[slotIndex] = nodeCursor;
        int added = 0;
        if (w.VisualMuzzlesBody is { Length: > 0 } visMuzzles)
        {
            for (int v = 0; v < visMuzzles.Length && nodeCursor < MaxMuzzleNodes; v++)
            {
                _muzzlePositions[nodeCursor] = BodyToGodot(visMuzzles[v]);
                _muzzleIsCannon[nodeCursor] = isCannon;
                _muzzleIsHeavyCannon[nodeCursor] = isHeavy;
                _muzzleCalibreMm[nodeCursor] = calibreMm;
                _muzzleArchetype[nodeCursor] = archetype;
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
            _muzzleArchetype[nodeCursor] = archetype;
            nodeCursor++;
            added = 1;
        }

        _slotVisualCount[slotIndex] = added;
    }

    private void BuildMuzzleFlashes()
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_muzzle_flash.gdshader");
        _muzzleMat = new ShaderMaterial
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
        _muzzleMmRid = _muzzleMm.GetRid();
        _muzzleNode = new MultiMeshInstance3D
        {
            Name = "SpitfireMuzzleFlashes",
            Multimesh = _muzzleMm,
            MaterialOverride = _muzzleMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = new Aabb(new Vector3(-12f, -4f, -10f), new Vector3(24f, 8f, 20f)),
            Visible = false,
        };
        AddChild(_muzzleNode);
    }

    internal static ArrayMesh BuildMuzzleFlashUnitMesh()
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
        const float sz = -0.06f;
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
}
