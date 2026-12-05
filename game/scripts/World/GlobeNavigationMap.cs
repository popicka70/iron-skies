using Godot;
using System;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

// Ownship-centred azimuthal equidistant plot. No raster or grid projection is
// involved: each ray shows the actual initial bearing and surface distance.
internal partial class GlobeNavigationMap : Control
{
    private static readonly Vector2 Centre = new(133, 110);
    private static readonly Color Ink = new(0.90f, 0.96f, 0.93f);
    private static readonly Color Grid = new(0.48f, 0.62f, 0.62f, 0.65f);
    private static readonly Color HomeColour = new(0.55f, 0.92f, 1.0f);
    private static readonly Color RouteColour = new(1.0f, 0.78f, 0.42f);
    private const float Radius = 68;
    private GlobeGeodesic.Leg _home;
    private GlobeGeodesic.Leg? _destination;
    private double _heading;

    internal void UpdatePlot(double heading, GlobeGeodesic.Leg home, GlobeGeodesic.Leg? destination)
    {
        _heading = heading;
        _home = home;
        _destination = destination;
        QueueRedraw();
    }

    public override void _Draw()
    {
        DrawRect(new Rect2(0, 0, 266, 226), new Color(0.04f, 0.08f, 0.10f, 0.91f));
        DrawLine(Centre - new Vector2(Radius, 0), Centre + new Vector2(Radius, 0), Grid);
        DrawLine(Centre - new Vector2(0, Radius), Centre + new Vector2(0, Radius), Grid);
        DrawArc(Centre, Radius, 0, Mathf.Tau, 64, Grid, 1, true);
        Write(new(12, 21), "NAVIGATION  /  TRUE NORTH", Ink);
        Write(Centre + new Vector2(-9, -Radius - 6), "N", Ink);

        double maxDistance = Math.Max(_home.Metres, _destination?.Metres ?? 0);
        double range = Math.Max(1000, Math.Ceiling(maxDistance / 1000) * 1000);
        DrawFix(_home, range, HomeColour);
        if (_destination is { } destination)
            DrawFix(destination, range, RouteColour);
        Vector2 nose = Direction(_heading);
        Vector2 right = new(-nose.Y, nose.X);
        DrawColoredPolygon([Centre + nose * 10, Centre - nose * 6 + right * 5,
            Centre - nose * 6 - right * 5], Ink);

        Write(new(12, 194), FormattableString.Invariant($"Home  {_home.Metres / 1000:F1} km"), HomeColour);
        if (_destination is { } leg)
            Write(new(12, 214), FormattableString.Invariant($"Milan  {leg.Metres / 1000:F1} km"), RouteColour);
        Write(new(157, 214), FormattableString.Invariant($"Ring  {range / 1000:F0} km"), Ink);
    }

    private void DrawFix(GlobeGeodesic.Leg leg, double range, Color colour)
    {
        Vector2 point = Centre + Direction(leg.InitialAzimuth) * (float)(Radius * leg.Metres / range);
        DrawLine(Centre, point, colour, 1, true);
        DrawCircle(point, 4, colour);
    }

    private void Write(Vector2 position, string text, Color colour) =>
        DrawString(ThemeDB.FallbackFont, position, text, fontSize: 14, modulate: colour);

    private static Vector2 Direction(double azimuth)
    {
        var (s, c) = SinCos(azimuth);
        return new((float)s, (float)-c);
    }
}
