using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Plan geometry for the dam landmark recipe (spec 0009 step 14). The renderer
/// (<c>LandmarkKit</c>) and the obstacle hulls (<see cref="LandmarkObstacles"/>)
/// both consume this one pure calculation, so the visible wall and the crash
/// boxes cannot drift apart. Engine-free and deterministic: no Godot types and
/// no runtime randomness.
///
/// <para>
/// The footprint is the dam crest: a linear way buffered by <c>width_m / 2</c> or
/// an OSM area. Its long OBB axis is the crest line. The wall follows that line
/// in segments no longer than 8 m. Each segment stands on the lowest ground under
/// it minus <see cref="Footing"/>; every segment shares the same crest level,
/// <c>height_m</c> above the lowest ground along the whole axis (the valley
/// floor). Where the ground has already reached the crest the segment is skipped,
/// so the wall ends in the hillside instead of crossing the abutments.
/// </para>
///
/// <para>
/// <c>gravity</c>: trapezoid, crest width <c>crest</c> (≥ 4 m), upstream face
/// vertical, downstream batter 0.75 : 1. <c>arch</c>: constant-thickness wall
/// bowed upstream on a circular arc through the two abutment ends (rise 15 % of
/// the chord); thickness = <c>crest + 0.12 × local height</c>. Upstream is the
/// side named by <c>upstream_deg</c> (a compass bearing the reservoir lies in) or,
/// when absent, the side whose ground 60 m away is lower on average — the valley
/// behind a dam is flooded and flatter, so it samples lower than the downstream
/// face.
/// </para>
/// </summary>
public static class DamGeometry
{
    /// <summary>Wall bases sit this far below the lowest ground under a segment.</summary>
    public const double Footing = 1.5;

    /// <summary>Maximum along-crest length of one wall segment.</summary>
    public const double MaxSegmentMeters = 8.0;

    /// <summary>Downstream horizontal run per metre of wall height (gravity).</summary>
    public const double DownstreamBatter = 0.75;

    /// <summary>Arc rise as a fraction of the abutment chord (arch).</summary>
    public const double ArchRiseFraction = 0.15;

    /// <summary>Added wall thickness per metre of local height (arch).</summary>
    public const double ArchThicknessFraction = 0.12;

    /// <summary>Minimum crest width, so a thin way still reads as a dam.</summary>
    public const double MinCrestWidth = 4.0;

    /// <summary>Spillway notch length as a fraction of the crest length.</summary>
    public const double NotchFraction = 0.12;

    /// <summary>Spillway notch depth below the crest.</summary>
    public const double NotchDepth = 1.5;

    /// <summary>Distance from the axis used by the automatic upstream heuristic.</summary>
    public const double UpstreamSampleMeters = 60.0;

    /// <summary>One ≤ 8 m wall piece: plan line, section widths and top levels.</summary>
    public sealed class Segment
    {
        public double StartEast { get; init; }
        public double StartNorth { get; init; }
        public double EndEast { get; init; }
        public double EndNorth { get; init; }

        /// <summary>Unit vector towards the reservoir.</summary>
        public double UpstreamEast { get; init; }
        public double UpstreamNorth { get; init; }

        /// <summary>Unit vector from start to end.</summary>
        public double DirectionEast { get; init; }
        public double DirectionNorth { get; init; }

        /// <summary>Lowest ground under the segment (used by the crest/abutment rules).</summary>
        public double GroundMin { get; init; }

        public double BaseY { get; init; }

        /// <summary>Uniform crest level (not lowered by the spillway notch).</summary>
        public double CrestY { get; init; }

        /// <summary>Rendered top: <see cref="CrestY"/> or <see cref="CrestY"/> − notch depth.</summary>
        public double TopY { get; set; }

        public double CrestHalfWidth { get; init; }

        /// <summary>Half width at the base: crest half plus the downstream batter.</summary>
        public double BaseHalfWidth { get; init; }

        /// <summary>Centre of the base rectangle, used by the obstacle box.</summary>
        public double CentreEast { get; init; }
        public double CentreNorth { get; init; }

        public double HalfLength { get; init; }

        public bool Arch { get; init; }

        public bool Notched { get; set; }
    }

    /// <summary>Whole dam plan: wall segments plus the parameters the details need.</summary>
    public sealed class Plan
    {
        public List<Segment> Segments { get; } = new();
        public double ValleyFloor { get; set; }
        public double CrestY { get; set; }
        public double CrestWidth { get; set; }
        public bool Arch { get; set; }

