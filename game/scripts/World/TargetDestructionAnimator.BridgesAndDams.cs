using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Zero-allocation descriptor for one collapsing bridge span (spawns 2 hinged half-span assemblies).</summary>
public readonly struct BridgeSpanCollapseSpec
{
    public double StartEastM { get; init; }
    public double StartNorthM { get; init; }
    public double EndEastM { get; init; }
    public double EndNorthM { get; init; }
    public double DeckYM { get; init; }
    /// <summary>Pass <see cref="double.NaN"/> to auto-resolve ground/water surface via <see cref="IWaterSurfaceProvider"/>.</summary>
    public double SurfaceYM { get; init; }
    public bool SurfaceResolved { get; init; }
    public bool OverWater { get; init; }
    public float WidthM { get; init; }
    public float ThicknessM { get; init; }
    public bool IsMasonry { get; init; }
    public double BlastEastM { get; init; }
    public double BlastNorthM { get; init; }
    public double EquivalentTntKg { get; init; }
    public ulong Seed { get; init; }
}

/// <summary>Zero-allocation descriptor for one breaching dam bay (bomb breach or hydrostatic flank erosion).</summary>
public readonly struct DamBreachCollapseSpec
{
    public double BayCenterEastM { get; init; }
    public double BayCenterNorthM { get; init; }
    public double CrestYM { get; init; }
    public double RiverbedYM { get; init; }
    public double HydraulicHeadM { get; init; }
    public float BayWidthM { get; init; }
    public float WallThicknessM { get; init; }
    public double DownstreamDirEast { get; init; }
    public double DownstreamDirNorth { get; init; }
    public bool IsHydrostaticErosion { get; init; }
    public ulong Seed { get; init; }
    public Color ConcreteColorLinear { get; init; }
}

public sealed partial class TargetDestructionAnimator
{
    private struct BridgeSpanCollapseSlot
    {
        public bool Active, OverWater, PlungeHandled, IsMasonry;
        public HingedSpanCollapsePlan Plan;
        public double HingeAEastM, HingeANorthM, HingeBEastM, HingeBNorthM;
        public double DirEast, DirNorth, DeckYM, SurfaceYM, ElapsedSec, PostPlungeHoldSec;
        public float HalfSpanLenM, WidthM, ThicknessM, Seed01;
        public Color DeckColor, GirderColor;
        public TangentFrameCache FrameA, FrameB;
    }

    private struct DamBreachCollapseSlot
    {
        public bool Active;
        public double CenterEastM, CenterNorthM, CrestYM, RiverbedYM, HydraulicHeadM;
        public double DownstreamDirEast, DownstreamDirNorth, ElapsedSec, DurationSec;
        public float BayWidthM, SprayAccum;
    }

    private readonly BridgeSpanCollapseSlot[] _bridges = new BridgeSpanCollapseSlot[MaxBridgeSpanSlots];
    private readonly DamBreachCollapseSlot[] _dams = new DamBreachCollapseSlot[MaxDamBreachSlots];
    private int _activeBridgeCount, _activeDamCount;

    /// <summary>Queues a hinged bridge span collapse synchronized to shockwave arrival.</summary>
    public bool QueueBridgeSpanCollapse(in BridgeSpanCollapseSpec spec, double explicitDelaySec = -1.0)
    {
        double midE = (spec.StartEastM + spec.EndEastM) * 0.5, midN = (spec.StartNorthM + spec.EndNorthM) * 0.5;
        if (IsBeyondMaxCollapseDistance(midE, midN, spec.DeckYM, out _)) return false;

        double delay = explicitDelaySec;
        if (delay < 0.0)
        {
            double de = midE - spec.BlastEastM, dn = midN - spec.BlastNorthM;
            delay = DetonationFxModel.ComputeShockArrivalSec(Math.Sqrt(de * de + dn * dn), spec.EquivalentTntKg > 0.0 ? spec.EquivalentTntKg : 250.0);
        }

        if (delay <= 0.02) return TriggerBridgeSpanCollapse(in spec);
        EnqueueWaveSlot(QueuedWaveKind.BridgeSpan, delay, default, in spec, default);
        return true;
    }

