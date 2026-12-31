using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game;

/// <summary>
/// Curated single-player quick-flight scenario identifiers.
/// <see cref="FreeFlight"/> preserves the pre-existing single-player behaviour bit-for-bit.
/// </summary>
public enum SingleMissionScenarioId
{
    FreeFlight = 0,
    Takeoff = 1,
    Approach = 2,
    BomberIntercept = 3,
    FighterSweep = 4,
    Duel = 5,
    Strike = 6,
}

/// <summary>
/// A curated airfield/theatre start preset offered for a single-player scenario.
/// Every <see cref="StartLocationId"/> corresponds to a verified entry in
/// <c>game/assets/airfields/airfields.json</c> and <c>game/assets/starts/start_locations.json</c>.
/// </summary>
public sealed record ScenarioAlternative(
    string StartLocationId,
    string Label,
    bool RequiresGlobe = false);

/// <summary>
/// Immutable data description of a single-player scenario, its default launch parameters,
/// and its curated airfield/theatre alternatives. Pure engine-free data.
/// </summary>
public sealed record SingleMissionScenarioSpec(
    SingleMissionScenarioId Id,
    string Key,
    string DisplayName,
    string Summary,
    string LaunchMission,
    bool AirborneOverride,
    bool ForceOnGround,
    double AltitudeAglMeters,
    double CruiseSpeedMs,
    bool UseApproachGeometry,
    int DefaultBandits,
    int DefaultWingmen,
    ScenarioAlternative[] Alternatives);

/// <summary>
/// Deterministic, zero-allocation final-approach spawn geometry aligned to a runway
/// centerline and heading. Coordinates are extended UTM Zone 30N local theatre metres
/// (matching both flat mode and round-Earth <c>--globe</c> initialisation).
/// </summary>
public readonly record struct FinalApproachSpawn(
    double EastMeters,
    double NorthMeters,
    double AltitudeMeters,
    double HeadingRad,
    double ForwardEast,
    double ForwardNorth,
    double ThresholdEastMeters,
    double ThresholdNorthMeters,
    double DistanceToThresholdMeters,
    double ApproachSpeedMs,
    double GearDown,
    double Flaps,
    double Throttle);

/// <summary>
/// Pure (engine-free) catalogue, CLI parser, approach airspeed estimator, and final-approach
/// geometry solver for the Single Player scenario and airfield-preset selector.
/// </summary>
public static class SingleMissionScenarioModel
{
    public const string DefaultKey = "free-flight";
    public const double StandardGravityMs2 = 9.80665;
    public const double SeaLevelAirDensityKgM3 = 1.225;
    public const double ApproachDistanceMeters = 6500.0;
    public const double ApproachAltitudeAglMeters = 430.0;
    public const double ApproachFlaps = 0.5;
    public const double ApproachGearDown = 1.0;
    public const double ApproachThrottle = 0.45;
    public const double ApproachSpeedFactor = 1.35;
    public const double MinApproachSpeedMs = 50.0;
    public const double MinLightAircraftApproachSpeedMs = 24.0;
    public const double MaxApproachSpeedMs = 76.0;

    /// <summary>Default stabilized final-approach flight-path angle in radians (~ −3.8°).</summary>
    public static double ApproachGlideslopeRad =>
        -DeterministicMath.Atan2(ApproachAltitudeAglMeters, ApproachDistanceMeters);

    /// <summary>
    /// Safe flight-path angle in radians for a final approach started at <paramref name="aglMeters"/>.
    /// Preserves <see cref="ApproachGlideslopeRad"/> near the default 430 m approach and flattens
    /// safely to level flight above 1,200 m so custom high-altitude starts never dive steeply.
    /// </summary>
    public static double ComputeApproachGlideslopeRad(double aglMeters)
    {
        if (!double.IsFinite(aglMeters)
            || DeterministicMath.Abs(aglMeters - ApproachAltitudeAglMeters) <= 100.0)
        {
            return ApproachGlideslopeRad;
        }

        if (aglMeters > 1200.0)
        {
            return 0.0;
        }

        double raw = -DeterministicMath.Atan2(
            DeterministicMath.Max(aglMeters, 50.0), ApproachDistanceMeters);
        return DeterministicMath.Clamp(raw, -6.0 * DeterministicMath.DegToRad, -2.0 * DeterministicMath.DegToRad);
    }

