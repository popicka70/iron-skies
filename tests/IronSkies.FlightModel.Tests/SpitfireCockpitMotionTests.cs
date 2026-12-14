using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class SpitfireCockpitMotionTests
{
    [Fact]
    public void StickAngles_NeutralIsZero()
    {
        var angles = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.0, 0.0);
        Assert.Equal(0.0f, angles.ColumnPitchDeg);
        Assert.Equal(0.0f, angles.SpadeRollDeg);
    }

    [Fact]
    public void StickAngles_PitchAndRollRespectSignAndTravelLimits()
    {
        // Pull back (+1 elevator) -> column tilts aft (+X rotation in Godot)
        var pullBack = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(1.0, 0.0);
        Assert.Equal(SpitfireCockpitMotionModel.StickPitchMaxDeg, pullBack.ColumnPitchDeg, precision: 4);
        Assert.Equal(0.0f, pullBack.SpadeRollDeg, precision: 4);

        // Push forward (-1 elevator) -> column tilts forward (-X rotation in Godot)
        var pushFwd = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(-1.0, 0.0);
        Assert.Equal(-SpitfireCockpitMotionModel.StickPitchMaxDeg, pushFwd.ColumnPitchDeg, precision: 4);

        // Roll right (+1 aileron) -> spade grip pivots right (-Z rotation in Godot)
        var rollRight = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.0, 1.0);
        Assert.Equal(0.0f, rollRight.ColumnPitchDeg, precision: 4);
        Assert.Equal(-SpitfireCockpitMotionModel.SpadeGripRollMaxDeg, rollRight.SpadeRollDeg, precision: 4);

        // Roll left (-1 aileron) -> spade grip pivots left (+Z rotation in Godot)
        var rollLeft = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.0, -1.0);
        Assert.Equal(SpitfireCockpitMotionModel.SpadeGripRollMaxDeg, rollLeft.SpadeRollDeg, precision: 4);
    }

    [Fact]
    public void StickAngles_ClampsOutOfRangeAndNonFiniteInputs()
    {
        var clamped = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(2.5, -3.0);
        Assert.Equal(SpitfireCockpitMotionModel.StickPitchMaxDeg, clamped.ColumnPitchDeg, precision: 4);
        Assert.Equal(SpitfireCockpitMotionModel.SpadeGripRollMaxDeg, clamped.SpadeRollDeg, precision: 4);

        var nan = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(double.NaN, double.PositiveInfinity);
        Assert.Equal(0.0f, nan.ColumnPitchDeg);
        Assert.Equal(0.0f, nan.SpadeRollDeg);
    }

    [Fact]
    public void StickAngles_DoesNotAllocate()
    {
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.4, -0.6);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                var a = SpitfireCockpitMotionModel.ComputeStickAnglesDeg((i % 21 - 10) * 0.1, (i % 19 - 9) * 0.1);
                sink += a.ColumnPitchDeg + a.SpadeRollDeg;
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void RudderPedals_ParallelLinkOpposingTravel()
    {
        var neutral = SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM(0.0);
        Assert.Equal(0.0f, neutral.LeftDeltaZ);
        Assert.Equal(0.0f, neutral.RightDeltaZ);

        // Right rudder (+1): right pedal moves forward (-Z), left pedal moves aft (+Z)
        var right = SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM(1.0);
        Assert.Equal(SpitfireCockpitMotionModel.RudderPedalTravelM, right.LeftDeltaZ, precision: 5);
        Assert.Equal(-SpitfireCockpitMotionModel.RudderPedalTravelM, right.RightDeltaZ, precision: 5);

        // Left rudder (-1): left pedal moves forward (-Z), right pedal moves aft (+Z)
        var left = SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM(-1.0);
        Assert.Equal(-SpitfireCockpitMotionModel.RudderPedalTravelM, left.LeftDeltaZ, precision: 5);
        Assert.Equal(SpitfireCockpitMotionModel.RudderPedalTravelM, left.RightDeltaZ, precision: 5);
    }

    [Fact]
    public void EngineLevers_SweepForwardForOpenAndAftForShut()
    {
        var shut = SpitfireCockpitMotionModel.ComputeEngineLeversDeg(0.0, 700.0, 700.0, 3000.0, 0.0);
        Assert.Equal(SpitfireCockpitMotionModel.ThrottleHalfArcDeg, shut.ThrottlePitchDeg, precision: 4);
        Assert.Equal(SpitfireCockpitMotionModel.PropHalfArcDeg, shut.PropPitchDeg, precision: 4);
        Assert.Equal(SpitfireCockpitMotionModel.MixtureHalfArcDeg, shut.MixturePitchDeg, precision: 4);

        var open = SpitfireCockpitMotionModel.ComputeEngineLeversDeg(1.0, 3000.0, 700.0, 3000.0, 1.0);
        Assert.Equal(-SpitfireCockpitMotionModel.ThrottleHalfArcDeg, open.ThrottlePitchDeg, precision: 4);
        Assert.Equal(-SpitfireCockpitMotionModel.PropHalfArcDeg, open.PropPitchDeg, precision: 4);
        Assert.Equal(-SpitfireCockpitMotionModel.MixtureHalfArcDeg, open.MixturePitchDeg, precision: 4);

        var mid = SpitfireCockpitMotionModel.ComputeEngineLeversDeg(0.5, 1850.0, 700.0, 3000.0, 0.5);
        Assert.Equal(0.0f, mid.ThrottlePitchDeg, precision: 4);
        Assert.Equal(0.0f, mid.PropPitchDeg, precision: 4);
        Assert.Equal(0.0f, mid.MixturePitchDeg, precision: 4);
    }

    [Fact]
    public void TrimWheelsAndIndicator_FollowAp1565jDirectionsAndTurns()
    {
        var neutral = SpitfireCockpitMotionModel.ComputeTrimAnglesDeg(0.0, 0.0);
        Assert.Equal(0.0f, neutral.ElevatorWheelDeg);
        Assert.Equal(0.0f, neutral.RudderWheelDeg);
        Assert.Equal(0.0f, neutral.ElevatorIndicatorDeg);

        // Nose up (+1): wheel rolls aft (+720 deg = 2 turns), panel pointer swings up (+50 deg)
        // Starboard rudder trim (+1): wheel rotates clockwise looking at port wall (-180 deg = 0.5 turn)
        var max = SpitfireCockpitMotionModel.ComputeTrimAnglesDeg(1.0, 1.0);
        Assert.Equal(720.0f, max.ElevatorWheelDeg, precision: 3);
        Assert.Equal(-180.0f, max.RudderWheelDeg, precision: 3);
        Assert.Equal(50.0f, max.ElevatorIndicatorDeg, precision: 3);
    }

    [Fact]
    public void PedalsLeversTrim_DoNotAllocate()
    {
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM(0.3);
            _ = SpitfireCockpitMotionModel.ComputeEngineLeversDeg(0.7, 2400, 700, 3000, 0.85);
            _ = SpitfireCockpitMotionModel.ComputeTrimAnglesDeg(-0.2, 0.4);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                var p = SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM((i % 11 - 5) * 0.2);
                var l = SpitfireCockpitMotionModel.ComputeEngineLeversDeg(0.6, 1800 + (i % 1000), 700, 3000, 0.85);
                var t = SpitfireCockpitMotionModel.ComputeTrimAnglesDeg((i % 7 - 3) * 0.3, (i % 5 - 2) * 0.4);
                sink += p.LeftDeltaZ + p.RightDeltaZ + l.ThrottlePitchDeg + l.PropPitchDeg + l.MixturePitchDeg
                    + t.ElevatorWheelDeg + t.RudderWheelDeg + t.ElevatorIndicatorDeg;
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void UndercarriageState_ReflectsUpTransitDownAndSelectorTravel()
    {
        var up = SpitfireCockpitMotionModel.ComputeUndercarriageState(0.0);
        Assert.Equal(SpitfireCockpitMotionModel.GearLampState.Up, up.LampState);
        Assert.True(up.UpLit);
        Assert.False(up.DownLit);
        Assert.Equal(SpitfireCockpitMotionModel.ChassisSelectorUpDeg, up.SelectorPitchDeg, precision: 4);

        var transit = SpitfireCockpitMotionModel.ComputeUndercarriageState(0.5);
        Assert.Equal(SpitfireCockpitMotionModel.GearLampState.Transit, transit.LampState);
        Assert.False(transit.UpLit);
        Assert.False(transit.DownLit);
        Assert.Equal(
            0.5f * (SpitfireCockpitMotionModel.ChassisSelectorUpDeg + SpitfireCockpitMotionModel.ChassisSelectorDownDeg),
            transit.SelectorPitchDeg,
            precision: 4);

        var down = SpitfireCockpitMotionModel.ComputeUndercarriageState(1.0);
        Assert.Equal(SpitfireCockpitMotionModel.GearLampState.Down, down.LampState);
        Assert.False(down.UpLit);
        Assert.True(down.DownLit);
        Assert.Equal(SpitfireCockpitMotionModel.ChassisSelectorDownDeg, down.SelectorPitchDeg, precision: 4);
    }

    [Fact]
    public void FlapLever_MapsUpAndDownPositions()
    {
        Assert.Equal(SpitfireCockpitMotionModel.FlapLeverUpDeg, SpitfireCockpitMotionModel.ComputeFlapLeverDeg(0.0), precision: 4);
        Assert.Equal(SpitfireCockpitMotionModel.FlapLeverDownDeg, SpitfireCockpitMotionModel.ComputeFlapLeverDeg(1.0), precision: 4);
        Assert.Equal(
            0.5f * (SpitfireCockpitMotionModel.FlapLeverUpDeg + SpitfireCockpitMotionModel.FlapLeverDownDeg),
            SpitfireCockpitMotionModel.ComputeFlapLeverDeg(0.5),
            precision: 4);
    }

    [Fact]
    public void GearAndFlaps_DoNotAllocate()
    {
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCockpitMotionModel.ComputeUndercarriageState(0.5);
            _ = SpitfireCockpitMotionModel.ComputeFlapLeverDeg(0.5);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                double frac = (i % 101) * 0.01;
                var g = SpitfireCockpitMotionModel.ComputeUndercarriageState(frac);
                sink += g.SelectorPitchDeg + (g.UpLit ? 1f : 0f) + (g.DownLit ? 2f : 0f);
                sink += SpitfireCockpitMotionModel.ComputeFlapLeverDeg(frac);
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void MirrorScheduler_UpdatesImmediatelyThenThrottlesAndDisablesOutsideCockpit()
    {
        double acc = 0.0;
        bool force = true;
        double interval = SpitfireCockpitMotionModel.MirrorUpdateIntervalSec;

        // First active frame fires immediately (so screenshots never see a blank mirror)
        Assert.True(SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 1.0 / 600.0, interval, true, ref force));
        Assert.False(force);

        // Next 30 frames at 600 Hz (~0.05 s < 0.0667 s) do not trigger
        int updates = 0;
        for (int i = 0; i < 30; i++)
        {
            if (SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 1.0 / 600.0, interval, true, ref force))
            {
                updates++;
            }
        }
        Assert.Equal(0, updates);

        // Over 1 full second at 600 Hz, roughly 15 updates fire
        acc = 0.0;
        for (int i = 0; i < 600; i++)
        {
            if (SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 1.0 / 600.0, interval, true, ref force))
            {
                updates++;
            }
        }
        Assert.InRange(updates, 14, 15);

        // Outside cockpit view: never fires and resets accumulator
        force = true;
        Assert.False(SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 0.5, interval, false, ref force));
        Assert.Equal(0.0, acc);
    }

    // Corners of a 0.24 x 0.08 x 0.02 m mirror glass box centred at (cx, cy, cz) in camera space.
    private static double[] MirrorBox(double cx, double cy, double cz)
    {
        var xyz = new double[24];
        for (int i = 0; i < 8; i++)
        {
            xyz[3 * i] = cx + ((i & 1) == 0 ? -0.12 : 0.12);
            xyz[3 * i + 1] = cy + ((i & 2) == 0 ? -0.04 : 0.04);
            xyz[3 * i + 2] = cz + ((i & 4) == 0 ? -0.01 : 0.01);
        }
        return xyz;
    }

    [Fact]
    public void MirrorFrustum_VisibleAheadHiddenLookingSidewaysOrAft()
    {
        // 75 deg vertical FOV on a 16:9 view: tan(37.5 deg) = 0.767, horizontal 0.767 * 1.78.
        const double tanV = 0.7673;
        const double tanH = tanV * 3608.0 / 2030.0;
        double margin = SpitfireCockpitMotionModel.MirrorFrustumMarginDeg * System.Math.PI / 180.0;

        // Mirror 0.6 m ahead and 0.25 m up of the eye, camera looking forward: visible.
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(MirrorBox(0.0, 0.25, -0.6), tanH, tanV, margin));
        // Head turned 90 deg right: the mirror is at the camera's left (-X), level with the eye.
        Assert.False(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(MirrorBox(-0.6, 0.25, 0.0), tanH, tanV, margin));
        // Head turned 90 deg left.
        Assert.False(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(MirrorBox(0.6, 0.25, 0.0), tanH, tanV, margin));
        // Looking aft over the shoulder: behind the camera.
        Assert.False(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(MirrorBox(0.0, 0.25, 0.6), tanH, tanV, margin));
        // Looking steeply down at the floor: the mirror is above the top edge.
        Assert.False(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(MirrorBox(0.0, 0.65, 0.05), tanH, tanV, margin));
    }

    [Fact]
    public void MirrorFrustum_PointsJustOutsideTheEdgeCountAsVisibleWithinTheMargin()
    {
        const double tan45 = 1.0;
        double margin = 5.0 * System.Math.PI / 180.0;
        static double X(double deg) => System.Math.Tan(deg * System.Math.PI / 180.0);
        // 3 deg outside the right edge (48 deg off axis): inside the 5 deg margin.
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView([X(48.0), 0.0, -1.0], tan45, tan45, margin));
        // 8 deg outside: hidden; visible once one corner reaches back inside.
        Assert.False(SpitfireCockpitMotionModel.ArePointsInPerspectiveView([X(53.0), 0.0, -1.0], tan45, tan45, margin));
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(
            [X(53.0), 0.0, -1.0, X(40.0), 0.0, -1.0], tan45, tan45, margin));
        // Corners on opposite sides of the view (a box straddling it) are visible although
        // none is inside: the box is hidden only when all corners are outside the same plane.
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView(
            [X(60.0), 0.0, -1.0, -X(60.0), 0.0, -1.0], tan45, tan45, 0.0));
        // Invalid input fails visible.
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView([double.NaN, 0.0, 1.0], tan45, tan45, margin));
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView([0.0, 0.0, 1.0], double.PositiveInfinity, tan45, margin));
        Assert.True(SpitfireCockpitMotionModel.ArePointsInPerspectiveView([], tan45, tan45, margin));
    }

    [Fact]
    public void MirrorOptions_DefaultKeepsNearCellsWithoutBlocksAndFlagsSelectTheAlternatives()
    {
        MirrorOptions d = MirrorOptions.Parse(["--quality", "ultra"], out string? unknown);
        Assert.Null(unknown);
        Assert.Equal(MirrorOptions.Default, d);
        Assert.True(d.LiteEnvironment);
        Assert.True(d.UnshadowedSun);
        Assert.Equal(MirrorStructures.NearCells, d.Structures);
        Assert.False(d.Every);

        Assert.Equal(MirrorStructures.None, MirrorOptions.Parse(["--mirror-exp", "no-structures"], out _).Structures);
        Assert.Equal(MirrorStructures.All, MirrorOptions.Parse(["--mirror-exp", "structures"], out _).Structures);

        MirrorOptions legacy = MirrorOptions.Parse(["--mirror-exp", "legacy"], out _);
        Assert.False(legacy.LiteEnvironment);
        Assert.False(legacy.UnshadowedSun);
        Assert.Equal(MirrorStructures.All, legacy.Structures);

        MirrorOptions combo = MirrorOptions.Parse(["--mirror-exp", "every, gpu,shadow,far=6000,lod=8,bogus"], out unknown);
        Assert.True(combo.Every);
        Assert.True(combo.GpuStats);
        Assert.False(combo.UnshadowedSun);
        Assert.True(combo.LiteEnvironment);
        Assert.Equal(MirrorStructures.NearCells, combo.Structures);
        Assert.Equal(6000.0f, combo.Far);
        Assert.Equal(8.0f, combo.Lod);
        Assert.Equal("bogus", unknown);

        // A trailing flag without a value keeps the default.
        Assert.Equal(MirrorOptions.Default, MirrorOptions.Parse(["--mirror-exp"], out _));
    }

    [Fact]
    public void MirrorScheduler_RefreshesOnTheFrameTheMirrorReturnsIntoView()
    {
        // StepMirror re-arms the immediate refresh whenever the mirror is hidden, so the first
        // visible frame after a head turn renders at once instead of waiting for the 15 Hz slot.
        double acc = 0.0;
        bool force = true;
        double interval = SpitfireCockpitMotionModel.MirrorUpdateIntervalSec;
        Assert.True(SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 0.01, interval, true, ref force));
        Assert.False(SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 0.01, interval, true, ref force));
        force = true; // hidden for a frame
        Assert.False(SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 0.01, interval, false, ref force));
        Assert.True(SpitfireCockpitMotionModel.ShouldUpdateMirror(ref acc, 0.01, interval, true, ref force));
    }

    [Fact]
    public void PilotLife_ZeroWhenDisabledOrEngineOffAt1G()
    {
        var state = default(SpitfireCockpitMotionModel.PilotLifeState);

        // Disabled -> strictly zero even at high RPM and high G
        var off = SpitfireCockpitMotionModel.StepPilotLife(ref state, 1.0 / 60.0, 2800.0, 4.5, 0.1, enabled: false);
        Assert.Equal(SpitfireCockpitMotionModel.PilotLifeOffsets.Zero, off);

        // Engine off (0 RPM) at 1.0 G level -> strictly zero vibration and zero G-offset
        for (int i = 0; i < 60; i++)
        {
            var idle = SpitfireCockpitMotionModel.StepPilotLife(ref state, 1.0 / 60.0, 0.0, 1.0, 0.0, enabled: true);
            Assert.Equal(0.0f, idle.EyeOffsetX);
            Assert.Equal(0.0f, idle.EyeOffsetY);
            Assert.Equal(0.0f, idle.EyeOffsetZ);
            Assert.Equal(0.0f, idle.PanelOffsetX);
            Assert.Equal(0.0f, idle.PanelOffsetY);
            Assert.Equal(0.0f, idle.PanelOffsetZ);
        }
    }

    [Fact]
    public void PilotLife_EngineRpmVibratesEyeAndPanelAndHighGSinksHead()
    {
        var state = default(SpitfireCockpitMotionModel.PilotLifeState);
        float maxPanelY = 0.0f;
        float maxEyeVibY = 0.0f;
        for (int i = 0; i < 120; i++)
        {
            var o = SpitfireCockpitMotionModel.StepPilotLife(ref state, 1.0 / 120.0, 2600.0, 1.0, 0.0, enabled: true);
            maxPanelY = System.Math.Max(maxPanelY, System.Math.Abs(o.PanelOffsetY));
            maxEyeVibY = System.Math.Max(maxEyeVibY, System.Math.Abs(o.EyeOffsetY));
        }

        // Subtle, realistic sub-2mm vibration at 2600 RPM
        Assert.InRange(maxPanelY, 0.0002f, 0.0020f);
        Assert.InRange(maxEyeVibY, 0.0001f, 0.0015f);

        // Pull 4.5 G manoeuvre with engine off to isolate G-induced head sink cleanly
        state.Reset();
        SpitfireCockpitMotionModel.PilotLifeOffsets last = default;
        for (int i = 0; i < 120; i++)
        {
            last = SpitfireCockpitMotionModel.StepPilotLife(ref state, 1.0 / 60.0, 0.0, 4.5, 0.0, enabled: true);
        }
        Assert.InRange(last.EyeOffsetY, -SpitfireCockpitMotionModel.MaxPositiveGSinkM, -0.020f);
        Assert.True(last.EyeOffsetZ > 0.004f);

        // Negative -1.5 G pushover lifts head within canopy crown clearance
        state.Reset();
        for (int i = 0; i < 120; i++)
        {
            last = SpitfireCockpitMotionModel.StepPilotLife(ref state, 1.0 / 60.0, 0.0, -1.5, 0.0, enabled: true);
        }
        Assert.InRange(last.EyeOffsetY, 0.012f, SpitfireCockpitMotionModel.MaxNegativeGLiftM);
    }

    [Fact]
    public void PilotLife_DoesNotAllocate()
    {
        var state = default(SpitfireCockpitMotionModel.PilotLifeState);
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCockpitMotionModel.StepPilotLife(ref state, 1.0 / 120.0, 2400.0, 2.2, 0.03, enabled: true);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            var probeState = state;
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                var o = SpitfireCockpitMotionModel.StepPilotLife(
                    ref probeState, 1.0 / 120.0, 1800.0 + (i % 1200), 1.0 + (i % 5) * 0.5, 0.02, enabled: true);
                sink += o.EyeOffsetX + o.EyeOffsetY + o.EyeOffsetZ + o.EyePitchRad + o.EyeRollRad
                    + o.PanelOffsetX + o.PanelOffsetY + o.PanelOffsetZ;
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }
}
