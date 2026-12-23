using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game.World;

/// <summary>Zero-allocation descriptor for one animated building, spire, or landmark collapse.</summary>
public readonly struct BuildingCollapseSpec
{
    public ulong HandoverId { get; init; }
    public CollapseTargetKind TargetKind { get; init; }
    public double EastM { get; init; }
    public double NorthM { get; init; }
    public double BaseYM { get; init; }
    public float LengthM { get; init; }
    public float WidthM { get; init; }
    public float HeightM { get; init; }
    public float YawRad { get; init; }
    public Color WallColorLinear { get; init; }
    public Color RoofColorLinear { get; init; }
    public float Scorch01 { get; init; }
    public double BlastEastM { get; init; }
    public double BlastNorthM { get; init; }
    public double EquivalentTntKg { get; init; }
    public ulong Seed { get; init; }
    /// <summary>True for L0/L1/L2 proxies; false when an authored landmark animates via <c>collapse_progress</c>.</summary>
    public bool RenderBodyProxy { get; init; }
}

public sealed partial class TargetDestructionAnimator
{
    private struct BuildingCollapseSlot
    {
        public bool Active, RenderBodyProxy;
        public ulong HandoverId;
        public TargetCollapsePlan Plan;
        public double EastM, NorthM, BaseYM, ElapsedSec;
        public TangentFrameCache Frame;
        public float LengthM, WidthM, HeightM, YawRad, Scorch01, Seed01, DustEmitAccum, LastRevealSent;
        public Color WallColor, RoofColor;
    }

    private readonly BuildingCollapseSlot[] _buildings = new BuildingCollapseSlot[MaxBuildingSlots];
    private int _activeBuildingCount;

    /// <summary>Queues a building or landmark collapse synchronized to shockwave arrival (or immediate when close).</summary>
    public bool QueueWaveTriggeredCollapse(in BuildingCollapseSpec spec, double explicitDelaySec = -1.0)
    {
        if (IsBeyondMaxCollapseDistance(spec.EastM, spec.NorthM, spec.BaseYM, out _))
        {
            CompleteHandover(spec.HandoverId);
            return false;
        }

        double delay = explicitDelaySec;
        if (delay < 0.0)
        {
            double de = spec.EastM - spec.BlastEastM, dn = spec.NorthM - spec.BlastNorthM;
            double tnt = spec.EquivalentTntKg > 0.0 ? spec.EquivalentTntKg : 100.0;
            delay = DetonationFxModel.ComputeShockArrivalSec(Math.Sqrt(de * de + dn * dn), tnt);
        }

        if (delay <= 0.02) return TriggerBuildingCollapse(in spec);
        EnqueueWaveSlot(QueuedWaveKind.Building, delay, in spec, default, default);
        return true;
    }

    /// <summary>Immediately starts an animated building/spire/landmark collapse (0.8–3.5 s) with guaranteed handover.</summary>
    public bool TriggerBuildingCollapse(in BuildingCollapseSpec spec)
    {
        if (_maxActiveCollapses <= 0 || IsBeyondMaxCollapseDistance(spec.EastM, spec.NorthM, spec.BaseYM, out float distSq))
        {
            CompleteHandover(spec.HandoverId);
            return false;
        }

        int slotIdx = AllocateBuildingSlot();
        if (slotIdx < 0)
        {
            CompleteHandover(spec.HandoverId);
            return false;
        }

        float len = Math.Clamp(float.IsFinite(spec.LengthM) ? spec.LengthM : 10.0f, 2.0f, 160.0f);
        float wid = Math.Clamp(float.IsFinite(spec.WidthM) ? spec.WidthM : 8.0f, 2.0f, 160.0f);
        float height = Math.Clamp(float.IsFinite(spec.HeightM) ? spec.HeightM : 8.0f, 2.5f, 160.0f);
        double footprintRad = 0.5 * Math.Sqrt((double)len * len + (double)wid * wid);

        TargetCollapsePlan plan = TargetCollapseModel.PlanCollapse(
            spec.TargetKind, spec.EastM, spec.NorthM, height, footprintRad,
            spec.BlastEastM, spec.BlastNorthM, spec.EquivalentTntKg > 0.0 ? spec.EquivalentTntKg : 100.0, spec.Seed);

        Color wall = spec.WallColorLinear.A > 0.001f ? spec.WallColorLinear : new Color(0.28f, 0.25f, 0.21f, 1.0f);
        Color roof = spec.RoofColorLinear.A > 0.001f ? spec.RoofColorLinear : new Color(0.20f, 0.13f, 0.11f, 1.0f);

        // Keep masonry/roof scorch in the realistic soot range [0.12..0.56] (no midday glowing lava stripes).
        float clampedScorch = Math.Clamp(spec.Scorch01 * 0.62f, 0.12f, 0.56f);

        if (!_buildings[slotIdx].Active) _activeBuildingCount++;
        _buildings[slotIdx] = new BuildingCollapseSlot
        {
            Active = true, HandoverId = spec.HandoverId, Plan = plan,
            EastM = spec.EastM, NorthM = spec.NorthM, BaseYM = spec.BaseYM,
            LengthM = len, WidthM = wid, HeightM = height,
            YawRad = float.IsFinite(spec.YawRad) ? spec.YawRad : 0.0f,
            WallColor = wall, RoofColor = roof, Scorch01 = clampedScorch,
            Seed01 = (float)((spec.Seed & 0xFFFFUL) * (1.0 / 65536.0)),
            RenderBodyProxy = spec.RenderBodyProxy, LastRevealSent = -1.0f,
        };

        float lodScale = distSq > 2_250_000.0f ? 0.5f : 1.0f;
        SpawnBuildingRoofSlabsAndChunks(in _buildings[slotIdx], spec.Seed, lodScale);
        EmitBuildingDustBurst(in _buildings[slotIdx], initialBurst: true, lodScale);
        return true;
    }