        /// <summary>Unit vector towards the reservoir (global, chord normal for arch).</summary>
        public double UpstreamEast { get; set; }
        public double UpstreamNorth { get; set; }

        /// <summary>Along-crest length of the built wall.</summary>
        public double CrestLength { get; set; }

        public double ArcRise { get; set; }

        public int DeepestIndex { get; set; } = -1;
        public double NotchWidth { get; set; }

        /// <summary>Midpoint of the spillway notch, on the crest line.</summary>
        public double NotchCentreEast { get; set; }
        public double NotchCentreNorth { get; set; }
        public double NotchDirectionEast { get; set; }
        public double NotchDirectionNorth { get; set; }
        public double NotchUpstreamEast { get; set; }
        public double NotchUpstreamNorth { get; set; }
        public double NotchCrestHalfWidth { get; set; }
        public double NotchBaseHalfWidth { get; set; }
    }

    /// <summary>
    /// Computes the wall plan. <paramref name="ringEastNorth"/> is a flat array of
    /// east/north pairs in the same frame as <paramref name="ground"/> (the
    /// renderer passes centre-relative metres, the obstacle field absolute metres).
    /// </summary>
    public static Plan Compute(IReadOnlyList<double> ringEastNorth,
        Func<double, double, double> ground, double height, bool arch,
        double? upstreamDegrees) =>
        Compute(ringEastNorth, ground, height, arch, upstreamDegrees,
            reservoirWaterLevelM: null, crestAltitudeM: null);

    /// <summary>
    /// Computes the wall plan with optional calibrated reservoir waterline / crest
    /// elevation overrides (spec 0040) in the same elevation frame as <paramref name="ground"/>.
    /// When both overrides are <c>null</c>, output is bit-identical to the legacy overload.
    /// </summary>
    public static Plan Compute(IReadOnlyList<double> ringEastNorth,
        Func<double, double, double> ground, double height, bool arch,
        double? upstreamDegrees, double? reservoirWaterLevelM, double? crestAltitudeM)
    {
        var plan = new Plan { Arch = arch };
        if (ringEastNorth.Count < 6)
        {
            return plan;
        }

        Obb obb = FitObb(ringEastNorth);
        plan.CrestWidth = System.Math.Max(obb.Width, MinCrestWidth);
        plan.CrestY = 0.0;

        // The crest line is the OBB long axis. Sample it densely once: the valley
        // floor fixes the common crest level for every segment.
        double axisEast = obb.Ue, axisNorth = obb.Un;
        double startEast = obb.CentreEast - axisEast * (obb.Length * 0.5);
        double startNorth = obb.CentreNorth - axisNorth * (obb.Length * 0.5);
        double endEast = obb.CentreEast + axisEast * (obb.Length * 0.5);
        double endNorth = obb.CentreNorth + axisNorth * (obb.Length * 0.5);
        double valleyFloor = SampleMinimum(startEast, startNorth, endEast, endNorth,
            ground);
        if (valleyFloor == double.MaxValue)
        {
            return plan;
        }

        plan.ValleyFloor = valleyFloor;
        double defaultCrest = valleyFloor + System.Math.Max(height, 1.0);
        if (crestAltitudeM is double targetCrest && double.IsFinite(targetCrest))
        {
            plan.CrestY = System.Math.Max(valleyFloor + 6.0, targetCrest);
        }
        else if (reservoirWaterLevelM is double wl && double.IsFinite(wl))
        {
            plan.CrestY = System.Math.Max(valleyFloor + 8.0, wl + 3.0);
        }
        else
        {
            plan.CrestY = defaultCrest;
        }

        int side = UpstreamSide(obb, startEast, startNorth, endEast, endNorth,
            ground, upstreamDegrees);
        plan.UpstreamEast = obb.Ve * side;
        plan.UpstreamNorth = obb.Vn * side;

        if (arch)
        {
            ArchSegments(plan, obb, startEast, startNorth, endEast, endNorth, ground);
        }
        else
        {
            GravitySegments(plan, obb, startEast, startNorth, endEast, endNorth, ground);
        }

        ApplySpillway(plan);
        return plan;
    }

    // --------------------------------------------------------------- sections