    /// <summary>
    /// Spawns 2 hinged half-span girder/truss assemblies (<c>mode = 3</c>) via <see cref="TargetCollapseModel.ComputeHingedSpanPlan"/>
    /// that buckle <c>0° -&gt; 75°</c>, shear free, and plunge into water (linear splash curtain) or valley (dust boil).
    /// </summary>
    public bool TriggerBridgeSpanCollapse(in BridgeSpanCollapseSpec spec)
    {
        double midE = (spec.StartEastM + spec.EndEastM) * 0.5, midN = (spec.StartNorthM + spec.EndNorthM) * 0.5;
        if (_maxActiveCollapses <= 0 || IsBeyondMaxCollapseDistance(midE, midN, spec.DeckYM, out _)) return false;

        double dx = spec.EndEastM - spec.StartEastM, dn = spec.EndNorthM - spec.StartNorthM;
        double spanLen = Math.Sqrt(dx * dx + dn * dn);
        if (spanLen < 2.0) return false;

        double dirE = dx / spanLen, dirN = dn / spanLen, halfLen = Math.Clamp(spanLen * 0.5, 4.0, 90.0);
        double surfaceY = spec.SurfaceYM;
        bool overWater = spec.OverWater;
        if (!spec.SurfaceResolved || !double.IsFinite(surfaceY))
            ResolveSurfaceAt(midE, midN, spec.DeckYM - 10.0, out surfaceY, out overWater);

        double deckAbove = Math.Clamp(spec.DeckYM - surfaceY, 1.5, 120.0);
        double blastDist = Math.Sqrt((midE - spec.BlastEastM) * (midE - spec.BlastEastM) + (midN - spec.BlastNorthM) * (midN - spec.BlastNorthM));
        double cbrtW = Math.Pow(spec.EquivalentTntKg > 0.0 ? spec.EquivalentTntKg : 250.0, 1.0 / 3.0);
        double blastImpulse = Math.Clamp(3.2 / (0.65 + (blastDist / Math.Max(1.0, cbrtW)) * 0.22), 0.5, 3.5);

        HingedSpanCollapsePlan plan = TargetCollapseModel.ComputeHingedSpanPlan(halfLen, deckAbove, blastImpulse);
        int slotIdx = AllocateBridgeSlot();
        if (slotIdx < 0) return false;

        if (!_bridges[slotIdx].Active) _activeBridgeCount++;
        _bridges[slotIdx] = new BridgeSpanCollapseSlot
        {
            Active = true, Plan = plan, IsMasonry = spec.IsMasonry,
            HingeAEastM = spec.StartEastM, HingeANorthM = spec.StartNorthM,
            HingeBEastM = spec.EndEastM, HingeBNorthM = spec.EndNorthM,
            DirEast = dirE, DirNorth = dirN, DeckYM = spec.DeckYM, SurfaceYM = surfaceY, OverWater = overWater,
            HalfSpanLenM = (float)halfLen,
            WidthM = Math.Clamp(float.IsFinite(spec.WidthM) ? spec.WidthM : 9.0f, 3.5f, 32.0f),
            ThicknessM = Math.Clamp(float.IsFinite(spec.ThicknessM) ? spec.ThicknessM : 1.4f, 0.7f, 4.5f),
            DeckColor = spec.IsMasonry ? new Color(0.27f, 0.24f, 0.20f, 1.0f) : new Color(0.16f, 0.16f, 0.15f, 1.0f),
            GirderColor = spec.IsMasonry ? new Color(0.32f, 0.29f, 0.24f, 1.0f) : new Color(0.11f, 0.13f, 0.12f, 1.0f),
            Seed01 = (float)((spec.Seed & 0xFFFFUL) * (1.0 / 65536.0)),
            PostPlungeHoldSec = overWater ? 0.65 : 0.85,
        };

        EmitBridgeFractureSeamFx(in _bridges[slotIdx], midE, midN, spec.IsMasonry);
        return true;
    }