    private void SpawnBuildingRoofSlabsAndChunks(in BuildingCollapseSlot b, ulong seed, float lodScale)
    {
        // 1. Shearing roof slabs (mode = 2 in structure_collapse.gdshader) in realistic roof-tile/slate tint.
        int slabCount = Math.Clamp((int)MathF.Round(b.Plan.RoofSlabCount * lodScale), 0, 4);
        for (int i = 0; i < slabCount; i++)
        {
            CollapsePieceTrajectory traj = TargetCollapseModel.ComputeRoofSlabTrajectory(
                i, slabCount, in b.Plan, seed ^ ((ulong)i * 0x9E37_79B9UL));
            SpawnBallisticPiece(new BallisticPieceSlot
            {
                OriginEastM = b.EastM, OriginNorthM = b.NorthM, BaseYM = b.BaseYM,
                Trajectory = traj, PostImpactHoldSec = 0.50,
                SizeX = Math.Clamp(b.LengthM * (0.30f + 0.12f * NextFloat()), 1.8f, 12.0f),
                SizeY = Math.Clamp(0.22f + 0.12f * NextFloat(), 0.18f, 0.40f),
                SizeZ = Math.Clamp(b.WidthM * (0.28f + 0.12f * NextFloat()), 1.8f, 10.0f),
                Mode = 2.0f, Seed = NextFloat(), Scorch = Math.Clamp(b.Scorch01 * 0.85f, 0.12f, 0.50f),
                ColR = b.RoofColor.R, ColG = b.RoofColor.G, ColB = b.RoofColor.B, Roughness = 0.88f,
                OverWater = false, WaterOrGroundYM = b.BaseYM,
            });
        }

        // 2. Tumbling masonry/timber fracture chunks (mode = 1) with muted soot (never orange lava).
        int rawChunks = Math.Min(b.Plan.ChunkCount, _maxActiveCollapses <= 16 ? 4 : 8);
        int chunkCount = Math.Max(2, (int)MathF.Round(rawChunks * lodScale));
        for (int i = 0; i < chunkCount; i++)
        {
            float ang = NextFloat() * MathF.Tau;
            float radial = (0.25f + 0.45f * NextFloat()) * MathF.Min(b.LengthM, b.WidthM);
            float spd = 2.4f + 4.8f * (float)Math.Clamp(b.Plan.ImpulseStrength * 0.5, 0.3, 1.6) * NextFloat();
            float vx = (float)b.Plan.ImpulseDirEast * spd * 0.65f + MathF.Cos(ang) * spd * 0.55f;
            float vn = (float)b.Plan.ImpulseDirNorth * spd * 0.65f + MathF.Sin(ang) * spd * 0.55f;
            float vu = 2.0f + 5.2f * NextFloat();
            double startUp = b.HeightM * (0.22 + 0.62 * NextFloat());
            double tHit = Math.Max(0.12, (vu + Math.Sqrt(Math.Max(0.0, vu * vu + 2.0 * TargetCollapseModel.GravityMs2 * startUp)))
                / TargetCollapseModel.GravityMs2);
            double vImpUp = vu - TargetCollapseModel.GravityMs2 * tHit;
            float sz = Math.Clamp(0.75f + NextFloat() * 1.25f, 0.65f, 2.4f);
            float shade = 0.82f + 0.30f * NextFloat();
            SpawnBallisticPiece(new BallisticPieceSlot
            {
                OriginEastM = b.EastM, OriginNorthM = b.NorthM, BaseYM = b.BaseYM, PostImpactHoldSec = 0.40,
                Trajectory = new CollapsePieceTrajectory
                {
                    StartOffsetEastM = MathF.Cos(ang) * radial, StartOffsetNorthM = MathF.Sin(ang) * radial, StartOffsetUpM = startUp,
                    VelEastMs = vx, VelNorthMs = vn, VelUpMs = vu,
                    PitchRateRadS = (NextFloat() - 0.5f) * 8.0f, RollRateRadS = (NextFloat() - 0.5f) * 8.0f, YawRateRadS = (NextFloat() - 0.5f) * 5.0f,
                    GroundLevelOffsetM = 0.0, ImpactTimeSec = tHit,
                    ImpactSpeedMs = Math.Sqrt(vx * vx + vn * vn + vImpUp * vImpUp),
                },
                SizeX = sz * (0.85f + 0.55f * NextFloat()), SizeY = sz * (0.45f + 0.40f * NextFloat()), SizeZ = sz * (0.80f + 0.50f * NextFloat()),
                Mode = 1.0f, Seed = NextFloat(), Scorch = Math.Clamp(b.Scorch01 * 0.90f, 0.15f, 0.52f),
                ColR = b.WallColor.R * shade, ColG = b.WallColor.G * shade, ColB = b.WallColor.B * shade, Roughness = 0.95f,
                OverWater = false, WaterOrGroundYM = b.BaseYM,
            });
        }
    }