    private static void GravitySegments(Plan plan, Obb obb, double startEast,
        double startNorth, double endEast, double endNorth,
        Func<double, double, double> ground)
    {
        int count = System.Math.Max(1, (int)System.Math.Ceiling(obb.Length / MaxSegmentMeters));
        double segment = obb.Length / count;
        double crestHalf = plan.CrestWidth * 0.5;
        for (int i = 0; i < count; i++)
        {
            double t0 = (double)i / count, t1 = (double)(i + 1) / count;
            double e0 = startEast + (endEast - startEast) * t0;
            double n0 = startNorth + (endNorth - startNorth) * t0;
            double e1 = startEast + (endEast - startEast) * t1;
            double n1 = startNorth + (endNorth - startNorth) * t1;
            double groundMin = SampleMinimum(e0, n0, e1, n1, ground);
            if (groundMin == double.MaxValue || groundMin >= plan.CrestY)
            {
                continue;   // the ground has reached the crest: end in the hillside
            }

            double baseY = groundMin - Footing;
            double wallHeight = plan.CrestY - baseY;
            double baseHalf = crestHalf + DownstreamBatter * wallHeight * 0.5;
            double centreEast = (e0 + e1) * 0.5 - plan.UpstreamEast
                * (baseHalf - crestHalf) * 0.5;
            double centreNorth = (n0 + n1) * 0.5 - plan.UpstreamNorth
                * (baseHalf - crestHalf) * 0.5;
            plan.Segments.Add(new Segment
            {
                StartEast = e0,
                StartNorth = n0,
                EndEast = e1,
                EndNorth = n1,
                UpstreamEast = plan.UpstreamEast,
                UpstreamNorth = plan.UpstreamNorth,
                DirectionEast = (e1 - e0) / System.Math.Max(segment, 1e-9),
                DirectionNorth = (n1 - n0) / System.Math.Max(segment, 1e-9),
                GroundMin = groundMin,
                BaseY = baseY,
                CrestY = plan.CrestY,
                TopY = plan.CrestY,
                CrestHalfWidth = crestHalf,
                BaseHalfWidth = baseHalf,
                CentreEast = centreEast,
                CentreNorth = centreNorth,
                HalfLength = segment * 0.5,
                Arch = false,
                Notched = false,
            });
        }
    }

