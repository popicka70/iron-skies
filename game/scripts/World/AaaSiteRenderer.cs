using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Render input record for one AAA site unit seated in ENU theatre metres (Spec 0065 / Spec 0164).</summary>
public readonly record struct AaaSiteUnitRenderItem(
    AaaEquipmentCategory Category,
    AaaUnitState State,
    double EastM,
    double NorthM,
    double AltitudeM,
    double HeadingRad,
    bool HasRevetment,
    double Scale = 1.0,
    double ElevationRad = 0.35);

/// <summary>
/// Procedural <see cref="MultiMeshInstance3D"/> renderer for WW2 integrated air-defence units:
/// gun pits, sandbag revetments, rotating radar dishes, optical directors, searchlight
/// projectors, barrage balloons, and charred wreck swaps (Spec 0065 / ADR-0035, ADR-0015).
/// Zero external assets; anchored to <see cref="RenderOrigin"/> and optional <see cref="GlobeRender"/>.
/// </summary>
public sealed partial class AaaSiteRenderer : Node3D
{
    public const int MaxUnitsPerBatch = 256;
    private const int FloatsPerInstance = 20; // 3x4 row-major transform + RGBA color + RGBA custom
    private const int MaxTrackedUnits = 512;
    private const int MaxBlastEpicenters = 8;

    private struct UnitAnimState
    {
        public ulong Key;
        public AaaUnitState LastState;
        public double DestroyedAtSimTimeSec;
        public double BlastEastM;
        public double BlastNorthM;
        public float BreachAzimuth01;
        public float Seed01;
    }

    private struct BlastRecord
    {
        public double EastM;
        public double NorthM;
        public double TntKg;
        public bool Valid;
    }

    private readonly UnitAnimState[] _unitStates = new UnitAnimState[MaxTrackedUnits];
    private int _unitStateCount;
    private bool _hasSyncedUnits;
    private readonly BlastRecord[] _recentBlasts = new BlastRecord[MaxBlastEpicenters];
    private int _blastCursor;

