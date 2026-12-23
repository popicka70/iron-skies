using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Deterministic animated collapse archetype selected for a struck structure or facility (Spec 0088 / ADR-0042).</summary>
public enum TargetCollapseMode : byte
{
    Pancake = 0,
    DirectionalTopple = 1,
    RoofShear = 2,
    HingedSpanBuckle = 3,
    DamMonolithCalve = 4,
    TowerTopple = 5,
    TankLidLaunch = 6,
}

/// <summary>Target structural class used to select collapse mode, duration, and debris cadence.</summary>
public enum CollapseTargetKind : byte
{
    BuildingResidential = 0,
    BuildingIndustrial = 1,
    Landmark = 2,
    BridgeSpan = 3,
    DamBay = 4,
    CrackingTower = 5,
    OilTank = 6,
    RadarOrTower = 7,
    BunkerOrHardened = 8,
}

/// <summary>Immutable deterministic collapse plan for one struck target (Spec 0088 Phase 3 Step 12; SI double, 0 B alloc).</summary>
public readonly struct TargetCollapsePlan
{
    public TargetCollapseMode Mode { get; init; }
    public CollapseTargetKind TargetKind { get; init; }
    public double DurationSec { get; init; }
    public double ImpulseDirEast { get; init; }
    public double ImpulseDirNorth { get; init; }
    public double ToppleAxisEast { get; init; }
    public double ToppleAxisNorth { get; init; }
    public double ImpulseStrength { get; init; }
    public double TargetHeightM { get; init; }
    public double MaxSinkM { get; init; }
    public double MaxTiltRad { get; init; }
    public double DustCurtainPeakSec { get; init; }
    public double RuinRevealStartSec { get; init; }
    public double RuinRevealEndSec { get; init; }
    public int RoofSlabCount { get; init; }
    public int ChunkCount { get; init; }
}

/// <summary>Instantaneous collapse proxy pose and dust-handover weights at elapsed time <c>t</c>.</summary>
public readonly struct TargetCollapseSample
{
    public double NormalizedProgress01 { get; init; }
    public double SinkOffsetM { get; init; }
    public double LateralShiftM { get; init; }
    public double TiltAngleRad { get; init; }
    public double SquashY { get; init; }
    public double RuinReveal01 { get; init; }
    public double DustCurtainIntensity01 { get; init; }
    public bool IsComplete { get; init; }
}

/// <summary>Ballistic trajectory descriptor for a shearing roof slab, launched tank lid, or dam monolith.</summary>
public readonly struct CollapsePieceTrajectory
{
    public double StartOffsetEastM { get; init; }
    public double StartOffsetNorthM { get; init; }
    public double StartOffsetUpM { get; init; }
    public double VelEastMs { get; init; }
    public double VelNorthMs { get; init; }
    public double VelUpMs { get; init; }
    public double PitchRateRadS { get; init; }
    public double RollRateRadS { get; init; }
    public double YawRateRadS { get; init; }
    public double GroundLevelOffsetM { get; init; }
    public double ImpactTimeSec { get; init; }
    public double ImpactSpeedMs { get; init; }
}

/// <summary>Evaluated ballistic piece pose at elapsed time <c>t</c> (clamped on ground/water, never hangs).</summary>
public readonly struct CollapsePiecePose
{
    public double OffsetEastM { get; init; }
    public double OffsetNorthM { get; init; }
    public double OffsetUpM { get; init; }
    public double PitchRad { get; init; }
    public double RollRad { get; init; }
    public double YawRad { get; init; }
    public bool HasImpacted { get; init; }
    public double ImpactSpeedMs { get; init; }
}

/// <summary>Deterministic buckle-and-plunge plan for one hinged bridge half-span (0° -> 75° under gravity).</summary>
public readonly struct HingedSpanCollapsePlan
{
    public double HalfSpanLengthM { get; init; }
    public double DeckHeightAboveSurfaceM { get; init; }
    public double ShearAngleRad { get; init; }
    public double ShearTimeSec { get; init; }
    public double ShearAngularRateRadS { get; init; }
    public double PlungeImpactSec { get; init; }
    public double PlungeSpeedMs { get; init; }
    public double DustCurtainPeakSec { get; init; }
}

