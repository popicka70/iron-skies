using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Target category framed by the Air-to-Air / Target Track cinema camera.
/// </summary>
public enum CinemaTargetKind
{
    None = 0,
    BomberFormation = 1,
    EnemyBandit = 2,
    StrikeTarget = 3,
}

/// <summary>
/// Pure value-type snapshot of the player aircraft pose in theatre ENU metres
/// (X = East, Y = North, Z = Up MSL) for cinema camera kinematics.
/// </summary>
public readonly record struct CinemaAircraftInput(
    Vec3 PositionEnu,
    Vec3 VelocityEnu,
    Vec3 ForwardEnu,
    Vec3 RightEnu,
    Vec3 UpEnu,
    double GroundHeightM);

/// <summary>
/// Pure value-type target snapshot in theatre ENU metres for Target Track framing.
/// </summary>
public readonly record struct CinemaTargetInput(
    bool HasTarget,
    Vec3 PositionEnu,
    CinemaTargetKind Kind)
{
    public static CinemaTargetInput None => default;
}

/// <summary>
/// Tunable parameters for the WW2 Fly-By cinema camera.
/// </summary>
public readonly record struct FlybyConfig(
    double LeadTimeSeconds,
    double LateralOffsetM,
    double VerticalOffsetM,
    double MinTerrainClearanceM,
    double ReplantBehindDistanceM,
    double MaxAnchorDistanceM,
    double MinLeadSpeedMs,
    double MaxLeadDistanceM,
    double FarFovDegrees,
    double CloseFovDegrees,
    double LookSmoothingTauSeconds)
{
    public static FlybyConfig Default => new(
        LeadTimeSeconds: 2.42,
        LateralOffsetM: 24.5,
        VerticalOffsetM: 4.0,
        MinTerrainClearanceM: 12.0,
        ReplantBehindDistanceM: 160.0,
        MaxAnchorDistanceM: 1500.0,
        MinLeadSpeedMs: 45.0,
        MaxLeadDistanceM: 420.0,
        FarFovDegrees: 36.5,
        CloseFovDegrees: 40.5,
        LookSmoothingTauSeconds: 0.02);
}

/// <summary>
/// Mutable zero-allocation state for the Fly-By cinema camera.
/// Anchor stays world-fixed in ENU (and thus Earth-fixed on the WGS84 globe across origin rebases).
/// </summary>
public struct FlybyState
{
    public bool Anchored;
    public Vec3 AnchorEnu;
    public Vec3 AnchorForwardEnu;
    public Vec3 SmoothedLookTargetEnu;
    public bool HasSmoothedLook;
    public int PassCount;
    public double CurrentFovDegrees;

    public void Reset()
    {
        Anchored = false;
        AnchorEnu = Vec3.Zero;
        AnchorForwardEnu = Vec3.UnitY;
        SmoothedLookTargetEnu = Vec3.Zero;
        HasSmoothedLook = false;
        PassCount = 0;
        CurrentFovDegrees = FlybyConfig.Default.FarFovDegrees;
    }
}

/// <summary>
/// Tunable parameters for the Air-to-Air / Target Track cinema camera.
/// </summary>
public readonly record struct TrackConfig(
    double BackDistanceM,
    double SideOffsetM,
    double UpOffsetM,
    double SoloBackDistanceM,
    double SoloSideOffsetM,
    double SoloUpOffsetM,
    double TargetLookBlend,
    double SoloLookAheadM,
    double MinTerrainClearanceM,
    double TargetFovDegrees,
    double SoloFovDegrees,
    double AxisSmoothingTauSeconds,
    double LookSmoothingTauSeconds)
{
    public static TrackConfig Default => new(
        BackDistanceM: 19.5,
        SideOffsetM: 7.8,
        UpOffsetM: 3.6,
        SoloBackDistanceM: 18.5,
        SoloSideOffsetM: 8.5,
        SoloUpOffsetM: 3.8,
        TargetLookBlend: 0.42,
        SoloLookAheadM: 8.0,
        MinTerrainClearanceM: 8.0,
        TargetFovDegrees: 54.0,
        SoloFovDegrees: 58.0,
        AxisSmoothingTauSeconds: 0.18,
        LookSmoothingTauSeconds: 0.08);
}

/// <summary>
/// Mutable zero-allocation state for the Target Track cinema camera.
/// Smooths camera &amp; look offsets relative to the player aircraft to eliminate airspeed lag
/// and floating-origin jitter.
/// </summary>
public struct TrackState
{
    public bool Initialized;
    public Vec3 SmoothedAxisEnu;
    public Vec3 SmoothedCamOffsetEnu;
    public Vec3 SmoothedLookOffsetEnu;
    public Vec3 SmoothedLookDirEnu;
    public bool HasSmoothedLookDir;
    public double CurrentFovDegrees;
    public double SideSign;

    public void Reset()
    {
        Initialized = false;
        SmoothedAxisEnu = Vec3.UnitY;
        SmoothedCamOffsetEnu = Vec3.Zero;
        SmoothedLookOffsetEnu = Vec3.Zero;
        SmoothedLookDirEnu = Vec3.UnitY;
        HasSmoothedLookDir = false;
        CurrentFovDegrees = TrackConfig.Default.TargetFovDegrees;
        SideSign = 1.0;
    }
}

/// <summary>
/// Mutable zero-allocation state for a fixed world-position spectator vantage camera.
/// </summary>
public struct FixedVantageState
{
    public bool Initialized;
    public Vec3 SmoothedLookTargetEnu;

    public void Reset()
    {
        Initialized = false;
        SmoothedLookTargetEnu = Vec3.Zero;
    }
}

/// <summary>
/// Output camera pose in theatre ENU metres plus FOV and status metadata.
/// </summary>
public readonly record struct CameraCinemaPose(
    Vec3 PositionEnu,
    Vec3 LookTargetEnu,
    Vec3 UpEnu,
    double FovDegrees,
    bool ReplantedThisFrame,
    bool HasActiveTarget,
    CinemaTargetKind TargetKind);

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation kinematics solver for WW2
/// Fly-By (F3) and Air-to-Air / Target Track (F4) cinema cameras in flat ENU and
/// round-Earth WGS84 (--globe) tangent frames.
/// </summary>
public static class CameraCinemaModel
{
    private const double Wgs84OneMinusE2 = 0.9933056200098587; // (b / a)^2
    private const double MinHorizontalSpeedMs = 5.0;
    private const double MinTargetDistanceSq = 16.0;
    private const double VerticalDotGuard = 0.96;

