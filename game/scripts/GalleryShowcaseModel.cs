using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Lighting presets available in the interactive Aircraft Gallery showroom.
/// <see cref="Midday"/> preserves the pre-existing +42 deg gallery lighting bit-for-bit.
/// </summary>
public enum GalleryTimePreset
{
    Midday = 0,
    Dusk = 1,
    Night = 2,
}

/// <summary>Pure lighting parameters for a <see cref="GalleryTimePreset"/>.</summary>
public readonly record struct GalleryLightingPresetInfo(
    GalleryTimePreset Preset,
    string CliKey,
    string Label,
    string ClockLabel,
    float SunElevationDeg,
    float SunAzimuthDeg,
    float MoonElevationDeg,
    float MoonAzimuthDeg,
    float MoonIllumination);

/// <summary>
/// Instantaneous deterministic animation waveform for the Gallery living-demo mode
/// (engine RPM, throttle, control surfaces, and cooling radiator opening). Value type, 0 B allocation.
/// </summary>
public readonly record struct GalleryDemoState(
    double Rpm,
    double Throttle,
    double Aileron,
    double Elevator,
    double Rudder,
    double Radiator);

/// <summary>Data-driven aircraft specification summary formatted directly from <c>aircraft.json</c>.</summary>
public readonly record struct GalleryAircraftSpecCard(
    string Id,
    string DisplayName,
    string Nation,
    int EngineCount,
    string PowerplantType,
    bool IsJet,
    double WingSpanM,
    double LoadedMassKg,
    int WeaponBarrels,
    string ArmamentSummary)
{
    public string PowerplantLabel => $"{EngineCount}x {PowerplantType}";

    public string WingSpanLabel =>
        string.Format(CultureInfo.InvariantCulture, "{0:0.00} m", WingSpanM);

    public string LoadedMassLabel =>
        string.Format(CultureInfo.InvariantCulture, "{0:N0} kg", LoadedMassKg);

    public string FormatCardText() =>
        $"{DisplayName}\n" +
        $"Service: {Nation}\n" +
        $"Powerplant: {PowerplantLabel}\n" +
        $"Wingspan: {WingSpanLabel}\n" +
        $"Loaded Mass: {LoadedMassLabel}\n" +
        $"Armament: {ArmamentSummary}";
}

/// <summary>
/// Pure, engine-free, zero-allocation showroom model backing the interactive Aircraft Gallery:
/// lighting presets, deterministic living-demo waveforms, cockpit look/FOV clamping, and
/// data-driven specification summaries parsed directly from <c>aircraft.json</c>.
/// </summary>
public static class GalleryShowcaseModel
{
    public const float MiddayElevationDeg = 42.0f;
    public const float DuskElevationDeg = 2.0f;
    public const float NightElevationDeg = -10.0f;

    public const float GearRetractLiftMeters = 2.2f;

    /// <summary>
    /// Top surface elevation (metres, Godot +Y) of the circular concrete showroom pad built by
    /// <c>Gallery.BuildGround()</c> (<c>Height = 0.12</c> centered at <c>Y = 0.06</c>).
    /// </summary>
    public const float PadTopElevationMeters = 0.12f;

    /// <summary>
    /// Computes the vertical root translation that seats an aircraft's lowest visible LOD0 vertex
    /// (<paramref name="lowestLocalVertexY"/>) flush on top of the showroom concrete pad.
    /// Zero allocations.
    /// </summary>
    public static float ComputeGroundedBaseY(float lowestLocalVertexY) =>
        float.IsFinite(lowestLocalVertexY)
            ? PadTopElevationMeters - lowestLocalVertexY
            : PadTopElevationMeters;

    /// <summary>Nose-up angle of the parked aircraft and the height of its wheels under the model origin at that angle.</summary>
    public readonly record struct ParkedStance(float PitchRad, float WheelsY);

    /// <summary>The attitude in which the main wheels and the tail or nose wheel touch the pad together.</summary>
    public static ParkedStance ResolveParkedStance(AircraftDefinition definition)
    {
        if (definition.GearLegs is not { Length: >= 3 } legs)
        {
            return default;
        }

        var main = legs[0].ContactBody;
        var third = legs[2].ContactBody;
        double pitch = Math.Atan((main.Z - third.Z) / (main.X - third.X));
        return double.IsFinite(pitch)
            ? new ParkedStance((float)pitch, (float)(main.X * Math.Sin(pitch) - main.Z * Math.Cos(pitch)))
            : default;
    }