/// <summary>Instantaneous pose of a collapsing hinged bridge half-span at elapsed time <c>t</c>.</summary>
public readonly struct HingedSpanSample
{
    public double HingeAngleRad { get; init; }
    public double DropOffsetM { get; init; }
    public double TipDropM { get; init; }
    public bool HasShearedFree { get; init; }
    public bool HasPlunged { get; init; }
    public double PlungeSpeedMs { get; init; }
}

/// <summary>
/// Engine-free, deterministic, zero-allocation target collapse kinematics core (Spec 0088 Phase 3 Step 12 / ADR-0042).
/// Drives animated collapse for buildings, landmarks, hinged bridge half-spans, calving dam monoliths,
/// radar/cracking towers, and BLEVE tank lids using <see cref="double"/> and <see cref="DeterministicMath"/>.
/// </summary>
public static class TargetCollapseModel
{
    public const double GravityMs2 = 9.80665;
    public const double MinDurationSec = 0.8;
    public const double MaxDurationSec = 3.5;
    public const double HingedSpanShearAngleDeg = 75.0;
    public const double HingedSpanShearAngleRad = HingedSpanShearAngleDeg * DeterministicMath.DegToRad;

    /// <summary>Computes deterministic collapse mode, duration (0.8..3.5 s), blast-away impulse, and dust-curtain handover timing.</summary>
    public static TargetCollapsePlan PlanCollapse(
        CollapseTargetKind targetKind,
        double targetEastM, double targetNorthM, double targetHeightM, double targetFootprintRadiusM,
        double blastEastM, double blastNorthM, double equivalentTntKg, ulong seed)
    {
        double h = DeterministicMath.Clamp(double.IsFinite(targetHeightM) ? targetHeightM : 10.0, 2.5, 160.0);
        double footprint = DeterministicMath.Clamp(double.IsFinite(targetFootprintRadiusM) ? targetFootprintRadiusM : 6.0, 1.5, 80.0);
        double tnt = double.IsFinite(equivalentTntKg) && equivalentTntKg > 0.0 ? equivalentTntKg : 100.0;

        ComputeBlastAwayDirection(targetEastM, targetNorthM, blastEastM, blastNorthM, seed, out double dirE, out double dirN, out double distM);
        double cbrtW = DeterministicMath.Pow(tnt, 1.0 / 3.0);
        double scaledDist = distM / DeterministicMath.Max(1.0, cbrtW);
        double impulse = DeterministicMath.Clamp(3.6 / (0.65 + scaledDist * 0.22), 0.25, 4.0);
        double u0 = HashUnit(seed ^ 0x9E37_79B9_7F4A_7C15UL);
        double u1 = HashUnit(seed ^ 0xBF58_476D_1CE4_E5B9UL);

        TargetCollapseMode mode = SelectMode(targetKind, h, footprint, distM, impulse, u0);
        double duration = ComputeDurationSec(mode, targetKind, h, impulse, u1);
        double maxTilt = mode switch
        {
            TargetCollapseMode.TowerTopple => (78.0 + 10.0 * u0) * DeterministicMath.DegToRad,
            TargetCollapseMode.DirectionalTopple => (32.0 + 26.0 * DeterministicMath.Clamp(impulse * 0.35, 0.2, 1.0)) * DeterministicMath.DegToRad,
            TargetCollapseMode.RoofShear => (8.0 + 10.0 * u0) * DeterministicMath.DegToRad,
            TargetCollapseMode.Pancake => (4.0 + 7.0 * u0) * DeterministicMath.DegToRad,
            TargetCollapseMode.TankLidLaunch => (10.0 + 12.0 * u0) * DeterministicMath.DegToRad,
            _ => 18.0 * DeterministicMath.DegToRad,
        };
        double maxSink = mode switch
        {
            TargetCollapseMode.Pancake => h * 0.84,
            TargetCollapseMode.DirectionalTopple => h * 0.62,
            TargetCollapseMode.RoofShear => h * 0.45,
            TargetCollapseMode.TowerTopple => h * 0.18,
            TargetCollapseMode.TankLidLaunch => h * 0.52,
            _ => h * 0.60,
        };
        double peakFrac = mode switch
        {
            TargetCollapseMode.TowerTopple => 0.74,
            TargetCollapseMode.TankLidLaunch => 0.55,
            TargetCollapseMode.HingedSpanBuckle => 0.68,
            _ => 0.62,
        };

        int slabCount = mode switch
        {
            TargetCollapseMode.RoofShear => 3 + (int)(u1 * 1.99),
            TargetCollapseMode.Pancake or TargetCollapseMode.DirectionalTopple => 2 + (int)(u0 * 2.99),
            TargetCollapseMode.TankLidLaunch => 1,
            _ => 0,
        };
        int chunkCount = targetKind switch
        {
            CollapseTargetKind.BunkerOrHardened => 10 + (int)(u0 * 6.0),
            CollapseTargetKind.Landmark => 10 + (int)(u1 * 5.0),
            CollapseTargetKind.BuildingIndustrial => 8 + (int)(u0 * 6.0),
            CollapseTargetKind.BuildingResidential => 6 + (int)(u1 * 6.0),
            _ => 6 + (int)(u0 * 5.0),
        };

        return new TargetCollapsePlan
        {
            Mode = mode,
            TargetKind = targetKind,
            DurationSec = duration,
            ImpulseDirEast = dirE,
            ImpulseDirNorth = dirN,
            ToppleAxisEast = -dirN,
            ToppleAxisNorth = dirE,
            ImpulseStrength = impulse,
            TargetHeightM = h,
            MaxSinkM = maxSink,
            MaxTiltRad = maxTilt,
            DustCurtainPeakSec = duration * peakFrac,
            RuinRevealStartSec = duration * DeterministicMath.Max(0.28, peakFrac - 0.18),
            RuinRevealEndSec = duration * DeterministicMath.Min(0.95, peakFrac + 0.16),
            RoofSlabCount = slabCount,
            ChunkCount = chunkCount,
        };
    }

