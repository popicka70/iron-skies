using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Propulsion;

/// <summary>
/// One stepped engine. Both the piston <see cref="EngineModel"/> and the turbojet
/// <see cref="JetEngineModel"/> implement it, so <see cref="AircraftSimulator"/> can hold a
/// heterogeneous array and never branch on the concrete type in the hot path.
///
/// An aircraft with no <c>engines[].type</c> (or <c>type: "piston"</c>) uses the piston
/// model and produces a bit-identical trajectory to the pre-S3 build; the turbojet is
/// selected only by an explicit <c>type: "jet"</c> (spec 0011 S3, ADR-0012 addendum).
/// </summary>
public interface IEngineModel
{
    string Id { get; }

    /// <summary>Spool speed (piston crankshaft rpm, or turbojet spool rpm).</summary>
    double Rpm { get; }

    /// <summary>Manifold pressure (piston only; 0 for a turbojet).</summary>
    double ManifoldPressureInHg { get; }

    /// <summary>Coolant temperature (piston only; ambient for a turbojet).</summary>
    double CoolantC { get; }

    /// <summary>Oil temperature (piston only; ambient for a turbojet).</summary>
    double OilC { get; }

    /// <summary>Seconds spent over the boost limit (piston only; 0 for a turbojet).</summary>
    double BoostSeconds { get; }

    /// <summary>Shaft power (piston only; 0 for a turbojet — thrust comes from <see cref="ThrustN"/>).</summary>
    double PowerWatts { get; }

    /// <summary>Fuel mass flow, kg/s (summed by the simulator's fuel bookkeeping).</summary>
    double FuelBurnKgPerSecond { get; }

    /// <summary>Battle-damage power multiplier supplied by the aircraft, 0.2…1.</summary>
    double PowerScale { get; set; }

    /// <summary>Remaining coolant fraction (0…1); 1 = intact.</summary>
    double CoolantLevel { get; set; }

    /// <summary>Remaining lubricating oil fraction (0…1); 1 = intact.</summary>
    double OilLevel { get; set; }

    /// <summary>Set by the simulator from damage/feathering; a self-seized jet also reads true.</summary>
    bool Seized { get; set; }

    /// <summary>Feathered (piston propeller); ignored by a turbojet (no propeller).</summary>
    bool Feathered { get; set; }

    /// <summary>True while a dead engine's propeller is still windmilling (piston only).</summary>
    bool Windmilling { get; }

    /// <summary>True for the turbojet model (selects the thrust curve in <see cref="ThrustN"/>).</summary>
    bool IsJet { get; }

    /// <summary>True for the liquid-fuel rocket model (no windmill drag when shut down).</summary>
    bool IsRocket { get; }

    /// <summary>True for a WW1 air-cooled rotary engine supporting blip-switch ignition modulation (ADR-0072).</summary>
    bool IsRotary => false;

    /// <summary>True while the pilot holds the rotary blip switch, momentarily grounding magneto ignition (ADR-0072).</summary>
    bool BlipCut { get => false; set { } }

    /// <summary>True once the engine has seized itself from sustained overspeed/over-temperature.</summary>
    bool SelfSeized { get; }

    /// <summary>True while a turbojet is flamed out (no combustion; windmill rpm and drag).</summary>
    bool FlamedOut { get; }

    /// <summary>Permanent progressive internal thermal/lubrication wear (0..1).</summary>
    double ThermalWear { get; }

    /// <summary>Oil pressure (0..100 psi; nominal ~70-80 psi healthy, drops with oil level and wear).</summary>
    double OilPressurePsi { get; }

    /// <summary>True when fuel available to the engine is exhausted (fuelKg &lt;= 0).</summary>
    bool FuelStarved { get; }

    /// <summary>Pilot ignition / fuel-cock switch (true = running/starting, false = shut down; Spec 0132).</summary>
    bool IgnitionEnabled { get; set; }

    /// <summary>True while the starter motor is cranking/spooling the engine up toward idle.</summary>
    bool IsStarting { get; }

    /// <summary>Numeric supercharger stage (0 = NA/jet, 1 = MS/low, 2 = FS/high).</summary>
    int SuperchargerStageIndex { get; }

    /// <summary>Active supercharger stage enum matching HUD/telemetry.</summary>
    SuperchargerStage ActiveSuperchargerStage { get; }

    /// <summary>Power multiplier applied by fuel-air mixture leaning (0..1).</summary>
    double MixturePowerFactor { get; }

    /// <summary>Specific fuel consumption / fuel-flow multiplier from mixture leaning.</summary>
    double MixtureFuelScale { get; }

    /// <summary>True when this engine has automatic altitude mixture compensation.</summary>
    bool IsAutoMixture { get; }

