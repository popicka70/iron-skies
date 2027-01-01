using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AirframeDamageState
{
    private readonly byte[] _lastSyncedFluidByte = { 0xFF, 0xFF, 0xFF, 0xFF };
    private readonly double[] _engineThermalWear = new double[MaxEngines];
    private byte _extDirtySectionMask;
    private ushort _extRevision;

    /// <summary>Dirty section bitmask (<see cref="DamageExtNetProtocol"/> bits 0..4) accumulated since last sync.</summary>
    public byte ExtDirtySectionMask => _extDirtySectionMask;

    /// <summary>Monotonic client-side revision incremented on <see cref="ApplyExtWireState"/> so visual shaders track continuous fire/jam updates without altering <see cref="Revision"/>.</summary>
    public ushort ExtRevision => _extRevision;

    /// <summary>Returns and clears <see cref="ExtDirtySectionMask"/> without allocating.</summary>
    public byte ConsumeExtDirtySectionMask()
    {
        byte m = _extDirtySectionMask;
        _extDirtySectionMask = 0;
        return m;
    }

    /// <summary>Replicated or cached thermal/bearing wear (0..1) for engine <paramref name="engineIndex"/> (Spec 0160).</summary>
    public double EngineThermalWearAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineThermalWear[engineIndex] : 0.0;

    /// <summary>Updates cached thermal wear for engine <paramref name="engineIndex"/> (used by wire sync/remote visuals).</summary>
    public void SetEngineThermalWear(int engineIndex, double wear)
    {
        if ((uint)engineIndex >= MaxEngines)
        {
            return;
        }
        double clamped = double.IsFinite(wear) ? DeterministicMath.Clamp(wear, 0.0, 1.0) : 0.0;
        if (DeterministicMath.Abs(clamped - _engineThermalWear[engineIndex]) > 1e-4)
        {
            _engineThermalWear[engineIndex] = clamped;
            _extDirtySectionMask |= DamageExtNetProtocol.SectionWearAndLeaks;
        }
    }

    private void ResetNetSync()
    {
        for (int e = 0; e < MaxEngines; e++)
        {
            _lastSyncedFluidByte[e] = 0xFF;
            _engineThermalWear[e] = 0.0;
        }
        _extDirtySectionMask = 0;
        _extRevision = 0;
    }

    private byte PackEngineFluidByte(int engineIndex)
    {
        int c = (int)(DeterministicMath.Clamp(_engineCoolant[engineIndex], 0.0, 1.0) * 15.0 + 0.5);
        int o = (int)(DeterministicMath.Clamp(_engineOil[engineIndex], 0.0, 1.0) * 15.0 + 0.5);
        return (byte)((c & 0x0F) | ((o & 0x0F) << 4));
    }

    /// <summary>Updates the cached packed fluid nibbles without bumping <see cref="Revision"/>.</summary>
    private void SyncFluidNibbleCacheOnly()
    {
        for (int e = 0; e < _engineCount; e++)
        {
            _lastSyncedFluidByte[e] = PackEngineFluidByte(e);
        }
    }

    /// <summary>
    /// Detects quantized 4-bit coolant/oil nibble drops during <see cref="TickSystems"/> /
    /// <see cref="StepFireAndThermals"/> / <see cref="ApplyCoolantBoilOff"/> and bumps
    /// <see cref="Revision"/> + Section 1 dirty flag so remote clients receive fluid drain within &lt;= 2 s (Spec 0160).
    /// </summary>
    private void SyncFluidNibbleRevision()
    {
        bool changed = false;
        for (int e = 0; e < _engineCount; e++)
        {
            byte packed = PackEngineFluidByte(e);
            if (packed != _lastSyncedFluidByte[e])
            {
                _lastSyncedFluidByte[e] = packed;
                changed = true;
            }
        }
        if (changed)
        {
            _extDirtySectionMask |= DamageExtNetProtocol.SectionWearAndLeaks;
            _revision++;
        }
    }

    /// <summary>
    /// Zero-allocation authoritative extended wire update (<see cref="DamageExtNetProtocol.TypeAirframeDamageExt"/> = 56,
    /// Spec 0160). Populates remote jammed deflections, leak/wear tiers, continuous fire intensities &amp; classes,
    /// extinguisher discharge state, windscreen oil, spar temp, wing/flutter fatigue, cockpit smoke/heat,
    /// per-tank fuel fractions, dead cylinders, and extinguisher charges.
    /// </summary>
    public void ApplyExtWireState(in NetAirframeDamageExt ext)
    {
        byte mask = ext.SectionMask;

        if ((mask & DamageExtNetProtocol.SectionJammedControls) != 0)
        {
            for (int i = 0; i < NetAirframeDamageExt.MovableSurfaceCount; i++)
            {
                AirframePartId part = NetAirframeDamageExt.SurfacePartAt(i);
                _jammedDeflection[(int)part] = ext.GetJammedDeflection(i);
            }

            if ((ext.TrimAndCableFlags & NetAirframeDamageExt.FlagTrimElevLost) != 0)
                _trimTabIntegrity[0] = 0.0;
            if ((ext.TrimAndCableFlags & NetAirframeDamageExt.FlagTrimAilLost) != 0)
                _trimTabIntegrity[1] = 0.0;
            if ((ext.TrimAndCableFlags & NetAirframeDamageExt.FlagTrimRudLost) != 0)
                _trimTabIntegrity[2] = 0.0;
        }

        if ((mask & DamageExtNetProtocol.SectionWearAndLeaks) != 0)
        {
            for (int e = 0; e < _engineCount; e++)
            {
                _engineThermalWear[e] = ext.GetEngineThermalWear(e);
                byte cTier = ext.GetCoolantLeakTier(e);
                byte oTier = ext.GetOilLeakTier(e);
                _engineCoolantLeak[e] = _engineCoolingType[e] == CoolingType.Liquid
                    ? DamageExtNetProtocol.DequantizeCoolantLeakTier(cTier)
                    : 0.0;
                _engineOilLeak[e] = _engineCoolingType[e] != CoolingType.Rocket
                    ? DamageExtNetProtocol.DequantizeOilLeakTier(oTier)
                    : 0.0;
            }

            for (int z = 0; z < MaxFuelZones; z++)
            {
                double leakCm2 = ext.GetTankLeakAreaCm2(z);
                _tankLeakAreaCm2[z] = leakCm2;
                if (leakCm2 > 0.0 && _tankFuelFraction[z] > 0.0)
                {
                    _burningMask |= (1u << (8 + z));
                }
                else
                {
                    _burningMask &= ~(1u << (8 + z));
                }
            }

            _windscreenOil = DeterministicMath.Clamp(ext.WindscreenOilFraction, 0.0, MaxWindscreenOil);
            _windscreenOilCoated = _windscreenOil > 0.02;
        }

        if ((mask & DamageExtNetProtocol.SectionFireAndAgent) != 0)
        {
            for (int e = 0; e < _engineCount; e++)
            {
                double intensity = ext.GetFireIntensity(e);
                FireClass fc = ext.GetFireClass(e);
                if (intensity > 0.05 && fc != FireClass.None)
                {
                    _engineFire[e] = intensity;
                    _fireClass[e] = fc;
                    _burningMask |= (1u << (3 + e));
                }
                else
                {
                    _engineFire[e] = 0.0;
                    _fireClass[e] = FireClass.None;
                    _burningMask &= ~(1u << (3 + e));
                }

                bool discharging = (ext.ExtinguisherDischargingMask & (1 << e)) != 0;
                _extinguisherActiveSec[e] = discharging ? 1.0 : 0.0;
            }

            for (int z = 0; z < MaxFuelZones; z++)
            {
                int slot = MaxEngines + z;
                double intensity = ext.GetFireIntensity(slot);
                FireClass fc = ext.GetFireClass(slot);
                if (intensity > 0.05 && fc != FireClass.None)
                {
                    _zoneFire[z] = intensity;
                    _fireClass[slot] = fc;
                    _burningMask |= (1u << z);
                }
                else
                {
                    _zoneFire[z] = 0.0;
                    _fireClass[slot] = FireClass.None;
                    _burningMask &= ~(1u << z);
                }
            }

            if (ext.FirewallBreached)
            {
                RaiseEvent(AirframeDamageEventFlags.FirewallBreached);
            }
            if (ext.AmmoCookOffActive)
            {
                RaiseEvent(AirframeDamageEventFlags.AmmoCookOff);
            }
        }

        if ((mask & DamageExtNetProtocol.SectionSparAndCabin) != 0)
        {
            bool anyThermal = ext.SparTempNibbleL > 0 || ext.SparTempNibbleR > 0 || ext.CockpitSmokeHeatNibble > 0;
            if (anyThermal)
            {
                EnsureThermalsInitializedFromAmbient();
            }

            if (ext.SparTempNibbleL > 0) ApplySparTemperature(0, ext.GetSparTempC(0));
            if (ext.SparTempNibbleR > 0) ApplySparTemperature(1, ext.GetSparTempC(1));

            _wingFatigue[0] = DeterministicMath.Clamp(ext.GetWingFatigue(0), 0.0, MaxWingFatigue);
            _wingFatigue[1] = DeterministicMath.Clamp(ext.GetWingFatigue(1), 0.0, MaxWingFatigue);
            _flutterFatigue = DeterministicMath.Clamp(ext.FlutterFatigue, 0.0, 2.0);
            if (ext.CockpitSmokeHeatNibble > 0)
            {
                _cockpitTempC = ext.CockpitTempC;
                _equipmentFailures |= EquipmentFailureFlags.CockpitSmoke;
            }
            else
            {
                _cockpitTempC = _ambientTempC;
            }
        }

        if ((mask & DamageExtNetProtocol.SectionTanksCylsExt) != 0)
        {
            for (int z = 0; z < MaxFuelZones; z++)
            {
                SetZoneFuelFraction(z, ext.GetTankFuelFraction(z));
            }
            for (int e = 0; e < _engineCount; e++)
            {
                _deadCylinders[e] = ext.GetDeadCylinders(e);
                _extinguisherCharges[e] = ext.GetExtinguisherCharges(e);
            }
        }

        if (mask != 0)
        {
            _extRevision++;
        }
    }

    /// <summary>Captures all mutable fields into a preallocated <see cref="AirframeDamageSnapshot"/> (0 B alloc).</summary>
    public void CaptureSnapshot(AirframeDamageSnapshot dst)
    {
        Array.Copy(_integrity, dst.Integrity, AirframePartHierarchy.PartCount);
        Array.Copy(_jammedDeflection, dst.JammedDeflection, AirframePartHierarchy.PartCount);
        Array.Copy(_partHoleAreaM2, dst.PartHoleAreaM2, AirframePartHierarchy.PartCount);
        Array.Copy(_partPetalFactor, dst.PartPetalFactor, AirframePartHierarchy.PartCount);
        dst.FinHalfIntegrity0 = _finHalfIntegrity[0];
        dst.FinHalfIntegrity1 = _finHalfIntegrity[1];
        dst.RudderHalfIntegrity0 = _rudderHalfIntegrity[0];
        dst.RudderHalfIntegrity1 = _rudderHalfIntegrity[1];

        Array.Copy(_engineCoolant, dst.EngineCoolant, MaxEngines);
        Array.Copy(_engineOil, dst.EngineOil, MaxEngines);
        Array.Copy(_engineCoolantLeak, dst.EngineCoolantLeak, MaxEngines);
        Array.Copy(_engineOilLeak, dst.EngineOilLeak, MaxEngines);
        Array.Copy(_engineFire, dst.EngineFire, MaxEngines);
        Array.Copy(_engineFireExposure, dst.EngineFireExposure, MaxEngines);
        Array.Copy(_lastSyncedFluidByte, dst.LastSyncedFluidByte, MaxEngines);
        Array.Copy(_engineThermalWear, dst.EngineThermalWear, MaxEngines);

        Array.Copy(_tankLeakAreaCm2, dst.TankLeakAreaCm2, MaxFuelZones);
        Array.Copy(_tankSelfSealing, dst.TankSelfSealing, MaxFuelZones);
        Array.Copy(_tankFuelFraction, dst.TankFuelFraction, MaxFuelZones);
        Array.Copy(_zoneFire, dst.ZoneFire, MaxFuelZones);
        Array.Copy(_zoneFireExposure, dst.ZoneFireExposure, MaxFuelZones);

        dst.ElevatorStickFreeFactor = _elevatorStickFreeFactor;
        dst.RudderStickFreeFactor = _rudderStickFreeFactor;
        dst.LastTickFuelLostKg = _lastTickFuelLostKg;
        dst.DetachedMask = _detachedMask;
        dst.JammedMask = _jammedMask;
        dst.FreeMask = _freeMask;
        dst.BurningMask = _burningMask;
        dst.EquipmentFailures = _equipmentFailures;
        dst.OverstressFraction = _overstressFraction;
        dst.FlutterFatigue = _flutterFatigue;
        dst.Pilot = _pilot;
        dst.PilotHealth = _pilotHealth;
        dst.PilotBleedRatePerSec = _pilotBleedRatePerSec;
        dst.PilotPainShock = _pilotPainShock;
        dst.PilotTremorPhase = _pilotTremorPhase;
        dst.PilotTrauma = _pilotTrauma;
        dst.LastSyncedPilotByte = _lastSyncedPilotByte;
        dst.Revision = _revision;
        dst.ExtDirtySectionMask = _extDirtySectionMask;
        dst.ExtRevision = _extRevision;

        // Controls & structure
        Array.Copy(_controlRunState, dst.ControlRunState, ControlRunCount);
        Array.Copy(_controlRunTravelCap, dst.ControlRunTravelCap, ControlRunCount);
        Array.Copy(_controlRunJammedDeflection, dst.ControlRunJammedDeflection, ControlRunCount);
        Array.Copy(_runRedundancy, dst.RunRedundancy, ControlRunCount);
        Array.Copy(_trimTabIntegrity, dst.TrimTabIntegrity, TrimAxisCount);
        Array.Copy(_massBalanceIntegrity, dst.MassBalanceIntegrity, MovableSurfaceCount);
        Array.Copy(_surfaceRestrictedCap, dst.SurfaceRestrictedCap, MovableSurfaceCount);
        Array.Copy(_lastSurfaceDeflection, dst.LastSurfaceDeflection, MovableSurfaceCount);
        Array.Copy(_partFlutterFatigue, dst.PartFlutterFatigue, MovableSurfaceCount);
        dst.WingFatigue0 = _wingFatigue[0];
        dst.WingFatigue1 = _wingFatigue[1];
        dst.SparThermalFactor0 = _sparThermalStrengthFactor[0];
        dst.SparThermalFactor1 = _sparThermalStrengthFactor[1];
        dst.WingFlutterFatigue0 = _wingFlutterFatigue[0];
        dst.WingFlutterFatigue1 = _wingFlutterFatigue[1];
        dst.TailFlutterFatigue0 = _tailFlutterFatigue[0];
        dst.TailFlutterFatigue1 = _tailFlutterFatigue[1];
        dst.EngineControlsStuckMask = _engineControlsStuckMask;
        dst.Events = _events;
        dst.PendingAudioEvents = _pendingAudioEvents;

        // Fluids & propulsion damage
        Array.Copy(_coolantBreachType, dst.CoolantBreachType, MaxEngines);
        Array.Copy(_coolantPressurized, dst.CoolantPressurized, MaxEngines);
        Array.Copy(_oilPressurizedSiteLeak, dst.OilPressurizedSiteLeak, MaxEngines);
        Array.Copy(_deadCylinders, dst.DeadCylinders, MaxEngines);
        Array.Copy(_baffleIntegrity, dst.BaffleIntegrity, MaxEngines);
        Array.Copy(_jetBladeDamage, dst.JetBladeDamage, MaxEngines);
        dst.WindscreenOil = _windscreenOil;
        dst.WindscreenOilCoated = _windscreenOilCoated;
        Array.Copy(_tankInitialHoleCm2, dst.TankInitialHoleCm2, MaxFuelZones);
        Array.Copy(_tankBlastTear, dst.TankBlastTear, MaxFuelZones);
        Array.Copy(_tankPressurizedFeed, dst.TankPressurizedFeed, MaxFuelZones);
        Array.Copy(_tankBoostPumpOn, dst.TankBoostPumpOn, MaxFuelZones);
        Array.Copy(_tankIsolated, dst.TankIsolated, MaxFuelZones);
        Array.Copy(_zoneFuelKg, dst.ZoneFuelKg, MaxFuelZones);
        if (_individualTankCount > 0)
        {
            Array.Copy(_tankFuelKg, dst.TankFuelKg, _individualTankCount);
        }
        dst.FuelTempC = _fuelTempC;
        dst.LastLoadFactorG = _lastLoadFactorG;
        dst.HypergolicDeflagration = _hypergolicDeflagration;
        dst.HasFuelZoneLeakedOrEmptied = _hasFuelZoneLeakedOrEmptied;

        // Fire & thermals
        Array.Copy(_fireClass, dst.FireClassSlots, MaxFireSlots);
        dst.SparTempC0 = _sparTempC[0];
        dst.SparTempC1 = _sparTempC[1];
        dst.SparMaxTempC0 = _sparMaxTempC[0];
        dst.SparMaxTempC1 = _sparMaxTempC[1];
        Array.Copy(_firewallIntegrity, dst.FirewallIntegrity, MaxEngines);
        Array.Copy(_firewallTempC, dst.FirewallTempC, MaxEngines);
        dst.CockpitTempC = _cockpitTempC;
        Array.Copy(_ammoTempC, dst.AmmoTempC, MaxAmmoBanks);
        Array.Copy(_ammoCookOffTimer, dst.AmmoCookOffTimer, MaxAmmoBanks);
        Array.Copy(_pendingAmmoCookOff, dst.PendingAmmoCookOff, MaxAmmoBanks);
        Array.Copy(_extinguisherCharges, dst.ExtinguisherCharges, MaxEngines);
        Array.Copy(_extinguisherActiveSec, dst.ExtinguisherActiveSec, MaxEngines);
        dst.FabricBurn0 = _fabricBurnFraction[0];
        dst.FabricBurn1 = _fabricBurnFraction[1];
        dst.FabricTempC0 = _fabricTempC[0];
        dst.FabricTempC1 = _fabricTempC[1];
        Array.Copy(_oilMistIgnitionAccum, dst.OilMistIgnitionAccum, MaxEngines);
        dst.FireThermalStateDirty = _fireThermalStateDirty;
        dst.PrevExtinguishPressed = _prevExtinguishPressed;
        dst.PrevEngineExtinguishMask = _prevEngineExtinguishMask;
    }

    /// <summary>Restores all mutable fields from a preallocated <see cref="AirframeDamageSnapshot"/> (0 B alloc).</summary>
    public void RestoreSnapshot(AirframeDamageSnapshot src)
    {
        Array.Copy(src.Integrity, _integrity, AirframePartHierarchy.PartCount);
        Array.Copy(src.JammedDeflection, _jammedDeflection, AirframePartHierarchy.PartCount);
        Array.Copy(src.PartHoleAreaM2, _partHoleAreaM2, AirframePartHierarchy.PartCount);
        Array.Copy(src.PartPetalFactor, _partPetalFactor, AirframePartHierarchy.PartCount);
        _finHalfIntegrity[0] = src.FinHalfIntegrity0;
        _finHalfIntegrity[1] = src.FinHalfIntegrity1;
        _rudderHalfIntegrity[0] = src.RudderHalfIntegrity0;
        _rudderHalfIntegrity[1] = src.RudderHalfIntegrity1;

        Array.Copy(src.EngineCoolant, _engineCoolant, MaxEngines);
        Array.Copy(src.EngineOil, _engineOil, MaxEngines);
        Array.Copy(src.EngineCoolantLeak, _engineCoolantLeak, MaxEngines);
        Array.Copy(src.EngineOilLeak, _engineOilLeak, MaxEngines);
        Array.Copy(src.EngineFire, _engineFire, MaxEngines);
        Array.Copy(src.EngineFireExposure, _engineFireExposure, MaxEngines);
        Array.Copy(src.LastSyncedFluidByte, _lastSyncedFluidByte, MaxEngines);
        Array.Copy(src.EngineThermalWear, _engineThermalWear, MaxEngines);

        Array.Copy(src.TankLeakAreaCm2, _tankLeakAreaCm2, MaxFuelZones);
        Array.Copy(src.TankSelfSealing, _tankSelfSealing, MaxFuelZones);
        Array.Copy(src.TankFuelFraction, _tankFuelFraction, MaxFuelZones);
        Array.Copy(src.ZoneFire, _zoneFire, MaxFuelZones);
        Array.Copy(src.ZoneFireExposure, _zoneFireExposure, MaxFuelZones);

        _elevatorStickFreeFactor = src.ElevatorStickFreeFactor;
        _rudderStickFreeFactor = src.RudderStickFreeFactor;
        _lastTickFuelLostKg = src.LastTickFuelLostKg;
        _detachedMask = src.DetachedMask;
        _jammedMask = src.JammedMask;
        _freeMask = src.FreeMask;
        _burningMask = src.BurningMask;
        _equipmentFailures = src.EquipmentFailures;
        _overstressFraction = src.OverstressFraction;
        _flutterFatigue = src.FlutterFatigue;
        _pilot = src.Pilot;
        _pilotHealth = src.PilotHealth;
        _pilotBleedRatePerSec = src.PilotBleedRatePerSec;
        _pilotPainShock = src.PilotPainShock;
        _pilotTremorPhase = src.PilotTremorPhase;
        _pilotTrauma = src.PilotTrauma;
        _lastSyncedPilotByte = src.LastSyncedPilotByte;
        _revision = src.Revision;
        _extDirtySectionMask = src.ExtDirtySectionMask;
        _extRevision = src.ExtRevision;

        Array.Copy(src.ControlRunState, _controlRunState, ControlRunCount);
        Array.Copy(src.ControlRunTravelCap, _controlRunTravelCap, ControlRunCount);
        Array.Copy(src.ControlRunJammedDeflection, _controlRunJammedDeflection, ControlRunCount);
        Array.Copy(src.RunRedundancy, _runRedundancy, ControlRunCount);
        Array.Copy(src.TrimTabIntegrity, _trimTabIntegrity, TrimAxisCount);
        Array.Copy(src.MassBalanceIntegrity, _massBalanceIntegrity, MovableSurfaceCount);
        Array.Copy(src.SurfaceRestrictedCap, _surfaceRestrictedCap, MovableSurfaceCount);
        Array.Copy(src.LastSurfaceDeflection, _lastSurfaceDeflection, MovableSurfaceCount);
        Array.Copy(src.PartFlutterFatigue, _partFlutterFatigue, MovableSurfaceCount);
        _wingFatigue[0] = src.WingFatigue0;
        _wingFatigue[1] = src.WingFatigue1;
        _sparThermalStrengthFactor[0] = src.SparThermalFactor0;
        _sparThermalStrengthFactor[1] = src.SparThermalFactor1;
        _wingFlutterFatigue[0] = src.WingFlutterFatigue0;
        _wingFlutterFatigue[1] = src.WingFlutterFatigue1;
        _tailFlutterFatigue[0] = src.TailFlutterFatigue0;
        _tailFlutterFatigue[1] = src.TailFlutterFatigue1;
        _engineControlsStuckMask = src.EngineControlsStuckMask;
        _events = src.Events;
        _pendingAudioEvents = src.PendingAudioEvents;

        Array.Copy(src.CoolantBreachType, _coolantBreachType, MaxEngines);
        Array.Copy(src.CoolantPressurized, _coolantPressurized, MaxEngines);
        Array.Copy(src.OilPressurizedSiteLeak, _oilPressurizedSiteLeak, MaxEngines);
        Array.Copy(src.DeadCylinders, _deadCylinders, MaxEngines);
        Array.Copy(src.BaffleIntegrity, _baffleIntegrity, MaxEngines);
        Array.Copy(src.JetBladeDamage, _jetBladeDamage, MaxEngines);
        _windscreenOil = src.WindscreenOil;
        _windscreenOilCoated = src.WindscreenOilCoated;
        Array.Copy(src.TankInitialHoleCm2, _tankInitialHoleCm2, MaxFuelZones);
        Array.Copy(src.TankBlastTear, _tankBlastTear, MaxFuelZones);
        Array.Copy(src.TankPressurizedFeed, _tankPressurizedFeed, MaxFuelZones);
        Array.Copy(src.TankBoostPumpOn, _tankBoostPumpOn, MaxFuelZones);
        Array.Copy(src.TankIsolated, _tankIsolated, MaxFuelZones);
        Array.Copy(src.ZoneFuelKg, _zoneFuelKg, MaxFuelZones);
        if (_individualTankCount > 0)
        {
            Array.Copy(src.TankFuelKg, _tankFuelKg, _individualTankCount);
        }
        _fuelTempC = src.FuelTempC;
        _lastLoadFactorG = src.LastLoadFactorG;
        _hypergolicDeflagration = src.HypergolicDeflagration;
        _hasFuelZoneLeakedOrEmptied = src.HasFuelZoneLeakedOrEmptied;

        Array.Copy(src.FireClassSlots, _fireClass, MaxFireSlots);
        _sparTempC[0] = src.SparTempC0;
        _sparTempC[1] = src.SparTempC1;
        _sparMaxTempC[0] = src.SparMaxTempC0;
        _sparMaxTempC[1] = src.SparMaxTempC1;
        Array.Copy(src.FirewallIntegrity, _firewallIntegrity, MaxEngines);
        Array.Copy(src.FirewallTempC, _firewallTempC, MaxEngines);
        _cockpitTempC = src.CockpitTempC;
        Array.Copy(src.AmmoTempC, _ammoTempC, MaxAmmoBanks);
        Array.Copy(src.AmmoCookOffTimer, _ammoCookOffTimer, MaxAmmoBanks);
        Array.Copy(src.PendingAmmoCookOff, _pendingAmmoCookOff, MaxAmmoBanks);
        Array.Copy(src.ExtinguisherCharges, _extinguisherCharges, MaxEngines);
        Array.Copy(src.ExtinguisherActiveSec, _extinguisherActiveSec, MaxEngines);
        _fabricBurnFraction[0] = src.FabricBurn0;
        _fabricBurnFraction[1] = src.FabricBurn1;
        _fabricTempC[0] = src.FabricTempC0;
        _fabricTempC[1] = src.FabricTempC1;
        Array.Copy(src.OilMistIgnitionAccum, _oilMistIgnitionAccum, MaxEngines);
        _fireThermalStateDirty = src.FireThermalStateDirty;
        _prevExtinguishPressed = src.PrevExtinguishPressed;
        _prevEngineExtinguishMask = src.PrevEngineExtinguishMask;
    }
}

