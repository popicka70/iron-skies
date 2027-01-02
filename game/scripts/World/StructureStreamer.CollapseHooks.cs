using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer : Node3D
{
    private const int MaxBlastEpicenterRing = 16;
    private const int MaxActiveOverlayReveals = 64;
    private const double EpicenterMatchWindowSec = 2.5;
    private const double EpicenterMinMatchRadiusM = 180.0;
    private const float BlockMaskBlendDurationSec = 1.2f;

    private static readonly StringName ParamFade = new("fade");
    private static readonly StringName ParamMergedBlock = new("merged_block");
    private static readonly StringName ParamHasPrevDamageMask = new("has_prev_damage_mask");
    private static readonly StringName ParamPrevBlockDamageMask = new("prev_block_damage_mask");
    private static readonly StringName ParamBlockDamageBlend = new("block_damage_blend");
    private static readonly StringName ParamCollapseProgress = new("collapse_progress");
    private static readonly StringName ParamBlastOriginLocal = new("blast_origin_local");
    private static readonly StringName ParamCollapseMode = new("collapse_mode");
    private static readonly StringName ParamLandmarkBlastPosRad = new("blast_light_pos_rad");
    private static readonly StringName ParamLandmarkBlastColEnergy = new("blast_light_col_energy");

    private struct BlastEpicenterEntry
    {
        public bool Valid;
        public double EastM, NorthM, EquivalentTntKg, BlastRadiusM, RecordedTimeSec;
    }

    private struct ActiveOverlayReveal
    {
        public bool Active, IsExtruded;
        public ulong HandoverId;
        public CellGeometryBatch? Batch;
        public int ItemIndex;
        public float Scorch;
    }

    private sealed class BlockMaskBlendState
    {
        public byte[] PrevBytes = new byte[StructureBlockDamageMask.MaskByteCount];
        public Image? PrevImage;
        public ImageTexture? PrevTexture;
        public float ElapsedSec;
        public bool Active;

        public void Dispose()
        {
            PrevTexture?.Dispose(); PrevTexture = null;
            PrevImage?.Dispose(); PrevImage = null;
            Active = false;
        }
    }

    private sealed class PendingLandmarkTransition
    {
        public required Landmark Landmark;
        public ulong HandoverId;
        public bool IsAnimated, IsAuthoredGlb, GlbReady, GlbFailed, HandoverDone;
        public string? TargetGlbPath;
        public PackedScene? LoadedRuinScene;
        public TargetCollapsePlan Plan;
        public double ElapsedSec;
        public Vector3 InitialNodePos;
        public Basis InitialNodeBasis;
    }

    private TargetDestructionAnimator? _destructionAnimator;
    private RenderOrigin? _blastRenderOrigin;
    private readonly BlastEpicenterEntry[] _blastRing = new BlastEpicenterEntry[MaxBlastEpicenterRing];
    private int _blastRingCursor;
    private double _collapseClockSec;

    private readonly ActiveOverlayReveal[] _overlayReveals = new ActiveOverlayReveal[MaxActiveOverlayReveals];
    private ulong _nextHandoverId = 1UL;
    private readonly Dictionary<BlockGeometryBatch, BlockMaskBlendState> _blockMaskBlends = new();
    private readonly List<BlockGeometryBatch> _blockBlendPruneScratch = new(8);
    private readonly Dictionary<ulong, PendingLandmarkTransition> _landmarkTransitions = new();
    private readonly List<ulong> _landmarkSwapScratch = new(8);
    private bool _hadLandmarkBlastLights;

    /// <summary>Wires <see cref="TargetDestructionAnimator"/> for L0/L1/L2, landmark, bridge, and dam collapse.</summary>
    public void SetDestructionAnimator(TargetDestructionAnimator? animator)
    {
        if (ReferenceEquals(_destructionAnimator, animator)) return;
        if (_destructionAnimator is not null)
        {
            _destructionAnimator.BuildingRevealCallback -= OnAnimatorBuildingReveal;
            _destructionAnimator.CollapseCompletedCallback -= OnAnimatorCollapseCompleted;
        }
        _destructionAnimator = animator;
        if (_destructionAnimator is not null)
        {
            _destructionAnimator.BuildingRevealCallback += OnAnimatorBuildingReveal;
            _destructionAnimator.CollapseCompletedCallback += OnAnimatorCollapseCompleted;
            if (_map is not null) _destructionAnimator.SetTerrainSource(_map);
        }
    }

    /// <summary>Optional <see cref="RenderOrigin"/> for converting render-local blast positions to theatre East/North.</summary>
    public void SetBlastRenderOrigin(RenderOrigin? origin) => _blastRenderOrigin = origin;

    /// <summary>Records a detonation epicenter into the 16-slot ring buffer (flat ENU or RenderOrigin/globe local).</summary>
    public void NotifyBlastEpicenter(Vector3 worldOrLocalPos, double equivalentTntKg, bool isRenderLocal = false)
    {
        double eastM = worldOrLocalPos.X, northM = -worldOrLocalPos.Z;
        if (isRenderLocal)
        {
            if (Globe is { } globe)
            {
                Vec3 grid = GridPositionOnGlobe(globe, worldOrLocalPos);
                eastM = grid.X;
                northM = grid.Y;
            }
            else if (_blastRenderOrigin is not null)
            {
                eastM += _blastRenderOrigin.East;
                northM += _blastRenderOrigin.North;
            }
        }
        NotifyBlastEpicenterAbs(eastM, northM, equivalentTntKg);
    }

    /// <summary>Records a detonation epicenter directly in absolute theatre East/North metres.</summary>
    public void NotifyBlastEpicenterAbs(double eastM, double northM, double equivalentTntKg)
    {
        if (!double.IsFinite(eastM) || !double.IsFinite(northM)) return;
        double tnt = double.IsFinite(equivalentTntKg) && equivalentTntKg > 0.0 ? equivalentTntKg : 100.0;
        _blastRing[_blastRingCursor] = new BlastEpicenterEntry
        {
            Valid = true, EastM = eastM, NorthM = northM, EquivalentTntKg = tnt,
            BlastRadiusM = Math.Max(35.0, 14.0 * Math.Pow(tnt, 1.0 / 3.0)), RecordedTimeSec = _collapseClockSec,
        };
        _blastRingCursor = (_blastRingCursor + 1) % MaxBlastEpicenterRing;
    }

    /// <summary>Forwards top-4 active analytic blast bounce lights to packed authored landmark shaders.</summary>
    public void SetBlastLightsForLandmarks(Vector4[] posRad, Vector4[] colEnergy)
    {
        bool anyActive = false;
        int n = Math.Min(4, Math.Min(posRad?.Length ?? 0, colEnergy?.Length ?? 0));
        for (int i = 0; i < n; i++)
            if (posRad![i].W > 0.001f && colEnergy![i].W > 0.001f) { anyActive = true; break; }
        if (!anyActive && !_hadLandmarkBlastLights) return;
        _hadLandmarkBlastLights = anyActive;
        ApplyBlastLightsToMaterial(s_landmarkPackedSingle, posRad!, colEnergy!);
        ApplyBlastLightsToMaterial(s_landmarkPackedDouble, posRad!, colEnergy!);
        ApplyBlastLightsToMaterial(s_landmarkPackedFarSingle, posRad!, colEnergy!);
        ApplyBlastLightsToMaterial(s_landmarkPackedFarDouble, posRad!, colEnergy!);
    }

    private static void ApplyBlastLightsToMaterial(ShaderMaterial? mat, Vector4[] posRad, Vector4[] colEnergy)
    {
        if (mat is null) return;
        mat.SetShaderParameter(ParamLandmarkBlastPosRad, posRad);
        mat.SetShaderParameter(ParamLandmarkBlastColEnergy, colEnergy);
    }

    private bool TryFindRecentEpicenter(
        double targetEastM, double targetNorthM, out double blastEastM, out double blastNorthM, out double tntKg)
    {
        int bestIdx = -1;
        double bestDistSq = double.MaxValue;
        for (int i = 0; i < MaxBlastEpicenterRing; i++)
        {
            ref readonly BlastEpicenterEntry e = ref _blastRing[i];
            if (!e.Valid) continue;
            double age = _collapseClockSec - e.RecordedTimeSec;
            if (age < 0.0 || age > EpicenterMatchWindowSec) continue;
            double de = targetEastM - e.EastM, dn = targetNorthM - e.NorthM, distSq = de * de + dn * dn;
            double maxR = Math.Max(EpicenterMinMatchRadiusM, e.BlastRadiusM * 2.5);
            if (distSq <= maxR * maxR && distSq < bestDistSq) { bestDistSq = distSq; bestIdx = i; }
        }
        if (bestIdx >= 0)
        {
            blastEastM = _blastRing[bestIdx].EastM;
            blastNorthM = _blastRing[bestIdx].NorthM;
            tntKg = _blastRing[bestIdx].EquivalentTntKg;
            return true;
        }
        blastEastM = 0.0; blastNorthM = 0.0; tntKg = 0.0;
        return false;
    }

    private void TickCollapseHooks(double dtSec)
    {
        double dt = Math.Clamp(double.IsFinite(dtSec) ? dtSec : 0.0, 0.0, 0.1);
        _collapseClockSec += dt;
        if (_blockMaskBlends.Count > 0) TickBlockMaskBlends((float)dt);
        if (_landmarkTransitions.Count > 0) TickLandmarkTransitions(dt);
    }

    // -------------------------------------------------------- L0/L1 building collapse hooks

    private void TryTriggerInstancedBuildingCollapse(
        Resident resident, CellGeometryBatch batch, in ResidentRecordRef rec, int recordIndex,
        Vector3 xAxis, Vector3 yAxis, Vector3 zAxis, Vector3 origin, Color paletteColour,
        DamagedMeshKind overlayKind, int overlaySlot, float scorchF)
    {
        if (_destructionAnimator is null || _visualProof) return;
        double worldE = resident.Centre.X + origin.X, worldN = resident.Centre.Y - origin.Z;
        if (!TryFindRecentEpicenter(worldE, worldN, out double blastE, out double blastN, out double tntKg)) return;

        ulong handoverId = RegisterOverlayReveal(batch, isExtruded: false, itemIndex: recordIndex, scorchF);
        if (handoverId != 0UL) WriteOverlayRevealCustom(batch, overlayKind, overlaySlot, scorchF, reveal01: 0.0f, flushNow: false);

        ResolveLinearPaletteColors(batch.Palette, paletteColour, out Color wallLin, out Color roofLin);
        CollapseTargetKind kind = StructureIdentity.IsChurchTower(rec.CanonicalId)
            ? CollapseTargetKind.RadarOrTower
            : (rec.Archetype is 4 or 7 ? CollapseTargetKind.BuildingIndustrial : CollapseTargetKind.BuildingResidential);

        var spec = new BuildingCollapseSpec
        {
            HandoverId = handoverId, TargetKind = kind, EastM = worldE, NorthM = worldN, BaseYM = origin.Y,
            LengthM = MathF.Max(2.0f, xAxis.Length()), WidthM = MathF.Max(2.0f, zAxis.Length()),
            HeightM = MathF.Max(2.5f, MathF.Abs(yAxis.Y)), YawRad = MathF.Atan2(-xAxis.Z, xAxis.X),
            WallColorLinear = wallLin, RoofColorLinear = roofLin, Scorch01 = scorchF,
            BlastEastM = blastE, BlastNorthM = blastN, EquivalentTntKg = tntKg,
            Seed = rec.CanonicalId, RenderBodyProxy = true,
        };
        _destructionAnimator.QueueWaveTriggeredCollapse(in spec);
    }

    private void TryTriggerExtrudedBuildingCollapse(
        Resident resident, CellGeometryBatch batch, in ResidentExtrudedSlice slice, int extrudedIndex,
        Color paletteColour, DamagedMeshKind overlayKind, int overlaySlot, float scorchF)
    {
        if (_destructionAnimator is null || _visualProof) return;
        double worldE = resident.Centre.X + slice.CentreEastOffset, worldN = resident.Centre.Y + slice.CentreNorthOffset;
        if (!TryFindRecentEpicenter(worldE, worldN, out double blastE, out double blastN, out double tntKg)) return;

        ulong handoverId = RegisterOverlayReveal(batch, isExtruded: true, itemIndex: extrudedIndex, scorchF);
        if (handoverId != 0UL) WriteOverlayRevealCustom(batch, overlayKind, overlaySlot, scorchF, reveal01: 0.0f, flushNow: false);

        ResolveLinearPaletteColors(batch.Palette, paletteColour, out Color wallLin, out Color roofLin);
        var spec = new BuildingCollapseSpec
        {
            HandoverId = handoverId,
            TargetKind = slice.Archetype is 4 or 7 ? CollapseTargetKind.BuildingIndustrial : CollapseTargetKind.BuildingResidential,
            EastM = worldE, NorthM = worldN, BaseYM = slice.BaseY,
            LengthM = MathF.Max(2.5f, slice.Length), WidthM = MathF.Max(2.5f, slice.Width),
            HeightM = MathF.Max(2.5f, slice.BodyTop), YawRad = slice.Yaw,
            WallColorLinear = wallLin, RoofColorLinear = roofLin, Scorch01 = scorchF,
            BlastEastM = blastE, BlastNorthM = blastN, EquivalentTntKg = tntKg,
            Seed = slice.CanonicalId, RenderBodyProxy = true,
        };
        _destructionAnimator.QueueWaveTriggeredCollapse(in spec);
    }

    private ulong RegisterOverlayReveal(CellGeometryBatch batch, bool isExtruded, int itemIndex, float scorch)
    {
        int freeIdx = -1;
        for (int i = 0; i < MaxActiveOverlayReveals; i++)
            if (!_overlayReveals[i].Active) { freeIdx = i; break; }
        if (freeIdx < 0) { FinalizeOverlayReveal(ref _overlayReveals[0]); freeIdx = 0; }

        ulong id = _nextHandoverId++;
        if (_nextHandoverId == 0UL) _nextHandoverId = 1UL;
        _overlayReveals[freeIdx] = new ActiveOverlayReveal
        {
            Active = true, HandoverId = id, Batch = batch, IsExtruded = isExtruded, ItemIndex = itemIndex, Scorch = scorch,
        };
        return id;
    }

    private void OnAnimatorBuildingReveal(ulong handoverId, float reveal01)
    {
        for (int i = 0; i < MaxActiveOverlayReveals; i++)
        {
            ref ActiveOverlayReveal r = ref _overlayReveals[i];
            if (!r.Active || r.HandoverId != handoverId) continue;
            ApplyOverlayReveal(in r, reveal01);
            return;
        }
    }

    private void OnAnimatorCollapseCompleted(ulong handoverId)
    {
        for (int i = 0; i < MaxActiveOverlayReveals; i++)
            if (_overlayReveals[i].Active && _overlayReveals[i].HandoverId == handoverId)
            {
                FinalizeOverlayReveal(ref _overlayReveals[i]);
                return;
            }
        foreach (PendingLandmarkTransition t in _landmarkTransitions.Values)
            if (t.HandoverId == handoverId) { t.HandoverDone = true; return; }
    }

    private static void ApplyOverlayReveal(in ActiveOverlayReveal r, float reveal01)
    {
        if (r.Batch?.DamageIndex is not { } idx) return;
        DamagedMeshKind kind; int slot;
        if (r.IsExtruded) idx.GetExtrudedState(r.ItemIndex, out _, out _, out kind, out slot);
        else idx.GetRecordState(r.ItemIndex, out _, out _, out kind, out slot);
        if (kind != DamagedMeshKind.None && slot >= 0) WriteOverlayRevealCustom(r.Batch, kind, slot, r.Scorch, reveal01, flushNow: true);
    }

    private static void FinalizeOverlayReveal(ref ActiveOverlayReveal r)
    {
        ApplyOverlayReveal(in r, 1.0f);
        r.Active = false;
        r.Batch = null;
    }

    private static void WriteOverlayRevealCustom(
        CellGeometryBatch batch, DamagedMeshKind kind, int slot, float scorch, float reveal01, bool flushNow)
    {
        DamageOverlayLayer? layer = batch.Overlays[(int)kind];
        if (layer is null || slot < 0 || slot >= layer.Count) return;

        float r01 = Math.Clamp(reveal01, 0.0f, 1.0f);
        float z = r01 >= 0.999f ? 0.0f : (1.0f - r01);
        float w = r01 >= 0.999f ? 0.0f : -(0.85f * (1.0f - r01) + 0.01f);
        int oo = slot * FloatsPerInstance;
        layer.Buffer[oo + 17] = scorch;
        layer.Buffer[oo + 18] = z;
        layer.Buffer[oo + 19] = w;
        if (flushNow)
        {
            RenderingServer.MultimeshSetBuffer(layer.MultiMeshRid, layer.Buffer);
            layer.Dirty = false;
        }
        else
        {
            layer.Dirty = true;
        }
    }

    private static void ResolveLinearPaletteColors(PaletteSet palette, Color encoded, out Color wallLin, out Color roofLin)
    {
        wallLin = LookupLinear(palette.Data.Walls, Math.Clamp((int)(encoded.R * 15.0f + 0.5f), 0, 15), new Color(0.26f, 0.24f, 0.21f, 1.0f));
        roofLin = LookupLinear(palette.Data.Roofs, Math.Clamp((int)(encoded.G * 15.0f + 0.5f), 0, 15), new Color(0.15f, 0.13f, 0.13f, 1.0f));
    }

    private static Color LookupLinear(float[][] source, int idx, Color fallback) =>
        idx >= 0 && idx < source.Length && source[idx].Length >= 3
            ? new Color(MathF.Pow(Math.Clamp(source[idx][0], 0f, 1f), 2.2f),
                MathF.Pow(Math.Clamp(source[idx][1], 0f, 1f), 2.2f),
                MathF.Pow(Math.Clamp(source[idx][2], 0f, 1f), 2.2f), 1.0f)
            : fallback;

    // --------------------------------------------------- L2 block mask blend + spire collapse

    private void PrepareBlockMaskSmoothBlend(BlockGeometryBatch batch, int blockX, int blockY)
    {
        if (_visualProof) return;
        bool liveUpdate = batch.HasMaskApplied;
        if (!liveUpdate)
        {
            double minE = blockX * _blockSize - 250.0, maxE = (blockX + 1) * _blockSize + 250.0;
            double minN = blockY * _blockSize - 250.0, maxN = (blockY + 1) * _blockSize + 250.0;
            for (int i = 0; i < MaxBlastEpicenterRing; i++)
            {
                ref readonly BlastEpicenterEntry e = ref _blastRing[i];
                if (e.Valid && (_collapseClockSec - e.RecordedTimeSec) <= EpicenterMatchWindowSec
                    && e.EastM >= minE && e.EastM <= maxE && e.NorthM >= minN && e.NorthM <= maxN)
                { liveUpdate = true; break; }
            }
        }
        if (!liveUpdate) return;

        if (!_blockMaskBlends.TryGetValue(batch, out BlockMaskBlendState? state))
            _blockMaskBlends[batch] = state = new BlockMaskBlendState();

        if (batch.MaskBytes is not null)
            Buffer.BlockCopy(batch.MaskBytes, 0, state.PrevBytes, 0, StructureBlockDamageMask.MaskByteCount);
        else
            Array.Clear(state.PrevBytes, 0, state.PrevBytes.Length);

        if (state.PrevImage is null)
        {
            state.PrevImage = Image.CreateFromData(StructureBlockDamageMask.MaskSize, StructureBlockDamageMask.MaskSize, false, Image.Format.R8, state.PrevBytes);
            state.PrevTexture = ImageTexture.CreateFromImage(state.PrevImage);
        }
        else
        {
            state.PrevImage.SetData(StructureBlockDamageMask.MaskSize, StructureBlockDamageMask.MaskSize, false, Image.Format.R8, state.PrevBytes);
            state.PrevTexture!.Update(state.PrevImage);
        }
        state.ElapsedSec = 0.0f;
        state.Active = true;
    }

    private void ApplyBlockMaskSmoothBlendUniforms(BlockGeometryBatch batch)
    {
        if (batch.DamagedMaterial is null) return;
        if (_blockMaskBlends.TryGetValue(batch, out BlockMaskBlendState? s) && s.Active && s.PrevTexture is not null)
        {
            batch.DamagedMaterial.SetShaderParameter(ParamHasPrevDamageMask, true);
            batch.DamagedMaterial.SetShaderParameter(ParamPrevBlockDamageMask, s.PrevTexture);
            batch.DamagedMaterial.SetShaderParameter(ParamBlockDamageBlend, 0.0f);
        }
    }

    private void TickBlockMaskBlends(float dt)
    {
        _blockBlendPruneScratch.Clear();
        foreach ((BlockGeometryBatch batch, BlockMaskBlendState state) in _blockMaskBlends)
        {
            if (batch.DamagedMaterial is null || !IsInstanceValid(batch.DamagedMaterial))
            {
                state.Dispose();
                _blockBlendPruneScratch.Add(batch);
                continue;
            }
            if (!state.Active) continue;
            state.ElapsedSec += dt;
            float t = Math.Clamp(state.ElapsedSec / BlockMaskBlendDurationSec, 0.0f, 1.0f);
            batch.DamagedMaterial.SetShaderParameter(ParamBlockDamageBlend, t * t * (3.0f - 2.0f * t));
            if (t >= 1.0f)
            {
                batch.DamagedMaterial.SetShaderParameter(ParamHasPrevDamageMask, false);
                batch.DamagedMaterial.SetShaderParameter(ParamBlockDamageBlend, 1.0f);
                state.Active = false;
            }
        }
        for (int i = 0; i < _blockBlendPruneScratch.Count; i++) _blockMaskBlends.Remove(_blockBlendPruneScratch[i]);
    }

    private void TryTriggerL2TowerCollapse(BlockGeometryBatch batch, int blockX, int blockY, BlockTowerRef tower)
    {
        if (_destructionAnimator is null || _visualProof) return;
        double worldE = blockX * _blockSize + tower.EastInBlockM, worldN = blockY * _blockSize + tower.NorthInBlockM;
        if (!TryFindRecentEpicenter(worldE, worldN, out double blastE, out double blastN, out double tntKg)) return;

        int o = tower.Slot * FloatsPerInstance;
        ReadBufferInstance(batch.RoofBuffers[tower.Roof], o, out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis, out Vector3 origin, out Color colour);
        if (yAxis.LengthSquared() < 1e-4f) return;

        ResolveLinearPaletteColors(batch.Palette, colour, out Color wallLin, out Color roofLin);
        var spec = new BuildingCollapseSpec
        {
            HandoverId = 0UL, TargetKind = CollapseTargetKind.RadarOrTower, EastM = worldE, NorthM = worldN, BaseYM = origin.Y,
            LengthM = MathF.Max(3.5f, xAxis.Length()), WidthM = MathF.Max(3.5f, zAxis.Length()),
            HeightM = MathF.Max(14.0f, MathF.Abs(yAxis.Y) + batch.RoofBuffers[tower.Roof][o + 16]),
            YawRad = MathF.Atan2(-xAxis.Z, xAxis.X), WallColorLinear = wallLin, RoofColorLinear = roofLin,
            Scorch01 = 0.72f, BlastEastM = blastE, BlastNorthM = blastN, EquivalentTntKg = tntKg,
            Seed = tower.CanonicalId, RenderBodyProxy = true,
        };
        _destructionAnimator.QueueWaveTriggeredCollapse(in spec);
    }

    // --------------------------------------------------- Non-vanishing landmark collapse

    private void BeginNonVanishingLandmarkTransition(Landmark landmark, BuildingDamageFlags flags, byte scorchByte)
    {
        float scorchF = StructureDestructionMapping.ScorchFactor(flags);
        if (flags.Stage == DamageStage.Light && landmark.Model is not null && landmark.Node is not null)
        {
            ApplyLandmarkLightScorchInPlace(landmark, scorchF);
            landmark.AppliedStage = flags.Stage;
            landmark.AppliedScorch = scorchByte;
            landmark.AppliedBreach = flags.BreachVariant;
            return;
        }

        bool wantsGlb = TryResolveAuthoredGlbTarget(landmark, out _, out string? targetPath, out _)
            && targetPath is not null && !_failedModelPaths.Contains(targetPath);
        bool canAnimate = !_visualProof && _destructionAnimator is not null && flags.Stage >= DamageStage.Gutted
            && TryFindRecentEpicenter(landmark.Centre.X, landmark.Centre.Y, out double blastE, out double blastN, out double tntKg);

        if (!canAnimate && !wantsGlb)
        {
            ClearPendingLandmarkTransition(landmark.Key);
            ResetLandmarkVisual(landmark);
            BuildLandmark(landmark, preloadedScene: null, allowSyncLoad: false);
            return;
        }

        var trans = new PendingLandmarkTransition
        {
            Landmark = landmark, IsAnimated = canAnimate, IsAuthoredGlb = wantsGlb,
            TargetGlbPath = targetPath, GlbReady = !wantsGlb,
            InitialNodePos = landmark.Node?.Position ?? Vector3.Zero,
            InitialNodeBasis = landmark.Node?.Basis ?? Basis.Identity,
        };
        if (wantsGlb && targetPath is not null) PrefetchLandmarkRuinGlb(trans, targetPath);

        if (canAnimate && landmark.Node is not null)
        {
            TryFindRecentEpicenter(landmark.Centre.X, landmark.Centre.Y, out blastE, out blastN, out tntKg);
            double footR = ComputeLandmarkFootprintRadius(landmark), heightM = Math.Max(8.0, landmark.Height);
            trans.Plan = TargetCollapseModel.PlanCollapse(
                CollapseTargetKind.Landmark, landmark.Centre.X, landmark.Centre.Y, heightM, footR, blastE, blastN, tntKg, landmark.Key);

            double groundY = _map.HeightAt(landmark.Centre.X, landmark.Centre.Y);
            Vector3 blastWorld = Globe is { } globe ? PositionOnGlobe(globe, new Vec3(blastE, blastN, groundY)) : new Vector3((float)blastE, (float)groundY, (float)-blastN);
            Vector3 blastLocal = landmark.Node.Transform.AffineInverse() * blastWorld;
            float modeF = trans.Plan.Mode == TargetCollapseMode.TowerTopple ? 2.0f : (trans.Plan.Mode == TargetCollapseMode.Pancake ? 1.0f : 0.0f);
            SetLandmarkCollapseShaderParams(landmark, 0.0f, blastLocal, modeF);

            ulong handoverId = _nextHandoverId++;
            if (_nextHandoverId == 0UL) _nextHandoverId = 1UL;
            trans.HandoverId = handoverId;
            var spec = new BuildingCollapseSpec
            {
                HandoverId = handoverId, TargetKind = CollapseTargetKind.Landmark,
                EastM = landmark.Centre.X, NorthM = landmark.Centre.Y, BaseYM = groundY,
                LengthM = (float)(footR * 1.8), WidthM = (float)(footR * 1.5), HeightM = (float)heightM,
                WallColorLinear = new Color(0.28f, 0.26f, 0.22f, 1.0f), RoofColorLinear = new Color(0.15f, 0.14f, 0.14f, 1.0f),
                Scorch01 = scorchF, BlastEastM = blastE, BlastNorthM = blastN, EquivalentTntKg = tntKg,
                Seed = landmark.Key, RenderBodyProxy = false,
            };
            _destructionAnimator!.QueueWaveTriggeredCollapse(in spec);
        }

        _landmarkTransitions[landmark.Key] = trans;
    }

    private void TickLandmarkTransitions(double dt)
    {
        _landmarkSwapScratch.Clear();
        foreach ((ulong key, PendingLandmarkTransition trans) in _landmarkTransitions)
        {
            Landmark lm = trans.Landmark;
            if (!lm.Built || lm.Node is null || !IsInstanceValid(lm.Node)) { _landmarkSwapScratch.Add(key); continue; }
            if (trans.IsAuthoredGlb && !trans.GlbReady && trans.TargetGlbPath is not null) PollLandmarkRuinGlb(trans, trans.TargetGlbPath);

            bool readyToSwap = trans.GlbReady || trans.GlbFailed;
            if (trans.IsAnimated)
            {
                trans.ElapsedSec += dt;
                TargetCollapseSample sample = TargetCollapseModel.EvaluateCollapse(in trans.Plan, trans.ElapsedSec);
                if (lm.Model is not null) SetLandmarkCollapseProgress(lm, (float)sample.NormalizedProgress01);
                else
                {
                    Vector3 localShift = new((float)(trans.Plan.ImpulseDirEast * sample.LateralShiftM), -(float)sample.SinkOffsetM, -(float)(trans.Plan.ImpulseDirNorth * sample.LateralShiftM));
                    lm.Node.Position = trans.InitialNodePos + trans.InitialNodeBasis * localShift;
                    var localAxis = new Vector3((float)trans.Plan.ToppleAxisEast, 0.0f, -(float)trans.Plan.ToppleAxisNorth);
                    if (localAxis.LengthSquared() > 1e-4f && Math.Abs(sample.TiltAngleRad) > 1e-4)
                        lm.Node.Basis = trans.InitialNodeBasis * new Basis(localAxis.Normalized(), (float)sample.TiltAngleRad);
                }
                readyToSwap = readyToSwap && (trans.HandoverDone || trans.ElapsedSec >= trans.Plan.RuinRevealEndSec);
            }
            if (readyToSwap) _landmarkSwapScratch.Add(key);
        }

        for (int i = 0; i < _landmarkSwapScratch.Count; i++)
        {
            if (!_landmarkTransitions.Remove(_landmarkSwapScratch[i], out PendingLandmarkTransition? trans)) continue;
            Landmark lm = trans.Landmark;
            PackedScene? scene = trans.GlbFailed ? null : trans.LoadedRuinScene;
            ResetLandmarkVisual(lm);
            if (DistanceToFocus(lm.Centre) <= lm.BuildRadius + 4000.0)
                BuildLandmark(lm, preloadedScene: scene, allowSyncLoad: false);
        }
    }

    private void ClearPendingLandmarkTransition(ulong key) => _landmarkTransitions.Remove(key);

    private static void ApplyLandmarkLightScorchInPlace(Landmark landmark, float scorchF)
    {
        if (landmark.Near is { Mesh: ArrayMesh nm }) ApplyModelScorchMaterials(landmark.Near, nm, scorchF);
        if (landmark.Mid is { Mesh: ArrayMesh mm }) ApplyModelScorchMaterials(landmark.Mid, mm, scorchF);
        if (landmark.Coarse is { Mesh: ArrayMesh fm }) ApplyModelScorchMaterials(landmark.Coarse, fm, scorchF);
    }

    private static void SetLandmarkCollapseShaderParams(Landmark lm, float progress, Vector3 blastLocal, float mode)
    {
        static void Set(MeshInstance3D? mi, float p, Vector3 bl, float m)
        {
            if (mi is null || !IsInstanceValid(mi)) return;
            mi.SetInstanceShaderParameter(ParamCollapseProgress, p);
            mi.SetInstanceShaderParameter(ParamBlastOriginLocal, bl);
            mi.SetInstanceShaderParameter(ParamCollapseMode, m);
        }
        Set(lm.Near, progress, blastLocal, mode);
        Set(lm.Mid, progress, blastLocal, mode);
        Set(lm.Coarse, progress, blastLocal, mode);
    }

    private static void SetLandmarkCollapseProgress(Landmark lm, float progress)
    {
        if (lm.Near is not null && IsInstanceValid(lm.Near)) lm.Near.SetInstanceShaderParameter(ParamCollapseProgress, progress);
        if (lm.Mid is not null && IsInstanceValid(lm.Mid)) lm.Mid.SetInstanceShaderParameter(ParamCollapseProgress, progress);
        if (lm.Coarse is not null && IsInstanceValid(lm.Coarse)) lm.Coarse.SetInstanceShaderParameter(ParamCollapseProgress, progress);
    }

    private void PrefetchLandmarkRuinGlb(PendingLandmarkTransition trans, string path)
    {
        ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
        if (status == ResourceLoader.ThreadLoadStatus.Loaded)
        {
            trans.LoadedRuinScene = ResourceLoader.LoadThreadedGet(path) as PackedScene;
            trans.GlbReady = trans.LoadedRuinScene is not null;
            trans.GlbFailed = !trans.GlbReady;
            return;
        }
        if (status != ResourceLoader.ThreadLoadStatus.InProgress
            && ResourceLoader.LoadThreadedRequest(path, "PackedScene", false, ResourceLoader.CacheMode.Reuse) != Error.Ok)
        {
            trans.GlbFailed = true;
            _failedModelPaths.Add(path);
        }
    }

    private void PollLandmarkRuinGlb(PendingLandmarkTransition trans, string path)
    {
        ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
        if (status == ResourceLoader.ThreadLoadStatus.Loaded)
        {
            trans.LoadedRuinScene = ResourceLoader.LoadThreadedGet(path) as PackedScene;
            trans.GlbReady = trans.LoadedRuinScene is not null;
            trans.GlbFailed = !trans.GlbReady;
        }
        else if (status is ResourceLoader.ThreadLoadStatus.Failed or ResourceLoader.ThreadLoadStatus.InvalidResource)
        {
            trans.GlbFailed = true;
            _failedModelPaths.Add(path);
        }
    }

    private static double ComputeLandmarkFootprintRadius(Landmark lm)
    {
        double maxR2 = 64.0;
        for (int i = 0; i < lm.Ring.Length; i++)
        {
            double r2 = lm.Ring[i].X * lm.Ring[i].X + lm.Ring[i].Y * lm.Ring[i].Y;
            if (r2 > maxR2) maxR2 = r2;
        }
        return Math.Clamp(Math.Sqrt(maxR2), 6.0, 90.0);
    }
}