    /// <summary>
    /// Launches <c>6..10</c> irregular fractured concrete dam monolith slabs (<c>mode = 4</c>, <c>v ∝ sqrt(2 g h)</c>)
    /// via <see cref="TargetCollapseModel.ComputeDamMonolith"/> plus directional downstream whitewater blowout spray
    /// for both direct bomb breaches and hydrostatic flank erosion.
    /// </summary>
    public bool TriggerDamBreachCollapse(in DamBreachCollapseSpec spec)
    {
        if (_maxActiveCollapses <= 0 || IsBeyondMaxCollapseDistance(spec.BayCenterEastM, spec.BayCenterNorthM, spec.CrestYM, out _))
            return false;

        double dnE = spec.DownstreamDirEast, dnN = spec.DownstreamDirNorth;
        double dnLen = Math.Sqrt(dnE * dnE + dnN * dnN);
        if (dnLen > 1e-5) { dnE /= dnLen; dnN /= dnLen; } else { dnE = 1.0; dnN = 0.0; }

        double head = Math.Clamp(double.IsFinite(spec.HydraulicHeadM) ? spec.HydraulicHeadM : 22.0, 2.0, 150.0);
        double drop = Math.Clamp(spec.CrestYM - spec.RiverbedYM, 4.0, 160.0);
        float bayW = Math.Clamp(float.IsFinite(spec.BayWidthM) ? spec.BayWidthM : 14.0f, 4.0f, 60.0f);
        float wallT = Math.Clamp(float.IsFinite(spec.WallThicknessM) ? spec.WallThicknessM : 6.0f, 2.0f, 28.0f);
        Color concrete = spec.ConcreteColorLinear.A > 0.001f ? spec.ConcreteColorLinear : new Color(0.25f, 0.24f, 0.21f, 1.0f);

        int blockCount = _maxActiveCollapses <= 12 ? 6 : (spec.IsHydrostaticErosion ? 8 : 10);
        for (int i = 0; i < blockCount; i++)
        {
            CollapsePieceTrajectory traj = TargetCollapseModel.ComputeDamMonolith(i, blockCount, head, bayW, dnE, dnN, drop, spec.Seed);
            // Varied fractured slab/pillar shapes (wide broken wall slabs + jagged rubble chunks, not uniform dice).
            bool slabLike = (i % 3) != 0;
            float sx = Math.Clamp((bayW / blockCount) * (slabLike ? (1.8f + 0.8f * NextFloat()) : (0.9f + 0.5f * NextFloat())), 1.6f, 7.2f);
            float sy = Math.Clamp((float)(drop * (slabLike ? (0.07 + 0.06 * NextFloat()) : (0.14 + 0.10 * NextFloat()))), 1.1f, 5.5f);
            float sz = Math.Clamp(wallT * (0.40f + 0.45f * NextFloat()), 1.5f, 6.8f);
            float shade = 0.72f + 0.36f * NextFloat();
            SpawnBallisticPiece(new BallisticPieceSlot
            {
                OriginEastM = spec.BayCenterEastM, OriginNorthM = spec.BayCenterNorthM, BaseYM = spec.RiverbedYM,
                Trajectory = traj, PostImpactHoldSec = 0.75,
                SizeX = sx, SizeY = sy, SizeZ = sz,
                Mode = 4.0f, Seed = NextFloat(), Scorch = spec.IsHydrostaticErosion ? 0.14f : 0.34f,
                ColR = concrete.R * shade, ColG = concrete.G * shade, ColB = concrete.B * shade, Roughness = 0.94f,
                OverWater = true, WaterOrGroundYM = spec.RiverbedYM + 1.0,
            });
        }

        int damIdx = AllocateDamSlot();
        if (damIdx >= 0)
        {
            if (!_dams[damIdx].Active) _activeDamCount++;
            _dams[damIdx] = new DamBreachCollapseSlot
            {
                Active = true, CenterEastM = spec.BayCenterEastM, CenterNorthM = spec.BayCenterNorthM,
                CrestYM = spec.CrestYM, RiverbedYM = spec.RiverbedYM, HydraulicHeadM = head,
                DownstreamDirEast = dnE, DownstreamDirNorth = dnN, BayWidthM = bayW,
                DurationSec = spec.IsHydrostaticErosion ? 3.5 : 3.2,
            };
            EmitDamBlowoutSpray(in _dams[damIdx], burstCount: 8);
        }
        return true;
    }

