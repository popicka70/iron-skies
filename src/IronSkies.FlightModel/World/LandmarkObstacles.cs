using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// One landmark from <c>structures/landmarks.json</c> (spec 0009 step 13). The ring
/// is in theatre-local metres (east/north pairs), already absolute — not relative to
/// the centre — because the obstacle field works in world coordinates.
/// </summary>
public sealed class LandmarkDefinition
{
    public ulong Key { get; init; }
    public string Id { get; init; } = "";
    public string Kind { get; init; } = "";
    public string Style { get; init; } = "";
    public double HeightMeters { get; init; }
    public double? WestTowersMeters { get; init; }
    public double? CrossingMeters { get; init; }
    public bool CrossingSpire { get; init; } = true;
    public bool WestSpire { get; init; } = true;
    public string WestTowerSide { get; init; } = "both";
    public bool CrossingDome { get; init; }
    public double? KeepMeters { get; init; }
    public double? ChimneyMeters { get; init; }
    public double? WidthMeters { get; init; }
    public double? ShaftMeters { get; init; }
    public string Top { get; init; } = "spire";
    public int Chimneys { get; init; } = 2;

    /// <summary>Compass bearing the dam reservoir lies in, or null (spec 0009 14).</summary>
    public double? UpstreamDegrees { get; init; }

    /// <summary>Equal arch spans of a <c>bridge_arch</c> landmark (spec 0010 R07).</summary>
    public int Spans { get; init; } = 1;

    /// <summary>Number of dam crest towers (spec 0010 R07 follow-up).</summary>
    public int Towers { get; init; }

    /// <summary>
    /// Masonry bridge-tower height above the deck (<c>bridge_arch</c>) or crest
    /// tower height above the crest (dam); null = no towers.
    /// </summary>
    public double? TowerMeters { get; init; }

    /// <summary>U-boat pen roof-band thickness above the wall top (R08).</summary>
    public double? RoofMeters { get; init; }

    /// <summary>Number of dark pen openings on the water side (R08).</summary>
    public int Bays { get; init; }

    /// <summary>Compass bearing the pen's water side faces, or null (R08).</summary>
    public double? WaterDegrees { get; init; }

    public double CentreEast { get; init; }
    public double CentreNorth { get; init; }

    /// <summary>Footprint ring, absolute east/north pairs.</summary>
    public double[] Ring { get; init; } = Array.Empty<double>();
}

/// <summary>
/// Conservative obstacle hulls for the landmark recipes (spec 0009 step 15). Each
/// recipe mirrors the geometry in <c>LandmarkKit</c> closely enough that a visible
/// spire is never under-covered by more than 2 m; boxes may over-cover slightly
/// (a cone becomes its base square, a curtain wall a 2.5 m box per 10 m piece).
/// Engine-free and deterministic.
/// </summary>
public static class LandmarkObstacles
{
    private const double WallFooting = 1.5;
    private const double ElementFooting = 1.0;

    public static ObstacleBox[] Build(LandmarkDefinition landmark, IGroundSurface ground)
    {
        var boxes = new List<ObstacleBox>(64);
        int points = landmark.Ring.Length / 2;
        if (points < 3)
        {
            return Array.Empty<ObstacleBox>();
        }

        var ring = new Vector2D[points];
        for (int i = 0; i < points; i++)
        {
            ring[i] = new Vector2D(landmark.Ring[i * 2], landmark.Ring[i * 2 + 1]);
        }

        Obb obb = FitObb(ring);
        (double groundMin, double groundMax) = FootprintGround(ring, ground);
        switch (landmark.Kind)
        {
            case "castle":
                Castle(boxes, ring, landmark.HeightMeters, landmark.KeepMeters,
                    ground, obb, groundMin, groundMax);
                break;
            case "chateau":
                Chateau(boxes, landmark.HeightMeters, ground, obb, groundMin, groundMax);
                break;
            case "church":
                Church(boxes, landmark, ground, obb, groundMin, groundMax);
                break;
            case "abbey":
            case "cathedral":
                ConventualChurch(boxes, landmark, ground, obb, groundMin, groundMax,
                    landmark.Kind == "cathedral");
                break;
            case "lighthouse":
                Lighthouse(boxes, ring, landmark.HeightMeters, ground, obb, groundMin,
                    groundMax);
                break;
            case "works":
                Works(boxes, landmark, ground, obb);
                break;
            case "bridge_bascule":
                Bascule(boxes, landmark.HeightMeters, landmark.Style, ground, obb);
                break;
            case "bridge_arch":
                ArchBridge(boxes, landmark, ground, obb);
                break;
            case "dam":
                Dam(boxes, landmark, ground, ring);
                break;
            case "tower":
                Tower(boxes, ring, landmark, ground, obb, groundMin, groundMax);
                break;
            case "belfry":
                Belfry(boxes, ring, landmark, groundMin, groundMax, obb);
                break;
            case "pen":
                // One box: the concrete mass, wall top to the stepped roof.
                AddBox(boxes, obb.Centre, obb.U, obb.Length * 0.5, obb.Width * 0.5,
                    groundMin - WallFooting, groundMax + landmark.HeightMeters);
                break;
            default:
                // Unknown recipe: fall back to the footprint prism at height_m.
                AddBox(boxes, obb.Centre, obb.U, obb.Length * 0.5, obb.Width * 0.5,
                    groundMin - WallFooting, groundMax + landmark.HeightMeters);
                break;
        }

        byte archetype = DestructionConfig.ArchetypeIndexForName(landmark.Kind);
        ObstacleBoxFlags baseFlags = DestructionConfig.IsDeferredStructureKind(landmark.Kind)
            ? ObstacleBoxFlags.Landmark | ObstacleBoxFlags.DeferredBridgeOrDam
            : ObstacleBoxFlags.Landmark | ObstacleBoxFlags.Destructible;
        var result = new ObstacleBox[boxes.Count];
        for (int i = 0; i < boxes.Count; i++)
        {
            ObstacleBox b = boxes[i];
            result[i] = new ObstacleBox(
                b.CentreEast, b.CentreNorth, b.Yaw, b.HalfLength, b.HalfWidth,
                b.BaseZ, b.TopZ, landmark.Key, b.EaveZ, archetype, baseFlags | b.Flags);
        }

        return result;
    }

    // ------------------------------------------------------------------ castle

    private static void Castle(List<ObstacleBox> boxes, Vector2D[] ring, double height,
        double? keepMeters, IGroundSurface ground, Obb obb, double groundMin,
        double groundMax)
    {
        double wallHeight = System.Math.Max(height, 4.0);
        const double thickness = 2.5;

        var inner = new Vector2D[ring.Length];
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2D d0 = Normalize(ring[i] - ring[(i - 1 + ring.Length) % ring.Length]);
            Vector2D d1 = Normalize(ring[(i + 1) % ring.Length] - ring[i]);
            if (d0 == Vector2D.Zero || d1 == Vector2D.Zero)
            {
                inner[i] = ring[i] + new Vector2D(-d1.Y, d1.X) * thickness;
                continue;
            }

            var n0 = new Vector2D(-d0.Y, d0.X);
            var n1 = new Vector2D(-d1.Y, d1.X);
            Vector2D miter = Normalize(n0 + n1);
            double denominator = Dot(miter, n0);
            inner[i] = denominator < 0.25
                ? ring[i] + n0 * thickness
                : ring[i] + miter * (thickness / denominator);
        }