    /// <summary>Maximum angular slew rate of the Target Track framing axis (rad/s).</summary>
    public const double MaxTrackAxisAngularRateRadS = 1.6;

    /// <summary>Maximum angular slew rate of the Target Track camera look ray (rad/s).</summary>
    public const double MaxTrackLookAngularRateRadS = 2.2;

    /// <summary>Shared look-ray length (m) in both target and solo Track modes to prevent toggle jumps.</summary>
    public const double TrackLookRayLengthM = 200.0;

    /// <summary>Target distance (m) below which axis rotation begins damping to prevent close-pass whip.</summary>
    public const double TrackCloseOvershootRadiusM = 55.0;

    /// <summary>Target distance (m) below which axis rotation holds steady during a close overshoot.</summary>
    public const double TrackCloseOvershootHoldRadiusM = 12.0;

    /// <summary>Hysteresis distance ratio: a rival target must be closer than 0.72x the current target.</summary>
    public const double TrackTargetSwitchDistanceRatio = 0.72;

    /// <summary>Continuous time (s) a closer rival must beat the 0.72x threshold before switching.</summary>
    public const double TrackTargetSwitchHoldSeconds = 0.5;

    /// <summary>
    /// Evaluates distance-ratio + dwell-time hysteresis for Target Track switching.
    /// Zero-allocation and deterministic.
    /// </summary>
    public static bool UpdateTargetSwitchHysteresis(
        bool sameCandidateAsPending,
        double candidateDistanceM,
        double currentDistanceM,
        double deltaSeconds,
        ref double holdTimerSeconds)
    {
        if (!double.IsFinite(candidateDistanceM) || !double.IsFinite(currentDistanceM) || currentDistanceM <= 1e-6)
        {
            holdTimerSeconds = 0.0;
            return true;
        }

        if (candidateDistanceM >= currentDistanceM * TrackTargetSwitchDistanceRatio)
        {
            holdTimerSeconds = 0.0;
            return false;
        }

        double dt = SanitizeNonNegative(deltaSeconds, 0.0);
        holdTimerSeconds = sameCandidateAsPending ? holdTimerSeconds + dt : dt;
        if (holdTimerSeconds >= TrackTargetSwitchHoldSeconds)
        {
            holdTimerSeconds = 0.0;
            return true;
        }

        return false;
    }

    /// <summary>
    /// Returns true if the Fly-By camera has no valid anchor, the aircraft has passed
    /// more than <see cref="FlybyConfig.ReplantBehindDistanceM"/> behind the anchor along
    /// the original flight track, or the aircraft has strayed beyond
    /// <see cref="FlybyConfig.MaxAnchorDistanceM"/>.
    /// </summary>
    public static bool NeedsFlybyReplant(
        in FlybyState state,
        in CinemaAircraftInput aircraft,
        in FlybyConfig config)
    {
        if (!state.Anchored
            || !IsFiniteVec(state.AnchorEnu)
            || !IsFiniteVec(state.AnchorForwardEnu))
        {
            return true;
        }

        Vec3 pos = SanitizeVec(aircraft.PositionEnu, Vec3.Zero);
        Vec3 forward = NormalizeOrFallback(
            new Vec3(state.AnchorForwardEnu.X, state.AnchorForwardEnu.Y, 0.0),
            Vec3.UnitY);
        Vec3 rel = pos - state.AnchorEnu;
        double alongTrack = rel.X * forward.X + rel.Y * forward.Y;
        double replantBehind = SanitizePositive(config.ReplantBehindDistanceM, 160.0);
        if (alongTrack > replantBehind)
        {
            return true;
        }

        double maxDist = SanitizePositive(config.MaxAnchorDistanceM, 1500.0);
        return rel.LengthSquared > maxDist * maxDist;
    }

    /// <summary>
    /// Predicts the horizontal (East, North) coordinates where the next Fly-By camera
    /// anchor will be planted, allowing the host to sample exact terrain elevation at
    /// the anchor point with zero allocations before calling <see cref="StepFlyby"/>.
    /// </summary>
    public static (double East, double North) PredictFlybyAnchorHorizontal(
        in CinemaAircraftInput aircraft,
        int passCount,
        in FlybyConfig config)
    {
        Vec3 pos = SanitizeVec(aircraft.PositionEnu, Vec3.Zero);
        Vec3 vel = SanitizeVec(aircraft.VelocityEnu, Vec3.Zero);
        Vec3 fwd = SanitizeVec(aircraft.ForwardEnu, Vec3.UnitY);

        ResolveHorizontalTrack(vel, fwd, out Vec3 horizFwd, out double horizSpeed);
        Vec3 horizRight = new(horizFwd.Y, -horizFwd.X, 0.0);

        double leadTime = SanitizePositive(config.LeadTimeSeconds, 2.5);
        double minSpeed = SanitizePositive(config.MinLeadSpeedMs, 45.0);
        double maxLead = SanitizePositive(config.MaxLeadDistanceM, 420.0);
        double minLead = minSpeed * leadTime;
        if (minLead > maxLead)
        {
            minLead = maxLead;
        }

        double leadDist = Clamp(horizSpeed * leadTime, minLead, maxLead);
        double lateral = SanitizePositive(config.LateralOffsetM, 26.0);
        double sideSign = (passCount & 1) == 0 ? 1.0 : -1.0;

        double east = pos.X + horizFwd.X * leadDist + horizRight.X * (lateral * sideSign);
        double north = pos.Y + horizFwd.Y * leadDist + horizRight.Y * (lateral * sideSign);
        return (east, north);
    }

