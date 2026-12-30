using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Render descriptor for one strategic facility component (Spec 0066 / ADR-0037).</summary>
public readonly record struct StrategicComponentRenderItem(
    string ShapeKind,
    StrategicComponentStage Stage,
    double EastM,
    double NorthM,
    double AltitudeM,
    double RadiusM,
    double HeightM,
    double HeadingRad = 0.0);

/// <summary>
/// Project-original procedural facility and ruin kit (ADR-0015): intact and breached/ruptured
/// cylindrical storage tanks, fractionating cracking towers, sawtooth factory halls, earth-bermed
/// magazines, and reinforced concrete bunkers/U-boat pens rendered via pooled
/// <see cref="MultiMeshInstance3D"/> batches anchored to <see cref="RenderOrigin"/>.
/// </summary>
public sealed partial class StrategicFacilityKit : Node3D
{
    public const int MaxComponentsPerBatch = 256;
    private const int FloatsPerInstance = 20; // 3x4 transform + RGBA color + RGBA custom
    private const int MaxTrackedComponents = 512;
    private const int MaxBlastEpicenters = 8;

    private struct ComponentAnimState
    {
        public ulong Key;
        public StrategicComponentStage LastStage;
        public bool BleveTriggered;
        public float Azimuth01;
        public float Seed01;
    }

    private struct BlastRecord
    {
        public double EastM;
        public double NorthM;
        public double EquivalentTntKg;
        public bool IsBleve;
        public bool Valid;
    }

    private readonly ComponentAnimState[] _componentStates = new ComponentAnimState[MaxTrackedComponents];
    private int _componentStateCount;
    private bool _hasSyncedComponents;
    private readonly BlastRecord[] _recentBlasts = new BlastRecord[MaxBlastEpicenters];
    private int _blastCursor;