    private readonly float[] _revetmentBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _heavyGunBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _heavyBarrelBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _lightGunBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _lightBarrelBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _radarBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _directorBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _projectorBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _balloonBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];
    private readonly float[] _wreckBuf = new float[MaxUnitsPerBatch * FloatsPerInstance];

    private ShaderMaterial? _propMaterial;
    private sealed class BatchSlot
    {
        public required MultiMeshInstance3D Node;
        public required Rid MmRid;
        public int LastVisibleCount;
    }

    private BatchSlot? _revetmentBatch;
    private BatchSlot? _heavyGunBatch;
    private BatchSlot? _heavyBarrelBatch;
    private BatchSlot? _lightGunBatch;
    private BatchSlot? _lightBarrelBatch;
    private BatchSlot? _radarBatch;
    private BatchSlot? _directorBatch;
    private BatchSlot? _projectorBatch;
    private BatchSlot? _balloonBatch;
    private BatchSlot? _wreckBatch;
    private struct TracerStreak
    {
        public bool Active;
        public double StartEastM, StartNorthM, StartAltM;
        public double EndEastM, EndNorthM, EndAltM;
        public double AgeSec;
        public double LifeSec;
        public Color Color;
    }

    private const int MaxTracers = 64;
    private readonly TracerStreak[] _tracers = new TracerStreak[MaxTracers];
    private readonly float[] _tracerBuf = new float[MaxTracers * MultiMeshBulkUpload.StrideTransformColor];
    private int _tracerCursor;
    private MultiMesh? _tracerMm;
    private Rid _tracerMmRid;
    private MultiMeshInstance3D? _tracerNode;
    private int _lastVisibleTracers;

    private RenderOrigin? _origin;
    internal GlobeRender? Globe { get; set; }
    public EntityDestructionFx? DestructionFx { get; set; }
    public IGroundSurface? GroundSurface { get; set; }

    public int VisibleUnitCount { get; private set; }

    /// <summary>Records a nearby detonation epicenter for directional revetment breach and topple azimuth.</summary>
    public void NotifyBlastEpicenter(double eastM, double northM, double equivalentTntKg = 250.0)
    {
        _recentBlasts[_blastCursor] = new BlastRecord
        {
            EastM = eastM,
            NorthM = northM,
            TntKg = equivalentTntKg,
            Valid = true,
        };
        _blastCursor = (_blastCursor + 1) % MaxBlastEpicenters;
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

    public void HideAll()
    {
        VisibleUnitCount = 0;
        HideBatch(_revetmentBatch);
        HideBatch(_heavyGunBatch);
        HideBatch(_heavyBarrelBatch);
        HideBatch(_lightGunBatch);
        HideBatch(_lightBarrelBatch);
        HideBatch(_radarBatch);
        HideBatch(_directorBatch);
        HideBatch(_projectorBatch);
        HideBatch(_balloonBatch);
        HideBatch(_wreckBatch);
    }

    /// <summary>Updates all batched AAA unit transforms with zero managed heap allocations.</summary>
    public void UpdateUnits(ReadOnlySpan<AaaSiteUnitRenderItem> units, double simTimeSec)
    {
        if (units.IsEmpty)
        {
            HideAll();
            return;
        }

        EnsureResources();
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;

        int revN = 0, heavyN = 0, heavyBarrelN = 0, lightN = 0, lightBarrelN = 0, radN = 0, dirN = 0, projN = 0, balN = 0, wreckN = 0;
        float radarSpin = (float)(simTimeSec * 0.45 % (Math.PI * 2.0));

        double fallbackGroundAlt = double.NaN;
        for (int i = 0; i < units.Length; i++)
        {
            if (units[i].Category != AaaEquipmentCategory.BarrageBalloon)
            {
                fallbackGroundAlt = units[i].AltitudeM;
                break;
            }
        }

        for (int i = 0; i < units.Length; i++)
        {
            ref readonly AaaSiteUnitRenderItem item = ref units[i];
            ComputeLocalFrame(
                item.EastM, item.NorthM, item.AltitudeM,
                originE, originN, globeAnchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            float scale = (float)Math.Clamp(item.Scale, 0.4, 3.0);
            float yaw = (float)item.HeadingRad;
            if (item.Category is AaaEquipmentCategory.EarlyWarningRadar or AaaEquipmentCategory.FireControlRadar
                && item.State != AaaUnitState.Destroyed)
            {
                yaw += radarSpin;
            }

            ulong unitKey = ComputeUnitKey(in item);
            ref UnitAnimState uState = ref GetOrCreateUnitState(unitKey, in item, simTimeSec);
            if (_hasSyncedUnits && uState.LastState != AaaUnitState.Destroyed && item.State == AaaUnitState.Destroyed)
            {
                uState.DestroyedAtSimTimeSec = simTimeSec;
                FindNearestBlast(item.EastM, item.NorthM, unitKey, out double blastE, out double blastN);
                uState.BlastEastM = blastE;
                uState.BlastNorthM = blastN;
                uState.BreachAzimuth01 = ComputeBreachAzimuth01(item.EastM, item.NorthM, blastE, blastN, yaw);

                double groundAlt = item.Category == AaaEquipmentCategory.BarrageBalloon
                    ? (GroundSurface is not null
                        ? GroundSurface.HeightAt(item.EastM, item.NorthM)
                        : (!double.IsNaN(fallbackGroundAlt) ? fallbackGroundAlt : Math.Max(0.0, item.AltitudeM - 280.0)))
                    : item.AltitudeM;
                DestructionFx?.SpawnAaaUnitDestruction(
                    item.Category, item.EastM, item.NorthM, item.AltitudeM, groundAlt,
                    item.HeadingRad, scale, blastE, blastN, unitKey);
            }
            else if (uState.LastState != AaaUnitState.Damaged && item.State == AaaUnitState.Damaged)
            {
                FindNearestBlast(item.EastM, item.NorthM, unitKey, out double blastE, out double blastN);
                uState.BreachAzimuth01 = ComputeBreachAzimuth01(item.EastM, item.NorthM, blastE, blastN, yaw);
            }
            uState.LastState = item.State;

            Vector3 fwd = (eastAxis * MathF.Sin(yaw) + northAxis * MathF.Cos(yaw)).Normalized();
            Vector3 right = fwd.Cross(upAxis).Normalized();
            var basis = new Basis(right * scale, upAxis * scale, -fwd * scale);

            if (item.HasRevetment && item.Category != AaaEquipmentCategory.BarrageBalloon && revN < MaxUnitsPerBatch)
            {
                float revScale = item.Category == AaaEquipmentCategory.HeavyGun ? 1.35f : 0.95f;
                var revBasis = new Basis(right * (scale * revScale), upAxis * scale, -fwd * (scale * revScale));
                Color revCustom = item.State switch
                {
                    AaaUnitState.Destroyed => new Color(0.96f, 0.92f, uState.BreachAzimuth01, uState.Seed01),
                    AaaUnitState.Damaged => new Color(0.48f, 0.56f, uState.BreachAzimuth01, uState.Seed01),
                    _ => new Color(0.0f, 0.0f, 0.0f, 0.0f),
                };
                WriteInstance(_revetmentBuf, revN++, revBasis, pos, new Color(0.68f, 0.62f, 0.50f, 1.0f), revCustom);
            }

            if (item.State == AaaUnitState.Destroyed)
            {
                // Fix floating BarrageBalloon wreck bug: never write BarrageBalloon into static _wreckBuf.
                if (item.Category == AaaEquipmentCategory.BarrageBalloon)
                {
                    continue;
                }

                float elapsed = uState.DestroyedAtSimTimeSec >= 0.0
                    ? Math.Clamp((float)(simTimeSec - uState.DestroyedAtSimTimeSec), 0.0f, 4.0f)
                    : 4.0f;
                Color wreckCustom = new(0.92f, 0.95f, uState.BreachAzimuth01, uState.Seed01);

                // Radars halt spin and topple 80° into a collapsed-dish wreck.
                if (item.Category is AaaEquipmentCategory.EarlyWarningRadar or AaaEquipmentCategory.FireControlRadar)
                {
                    if (radN < MaxUnitsPerBatch)
                    {
                        float u = Math.Clamp(elapsed / 1.85f, 0.0f, 1.0f);
                        float tiltRad = (80.0f * MathF.PI / 180.0f) * (u * u);
                        float toppleYaw = uState.BreachAzimuth01 * MathF.Tau;
                        Basis toppled = basis * Basis.FromEuler(new Vector3(tiltRad, toppleYaw, 0.0f));
                        WriteInstance(_radarBuf, radN++, toppled, pos, new Color(0.20f, 0.19f, 0.18f, 1.0f), wreckCustom);
                    }
                    continue;
                }

                if (wreckN < MaxUnitsPerBatch)
                {
                    // Guns, directors, and searchlights kick/tumble on hit and rest canted & charred.
                    float u = Math.Clamp(elapsed / 0.85f, 0.0f, 1.0f);
                    float hop = u < 1.0f ? MathF.Sin(u * MathF.PI) * 1.10f * scale : 0.0f;
                    float tilt = (0.42f + 0.52f * uState.Seed01) * u;
                    float roll = (uState.Seed01 < 0.5f ? 1.0f : -1.0f) * (0.35f + 0.45f * uState.Seed01) * u;
                    Basis tumbled = basis * Basis.FromEuler(new Vector3(tilt, uState.Seed01 * 1.4f * u, roll));
                    WriteInstance(_wreckBuf, wreckN++, tumbled, pos + upAxis * hop, new Color(0.18f, 0.17f, 0.16f, 1.0f), wreckCustom);
                }
                continue;
            }

            Color unitCustom = item.State == AaaUnitState.Damaged
                ? new Color(0.32f, 0.45f, uState.BreachAzimuth01, uState.Seed01)
                : new Color(0.0f, 0.0f, 0.0f, 0.0f);

            Color tint = item.State switch
            {
                AaaUnitState.Suppressed => new Color(0.55f, 0.52f, 0.44f, 1.0f),
                AaaUnitState.Damaged => new Color(0.40f, 0.36f, 0.32f, 1.0f),
                _ => new Color(0.42f, 0.45f, 0.38f, 1.0f),
            };

            switch (item.Category)
            {
                case AaaEquipmentCategory.HeavyGun:
                    if (heavyN < MaxUnitsPerBatch)
                    {
                        Color heavyTint = _hasAuthoredHeavyGunMesh ? ResolveAuthoredHeavyGunTint(item.State) : tint;
                        WriteInstance(_heavyGunBuf, heavyN++, basis, pos, heavyTint, unitCustom);
                        if (!_hasAuthoredHeavyGunMesh && heavyBarrelN < MaxUnitsPerBatch)
                        {
                            float el = (float)Math.Clamp(item.ElevationRad, -0.15, 1.48);
                            Basis barrelBasis = BuildBarrelBasis(fwd, right, upAxis, el, scale);
                            Vector3 trunnionPos = pos + upAxis * (1.65f * scale);
                            WriteInstance(_heavyBarrelBuf, heavyBarrelN++, barrelBasis, trunnionPos, tint, unitCustom);
                        }
                    }
                    break;
                case AaaEquipmentCategory.LightGun:
                    if (lightN < MaxUnitsPerBatch)
                    {
                        WriteInstance(_lightGunBuf, lightN++, basis, pos, tint, unitCustom);
                        if (lightBarrelN < MaxUnitsPerBatch)
                        {
                            float el = (float)Math.Clamp(item.ElevationRad, -0.20, 1.50);
                            Basis barrelBasis = BuildBarrelBasis(fwd, right, upAxis, el, scale);
                            Vector3 trunnionPos = pos + upAxis * (1.05f * scale);
                            WriteInstance(_lightBarrelBuf, lightBarrelN++, barrelBasis, trunnionPos, tint, unitCustom);
                        }
                    }
                    break;
                case AaaEquipmentCategory.EarlyWarningRadar:
                case AaaEquipmentCategory.FireControlRadar:
                    if (radN < MaxUnitsPerBatch) WriteInstance(_radarBuf, radN++, basis, pos, new Color(0.56f, 0.58f, 0.54f, 1.0f), unitCustom);
                    break;
                case AaaEquipmentCategory.OpticalDirector:
                    if (dirN < MaxUnitsPerBatch) WriteInstance(_directorBuf, dirN++, basis, pos, tint, unitCustom);
                    break;
                case AaaEquipmentCategory.Searchlight:
                    if (projN < MaxUnitsPerBatch) WriteInstance(_projectorBuf, projN++, basis, pos, new Color(0.62f, 0.64f, 0.66f, 1.0f), unitCustom);
                    break;
                case AaaEquipmentCategory.BarrageBalloon:
                    if (balN < MaxUnitsPerBatch) WriteInstance(_balloonBuf, balN++, basis, pos, new Color(0.58f, 0.60f, 0.62f, 1.0f), unitCustom);
                    break;
            }
        }

        _hasSyncedUnits = true;

        UploadBatch(_revetmentBatch, _revetmentBuf, revN);
        UploadBatch(_heavyGunBatch, _heavyGunBuf, heavyN);
        UploadBatch(_heavyBarrelBatch, _heavyBarrelBuf, heavyBarrelN);
        UploadBatch(_lightGunBatch, _lightGunBuf, lightN);
        UploadBatch(_lightBarrelBatch, _lightBarrelBuf, lightBarrelN);
        UploadBatch(_radarBatch, _radarBuf, radN);
        UploadBatch(_directorBatch, _directorBuf, dirN);
        UploadBatch(_projectorBatch, _projectorBuf, projN);
        UploadBatch(_balloonBatch, _balloonBuf, balN);
        UploadBatch(_wreckBatch, _wreckBuf, wreckN);
        VisibleUnitCount = heavyN + lightN + radN + dirN + projN + balN + wreckN;
    }

    private void EnsureResources()
    {
        if (_propMaterial is not null)
        {
            return;
        }

        _propMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/airfield_prop.gdshader"),
        };

        var bounds = new Aabb(new Vector3(-30_000f, -2_000f, -30_000f), new Vector3(60_000f, 10_000f, 60_000f));
        _revetmentBatch = CreateBatch("AaaRevetments", BuildRevetmentMesh(_propMaterial), bounds);
        _heavyGunBatch = CreateBatch("AaaHeavyGuns", BuildHeavyGunMesh(_propMaterial), bounds);
        _heavyBarrelBatch = CreateBatch("AaaHeavyBarrels", BuildBarrelMesh(_propMaterial, heavy: true), bounds);
        _lightGunBatch = CreateBatch("AaaLightGuns", BuildGunCarriageMesh(_propMaterial, heavy: false), bounds);
        _lightBarrelBatch = CreateBatch("AaaLightBarrels", BuildBarrelMesh(_propMaterial, heavy: false), bounds);
        _radarBatch = CreateBatch("AaaRadars", BuildRadarMesh(_propMaterial), bounds);
        _directorBatch = CreateBatch("AaaDirectors", BuildDirectorMesh(_propMaterial), bounds);
        _projectorBatch = CreateBatch("AaaProjectors", BuildProjectorMesh(_propMaterial), bounds);
        _balloonBatch = CreateBatch("AaaBalloons", BuildBalloonMesh(_propMaterial), bounds);
        _wreckBatch = CreateBatch("AaaWrecks", BuildWreckMesh(_propMaterial), bounds);

        var tracerMat = new StandardMaterial3D
        {
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            VertexColorUseAsAlbedo = true,
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.72f, 0.25f),
            EmissionEnergyMultiplier = 3.2f,
        };
        _tracerMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            InstanceCount = MaxTracers,
            VisibleInstanceCount = 0,
            Mesh = new BoxMesh { Size = new Vector3(0.45f, 0.45f, 1.0f), Material = tracerMat },
            CustomAabb = bounds,
        };
        _tracerMmRid = _tracerMm.GetRid();
        _tracerNode = new MultiMeshInstance3D
        {
            Name = "AaaLightTracers",
            Multimesh = _tracerMm,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_tracerNode);
    }

    public void SpawnTracer(
        double startEastM, double startNorthM, double startAltM,
        double endEastM, double endNorthM, double endAltM,
        bool isAxis)
    {
        _tracers[_tracerCursor] = new TracerStreak
        {
            Active = true,
            StartEastM = startEastM,
            StartNorthM = startNorthM,
            StartAltM = startAltM,
            EndEastM = endEastM,
            EndNorthM = endNorthM,
            EndAltM = endAltM,
            AgeSec = 0.0,
            LifeSec = 0.85,
            Color = isAxis ? new Color(1.0f, 0.85f, 0.35f) : new Color(1.0f, 0.35f, 0.22f),
        };
        _tracerCursor = (_tracerCursor + 1) % MaxTracers;
    }

    public void StepTracers(double dt)
    {
        if (_tracerMm is null || _tracerNode is null) return;
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        int visible = 0;
        for (int i = 0; i < MaxTracers; i++)
        {
            ref TracerStreak t = ref _tracers[i];
            if (!t.Active) continue;
            t.AgeSec += dt;
            if (t.AgeSec >= t.LifeSec)
            {
                t.Active = false;
                continue;
            }
            float u = (float)(t.AgeSec / t.LifeSec);
            ComputeLocalFrame(t.StartEastM, t.StartNorthM, t.StartAltM, originE, originN, globeAnchor, out Vector3 a, out _, out _, out _);
            ComputeLocalFrame(t.EndEastM, t.EndNorthM, t.EndAltM, originE, originN, globeAnchor, out Vector3 b, out _, out _, out _);
            Vector3 seg = b - a;
            float totalLen = seg.Length();
            if (totalLen < 1.0f) continue;
            Vector3 dir = seg / totalLen;
            Vector3 head = a.Lerp(b, Math.Min(1.0f, u * 1.15f));
            float streakLen = Math.Min(totalLen * 0.24f, 65.0f);
            Vector3 mid = head - dir * (streakLen * 0.5f);
            Vector3 up = Math.Abs(dir.Y) > 0.95f ? Vector3.Right : Vector3.Up;
            Vector3 right = dir.Cross(up).Normalized();
            up = right.Cross(dir).Normalized();
            var basis = new Basis(right, up, -dir).ScaledLocal(new Vector3(1.0f, 1.0f, streakLen));
            var tf = new Transform3D(basis, mid);
            MultiMeshBulkUpload.WriteTransformColor(_tracerBuf, visible++, in tf, t.Color);
        }
        MultiMeshBulkUpload.Commit(_tracerMmRid, _tracerNode, _tracerBuf, visible, ref _lastVisibleTracers);
    }

    private BatchSlot CreateBatch(string name, ArrayMesh mesh, Aabb bounds)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxUnitsPerBatch,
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
        return new BatchSlot { Node = node, MmRid = mm.GetRid() };
    }

    private static void UploadBatch(BatchSlot? batch, float[] buffer, int count)
    {
        if (batch is null)
        {
            return;
        }

        MultiMeshBulkUpload.Commit(batch.MmRid, batch.Node, buffer, count, ref batch.LastVisibleCount);
    }

    private static void HideBatch(BatchSlot? batch)
    {
        if (batch is null)
        {
            return;
        }

        MultiMeshBulkUpload.Commit(batch.MmRid, batch.Node, Array.Empty<float>(), 0, ref batch.LastVisibleCount);
    }

    private static void WriteInstance(float[] buf, int idx, in Basis basis, in Vector3 pos, in Color color, in Color custom)
    {
        int o = idx * FloatsPerInstance;
        buf[o + 0] = basis.X.X; buf[o + 1] = basis.Y.X; buf[o + 2] = basis.Z.X; buf[o + 3] = pos.X;
        buf[o + 4] = basis.X.Y; buf[o + 5] = basis.Y.Y; buf[o + 6] = basis.Z.Y; buf[o + 7] = pos.Y;
        buf[o + 8] = basis.X.Z; buf[o + 9] = basis.Y.Z; buf[o + 10] = basis.Z.Z; buf[o + 11] = pos.Z;
        buf[o + 12] = color.R; buf[o + 13] = color.G; buf[o + 14] = color.B; buf[o + 15] = color.A;
        buf[o + 16] = custom.R; buf[o + 17] = custom.G; buf[o + 18] = custom.B; buf[o + 19] = custom.A;
    }

    private static ulong ComputeUnitKey(in AaaSiteUnitRenderItem item)
    {
        long qe = (long)Math.Round(item.EastM * 0.5);
        long qn = (long)Math.Round(item.NorthM * 0.5);
        ulong h = ((ulong)qe * 0x9E37_79B9_7F4A_7C15UL) ^ ((ulong)qn * 0xBF58_476D_1CE4_E5B9UL) ^ ((ulong)item.Category * 0x94D0_49BB_1331_11EBUL);
        return h == 0 ? 1UL : h;
    }

    private ref UnitAnimState GetOrCreateUnitState(ulong key, in AaaSiteUnitRenderItem item, double simTimeSec)
    {
        for (int i = 0; i < _unitStateCount; i++)
        {
            if (_unitStates[i].Key == key) return ref _unitStates[i];
        }

        int slot = _unitStateCount < MaxTrackedUnits ? _unitStateCount++ : (int)(key % MaxTrackedUnits);
        float seed01 = ((key ^ (key >> 29)) & 0xFFFFUL) * (1.0f / 65536.0f);
        _unitStates[slot] = new UnitAnimState
        {
            Key = key,
            LastState = item.State,
            DestroyedAtSimTimeSec = item.State == AaaUnitState.Destroyed ? -100.0 : -1.0,
            BreachAzimuth01 = seed01,
            Seed01 = seed01,
        };
        return ref _unitStates[slot];
    }

    private void FindNearestBlast(double eastM, double northM, ulong seed, out double blastE, out double blastN)
    {
        double bestD2 = 250.0 * 250.0;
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
            return;
        }

        float ang = (seed & 0xFFFFUL) * (MathF.Tau / 65536.0f);
        blastE = eastM - MathF.Cos(ang) * 15.0;
        blastN = northM - MathF.Sin(ang) * 15.0;
    }

    private static float ComputeBreachAzimuth01(double unitE, double unitN, double blastE, double blastN, float unitYawRad)
    {
        float worldAng = MathF.Atan2((float)(blastN - unitN), (float)(blastE - unitE));
        float rel = (worldAng - unitYawRad) % MathF.Tau;
        if (rel < 0.0f) rel += MathF.Tau;
        return rel / MathF.Tau;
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

    private static ArrayMesh BuildRevetmentMesh(Material mat) =>
        BuildRingMesh(outerR: 5.2f, innerR: 3.9f, height: 1.55f, segs: 12, new Color(0.55f, 0.50f, 0.39f, 0.90f), 4.0f, mat);

    private static Basis BuildBarrelBasis(Vector3 fwd, Vector3 right, Vector3 upAxis, float elevationRad, float scale)
    {
        float ce = MathF.Cos(elevationRad);
        float se = MathF.Sin(elevationRad);
        Vector3 boreFwd = (fwd * ce + upAxis * se).Normalized();
        Vector3 boreUp = right.Cross(boreFwd).Normalized();
        return new Basis(right * scale, boreUp * scale, -boreFwd * scale);
    }

    private static ArrayMesh BuildGunMesh(Material mat, bool heavy) => BuildGunCarriageMesh(mat, heavy);

    private static ArrayMesh BuildGunCarriageMesh(Material mat, bool heavy)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        float baseW = heavy ? 1.9f : 1.05f;
        float baseH = heavy ? 1.55f : 0.95f;
        AddBox(st, new Vector3(0, baseH * 0.5f, 0), new Vector3(baseW, baseH, baseW), new Color(0.32f, 0.34f, 0.29f, 0.9f), 0.72f, 0.35f, 0.0f);
        // Gun shield plate facing -Z (forward) so carriage azimuth rotation reads clearly.
        float shieldW = heavy ? 1.65f : 1.25f;
        float shieldH = heavy ? 1.15f : 0.85f;
        AddBox(st, new Vector3(0, baseH + shieldH * 0.35f, -baseW * 0.38f), new Vector3(shieldW, shieldH, 0.14f), new Color(0.28f, 0.30f, 0.26f, 0.95f), 0.65f, 0.45f, 0.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildBarrelMesh(Material mat, bool heavy)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        float barrelLen = heavy ? 5.2f : 2.35f;
        float barrelW = heavy ? 0.28f : 0.14f;
        // Pivoted at trunnion (0,0,0), extending forward along -Z with recoil breech block aft.
        AddBox(st, new Vector3(0, 0, -barrelLen * 0.38f), new Vector3(barrelW, barrelW, barrelLen), new Color(0.20f, 0.21f, 0.22f, 1.0f), 0.48f, 0.68f, 0.0f);
        AddBox(st, new Vector3(0, 0, barrelLen * 0.16f), new Vector3(barrelW * 1.9f, barrelW * 1.8f, barrelLen * 0.26f), new Color(0.26f, 0.27f, 0.25f, 1.0f), 0.60f, 0.50f, 0.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildRadarMesh(Material mat)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0, 1.8f, 0), new Vector3(1.6f, 3.6f, 1.6f), new Color(0.36f, 0.37f, 0.34f, 0.9f), 0.78f, 0.25f, 2.0f);
        AddBox(st, new Vector3(0, 4.4f, 0), new Vector3(7.2f, 2.4f, 0.45f), new Color(0.54f, 0.56f, 0.52f, 1.0f), 0.58f, 0.55f, 3.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildDirectorMesh(Material mat)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0, 0.9f, 0), new Vector3(1.9f, 1.8f, 1.5f), new Color(0.38f, 0.40f, 0.34f, 0.9f), 0.68f, 0.30f, 0.0f);
        AddBox(st, new Vector3(0, 2.0f, 0), new Vector3(4.0f, 0.45f, 0.45f), new Color(0.32f, 0.34f, 0.30f, 1.0f), 0.55f, 0.45f, 0.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildProjectorMesh(Material mat)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0, 0.7f, 0), new Vector3(1.6f, 1.4f, 1.6f), new Color(0.35f, 0.36f, 0.37f, 0.9f), 0.62f, 0.42f, 0.0f);
        AddBox(st, new Vector3(0, 1.8f, 0), new Vector3(1.7f, 1.7f, 1.3f), new Color(0.84f, 0.87f, 0.90f, 1.0f), 0.32f, 0.65f, 0.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildBalloonMesh(Material mat)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color bodyCol = new(0.66f, 0.68f, 0.70f, 1.0f);
        Color finCol = new(0.54f, 0.56f, 0.58f, 1.0f);
        const int segs = 12;
        const int rings = 6;
        for (int r = 0; r < rings; r++)
        {
            float v0 = r / (float)rings;
            float v1 = (r + 1) / (float)rings;
            float z0 = Mathf.Lerp(-10.5f, 10.5f, v0);
            float z1 = Mathf.Lerp(-10.5f, 10.5f, v1);
            float rad0 = MathF.Sin(v0 * MathF.PI) * 4.4f * (1.0f - 0.18f * v0);
            float rad1 = MathF.Sin(v1 * MathF.PI) * 4.4f * (1.0f - 0.18f * v1);
            for (int i = 0; i < segs; i++)
            {
                float a0 = i * (MathF.PI * 2.0f) / segs;
                float a1 = (i + 1) * (MathF.PI * 2.0f) / segs;
                Vector3 p00 = new(MathF.Cos(a0) * rad0, MathF.Sin(a0) * rad0, z0);
                Vector3 p10 = new(MathF.Cos(a1) * rad0, MathF.Sin(a1) * rad0, z0);
                Vector3 p01 = new(MathF.Cos(a0) * rad1, MathF.Sin(a0) * rad1, z1);
                Vector3 p11 = new(MathF.Cos(a1) * rad1, MathF.Sin(a1) * rad1, z1);
                st.SetColor(bodyCol);
                st.SetUV(new Vector2(0.76f, 0.08f));
                st.SetUV2(new Vector2(0.0f, 0.6f));
                st.AddVertex(p00); st.AddVertex(p11); st.AddVertex(p10);
                st.AddVertex(p00); st.AddVertex(p01); st.AddVertex(p11);
            }
        }
        // Stabilising tail fins and tether mooring cable stub.
        AddBox(st, new Vector3(0, 0, 7.6f), new Vector3(11.6f, 0.8f, 3.8f), finCol, 0.80f, 0.05f, 0.0f);
        AddBox(st, new Vector3(0, 0, 7.6f), new Vector3(0.8f, 10.6f, 3.8f), finCol, 0.80f, 0.05f, 0.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildWreckMesh(Material mat)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(st, new Vector3(0, 0.45f, 0), new Vector3(3.4f, 0.9f, 3.2f), new Color(0.16f, 0.14f, 0.13f, 0.6f), 0.94f, 0.15f, 0.0f);
        AddBox(st, new Vector3(0.4f, 0.8f, -0.3f), new Vector3(1.1f, 0.5f, 2.2f), new Color(0.18f, 0.15f, 0.14f, 0.55f), 0.90f, 0.30f, 0.0f);
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
    }

    private static ArrayMesh BuildRingMesh(float outerR, float innerR, float height, int segs, Color col, float mode, Material mat)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        for (int i = 0; i < segs; i++)
        {
            float a0 = i * (MathF.PI * 2.0f) / segs;
            float a1 = (i + 1) * (MathF.PI * 2.0f) / segs;
            float c0 = MathF.Cos(a0), s0 = MathF.Sin(a0);
            float c1 = MathF.Cos(a1), s1 = MathF.Sin(a1);
            float midA = (a0 + a1) * 0.5f;
            float segLen = 2.0f * MathF.PI * outerR / segs;
            Vector3 center = new(MathF.Cos(midA) * ((outerR + innerR) * 0.5f), height * 0.5f, MathF.Sin(midA) * ((outerR + innerR) * 0.5f));
            _ = c0; _ = s0; _ = c1; _ = s1;
            AddBox(st, center, new Vector3(segLen * 0.92f, height, outerR - innerR), col, 0.92f, 0.0f, mode);
        }
        st.GenerateNormals();
        ArrayMesh mesh = st.Commit();
        mesh.SurfaceSetMaterial(0, mat);
        return mesh;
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
            new[] { 0, 1, 2, 0, 2, 3 }, // -Z
            new[] { 4, 6, 5, 4, 7, 6 }, // +Z
            new[] { 0, 7, 4, 0, 3, 7 }, // -X
            new[] { 1, 6, 2, 1, 5, 6 }, // +X
            new[] { 3, 6, 7, 3, 2, 6 }, // +Y
            new[] { 0, 5, 1, 0, 4, 5 }, // -Y
        };
        var uv = new Vector2(rough, metal);
        var uv2 = new Vector2(mode, 0.7f);
        st.SetColor(col);
        st.SetUV(uv);
        st.SetUV2(uv2);
        for (int f = 0; f < faces.Length; f++)
        {
            for (int i = 0; i < 6; i++)
            {
                st.AddVertex(p[faces[f][i]]);
            }
        }
    }
}