    /// <summary>
    /// Derives per-leg visual retractability flags from an aircraft's <c>aircraft.json</c>
    /// <see cref="GearLeg"/> array so fixed undercarriage (e.g. Ju 52/3m mains &amp; tail,
    /// C-47 fixed tailwheel) is never hidden when Gear-Up is toggled in flight or Gallery.
    /// </summary>
    public static FleetExteriorKinematicsModel.GearRetractableMask ResolveGearRetractableMask(
        AircraftDefinition? definition)
    {
        if (definition?.GearLegs is not { Length: > 0 } legs)
        {
            return string.Equals(definition?.Id, "c47", StringComparison.OrdinalIgnoreCase)
                ? new FleetExteriorKinematicsModel.GearRetractableMask(true, true, false)
                : FleetExteriorKinematicsModel.GearRetractableMask.AllRetractable;
        }

        bool hasLeft = false, retLeft = false;
        bool hasRight = false, retRight = false;
        bool hasThird = false, retThird = false;

        for (int i = 0; i < legs.Length; i++)
        {
            GearLeg leg = legs[i];
            if (leg.ContactBody.Y < -0.15)
            {
                hasLeft = true;
                retLeft |= leg.Retractable;
            }
            else if (leg.ContactBody.Y > 0.15)
            {
                hasRight = true;
                retRight |= leg.Retractable;
            }
            else
            {
                hasThird = true;
                retThird |= leg.Retractable;
            }
        }

        bool mainLeft = !hasLeft || retLeft;
        bool mainRight = !hasRight || retRight;
        bool third = !hasThird || retThird;

        // The tail wheel is drawn fixed; the physics may still call it retractable (docs/wiki/aircraft-pipeline.md).
        if (HasFixedTailwheel(definition.Id))
        {
            third = false;
        }

        return new FleetExteriorKinematicsModel.GearRetractableMask(mainLeft, mainRight, third);
    }

    /// <summary>True for aircraft whose tail wheel does not move in gear.json. LandingGearRigTests keeps the two equal.</summary>
    public static bool HasFixedTailwheel(string? aircraftId) =>
        string.Equals(aircraftId, "bf109-g6", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "bf110-g4", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "c47", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "cr42", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "d3a1", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "g4m1", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "hs129", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "hurricane-mk2b", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "i16", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "il2m3", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "il4", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "ju52-3m", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "ki43", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "lancaster-b1", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "mc202", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "sm79", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "spitfire-mk2a", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "spitfire-mk9", StringComparison.OrdinalIgnoreCase)
        || string.Equals(aircraftId, "yak1", StringComparison.OrdinalIgnoreCase);

    public const float CockpitYawLimitDeg = 145.0f;
    public const float CockpitPitchMinDeg = -45.0f;
    public const float CockpitPitchMaxDeg = 75.0f;
    public const float CockpitDefaultFovDeg = 72.0f;
    public const float CockpitFovMinDeg = 35.0f;
    public const float CockpitFovMaxDeg = 95.0f;

    /// <summary>Deterministic phase (seconds) used when capturing scripted --gallery-demo snapshots.</summary>
    public const double DefaultDemoCaptureTimeSec = 1.85;

    private static readonly GalleryLightingPresetInfo MiddayPreset = new(
        Preset: GalleryTimePreset.Midday,
        CliKey: "midday",
        Label: "Midday",
        ClockLabel: "12:00",
        SunElevationDeg: MiddayElevationDeg,
        SunAzimuthDeg: -35.0f,
        MoonElevationDeg: -24.0f,
        MoonAzimuthDeg: 145.0f,
        MoonIllumination: 0.85f);

    private static readonly GalleryLightingPresetInfo DuskPreset = new(
        Preset: GalleryTimePreset.Dusk,
        CliKey: "dusk",
        Label: "Golden Hour",
        ClockLabel: "18:45",
        SunElevationDeg: DuskElevationDeg,
        SunAzimuthDeg: 42.0f,
        MoonElevationDeg: 14.0f,
        MoonAzimuthDeg: -105.0f,
        MoonIllumination: 0.65f);

    private static readonly GalleryLightingPresetInfo NightPreset = new(
        Preset: GalleryTimePreset.Night,
        CliKey: "night",
        Label: "Night",
        ClockLabel: "23:30",
        SunElevationDeg: NightElevationDeg,
        SunAzimuthDeg: -45.0f,
        MoonElevationDeg: 30.0f,
        MoonAzimuthDeg: -135.0f,
        MoonIllumination: 0.92f);

    public static GalleryLightingPresetInfo GetLightingPreset(GalleryTimePreset preset) =>
        preset switch
        {
            GalleryTimePreset.Dusk => DuskPreset,
            GalleryTimePreset.Night => NightPreset,
            _ => MiddayPreset,
        };