    /// <summary>
    /// Advances the Fly-By cinema camera one frame. Plants a stationary world-anchored ENU
    /// spectator camera ahead of the flight path, strictly clamps it above terrain by at
    /// least <see cref="FlybyConfig.MinTerrainClearanceM"/>, smoothly tracks the passing
    /// aircraft with telephoto FOV, and replants ahead once the aircraft passes behind.
    /// </summary>
    public static CameraCinemaPose StepFlyby(
        ref FlybyState state,
        in CinemaAircraftInput aircraft,
        double anchorGroundHeightM,
        double deltaSeconds,
        in FlybyConfig config)
    {
        Vec3 pos = SanitizeVec(aircraft.PositionEnu, Vec3.Zero);
        Vec3 vel = SanitizeVec(aircraft.VelocityEnu, Vec3.Zero);
        Vec3 fwd = SanitizeVec(aircraft.ForwardEnu, Vec3.UnitY);
        double acGround = SanitizeDouble(aircraft.GroundHeightM, 0.0);
        double groundH = SanitizeDouble(anchorGroundHeightM, acGround);
        double clearance = SanitizeNonNegative(config.MinTerrainClearanceM, 12.0);
        double dt = SanitizeNonNegative(deltaSeconds, 0.0);

        bool replanted = false;
        if (NeedsFlybyReplant(in state, in aircraft, in config))
        {
            ResolveHorizontalTrack(vel, fwd, out Vec3 horizFwd, out double horizSpeed);
            Vec3 horizRight = new(horizFwd.Y, -horizFwd.X, 0.0);

            double leadTime = SanitizePositive(config.LeadTimeSeconds, 2.5);
            double minSpeed = SanitizePositive(config.MinLeadSpeedMs, 45.0);
            double maxLead = SanitizePositive(config.MaxLeadDistanceM, 420.0);
            double minLead = minSpeed * leadTime;
            if (minLead > maxLead)
            {
                minLead = maxLead;
            }

            double leadDist = Clamp(horizSpeed * leadTime, minLead, maxLead);
            double lateral = SanitizePositive(config.LateralOffsetM, 26.0);
            int passIdx = state.PassCount < 0 ? 0 : state.PassCount;
            double sideSign = (passIdx & 1) == 0 ? 1.0 : -1.0;

            double east = pos.X + horizFwd.X * leadDist + horizRight.X * (lateral * sideSign);
            double north = pos.Y + horizFwd.Y * leadDist + horizRight.Y * (lateral * sideSign);

            double vertOffsetBase = SanitizeDouble(config.VerticalOffsetM, 4.5);
            double vertOffset = (passIdx & 1) == 0 ? vertOffsetBase : -vertOffsetBase * 0.65;
            double predictedVertDelta = Clamp(vel.Z * leadTime, -20.0, 20.0);
            double rawZ = pos.Z + predictedVertDelta + vertOffset;
            double minSafeZ = groundH + clearance;
            double anchorZ = rawZ > minSafeZ ? rawZ : minSafeZ;

            state.AnchorEnu = new Vec3(east, north, anchorZ);
            state.AnchorForwardEnu = horizFwd;
            state.Anchored = true;
            state.PassCount = passIdx + 1;
            state.SmoothedLookTargetEnu = pos;
            state.HasSmoothedLook = true;
            replanted = true;
        }
        else
        {
            // Continuously uphold terrain floor clearance in case higher-LOD terrain streams in.
            double minSafeZ = groundH + clearance;
            if (state.AnchorEnu.Z < minSafeZ)
            {
                state.AnchorEnu = new Vec3(state.AnchorEnu.X, state.AnchorEnu.Y, minSafeZ);
            }
        }

        if (!state.HasSmoothedLook || !IsFiniteVec(state.SmoothedLookTargetEnu) || replanted)
        {
            state.SmoothedLookTargetEnu = pos;
            state.HasSmoothedLook = true;
        }
        else
        {
            double lookAlpha = SmoothAlpha(dt, config.LookSmoothingTauSeconds);
            state.SmoothedLookTargetEnu = LerpVec(state.SmoothedLookTargetEnu, pos, lookAlpha);
        }

        double farFov = Clamp(SanitizeDouble(config.FarFovDegrees, 36.5), 20.0, 75.0);
        double closeFov = Clamp(SanitizeDouble(config.CloseFovDegrees, 41.0), farFov, 75.0);
        double dist = DeterministicMath.Sqrt((pos - state.AnchorEnu).LengthSquared);
        double prox = Clamp(1.0 - (dist - 30.0) / 170.0, 0.0, 1.0);
        double desiredFov = farFov + (closeFov - farFov) * prox;
        if (!double.IsFinite(state.CurrentFovDegrees) || state.CurrentFovDegrees <= 0.0 || replanted)
        {
            state.CurrentFovDegrees = desiredFov;
        }
        else
        {
            double fovAlpha = SmoothAlpha(dt, 0.14);
            state.CurrentFovDegrees += (desiredFov - state.CurrentFovDegrees) * fovAlpha;
        }

        return new CameraCinemaPose(
            PositionEnu: state.AnchorEnu,
            LookTargetEnu: state.SmoothedLookTargetEnu,
            UpEnu: Vec3.UnitZ,
            FovDegrees: Clamp(state.CurrentFovDegrees, farFov, closeFov),
            ReplantedThisFrame: replanted,
            HasActiveTarget: false,
            TargetKind: CinemaTargetKind.None);
    }

    /// <summary>
    /// Predicts the horizontal (East, North) coordinates of the Target Track camera
    /// before terrain floor clamping so the host can sample exact ground elevation
    /// at the camera point with zero allocations.
    /// </summary>
    public static (double East, double North) PredictTrackCameraHorizontal(
        in TrackState state,
        in CinemaAircraftInput aircraft,
        in CinemaTargetInput target,
        double deltaSeconds,
        in TrackConfig config)
    {
        TrackState preview = state;
        CameraCinemaPose pose = StepTrack(
            ref preview, in aircraft, in target, double.NegativeInfinity, deltaSeconds, in config);
        return (pose.PositionEnu.X, pose.PositionEnu.Y);
    }