    /// <summary>Evaluates building/tower/facility collapse progress and dust handover at <paramref name="elapsedSec"/>.</summary>
    public static TargetCollapseSample EvaluateCollapse(in TargetCollapsePlan plan, double elapsedSec)
    {
        if (plan.DurationSec <= 0.0 || !double.IsFinite(elapsedSec) || elapsedSec <= 0.0)
        {
            return new TargetCollapseSample { SquashY = 1.0 };
        }

        double p = DeterministicMath.Clamp(elapsedSec / plan.DurationSec, 0.0, 1.0);
        double grav = p * p;
        double smooth = p * p * (3.0 - 2.0 * p);

        double sink, tilt, squash, lateral;
        switch (plan.Mode)
        {
            case TargetCollapseMode.TowerTopple:
                tilt = plan.MaxTiltRad * DeterministicMath.Pow(p, 2.35);
                sink = plan.MaxSinkM * DeterministicMath.Pow(p, 3.0);
                squash = 1.0;
                lateral = plan.ImpulseStrength * 0.45 * smooth;
                break;
            case TargetCollapseMode.DirectionalTopple:
                tilt = plan.MaxTiltRad * DeterministicMath.Pow(p, 1.85);
                sink = plan.MaxSinkM * grav;
                squash = DeterministicMath.Lerp(1.0, 0.42, grav);
                lateral = DeterministicMath.Clamp(plan.ImpulseStrength * 0.95, 0.4, 3.8) * smooth;
                break;
            case TargetCollapseMode.RoofShear:
                tilt = plan.MaxTiltRad * smooth;
                sink = plan.MaxSinkM * grav;
                squash = DeterministicMath.Lerp(1.0, 0.55, grav);
                lateral = DeterministicMath.Clamp(plan.ImpulseStrength * 0.65, 0.2, 2.4) * smooth;
                break;
            case TargetCollapseMode.TankLidLaunch:
                tilt = plan.MaxTiltRad * smooth;
                sink = plan.MaxSinkM * grav;
                squash = DeterministicMath.Lerp(1.0, 0.28, grav);
                lateral = plan.ImpulseStrength * 0.35 * smooth;
                break;
            default:
                tilt = plan.MaxTiltRad * smooth;
                sink = plan.MaxSinkM * grav;
                squash = DeterministicMath.Lerp(1.0, 0.18, grav);
                lateral = plan.ImpulseStrength * 0.30 * smooth;
                break;
        }

        double revealSpan = DeterministicMath.Max(0.05, plan.RuinRevealEndSec - plan.RuinRevealStartSec);
        double rRaw = DeterministicMath.Clamp((elapsedSec - plan.RuinRevealStartSec) / revealSpan, 0.0, 1.0);
        double ruinReveal = rRaw * rRaw * (3.0 - 2.0 * rRaw);

        double dust;
        if (elapsedSec <= plan.DustCurtainPeakSec)
        {
            double rise = DeterministicMath.Clamp(elapsedSec / DeterministicMath.Max(0.05, plan.DustCurtainPeakSec), 0.0, 1.0);
            dust = DeterministicMath.Sin(rise * DeterministicMath.HalfPi);
        }
        else
        {
            double tailSpan = DeterministicMath.Max(0.25, plan.DurationSec * 1.35 - plan.DustCurtainPeakSec);
            double decay = DeterministicMath.Clamp((elapsedSec - plan.DustCurtainPeakSec) / tailSpan, 0.0, 1.0);
            dust = DeterministicMath.Cos(decay * DeterministicMath.HalfPi);
        }

        return new TargetCollapseSample
        {
            NormalizedProgress01 = p,
            SinkOffsetM = sink,
            LateralShiftM = lateral,
            TiltAngleRad = tilt,
            SquashY = squash,
            RuinReveal01 = ruinReveal,
            DustCurtainIntensity01 = DeterministicMath.Clamp(dust, 0.0, 1.0),
            IsComplete = elapsedSec >= plan.DurationSec,
        };
    }

