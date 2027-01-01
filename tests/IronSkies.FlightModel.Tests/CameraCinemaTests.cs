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

    [Fact]
    public void Track_180DegreeFlip_NeverCollapsesAndClampsAxisAngularRate()
    {
        var state = new TrackState();
        TrackConfig cfg = TrackConfig.Default;
        CinemaAircraftInput ac = LevelNorthFlight(east: 0.0, north: 0.0, altitudeM: 1200.0, speedMs: 0.0);
        var ahead = new CinemaTargetInput(true, new Vec3(0.0, 500.0, 1200.0), CinemaTargetKind.EnemyBandit);
        var behind = new CinemaTargetInput(true, new Vec3(0.0, -500.0, 1200.0), CinemaTargetKind.EnemyBandit);

        const double dt = 1.0 / 60.0;
        CameraCinemaPose p0 = CameraCinemaModel.StepTrack(ref state, in ac, in ahead, 50.0, dt, in cfg);
        AssertFinitePose(in p0);
        Vec3 prevAxis = state.SmoothedAxisEnu;
        Vec3 prevLook = state.SmoothedLookDirEnu;
        double maxAxisStepSeen = 0.0;
        double maxLookStepSeen = 0.0;

        for (int i = 0; i < 180; i++)
        {
            CameraCinemaPose pose = CameraCinemaModel.StepTrack(ref state, in ac, in behind, 50.0, dt, in cfg);
            AssertFinitePose(in pose);
            Assert.InRange(state.SmoothedAxisEnu.Length, 0.9999, 1.0001);
            Assert.InRange(state.SmoothedLookDirEnu.Length, 0.9999, 1.0001);

            double axisStep = System.Math.Acos(System.Math.Clamp(prevAxis.Dot(state.SmoothedAxisEnu), -1.0, 1.0));
            double lookStep = System.Math.Acos(System.Math.Clamp(prevLook.Dot(state.SmoothedLookDirEnu), -1.0, 1.0));
            maxAxisStepSeen = System.Math.Max(maxAxisStepSeen, axisStep);
            maxLookStepSeen = System.Math.Max(maxLookStepSeen, lookStep);
            Assert.True(axisStep <= CameraCinemaModel.MaxTrackAxisAngularRateRadS * dt + 1e-6,
                $"Axis step {axisStep:F5} rad exceeded clamp {CameraCinemaModel.MaxTrackAxisAngularRateRadS * dt:F5}");
            Assert.True(lookStep <= CameraCinemaModel.MaxTrackLookAngularRateRadS * dt + 1e-6,
                $"Look step {lookStep:F5} rad exceeded clamp {CameraCinemaModel.MaxTrackLookAngularRateRadS * dt:F5}");

            prevAxis = state.SmoothedAxisEnu;
            prevLook = state.SmoothedLookDirEnu;
        }

        Assert.True(maxAxisStepSeen > 0.01);
        Assert.True(maxLookStepSeen > 0.005);
        // After 3 seconds at up to 1.6 rad/s, camera has rotated cleanly onto the rear target (pi rad = ~1.96 s).
        Assert.True(state.SmoothedAxisEnu.Dot(new Vec3(0.0, -1.0, 0.0)) > 0.95,
            $"Axis did not converge to rear target: {state.SmoothedAxisEnu}");
    }

    [Fact]
    public void Track_CloseOvershootPass_DampsAndHoldsAxisWithoutWhip()
    {
        var state = new TrackState();
        TrackConfig cfg = TrackConfig.Default;
        CinemaAircraftInput ac = LevelNorthFlight(east: 0.0, north: 0.0, altitudeM: 1200.0, speedMs: 0.0);
        var farAhead = new CinemaTargetInput(true, new Vec3(0.0, 400.0, 1200.0), CinemaTargetKind.EnemyBandit);
        const double dt = 1.0 / 60.0;

        _ = CameraCinemaModel.StepTrack(ref state, in ac, in farAhead, 50.0, dt, in cfg);
        Vec3 baselineAxis = state.SmoothedAxisEnu;

        // Within the 12 m hold radius, opposite azimuth must not whip the axis at all.
        var insideHold = new CinemaTargetInput(true, new Vec3(8.0, -2.0, 1200.0), CinemaTargetKind.EnemyBandit);
        CameraCinemaPose held = CameraCinemaModel.StepTrack(ref state, in ac, in insideHold, 50.0, dt, in cfg);
        AssertFinitePose(in held);
        double heldDelta = System.Math.Acos(System.Math.Clamp(baselineAxis.Dot(state.SmoothedAxisEnu), -1.0, 1.0));
        Assert.True(heldDelta < 1e-6, $"Expected axis held inside 12 m, got {heldDelta:F6} rad");

        // Between 12 m and 55 m (e.g. 25 m abeam), step must be strictly damped well below 1.6 rad/s.
        var closeAbeam = new CinemaTargetInput(true, new Vec3(25.0, 0.0, 1200.0), CinemaTargetKind.EnemyBandit);
        CameraCinemaPose damped = CameraCinemaModel.StepTrack(ref state, in ac, in closeAbeam, 50.0, dt, in cfg);
        AssertFinitePose(in damped);
        double dampedDelta = System.Math.Acos(System.Math.Clamp(baselineAxis.Dot(state.SmoothedAxisEnu), -1.0, 1.0));
        Assert.True(dampedDelta < CameraCinemaModel.MaxTrackAxisAngularRateRadS * dt * 0.25,
            $"Expected damped step at 25 m, got {dampedDelta:F6} rad");
    }

    [Fact]
    public void Track_HasTargetToggle_KeepsConsistent200mLookRayAndBoundedRate()
    {
        var state = new TrackState();
        TrackConfig cfg = TrackConfig.Default;
        CinemaAircraftInput ac = LevelNorthFlight(east: 0.0, north: 0.0, altitudeM: 1200.0, speedMs: 110.0);
        var sideTarget = new CinemaTargetInput(true, new Vec3(600.0, 200.0, 1240.0), CinemaTargetKind.EnemyBandit);
        const double dt = 1.0 / 60.0;

        CameraCinemaPose withTarget = CameraCinemaModel.StepTrack(ref state, in ac, in sideTarget, 50.0, dt, in cfg);
        double targetRayLen = (withTarget.LookTargetEnu - withTarget.PositionEnu).Length;
        Assert.InRange(targetRayLen, 199.9, 200.1);

        Vec3 prevLookDir = (withTarget.LookTargetEnu - withTarget.PositionEnu).NormalizedOrZero();
        for (int i = 0; i < 60; i++)
        {
            CameraCinemaPose solo = CameraCinemaModel.StepTrack(
                ref state, in ac, CinemaTargetInput.None, 50.0, dt, in cfg);
            AssertFinitePose(in solo);
            double soloRayLen = (solo.LookTargetEnu - solo.PositionEnu).Length;
            Assert.InRange(soloRayLen, 199.9, 200.1);

            Vec3 lookDir = (solo.LookTargetEnu - solo.PositionEnu).NormalizedOrZero();
            double stepRad = System.Math.Acos(System.Math.Clamp(prevLookDir.Dot(lookDir), -1.0, 1.0));
            Assert.True(stepRad <= CameraCinemaModel.MaxTrackLookAngularRateRadS * dt + 1e-6,
                $"Look toggle step {stepRad:F5} rad exceeded clamp {CameraCinemaModel.MaxTrackLookAngularRateRadS * dt:F5}");
            prevLookDir = lookDir;
        }
    }

    [Fact]
    public void UpdateTargetSwitchHysteresis_EnforcesRatioAndHoldTime()
    {
        double hold = 0.0;
        // Rival at 0.75x distance (> 0.72x threshold) must never switch.
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(false, 750.0, 1000.0, 0.25, ref hold));
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(true, 750.0, 1000.0, 1.0, ref hold));
        Assert.Equal(0.0, hold);

        // Rival at 0.60x distance (< 0.72x) must wait >= 0.5 s continuously.
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(false, 600.0, 1000.0, 0.2, ref hold));
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(true, 600.0, 1000.0, 0.2, ref hold));
        Assert.True(hold >= 0.39 && hold < 0.5);

        // Switching candidate resets timer.
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(false, 500.0, 1000.0, 0.2, ref hold));
        Assert.InRange(hold, 0.19, 0.21);

        // Slipping back above 0.72x clears timer.
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(true, 800.0, 1000.0, 0.4, ref hold));
        Assert.Equal(0.0, hold);

        // Holding < 0.72x for >= 0.5 s switches cleanly and resets timer.
        Assert.False(CameraCinemaModel.UpdateTargetSwitchHysteresis(false, 550.0, 1000.0, 0.3, ref hold));
        Assert.True(CameraCinemaModel.UpdateTargetSwitchHysteresis(true, 550.0, 1000.0, 0.25, ref hold));
        Assert.Equal(0.0, hold);
    }

    [Fact]
    public void AllocationProbe_TrackAntiWhipAndHysteresisAllocateZeroBytes()
    {
        TrackConfig cfg = TrackConfig.Default;
        var state = new TrackState();
        CinemaAircraftInput ac = LevelNorthFlight(altitudeM: 1200.0, speedMs: 110.0);
        var ahead = new CinemaTargetInput(true, new Vec3(0.0, 500.0, 1200.0), CinemaTargetKind.EnemyBandit);
        var behind = new CinemaTargetInput(true, new Vec3(0.0, -500.0, 1200.0), CinemaTargetKind.EnemyBandit);
        var close = new CinemaTargetInput(true, new Vec3(20.0, -5.0, 1200.0), CinemaTargetKind.EnemyBandit);
        double hold = 0.0;

        // Warm up JIT.
        CameraCinemaModel.StepTrack(ref state, in ac, in ahead, 50.0, 1.0 / 60.0, in cfg);
        CameraCinemaModel.StepTrack(ref state, in ac, in behind, 50.0, 1.0 / 60.0, in cfg);
        CameraCinemaModel.StepTrack(ref state, in ac, in close, 50.0, 1.0 / 60.0, in cfg);
        CameraCinemaModel.StepTrack(ref state, in ac, CinemaTargetInput.None, 50.0, 1.0 / 60.0, in cfg);
        _ = CameraCinemaModel.UpdateTargetSwitchHysteresis(true, 500.0, 1000.0, 1.0 / 60.0, ref hold);

        long bytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => { state.Reset(); hold = 0.0; },
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    CinemaTargetInput tgt = (i & 3) switch
                    {
                        0 => ahead,
                        1 => behind,
                        2 => close,
                        _ => CinemaTargetInput.None,
                    };
                    _ = CameraCinemaModel.StepTrack(ref state, in ac, in tgt, 50.0, 1.0 / 60.0, in cfg);
                    _ = CameraCinemaModel.UpdateTargetSwitchHysteresis((i & 1) == 0, 500.0, 1000.0, 1.0 / 60.0, ref hold);
                }
            });

        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void StepContinuousUpHint_ZenithCrossingHasZeroRollSnapAndAllocatesZeroBytes()
    {
        const double dt = 1.0 / 60.0;
        Vec3 localUp = Vec3.UnitZ;
        Vec3 fallbackFwd = Vec3.UnitY;
        Vec3 smoothedUp = default;
        bool hasUp = false;

        // Start well below the pole so the up vector is aligned with world up.
        Vec3 prevView = new(0.0, System.Math.Cos(70.0 * System.Math.PI / 180.0), System.Math.Sin(70.0 * System.Math.PI / 180.0));
        Vec3 prevUp = CameraCinemaModel.StepContinuousUpHint(
            ref smoothedUp, ref hasUp, prevView, localUp, fallbackFwd, dt, reset: true);
        Assert.True(hasUp);
        Assert.InRange(prevUp.Length, 0.999999, 1.000001);
        Assert.True(System.Math.Abs(prevUp.Dot(prevView)) < 1e-6);

        double maxRollDeg = 0.0;
        // Sweep smoothly past +90 deg zenith (70 -> 90 -> 110 deg at 60 fps over 2 s).
        for (int i = 1; i <= 120; i++)
        {
            double pitchRad = (70.0 + 40.0 * i / 120.0) * System.Math.PI / 180.0;
            Vec3 view = new(0.0, System.Math.Cos(pitchRad), System.Math.Sin(pitchRad));
            Vec3 curUp = CameraCinemaModel.StepContinuousUpHint(
                ref smoothedUp, ref hasUp, view, localUp, fallbackFwd, dt);

            Assert.InRange(curUp.Length, 0.999999, 1.000001);
            Assert.True(System.Math.Abs(curUp.Dot(view)) < 1e-6);

            // Measure pure roll delta between parallel-transported prevUp and curUp in the view plane.
            Vec3 transportedPrev = (prevUp - view * prevUp.Dot(view)).NormalizedOrZero();
            double rollDeg = System.Math.Acos(System.Math.Clamp(transportedPrev.Dot(curUp), -1.0, 1.0)) * 180.0 / System.Math.PI;
            maxRollDeg = System.Math.Max(maxRollDeg, rollDeg);
            Assert.True(rollDeg < 3.0, $"Zenith crossing frame {i} roll delta {rollDeg:F3} deg >= 3.0 deg");

            prevView = view;
            prevUp = curUp;
        }

        Assert.True(maxRollDeg < 3.0);

        // Reset re-levels immediately onto the orthogonalized safe up hint for a horizontal view.
        Vec3 levelView = Vec3.UnitY;
        Vec3 resetUp = CameraCinemaModel.StepContinuousUpHint(
            ref smoothedUp, ref hasUp, levelView, localUp, fallbackFwd, dt, reset: true);
        Assert.True(resetUp.Dot(Vec3.UnitZ) > 0.999999);

        // Zero-allocation check across zenith sweeps.
        long bytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => { smoothedUp = default; hasUp = false; },
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    double pitchRad = (65.0 + 50.0 * (i % 120) / 120.0) * System.Math.PI / 180.0;
                    Vec3 view = new(0.0, System.Math.Cos(pitchRad), System.Math.Sin(pitchRad));
                    _ = CameraCinemaModel.StepContinuousUpHint(
                        ref smoothedUp, ref hasUp, view, localUp, fallbackFwd, dt);
                }
            });
        Assert.Equal(0L, bytes);
    }

    private static void AssertFinitePose(in CameraCinemaPose pose)
    {
        Assert.True(double.IsFinite(pose.PositionEnu.X) && double.IsFinite(pose.PositionEnu.Y) && double.IsFinite(pose.PositionEnu.Z));
        Assert.True(double.IsFinite(pose.LookTargetEnu.X) && double.IsFinite(pose.LookTargetEnu.Y) && double.IsFinite(pose.LookTargetEnu.Z));
        Assert.True(double.IsFinite(pose.UpEnu.X) && double.IsFinite(pose.UpEnu.Y) && double.IsFinite(pose.UpEnu.Z));
        Assert.True(double.IsFinite(pose.FovDegrees) && pose.FovDegrees > 0.0);
    }
}
