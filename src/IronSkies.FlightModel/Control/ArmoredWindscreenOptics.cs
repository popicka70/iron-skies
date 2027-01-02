using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>How the flat bullet-resistant panel sits in the windscreen.</summary>
public enum ArmoredGlassMounting
{
    /// <summary>The flat front panel of the windscreen is itself the armoured laminate.</summary>
    Integral = 0,
    /// <summary>A separate armoured slab behind (inside) a thin outer screen.</summary>
    SeparateInternal = 1,
}

/// <summary>How well the thickness figure is sourced (see docs/research/armored-windscreen-refraction.md).</summary>
public enum ArmoredGlassSourceConfidence
{
    /// <summary>Period primary document (pilot's manual, intelligence report).</summary>
    High = 0,
    /// <summary>Reputable secondary source (measured museum airframe, monograph).</summary>
    Medium = 1,
    /// <summary>Inferred from a sister type or a contemporary national standard.</summary>
    Low = 2,
}

/// <summary>
/// Per-aircraft armoured windscreen data. Thicknesses are historical; the rake is the
/// lean of the flat panel from vertical as authored in the shipped cockpit GLB
/// (<c>tools/measure_windscreen_geometry.py</c>) and is a cross-check only — at run time
/// the pane plane is measured from the <c>ArmourPane</c> mesh itself.
/// </summary>
public readonly struct ArmoredWindscreenSpec
{
    public ArmoredWindscreenSpec(
        string aircraftId,
        double glassThicknessM,
        double glassIndex,
        double outerPlyThicknessM,
        double outerPlyIndex,
        double referenceRakeDeg,
        ArmoredGlassMounting mounting,
        ArmoredGlassSourceConfidence confidence)
    {
        AircraftId = aircraftId;
        GlassThicknessM = glassThicknessM;
        GlassIndex = glassIndex;
        OuterPlyThicknessM = outerPlyThicknessM;
        OuterPlyIndex = outerPlyIndex;
        ReferenceRakeDeg = referenceRakeDeg;
        Mounting = mounting;
        Confidence = confidence;
    }

    public string AircraftId { get; }
    /// <summary>Laminated armour glass thickness (all glass plies plus PVB/gelatine interlayers), metres.</summary>
    public double GlassThicknessM { get; }
    /// <summary>Refractive index of the laminate (soda-lime plate glass, n_d ≈ 1.52).</summary>
    public double GlassIndex { get; }
    /// <summary>Optional parallel outer ply separated by an air gap (e.g. Bf 109 G ¼ in Plexiglas), metres; 0 if none.</summary>
    public double OuterPlyThicknessM { get; }
    public double OuterPlyIndex { get; }
    /// <summary>Lean of the flat panel from vertical in the shipped cockpit model, degrees.</summary>
    public double ReferenceRakeDeg { get; }
    public ArmoredGlassMounting Mounting { get; }
    public ArmoredGlassSourceConfidence Confidence { get; }
}

/// <summary>Snell's-law transmission of one ray through a plane-parallel slab.</summary>
public readonly struct SlabTransmission
{
    public SlabTransmission(
        double incidenceRad, double refractionRad, double lateralShiftM,
        double geometricPathM, double opticalPathM, double fresnelTransmittance)
    {
        IncidenceRad = incidenceRad;
        RefractionRad = refractionRad;
        LateralShiftM = lateralShiftM;
        GeometricPathM = geometricPathM;
        OpticalPathM = opticalPathM;
        FresnelTransmittance = fresnelTransmittance;
    }

    /// <summary>Angle between the ray and the slab normal in air (α).</summary>
    public double IncidenceRad { get; }
    /// <summary>Angle between the ray and the slab normal inside the glass (β, sin β = sin α / n).</summary>
    public double RefractionRad { get; }
    /// <summary>Perpendicular distance between the entering and the exiting ray (they are parallel).</summary>
    public double LateralShiftM { get; }
    /// <summary>Path length inside the glass, t / cos β.</summary>
    public double GeometricPathM { get; }
    /// <summary>Optical path length, n · t / cos β.</summary>
    public double OpticalPathM { get; }
    /// <summary>Unpolarised two-face Fresnel transmittance with incoherent multiple reflections (no absorption).</summary>
    public double FresnelTransmittance { get; }
}

