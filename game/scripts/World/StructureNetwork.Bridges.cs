using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;
using Sample = IronSkies.FlightModel.World.DrapedSample;

namespace IronSkies.Game.World;

public static partial class StructureNetwork
{
    private static int AddBridge(NetMesh mesh, StructureCell.Line line, in Frame frame,
        ITerrainSource map)
    {
        List<Sample> s = Densify(line, frame, DeckStep);
        if (s.Count < 2)
        {
            return 0;
        }

        double length = s[^1].Along;
        double lift = Lift(line.Kind);
        StructureCell.Bridge type = line.Bridge;
        double thickness = BridgeGeometry.RendererThicknessMeters(type);
        double[] ground = t_bridgeGround ??= new double[Math.Max(s.Count, 128)];
        if (ground.Length < s.Count)
        {
            ground = t_bridgeGround = new double[Math.Max(s.Count, ground.Length * 2)];
        }

        BridgeGeometry.ComputeDeckProfile(
            s, lift, thickness, map, map as IWaterSurfaceProvider, ground.AsSpan(0, s.Count));

        bool masonry = type is StructureCell.Bridge.StoneArch or StructureCell.Bridge.Viaduct;
        double half = line.Width * 0.5 + (line.IsRail ? 0.8 : 0.7);

        // Deck top (carried surface), deck sides and underside, parapets.
        AddStrip(mesh, s, frame, line.Width * 0.5, KindColour(line.Kind));
        List<Sample> walkway = t_bridgeWalkway ??= new List<Sample>(s.Count);
        walkway.Clear();
        if (walkway.Capacity < s.Count)
        {
            walkway.Capacity = s.Count;
        }
        for (int i = 0; i < s.Count; i++)
        {
            Sample w = s[i];
            walkway.Add(w with { Y = w.Y - 0.02 });
        }

        AddStrip(mesh, walkway, frame, half, masonry ? MasonryColour : PierColour);
        Color sideColour = masonry ? MasonryColour : SteelColour;
        AddSides(mesh, s, frame, half, thickness, sideColour);
        AddParapets(mesh, s, frame, half, masonry);

        int spans = BridgeGeometry.ComputeVisualSpanCount(length, type);
        double pierAlong = type switch
        {
            StructureCell.Bridge.Viaduct => 3.0,
            StructureCell.Bridge.StoneArch => 2.4,
            _ => 2.2,
        };

        for (int j = 0; j <= spans; j++)
        {
            // Same Clamp hazard for a line shorter than 3 m: keep the pier inside the line.
            double at = length >= 3.0
                ? Math.Clamp(length * j / spans, 1.5, length - 1.5)
                : length * 0.5;
            Sample p = At(s, at);
            double groundY = map.HeightAt(p.East, p.North);
            double top = p.Y - thickness;
            if (top - groundY < 0.4)
            {
                continue;
            }

            AddPier(mesh, s, at, frame, p, groundY - 2.0, top,
                j == 0 || j == spans ? 3.0 : pierAlong, half + 0.4);
        }

        if (masonry)
        {
            AddArches(mesh, s, frame, map, spans, half, thickness, pierAlong,
                type == StructureCell.Bridge.Viaduct);
        }
        else if (type == StructureCell.Bridge.Truss)
        {
            AddTrusses(mesh, s, frame, spans, half - 0.2);
        }
        else if (type == StructureCell.Bridge.Bascule)
        {
            AddBasculeFrame(mesh, s, frame, half - 0.2);
        }

        return s.Count + spans + 3;
    }

    private static Sample At(List<Sample> s, double along)
    {
        for (int i = 0; i < s.Count - 1; i++)
        {
            if (along <= s[i + 1].Along)
            {
                double span = Math.Max(s[i + 1].Along - s[i].Along, 1e-6);
                double t = Math.Clamp((along - s[i].Along) / span, 0.0, 1.0);
                return new Sample(
                    s[i].East + (s[i + 1].East - s[i].East) * t,
                    s[i].North + (s[i + 1].North - s[i].North) * t,
                    along,
                    s[i].Y + (s[i + 1].Y - s[i].Y) * t);
            }
        }

        return s[^1];
    }

