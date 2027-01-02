using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public static partial class LandmarkKit
{
    // --------------------------------------------------------------------- pen

    /// <summary>
    /// U-boat pen / concrete shelter (spec 0010 R08 follow-up). Modern OSM maps
    /// the closed pen footprint without a height, so the generic record is a 5 m
    /// slab; this recipe builds the real mass: a flat-roofed concrete block to
    /// <c>height</c> (Keroman K3 ≈ 20 m, the Atlantic bases 18–19 m), a thicker
    /// stepped roof band <c>roof_m</c> above the wall top (default 0.2 × height,
    /// the burster layers) and <c>bays</c> dark openings evenly spaced on the
    /// water side. <c>water_deg</c> names that side; without it the recipe picks
    /// the footprint edge whose ground 60 m out is lowest (nearest water).
    /// </summary>
    public static NetMesh Pen(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(2048, parts);
        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float baseY = groundMin - ElementFooting;
        float total = Math.Max(height, 4.0f);
        float roof = Math.Clamp(parameters.RoofMeters ?? total * 0.2f, 1.0f,
            total - 1.0f);
        float wallTop = groundMax + total - roof;
        float apex = groundMax + total;
        float halfU = obb.Length * 0.5f, halfV = obb.Width * 0.5f;

        // The block: the real footprint near, the OBB at the far LOD so a
        // many-node shoreline footprint stays inside the far triangle budget.
        b.Begin("walls");
        IReadOnlyList<Vector2> walls = coarse
            ? BoxRing(centre, obb.U, obb.V, halfU, halfV)
            : ring;
        b.Body(walls, baseY, wallTop, wallTop + 0.5f, palette, cap: false);

        // Burster layers: near gets the wider lower band and the top slab; far
        // keeps the single thick roof mass.
        b.Begin("roof");
        float overhang = coarse ? 0.6f : 0.9f;
        if (coarse)
        {
            Vector2[] cap = BoxRing(centre, obb.U, obb.V, halfU + overhang * 0.6f,
                halfV + overhang * 0.6f);
            b.Body(cap, wallTop, apex, apex + 0.5f, palette, cap: true);
        }
        else
        {
            float bandTop = wallTop + roof * 0.55f;
            Vector2[] band = BoxRing(centre, obb.U, obb.V, halfU + overhang,
                halfV + overhang);
            b.Body(band, wallTop, bandTop, bandTop + 0.5f, palette, cap: false);
            Vector2[] cap = BoxRing(centre, obb.U, obb.V, halfU + overhang * 0.35f,
                halfV + overhang * 0.35f);
            b.Body(cap, bandTop, apex, apex + 0.5f, palette, cap: true);
        }

        // Openings. Pick the footprint edge whose outward normal best matches
        // `water_deg`, else the one whose ground 60 m out is lowest.
        int bays = Math.Max(parameters.Bays, 0);
        int side = -1;
        float best = float.MaxValue;
        Vector2 target = parameters.WaterDegrees is float bearing
            ? new Vector2(Mathf.Sin(Mathf.DegToRad(bearing)),
                Mathf.Cos(Mathf.DegToRad(bearing)))
            : Vector2.Zero;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 a = ring[i], c = ring[(i + 1) % ring.Count];
            float length = a.DistanceTo(c);
            if (length < 2.0f)
            {
                continue;
            }

            Vector2 direction = Normalize(c - a);
            Vector2 outward = new(direction.Y, -direction.X);
            float score;
            if (parameters.WaterDegrees is not null)
            {
                // Higher dot = closer to the requested bearing.
                score = -Dot(outward, target);
            }
            else
            {
                Vector2 midpoint = (a + c) * 0.5f;
                score = ground(midpoint.X + outward.X * 60.0f,
                    midpoint.Y + outward.Y * 60.0f);
            }

            if (score < best)
            {
                best = score;
                side = i;
            }
        }

        if (side >= 0 && bays > 0)
        {
            Vector2 a = ring[side], c = ring[(side + 1) % ring.Count];
            float length = a.DistanceTo(c);
            Vector2 direction = Normalize(c - a);
            Vector2 outward = new(direction.Y, -direction.X);
            // One dark quad per bay, separated by concrete piers; the row sits
            // just proud of the wall, which reads as the pen mouths from the air.
            float margin = Math.Min(3.0f, length * 0.06f);
            float usable = Math.Max(length - margin * 2.0f, 1.0f);
            float pitch = usable / bays;
            float width = Math.Min(pitch * 0.62f, 14.0f);
            float bottom = groundMin + 1.5f;
            float top = Math.Max(bottom + 2.0f, wallTop - 1.5f);
            Color opening = new(10f / 15f, palette.G, 0.0f, palette.A);
            b.Begin("bays");
            for (int bay = 0; bay < bays; bay++)
            {
                float along = margin + pitch * (bay + 0.5f);
                Vector2 p = a + direction * (along - width * 0.5f)
                    + outward * 0.08f;
                Vector2 q = a + direction * (along + width * 0.5f)
                    + outward * 0.08f;
                b.Quad(P(p, bottom), P(q, bottom), P(q, top), P(p, top),
                    new Vector2(along - width * 0.5f, bottom),
                    new Vector2(along + width * 0.5f, bottom),
                    new Vector2(along + width * 0.5f, top),
                    new Vector2(along - width * 0.5f, top),
                    wallTop + 0.5f, opening);
            }
        }

        return b.Mesh;
    }

    // ------------------------------------------------------------------- tower

    /// <summary>
    /// Lattice-tower recipe (spec 0010 R03, the 1944 Eiffel Tower), scaled by
    /// <c>height / 330</c> so it is reusable. <paramref name="height"/> is the
    /// total apex above the footprint's highest ground, including the antenna
    /// mast: the structure top is 300 m at a 330 m apex (90.9 %) and the mast
    /// closes the rest. Real plan: 125 m across the leg outer corners at the
    /// ground, the first platform at 57 m (≈70 m side), the second at 116 m
    /// (≈40 m), the legs merging into one shaft just above it, the third at
    /// 276 m (≈17 m) and the structure top at 300 m. Each leg is a tapered
    /// square member (~15 m at the base, ~8 m at the second platform) following
    /// an exponential plan curve in six or more segments, with a thin decorative
    /// arch on each face below the first platform. Shaft, lantern and mast close
    /// the silhouette. It is deliberately not a lattice: no cross-bracing.
    /// Far LOD cuts the legs to three segments, leaves the arches out and keeps
    /// only the platforms and lantern.
    /// </summary>
    public static NetMesh Tower(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(4096, parts);
        Obb obb = FitObb(ring);
        Vector2 centre = PolygonCentroid(ring);
        (float groundMin, float groundMax) = FootprintGround(ring, ground);
        float total = Math.Max(height, 30.0f);
        float scale = total / 330.0f;
        float structure = total * (300.0f / 330.0f);
        float mastTop = total;

        float baseHalf = 62.5f * scale;             // 125 m between outer corners
        float level1 = 57.0f * scale;               // first platform
        float level2 = 116.0f * scale;              // second platform (legs merge)
        float level3 = 276.0f * scale;              // third platform
        float platform1Half = 35.0f * scale;        // ≈70 m side
        float platform2Half = 20.0f * scale;        // ≈40 m side
        float platform3Half = 8.5f * scale;         // ≈17 m side
        float legBaseWidth = 15.0f * scale;
        float legTopWidth = 8.0f * scale;
        // Exponential plan curve through (0, 62.5) and (116, 20): the real tower
        // narrows continuously, not in straight-sided stages.
        float curveK = Mathf.Log(platform2Half / baseHalf) / level2;
        float Corner(float y) => baseHalf * Mathf.Exp(curveK * Mathf.Min(y, level2));
        float LegWidth(float y) => Mathf.Lerp(legBaseWidth, legTopWidth,
            Math.Clamp(y / level2, 0.0f, 1.0f));
        Vector2 LegCentre(int su, int sv, float y)
        {
            float half = LegWidth(y) * 0.5f;
            float at = Corner(y) - half;
            return centre + obb.U * (su * at) + obb.V * (sv * at);
        }

        // Legs: a tapered square section per stage, its outer corner on the curve.
        b.Begin("legs");
        int legStages = coarse ? 3 : 6;
        for (int su = -1; su <= 1; su += 2)
        {
            for (int sv = -1; sv <= 1; sv += 2)
            {
                for (int stage = 0; stage < legStages; stage++)
                {
                    float y0 = level2 * stage / legStages;
                    float y1 = level2 * (stage + 1) / legStages;
                    b.TaperedBox(LegCentre(su, sv, y0), obb.U, obb.V,
                        LegWidth(y0) * 0.5f, groundMax + y0,
                        LegCentre(su, sv, y1), LegWidth(y1) * 0.5f,
                        groundMax + y1, palette);
                }
            }
        }

        // The large open arch on each face below the first platform: a thin
        // curved prism springing from the leg inner faces to an apex just under
        // the first platform. One per side is enough to read as the Eiffel arch;
        // the space itself stays open to the sky.
        if (!coarse)
        {
            b.Begin("arches");
            float ySpring = 8.0f * scale;
            float span = Corner(ySpring) - LegWidth(ySpring) * 0.5f;
            float faceOffset = Math.Max(platform1Half - 1.0f * scale,
                platform1Half * 0.5f);
            float yApex = level1 - 4.0f * scale;
            for (int face = 0; face < 4; face++)
            {
                Vector2 normal = face < 2 ? obb.U : obb.V;
                if ((face & 1) != 0)
                {
                    normal = -normal;
                }

                b.ArchBand(centre + normal * faceOffset, new Vector2(-normal.Y, normal.X),
                    normal, span, 1.2f * scale, groundMax + ySpring,
                    groundMax + yApex, 2.5f * scale, 8, palette);
            }
        }

        // Platforms at the first, second and third floors: a slab spanning the
        // legs, with a low parapet (near LOD) that reads as the gallery.
        b.Begin("platforms");
        float[] platformHeights = { level1, level2, level3 };
        float[] platformHalves = { platform1Half, platform2Half, platform3Half };
        for (int index = 0; index < platformHeights.Length; index++)
        {
            float y = platformHeights[index];
            float half = platformHalves[index];
            Vector2[] slab = BoxRing(centre, obb.U, obb.V, half, half);
            b.Body(slab, groundMax + y - 1.2f, groundMax + y + 0.4f,
                groundMax + y + 0.5f, palette, cap: false);
            b.Cap(slab, groundMax + y + 0.4f, groundMax + y + 0.5f, palette);
            if (!coarse)
            {
                Vector2[] rail = BoxRing(centre, obb.U, obb.V,
                    half * 0.94f, half * 0.94f);
                for (int i = 0; i < rail.Length; i++)
                {
                    b.Wall(rail[i], rail[(i + 1) % rail.Length],
                        groundMax + y + 0.4f, groundMax + y + 1.6f,
                        0.0f, groundMax + y + 1.7f, palette);
                }
            }
        }

        // Square shaft from just above the second platform to the third: four
        // tapered stages so the continuous narrowing carries on past the merge.
        b.Begin("shaft");
        int shaftStages = coarse ? 2 : 5;
        for (int stage = 0; stage < shaftStages; stage++)
        {
            float y0 = level2 + (level3 - level2) * stage / shaftStages;
            float y1 = level2 + (level3 - level2) * (stage + 1) / shaftStages;
            float half0 = Mathf.Lerp(platform2Half, platform3Half,
                (y0 - level2) / Math.Max(level3 - level2, 0.01f));
            float half1 = Mathf.Lerp(platform2Half, platform3Half,
                (y1 - level2) / Math.Max(level3 - level2, 0.01f));
            b.TaperedBox(centre, obb.U, obb.V, half0, groundMax + y0,
                centre, half1, groundMax + y1, palette);
        }

        // Thin lantern above the third platform to the structure top, then the
        // antenna mast to the apex.
        b.Begin("lantern");
        float lanternHalf = Math.Max(platform3Half * 0.42f, 1.2f * scale);
        b.TaperedBox(centre, obb.U, obb.V, platform3Half, groundMax + level3,
            centre, lanternHalf, groundMax + structure - 4.0f * scale, palette);
        b.Frustum(centre, lanternHalf * Mathf.Sqrt(2.0f), lanternHalf * 0.7f,
            coarse ? 4 : 8, groundMax + structure - 4.0f * scale,
            groundMax + structure, palette, cap: true);
        b.Begin("mast");
        b.Frustum(centre, Math.Max(lanternHalf * 0.55f, 0.7f), 0.35f, 8,
            groundMax + structure, groundMax + mastTop, palette, cap: true);
        if (!coarse)
        {
            // Three short crossbars make the antenna read at 300 m.
            for (int i = 0; i < 3; i++)
            {
                float y = structure + (mastTop - structure) * (0.30f + i * 0.22f);
                float half = Math.Max(lanternHalf * 0.9f, 1.5f) * (1.0f - i * 0.22f);
                b.Beam(centre - obb.V * half, centre + obb.V * half, groundMax + y,
                    groundMax + y, 0.3f, 0.3f, palette);
            }
        }

        return b.Mesh;
    }

    // ------------------------------------------------------------------- works

    /// <summary>
    /// Industrial works (spec 0009 step 13c, reviewed): a grid of separate plots
    /// on the footprint's OBB. Each plot holds one rolling-mill shed, store,
    /// powerhouse or coke battery; a two-by-two block of empty plots is the
    /// steelworks yard with blast furnaces, gas holders and chimneys. Plots stay
    /// within 220 × 60 m with 25–40 m yards between them, and the layout is
    /// hashed from the landmark key, so it is identical on every run.
    /// </summary>
    public static NetMesh Works(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts)
    {
        var b = new Builder(32768, parts);
        Obb obb = FitObb(ring);
        bool steelworks = style == "steelworks";
        bool powerStation = style == "power_station";
        float nominalHeight = Math.Max(height, 8.0f);

        // 1600 × 1000 m SMN site: six columns by nine rows. A 253.3 × 94.4 m
        // pitch and 214–220 × 55–60 m buildings leave 33–40 m yards each way.
        const float marginU = 40.0f, marginV = 75.0f;
        int cols = Math.Clamp((int)Mathf.Round((obb.Length - 2.0f * marginU) / 253.0f),
            2, 8);
        int rows = Math.Clamp((int)Mathf.Round((obb.Width - 2.0f * marginV) / 95.0f),
            2, 10);
        float pitchU = (obb.Length - 2.0f * marginU) / cols;
        float pitchV = (obb.Width - 2.0f * marginV) / rows;
        float halfUsableU = obb.Length * 0.5f - marginU;
        float halfUsableV = obb.Width * 0.5f - marginV;

        // Two-by-two empty block on the canal (low-U) side: the open yard that
        // keeps every tall element clear of the sheds. Putting it at the near
        // edge also keeps the furnaces and chimneys in front of the grid from
        // the standard side review pose, not buried behind two rows of halls.
        // The coke battery and power house take the plots just beyond it.
        int yardC = 0;
        int yardR = Math.Clamp(rows / 2 - 1, 0, Math.Max(rows - 2, 0));
        int cokeC = Math.Min(yardC + 2, cols - 1);
        int cokeR = Math.Clamp(yardR + 1, 0, rows - 1);
        int powerC = Math.Min(yardC + 2, cols - 1);
        int powerR = yardR;

        Vector2 PlotCentre(int c, int r) => obb.Centre
            + obb.U * (-halfUsableU + pitchU * (c + 0.5f))
            + obb.V * (-halfUsableV + pitchV * (r + 0.5f));

        Color brick = new(3f / 15f, palette.G, 0.0f, palette.A);
        Color brickWindows = new(3f / 15f, palette.G, palette.B, palette.A);
        Color brickPilaster = new(3f / 15f, palette.G, 7f / 15f, palette.A);
        Color roof = new(3f / 15f, palette.G, 0.0f, palette.A);
        Color roofDark = new(3f / 15f, 6f / 15f, 0.0f, palette.A);
        Color steel = new(10f / 15f, palette.G, 0.0f, palette.A);
        Color platform = new(6f / 15f, palette.G, 0.0f, palette.A);
        Color glazing = new(10f / 15f, palette.G, 0.0f, palette.A);

        if (TryBuildSpecializedIndustrialWorks(b, obb, nominalHeight, style, parameters, palette,
                coarse, ground, brick, brickWindows, brickPilaster, roof, roofDark, steel, platform, glazing))
        {
            return b.Mesh;
        }

        if (powerStation)
        {
            // One great brick hall on the OBB (Battersea, spec 0010 R04). The
            // seeded plot grid is for multi-building works sites; a power
            // station is a single turbine hall with the stacks at its corners.
            b.Begin("hall");
            float halfL = obb.Length * 0.5f, halfW = obb.Width * 0.5f;
            Vector2[] hall = BoxRing(obb.Centre, obb.U, obb.V, halfL, halfW);
            (float hallMin, float hallMax) = SampleGround(hall, obb.Centre, ground);
            float baseY = hallMin - ElementFooting;
            float eave = hallMax + nominalHeight;
            float bodyTop = eave + 0.5f;
            if (coarse)
            {
                b.Body(hall, baseY, eave, bodyTop, brick, cap: false);
            }
            else
            {
                IndustrialShell(b, obb.Centre, obb.U, obb.V, halfL, halfW,
                    baseY, eave, brickWindows, brick, brickPilaster);
            }

            b.Cap(hall, eave, eave - 0.1f, roof);

            if (parameters.ChimneyMeters is float chimneyMeters)
            {
                b.Begin("chimneys");
                int count = Math.Clamp(parameters.Chimneys, 1, 4);
                (float sx, float sy)[] spots =
                {
                    (-0.32f, -0.22f), (0.32f, 0.22f),
                    (0.32f, -0.22f), (-0.32f, 0.22f),
                };
                for (int i = 0; i < count; i++)
                {
                    Vector2 centre = obb.Centre
                        + obb.U * (spots[i].sx * obb.Length)
                        + obb.V * (spots[i].sy * obb.Width);
                    float localGround = ground(centre.X, centre.Y);
                    StackChimney(b, centre, localGround,
                        localGround + Math.Max(chimneyMeters, nominalHeight + 5.0f),
                        coarse, brick, glazing);
                }
            }

            return b.Mesh;
        }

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
                Vector2 centre = PlotCentre(c, r);
                var rng = new SiteRng(parameters.Key
                    ^ ((ulong)(uint)c * 0x9E3779B97F4A7C15UL)
                    ^ ((ulong)(uint)r * 0xD1B54A32D192ED03UL)
                    ^ 0xA5A5A5A5A5A5A5A5UL);
                float gapU = 33.5f + rng.Float() * 5.5f;
                float gapV = 35.0f + rng.Float() * 4.5f;
                float length = Math.Min(220.0f, Math.Max(20.0f, pitchU - gapU));
                float width = Math.Min(60.0f, Math.Max(10.0f, pitchV - gapV));
                Vector2 across = obb.V * (rng.Next() % 2 == 0 ? 1.0f : -1.0f);

                if (isCoke)
                {
                    BuildCokeBattery(b, centre, obb.U, across, coarse, ground,
                        brick, brickWindows, brickPilaster, roof, glazing);
                    continue;
                }

                if (isPower)
                {
                    float powerHeight = steelworks
                        ? 20.0f
                        : Math.Clamp(nominalHeight, 8.0f, 24.0f);
                    BuildPowerHouse(b, centre, obb.U, across, coarse, ground,
                        powerHeight, brick, brickWindows, brickPilaster, roof);
                    continue;
                }

                float roll = rng.Float();
                bool sawtooth = roll < 0.30f;
                bool store = roll >= 0.55f;
                float eaveHeight;
                if (steelworks)
                {
                    eaveHeight = store
                        ? 8.0f + rng.Float() * 2.0f
                        : sawtooth
                            ? 16.0f + rng.Float() * 4.0f
                            : 14.0f + rng.Float() * 4.0f;
                }
                else
                {
                    eaveHeight = nominalHeight;
                }

                float halfLength = length * 0.5f, halfWidth = width * 0.5f;
                Vector2[] plot = BoxRing(centre, obb.U, across, halfLength, halfWidth);
                (float gMin, float gMax) = SampleGround(plot, centre, ground);
                float baseY = gMin - ElementFooting;
                float eave = gMax + eaveHeight;
                float bodyTop = eave + 0.5f;
                string part = store ? "stores" : "sheds";
                Color plotRoof = (rng.Next() & 3UL) == 0UL ? roofDark : roof;
                b.Begin(part);

                if (coarse)
                {
                    b.Body(plot, baseY, eave, bodyTop, brick, cap: false);
                    b.Cap(plot, eave, eave - 0.1f, plotRoof);
                    continue;
                }

                IndustrialShell(b, centre, obb.U, across, halfLength, halfWidth,
                    baseY, eave, brickWindows, brick, brickPilaster);
                b.Begin("roofs");
                float rise = Math.Clamp(width * (store ? 0.045f : 0.07f), 2.0f, 5.0f);
                if (sawtooth)
                {
                    int teeth = Math.Clamp((int)(width / 10.0f), 4, 8);
                    Sawtooth(b, centre, obb.U, across, halfLength, halfWidth, eave,
                        rise, teeth, plotRoof, glazing);
                }
                else
                {
                    b.HippedRoof(centre, obb.U, across, halfLength, halfWidth, eave,
                        rise, plotRoof, hip: false);
                }
            }
        }

        if (!steelworks)
        {
            // A non-steelworks works (Battersea Power Station, spec 0010 R04):
            // `chimney_m` asks for the tall brick stacks the steelworks layout
            // hard-codes, so a power station reads without a special recipe.
            if (parameters.ChimneyMeters is float chimneyMeters)
            {
                b.Begin("chimneys");
                int count = Math.Clamp(parameters.Chimneys, 1, 4);
                (float sx, float sy)[] spots =
                {
                    (-0.32f, -0.22f), (0.32f, 0.22f),
                    (0.32f, -0.22f), (-0.32f, 0.22f),
                };
                for (int i = 0; i < count; i++)
                {
                    Vector2 centre = obb.Centre
                        + obb.U * (spots[i].sx * obb.Length)
                        + obb.V * (spots[i].sy * obb.Width);
                    float localGround = ground(centre.X, centre.Y);
                    StackChimney(b, centre, localGround,
                        localGround + Math.Max(chimneyMeters, nominalHeight + 5.0f),
                        coarse, brick, glazing);
                }
            }

            return b.Mesh;
        }

        if (cols < 2 || rows < 2)
        {
            return b.Mesh;
        }

        // The open yard: vertical elements stand in the middle of the empty
        // two-by-two block, so they dominate the skyline without touching a shed.
        Vector2 yard = PlotCentre(yardC, yardR) + obb.U * (pitchU * 0.5f)
            + obb.V * (pitchV * 0.5f);
        float yardHalfU = pitchU, yardHalfV = pitchV;
        var yardRng = new SiteRng(parameters.Key ^ 0x51ED270B3B0F9A47UL);

        int furnaceCount = 2 + (int)(yardRng.Next() % 2);
        b.Begin("furnaces");
        for (int i = 0; i < furnaceCount; i++)
        {
            float at = (i - (furnaceCount - 1) * 0.5f)
                * (furnaceCount == 3 ? 0.40f : 0.30f) * yardHalfU;
            Vector2 centre = yard + obb.U * at - obb.V * (yardHalfV * 0.10f);
            float furnaceHeight = 35.0f + yardRng.Float() * 4.0f;
            BlastFurnace(b, centre, -obb.V,
                Math.Clamp(6.0f + yardRng.Float(), 6.0f, 7.0f),
                furnaceHeight, coarse, steel, platform, glazing, ground);
            CowperStoveTriplet(b, centre, obb.U, obb.V, coarse, ground, steel, platform);
        }

        int holderCount = 1 + (int)(yardRng.Next() % 2);
        b.Begin("gasometers");
        for (int i = 0; i < holderCount; i++)
        {
            float at = (holderCount == 2 ? (i == 0 ? -0.72f : 0.72f) : 0.72f)
                * yardHalfU;
            Vector2 centre = yard + obb.U * at + obb.V * (yardHalfV * 0.45f);
            float radius = 15.0f + yardRng.Float() * 4.0f;
            GasHolder(b, centre, radius, 30.0f, coarse, platform, steel, ground);
        }

        // Exactly two tall brick chimneys for the steelworks (spec 0009 13c).
        b.Begin("chimneys");
        for (int i = 0; i < 2; i++)
        {
            float at = (i == 0 ? -0.55f : 0.55f) * yardHalfU;
            Vector2 centre = yard + obb.U * at - obb.V * (yardHalfV * 0.55f);
            float localGround = ground(centre.X, centre.Y);
            StackChimney(b, centre, localGround, localGround + 52.0f + i * 5.0f,
                coarse, brick, glazing);
        }

        return b.Mesh;
    }

    /// <summary>
    /// Brick shell of one works building: industrial windows on the lower half
    /// of short end walls, plain upper walls, and the style-7 pilaster rhythm
    /// every 8 m (drawn from the facade UV) on walls 120 m or longer.
    /// </summary>
    private static void IndustrialShell(Builder b, Vector2 centre, Vector2 u,
        Vector2 v, float halfU, float halfV, float baseY, float eave,
        Color windowWall, Color plainWall, Color pilasterWall)
    {
        float bodyTop = eave + 0.5f;
        float mid = baseY + (eave - baseY) * 0.5f;
        Vector2[] ring = BoxRing(centre, u, v, halfU, halfV);
        for (int i = 0; i < ring.Length; i++)
        {
            Vector2 a = ring[i], c = ring[(i + 1) % ring.Length];
            float length = a.DistanceTo(c);
            if (length < 1e-3f)
            {
                continue;
            }

            bool longWall = length >= 120.0f;
            b.Wall(a, c, baseY, mid, 0.0f, bodyTop,
                longWall ? pilasterWall : windowWall);
            b.Wall(a, c, mid, eave, 0.0f, bodyTop,
                longWall ? pilasterWall : plainWall);
        }
    }

    private static void BuildPowerHouse(Builder b, Vector2 centre, Vector2 u,
        Vector2 v, bool coarse, GroundHeight ground, float eaveHeight,
        Color brick, Color windowWall, Color pilasterWall, Color roof)
    {
        b.Begin("power");
        float halfLength = 40.0f, halfWidth = 22.5f;
        Vector2[] ring = BoxRing(centre, u, v, halfLength, halfWidth);
        (float gMin, float gMax) = SampleGround(ring, centre, ground);
        float baseY = gMin - ElementFooting;
        float eave = gMax + eaveHeight;
        float bodyTop = eave + 0.5f;
        if (coarse)
        {
            b.Body(ring, baseY, eave, bodyTop, brick, cap: false);
        }
        else
        {
            IndustrialShell(b, centre, u, v, halfLength, halfWidth, baseY, eave,
                windowWall, brick, pilasterWall);
        }

        b.Cap(ring, eave, eave - 0.1f, roof);
    }

    private static void BuildCokeBattery(Builder b, Vector2 centre, Vector2 u,
        Vector2 v, bool coarse, GroundHeight ground, Color brick,
        Color windowWall, Color pilasterWall, Color roof, Color glazing)
    {
        b.Begin("coke");
        float halfLength = 60.0f, halfWidth = 7.5f;
        Vector2[] ring = BoxRing(centre, u, v, halfLength, halfWidth);
        (float gMin, float gMax) = SampleGround(ring, centre, ground);
        float baseY = gMin - ElementFooting;
        float eave = gMax + (coarse ? 9.0f : 10.0f);
        float bodyTop = eave + 0.5f;
        if (coarse)
        {
            b.Body(ring, baseY, eave, bodyTop, brick, cap: false);
        }
        else
        {
            IndustrialShell(b, centre, u, v, halfLength, halfWidth, baseY, eave,
                windowWall, brick, pilasterWall);
        }

        b.Cap(ring, eave, eave - 0.1f, roof);

        // The row of short stacks stays in both LODs: it is part of the site
        // silhouette, not facade detail.
        int stacks = 10;
        int sides = coarse ? 8 : 12;
        for (int i = 0; i < stacks; i++)
        {
            float at = -52.0f + 104.0f * i / (stacks - 1.0f);
            Vector2 stack = centre + u * at;
            b.Frustum(stack, 1.35f, 1.0f, sides, eave, eave + 7.0f, brick);
            if (coarse)
            {
                b.Cap(Circle(stack, 1.0f, sides), eave + 7.0f, eave + 7.1f,
                    glazing);
            }
            else
            {
                b.Frustum(stack, 1.15f, 1.15f, sides, eave + 7.0f, eave + 7.6f,
                    glazing, cap: true);
            }
        }
    }

    /// <summary>
    /// Blast furnace: tapered brick/steel body, a wider working platform near the
    /// top and a short stack, with a slanted charging bridge from the yard floor.
    /// </summary>
    private static void BlastFurnace(Builder b, Vector2 centre, Vector2 outward,
        float radius, float height, bool coarse, Color body, Color platform,
        Color bridge, GroundHeight ground)
    {
        int sides = coarse ? 8 : 16;
        float localGround = ground(centre.X, centre.Y);
        float baseY = localGround - ElementFooting;
        float top = localGround + Math.Max(height, 30.0f);
        float bodyTop = localGround + height * 0.80f;
        float platformTop = localGround + height * 0.88f;

        b.Frustum(centre, radius * 1.25f, radius * 1.15f, sides, baseY,
            localGround + 2.5f, platform);
        b.Frustum(centre, radius, radius * 0.72f, sides, localGround + 2.5f,
            bodyTop, body);
        b.Frustum(centre, radius * 1.15f, radius * 1.15f, sides, bodyTop,
            platformTop, platform, cap: true);
        b.Frustum(centre, radius * 0.42f, radius * 0.32f, sides, platformTop,
            top, body, cap: true);

        if (!coarse)
        {
            // Working-platform railing around the stack.
            b.Frustum(centre, radius * 1.25f, radius * 1.25f, sides, platformTop,
                platformTop + 1.2f, platform);
        }

        Vector2 foot = centre + outward * (radius + 24.0f);
        float footGround = ground(foot.X, foot.Y);
        b.Beam(foot, centre + outward * (radius * 0.9f), footGround + 1.0f,
            localGround + height * 0.76f, 1.5f, 1.1f, bridge);
    }

    /// <summary>Gas holder: wide cylinder with a shallow domed cap.</summary>
    private static void GasHolder(Builder b, Vector2 centre, float radius,
        float height, bool coarse, Color body, Color band, GroundHeight ground)
    {
        int sides = coarse ? 8 : 20;
        float localGround = ground(centre.X, centre.Y);
        float baseY = localGround - ElementFooting;
        float top = localGround + Math.Max(height, 12.0f);
        b.Frustum(centre, radius * 1.04f, radius * 1.04f, sides, baseY,
            localGround + 2.5f, band);
        b.Frustum(centre, radius, radius * 0.96f, sides, localGround + 2.5f,
            top - 2.0f, body);
        b.Frustum(centre, radius * 0.96f, radius * 0.55f, sides, top - 2.0f,
            top, band, cap: true);
    }

    private static void StackChimney(Builder b, Vector2 centre, float localGround,
        float top, bool coarse, Color brick, Color glazing)
    {
        int sides = coarse ? 8 : 12;
        b.Frustum(centre, 3.6f, 2.0f, sides, localGround - ElementFooting,
            top - 3.0f, brick);
        b.Frustum(centre, 2.2f, 2.0f, sides, top - 3.0f, top, glazing);
        b.Frustum(centre, 2.6f, 2.6f, sides, top - 1.8f, top + 0.6f, brick,
            cap: true);
        b.Cap(Circle(centre, 2.0f, sides), top + 0.6f, top + 1.1f, glazing);
    }

    /// <summary>
    /// Small deterministic integer PRNG (SplitMix64). The works layout must be
    /// identical on every run and on every platform, so it never uses
    /// <see cref="System.Random"/> or runtime clocks.
    /// </summary>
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

        public float Float() => (Next() >> 40) * (1.0f / 16777216.0f);
    }

    /// <summary>Sawtooth roof: repeated slopes rising across the hall's width.</summary>
    private static void Sawtooth(Builder b, Vector2 centre, Vector2 u, Vector2 v,
        float halfU, float halfV, float eave, float rise, int teeth, Color roof,
        Color glazing)
    {
        teeth = Math.Max(teeth, 2);
        float tooth = 2.0f * halfV / teeth;
        float top = eave + rise;
        float length = halfU * 2.0f;
        for (int i = 0; i < teeth; i++)
        {
            float v0 = -halfV + tooth * i, v1 = v0 + tooth;
            Vector2 a = centre - u * halfU + v * v0;
            Vector2 c = centre + u * halfU + v * v0;
            Vector2 d = centre + u * halfU + v * v1;
            Vector2 e = centre - u * halfU + v * v1;
            // Sloping roof plane (painted as roof: above the eave).
            b.Quad(P(a, eave), P(c, eave), P(d, top), P(e, top),
                new Vector2(0.0f, eave), new Vector2(length, eave),
                new Vector2(length, top), new Vector2(0.0f, top), eave, roof);
            // Vertical north-light glazing at the ridge.
            b.Quad(P(d, top), P(e, top), P(e, eave), P(d, eave),
                new Vector2(0.0f, top), new Vector2(length, top),
                new Vector2(length, eave), new Vector2(0.0f, eave), top + 0.5f,
                glazing);
        }
    }

}
