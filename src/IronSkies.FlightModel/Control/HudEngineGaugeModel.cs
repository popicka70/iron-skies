using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Alert/limit band for HUD engine instruments.</summary>
public enum GaugeBand
{
    Normal = 0,
    Caution = 1,
    Danger = 2,
}

/// <summary>Active supercharger gear stage for piston engines.</summary>
public enum SuperchargerStage
{
    None = 0,
    Medium = 1,
    High = 2,
}

/// <summary>Supercharger gear control mode (automatic crossover or manual lock).</summary>
public enum SuperchargerMode
{
    Auto = 0,
    Low = 1,
    High = 2,
}

/// <summary>Classified mixture state for zero-allocation HUD readouts.</summary>
public enum MixtureDisplayState
{
    Legacy = 0,
    Cutoff = 1,
    AutoRich = 2,
    AutoLean = 3,
    AutoOverLean = 4,
    ManualOptimal = 5,
    ManualLean = 6,
    ManualRich = 7,
}

/// <summary>Active fuel feed source.</summary>
public enum FuelFeedSource
{
    Main = 0,
    DropTank = 1,
    Empty = 2,
}

/// <summary>Undercarriage position state for compact HUD summary.</summary>
public enum GearIndicatorState
{
    Up = 0,
    Transit = 1,
    Down = 2,
}

/// <summary>Per-engine normalized state for the compact HUD engine cluster.</summary>
public readonly record struct EngineGaugeState(
    int EngineIndex,
    bool IsJet,
    bool Failed,
    bool Feathered,
    bool Windmilling,
    bool FlamedOut,
    double ThrottleFraction,
    double ThrottlePercent,
    bool IsWep,
    double Rpm,
    double MaxRpm,
    double RpmFraction,
    GaugeBand RpmBand,
    double CoolantC,
    double CoolantMaxC,
    GaugeBand CoolantBand,
    double OilC,
    double OilMaxC,
    GaugeBand OilBand,
    double ExhaustGasTempC,
    double ExhaustGasTempMaxC,
    GaugeBand ExhaustGasTempBand,
    GaugeBand ThermalBand,
    double ManifoldPressureInHg,
    double MaxManifoldPressureInHg,
    double ManifoldFraction,
    double BoostPsi,
    double ManifoldAta,
    SuperchargerStage SuperchargerStage,
    double PropPitchPercent,
    double PowerWatts,
    int SuperchargerStageIndex = 0,
    double MixturePowerFactor = 1.0,
    double MixtureFuelScale = 1.0,
    bool IsAutoMixture = false,
    bool IsMixtureLeaningEnabled = false,
    SuperchargerMode SuperchargerMode = SuperchargerMode.Auto);

