using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public static partial class LandmarkKit
{
    // ---------------------------------------------------------- bridge bascule

    /// <summary>
    /// Bascule bridge (spec 0009 step 13c): deck between the abutment heights,
    /// steel side girders and parapet railings, two lowered lifting leaves, the
    /// raised counterweight frame at the west bank (Pegasus: 6–8 m triangular
    /// girders), an operator cabin and masonry piers. The road surface goes to
    /// <paramref name="road"/> so the streamer renders it with the network
    /// shader; everything else is structure-shader geometry.
    /// </summary>
    public static NetMesh Bascule(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts, NetMesh? road)
    {
        var b = new Builder(4096, parts);
        Obb obb = FitObb(ring);
        Vector2 u = obb.U, v = obb.V;
        float halfLength = obb.Length * 0.5f;
        float halfWidth = obb.Width * 0.5f;
        // West is the end with the lower east coordinate (Bénouville side).
        float westSign = u.X >= 0.0f ? -1.0f : 1.0f;
        Vector2 westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2 eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2 dir = Normalize(eastEnd - westEnd);
        Vector2 across = new(-dir.Y, dir.X);
        float along = obb.Length;
        const float roadLift = 0.55f;
        const float depth = 1.3f;
        BridgeGeometry.ComputeStraightDeckParameters(
            westEnd.X, westEnd.Y, eastEnd.X, eastEnd.Y,
            roadLift, depth,
            (e, n) => ground((float)e, (float)n),
            parameters.Water is { } w
                ? (e, n) => w((float)e, (float)n) is float wz ? wz : null
                : null,
            out double deckWestD, out double deckEastD, out double raiseD);
        float deckWest = (float)deckWestD;
        float deckEast = (float)deckEastD;
        float raise = (float)raiseD;
        float DeckAtBase(float t) => Mathf.Lerp(deckWest, deckEast, t)
            + raise * Mathf.Sin(Mathf.Pi * t);

        Color steel = new(10f / 15f, palette.G, 0.0f, palette.A);
        Color masonry = new(0f / 15f, palette.G, 0.0f, palette.A);
        bool hasSeg = TryGetSegmented(in parameters, out SegmentedStructureSnapshot seg);
        int sectionCount = BridgeGeometry.ComputeLandmarkBridgeSectionCount(along, parameters.Spans);
        float DeckAt(float t)
        {
            float y = DeckAtBase(t);
            if (!hasSeg) return y;
            SectionStage st = BridgeStageAt(true, in seg, t, sectionCount);
            if (st == SectionStage.Damaged)
            {
                int sec = BridgeGeometry.SectionIndexForFraction(t, sectionCount);
                float local = Math.Clamp(t * sectionCount - sec, 0.0f, 1.0f);
                y -= 0.95f * Mathf.Sin(Mathf.Pi * local);
            }
            return y;
        }
        Vector2 PointAt(float s) => westEnd + dir * s;
        float Fraction(float s) => s / Math.Max(along, 0.01f);

        // Deck: road surface on top, steel box sides and soffit below.
        b.Begin("deck");
        int steps = coarse ? 6 : Math.Clamp((int)(along / 4.0f), 8, 40);
        double deckUv = 0.0;
        for (int i = 0; i < steps; i++)
        {
            float t0 = i / (float)steps, t1 = (i + 1) / (float)steps;
            SectionStage st = BridgeStageAt(hasSeg, in seg, (t0 + t1) * 0.5f, sectionCount);
            Vector2 p0 = westEnd.Lerp(eastEnd, t0), p1 = westEnd.Lerp(eastEnd, t1);
            float y0 = DeckAt(t0), y1 = DeckAt(t1);
            double next = deckUv + along / steps;
            float u0 = (float)deckUv, u1 = (float)next;
            deckUv = next;
            if (st == SectionStage.Collapsed)
            {
                if (i > 0 && BridgeStageAt(true, in seg, (i - 0.5f) / steps, sectionCount) != SectionStage.Collapsed)
                {
                    EmitBrokenStub(b, p0, dir, across, halfWidth, y0, depth, ScorchTint(steel, true));
                }

                if (i + 1 < steps && BridgeStageAt(true, in seg, (i + 1.5f) / steps, sectionCount) != SectionStage.Collapsed)
                {
                    EmitBrokenStub(b, p1, -dir, across, halfWidth, y1, depth, ScorchTint(steel, true));
                }

                continue;
            }

            bool scorched = st == SectionStage.Damaged;
            Color segSteel = ScorchTint(steel, scorched);
            Color segRoad = ScorchTint(StructureNetwork.KindColour(StructureCell.LineKind.Primary), scorched);
            Vector2 l0 = p0 + across * halfWidth, r0 = p0 - across * halfWidth;
            Vector2 l1 = p1 + across * halfWidth, r1 = p1 - across * halfWidth;
            if (road != null)
            {
                road.Quad(P(l0, y0), P(r0, y0), P(r1, y1), P(l1, y1),
                    new Vector2(-halfWidth, u0),
                    new Vector2(halfWidth, u0),
                    new Vector2(halfWidth, u1),
                    new Vector2(-halfWidth, u1),
                    segRoad, halfWidth);
            }

            b.Quad(P(l0, y0), P(l1, y1), P(l1, y1 - depth), P(l0, y0 - depth),
                new Vector2(u0, y0), new Vector2(u1, y1),
                new Vector2(u1, y1 - depth), new Vector2(u0, y0 - depth),
                y0 + 0.5f, segSteel);
            b.Quad(P(r0, y0), P(r1, y1), P(r1, y1 - depth), P(r0, y0 - depth),
                new Vector2(u0, y0), new Vector2(u1, y1),
                new Vector2(u1, y1 - depth), new Vector2(u0, y0 - depth),
                y0 + 0.5f, segSteel);
            b.Quad(P(l0, y0 - depth), P(r0, y0 - depth), P(r1, y1 - depth),
                P(l1, y1 - depth), Vector2.Zero, Vector2.Zero, Vector2.Zero,
                Vector2.Zero, y0 + 0.5f, segSteel);
        }

        // Lowered leaf girders along both edges (skipped if spans collapsed).
        if (!hasSeg || !seg.HasAnyCollapsedSection)
        {
            b.Begin("girders");
            float lowDeck = Math.Min(DeckAt(0.0f), DeckAt(1.0f));
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 centre = obb.Centre + across * (side * (halfWidth - 0.25f));
                b.Body(BoxRing(centre, dir, across, halfLength, 0.3f),
                    lowDeck - 1.7f, lowDeck - 0.05f, lowDeck + 0.5f, ScorchTint(steel, hasSeg),
                    cap: false);
            }
        }

        // Parapet railings: posts and a top rail following the deck.
        b.Begin("parapets");
        float postSpacing = coarse ? 12.0f : 4.0f;
        for (int side = -1; side <= 1; side += 2)
        {
            float offset = side * (halfWidth - 0.2f);
            int posts = Math.Max(2, (int)(along / postSpacing));
            for (int i = 0; i <= posts; i++)
            {
                float s = along * i / posts;
                SectionStage pst = BridgeStageAt(hasSeg, in seg, Fraction(s), sectionCount);
                if (pst == SectionStage.Collapsed) continue;
                Vector2 point = PointAt(s) + across * offset;
                float y = DeckAt(Fraction(s));
                b.Body(BoxRing(point, dir, across, 0.07f, 0.07f), y + 0.1f,
                    y + 1.15f, y + 1.7f, ScorchTint(steel, pst == SectionStage.Damaged), cap: false);
            }

            int railSteps = coarse ? 3 : 8;
            for (int i = 0; i < railSteps; i++)
            {
                SectionStage rst = BridgeStageAt(hasSeg, in seg, (i + 0.5f) / railSteps, sectionCount);
                if (rst == SectionStage.Collapsed) continue;
                float s0 = along * i / railSteps, s1 = along * (i + 1) / railSteps;
                Vector2 a = PointAt(s0) + across * offset;
                Vector2 c = PointAt(s1) + across * offset;
                b.Beam(a, c, DeckAt(Fraction(s0)) + 1.1f,
                    DeckAt(Fraction(s1)) + 1.1f, 0.09f, 0.09f, ScorchTint(steel, rst == SectionStage.Damaged));
            }
        }

        // Raised counterweight frame at the west bank: skip if section 0 collapsed.
        if (style != "tower_bridge" && (!hasSeg || BridgeStageAt(true, in seg, 0.1f, sectionCount) != SectionStage.Collapsed))
        {
            b.Begin("frame");
            Color fSteel = ScorchTint(steel, hasSeg && BridgeStageAt(true, in seg, 0.1f, sectionCount) == SectionStage.Damaged);
        float frameRise = Math.Clamp(height + 3.0f, 6.0f, 8.0f);
        float peakAt = along * 0.18f, toeAt = along * 0.55f;
        for (int side = -1; side <= 1; side += 2)
        {
            float offset = side * (halfWidth + 0.05f);
            Vector2 heel = PointAt(1.5f) + across * offset;
            Vector2 peak = PointAt(peakAt) + across * offset;
            Vector2 toe = PointAt(toeAt) + across * offset;
            float heelY = DeckAt(Fraction(1.5f)) + 0.25f;
            float peakY = DeckAt(Fraction(peakAt)) + frameRise;
            float toeY = DeckAt(Fraction(toeAt)) + 0.25f;
            b.Beam(heel, peak, heelY, peakY, 0.32f, 0.5f, fSteel);
            b.Beam(peak, toe, peakY, toeY, 0.32f, 0.5f, fSteel);

            int webs = coarse ? 3 : 6;
            for (int i = 1; i <= webs; i++)
            {
                float s = 1.5f + (toeAt - 1.5f) * i / (webs + 1.0f);
                float chord = s <= peakAt
                    ? Mathf.Lerp(heelY, peakY, (s - 1.5f) / Math.Max(peakAt - 1.5f, 0.1f))
                    : Mathf.Lerp(peakY, toeY, (s - peakAt) / Math.Max(toeAt - peakAt, 0.1f));
                Vector2 at = PointAt(s) + across * offset;
                float deckY = DeckAt(Fraction(s)) + 0.2f;
                b.Body(BoxRing(at, dir, across, 0.18f, 0.18f), deckY, chord,
                    chord + 0.5f, fSteel, cap: false);
            }

            // Counterweight box beside the heel.
            Vector2 weight = PointAt(1.2f) + across * (offset + side * 1.2f);
            float weightY = DeckAt(Fraction(1.2f));
            b.Body(BoxRing(weight, dir, across, 1.2f, 1.4f), weightY - 2.6f,
                weightY + 1.4f, weightY + 1.9f, fSteel, cap: false);
        }

        // Operator cabin on the west bank beside the frame.
        b.Begin("cabin");
        Vector2 cabin = PointAt(along * 0.10f) + across * (halfWidth + 3.0f);
        float cabinGround = ground(cabin.X, cabin.Y);
        float cabinBase = Math.Min(cabinGround - ElementFooting,
            DeckAt(Fraction(along * 0.10f)) - 1.0f);
        float cabinTop = Math.Max(cabinGround, deckWest) + 3.2f;
        Vector2[] cabinRing = BoxRing(cabin, dir, across, 2.2f, 1.9f);
        b.Body(cabinRing, cabinBase, cabinTop, cabinTop + 0.5f, palette,
            cap: false);
        b.HippedRoof(cabin, dir, across, 2.5f, 2.2f, cabinTop, 1.1f, palette,
            hip: true);
        }

        // Two masonry towers and the high-level walkways (Tower Bridge, spec
        // 0010 R04). `height` is the tower apex; the deck stays at its ground
        // line. The towers sit either side of the central bascule span, and a
        // pair of box walkways links them above the deck.
        if (style == "tower_bridge")
        {
            b.Begin("towers");
            float apex = Math.Max(height, 24.0f);
            float shaftTop = apex * 0.82f;
            float towerSide = Math.Clamp(halfWidth * 1.15f, 9.0f, 18.0f);
            float separation = Math.Min(30.0f, along * 0.22f);
            float walkY = ground(obb.Centre.X, obb.Centre.Y) + apex * 0.86f;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 centre = obb.Centre + dir * (side * separation);
                float localGround = ground(centre.X, centre.Y);
                Vector2[] tower = BoxRing(centre, dir, across,
                    towerSide * 0.5f, towerSide * 0.5f);
                b.Body(tower, localGround - ElementFooting,
                    localGround + shaftTop, localGround + shaftTop + 0.5f,
                    palette, cap: false);
                // Cornice and a low pyramidal cap: the Gothic crown reads at
                // range without a separate pinnacle model.
                Vector2[] cornice = BoxRing(centre, dir, across,
                    towerSide * 0.55f, towerSide * 0.55f);
                b.Body(cornice, localGround + shaftTop - 2.0f,
                    localGround + shaftTop, localGround + shaftTop + 0.5f,
                    palette, cap: true);
                b.ConeRoof(centre, towerSide * 0.58f,
                    localGround + shaftTop, Math.Max(apex - shaftTop, 3.0f),
                    4, palette);
            }

            b.Begin("walkways");
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 a = obb.Centre - dir * separation
                    + across * (side * (halfWidth - 1.2f));
                Vector2 c = obb.Centre + dir * separation
                    + across * (side * (halfWidth - 1.2f));
                b.Beam(a, c, walkY, walkY, 2.4f, 1.8f, steel);
            }
        }

        // Masonry piers at both banks down to their local ground.
        b.Begin("piers");
        for (int end = 0; end <= 1; end++)
        {
            Vector2 at = end == 0 ? westEnd : eastEnd;
            float localGround = ground(at.X, at.Y);
            float deckY = end == 0 ? DeckAt(0.0f) : DeckAt(1.0f);
            Vector2[] pier = BoxRing(at, dir, across, 2.6f, halfWidth + 0.7f);
            b.Body(pier, localGround - 2.0f, deckY - 1.3f, deckY + 0.5f,
                masonry, cap: false);
        }

        return b.Mesh;
    }

    // ----------------------------------------------------------- bridge arch

    /// <summary>
    /// Steel arch bridge (spec 0010 R07 follow-up): deck at the abutment
    /// heights, two arch ribs and either hangers from the arch to the deck
    /// (<c>style = "through"</c>, Remagen) or a carrying arch below it with
    /// spandrel columns (<c>style = "deck"</c>, Müngsten). <c>height_m</c> is
    /// the arch apex above the deck for a through arch and the deck height above
    /// the arch springing for a deck arch. <c>spans</c> divides the arch into
    /// equal spans; <c>towers_m</c> adds a pair of masonry bridgehead towers at
    /// each end. The road surface goes to <paramref name="road"/> so the
    /// streamer draws it with the network shader.
    /// </summary>
    public static NetMesh ArchBridge(IReadOnlyList<Vector2> ring, float height,
        string style, in Params parameters, Color palette, bool coarse,
        GroundHeight ground, Dictionary<string, int> parts, NetMesh? road)
    {
        var b = new Builder(coarse ? 1024 : 4096, parts);
        Obb obb = FitObb(ring);
        Vector2 u = obb.U, v = obb.V;
        float halfLength = obb.Length * 0.5f;
        float halfWidth = obb.Width * 0.5f;
        float westSign = u.X >= 0.0f ? -1.0f : 1.0f;
        Vector2 westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2 eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2 dir = Normalize(eastEnd - westEnd);
        Vector2 across = new(-dir.Y, dir.X);
        float along = obb.Length;
        const float roadLift = 0.55f;
        const float deckDepth = 1.25f;
        BridgeGeometry.ComputeStraightDeckParameters(
            westEnd.X, westEnd.Y, eastEnd.X, eastEnd.Y,
            roadLift, deckDepth,
            (e, n) => ground((float)e, (float)n),
            parameters.Water is { } w
                ? (e, n) => w((float)e, (float)n) is float wz ? wz : null
                : null,
            out double deckWestD, out double deckEastD, out double raiseD);
        float deckWest = (float)deckWestD;
        float deckEast = (float)deckEastD;
        float raise = (float)raiseD;
        float DeckAtBase(float t) => Mathf.Lerp(deckWest, deckEast, t)
            + raise * Mathf.Sin(Mathf.Pi * t);
        bool hasSeg = TryGetSegmented(in parameters, out SegmentedStructureSnapshot seg);
        int sectionCount = BridgeGeometry.ComputeLandmarkBridgeSectionCount(along, parameters.Spans);
        float DeckAt(float t)
        {
            float y = DeckAtBase(t);
            if (!hasSeg) return y;
            SectionStage st = BridgeStageAt(true, in seg, t, sectionCount);
            if (st == SectionStage.Damaged)
            {
                int sec = BridgeGeometry.SectionIndexForFraction(t, sectionCount);
                float local = Math.Clamp(t * sectionCount - sec, 0.0f, 1.0f);
                y -= 0.95f * Mathf.Sin(Mathf.Pi * local);
            }
            return y;
        }
        Vector2 PointAt(float s) => westEnd + dir * s;

        Color steel = new(10f / 15f, palette.G, 0.0f, palette.A);
        Color masonry = new(0f / 15f, palette.G, 0.0f, palette.A);

        // Deck: road surface on top, steel sides and soffit below (as Bascule).
        b.Begin("deck");
        int steps = coarse ? 1 : 8;
        double deckUv = 0.0;
        for (int i = 0; i < steps; i++)
        {
            float t0 = i / (float)steps, t1 = (i + 1) / (float)steps;
            SectionStage st = BridgeStageAt(hasSeg, in seg, (t0 + t1) * 0.5f, sectionCount);
            Vector2 p0 = westEnd.Lerp(eastEnd, t0), p1 = westEnd.Lerp(eastEnd, t1);
            float y0 = DeckAt(t0), y1 = DeckAt(t1);
            float next = (float)(deckUv + along / steps);
            float u0 = (float)deckUv;
            deckUv = next;
            if (st == SectionStage.Collapsed)
            {
                if (i > 0 && BridgeStageAt(true, in seg, (i - 0.5f) / steps, sectionCount) != SectionStage.Collapsed)
                {
                    EmitBrokenStub(b, p0, dir, across, halfWidth, y0, deckDepth, ScorchTint(steel, true));
                }

                if (i + 1 < steps && BridgeStageAt(true, in seg, (i + 1.5f) / steps, sectionCount) != SectionStage.Collapsed)
                {
                    EmitBrokenStub(b, p1, -dir, across, halfWidth, y1, deckDepth, ScorchTint(steel, true));
                }

                continue;
            }

            bool scorched = st == SectionStage.Damaged;
            Color segSteel = ScorchTint(steel, scorched);
            Color segRoad = ScorchTint(StructureNetwork.KindColour(StructureCell.LineKind.Primary), scorched);
            Vector2 l0 = p0 + across * halfWidth, r0 = p0 - across * halfWidth;
            Vector2 l1 = p1 + across * halfWidth, r1 = p1 - across * halfWidth;
            if (road != null)
            {
                road.Quad(P(l0, y0), P(r0, y0), P(r1, y1), P(l1, y1),
                    new Vector2(-halfWidth, u0),
                    new Vector2(halfWidth, u0),
                    new Vector2(halfWidth, next), new Vector2(-halfWidth, next),
                    segRoad, halfWidth);
            }
            else
            {
                b.Quad(P(l0, y0), P(r0, y0), P(r1, y1), P(l1, y1),
                    new Vector2(0.0f, u0), new Vector2(halfWidth * 2.0f,
                        u0), new Vector2(halfWidth * 2.0f, next),
                    new Vector2(0.0f, next), y0 + 0.5f, segSteel);
            }

            b.Quad(P(l0, y0), P(l1, y1), P(l1, y1 - deckDepth), P(l0, y0 - deckDepth),
                new Vector2(u0, y0), new Vector2(next, y1),
                new Vector2(next, y1 - deckDepth), new Vector2(u0, y0 - deckDepth),
                y0 + 0.5f, segSteel);
            b.Quad(P(r0, y0), P(r1, y1), P(r1, y1 - deckDepth), P(r0, y0 - deckDepth),
                new Vector2(u0, y0), new Vector2(next, y1),
                new Vector2(next, y1 - deckDepth), new Vector2(u0, y0 - deckDepth),
                y0 + 0.5f, segSteel);
            b.Quad(P(l0, y0 - deckDepth), P(r0, y0 - deckDepth),
                P(r1, y1 - deckDepth), P(l1, y1 - deckDepth), Vector2.Zero,
                Vector2.Zero, Vector2.Zero, Vector2.Zero, y0 + 0.5f, segSteel);
        }

        // Arch ribs. `through` springs from deck level at each span end and rises
        // `height` above the deck; `deck` springs `height` below the deck at the
        // span ends (clamped to the ground) and carries the deck at the crown.
        bool through = style != "deck";
        int spans = Math.Max(parameters.Spans, 1);
        float ribInset = Math.Max(halfWidth - 0.55f, halfWidth * 0.5f);
        float ribHalf = coarse ? 0.6f : 0.9f;
        int totalSteps = coarse ? 4 : Math.Clamp(spans * 4, 8, 12);

        // Deck-arch springing: `height_m` below the deck (the depth of the valley
        // it clears), clamped to the valley floor so the arch is not buried by a
        // smoothed DEM (the Müngsten gorge is narrower than the 30 m height set).
        float valleyFloor = float.MaxValue;
        for (int i = 0; i <= 20; i++)
        {
            Vector2 point = PointAt(along * i / 20.0f);
            valleyFloor = Math.Min(valleyFloor, ground(point.X, point.Y));
        }

        float springY = Math.Max(DeckAt(0.5f) - height, valleyFloor - 2.0f);

        float ArchY(int span, float u)
        {
            float inset = !through && spans == 1 ? 0.32f : 0.0f;
            float s0 = (span + inset) / spans;
            float s1 = (span + 1.0f - inset) / spans;
            float s = Mathf.Lerp(s0, s1, u);
            if (through)
            {
                return DeckAt(s) + height * Mathf.Sin(Mathf.Pi * u);
            }

            float crown = DeckAt((s0 + s1) * 0.5f) - deckDepth - 0.2f;
            float spring = Math.Min(springY, crown - 2.0f);
            return spring + (crown - spring) * Mathf.Sin(Mathf.Pi * u);
        }

        b.Begin("ribs");
        for (int span = 0; span < spans; span++)
        {
            SectionStage ribStage = BridgeStageAt(hasSeg, in seg, (span + 0.5f) / spans, sectionCount);
            if (ribStage == SectionStage.Collapsed) continue;
            Color ribCol = ScorchTint(steel, ribStage == SectionStage.Damaged);
            int count = Math.Max(1, totalSteps / spans + (span < totalSteps % spans ? 1 : 0));
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 offset = across * (side * ribInset);
                float previousY = ArchY(span, 0.0f);
                Vector2 previous = PointAt((span / (float)spans) * along) + offset;
                for (int k = 1; k <= count; k++)
                {
                    float uAt = k / (float)count;
                    float inset = !through && spans == 1 ? 0.32f : 0.0f;
                    float s = (span + inset + (1.0f - 2.0f * inset) * uAt) / spans;
                    Vector2 point = PointAt(s * along) + offset;
                    float y = ArchY(span, uAt);
                    b.TaperedBox(previous, dir, across, ribHalf, previousY, point,
                        ribHalf, y, ribCol);
                    previous = point;
                    previousY = y;
                }
            }
        }

        if (!coarse && through)
        {
            // Hangers from the arch down to the deck and crown portal bracing.
            b.Begin("hangers");
            for (int span = 0; span < spans; span++)
            {
                SectionStage hStage = BridgeStageAt(hasSeg, in seg, (span + 0.5f) / spans, sectionCount);
                if (hStage == SectionStage.Collapsed) continue;
                Color hCol = ScorchTint(steel, hStage == SectionStage.Damaged);
                for (int h = 1; h <= 3; h++)
                {
                    float uAt = h / 4.0f;
                    float s = (span + uAt) / spans;
                    float deckY = DeckAt(s);
                    float ribY = ArchY(span, uAt);
                    for (int side = -1; side <= 1; side += 2)
                    {
                        Vector2 point = PointAt(s * along) + across * (side * ribInset);
                        b.TaperedBox(point, dir, across, 0.12f, deckY, point, 0.12f,
                            ribY, hCol);
                    }
                }
            }

            b.Begin("bracing");
            for (int span = 0; span < spans; span++)
            {
                SectionStage bStage = BridgeStageAt(hasSeg, in seg, (span + 0.5f) / spans, sectionCount);
                if (bStage == SectionStage.Collapsed) continue;
                Color bCol = ScorchTint(steel, bStage == SectionStage.Damaged);
                for (int h = 0; h < 2; h++)
                {
                    float uAt = h == 0 ? 0.5f : 0.24f;
                    float s = (span + uAt) / spans;
                    float y = ArchY(span, uAt);
                    Vector2 a = PointAt(s * along) + across * ribInset;
                    Vector2 c = PointAt(s * along) - across * ribInset;
                    b.TaperedBox(a, dir, across, 0.22f, y, c, 0.22f, y, bCol);
                }
            }
        }
        else if (!coarse)
        {
            // Deck arch: spandrel columns from the rib up to the deck.
            b.Begin("spandrels");
            for (int span = 0; span < spans; span++)
            {
                SectionStage sStage = BridgeStageAt(hasSeg, in seg, (span + 0.5f) / spans, sectionCount);
                if (sStage == SectionStage.Collapsed) continue;
                Color sCol = ScorchTint(steel, sStage == SectionStage.Damaged);
                for (int h = 1; h <= 3; h++)
                {
                    float uAt = h / 4.0f;
                    float inset = spans == 1 ? 0.32f : 0.0f;
                    float s = (span + inset + (1.0f - 2.0f * inset) * uAt) / spans;
                    float deckY = DeckAt(s) - deckDepth;
                    float ribY = ArchY(span, uAt);
                    for (int side = -1; side <= 1; side += 2)
                    {
                        Vector2 point = PointAt(s * along) + across * (side * ribInset);
                        b.TaperedBox(point, dir, across, 0.3f, ribY, point, 0.3f,
                            deckY, sCol);
                    }
                }
            }
        }

        // Masonry bridgehead towers at both ends (Remagen's 2 × 2 towers).
        if (parameters.TowerMeters is float towerMeters)
        {
            b.Begin("towers");
            float side = Mathf.Clamp(8.0f + halfWidth * 0.4f, 8.0f, 16.0f);
            for (int end = 0; end <= 1; end++)
            {
                Vector2 endPoint = end == 0 ? westEnd : eastEnd;
                float deckY = end == 0 ? DeckAt(0.0f) : DeckAt(1.0f);
                for (int towerSide = -1; towerSide <= 1; towerSide += 2)
                {
                    Vector2 centre = endPoint
                        + across * (towerSide * (halfWidth + side * 0.5f))
                        + dir * ((end == 0 ? 1.0f : -1.0f) * side * 0.5f);
                    float localGround = ground(centre.X, centre.Y);
                    float top = deckY + towerMeters;
                    b.Body(BoxRing(centre, dir, across, side * 0.5f, side * 0.5f),
                        localGround - ElementFooting, top, top + 0.5f, masonry,
                        cap: !coarse);
                    if (!coarse)
                    {
                        b.Body(BoxRing(centre, dir, across, side * 0.55f,
                            side * 0.55f), top - 1.5f, top, top + 0.5f, masonry,
                            cap: false);
                    }
                }
            }
        }

        // Masonry abutments at both banks (near LOD only: the far LOD stays under
        // 120 triangles and the towers/deck already meet the banks there).
        if (!coarse)
        {
            b.Begin("piers");
            for (int end = 0; end <= 1; end++)
            {
                Vector2 at = end == 0 ? westEnd : eastEnd;
                float localGround = ground(at.X, at.Y);
                float deckY = end == 0 ? DeckAt(0.0f) : DeckAt(1.0f);
                b.Body(BoxRing(at, dir, across, 2.6f, halfWidth + 0.7f),
                    localGround - 2.0f, deckY - deckDepth, deckY + 0.5f, masonry,
                    cap: false);
            }
        }

        return b.Mesh;
    }

    // --------------------------------------------------------------------- dam

    /// <summary>
    /// Dam (spec 0009 step 14): gravity or arch wall along the crest footprint,
    /// crest road and parapets, a spillway notch with a stepped chute and a valve
    /// house. The plan (segment bases, common crest level, upstream side) comes
    /// from <see cref="DamGeometry"/>, which the obstacle hulls share.
    /// </summary>
    public static NetMesh Dam(IReadOnlyList<Vector2> ring, float height, string style,
        in Params parameters, Color palette, bool coarse, GroundHeight ground,
        Dictionary<string, int> parts)
    {
        var b = new Builder(coarse ? 2048 : 16384, parts);
        var ringEastNorth = new double[ring.Count * 2];
        for (int i = 0; i < ring.Count; i++)
        {
            ringEastNorth[i * 2] = ring[i].X;
            ringEastNorth[i * 2 + 1] = ring[i].Y;
        }

        DamGeometry.Plan plan = DamGeometry.Compute(ringEastNorth,
            (east, north) => ground((float)east, (float)north), height,
            style == "arch", parameters.UpstreamDegrees,
            parameters.ReservoirWaterLevelMeters, parameters.CrestAltitudeMeters);
        if (plan.Segments.Count == 0)
        {
            return b.Mesh;
        }

        ResolveDamBayLayout(in parameters, plan.Segments.Count,
            out int bayCount, out bool hasSeg, out SegmentedStructureSnapshot seg);

        // Wall prisms only for the far LOD; breached bays drop down to sill height.
        Color road = new(6f / 15f, palette.G, 0f, palette.A);
        b.Begin("wall");
        for (int sIdx = 0; sIdx < plan.Segments.Count; sIdx++)
        {
            DamGeometry.Segment segment = plan.Segments[sIdx];
            SectionStage stage = DamSegmentStage(hasSeg, in seg, sIdx, plan.Segments.Count, bayCount);
            Color wallCol = ScorchTint(palette, stage >= SectionStage.Damaged);
            var a = new Vector2((float)segment.StartEast, (float)segment.StartNorth);
            var c = new Vector2((float)segment.EndEast, (float)segment.EndNorth);
            var up = new Vector2((float)segment.UpstreamEast, (float)segment.UpstreamNorth);
            float crestHalf = (float)segment.CrestHalfWidth;
            float baseHalf = (float)segment.BaseHalfWidth;
            float baseY = (float)segment.BaseY;
            float rawTopY = (float)segment.TopY;
            float sillTop = Math.Min(rawTopY, baseY + 3.0f);
            float topY = stage == SectionStage.Collapsed
                ? sillTop
                : stage == SectionStage.Damaged ? Math.Max(baseY + 2.0f, rawTopY - 0.55f) : rawTopY;
            float bodyTop = topY + 0.5f;
            float along = a.DistanceTo(c);
            Vector2 aUp = a + up * crestHalf;
            Vector2 aTop = a - up * crestHalf;
            Vector2 aBase = a - up * baseHalf;
            Vector2 cUp = c + up * crestHalf;
            Vector2 cTop = c - up * crestHalf;
            Vector2 cBase = c - up * baseHalf;

            if (topY > baseY + 0.1f)
            {
                b.Wall(aUp, cUp, baseY, topY, 0.0f, bodyTop, wallCol);
                b.Quad(P(aTop, topY), P(cTop, topY), P(cBase, baseY), P(aBase, baseY),
                    new Vector2(0.0f, topY), new Vector2(along, topY),
                    new Vector2(along, baseY), new Vector2(0.0f, baseY), bodyTop, wallCol);
                b.Quad(P(aTop, topY), P(cTop, topY), P(cUp, topY), P(aUp, topY),
                    new Vector2(0.0f, topY), new Vector2(along, topY),
                    new Vector2(along, topY), new Vector2(0.0f, topY), bodyTop, wallCol);
            }

            float leftEndTop = topY;
            if (sIdx > 0 && DamSegmentStage(hasSeg, in seg, sIdx - 1, plan.Segments.Count, bayCount) == SectionStage.Collapsed)
            {
                leftEndTop = rawTopY;
            }
            float rightEndTop = topY;
            if (sIdx + 1 < plan.Segments.Count && DamSegmentStage(hasSeg, in seg, sIdx + 1, plan.Segments.Count, bayCount) == SectionStage.Collapsed)
            {
                rightEndTop = rawTopY;
            }
            if (stage != SectionStage.Collapsed || sIdx == 0)
            {
                b.Quad(P(aUp, baseY), P(aBase, baseY), P(aTop, Math.Max(topY, leftEndTop)), P(aUp, Math.Max(topY, leftEndTop)),
                    new Vector2(0.0f, baseY), new Vector2(baseHalf * 2.0f, baseY),
                    new Vector2(crestHalf * 2.0f, topY), new Vector2(0.0f, topY), bodyTop, wallCol);
            }
            if (stage != SectionStage.Collapsed || sIdx + 1 == plan.Segments.Count)
            {
                b.Quad(P(cUp, baseY), P(cBase, baseY), P(cTop, Math.Max(topY, rightEndTop)), P(cUp, Math.Max(topY, rightEndTop)),
                    new Vector2(0.0f, baseY), new Vector2(baseHalf * 2.0f, baseY),
                    new Vector2(crestHalf * 2.0f, topY), new Vector2(0.0f, topY), bodyTop, wallCol);
            }
        }

        if (!coarse)
        {
            b.Begin("crest");
            for (int sIdx = 0; sIdx < plan.Segments.Count; sIdx++)
            {
                DamGeometry.Segment segment = plan.Segments[sIdx];
                SectionStage stage = DamSegmentStage(hasSeg, in seg, sIdx, plan.Segments.Count, bayCount);
                if (segment.Notched || stage == SectionStage.Collapsed)
                {
                    continue;
                }

                Color segPal = ScorchTint(palette, stage == SectionStage.Damaged);
                Color segRoad = ScorchTint(road, stage == SectionStage.Damaged);
                var a = new Vector2((float)segment.StartEast, (float)segment.StartNorth);
                var c = new Vector2((float)segment.EndEast, (float)segment.EndNorth);
                var up = new Vector2((float)segment.UpstreamEast, (float)segment.UpstreamNorth);
                var dir = new Vector2((float)segment.DirectionEast, (float)segment.DirectionNorth);
                float crestHalf = (float)segment.CrestHalfWidth;
                float topY = (float)segment.TopY - (stage == SectionStage.Damaged ? 0.55f : 0.0f);
                float along = a.DistanceTo(c);
                float roadHalf = Math.Max(crestHalf - 0.8f, 0.35f);
                b.Quad(P(a + up * roadHalf, topY + 0.03f),
                    P(c + up * roadHalf, topY + 0.03f),
                    P(c - up * roadHalf, topY + 0.03f),
                    P(a - up * roadHalf, topY + 0.03f),
                    new Vector2(0.0f, topY), new Vector2(along, topY),
                    new Vector2(along, topY), new Vector2(0.0f, topY), topY + 0.5f, segRoad);
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector2 centre = (a + c) * 0.5f + up * (side * (crestHalf - 0.25f));
                    b.Body(BoxRing(centre, dir, up, along * 0.5f, 0.22f), topY,
                        topY + 0.9f, topY + 1.4f, segPal, cap: true);
                }
            }
        }

        if (!coarse)
        {
            SpillwayChute(b, plan, palette);
            if (!hasSeg || DamSegmentStage(true, in seg, 0, plan.Segments.Count, bayCount) != SectionStage.Collapsed)
            {
                ValveHouse(b, plan, ScorchTint(palette, hasSeg && DamSegmentStage(true, in seg, 0, plan.Segments.Count, bayCount) == SectionStage.Damaged));
            }
        }

        if (parameters.Towers > 0)
        {
            b.Begin("towers");
            float towerMeters = parameters.TowerMeters ?? 8.0f;
            foreach (DamGeometry.CrestTower tower in DamGeometry.CrestTowers(
                plan, parameters.Towers, towerMeters))
            {
                var centre = new Vector2((float)tower.East, (float)tower.North);
                float towerFrac = 0.5f;
                if (plan.Segments.Count > 0)
                {
                    double bestD = double.MaxValue;
                    for (int sIdx = 0; sIdx < plan.Segments.Count; sIdx++)
                    {
                        double dx = plan.Segments[sIdx].CentreEast - centre.X;
                        double dy = plan.Segments[sIdx].CentreNorth - centre.Y;
                        double d = dx * dx + dy * dy;
                        if (d < bestD) { bestD = d; towerFrac = (sIdx + 0.5f) / plan.Segments.Count; }
                    }
                }
                if (hasSeg && seg.StageAt(BridgeGeometry.SectionIndexForFraction(towerFrac, bayCount)) == SectionStage.Collapsed)
                {
                    continue;
                }
                var towerDir = new Vector2((float)tower.DirectionEast, (float)tower.DirectionNorth);
                var up = new Vector2((float)plan.UpstreamEast, (float)plan.UpstreamNorth);
                float half = (float)tower.HalfSide;
                float baseY = (float)tower.BaseY - 0.4f;
                float topY = (float)tower.TopY;
                Color tCol = ScorchTint(palette, hasSeg && seg.StageAt(BridgeGeometry.SectionIndexForFraction(towerFrac, bayCount)) == SectionStage.Damaged);
                b.Body(BoxRing(centre, towerDir, up, half, half), baseY, topY,
                    topY + 0.5f, tCol, cap: true);
                if (!coarse)
                {
                    b.Body(BoxRing(centre, towerDir, up, half + 0.6f, half + 0.6f),
                        topY - 1.3f, topY, topY + 0.5f, tCol, cap: false);
                }
            }
        }

        return b.Mesh;
    }

    /// <summary>Stepped chute down the downstream face under the spillway notch.</summary>
    private static void SpillwayChute(Builder b, DamGeometry.Plan plan, Color palette)
    {
        if (plan.DeepestIndex < 0 || plan.NotchWidth <= 0.0)
        {
            return;
        }

        DamGeometry.Segment deepest = plan.Segments[plan.DeepestIndex];
        float topY = (float)(plan.CrestY - DamGeometry.NotchDepth);
        float baseY = (float)deepest.BaseY;
        if (!(topY > baseY))
        {
            return;
        }

        var centre = new Vector2((float)plan.NotchCentreEast, (float)plan.NotchCentreNorth);
        var dir = new Vector2((float)plan.NotchDirectionEast, (float)plan.NotchDirectionNorth);
        var up = new Vector2((float)plan.NotchUpstreamEast, (float)plan.NotchUpstreamNorth);
        float notchHalf = (float)(plan.NotchWidth * 0.5);
        int steps = 14;
        b.Begin("spillway");
        for (int i = 0; i < steps; i++)
        {
            float y = topY - (topY - baseY) * i / (steps - 1.0f);
            float offset = plan.Segments[0].Arch
                ? (float)plan.NotchBaseHalfWidth
                : (float)(plan.NotchCrestHalfWidth
                    + DamGeometry.DownstreamBatter * (plan.CrestY - y));
            Vector2 at = centre - up * (offset + 0.9f);
            b.Body(BoxRing(at, dir, up, notchHalf, 0.9f), y - 0.35f, y,
                y + 0.5f, palette, cap: true);
        }
    }

    /// <summary>Small valve house on the crest at one end of the wall.</summary>
    private static void ValveHouse(Builder b, DamGeometry.Plan plan, Color palette)
    {
        DamGeometry.Segment? chosen = null;
        foreach (DamGeometry.Segment segment in plan.Segments)
        {
            if (!segment.Notched)
            {
                chosen = segment;
                break;
            }
        }

        if (chosen is not DamGeometry.Segment house)
        {
            return;
        }

        var a = new Vector2((float)house.StartEast, (float)house.StartNorth);
        var c = new Vector2((float)house.EndEast, (float)house.EndNorth);
        var dir = new Vector2((float)house.DirectionEast, (float)house.DirectionNorth);
        var up = new Vector2((float)house.UpstreamEast, (float)house.UpstreamNorth);
        float crestHalf = (float)house.CrestHalfWidth;
        float topY = (float)house.TopY;
        Vector2 centre = (a + c) * 0.5f - up * (crestHalf * 0.25f);
        b.Begin("valve-house");
        b.Body(BoxRing(centre, dir, up, 2.25f, 1.5f), topY, topY + 4.0f,
            topY + 4.5f, palette, cap: true);
    }

}