/// <summary>
/// The flat armoured pane as a rectangle in the aircraft frame: centre, outward unit normal
/// (pointing away from the pilot), in-plane unit axes and half extents.
/// </summary>
public readonly struct ArmoredWindscreenPane
{
    public ArmoredWindscreenPane(Vec3 centre, Vec3 outwardNormal, Vec3 axisU, Vec3 axisV, double halfU, double halfV)
    {
        Centre = centre;
        OutwardNormal = outwardNormal;
        AxisU = axisU;
        AxisV = axisV;
        HalfU = halfU;
        HalfV = halfV;
    }

    public Vec3 Centre { get; }
    public Vec3 OutwardNormal { get; }
    public Vec3 AxisU { get; }
    public Vec3 AxisV { get; }
    public double HalfU { get; }
    public double HalfV { get; }
    public bool IsValid => HalfU > 0.0 && HalfV > 0.0 && OutwardNormal.LengthSquared > 0.5;

    /// <summary>Lean of the pane from vertical for a frame whose up axis is <paramref name="up"/>, degrees.</summary>
    public double RakeFromVerticalDeg(Vec3 up) =>
        DeterministicMath.Asin(DeterministicMath.Clamp(OutwardNormal.Dot(up), -1.0, 1.0)) / DeterministicMath.DegToRad;
}

/// <summary>Result of <see cref="ArmoredWindscreenOptics.ComputeEyeShift"/>.</summary>
public readonly struct ArmoredWindscreenEyeShift
{
    public ArmoredWindscreenEyeShift(Vec3 offset, double weight, double incidenceRad, double lateralShiftM)
    {
        Offset = offset;
        Weight = weight;
        IncidenceRad = incidenceRad;
        LateralShiftM = lateralShiftM;
    }

    public static ArmoredWindscreenEyeShift None => default;

    /// <summary>Weighted eye displacement in the aircraft frame (metres).</summary>
    public Vec3 Offset { get; }
    /// <summary>0 when the view centre misses the pane, 1 well inside it.</summary>
    public double Weight { get; }
    public double IncidenceRad { get; }
    /// <summary>Unweighted perpendicular ray shift for the view-centre ray (metres).</summary>
    public double LateralShiftM { get; }
}

/// <summary>
/// Engine-free geometric optics of the flat armoured windscreen. A plane-parallel slab
/// never changes a ray's direction; it displaces it sideways by
/// <c>d = t·sin(α−β)/cos β</c> toward the outward normal. Seen through the slab, the
/// world is exactly what a bare eye displaced by <c>d·ê</c> would see (ê = component of
/// the outward normal perpendicular to the ray): for a raked-back windscreen that is
/// up, so the pilot sees further down over the cowling. Distant targets do not move
/// (<c>d/R</c> ≈ 0.1 mrad at 200 m), so reflector-sight collimation is unaffected.
/// <para>Pure <c>double</c> and <see cref="DeterministicMath"/>; no allocation.</para>
/// </summary>
public static class ArmoredWindscreenOptics
{
    /// <summary>Soda-lime plate glass, n_d ≈ 1.52 (PVB/gelatine interlayers are index-matched).</summary>
    public const double PlateGlassIndex = 1.52;
    /// <summary>Cast PMMA (Plexiglas), n_d ≈ 1.49.</summary>
    public const double AcrylicIndex = 1.49;
    /// <summary>Default soft edge for <see cref="ComputeEyeShift"/>, metres in the pane plane.</summary>
    public const double DefaultEdgeBlendM = 0.10;
    /// <summary>
    /// Runtime outset of the soft edge (<see cref="ComputeEyeShift"/>'s <c>edgeBlendOutsetM</c>):
    /// half the band width moves the whole fade outside the glass, over the rebate frame, coaming
    /// or thin side glazing. Every view-centre ray that passes through the armour glass then gets
    /// the full Snell's-law shift, including a level or slightly nose-down aim just above the
    /// pane's bottom edge.
    /// </summary>
    public const double FrameEdgeBlendOutsetM = 0.5 * DefaultEdgeBlendM;
    /// <summary>
    /// Angular clearance (degrees) from the camera look ray to the nearest point on
    /// <c>ArmourPane</c> within which <see cref="ComputeCockpitEyeShift"/> holds full periscope
    /// lift (<c>Weight == 1</c>). Covers 6-DOF head translation, default/panel-glance pitch, and
    /// moderate off-axis forward look angles across the entire armoured-windscreen fleet.
    /// </summary>
    public const double DefaultViewportFullAngleDeg = 25.0;
    /// <summary>
    /// Angular clearance (degrees) from the camera look ray to the nearest point on
    /// <c>ArmourPane</c> at which <see cref="ComputeCockpitEyeShift"/> has faded smoothly to zero
    /// (looking out side glazing, checking six, or looking straight up/down with the windscreen
    /// out of view).
    /// </summary>
    public const double DefaultViewportFadeEndAngleDeg = 50.0;