    private void StepBridgesAndDams(
        double dt, double originE, double originN, long epoch, ref int proxyWritten, ref int activeCollapses)
    {
        if (_activeBridgeCount > 0)
        {
            int liveBr = 0;
            int remBr = _activeBridgeCount;
            for (int i = 0; i < MaxBridgeSpanSlots && remBr > 0; i++)
            {
                ref BridgeSpanCollapseSlot br = ref _bridges[i];
                if (!br.Active) continue;
                remBr--;

                br.ElapsedSec += dt;
                HingedSpanSample sample = TargetCollapseModel.EvaluateHingedSpan(in br.Plan, br.ElapsedSec);

                if (sample.HasPlunged && !br.PlungeHandled)
                {
                    br.PlungeHandled = true;
                    double midE = (br.HingeAEastM + br.HingeBEastM) * 0.5, midN = (br.HingeANorthM + br.HingeBNorthM) * 0.5;
                    SurfaceImpactCallback?.Invoke(midE, midN, br.SurfaceYM, (float)sample.PlungeSpeedMs, br.OverWater);
                    EmitBridgePlungeCurtain(in br);
                }

                if (br.ElapsedSec >= br.Plan.PlungeImpactSec + br.PostPlungeHoldSec) { br.Active = false; continue; }
                liveBr++;
                activeCollapses++;
                if (proxyWritten + 14 > MaxProxyInstances) continue;

                EnsureFrame(ref br.FrameA, br.HingeAEastM, br.HingeANorthM, br.DeckYM, originE, originN, epoch);
                EnsureFrame(ref br.FrameB, br.HingeBEastM, br.HingeBNorthM, br.DeckYM, originE, originN, epoch);

                float prog01 = (float)Math.Clamp(br.ElapsedSec / Math.Max(0.1, br.Plan.PlungeImpactSec), 0.0, 1.0);
                float sinkFade = br.ElapsedSec > br.Plan.PlungeImpactSec && br.PostPlungeHoldSec > 0.05
                    ? (float)Math.Clamp((br.ElapsedSec - br.Plan.PlungeImpactSec) / br.PostPlungeHoldSec, 0.0, 1.0)
                    : 0.0f;
                float extraSubmerge = br.OverWater ? sinkFade * (br.ThicknessM * 2.2f) : sinkFade * 0.4f;

                EmitHingedHalfSpan(in br, in br.FrameA, +1.0f, in sample, extraSubmerge, prog01, br.Seed01, ref proxyWritten);
                EmitHingedHalfSpan(in br, in br.FrameB, -1.0f, in sample, extraSubmerge, prog01, (br.Seed01 + 0.37f) % 1.0f, ref proxyWritten);
            }
            _activeBridgeCount = liveBr;
        }

        if (_activeDamCount > 0)
        {
            int liveDam = 0;
            int remDam = _activeDamCount;
            for (int i = 0; i < MaxDamBreachSlots && remDam > 0; i++)
            {
                ref DamBreachCollapseSlot d = ref _dams[i];
                if (!d.Active) continue;
                remDam--;
                d.ElapsedSec += dt;
                if (d.ElapsedSec >= d.DurationSec) { d.Active = false; continue; }
                liveDam++;
                activeCollapses++;
                d.SprayAccum += (float)dt;
                if (d.SprayAccum >= 0.18f) { d.SprayAccum = 0.0f; EmitDamBlowoutSpray(in d, burstCount: 3); }
            }
            _activeDamCount = liveDam;
        }
    }