    private static void ArchSegments(Plan plan, Obb obb, double startEast,
        double startNorth, double endEast, double endNorth,
        Func<double, double, double> ground)
    {
        // The chord runs between the points where the ground first/last drops below
        // the crest: those are the two abutment ends the arc passes through.
        int samples = System.Math.Max(2, (int)System.Math.Ceiling(obb.Length / 2.0));
        double chordStartT = 0.0, chordEndT = 1.0;
        bool found = false;
        for (int i = 0; i <= samples; i++)
        {
            double t = (double)i / samples;
            double east = startEast + (endEast - startEast) * t;
            double north = startNorth + (endNorth - startNorth) * t;
            if (ground(east, north) < plan.CrestY)
            {
                if (!found)
                {
                    chordStartT = t;
                    found = true;
                }

                chordEndT = t;
            }
        }

        if (!found)
        {
            return;
        }

        double chordStartEast = startEast + (endEast - startEast) * chordStartT;
        double chordStartNorth = startNorth + (endNorth - startNorth) * chordStartT;
        double chordEndEast = startEast + (endEast - startEast) * chordEndT;
        double chordEndNorth = startNorth + (endNorth - startNorth) * chordEndT;
        double chordEast = chordEndEast - chordStartEast;
        double chordNorth = chordEndNorth - chordStartNorth;
        double chord = System.Math.Sqrt(chordEast * chordEast + chordNorth * chordNorth);
        if (chord < 1.0)
        {
            return;
        }

        double chordDirEast = chordEast / chord, chordDirNorth = chordNorth / chord;
        double midEast = (chordStartEast + chordEndEast) * 0.5;
        double midNorth = (chordStartNorth + chordEndNorth) * 0.5;
        double rise = ArchRiseFraction * chord;
        double radius = chord * chord / (8.0 * rise) + rise * 0.5;
        double arcLength = 2.0 * radius * System.Math.Asin(System.Math.Min(chord / (2.0 * radius), 1.0));
        plan.ArcRise = rise;

        int count = System.Math.Max(1, (int)System.Math.Ceiling(arcLength / MaxSegmentMeters));
        double crestHalf = plan.CrestWidth * 0.5;
        for (int i = 0; i < count; i++)
        {
            double x0 = -chord * 0.5 + chord * i / count;
            double x1 = -chord * 0.5 + chord * (i + 1) / count;
            (double e0, double n0) = ArcPoint(midEast, midNorth, chordDirEast,
                chordDirNorth, x0, radius, rise, plan.UpstreamEast, plan.UpstreamNorth);
            (double e1, double n1) = ArcPoint(midEast, midNorth, chordDirEast,
                chordDirNorth, x1, radius, rise, plan.UpstreamEast, plan.UpstreamNorth);
            double length = System.Math.Sqrt((e1 - e0) * (e1 - e0) + (n1 - n0) * (n1 - n0));
            if (length < 1e-6)
            {
                continue;
            }

            double directionEast = (e1 - e0) / length;
            double directionNorth = (n1 - n0) / length;
            // Local normal of the arc, pointed at the reservoir.
            double normalEast = -directionNorth;
            double normalNorth = directionEast;
            if (normalEast * plan.UpstreamEast + normalNorth * plan.UpstreamNorth < 0.0)
            {
                normalEast = -normalEast;
                normalNorth = -normalNorth;
            }

            double groundMin = SampleMinimum(e0, n0, e1, n1, ground);
            if (groundMin == double.MaxValue || groundMin >= plan.CrestY)
            {
                continue;
            }

            double baseY = groundMin - Footing;
            double exposed = plan.CrestY - groundMin;
            double thickness = plan.CrestWidth + ArchThicknessFraction * exposed;
            double half = thickness * 0.5;
            plan.Segments.Add(new Segment
            {
                StartEast = e0,
                StartNorth = n0,
                EndEast = e1,
                EndNorth = n1,
                UpstreamEast = normalEast,
                UpstreamNorth = normalNorth,
                DirectionEast = directionEast,
                DirectionNorth = directionNorth,
                GroundMin = groundMin,
                BaseY = baseY,
                CrestY = plan.CrestY,
                TopY = plan.CrestY,
                CrestHalfWidth = half,
                BaseHalfWidth = half,
                CentreEast = (e0 + e1) * 0.5,
                CentreNorth = (n0 + n1) * 0.5,
                HalfLength = length * 0.5,
                Arch = true,
                Notched = false,
            });
        }
    }

    private static (double East, double North) ArcPoint(double midEast, double midNorth,
        double chordEast, double chordNorth, double along, double radius, double rise,
        double upstreamEast, double upstreamNorth)
    {
        double squared = radius * radius - along * along;
        double offset = System.Math.Sqrt(System.Math.Max(squared, 0.0)) - (radius - rise);
        return (midEast + chordEast * along + upstreamEast * offset,
            midNorth + chordNorth * along + upstreamNorth * offset);
    }

    // --------------------------------------------------------------- spillway

    private static void ApplySpillway(Plan plan)
    {
        if (plan.Segments.Count == 0)
        {
            return;
        }

        int deepest = 0;
        double length = 0.0;
        for (int i = 0; i < plan.Segments.Count; i++)
        {
            Segment segment = plan.Segments[i];
            length += segment.HalfLength * 2.0;
            if (segment.BaseY < plan.Segments[deepest].BaseY)
            {
                deepest = i;
            }
        }

        plan.DeepestIndex = deepest;
        plan.CrestLength = length;
        plan.NotchWidth = length * NotchFraction;

        // Centre the notch on the deepest segment's midpoint, then mark every
        // segment whose midpoint falls inside it (the notch may span several).
        double at = 0.0;
        double deepestMid = 0.0;
        for (int i = 0; i < plan.Segments.Count; i++)
        {
            Segment segment = plan.Segments[i];
            if (i == deepest)
            {
                deepestMid = at + segment.HalfLength;
            }

            at += segment.HalfLength * 2.0;
        }

        double notchStart = deepestMid - plan.NotchWidth * 0.5;
        double notchEnd = deepestMid + plan.NotchWidth * 0.5;
        at = 0.0;
        bool any = false;
        for (int i = 0; i < plan.Segments.Count; i++)
        {
            Segment segment = plan.Segments[i];
            double mid = at + segment.HalfLength;
            if (mid >= notchStart && mid <= notchEnd)
            {
                segment.Notched = true;
                segment.TopY = plan.CrestY - NotchDepth;
                any = true;
            }

            at += segment.HalfLength * 2.0;
        }

        if (!any)
        {
            plan.Segments[deepest].Notched = true;
            plan.Segments[deepest].TopY = plan.CrestY - NotchDepth;
        }

        Segment centre = plan.Segments[deepest];
        plan.NotchCentreEast = (centre.StartEast + centre.EndEast) * 0.5;
        plan.NotchCentreNorth = (centre.StartNorth + centre.EndNorth) * 0.5;
        plan.NotchDirectionEast = centre.DirectionEast;
        plan.NotchDirectionNorth = centre.DirectionNorth;
        plan.NotchUpstreamEast = centre.UpstreamEast;
        plan.NotchUpstreamNorth = centre.UpstreamNorth;
        plan.NotchCrestHalfWidth = centre.CrestHalfWidth;
        plan.NotchBaseHalfWidth = centre.BaseHalfWidth;
    }