    /// <summary>True when continuous mixture leaning physics are enabled on this engine.</summary>
    bool IsMixtureLeaningEnabled { get; }

    /// <summary>Supercharger gear selection mode (automatic crossover or manual override).</summary>
    SuperchargerMode SuperchargerMode { get; set; }

    /// <summary>True when liquid coolant is actively boiling / vapor-locking (Spec 0158).</summary>
    bool CoolantBoiling => false;

    /// <summary>Current 70/30 water-glycol saturation boiling point (°C, Spec 0158).</summary>
    double CoolantBoilPointC => 104.5;

    /// <summary>Number of dead/knocked-out cylinders on an air-cooled radial (Spec 0158).</summary>
    int DeadCylinders => 0;

    /// <summary>Axial turbojet compressor/turbine blade ballistic damage (0..1, Spec 0158).</summary>
    double BladeDamage => 0.0;

    /// <summary>True while an oil-starved hydromatic propeller governor is in fine-pitch overspeed runaway (Spec 0158).</summary>
    bool PropGovernorRunaway => false;

    /// <summary>
    /// Advances the engine one fixed step. Controls are passed in so the caller can link one
    /// input to all engines or override a single engine without changing the model.
    /// </summary>
    void Step(
        double throttleInput, double mixtureInput, double radiatorInput,
        in AtmosphereSample atmosphere, double dt, double fuelKg);

    /// <summary>
    /// Net axial thrust along the thrust axis, newtons (positive forward). The piston model
    /// returns the power/speed value capped by static thrust; the turbojet returns the
    /// spool/altitude/Mach curve, or the windmill drag (negative) when flamed out or seized.
    /// </summary>
    double ThrustN(double airspeedMs, in AtmosphereSample atmosphere);

    /// <summary>
    /// Drag of a running engine's propeller when the throttle is closed, newtons (never
    /// negative). Zero without a propeller, and zero once the engine drives it (spec 0070).
    /// </summary>
    double IdlingPropellerDragN(double axialSpeedMs, in AtmosphereSample atmosphere) => 0.0;

    /// <summary>Captures cumulative thermal, fluid, wear, and seizure state without heap allocation (Spec 0160).</summary>
    void CaptureThermalSnapshot(out EngineThermalSnapshot snapshot)
    {
        snapshot = new EngineThermalSnapshot
        {
            CoolantLevel = CoolantLevel,
            OilLevel = OilLevel,
            CoolantC = CoolantC,
            OilC = OilC,
            BoostSeconds = BoostSeconds,
            ThermalWear = ThermalWear,
            ExternalSeized = Seized,
            SelfSeized = SelfSeized,
            FlamedOut = FlamedOut,
            FuelStarved = FuelStarved,
        };
    }

    /// <summary>Restores cumulative thermal, fluid, wear, and seizure state without heap allocation (Spec 0160).</summary>
    void RestoreThermalSnapshot(in EngineThermalSnapshot snapshot)
    {
        CoolantLevel = snapshot.CoolantLevel;
        OilLevel = snapshot.OilLevel;
        Seized = snapshot.ExternalSeized;
    }

    /// <summary>Aligns engine RPM with an authoritative network spawn/pre-input snapshot without allocation.</summary>
    void SyncRpmForNetwork(double rpm) { }
}

/// <summary>
/// Pure value-type thermal/lubrication/wear snapshot for one <see cref="IEngineModel"/> used during
/// client reconciliation replay so unacknowledged sub-steps never double-step wear or overheating (Spec 0160).
/// </summary>
public struct EngineThermalSnapshot
{
    public double Rpm;
    public double FilteredThrottle;
    public double StartupRemainingSec;
    public double ChamberFraction;
    public double CoolantLevel;
    public double OilLevel;
    public double CoolantC;
    public double OilC;
    public double BoostSeconds;
    public double TakeoffSeconds;
    public double ThermalWear;
    public double SputterPhase;
    public double VaporQuality;
    public double CoolantBoilPointC;
    public double PendingCoolantBoilOff;
    public double GovernorRpmFactor;
    public double GovernorEfficiencyScale;
    public double LockedPitchFraction;
    public double EgtC;
    public double AbuseSeconds;
    public double RelightTimer;
    public double BladeDamage;
    public bool Started;
    public bool ExternalSeized;
    public bool SelfSeized;
    public bool FlamedOut;
    public bool FuelStarved;
    public bool CoolantBoiling;
    public bool WasCoolantPressurized;
    public bool PropGovernorRunaway;
    public bool OilPressureCriticalRaised;
    public bool PropGovernorRunawayRaised;
    public bool HypergolicCutoff;
    public bool BlipCut;
    public uint PendingEvents;
}