/// <summary>
/// Preallocated zero-allocation snapshot buffer for <see cref="AirframeDamageState"/> used during
/// client prediction reconciliation replay (Spec 0160 §1 / ADR-0068 Pillar 5).
/// </summary>
public sealed class AirframeDamageSnapshot
{
    internal readonly double[] Integrity = new double[AirframePartHierarchy.PartCount];
    internal readonly double[] JammedDeflection = new double[AirframePartHierarchy.PartCount];
    internal readonly double[] PartHoleAreaM2 = new double[AirframePartHierarchy.PartCount];
    internal readonly double[] PartPetalFactor = new double[AirframePartHierarchy.PartCount];
    internal double FinHalfIntegrity0;
    internal double FinHalfIntegrity1;
    internal double RudderHalfIntegrity0;
    internal double RudderHalfIntegrity1;

    internal readonly double[] EngineCoolant = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] EngineOil = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] EngineCoolantLeak = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] EngineOilLeak = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] EngineFire = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] EngineFireExposure = new double[AirframeDamageState.MaxEngines];
    internal readonly byte[] LastSyncedFluidByte = new byte[AirframeDamageState.MaxEngines];
    internal readonly double[] EngineThermalWear = new double[AirframeDamageState.MaxEngines];

    internal readonly double[] TankLeakAreaCm2 = new double[AirframeDamageState.MaxFuelZones];
    internal readonly bool[] TankSelfSealing = new bool[AirframeDamageState.MaxFuelZones];
    internal readonly double[] TankFuelFraction = new double[AirframeDamageState.MaxFuelZones];
    internal readonly double[] ZoneFire = new double[AirframeDamageState.MaxFuelZones];
    internal readonly double[] ZoneFireExposure = new double[AirframeDamageState.MaxFuelZones];

    internal double ElevatorStickFreeFactor;
    internal double RudderStickFreeFactor;
    internal double LastTickFuelLostKg;
    internal uint DetachedMask;
    internal uint JammedMask;
    internal uint FreeMask;
    internal uint BurningMask;
    internal EquipmentFailureFlags EquipmentFailures;
    internal double OverstressFraction;
    internal double FlutterFatigue;
    internal PilotCondition Pilot;
    internal double PilotHealth;
    internal double PilotBleedRatePerSec;
    internal double PilotPainShock;
    internal double PilotTremorPhase;
    internal PilotTraumaFlags PilotTrauma;
    internal byte LastSyncedPilotByte;
    internal ushort Revision;
    internal byte ExtDirtySectionMask;
    internal ushort ExtRevision;

    internal readonly ControlLinkageState[] ControlRunState = new ControlLinkageState[AirframeDamageState.ControlRunCount];
    internal readonly double[] ControlRunTravelCap = new double[AirframeDamageState.ControlRunCount];
    internal readonly double[] ControlRunJammedDeflection = new double[AirframeDamageState.ControlRunCount];
    internal readonly int[] RunRedundancy = new int[AirframeDamageState.ControlRunCount];
    internal readonly double[] TrimTabIntegrity = new double[AirframeDamageState.TrimAxisCount];
    internal readonly double[] MassBalanceIntegrity = new double[AirframeDamageState.MovableSurfaceCount];
    internal readonly double[] SurfaceRestrictedCap = new double[AirframeDamageState.MovableSurfaceCount];
    internal readonly double[] LastSurfaceDeflection = new double[AirframeDamageState.MovableSurfaceCount];
    internal readonly double[] PartFlutterFatigue = new double[AirframeDamageState.MovableSurfaceCount];
    internal double WingFatigue0;
    internal double WingFatigue1;
    internal double SparThermalFactor0;
    internal double SparThermalFactor1;
    internal double WingFlutterFatigue0;
    internal double WingFlutterFatigue1;
    internal double TailFlutterFatigue0;
    internal double TailFlutterFatigue1;
    internal byte EngineControlsStuckMask;
    internal AirframeDamageEventFlags Events;
    internal AirframeDamageEventFlags PendingAudioEvents;

    internal readonly CoolantBreachType[] CoolantBreachType = new CoolantBreachType[AirframeDamageState.MaxEngines];
    internal readonly bool[] CoolantPressurized = new bool[AirframeDamageState.MaxEngines];
    internal readonly bool[] OilPressurizedSiteLeak = new bool[AirframeDamageState.MaxEngines];
    internal readonly byte[] DeadCylinders = new byte[AirframeDamageState.MaxEngines];
    internal readonly double[] BaffleIntegrity = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] JetBladeDamage = new double[AirframeDamageState.MaxEngines];
    internal double WindscreenOil;
    internal bool WindscreenOilCoated;
    internal readonly double[] TankInitialHoleCm2 = new double[AirframeDamageState.MaxFuelZones];
    internal readonly bool[] TankBlastTear = new bool[AirframeDamageState.MaxFuelZones];
    internal readonly bool[] TankPressurizedFeed = new bool[AirframeDamageState.MaxFuelZones];
    internal readonly bool[] TankBoostPumpOn = new bool[AirframeDamageState.MaxFuelZones];
    internal readonly bool[] TankIsolated = new bool[AirframeDamageState.MaxFuelZones];
    internal readonly double[] ZoneFuelKg = new double[AirframeDamageState.MaxFuelZones];
    internal readonly double[] TankFuelKg = new double[AirframeDamageState.MaxIndividualTanks];
    internal double FuelTempC;
    internal double LastLoadFactorG;
    internal bool HypergolicDeflagration;
    internal bool HasFuelZoneLeakedOrEmptied;

    internal readonly FireClass[] FireClassSlots = new FireClass[AirframeDamageState.MaxFireSlots];
    internal double SparTempC0;
    internal double SparTempC1;
    internal double SparMaxTempC0;
    internal double SparMaxTempC1;
    internal readonly double[] FirewallIntegrity = new double[AirframeDamageState.MaxEngines];
    internal readonly double[] FirewallTempC = new double[AirframeDamageState.MaxEngines];
    internal double CockpitTempC;
    internal readonly double[] AmmoTempC = new double[AirframeDamageState.MaxAmmoBanks];
    internal readonly double[] AmmoCookOffTimer = new double[AirframeDamageState.MaxAmmoBanks];
    internal readonly int[] PendingAmmoCookOff = new int[AirframeDamageState.MaxAmmoBanks];
    internal readonly byte[] ExtinguisherCharges = new byte[AirframeDamageState.MaxEngines];
    internal readonly double[] ExtinguisherActiveSec = new double[AirframeDamageState.MaxEngines];
    internal double FabricBurn0;
    internal double FabricBurn1;
    internal double FabricTempC0;
    internal double FabricTempC1;
    internal readonly double[] OilMistIgnitionAccum = new double[AirframeDamageState.MaxEngines];
    internal bool FireThermalStateDirty;
    internal bool PrevExtinguishPressed;
    internal byte PrevEngineExtinguishMask;
}