    private const double Inch = 0.0254;

    private static readonly string[] Ids =
    [
        "fw190-a8", "fw190-d9", "bf109-f2", "bf109-g6", "bf109-k4", "hurricane-mk2b", "il2m3", "yak1", "yak9", "yak3", "spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "p51d-25",
        "p47b", "p47d-25", "typhoon-1b", "tempest-v", "me262-a1a", "ho229-v3", "me163-b1a", "p38j", "p39q", "bf110-g4", "hs129", "ju87d", "mosquito-fb6", "la5fn", "la7", "pe2", "tu2", "il4", "mc202", "a6m5",
    ];

    /// <summary>All aircraft with a modelled armoured windscreen, in database order.</summary>
    public static IReadOnlyList<string> AircraftIds => Ids;

    /// <summary>Looks up the armoured windscreen of <paramref name="aircraftId"/>; false if it has none modelled.</summary>
    public static bool TryGetSpec(string? aircraftId, out ArmoredWindscreenSpec spec)
    {
        const double Glass = PlateGlassIndex;
        const ArmoredGlassMounting Integral = ArmoredGlassMounting.Integral;
        const ArmoredGlassMounting SeparateInternal = ArmoredGlassMounting.SeparateInternal;
        const ArmoredGlassSourceConfidence High = ArmoredGlassSourceConfidence.High;
        const ArmoredGlassSourceConfidence Medium = ArmoredGlassSourceConfidence.Medium;
        const ArmoredGlassSourceConfidence Low = ArmoredGlassSourceConfidence.Low;
        spec = aircraftId switch
        {
            // 50 mm measured on the IWM Fw 190 A-8/R6 (IPMS Stockholm); D-9 inherits the screen.
            "fw190-a8" => new("fw190-a8", 0.050, Glass, 0.0, 1.0, 55.5, Integral, Medium),
            "fw190-d9" => new("fw190-d9", 0.050, Glass, 0.0, 1.0, 56.1, Integral, Low),
            // 2½ in armour glass behind a ¼ in Plexiglas plate (Tactical & Technical Trends No. 23, 1943).
            "bf109-f2" => new("bf109-f2", 2.5 * Inch, Glass, 0.25 * Inch, AcrylicIndex, 38.8, Integral, Medium),
            "bf109-g6" => new("bf109-g6", 2.5 * Inch, Glass, 0.25 * Inch, AcrylicIndex, 38.8, Integral, Medium),
            "bf109-k4" => new("bf109-k4", 2.5 * Inch, Glass, 0.25 * Inch, AcrylicIndex, 39.9, Integral, Low),
            // 1½ in is the RAF/USAAF fighter standard; Spitfire figure unsourced (internal panel from Mk Vc).
            "hurricane-mk2b" => new("hurricane-mk2b", 1.5 * Inch, Glass, 0.0, 1.0, 43.6, Integral, Low),
            // Yakovlev Yak-1 (1941-42 razorback): 64 mm flat integral bullet-resistant front windscreen.
            "yak1" => new("yak1", 0.064, Glass, 0.0, 1.0, 52.8, Integral, High),
            // Yakovlev Yak-9D: 64 mm flat bullet-resistant front windscreen (VVS 1943/44 armoured glass).
            "yak9" => new("yak9", 0.064, Glass, 0.0, 1.0, 44.8, Integral, High),
            // 64 mm flat laminated K-4 bullet-resistant front windscreen (Il-2M3 Technical Description, 1944).
            "il2m3" => new("il2m3", 0.064, Glass, 0.0, 1.0, 38.1, Integral, High),
            "spitfire-mk2a" => new("spitfire-mk2a", 1.5 * Inch, Glass, 0.0, 1.0, 61.2, Integral, Low),
            "spitfire-mk9" => new("spitfire-mk9", 1.5 * Inch, Glass, 0.0, 1.0, 60.3, Integral, Low),
            "spitfire-mk14" => new("spitfire-mk14", 1.5 * Inch, Glass, 0.0, 1.0, 56.8, Integral, Low),
            // AN 01-60JE-1 / AN 01-65BC-1A armour diagrams: 1½ in bullet-resistant glass.
            // P-47B razorback mounts a flat rectangular internal armour slab behind the curved outer windscreen.
            "p51d-25" => new("p51d-25", 1.5 * Inch, Glass, 0.0, 1.0, 60.4, Integral, High),
            "p47b" => new("p47b", 1.5 * Inch, Glass, 0.0, 1.0, 36.6, SeparateInternal, High),
            "p47d-25" => new("p47d-25", 1.5 * Inch, Glass, 0.0, 1.0, 55.0, Integral, High),
            "typhoon-1b" => new("typhoon-1b", 1.5 * Inch, Glass, 0.0, 1.0, 52.1, Integral, Low),
            // 1.5 in + 0.25 in glass, 1.75 in total (Ovčáčík & Susa, Hawker Tempest).
            "tempest-v" => new("tempest-v", 1.75 * Inch, Glass, 0.0, 1.0, 52.0, Integral, Medium),
            "me262-a1a" => new("me262-a1a", 0.090, Glass, 0.0, 1.0, 64.9, Integral, Low),
            "ho229-v3" => new("ho229-v3", 0.050, Glass, 0.0, 1.0, 62.1, Integral, Low),
            // 90 mm separate internal Panzerglas slab behind the outer Plexiglas teardrop (Me 163 B-1a Handbuch).
            "me163-b1a" => new("me163-b1a", 0.090, Glass, 0.0, 1.0, 53.2, SeparateInternal, High),
            "p38j" => new("p38j", 1.5 * Inch, Glass, 0.0, 1.0, 62.8, Integral, Low),
            // Bell P-39Q-15 (AN 01-110FP-1): 1½ in flat bullet-resistant glass behind curved outer windscreen.
            "p39q" => new("p39q", 1.5 * Inch, Glass, 0.0, 1.0, 56.1, SeparateInternal, High),
            "bf110-g4" => new("bf110-g4", 0.050, Glass, 0.0, 1.0, 54.0, Integral, Low),
            // Henschel Hs 129 B-2: 75 mm integral flat Panzerglas front armoured windscreen (D.(Luft) T.2129 B-2).
            "hs129" => new("hs129", 0.075, Glass, 0.0, 1.0, 33.3, Integral, High),
            // Junkers Ju 87 D-5: 50 mm integral flat Panzerglas armoured windscreen (D.(Luft) T. 2087 D-5).
            "ju87d" => new("ju87d", 0.050, Glass, 0.0, 1.0, 42.2, Integral, Medium),
            "mosquito-fb6" => new("mosquito-fb6", 1.5 * Inch, Glass, 0.0, 1.0, 57.3, Integral, Low),
            // La-5FN: 55 mm laminated K-4 armoured front windscreen (NII VVS / Lavochkin manuals).
            "la5fn" => new("la5fn", 0.055, Glass, 0.0, 1.0, 48.0, Integral, High),
            // La-7: 55 mm separate internal flat laminated K-4 armoured windscreen behind blown outer windscreen.
            "la7" => new("la7", 0.055, Glass, 0.0, 1.0, 48.5, SeparateInternal, High),
            // Yak-3: 64 mm separate internal flat laminated armoured windscreen behind blown Plexiglas nose glazing.
            "yak3" => new("yak3", 0.064, Glass, 0.0, 1.0, 51.0, SeparateInternal, High),
            "pe2" => new("pe2", 0.055, Glass, 0.0, 1.0, 50.4, Integral, Low),
            "il4" => new("il4", 0.055, Glass, 0.0, 1.0, 44.2, Integral, Low),
            "tu2" => new("tu2", 0.055, Glass, 0.0, 1.0, 53.1, Integral, Low),
            // Macchi C.202 Folgore: 50 mm laminated bullet-resistant flat front glass slab behind outer windscreen.
            "mc202" => new("mc202", 0.050, Glass, 0.0, 1.0, 45.0, SeparateInternal, High),
            // Mitsubishi A6M5 Model 52 Zero: 45 mm flat laminated bullet-resistant windscreen slab inside outer windscreen.
            "a6m5" => new("a6m5", 0.045, Glass, 0.0, 1.0, 51.6, SeparateInternal, High),
            _ => default,
        };
        return spec.GlassThicknessM > 0.0;
    }