    private static (double X, double Y) Direction(List<Sample> s, double along)
    {
        Sample a = At(s, Math.Max(along - 1.0, 0.0));
        Sample b = At(s, Math.Min(along + 1.0, s[^1].Along));
        double x = b.East - a.East, y = b.North - a.North;
        double l = Math.Sqrt(x * x + y * y);
        return l < 1e-6 ? (1.0, 0.0) : (x / l, y / l);
    }

    private static void AddSides(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        double thickness, Color colour)
    {
        for (int i = 0; i < s.Count - 1; i++)
        {
            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            float a0 = (float)s[i].Along, a1 = (float)s[i + 1].Along;
            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double h = half * side;
                Vector3 t0 = frame.Local(s[i].East + nx0 * h, s[i].North + ny0 * h, s[i].Y);
                Vector3 t1 = frame.Local(s[i + 1].East + nx1 * h, s[i + 1].North + ny1 * h, s[i + 1].Y);
                Vector3 b0 = t0 - new Vector3(0, (float)thickness, 0);
                Vector3 b1 = t1 - new Vector3(0, (float)thickness, 0);
                mesh.Quad(t0, t1, b1, b0, new Vector2(a0, t0.Y), new Vector2(a1, t1.Y),
                    new Vector2(a1, b1.Y), new Vector2(a0, b0.Y), colour);
            }

            // Underside.
            Vector3 l0 = frame.Local(s[i].East + nx0 * half, s[i].North + ny0 * half, s[i].Y - thickness);
            Vector3 r0 = frame.Local(s[i].East - nx0 * half, s[i].North - ny0 * half, s[i].Y - thickness);
            Vector3 l1 = frame.Local(s[i + 1].East + nx1 * half, s[i + 1].North + ny1 * half, s[i + 1].Y - thickness);
            Vector3 r1 = frame.Local(s[i + 1].East - nx1 * half, s[i + 1].North - ny1 * half, s[i + 1].Y - thickness);
            mesh.Quad(l0, r0, r1, l1, Vector2.Zero, Vector2.Zero, Vector2.Zero, Vector2.Zero, colour);
        }
    }

    private static void AddParapets(NetMesh mesh, List<Sample> s, in Frame frame, double half,
        bool masonry)
    {
        double height = masonry ? 1.0 : 1.1;
        double thick = masonry ? 0.45 : 0.12;
        Color colour = masonry ? MasonryColour : SteelColour;
        for (int i = 0; i < s.Count - 1; i++)
        {
            (double nx0, double ny0) = Normal(s, i);
            (double nx1, double ny1) = Normal(s, i + 1);
            foreach (double side in stackalloc[] { 1.0, -1.0 })
            {
                double c = (half - thick * 0.5) * side;
                Vector3 a = frame.Local(s[i].East + nx0 * c, s[i].North + ny0 * c, s[i].Y + height * 0.5);
                Vector3 b = frame.Local(s[i + 1].East + nx1 * c, s[i + 1].North + ny1 * c,
                    s[i + 1].Y + height * 0.5);
                AddPrism(mesh, a, b, (float)(thick * 0.5), (float)(height * 0.5), colour,
                    Vector3.Zero);
            }
        }
    }

    private static void AddPier(NetMesh mesh, List<Sample> s, double along, in Frame frame,
        Sample p, double bottom, double top, double alongSize, double acrossHalf)
    {
        (double dx, double dy) = Direction(s, along);
        Vector3 across = new Vector3((float)-dy, 0.0f, (float)-dx).Normalized();
        Vector3 a = frame.Local(p.East, p.North, bottom);
        Vector3 b = frame.Local(p.East, p.North, top);
        AddPrism(mesh, a, b, (float)acrossHalf, (float)(alongSize * 0.5), PierColour, across);
    }

    /// <summary>Spandrel walls and arch soffits between piers (masonry bridges).</summary>
    private static void AddArches(NetMesh mesh, List<Sample> s, in Frame frame,
        ITerrainSource map, int spans, double half, double thickness, double pierAlong,
        bool viaduct)
    {
        double length = s[^1].Along;
        const int segments = 10;
        for (int j = 0; j < spans; j++)
        {
            double s0 = length * j / spans + (j == 0 ? 3.0 : pierAlong * 0.5);
            double s1 = length * (j + 1) / spans - (j == spans - 1 ? 3.0 : pierAlong * 0.5);
            if (s1 - s0 < 2.0)
            {
                continue;
            }

            double groundMin = double.MaxValue, deckBottom = double.MaxValue;
            for (int k = 0; k <= 4; k++)
            {
                Sample p = At(s, s0 + (s1 - s0) * k / 4.0);
                groundMin = Math.Min(groundMin, map.HeightAt(p.East, p.North));
                deckBottom = Math.Min(deckBottom, p.Y - thickness);
            }

            double clearance = deckBottom - groundMin;
            if (clearance < 1.0)
            {
                continue;
            }

            double span = s1 - s0;
            // Math.Clamp throws when the span cap falls below the 0.8 m floor (spans of
            // 2.0-2.1 m with the 0.38 ratio); min(max()) is identical whenever the bounds are
            // valid and lets the cap win on very short spans instead of aborting the bridge.
            double rise = Math.Min(
                Math.Max(clearance - 0.4, 0.8), span * (viaduct ? 0.5 : 0.38));
            double crown = deckBottom - 0.35;
            double spring = crown - rise;
            Vector3 prevL = default, prevR = default, prevTopL = default, prevTopR = default;
            float prevAlong = 0;
            for (int k = 0; k <= segments; k++)
            {
                double t = (double)k / segments;
                Sample p = At(s, s0 + span * t);
                (double nx, double ny) = Direction(s, p.Along);
                (nx, ny) = (-ny, nx);
                double archY = spring + rise * Math.Sin(Math.PI * t);
                double topY = p.Y - thickness;
                Vector3 l = frame.Local(p.East + nx * half, p.North + ny * half, archY);
                Vector3 r = frame.Local(p.East - nx * half, p.North - ny * half, archY);
                Vector3 topL = frame.Local(p.East + nx * half, p.North + ny * half, topY);
                Vector3 topR = frame.Local(p.East - nx * half, p.North - ny * half, topY);
                float a = (float)p.Along;
                if (k > 0)
                {
                    // Spandrel walls (both faces) and the intrados.
                    mesh.Quad(prevTopL, topL, l, prevL, new Vector2(prevAlong, prevTopL.Y),
                        new Vector2(a, topL.Y), new Vector2(a, l.Y), new Vector2(prevAlong, prevL.Y),
                        MasonryColour);
                    mesh.Quad(prevTopR, topR, r, prevR, new Vector2(prevAlong, prevTopR.Y),
                        new Vector2(a, topR.Y), new Vector2(a, r.Y), new Vector2(prevAlong, prevR.Y),
                        MasonryColour);
                    mesh.Quad(prevL, l, r, prevR, new Vector2(prevAlong, 0), new Vector2(a, 0),
                        new Vector2(a, 2), new Vector2(prevAlong, 2), PierColour * new Color(0.8f, 0.8f, 0.8f, 1.0f));
                }

                prevL = l;
                prevR = r;
                prevTopL = topL;
                prevTopR = topR;
                prevAlong = a;
            }
        }
    }

    /// <summary>Pratt through-trusses on both sides of each span, with top bracing.</summary>
    private static void AddTrusses(NetMesh mesh, List<Sample> s, in Frame frame, int spans,
        double half)
    {
        double length = s[^1].Along;
        const float member = 0.18f;
        for (int j = 0; j < spans; j++)
        {
            double s0 = length * j / spans + 1.0, s1 = length * (j + 1) / spans - 1.0;
            double span = s1 - s0;
            double height = Math.Clamp(span * 0.15, 5.0, 9.0);
            int panels = Math.Max(3, (int)Math.Round(span / 7.0));
            var bottomL = new Vector3[panels + 1];
            var bottomR = new Vector3[panels + 1];
            var topL = new Vector3[panels + 1];
            var topR = new Vector3[panels + 1];
            for (int k = 0; k <= panels; k++)
            {
                Sample p = At(s, s0 + span * k / panels);
                (double dx, double dy) = Direction(s, p.Along);
                double nx = -dy, ny = dx;
                bottomL[k] = frame.Local(p.East + nx * half, p.North + ny * half, p.Y + 0.2);
                bottomR[k] = frame.Local(p.East - nx * half, p.North - ny * half, p.Y + 0.2);
                topL[k] = bottomL[k] + new Vector3(0, (float)height, 0);
                topR[k] = bottomR[k] + new Vector3(0, (float)height, 0);
            }

            for (int side = 0; side < 2; side++)
            {
                Vector3[] b = side == 0 ? bottomL : bottomR;
                Vector3[] t = side == 0 ? topL : topR;
                Vector3 across = (bottomL[0] - bottomR[0]).Normalized();
                AddPrism(mesh, b[0], b[panels], member, member, SteelColour, across);
                AddPrism(mesh, b[0], t[1], member, member, SteelColour, across);
                AddPrism(mesh, t[1], t[panels - 1], member, member, SteelColour, across);
                AddPrism(mesh, t[panels - 1], b[panels], member, member, SteelColour, across);
                for (int k = 1; k < panels; k++)
                {
                    AddPrism(mesh, b[k], t[k], member * 0.8f, member * 0.8f, SteelColour, across);
                }

                int middle = panels / 2;
                for (int k = 1; k < panels - 1; k++)
                {
                    // Diagonals slope down toward mid-span (Pratt).
                    if (k < middle)
                    {
                        AddPrism(mesh, t[k], b[k + 1], member * 0.7f, member * 0.7f, SteelColour, across);
                    }
                    else
                    {
                        AddPrism(mesh, b[k], t[k + 1], member * 0.7f, member * 0.7f, SteelColour, across);
                    }
                }
            }

            for (int k = 1; k < panels; k++)
            {
                AddPrism(mesh, topL[k], topR[k], member * 0.7f, member * 0.7f, SteelColour, Vector3.Up);
            }
        }
    }

    /// <summary>Raised lifting-leaf frame and counterweight (Pegasus Bridge style).</summary>
    private static void AddBasculeFrame(NetMesh mesh, List<Sample> s, in Frame frame, double half)
    {
        double length = s[^1].Along;
        double peakAt = length * 0.22, footAt = length * 0.72;
        const double height = 6.5;
        const float member = 0.3f;
        Frame f = frame;   // local functions cannot capture 'in' parameters
        for (int side = 0; side < 2; side++)
        {
            double sign = side == 0 ? 1.0 : -1.0;
            Vector3 Point(double along, double up)
            {
                Sample p = At(s, along);
                (double dx, double dy) = Direction(s, along);
                double nx = -dy * half * sign, ny = dx * half * sign;
                return f.Local(p.East + nx, p.North + ny, p.Y + up);
            }

            Vector3 heel = Point(1.0, 0.3), peak = Point(peakAt, height), toe = Point(footAt, 0.3);
            (double dx0, double dy0) = Direction(s, 1.0);
            var across = new Vector3((float)-dy0, 0.0f, (float)-dx0);
            AddPrism(mesh, heel, peak, member, member * 1.6f, SteelColour, Vector3.Up);
            AddPrism(mesh, peak, toe, member, member * 1.6f, SteelColour, Vector3.Up);
            for (int k = 1; k <= 4; k++)
            {
                double along = 1.0 + (footAt - 1.0) * k / 5.0;
                double up = along <= peakAt
                    ? 0.3 + (height - 0.3) * (along - 1.0) / (peakAt - 1.0)
                    : 0.3 + (height - 0.3) * (footAt - along) / (footAt - peakAt);
                AddPrism(mesh, Point(along, 0.3), Point(along, up), member * 0.6f, member * 0.6f,
                    SteelColour, across);
            }

            // Counterweight box beside the heel.
            AddPrism(mesh, Point(0.5, -2.5), Point(0.5, 2.0), member * 2.5f, 1.6f, SteelColour, across);
        }
    }
}