    public static bool TryParseTimePreset(string? value, out GalleryTimePreset preset)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            preset = GalleryTimePreset.Midday;
            return false;
        }

        ReadOnlySpan<char> trimmed = value.AsSpan().Trim();
        if (trimmed.Equals("midday", StringComparison.OrdinalIgnoreCase)
            || trimmed.Equals("day", StringComparison.OrdinalIgnoreCase)
            || trimmed.Equals("noon", StringComparison.OrdinalIgnoreCase))
        {
            preset = GalleryTimePreset.Midday;
            return true;
        }

        if (trimmed.Equals("dusk", StringComparison.OrdinalIgnoreCase)
            || trimmed.Equals("golden", StringComparison.OrdinalIgnoreCase)
            || trimmed.Equals("golden-hour", StringComparison.OrdinalIgnoreCase)
            || trimmed.Equals("sunset", StringComparison.OrdinalIgnoreCase))
        {
            preset = GalleryTimePreset.Dusk;
            return true;
        }

        if (trimmed.Equals("night", StringComparison.OrdinalIgnoreCase))
        {
            preset = GalleryTimePreset.Night;
            return true;
        }

        preset = GalleryTimePreset.Midday;
        return false;
    }

    public static GalleryTimePreset ParseTimePresetOrDefault(string? value) =>
        TryParseTimePreset(value, out GalleryTimePreset preset)
            ? preset
            : GalleryTimePreset.Midday;

    /// <summary>
    /// Evaluates smooth, bounded, deterministic showroom waveforms for engine RPM, throttle,
    /// antisymmetric aileron/elevator/rudder sweeps, and radiator flap opening.
    /// Zero heap allocations.
    /// </summary>
    public static GalleryDemoState EvaluateDemoState(double timeSec, bool isJet)
    {
        double t = double.IsFinite(timeSec) ? timeSec : 0.0;
        // Keep phase bounded over long sessions while preserving C-infinity continuity.
        const double wrapPeriod = 3600.0;
        t %= wrapPeriod;
        if (t < 0.0)
        {
            t += wrapPeriod;
        }

        double powerWave = Math.Sin(t * (isJet ? 0.55 : 0.65));
        double throttle = Math.Clamp(0.76 + 0.16 * powerWave, 0.0, 1.0);
        double rpm = isJet
            ? 7000.0 + 1000.0 * powerWave
            : 2100.0 + 380.0 * powerWave;

        double aileron = Math.Clamp(0.78 * Math.Sin(t * 0.90), -1.0, 1.0);
        double elevator = Math.Clamp(0.65 * Math.Sin(t * 0.72 + 0.95), -1.0, 1.0);
        double rudder = Math.Clamp(0.72 * Math.Sin(t * 0.58 + 2.05), -1.0, 1.0);
        double radiator = Math.Clamp(0.62 + 0.34 * Math.Sin(t * 0.45 + 0.55), 0.0, 1.0);

        return new GalleryDemoState(
            Rpm: rpm,
            Throttle: throttle,
            Aileron: aileron,
            Elevator: elevator,
            Rudder: rudder,
            Radiator: radiator);
    }

    /// <summary>
    /// Smoothly maps landing-gear extension (<c>1.0</c> down .. <c>0.0</c> retracted) to the
    /// plinth elevation offset so retracted wheel wells and belly doors sit +2.2 m above the pad.
    /// Zero allocations.
    /// </summary>
    public static float ComputeGearRetractLiftMeters(double gearPosition)
    {
        double g = double.IsFinite(gearPosition) ? Math.Clamp(gearPosition, 0.0, 1.0) : 1.0;
        float retracted = (float)(1.0 - g);
        float smooth = retracted * retracted * (3.0f - 2.0f * retracted);
        return smooth * GearRetractLiftMeters;
    }

    public static (float YawDeg, float PitchDeg) ClampCockpitLookDegrees(float yawDeg, float pitchDeg)
    {
        float y = float.IsFinite(yawDeg)
            ? Math.Clamp(yawDeg, -CockpitYawLimitDeg, CockpitYawLimitDeg)
            : 0.0f;
        float p = float.IsFinite(pitchDeg)
            ? Math.Clamp(pitchDeg, CockpitPitchMinDeg, CockpitPitchMaxDeg)
            : 0.0f;
        return (y, p);
    }

    public static float ClampCockpitFovDegrees(float fovDeg) =>
        float.IsFinite(fovDeg)
            ? Math.Clamp(fovDeg, CockpitFovMinDeg, CockpitFovMaxDeg)
            : CockpitDefaultFovDeg;

    /// <summary>Parses raw <c>aircraft.json</c> text and formats its showroom specification card.</summary>
    public static GalleryAircraftSpecCard ParseAndFormatAircraftSpecCard(string aircraftJson)
    {
        if (string.IsNullOrWhiteSpace(aircraftJson))
        {
            throw new ArgumentException("aircraft.json text must not be empty.", nameof(aircraftJson));
        }

        AircraftDefinition definition = AircraftLoader.Parse(aircraftJson);
        return FormatAircraftSpecCard(definition);
    }

    /// <summary>
    /// Builds a clean, data-driven showroom specification summary directly from an
    /// <see cref="AircraftDefinition"/> with zero hardcoded aircraft tables.
    /// </summary>
    public static GalleryAircraftSpecCard FormatAircraftSpecCard(AircraftDefinition def)
    {
        ArgumentNullException.ThrowIfNull(def);

        string displayName = string.IsNullOrWhiteSpace(def.DisplayName) ? def.Id : def.DisplayName.Trim();
        string nation = FormatNationLabel(SpitfireCockpitMotionModel.GetNightLightingNation(def.Id));

        EngineDefinition[] units = def.EngineUnits;
        int engineCount = Math.Max(1, units.Length);
        bool isRocket = units.Length > 0 && units[0].IsRocket;
        bool isJet = units.Length > 0 && units[0].IsDirectThrust;
        string powerplantType = isRocket ? "Rocket" : isJet ? "Turbojet" : "Piston";

        string armament = FormatArmamentSummary(def.Weapons);

        return new GalleryAircraftSpecCard(
            Id: def.Id,
            DisplayName: displayName,
            Nation: nation,
            EngineCount: engineCount,
            PowerplantType: powerplantType,
            IsJet: isJet,
            WingSpanM: def.WingSpanM,
            LoadedMassKg: def.MassKg,
            WeaponBarrels: def.Weapons.Length,
            ArmamentSummary: armament);
    }

    private static string FormatNationLabel(SpitfireCockpitMotionModel.CockpitLightingNation nation) =>
        nation switch
        {
            SpitfireCockpitMotionModel.CockpitLightingNation.Raf => "RAF (United Kingdom)",
            SpitfireCockpitMotionModel.CockpitLightingNation.UsaAf => "USAAF (United States)",
            SpitfireCockpitMotionModel.CockpitLightingNation.Luftwaffe => "Luftwaffe (Germany)",
            SpitfireCockpitMotionModel.CockpitLightingNation.Vvs => "VVS (Soviet Union)",
            _ => "Allied",
        };

    private static string FormatArmamentSummary(WeaponDefinition[] weapons)
    {
        if (weapons is null || weapons.Length == 0)
        {
            return "None (fixed forward)";
        }

        var order = new List<string>(4);
        var counts = new Dictionary<string, int>(StringComparer.Ordinal);
        for (int i = 0; i < weapons.Length; i++)
        {
            string label = NormalizeWeaponLabel(weapons[i].Name);
            if (counts.TryGetValue(label, out int existing))
            {
                counts[label] = existing + 1;
            }
            else
            {
                order.Add(label);
                counts[label] = 1;
            }
        }

        var sb = new StringBuilder(48);
        for (int i = 0; i < order.Count; i++)
        {
            if (i > 0)
            {
                sb.Append(", ");
            }

            string key = order[i];
            sb.Append(counts[key]);
            sb.Append("x ");
            sb.Append(key);
        }

        return sb.ToString();
    }

    private static string NormalizeWeaponLabel(string? rawName)
    {
        if (string.IsNullOrWhiteSpace(rawName))
        {
            return "Gun";
        }

        // Strip parenthetical mount locations such as "(far left)" or "(inner left, synchronised)".
        int paren = rawName.IndexOf('(');
        string baseName = (paren >= 0 ? rawName[..paren] : rawName).Trim();
        if (baseName.Length == 0)
        {
            baseName = rawName.Trim();
        }

        if (baseName.Contains("MK 108", StringComparison.OrdinalIgnoreCase))
        {
            return "30 mm MK 108";
        }

        if (baseName.Contains("MG 151/20", StringComparison.OrdinalIgnoreCase))
        {
            return "20 mm MG 151/20";
        }

        if (baseName.Contains("MG 131", StringComparison.OrdinalIgnoreCase))
        {
            return "13 mm MG 131";
        }

        if (baseName.Contains(".50", StringComparison.OrdinalIgnoreCase))
        {
            return ".50 cal M2";
        }

        if (baseName.Contains(".303", StringComparison.OrdinalIgnoreCase))
        {
            return ".303 Browning";
        }

        if (baseName.Contains("Hispano", StringComparison.OrdinalIgnoreCase))
        {
            if (baseName.Contains("20 mm", StringComparison.OrdinalIgnoreCase)
                || baseName.Contains("20mm", StringComparison.OrdinalIgnoreCase))
            {
                // Normalize "Hispano M2 20 mm" -> "20 mm Hispano M2"
                string stripped = baseName
                    .Replace("20 mm", "", StringComparison.OrdinalIgnoreCase)
                    .Replace("20mm", "", StringComparison.OrdinalIgnoreCase)
                    .Trim();
                return stripped.Length > 0 ? $"20 mm {stripped}" : "20 mm Hispano";
            }

            return $"20 mm {baseName}";
        }

        return baseName;
    }
}
