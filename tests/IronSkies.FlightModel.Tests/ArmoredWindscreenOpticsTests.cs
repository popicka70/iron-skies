using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Geometric optics of the thick flat armoured windscreen (docs/research/armored-windscreen-refraction.md).
/// Frame: +X right, +Y up, −Z forward (the Godot aircraft frame the game passes in).
/// </summary>
public sealed class ArmoredWindscreenOpticsTests
{
    private const double Deg = System.Math.PI / 180.0;
    private static readonly Vec3 Up = new(0.0, 1.0, 0.0);
    private static readonly Vec3 Forward = new(0.0, 0.0, -1.0);
    private static readonly Vec3 Right = new(1.0, 0.0, 0.0);

    /// <summary>Outward normal of a pane leaning <paramref name="rakeDeg"/> aft from vertical (top toward the pilot).</summary>
    private static Vec3 PaneNormal(double rakeDeg) =>
        new(0.0, System.Math.Sin(rakeDeg * Deg), -System.Math.Cos(rakeDeg * Deg));

    /// <summary>Independent reference: trace a ray through both faces with the vector form of Snell's law.</summary>
    private static (Vec3 ExitDirection, double PerpendicularShift, Vec3 ShiftVector) TraceSlab(
        Vec3 d, Vec3 normal, double t, double n)
    {
        // Rear face through the origin, front face at distance t along the normal.
        Vec3 entry = Vec3.Zero;
        double cosI = d.Dot(normal);
        double eta = 1.0 / n;
        double k = 1.0 - eta * eta * (1.0 - cosI * cosI);
        Vec3 inside = d * eta + normal * (System.Math.Sqrt(k) - eta * cosI);
        double s = t / inside.Dot(normal);
        Vec3 exit = entry + inside * s;
        // Leaving glass into air: same law with eta = n.
        double cosI2 = inside.Dot(normal);
        double k2 = 1.0 - n * n * (1.0 - cosI2 * cosI2);
        Vec3 outside = inside * n + normal * (System.Math.Sqrt(k2) - n * cosI2);
        Vec3 delta = exit - entry;
        Vec3 perpendicular = delta - d * delta.Dot(d);
        return (outside, perpendicular.Length, perpendicular);
    }

    [Theory]
    [InlineData(0.050, 55.5, 1.52)]
    [InlineData(0.0381, 60.4, 1.52)]
    [InlineData(0.090, 71.4, 1.52)]
    [InlineData(0.0635, 30.0, 1.49)]
    [InlineData(0.020, 5.0, 1.70)]
    [InlineData(0.050, 85.0, 1.52)]
    public void LateralShift_MatchesVectorRayTraceAndClosedForm(double t, double incidenceDeg, double n)
    {
        double alpha = incidenceDeg * Deg;
        Vec3 normal = PaneNormal(incidenceDeg);
        (Vec3 exitDir, double traced, _) = TraceSlab(Forward, normal, t, n);

        double model = ArmoredWindscreenOptics.LateralShift(t, alpha, n);
        double beta = System.Math.Asin(System.Math.Sin(alpha) / n);
        double closedForm = t * System.Math.Sin(alpha - beta) / System.Math.Cos(beta);

        Assert.Equal(traced, model, 9);
        Assert.Equal(closedForm, model, 9);
        // Plane-parallel slab: the exit ray is parallel to the entering ray (zero angular deviation).
        Assert.True((exitDir - Forward).Length < 1e-12, $"exit deviates by {(exitDir - Forward).Length}");
    }

    [Fact]
    public void LateralShift_LimitsVanishOrSaturateAsPhysicsRequires()
    {
        Assert.Equal(0.0, ArmoredWindscreenOptics.LateralShift(0.0, 55.0 * Deg, 1.52));
        Assert.Equal(0.0, ArmoredWindscreenOptics.LateralShift(0.05, 0.0, 1.52), 15);
        Assert.Equal(0.0, ArmoredWindscreenOptics.LateralShift(0.05, 55.0 * Deg, 1.0), 12);
        // Grazing incidence: the shift tends to the full thickness.
        Assert.InRange(ArmoredWindscreenOptics.LateralShift(0.05, 89.99 * Deg, 1.52), 0.0499, 0.05);
        // Paraxial: d ≈ t·α·(1 − 1/n).
        double a = 0.5 * Deg;
        double paraxial = 0.05 * a * (1.0 - 1.0 / 1.52);
        Assert.InRange(ArmoredWindscreenOptics.LateralShift(0.05, a, 1.52) / paraxial, 1.0 - 1e-4, 1.0 + 1e-4);
    }

    [Fact]
    public void LateralShift_IsMonotonicInIncidenceThicknessAndIndex()
    {
        double previous = 0.0;
        for (int deg = 1; deg < 90; deg++)
        {
            double d = ArmoredWindscreenOptics.LateralShift(0.05, deg * Deg, 1.52);
            Assert.True(d > previous, $"not increasing at {deg}°");
            Assert.True(d < 0.05);
            previous = d;
        }

        Assert.True(ArmoredWindscreenOptics.LateralShift(0.06, 55 * Deg, 1.52)
            > ArmoredWindscreenOptics.LateralShift(0.05, 55 * Deg, 1.52));
        Assert.True(ArmoredWindscreenOptics.LateralShift(0.05, 55 * Deg, 1.60)
            > ArmoredWindscreenOptics.LateralShift(0.05, 55 * Deg, 1.52));
    }