    /// <summary>
    /// Advances the Air-to-Air / Target Track cinema camera one frame.
    /// Frames the player aircraft in a dramatic 3/4 tail-wingman foreground angle looking
    /// past it toward the active bomber formation, enemy bandit, or strike target — or
    /// falls back cleanly to a dynamic 3/4 hero chase when solo.
    /// </summary>
    public static CameraCinemaPose StepTrack(
        ref TrackState state,
        in CinemaAircraftInput aircraft,
        in CinemaTargetInput target,
        double cameraGroundHeightM,
        double deltaSeconds,
        in TrackConfig config)
    {
        Vec3 pos = SanitizeVec(aircraft.PositionEnu, Vec3.Zero);
        Vec3 vel = SanitizeVec(aircraft.VelocityEnu, Vec3.Zero);
        Vec3 fwd = NormalizeOrFallback(SanitizeVec(aircraft.ForwardEnu, Vec3.UnitY), Vec3.UnitY);
        Vec3 rightHint = NormalizeOrFallback(
            SanitizeVec(aircraft.RightEnu, new Vec3(fwd.Y, -fwd.X, 0.0)),
            Vec3.UnitX);
        double acGround = SanitizeDouble(aircraft.GroundHeightM, 0.0);
        double dt = SanitizeNonNegative(deltaSeconds, 0.0);

        bool hasTarget = target.HasTarget && IsFiniteVec(target.PositionEnu);
        Vec3 toTargetVec = hasTarget ? target.PositionEnu - pos : Vec3.Zero;
        double targetDistSq = hasTarget ? toTargetVec.LengthSquared : 0.0;
        double targetDist = hasTarget ? DeterministicMath.Sqrt(targetDistSq) : double.PositiveInfinity;
        if (hasTarget && targetDistSq < MinTargetDistanceSq)
        {
            hasTarget = false;
        }

        Vec3 desiredAxis;
        if (hasTarget)
        {
            desiredAxis = NormalizeOrFallback(toTargetVec, fwd);
        }
        else
        {
            // Solo fallback: follow velocity vector when airborne/moving, else aircraft nose.
            double speedSq = vel.LengthSquared;
            desiredAxis = speedSq >= 100.0
                ? NormalizeOrFallback(vel, fwd)
                : fwd;
        }

        double sideSign = double.IsFinite(state.SideSign) && DeterministicMath.Abs(state.SideSign) > 0.5
            ? (state.SideSign > 0.0 ? 1.0 : -1.0)
            : 1.0;
        state.SideSign = sideSign;

        bool firstInit = !state.Initialized
            || !IsFiniteVec(state.SmoothedAxisEnu)
            || !IsFiniteVec(state.SmoothedCamOffsetEnu)
            || !IsFiniteVec(state.SmoothedLookOffsetEnu);

        if (firstInit)
        {
            state.SmoothedAxisEnu = desiredAxis;
        }
        else
        {
            double axisAlpha = SmoothAlpha(dt, config.AxisSmoothingTauSeconds);
            double maxAxisStep = MaxTrackAxisAngularRateRadS * dt;
            if (hasTarget && targetDist < TrackCloseOvershootRadiusM)
            {
                double span = TrackCloseOvershootRadiusM - TrackCloseOvershootHoldRadiusM;
                double tClose = Clamp((targetDist - TrackCloseOvershootHoldRadiusM) / span, 0.0, 1.0);
                double damping = tClose * tClose;
                axisAlpha *= damping;
                maxAxisStep *= damping;
            }

            state.SmoothedAxisEnu = RotateTowardUnitVector(
                state.SmoothedAxisEnu, desiredAxis, axisAlpha, maxAxisStep);
        }

        Vec3 axis = state.SmoothedAxisEnu;

        // Build a level right vector orthogonal to the framing axis and local UP.
        Vec3 sideRaw = new(axis.Y, -axis.X, 0.0); // Cross(axis, UnitZ)
        Vec3 sideDir;
        if (sideRaw.LengthSquared > 1e-4)
        {
            sideDir = NormalizeOrFallback(sideRaw, Vec3.UnitX);
        }
        else
        {
            // Near-vertical target: project aircraft right orthogonal to axis.
            Vec3 proj = rightHint - axis * rightHint.Dot(axis);
            sideDir = NormalizeOrFallback(proj, Vec3.UnitX);
        }

        double backDist = hasTarget
            ? SanitizePositive(config.BackDistanceM, 19.5)
            : SanitizePositive(config.SoloBackDistanceM, 18.5);
        double sideDist = hasTarget
            ? SanitizePositive(config.SideOffsetM, 7.8)
            : SanitizePositive(config.SoloSideOffsetM, 8.5);
        double upDist = hasTarget
            ? SanitizeDouble(config.UpOffsetM, 3.6)
            : SanitizeDouble(config.SoloUpOffsetM, 3.8);

        Vec3 desiredCamOffset = -axis * backDist
            + sideDir * (sideDist * sideSign)
            + Vec3.UnitZ * upDist;

        if (firstInit)
        {
            state.SmoothedCamOffsetEnu = desiredCamOffset;
        }
        else
        {
            double camAlpha = SmoothAlpha(dt, config.AxisSmoothingTauSeconds);
            state.SmoothedCamOffsetEnu = LerpVec(state.SmoothedCamOffsetEnu, desiredCamOffset, camAlpha);
        }

        Vec3 camPosEnu = pos + state.SmoothedCamOffsetEnu;

        // Enforce strict minimum terrain clearance (>= groundHeight + 8 m) when finite ground provided.
        double clearance = SanitizeNonNegative(config.MinTerrainClearanceM, 8.0);
        if (double.IsFinite(cameraGroundHeightM))
        {
            double minZ = cameraGroundHeightM + clearance;
            if (camPosEnu.Z < minZ)
            {
                camPosEnu = new Vec3(camPosEnu.X, camPosEnu.Y, minZ);
            }
        }
        else if (!double.IsNegativeInfinity(cameraGroundHeightM))
        {
            double minZ = acGround + clearance;
            if (camPosEnu.Z < minZ)
            {
                camPosEnu = new Vec3(camPosEnu.X, camPosEnu.Y, minZ);
            }
        }

        Vec3 desiredLookDir;
        if (hasTarget)
        {
            double blend = Clamp(SanitizeDouble(config.TargetLookBlend, 0.42), 0.0, 0.85);
            Vec3 toPlayer = NormalizeOrFallback(pos - camPosEnu, axis);
            Vec3 toTarget = NormalizeOrFallback(target.PositionEnu - camPosEnu, axis);
            desiredLookDir = NormalizeOrFallback(
                toPlayer * (1.0 - blend) + toTarget * blend,
                toPlayer);
        }
        else
        {
            double lookAhead = Clamp(SanitizeDouble(config.SoloLookAheadM, 8.0), 0.0, 120.0);
            desiredLookDir = NormalizeOrFallback((pos + axis * lookAhead) - camPosEnu, axis);
        }

        if (firstInit || !state.HasSmoothedLookDir || !IsFiniteVec(state.SmoothedLookDirEnu))
        {
            state.SmoothedLookDirEnu = desiredLookDir;
            state.HasSmoothedLookDir = true;
        }
        else
        {
            double lookAlpha = SmoothAlpha(dt, config.LookSmoothingTauSeconds);
            double maxLookStep = MaxTrackLookAngularRateRadS * dt;
            state.SmoothedLookDirEnu = RotateTowardUnitVector(
                state.SmoothedLookDirEnu, desiredLookDir, lookAlpha, maxLookStep);
        }

        state.SmoothedLookOffsetEnu = (camPosEnu - pos) + state.SmoothedLookDirEnu * TrackLookRayLengthM;

        double targetFov = Clamp(SanitizeDouble(config.TargetFovDegrees, 54.0), 30.0, 85.0);
        double soloFov = Clamp(SanitizeDouble(config.SoloFovDegrees, 58.0), 30.0, 85.0);
        double desiredFov = hasTarget ? targetFov : soloFov;
        if (firstInit || !double.IsFinite(state.CurrentFovDegrees) || state.CurrentFovDegrees <= 0.0)
        {
            state.CurrentFovDegrees = desiredFov;
        }
        else
        {
            double fovAlpha = SmoothAlpha(dt, 0.25);
            state.CurrentFovDegrees += (desiredFov - state.CurrentFovDegrees) * fovAlpha;
        }

        state.Initialized = true;

        return new CameraCinemaPose(
            PositionEnu: camPosEnu,
            LookTargetEnu: pos + state.SmoothedLookOffsetEnu,
            UpEnu: Vec3.UnitZ,
            FovDegrees: Clamp(state.CurrentFovDegrees, 30.0, 85.0),
            ReplantedThisFrame: false,
            HasActiveTarget: hasTarget,
            TargetKind: hasTarget ? target.Kind : CinemaTargetKind.None);
    }