/// <summary>
/// Engine-free, allocation-free, deterministic state model that normalizes and
/// classifies per-engine and aggregate telemetry for the compact 2D engine HUD.
/// Uses pure <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public sealed class HudEngineGaugeModel
{
    private const double SeaLevelPressureInHg = 29.92126;
    private const double InHgToPsi = 0.491154;
    private const double InHgToAta = 3386.389 / 98066.5;
    private const double JetContinuousEgtLimitC = 750.0;
    private const double JetCautionEgtC = 675.0;
    private const double LowFuelFractionThreshold = 0.15;
    private const double CautionFuelFractionThreshold = 0.30;
    private const double ThermalCautionRatio = 0.85;
    private const double HighBoostManifoldThresholdInHg = 55.0;

    private readonly AircraftDefinition _definition;
    private readonly EngineGaugeState[] _engines;

    public HudEngineGaugeModel(AircraftDefinition definition)
    {
        ArgumentNullException.ThrowIfNull(definition);
        _definition = definition;
        int count = definition.EngineCount > 0 ? definition.EngineCount : 1;
        _engines = new EngineGaugeState[count];
    }

    public int EngineCount => _engines.Length;
    public bool HasJetEngines { get; private set; }
    public bool HasRocketEngines { get; private set; }
    public double ThrottleFraction { get; private set; }
    public double ThrottlePercent { get; private set; }
    public bool IsWep { get; private set; }
    public bool IsBoostActive { get; private set; }

    public double PrimaryRpm { get; private set; }
    public double PrimaryMaxRpm { get; private set; }
    public double PrimaryRpmFraction { get; private set; }
    public GaugeBand PrimaryRpmBand { get; private set; }

    public double PrimaryManifoldInHg { get; private set; }
    public double PrimaryMaxManifoldInHg { get; private set; }
    public double PrimaryManifoldFraction { get; private set; }
    public double PrimaryBoostPsi { get; private set; }
    public double PrimaryManifoldAta { get; private set; }
    public SuperchargerStage SuperchargerStage { get; private set; }
    public int SuperchargerStageIndex { get; private set; }
    public SuperchargerMode SuperchargerMode { get; private set; }

    public double MaxCoolantC { get; private set; }
    public double CoolantMaxLimitC { get; private set; }
    public GaugeBand WorstCoolantBand { get; private set; }

    public double MaxOilC { get; private set; }
    public double OilMaxLimitC { get; private set; }
    public GaugeBand WorstOilBand { get; private set; }

    public double MaxEgtC { get; private set; }
    public double EgtMaxLimitC { get; private set; }
    public GaugeBand WorstEgtBand { get; private set; }

    public GaugeBand WorstThermalBand { get; private set; }
    public bool IsOverheating { get; private set; }

    public double MainFuelKg { get; private set; }
    public double MainFuelCapacityKg { get; private set; }
    public double DropTankFuelKg { get; private set; }
    public double FuelRemainingFraction { get; private set; }
    public double FuelRemainingPercent { get; private set; }
    public FuelFeedSource FuelFeed { get; private set; }
    public bool IsFeedingDropTank => FuelFeed == FuelFeedSource.DropTank;
    public bool IsLowFuel { get; private set; }
    public GaugeBand FuelBand { get; private set; }

    public double BoostSeconds { get; private set; }
    public double BoostLimitSeconds { get; private set; }
    public double BoostRemainingFraction { get; private set; }

    public double RadiatorPercent { get; private set; }
    public double PropPitchPercent { get; private set; }
    public double MixturePercent { get; private set; }
    public MixtureDisplayState MixtureState { get; private set; }
    public double PrimaryMixturePowerFactor { get; private set; }
    public double PrimaryMixtureFuelScale { get; private set; }
    public bool IsMixtureAuto { get; private set; }
    public bool IsMixtureLeaningEnabled { get; private set; }
    public bool IsMixturePowerLoss { get; private set; }
    public double GearPosition { get; private set; }
    public GearIndicatorState GearState { get; private set; }
    public double FlapsPercent { get; private set; }

    public double TrimElevator { get; private set; }
    public double TrimAileron { get; private set; }
    public double TrimRudder { get; private set; }
    public bool TrimElevatorFitted => _definition.Trim.Elevator;
    public bool TrimAileronFitted => _definition.Trim.Aileron;
    public bool TrimRudderFitted => _definition.Trim.Rudder;

    public int FailedEngineCount { get; private set; }
    public int FeatheredEngineCount { get; private set; }
    public int FlamedOutEngineCount { get; private set; }
    public bool HasEngineAsymmetry { get; private set; }

    public GaugeBand OverallBand { get; private set; }
    public bool HasAnyWarning { get; private set; }

    public double AirspeedMs { get; private set; }
    public double AltitudeMeters { get; private set; }
    public double Mach { get; private set; }
    public bool OnGround { get; private set; }

    public EngineGaugeState GetEngine(int index)
    {
        int clamped = index < 0 ? 0 : index >= _engines.Length ? _engines.Length - 1 : index;
        return _engines[clamped];
    }

    /// <summary>
    /// Updates all per-engine and aggregate HUD gauge states from the simulator
    /// and current pilot controls without allocating.
    /// </summary>
    public void Update(AircraftSimulator sim, in Controls controls)
    {
        ArgumentNullException.ThrowIfNull(sim);

        FlightTelemetry telemetry = sim.Telemetry;
        AirspeedMs = telemetry.SpeedMs;
        AltitudeMeters = sim.State.AltitudeMeters;
        Mach = telemetry.Mach;
        OnGround = telemetry.OnGround;

        double rawThrottle = double.IsFinite(controls.Throttle) && controls.Throttle > 0.0
            ? controls.Throttle
            : 0.0;
        ThrottleFraction = rawThrottle;
        ThrottlePercent = rawThrottle * 100.0;
        IsWep = rawThrottle > 1.0;

        RadiatorPercent = DeterministicMath.Clamp(
            double.IsFinite(controls.Radiator) ? controls.Radiator : 0.0, 0.0, 1.0) * 100.0;
        MixturePercent = DeterministicMath.Clamp(
            double.IsFinite(controls.Mixture) ? controls.Mixture : 0.0, 0.0, 1.0) * 100.0;
        GearPosition = DeterministicMath.Clamp(sim.GearPosition, 0.0, 1.0);
        GearState = GearPosition >= 0.95
            ? GearIndicatorState.Down
            : GearPosition <= 0.05
                ? GearIndicatorState.Up
                : GearIndicatorState.Transit;
        FlapsPercent = DeterministicMath.Clamp(sim.FlapPosition, 0.0, 1.0) * 100.0;

        TrimElevator = _definition.Trim.Elevator
            ? DeterministicMath.Clamp(controls.TrimElevator, -1.0, 1.0)
            : 0.0;
        TrimAileron = _definition.Trim.Aileron
            ? DeterministicMath.Clamp(controls.TrimAileron, -1.0, 1.0)
            : 0.0;
        TrimRudder = _definition.Trim.Rudder
            ? DeterministicMath.Clamp(controls.TrimRudder, -1.0, 1.0)
            : 0.0;

        EngineDefinition[] units = _definition.EngineUnits;
        int simCount = sim.EngineCount;
        int n = _engines.Length < simCount ? _engines.Length : simCount;
        if (n > units.Length)
        {
            n = units.Length;
        }

        bool anyJet = false;
        bool anyRocket = false;
        int failedCount = 0;
        int featheredCount = 0;
        int flamedOutCount = 0;

        double rpmSum = 0.0;
        double maxRpmSum = 0.0;
        double propPitchSum = 0.0;
        int pistonCount = 0;

        double maxCoolant = double.NegativeInfinity;
        double coolantLimit = 0.0;
        GaugeBand worstCoolant = GaugeBand.Normal;

        double maxOil = double.NegativeInfinity;
        double oilLimit = 0.0;
        GaugeBand worstOil = GaugeBand.Normal;

        double maxEgt = double.NegativeInfinity;
        GaugeBand worstEgt = GaugeBand.Normal;

        GaugeBand worstRpmBand = GaugeBand.Normal;
        GaugeBand worstThermal = GaugeBand.Normal;

        double minRpmFrac = double.PositiveInfinity;
        double maxRpmFrac = double.NegativeInfinity;
        double minPowerW = double.PositiveInfinity;
        double maxPowerW = double.NegativeInfinity;

        for (int i = 0; i < n; i++)
        {
            EngineDefinition def = units[i];
            bool isJet = def.IsDirectThrust;
            bool isRocket = def.IsRocket;
            if (isJet)
            {
                anyJet = true;
            }
            if (isRocket)
            {
                anyRocket = true;
            }

            bool failed = sim.EngineFailedAt(i);
            bool feathered = sim.EngineFeatheredAt(i);
            bool windmilling = sim.EngineWindmillingAt(i);
            bool flamedOut = sim.EngineFlamedOutAt(i);
            if (failed) failedCount++;
            if (feathered) featheredCount++;
            if (flamedOut) flamedOutCount++;

            double rpm = DeterministicMath.Max(0.0, sim.EngineRpmAt(i));
            double maxRpm = DeterministicMath.Max(1.0, def.MaxRpm);
            double rpmFrac = DeterministicMath.Clamp(rpm / maxRpm, 0.0, 1.25);

            GaugeBand rpmBand;
            if (failed || flamedOut)
            {
                rpmBand = GaugeBand.Danger;
            }
            else if (!feathered && rpm > maxRpm * 1.02)
            {
                rpmBand = GaugeBand.Danger;
            }
            else if (!feathered && rpm >= maxRpm * 0.95)
            {
                rpmBand = GaugeBand.Caution;
            }
            else
            {
                rpmBand = GaugeBand.Normal;
            }

            double coolantC = isJet ? 0.0 : sim.EngineCoolantAt(i);
            double coolantMaxC = DeterministicMath.Max(1.0, def.CoolantMaxC);
            GaugeBand coolantBand = isJet
                ? GaugeBand.Normal
                : ClassifyLimit(coolantC, coolantMaxC);

            double oilC = isJet ? 0.0 : sim.EngineOilAt(i);
            double oilMaxC = DeterministicMath.Max(1.0, def.OilMaxC);
            GaugeBand oilBand = isJet
                ? GaugeBand.Normal
                : ClassifyLimit(oilC, oilMaxC);

            double egtC = def.IsJet ? (sim.EngineExhaustGasTempAt(i) ?? 0.0) : 0.0;
            GaugeBand egtThermalBand = def.IsJet && !flamedOut && !failed
                ? (egtC >= JetContinuousEgtLimitC
                    ? GaugeBand.Danger
                    : egtC >= JetCautionEgtC
                        ? GaugeBand.Caution
                        : GaugeBand.Normal)
                : GaugeBand.Normal;
            GaugeBand egtBand = def.IsJet
                ? (flamedOut || failed ? GaugeBand.Danger : egtThermalBand)
                : GaugeBand.Normal;

            // Thermal overheat band must reflect actual over-temperature only, never a cold flameout/seizure.
            GaugeBand thermalBand = isJet ? egtThermalBand : MaxBand(coolantBand, oilBand);

            double manifoldInHg = isJet ? 0.0 : DeterministicMath.Max(0.0, sim.EngineManifoldPressureAt(i));
            double maxManifoldInHg = DeterministicMath.Max(
                1.0, DeterministicMath.Max(def.MaxManifoldPressureInHg, def.TakeoffManifoldPressureInHg));
            double manifoldFrac = isJet
                ? 0.0
                : DeterministicMath.Clamp(manifoldInHg / maxManifoldInHg, 0.0, 1.2);
            double boostPsi = isJet ? 0.0 : (manifoldInHg - SeaLevelPressureInHg) * InHgToPsi;
            double manifoldAta = isJet ? 0.0 : manifoldInHg * InHgToAta;

            SuperchargerStage stage = isJet
                ? SuperchargerStage.None
                : sim.EngineSuperchargerStageAt(i);
            int stageIndex = sim.EngineSuperchargerStageIndexAt(i);
            double mixPowerFactor = sim.EngineMixturePowerFactorAt(i);
            double mixFuelScale = sim.EngineMixtureFuelScaleAt(i);
            bool isAutoMix = sim.EngineIsAutoMixtureAt(i);
            bool isMixLeaning = sim.EngineIsMixtureLeaningEnabledAt(i);
            SuperchargerMode scMode = sim.EngineSuperchargerModeAt(i);

            double propPitchPct = 0.0;
            if (!isJet)
            {
                if (feathered || failed)
                {
                    propPitchPct = 0.0;
                }
                else
                {
                    double span = def.MaxRpm - def.IdleRpm;
                    double frac = span > 1.0
                        ? DeterministicMath.Clamp((rpm - def.IdleRpm) / span, 0.0, 1.0)
                        : DeterministicMath.Clamp(rawThrottle, 0.0, 1.0);
                    propPitchPct = frac * 100.0;
                }
                propPitchSum += propPitchPct;
                pistonCount++;
            }

            double powerW = sim.EnginePowerWattsAt(i);

            _engines[i] = new EngineGaugeState(
                EngineIndex: i,
                IsJet: isJet,
                Failed: failed,
                Feathered: feathered,
                Windmilling: windmilling,
                FlamedOut: flamedOut,
                ThrottleFraction: rawThrottle,
                ThrottlePercent: rawThrottle * 100.0,
                IsWep: rawThrottle > 1.0,
                Rpm: rpm,
                MaxRpm: maxRpm,
                RpmFraction: rpmFrac,
                RpmBand: rpmBand,
                CoolantC: coolantC,
                CoolantMaxC: coolantMaxC,
                CoolantBand: coolantBand,
                OilC: oilC,
                OilMaxC: oilMaxC,
                OilBand: oilBand,
                ExhaustGasTempC: egtC,
                ExhaustGasTempMaxC: def.IsJet ? JetContinuousEgtLimitC : 0.0,
                ExhaustGasTempBand: egtBand,
                ThermalBand: thermalBand,
                ManifoldPressureInHg: manifoldInHg,
                MaxManifoldPressureInHg: maxManifoldInHg,
                ManifoldFraction: manifoldFrac,
                BoostPsi: boostPsi,
                ManifoldAta: manifoldAta,
                SuperchargerStage: stage,
                PropPitchPercent: propPitchPct,
                PowerWatts: powerW,
                SuperchargerStageIndex: stageIndex,
                MixturePowerFactor: mixPowerFactor,
                MixtureFuelScale: mixFuelScale,
                IsAutoMixture: isAutoMix,
                IsMixtureLeaningEnabled: isMixLeaning,
                SuperchargerMode: scMode);

            rpmSum += rpm;
            maxRpmSum += maxRpm;
            worstRpmBand = MaxBand(worstRpmBand, rpmBand);
            worstThermal = MaxBand(worstThermal, thermalBand);

            if (!isJet)
            {
                if (coolantC > maxCoolant)
                {
                    maxCoolant = coolantC;
                    coolantLimit = coolantMaxC;
                }
                if (oilC > maxOil)
                {
                    maxOil = oilC;
                    oilLimit = oilMaxC;
                }
                worstCoolant = MaxBand(worstCoolant, coolantBand);
                worstOil = MaxBand(worstOil, oilBand);
            }
            else
            {
                if (egtC > maxEgt)
                {
                    maxEgt = egtC;
                }
                worstEgt = MaxBand(worstEgt, egtBand);
            }

            if (rpmFrac < minRpmFrac) minRpmFrac = rpmFrac;
            if (rpmFrac > maxRpmFrac) maxRpmFrac = rpmFrac;
            if (powerW < minPowerW) minPowerW = powerW;
            if (powerW > maxPowerW) maxPowerW = powerW;
        }

        HasJetEngines = anyJet;
        HasRocketEngines = anyRocket;
        FailedEngineCount = failedCount;
        FeatheredEngineCount = featheredCount;
        FlamedOutEngineCount = flamedOutCount;

        if (n > 0)
        {
            EngineGaugeState e0 = _engines[0];
            PrimaryRpm = rpmSum / n;
            PrimaryMaxRpm = maxRpmSum / n;
            PrimaryRpmFraction = PrimaryMaxRpm > 0.0
                ? DeterministicMath.Clamp(PrimaryRpm / PrimaryMaxRpm, 0.0, 1.25)
                : 0.0;
            PrimaryRpmBand = worstRpmBand;

            PrimaryManifoldInHg = e0.ManifoldPressureInHg;
            PrimaryMaxManifoldInHg = e0.MaxManifoldPressureInHg;
            PrimaryManifoldFraction = e0.ManifoldFraction;
            PrimaryBoostPsi = e0.BoostPsi;
            PrimaryManifoldAta = e0.ManifoldAta;
            SuperchargerStage = e0.SuperchargerStage;
            SuperchargerStageIndex = e0.SuperchargerStageIndex;
            SuperchargerMode = e0.SuperchargerMode;
            PrimaryMixturePowerFactor = e0.MixturePowerFactor;
            PrimaryMixtureFuelScale = e0.MixtureFuelScale;
            IsMixtureAuto = e0.IsAutoMixture;
            IsMixtureLeaningEnabled = e0.IsMixtureLeaningEnabled;
            MixtureState = ClassifyMixtureState(
                anyJet, units[0], controls.Mixture, sim.Telemetry.DensityKgM3 / Isa.SeaLevelDensityKgM3,
                e0.MixturePowerFactor, e0.IsAutoMixture, e0.IsMixtureLeaningEnabled);
            IsMixturePowerLoss = !anyJet && e0.IsMixtureLeaningEnabled
                && rawThrottle > 0.05 && controls.Mixture > 0.10
                && e0.MixturePowerFactor < 0.90;
        }

        MaxCoolantC = maxCoolant > double.NegativeInfinity ? maxCoolant : 0.0;
        CoolantMaxLimitC = coolantLimit;
        WorstCoolantBand = worstCoolant;

        MaxOilC = maxOil > double.NegativeInfinity ? maxOil : 0.0;
        OilMaxLimitC = oilLimit;
        WorstOilBand = worstOil;

        MaxEgtC = maxEgt > double.NegativeInfinity ? maxEgt : 0.0;
        EgtMaxLimitC = anyJet && !anyRocket ? JetContinuousEgtLimitC : 0.0;
        WorstEgtBand = worstEgt;

        WorstThermalBand = worstThermal;
        IsOverheating = worstThermal == GaugeBand.Danger;
        PropPitchPercent = pistonCount > 0 ? propPitchSum / pistonCount : 0.0;

        BoostSeconds = DeterministicMath.Max(0.0, sim.BoostSeconds);
        BoostLimitSeconds = n > 0 ? DeterministicMath.Max(0.0, units[0].BoostLimitSeconds) : 0.0;
        BoostRemainingFraction = BoostLimitSeconds > 0.0
            ? DeterministicMath.Clamp(1.0 - BoostSeconds / BoostLimitSeconds, 0.0, 1.0)
            : 1.0;

        IsBoostActive = !anyJet && (IsWep || (rawThrottle >= 0.99 && PrimaryManifoldInHg > HighBoostManifoldThresholdInHg));

        int abnormalCount = failedCount + featheredCount + flamedOutCount;
        bool partialFailure = n > 1 && abnormalCount > 0 && abnormalCount < n;
        bool rpmSplit = n > 1 && (maxRpmFrac - minRpmFrac) > 0.08;
        bool powerSplit = n > 1 && !anyJet && maxPowerW > 1.0 && (maxPowerW - minPowerW) / maxPowerW > 0.15;
        HasEngineAsymmetry = partialFailure || rpmSplit || powerSplit;

        MainFuelCapacityKg = DeterministicMath.Max(0.0, _definition.FuelMassKg);
        MainFuelKg = MainFuelCapacityKg > 0.0
            ? DeterministicMath.Clamp(sim.State.FuelKg, 0.0, MainFuelCapacityKg)
            : 0.0;
        DropTankFuelKg = DeterministicMath.Max(0.0, sim.Stores.DropTankFuelKg);
        FuelRemainingFraction = MainFuelCapacityKg > 0.0
            ? DeterministicMath.Clamp(MainFuelKg / MainFuelCapacityKg, 0.0, 1.0)
            : 0.0;
        FuelRemainingPercent = FuelRemainingFraction * 100.0;

        if (DropTankFuelKg > 0.0)
        {
            FuelFeed = FuelFeedSource.DropTank;
        }
        else if (MainFuelKg > 0.0)
        {
            FuelFeed = FuelFeedSource.Main;
        }
        else
        {
            FuelFeed = FuelFeedSource.Empty;
        }

        double totalFuelFraction = MainFuelCapacityKg > 0.0
            ? (MainFuelKg + DropTankFuelKg) / MainFuelCapacityKg
            : 0.0;
        IsLowFuel = MainFuelCapacityKg > 0.0 && totalFuelFraction < LowFuelFractionThreshold;
        FuelBand = IsLowFuel
            ? GaugeBand.Danger
            : (!IsFeedingDropTank && FuelRemainingFraction < CautionFuelFractionThreshold)
                ? GaugeBand.Caution
                : GaugeBand.Normal;

        GaugeBand overall = MaxBand(worstRpmBand, MaxBand(worstThermal, FuelBand));
        if (failedCount > 0 || flamedOutCount > 0)
        {
            overall = GaugeBand.Danger;
        }
        else if (HasEngineAsymmetry)
        {
            overall = MaxBand(overall, GaugeBand.Caution);
        }

        OverallBand = overall;
        HasAnyWarning = overall == GaugeBand.Danger || IsLowFuel || failedCount > 0 || flamedOutCount > 0;
    }

    private static GaugeBand ClassifyLimit(double value, double limit)
    {
        if (value >= limit)
        {
            return GaugeBand.Danger;
        }

        if (value >= limit * ThermalCautionRatio)
        {
            return GaugeBand.Caution;
        }

        return GaugeBand.Normal;
    }

    private static GaugeBand MaxBand(GaugeBand a, GaugeBand b) => (int)a >= (int)b ? a : b;

    private static MixtureDisplayState ClassifyMixtureState(
        bool isJet,
        EngineDefinition engine,
        double mixtureInput,
        double densityRatio,
        double powerFactor,
        bool isAuto,
        bool leaningEnabled)
    {
        if (isJet || !leaningEnabled)
        {
            return MixtureDisplayState.Legacy;
        }

        double mix = double.IsFinite(mixtureInput)
            ? DeterministicMath.Clamp(mixtureInput, 0.0, 1.0)
            : 0.0;
        if (mix <= 0.10 || powerFactor <= 0.0)
        {
            return MixtureDisplayState.Cutoff;
        }

        if (isAuto)
        {
            if (mix >= 0.80)
            {
                return MixtureDisplayState.AutoRich;
            }

            if (mix >= 0.50)
            {
                return MixtureDisplayState.AutoLean;
            }

            return MixtureDisplayState.AutoOverLean;
        }

        double sigma = double.IsFinite(densityRatio)
            ? DeterministicMath.Max(0.20, densityRatio)
            : 1.0;
        double phiEq = mix / sigma;
        double plateauHigh = DeterministicMath.Max(1.30, engine.BestPowerMixture + 0.45);
        if (phiEq > plateauHigh)
        {
            return MixtureDisplayState.ManualRich;
        }

        double plateauLow = DeterministicMath.Min(0.78, engine.BestPowerMixture);
        if (phiEq < plateauLow)
        {
            return MixtureDisplayState.ManualLean;
        }

        return MixtureDisplayState.ManualOptimal;
    }
}