    /// <summary>Refraction angle β inside the glass: sin β = sin α / n.</summary>
    public static double RefractionAngle(double incidenceRad, double index) =>
        DeterministicMath.Asin(DeterministicMath.Sin(incidenceRad) / index);

    /// <summary>
    /// Perpendicular lateral shift of a ray through a plane-parallel slab:
    /// <c>t·sin(α−β)/cos β = t·sin α·(1 − cos α / (n·cos β))</c>. Zero at normal incidence,
    /// for <c>t = 0</c> and for <c>n = 1</c>; tends to <c>t</c> at grazing incidence.
    /// </summary>
    public static double LateralShift(double thicknessM, double incidenceRad, double index)
    {
        if (thicknessM <= 0.0 || index <= 0.0)
        {
            return 0.0;
        }

        double sinA = DeterministicMath.Sin(incidenceRad);
        double cosA = DeterministicMath.Cos(incidenceRad);
        return LateralShiftFromCosine(thicknessM, cosA, sinA, index);
    }

    /// <summary>Total shift of the armour laminate plus the optional parallel outer ply.</summary>
    public static double LateralShift(in ArmoredWindscreenSpec spec, double incidenceRad) =>
        LateralShift(spec.GlassThicknessM, incidenceRad, spec.GlassIndex)
        + LateralShift(spec.OuterPlyThicknessM, incidenceRad, spec.OuterPlyIndex);