    /// <summary>Computes buckle (0° -> 75° under gravity), shear release, and plunge impact timing for one hinged bridge half-span.</summary>
    public static HingedSpanCollapsePlan ComputeHingedSpanPlan(
        double halfSpanLengthM, double deckHeightAboveSurfaceM, double blastImpulseStrength = 1.0)
    {
        double len = DeterministicMath.Clamp(double.IsFinite(halfSpanLengthM) ? halfSpanLengthM : 14.0, 4.0, 90.0);
        double deckH = DeterministicMath.Clamp(double.IsFinite(deckHeightAboveSurfaceM) ? deckHeightAboveSurfaceM : 12.0, 1.5, 120.0);
        double imp = DeterministicMath.Clamp(double.IsFinite(blastImpulseStrength) ? blastImpulseStrength : 1.0, 0.25, 4.0);

        double alphaEff = (1.5 * GravityMs2 / len) * 0.72 * (0.9 + 0.18 * imp);
        double shearTime = DeterministicMath.Clamp(
            DeterministicMath.Sqrt(2.0 * HingedSpanShearAngleRad / DeterministicMath.Max(0.15, alphaEff)), 0.55, 2.40);
        double shearOmega = alphaEff * shearTime;
        double tipDropAtShear = len * DeterministicMath.Sin(HingedSpanShearAngleRad);
        double tipDownSpeedAtShear = len * shearOmega * DeterministicMath.Cos(HingedSpanShearAngleRad);

        double plungeSec, plungeSpeed;
        if (tipDropAtShear >= deckH)
        {
            double hitAngle = DeterministicMath.Asin(DeterministicMath.Clamp(deckH / len, 0.05, 1.0));
            plungeSec = DeterministicMath.Sqrt(2.0 * hitAngle / DeterministicMath.Max(0.15, alphaEff));
            plungeSpeed = len * (alphaEff * plungeSec) * DeterministicMath.Max(0.25, DeterministicMath.Cos(hitAngle));
        }
        else
        {
            double remDrop = deckH - tipDropAtShear;
            double v0 = DeterministicMath.Max(1.0, tipDownSpeedAtShear);
            double fallTime = (-v0 + DeterministicMath.Sqrt(v0 * v0 + 2.0 * GravityMs2 * remDrop)) / GravityMs2;
            plungeSec = shearTime + fallTime;
            plungeSpeed = v0 + GravityMs2 * fallTime;
        }

        return new HingedSpanCollapsePlan
        {
            HalfSpanLengthM = len,
            DeckHeightAboveSurfaceM = deckH,
            ShearAngleRad = HingedSpanShearAngleRad,
            ShearTimeSec = shearTime,
            ShearAngularRateRadS = shearOmega,
            PlungeImpactSec = plungeSec,
            PlungeSpeedMs = plungeSpeed,
            DustCurtainPeakSec = DeterministicMath.Clamp(plungeSec, 0.4, MaxDurationSec),
        };
    }