    private void EmitHingedHalfSpan(
        in BridgeSpanCollapseSlot br, in TangentFrameCache frame, float dirSign, in HingedSpanSample sample,
        float extraSubmerge, float prog01, float seed01, ref int proxyWritten)
    {
        Vector3 spanAxis = (frame.EastAxis * (float)br.DirEast + frame.NorthAxis * (float)br.DirNorth) * dirSign;
        Vector3 acrossAxis = frame.EastAxis * (float)(-br.DirNorth * dirSign) + frame.NorthAxis * (float)(br.DirEast * dirSign);
        Vector3 upAxis = frame.UpAxis;

        // Standing fractured masonry pier abutment at the hinge end so the break-away reads unmistakably.
        float pierH = (float)Math.Clamp(br.DeckYM - br.SurfaceYM, 2.0, 60.0);
        Vector3 pierOrigin = frame.BasePos - upAxis * (pierH + br.ThicknessM * 0.6f) - spanAxis * 1.4f;
        WriteInstance(_proxyBuffer, ref proxyWritten, pierOrigin,
            acrossAxis * (br.WidthM * 1.10f), upAxis * pierH, spanAxis * 2.8f,
            0.28f, 0.26f, 0.23f, 0.94f, prog01 * 0.25f, 4.0f, seed01, 0.24f);

        // Rotate spanAxis downward by HingeAngleRad around acrossAxis (0° -> 75° gravity buckle).
        float cosA = MathF.Cos((float)sample.HingeAngleRad), sinA = MathF.Sin((float)sample.HingeAngleRad);
        Vector3 rotSpan = spanAxis * cosA - upAxis * sinA;
        Vector3 rotUp = upAxis * cosA + spanAxis * sinA;
        Vector3 hingePos = frame.BasePos - frame.UpAxis * (float)(sample.DropOffsetM + extraSubmerge);
        Vector3 deckOrigin = hingePos + rotSpan * (br.HalfSpanLenM * 0.5f) - rotUp * br.ThicknessM;

        // 1. Main roadway deck slab.
        WriteInstance(_proxyBuffer, ref proxyWritten, deckOrigin,
            acrossAxis * br.WidthM, rotUp * br.ThicknessM, rotSpan * br.HalfSpanLenM,
            br.DeckColor.R, br.DeckColor.G, br.DeckColor.B, 0.88f, prog01, 3.0f, seed01, 0.42f);

        // 2. Twin side steel truss chords / masonry parapet walls rising above the deck along both edges.
        float railH = br.IsMasonry ? 1.35f : Math.Clamp(br.HalfSpanLenM * 0.16f, 2.6f, 4.8f);
        float railThick = br.IsMasonry ? 0.55f : 0.48f;
        float sideOff = br.WidthM * 0.5f - railThick * 0.5f;
        for (int s = -1; s <= 1; s += 2)
        {
            Vector3 edgeBase = hingePos + rotSpan * (br.HalfSpanLenM * 0.5f) + acrossAxis * (sideOff * s);
            if (br.IsMasonry)
            {
                WriteInstance(_proxyBuffer, ref proxyWritten, edgeBase,
                    acrossAxis * railThick, rotUp * railH, rotSpan * br.HalfSpanLenM,
                    br.GirderColor.R, br.GirderColor.G, br.GirderColor.B, 0.92f, prog01, 3.0f, (seed01 + 0.17f) % 1.0f, 0.36f);
            }
            else
            {
                // Top truss chord beam + mid-span vertical truss post so the buckling steel girder silhouette is crisp.
                WriteInstance(_proxyBuffer, ref proxyWritten, edgeBase + rotUp * (railH - 0.55f),
                    acrossAxis * 0.55f, rotUp * 0.55f, rotSpan * (br.HalfSpanLenM * 0.96f),
                    br.GirderColor.R, br.GirderColor.G, br.GirderColor.B, 0.62f, prog01, 3.0f, (seed01 + 0.21f) % 1.0f, 0.38f);
                WriteInstance(_proxyBuffer, ref proxyWritten, edgeBase,
                    acrossAxis * 0.50f, rotUp * railH, rotSpan * 0.65f,
                    br.GirderColor.R, br.GirderColor.G, br.GirderColor.B, 0.62f, prog01, 3.0f, (seed01 + 0.53f) % 1.0f, 0.38f);
            }
        }
    }

