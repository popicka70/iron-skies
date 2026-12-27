using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class Gallery
{
    private GalleryShowcaseModel.ParkedStance _parked;

    /// <summary>
    /// One still of the retraction, 1 is down and 0 is up:
    ///   godot --path game -- --gallery --gallery-aircraft p51d-25 --gallery-gear 0.4 --gallery-shot gear.png
    /// </summary>
    private void ReadGearOption()
    {
        if (!double.TryParse(ReadOption("--gallery-gear"), NumberStyles.Float, CultureInfo.InvariantCulture, out double forced))
            return;
        _gearPosition = Math.Clamp(forced, 0.0, 1.0);
        _gearRetracted = _gearPosition < 0.5;
    }

    /// <summary>
    /// The aircraft stands on all its wheels. Stills stay level, because the reviews compare them with level drawings;
    /// `--gallery-parked` gives them the parked attitude, too.
    /// </summary>
    private void ReadParkedStance(string aircraftId)
    {
        _parked = default;
        string path = $"res://assets/aircraft/{aircraftId}/aircraft.json";
        if ((!_batchMode || HasFlag("--gallery-parked")) && Godot.FileAccess.FileExists(path))
            _parked = GalleryShowcaseModel.ResolveParkedStance(AircraftLoader.Parse(Godot.FileAccess.GetFileAsString(path)));
    }

    private void ApplyGearLiftAndShadow()
    {
        float liftY = GalleryShowcaseModel.ComputeGearRetractLiftMeters(_gearPosition);
        if (_aircraftRoot is not null)
        {
            float down = 1.0f - liftY / GalleryShowcaseModel.GearRetractLiftMeters;
            float baseY = _parked.PitchRad == 0.0f
                ? _baseGroundY
                : Mathf.Lerp(_baseGroundY, GalleryShowcaseModel.ComputeGroundedBaseY(_parked.WheelsY), down);
            _aircraftRoot.Rotation = new Vector3(_parked.PitchRad * down, 0.0f, 0.0f);
            _aircraftRoot.Position = new Vector3(0.0f, baseY + liftY, 0.0f);
        }

        _targetHeight = _baseTargetHeight + liftY;
        _visual?.UpdateGroundContactFlat(GalleryShowcaseModel.PadTopElevationMeters, _gearPosition);
    }
}