    // --------------------------------------------------------------- upstream

    private static int UpstreamSide(Obb obb, double startEast, double startNorth,
        double endEast, double endNorth, Func<double, double, double> ground,
        double? upstreamDegrees)
    {
        if (upstreamDegrees is double degrees)
        {
            double radians = degrees * System.Math.PI / 180.0;
            double bearingEast = System.Math.Sin(radians);
            double bearingNorth = System.Math.Cos(radians);
            double dot = bearingEast * obb.Ve + bearingNorth * obb.Vn;
            if (System.Math.Abs(dot) > 1e-6)
            {
                return dot >= 0.0 ? 1 : -1;
            }
        }

        // No bearing (or one parallel to the crest): the reservoir side is the side
        // whose ground 60 m away is lower on average. A flooded valley is flatter
        // and lower than the exposed downstream face in the terrain model.
        double plus = 0.0, minus = 0.0;
        const int samples = 5;
        for (int i = 1; i <= samples; i++)
        {
            double t = (double)i / (samples + 1);
            double east = startEast + (endEast - startEast) * t;
            double north = startNorth + (endNorth - startNorth) * t;
            plus += ground(east + obb.Ve * UpstreamSampleMeters,
                north + obb.Vn * UpstreamSampleMeters);
            minus += ground(east - obb.Ve * UpstreamSampleMeters,
                north - obb.Vn * UpstreamSampleMeters);
        }

        return plus <= minus ? 1 : -1;
    }

    // ------------------------------------------------------------- crest towers

    /// <summary>
    /// One masonry crest tower for the dam recipe (spec 0010 R07 follow-up):
    /// a square plan sitting on the crest, with its top <c>meters</c> above it.
    /// </summary>
    public sealed class CrestTower
    {
        public double East { get; init; }
        public double North { get; init; }

        /// <summary>Unit vector along the crest at the tower.</summary>
        public double DirectionEast { get; init; }
        public double DirectionNorth { get; init; }

        public double HalfSide { get; init; }

        /// <summary>Crest level under the tower (wall top).</summary>
        public double BaseY { get; init; }
        public double TopY { get; init; }
    }

    /// <summary>
    /// Evenly spaced crest towers: <paramref name="count"/> towers at the
    /// fractions <c>i / (count + 1)</c> of the built crest length, so two towers
    /// sit at one and two thirds and never at the abutments.
    /// </summary>
    public static List<CrestTower> CrestTowers(Plan plan, int count, double meters)
    {
        var towers = new List<CrestTower>();
        if (count <= 0 || plan.Segments.Count == 0 || plan.CrestLength <= 0.0)
        {
            return towers;
        }

        double halfSide = System.Math.Clamp(plan.CrestWidth * 0.45, 2.0, 5.0);
        for (int i = 1; i <= count; i++)
        {
            double target = plan.CrestLength * i / (count + 1);
            double at = 0.0;
            Segment chosen = plan.Segments[^1];
            double local = 0.5;
            foreach (Segment segment in plan.Segments)
            {
                double length = segment.HalfLength * 2.0;
                if (target <= at + length)
                {
                    chosen = segment;
                    local = (target - at) / System.Math.Max(length, 1e-9);
                    break;
                }

                at += length;
            }

            towers.Add(new CrestTower
            {
                East = chosen.StartEast + (chosen.EndEast - chosen.StartEast) * local,
                North = chosen.StartNorth + (chosen.EndNorth - chosen.StartNorth) * local,
                DirectionEast = chosen.DirectionEast,
                DirectionNorth = chosen.DirectionNorth,
                HalfSide = halfSide,
                BaseY = chosen.TopY,
                TopY = chosen.TopY + System.Math.Max(meters, 1.0),
            });
        }

        return towers;
    }