    private void EmitBuildingDustBurst(in BuildingCollapseSlot b, bool initialBurst, float lodScale)
    {
        // Ground-hugging pulverized limestone/brick dust skirt around the collapsing foundation.
        float dustR = Math.Clamp(b.WallColor.R * 0.58f + 0.12f, 0.11f, 0.38f);
        float dustG = Math.Clamp(b.WallColor.G * 0.56f + 0.11f, 0.10f, 0.35f);
        float dustB = Math.Clamp(b.WallColor.B * 0.52f + 0.09f, 0.09f, 0.31f);
        float footR = Math.Clamp(0.5f * MathF.Max(b.LengthM, b.WidthM), 3.5f, 34.0f);
        int count = initialBurst
            ? Math.Max(4, (int)MathF.Round((b.Plan.TargetKind == CollapseTargetKind.Landmark ? 10 : 7) * lodScale))
            : Math.Max(2, (int)MathF.Round(3.0f * lodScale));

        for (int i = 0; i < count; i++)
        {
            float ang = (i / (float)Math.Max(1, count)) * MathF.Tau + NextFloat() * 0.65f;
            float r = footR * (0.45f + 0.55f * NextFloat());
            float outSpd = (initialBurst ? 5.2f : 3.2f) * (0.65f + 0.65f * NextFloat());
            float upSpd = (initialBurst ? 1.6f : 1.0f) + MathF.Min(b.HeightM * 0.06f, 1.8f) * NextFloat();
            float startS = Math.Clamp(footR * 0.65f + 2.8f, 4.2f, 18.0f);
            SpawnDustPuff(new DustPuffSlot
            {
                OriginEastM = b.EastM, OriginNorthM = b.NorthM, BaseYM = b.BaseYM,
                LocalPos = new Vector3(MathF.Cos(ang) * r, 0.6f + 1.4f * NextFloat(), MathF.Sin(ang) * r),
                LocalVel = new Vector3(
                    MathF.Cos(ang) * outSpd + (float)b.Plan.ImpulseDirEast * 1.6f, upSpd,
                    MathF.Sin(ang) * outSpd + (float)b.Plan.ImpulseDirNorth * 1.6f),
                Lifetime = (float)(b.Plan.DurationSec * 1.15 + 1.3 + NextFloat() * 1.1),
                StartScale = startS, EndScale = startS * (initialBurst ? 2.1f : 1.75f),
                Drag = 1.65f, Buoyancy = 0.22f, Opacity = initialBurst ? 0.78f : 0.62f,
                Seed = NextFloat(), Kind = 1.0f, ColR = dustR, ColG = dustG, ColB = dustB,
            });
        }
    }