    /// <summary>Evaluates hinged bridge half-span angle (0° -> 75°) and free-fall plunge at <paramref name="elapsedSec"/>.</summary>
    public static HingedSpanSample EvaluateHingedSpan(in HingedSpanCollapsePlan plan, double elapsedSec)
    {
        if (plan.ShearTimeSec <= 0.0 || !double.IsFinite(elapsedSec) || elapsedSec <= 0.0)
        {
            return default;
        }

        bool plunged = elapsedSec >= plan.PlungeImpactSec;
        double tEval = plunged ? plan.PlungeImpactSec : elapsedSec;
        if (tEval <= plan.ShearTimeSec)
        {
            double frac = DeterministicMath.Clamp(tEval / plan.ShearTimeSec, 0.0, 1.0);
            double angle = plan.ShearAngleRad * frac * frac;
            return new HingedSpanSample
            {
                HingeAngleRad = angle,
                DropOffsetM = 0.0,
                TipDropM = DeterministicMath.Min(plan.HalfSpanLengthM * DeterministicMath.Sin(angle), plan.DeckHeightAboveSurfaceM),
                HasShearedFree = false,
                HasPlunged = plunged,
                PlungeSpeedMs = plunged ? plan.PlungeSpeedMs : 0.0,
            };
        }

        double postT = tEval - plan.ShearTimeSec;
        double v0 = plan.HalfSpanLengthM * plan.ShearAngularRateRadS * DeterministicMath.Cos(plan.ShearAngleRad);
        double tipAtShear = plan.HalfSpanLengthM * DeterministicMath.Sin(plan.ShearAngleRad);
        double maxDrop = DeterministicMath.Max(0.0, plan.DeckHeightAboveSurfaceM - tipAtShear);
        double clampedFall = DeterministicMath.Min(v0 * postT + 0.5 * GravityMs2 * postT * postT, maxDrop);
        return new HingedSpanSample
        {
            HingeAngleRad = plan.ShearAngleRad,
            DropOffsetM = clampedFall,
            TipDropM = DeterministicMath.Min(tipAtShear + clampedFall, plan.DeckHeightAboveSurfaceM),
            HasShearedFree = true,
            HasPlunged = plunged,
            PlungeSpeedMs = plunged ? plan.PlungeSpeedMs : 0.0,
        };
    }

