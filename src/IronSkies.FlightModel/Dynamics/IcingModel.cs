using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>What an aircraft has against ice. Data of the aircraft (<c>icing</c> in <c>aircraft.json</c>).</summary>
/// <param name="WingBoots">Pneumatic boots on the leading edges of wing and tail.</param>
/// <param name="PropellerFluid">Anti-icing fluid for the propellers.</param>
public readonly record struct IceProtection(bool WingBoots, bool PropellerFluid);

/// <summary>Cloud water around the aircraft and the outside temperature; the default is dry, warm air.</summary>
public readonly record struct IcingConditions(double LiquidWaterGm3, double DropDiameterUm, double TemperatureC);

/// <summary>Ice on the airframe: clear and rime ice at the leading edges, and ice at the propeller.</summary>
public readonly record struct IceState(double ClearM, double RimeM, double PropellerM)
{
    public double WingM => ClearM + RimeM;
    public bool None => ClearM <= 0.0 && RimeM <= 0.0 && PropellerM <= 0.0;
}

/// <summary>What the ice does to the aerodynamics. The default means no ice.</summary>
public readonly record struct IceEffect(double DragShare, double LiftLoss, double StallShiftRad, double ThrustLoss);

/// <summary>
/// Ice growth, loss and effect (spec 0087). Fitted to three measured icing flights of a DHC-6 Twin Otter
/// (NASA, NTRS 19840005105); sources and estimates are in <c>docs/research/weather-flight-effects.md</c>.
/// </summary>
public static class IcingModel
{
    // Share of the cloud water in the way of the wing that freezes to it: 0.73 and 1.0 in the two flights
    // with clear ice. The change with speed and chord is an estimate.
    private const double Catch = 0.8, CatchSpeedMs = 67.0, CatchChordM = 1.98, CatchDropUm = 20.0;
    private const double ClearDensity = 917.0, RimeDensity = 600.0;
    private const double ClearAboveC = -5.0, RimeBelowC = -11.0;
    private const double Recovery = 0.85, AirHeat = 1_005.0;

    // Per ice thickness over wing chord.
    private const double ClearDrag = 27.0, RimeDrag = 4.0, ClearLift = 8.0, RimeLift = 2.0;
    private const double MaxDragShare = 1.2, MaxLiftLoss = 0.28;
    private const double MaxStallShiftRad = 8.0 * DeterministicMath.DegToRad;

    // Boots leave a rest between two strokes, and ice on everything that they do not cover.
    private const double BootRestM = 0.006, DragWithBoots = 0.6;

    private const double MeltMsPerC = 1e-4, SublimationMs = 1e-6; // estimates
    private const double PropellerCatch = 0.3, MaxPropellerM = 0.02, ThrustLossPerM = 8.0; // estimates

    /// <summary>Largest ice thickness that is followed.</summary>
    public const double MaxWingM = 0.10;

    /// <summary>Temperature at the leading edge: the air is warmed where it is stopped.</summary>
    public static double SurfaceTemperatureC(double airC, double airspeedMs) =>
        airC + Recovery * airspeedMs * airspeedMs / (2.0 * AirHeat);

    public static IceState Step(
        in IceState ice, in IcingConditions air, double airspeedMs, double chordM, in IceProtection protection, double dt)
    {
        double surfaceC = SurfaceTemperatureC(air.TemperatureC, airspeedMs);
        if (surfaceC >= 0.0)
        {
            double melted = MeltMsPerC * (1.0 + surfaceC) * dt;
            return new IceState(Less(ice.ClearM, melted), Less(ice.RimeM, melted), Less(ice.PropellerM, melted));
        }

        if (air.LiquidWaterGm3 <= 0.0)
        {
            double lost = SublimationMs * dt;
            return new IceState(Less(ice.ClearM, lost), Less(ice.RimeM, lost), Less(ice.PropellerM, lost));
        }

        double caught = Catch * DeterministicMath.Sqrt(DeterministicMath.Sqrt(
            airspeedMs / CatchSpeedMs * (CatchChordM / DeterministicMath.Max(chordM, 0.5))))
            * DeterministicMath.Clamp(air.DropDiameterUm / CatchDropUm, 0.3, 1.2);
        double freezing = DeterministicMath.Min(1.0, -surfaceC / 2.0);
        double kgM2 = DeterministicMath.Min(caught, 1.0) * freezing * air.LiquidWaterGm3 * 1e-3 * airspeedMs * dt;
        double clear = DeterministicMath.Clamp((air.TemperatureC - RimeBelowC) / (ClearAboveC - RimeBelowC), 0.0, 1.0);
        double room = ice.WingM < MaxWingM ? 1.0 : 0.0;
        double propeller = protection.PropellerFluid
            ? 0.0
            : DeterministicMath.Min(MaxPropellerM, ice.PropellerM + PropellerCatch * kgM2 / ClearDensity);
        return new IceState(
            ice.ClearM + room * kgM2 * clear / ClearDensity,
            ice.RimeM + room * kgM2 * (1.0 - clear) / RimeDensity,
            propeller);
    }

    public static IceEffect Effect(in IceState ice, double chordM, in IceProtection protection)
    {
        double chord = DeterministicMath.Max(chordM, 0.5);
        double clear = ice.ClearM / chord, rime = ice.RimeM / chord;
        double drag = ClearDrag * clear + RimeDrag * rime;
        if (protection.WingBoots)
        {
            drag *= DragWithBoots;
            double rest = ice.WingM > BootRestM ? BootRestM / ice.WingM : 1.0;
            (clear, rime) = (clear * rest, rime * rest);
        }

        double loss = DeterministicMath.Min(MaxLiftLoss, ClearLift * clear + RimeLift * rime);
        return new IceEffect(
            DeterministicMath.Min(MaxDragShare, drag), loss, MaxStallShiftRad * loss / MaxLiftLoss,
            ThrustLossPerM * ice.PropellerM);
    }

    private static double Less(double value, double by) => DeterministicMath.Max(0.0, value - by);
}