    /// <summary>
    /// Applies interactive right-mouse orbit (yaw/pitch around target) and mouse-wheel
    /// FOV zoom on top of a stepped Fly-By camera pose while keeping terrain clearance
    /// and deterministic zero-allocation execution.
    /// </summary>
    public static CameraCinemaPose ApplyFlybyMouseControl(
        in CameraCinemaPose basePose,
        double yawOffsetRad,
        double pitchOffsetRad,
        double fovOffsetDeg,
        double anchorGroundHeightM,
        double minTerrainClearanceM)
    {
        double fov = Clamp(
            SanitizeDouble(basePose.FovDegrees, 38.0) + SanitizeDouble(fovOffsetDeg, 0.0),
            18.0,
            75.0);
        double yaw = SanitizeDouble(yawOffsetRad, 0.0);
        double pitch = SanitizeDouble(pitchOffsetRad, 0.0);
        if (DeterministicMath.Abs(yaw) <= 1e-9 && DeterministicMath.Abs(pitch) <= 1e-9)
        {
            return basePose with { FovDegrees = fov };
        }

        Vec3 rel = basePose.PositionEnu - basePose.LookTargetEnu;
        double dist = rel.Length;
        if (!IsFiniteVec(rel) || dist < 1e-3)
        {
            return basePose with { FovDegrees = fov };
        }

        double horiz = DeterministicMath.Sqrt(rel.X * rel.X + rel.Y * rel.Y);
        double baseAzim = horiz > 1e-6 ? DeterministicMath.Atan2(rel.Y, rel.X) : 0.0;
        double baseElev = DeterministicMath.Atan2(rel.Z, horiz);

        double minPitchRad = -35.0 * DeterministicMath.DegToRad;
        double maxPitchRad = 75.0 * DeterministicMath.DegToRad;
        double newAzim = baseAzim + yaw;
        double newElev = Clamp(baseElev + pitch, minPitchRad, maxPitchRad);
        double cosElev = DeterministicMath.Cos(newElev);

        Vec3 orbitedRel = new(
            dist * cosElev * DeterministicMath.Cos(newAzim),
            dist * cosElev * DeterministicMath.Sin(newAzim),
            dist * DeterministicMath.Sin(newElev));
        Vec3 newPos = basePose.LookTargetEnu + orbitedRel;

        if (double.IsFinite(anchorGroundHeightM) && double.IsFinite(minTerrainClearanceM))
        {
            double clearance = minTerrainClearanceM > 0.0 ? minTerrainClearanceM : 0.0;
            double floorZ = anchorGroundHeightM + clearance;
            if (newPos.Z < floorZ)
            {
                newPos = new Vec3(newPos.X, newPos.Y, floorZ);
            }
        }

        return basePose with
        {
            PositionEnu = newPos,
            FovDegrees = fov,
        };
    }

    /// <summary>
    /// Predicts the horizontal (East, North) position of a user-positioned Fly-By camera
    /// around the aircraft so terrain height can be sampled ahead of <see cref="ComputeFlybyPositionedPose"/>.
    /// </summary>
    public static (double East, double North) PredictFlybyPositionedHorizontal(
        in CinemaAircraftInput aircraft,
        double yawRad,
        double pitchRad,
        double distanceM)
    {
        Vec3 pos = SanitizeVec(aircraft.PositionEnu, Vec3.Zero);
        ComputePositionedOffsetEnu(yawRad, pitchRad, distanceM, out double dx, out double dy, out _);
        return (pos.X + dx, pos.Y + dy);
    }