    private void EmitBridgeFractureSeamFx(in BridgeSpanCollapseSlot br, double midE, double midN, bool isMasonry)
    {
        Color dust = isMasonry ? new Color(0.28f, 0.25f, 0.21f, 1.0f) : new Color(0.18f, 0.17f, 0.16f, 1.0f);
        for (int i = 0; i < 4; i++)
        {
            float lat = (i / 3.0f - 0.5f) * br.WidthM;
            SpawnDustPuff(new DustPuffSlot
            {
                OriginEastM = midE, OriginNorthM = midN, BaseYM = br.DeckYM,
                LocalPos = new Vector3((float)(-br.DirNorth * lat), 0.3f, (float)(br.DirEast * lat)),
                LocalVel = new Vector3((NextFloat() - 0.5f) * 3.0f, 1.4f + 1.8f * NextFloat(), (NextFloat() - 0.5f) * 3.0f),
                Lifetime = 1.8f + NextFloat() * 0.8f, StartScale = 2.8f, EndScale = 7.5f,
                Drag = 1.85f, Buoyancy = 0.25f, Opacity = 0.62f, Seed = NextFloat(), Kind = 1.0f,
                ColR = dust.R, ColG = dust.G, ColB = dust.B,
            });
        }

        int shards = _maxActiveCollapses <= 12 ? 3 : 6;
        double drop = Math.Max(2.0, br.DeckYM - br.SurfaceYM);
        for (int i = 0; i < shards; i++)
        {
            float vx = (NextFloat() - 0.5f) * 9.0f, vn = (NextFloat() - 0.5f) * 9.0f, vu = 1.5f + 4.5f * NextFloat();
            double tHit = Math.Max(0.15, (vu + Math.Sqrt(Math.Max(0.0, vu * vu + 2.0 * TargetCollapseModel.GravityMs2 * drop)))
                / TargetCollapseModel.GravityMs2);
            double vImpUp = vu - TargetCollapseModel.GravityMs2 * tHit;
            SpawnBallisticPiece(new BallisticPieceSlot
            {
                OriginEastM = midE, OriginNorthM = midN, BaseYM = br.SurfaceYM, PostImpactHoldSec = 0.35,
                Trajectory = new CollapsePieceTrajectory
                {
                    StartOffsetEastM = (NextFloat() - 0.5f) * br.WidthM * 0.8f, StartOffsetNorthM = (NextFloat() - 0.5f) * br.WidthM * 0.8f,
                    StartOffsetUpM = drop, VelEastMs = vx, VelNorthMs = vn, VelUpMs = vu,
                    PitchRateRadS = (NextFloat() - 0.5f) * 7.0f, RollRateRadS = (NextFloat() - 0.5f) * 7.0f, YawRateRadS = (NextFloat() - 0.5f) * 4.5f,
                    GroundLevelOffsetM = 0.0, ImpactTimeSec = tHit,
                    ImpactSpeedMs = Math.Sqrt(vx * vx + vn * vn + vImpUp * vImpUp),
                },
                SizeX = 0.7f + NextFloat() * 1.1f, SizeY = 0.4f + NextFloat() * 0.6f, SizeZ = 1.6f + NextFloat() * 2.6f,
                Mode = 3.0f, Seed = NextFloat(), Scorch = 0.42f,
                ColR = br.GirderColor.R, ColG = br.GirderColor.G, ColB = br.GirderColor.B, Roughness = 0.78f,
                OverWater = br.OverWater, WaterOrGroundYM = br.SurfaceYM,
            });
        }
    }