    [Fact]
    public void ShiftVector_ForwardRayThroughAftRakedPane_PointsUp_PeriscopeLift()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        Vec3 normal = PaneNormal(spec.ReferenceRakeDeg);
        Vec3 shift = ArmoredWindscreenOptics.ShiftVector(Forward, normal, spec);
        (_, double traced, Vec3 tracedVector) = TraceSlab(Forward, normal, spec.GlassThicknessM, spec.GlassIndex);

        Assert.True(shift.Y > 0.0, "a raked-back slab must lift the line of sight");
        Assert.Equal(0.0, shift.X, 15);
        Assert.Equal(0.0, shift.Z, 12);
        Assert.Equal(traced, shift.Length, 9);
        Assert.True((shift - tracedVector).Length < 1e-9);
        // 50 mm at 55.5°: ≈ 23 mm of lift — the "periscope" is a couple of centimetres, not more.
        Assert.InRange(shift.Y, 0.020, 0.026);
    }

    [Fact]
    public void ShiftVector_DownwardRay_IsPerpendicularToRayAndLarger()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        Vec3 normal = PaneNormal(spec.ReferenceRakeDeg);
        Vec3 down = new(0.0, -System.Math.Sin(8.0 * Deg), -System.Math.Cos(8.0 * Deg));
        Vec3 shiftDown = ArmoredWindscreenOptics.ShiftVector(down, normal, spec);
        Vec3 shiftLevel = ArmoredWindscreenOptics.ShiftVector(Forward, normal, spec);

        Assert.Equal(0.0, shiftDown.Dot(down), 12);
        Assert.True(shiftDown.Length > shiftLevel.Length, "steeper incidence over the nose displaces more");
        // Vertical intercept of the displaced line: d / cos(depression).
        double lift = ArmoredWindscreenOptics.VerticalLift(shiftDown.Length, -8.0 * Deg);
        Assert.Equal(shiftDown.Length / System.Math.Cos(8.0 * Deg), lift, 9);
    }

    [Fact]
    public void CollimatedGunsight_IsUnaffectedWhileCowlingSinks()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        double d = ArmoredWindscreenOptics.LateralShift(spec, spec.ReferenceRakeDeg * Deg);
        // Target at 200 m: below 0.15 mrad (≈ 0.008°) — far under one reticle line width.
        Assert.InRange(ArmoredWindscreenOptics.ApparentAngularShiftRad(d, 200.0), 0.0, 0.15e-3);
        // Cowling edge ~1 m ahead: the edge drops by more than a degree.
        Assert.True(ArmoredWindscreenOptics.ApparentAngularShiftRad(d, 1.04) > 1.0 * Deg);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ApparentAngularShiftRad(d, 0.0));
    }

    [Fact]
    public void Transmit_ReportsSnellAnglePathsAndFresnel()
    {
        SlabTransmission tr = ArmoredWindscreenOptics.Transmit(0.05, 55.5 * Deg, 1.52);
        double beta = System.Math.Asin(System.Math.Sin(55.5 * Deg) / 1.52);
        Assert.Equal(beta, tr.RefractionRad, 9);
        Assert.Equal(beta, ArmoredWindscreenOptics.RefractionAngle(55.5 * Deg, 1.52), 9);
        Assert.Equal(0.05 / System.Math.Cos(beta), tr.GeometricPathM, 9);
        Assert.Equal(1.52 * tr.GeometricPathM, tr.OpticalPathM, 12);
        Assert.Equal(ArmoredWindscreenOptics.LateralShift(0.05, 55.5 * Deg, 1.52), tr.LateralShiftM, 15);

        double r0 = (0.52 / 2.52) * (0.52 / 2.52);
        Assert.Equal((1.0 - r0) / (1.0 + r0), ArmoredWindscreenOptics.Transmit(0.05, 0.0, 1.52).FresnelTransmittance, 9);
        Assert.InRange(tr.FresnelTransmittance, 0.80, 0.92);
        Assert.True(ArmoredWindscreenOptics.Transmit(0.05, 80 * Deg, 1.52).FresnelTransmittance < tr.FresnelTransmittance);
    }

    [Fact]
    public void Database_CoversTheFighterFleetWithPlausibleValues()
    {
        Assert.Equal(33, ArmoredWindscreenOptics.AircraftIds.Count);
        foreach (string id in ArmoredWindscreenOptics.AircraftIds)
        {
            Assert.True(ArmoredWindscreenOptics.TryGetSpec(id, out ArmoredWindscreenSpec spec), id);
            Assert.Equal(id, spec.AircraftId);
            Assert.InRange(spec.GlassThicknessM, 0.035, 0.095);
            Assert.InRange(spec.GlassIndex, 1.49, 1.53);
            Assert.InRange(spec.ReferenceRakeDeg, 30.0, 70.0);
            double lift = ArmoredWindscreenOptics.LateralShift(spec, spec.ReferenceRakeDeg * Deg);
            Assert.InRange(lift, 0.008, spec.GlassThicknessM + spec.OuterPlyThicknessM);
        }

        Assert.False(ArmoredWindscreenOptics.TryGetSpec("b17g", out _));
        Assert.False(ArmoredWindscreenOptics.TryGetSpec(null, out _));
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("p51d-25", out ArmoredWindscreenSpec mustang));
        Assert.Equal(ArmoredGlassSourceConfidence.High, mustang.Confidence);
        Assert.Equal(0.0381, mustang.GlassThicknessM, 12);
    }

    [Fact]
    public void Database_Fw190AndMe262_GiveCentimetreScaleLift()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec fw));
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("me262-a1a", out ArmoredWindscreenSpec me));
        Assert.True(ArmoredWindscreenOptics.LateralShift(fw, fw.ReferenceRakeDeg * Deg) >= 0.020);
        Assert.True(ArmoredWindscreenOptics.LateralShift(me, me.ReferenceRakeDeg * Deg) >= 0.035);
    }

    [Fact]
    public void Database_Wave3bMe163SeparateInternal90mmAndMeasuredRakes()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("me163-b1a", out ArmoredWindscreenSpec komet));
        Assert.Equal(0.090, komet.GlassThicknessM, 12);
        Assert.Equal(ArmoredGlassMounting.SeparateInternal, komet.Mounting);
        Assert.Equal(53.2, komet.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.LateralShift(komet, komet.ReferenceRakeDeg * Deg) >= 0.035);

        Assert.True(ArmoredWindscreenOptics.TryGetSpec("bf109-f2", out ArmoredWindscreenSpec bf109f2));
        Assert.Equal(38.8, bf109f2.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("hurricane-mk2b", out ArmoredWindscreenSpec hurri));
        Assert.Equal(43.6, hurri.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("spitfire-mk2a", out ArmoredWindscreenSpec spit2a));
        Assert.Equal(61.2, spit2a.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("ho229-v3", out ArmoredWindscreenSpec ho229));
        Assert.Equal(62.1, ho229.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("yak9", out ArmoredWindscreenSpec yak9));
        Assert.Equal(0.064, yak9.GlassThicknessM, 12);
        Assert.Equal(ArmoredGlassMounting.Integral, yak9.Mounting);
        Assert.Equal(44.8, yak9.ReferenceRakeDeg, 6);

        Assert.True(ArmoredWindscreenOptics.TryGetSpec("yak3", out ArmoredWindscreenSpec yak3));
        Assert.Equal(0.064, yak3.GlassThicknessM, 12);
        Assert.Equal(ArmoredGlassMounting.SeparateInternal, yak3.Mounting);
        Assert.Equal(51.0, yak3.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.LateralShift(yak3, yak3.ReferenceRakeDeg * Deg) >= 0.025);

        Assert.True(ArmoredWindscreenOptics.TryGetSpec("la7", out ArmoredWindscreenSpec la7));
        Assert.Equal(0.055, la7.GlassThicknessM, 12);
        Assert.Equal(ArmoredGlassMounting.SeparateInternal, la7.Mounting);
        Assert.Equal(48.5, la7.ReferenceRakeDeg, 6);
        Assert.True(ArmoredWindscreenOptics.LateralShift(la7, la7.ReferenceRakeDeg * Deg) >= 0.020);

        Assert.True(ArmoredWindscreenOptics.TryGetSpec("il2m3", out ArmoredWindscreenSpec il2m3));
        Assert.Equal(0.064, il2m3.GlassThicknessM, 6);
        Assert.Equal(38.1, il2m3.ReferenceRakeDeg, 6);
    }

    [Fact]
    public void Database_TwoPlyBf109Screen_AddsBothParallelShifts()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("bf109-g6", out ArmoredWindscreenSpec spec));
        double alpha = 50.0 * Deg;
        double expected = ArmoredWindscreenOptics.LateralShift(spec.GlassThicknessM, alpha, spec.GlassIndex)
            + ArmoredWindscreenOptics.LateralShift(spec.OuterPlyThicknessM, alpha, spec.OuterPlyIndex);
        Assert.Equal(expected, ArmoredWindscreenOptics.LateralShift(spec, alpha), 15);
        Assert.True(spec.OuterPlyThicknessM > 0.0);
    }

    private static ArmoredWindscreenPane SyntheticPane(double rakeDeg, out Vec3 centre)
    {
        centre = new Vec3(0.0, 0.80, -0.58);
        Vec3 normal = PaneNormal(rakeDeg);
        Vec3 axisV = Vec3.Cross(Right, normal);
        return new ArmoredWindscreenPane(centre, normal, Right, axisV, 0.13, 0.18);
    }

    [Fact]
    public void ComputeEyeShift_InsidePaneEqualsShiftVector_OutsideIsNone()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = SyntheticPane(55.5, out Vec3 centre);
        Vec3 eye = new(0.0, 0.80, 0.05);

        ArmoredWindscreenEyeShift through = ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, Forward * 3.0);
        Assert.Equal(1.0, through.Weight);
        Vec3 expected = ArmoredWindscreenOptics.ShiftVector(Forward, pane.OutwardNormal, spec);
        Assert.True((through.Offset - expected).Length < 1e-15);
        Assert.Equal(expected.Length, through.LateralShiftM, 15);
        Assert.Equal(55.5 * Deg, through.IncidenceRad, 9);

        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, Right).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, -Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, Vec3.Zero).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, centre + Forward, Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeEyeShift(default, spec, eye, Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeEyeShift(pane, default, eye, Forward).Weight);
    }

    [Fact]
    public void ComputeEyeShift_FadesSmoothlyAcrossThePaneBorder()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = SyntheticPane(55.5, out Vec3 centre);
        Vec3 eye = new(0.0, 0.80, 0.05);
        double distance = (centre - eye).Dot(pane.OutwardNormal) / Forward.Dot(pane.OutwardNormal);

        double previous = 1.0;
        for (int i = 0; i <= 60; i++)
        {
            double yawTarget = i * 0.005; // lateral offset of the aim point on the pane plane, metres
            Vec3 aim = eye + Forward * distance + Right * yawTarget;
            double w = ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, aim - eye).Weight;
            Assert.True(w <= previous + 1e-12, $"weight rose at {yawTarget} m");
            Assert.True(previous - w < 0.08, $"weight jumped at {yawTarget} m");
            previous = w;
        }

        Vec3 border = eye + Forward * distance + Right * pane.HalfU;
        Assert.Equal(0.5, ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, border - eye).Weight, 2);
        Assert.Equal(0.0, previous);
    }

    [Fact]
    public void ComputeEyeShift_ZeroOutsetIsBitIdenticalToTheDefaultBand()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = SyntheticPane(55.5, out Vec3 centre);
        Vec3 eye = new(0.0, 0.80, 0.05);
        double distance = (centre - eye).Dot(pane.OutwardNormal) / Forward.Dot(pane.OutwardNormal);
        for (int i = 0; i <= 50; i++)
        {
            Vec3 look = eye + Forward * distance + Right * (i * 0.005) + Up * (-i * 0.003) - eye;
            ArmoredWindscreenEyeShift a = ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, look);
            ArmoredWindscreenEyeShift b = ArmoredWindscreenOptics.ComputeEyeShift(
                pane, spec, eye, look, ArmoredWindscreenOptics.DefaultEdgeBlendM, 0.0);
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.Weight), BitConverter.DoubleToInt64Bits(b.Weight));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.Offset.Y), BitConverter.DoubleToInt64Bits(b.Offset.Y));
        }
    }

    [Fact]
    public void ComputeEyeShift_FrameOutsetKeepsFullWeightEverywhereOnTheGlass()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = SyntheticPane(55.5, out Vec3 centre);
        Vec3 eye = new(0.0, 0.80, 0.05);
        double distance = (centre - eye).Dot(pane.OutwardNormal) / Forward.Dot(pane.OutwardNormal);
        const double Band = ArmoredWindscreenOptics.DefaultEdgeBlendM;
        const double Outset = ArmoredWindscreenOptics.FrameEdgeBlendOutsetM;
        double Weight(Vec3 target) =>
            ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, target - eye, Band, Outset).Weight;

        double previous = 1.0;
        for (int i = 0; i <= 80; i++)
        {
            double offset = i * 0.004; // lateral offset of the aim point on the pane plane, metres
            double w = Weight(eye + Forward * distance + Right * offset);
            if (offset <= pane.HalfU)
            {
                Assert.Equal(1.0, w); // every ray through the glass gets the full shift
            }

            Assert.True(w <= previous + 1e-12, $"weight rose at {offset} m");
            Assert.True(previous - w < 0.08, $"weight jumped at {offset} m");
            previous = w;
        }

        // The fade is centred FrameEdgeBlendOutsetM beyond the border and ends half a band later.
        Assert.Equal(0.5, Weight(eye + Forward * distance + Right * (pane.HalfU + Outset)), 2);
        Assert.Equal(0.0, Weight(eye + Forward * distance + Right * (pane.HalfU + Outset + 0.5 * Band)));

        // A level aim 5 mm above the bottom edge: the centred default band attenuated it, the
        // runtime outset keeps the full periscope lift.
        Vec3 nearBottom = centre - pane.AxisV * (pane.HalfV - 0.005);
        Assert.Equal(1.0, Weight(nearBottom));
        Assert.True(ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, nearBottom - eye).Weight < 0.7);
    }

    /// <summary>
    /// The Fw 190 ArmourPane exactly as authored (tools/blender/build_fw190_cockpit.py and
    /// build_fw190d9_cockpit.py), converted from Blender (x, y forward, z up) to the Godot
    /// aircraft frame (x, z, -y), and fitted like ArmoredWindscreenView does.
    /// </summary>
    private static ArmoredWindscreenPane Fw190Pane(string id)
    {
        (Vec3 bl, Vec3 br, Vec3 tr, Vec3 tl) = id switch
        {
            "fw190-a8" => (new Vec3(-0.130, 0.692, -0.728), new Vec3(0.130, 0.692, -0.728),
                new Vec3(0.112, 0.912, -0.408), new Vec3(-0.112, 0.912, -0.408)),
            "fw190-d9" => (new Vec3(-0.124, 0.696, -0.545), new Vec3(0.124, 0.696, -0.545),
                new Vec3(0.100, 0.928, -0.200), new Vec3(-0.100, 0.928, -0.200)),
            _ => throw new ArgumentOutOfRangeException(nameof(id), id, "not an Fw 190"),
        };
        Vec3[] tris = [bl, br, tr, bl, tr, tl];
        return ArmoredWindscreenOptics.FitPane(tris, Forward, Right);
    }

    private static Vec3 Aim(double elevationDeg) =>
        new(0.0, System.Math.Sin(elevationDeg * Deg), -System.Math.Cos(elevationDeg * Deg));

    private static Vec3 AimYawPitch(double yawDeg, double pitchDeg)
    {
        double yr = yawDeg * Deg;
        double pr = pitchDeg * Deg;
        return new Vec3(
            -System.Math.Sin(yr) * System.Math.Cos(pr),
            System.Math.Sin(pr),
            -System.Math.Cos(yr) * System.Math.Cos(pr));
    }

    private static Vec3 HeroEye(string id)
    {
        (float x, float y, float z) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(id);
        return new Vec3(x, y, z);
    }

    /// <summary>
    /// Authored ArmourPane quads for representative fleet fighters (Godot aircraft frame),
    /// matching tools/measure_windscreen_geometry.py.
    /// </summary>
    private static ArmoredWindscreenPane FleetPane(string id) => id switch
    {
        "fw190-a8" or "fw190-d9" => Fw190Pane(id),
        "spitfire-mk9" => ArmoredWindscreenOptics.FitPane(
            [
                new Vec3(-0.134, 0.694, -0.520 - 0.263 * 0.8684),
                new Vec3(0.134, 0.694, -0.520 - 0.263 * 0.8684),
                new Vec3(0.134, 0.946, -0.520 + 0.263 * 0.8684),
                new Vec3(-0.134, 0.694, -0.520 - 0.263 * 0.8684),
                new Vec3(0.134, 0.946, -0.520 + 0.263 * 0.8684),
                new Vec3(-0.134, 0.946, -0.520 + 0.263 * 0.8684),
            ],
            Forward, Right),
        "p51d-25" => new ArmoredWindscreenPane(
            new Vec3(0.0, 0.612, -1.117),
            PaneNormal(62.6),
            Right,
            Vec3.Cross(Right, PaneNormal(62.6)),
            0.138, 0.195),
        "bf109-g6" => new ArmoredWindscreenPane(
            new Vec3(0.0, 0.735, -0.569),
            PaneNormal(38.8),
            Right,
            Vec3.Cross(Right, PaneNormal(38.8)),
            0.195, 0.141),
        "me262-a1a" => new ArmoredWindscreenPane(
            new Vec3(0.0, 0.651, -0.170),
            PaneNormal(64.7),
            Right,
            Vec3.Cross(Right, PaneNormal(64.7)),
            0.146, 0.272),
        _ => throw new ArgumentOutOfRangeException(nameof(id), id, "unsupported test pane"),
    };

    [Fact]
    public void ComputeCockpitEyeShift_CenteredForwardMatchesSingleRayExactly()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-d9", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = Fw190Pane("fw190-d9");
        Vec3 eye = HeroEye("fw190-d9");

        ArmoredWindscreenEyeShift single = ArmoredWindscreenOptics.ComputeEyeShift(
            pane, spec, eye, Forward,
            ArmoredWindscreenOptics.DefaultEdgeBlendM, ArmoredWindscreenOptics.FrameEdgeBlendOutsetM);
        ArmoredWindscreenEyeShift cockpit = ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, eye, Forward, Forward);

        Assert.Equal(1.0, cockpit.Weight);
        Assert.Equal(BitConverter.DoubleToInt64Bits(single.Offset.X), BitConverter.DoubleToInt64Bits(cockpit.Offset.X));
        Assert.Equal(BitConverter.DoubleToInt64Bits(single.Offset.Y), BitConverter.DoubleToInt64Bits(cockpit.Offset.Y));
        Assert.Equal(BitConverter.DoubleToInt64Bits(single.Offset.Z), BitConverter.DoubleToInt64Bits(cockpit.Offset.Z));
        Assert.Equal(BitConverter.DoubleToInt64Bits(single.LateralShiftM), BitConverter.DoubleToInt64Bits(cockpit.LateralShiftM));
        Assert.Equal(BitConverter.DoubleToInt64Bits(single.IncidenceRad), BitConverter.DoubleToInt64Bits(cockpit.IncidenceRad));
    }

    [Theory]
    [InlineData("fw190-d9")]
    [InlineData("fw190-a8")]
    [InlineData("spitfire-mk9")]
    [InlineData("p51d-25")]
    [InlineData("bf109-g6")]
    [InlineData("me262-a1a")]
    public void ComputeCockpitEyeShift_OffCenterHeadAndAngledForwardLookKeepFullContinuousLift(string id)
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec(id, out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = FleetPane(id);
        Vec3 heroEye = HeroEye(id);
        ArmoredWindscreenEyeShift centered = ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, heroEye, Forward, Forward);
        Assert.Equal(1.0, centered.Weight);
        Assert.True(centered.Offset.Y > 0.015, $"{id}: expected > 15 mm lift, got {centered.Offset.Y * 1000.0:F1} mm");

        double[] dxs = [-0.10, -0.05, -0.03, 0.0, 0.03, 0.05, 0.10];
        double[] dys = [-0.07, -0.04, 0.0, 0.04, 0.08];
        double[] dzs = [-0.12, 0.0, 0.06];
        double[] yaws = [-15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0];
        double[] pitches = [-15.0, -10.0, -5.73, -2.0, 0.0, 5.0, 15.0];

        foreach (double dx in dxs)
        foreach (double dy in dys)
        foreach (double dz in dzs)
        {
            Vec3 eye = heroEye + new Vec3(dx, dy, dz);
            foreach (double yaw in yaws)
            foreach (double pitch in pitches)
            {
                ArmoredWindscreenEyeShift s = ArmoredWindscreenOptics.ComputeCockpitEyeShift(
                    pane, spec, eye, AimYawPitch(yaw, pitch), Forward);
                Assert.Equal(1.0, s.Weight);
                Assert.Equal(centered.Offset.X, s.Offset.X, 12);
                Assert.Equal(centered.Offset.Y, s.Offset.Y, 12);
                Assert.Equal(centered.Offset.Z, s.Offset.Z, 12);
            }
        }
    }

    [Fact]
    public void ComputeCockpitEyeShift_Fw190D9_FixesOldOffCenterAndAngledRefractionDropouts()
    {
        // Regression proof for the reported FW 190 D-9 issue: with the old single-ray
        // ComputeEyeShift, slight head shifts or off-axis forward looks dropped Weight toward 0
        // and jumped the cowling ~2.3-2.7 cm higher. ComputeCockpitEyeShift holds full lift.
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-d9", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = Fw190Pane("fw190-d9");
        Vec3 heroEye = HeroEye("fw190-d9");
        Vec3 expected = ArmoredWindscreenOptics.ShiftVector(Forward, pane.OutwardNormal, spec);

        (Vec3 Offset, double YawDeg, double PitchDeg)[] regressionCases =
        [
            (new Vec3(0.0, 0.0, 0.0), 17.0, -5.73),     // slight yaw at default cockpit pitch
            (new Vec3(0.0, 0.0, 0.0), 0.0, -10.0),      // slight pitch down toward instruments
            (new Vec3(0.0, -0.05, 0.0), 0.0, -5.73),    // 5 cm lower head at default pitch
            (new Vec3(0.08, 0.0, 0.0), -10.0, -5.73),   // 8 cm lateral lean + 10 deg off-axis
            (new Vec3(-0.05, -0.03, 0.0), 10.0, -5.73), // combined lateral/vertical lean + yaw
        ];

        foreach ((Vec3 dEye, double yaw, double pitch) in regressionCases)
        {
            Vec3 eye = heroEye + dEye;
            Vec3 look = AimYawPitch(yaw, pitch);

            // Confirm the old single-ray path dropped out on every one of these poses.
            ArmoredWindscreenEyeShift legacy = ArmoredWindscreenOptics.ComputeEyeShift(
                pane, spec, eye, look,
                ArmoredWindscreenOptics.DefaultEdgeBlendM, ArmoredWindscreenOptics.FrameEdgeBlendOutsetM);
            Assert.True(legacy.Weight < 0.5,
                $"expected legacy single-ray dropout for dEye=({dEye.X},{dEye.Y},{dEye.Z}) yaw={yaw} pitch={pitch}, got W={legacy.Weight:F3}");

            // Confirm the fixed viewport-aware path keeps full lift without cowling jump.
            ArmoredWindscreenEyeShift fixedShift = ArmoredWindscreenOptics.ComputeCockpitEyeShift(
                pane, spec, eye, look, Forward);
            Assert.Equal(1.0, fixedShift.Weight);
            Assert.True((fixedShift.Offset - expected).Length < 1e-12);
        }
    }

    [Fact]
    public void ComputeCockpitEyeShift_FadesSmoothlyWhenLookingSidewaysRearwardOrUpDown()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-d9", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = Fw190Pane("fw190-d9");
        Vec3 eye = HeroEye("fw190-d9");

        double previous = 1.0;
        for (int yaw = 0; yaw <= 145; yaw++)
        {
            double w = ArmoredWindscreenOptics.ComputeCockpitEyeShift(
                pane, spec, eye, AimYawPitch(yaw, 0.0), Forward).Weight;
            if (yaw <= 35)
            {
                Assert.Equal(1.0, w);
            }

            Assert.True(w <= previous + 1e-12, $"weight rose at yaw {yaw}°");
            Assert.True(previous - w < 0.08, $"weight jumped at yaw {yaw}°");
            previous = w;
        }

        // Side window (90°) and check-six (145°) return cleanly to bare eye.
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, eye, AimYawPitch(90.0, 0.0), Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, eye, AimYawPitch(145.0, 0.0), Forward).Weight);
        // Looking straight up through bubble canopy or straight down into footwell fades to 0.
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, eye, AimYawPitch(0.0, 75.0), Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, eye, AimYawPitch(0.0, -60.0), Forward).Weight);
    }

    [Fact]
    public void ComputeCockpitEyeShift_HandlesDegenerateAndOutOfCockpitInputsSafely()
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-d9", out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = Fw190Pane("fw190-d9");
        Vec3 eye = HeroEye("fw190-d9");

        // Eye ahead of the pane plane must never shift.
        Vec3 aheadOfPane = pane.Centre + pane.OutwardNormal * 0.1;
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec, aheadOfPane, Forward, Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(default, spec, eye, Forward, Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, default, eye, Forward, Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec, eye, Vec3.Zero, Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec, eye, Forward, Vec3.Zero).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec, eye, Forward, -Forward).Weight);
        Assert.Equal(0.0, ArmoredWindscreenOptics.ComputeCockpitEyeShift(
            pane, spec, new Vec3(double.NaN, eye.Y, eye.Z), Forward, Forward).Weight);

        // AngularDistanceToPaneRad stays continuous right across the grazing plane (ray·normal == 0).
        Vec3 grazingUp = pane.AxisV;
        double aBefore = ArmoredWindscreenOptics.AngularDistanceToPaneRad(
            pane, eye, grazingUp + pane.OutwardNormal * 1e-4);
        double aAt = ArmoredWindscreenOptics.AngularDistanceToPaneRad(pane, eye, grazingUp);
        double aAfter = ArmoredWindscreenOptics.AngularDistanceToPaneRad(
            pane, eye, grazingUp - pane.OutwardNormal * 1e-4);
        Assert.InRange(System.Math.Abs(aBefore - aAt), 0.0, 1e-3);
        Assert.InRange(System.Math.Abs(aAfter - aAt), 0.0, 1e-3);
    }

    [Theory]
    [InlineData("fw190-a8")]
    [InlineData("fw190-d9")]
    public void Fw190HeroEye_LevelAndNoseDownBorelineKeepFullWeight(string id)
    {
        Assert.True(ArmoredWindscreenOptics.TryGetSpec(id, out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = Fw190Pane(id);
        Assert.InRange(pane.RakeFromVerticalDeg(Up) - spec.ReferenceRakeDeg, -0.1, 0.1);
        Vec3 eye = HeroEye(id);
        foreach (double elevation in new[] { 0.0, -2.0 })
        {
            // Both bands: the boreline passes at least 5 cm inside the glass.
            Assert.Equal(1.0, ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, Aim(elevation)).Weight);
            Assert.Equal(1.0, ArmoredWindscreenOptics.ComputeEyeShift(
                pane, spec, eye, Aim(elevation),
                ArmoredWindscreenOptics.DefaultEdgeBlendM, ArmoredWindscreenOptics.FrameEdgeBlendOutsetM).Weight);
        }

        // Regression: the generic 0.720 m datum the Fw 190 used to fall through to aimed -2 deg
        // within 7 mm of the pane's bottom edge and lost about half the periscope lift.
        Assert.True(ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, new Vec3(0.0, 0.720, 0.05), Aim(-2.0)).Weight < 0.7);
    }

    [Theory]
    [InlineData("fw190-a8")]
    [InlineData("fw190-d9")]
    public void Fw190HeroEye_CowlCrownGrazesTheBorelineBareAndSinksBelowTheReticleThroughTheGlass(string id)
    {
        // Centreline cowling crown of the shipped exterior (FuselageFront, |x| < 6 cm) as (z, y)
        // in the Godot aircraft frame, measured with tools/measure_windscreen_geometry.py.
        (double Z, double Y)[] crown = id == "fw190-a8"
            ? [(-0.990, 0.7548), (-1.180, 0.7575), (-1.394, 0.7577), (-1.479, 0.7536), (-1.655, 0.7449)]
            : [(-0.960, 0.7775), (-1.174, 0.7777), (-1.259, 0.7736), (-1.439, 0.7626), (-1.620, 0.7430)];
        Assert.True(ArmoredWindscreenOptics.TryGetSpec(id, out ArmoredWindscreenSpec spec));
        ArmoredWindscreenPane pane = Fw190Pane(id);
        Vec3 eye = HeroEye(id);
        ArmoredWindscreenEyeShift level = ArmoredWindscreenOptics.ComputeEyeShift(
            pane, spec, eye, Aim(0.0),
            ArmoredWindscreenOptics.DefaultEdgeBlendM, ArmoredWindscreenOptics.FrameEdgeBlendOutsetM);
        Assert.Equal(1.0, level.Weight);
        Assert.InRange(level.LateralShiftM, 0.022, 0.026);

        double Highest(Vec3 from)
        {
            double best = double.NegativeInfinity;
            foreach ((double z, double y) in crown)
            {
                best = System.Math.Max(best, System.Math.Atan2(y - from.Y, from.Z - z) / Deg);
            }

            return best;
        }

        double bare = Highest(eye);
        double throughGlass = Highest(eye + level.Offset);
        Assert.InRange(bare, -0.3, 0.3); // grazes the boreline with --no-glass-refraction
        Assert.True(throughGlass <= -1.0, $"{id}: cowl crown {throughGlass:F2} deg, must sit >= 1 deg under the reticle");
        Assert.True(bare - throughGlass >= 0.9, $"{id}: periscope gain {bare - throughGlass:F2} deg");
    }

    private static Vec3[] SlabTriangles(double rakeDeg, double thickness, bool withEdges)
    {
        Vec3 n = PaneNormal(rakeDeg);
        Vec3 v = Vec3.Cross(n, Right);
        Vec3 c = new(0.0, 0.80, -0.58);
        Vec3 Corner(double su, double sv, double sn) => c + Right * (0.13 * su) + v * (0.18 * sv) + n * (0.5 * thickness * sn);
        var tris = new List<Vec3>();
        void Quad(Vec3 a, Vec3 b, Vec3 cc, Vec3 d)
        {
            tris.AddRange([a, b, cc, a, cc, d]);
        }

        Quad(Corner(-1, -1, 1), Corner(1, -1, 1), Corner(1, 1, 1), Corner(-1, 1, 1));
        if (thickness > 0.0)
        {
            // Back face with opposite winding.
            Quad(Corner(-1, -1, -1), Corner(-1, 1, -1), Corner(1, 1, -1), Corner(1, -1, -1));
        }

        if (withEdges)
        {
            Quad(Corner(-1, -1, -1), Corner(1, -1, -1), Corner(1, -1, 1), Corner(-1, -1, 1));
            Quad(Corner(-1, 1, -1), Corner(-1, 1, 1), Corner(1, 1, 1), Corner(1, 1, -1));
            Quad(Corner(-1, -1, -1), Corner(-1, -1, 1), Corner(-1, 1, 1), Corner(-1, 1, -1));
            Quad(Corner(1, -1, -1), Corner(1, 1, -1), Corner(1, 1, 1), Corner(1, -1, 1));
        }

        return tris.ToArray();
    }

    [Theory]
    [InlineData(55.5, 0.0, false)]
    [InlineData(58.8, 0.029, true)]
    [InlineData(36.0, 0.075, true)]
    public void FitPane_RecoversPlaneRakeCentreAndExtents(double rakeDeg, double thickness, bool edges)
    {
        Vec3[] tris = SlabTriangles(rakeDeg, thickness, edges);
        ArmoredWindscreenPane pane = ArmoredWindscreenOptics.FitPane(tris, Forward, Right);

        Assert.True(pane.IsValid);
        Assert.True((pane.OutwardNormal - PaneNormal(rakeDeg)).Length < 1e-9);
        Assert.Equal(rakeDeg, pane.RakeFromVerticalDeg(Up), 6);
        Assert.True((pane.Centre - new Vec3(0.0, 0.80, -0.58)).Length < 1e-9);
        Assert.Equal(0.13, pane.HalfU, 9);
        Assert.Equal(0.18, pane.HalfV, 9);
        Assert.Equal(1.0, pane.AxisU.X, 12);
        Assert.True(pane.AxisV.Y > 0.0, "V axis points up the pane");
    }

    [Fact]
    public void FitPane_DegenerateInputIsInvalid()
    {
        Assert.False(ArmoredWindscreenOptics.FitPane(ReadOnlySpan<Vec3>.Empty, Forward, Right).IsValid);
        Vec3[] line = [Vec3.Zero, Up, Up * 2.0];
        Assert.False(ArmoredWindscreenOptics.FitPane(line, Forward, Right).IsValid);
    }

    [Fact]
    public void HotPath_IsDeterministicAndAllocationFree()
    {
        Vec3[] tris = SlabTriangles(55.5, 0.05, true);
        ArmoredWindscreenPane pane = ArmoredWindscreenOptics.FitPane(tris, Forward, Right);
        Vec3 eye = new(0.0, 0.80, 0.05);
        Vec3 look = new(0.05, -0.08, -1.0);
        Assert.True(ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec0));
        ArmoredWindscreenEyeShift first = ArmoredWindscreenOptics.ComputeEyeShift(pane, spec0, eye, look);
        ArmoredWindscreenEyeShift second = ArmoredWindscreenOptics.ComputeEyeShift(pane, spec0, eye, look);
        Assert.Equal(BitConverter.DoubleToInt64Bits(first.Offset.Y), BitConverter.DoubleToInt64Bits(second.Offset.Y));
        Assert.Equal(BitConverter.DoubleToInt64Bits(first.Offset.Z), BitConverter.DoubleToInt64Bits(second.Offset.Z));
        ArmoredWindscreenEyeShift cockpitFirst = ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec0, eye, look, Forward);
        ArmoredWindscreenEyeShift cockpitSecond = ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec0, eye, look, Forward);
        Assert.Equal(BitConverter.DoubleToInt64Bits(cockpitFirst.Offset.Y), BitConverter.DoubleToInt64Bits(cockpitSecond.Offset.Y));
        Assert.Equal(BitConverter.DoubleToInt64Bits(cockpitFirst.Weight), BitConverter.DoubleToInt64Bits(cockpitSecond.Weight));

        double sink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                ArmoredWindscreenOptics.TryGetSpec("fw190-a8", out ArmoredWindscreenSpec spec);
                ArmoredWindscreenEyeShift s = ArmoredWindscreenOptics.ComputeEyeShift(pane, spec, eye, look);
                ArmoredWindscreenEyeShift c = ArmoredWindscreenOptics.ComputeCockpitEyeShift(pane, spec, eye, look, Forward);
                ArmoredWindscreenPane p = ArmoredWindscreenOptics.FitPane(tris, Forward, Right);
                sink += s.Offset.Y + c.Offset.Y + p.HalfU + ArmoredWindscreenOptics.Transmit(0.05, 0.9, 1.52).OpticalPathM;
            }
        });
        Assert.Equal(0L, allocated);
        Assert.True(sink > 0.0);
    }
}