    /// <summary>Full single-slab transmission record for one ray.</summary>
    public static SlabTransmission Transmit(double thicknessM, double incidenceRad, double index)
    {
        double sinA = DeterministicMath.Sin(incidenceRad);
        double cosA = DeterministicMath.Cos(incidenceRad);
        double sinB = sinA / index;
        double cosB = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - sinB * sinB));
        double path = cosB > 0.0 ? thicknessM / cosB : 0.0;
        return new SlabTransmission(
            incidenceRad,
            DeterministicMath.Asin(sinB),
            LateralShiftFromCosine(thicknessM, cosA, sinA, index),
            path,
            index * path,
            FresnelSlabTransmittance(cosA, cosB, index));
    }

    /// <summary>Vertical distance between the entering and exiting ray for a ray at <paramref name="elevationRad"/> above the horizontal.</summary>
    public static double VerticalLift(double lateralShiftM, double elevationRad) =>
        lateralShiftM / DeterministicMath.Cos(elevationRad);

    /// <summary>Apparent angular displacement of an object at <paramref name="distanceM"/> caused by a parallel ray shift.</summary>
    public static double ApparentAngularShiftRad(double lateralShiftM, double distanceM) =>
        distanceM > 0.0 ? DeterministicMath.Atan(lateralShiftM / distanceM) : 0.0;

    /// <summary>
    /// Displacement vector of a ray with unit direction <paramref name="rayDirection"/> through a slab of
    /// unit outward normal <paramref name="outwardNormal"/>: magnitude = lateral shift, direction = the
    /// normal's component perpendicular to the ray (Snell bends the ray toward the normal inside the glass).
    /// </summary>
    public static Vec3 ShiftVector(Vec3 rayDirection, Vec3 outwardNormal, in ArmoredWindscreenSpec spec)
    {
        double cosA = rayDirection.Dot(outwardNormal);
        if (cosA <= 0.0)
        {
            return Vec3.Zero;
        }

        Vec3 perpendicular = outwardNormal - rayDirection * cosA;
        double sinA = perpendicular.Length;
        if (sinA < 1e-12)
        {
            return Vec3.Zero;
        }

        double shift = LateralShiftFromCosine(spec.GlassThicknessM, cosA, sinA, spec.GlassIndex)
            + LateralShiftFromCosine(spec.OuterPlyThicknessM, cosA, sinA, spec.OuterPlyIndex);
        return perpendicular * (shift / sinA);
    }

    /// <summary>
    /// Equivalent eye displacement for the view-centre ray: the world seen through the slab is the world
    /// seen from <c>eye + Offset</c>. The weight fades from 1 to 0 across a soft band of
    /// <paramref name="edgeBlendM"/> centred on the pane border moved outward by
    /// <paramref name="edgeBlendOutsetM"/> (0: centred on the border; <see cref="FrameEdgeBlendOutsetM"/>:
    /// entirely outside the glass), so looking away from the windscreen smoothly returns to the bare
    /// eye. All vectors share one aircraft frame.
    /// </summary>
    public static ArmoredWindscreenEyeShift ComputeEyeShift(
        in ArmoredWindscreenPane pane,
        in ArmoredWindscreenSpec spec,
        Vec3 eye,
        Vec3 lookDirection,
        double edgeBlendM = DefaultEdgeBlendM,
        double edgeBlendOutsetM = 0.0)
    {
        if (!pane.IsValid || spec.GlassThicknessM <= 0.0)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        double lookLength = lookDirection.Length;
        if (lookLength < 1e-12)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        Vec3 ray = lookDirection / lookLength;
        double cosA = ray.Dot(pane.OutwardNormal);
        if (cosA <= 1e-6)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        double distance = (pane.Centre - eye).Dot(pane.OutwardNormal) / cosA;
        if (distance <= 0.0)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        Vec3 hit = eye + ray * distance - pane.Centre;
        double qu = DeterministicMath.Abs(hit.Dot(pane.AxisU)) - pane.HalfU;
        double qv = DeterministicMath.Abs(hit.Dot(pane.AxisV)) - pane.HalfV;
        double outsideU = DeterministicMath.Max(qu, 0.0);
        double outsideV = DeterministicMath.Max(qv, 0.0);
        double signedDistance = DeterministicMath.Sqrt(outsideU * outsideU + outsideV * outsideV)
            + DeterministicMath.Min(DeterministicMath.Max(qu, qv), 0.0);
        double band = signedDistance - edgeBlendOutsetM;
        double weight = edgeBlendM > 0.0
            ? 1.0 - SmoothStep(-0.5 * edgeBlendM, 0.5 * edgeBlendM, band)
            : band <= 0.0 ? 1.0 : 0.0;
        if (weight <= 0.0)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        Vec3 shift = ShiftVector(ray, pane.OutwardNormal, spec);
        double shiftLength = shift.Length;
        double incidence = DeterministicMath.Acos(DeterministicMath.Clamp(cosA, -1.0, 1.0));
        return new ArmoredWindscreenEyeShift(shift * weight, weight, incidence, shiftLength);
    }

    /// <summary>
    /// Smallest angle (radians, in <c>[0, π]</c>) between <paramref name="lookDirection"/> and any
    /// ray from <paramref name="eye"/> through the <paramref name="pane"/> rectangle. Returns
    /// <c>0</c> whenever the ray intersects the pane interior, and <see cref="DeterministicMath.Pi"/>
    /// when the pane is invalid, <paramref name="lookDirection"/> is degenerate, or
    /// <paramref name="eye"/> is not on the cockpit (interior) side of the pane plane.
    /// </summary>
    public static double AngularDistanceToPaneRad(
        in ArmoredWindscreenPane pane,
        Vec3 eye,
        Vec3 lookDirection)
    {
        if (!pane.IsValid || !IsFinite(eye) || !IsFinite(lookDirection))
        {
            return DeterministicMath.Pi;
        }

        double lookLength = lookDirection.Length;
        if (lookLength < 1e-12)
        {
            return DeterministicMath.Pi;
        }

        double planeDist = (pane.Centre - eye).Dot(pane.OutwardNormal);
        if (planeDist <= 1e-6)
        {
            return DeterministicMath.Pi;
        }

        Vec3 ray = lookDirection / lookLength;
        double cosA = ray.Dot(pane.OutwardNormal);
        if (cosA > 1e-6)
        {
            Vec3 hit = eye + ray * (planeDist / cosA) - pane.Centre;
            if (DeterministicMath.Abs(hit.Dot(pane.AxisU)) <= pane.HalfU
                && DeterministicMath.Abs(hit.Dot(pane.AxisV)) <= pane.HalfV)
            {
                return 0.0;
            }
        }

        // Since every point Q on the pane plane satisfies (Q - eye)·n = planeDist > 0, the only
        // interior stationary point of ray·normalize(Q - eye) is the ray-plane intersection itself.
        // Outside the pane (including ray·n <= 0), the global maximum lies on one of the four edges.
        double bestCos = -1.0;
        Vec3 halfU = pane.AxisU * pane.HalfU;
        Vec3 halfV = pane.AxisV * pane.HalfV;
        double lenU = 2.0 * pane.HalfU;
        double lenV = 2.0 * pane.HalfV;
        Vec3 bl = pane.Centre - halfU - halfV;
        Vec3 tl = pane.Centre - halfU + halfV;
        Vec3 br = pane.Centre + halfU - halfV;

        bestCos = DeterministicMath.Max(bestCos, MaxCosineOnSegment(bl - eye, pane.AxisU, lenU, ray));
        bestCos = DeterministicMath.Max(bestCos, MaxCosineOnSegment(tl - eye, pane.AxisU, lenU, ray));
        bestCos = DeterministicMath.Max(bestCos, MaxCosineOnSegment(bl - eye, pane.AxisV, lenV, ray));
        bestCos = DeterministicMath.Max(bestCos, MaxCosineOnSegment(br - eye, pane.AxisV, lenV, ray));

        return DeterministicMath.Acos(DeterministicMath.Clamp(bestCos, -1.0, 1.0));
    }

    /// <summary>
    /// Viewport-aware cockpit eye displacement for single-camera periscope compensation.
    /// Holds full Snell's-law periscope lift along <paramref name="forwardDirection"/> while
    /// <paramref name="pane"/> sits within <paramref name="fullAngleDeg"/> of
    /// <paramref name="lookDirection"/> from the pilot's actual displaced <paramref name="eye"/>,
    /// then fades smoothly to zero by <paramref name="fadeEndAngleDeg"/> as the pilot looks out
    /// thin side, rear, or overhead glazing. Because the plane-parallel slab shift is evaluated on
    /// the forward optical axis rather than only the single centre pixel, off-center 6-DOF head
    /// translation, instrument-panel glances, and off-axis forward looks keep the cowling locked
    /// down without jumping.
    /// </summary>
    public static ArmoredWindscreenEyeShift ComputeCockpitEyeShift(
        in ArmoredWindscreenPane pane,
        in ArmoredWindscreenSpec spec,
        Vec3 eye,
        Vec3 lookDirection,
        Vec3 forwardDirection,
        double fullAngleDeg = DefaultViewportFullAngleDeg,
        double fadeEndAngleDeg = DefaultViewportFadeEndAngleDeg)
    {
        if (!pane.IsValid || spec.GlassThicknessM <= 0.0
            || !IsFinite(eye) || !IsFinite(lookDirection) || !IsFinite(forwardDirection)
            || !double.IsFinite(fullAngleDeg) || !double.IsFinite(fadeEndAngleDeg))
        {
            return ArmoredWindscreenEyeShift.None;
        }

        if ((pane.Centre - eye).Dot(pane.OutwardNormal) <= 1e-6 || lookDirection.Length < 1e-12)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        double fwdLength = forwardDirection.Length;
        if (fwdLength < 1e-12)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        Vec3 fwdRay = forwardDirection / fwdLength;
        double cosFwd = fwdRay.Dot(pane.OutwardNormal);
        if (cosFwd <= 1e-6)
        {
            return ArmoredWindscreenEyeShift.None;
        }

        double angleRad = AngularDistanceToPaneRad(pane, eye, lookDirection);
        double fullRad = DeterministicMath.Max(0.0, fullAngleDeg) * DeterministicMath.DegToRad;
        double fadeEndRad = DeterministicMath.Max(fullRad, fadeEndAngleDeg * DeterministicMath.DegToRad);

        double weight;
        if (angleRad <= fullRad)
        {
            weight = 1.0;
        }
        else if (angleRad >= fadeEndRad)
        {
            return ArmoredWindscreenEyeShift.None;
        }
        else
        {
            weight = 1.0 - SmoothStep(fullRad, fadeEndRad, angleRad);
            if (weight <= 0.0)
            {
                return ArmoredWindscreenEyeShift.None;
            }
        }

        Vec3 shift = ShiftVector(fwdRay, pane.OutwardNormal, spec);
        double shiftLength = shift.Length;
        double incidence = DeterministicMath.Acos(DeterministicMath.Clamp(cosFwd, -1.0, 1.0));
        return new ArmoredWindscreenEyeShift(shift * weight, weight, incidence, shiftLength);
    }

    /// <summary>
    /// Fits the pane rectangle to a triangle soup (3 vertices per triangle, e.g. Godot <c>Mesh.GetFaces()</c>).
    /// Face normals are oriented along <paramref name="forward"/> and area-weighted; a slab's thin edge faces
    /// are rejected by a second pass, so single-sheet and two-face slab meshes give the same plane.
    /// <paramref name="lateral"/> fixes the in-plane U axis (aircraft right).
    /// </summary>
    public static ArmoredWindscreenPane FitPane(ReadOnlySpan<Vec3> triangles, Vec3 forward, Vec3 lateral)
    {
        int count = triangles.Length - triangles.Length % 3;
        if (count < 3)
        {
            return default;
        }

        Vec3 normal = AccumulateNormal(triangles, count, forward, Vec3.Zero);
        double length = normal.Length;
        if (length < 1e-12)
        {
            return default;
        }

        normal = AccumulateNormal(triangles, count, forward, normal / length);
        length = normal.Length;
        if (length < 1e-12)
        {
            return default;
        }

        normal /= length;
        Vec3 sum = Vec3.Zero;
        for (int i = 0; i < count; i++)
        {
            sum += triangles[i];
        }

        Vec3 centroid = sum / count;
        Vec3 axisU = lateral - normal * lateral.Dot(normal);
        double uLength = axisU.Length;
        if (uLength < 1e-12)
        {
            return default;
        }

        axisU /= uLength;
        Vec3 axisV = Vec3.Cross(axisU, normal);
        double minU = double.MaxValue, maxU = double.MinValue, minV = double.MaxValue, maxV = double.MinValue;
        double minN = double.MaxValue, maxN = double.MinValue;
        for (int i = 0; i < count; i++)
        {
            Vec3 d = triangles[i] - centroid;
            double u = d.Dot(axisU);
            double v = d.Dot(axisV);
            double n = d.Dot(normal);
            minU = DeterministicMath.Min(minU, u);
            maxU = DeterministicMath.Max(maxU, u);
            minV = DeterministicMath.Min(minV, v);
            maxV = DeterministicMath.Max(maxV, v);
            minN = DeterministicMath.Min(minN, n);
            maxN = DeterministicMath.Max(maxN, n);
        }

        Vec3 centre = centroid + axisU * (0.5 * (minU + maxU)) + axisV * (0.5 * (minV + maxV))
            + normal * (0.5 * (minN + maxN));
        return new ArmoredWindscreenPane(centre, normal, axisU, axisV, 0.5 * (maxU - minU), 0.5 * (maxV - minV));
    }

    private static Vec3 AccumulateNormal(ReadOnlySpan<Vec3> triangles, int count, Vec3 forward, Vec3 reference)
    {
        bool filter = reference.LengthSquared > 0.0;
        Vec3 sum = Vec3.Zero;
        for (int i = 0; i + 2 < count; i += 3)
        {
            Vec3 n = Vec3.Cross(triangles[i + 1] - triangles[i], triangles[i + 2] - triangles[i]);
            if (n.Dot(forward) < 0.0)
            {
                n = -n;
            }

            if (filter)
            {
                double area2 = n.Length;
                if (area2 <= 0.0 || n.Dot(reference) < 0.8 * area2)
                {
                    continue;
                }
            }

            sum += n;
        }

        return sum;
    }

    private static double LateralShiftFromCosine(double thicknessM, double cosA, double sinA, double index)
    {
        if (thicknessM <= 0.0 || index <= 0.0)
        {
            return 0.0;
        }

        double sinB = sinA / index;
        double cosB = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - sinB * sinB));
        if (cosB <= 0.0)
        {
            return thicknessM * sinA;
        }

        return thicknessM * (sinA - cosA * sinB / cosB);
    }

    private static double FresnelSlabTransmittance(double cosA, double cosB, double index)
    {
        double rsAmp = (cosA - index * cosB) / (cosA + index * cosB);
        double rpAmp = (index * cosA - cosB) / (index * cosA + cosB);
        double rs = rsAmp * rsAmp;
        double rp = rpAmp * rpAmp;
        // Incoherent multiple reflections between the two faces: T = (1 − R) / (1 + R) per polarisation.
        return 0.5 * ((1.0 - rs) / (1.0 + rs) + (1.0 - rp) / (1.0 + rp));
    }

    private static double MaxCosineOnSegment(Vec3 startOffset, Vec3 unitDir, double length, Vec3 unitRay)
    {
        double a0 = startOffset.Dot(unitRay);
        double dl = unitDir.Dot(unitRay);
        double ad = startOffset.Dot(unitDir);
        double a2 = startOffset.LengthSquared;

        double best = EvaluateRayCosine(a0, a2);
        double endLenSq = a2 + 2.0 * length * ad + length * length;
        best = DeterministicMath.Max(best, EvaluateRayCosine(a0 + length * dl, endLenSq));

        double denom = dl * ad - a0;
        if (DeterministicMath.Abs(denom) > 1e-12)
        {
            double s = (a0 * ad - dl * a2) / denom;
            if (s > 0.0 && s < length)
            {
                double midLenSq = a2 + 2.0 * s * ad + s * s;
                best = DeterministicMath.Max(best, EvaluateRayCosine(a0 + s * dl, midLenSq));
            }
        }

        return best;
    }

    private static double EvaluateRayCosine(double dot, double lengthSquared) =>
        lengthSquared > 1e-24 ? dot / DeterministicMath.Sqrt(lengthSquared) : -1.0;

    private static bool IsFinite(Vec3 v) =>
        double.IsFinite(v.X) && double.IsFinite(v.Y) && double.IsFinite(v.Z);

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        double t = DeterministicMath.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