    private readonly float[] _tankIntactBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _tankRuinBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _towerIntactBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _towerRuinBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _hallIntactBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _hallRuinBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _bunkerIntactBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _bunkerRuinBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _magazineIntactBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];
    private readonly float[] _magazineRuinBuf = new float[MaxComponentsPerBatch * FloatsPerInstance];

    private ShaderMaterial? _material;
    private MultiMeshInstance3D? _tankIntactNode;
    private MultiMeshInstance3D? _tankRuinNode;
    private MultiMeshInstance3D? _towerIntactNode;
    private MultiMeshInstance3D? _towerRuinNode;
    private MultiMeshInstance3D? _hallIntactNode;
    private MultiMeshInstance3D? _hallRuinNode;
    private MultiMeshInstance3D? _bunkerIntactNode;
    private MultiMeshInstance3D? _bunkerRuinNode;
    private MultiMeshInstance3D? _magazineIntactNode;
    private MultiMeshInstance3D? _magazineRuinNode;

    private RenderOrigin? _origin;
    internal GlobeRender? Globe { get; set; }
    public EntityDestructionFx? DestructionFx { get; set; }

    public int VisibleComponentCount { get; private set; }

    /// <summary>Records a nearby bomb epicenter for directional facility collapse trajectories.</summary>
    public void NotifyBlastEpicenter(double eastM, double northM, double equivalentTntKg = 250.0)
    {
        _recentBlasts[_blastCursor] = new BlastRecord
        {
            EastM = eastM,
            NorthM = northM,
            EquivalentTntKg = equivalentTntKg,
            IsBleve = false,
            Valid = true,
        };
        _blastCursor = (_blastCursor + 1) % MaxBlastEpicenters;
    }

    /// <summary>
    /// Feeds a <see cref="StrategicCascadeKind"/> event (such as <c>BleveFireball</c> or
    /// <c>StructuralCollapse</c>) to synchronize oil-tank lid launch and facility rupture.
    /// </summary>
    public void NotifyStrategicCascade(
        StrategicCascadeKind kind, double eastM, double northM, double altM, double equivalentTntKg)
    {
        _recentBlasts[_blastCursor] = new BlastRecord
        {
            EastM = eastM,
            NorthM = northM,
            EquivalentTntKg = Math.Max(150.0, equivalentTntKg),
            IsBleve = kind == StrategicCascadeKind.BleveFireball,
            Valid = true,
        };
        _blastCursor = (_blastCursor + 1) % MaxBlastEpicenters;

        if (kind == StrategicCascadeKind.BleveFireball)
        {
            DestructionFx?.SpawnStrategicFacilityCollapse(
                "storage_tank", StrategicComponentStage.CatastrophicDestroyed,
                eastM, northM, altM, 11.0, 12.0, 0.0, eastM, northM, equivalentTntKg,
                (ulong)Math.Abs(Math.Round(eastM)) * 0x9E37UL ^ (ulong)Math.Abs(Math.Round(northM)));
        }
    }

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

    public void UpdateComponents(ReadOnlySpan<StrategicComponentRenderItem> items)
    {
        if (items.IsEmpty)
        {
            VisibleComponentCount = 0;
            HideAll();
            return;
        }

        EnsureResources();
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;

        int ti = 0, tr = 0, twi = 0, twr = 0, hi = 0, hr = 0, bi = 0, br = 0, mi = 0, mr = 0;

        for (int i = 0; i < items.Length; i++)
        {
            ref readonly StrategicComponentRenderItem item = ref items[i];
            if (string.Equals(item.ShapeKind, "landmark_zone", StringComparison.Ordinal))
            {
                // Authored landmark GLB (e.g. Ploiești Astra Română / Concordia Vega) supplies the 3D shell;
                // still track stage transitions so BLEVE/collapse FX trigger on destruction.
                ulong lKey = ComputeComponentKey(in item);
                ref ComponentAnimState lState = ref GetOrCreateComponentState(lKey, in item);
                bool lBleve = HasMatchingBleve(item.EastM, item.NorthM, item.RadiusM);
                if (lBleve) lState.BleveTriggered = true;
                bool lRuined = item.Stage is StrategicComponentStage.CookOffPending
                    or StrategicComponentStage.CatastrophicDestroyed || lState.BleveTriggered;
                bool lWasRuined = lState.LastStage is StrategicComponentStage.CookOffPending
                    or StrategicComponentStage.CatastrophicDestroyed;
                if (_hasSyncedComponents && !lWasRuined && lRuined && !lBleve)
                {
                    FindNearestBlast(item.EastM, item.NorthM, lKey, out double blastE, out double blastN, out double tntKg);
                    DestructionFx?.SpawnStrategicFacilityCollapse(
                        "storage_tank", item.Stage,
                        item.EastM, item.NorthM, item.AltitudeM, item.RadiusM, item.HeightM, item.HeadingRad,
                        blastE, blastN, tntKg, lKey);
                }
                lState.LastStage = item.Stage;
                continue;
            }
            ComputeLocalFrame(
                item.EastM, item.NorthM, item.AltitudeM,
                originE, originN, globeAnchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            // Fix premature ruin swap bug: keep intact (progressively scorched) facility meshes through
            // Breached and BurningOrVenting (20-90 s before BLEVE); only swap to ruptured meshes on
            // CookOffPending, CatastrophicDestroyed, or an explicit BleveFireball cascade.
            ulong compKey = ComputeComponentKey(in item);
            ref ComponentAnimState cState = ref GetOrCreateComponentState(compKey, in item);
            bool bleveMatch = HasMatchingBleve(item.EastM, item.NorthM, item.RadiusM);
            if (bleveMatch)
            {
                cState.BleveTriggered = true;
            }

            bool ruined = item.Stage is StrategicComponentStage.CookOffPending
                or StrategicComponentStage.CatastrophicDestroyed
                || cState.BleveTriggered;

            bool wasRuined = cState.LastStage is StrategicComponentStage.CookOffPending
                or StrategicComponentStage.CatastrophicDestroyed;
            if (_hasSyncedComponents && !wasRuined && ruined && !bleveMatch)
            {
                FindNearestBlast(item.EastM, item.NorthM, compKey, out double blastE, out double blastN, out double tntKg);
                DestructionFx?.SpawnStrategicFacilityCollapse(
                    item.ShapeKind, item.Stage,
                    item.EastM, item.NorthM, item.AltitudeM, item.RadiusM, item.HeightM, item.HeadingRad,
                    blastE, blastN, tntKg, compKey);
            }
            cState.LastStage = item.Stage;

            float r = (float)Math.Max(2.0, item.RadiusM);
            float h = (float)Math.Max(2.0, item.HeightM);
            float yaw = (float)item.HeadingRad;

            Vector3 fwd = (eastAxis * MathF.Sin(yaw) + northAxis * MathF.Cos(yaw)).Normalized();
            Vector3 right = fwd.Cross(upAxis).Normalized();
            var basis = new Basis(right * r, upAxis * h, -fwd * r);

            Color col = ruined
                ? new Color(0.22f, 0.20f, 0.19f, 0.80f)
                : item.Stage switch
                {
                    StrategicComponentStage.BurningOrVenting => new Color(0.38f, 0.35f, 0.32f, 0.88f),
                    StrategicComponentStage.Breached => new Color(0.46f, 0.44f, 0.41f, 0.92f),
                    _ => new Color(0.56f, 0.56f, 0.54f, 1.0f),
                };

            Color custom = ruined
                ? new Color(0.85f, 0.94f, cState.Azimuth01, cState.Seed01)
                : item.Stage switch
                {
                    StrategicComponentStage.BurningOrVenting => new Color(0.24f, 0.72f, cState.Azimuth01, cState.Seed01),
                    StrategicComponentStage.Breached => new Color(0.10f, 0.36f, cState.Azimuth01, cState.Seed01),
                    _ => new Color(0.0f, 0.0f, 0.0f, 0.0f),
                };

            switch (item.ShapeKind)
            {
                case "storage_tank":
                    if (ruined && tr < MaxComponentsPerBatch) WriteInstance(_tankRuinBuf, tr++, basis, pos, col, custom);
                    else if (!ruined && ti < MaxComponentsPerBatch) WriteInstance(_tankIntactBuf, ti++, basis, pos, col, custom);
                    break;
                case "cracking_tower":
                    if (ruined && twr < MaxComponentsPerBatch) WriteInstance(_towerRuinBuf, twr++, basis, pos, col, custom);
                    else if (!ruined && twi < MaxComponentsPerBatch) WriteInstance(_towerIntactBuf, twi++, basis, pos, col, custom);
                    break;
                case "bunker":
                    if (ruined && br < MaxComponentsPerBatch) WriteInstance(_bunkerRuinBuf, br++, basis, pos, col, custom);
                    else if (!ruined && bi < MaxComponentsPerBatch) WriteInstance(_bunkerIntactBuf, bi++, basis, pos, col, custom);
                    break;
                case "magazine":
                    if (ruined && mr < MaxComponentsPerBatch) WriteInstance(_magazineRuinBuf, mr++, basis, pos, col, custom);
                    else if (!ruined && mi < MaxComponentsPerBatch) WriteInstance(_magazineIntactBuf, mi++, basis, pos, col, custom);
                    break;
                default:
                    if (ruined && hr < MaxComponentsPerBatch) WriteInstance(_hallRuinBuf, hr++, basis, pos, col, custom);
                    else if (!ruined && hi < MaxComponentsPerBatch) WriteInstance(_hallIntactBuf, hi++, basis, pos, col, custom);
                    break;
            }
        }

        _hasSyncedComponents = true;

        UploadBatch(_tankIntactNode, _tankIntactBuf, ti);
        UploadBatch(_tankRuinNode, _tankRuinBuf, tr);
        UploadBatch(_towerIntactNode, _towerIntactBuf, twi);
        UploadBatch(_towerRuinNode, _towerRuinBuf, twr);
        UploadBatch(_hallIntactNode, _hallIntactBuf, hi);
        UploadBatch(_hallRuinNode, _hallRuinBuf, hr);
        UploadBatch(_bunkerIntactNode, _bunkerIntactBuf, bi);
        UploadBatch(_bunkerRuinNode, _bunkerRuinBuf, br);
        UploadBatch(_magazineIntactNode, _magazineIntactBuf, mi);
        UploadBatch(_magazineRuinNode, _magazineRuinBuf, mr);
        VisibleComponentCount = ti + tr + twi + twr + hi + hr + bi + br + mi + mr;
    }

    public void HideAll()
    {
        UploadBatch(_tankIntactNode, _tankIntactBuf, 0);
        UploadBatch(_tankRuinNode, _tankRuinBuf, 0);
        UploadBatch(_towerIntactNode, _towerIntactBuf, 0);
        UploadBatch(_towerRuinNode, _towerRuinBuf, 0);
        UploadBatch(_hallIntactNode, _hallIntactBuf, 0);
        UploadBatch(_hallRuinNode, _hallRuinBuf, 0);
        UploadBatch(_bunkerIntactNode, _bunkerIntactBuf, 0);
        UploadBatch(_bunkerRuinNode, _bunkerRuinBuf, 0);
        UploadBatch(_magazineIntactNode, _magazineIntactBuf, 0);
        UploadBatch(_magazineRuinNode, _magazineRuinBuf, 0);
    }

    private void EnsureResources()
    {
        if (_material is not null)
        {
            return;
        }

        _material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/airfield_prop.gdshader"),
        };

        var bounds = new Aabb(new Vector3(-65_000f, -3_000f, -65_000f), new Vector3(130_000f, 16_000f, 130_000f));
        _tankIntactNode = CreateBatch("TanksIntact", BuildStorageTankMesh(_material, ruptured: false), bounds);
        _tankRuinNode = CreateBatch("TanksRuptured", BuildStorageTankMesh(_material, ruptured: true), bounds);
        _towerIntactNode = CreateBatch("CrackingTowersIntact", BuildCrackingTowerMesh(_material, ruptured: false), bounds);
        _towerRuinNode = CreateBatch("CrackingTowersRuptured", BuildCrackingTowerMesh(_material, ruptured: true), bounds);
        _hallIntactNode = CreateBatch("SawtoothHallsIntact", BuildSawtoothHallMesh(_material, ruptured: false), bounds);
        _hallRuinNode = CreateBatch("SawtoothHallsRuptured", BuildSawtoothHallMesh(_material, ruptured: true), bounds);
        _bunkerIntactNode = CreateBatch("BunkersIntact", BuildBunkerMesh(_material, ruptured: false), bounds);
        _bunkerRuinNode = CreateBatch("BunkersSpalled", BuildBunkerMesh(_material, ruptured: true), bounds);
        _magazineIntactNode = CreateBatch("MagazinesIntact", BuildMagazineMesh(_material, ruptured: false), bounds);
        _magazineRuinNode = CreateBatch("MagazinesRuined", BuildMagazineMesh(_material, ruptured: true), bounds);
    }

    private MultiMeshInstance3D CreateBatch(string name, ArrayMesh mesh, Aabb bounds)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxComponentsPerBatch,
            VisibleInstanceCount = 0,
            Mesh = mesh,
            CustomAabb = bounds,
        };
        var node = new MultiMeshInstance3D
        {
            Name = name,
            Multimesh = mm,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(node);
        return node;
    }

    private static void UploadBatch(MultiMeshInstance3D? node, float[] buf, int count)
    {
        if (node?.Multimesh is not { } mm)
        {
            return;
        }

        mm.VisibleInstanceCount = count;
        node.Visible = count > 0;
        if (count > 0)
        {
            mm.Buffer = buf;
        }
    }

    private static void WriteInstance(float[] buf, int idx, in Basis basis, in Vector3 pos, in Color col, in Color custom)
    {
        int o = idx * FloatsPerInstance;
        buf[o + 0] = basis.X.X; buf[o + 1] = basis.Y.X; buf[o + 2] = basis.Z.X; buf[o + 3] = pos.X;
        buf[o + 4] = basis.X.Y; buf[o + 5] = basis.Y.Y; buf[o + 6] = basis.Z.Y; buf[o + 7] = pos.Y;
        buf[o + 8] = basis.X.Z; buf[o + 9] = basis.Y.Z; buf[o + 10] = basis.Z.Z; buf[o + 11] = pos.Z;
        buf[o + 12] = col.R; buf[o + 13] = col.G; buf[o + 14] = col.B; buf[o + 15] = col.A;
        buf[o + 16] = custom.R; buf[o + 17] = custom.G; buf[o + 18] = custom.B; buf[o + 19] = custom.A;
    }

    private static ulong ComputeComponentKey(in StrategicComponentRenderItem item)
    {
        long qe = (long)Math.Round(item.EastM * 0.5);
        long qn = (long)Math.Round(item.NorthM * 0.5);
        ulong sh = item.ShapeKind is { Length: > 0 } ? (ulong)item.ShapeKind[0] : 0UL;
        ulong h = ((ulong)qe * 0x9E37_79B9_7F4A_7C15UL) ^ ((ulong)qn * 0xBF58_476D_1CE4_E5B9UL) ^ (sh * 0x94D0_49BB_1331_11EBUL);
        return h == 0 ? 1UL : h;
    }

    private ref ComponentAnimState GetOrCreateComponentState(ulong key, in StrategicComponentRenderItem item)
    {
        for (int i = 0; i < _componentStateCount; i++)
        {
            if (_componentStates[i].Key == key) return ref _componentStates[i];
        }

        int slot = _componentStateCount < MaxTrackedComponents ? _componentStateCount++ : (int)(key % MaxTrackedComponents);
        float seed01 = ((key ^ (key >> 29)) & 0xFFFFUL) * (1.0f / 65536.0f);
        _componentStates[slot] = new ComponentAnimState
        {
            Key = key,
            LastStage = item.Stage,
            Azimuth01 = seed01,
            Seed01 = seed01,
        };
        return ref _componentStates[slot];
    }

    private bool HasMatchingBleve(double eastM, double northM, double radiusM)
    {
        double thr = Math.Max(14.0, radiusM * 1.4);
        double thrSq = thr * thr;
        for (int i = 0; i < MaxBlastEpicenters; i++)
        {
            if (!_recentBlasts[i].Valid || !_recentBlasts[i].IsBleve) continue;
            double de = _recentBlasts[i].EastM - eastM;
            double dn = _recentBlasts[i].NorthM - northM;
            if (de * de + dn * dn <= thrSq) return true;
        }
        return false;
    }

    private void FindNearestBlast(double eastM, double northM, ulong seed, out double blastE, out double blastN, out double tntKg)
    {
        double bestD2 = 300.0 * 300.0;
        int bestIdx = -1;
        for (int i = 0; i < MaxBlastEpicenters; i++)
        {
            if (!_recentBlasts[i].Valid) continue;
            double de = _recentBlasts[i].EastM - eastM;
            double dn = _recentBlasts[i].NorthM - northM;
            double d2 = de * de + dn * dn;
            if (d2 < bestD2) { bestD2 = d2; bestIdx = i; }
        }
        if (bestIdx >= 0)
        {
            blastE = _recentBlasts[bestIdx].EastM;
            blastN = _recentBlasts[bestIdx].NorthM;
            tntKg = _recentBlasts[bestIdx].EquivalentTntKg;
            return;
        }
        float ang = (seed & 0xFFFFUL) * (MathF.Tau / 65536.0f);
        blastE = eastM - MathF.Cos(ang) * 18.0;
        blastN = northM - MathF.Sin(ang) * 18.0;
        tntKg = 250.0;
    }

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

    public static ArrayMesh BuildStorageTankMesh(Material mat, bool ruptured)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        int segs = 16;
        float topY = ruptured ? 0.58f : 0.92f;
        Color col = ruptured ? new Color(0.22f, 0.19f, 0.17f, 0.65f) : new Color(0.68f, 0.69f, 0.67f, 0.95f);
        for (int i = 0; i < segs; i++)
        {
            float a0 = i * MathF.PI * 2.0f / segs;
            float a1 = (i + 1) * MathF.PI * 2.0f / segs;
            float r0 = ruptured ? (0.82f + 0.16f * MathF.Sin(i * 2.7f)) : 1.0f;
            float r1 = ruptured ? (0.82f + 0.16f * MathF.Sin((i + 1) * 2.7f)) : 1.0f;
            float h0 = ruptured ? topY * (0.65f + 0.35f * MathF.Cos(i * 1.9f)) : topY;
            float h1 = ruptured ? topY * (0.65f + 0.35f * MathF.Cos((i + 1) * 1.9f)) : topY;
            Vector3 b0 = new(MathF.Cos(a0) * r0, 0, MathF.Sin(a0) * r0);
            Vector3 b1 = new(MathF.Cos(a1) * r1, 0, MathF.Sin(a1) * r1);
            Vector3 t0 = new(MathF.Cos(a0) * r0, h0, MathF.Sin(a0) * r0);
            Vector3 t1 = new(MathF.Cos(a1) * r1, h1, MathF.Sin(a1) * r1);
            Vector3 apex = new(0, ruptured ? 0.18f : 1.0f, 0);
            AddTri(st, b0, t1, t0, col, 0.58f, 0.48f, 3.0f);
            AddTri(st, b0, b1, t1, col, 0.58f, 0.48f, 3.0f);
            AddTri(st, t0, t1, apex, col, 0.62f, 0.45f, 0.0f);
        }
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    public static ArrayMesh BuildCrackingTowerMesh(Material mat, bool ruptured)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color col = ruptured ? new Color(0.24f, 0.21f, 0.19f, 0.7f) : new Color(0.56f, 0.58f, 0.60f, 0.95f);
        float h1 = ruptured ? 0.48f : 1.0f;
        AddBox(st, new Vector3(-0.22f, h1 * 0.5f, 0), new Vector3(0.32f, h1, 0.32f), col, 0.55f, 0.65f, 0.0f);
        AddBox(st, new Vector3(0.24f, h1 * 0.38f, 0.1f), new Vector3(0.26f, h1 * 0.76f, 0.26f), col, 0.58f, 0.60f, 0.0f);
        // Refinery brick flue stack + overhead pipe rack silhouette.
        float stackH = ruptured ? 0.55f : 1.22f;
        AddBox(st, new Vector3(-0.46f, stackH * 0.5f, -0.34f), new Vector3(0.14f, stackH, 0.14f),
            ruptured ? new Color(0.22f, 0.17f, 0.15f, 0.75f) : new Color(0.46f, 0.27f, 0.20f, 0.92f), 0.88f, 0.04f, 0.0f);
        if (!ruptured)
        {
            AddBox(st, new Vector3(0.02f, 0.44f, 0.04f), new Vector3(0.84f, 0.08f, 0.16f), col, 0.62f, 0.55f, 3.0f);
        }
        AddBox(st, new Vector3(0, 0.12f, 0), new Vector3(1.1f, 0.24f, 0.95f), col, 0.72f, 0.25f, 2.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    public static ArrayMesh BuildSawtoothHallMesh(Material mat, bool ruptured)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color wallCol = ruptured ? new Color(0.26f, 0.22f, 0.20f, 0.70f) : new Color(0.58f, 0.56f, 0.52f, 0.95f);
        float wallH = ruptured ? 0.42f : 0.72f;
        AddBox(st, new Vector3(0, wallH * 0.5f, 0), new Vector3(1.6f, wallH, 1.15f), wallCol, 0.80f, 0.12f, 3.0f);
        if (!ruptured)
        {
            for (int bay = -1; bay <= 1; bay++)
            {
                AddBox(st, new Vector3(bay * 0.48f, 0.84f, 0), new Vector3(0.42f, 0.26f, 1.12f), new Color(0.46f, 0.48f, 0.50f, 0.9f), 0.66f, 0.35f, 3.0f);
            }
        }
        else
        {
            AddBox(st, new Vector3(0.2f, 0.55f, -0.15f), new Vector3(0.9f, 0.10f, 0.12f), new Color(0.18f, 0.16f, 0.15f, 0.7f), 0.90f, 0.45f, 0.0f);
        }
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    public static ArrayMesh BuildBunkerMesh(Material mat, bool ruptured)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color concrete = ruptured ? new Color(0.32f, 0.30f, 0.28f, 0.75f) : new Color(0.56f, 0.55f, 0.52f, 0.95f);
        AddBox(st, new Vector3(0, 0.42f, 0), new Vector3(1.75f, 0.84f, 1.25f), concrete, 0.88f, 0.0f, 2.0f);
        float roofH = ruptured ? 0.12f : 0.22f;
        AddBox(st, new Vector3(0, 0.84f + roofH * 0.5f, 0), new Vector3(1.86f, roofH, 1.34f), concrete, 0.90f, 0.0f, 2.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    public static ArrayMesh BuildMagazineMesh(Material mat, bool ruptured)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color berm = ruptured ? new Color(0.18f, 0.15f, 0.12f, 0.78f) : new Color(0.31f, 0.34f, 0.24f, 0.92f);
        Color roof = ruptured ? new Color(0.16f, 0.15f, 0.14f, 0.72f) : new Color(0.45f, 0.44f, 0.41f, 0.95f);
        Color crates = ruptured ? new Color(0.14f, 0.12f, 0.10f, 0.70f) : new Color(0.42f, 0.35f, 0.23f, 0.95f);

        // Three-sided earth-bermed WW2 blast revetment enclosing the ammunition magazine.
        float bermH = ruptured ? 0.42f : 0.68f;
        AddBox(st, new Vector3(0.0f, bermH * 0.5f, -0.78f), new Vector3(1.92f, bermH, 0.36f), berm, 0.94f, 0.0f, 4.0f);
        AddBox(st, new Vector3(-0.88f, bermH * 0.5f, 0.0f), new Vector3(0.34f, bermH, 1.56f), berm, 0.94f, 0.0f, 4.0f);
        AddBox(st, new Vector3(0.88f, bermH * 0.5f, 0.0f), new Vector3(0.34f, bermH, 1.56f), berm, 0.94f, 0.0f, 4.0f);

        if (!ruptured)
        {
            // Arched corrugated-iron / concrete Nissen magazine + open stacked munitions bay.
            AddBox(st, new Vector3(-0.08f, 0.46f, -0.08f), new Vector3(1.16f, 0.92f, 0.98f), roof, 0.76f, 0.28f, 3.0f);
            AddBox(st, new Vector3(-0.08f, 0.96f, -0.08f), new Vector3(0.86f, 0.18f, 0.94f), roof, 0.76f, 0.30f, 3.0f);
            AddBox(st, new Vector3(0.32f, 0.26f, 0.58f), new Vector3(0.62f, 0.52f, 0.42f), crates, 0.88f, 0.04f, 0.0f);
            AddBox(st, new Vector3(-0.34f, 0.20f, 0.60f), new Vector3(0.44f, 0.40f, 0.36f), crates, 0.88f, 0.04f, 0.0f);
        }
        else
        {
            // Blown-open blackened magazine wall stubs & shattered debris mound.
            AddBox(st, new Vector3(-0.35f, 0.22f, -0.25f), new Vector3(0.55f, 0.44f, 0.48f), roof, 0.94f, 0.18f, 3.0f);
            AddBox(st, new Vector3(0.28f, 0.16f, 0.12f), new Vector3(0.64f, 0.32f, 0.52f), crates, 0.96f, 0.08f, 0.0f);
        }

        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static void AddTri(SurfaceTool st, Vector3 a, Vector3 b, Vector3 c, Color col, float rough, float metal, float mode)
    {
        st.SetColor(col);
        st.SetUV(new Vector2(rough, metal));
        st.SetUV2(new Vector2(mode, 0.75f));
        st.AddVertex(a);
        st.AddVertex(b);
        st.AddVertex(c);
    }

    private static void AddBox(SurfaceTool st, Vector3 c, Vector3 size, Color col, float rough, float metal, float mode)
    {
        Vector3 h = size * 0.5f;
        Vector3[] p =
        {
            c + new Vector3(-h.X, -h.Y, -h.Z), c + new Vector3(h.X, -h.Y, -h.Z),
            c + new Vector3(h.X, h.Y, -h.Z),   c + new Vector3(-h.X, h.Y, -h.Z),
            c + new Vector3(-h.X, -h.Y, h.Z),  c + new Vector3(h.X, -h.Y, h.Z),
            c + new Vector3(h.X, h.Y, h.Z),    c + new Vector3(-h.X, h.Y, h.Z),
        };
        int[][] faces =
        {
            // Clockwise winding matching Godot 4 Vulkan front faces (inward cross product).
            new[] { 0, 1, 2, 0, 2, 3 },
            new[] { 4, 6, 5, 4, 7, 6 },
            new[] { 0, 7, 4, 0, 3, 7 },
            new[] { 1, 6, 2, 1, 5, 6 },
            new[] { 3, 6, 7, 3, 2, 6 },
            new[] { 0, 5, 1, 0, 4, 5 },
        };
        for (int f = 0; f < faces.Length; f++)
        {
            AddTri(st, p[faces[f][0]], p[faces[f][1]], p[faces[f][2]], col, rough, metal, mode);
            AddTri(st, p[faces[f][3]], p[faces[f][4]], p[faces[f][5]], col, rough, metal, mode);
        }
    }
}