    /// <summary>
    /// Evaluates a persistent user-positioned Fly-By camera at fixed spherical offsets
    /// (<paramref name="yawRad"/> azimuth in ENU, <paramref name="pitchRad"/> elevation clamped
    /// to [-35 deg, +75 deg], and <paramref name="distanceM"/> clamped to [10 m, 180 m]) around the
    /// aircraft so mouse placement holds steady instead of drifting or replanting overhead.
    /// </summary>
    public static CameraCinemaPose ComputeFlybyPositionedPose(
        in CinemaAircraftInput aircraft,
        double yawRad,
        double pitchRad,
        double distanceM,
        double fovDegrees,
        double camGroundHeightM,
        double minTerrainClearanceM)
    {
        Vec3 pos = SanitizeVec(aircraft.PositionEnu, Vec3.Zero);
        ComputePositionedOffsetEnu(yawRad, pitchRad, distanceM, out double dx, out double dy, out double dz);
        Vec3 camPos = new(pos.X + dx, pos.Y + dy, pos.Z + dz);

        double acGround = SanitizeDouble(aircraft.GroundHeightM, 0.0);
        double groundH = SanitizeDouble(camGroundHeightM, acGround);
        double clearance = SanitizeNonNegative(minTerrainClearanceM, 12.0);
        double floorZ = groundH + clearance;
        if (camPos.Z < floorZ)
        {
            camPos = new Vec3(camPos.X, camPos.Y, floorZ);
        }

        double fov = Clamp(SanitizeDouble(fovDegrees, FlybyConfig.Default.CloseFovDegrees), 18.0, 75.0);
        return new CameraCinemaPose(
            PositionEnu: camPos,
            LookTargetEnu: pos,
            UpEnu: Vec3.UnitZ,
            FovDegrees: fov,
            ReplantedThisFrame: false,
            HasActiveTarget: false,
            TargetKind: CinemaTargetKind.None);
    }

    private static void ComputePositionedOffsetEnu(
        double yawRad,
        double pitchRad,
        double distanceM,
        out double dx,
        out double dy,
        out double dz)
    {
        double yaw = SanitizeDouble(yawRad, 0.0);
        double minPitchRad = -35.0 * DeterministicMath.DegToRad;
        double maxPitchRad = 75.0 * DeterministicMath.DegToRad;
        double elev = Clamp(SanitizeDouble(pitchRad, 0.0), minPitchRad, maxPitchRad);
        double dist = Clamp(SanitizePositive(distanceM, 28.0), 10.0, 180.0);
        double cosElev = DeterministicMath.Cos(elev);
        dx = dist * cosElev * DeterministicMath.Cos(yaw);
        dy = dist * cosElev * DeterministicMath.Sin(yaw);
        dz = dist * DeterministicMath.Sin(elev);
    }

    /// <summary>
    /// Computes a safe, non-degenerate unit up-hint vector for LookAt in either flat or
    /// round-Earth WGS84 (--globe) render frames, preventing horizon flips when an aircraft
    /// passes near-vertically overhead or underneath the camera.
    /// </summary>
    public static Vec3 ComputeSafeUpHint(Vec3 viewDirection, Vec3 localUp, Vec3 fallbackForward)
    {
        Vec3 up = NormalizeOrFallback(SanitizeVec(localUp, Vec3.UnitZ), Vec3.UnitZ);
        Vec3 view = NormalizeOrFallback(SanitizeVec(viewDirection, Vec3.UnitY), Vec3.UnitY);

        double alignment = DeterministicMath.Abs(view.Dot(up));
        if (alignment <= VerticalDotGuard)
        {
            return up;
        }

        Vec3 fwd = NormalizeOrFallback(SanitizeVec(fallbackForward, Vec3.UnitY), Vec3.UnitY);
        Vec3 ortho = fwd - view * fwd.Dot(view);
        if (ortho.LengthSquared > 1e-6)
        {
            return NormalizeOrFallback(ortho, up);
        }

        Vec3 alt = DeterministicMath.Abs(view.X) < 0.9 ? Vec3.UnitX : Vec3.UnitY;
        Vec3 altOrtho = alt - view * alt.Dot(view);
        return NormalizeOrFallback(altOrtho, up);
    }

    /// <summary>
    /// Advances a continuous, zenith-safe unit up vector for <c>LookAt</c> by parallel-transporting
    /// the prior up vector across the view change and gently rolling it back toward
    /// <paramref name="localUp"/> only when well away from zenith/nadir (<c>|dot(view, up)| &lt; 0.92</c>).
    /// Pure <c>double</c>, <see cref="DeterministicMath"/>, zero heap allocations.
    /// </summary>
    public static Vec3 StepContinuousUpHint(
        ref Vec3 smoothedUp,
        ref bool hasUp,
        Vec3 viewDirection,
        Vec3 localUp,
        Vec3 fallbackForward,
        double deltaSeconds,
        bool reset = false)
    {
        Vec3 up = NormalizeOrFallback(SanitizeVec(localUp, Vec3.UnitZ), Vec3.UnitZ);
        Vec3 view = NormalizeOrFallback(SanitizeVec(viewDirection, Vec3.UnitY), Vec3.UnitY);
        Vec3 safeFallback = ComputeSafeUpHint(view, up, fallbackForward);
        Vec3 orthoFallback = NormalizeOrFallback(safeFallback - view * safeFallback.Dot(view), Vec3.UnitZ);

        if (!hasUp || reset || !IsFiniteVec(smoothedUp))
        {
            smoothedUp = orthoFallback;
            hasUp = true;
            return orthoFallback;
        }

        // 1. Parallel-transport previous up vector into the plane orthogonal to the new view ray.
        Vec3 transported = NormalizeOrFallback(
            smoothedUp - view * smoothedUp.Dot(view),
            orthoFallback);

        // 2. Gently re-level toward world up only when well clear of the poles (~23 deg -> ~44 deg ramp).
        double dt = SanitizeNonNegative(deltaSeconds, 0.0);
        double alignment = DeterministicMath.Abs(view.Dot(up));
        double horizWeight = Clamp((0.92 - alignment) / (0.92 - 0.70), 0.0, 1.0);
        Vec3 nextUp = transported;
        if (horizWeight > 0.0 && dt > 0.0)
        {
            Vec3 targetUp = NormalizeOrFallback(up - view * up.Dot(view), transported);
            double sinTheta = Vec3.Cross(transported, targetUp).Dot(view);
            double cosTheta = Clamp(transported.Dot(targetUp), -1.0, 1.0);
            double angle = DeterministicMath.Atan2(sinTheta, cosTheta);
            double maxStep = 1.8 * horizWeight * dt;
            double step = Clamp(angle * (SmoothAlpha(dt, 0.35) * horizWeight), -maxStep, maxStep);
            if (DeterministicMath.Abs(step) > 1e-9)
            {
                double cosS = DeterministicMath.Cos(step);
                double sinS = DeterministicMath.Sin(step);
                Vec3 rotated = transported * cosS + Vec3.Cross(view, transported) * sinS;
                nextUp = NormalizeOrFallback(rotated - view * rotated.Dot(view), transported);
            }
        }

        smoothedUp = nextUp;
        return nextUp;
    }