    private void EmitBridgePlungeCurtain(in BridgeSpanCollapseSlot br)
    {
        // Tight, waterline-hugging linear splash curtain or valley dust boil (never detached sky dots).
        int puffs = _maxActiveCollapses <= 12 ? 6 : 10;
        float speedFactor = Math.Clamp((float)br.Plan.PlungeSpeedMs / 18.0f, 0.55f, 1.75f);
        Color tint = br.OverWater ? new Color(0.76f, 0.81f, 0.85f, 1.0f) : new Color(0.27f, 0.23f, 0.18f, 1.0f);

        for (int i = 0; i < puffs; i++)
        {
            double frac = puffs > 1 ? 0.12 + 0.76 * ((double)i / (puffs - 1)) : 0.5;
            double e = br.HingeAEastM + (br.HingeBEastM - br.HingeAEastM) * frac;
            double n = br.HingeANorthM + (br.HingeBNorthM - br.HingeANorthM) * frac;
            float sideSign = (i & 1) == 0 ? 1.0f : -1.0f;
            float outSpd = (2.4f + 2.8f * NextFloat()) * speedFactor;
            SpawnDustPuff(new DustPuffSlot
            {
                OriginEastM = e, OriginNorthM = n, BaseYM = br.SurfaceYM,
                LocalPos = new Vector3((float)(-br.DirNorth * sideSign * br.WidthM * 0.25f), 0.5f, (float)(br.DirEast * sideSign * br.WidthM * 0.25f)),
                LocalVel = new Vector3((float)(-br.DirNorth * sideSign * outSpd),
                    (br.OverWater ? 5.2f : 3.0f) * speedFactor * (0.7f + 0.5f * NextFloat()),
                    (float)(br.DirEast * sideSign * outSpd)),
                Lifetime = br.OverWater ? (1.5f + NextFloat() * 0.8f) : (2.4f + NextFloat() * 1.0f),
                StartScale = Math.Clamp(br.WidthM * 0.42f, 3.0f, 8.5f),
                EndScale = Math.Clamp(br.WidthM * (br.OverWater ? 1.15f : 1.55f), 6.5f, 16.0f),
                Drag = br.OverWater ? 1.45f : 1.65f, Buoyancy = br.OverWater ? -4.8f : 0.25f,
                Opacity = br.OverWater ? 0.68f : 0.64f, Seed = NextFloat(), Kind = 1.0f,
                ColR = tint.R, ColG = tint.G, ColB = tint.B,
            });
        }
    }