    private static readonly ScenarioAlternative[] StandardAirfieldAlternatives =
    {
        new("airfield", "Normandy — Carpiquet ALG (PSP)"),
        new("raf-biggin-hill", "RAF Biggin Hill (Concrete Class A)"),
        new("raf-tangmere", "RAF Tangmere (Forward Grass Strip)"),
        new("caen-carpiquet", "Caen-Carpiquet (Luftwaffe Fliegerhorst)"),
        new("munich-riem", "Munich-Riem (Alpine Fliegerhorst)"),
        new("airfield-el-alamein-lg104", "El Alamein LG-104 (Desert ALG · Globe)", RequiresGlobe: true),
    };

    private static readonly ScenarioAlternative[] StrikeAirfieldAlternatives =
    {
        new("airfield", "Normandy — Carpiquet ALG"),
        new("caen-carpiquet", "Caen-Carpiquet (Fliegerhorst)"),
        new("raf-tangmere", "RAF Tangmere (Forward Grass Strip)"),
        new("abbeville-drucat", "Abbeville-Drucat (Fliegerhorst)"),
    };

    public static readonly SingleMissionScenarioSpec[] All =
    {
        new(
            Id: SingleMissionScenarioId.FreeFlight,
            Key: "free-flight",
            DisplayName: "Free Flight",
            Summary: "Standard start — runway spawn at airfields or airborne over cities and landmarks",
            LaunchMission: "",
            AirborneOverride: false,
            ForceOnGround: false,
            AltitudeAglMeters: 0.0,
            CruiseSpeedMs: 120.0,
            UseApproachGeometry: false,
            DefaultBandits: 1,
            DefaultWingmen: 2,
            Alternatives: StandardAirfieldAlternatives),
        new(
            Id: SingleMissionScenarioId.Takeoff,
            Key: "takeoff",
            DisplayName: "Take-off",
            Summary: "Parked on runway threshold, gear down, clear skies — ready for takeoff roll",
            LaunchMission: "",
            AirborneOverride: false,
            ForceOnGround: true,
            AltitudeAglMeters: 0.0,
            CruiseSpeedMs: 0.0,
            UseApproachGeometry: false,
            DefaultBandits: 0,
            DefaultWingmen: 0,
            Alternatives: StandardAirfieldAlternatives),
        new(
            Id: SingleMissionScenarioId.Approach,
            Key: "approach",
            DisplayName: "Airfield Approach",
            Summary: "6.5 km final approach at 430 m AGL, gear down, approach flaps, aligned with runway",
            LaunchMission: "",
            AirborneOverride: true,
            ForceOnGround: false,
            AltitudeAglMeters: ApproachAltitudeAglMeters,
            CruiseSpeedMs: 58.0,
            UseApproachGeometry: true,
            DefaultBandits: 0,
            DefaultWingmen: 0,
            Alternatives: StandardAirfieldAlternatives),
        new(
            Id: SingleMissionScenarioId.BomberIntercept,
            Key: "bomber-intercept",
            DisplayName: "Bomber Intercept",
            Summary: "Airborne at 2,200 m AGL — intercept 3 approaching enemy bombers with escort & wingmen",
            LaunchMission: "bombers",
            AirborneOverride: true,
            ForceOnGround: false,
            AltitudeAglMeters: 2200.0,
            CruiseSpeedMs: 120.0,
            UseApproachGeometry: false,
            DefaultBandits: 1,
            DefaultWingmen: 2,
            Alternatives: StandardAirfieldAlternatives),
        new(
            Id: SingleMissionScenarioId.FighterSweep,
            Key: "fighter-sweep",
            DisplayName: "Fighter Sweep (2v2)",
            Summary: "Airborne at 1,500 m AGL — 2v2 fighter engagement with friendly wingman",
            LaunchMission: "hunt",
            AirborneOverride: true,
            ForceOnGround: false,
            AltitudeAglMeters: 1500.0,
            CruiseSpeedMs: 120.0,
            UseApproachGeometry: false,
            DefaultBandits: 2,
            DefaultWingmen: 1,
            Alternatives: StandardAirfieldAlternatives),
        new(
            Id: SingleMissionScenarioId.Duel,
            Key: "duel",
            DisplayName: "Fighter Duel (1v1)",
            Summary: "Head-on 1v1 fighter duel at 1,500 m AGL — no wingmen",
            LaunchMission: "duel",
            AirborneOverride: true,
            ForceOnGround: false,
            AltitudeAglMeters: 1500.0,
            CruiseSpeedMs: 120.0,
            UseApproachGeometry: false,
            DefaultBandits: 1,
            DefaultWingmen: 0,
            Alternatives: StandardAirfieldAlternatives),
        new(
            Id: SingleMissionScenarioId.Strike,
            Key: "strike",
            DisplayName: "Ground Attack (Supply Strike)",
            Summary: "Low-level 300 m AGL ingress against enemy supply dump with fighter cover",
            LaunchMission: "strike",
            AirborneOverride: true,
            ForceOnGround: false,
            AltitudeAglMeters: 300.0,
            CruiseSpeedMs: 95.0,
            UseApproachGeometry: false,
            DefaultBandits: 2,
            DefaultWingmen: 2,
            Alternatives: StrikeAirfieldAlternatives),
    };

