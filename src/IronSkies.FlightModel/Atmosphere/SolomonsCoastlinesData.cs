// Simplified WGS84 island outlines for the Solomon Islands archipelago (Spec 0185 / Spec 0182).
// Pure double-precision (latDeg, lonDeg) closed polygons covering [5..11 S, 154..163 E].
// Zero float, zero System.Math, zero Godot references.

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Simplified WGS84 coastline polygons for the Solomon Islands archipelago
/// (Bougainville through Makira/Guadalcanal) rendered on the Online Ready Room Briefing Map
/// and navigation overlays when operating in <c>solomons-1942</c>.
/// </summary>
public static class SolomonsCoastlinesData
{
    public static readonly WeatherMapPolyline[] Polygons =
    {
        new("guadalcanal", true, new double[]
        {
            -9.25, 159.65, -9.31, 159.82, -9.41, 159.96, -9.41, 160.12,
            -9.45, 160.30, -9.57, 160.52, -9.75, 160.72, -9.85, 160.82,
            -9.91, 160.68, -9.86, 160.38, -9.76, 160.05, -9.71, 159.78,
            -9.58, 159.60, -9.40, 159.58, -9.25, 159.65,
        }),
        new("florida-tulagi", true, new double[]
        {
            -8.98, 160.12, -9.04, 160.32, -9.14, 160.36, -9.13, 160.14,
            -9.04, 160.06, -8.98, 160.12,
        }),
        new("savo", true, new double[]
        {
            -9.11, 159.81, -9.13, 159.85, -9.16, 159.82, -9.13, 159.79, -9.11, 159.81,
        }),
        new("russell-islands", true, new double[]
        {
            -9.02, 159.13, -9.04, 159.26, -9.14, 159.25, -9.12, 159.10, -9.02, 159.13,
        }),
        new("new-georgia", true, new double[]
        {
            -8.04, 157.34, -8.12, 157.56, -8.25, 157.76, -8.44, 157.90,
            -8.58, 157.89, -8.55, 157.72, -8.42, 157.54, -8.35, 157.35,
            -8.33, 157.24, -8.23, 157.22, -8.12, 157.26, -8.04, 157.34,
        }),
        new("kolombangara", true, new double[]
        {
            -7.86, 157.07, -7.93, 157.19, -8.08, 157.20, -8.14, 157.10,
            -8.06, 156.97, -7.92, 156.98, -7.86, 157.07,
        }),
        new("rendova", true, new double[]
        {
            -8.41, 157.33, -8.52, 157.40, -8.69, 157.37, -8.64, 157.27,
            -8.48, 157.26, -8.41, 157.33,
        }),
        new("vella-lavella", true, new double[]
        {
            -7.58, 156.56, -7.66, 156.69, -7.82, 156.74, -7.92, 156.67,
            -7.85, 156.55, -7.70, 156.50, -7.58, 156.56,
        }),
        new("vangunu", true, new double[]
        {
            -8.55, 157.95, -8.62, 158.10, -8.75, 158.06, -8.72, 157.92, -8.55, 157.95,
        }),
        new("santa-isabel", true, new double[]
        {
            -7.35, 158.05, -7.65, 158.55, -8.02, 159.10, -8.45, 159.65,
            -8.58, 159.82, -8.55, 159.58, -8.20, 159.02, -7.82, 158.48,
            -7.50, 157.98, -7.35, 158.05,
        }),
        new("choiseul", true, new double[]
        {
            -6.62, 156.40, -6.82, 156.78, -7.12, 157.22, -7.42, 157.58,
            -7.48, 157.42, -7.22, 156.98, -6.94, 156.56, -6.72, 156.30, -6.62, 156.40,
        }),
        new("malaita", true, new double[]
        {
            -8.32, 160.62, -8.62, 160.88, -9.05, 161.18, -9.55, 161.50,
            -9.72, 161.48, -9.45, 161.18, -8.98, 160.84, -8.52, 160.56, -8.32, 160.62,
        }),
        new("makira", true, new double[]
        {
            -10.18, 161.28, -10.35, 161.75, -10.62, 162.18, -10.85, 162.32,
            -10.82, 161.96, -10.56, 161.52, -10.32, 161.22, -10.18, 161.28,
        }),
        new("bougainville", true, new double[]
        {
            -5.48, 154.68, -5.68, 155.02, -6.02, 155.38, -6.42, 155.78,
            -6.80, 155.86, -6.88, 155.54, -6.66, 155.22, -6.28, 155.00,
            -5.92, 154.78, -5.62, 154.62, -5.48, 154.68,
        }),
        new("buka", true, new double[]
        {
            -5.04, 154.58, -5.18, 154.68, -5.42, 154.69, -5.42, 154.56,
            -5.22, 154.54, -5.04, 154.58,
        }),
    };
}
