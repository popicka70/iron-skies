using System;
using Godot;

namespace IronSkies.Game.World;

public sealed partial class ForestStreamer
{
    private float _surfaceWetness;
    private float _surfaceSnow;
    private float _surfaceSssScale = 1.0f;

    public void SetSurfaceWeather(float wetness, float snow, float sssScale, bool force = false)
    {
        _surfaceWetness = wetness;
        _surfaceSnow = snow;
        _surfaceSssScale = sssScale;
        _assets?.SetSurfaceWeather(wetness, snow, sssScale, force);
    }
}