    /// <summary>Computes downstream launch trajectory for one calving dam monolith block (<c>v ∝ sqrt(2 g h)</c>).</summary>
    public static CollapsePieceTrajectory ComputeDamMonolith(
        int blockIndex, int totalBlocks, double hydraulicHeadM, double bayWidthM,
        double downstreamDirEast, double downstreamDirNorth, double dropToRiverbedM, ulong seed)
    {
        double head = DeterministicMath.Clamp(double.IsFinite(hydraulicHeadM) ? hydraulicHeadM : 20.0, 2.0, 150.0);
        double width = DeterministicMath.Clamp(double.IsFinite(bayWidthM) ? bayWidthM : 14.0, 3.0, 80.0);
        double drop = DeterministicMath.Clamp(double.IsFinite(dropToRiverbedM) ? dropToRiverbedM : head, 2.0, 160.0);

        NormalizeHoriz(downstreamDirEast, downstreamDirNorth, 1.0, 0.0, out double dnE, out double dnN);
        double latE = -dnN, latN = dnE;
        ulong h = MixSeed(seed, (ulong)(blockIndex + 1));
        double u0 = HashUnit(h ^ 0xA24B_AED4_963E_E407UL);
        double u1 = HashUnit(h ^ 0x9FB2_1C65_1E98_DF25UL);
        double u2 = HashUnit(h ^ 0xD1B5_4A32_D192_ED03UL);

        double torricelli = DeterministicMath.Sqrt(2.0 * GravityMs2 * head);
        double launchSpeed = torricelli * (0.48 + 0.34 * u0);
        double spreadFrac = totalBlocks > 1 ? ((double)blockIndex / (totalBlocks - 1)) - 0.5 : 0.0;
        double latOffset = spreadFrac * width * 0.78 + (u1 - 0.5) * 1.8;
        double latSpeed = (spreadFrac * 0.45 + (u1 - 0.5) * 0.30) * launchSpeed;

        return BuildBallisticTrajectory(
            latE * latOffset, latN * latOffset, drop * (0.55 + 0.40 * u2),
            dnE * launchSpeed + latE * latSpeed, dnN * launchSpeed + latN * latSpeed, 1.5 + 0.18 * torricelli * u2,
            (u0 - 0.5) * 5.2, (u1 - 0.5) * 5.2, (u2 - 0.5) * 3.8, 0.0);
    }

    /// <summary>Computes skyward lid launch trajectory (25..45 m/s vertical) for an oil-tank BLEVE.</summary>
    public static CollapsePieceTrajectory ComputeTankLidLaunch(
        double tankHeightM, double blastDirEast, double blastDirNorth, double equivalentTntKg, ulong seed)
    {
        double h = DeterministicMath.Clamp(double.IsFinite(tankHeightM) ? tankHeightM : 12.0, 3.0, 45.0);
        double tnt = DeterministicMath.Clamp(double.IsFinite(equivalentTntKg) ? equivalentTntKg : 1200.0, 50.0, 8000.0);
        NormalizeHoriz(blastDirEast, blastDirNorth, 1.0, 0.0, out double dirE, out double dirN);

        double u0 = HashUnit(seed ^ 0x517C_C1B7_2722_0A95UL);
        double u1 = HashUnit(seed ^ 0x2545_F491_4F6C_DD1DUL);
        double yieldFrac = DeterministicMath.Clamp((DeterministicMath.Pow(tnt, 1.0 / 3.0) - 4.0) / 14.0, 0.0, 1.0);
        double vUp = DeterministicMath.Clamp(25.0 + 14.0 * yieldFrac + 6.0 * u0, 25.0, 45.0);
        double vHoriz = 4.5 + 9.5 * u1;

        return BuildBallisticTrajectory(
            0.0, 0.0, h, dirE * vHoriz, dirN * vHoriz, vUp,
            2.2 + 3.4 * u0, (u1 - 0.5) * 6.0, (u0 - 0.5) * 3.0, 0.0);
    }

    /// <summary>Computes ballistic trajectory for one shearing roof slab or corrugated factory sheet.</summary>
    public static CollapsePieceTrajectory ComputeRoofSlabTrajectory(
        int slabIndex, int totalSlabs, in TargetCollapsePlan plan, ulong seed)
    {
        ulong h = MixSeed(seed, (ulong)(slabIndex + 17));
        double u0 = HashUnit(h ^ 0x6C62_272E_07BB_0142UL);
        double u1 = HashUnit(h ^ 0x94D0_49BB_1331_11EBUL);
        double spread = totalSlabs > 1 ? ((double)slabIndex / (totalSlabs - 1) - 0.5) * 1.4 : 0.0;
        double latE = -plan.ImpulseDirNorth, latN = plan.ImpulseDirEast;

        double fwdSpeed = DeterministicMath.Clamp((3.5 + 3.8 * plan.ImpulseStrength) * (0.75 + 0.5 * u0), 2.5, 22.0);
        double latSpeed = (spread + (u1 - 0.5) * 0.5) * fwdSpeed * 0.55;
        double upSpeed = DeterministicMath.Clamp(3.0 + 2.8 * plan.ImpulseStrength + 3.5 * u1, 2.5, 18.0);

        return BuildBallisticTrajectory(
            latE * spread * 2.0, latN * spread * 2.0, plan.TargetHeightM * 0.92,
            plan.ImpulseDirEast * fwdSpeed + latE * latSpeed, plan.ImpulseDirNorth * fwdSpeed + latN * latSpeed, upSpeed,
            (u0 - 0.5) * 7.0, (u1 - 0.5) * 7.0, (u0 + u1 - 1.0) * 4.5, 0.0);
    }