    // ------------------------------------------------------------------ helpers

    private readonly struct Obb
    {
        public readonly double CentreEast;
        public readonly double CentreNorth;
        public readonly double Ue;
        public readonly double Un;
        public readonly double Ve;
        public readonly double Vn;
        public readonly double Length;
        public readonly double Width;

        public Obb(double centreEast, double centreNorth, double ue, double un,
            double ve, double vn, double length, double width)
        {
            CentreEast = centreEast;
            CentreNorth = centreNorth;
            Ue = ue;
            Un = un;
            Ve = ve;
            Vn = vn;
            Length = length;
            Width = width;
        }
    }

    /// <summary>Minimum-area rectangle over the footprint's edge directions.</summary>
    private static Obb FitObb(IReadOnlyList<double> ring)
    {
        int points = ring.Count / 2;
        double sumEast = 0.0, sumNorth = 0.0;
        for (int i = 0; i < points; i++)
        {
            sumEast += ring[i * 2];
            sumNorth += ring[i * 2 + 1];
        }

        double bestCentreEast = sumEast / points, bestCentreNorth = sumNorth / points;
        double bestUe = 1.0, bestUn = 0.0, bestVe = 0.0, bestVn = 1.0;
        double bestLength = 0.0, bestWidth = 0.0, bestArea = double.MaxValue;
        for (int i = 0; i < points; i++)
        {
            int next = (i + 1) % points;
            double edgeEast = ring[next * 2] - ring[i * 2];
            double edgeNorth = ring[next * 2 + 1] - ring[i * 2 + 1];
            double edgeLength = System.Math.Sqrt(edgeEast * edgeEast + edgeNorth * edgeNorth);
            if (edgeLength < 1e-9)
            {
                continue;
            }

            double ue = edgeEast / edgeLength, un = edgeNorth / edgeLength;
            double ve = -un, vn = ue;
            double minU = double.MaxValue, maxU = double.MinValue;
            double minV = double.MaxValue, maxV = double.MinValue;
            for (int k = 0; k < points; k++)
            {
                double east = ring[k * 2], north = ring[k * 2 + 1];
                double du = east * ue + north * un;
                double dv = east * ve + north * vn;
                minU = System.Math.Min(minU, du);
                maxU = System.Math.Max(maxU, du);
                minV = System.Math.Min(minV, dv);
                maxV = System.Math.Max(maxV, dv);
            }

            double length = maxU - minU, width = maxV - minV;
            double area = length * width;
            if (area >= bestArea)
            {
                continue;
            }

            bestArea = area;
            bestUe = ue;
            bestUn = un;
            bestVe = ve;
            bestVn = vn;
            bestLength = length;
            bestWidth = width;
            bestCentreEast = ue * ((minU + maxU) * 0.5) + ve * ((minV + maxV) * 0.5);
            bestCentreNorth = un * ((minU + maxU) * 0.5) + vn * ((minV + maxV) * 0.5);
        }

        if (bestWidth > bestLength)
        {
            (bestUe, bestVe) = (bestVe, bestUe);
            (bestUn, bestVn) = (bestVn, bestUn);
            (bestLength, bestWidth) = (bestWidth, bestLength);
        }

        return new Obb(bestCentreEast, bestCentreNorth, bestUe, bestUn, bestVe,
            bestVn, bestLength, bestWidth);
    }

    private static double SampleMinimum(double east0, double north0, double east1,
        double north1, Func<double, double, double> ground)
    {
        double length = System.Math.Sqrt((east1 - east0) * (east1 - east0)
            + (north1 - north0) * (north1 - north0));
        int steps = System.Math.Max(1, (int)System.Math.Ceiling(length / 2.0));
        double min = double.MaxValue;
        for (int i = 0; i <= steps; i++)
        {
            double t = (double)i / steps;
            min = System.Math.Min(min, ground(east0 + (east1 - east0) * t,
                north0 + (north1 - north0) * t));
        }

        return min;
    }
}
