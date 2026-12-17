using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class CameraCinemaTests
{
    private static CinemaAircraftInput LevelNorthFlight(
        double east = 0.0,
        double north = 0.0,
        double altitudeM = 500.0,
        double speedMs = 110.0,
        double groundHeightM = 40.0) => new(
        PositionEnu: new Vec3(east, north, altitudeM),
        VelocityEnu: new Vec3(0.0, speedMs, 0.0),
        ForwardEnu: Vec3.UnitY,
        RightEnu: Vec3.UnitX,
        UpEnu: Vec3.UnitZ,
        GroundHeightM: groundHeightM);

    [Fact]
    public void Flyby_PlantsStationaryAnchorAheadWithLateralOffsetAndTelephotoFov()
    {
        var state = new FlybyState();
        FlybyConfig cfg = FlybyConfig.Default;
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 600.0, speedMs: 110.0, groundHeightM: 50.0);

        (double predE, double predN) = CameraCinemaModel.PredictFlybyAnchorHorizontal(in ac, state.PassCount, in cfg);
        CameraCinemaPose pose0 = CameraCinemaModel.StepFlyby(ref state, in ac, anchorGroundHeightM: 50.0, deltaSeconds: 0.0, in cfg);

        Assert.True(pose0.ReplantedThisFrame);
        Assert.True(state.Anchored);
        Assert.Equal(1, state.PassCount);
        Assert.Equal(predE, pose0.PositionEnu.X, precision: 6);
        Assert.Equal(predN, pose0.PositionEnu.Y, precision: 6);

        // Anchor is ahead by speed * leadTime (~275 m) and offset laterally by 26 m.
        Assert.InRange(pose0.PositionEnu.Y - ac.PositionEnu.Y, 240.0, 320.0);
        Assert.InRange(System.Math.Abs(pose0.PositionEnu.X - ac.PositionEnu.X), 24.0, 34.0);
        Assert.InRange(pose0.FovDegrees, 36.0, 42.0);

        // Anchor stays strictly stationary while the aircraft approaches.
        CinemaAircraftInput acLater = LevelNorthFlight(north: 120.0, altitudeM: 600.0, speedMs: 110.0, groundHeightM: 50.0);
        CameraCinemaPose pose1 = CameraCinemaModel.StepFlyby(ref state, in acLater, anchorGroundHeightM: 50.0, deltaSeconds: 1.0 / 60.0, in cfg);
        Assert.False(pose1.ReplantedThisFrame);
        Assert.Equal(pose0.PositionEnu, pose1.PositionEnu);
        Assert.InRange(pose1.FovDegrees, 36.0, 42.0);
    }

    [Fact]
    public void Flyby_ReplantsAheadOnceAircraftPassesBeyond160MetresBehind()
    {
        var state = new FlybyState();
        FlybyConfig cfg = FlybyConfig.Default;
        CinemaAircraftInput start = LevelNorthFlight(north: 0.0, altitudeM: 450.0, speedMs: 100.0);

        CameraCinemaPose initial = CameraCinemaModel.StepFlyby(ref state, in start, 20.0, 0.0, in cfg);
        double anchorNorth = initial.PositionEnu.Y; // 250 m ahead
        double initialSideSign = System.Math.Sign(initial.PositionEnu.X);

        // At 155 m past the anchor, it must NOT replant yet.
        CinemaAircraftInput justBefore = LevelNorthFlight(north: anchorNorth + 155.0, altitudeM: 450.0, speedMs: 100.0);
        CameraCinemaPose holdPose = CameraCinemaModel.StepFlyby(ref state, in justBefore, 20.0, 1.0 / 60.0, in cfg);
        Assert.False(holdPose.ReplantedThisFrame);
        Assert.Equal(initial.PositionEnu, holdPose.PositionEnu);

        // At 165 m past the anchor (> 160 m threshold), it MUST replant fresh ahead and alternate sides.
        CinemaAircraftInput justPast = LevelNorthFlight(north: anchorNorth + 165.0, altitudeM: 450.0, speedMs: 100.0);
        CameraCinemaPose replanted = CameraCinemaModel.StepFlyby(ref state, in justPast, 20.0, 1.0 / 60.0, in cfg);
        Assert.True(replanted.ReplantedThisFrame);
        Assert.Equal(2, state.PassCount);
        Assert.True(replanted.PositionEnu.Y > justPast.PositionEnu.Y + 200.0);
        Assert.Equal(-initialSideSign, System.Math.Sign(replanted.PositionEnu.X));
    }

    [Fact]
    public void Flyby_StrictlyClampsTerrainFloorClearanceAbove12Metres()
    {
        var state = new FlybyState();
        FlybyConfig cfg = FlybyConfig.Default;

        // Aircraft skimming low at 60 m MSL while a hill ahead rises to 180 m MSL.
        CinemaAircraftInput lowPass = LevelNorthFlight(altitudeM: 60.0, speedMs: 110.0, groundHeightM: 50.0);
        CameraCinemaPose pose = CameraCinemaModel.StepFlyby(ref state, in lowPass, anchorGroundHeightM: 180.0, deltaSeconds: 0.0, in cfg);

        Assert.True(pose.PositionEnu.Z >= 180.0 + 12.0,
            $"Expected flyby anchor Z >= 192 m, got {pose.PositionEnu.Z:F2}");

        // Even if higher-LOD terrain streams in later at 210 m MSL, the existing anchor rises to clear it.
        CameraCinemaPose raised = CameraCinemaModel.StepFlyby(ref state, in lowPass, anchorGroundHeightM: 210.0, deltaSeconds: 1.0 / 60.0, in cfg);
        Assert.True(raised.PositionEnu.Z >= 210.0 + 12.0);
    }

    [Fact]
    public void Track_FramesPlayerInForegroundLookingTowardActiveBomberFormation()
    {
        var state = new TrackState();
        TrackConfig cfg = TrackConfig.Default;
        CinemaAircraftInput player = LevelNorthFlight(east: 100.0, north: 200.0, altitudeM: 2200.0, speedMs: 120.0, groundHeightM: 60.0);
        var bombers = new CinemaTargetInput(
            HasTarget: true,
            PositionEnu: new Vec3(100.0, 2000.0, 2320.0),
            Kind: CinemaTargetKind.BomberFormation);

        CameraCinemaPose pose = CameraCinemaModel.StepTrack(ref state, in player, in bombers, cameraGroundHeightM: 60.0, deltaSeconds: 1.0 / 60.0, in cfg);

        Assert.True(pose.HasActiveTarget);
        Assert.Equal(CinemaTargetKind.BomberFormation, pose.TargetKind);

        // Camera sits behind and to the starboard-3/4 of the player along the target axis.
        Vec3 camToPlayer = (player.PositionEnu - pose.PositionEnu).NormalizedOrZero();
        Vec3 camToTarget = (bombers.PositionEnu - pose.PositionEnu).NormalizedOrZero();
        Vec3 camForward = (pose.LookTargetEnu - pose.PositionEnu).NormalizedOrZero();

        // Both player and target sit well inside the forward view cone (cos > 0.90 => < 25 deg off center).
        Assert.True(camForward.Dot(camToPlayer) > 0.90,
            $"Player off-frame: dot={camForward.Dot(camToPlayer):F3}");
        Assert.True(camForward.Dot(camToTarget) > 0.90,
            $"Target off-frame: dot={camForward.Dot(camToTarget):F3}");

        // 3/4 lateral offset keeps camera from sitting dead-behind the tail.
        double lateral = System.Math.Abs(pose.PositionEnu.X - player.PositionEnu.X);
        Assert.InRange(lateral, 5.0, 12.0);
    }

    [Fact]
    public void Track_SoloFallbackAndTerrainFloorClearanceAbove8Metres()
    {
        var state = new TrackState();
        TrackConfig cfg = TrackConfig.Default;
        CinemaAircraftInput lowSolo = LevelNorthFlight(altitudeM: 102.0, speedMs: 95.0, groundHeightM: 100.0);

        CameraCinemaPose pose = CameraCinemaModel.StepTrack(
            ref state, in lowSolo, CinemaTargetInput.None, cameraGroundHeightM: 115.0, deltaSeconds: 1.0 / 60.0, in cfg);

        Assert.False(pose.HasActiveTarget);
        Assert.Equal(CinemaTargetKind.None, pose.TargetKind);
        Assert.True(pose.PositionEnu.Z >= 115.0 + 8.0,
            $"Expected track camera Z >= 123 m, got {pose.PositionEnu.Z:F2}");

        // Dynamic 3/4 hero chase stays behind and laterally offset from the aircraft.
        Assert.True(pose.PositionEnu.Y < lowSolo.PositionEnu.Y - 10.0);
        Assert.True(System.Math.Abs(pose.PositionEnu.X - lowSolo.PositionEnu.X) >= 6.0);
    }

    [Fact]
    public void GlobeHelpers_SafeUpHintAndWgs84LocalUpStayUprightAndFinite()
    {
        // Mid-latitude Normandy ECEF point (~49.2 deg N, 0.4 deg W).
        Vec3 ecefNormandy = new(4_175_000.0, -29_000.0, 4_802_000.0);
        Vec3 localUp = CameraCinemaModel.ComputeGlobeLocalUpFromEcef(ecefNormandy);
        Assert.InRange(localUp.Length, 0.999999, 1.000001);
        Assert.True(localUp.Z > 0.7);

        // Level view preserves localUp directly.
        Vec3 upNormal = CameraCinemaModel.ComputeSafeUpHint(Vec3.UnitY, Vec3.UnitZ, Vec3.UnitY);
        Assert.Equal(Vec3.UnitZ, upNormal);

        // Near-vertical overhead pass avoids LookAt degeneracy without NaN.
        Vec3 upOverhead = CameraCinemaModel.ComputeSafeUpHint(
            new Vec3(0.0, 0.01, 0.99995), Vec3.UnitZ, Vec3.UnitY);
        Assert.InRange(upOverhead.Length, 0.999, 1.001);
        Assert.True(System.Math.Abs(upOverhead.Dot(Vec3.UnitZ)) < 0.2);

        // Tangent-frame transform preserves vector length for orthonormal bases.
        Vec3 mapped = CameraCinemaModel.TransformEnuToTangentFrame(
            new Vec3(3.0, 4.0, 12.0), Vec3.UnitX, Vec3.UnitY, Vec3.UnitZ);
        Assert.Equal(13.0, mapped.Length, precision: 9);
    }

    [Fact]
    public void NonFiniteInputs_AreGuardedWithoutNaNOrInfinity()
    {
        var badAircraft = new CinemaAircraftInput(
            PositionEnu: new Vec3(double.NaN, double.PositiveInfinity, double.NegativeInfinity),
            VelocityEnu: new Vec3(double.NaN, 100.0, double.NaN),
            ForwardEnu: new Vec3(double.NaN, 0.0, 0.0),
            RightEnu: new Vec3(0.0, double.NaN, 0.0),
            UpEnu: new Vec3(0.0, 0.0, double.NaN),
            GroundHeightM: double.NaN);
        var badTarget = new CinemaTargetInput(
            HasTarget: true,
            PositionEnu: new Vec3(double.PositiveInfinity, double.NaN, 500.0),
            Kind: CinemaTargetKind.EnemyBandit);

        var flybyState = new FlybyState();
        CameraCinemaPose flyby = CameraCinemaModel.StepFlyby(
            ref flybyState, in badAircraft, double.NaN, double.NaN, FlybyConfig.Default);
        AssertFinitePose(flyby);

        var trackState = new TrackState();
        CameraCinemaPose track = CameraCinemaModel.StepTrack(
            ref trackState, in badAircraft, in badTarget, double.NaN, double.PositiveInfinity, TrackConfig.Default);
        AssertFinitePose(track);

        Vec3 safeUp = CameraCinemaModel.ComputeSafeUpHint(
            new Vec3(double.NaN, 0.0, 0.0), new Vec3(0.0, double.NaN, 1.0), new Vec3(0.0, 1.0, double.NaN));
        Assert.True(double.IsFinite(safeUp.X) && double.IsFinite(safeUp.Y) && double.IsFinite(safeUp.Z));

        Vec3 globeUp = CameraCinemaModel.ComputeGlobeLocalUpFromEcef(new Vec3(double.NaN, 0.0, 0.0));
        Assert.Equal(Vec3.UnitZ, globeUp);
    }

    [Fact]
    public void Determinism_IdenticalInputsProduceBitIdenticalPoses()
    {
        FlybyConfig flyCfg = FlybyConfig.Default;
        TrackConfig trkCfg = TrackConfig.Default;

        var f1 = new FlybyState();
        var f2 = new FlybyState();
        var t1 = new TrackState();
        var t2 = new TrackState();

        var target = new CinemaTargetInput(true, new Vec3(350.0, 2400.0, 1450.0), CinemaTargetKind.EnemyBandit);

        for (int step = 0; step < 300; step++)
        {
            CinemaAircraftInput ac = LevelNorthFlight(
                east: step * 0.25,
                north: step * 1.85,
                altitudeM: 1200.0 + step * 0.05,
                speedMs: 111.0,
                groundHeightM: 65.0);

            CameraCinemaPose fp1 = CameraCinemaModel.StepFlyby(ref f1, in ac, 65.0, 1.0 / 60.0, in flyCfg);
            CameraCinemaPose fp2 = CameraCinemaModel.StepFlyby(ref f2, in ac, 65.0, 1.0 / 60.0, in flyCfg);
            Assert.Equal(fp1, fp2);

            CameraCinemaPose tp1 = CameraCinemaModel.StepTrack(ref t1, in ac, in target, 65.0, 1.0 / 60.0, in trkCfg);
            CameraCinemaPose tp2 = CameraCinemaModel.StepTrack(ref t2, in ac, in target, 65.0, 1.0 / 60.0, in trkCfg);
            Assert.Equal(tp1, tp2);
        }
    }

    [Fact]
    public void AllocationProbe_FlybyAndTrackStepAllocateZeroBytes()
    {
        FlybyConfig flyCfg = FlybyConfig.Default;
        TrackConfig trkCfg = TrackConfig.Default;
        var target = new CinemaTargetInput(true, new Vec3(120.0, 2200.0, 1800.0), CinemaTargetKind.BomberFormation);

        var flyState = new FlybyState();
        var trkState = new TrackState();
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 1500.0, speedMs: 115.0);

        // Warm-up JIT before measuring allocations.
        CameraCinemaModel.StepFlyby(ref flyState, in ac, 50.0, 1.0 / 60.0, in flyCfg);
        CameraCinemaModel.StepTrack(ref trkState, in ac, in target, 50.0, 1.0 / 60.0, in trkCfg);

        long flybyBytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => flyState.Reset(),
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    CinemaAircraftInput stepAc = LevelNorthFlight(north: i * 1.9, altitudeM: 1500.0, speedMs: 115.0);
                    _ = CameraCinemaModel.PredictFlybyAnchorHorizontal(in stepAc, flyState.PassCount, in flyCfg);
                    _ = CameraCinemaModel.StepFlyby(ref flyState, in stepAc, 50.0, 1.0 / 60.0, in flyCfg);
                }
            });

        long trackBytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => trkState.Reset(),
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    CinemaAircraftInput stepAc = LevelNorthFlight(north: i * 1.9, altitudeM: 1500.0, speedMs: 115.0);
                    _ = CameraCinemaModel.PredictTrackCameraHorizontal(in trkState, in stepAc, in target, 1.0 / 60.0, in trkCfg);
                    _ = CameraCinemaModel.StepTrack(ref trkState, in stepAc, in target, 50.0, 1.0 / 60.0, in trkCfg);
                }
            });

        Assert.Equal(0L, flybyBytes);
        Assert.Equal(0L, trackBytes);
    }

    [Fact]
    public void ApplyFlybyMouseControl_ZeroOffsets_LeavesPoseUnchanged()
    {
        FlybyConfig flyCfg = FlybyConfig.Default;
        var flyState = new FlybyState();
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 1200.0, speedMs: 110.0);
        CameraCinemaPose basePose = CameraCinemaModel.StepFlyby(
            ref flyState, in ac, 50.0, 1.0 / 60.0, in flyCfg);

        CameraCinemaPose adjusted = CameraCinemaModel.ApplyFlybyMouseControl(
            in basePose,
            yawOffsetRad: 0.0,
            pitchOffsetRad: 0.0,
            fovOffsetDeg: 0.0,
            anchorGroundHeightM: 50.0,
            minTerrainClearanceM: flyCfg.MinTerrainClearanceM);

        Assert.Equal(basePose, adjusted);
    }

    [Fact]
    public void ApplyFlybyMouseControl_OrbitAndZoom_PreservesRadiusClampsFovAndTerrain()
    {
        FlybyConfig flyCfg = FlybyConfig.Default;
        var flyState = new FlybyState();
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 70.0, speedMs: 95.0, groundHeightM: 50.0);
        CameraCinemaPose basePose = CameraCinemaModel.StepFlyby(
            ref flyState, in ac, 50.0, 1.0 / 60.0, in flyCfg);

        double baseRadius = (basePose.PositionEnu - basePose.LookTargetEnu).Length;
        CameraCinemaPose orbited = CameraCinemaModel.ApplyFlybyMouseControl(
            in basePose,
            yawOffsetRad: 0.85,
            pitchOffsetRad: 0.25,
            fovOffsetDeg: -10.0,
            anchorGroundHeightM: 50.0,
            minTerrainClearanceM: flyCfg.MinTerrainClearanceM);

        AssertFinitePose(in orbited);
        Assert.NotEqual(basePose.PositionEnu, orbited.PositionEnu);
        double newRadius = (orbited.PositionEnu - orbited.LookTargetEnu).Length;
        Assert.InRange(newRadius, baseRadius - 0.05, baseRadius + 0.05);
        Assert.Equal(basePose.FovDegrees - 10.0, orbited.FovDegrees, 6);

        // Extreme downward pitch and wide/narrow FOV clamps remain safe above terrain.
        CameraCinemaPose clampedDown = CameraCinemaModel.ApplyFlybyMouseControl(
            in basePose,
            yawOffsetRad: 0.0,
            pitchOffsetRad: -2.0,
            fovOffsetDeg: -100.0,
            anchorGroundHeightM: 50.0,
            minTerrainClearanceM: flyCfg.MinTerrainClearanceM);

        Assert.True(clampedDown.PositionEnu.Z >= 50.0 + flyCfg.MinTerrainClearanceM - 1e-6);
        Assert.Equal(18.0, clampedDown.FovDegrees, 6);

        CameraCinemaPose clampedWide = CameraCinemaModel.ApplyFlybyMouseControl(
            in basePose,
            yawOffsetRad: 0.0,
            pitchOffsetRad: 0.0,
            fovOffsetDeg: 100.0,
            anchorGroundHeightM: 50.0,
            minTerrainClearanceM: flyCfg.MinTerrainClearanceM);

        Assert.Equal(75.0, clampedWide.FovDegrees, 6);
    }

    [Fact]
    public void AllocationProbe_ApplyFlybyMouseControlAllocatesZeroBytes()
    {
        FlybyConfig flyCfg = FlybyConfig.Default;
        var flyState = new FlybyState();
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 1200.0, speedMs: 110.0);
        CameraCinemaPose basePose = CameraCinemaModel.StepFlyby(
            ref flyState, in ac, 50.0, 1.0 / 60.0, in flyCfg);

        _ = CameraCinemaModel.ApplyFlybyMouseControl(
            in basePose, 0.35, 0.12, -5.0, 50.0, flyCfg.MinTerrainClearanceM);

        long bytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => { },
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    _ = CameraCinemaModel.ApplyFlybyMouseControl(
                        in basePose, 0.35, 0.12, -5.0, 50.0, flyCfg.MinTerrainClearanceM);
                }
            });

        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void FlybyPositionedPose_HoldsExactUserOffsetWithoutDriftingOverheadOrReplanting()
    {
        FlybyConfig cfg = FlybyConfig.Default;
        double yawRad = 0.65;
        double pitchRad = 12.0 * DeterministicMath.DegToRad;
        double distanceM = 34.0;
        double fovDeg = 42.0;

        for (int step = 0; step < 300; step++)
        {
            CinemaAircraftInput ac = LevelNorthFlight(
                east: step * 0.4,
                north: step * 2.1,
                altitudeM: 1200.0 + step * 0.1,
                speedMs: 126.0,
                groundHeightM: 80.0);

            (double predE, double predN) = CameraCinemaModel.PredictFlybyPositionedHorizontal(
                in ac, yawRad, pitchRad, distanceM);
            CameraCinemaPose pose = CameraCinemaModel.ComputeFlybyPositionedPose(
                in ac, yawRad, pitchRad, distanceM, fovDeg,
                camGroundHeightM: 80.0,
                minTerrainClearanceM: cfg.MinTerrainClearanceM);

            AssertFinitePose(in pose);
            Assert.False(pose.ReplantedThisFrame);
            Assert.Equal(predE, pose.PositionEnu.X, precision: 6);
            Assert.Equal(predN, pose.PositionEnu.Y, precision: 6);

            Vec3 rel = pose.PositionEnu - ac.PositionEnu;
            Assert.InRange(rel.Length, distanceM - 1e-4, distanceM + 1e-4);
            double horiz = System.Math.Sqrt(rel.X * rel.X + rel.Y * rel.Y);
            double actualYaw = System.Math.Atan2(rel.Y, rel.X);
            double actualPitch = System.Math.Atan2(rel.Z, horiz);
            Assert.InRange(actualYaw, yawRad - 1e-5, yawRad + 1e-5);
            Assert.InRange(actualPitch, pitchRad - 1e-5, pitchRad + 1e-5);
            Assert.Equal(fovDeg, pose.FovDegrees, 6);
        }
    }

    [Fact]
    public void AllocationProbe_FlybyPositionedPoseAllocatesZeroBytes()
    {
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 1200.0, speedMs: 115.0);
        _ = CameraCinemaModel.PredictFlybyPositionedHorizontal(in ac, 0.4, 0.15, 32.0);
        _ = CameraCinemaModel.ComputeFlybyPositionedPose(in ac, 0.4, 0.15, 32.0, 40.5, 50.0, 12.0);

        long bytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => { },
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    _ = CameraCinemaModel.PredictFlybyPositionedHorizontal(in ac, 0.4, 0.15, 32.0);
                    _ = CameraCinemaModel.ComputeFlybyPositionedPose(in ac, 0.4, 0.15, 32.0, 40.5, 50.0, 12.0);
                }
            });

        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void EvaluateChaseSway_ZeroAmplitudesReturnsBaseAnglesAndClampsPitch()
    {
        CameraCinemaModel.EvaluateChaseSway(
            elapsedSeconds: 5.0,
            baseYawRad: -0.5,
            basePitchDeg: 14.0,
            yawAmpDeg: 0.0,
            pitchAmpDeg: 0.0,
            periodSeconds: 12.0,
            orbitRateDegPerSec: 0.0,
            out double yawRad,
            out double pitchDeg);

        Assert.Equal(-0.5, yawRad, 9);
        Assert.Equal(14.0, pitchDeg, 9);

        CameraCinemaModel.EvaluateChaseSway(
            elapsedSeconds: 3.0,
            baseYawRad: 0.0,
            basePitchDeg: 80.0,
            yawAmpDeg: 15.0,
            pitchAmpDeg: 20.0,
            periodSeconds: 10.0,
            orbitRateDegPerSec: 5.0,
            out double swayYaw,
            out double swayPitch);

        Assert.True(double.IsFinite(swayYaw));
        Assert.InRange(swayPitch, -12.0, 85.0);

        CameraCinemaModel.EvaluateChaseSway(
            elapsedSeconds: double.NaN,
            baseYawRad: 0.25,
            basePitchDeg: -30.0,
            yawAmpDeg: 10.0,
            pitchAmpDeg: 5.0,
            periodSeconds: 0.0,
            orbitRateDegPerSec: 2.0,
            out double safeYaw,
            out double safePitch);

        Assert.Equal(0.25, safeYaw, 9);
        Assert.Equal(-12.0, safePitch, 9);
    }

    [Fact]
    public void EvaluateChaseSway_ProducesBoundedSinusoidAndLinearOrbitDrift()
    {
        double baseYaw = 0.2;
        double basePitch = 12.0;
        double yawAmp = 14.0;
        double pitchAmp = 4.0;
        double period = 12.0;
        double orbitRate = 3.0;

        for (int i = 0; i <= 180; i++)
        {
            double t = i * 0.1;
            CameraCinemaModel.EvaluateChaseSway(
                t, baseYaw, basePitch, yawAmp, pitchAmp, period, orbitRate,
                out double yawRad, out double pitchDeg);

            double expectedOrbitRad = orbitRate * t * DeterministicMath.DegToRad;
            double swayDeltaDeg = (yawRad - baseYaw - expectedOrbitRad) / DeterministicMath.DegToRad;
            Assert.InRange(swayDeltaDeg, -yawAmp - 1e-6, yawAmp + 1e-6);
            Assert.InRange(pitchDeg, basePitch - pitchAmp - 1e-6, basePitch + pitchAmp + 1e-6);
        }
    }

    [Fact]
    public void StepFixedVantageCamera_SnapsFirstFrameSmoothsTargetAndAllocatesZeroBytes()
    {
        var state = new FixedVantageState();
        var anchor = new Vec3(200.0, 800.0, 220.0);
        var planePos = new Vec3(0.0, 100.0, 300.0);
        var impactPos = new Vec3(0.0, 900.0, 30.0);

        CameraCinemaPose first = CameraCinemaModel.StepFixedVantageCamera(
            ref state, anchor, planePos, fovDegrees: 44.0, deltaSeconds: 1.0 / 60.0, lookSmoothingTauSeconds: 0.25);

        AssertFinitePose(in first);
        Assert.Equal(anchor, first.PositionEnu);
        Assert.Equal(planePos, first.LookTargetEnu);
        Assert.Equal(44.0, first.FovDegrees, 6);

        CameraCinemaPose clampedFov = CameraCinemaModel.StepFixedVantageCamera(
            ref state, anchor, impactPos, fovDegrees: 120.0, deltaSeconds: 0.05, lookSmoothingTauSeconds: 0.25);
        Assert.Equal(80.0, clampedFov.FovDegrees, 6);
        Assert.True(clampedFov.LookTargetEnu.Y > planePos.Y && clampedFov.LookTargetEnu.Y < impactPos.Y);

        long bytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => state.Reset(),
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    _ = CameraCinemaModel.StepFixedVantageCamera(
                        ref state, anchor, impactPos, 44.0, 1.0 / 60.0, 0.25);
                }
            });
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void ComputeSmoothPanAlpha_RespectsDelayDurationAndSmoothstep()
    {
        Assert.Equal(0.0, CameraCinemaModel.ComputeSmoothPanAlpha(0.0, 4.0, 6.0), 6);
        Assert.Equal(0.0, CameraCinemaModel.ComputeSmoothPanAlpha(4.0, 4.0, 6.0), 6);
        Assert.Equal(0.5, CameraCinemaModel.ComputeSmoothPanAlpha(7.0, 4.0, 6.0), 6);
        Assert.Equal(1.0, CameraCinemaModel.ComputeSmoothPanAlpha(10.0, 4.0, 6.0), 6);
        Assert.Equal(1.0, CameraCinemaModel.ComputeSmoothPanAlpha(15.0, 4.0, 6.0), 6);
        Assert.Equal(1.0, CameraCinemaModel.ComputeSmoothPanAlpha(5.0, 4.0, 0.0), 6);
        Assert.Equal(0.0, CameraCinemaModel.ComputeSmoothPanAlpha(double.NaN, 4.0, 6.0), 6);
    }

    private static void AssertFinitePose(in CameraCinemaPose pose)
    {
        Assert.True(double.IsFinite(pose.PositionEnu.X) && double.IsFinite(pose.PositionEnu.Y) && double.IsFinite(pose.PositionEnu.Z));
        Assert.True(double.IsFinite(pose.LookTargetEnu.X) && double.IsFinite(pose.LookTargetEnu.Y) && double.IsFinite(pose.LookTargetEnu.Z));
        Assert.True(double.IsFinite(pose.UpEnu.X) && double.IsFinite(pose.UpEnu.Y) && double.IsFinite(pose.UpEnu.Z));
        Assert.True(double.IsFinite(pose.FovDegrees) && pose.FovDegrees > 0.0);
    }
}