    /// <summary>Evaluates any ballistic piece (roof slab, tank lid, dam monolith) at <paramref name="elapsedSec"/>.</summary>
    public static CollapsePiecePose EvaluateBallisticPiece(in CollapsePieceTrajectory piece, double elapsedSec)
    {
        if (!double.IsFinite(elapsedSec) || elapsedSec <= 0.0)
        {
            return new CollapsePiecePose
            {
                OffsetEastM = piece.StartOffsetEastM,
                OffsetNorthM = piece.StartOffsetNorthM,
                OffsetUpM = piece.StartOffsetUpM,
            };
        }

        bool impacted = elapsedSec >= piece.ImpactTimeSec;
        double t = impacted ? piece.ImpactTimeSec : elapsedSec;
        double up = piece.StartOffsetUpM + piece.VelUpMs * t - 0.5 * GravityMs2 * t * t;
        if (impacted || up < piece.GroundLevelOffsetM) up = piece.GroundLevelOffsetM;

        return new CollapsePiecePose
        {
            OffsetEastM = piece.StartOffsetEastM + piece.VelEastMs * t,
            OffsetNorthM = piece.StartOffsetNorthM + piece.VelNorthMs * t,
            OffsetUpM = up,
            PitchRad = piece.PitchRateRadS * t,
            RollRad = piece.RollRateRadS * t,
            YawRad = piece.YawRateRadS * t,
            HasImpacted = impacted,
            ImpactSpeedMs = impacted ? piece.ImpactSpeedMs : 0.0,
        };
    }

    private static TargetCollapseMode SelectMode(
        CollapseTargetKind kind, double heightM, double footprintRadiusM, double blastDistM, double impulse, double u) =>
        kind switch
        {
            CollapseTargetKind.BridgeSpan => TargetCollapseMode.HingedSpanBuckle,
            CollapseTargetKind.DamBay => TargetCollapseMode.DamMonolithCalve,
            CollapseTargetKind.CrackingTower or CollapseTargetKind.RadarOrTower => TargetCollapseMode.TowerTopple,
            CollapseTargetKind.OilTank => TargetCollapseMode.TankLidLaunch,
            CollapseTargetKind.BunkerOrHardened => TargetCollapseMode.Pancake,
            CollapseTargetKind.BuildingIndustrial => (impulse >= 1.2 || u < 0.55) ? TargetCollapseMode.RoofShear : TargetCollapseMode.Pancake,
            CollapseTargetKind.Landmark => heightM > footprintRadiusM * 1.8
                ? TargetCollapseMode.TowerTopple
                : (blastDistM <= footprintRadiusM * 0.7 ? TargetCollapseMode.Pancake : TargetCollapseMode.DirectionalTopple),
            _ => blastDistM <= footprintRadiusM * 0.65
                ? TargetCollapseMode.Pancake
                : (u < 0.65 ? TargetCollapseMode.DirectionalTopple : TargetCollapseMode.RoofShear),
        };