    private void StepBuildings(
        double dt, double originE, double originN, long epoch, ref int proxyWritten, ref int activeCollapses)
    {
        if (_activeBuildingCount <= 0) return;
        int live = 0;
        int remaining = _activeBuildingCount;
        for (int i = 0; i < MaxBuildingSlots && remaining > 0; i++)
        {
            ref BuildingCollapseSlot b = ref _buildings[i];
            if (!b.Active) continue;
            remaining--;

            b.ElapsedSec += dt;
            TargetCollapseSample sample = TargetCollapseModel.EvaluateCollapse(in b.Plan, b.ElapsedSec);

            float reveal01 = (float)sample.RuinReveal01;
            if (b.HandoverId != 0UL && MathF.Abs(reveal01 - b.LastRevealSent) > 0.005f)
            {
                b.LastRevealSent = reveal01;
                BuildingRevealCallback?.Invoke(b.HandoverId, reveal01);
            }

            if (sample.DustCurtainIntensity01 > 0.25 && b.ElapsedSec < b.Plan.DurationSec * 0.90)
            {
                b.DustEmitAccum += (float)dt;
                if (b.DustEmitAccum >= 0.28f)
                {
                    b.DustEmitAccum = 0.0f;
                    EmitBuildingDustBurst(in b, initialBurst: false, lodScale: 0.7f);
                }
            }

            if (sample.IsComplete)
            {
                ulong doneId = b.HandoverId;
                b.Active = false;
                if (doneId != 0UL && b.LastRevealSent < 0.999f) BuildingRevealCallback?.Invoke(doneId, 1.0f);
                CompleteHandover(doneId);
                continue;
            }

            live++;
            activeCollapses++;
            if (!b.RenderBodyProxy || proxyWritten + 6 > MaxProxyInstances) continue;

            EnsureFrame(ref b.Frame, b.EastM, b.NorthM, b.BaseYM, originE, originN, epoch);
            EmitArchitecturalBuildingProxy(in b, in sample, reveal01, ref proxyWritten);
        }
        _activeBuildingCount = live;
    }