        for (int i = 0; i < ring.Length; i++)
        {
            int next = (i + 1) % ring.Length;
            Vector2D a = ring[i], c = ring[next];
            Vector2D ai = inner[i], ci = inner[next];
            double length = Distance(a, c);
            if (length < 1e-3)
            {
                continue;
            }

            Vector2D direction = Normalize(c - a);
            int pieces = System.Math.Max(1, (int)System.Math.Ceiling(length / 10.0));
            for (int k = 0; k < pieces; k++)
            {
                double t0 = (double)k / pieces, t1 = (double)(k + 1) / pieces;
                Vector2D p0 = Lerp(a, c, t0), p1 = Lerp(a, c, t1);
                Vector2D q0 = Lerp(ai, ci, t0), q1 = Lerp(ai, ci, t1);
                double g0 = ground.HeightAt(p0.X, p0.Y);
                double g1 = ground.HeightAt(p1.X, p1.Y);
                double top = System.Math.Max(g0, g1) + wallHeight + 1.5;
                double bottom = System.Math.Min(g0, g1) - WallFooting;
                var centre = new Vector2D((p0.X + p1.X + q0.X + q1.X) * 0.25,
                    (p0.Y + p1.Y + q0.Y + q1.Y) * 0.25);
                AddBox(boxes, centre, direction, Distance(p0, p1) * 0.5, thickness * 0.5,
                    bottom, top, top - 1.5);
            }
        }

        double towerRadius = System.Math.Clamp(wallHeight * 0.55, 3.0, 7.5);
        double towerHeight = wallHeight * 1.3;
        var towers = new List<Vector2D>();
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2D previous = ring[(i - 1 + ring.Length) % ring.Length];
            Vector2D vertex = ring[i];
            Vector2D next = ring[(i + 1) % ring.Length];
            Vector2D d0 = Normalize(vertex - previous);
            Vector2D d1 = Normalize(next - vertex);
            if (d0 == Vector2D.Zero || d1 == Vector2D.Zero)
            {
                continue;
            }

            double turn = DeterministicMath.Abs(DeterministicMath.Atan2(
                DeterministicMath.Abs(Cross(d0, d1)), Dot(d0, d1)));
            if (turn < 35.0 * DeterministicMath.DegToRad)
            {
                continue;
            }

            bool tooClose = false;
            foreach (Vector2D tower in towers)
            {
                if (Distance(tower, vertex) < towerRadius * 1.6)
                {
                    tooClose = true;
                    break;
                }
            }

            if (tooClose)
            {
                continue;
            }

