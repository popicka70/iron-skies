using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    /// <summary>Configured chemical engine-bay extinguishing agent class (Spec 0159 / Spec 0160).</summary>
    public ExtinguisherType ExtinguisherType => AirframeDamage.ExtinguisherType;

    /// <summary>True on late Soviet aircraft equipped with exhaust-gas fuel tank ullage inerting (Spec 0159).</summary>
    public bool HasUllageInerting => AirframeDamage.HasUllageInerting;

    /// <summary>Ammunition propellant chemistry governing thermal cook-off threshold (Spec 0159).</summary>
    public AmmoPropellantType AmmoPropellantType => AirframeDamage.AmmoPropellantType;

    /// <summary>Remaining finite chemical extinguisher charges on engine <paramref name="index"/> (Spec 0159 / Spec 0160).</summary>
    public byte EngineExtinguisherChargesAt(int index) =>
        AirframeDamage.EngineExtinguisherChargesAt(ClampEngineIndex(index));

    /// <summary>Remaining active chemical extinguisher burst duration (s) on engine <paramref name="index"/> (Spec 0159 / Spec 0160).</summary>
    public double EngineExtinguisherActiveSecondsAt(int index) =>
        AirframeDamage.EngineExtinguisherActiveSecondsAt(ClampEngineIndex(index));

    /// <summary>Bitmask (bits 0..3) of engines currently discharging chemical extinguishing agent (Spec 0159 / Spec 0160).</summary>
    public byte EngineExtinguisherActiveMask => AirframeDamage.EngineExtinguisherActiveMask;

    /// <summary>Active fire class on engine bay <paramref name="index"/> (Spec 0159 / Spec 0160).</summary>
    public FireClass EngineFireClassAt(int index) =>
        AirframeDamage.EngineFireClassAt(ClampEngineIndex(index));

    /// <summary>Active fire class on fuel zone <paramref name="zone"/> (0=Main, 1=WingL, 2=WingR; Spec 0159 / Spec 0160).</summary>
    public FireClass ZoneFireClassAt(int zone) =>
        AirframeDamage.ZoneFireClassAt(zone);

    /// <summary>Current lumped-capacitance wing spar temperature (°C) for wing side (0=L, 1=R; Spec 0159 / Spec 0160).</summary>
    public double SparTemperatureC(int side) => AirframeDamage.SparTemperatureC(side);

    /// <summary>Peak historical wing spar temperature (°C) for wing side (0=L, 1=R; Spec 0159 / Spec 0160).</summary>
    public double SparMaxTemperatureC(int side) => AirframeDamage.SparMaxTemperatureC(side);

    /// <summary>Remaining steel/asbestos firewall integrity (0..1) behind engine <paramref name="index"/> (Spec 0159 / Spec 0160).</summary>
    public double FirewallIntegrityAt(int index) =>
        AirframeDamage.FirewallIntegrityAt(ClampEngineIndex(index));

    /// <summary>Current firewall temperature (°C) behind engine <paramref name="index"/> (Spec 0159 / Spec 0160).</summary>
    public double FirewallTemperatureC(int index) =>
        AirframeDamage.FirewallTemperatureC(ClampEngineIndex(index));

    /// <summary>Current cockpit interior air temperature (°C) (Spec 0159 / Spec 0160).</summary>
    public double CockpitTemperatureC => AirframeDamage.CockpitTemperatureC;

    /// <summary>Current ammunition bay temperature (°C) for bank (0=L, 1=R, 2=Nose; Spec 0159 / Spec 0160).</summary>
    public double AmmoBankTemperatureC(int bank) => AirframeDamage.AmmoBankTemperatureC(bank);

    /// <summary>Burned-off fabric skin fraction (0..1) on wing side (0=L, 1=R) for GeodeticFabric airframes (Spec 0159 / Spec 0160).</summary>
    public double FabricBurnFraction(int side) => AirframeDamage.FabricBurnFraction(side);

    /// <summary>
    /// Manually discharges one finite chemical extinguisher bottle on engine <paramref name="index"/> (Spec 0159).
    /// Returns false on aircraft without extinguishers or when no bottle is available.
    /// </summary>
    public bool TriggerEngineExtinguisher(int index) =>
        AirframeDamage.TriggerEngineExtinguisher(ClampEngineIndex(index));

    private void StepFireSystemsPreStep(in Controls c, double dt, in AtmosphereSample preAtm)
    {
        double ambTempC = preAtm.TemperatureK - 273.15;
        AirframeDamage.AmbientPressureKpa = preAtm.PressurePa * 0.001;
        AirframeDamage.AmbientTempC = ambTempC;

        if (AirframeDamage.IsIntact && c.EngineExtinguishMask == 0)
        {
            return;
        }

        Vec3 airVelBody = State.Orientation.InverseRotate(State.VelocityEnu - WindVelocityEnu);
        double airspeed = airVelBody.Length;
        double iasMs = airspeed * DeterministicMath.Sqrt(DeterministicMath.Max(0.0, preAtm.DensityRatio));
        double betaRad = 0.0;
        if (airspeed > MinSpeedForAero)
        {
            double horizontal = DeterministicMath.Sqrt(airVelBody.X * airVelBody.X + airVelBody.Z * airVelBody.Z);
            betaRad = DeterministicMath.Atan2(airVelBody.Y, horizontal);
        }

        byte featheredMask = 0;
        byte fuelCutMask = 0;
        byte windmillingMask = 0;
        double cowl0 = c.Radiator, cowl1 = c.Radiator, cowl2 = c.Radiator, cowl3 = c.Radiator;
        double exh0 = ambTempC, exh1 = ambTempC, exh2 = ambTempC, exh3 = ambTempC;
        double oilP0 = 0.0, oilP1 = 0.0, oilP2 = 0.0, oilP3 = 0.0;

        int engCount = System.Math.Min(_engineModels.Length, AirframeDamageState.MaxEngines);
        for (int i = 0; i < engCount; i++)
        {
            IEngineModel model = _engineModels[i];
            ResolveEngineStepControls(i, in c, out double throttle, out double mixture, out double radiator);

            bool feathered = model.Feathered;
            bool shutoff = (c.FuelShutoffMask & (1 << i)) != 0;
            bool mixIdleCutoff = !model.IsJet && !model.IsRocket && mixture <= 0.10;
            bool jetClosed = (model.IsJet || model.IsRocket) && (!model.IgnitionEnabled || throttle <= 0.01);
            bool fuelCut = shutoff || !model.IgnitionEnabled || mixIdleCutoff || jetClosed || model.FuelStarved;

            if (feathered)
            {
                featheredMask |= (byte)(1 << i);
            }
            if (fuelCut)
            {
                fuelCutMask |= (byte)(1 << i);
            }
            if (model.Windmilling)
            {
                windmillingMask |= (byte)(1 << i);
            }

            double exhC = EstimateEngineExhaustTempC(i, model, ambTempC);
            double oilPsi = model.OilPressurePsi;
            if (i == 0) { cowl0 = radiator; exh0 = exhC; oilP0 = oilPsi; }
            else if (i == 1) { cowl1 = radiator; exh1 = exhC; oilP1 = oilPsi; }
            else if (i == 2) { cowl2 = radiator; exh2 = exhC; oilP2 = oilPsi; }
            else { cowl3 = radiator; exh3 = exhC; oilP3 = oilPsi; }
        }

        FireFlightContext ctx = new(
            ambientPressurePa: preAtm.PressurePa,
            ambientTempC: ambTempC,
            airDensityRatio: preAtm.DensityRatio,
            iasMs: iasMs,
            betaRad: betaRad,
            remainingFuelKg: State.FuelKg,
            extinguishPressed: c.Extinguish,
            engineExtinguishMask: c.EngineExtinguishMask,
            fuelShutoffMask: c.FuelShutoffMask,
            engineFeatheredMask: featheredMask,
            engineFuelCutMask: fuelCutMask,
            engineWindmillingMask: windmillingMask,
            cowlOpen0: cowl0,
            cowlOpen1: cowl1,
            cowlOpen2: cowl2,
            cowlOpen3: cowl3,
            exhaustTempC0: exh0,
            exhaustTempC1: exh1,
            exhaustTempC2: exh2,
            exhaustTempC3: exh3,
            oilPressurePsi0: oilP0,
            oilPressurePsi1: oilP1,
            oilPressurePsi2: oilP2,
            oilPressurePsi3: oilP3,
            enforceFiniteExtinguisher: true);

        AirframeDamage.StepFireAndThermals(dt, in ctx);
        AirframeDamage.StepPilotPhysiology(dt);

        double lostFuel = AirframeDamage.LastTickFuelLostKg;
        if (lostFuel > 0.0 && State.FuelKg > 0.0)
        {
            State.FuelKg = DeterministicMath.Max(0.0, State.FuelKg - lostFuel);
            State.MassKg = RecomputeTotalMassKg();
        }

        ProcessPendingAmmoCookOff();
    }

    private double EstimateEngineExhaustTempC(int engineIndex, IEngineModel model, double ambientTempC)
    {
        if (model is JetEngineModel jet)
        {
            return jet.ExhaustGasTempC;
        }
        if (model.IsRocket)
        {
            return model.FuelBurnKgPerSecond > 0.01 ? 850.0 : ambientTempC;
        }
        if (model.Seized || !model.IgnitionEnabled || model.FuelStarved || model.PowerWatts <= 1_000.0)
        {
            return ambientTempC + 120.0;
        }

        double maxMp = DeterministicMath.Max(30.0, _engineConfigs[engineIndex].MaxManifoldPressureInHg);
        double mpFrac = DeterministicMath.Clamp(
            (model.ManifoldPressureInHg - 12.0) / DeterministicMath.Max(15.0, maxMp - 12.0), 0.0, 1.15);
        return 260.0 + 590.0 * mpFrac;
    }

    private void ProcessPendingAmmoCookOff()
    {
        for (int b = 0; b < AirframeDamageState.MaxAmmoBanks; b++)
        {
            int pending = AirframeDamage.ConsumePendingAmmoCookOffRounds(b);
            for (int k = 0; k < pending; k++)
            {
                if (!_weapons.CookOffBankRound(b, out bool isHeavyHe))
                {
                    break;
                }

                AirframeDamage.RaiseEvent(AirframeDamageEventFlags.AmmoCookOff);
                if (isHeavyHe)
                {
                    AirframePartId host = b switch
                    {
                        0 => AirframePartId.WingInnerL,
                        1 => AirframePartId.WingInnerR,
                        _ => AirframePartId.FuselageFront,
                    };
                    AirframeDamage.DamagePart(host, 0.015, holeAreaM2: 0.018, petalFactor: 1.8);
                }
            }
        }
    }
}