    /// <summary>
    /// Computes the unit WGS84 geodetic outward local-UP normal at an ECEF position.
    /// Deterministic, allocation-free, and guarded against non-finite or zero inputs.
    /// </summary>
    public static Vec3 ComputeGlobeLocalUpFromEcef(Vec3 ecefPosition)
    {
        if (!IsFiniteVec(ecefPosition) || ecefPosition.LengthSquared < 1.0)
        {
            return Vec3.UnitZ;
        }

        Vec3 normal = new(ecefPosition.X, ecefPosition.Y, ecefPosition.Z / Wgs84OneMinusE2);
        return NormalizeOrFallback(normal, Vec3.UnitZ);
    }

    /// <summary>
    /// Transforms a local ENU vector (X = East, Y = North, Z = Up) into an arbitrary
    /// orthonormal local tangent frame defined by its East, North, and Up basis vectors
    /// (e.g. a WGS84 round-Earth tangent frame).
    /// </summary>
    public static Vec3 TransformEnuToTangentFrame(
        Vec3 enuVector,
        Vec3 tangentEast,
        Vec3 tangentNorth,
        Vec3 tangentUp)
    {
        Vec3 v = SanitizeVec(enuVector, Vec3.Zero);
        Vec3 e = NormalizeOrFallback(SanitizeVec(tangentEast, Vec3.UnitX), Vec3.UnitX);
        Vec3 n = NormalizeOrFallback(SanitizeVec(tangentNorth, Vec3.UnitY), Vec3.UnitY);
        Vec3 u = NormalizeOrFallback(SanitizeVec(tangentUp, Vec3.UnitZ), Vec3.UnitZ);
        return e * v.X + n * v.Y + u * v.Z;
    }

    /// <summary>
    /// Builds a deterministic HUD cinema badge string documenting active camera mode
    /// and direct F-key bindings.
    /// </summary>
    public static string FormatCinemaBadgeText(bool isFlyby, CinemaTargetKind targetKind) =>
        FormatCinemaBadgeText(isFlyby, targetKind, manualPositioned: false);

    /// <summary>
    /// Builds a deterministic HUD cinema badge string documenting active camera mode,
    /// interactive Fly-By positioning state, and direct F-key bindings.
    /// </summary>
    public static string FormatCinemaBadgeText(bool isFlyby, CinemaTargetKind targetKind, bool manualPositioned)
    {
        if (isFlyby)
        {
            return manualPositioned
                ? "CAM: FLY-BY (HOLD) · RMB position · Wheel dist · F3/Home next pass\nF1 Cockpit · F2 Chase · F3 Fly-By · F4 Track · F5 Top · C"
                : "CAM: FLY-BY (F3) · RMB position · Wheel zoom\nF1 Cockpit · F2 Chase · F3 Fly-By · F4 Track · F5 Top · C";
        }

        string targetLabel = targetKind switch
        {
            CinemaTargetKind.BomberFormation => "Bomber Formation",
            CinemaTargetKind.EnemyBandit => "Enemy Bandit",
            CinemaTargetKind.StrikeTarget => "Strike Target",
            _ => "Solo Hero",
        };
        return $"CAM: TARGET TRACK — {targetLabel} (F4)\nF1 Cockpit · F2 Chase · F3 Fly-By · F4 Track · F5 Top · C";
    }

    /// <summary>
    /// Evaluates smooth sinusoidal chase-camera sway and optional steady orbit drift
    /// around the aircraft for promotional cinema captures. Deterministic and zero-allocation.
    /// </summary>
    public static void EvaluateChaseSway(
        double elapsedSeconds,
        double baseYawRad,
        double basePitchDeg,
        double yawAmpDeg,
        double pitchAmpDeg,
        double periodSeconds,
        double orbitRateDegPerSec,
        out double yawRad,
        out double pitchDeg)
    {
        double t = double.IsFinite(elapsedSeconds) && elapsedSeconds > 0.0 ? elapsedSeconds : 0.0;
        double bYaw = SanitizeDouble(baseYawRad, 0.0);
        double bPitch = SanitizeDouble(basePitchDeg, 15.0);
        double yAmp = SanitizeDouble(yawAmpDeg, 0.0);
        double pAmp = SanitizeDouble(pitchAmpDeg, 0.0);
        double period = SanitizeDouble(periodSeconds, 0.0);
        double orbitRate = SanitizeDouble(orbitRateDegPerSec, 0.0);

        double phase = period > 1e-3 ? (DeterministicMath.TwoPi * t / period) : 0.0;
        double yawOffsetDeg = yAmp * DeterministicMath.Sin(phase) + orbitRate * t;
        double pitchOffsetDeg = pAmp * DeterministicMath.Sin(phase * 0.7 + 0.6);

        yawRad = bYaw + yawOffsetDeg * DeterministicMath.DegToRad;
        pitchDeg = Clamp(bPitch + pitchOffsetDeg, -12.0, 85.0);
    }

    /// <summary>
    /// Steps a stationary world-anchored spectator vantage camera whose look target
    /// smoothly tracks a moving subject (aircraft, falling bombs, or impact zone).
    /// Deterministic and zero-allocation.
    /// </summary>
    public static CameraCinemaPose StepFixedVantageCamera(
        ref FixedVantageState state,
        Vec3 anchorPosEnu,
        Vec3 desiredLookTargetEnu,
        double fovDegrees,
        double deltaSeconds,
        double lookSmoothingTauSeconds)
    {
        Vec3 anchor = SanitizeVec(anchorPosEnu, Vec3.Zero);
        Vec3 desiredLook = SanitizeVec(desiredLookTargetEnu, anchor + Vec3.UnitY);
        double dt = SanitizeNonNegative(deltaSeconds, 0.0);

        if (!state.Initialized || !IsFiniteVec(state.SmoothedLookTargetEnu))
        {
            state.SmoothedLookTargetEnu = desiredLook;
            state.Initialized = true;
        }
        else
        {
            double alpha = SmoothAlpha(dt, lookSmoothingTauSeconds);
            state.SmoothedLookTargetEnu = LerpVec(state.SmoothedLookTargetEnu, desiredLook, alpha);
        }

        return new CameraCinemaPose(
            PositionEnu: anchor,
            LookTargetEnu: state.SmoothedLookTargetEnu,
            UpEnu: Vec3.UnitZ,
            FovDegrees: Clamp(SanitizeDouble(fovDegrees, 44.0), 18.0, 80.0),
            ReplantedThisFrame: false,
            HasActiveTarget: true,
            TargetKind: CinemaTargetKind.None);
    }