    private void EmitArchitecturalBuildingProxy(
        in BuildingCollapseSlot b, in TargetCollapseSample sample, float reveal01, ref int proxyWritten)
    {
        float prog01 = (float)sample.NormalizedProgress01;
        float bodySquash = (float)sample.SquashY * Math.Clamp(1.0f - MathF.Max(0.0f, reveal01 - 0.80f) * 3.5f, 0.08f, 1.0f);
        Vector3 pos = b.Frame.BasePos
            + b.Frame.EastAxis * (float)(b.Plan.ImpulseDirEast * sample.LateralShiftM)
            + b.Frame.NorthAxis * (float)(b.Plan.ImpulseDirNorth * sample.LateralShiftM)
            - b.Frame.UpAxis * (float)sample.SinkOffsetM;

        float cy = MathF.Cos(b.YawRad), sy = MathF.Sin(b.YawRad);
        Vector3 localX = b.Frame.EastAxis * cy + b.Frame.NorthAxis * sy;
        Vector3 localZ = b.Frame.EastAxis * sy - b.Frame.NorthAxis * cy;
        Vector3 localY = b.Frame.UpAxis;

        Vector3 toppleAxis = b.Frame.EastAxis * (float)b.Plan.ToppleAxisEast + b.Frame.NorthAxis * (float)b.Plan.ToppleAxisNorth;
        float tiltLen = toppleAxis.Length();
        if (tiltLen > 1e-4f && Math.Abs(sample.TiltAngleRad) > 1e-4)
        {
            var qTilt = new Quaternion(toppleAxis / tiltLen, (float)sample.TiltAngleRad);
            localX = qTilt * localX;
            localY = qTilt * localY;
            localZ = qTilt * localZ;
        }

        float shaderMode = b.Plan.Mode is TargetCollapseMode.DirectionalTopple or TargetCollapseMode.TowerTopple ? 1.0f : 0.0f;
        float scorch = Math.Clamp(b.Scorch01 + prog01 * 0.14f, 0.12f, 0.58f);
        float effH = b.HeightM * bodySquash;
        bool isTower = b.Plan.TargetKind is CollapseTargetKind.RadarOrTower or CollapseTargetKind.CrackingTower
            || (b.Plan.TargetKind == CollapseTargetKind.Landmark && b.HeightM > MathF.Max(b.LengthM, b.WidthM) * 1.45f);

        if (isTower)
        {
            // Multi-tier historic church tower / belfry + tapering slate spire crown (no plain grey monolith!).
            float shaftH = effH * 0.62f;
            float belfryH = effH * 0.18f;
            float spireH = effH * 0.24f;
            WriteInstance(_proxyBuffer, ref proxyWritten, pos,
                localX * b.LengthM, localY * shaftH, localZ * b.WidthM,
                b.WallColor.R, b.WallColor.G, b.WallColor.B, 0.90f, prog01, shaderMode, b.Seed01, scorch);

            // Cornice ledge + upper belfry stage.
            Vector3 belfryBase = pos + localY * (shaftH * 0.96f);
            WriteInstance(_proxyBuffer, ref proxyWritten, belfryBase,
                localX * (b.LengthM * 0.86f), localY * belfryH, localZ * (b.WidthM * 0.86f),
                b.WallColor.R * 0.90f, b.WallColor.G * 0.89f, b.WallColor.B * 0.87f, 0.90f,
                prog01, shaderMode, (b.Seed01 + 0.19f) % 1.0f, scorch);

            // 2-tier tapering dark slate spire crown shearing slightly off top as tower tilts.
            Vector3 spireBase = belfryBase + localY * (belfryH * 0.95f) + localX * (prog01 * prog01 * 0.8f);
            WriteInstance(_proxyBuffer, ref proxyWritten, spireBase,
                localX * (b.LengthM * 0.68f), localY * (spireH * 0.55f), localZ * (b.WidthM * 0.68f),
                b.RoofColor.R, b.RoofColor.G, b.RoofColor.B, 0.84f,
                prog01, 2.0f, (b.Seed01 + 0.43f) % 1.0f, scorch * 0.85f);
            WriteInstance(_proxyBuffer, ref proxyWritten, spireBase + localY * (spireH * 0.52f),
                localX * (b.LengthM * 0.34f), localY * (spireH * 0.55f), localZ * (b.WidthM * 0.34f),
                b.RoofColor.R * 0.92f, b.RoofColor.G * 0.92f, b.RoofColor.B * 0.95f, 0.82f,
                prog01, 2.0f, (b.Seed01 + 0.71f) % 1.0f, scorch * 0.85f);
        }
        else if (b.Plan.TargetKind == CollapseTargetKind.BuildingIndustrial)
        {
            // Industrial works hall + 3 pitched sawtooth roof bays buckling outward.
            float wallH = effH * 0.76f;
            WriteInstance(_proxyBuffer, ref proxyWritten, pos,
                localX * b.LengthM, localY * wallH, localZ * b.WidthM,
                b.WallColor.R, b.WallColor.G, b.WallColor.B, 0.91f, prog01, shaderMode, b.Seed01, scorch);

            const int bays = 3;
            float bayLen = b.LengthM / bays;
            float pitchRad = 0.42f + prog01 * 0.18f;
            float cp = MathF.Cos(pitchRad), sp = MathF.Sin(pitchRad);
            Vector3 bayDirX = localX * cp + localY * sp;
            Vector3 bayUp = localY * cp - localX * sp;
            for (int k = 0; k < bays; k++)
            {
                float offX = ((k + 0.5f) / bays - 0.5f) * b.LengthM;
                float dropY = prog01 * prog01 * (0.4f + 0.6f * ((k & 1) == 0 ? 1.0f : 0.4f));
                Vector3 bayPos = pos + localX * offX + localY * (wallH - dropY);
                WriteInstance(_proxyBuffer, ref proxyWritten, bayPos,
                    bayDirX * (bayLen * 1.06f), bayUp * 0.42f, localZ * (b.WidthM * 1.02f),
                    b.RoofColor.R, b.RoofColor.G, b.RoofColor.B, 0.84f,
                    prog01, 2.0f, (b.Seed01 + 0.23f * k) % 1.0f, scorch * 0.9f);
            }
        }
        else
        {
            // WW2 European residential/townhouse: masonry wall body + 2 pitched gable roof slopes + rubble plinth.
            float eaveH = effH * 0.74f;
            float roofRise = Math.Clamp(b.WidthM * 0.28f, 1.8f, 5.2f) * Math.Clamp(bodySquash, 0.35f, 1.0f);
            float halfSlope = MathF.Sqrt((b.WidthM * 0.52f) * (b.WidthM * 0.52f) + roofRise * roofRise);
            float basePitch = MathF.Atan2(roofRise, b.WidthM * 0.52f);

            WriteInstance(_proxyBuffer, ref proxyWritten, pos,
                localX * b.LengthM, localY * eaveH, localZ * b.WidthM,
                b.WallColor.R, b.WallColor.G, b.WallColor.B, 0.91f, prog01, shaderMode, b.Seed01, scorch);

            // Spreading ground rubble collar around the buckling base.
            float rubbleExpand = 1.04f + prog01 * 0.22f;
            WriteInstance(_proxyBuffer, ref proxyWritten, b.Frame.BasePos - b.Frame.UpAxis * 0.2f,
                localX * (b.LengthM * rubbleExpand), localY * MathF.Max(1.1f, eaveH * 0.22f), localZ * (b.WidthM * rubbleExpand),
                b.WallColor.R * 0.68f, b.WallColor.G * 0.66f, b.WallColor.B * 0.63f, 0.96f,
                prog01, 0.0f, (b.Seed01 + 0.61f) % 1.0f, Math.Clamp(scorch + 0.10f, 0.2f, 0.58f));

            // Two pitched roof halves (+Z and -Z slopes) buckling & parting along the ridge.
            for (int side = -1; side <= 1; side += 2)
            {
                float sgn = side;
                float pitch = basePitch + prog01 * prog01 * 0.28f;
                float cp = MathF.Cos(pitch), sp = MathF.Sin(pitch);
                Vector3 slopeZ = localZ * (cp * sgn) - localY * sp;
                Vector3 slopeUp = localY * cp + localZ * (sp * sgn);
                float ridgeSplit = prog01 * prog01 * 0.75f;
                Vector3 slopeCenter = pos + localY * (eaveH + roofRise * 0.50f)
                    + localZ * (sgn * (b.WidthM * 0.26f + ridgeSplit));
                WriteInstance(_proxyBuffer, ref proxyWritten, slopeCenter,
                    localX * (b.LengthM * 1.03f), slopeUp * 0.36f, slopeZ * halfSlope,
                    b.RoofColor.R, b.RoofColor.G, b.RoofColor.B, 0.86f,
                    prog01, 2.0f, (b.Seed01 + (side > 0 ? 0.31f : 0.67f)) % 1.0f, scorch * 0.85f);
            }
        }
    }