    private void EmitDamBlowoutSpray(in DamBreachCollapseSlot d, int burstCount)
    {
        // Directional downstream whitewater breach torrent jetting out from the breached bay toward the riverbed.
        float jetSpd = (float)Math.Clamp(Math.Sqrt(2.0 * TargetCollapseModel.GravityMs2 * Math.Max(2.0, d.HydraulicHeadM)) * 0.62, 8.0, 26.0);
        double latE = -d.DownstreamDirNorth, latN = d.DownstreamDirEast;
        float breachH = (float)Math.Max(4.0, d.CrestYM - d.RiverbedYM);

        for (int i = 0; i < burstCount; i++)
        {
            float spread = (NextFloat() - 0.5f) * d.BayWidthM * 0.72f;
            float yRel = breachH * (0.18f + 0.48f * NextFloat());
            float fwdOff = 2.0f + 5.5f * NextFloat();
            float spd = jetSpd * (0.70f + 0.45f * NextFloat());
            SpawnDustPuff(new DustPuffSlot
            {
                OriginEastM = d.CenterEastM + latE * spread, OriginNorthM = d.CenterNorthM + latN * spread, BaseYM = d.RiverbedYM,
                LocalPos = new Vector3((float)(d.DownstreamDirEast * fwdOff), yRel, (float)(d.DownstreamDirNorth * fwdOff)),
                LocalVel = new Vector3((float)(d.DownstreamDirEast * spd + latE * spread * 0.30), 1.0f + 2.8f * NextFloat(), (float)(d.DownstreamDirNorth * spd + latN * spread * 0.30)),
                Lifetime = 1.7f + NextFloat() * 0.9f,
                StartScale = Math.Clamp(d.BayWidthM * 0.32f, 3.5f, 9.5f), EndScale = Math.Clamp(d.BayWidthM * 1.05f, 9.0f, 20.0f),
                Drag = 0.95f, Buoyancy = -4.2f, Opacity = 0.66f, Seed = NextFloat(), Kind = 1.0f,
                ColR = 0.72f, ColG = 0.78f, ColB = 0.83f,
            });
        }
    }

    private void ResolveSurfaceAt(double eastM, double northM, double fallbackY, out double surfaceY, out bool overWater)
    {
        overWater = false;
        double groundY = _map is not null ? _map.HeightAt(eastM, northM) : fallbackY;
        surfaceY = groundY;
        if (_map is IWaterSurfaceProvider wp && wp.TryGetWaterSurface(eastM, northM, out double wz) && double.IsFinite(wz) && wz >= groundY - 0.5)
        {
            surfaceY = wz;
            overWater = true;
        }
    }

    private int AllocateBridgeSlot()
    {
        if (TotalActivePrimaryCollapses() >= _maxActiveCollapses && !EvictFarthestOrOldestBuilding() && !EvictOldestBridgeOrDam()) return -1;
        for (int i = 0; i < MaxBridgeSpanSlots; i++) if (!_bridges[i].Active) return i;
        if (!EvictOldestBridgeOrDam()) return -1;
        for (int i = 0; i < MaxBridgeSpanSlots; i++) if (!_bridges[i].Active) return i;
        return -1;
    }

    private int AllocateDamSlot()
    {
        int oldest = 0;
        double maxAge = -1.0;
        for (int i = 0; i < MaxDamBreachSlots; i++)
        {
            if (!_dams[i].Active) return i;
            if (_dams[i].ElapsedSec > maxAge) { maxAge = _dams[i].ElapsedSec; oldest = i; }
        }
        if (_dams[oldest].Active) _activeDamCount = Math.Max(0, _activeDamCount - 1);
        _dams[oldest].Active = false;
        return oldest;
    }

    private bool EvictOldestBridgeOrDam()
    {
        if (_activeBridgeCount > 0)
        {
            int best = -1;
            double maxAge = -1.0;
            for (int i = 0; i < MaxBridgeSpanSlots; i++)
                if (_bridges[i].Active && _bridges[i].ElapsedSec > maxAge) { maxAge = _bridges[i].ElapsedSec; best = i; }
            if (best >= 0) { _bridges[best].Active = false; _activeBridgeCount = Math.Max(0, _activeBridgeCount - 1); return true; }
        }
        if (_activeDamCount > 0)
        {
            for (int i = 0; i < MaxDamBreachSlots; i++)
                if (_dams[i].Active) { _dams[i].Active = false; _activeDamCount = Math.Max(0, _activeDamCount - 1); return true; }
        }
        return false;
    }

    private int CountActiveBridgesAndDams() => _activeBridgeCount + _activeDamCount;

    private bool HasActiveBridgesOrDams() => _activeBridgeCount > 0 || _activeDamCount > 0;

    private void ResetBridgesAndDams() { Array.Clear(_bridges); Array.Clear(_dams); _activeBridgeCount = 0; _activeDamCount = 0; }
}