    /// <summary>
    /// Computes a deterministic smoothstep pan factor in [0, 1] after a post-impact delay.
    /// Zero-allocation.
    /// </summary>
    public static double ComputeSmoothPanAlpha(double elapsedSinceImpactSec, double delaySec, double durationSec)
    {
        if (!double.IsFinite(elapsedSinceImpactSec) || !double.IsFinite(delaySec) || !double.IsFinite(durationSec))
        {
            return 0.0;
        }

        if (elapsedSinceImpactSec <= delaySec)
        {
            return 0.0;
        }

        if (durationSec <= 1e-6)
        {
            return 1.0;
        }

        double t = Clamp((elapsedSinceImpactSec - delaySec) / durationSec, 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static void ResolveHorizontalTrack(
        Vec3 velocityEnu,
        Vec3 forwardEnu,
        out Vec3 horizForward,
        out double horizSpeed)
    {
        double vx = velocityEnu.X;
        double vy = velocityEnu.Y;
        double speedSq = vx * vx + vy * vy;
        if (speedSq >= MinHorizontalSpeedMs * MinHorizontalSpeedMs)
        {
            horizSpeed = DeterministicMath.Sqrt(speedSq);
            horizForward = new Vec3(vx / horizSpeed, vy / horizSpeed, 0.0);
            return;
        }

        horizSpeed = speedSq > 0.0 ? DeterministicMath.Sqrt(speedSq) : 0.0;
        Vec3 flatFwd = new(forwardEnu.X, forwardEnu.Y, 0.0);
        horizForward = NormalizeOrFallback(flatFwd, Vec3.UnitY);
    }

    private static double SmoothAlpha(double deltaSeconds, double tauSeconds)
    {
        if (!double.IsFinite(deltaSeconds) || deltaSeconds <= 0.0)
        {
            return 0.0;
        }

        if (!double.IsFinite(tauSeconds) || tauSeconds <= 1e-6)
        {
            return 1.0;
        }

        double ratio = deltaSeconds / tauSeconds;
        if (ratio >= 30.0)
        {
            return 1.0;
        }

        return Clamp(1.0 - DeterministicMath.Exp(-ratio), 0.0, 1.0);
    }

    private static Vec3 LerpVec(Vec3 a, Vec3 b, double t) =>
        new(a.X + (b.X - a.X) * t, a.Y + (b.Y - a.Y) * t, a.Z + (b.Z - a.Z) * t);

    /// <summary>
    /// Rotates unit vector <paramref name="current"/> toward <paramref name="desired"/> along a
    /// great circle by <c>min(angle * alpha, maxAngleRad)</c>. Handles exact 180 deg flips
    /// deterministically via an orthogonal axis so the vector never collapses through zero.
    /// </summary>
    private static Vec3 RotateTowardUnitVector(Vec3 current, Vec3 desired, double alpha, double maxAngleRad)
    {
        Vec3 cur = NormalizeOrFallback(current, Vec3.UnitY);
        Vec3 des = NormalizeOrFallback(desired, cur);
        if (!double.IsFinite(alpha) || alpha <= 0.0 || !double.IsFinite(maxAngleRad) || maxAngleRad <= 0.0)
        {
            return cur;
        }

        Vec3 cross = Vec3.Cross(cur, des);
        double crossLen = DeterministicMath.Sqrt(cross.LengthSquared);
        double dot = Clamp(cur.Dot(des), -1.0, 1.0);
        double angle = DeterministicMath.Atan2(crossLen, dot);
        if (angle <= 1e-9)
        {
            return des;
        }

        double step = angle * Clamp(alpha, 0.0, 1.0);
        if (step > maxAngleRad)
        {
            step = maxAngleRad;
        }

        if (step >= angle)
        {
            return des;
        }

        Vec3 rotAxis;
        if (crossLen > 1e-6)
        {
            double invCross = 1.0 / crossLen;
            rotAxis = new Vec3(cross.X * invCross, cross.Y * invCross, cross.Z * invCross);
        }
        else
        {
            // Antiparallel (180 deg): choose a deterministic horizontal/orthogonal turn axis.
            Vec3 fallback = DeterministicMath.Abs(cur.Z) < 0.9 ? Vec3.UnitZ : Vec3.UnitX;
            rotAxis = NormalizeOrFallback(Vec3.Cross(cur, fallback), Vec3.UnitX);
        }

        double cosS = DeterministicMath.Cos(step);
        double sinS = DeterministicMath.Sin(step);
        // Rodrigues' rotation formula (cur is perpendicular to rotAxis).
        Vec3 rotated = cur * cosS + Vec3.Cross(rotAxis, cur) * sinS;
        return NormalizeOrFallback(rotated, cur);
    }

    private static Vec3 NormalizeOrFallback(Vec3 v, Vec3 fallback)
    {
        if (!IsFiniteVec(v))
        {
            return fallback;
        }

        double lenSq = v.LengthSquared;
        if (!double.IsFinite(lenSq) || lenSq < 1e-12)
        {
            return fallback;
        }

        double invLen = 1.0 / DeterministicMath.Sqrt(lenSq);
        return new Vec3(v.X * invLen, v.Y * invLen, v.Z * invLen);
    }

    private static bool IsFiniteVec(Vec3 v) =>
        double.IsFinite(v.X) && double.IsFinite(v.Y) && double.IsFinite(v.Z);

    private static Vec3 SanitizeVec(Vec3 v, Vec3 fallback) =>
        IsFiniteVec(v) ? v : fallback;

    private static double SanitizeDouble(double value, double fallback) =>
        double.IsFinite(value) ? value : fallback;

    private static double SanitizePositive(double value, double fallback) =>
        double.IsFinite(value) && value > 1e-6 ? value : fallback;

    private static double SanitizeNonNegative(double value, double fallback) =>
        double.IsFinite(value) && value >= 0.0 ? value : fallback;

    private static double Clamp(double value, double min, double max) =>
        value < min ? min : value > max ? max : value;
}