    private int AllocateBuildingSlot()
    {
        if (TotalActivePrimaryCollapses() >= _maxActiveCollapses && !EvictFarthestOrOldestBuilding() && !EvictOldestBridgeOrDam())
            return -1;
        int idx = FindFreeBuildingSlot();
        return idx >= 0 ? idx : (EvictFarthestOrOldestBuilding() ? FindFreeBuildingSlot() : -1);
    }

    private int FindFreeBuildingSlot()
    {
        for (int i = 0; i < MaxBuildingSlots; i++) if (!_buildings[i].Active) return i;
        return -1;
    }

    private bool EvictFarthestOrOldestBuilding()
    {
        int bestIdx = -1;
        double bestScore = -1.0;
        for (int i = 0; i < MaxBuildingSlots; i++)
        {
            ref readonly BuildingCollapseSlot b = ref _buildings[i];
            if (!b.Active) continue;
            double score = b.ElapsedSec * 500.0 + (_hasCameraPos && b.Frame.Valid ? b.Frame.BasePos.DistanceTo(_lastCameraRenderPos) : 0.0);
            if (score > bestScore) { bestScore = score; bestIdx = i; }
        }
        if (bestIdx < 0) return false;

        ulong handoverId = _buildings[bestIdx].HandoverId;
        _buildings[bestIdx].Active = false;
        _activeBuildingCount = Math.Max(0, _activeBuildingCount - 1);
        if (handoverId != 0UL) { BuildingRevealCallback?.Invoke(handoverId, 1.0f); CompleteHandover(handoverId); }
        return true;
    }

    private int CountActiveBuildings() => _activeBuildingCount;

    private bool HasActiveBuildings() => _activeBuildingCount > 0;

    private void ResetBuildings()
    {
        for (int i = 0; i < MaxBuildingSlots; i++)
        {
            if (!_buildings[i].Active) continue;
            ulong id = _buildings[i].HandoverId;
            _buildings[i].Active = false;
            if (id != 0UL) { BuildingRevealCallback?.Invoke(id, 1.0f); CompleteHandover(id); }
        }
        _activeBuildingCount = 0;
    }
}
