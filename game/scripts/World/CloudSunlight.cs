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

    private static readonly StringName ParamMap = new("cloud_sun_map");
    private static readonly StringName ParamArea = new("cloud_sun_area");
    private static readonly StringName ParamLight = new("cloud_sun_light");

    private static Texture2D? s_map;
    private static Vector4 s_area;
    private static Vector4 s_light = new(1.0f, 1.0f, 1.0f, 0.0f);

    /// <summary>No clouds: the state of a scene without weather.</summary>
    public static void Reset() => Publish(default, 1.0f, 1.0f, 1.0f);

    /// <param name="map">Shadow map around the camera, or default for none.</param>
    /// <param name="cameraShare">Share of the sun in the energy of the light node.</param>
    /// <param name="belowClouds">Mean share on the ground, for places outside the map.</param>
    /// <param name="effectShare">Share in the energy that effects get from the weather code.</param>
    public static void Publish(
        in VolumetricCloudShadowBinding map, float cameraShare, float belowClouds, float effectShare)
    {
        Vector4 area = map is { Enabled: true, Texture: not null }
            ? new Vector4(map.CenterRelEn.X, map.CenterRelEn.Y, map.ExtentMeters, map.Strength)
            : default;
        if (map.Texture is not null && !ReferenceEquals(map.Texture, s_map))
        {
            s_map = map.Texture;
            RenderingServer.GlobalShaderParameterSet(ParamMap, s_map);
        }

        if (area != s_area)
        {
            s_area = area;
            RenderingServer.GlobalShaderParameterSet(ParamArea, area);
        }

        var light = new Vector4(
            1.0f / MathF.Max(cameraShare, MinShare), belowClouds, 1.0f / MathF.Max(effectShare, MinShare), 0.0f);
        if (light != s_light)
        {
            s_light = light;
            RenderingServer.GlobalShaderParameterSet(ParamLight, light);
        }
    }
}