    public static SingleMissionScenarioSpec Default => All[0];

    public static SingleMissionScenarioSpec Get(SingleMissionScenarioId id)
    {
        int index = (int)id;
        return index >= 0 && index < All.Length ? All[index] : Default;
    }

    /// <summary>Returns the canonical localization key for a scenario's display name.</summary>
    public static string GetDisplayNameKey(SingleMissionScenarioSpec spec) =>
        $"single.scenario.{spec.Key}.name";

    /// <summary>Returns the canonical localization key for a scenario's display name.</summary>
    public static string GetDisplayNameKey(SingleMissionScenarioId id) =>
        GetDisplayNameKey(Get(id));

    /// <summary>Returns the canonical localization key for a scenario's one-line summary.</summary>
    public static string GetSummaryKey(SingleMissionScenarioSpec spec) =>
        $"single.scenario.{spec.Key}.summary";

    /// <summary>Returns the canonical localization key for a scenario's one-line summary.</summary>
    public static string GetSummaryKey(SingleMissionScenarioId id) =>
        GetSummaryKey(Get(id));

    /// <summary>
    /// Parses a scenario key (case-insensitive, trimmed). Supports canonical CLI keys
    /// (<c>free-flight</c>, <c>takeoff</c>, <c>approach</c>, <c>bomber-intercept</c>,
    /// <c>fighter-sweep</c>, <c>duel</c>, <c>strike</c>) and common aliases.
    /// </summary>
    public static bool TryParse(string? value, out SingleMissionScenarioSpec spec)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            spec = Default;
            return false;
        }

        string key = value.Trim();
        for (int i = 0; i < All.Length; i++)
        {
            if (string.Equals(All[i].Key, key, StringComparison.OrdinalIgnoreCase))
            {
                spec = All[i];
                return true;
            }
        }

        if (string.Equals(key, "take-off", StringComparison.OrdinalIgnoreCase))
        {
            spec = Get(SingleMissionScenarioId.Takeoff);
            return true;
        }

        if (string.Equals(key, "final-approach", StringComparison.OrdinalIgnoreCase)
            || string.Equals(key, "landing", StringComparison.OrdinalIgnoreCase))
        {
            spec = Get(SingleMissionScenarioId.Approach);
            return true;
        }

        if (string.Equals(key, "bombers", StringComparison.OrdinalIgnoreCase))
        {
            spec = Get(SingleMissionScenarioId.BomberIntercept);
            return true;
        }

        if (string.Equals(key, "hunt", StringComparison.OrdinalIgnoreCase)
            || string.Equals(key, "sweep", StringComparison.OrdinalIgnoreCase))
        {
            spec = Get(SingleMissionScenarioId.FighterSweep);
            return true;
        }

        if (string.Equals(key, "ground-attack", StringComparison.OrdinalIgnoreCase)
            || string.Equals(key, "supply-strike", StringComparison.OrdinalIgnoreCase))
        {
            spec = Get(SingleMissionScenarioId.Strike);
            return true;
        }

        spec = Default;
        return false;
    }

    /// <summary>Resolves a scenario key, falling back to <see cref="Default"/> (<c>free-flight</c>).</summary>
    public static SingleMissionScenarioSpec Resolve(string? value) =>
        TryParse(value, out SingleMissionScenarioSpec spec) ? spec : Default;

    /// <summary>
    /// Extracts the <c>--scenario &lt;id&gt;</c> (or <c>--scenario=&lt;id&gt;</c>) value from CLI args,
    /// or returns <c>null</c> when not present.
    /// </summary>
    public static string? ParseCliScenario(IReadOnlyList<string> args)
    {
        if (args is null)
        {
            return null;
        }

        for (int i = 0; i < args.Count; i++)
        {
            string arg = args[i];
            if (string.Equals(arg, "--scenario", StringComparison.Ordinal) && i + 1 < args.Count)
            {
                return args[i + 1];
            }

            const string prefix = "--scenario=";
            if (arg.StartsWith(prefix, StringComparison.Ordinal) && arg.Length > prefix.Length)
            {
                return arg.Substring(prefix.Length);
            }
        }

        return null;
    }

    /// <summary>
    /// Finds the index of <paramref name="startLocationId"/> within <paramref name="spec"/>'s
    /// curated alternatives, or -1 if the location is not in the curated list.
    /// </summary>
    public static int FindAlternativeIndex(SingleMissionScenarioSpec spec, string? startLocationId)
    {
        if (string.IsNullOrWhiteSpace(startLocationId))
        {
            return -1;
        }

        ScenarioAlternative[] alternatives = spec.Alternatives;
        for (int i = 0; i < alternatives.Length; i++)
        {
            if (string.Equals(alternatives[i].StartLocationId, startLocationId, StringComparison.OrdinalIgnoreCase))
            {
                return i;
            }
        }

        return -1;
    }

    /// <summary>
    /// Computes the flapped 1-g sea-level stall speed (m/s) for <paramref name="definition"/>
    /// at <paramref name="flaps"/> deflection. Deterministic and zero-allocation.
    /// </summary>
    public static double ComputeFlappedStallSpeedMs(
        AircraftDefinition definition,
        double flaps = ApproachFlaps)
    {
        double clampedFlaps = DeterministicMath.Clamp(flaps, 0.0, 1.0);
        double clMax = definition.Cl0
            + definition.ClAlphaPerRad * definition.AlphaStallRad
            + definition.ClFlapsPerUnit * clampedFlaps;

        if (definition.Table is not null)
        {
            double tableCl = AeroModel.LiftCoefficient(
                definition, definition.AlphaStallRad, elevator: 0.0, flaps: clampedFlaps);
            if (double.IsFinite(tableCl) && tableCl > 0.2)
            {
                clMax = tableCl;
            }
        }

        if (!double.IsFinite(clMax) || clMax < 0.4)
        {
            clMax = 1.2;
        }

        double massKg = double.IsFinite(definition.MassKg) && definition.MassKg > 100.0
            ? definition.MassKg
            : 3400.0;
        double wingAreaM2 = double.IsFinite(definition.WingAreaM2) && definition.WingAreaM2 > 1.0
            ? definition.WingAreaM2
            : 22.5;

        double vSq = (2.0 * massKg * StandardGravityMs2)
            / (SeaLevelAirDensityKgM3 * wingAreaM2 * clMax);
        return DeterministicMath.Sqrt(vSq);
    }

    /// <summary>
    /// Computes the minimum approach airspeed (m/s) at which the aircraft's elevator trim
    /// retains nose-up authority with flaps and gear deployed (no trim saturation).
    /// Deterministic and zero-allocation.
    /// </summary>
    private static double ComputeTrimmableApproachFloorMs(
        AircraftDefinition definition,
        double flaps = ApproachFlaps,
        double gear = ApproachGearDown)
    {
        if (!definition.Trim.Elevator
            || definition.CmElevatorPerRad <= 0.0
            || definition.TrimElevatorAuthority <= 0.0)
        {
            return 0.0;
        }

        double clampedFlaps = DeterministicMath.Clamp(flaps, 0.0, 1.0);
        double clampedGear = DeterministicMath.Clamp(gear, 0.0, 1.0);
        double elevAtTrim = DeterministicMath.Clamp(
            0.90 * definition.TrimElevatorAuthority + definition.FixedElevatorTabBias,
            -1.0,
            1.0);

        double lo = 0.0;
        double hi = DeterministicMath.Max(0.08, definition.AlphaStallRad * 0.85);
        double cmLo = AeroModel.PitchMomentCoefficient(
            definition, lo, elevAtTrim, 0.0, 0.0, 0.0, clampedFlaps, clampedGear);
        if (!double.IsFinite(cmLo) || cmLo <= 0.0)
        {
            return 0.0;
        }

        double cmHi = AeroModel.PitchMomentCoefficient(
            definition, hi, elevAtTrim, 0.0, 0.0, 0.0, clampedFlaps, clampedGear);
        double alphaTrim;
        if (double.IsFinite(cmHi) && cmHi >= 0.0)
        {
            alphaTrim = hi;
        }
        else
        {
            for (int i = 0; i < 12; i++)
            {
                double mid = 0.5 * (lo + hi);
                double cmMid = AeroModel.PitchMomentCoefficient(
                    definition, mid, elevAtTrim, 0.0, 0.0, 0.0, clampedFlaps, clampedGear);
                if (cmMid >= 0.0)
                {
                    lo = mid;
                }
                else
                {
                    hi = mid;
                }
            }

            alphaTrim = lo;
        }

        double clTrim = AeroModel.LiftCoefficient(definition, alphaTrim, elevAtTrim, clampedFlaps);
        if (!double.IsFinite(clTrim) || clTrim < 0.3)
        {
            return 0.0;
        }

        double massKg = double.IsFinite(definition.MassKg) && definition.MassKg > 100.0
            ? definition.MassKg
            : 3400.0;
        double wingAreaM2 = double.IsFinite(definition.WingAreaM2) && definition.WingAreaM2 > 1.0
            ? definition.WingAreaM2
            : 22.5;
        // Use 430 m AGL density (~1.175 kg/m³) so approach trim stays unsaturated at spawn altitude.
        const double approachDensityKgM3 = 1.175;
        double vSq = (2.0 * massKg * StandardGravityMs2)
            / (approachDensityKgM3 * wingAreaM2 * clTrim);
        return DeterministicMath.Sqrt(vSq);
    }

    /// <summary>
    /// Computes the stabilized final-approach spawn airspeed (m/s) for <paramref name="definition"/>:
    /// <c>max(1.35 × V_stall(flaps=0.5), V_trim_floor)</c>, clamped safely to <c>[50, 76] m/s</c>.
    /// Deterministic and zero-allocation.
    /// </summary>
    public static double ComputeApproachSpeedMs(AircraftDefinition definition)
    {
        double stallMs = ComputeFlappedStallSpeedMs(definition, ApproachFlaps);
        double trimFloorMs = ComputeTrimmableApproachFloorMs(
            definition, ApproachFlaps, ApproachGearDown);
        double targetMs = DeterministicMath.Max(stallMs * ApproachSpeedFactor, trimFloorMs);
        double minApproach = definition.VneIasMs < 80.0
            ? MinLightAircraftApproachSpeedMs
            : MinApproachSpeedMs;
        return DeterministicMath.Clamp(
            targetMs,
            minApproach,
            MaxApproachSpeedMs);
    }

    /// <summary>
    /// Computes an aircraft-appropriate airborne spawn speed (m/s) for a non-approach
    /// single-player scenario. Turbojets spawn fast enough to keep axial compressors
    /// cleanly above the 6,000 RPM stall zone, rockets spawn at interceptor speed, and
    /// slower heavy bombers stay comfortably below their level Vmax so auto-trim never
    /// pins throttle at 95%. Deterministic and zero-allocation.
    /// </summary>
    public static double ComputeAirborneSpawnSpeedMs(
        SingleMissionScenarioSpec scenario,
        AircraftDefinition definition)
    {
        double baseSpeed = scenario.CruiseSpeedMs > 10.0 ? scenario.CruiseSpeedMs : 120.0;
        EngineDefinition[] units = definition.EngineUnits;
        bool isJet = false;
        bool isRocket = false;
        double totalPowerW = 0.0;
        for (int i = 0; i < units.Length; i++)
        {
            if (units[i].IsJet)
            {
                isJet = true;
            }
            else if (units[i].IsRocket)
            {
                isRocket = true;
            }
            else
            {
                totalPowerW += units[i].Gearbox?.PowerWattsAt(scenario.AltitudeAglMeters, 0.86)
                    ?? units[i].EnginePower?.PowerWattsAt(scenario.AltitudeAglMeters)
                    ?? units[i].MaxStaticThrustN * 120.0;
            }
        }

        if (isJet)
        {
            return 180.0;
        }

        if (isRocket)
        {
            return scenario.Id == SingleMissionScenarioId.Strike ? 155.0 : 175.0;
        }

        double cd0 = DeterministicMath.Max(definition.Cd0, 0.015);
        double area = DeterministicMath.Max(definition.WingAreaM2, 5.0);
        double rho = scenario.AltitudeAglMeters > 1000.0 ? 1.058 : 1.190;
        double vEstMax = System.Math.Cbrt(
            DeterministicMath.Max((0.78 * totalPowerW) / (0.5 * rho * area * cd0), 1.0));
        double cruiseFrac = definition.Era == IronSkies.FlightModel.Combat.AircraftEra.Ww1 ? 0.70 : 0.82;
        double safeCruiseCap = DeterministicMath.Max(ComputeApproachSpeedMs(definition) * 1.25, vEstMax * cruiseFrac);
        if (definition.VneIasMs > 0.0)
        {
            safeCruiseCap = DeterministicMath.Min(safeCruiseCap, definition.VneIasMs * 0.80);
        }
        return DeterministicMath.Min(baseSpeed, safeCruiseCap);
    }

    /// <summary>
    /// Altitude-aware airborne spawn speed (m/s TAS) for <paramref name="altitudeMslMeters"/> using
    /// real ISA density so spawns from 20 m to 12,000 m stay comfortably above clean stall speed
    /// and below structural Vne across the entire fleet. Deterministic and zero-allocation.
    /// </summary>
    public static double ComputeAirborneSpawnSpeedMs(
        SingleMissionScenarioSpec scenario,
        AircraftDefinition definition,
        double altitudeMslMeters)
    {
        if (!double.IsFinite(altitudeMslMeters) || altitudeMslMeters <= 2500.0)
        {
            return ComputeAirborneSpawnSpeedMs(scenario, definition);
        }

        double altM = DeterministicMath.Clamp(altitudeMslMeters, 0.0, 14_000.0);
        double rho = DeterministicMath.Max(Isa.Sample(altM).DensityKgM3, 0.22);
        double densityRatio = rho / SeaLevelAirDensityKgM3;
        double tasScale = DeterministicMath.Sqrt(SeaLevelAirDensityKgM3 / rho);

        double cleanStallSl = ComputeFlappedStallSpeedMs(definition, flaps: 0.0);
        double minSafeFloor = definition.VneIasMs > 0.0 && definition.VneIasMs < 80.0 ? 28.0 : 60.0;
        double minSafeTas = DeterministicMath.Max(cleanStallSl * 1.45 * tasScale, minSafeFloor);
        double maxSafeTas = definition.VneIasMs > 50.0
            ? definition.VneIasMs * 0.80 * tasScale
            : 250.0;
        if (maxSafeTas < minSafeTas)
        {
            maxSafeTas = minSafeTas;
        }

        EngineDefinition[] units = definition.EngineUnits;
        bool isJet = false;
        bool isRocket = false;
        double totalPowerW = 0.0;
        for (int i = 0; i < units.Length; i++)
        {
            if (units[i].IsJet)
            {
                isJet = true;
            }
            else if (units[i].IsRocket)
            {
                isRocket = true;
            }
            else
            {
                totalPowerW += units[i].Gearbox?.PowerWattsAt(altM, densityRatio)
                    ?? units[i].EnginePower?.PowerWattsAt(altM)
                    ?? units[i].MaxStaticThrustN * 120.0;
            }
        }

        if (isJet)
        {
            return DeterministicMath.Clamp(180.0 * DeterministicMath.Clamp(tasScale, 1.0, 1.35), minSafeTas, maxSafeTas);
        }

        if (isRocket)
        {
            double rocketBase = scenario.Id == SingleMissionScenarioId.Strike ? 155.0 : 175.0;
            return DeterministicMath.Clamp(rocketBase * DeterministicMath.Clamp(tasScale, 1.0, 1.35), minSafeTas, maxSafeTas);
        }

        double baseSpeed = (scenario.CruiseSpeedMs > 10.0 ? scenario.CruiseSpeedMs : 120.0)
            * DeterministicMath.Clamp(tasScale, 1.0, 1.45);
        double cd0 = DeterministicMath.Max(definition.Cd0, 0.015);
        double area = DeterministicMath.Max(definition.WingAreaM2, 5.0);
        double vEstMax = System.Math.Cbrt(
            DeterministicMath.Max((0.78 * totalPowerW) / (0.5 * rho * area * cd0), 1.0));
        double safeCruiseCap = DeterministicMath.Max(minSafeTas, vEstMax * 0.85);
        return DeterministicMath.Clamp(
            DeterministicMath.Min(baseSpeed, safeCruiseCap),
            minSafeTas,
            maxSafeTas);
    }

    /// <summary>
    /// Computes a stabilized final-approach spawn point <paramref name="distanceMeters"/> before
    /// the runway threshold at <paramref name="aglMeters"/> above <paramref name="groundHeightMeters"/>,
    /// aligned directly along <paramref name="headingRad"/> facing toward the runway.
    /// Deterministic and zero-allocation.
    /// </summary>
    public static FinalApproachSpawn ComputeFinalApproachSpawn(
        double thresholdEastMeters,
        double thresholdNorthMeters,
        double headingRad,
        double groundHeightMeters,
        double approachSpeedMs,
        double distanceMeters = ApproachDistanceMeters,
        double aglMeters = ApproachAltitudeAglMeters)
    {
        double fwdE = DeterministicMath.Sin(headingRad);
        double fwdN = DeterministicMath.Cos(headingRad);
        double east = thresholdEastMeters - distanceMeters * fwdE;
        double north = thresholdNorthMeters - distanceMeters * fwdN;
        double altitude = groundHeightMeters + aglMeters;
        double clampedSpeed = DeterministicMath.Clamp(approachSpeedMs, MinLightAircraftApproachSpeedMs, MaxApproachSpeedMs);

        return new FinalApproachSpawn(
            EastMeters: east,
            NorthMeters: north,
            AltitudeMeters: altitude,
            HeadingRad: headingRad,
            ForwardEast: fwdE,
            ForwardNorth: fwdN,
            ThresholdEastMeters: thresholdEastMeters,
            ThresholdNorthMeters: thresholdNorthMeters,
            DistanceToThresholdMeters: distanceMeters,
            ApproachSpeedMs: clampedSpeed,
            GearDown: ApproachGearDown,
            Flaps: ApproachFlaps,
            Throttle: ApproachThrottle);
    }

    /// <summary>
    /// Computes a stabilized final-approach spawn aligned to the resolved runway
    /// <paramref name="airfield"/>'s approach threshold (<c>along = 0</c>) and grid heading.
    /// Works identically in flat UTM Zone 30N and round-Earth <c>--globe</c> modes.
    /// Deterministic and zero-allocation.
    /// </summary>
    public static FinalApproachSpawn ComputeFinalApproachSpawn(
        in AirfieldPlacementSpec airfield,
        double groundHeightMeters,
        AircraftDefinition definition,
        double distanceMeters = ApproachDistanceMeters,
        double aglMeters = ApproachAltitudeAglMeters)
    {
        double halfLength = airfield.LengthMeters * 0.5;
        double thresholdEast = airfield.CenterEast - halfLength * airfield.FwdE;
        double thresholdNorth = airfield.CenterNorth - halfLength * airfield.FwdN;
        double approachSpeedMs = ComputeApproachSpeedMs(definition);

        return ComputeFinalApproachSpawn(
            thresholdEast,
            thresholdNorth,
            airfield.GridHeadingRad,
            groundHeightMeters,
            approachSpeedMs,
            distanceMeters,
            aglMeters);
    }

    /// <summary>
    /// Finds the airfield matching <paramref name="airfieldId"/> in <paramref name="registered"/>,
    /// or falls back to the nearest airfield to (<paramref name="fallbackEast"/>, <paramref name="fallbackNorth"/>)
    /// when the start location is not an airfield. Zero-allocation.
    /// </summary>
    public static bool TryResolveApproachAirfield(
        AirfieldPlacementSpec[] registered,
        string? airfieldId,
        double fallbackEast,
        double fallbackNorth,
        out AirfieldPlacementSpec resolved)
    {
        if (registered is null || registered.Length == 0)
        {
            resolved = AirfieldCatalog.DefaultNormandyPlacement;
            return false;
        }

        if (!string.IsNullOrWhiteSpace(airfieldId))
        {
            for (int i = 0; i < registered.Length; i++)
            {
                if (string.Equals(registered[i].Id, airfieldId, StringComparison.OrdinalIgnoreCase))
                {
                    resolved = registered[i];
                    return true;
                }
            }
        }

        int bestIdx = 0;
        double bestDistSq = AirfieldCatalog.DistanceSquaredFlat(in registered[0], fallbackEast, fallbackNorth);
        for (int i = 1; i < registered.Length; i++)
        {
            double distSq = AirfieldCatalog.DistanceSquaredFlat(in registered[i], fallbackEast, fallbackNorth);
            if (distSq < bestDistSq)
            {
                bestDistSq = distSq;
                bestIdx = i;
            }
        }

        resolved = registered[bestIdx];
        return true;
    }
}