    private static double ComputeDurationSec(
        TargetCollapseMode mode, CollapseTargetKind kind, double heightM, double impulse, double u)
    {
        double freeFallT = DeterministicMath.Sqrt(2.0 * heightM / GravityMs2);
        double raw = mode switch
        {
            TargetCollapseMode.TowerTopple => kind == CollapseTargetKind.CrackingTower
                ? DeterministicMath.Lerp(2.2, 3.5, DeterministicMath.Clamp((heightM - 15.0) / 45.0, 0.0, 1.0) * 0.7 + u * 0.3)
                : DeterministicMath.Clamp(1.1 + freeFallT * 0.55 + 0.3 * u, 1.1, 3.3),
            TargetCollapseMode.TankLidLaunch => DeterministicMath.Clamp(1.0 + 0.45 * u, 0.9, 1.8),
            TargetCollapseMode.RoofShear => DeterministicMath.Clamp(0.95 + freeFallT * 0.45 - 0.12 * impulse + 0.25 * u, MinDurationSec, 2.6),
            TargetCollapseMode.DirectionalTopple => DeterministicMath.Clamp(1.15 + freeFallT * 0.52 - 0.10 * impulse + 0.25 * u, 0.95, 3.2),
            _ => DeterministicMath.Clamp(0.85 + freeFallT * 0.48 - 0.12 * impulse + 0.20 * u, MinDurationSec, 2.8),
        };
        return DeterministicMath.Clamp(raw, MinDurationSec, MaxDurationSec);
    }

    private static CollapsePieceTrajectory BuildBallisticTrajectory(
        double startOffsetE, double startOffsetN, double startOffsetUp,
        double velE, double velN, double velUp,
        double pitchRate, double rollRate, double yawRate, double groundLevelOffsetM)
    {
        double h0 = DeterministicMath.Max(0.0, startOffsetUp - groundLevelOffsetM);
        double tImpact = (velUp + DeterministicMath.Sqrt(DeterministicMath.Max(0.0, velUp * velUp + 2.0 * GravityMs2 * h0))) / GravityMs2;
        if (tImpact < 0.05) tImpact = 0.05;
        double vUpImpact = velUp - GravityMs2 * tImpact;
        return new CollapsePieceTrajectory
        {
            StartOffsetEastM = startOffsetE,
            StartOffsetNorthM = startOffsetN,
            StartOffsetUpM = startOffsetUp,
            VelEastMs = velE,
            VelNorthMs = velN,
            VelUpMs = velUp,
            PitchRateRadS = pitchRate,
            RollRateRadS = rollRate,
            YawRateRadS = yawRate,
            GroundLevelOffsetM = groundLevelOffsetM,
            ImpactTimeSec = tImpact,
            ImpactSpeedMs = DeterministicMath.Sqrt(velE * velE + velN * velN + vUpImpact * vUpImpact),
        };
    }

    private static void ComputeBlastAwayDirection(
        double targetEastM, double targetNorthM, double blastEastM, double blastNorthM, ulong seed,
        out double dirEast, out double dirNorth, out double distM)
    {
        double de = targetEastM - blastEastM;
        double dn = targetNorthM - blastNorthM;
        distM = DeterministicMath.Sqrt(de * de + dn * dn);
        if (distM > 1e-4)
        {
            dirEast = de / distM;
            dirNorth = dn / distM;
            return;
        }

        double angle = HashUnit(seed ^ 0x3C6E_F372_FE94_F82BUL) * DeterministicMath.TwoPi;
        dirEast = DeterministicMath.Cos(angle);
        dirNorth = DeterministicMath.Sin(angle);
    }

    private static void NormalizeHoriz(double e, double n, double fallbackE, double fallbackN, out double outE, out double outN)
    {
        double len = DeterministicMath.Sqrt(e * e + n * n);
        if (len > 1e-6) { outE = e / len; outN = n / len; return; }
        outE = fallbackE;
        outN = fallbackN;
    }

    private static ulong MixSeed(ulong seed, ulong salt)
    {
        ulong z = seed ^ (salt * 0x9E37_79B9_7F4A_7C15UL);
        z = (z ^ (z >> 30)) * 0xBF58_476D_1CE4_E5B9UL;
        z = (z ^ (z >> 27)) * 0x94D0_49BB_1331_11EBUL;
        return z ^ (z >> 31);
    }

    private static double HashUnit(ulong x)
    {
        ulong z = MixSeed(x, 1UL);
        return (z >> 11) * (1.0 / 9007199254740992.0);
    }
}