            towers.Add(vertex);
            var drum = Circle(vertex, towerRadius, 16);
            (double drumMin, double drumMax) = SampleGround(drum, vertex, ground);
            AddBox(boxes, vertex, new Vector2D(1.0, 0.0), towerRadius, towerRadius,
                drumMin - ElementFooting, drumMax + towerHeight + 1.5, drumMax + towerHeight);
        }

        double keepSide = System.Math.Max(0.18 * System.Math.Min(obb.Length, obb.Width), 5.0);
        double keepHeight = keepMeters is double keepOverride
            ? System.Math.Max(keepOverride, wallHeight + 1.0)
            : wallHeight * 1.8;
        Vector2D keepCentre = PolygonCentroid(ring);
        var keep = BoxRing(keepCentre, obb.U, obb.V, keepSide * 0.5, keepSide * 0.5);
        (double keepMin, double keepMax) = SampleGround(keep, keepCentre, ground);
        AddBox(boxes, keepCentre, obb.U, keepSide * 0.5, keepSide * 0.5,
            keepMin - ElementFooting, keepMax + keepHeight + 1.5, keepMax + keepHeight);
    }

    // ----------------------------------------------------------------- chateau

    private static void Chateau(List<ObstacleBox> boxes, double height, IGroundSurface ground,
        Obb obb, double groundMin, double groundMax)
    {
        double baseY = groundMin - ElementFooting;
        double eave = groundMax + System.Math.Max(height, 5.0);
        double halfL = obb.Length * 0.43;
        double halfW = System.Math.Max(obb.Width * 0.28, 5.0);
        double logisRise = System.Math.Min(halfW, (eave - baseY) * 0.6);
        AddBox(boxes, obb.Centre, obb.U, halfL, halfW, baseY, eave + logisRise + 0.5, eave);

        double pavilion = System.Math.Clamp(halfW * 0.75, 4.5, 9.0);
        double pavilionTop = eave * 1.12;
        double roofRise = System.Math.Min(pavilion * 1.15, pavilionTop * 0.65);
        for (int sx = -1; sx <= 1; sx += 2)
        {
            for (int sz = -1; sz <= 1; sz += 2)
            {
                Vector2D centre = obb.Centre
                    + obb.U * (sx * (halfL - pavilion * 0.15))
                    + obb.V * (sz * (halfW + pavilion * 0.15));
                AddBox(boxes, centre, obb.U, pavilion * 0.55, pavilion * 0.55,
                    baseY, pavilionTop + roofRise + 0.5, pavilionTop);
            }
        }
    }

    // ------------------------------------------------------------------ church

    private static void Church(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Obb obb, double groundMin, double groundMax)
    {
        double baseY = groundMin - ElementFooting;
        double ridge = groundMax + System.Math.Max(landmark.HeightMeters, 5.0);
        double width = System.Math.Clamp(obb.Width * 0.55, 6.0, 20.0);
        double naveLength = obb.Length * 0.82;
        double towerSide = System.Math.Clamp(obb.Width * 0.42, 4.0, 10.0);
        double roofRise = System.Math.Clamp(width * 0.42, 2.5, 9.0);
        double eave = ridge - roofRise;
        double westSign = obb.U.X >= 0.0 ? -1.0 : 1.0;
        Vector2D westEnd = obb.Centre + obb.U * (westSign * obb.Length * 0.5);
        Vector2D eastEnd = obb.Centre - obb.U * (westSign * obb.Length * 0.5);
        Vector2D naveCentre = (westEnd + eastEnd) * 0.5
            + obb.U * (westSign * towerSide * 0.35);
        AddBox(boxes, naveCentre, obb.U, naveLength * 0.5, width * 0.5, baseY, ridge, eave);

        double? west = landmark.WestTowersMeters;
        if (west is null || west.Value > 0.0)
        {
            double towerTop = groundMax + System.Math.Max(landmark.HeightMeters, 5.0) * 1.7;
            double spireRise = System.Math.Clamp(towerSide * 2.6, 8.0, 40.0);
            if (west is double apexMeters)
            {
                double apex = groundMax + apexMeters;
                towerTop = System.Math.Min(towerTop, apex - 1.0);
                spireRise = System.Math.Max(apex - towerTop, 1.0);
            }

            Vector2D towerCentre = westEnd + obb.U * (westSign * towerSide * 0.45);
            if (landmark.WestSpire)
            {
                AddBox(boxes, towerCentre, obb.U, towerSide * 0.5, towerSide * 0.5, baseY,
                    towerTop);
                AddSpire(boxes, towerCentre, obb.U, towerSide * 0.55, towerTop,
                    towerTop + spireRise);
            }
            else
            {
                // Flat top with a 1.5 m parapet: one box to the full apex.
                AddBox(boxes, towerCentre, obb.U, towerSide * 0.5 + 0.18,
                    towerSide * 0.5 + 0.18, baseY,
                    groundMax + (west is double flatMeters
                        ? flatMeters
                        : System.Math.Max(landmark.HeightMeters, 5.0) * 1.7));
            }
        }

        // Optional crossing tower/dome (spec 0009 step 13e, spec 0010 R03), which
        // the church recipe now builds in the kit.
        if (landmark.CrossingMeters is double crossing && crossing > 0.0)
        {
            Vector2D centre = Lerp(westEnd, eastEnd, 0.62);
            double radius = landmark.CrossingDome
                ? System.Math.Clamp(width * 0.5, 4.0, 16.0)
                : System.Math.Clamp(width * 0.9, 6.0, 16.0) * 0.5;
            AddBox(boxes, centre, obb.U, radius, radius, baseY, groundMax + crossing,
                System.Math.Min(groundMax + crossing, eave));
        }
    }

    // ------------------------------------------------------- abbey, cathedral

    private static void ConventualChurch(List<ObstacleBox> boxes,
        LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double groundMin,
        double groundMax, bool cathedral)
    {
        double baseY = groundMin - ElementFooting;
        double ridge = System.Math.Max(landmark.HeightMeters, 10.0);
        bool gothic = landmark.Style == "gothic";
        double width = System.Math.Clamp(obb.Width * (cathedral ? 0.6 : 0.58), 8.0, 34.0);
        double length = obb.Length * 0.94;
        double roofRise = System.Math.Clamp(width * 0.36, 4.0, 12.0);
        double eave = groundMax + ridge - roofRise;
        double westSign = obb.U.X >= 0.0 ? -1.0 : 1.0;
        Vector2D westEnd = obb.Centre + obb.U * (westSign * obb.Length * 0.5);
        Vector2D East(double s) => westEnd - obb.U * (westSign * s);

        double towerSide = System.Math.Clamp(width * 0.42, 7.0, 10.5);
        double apseRadius = System.Math.Clamp(width * 0.45, 4.0, 14.0);
        double naveLength = System.Math.Max(length - apseRadius * 1.4, length * 0.6);
        double naveHalf = width * 0.5;
        bool transept = obb.Width >= width * 1.4 && obb.Length >= 1.6 * obb.Width;
        double transeptS = length * 0.66;
        double transeptHalfDepth = System.Math.Clamp(obb.Width * 0.3, 6.0, 16.0) * 0.5;

        Vector2D naveCentre = (westEnd + East(naveLength)) * 0.5;
        AddBox(boxes, naveCentre, obb.U, naveLength * 0.5, naveHalf, baseY,
            groundMax + ridge, eave);

        if (transept)
        {
            double acrossHalf = System.Math.Min(obb.Width * 0.5, 26.0);
            AddBox(boxes, East(transeptS), obb.V, acrossHalf, transeptHalfDepth, baseY,
                groundMax + ridge, eave);
        }

        AddBox(boxes, East(naveLength), obb.U, apseRadius, apseRadius, baseY,
            groundMax + ridge, eave);

        double? west = landmark.WestTowersMeters;
        if (west is null || west.Value > 0.0)
        {
            double total;
            if (west is double westMeters)
            {
                total = groundMax + westMeters;
            }
            else
            {
                total = groundMax + ridge * (gothic ? 3.9 : 3.3);
            }

            double across = naveHalf - towerSide * 0.5;
            double towerEave = System.Math.Min(total, groundMax + ridge);
            for (int side = -1; side <= 1; side += 2)
            {
                if (!TowerOnSide(landmark.WestTowerSide, obb.V, side))
                {
                    continue;
                }

                Vector2D centre = westEnd + obb.V * (across * side);
                AddBox(boxes, centre, obb.U, towerSide * 0.5, towerSide * 0.5, baseY,
                    total, towerEave);
            }
        }

        if (landmark.CrossingMeters is double crossing && crossing > 0.0)
        {
            Vector2D centre = East(length * 0.60);
            double crossingEave = System.Math.Min(groundMax + crossing, eave);
            if (landmark.CrossingDome)
            {
                // Cylinder bound (a box is conservative) for drum, dome and
                // lantern to the apex (spec 0010 R03).
                double radius = System.Math.Clamp(width * 0.5, 4.0, 16.0);
                AddBox(boxes, centre, obb.U, radius, radius, baseY, groundMax + crossing,
                    crossingEave);
            }
            else
            {
                double side = System.Math.Clamp(width * 0.9, 6.0, 16.0);
                AddBox(boxes, centre, obb.U, side * 0.5, side * 0.5, baseY,
                    groundMax + crossing, crossingEave);
            }
        }
    }

    // -------------------------------------------------------------- lighthouse

    private static void Lighthouse(List<ObstacleBox> boxes, Vector2D[] ring, double height,
        IGroundSurface ground, Obb obb, double groundMin, double groundMax)
    {
        Vector2D centre = PolygonCentroid(ring);
        double focal = System.Math.Max(height, 6.0);
        double radius = System.Math.Clamp(System.Math.Min(obb.Length, obb.Width) * 0.36, 2.2, 7.0);
        AddBox(boxes, centre, new Vector2D(1.0, 0.0), radius, radius,
            groundMin - ElementFooting, groundMax + focal, groundMax + focal * 0.85);
    }

    // ------------------------------------------------------------------- works

    private static void Works(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Obb obb)
    {
        bool steelworks = landmark.Style == "steelworks";
        bool powerStation = landmark.Style == "power_station";
        double nominalHeight = System.Math.Max(landmark.HeightMeters, 8.0);
        if (powerStation)
        {
            var hall = BoxRing(obb.Centre, obb.U, obb.V,
                obb.Length * 0.5, obb.Width * 0.5);
            (double hallMin, double hallMax) = SampleGround(hall, obb.Centre, ground);
            AddBox(boxes, obb.Centre, obb.U, obb.Length * 0.5, obb.Width * 0.5,
                hallMin - ElementFooting, hallMax + nominalHeight + 0.5, hallMax + nominalHeight);
            if (landmark.ChimneyMeters is double chimneyMeters)
            {
                int count = System.Math.Clamp(landmark.Chimneys, 1, 4);
                (double sx, double sy)[] spots =
                {
                    (-0.32, -0.22), (0.32, 0.22),
                    (0.32, -0.22), (-0.32, 0.22),
                };
                for (int i = 0; i < count; i++)
                {
                    Vector2D centre = obb.Centre
                        + obb.U * (spots[i].sx * obb.Length)
                        + obb.V * (spots[i].sy * obb.Width);
                    double localGround = ground.HeightAt(centre.X, centre.Y);
                    AddBox(boxes, centre, obb.U, 3.6, 3.6,
                        localGround - ElementFooting,
                        localGround + System.Math.Max(chimneyMeters,
                            nominalHeight + 5.0) + 1.1);
                }
            }

            return;
        }

        const double marginU = 40.0, marginV = 75.0;
        int cols = System.Math.Clamp((int)System.Math.Round((obb.Length - 2.0 * marginU) / 253.0), 2, 8);
        int rows = System.Math.Clamp((int)System.Math.Round((obb.Width - 2.0 * marginV) / 95.0), 2, 10);
        double pitchU = (obb.Length - 2.0 * marginU) / cols;
        double pitchV = (obb.Width - 2.0 * marginV) / rows;
        double halfUsableU = obb.Length * 0.5 - marginU;
        double halfUsableV = obb.Width * 0.5 - marginV;

        int yardC = 0;
        int yardR = System.Math.Clamp(rows / 2 - 1, 0, System.Math.Max(rows - 2, 0));
        int cokeC = System.Math.Min(yardC + 2, cols - 1);
        int cokeR = System.Math.Clamp(yardR + 1, 0, rows - 1);
        int powerC = System.Math.Min(yardC + 2, cols - 1);
        int powerR = yardR;

        Vector2D PlotCentre(int c, int r) => obb.Centre
            + obb.U * (-halfUsableU + pitchU * (c + 0.5))
            + obb.V * (-halfUsableV + pitchV * (r + 0.5));

        for (int r = 0; r < rows; r++)
        {
            for (int c = 0; c < cols; c++)
            {
                if (c >= yardC && c < yardC + 2 && r >= yardR && r < yardR + 2)
                {
                    continue;
                }

                bool isCoke = c == cokeC && r == cokeR;
                bool isPower = c == powerC && r == powerR;
                Vector2D centre = PlotCentre(c, r);
                var rng = new SiteRng(landmark.Key
                    ^ ((ulong)(uint)c * 0x9E3779B97F4A7C15UL)
                    ^ ((ulong)(uint)r * 0xD1B54A32D192ED03UL)
                    ^ 0xA5A5A5A5A5A5A5A5UL);
                double gapU = 33.5 + rng.Float() * 5.5;
                double gapV = 35.0 + rng.Float() * 4.5;
                double length = System.Math.Min(220.0, System.Math.Max(20.0, pitchU - gapU));
                double width = System.Math.Min(60.0, System.Math.Max(10.0, pitchV - gapV));
                Vector2D across = obb.V * (rng.Next() % 2 == 0 ? 1.0 : -1.0);
                double halfLength = length * 0.5, halfWidth = width * 0.5;

                if (isCoke)
                {
                    var ring = BoxRing(centre, obb.U, across, 60.0, 7.5);
                    (double gMin, double gMax) = SampleGround(ring, centre, ground);
                    double cokeEave = gMax + 10.0;
                    AddBox(boxes, centre, obb.U, 60.0, 7.5, gMin - ElementFooting,
                        cokeEave + 7.6);
                    continue;
                }

                if (isPower)
                {
                    var ring = BoxRing(centre, obb.U, across, 40.0, 22.5);
                    (double gMin, double gMax) = SampleGround(ring, centre, ground);
                    double powerHeight = steelworks
                        ? 20.0
                        : System.Math.Clamp(nominalHeight, 8.0, 24.0);
                    double powerEave = gMax + powerHeight;
                    AddBox(boxes, centre, obb.U, 40.0, 22.5, gMin - ElementFooting,
                        powerEave + 0.5);
                    continue;
                }

                double roll = rng.Float();
                bool sawtooth = roll < 0.30;
                bool store = roll >= 0.55;
                double eaveHeight;
                if (steelworks)
                {
                    eaveHeight = store
                        ? 8.0 + rng.Float() * 2.0
                        : sawtooth
                            ? 16.0 + rng.Float() * 4.0
                            : 14.0 + rng.Float() * 4.0;
                }
                else
                {
                    eaveHeight = nominalHeight;
                }

                var plot = BoxRing(centre, obb.U, across, halfLength, halfWidth);
                (double plotMin, double plotMax) = SampleGround(plot, centre, ground);
                double eave = plotMax + eaveHeight;
                double rise = System.Math.Clamp(width * (store ? 0.045 : 0.07), 2.0, 5.0);
                AddBox(boxes, centre, obb.U, halfLength, halfWidth,
                    plotMin - ElementFooting, eave + System.Math.Max(0.5, rise), eave);
            }
        }

        if (!steelworks)
        {
            if (landmark.ChimneyMeters is double chimneyMeters)
            {
                int count = System.Math.Clamp(landmark.Chimneys, 1, 4);
                (double sx, double sy)[] spots =
                {
                    (-0.32, -0.22), (0.32, 0.22),
                    (0.32, -0.22), (-0.32, 0.22),
                };
                for (int i = 0; i < count; i++)
                {
                    Vector2D centre = obb.Centre
                        + obb.U * (spots[i].sx * obb.Length)
                        + obb.V * (spots[i].sy * obb.Width);
                    double localGround = ground.HeightAt(centre.X, centre.Y);
                    AddBox(boxes, centre, obb.U, 3.6, 3.6,
                        localGround - ElementFooting,
                        localGround + System.Math.Max(chimneyMeters,
                            nominalHeight + 5.0) + 1.1);
                }
            }

            return;
        }

        if (cols < 2 || rows < 2)
        {
            return;
        }

        Vector2D yard = PlotCentre(yardC, yardR) + obb.U * (pitchU * 0.5)
            + obb.V * (pitchV * 0.5);
        double yardHalfU = pitchU, yardHalfV = pitchV;
        var yardRng = new SiteRng(landmark.Key ^ 0x51ED270B3B0F9A47UL);

        int furnaceCount = 2 + (int)(yardRng.Next() % 2);
        for (int i = 0; i < furnaceCount; i++)
        {
            double at = (i - (furnaceCount - 1) * 0.5)
                * (furnaceCount == 3 ? 0.40 : 0.30) * yardHalfU;
            Vector2D centre = yard + obb.U * at - obb.V * (yardHalfV * 0.10);
            double height = 35.0 + yardRng.Float() * 4.0;
            double radius = System.Math.Clamp(6.0 + yardRng.Float(), 6.0, 7.0);
            double localGround = ground.HeightAt(centre.X, centre.Y);
            AddBox(boxes, centre, obb.U, radius * 1.25, radius * 1.25,
                localGround - ElementFooting, localGround + height);
        }

        int holderCount = 1 + (int)(yardRng.Next() % 2);
        for (int i = 0; i < holderCount; i++)
        {
            double at = (holderCount == 2 ? (i == 0 ? -0.72 : 0.72) : 0.72) * yardHalfU;
            Vector2D centre = yard + obb.U * at + obb.V * (yardHalfV * 0.45);
            double radius = 15.0 + yardRng.Float() * 4.0;
            double localGround = ground.HeightAt(centre.X, centre.Y);
            AddBox(boxes, centre, obb.U, radius * 1.04, radius * 1.04,
                localGround - ElementFooting, localGround + 30.0);
        }

        for (int i = 0; i < 2; i++)
        {
            double at = (i == 0 ? -0.55 : 0.55) * yardHalfU;
            Vector2D centre = yard + obb.U * at - obb.V * (yardHalfV * 0.55);
            double localGround = ground.HeightAt(centre.X, centre.Y);
            AddBox(boxes, centre, obb.U, 3.6, 3.6, localGround - ElementFooting,
                localGround + 52.0 + i * 5.0 + 1.1);
        }
    }

    private struct SiteRng
    {
        private ulong _state;

        public SiteRng(ulong seed)
        {
            _state = seed | 1UL;
        }

        public ulong Next()
        {
            _state += 0x9E3779B97F4A7C15UL;
            ulong z = _state;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }

        public double Float() => (Next() >> 40) * (1.0 / 16777216.0);
    }

    // ------------------------------------------------------------------ belfry

    /// <summary>
    /// Conservative hull for the belfry recipe (spec 0010 R05 follow-up): one
    /// square box on the shaft centre to the full apex. The stage set-back and
    /// the crown are inside this prism, so a spire is never under-covered.
    /// </summary>
    private static void Belfry(List<ObstacleBox> boxes, Vector2D[] ring,
        LandmarkDefinition landmark, double groundMin, double groundMax, Obb obb)
    {
        double width = landmark.WidthMeters ?? System.Math.Min(obb.Length, obb.Width);
        width = System.Math.Clamp(width, 6.0, 20.0);
        Vector2D centre = PolygonCentroid(ring);
        double totalHeight = System.Math.Max(landmark.HeightMeters, 8.0);
        double shaftEave = groundMax + (landmark.ShaftMeters ?? totalHeight * 0.75);
        AddBox(boxes, centre, obb.U, width * 0.5, width * 0.5,
            groundMin - ElementFooting,
            groundMax + totalHeight,
            System.Math.Min(shaftEave, groundMax + totalHeight));
    }

    // ------------------------------------------------------------------- tower

    /// <summary>
    /// Conservative hulls for the lattice-tower recipe (spec 0010 R03): one box
    /// per leg stage following the exponential plan curve, one per shaft slice,
    /// and the lantern and mast. The open space under the arches stays empty, as
    /// in the kit, so a pilot can still fly between the legs.
    /// </summary>
    private static void Tower(List<ObstacleBox> boxes, Vector2D[] ring,
        LandmarkDefinition landmark, IGroundSurface ground, Obb obb, double groundMin,
        double groundMax)
    {
        double total = System.Math.Max(landmark.HeightMeters, 30.0);
        double scale = total / 330.0;
        double structure = total * (300.0 / 330.0);
        Vector2D centre = PolygonCentroid(ring);
        double baseHalf = 62.5 * scale;
        double level2 = 116.0 * scale;
        double level3 = 276.0 * scale;
        double platform2Half = 20.0 * scale;
        double platform3Half = 8.5 * scale;
        double legBaseWidth = 15.0 * scale;
        double legTopWidth = 8.0 * scale;
        double curveK = System.Math.Log(platform2Half / baseHalf) / level2;
        double Corner(double y) => baseHalf
            * System.Math.Exp(curveK * System.Math.Min(y, level2));
        double LegWidth(double y) => legBaseWidth
            + (legTopWidth - legBaseWidth) * System.Math.Clamp(y / level2, 0.0, 1.0);
        double baseZ = groundMin - ElementFooting;

        Vector2D LegCentre(int su, int sv, double y)
        {
            double at = Corner(y) - LegWidth(y) * 0.5;
            return centre + obb.U * (su * at) + obb.V * (sv * at);
        }

        const int legStages = 6;
        for (int su = -1; su <= 1; su += 2)
        {
            for (int sv = -1; sv <= 1; sv += 2)
            {
                for (int stage = 0; stage < legStages; stage++)
                {
                    double y0 = level2 * stage / legStages;
                    double y1 = level2 * (stage + 1) / legStages;
                    Vector2D a = LegCentre(su, sv, y0);
                    Vector2D b = LegCentre(su, sv, y1);
                    double half = System.Math.Max(LegWidth(y0), LegWidth(y1)) * 0.5
                        + Distance(a, b) * 0.5;
                    AddBox(boxes, (a + b) * 0.5, obb.U, half, half, baseZ,
                        groundMax + y1 + 1.5, groundMax + y1);
                }
            }
        }

        const int shaftStages = 4;
        for (int stage = 0; stage < shaftStages; stage++)
        {
            double y0 = level2 + (level3 - level2) * stage / shaftStages;
            double y1 = level2 + (level3 - level2) * (stage + 1) / shaftStages;
            double half0 = platform2Half + (platform3Half - platform2Half)
                * (y0 - level2) / System.Math.Max(level3 - level2, 0.01);
            double half1 = platform2Half + (platform3Half - platform2Half)
                * (y1 - level2) / System.Math.Max(level3 - level2, 0.01);
            AddBox(boxes, centre, obb.U, System.Math.Max(half0, half1) + 0.05,
                System.Math.Max(half0, half1) + 0.05, groundMax + y0 - 1.0,
                groundMax + y1 + 1.5, groundMax + y0 - 1.0, upperPart: true);
        }

        // Lantern to the structure top, then the thin mast to the apex.
        AddBox(boxes, centre, obb.U, platform3Half, platform3Half,
            groundMax + level3 - 1.0, groundMax + structure,
            groundMax + level3 - 1.0, upperPart: true);
        AddBox(boxes, centre, obb.U, System.Math.Max(platform3Half * 0.42, 0.7) + 0.8,
            System.Math.Max(platform3Half * 0.42, 0.7) + 0.8,
            groundMax + structure - 0.5, groundMax + total + 1.5,
            groundMax + structure - 0.5, upperPart: true);
    }

    // --------------------------------------------------------------------- dam

    private static void Dam(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Vector2D[] ring)
    {
        var ringEastNorth = new double[ring.Length * 2];
        for (int i = 0; i < ring.Length; i++)
        {
            ringEastNorth[i * 2] = ring[i].X;
            ringEastNorth[i * 2 + 1] = ring[i].Y;
        }

        DamGeometry.Plan plan = DamGeometry.Compute(ringEastNorth, ground.HeightAt,
            landmark.HeightMeters, landmark.Style == "arch",
            landmark.UpstreamDegrees);

        // One conservative box per wall segment, wide enough for the base of the
        // batter and tall enough to the (possibly notched) crest.
        foreach (DamGeometry.Segment segment in plan.Segments)
        {
            AddBox(boxes, new Vector2D(segment.CentreEast, segment.CentreNorth),
                new Vector2D(segment.DirectionEast, segment.DirectionNorth),
                segment.HalfLength + 0.05, segment.BaseHalfWidth + 0.05,
                segment.BaseY, segment.TopY);
        }

        // The valve house sits on the crest above the wall boxes.
        foreach (DamGeometry.Segment segment in plan.Segments)
        {
            if (segment.Notched)
            {
                continue;
            }

            var up = new Vector2D(segment.UpstreamEast, segment.UpstreamNorth);
            var centre = new Vector2D(
                (segment.StartEast + segment.EndEast) * 0.5 - up.X
                    * segment.CrestHalfWidth * 0.25,
                (segment.StartNorth + segment.EndNorth) * 0.5 - up.Y
                    * segment.CrestHalfWidth * 0.25);
            AddBox(boxes, centre, new Vector2D(segment.DirectionEast,
                segment.DirectionNorth), 2.3, 1.6, segment.TopY, segment.TopY + 4.5);
            break;   // one house at one end, as the renderer builds it
        }

        // Evenly spaced crest towers (spec 0010 R07 follow-up), on the same plan
        // positions the renderer uses.
        if (landmark.Towers > 0)
        {
            double towerMeters = landmark.TowerMeters ?? 8.0;
            foreach (DamGeometry.CrestTower tower in DamGeometry.CrestTowers(
                plan, landmark.Towers, towerMeters))
            {
                AddBox(boxes, new Vector2D(tower.East, tower.North),
                    new Vector2D(tower.DirectionEast, tower.DirectionNorth),
                    tower.HalfSide + 0.2, tower.HalfSide + 0.2,
                    tower.BaseY - 0.5, tower.TopY);
            }
        }
    }

    // ---------------------------------------------------------- bridge arch

    /// <summary>
    /// Conservative hulls for the steel arch bridge (spec 0010 R07 follow-up):
    /// one box per deck piece, one per rib segment on the same arch curve as
    /// <c>LandmarkKit.ArchBridge</c>, the bridgehead towers and the abutments.
    /// The space between the two ribs stays open.
    /// </summary>
    private static void ArchBridge(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Obb obb)
    {
        Vector2D u = obb.U, v = obb.V;
        double halfLength = obb.Length * 0.5;
        double halfWidth = obb.Width * 0.5;
        double westSign = u.X >= 0.0 ? -1.0 : 1.0;
        Vector2D westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2D eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2D dir = Normalize(eastEnd - westEnd);
        Vector2D across = new(-dir.Y, dir.X);
        double along = obb.Length;
        const double roadLift = 0.55;
        const double deckDepth = 1.25;
        double deckWest = ground.HeightAt(westEnd.X, westEnd.Y) + roadLift;
        double deckEast = ground.HeightAt(eastEnd.X, eastEnd.Y) + roadLift;

        double raise = 0.0;
        for (int i = 0; i <= 8; i++)
        {
            double t = i / 8.0;
            Vector2D point = Lerp(westEnd, eastEnd, t);
            raise = System.Math.Max(raise, ground.HeightAt(point.X, point.Y) + 1.0
                - (deckWest + (deckEast - deckWest) * t));
        }

        raise = System.Math.Max(raise, 0.0);
        double DeckAt(double t) => deckWest + (deckEast - deckWest) * t
            + raise * DeterministicMath.Sin(DeterministicMath.Pi * t);
        Vector2D PointAt(double s) => westEnd + dir * s;

        const int deckSteps = 12;
        for (int i = 0; i < deckSteps; i++)
        {
            double t0 = (double)i / deckSteps, t1 = (double)(i + 1) / deckSteps;
            Vector2D p0 = Lerp(westEnd, eastEnd, t0), p1 = Lerp(westEnd, eastEnd, t1);
            double y0 = DeckAt(t0), y1 = DeckAt(t1);
            double top = System.Math.Max(y0, y1);
            AddBox(boxes, (p0 + p1) * 0.5, dir, Distance(p0, p1) * 0.5 + 0.2,
                halfWidth, top - 1.5, top);
        }

        bool through = landmark.Style != "deck";
        int spans = System.Math.Max(landmark.Spans, 1);
        double ribInset = System.Math.Max(halfWidth - 0.55, halfWidth * 0.5);
        double ribHalf = 1.0;
        int totalSteps = System.Math.Clamp(spans * 4, 8, 12);
        double valleyFloor = double.MaxValue;
        for (int i = 0; i <= 20; i++)
        {
            Vector2D point = PointAt(along * i / 20.0);
            valleyFloor = System.Math.Min(valleyFloor, ground.HeightAt(point.X, point.Y));
        }

        double springY = System.Math.Max(DeckAt(0.5) - landmark.HeightMeters,
            valleyFloor - 2.0);

        double ArchY(int span, double at)
        {
            double inset = !through && spans == 1 ? 0.32 : 0.0;
            double s0 = (span + inset) / spans;
            double s1 = (span + 1.0 - inset) / spans;
            double s = s0 + (s1 - s0) * at;
            if (through)
            {
                return DeckAt(s) + landmark.HeightMeters
                    * DeterministicMath.Sin(DeterministicMath.Pi * at);
            }

            double crown = DeckAt((s0 + s1) * 0.5) - deckDepth - 0.2;
            double spring = System.Math.Min(springY, crown - 2.0);
            return spring + (crown - spring)
                * DeterministicMath.Sin(DeterministicMath.Pi * at);
        }

        for (int span = 0; span < spans; span++)
        {
            int count = System.Math.Max(1,
                totalSteps / spans + (span < totalSteps % spans ? 1 : 0));
            double inset = !through && spans == 1 ? 0.32 : 0.0;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2D offset = across * (side * ribInset);
                double previousY = ArchY(span, 0.0);
                Vector2D previous = PointAt((span + inset) / (double)spans * along) + offset;
                for (int k = 1; k <= count; k++)
                {
                    double at = (double)k / count;
                    double s = (span + inset + (1.0 - 2.0 * inset) * at) / spans;
                    Vector2D point = PointAt(s * along) + offset;
                    double y = ArchY(span, at);
                    AddBox(boxes, (previous + point) * 0.5, dir,
                        Distance(previous, point) * 0.5 + 0.8, ribHalf + 0.35,
                        System.Math.Min(previousY, y) - 0.9,
                        System.Math.Max(previousY, y) + 0.9);
                    previous = point;
                    previousY = y;
                }
            }
        }

        if (landmark.TowerMeters is double towerMeters)
        {
            double side = System.Math.Clamp(8.0 + halfWidth * 0.4, 8.0, 16.0);
            for (int end = 0; end <= 1; end++)
            {
                Vector2D endPoint = end == 0 ? westEnd : eastEnd;
                double deckY = end == 0 ? DeckAt(0.0) : DeckAt(1.0);
                for (int towerSide = -1; towerSide <= 1; towerSide += 2)
                {
                    Vector2D centre = endPoint
                        + across * (towerSide * (halfWidth + side * 0.5))
                        + dir * ((end == 0 ? 1.0 : -1.0) * side * 0.5);
                    double localGround = ground.HeightAt(centre.X, centre.Y);
                    AddBox(boxes, centre, dir, side * 0.5 + 0.2, side * 0.5 + 0.2,
                        localGround - 1.0, deckY + towerMeters + 0.5);
                }
            }
        }

        for (int end = 0; end <= 1; end++)
        {
            Vector2D at = end == 0 ? westEnd : eastEnd;
            double localGround = ground.HeightAt(at.X, at.Y);
            double deckY = end == 0 ? DeckAt(0.0) : DeckAt(1.0);
            AddBox(boxes, at, dir, 2.6, halfWidth + 0.7, localGround - 2.0,
                deckY + 0.5);
        }
    }

    // ---------------------------------------------------------- bridge bascule

    private static void Bascule(List<ObstacleBox> boxes, double height, string style,
        IGroundSurface ground, Obb obb)
    {
        Vector2D u = obb.U, v = obb.V;
        double halfLength = obb.Length * 0.5;
        double halfWidth = obb.Width * 0.5;
        double westSign = u.X >= 0.0 ? -1.0 : 1.0;
        Vector2D westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2D eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2D dir = Normalize(eastEnd - westEnd);
        Vector2D across = new(-dir.Y, dir.X);
        const double roadLift = 0.55;
        double deckWest = ground.HeightAt(westEnd.X, westEnd.Y) + roadLift;
        double deckEast = ground.HeightAt(eastEnd.X, eastEnd.Y) + roadLift;

        double raise = 0.0;
        for (int i = 0; i <= 8; i++)
        {
            double t = i / 8.0;
            Vector2D point = Lerp(westEnd, eastEnd, t);
            raise = System.Math.Max(raise, ground.HeightAt(point.X, point.Y) + 1.0
                - (deckWest + (deckEast - deckWest) * t));
        }

        raise = System.Math.Max(raise, 0.0);
        double DeckAt(double t) => deckWest + (deckEast - deckWest) * t
            + raise * DeterministicMath.Sin(DeterministicMath.Pi * t);

        double along = obb.Length;
        int steps = System.Math.Clamp((int)(along / 4.0), 8, 40);
        for (int i = 0; i < steps; i++)
        {
            double t0 = (double)i / steps, t1 = (double)(i + 1) / steps;
            Vector2D p0 = Lerp(westEnd, eastEnd, t0), p1 = Lerp(westEnd, eastEnd, t1);
            double y0 = DeckAt(t0), y1 = DeckAt(t1);
            double top = System.Math.Max(y0, y1);
            double segment = Distance(p0, p1);
            AddBox(boxes, (p0 + p1) * 0.5, dir, segment * 0.5, halfWidth,
                top - 1.5, top);
        }

        // Raised counterweight frame at the west bank (two side frames plus the
        // counterweights): one conservative box over the open-frame footprint.
        // A `tower_bridge` landmark keeps the machinery inside its towers.
        if (style != "tower_bridge")
        {
            double frameRise = System.Math.Clamp(height + 3.0, 6.0, 8.0);
            double toeAt = along * 0.55;
            double frameTop = 0.0;
            for (int i = 0; i <= 8; i++)
            {
                double s = 1.5 + (toeAt - 1.5) * i / 8.0;
                frameTop = System.Math.Max(frameTop, DeckAt(s / System.Math.Max(along, 0.01)));
            }

            Vector2D frameCentre = westEnd + dir * ((1.5 + toeAt) * 0.5);
            AddBox(boxes, frameCentre, dir, (toeAt - 1.5) * 0.5, halfWidth + 2.6,
                frameTop - 2.6, frameTop + frameRise + 0.5);

            // Operator cabin beside the frame.
            Vector2D cabin = westEnd + dir * (along * 0.10) + across * (halfWidth + 3.0);
            double cabinGround = ground.HeightAt(cabin.X, cabin.Y);
            double deck = DeckAt(0.10);
            double cabinTop = System.Math.Max(cabinGround, deckWest) + 3.2;
            AddBox(boxes, cabin, dir, 2.2, 1.9,
                System.Math.Min(cabinGround - ElementFooting, deck - 1.0), cabinTop + 1.1);
        }

        if (style == "tower_bridge")
        {
            double apex = System.Math.Max(height, 24.0);
            double towerSide = System.Math.Clamp(halfWidth * 1.15, 9.0, 18.0);
            double separation = System.Math.Min(30.0, along * 0.22);
            double walkY = ground.HeightAt(obb.Centre.X, obb.Centre.Y) + apex * 0.86;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2D centre = obb.Centre + dir * (side * separation);
                double localGround = ground.HeightAt(centre.X, centre.Y);
                AddBox(boxes, centre, dir, towerSide * 0.5, towerSide * 0.5,
                    localGround - ElementFooting, localGround + apex);
            }

            Vector2D walkCentre = obb.Centre;
            AddBox(boxes, walkCentre, dir, separation, halfWidth,
                walkY - 1.0, walkY + 1.0);
        }

        // Masonry piers at both banks.
        for (int end = 0; end <= 1; end++)
        {
            Vector2D at = end == 0 ? westEnd : eastEnd;
            double localGround = ground.HeightAt(at.X, at.Y);
            double deckY = end == 0 ? DeckAt(0.0) : DeckAt(1.0);
            AddBox(boxes, at, dir, 2.6, halfWidth + 0.7, localGround - 2.0, deckY);
        }
    }

    // ----------------------------------------------------------------- helpers

    /// <summary>
    /// True when the tower at <paramref name="side"/> of the west front should be
    /// built: "both" keeps both, otherwise the world-north component of the
    /// lateral axis picks the south or north corner (spec 0010 R03).
    /// </summary>
    private static bool TowerOnSide(string want, Vector2D lateral, int side)
    {
        if (string.IsNullOrEmpty(want) || want == "both"
            || DeterministicMath.Abs(lateral.Y) < 1e-4)
        {
            return true;
        }

        int southSide = lateral.Y < 0.0 ? 1 : -1;
        return want == "south" ? side == southSide : side != southSide;
    }

    internal readonly struct Vector2D
    {
        public readonly double X;
        public readonly double Y;

        public Vector2D(double x, double y)
        {
            X = x;
            Y = y;
        }

        public static readonly Vector2D Zero = new(0.0, 0.0);

        public static Vector2D operator +(Vector2D a, Vector2D b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2D operator -(Vector2D a, Vector2D b) => new(a.X - b.X, a.Y - b.Y);
        public static Vector2D operator *(Vector2D a, double s) => new(a.X * s, a.Y * s);
        public static Vector2D operator /(Vector2D a, double s) => new(a.X / s, a.Y / s);
        public static bool operator ==(Vector2D a, Vector2D b) => a.X == b.X && a.Y == b.Y;
        public static bool operator !=(Vector2D a, Vector2D b) => !(a == b);
        public override bool Equals(object? obj) => obj is Vector2D other && this == other;
        public override int GetHashCode() => HashCode.Combine(X, Y);
    }

    internal readonly struct Obb
    {
        public readonly Vector2D Centre;
        public readonly Vector2D U;
        public readonly Vector2D V;
        public readonly double Length;
        public readonly double Width;

        public Obb(Vector2D centre, Vector2D u, Vector2D v, double length, double width)
        {
            Centre = centre;
            U = u;
            V = v;
            Length = length;
            Width = width;
        }
    }

    private static void AddBox(List<ObstacleBox> boxes, Vector2D centre, Vector2D u,
        double halfU, double halfV, double baseZ, double topZ,
        double? eaveZ = null, bool upperPart = false)
    {
        if (!(topZ > baseZ))
        {
            return;
        }

        double yaw = DeterministicMath.Atan2(u.Y, u.X);
        ObstacleBoxFlags flags = upperPart ? ObstacleBoxFlags.UpperPart : ObstacleBoxFlags.None;
        boxes.Add(new ObstacleBox(centre.X, centre.Y, yaw, halfU, halfV, baseZ, topZ,
            0UL, eaveZ ?? topZ, DestructionConfig.UnknownArchetypeIndex, flags));
    }

    /// <summary>
    /// Approximates a cone as a stack of boxes, each covering its slice of the
    /// cone without gaps: the shaft box plus this covers a spire to its apex.
    /// </summary>
    private static void AddSpire(List<ObstacleBox> boxes, Vector2D centre, Vector2D u,
        double radius, double baseZ, double apexZ, int segments = 4)
    {
        if (!(apexZ > baseZ) || radius <= 0.0)
        {
            return;
        }

        double step = (apexZ - baseZ) / segments;
        for (int i = 0; i < segments; i++)
        {
            double z0 = baseZ + step * i;
            double z1 = i == segments - 1 ? apexZ : z0 + step;
            double r = System.Math.Max(radius * (1.0 - (double)i / segments), 0.15);
            AddBox(boxes, centre, u, r, r, z0, z1, z0, upperPart: true);
        }
    }

    private static Vector2D[] BoxRing(Vector2D centre, Vector2D u, Vector2D v, double halfU,
        double halfV) => new[]
    {
        centre - u * halfU - v * halfV,
        centre + u * halfU - v * halfV,
        centre + u * halfU + v * halfV,
        centre - u * halfU + v * halfV,
    };

    private static Vector2D[] Circle(Vector2D centre, double radius, int sides)
    {
        sides = System.Math.Max(sides, 4);
        var ring = new Vector2D[sides];
        for (int i = 0; i < sides; i++)
        {
            double angle = DeterministicMath.TwoPi * i / sides;
            ring[i] = centre + new Vector2D(DeterministicMath.Cos(angle),
                DeterministicMath.Sin(angle)) * radius;
        }

        return ring;
    }

    private static (double Min, double Max) FootprintGround(Vector2D[] ring,
        IGroundSurface ground)
    {
        double min = double.MaxValue, max = double.MinValue;
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2D a = ring[i], c = ring[(i + 1) % ring.Length];
            int steps = System.Math.Max(1, (int)System.Math.Ceiling(Distance(a, c) / 10.0));
            for (int k = 0; k < steps; k++)
            {
                Vector2D point = Lerp(a, c, (double)k / steps);
                double height = ground.HeightAt(point.X, point.Y);
                min = System.Math.Min(min, height);
                max = System.Math.Max(max, height);
            }
        }

        return (min, max);
    }

    private static (double Min, double Max) SampleGround(Vector2D[] points, Vector2D centre,
        IGroundSurface ground)
    {
        double min = ground.HeightAt(centre.X, centre.Y), max = min;
        for (int i = 0; i < points.Length; i++)
        {
            double height = ground.HeightAt(points[i].X, points[i].Y);
            min = System.Math.Min(min, height);
            max = System.Math.Max(max, height);
        }

        return (min, max);
    }

    private static Vector2D Normalize(Vector2D value)
    {
        double lengthSquared = value.X * value.X + value.Y * value.Y;
        return lengthSquared < 1e-10
            ? Vector2D.Zero
            : new Vector2D(value.X / DeterministicMath.Sqrt(lengthSquared),
                value.Y / DeterministicMath.Sqrt(lengthSquared));
    }

    private static double Cross(Vector2D a, Vector2D b) => a.X * b.Y - a.Y * b.X;

    private static double Dot(Vector2D a, Vector2D b) => a.X * b.X + a.Y * b.Y;

    private static double Distance(Vector2D a, Vector2D b)
    {
        double dx = b.X - a.X, dy = b.Y - a.Y;
        return DeterministicMath.Sqrt(dx * dx + dy * dy);
    }

    private static Vector2D Lerp(Vector2D a, Vector2D b, double t) =>
        new(a.X + (b.X - a.X) * t, a.Y + (b.Y - a.Y) * t);

    private static Vector2D PolygonCentroid(Vector2D[] ring)
    {
        double area = 0.0, cx = 0.0, cy = 0.0;
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2D a = ring[i], b = ring[(i + 1) % ring.Length];
            double cross = a.X * b.Y - b.X * a.Y;
            area += cross;
            cx += (a.X + b.X) * cross;
            cy += (a.Y + b.Y) * cross;
        }

        if (System.Math.Abs(area) < 1e-6)
        {
            var sum = Vector2D.Zero;
            for (int i = 0; i < ring.Length; i++)
            {
                sum += ring[i];
            }

            return sum / System.Math.Max(ring.Length, 1);
        }

        double scale = 1.0 / (3.0 * area);
        return new Vector2D(cx * scale, cy * scale);
    }

    private static Obb FitObb(Vector2D[] ring)
    {
        var bestCentre = Vector2D.Zero;
        for (int i = 0; i < ring.Length; i++)
        {
            bestCentre += ring[i];
        }

        bestCentre /= System.Math.Max(ring.Length, 1);
        var bestU = new Vector2D(1.0, 0.0);
        var bestV = new Vector2D(0.0, 1.0);
        double bestLength = 0.0, bestWidth = 0.0, bestArea = double.MaxValue;
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2D edge = ring[(i + 1) % ring.Length] - ring[i];
            Vector2D u = Normalize(edge);
            if (u == Vector2D.Zero)
            {
                continue;
            }

            var v = new Vector2D(-u.Y, u.X);
            double minU = double.MaxValue, maxU = double.MinValue;
            double minV = double.MaxValue, maxV = double.MinValue;
            for (int k = 0; k < ring.Length; k++)
            {
                double du = Dot(ring[k], u), dv = Dot(ring[k], v);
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
            bestU = u;
            bestV = v;
            bestLength = length;
            bestWidth = width;
            bestCentre = u * ((minU + maxU) * 0.5) + v * ((minV + maxV) * 0.5);
        }

        if (bestWidth > bestLength)
        {
            (bestU, bestV) = (bestV, bestU);
            (bestLength, bestWidth) = (bestWidth, bestLength);
        }

        return new Obb(bestCentre, bestU, bestV, bestLength, bestWidth);
    }
}
