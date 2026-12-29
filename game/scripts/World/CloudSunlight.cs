using System;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Cloud shadows for the whole world, as global shader uniforms (spec 0076). Clouds take away only the
/// direct sun. The light node carries the sun at the camera, which is right for aircraft and everything
/// else with an ordinary material; world shaders replace that share by the one of their own position
/// (<c>direct_sun.gdshaderinc</c>).
/// </summary>
public static class CloudSunlight
{
    /// <summary>Darkest share in the light node; world shaders divide by it.</summary>
    public const float MinShare = 0.01f;

    private static readonly StringName ParamMapA = new("cloud_sun_map_a");
    private static readonly StringName ParamMapB = new("cloud_sun_map_b");
    private static readonly StringName ParamArea = new("cloud_sun_area");
    private static readonly StringName ParamSlope = new("cloud_sun_slope");
    private static readonly StringName ParamLight = new("cloud_sun_light");

    // Half the curvature of the earth: the ground of the round world lies that much lower per metre squared.
    private const float DropPerM = 0.5f / 6_371_000.0f;

    private static Texture2D? s_map;
    private static Vector4 s_area;
    private static Vector4 s_slope;
    private static Vector4 s_light = new(1.0f, 1.0f, 1.0f, 0.0f);

    /// <summary>Mean share of the sun on the ground below the clouds.</summary>
    public static float MeanShare => s_light.Y;

    /// <summary>
    /// Monotonic revision bumped (throttled) whenever the cloud reflection dome in the active atlas updates,
    /// or zero when no cloud atlas is active. Used by <see cref="SkyAtmosphereApplier"/> to dirty-check
    /// cubemap refreshes without per-frame churn (spec 0084 step 11 / spec 0155).
    /// </summary>
    public static int ProbeRevision { get; private set; }

    /// <summary>No clouds: the state of a scene without weather.</summary>
    public static void Reset() => Publish(default, 1.0f, 1.0f, 1.0f, roundWorld: false);

    /// <param name="map">Shadow maps around the camera, or default for none.</param>
    /// <param name="cameraShare">Share of the sun in the energy of the light node.</param>
    /// <param name="belowClouds">Mean share on the ground, for places outside the map.</param>
    /// <param name="effectShare">Share in the energy that effects get from the weather code.</param>
    public static void Publish(
        in CloudShadowBinding map, float cameraShare, float belowClouds, float effectShare, bool roundWorld)
    {
        ProbeRevision = map.First is null ? 0 : map.ProbeRevision;
        Vector4 slope = map.First is null
            ? default
            : new Vector4(map.Slope.X, map.Slope.Y, map.TopM, map.ShowSecond ? -map.Strength : map.Strength);
        if (map.First is not null && !ReferenceEquals(map.First, s_map))
        {
            s_map = map.First;
            RenderingServer.GlobalShaderParameterSet(ParamMapA, map.First);
            RenderingServer.GlobalShaderParameterSet(ParamMapB, map.Second!);
        }

        if (map.First is not null && map.Centers != s_area)
        {
            s_area = map.Centers;
            RenderingServer.GlobalShaderParameterSet(ParamArea, s_area);
        }

        if (slope != s_slope)
        {
            s_slope = slope;
            RenderingServer.GlobalShaderParameterSet(ParamSlope, slope);
        }

        var light = new Vector4(
            1.0f / MathF.Max(cameraShare, MinShare), belowClouds, 1.0f / MathF.Max(effectShare, MinShare),
            roundWorld ? DropPerM : 0.0f);
        if (light != s_light)
        {
            s_light = light;
            RenderingServer.GlobalShaderParameterSet(ParamLight, light);
        }
    }
}
