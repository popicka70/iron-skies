using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game.World;

/// <summary>
/// Rain, snow and lightning at the place of the observer from the shared cloud model (spec 0086), instead
/// of the average of the region.
/// </summary>
internal sealed partial class WeatherVisualController
{
    private readonly LightningWatch _lightning = new();
    private readonly GroundWeather _ground = new(CloudFields.Create);
    private LightningBolt? _bolt;
    private CloudFieldModel? _cloudField;
    private WeatherPreset? _cloudFieldPreset;
    private ulong _cloudFieldSeed;

    /// <summary>Prints every flash, for the comparison of two computers (<c>--log-lightning</c>).</summary>
    internal static bool LogLightning { get; set; }

    private void UpdateCloudField(WeatherPreset preset, ulong sessionSeed)
    {
        if (!ReferenceEquals(preset, _cloudFieldPreset) || sessionSeed != _cloudFieldSeed)
        {
            (_cloudFieldPreset, _cloudFieldSeed) = (preset, sessionSeed);
            _cloudField = CloudFields.Create(preset, sessionSeed);
        }
    }

    private double ValleyFloorM(AircraftSimulator? sim, TerrainOrigin origin, Camera3D camera, double groundM)
    {
        if (sim is null && _renderOrigin is null)
        {
            return groundM;
        }

        Vec3 at = ObserverOnGrid(sim, origin, camera, 0.0);
        return Math.Min(CloudFields.Floors.At(at.X, at.Y, out _), groundM);
    }

    private Vec3 ObserverOnGrid(AircraftSimulator? sim, TerrainOrigin origin, Camera3D camera, double altitudeMslM)
    {
        Vector3 at = camera.GlobalPosition;
        Vec3 local = sim?.State.Position ?? new Vec3(
            _renderOrigin!.AbsoluteEast(at.X), _renderOrigin.AbsoluteNorth(at.Z), altitudeMslM);
        return local + new Vec3(origin.Easting, origin.Northing, 0.0);
    }

    /// <summary>Keeps the map of wet and white ground up to date and returns the ground under the observer.</summary>
    private WorldSurfaceWeatherState UpdateGround(
        WeatherPreset preset, ulong sessionSeed, in WorldSurfaceWeatherState region, in WeatherSample sample,
        AircraftSimulator? sim, TerrainOrigin origin, Camera3D camera, double timeSec)
    {
        if (_renderOrigin is null)
        {
            _ground.Reset();
            return region;
        }

        Vec3 observer = ObserverOnGrid(sim, origin, camera, sample.AltitudeMslM);
        double groundM = sample.AltitudeMslM - sample.AltitudeAglM;
        _ground.Update(
            preset, sessionSeed, observer, origin.Easting + _renderOrigin.East, origin.Northing + _renderOrigin.North,
            groundM, sample.FreezingLevelMslM, in region, timeSec, _dayOfYear, sample.LatitudeDeg);
        return _ground.At(observer, groundM, in region);
    }

    /// <summary>The visual parameters with the rain, snow and flashes at the observer.</summary>
    private WeatherVisualParams AtObserver(
        in WeatherVisualParams region, in WeatherSample sample, AircraftSimulator? sim, IGroundSurface ground,
        TerrainOrigin origin, Camera3D camera, double timeSec)
    {
        if (_renderOrigin is null || _cloudField is not { HasClouds: true } field)
        {
            _lightning.Clear();
            return region;
        }

        Vec3 observer = ObserverOnGrid(sim, origin, camera, sample.AltitudeMslM);
        Vector2 lean = _volumetricClouds is { Enabled: true } ? _volumetricClouds.RainLean : Vector2.Zero;
        Precipitation falls = field.PrecipitationAt(observer, sample.FreezingLevelMslM, timeSec, lean.X, lean.Y);
        _lightning.Calm = GameSettings.ReduceFlashes;
        _lightning.Update(field, observer, timeSec);
        foreach (LightningStrike strike in _lightning.Started)
        {
            if (LogLightning)
            {
                GD.Print(string.Create(System.Globalization.CultureInfo.InvariantCulture,
                    $"[lightning] id={strike.Id:X16} t={strike.TimeSec:F3} east={strike.EastM:F0} north={strike.NorthM:F0} ground={strike.ToGround}"));
            }

            if (strike.ToGround && _precipitation?.GetParent() is { } parent)
            {
                if (_bolt is null)
                {
                    _bolt = LightningBolt.Create();
                    parent.AddChild(_bolt);
                }

                double groundM = ground.HeightAt(strike.EastM - origin.Easting, strike.NorthM - origin.Northing);
                _bolt.Strike(in strike, strike.DistanceM(observer), groundM, 1_000.0 * region.EffectiveVisibilityKm);
            }
        }

        _bolt?.Show(
            timeSec, _lightning.Calm, origin.Easting + _renderOrigin.East, origin.Northing + _renderOrigin.North,
            camera.GlobalPosition);
        return region with
        {
            PrecipitationKind = falls.RateMmH <= 0.0 ? PrecipitationKind.None
                : falls.SnowShare > 0.5 ? PrecipitationKind.Snow : PrecipitationKind.Rain,
            PrecipitationIntensity = falls.Intensity,
            RainIntensity = falls.Intensity * (1.0 - falls.SnowShare),
            SnowIntensity = falls.Intensity * falls.SnowShare,
            HailIntensity = falls.Hail,
            LightningFlash = _lightning.LightAtObserver,
        };
    }
}
