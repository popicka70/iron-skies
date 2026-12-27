using System;
using System.Globalization;

namespace IronSkies.Game;

public sealed partial class Gallery
{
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
}
